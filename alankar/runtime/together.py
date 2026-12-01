"""Runtime helpers for doing several things at once: threads, generators ('give each') and channels.

Everything here uses Windows' own threads (CreateThread) and its small, fast locks (SRW locks and condition
variables), which need no setting up: memory full of zeros is a ready lock.

A pipe joins a generator (a taught sentence that uses 'give each', run in a thread of its own) to whoever
uses it. Only one side runs at a time: the generator waits until an answer is asked for, works it out,
hands it over, and waits again. So a generator does no more work than is needed, and what it shows comes
out in order, exactly as if it were an ordinary loop.

A channel is a queue that threads put values on ('send ... to results') and take them from ('the next
message from results'), waiting while it is empty.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, I32, I64, PTR, VOID
from .helpers import Runtime, _helper

INFINITE = 0xFFFFFFFF

# A pipe: 8-byte slots.
P_LOCK, P_SIGNAL, P_ASKED, P_HAS_VALUE, P_VALUE, P_FINISHED, P_FAILURE = range(7)
PIPE_SLOTS = 7

# A channel: 8-byte slots. Its values are kept in a growing ring of 8-byte items.
C_LOCK, C_SIGNAL, C_ITEMS, C_ROOM, C_FIRST, C_COUNT = range(6)
CHANNEL_SLOTS = 6


def lock(e: Emit, memory: ir.Value, slot: int) -> None:
    e.outside("AcquireSRWLockExclusive", VOID, [PTR], e.at(memory, slot))


def unlock(e: Emit, memory: ir.Value, slot: int) -> None:
    e.outside("ReleaseSRWLockExclusive", VOID, [PTR], e.at(memory, slot))


def wait(e: Emit, memory: ir.Value, milliseconds: int = INFINITE) -> None:
    """Sleep until woken (or for at most this long), giving the lock back while asleep."""
    e.outside("SleepConditionVariableSRW", I32, [PTR, PTR, I32, I32], e.at(memory, P_SIGNAL), e.at(memory, P_LOCK),
              e.c(milliseconds, I32), e.c(0, I32))


def wake(e: Emit, memory: ir.Value) -> None:
    e.outside("WakeAllConditionVariable", VOID, [PTR], e.at(memory, P_SIGNAL))


def _zeroed(e: Emit, slots: int) -> ir.Value:
    return e.outside("calloc", PTR, [I64, I64], e.c(slots), e.c(8))


# --- Threads ---------------------------------------------------------------------

def workers(rt: Runtime) -> ir.GlobalVariable:
    """How many threads the program has started that are still running (not counting generators)."""
    return rt.global_value("alk.workers", I64)


@_helper("alk_thread_start", PTR, PTR, PTR, I64)
def _thread_start(rt: Runtime, fn: ir.Function) -> None:
    """Start a thread running work(context); counted (third value 1) if a channel may wait for it."""
    e = Emit(rt, fn)
    work, context, counted = fn.args
    with e.when(e.b.icmp_signed("!=", counted, e.c(0))):
        e.b.atomic_rmw("add", workers(rt), e.c(1), "seq_cst")
    null = ir.Constant(PTR, None)
    handle = e.outside("CreateThread", PTR, [PTR, I64, PTR, PTR, I32, PTR], null, e.c(0), work, context,
                       e.c(0, I32), null)
    with e.when(e.b.icmp_unsigned("==", handle, null)):
        e.stop(e.text("I couldn't start another thread: the computer may be out of memory."))
    e.ret(handle)


def am_worker(rt: Runtime) -> ir.GlobalVariable:
    """1 in a counted thread (one doing steps at the same time as others), 0 elsewhere."""
    return rt.global_value("alk.am_worker", I64, per_thread=True)


@_helper("alk_thread_begin", VOID)
def _thread_begin(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.b.store(e.c(1), am_worker(rt))
    e.ret()


def others_running(e: Emit) -> ir.Value:
    """Yes if another counted thread is still running (one that might yet send to a channel)."""
    running = e.b.load_atomic(workers(e.rt), "seq_cst", 8, typ=I64)
    return e.b.icmp_signed(">", e.b.sub(running, e.b.load(am_worker(e.rt), typ=I64)), e.c(0))


@_helper("alk_thread_done", VOID)
def _thread_done(rt: Runtime, fn: ir.Function) -> None:
    """A counted thread has finished: anyone waiting on a channel may need to know."""
    e = Emit(rt, fn)
    e.b.atomic_rmw("sub", workers(rt), e.c(1), "seq_cst")
    e.ret()


@_helper("alk_thread_finish", VOID, PTR)
def _thread_finish(rt: Runtime, fn: ir.Function) -> None:
    """Wait for a thread to finish, then let it go."""
    e = Emit(rt, fn)
    e.outside("WaitForSingleObject", I32, [PTR, I32], fn.args[0], e.c(INFINITE, I32))
    e.outside("CloseHandle", I32, [PTR], fn.args[0])
    e.ret()


@_helper("alk_cores", I64)
def _cores(rt: Runtime, fn: ir.Function) -> None:
    """How many processor cores this computer has (at least 1)."""
    e = Emit(rt, fn)
    count = e.b.zext(e.outside("GetActiveProcessorCount", I32, [ir.IntType(16)], ir.Constant(ir.IntType(16), 0xFFFF)),
                     I64)
    e.ret(e.b.select(e.b.icmp_signed("<", count, e.c(1)), e.c(1), count))


# --- Pipes (generators) ------------------------------------------------------------

@_helper("alk_pipe_new", PTR)
def _pipe_new(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(_zeroed(e, PIPE_SLOTS))


@_helper("alk_pipe_wait_asked", VOID, PTR)
def _pipe_wait_asked(rt: Runtime, fn: ir.Function) -> None:
    """The generator's side: wait until its next answer is asked for."""
    e = Emit(rt, fn)
    pipe = fn.args[0]
    lock(e, pipe, P_LOCK)
    e.loop(lambda: e.b.icmp_signed("==", e.load(pipe, P_ASKED), e.c(0)), lambda: wait(e, pipe))
    e.store(0, pipe, P_ASKED)
    unlock(e, pipe, P_LOCK)
    e.ret()


@_helper("alk_pipe_give", VOID, PTR, I64)
def _pipe_give(rt: Runtime, fn: ir.Function) -> None:
    """The generator's side: hand over one answer, then wait until the next one is asked for."""
    e = Emit(rt, fn)
    pipe, value = fn.args
    lock(e, pipe, P_LOCK)
    e.store(value, pipe, P_VALUE)
    e.store(1, pipe, P_HAS_VALUE)
    wake(e, pipe)
    e.loop(lambda: e.b.icmp_signed("==", e.load(pipe, P_ASKED), e.c(0)), lambda: wait(e, pipe))
    e.store(0, pipe, P_ASKED)
    unlock(e, pipe, P_LOCK)
    e.ret()


@_helper("alk_pipe_end", VOID, PTR, PTR)
def _pipe_end(rt: Runtime, fn: ir.Function) -> None:
    """The generator's side: there are no more answers (the message: it failed, saying this; or null)."""
    e = Emit(rt, fn)
    pipe, failure = fn.args
    lock(e, pipe, P_LOCK)
    e.store(1, pipe, P_FINISHED)
    e.store(e.b.ptrtoint(failure, I64), pipe, P_FAILURE)
    wake(e, pipe)
    unlock(e, pipe, P_LOCK)
    e.ret()


@_helper("alk_pipe_next", BOOL, PTR)
def _pipe_next(rt: Runtime, fn: ir.Function) -> None:
    """The user's side: ask for the next answer and wait for it. No (and perhaps a failure): there are no more."""
    e = Emit(rt, fn)
    pipe = fn.args[0]
    lock(e, pipe, P_LOCK)
    e.store(1, pipe, P_ASKED)
    wake(e, pipe)
    e.loop(lambda: e.b.and_(e.b.icmp_signed("==", e.load(pipe, P_HAS_VALUE), e.c(0)),
                            e.b.icmp_signed("==", e.load(pipe, P_FINISHED), e.c(0))),
           lambda: wait(e, pipe))
    got = e.b.icmp_signed("!=", e.load(pipe, P_HAS_VALUE), e.c(0))
    e.store(0, pipe, P_HAS_VALUE)
    failure = e.load(pipe, P_FAILURE)
    e.store(0, pipe, P_FAILURE)  # said once
    unlock(e, pipe, P_LOCK)
    with e.when(e.b.icmp_signed("!=", failure, e.c(0))):
        e.fail(e.b.inttoptr(failure, PTR))
    e.ret(got)


@_helper("alk_pipe_value", I64, PTR)
def _pipe_value(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(e.load(fn.args[0], P_VALUE))


# --- Channels ------------------------------------------------------------------------

@_helper("alk_channel_new", PTR)
def _channel_new(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    channel = _zeroed(e, CHANNEL_SLOTS)
    e.store(e.b.ptrtoint(e.malloc(16 * 8), I64), channel, C_ITEMS)
    e.store(16, channel, C_ROOM)
    e.ret(channel)


@_helper("alk_channel_send", VOID, PTR, I64)
def _channel_send(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    channel, value = fn.args
    lock(e, channel, C_LOCK)
    items = lambda: e.b.inttoptr(e.load(channel, C_ITEMS), PTR)
    first, count, room = (lambda s=s: e.load(channel, s) for s in (C_FIRST, C_COUNT, C_ROOM))
    with e.when(e.b.icmp_signed("==", e.b.add(first(), count()), room())):
        with e.when(e.b.icmp_signed(">", first(), e.c(0))):  # room at the front: move the values there
            e.outside("memmove", PTR, [PTR, PTR, I64], items(), e.at(items(), first()), e.b.mul(count(), e.c(8)))
            e.store(0, channel, C_FIRST)
        with e.when(e.b.icmp_signed("==", count(), room())):  # full: twice the room
            e.store(e.b.mul(room(), e.c(2)), channel, C_ROOM)
            grown = e.outside("realloc", PTR, [PTR, I64], items(), e.b.mul(room(), e.c(8)))
            e.store(e.b.ptrtoint(grown, I64), channel, C_ITEMS)
    e.store(value, items(), e.b.add(first(), count()))
    e.store(e.b.add(count(), e.c(1)), channel, C_COUNT)
    wake(e, channel)
    unlock(e, channel, C_LOCK)
    e.ret()


def _wait_for_a_message(e: Emit, channel: ir.Value) -> ir.Value:
    """With the channel locked: wait while it is empty and something could still send to it.
    Yes if there is a value to take."""
    count = lambda: e.load(channel, C_COUNT)
    e.loop(lambda: e.b.and_(e.b.icmp_signed("==", count(), e.c(0)), others_running(e)),
           lambda: wait(e, channel, 20))  # wakes when a value is sent, and looks again now and then
    return e.b.icmp_signed(">", count(), e.c(0))


def _take(e: Emit, channel: ir.Value) -> ir.Value:
    """With the channel locked and not empty: the value sent first, taken off it."""
    first = e.load(channel, C_FIRST)
    value = e.load(e.b.inttoptr(e.load(channel, C_ITEMS), PTR), first)
    e.store(e.b.add(first, e.c(1)), channel, C_FIRST)
    e.store(e.b.sub(e.load(channel, C_COUNT), e.c(1)), channel, C_COUNT)
    return value


@_helper("alk_channel_take", I64, PTR, PTR)
def _channel_take(rt: Runtime, fn: ir.Function) -> None:
    """The next message: waits for one. If nothing more can arrive, fail with the message given."""
    e = Emit(rt, fn)
    channel, message = fn.args
    lock(e, channel, C_LOCK)
    got = _wait_for_a_message(e, channel)
    with e.when(e.b.not_(got)):
        unlock(e, channel, C_LOCK)
        e.fail(message)
        e.ret(e.c(0))
    value = _take(e, channel)
    unlock(e, channel, C_LOCK)
    e.ret(value)


@_helper("alk_channel_next", BOOL, PTR)
def _channel_next(rt: Runtime, fn: ir.Function) -> None:
    """For 'for each message in results': take the next message (see alk_channel_last), or say no if nothing
    more can arrive."""
    e = Emit(rt, fn)
    channel = fn.args[0]
    lock(e, channel, C_LOCK)
    got = _wait_for_a_message(e, channel)
    with e.when(got):
        e.b.store(_take(e, channel), rt.global_value("alk.message", I64, per_thread=True))
    unlock(e, channel, C_LOCK)
    e.ret(got)


@_helper("alk_channel_last", I64)
def _channel_last(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(e.b.load(rt.global_value("alk.message", I64, per_thread=True), typ=I64))


# --- Lists worked out side by side ------------------------------------------------------

@_helper("alk_list_sized", PTR, I64)
def _list_sized(rt: Runtime, fn: ir.Function) -> None:
    """A new list with room for exactly this many items, already that long (each thread fills in its own)."""
    e = Emit(rt, fn)
    count = fn.args[0]
    made = e.helper("alk_list_new", count)
    e.store(count, made, 0)  # its length
    e.ret(made)
