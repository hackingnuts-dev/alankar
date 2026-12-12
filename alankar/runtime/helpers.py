"""Runtime: the small built-in helpers that ship inside every Alankar program.

Each helper is written directly as LLVM IR and added to a program's module
the first time the program needs it, so a program carries only the helpers
it actually uses. Helpers are 'internal', which lets LLVM inline them away
entirely when that is faster.

Helpers lean on the C runtime that comes with Windows (puts, printf, fgets,
strtod, malloc) for input, output and memory; a later version can replace those with direct system calls
for the smallest boards.
"""

from __future__ import annotations

from typing import Callable

from llvmlite import ir

VOID = ir.VoidType()
I32 = ir.IntType(32)
I64 = ir.IntType(64)
F64 = ir.DoubleType()
PTR = ir.PointerType()  # LLVM's opaque pointer; text is a pointer to UTF-8 bytes ending in 0

UTF8_CODE_PAGE = 65001

HelperBody = Callable[["Runtime", ir.Function], None]

# The C library's functions that are Alankar's own on Windows (output.py)
_OWN = {"malloc": "alk_alloc", "calloc": "alk_calloc", "realloc": "alk_realloc", "free": "alk_free",
        "_strdup": "alk_strdup", "fflush": "alk_flush_everything", "exit": "alk_exit", "puts": "alk_out_line",
        "printf": "alk_printf", "putchar": "alk_putchar"}
_HELPERS: dict[str, tuple[ir.FunctionType, HelperBody]] = {}


def _helper(name: str, returns: ir.Type, *params: ir.Type):
    def register(body: HelperBody) -> HelperBody:
        _HELPERS[name] = (ir.FunctionType(returns, params), body)
        return body
    return register


class Runtime:
    """Adds helpers, outside functions and constant text to one module, on demand."""

    def __init__(self, module: ir.Module):
        self.module = module
        self._texts: dict[str, ir.GlobalVariable] = {}
        self.target = "windows"  # or "linux" (linux.py), "web" (web.py), or "bare metal" (bare_metal.py)

    def helper(self, name: str) -> ir.Function:
        if name in self.module.globals:
            return self.module.globals[name]
        signature, body = _HELPERS[name]
        if self.target == "bare metal":  # (the usual helpers are switched off: the kernel's own take their place)
            from .bare_metal import is_kernel_helper, kernel_helper
            if is_kernel_helper(self, name):
                return kernel_helper(self, name, signature)
        fn = ir.Function(self.module, signature, name)
        fn.linkage = "internal"
        body(self, fn)
        return fn

    def outside_function(self, name: str, returns: ir.Type, params: list[ir.Type], var_arg=False) -> ir.Function:
        """A function provided by the operating system or C runtime. On Windows, the C library's memory,
        output and exit are Alankar's own instead (see output.py): faster, and in the right order."""
        if self.target == "web":
            from .web import outside_function
            return outside_function(self, name, returns, params, var_arg)
        if self.target == "bare metal":
            from .bare_metal import outside_function as on_bare_metal
            return on_bare_metal(self, name, returns, params, var_arg)
        if self.target == "linux":
            from .linux import RENAMED, check_outside
            check_outside(name)  # (windows_api.c has the rest: see linux.py)
            name = RENAMED.get(name, name)
        if name in _OWN:
            return self.helper(_OWN[name])
        return self.c_function(name, returns, params, var_arg)

    def c_function(self, name: str, returns: ir.Type, params: list[ir.Type], var_arg=False,
                   routed: bool = False) -> ir.Function:
        """Declare a function of the operating system or the C library itself. (On bare metal there is neither:
        the name goes through the kernel's list first, unless it already has: routed.)"""
        if self.target == "bare metal" and not routed:
            from .bare_metal import outside_function as on_bare_metal
            return on_bare_metal(self, name, returns, params, var_arg)
        if name in self.module.globals:
            return self.module.globals[name]
        return ir.Function(self.module, ir.FunctionType(returns, params, var_arg=var_arg), name)

    def global_value(self, name: str, kind: ir.Type, per_thread: bool = False) -> ir.GlobalVariable:
        """A value the whole program shares, starting at zero (per_thread: each thread has its own)."""
        if name in self.module.globals:
            return self.module.globals[name]
        gv = ir.GlobalVariable(self.module, kind, name=name)
        gv.linkage = "internal"
        if per_thread and self.target != "bare metal":  # (on bare metal one thing runs at a time)
            gv.storage_class = "thread_local"
        gv.initializer = ir.Constant(kind, None)
        return gv

    def text(self, value: str) -> ir.GlobalVariable:
        """A constant piece of text in the program, stored once however often it is used."""
        if value not in self._texts:
            data = bytearray(value.encode("utf-8") + b"\0")
            kind = ir.ArrayType(ir.IntType(8), len(data))
            gv = ir.GlobalVariable(self.module, kind, name=self.module.get_unique_name("text"))
            gv.global_constant = True
            gv.linkage = "private"
            gv.unnamed_addr = True
            gv.initializer = ir.Constant(kind, data)
            gv.type = PTR  # seen from outside, every text is just a pointer, whatever its length
            self._texts[value] = gv
        return self._texts[value]


# --- Show ---------------------------------------------------------------------

@_helper("alk_show_text", VOID, PTR)
def _show_text(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    puts = rt.outside_function("puts", I32, [PTR])  # writes the text and a new line
    b.call(puts, [fn.args[0]])
    b.ret_void()


@_helper("alk_show_whole", VOID, I64)
def _show_whole(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.call(rt.helper("alk_out_line"), [b.call(rt.helper("alk_whole_text"), [fn.args[0]])])
    b.ret_void()


@_helper("alk_show_decimal", VOID, F64)
def _show_decimal(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    # Up to 15 significant digits: 0.1 plus 0.2 shows as 0.3, the way a person expects. Adding 0 turns minus
    # zero (as in minus 6 times 0.0) into zero: a person expects 0, not -0.
    b.call(printf, [rt.text("%.15g\n"), b.fadd(fn.args[0], ir.Constant(F64, 0.0))])
    b.ret_void()


@_helper("alk_show_yes_no", VOID, ir.IntType(1))
def _show_yes_no(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    puts = rt.outside_function("puts", I32, [PTR])
    b.call(puts, [b.select(fn.args[0], rt.text("yes"), rt.text("no"))])
    b.ret_void()


# --- Console set-up -----------------------------------------------------------

@_helper("alk_use_utf8_console", VOID)
def _use_utf8_console(rt: Runtime, fn: ir.Function) -> None:
    """Tell the Windows console to show and read text as UTF-8, so text in any
    language (नमस्ते, こんにちは) works. Only added if a program has such text or asks questions."""
    b = ir.IRBuilder(fn.append_basic_block())
    for name in ("SetConsoleOutputCP", "SetConsoleCP"):
        b.call(rt.outside_function(name, I32, [I32]), [ir.Constant(I32, UTF8_CODE_PAGE)])
    b.ret_void()


@_helper("alk_guard_stack", VOID)
def _guard_stack(rt: Runtime, fn: ir.Function) -> None:
    """A sentence that uses itself too deeply runs out of stack: instead of vanishing (and losing what it showed),
    the program stops with a message. Windows keeps 64 KB of stack back so the message can be written."""
    b = ir.IRBuilder(fn.append_basic_block())
    kept = b.alloca(I32)
    b.store(ir.Constant(I32, 65536), kept)
    b.call(rt.outside_function("SetThreadStackGuarantee", I32, [PTR]), [kept])
    handler = ir.Function(rt.module, ir.FunctionType(I32, [PTR]), name="alk_on_crash")
    handler.linkage = "internal"
    h = ir.IRBuilder(handler.append_basic_block())
    record = h.load(handler.args[0], typ=PTR)  # EXCEPTION_POINTERS -> EXCEPTION_RECORD; its code comes first
    code = h.load(record, typ=I32)
    too_deep, other = handler.append_basic_block("too_deep"), handler.append_basic_block("other")
    h.cbranch(h.icmp_unsigned("==", code, ir.Constant(I32, 0xC00000FD)), too_deep, other)
    h.position_at_end(too_deep)
    h.call(rt.helper("alk_stop"), [rt.text(
        "The program went too deep: a sentence used itself (or others used each other) so many times, one inside "
        "another, that there was no room left. Check that it stops using itself, or use a loop instead.")])
    h.unreachable()
    h.position_at_end(other)
    h.ret(ir.Constant(I32, 0))  # not ours: let Windows carry on
    b.call(rt.outside_function("AddVectoredExceptionHandler", PTR, [I32, PTR]), [ir.Constant(I32, 1), handler])
    b.ret_void()


# --- Small pieces of the C runtime ----------------------------------------------

I8 = ir.IntType(8)
NULL = ir.Constant(PTR, None)
STDIN, STDERR = 0, 2


def _stream(rt: Runtime, b: ir.IRBuilder, number: int) -> ir.Value:
    """stdin or stderr: the Universal C runtime hands them out through __acrt_iob_func."""
    if rt.target == "web":
        from .web import stream
        return stream(rt, b, number)
    iob = rt.outside_function("__acrt_iob_func", PTR, [I32])
    return b.call(iob, [ir.Constant(I32, number)])


def _flush_all(rt: Runtime, b: ir.IRBuilder) -> None:
    b.call(rt.outside_function("fflush", I32, [PTR]), [NULL])


def _malloc(rt: Runtime, b: ir.IRBuilder, size: ir.Value) -> ir.Value:
    # Phase 1 programs are short and run once, so memory for text is never given back.
    return b.call(rt.outside_function("malloc", PTR, [I64]), [size])


# --- Stopping ---------------------------------------------------------------------

@_helper("alk_stop", VOID, PTR)
def _stop(rt: Runtime, fn: ir.Function) -> None:
    """Stop the program with a message for the person, and exit code 1."""
    fn.attributes.add("noreturn")
    b = ir.IRBuilder(fn.append_basic_block())
    _flush_all(rt, b)
    if getattr(rt, "serves", False):  # a mistake while answering a request goes back to the website (which goes on)
        b.call(rt.c_function("alkw_stopped", VOID, [PTR]), [fn.args[0]])
    if getattr(rt, "recording", False):
        b.call(rt.helper("alk_log"), [fn.args[0]])
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    b.call(fprintf, [_stream(rt, b, STDERR), rt.text("%s\n"), fn.args[0]])
    if getattr(rt, "windowed", False):  # a program with a window has no console: say it in a box too, unless
        b.call(rt.helper("alk_ui_stop_box"), [fn.args[0]])  # its messages are going somewhere (a file, a test)
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()


def _stop_with_value(rt: Runtime, fn: ir.Function) -> None:
    """Like alk_stop, but the message is a printf form filled in with one decimal number."""
    fn.attributes.add("noreturn")
    b = ir.IRBuilder(fn.append_basic_block())
    if getattr(rt, "serves", False):  # (as alk_stop: a mistake while answering a request goes back to the website)
        _flush_all(rt, b)
        said = _malloc(rt, b, ir.Constant(I64, 4200))
        b.call(rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True), [said, fn.args[0], fn.args[1]])
        b.call(rt.c_function("alkw_stopped", VOID, [PTR]), [said])
    _flush_all(rt, b)
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    stderr = _stream(rt, b, STDERR)
    if getattr(rt, "recording", False):
        said = _malloc(rt, b, ir.Constant(I64, 4200))
        b.call(rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True), [said, fn.args[0], fn.args[1]])
        b.call(rt.helper("alk_log"), [said])
    b.call(fprintf, [stderr, fn.args[0], fn.args[1]])
    b.call(fprintf, [stderr, rt.text("\n")])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()


_helper("alk_stop_with", VOID, PTR, F64)(_stop_with_value)


# --- Lists -------------------------------------------------------------------------
# A list is {length, capacity, items}: items is room for `capacity` 8-byte values.

LIST = ir.LiteralStructType([I64, I64, PTR])
LENGTH, CAPACITY, ITEMS = 0, 1, 2


def _field(b: ir.IRBuilder, items: ir.Value, which: int) -> ir.Value:
    return b.gep(items, [ir.Constant(I32, 0), ir.Constant(I32, which)], source_etype=LIST)


def _slot(b: ir.IRBuilder, memory: ir.Value, index: ir.Value) -> ir.Value:
    return b.gep(memory, [index], source_etype=I64)


@_helper("alk_list_new", PTR, I64)
def _list_new(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    wanted = fn.args[0]
    capacity = b.select(b.icmp_signed("<", wanted, ir.Constant(I64, 4)), ir.Constant(I64, 4), wanted)
    made = _malloc(rt, b, ir.Constant(I64, 24))
    b.store(ir.Constant(I64, 0), _field(b, made, LENGTH))
    b.store(capacity, _field(b, made, CAPACITY))
    b.store(_malloc(rt, b, b.mul(capacity, ir.Constant(I64, 8))), _field(b, made, ITEMS))
    b.ret(made)


@_helper("alk_list_push", VOID, PTR, I64)
def _list_push(rt: Runtime, fn: ir.Function) -> None:
    entry, grow, put = (fn.append_basic_block(n) for n in ("entry", "grow", "put"))
    items, value = fn.args
    b = ir.IRBuilder(entry)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    capacity = b.load(_field(b, items, CAPACITY), typ=I64)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    b.cbranch(b.icmp_signed("==", length, capacity), grow, put)

    b.position_at_end(grow)  # full: double the room
    bigger = b.mul(capacity, ir.Constant(I64, 2))
    realloc = rt.outside_function("realloc", PTR, [PTR, I64])
    moved = b.call(realloc, [memory, b.mul(bigger, ir.Constant(I64, 8))])
    b.store(bigger, _field(b, items, CAPACITY))
    b.store(moved, _field(b, items, ITEMS))
    b.branch(put)

    b.position_at_end(put)
    room = b.phi(PTR)
    room.add_incoming(memory, entry)
    room.add_incoming(moved, grow)
    b.store(value, _slot(b, room, length))
    b.store(b.add(length, ir.Constant(I64, 1)), _field(b, items, LENGTH))
    b.ret_void()


@_helper("alk_list_grow", VOID, PTR)
def _list_grow(rt: Runtime, fn: ir.Function) -> None:
    """Twice the room for a full list's items (the rare part of adding an item; the rest is written inline)."""
    fn.attributes.add("noinline")
    b = ir.IRBuilder(fn.append_basic_block())
    items = fn.args[0]
    bigger = b.mul(b.load(_field(b, items, CAPACITY), typ=I64), ir.Constant(I64, 2))
    realloc = rt.outside_function("realloc", PTR, [PTR, I64])
    moved = b.call(realloc, [b.load(_field(b, items, ITEMS), typ=PTR), b.mul(bigger, ir.Constant(I64, 8))])
    b.store(bigger, _field(b, items, CAPACITY))
    b.store(moved, _field(b, items, ITEMS))
    b.ret_void()


@_helper("alk_list_length", I64, PTR)
def _list_length(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.load(_field(b, fn.args[0], LENGTH), typ=I64))


@_helper("alk_list_get", I64, PTR, I64, PTR)
def _list_get(rt: Runtime, fn: ir.Function) -> None:
    """The item at a position counting from 1; outside the list, stop with the message."""
    entry, missing, found = (fn.append_basic_block(n) for n in ("entry", "missing", "found"))
    items, position, message = fn.args
    b = ir.IRBuilder(entry)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    inside = b.and_(b.icmp_signed(">=", position, ir.Constant(I64, 1)), b.icmp_signed("<=", position, length))
    b.cbranch(inside, found, missing)

    b.position_at_end(missing)
    _flush_all(rt, b)
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    stderr = _stream(rt, b, STDERR)
    if getattr(rt, "recording", False):
        said = _malloc(rt, b, ir.Constant(I64, 4200))
        b.call(rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True), [said, message, position, length])
        b.call(rt.helper("alk_log"), [said])
    b.call(fprintf, [stderr, message, position, length])
    b.call(fprintf, [stderr, rt.text("\n")])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()

    b.position_at_end(found)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    b.ret(b.load(_slot(b, memory, b.sub(position, ir.Constant(I64, 1))), typ=I64))


@_helper("alk_list_contains", ir.IntType(1), PTR, I64, I64)
def _list_contains(rt: Runtime, fn: ir.Function) -> None:
    """Is the value among the items? how: 0 compare the 8 bytes, 1 as decimals, 2 as text."""
    b = ir.IRBuilder(fn.append_basic_block())
    at = b.call(rt.helper("alk_list_find"), list(fn.args))
    b.ret(b.icmp_signed(">=", at, ir.Constant(I64, 0)))


def _same_items(rt: Runtime, fn: ir.Function, b: ir.IRBuilder, item, wanted, how) -> ir.Value:
    """Are two 8-byte items the same? how: 0 compare the bytes, 1 as decimals, 2 as text."""
    same_bits = b.icmp_signed("==", item, wanted)
    same_decimal = b.fcmp_ordered("==", b.bitcast(item, F64), b.bitcast(wanted, F64))
    before = b.block
    text_check, text_done = fn.append_basic_block("text_check"), fn.append_basic_block("text_done")
    b.cbranch(b.icmp_signed("==", how, ir.Constant(I64, 2)), text_check, text_done)
    b.position_at_end(text_check)
    strcmp = rt.outside_function("strcmp", I32, [PTR, PTR])
    same_text = b.icmp_signed("==", b.call(strcmp, [b.inttoptr(item, PTR), b.inttoptr(wanted, PTR)]), ir.Constant(I32, 0))
    b.branch(text_done)
    b.position_at_end(text_done)
    text_answer = b.phi(ir.IntType(1))
    text_answer.add_incoming(same_text, text_check)
    text_answer.add_incoming(ir.Constant(ir.IntType(1), 0), before)
    if getattr(rt, "exact", False):  # exact decimals (how 3): the same number, whatever its places
        same_exact = b.icmp_signed("==", b.call(rt.helper("alk_exact_compare"), [item, wanted]), ir.Constant(I64, 0))
        same_bits = b.select(b.icmp_signed("==", how, ir.Constant(I64, 3)), same_exact, same_bits)
    return b.select(b.icmp_signed("==", how, ir.Constant(I64, 1)), same_decimal,
                    b.select(b.icmp_signed("==", how, ir.Constant(I64, 2)), text_answer, same_bits))


@_helper("alk_list_find", I64, PTR, I64, I64)
def _list_find(rt: Runtime, fn: ir.Function) -> None:
    """Where the value first is among the items (counting from 0), or -1. how: as for alk_list_contains."""
    entry, loop, check, found, missing = (fn.append_basic_block(n) for n in ("entry", "loop", "check", "found", "missing"))
    items, wanted, how = fn.args
    b = ir.IRBuilder(entry)
    at = b.alloca(I64)
    b.store(ir.Constant(I64, 0), at)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    b.branch(loop)
    b.position_at_end(loop)
    here = b.load(at, typ=I64)
    b.cbranch(b.icmp_signed("<", here, length), check, missing)
    b.position_at_end(check)
    item = b.load(_slot(b, memory, here), typ=I64)
    same = _same_items(rt, fn, b, item, wanted, how)
    b.store(b.add(here, ir.Constant(I64, 1)), at)
    b.cbranch(same, found, loop)
    b.position_at_end(found)
    b.ret(here)
    b.position_at_end(missing)
    b.ret(ir.Constant(I64, -1))


@_helper("alk_list_add_unique", VOID, PTR, I64, I64)
def _list_add_unique(rt: Runtime, fn: ir.Function) -> None:
    entry, add, done = (fn.append_basic_block(n) for n in ("entry", "add", "done"))
    items, value, how = fn.args
    b = ir.IRBuilder(entry)
    at = b.call(rt.helper("alk_list_find"), [items, value, how])
    b.cbranch(b.icmp_signed("<", at, ir.Constant(I64, 0)), add, done)
    b.position_at_end(add)
    b.call(rt.helper("alk_list_push"), [items, value])
    b.branch(done)
    b.position_at_end(done)
    b.ret_void()


@_helper("alk_list_push_front", VOID, PTR, I64)
def _list_push_front(rt: Runtime, fn: ir.Function) -> None:
    """Put a value before the first item (the others move along one place)."""
    items, value = fn.args
    b = ir.IRBuilder(fn.append_basic_block())
    b.call(rt.helper("alk_list_push"), [items, value])  # makes room for one more
    length = b.load(_field(b, items, LENGTH), typ=I64)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    memmove = rt.outside_function("memmove", PTR, [PTR, PTR, I64])
    b.call(memmove, [_slot(b, memory, ir.Constant(I64, 1)), memory,
                     b.mul(b.sub(length, ir.Constant(I64, 1)), ir.Constant(I64, 8))])
    b.store(value, memory)
    b.ret_void()


@_helper("alk_list_remove_at", VOID, PTR, I64)
def _list_remove_at(rt: Runtime, fn: ir.Function) -> None:
    """Take out the item at a position counting from 0 (nothing happens for -1), closing the gap."""
    entry, remove, done = (fn.append_basic_block(n) for n in ("entry", "remove", "done"))
    items, at = fn.args
    b = ir.IRBuilder(entry)
    b.cbranch(b.icmp_signed("<", at, ir.Constant(I64, 0)), done, remove)
    b.position_at_end(remove)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    after = b.sub(b.sub(length, at), ir.Constant(I64, 1))
    memmove = rt.outside_function("memmove", PTR, [PTR, PTR, I64])
    b.call(memmove, [_slot(b, memory, at), _slot(b, memory, b.add(at, ir.Constant(I64, 1))),
                     b.mul(after, ir.Constant(I64, 8))])
    b.store(b.sub(length, ir.Constant(I64, 1)), _field(b, items, LENGTH))
    b.branch(done)
    b.position_at_end(done)
    b.ret_void()


@_helper("alk_list_slice", PTR, PTR, I64, I64, PTR)
def _list_slice(rt: Runtime, fn: ir.Function) -> None:
    """Items first to last (counting from 1), as a new list. 'items 3 to 2' is empty. Outside the list: stop."""
    entry, bad, good = (fn.append_basic_block(n) for n in ("entry", "bad", "good"))
    items, first, last, message = fn.args
    b = ir.IRBuilder(entry)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    count = b.add(b.sub(last, first), ir.Constant(I64, 1))
    fine = b.and_(b.and_(b.icmp_signed(">=", first, ir.Constant(I64, 1)), b.icmp_signed(">=", count, ir.Constant(I64, 0))),
                  b.icmp_signed("<=", last, length))
    b.cbranch(fine, good, bad)
    b.position_at_end(bad)
    _flush_all(rt, b)
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    stderr = _stream(rt, b, STDERR)
    b.call(fprintf, [stderr, message, first, last, length])
    b.call(fprintf, [stderr, rt.text("\n")])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()
    b.position_at_end(good)
    made = b.call(rt.helper("alk_list_new"), [count])
    memcpy = rt.outside_function("memcpy", PTR, [PTR, PTR, I64])
    source = _slot(b, b.load(_field(b, items, ITEMS), typ=PTR), b.sub(first, ir.Constant(I64, 1)))
    b.call(memcpy, [b.load(_field(b, made, ITEMS), typ=PTR), source, b.mul(count, ir.Constant(I64, 8))])
    b.store(count, _field(b, made, LENGTH))
    b.ret(made)


@_helper("alk_list_set", VOID, PTR, I64, I64)
def _list_set(rt: Runtime, fn: ir.Function) -> None:
    """Change the item at a position counting from 0 (which must exist)."""
    b = ir.IRBuilder(fn.append_basic_block())
    items, at, value = fn.args
    b.store(value, _slot(b, b.load(_field(b, items, ITEMS), typ=PTR), at))
    b.ret_void()


@_helper("alk_table_new", PTR)
def _table_new(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    table = _malloc(rt, b, ir.Constant(I64, 16))
    for which in (0, 1):
        part = b.call(rt.helper("alk_list_new"), [ir.Constant(I64, 4)])
        b.store(part, b.gep(table, [ir.Constant(I64, which)], source_etype=PTR))
    b.ret(table)


@_helper("alk_table_put", VOID, PTR, I64, I64, I64)
def _table_put(rt: Runtime, fn: ir.Function) -> None:
    """Give the table this value for the key: change it if the key is there, add both if not."""
    entry, change, add = (fn.append_basic_block(n) for n in ("entry", "change", "add"))
    table, key, value, how = fn.args
    b = ir.IRBuilder(entry)
    keys = b.load(b.gep(table, [ir.Constant(I64, 0)], source_etype=PTR), typ=PTR)
    values = b.load(b.gep(table, [ir.Constant(I64, 1)], source_etype=PTR), typ=PTR)
    at = b.call(rt.helper("alk_list_find"), [keys, key, how])
    b.cbranch(b.icmp_signed(">=", at, ir.Constant(I64, 0)), change, add)
    b.position_at_end(change)
    b.call(rt.helper("alk_list_set"), [values, at, value])
    b.ret_void()
    b.position_at_end(add)
    b.call(rt.helper("alk_list_push"), [keys, key])
    b.call(rt.helper("alk_list_push"), [values, value])
    b.ret_void()


@_helper("alk_count_items", PTR, PTR, I64)
def _count_items(rt: Runtime, fn: ir.Function) -> None:
    """A table from each different item to how many times it is in the list."""
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    items, how = fn.args
    table = b.call(rt.helper("alk_table_new"), [])
    keys = b.load(b.gep(table, [ir.Constant(I64, 0)], source_etype=PTR), typ=PTR)
    counts = b.load(b.gep(table, [ir.Constant(I64, 1)], source_etype=PTR), typ=PTR)

    def step(b, bits, at):
        found = b.call(rt.helper("alk_list_find"), [keys, bits, how])
        seen, new, after = (fn.append_basic_block(n) for n in ("seen", "new", "after"))
        b.cbranch(b.icmp_signed(">=", found, ir.Constant(I64, 0)), seen, new)
        b.position_at_end(seen)
        count = b.call(rt.helper("alk_list_get"), [counts, b.add(found, ir.Constant(I64, 1)), rt.text("")])
        b.call(rt.helper("alk_list_set"), [counts, found, b.add(count, ir.Constant(I64, 1))])
        b.branch(after)
        b.position_at_end(new)
        b.call(rt.helper("alk_list_push"), [keys, bits])
        b.call(rt.helper("alk_list_push"), [counts, ir.Constant(I64, 1)])
        b.branch(after)
        b.position_at_end(after)

    _each_item(rt, fn, items, step, lambda b, length: b.ret(table))
    b.branch(fn.blocks[1])


@_helper("alk_list_copy", PTR, PTR)
def _list_copy(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    original = fn.args[0]
    length = b.load(_field(b, original, LENGTH), typ=I64)
    copy = b.call(rt.helper("alk_list_new"), [length])
    memcpy = rt.outside_function("memcpy", PTR, [PTR, PTR, I64])
    b.call(memcpy, [b.load(_field(b, copy, ITEMS), typ=PTR), b.load(_field(b, original, ITEMS), typ=PTR),
                    b.mul(length, ir.Constant(I64, 8))])
    b.store(length, _field(b, copy, LENGTH))
    b.ret(copy)


def _each_item(rt: Runtime, fn: ir.Function, items: ir.Value, step, finish) -> None:
    """Emit: for every item, call step(builder, item bits, position from 0); then finish(builder)."""
    entry, loop, body, done = (fn.append_basic_block(n) for n in ("entry", "loop", "body", "done"))
    b = ir.IRBuilder(entry)
    counter = b.alloca(I64)
    b.store(ir.Constant(I64, 0), counter)
    length = b.load(_field(b, items, LENGTH), typ=I64)
    memory = b.load(_field(b, items, ITEMS), typ=PTR)
    b.branch(loop)
    b.position_at_end(loop)
    at = b.load(counter, typ=I64)
    b.cbranch(b.icmp_signed("<", at, length), body, done)
    b.position_at_end(body)
    step(b, b.load(_slot(b, memory, at), typ=I64), at)
    b.store(b.add(at, ir.Constant(I64, 1)), counter)
    b.branch(loop)
    b.position_at_end(done)
    finish(b, length)


@_helper("alk_list_to_decimal", PTR, PTR)
def _list_to_decimal(rt: Runtime, fn: ir.Function) -> None:
    made = []

    def step(b, bits, at):
        b.call(rt.helper("alk_list_push"), [made[0], b.bitcast(b.sitofp(bits, F64), I64)])

    def finish(b, length):
        b.ret(made[0])

    # make the new list first, in a block of its own before the loop
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    length = b.load(_field(b, fn.args[0], LENGTH), typ=I64)
    made.append(b.call(rt.helper("alk_list_new"), [length]))
    _each_item(rt, fn, fn.args[0], step, finish)
    b.branch(fn.blocks[1])


def _list_to_text(item: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        """'1, 2, 3', or 'an empty list'."""
        start = fn.append_basic_block("start")
        b = ir.IRBuilder(start)
        written = b.alloca(PTR)
        b.store(rt.text(""), written)
        join = rt.helper("alk_join")

        def step(b, bits, at):
            match item:
                case "whole":
                    text = b.call(rt.helper("alk_whole_to_text"), [bits])
                case "decimal":
                    text = b.call(rt.helper("alk_decimal_to_text"), [b.bitcast(bits, F64)])
                case "text":
                    text = b.inttoptr(bits, PTR)
                case _:
                    text = b.select(b.trunc(bits, ir.IntType(1)), rt.text("yes"), rt.text("no"))
            so_far = b.load(written, typ=PTR)
            so_far = b.select(b.icmp_signed("==", at, ir.Constant(I64, 0)), so_far, b.call(join, [so_far, rt.text(", ")]))
            b.store(b.call(join, [so_far, text]), written)

        def finish(b, length):
            b.ret(b.select(b.icmp_signed("==", length, ir.Constant(I64, 0)), rt.text("an empty list"),
                           b.load(written, typ=PTR)))

        _each_item(rt, fn, fn.args[0], step, finish)
        b.branch(fn.blocks[1])
    return body


for _item in ("whole", "decimal", "text", "yes_no"):
    _helper(f"alk_list_to_text_{_item}", PTR, PTR)(_list_to_text(_item))


@_helper("alk_text_length", I64, PTR)
def _text_length(rt: Runtime, fn: ir.Function) -> None:
    """How many letters: every byte except the follow-on bytes of a UTF-8 letter (10xxxxxx)."""
    entry, loop, count, done = (fn.append_basic_block(n) for n in ("entry", "loop", "count", "done"))
    b = ir.IRBuilder(entry)
    at, letters = b.alloca(I64), b.alloca(I64)
    b.store(ir.Constant(I64, 0), at)
    b.store(ir.Constant(I64, 0), letters)
    b.branch(loop)
    b.position_at_end(loop)
    here = b.load(at, typ=I64)
    byte = b.load(b.gep(fn.args[0], [here], source_etype=I8), typ=I8)
    b.cbranch(b.icmp_unsigned("==", byte, ir.Constant(I8, 0)), done, count)
    b.position_at_end(count)
    starts_letter = b.icmp_unsigned("!=", b.and_(byte, ir.Constant(I8, 0xC0)), ir.Constant(I8, 0x80))
    b.store(b.add(b.load(letters, typ=I64), b.zext(starts_letter, I64)), letters)
    b.store(b.add(here, ir.Constant(I64, 1)), at)
    b.branch(loop)
    b.position_at_end(done)
    b.ret(b.load(letters, typ=I64))


# --- Maths -----------------------------------------------------------------------

def _times_checked(rt: Runtime, b: ir.IRBuilder, a: ir.Value, c: ir.Value) -> tuple[ir.Value, ir.Value]:
    """a times c, and whether the answer was too big for a whole number."""
    pair = ir.LiteralStructType([I64, ir.IntType(1)])
    multiply = rt.outside_function("llvm.smul.with.overflow.i64", pair, [I64, I64])
    both = b.call(multiply, [a, c])
    return b.extract_value(both, 0), b.extract_value(both, 1)


@_helper("alk_power_whole", I64, I64, I64, PTR)
def _power_whole(rt: Runtime, fn: ir.Function) -> None:
    """base to the power of exponent (0 or more), by repeated squaring: 2^10 takes 4 steps, not 10.
    If the answer is too big for a whole number, stop with the message instead of giving a wrong one."""
    entry, loop, odd, next_step, done, too_big = (fn.append_basic_block(n) for n in
                                                  ("entry", "loop", "odd", "next", "done", "too_big"))
    base, exponent, message = fn.args
    b = ir.IRBuilder(entry)
    b.branch(loop)

    b.position_at_end(loop)
    result = b.phi(I64)
    square = b.phi(I64)
    left = b.phi(I64)
    result.add_incoming(ir.Constant(I64, 1), entry)
    square.add_incoming(base, entry)
    left.add_incoming(exponent, entry)
    b.cbranch(b.icmp_signed("==", left, ir.Constant(I64, 0)), done, odd)

    b.position_at_end(odd)  # if the lowest bit is set, multiply this square in
    is_odd = b.icmp_signed("!=", b.and_(left, ir.Constant(I64, 1)), ir.Constant(I64, 0))
    multiplied, multiply_too_big = _times_checked(rt, b, result, square)
    with_square = b.select(is_odd, multiplied, result)
    rest = b.ashr(left, ir.Constant(I64, 1))
    squared, square_too_big = _times_checked(rt, b, square, square)
    # The next square only matters if there are bits left to use it.
    overflow = b.or_(b.and_(is_odd, multiply_too_big),
                     b.and_(b.icmp_signed("!=", rest, ir.Constant(I64, 0)), square_too_big))
    b.cbranch(overflow, too_big, next_step)

    b.position_at_end(next_step)
    result.add_incoming(with_square, next_step)
    square.add_incoming(squared, next_step)
    left.add_incoming(rest, next_step)
    b.branch(loop)

    b.position_at_end(done)
    b.ret(result)

    b.position_at_end(too_big)
    b.call(rt.helper("alk_stop"), [message])
    b.unreachable()


# --- Text tools --------------------------------------------------------------------

def _copy_part(rt: Runtime, b: ir.IRBuilder, start: ir.Value, length: ir.Value) -> ir.Value:
    """New text: `length` bytes from `start`."""
    copy = _malloc(rt, b, b.add(length, ir.Constant(I64, 1)))
    b.call(rt.outside_function("memcpy", PTR, [PTR, PTR, I64]), [copy, start, length])
    b.store(ir.Constant(I8, 0), b.gep(copy, [length], source_etype=I8))
    return copy


def _strlen(rt: Runtime, b: ir.IRBuilder, text: ir.Value) -> ir.Value:
    return b.call(rt.outside_function("strlen", I64, [PTR]), [text])


def _change_letters(capitals: bool):
    def body(rt: Runtime, fn: ir.Function) -> None:
        """A copy with a-z made capitals (or A-Z made small)."""
        entry, loop, step, done = (fn.append_basic_block(n) for n in ("entry", "loop", "step", "done"))
        b = ir.IRBuilder(entry)
        length = _strlen(rt, b, fn.args[0])
        copy = _copy_part(rt, b, fn.args[0], length)
        at = b.alloca(I64)
        b.store(ir.Constant(I64, 0), at)
        b.branch(loop)
        b.position_at_end(loop)
        here = b.load(at, typ=I64)
        b.cbranch(b.icmp_signed("<", here, length), step, done)
        b.position_at_end(step)
        place = b.gep(copy, [here], source_etype=I8)
        letter = b.load(place, typ=I8)
        low, high = (ord("a"), ord("z")) if capitals else (ord("A"), ord("Z"))
        inside = b.and_(b.icmp_unsigned(">=", letter, ir.Constant(I8, low)),
                        b.icmp_unsigned("<=", letter, ir.Constant(I8, high)))
        flipped = b.xor(letter, ir.Constant(I8, 0x20))  # ASCII capitals and small letters differ by one bit
        b.store(b.select(inside, flipped, letter), place)
        b.store(b.add(here, ir.Constant(I64, 1)), at)
        b.branch(loop)
        b.position_at_end(done)
        b.ret(copy)
    return body


_helper("alk_upper", PTR, PTR)(_change_letters(True))
_helper("alk_lower", PTR, PTR)(_change_letters(False))


def _is_space(b: ir.IRBuilder, letter: ir.Value) -> ir.Value:
    return b.or_(b.or_(b.icmp_unsigned("==", letter, ir.Constant(I8, 32)), b.icmp_unsigned("==", letter, ir.Constant(I8, 9))),
                 b.or_(b.icmp_unsigned("==", letter, ir.Constant(I8, 10)), b.icmp_unsigned("==", letter, ir.Constant(I8, 13))))


@_helper("alk_trim", PTR, PTR)
def _trim(rt: Runtime, fn: ir.Function) -> None:
    entry, front, front_step, back, back_step, done = (fn.append_basic_block(n) for n in
        ("entry", "front", "front_step", "back", "back_step", "done"))
    text = fn.args[0]
    b = ir.IRBuilder(entry)
    first, end = b.alloca(I64), b.alloca(I64)
    b.store(ir.Constant(I64, 0), first)
    b.store(_strlen(rt, b, text), end)
    b.branch(front)
    b.position_at_end(front)  # step over spaces at the start
    f = b.load(first, typ=I64)
    more = b.icmp_signed("<", f, b.load(end, typ=I64))
    letter = b.load(b.gep(text, [f], source_etype=I8), typ=I8)
    b.cbranch(b.and_(more, _is_space(b, letter)), front_step, back)
    b.position_at_end(front_step)
    b.store(b.add(f, ir.Constant(I64, 1)), first)
    b.branch(front)
    b.position_at_end(back)  # and over spaces at the end
    e = b.load(end, typ=I64)
    f2 = b.load(first, typ=I64)
    more2 = b.icmp_signed(">", e, f2)
    last = b.load(b.gep(text, [b.sub(e, ir.Constant(I64, 1))], source_etype=I8), typ=I8)
    b.cbranch(b.and_(more2, _is_space(b, b.select(more2, last, ir.Constant(I8, 0)))), back_step, done)
    b.position_at_end(back_step)
    b.store(b.sub(e, ir.Constant(I64, 1)), end)
    b.branch(back)
    b.position_at_end(done)
    start = b.load(first, typ=I64)
    b.ret(_copy_part(rt, b, b.gep(text, [start], source_etype=I8), b.sub(b.load(end, typ=I64), start)))


def _pieces(rt: Runtime, fn: ir.Function, text: ir.Value, separator: ir.Value, on_piece, finish) -> None:
    """Go through the text, calling on_piece(builder, start, length) for each piece between separators."""
    entry, loop, found, last = (fn.append_basic_block(n) for n in ("entry", "loop", "found", "last"))
    b = ir.IRBuilder(entry)
    at = b.alloca(PTR)
    b.store(text, at)
    gap = _strlen(rt, b, separator)
    strstr = rt.outside_function("strstr", PTR, [PTR, PTR])
    empty = fn.append_basic_block("empty")
    b.cbranch(b.icmp_signed("==", gap, ir.Constant(I64, 0)), empty, loop)
    b.position_at_end(empty)  # nothing to split by: the whole text is one piece
    on_piece(b, text, _strlen(rt, b, text))
    finish(b)
    b.position_at_end(loop)
    here = b.load(at, typ=PTR)
    next_one = b.call(strstr, [here, separator])
    b.cbranch(b.icmp_unsigned("==", next_one, ir.Constant(PTR, None)), last, found)
    b.position_at_end(found)
    on_piece(b, here, b.sub(b.ptrtoint(next_one, I64), b.ptrtoint(here, I64)))
    b.store(b.gep(next_one, [gap], source_etype=I8), at)
    b.branch(loop)
    b.position_at_end(last)
    here = b.load(at, typ=PTR)
    on_piece(b, here, _strlen(rt, b, here))
    finish(b)


@_helper("alk_replace", PTR, PTR, PTR, PTR)
def _replace(rt: Runtime, fn: ir.Function) -> None:
    text, old, new = fn.args
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    written = b.alloca(PTR)
    first = b.alloca(ir.IntType(1))
    b.store(rt.text(""), written)
    b.store(ir.Constant(ir.IntType(1), 1), first)
    join = rt.helper("alk_join")

    def on_piece(b, piece_start, length):
        so_far = b.load(written, typ=PTR)
        so_far = b.select(b.load(first, typ=ir.IntType(1)), so_far, b.call(join, [so_far, new]))
        b.store(b.call(join, [so_far, _copy_part(rt, b, piece_start, length)]), written)
        b.store(ir.Constant(ir.IntType(1), 0), first)

    _pieces(rt, fn, text, old, on_piece, lambda b: b.ret(b.load(written, typ=PTR)))
    b.branch(fn.blocks[1])


@_helper("alk_split", PTR, PTR, PTR, I64)
def _split(rt: Runtime, fn: ir.Function) -> None:
    """mode 0: every piece; 1 (words): leave out empty pieces; 2 (lines): also drop a \r at a piece's end."""
    text, separator, mode = fn.args
    start = fn.append_basic_block("start")
    b = ir.IRBuilder(start)
    made = b.call(rt.helper("alk_list_new"), [ir.Constant(I64, 4)])

    def on_piece(b, piece_start, length):
        is_lines = b.icmp_signed("==", mode, ir.Constant(I64, 2))
        has_length = b.icmp_signed(">", length, ir.Constant(I64, 0))
        last = b.load(b.gep(piece_start, [b.select(has_length, b.sub(length, ir.Constant(I64, 1)), length)],
                            source_etype=I8), typ=I8)
        drop_return = b.and_(is_lines, b.and_(has_length, b.icmp_unsigned("==", last, ir.Constant(I8, 13))))
        length = b.select(drop_return, b.sub(length, ir.Constant(I64, 1)), length)
        keep = b.or_(b.icmp_signed("!=", mode, ir.Constant(I64, 1)), b.icmp_signed(">", length, ir.Constant(I64, 0)))
        add, after = fn.append_basic_block("add"), fn.append_basic_block("after")
        b.cbranch(keep, add, after)
        b.position_at_end(add)
        b.call(rt.helper("alk_list_push"), [made, b.ptrtoint(_copy_part(rt, b, piece_start, length), I64)])
        b.branch(after)
        b.position_at_end(after)

    _pieces(rt, fn, text, separator, on_piece, lambda b: b.ret(made))
    b.branch(fn.blocks[1])


@_helper("alk_decimal_places", PTR, F64, I64)
def _decimal_places(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    number, places = fn.args
    places = b.select(b.icmp_signed("<", places, ir.Constant(I64, 0)), ir.Constant(I64, 0), places)
    places = b.select(b.icmp_signed(">", places, ir.Constant(I64, 30)), ir.Constant(I64, 30), places)
    text = _malloc(rt, b, ir.Constant(I64, 400))  # the largest decimal has 309 digits, plus 30 places
    sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
    # Round the number as it is written, halves away from zero, as 'rounded' does: 2.5 -> 3, 2.675 -> 2.68, 0.125
    # -> 0.13. (printf alone rounds the nearest binary fraction, 2.67499999..., and ties to even.) Scaled up, the
    # number is written with 15 significant digits, so 267.49999999999997 reads back as 267.5, then rounded.
    scale = b.call(rt.outside_function("pow", F64, [F64, F64]), [ir.Constant(F64, 10.0), b.sitofp(places, F64)])
    scaled = b.fmul(number, scale)
    written = _malloc(rt, b, ir.Constant(I64, 400))
    b.call(sprintf, [written, rt.text("%.15g"), scaled])
    read_back = b.call(rt.outside_function("strtod", F64, [PTR, PTR]), [written, ir.Constant(PTR, None)])
    rounded = b.fdiv(b.call(rt.outside_function("round", F64, [F64]), [read_back]), scale)
    small = b.fcmp_ordered("<", b.call(rt.outside_function("fabs", F64, [F64]), [scaled]), ir.Constant(F64, 1e15))
    number = b.select(small, rounded, number)  # (past 15 digits there is nothing after the point to round)
    b.call(sprintf, [text, rt.text("%.*f"), b.trunc(places, I32), b.fadd(number, ir.Constant(F64, 0.0))])
    # minus a little that rounds to zero ('minus 0.001 with 2 decimal places') is 0.00, not -0.00
    zeros = b.call(rt.outside_function("strspn", I64, [PTR, PTR]),
                   [b.gep(text, [ir.Constant(I64, 1)], source_etype=I8), rt.text("0.")])
    rest = b.load(b.gep(text, [b.add(zeros, ir.Constant(I64, 1))], source_etype=I8), typ=I8)
    negative_zero = b.and_(b.icmp_unsigned("==", b.load(text, typ=I8), ir.Constant(I8, ord("-"))),
                           b.icmp_unsigned("==", rest, ir.Constant(I8, 0)))
    b.ret(b.select(negative_zero, b.gep(text, [ir.Constant(I64, 1)], source_etype=I8), text))


@_helper("alk_whole_places", PTR, I64, I64)
def _whole_places(rt: Runtime, fn: ir.Function) -> None:
    """A whole number with decimal places: every digit exactly, then the zeros (9223372036854775807 with 2
    decimal places is 9223372036854775807.00; through a decimal it lost its last digits)."""
    b = ir.IRBuilder(fn.append_basic_block())
    number, places = fn.args
    places = b.select(b.icmp_signed("<", places, ir.Constant(I64, 0)), ir.Constant(I64, 0), places)
    places = b.select(b.icmp_signed(">", places, ir.Constant(I64, 30)), ir.Constant(I64, 30), places)
    text = _malloc(rt, b, ir.Constant(I64, 64))
    sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
    b.call(sprintf, [text, rt.text("%lld%s%.*s"), number,
                     b.select(b.icmp_signed(">", places, ir.Constant(I64, 0)), rt.text("."), rt.text("")),
                     b.trunc(places, I32), rt.text("0" * 30)])
    b.ret(text)


def _finite(rt: Runtime, b: ir.IRBuilder, number: ir.Value) -> ir.Value:
    """Is it an ordinary number: not 'nan' (not a number), not infinity?"""
    size = b.call(rt.outside_function("fabs", F64, [F64]), [number])
    return b.fcmp_ordered("<", size, ir.Constant(F64, float("inf")))


@_helper("alk_number_in", F64, PTR)
def _number_in(rt: Runtime, fn: ir.Function) -> None:
    """The number a text holds (spaces around it are fine). If it holds anything else, fail."""
    entry, skip, check_space, after, good, bad = (fn.append_basic_block(n) for n in
        ("entry", "skip", "check_space", "after", "good", "bad"))
    text = fn.args[0]
    b = ir.IRBuilder(entry)
    end_slot = b.alloca(PTR)
    number = b.call(rt.outside_function("strtod", F64, [PTR, PTR]), [text, end_slot])
    end = b.load(end_slot, typ=PTR)
    b.cbranch(b.icmp_unsigned("==", end, text), bad, skip)
    b.position_at_end(skip)
    here = b.phi(PTR)
    here.add_incoming(end, entry)
    char = b.load(here, typ=I8)
    b.cbranch(_is_space(b, char), check_space, after)
    b.position_at_end(check_space)
    here.add_incoming(b.gep(here, [ir.Constant(I64, 1)], source_etype=I8), check_space)
    b.branch(skip)
    b.position_at_end(after)  # (and 'nan' or 'inf' aren't numbers a person means, nor one too big to hold)
    b.cbranch(b.and_(b.icmp_unsigned("==", char, ir.Constant(I8, 0)), _finite(rt, b, number)), good, bad)
    b.position_at_end(good)
    b.ret(number)
    b.position_at_end(bad)
    join = rt.helper("alk_join")
    message = b.call(join, [b.call(join, [rt.text("\""), text]), rt.text("\" isn't a number.")])
    b.call(rt.helper("alk_fail"), [message])
    b.ret(ir.Constant(F64, 0))


# --- Files -------------------------------------------------------------------------

def _fail_about(rt: Runtime, b: ir.IRBuilder, before: str, path: ir.Value, after: str) -> None:
    join = rt.helper("alk_join")
    b.call(rt.helper("alk_fail"), [b.call(join, [b.call(join, [rt.text(before), path]), rt.text(after)])])


@_helper("alk_read_file", PTR, PTR)
def _read_file(rt: Runtime, fn: ir.Function) -> None:
    """All the text in a file, without its last line ending. If it can't be read: fail."""
    entry, missing, opened = (fn.append_basic_block(n) for n in ("entry", "missing", "opened"))
    path = fn.args[0]
    b = ir.IRBuilder(entry)
    handle = b.call(rt.helper("alk_open_file"), [path, rt.text("rb")])
    b.cbranch(b.icmp_unsigned("==", handle, ir.Constant(PTR, None)), missing, opened)

    b.position_at_end(missing)
    _fail_about(rt, b, "I couldn't read the file ", path, ": it doesn't exist, or can't be opened.")
    b.ret(rt.text(""))

    b.position_at_end(opened)
    seek = rt.outside_function("_fseeki64", I32, [PTR, I64, I32])
    tell = rt.outside_function("_ftelli64", I64, [PTR])
    b.call(seek, [handle, ir.Constant(I64, 0), ir.Constant(I32, 2)])  # to the end, to learn the size
    size = b.call(tell, [handle])
    b.call(seek, [handle, ir.Constant(I64, 0), ir.Constant(I32, 0)])
    text = _malloc(rt, b, b.add(size, ir.Constant(I64, 1)))
    got = b.call(rt.outside_function("fread", I64, [PTR, I64, I64, PTR]), [text, ir.Constant(I64, 1), size, handle])
    b.call(rt.outside_function("fclose", I32, [PTR]), [handle])
    length = b.alloca(I64)
    b.store(got, length)
    for ending in (10, 13):  # drop a final \n, then a \r before it
        current = b.load(length, typ=I64)
        has = b.icmp_signed(">", current, ir.Constant(I64, 0))
        last = b.load(b.gep(text, [b.select(has, b.sub(current, ir.Constant(I64, 1)), current)], source_etype=I8), typ=I8)
        drop = b.and_(has, b.icmp_unsigned("==", last, ir.Constant(I8, ending)))
        b.store(b.select(drop, b.sub(current, ir.Constant(I64, 1)), current), length)
    b.store(ir.Constant(I8, 0), b.gep(text, [b.load(length, typ=I64)], source_etype=I8))
    b.ret(text)


@_helper("alk_write_file_now", ir.IntType(1), PTR, PTR, I64)
def _write_file(rt: Runtime, fn: ir.Function) -> None:
    """Write the text and a line ending; replace the file, or (append 1) add to its end. If it can't: fail."""
    entry, cannot, opened = (fn.append_basic_block(n) for n in ("entry", "cannot", "opened"))
    path, text, append = fn.args
    b = ir.IRBuilder(entry)
    mode = b.select(b.icmp_signed("==", append, ir.Constant(I64, 1)), rt.text("ab"), rt.text("wb"))
    handle = b.call(rt.helper("alk_open_file"), [path, mode])
    b.cbranch(b.icmp_unsigned("==", handle, ir.Constant(PTR, None)), cannot, opened)

    b.position_at_end(cannot)
    _fail_about(rt, b, "I couldn't write to the file ", path, ".")
    b.ret(ir.Constant(ir.IntType(1), 0))

    b.position_at_end(opened)
    fputs = rt.outside_function("fputs", I32, [PTR, PTR])
    b.call(fputs, [text, handle])
    b.call(fputs, [rt.text("\n"), handle])
    b.call(rt.outside_function("fclose", I32, [PTR]), [handle])
    b.ret(ir.Constant(ir.IntType(1), 1))


# --- Chance and time ---------------------------------------------------------------

@_helper("alk_random_whole", I64, I64, I64)
def _random_whole(rt: Runtime, fn: ir.Function) -> None:
    """A whole number from low to high (both can come up), from Windows' secure random numbers."""
    b = ir.IRBuilder(fn.append_basic_block())
    low, high = fn.args
    swap = b.icmp_signed(">", low, high)
    low, high = b.select(swap, high, low), b.select(swap, low, high)
    rand_s = rt.outside_function("rand_s", I32, [PTR])
    part = b.alloca(I32)
    b.call(rand_s, [part])
    upper = b.zext(b.load(part, typ=I32), I64)
    b.call(rand_s, [part])
    lower = b.zext(b.load(part, typ=I32), I64)
    chance = b.or_(b.shl(upper, ir.Constant(I64, 32)), lower)
    size = b.add(b.sub(high, low), ir.Constant(I64, 1))  # 0 only for the full range of whole numbers
    offset = b.select(b.icmp_signed("==", size, ir.Constant(I64, 0)), chance,
                      b.urem(chance, b.select(b.icmp_signed("==", size, ir.Constant(I64, 0)), ir.Constant(I64, 1), size)))
    b.ret(b.add(low, offset))


@_helper("alk_whole_part", I64, F64)
def _whole_part(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.fptosi(fn.args[0], I64))  # towards zero: the whole part of -3.5 is -3


@_helper("alk_round_places", F64, F64, I64)
def _round_places(rt: Runtime, fn: ir.Function) -> None:
    """The number rounded to that many decimal places (as a number)."""
    b = ir.IRBuilder(fn.append_basic_block())
    number, places = fn.args
    scale = b.call(rt.outside_function("pow", F64, [F64, F64]), [ir.Constant(F64, 10), b.sitofp(places, F64)])
    rounded = b.call(rt.outside_function("round", F64, [F64]), [b.fmul(number, scale)])
    b.ret(b.fdiv(rounded, scale))


# --- Dates (Howard Hinnant's day-number arithmetic) ----------------------------------

_MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                "October", "November", "December"]
_WEEKDAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _names(rt: Runtime, name: str, words: list[str]) -> ir.GlobalVariable:
    if name in rt.module.globals:
        return rt.module.globals[name]
    kind = ir.ArrayType(PTR, len(words))
    table = ir.GlobalVariable(rt.module, kind, name=name)
    table.linkage = "internal"
    table.global_constant = True
    table.initializer = ir.Constant(kind, [rt.text(w) for w in words])
    return table


def _pick_name(rt: Runtime, b: ir.IRBuilder, name: str, words: list[str], index: ir.Value) -> ir.Value:
    table = _names(rt, name, words)
    return b.load(b.gep(table, [ir.Constant(I32, 0), index], source_etype=table.value_type), typ=PTR)


def _civil(b: ir.IRBuilder, days: ir.Value) -> tuple[ir.Value, ir.Value, ir.Value]:
    """Day number -> (year, month 1-12, day 1-31)."""
    c = lambda n: ir.Constant(I64, n)
    z = b.add(days, c(719468))
    era = b.sdiv(b.select(b.icmp_signed(">=", z, c(0)), z, b.sub(z, c(146096))), c(146097))
    doe = b.sub(z, b.mul(era, c(146097)))
    yoe = b.sdiv(b.sub(b.add(b.sub(doe, b.sdiv(doe, c(1460))), b.sdiv(doe, c(36524))), b.sdiv(doe, c(146096))), c(365))
    year = b.add(yoe, b.mul(era, c(400)))
    doy = b.sub(doe, b.sub(b.add(b.mul(c(365), yoe), b.sdiv(yoe, c(4))), b.sdiv(yoe, c(100))))
    mp = b.sdiv(b.add(b.mul(c(5), doy), c(2)), c(153))
    day = b.add(b.sub(doy, b.sdiv(b.add(b.mul(c(153), mp), c(2)), c(5))), c(1))
    month = b.add(mp, b.select(b.icmp_signed("<", mp, c(10)), c(3), c(-9)))
    year = b.add(year, b.zext(b.icmp_signed("<=", month, c(2)), I64))
    return year, month, day


def _days_from_civil(b: ir.IRBuilder, year: ir.Value, month: ir.Value, day: ir.Value) -> ir.Value:
    c = lambda n: ir.Constant(I64, n)
    year = b.sub(year, b.zext(b.icmp_signed("<=", month, c(2)), I64))
    era = b.sdiv(b.select(b.icmp_signed(">=", year, c(0)), year, b.sub(year, c(399))), c(400))
    yoe = b.sub(year, b.mul(era, c(400)))
    shifted = b.add(month, b.select(b.icmp_signed(">", month, c(2)), c(-3), c(9)))
    doy = b.add(b.sdiv(b.add(b.mul(c(153), shifted), c(2)), c(5)), b.sub(day, c(1)))
    doe = b.add(b.sub(b.add(b.mul(yoe, c(365)), b.sdiv(yoe, c(4))), b.sdiv(yoe, c(100))), doy)
    return b.sub(b.add(b.mul(era, c(146097)), doe), c(719468))


def _local_time(rt: Runtime, b: ir.IRBuilder) -> list[ir.Value]:
    """Windows' SYSTEMTIME for now: year, month, day of week, day, hour, minute, second, ms (as whole numbers)."""
    parts = ir.ArrayType(ir.IntType(16), 8)
    now = b.alloca(parts)
    b.call(rt.outside_function("GetLocalTime", VOID, [PTR]), [now])
    return [b.zext(b.load(b.gep(now, [ir.Constant(I32, 0), ir.Constant(I32, i)], source_etype=parts),
                          typ=ir.IntType(16)), I64) for i in range(8)]


@_helper("alk_today", I64)
def _today(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    year, month, _, day, *_ = _local_time(rt, b)
    b.ret(_days_from_civil(b, year, month, day))


@_helper("alk_time_now", PTR)
def _time_now(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    parts = _local_time(rt, b)
    text = _malloc(rt, b, ir.Constant(I64, 8))
    sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
    b.call(sprintf, [text, rt.text("%02d:%02d"), b.trunc(parts[4], I32), b.trunc(parts[5], I32)])
    b.ret(text)


@_helper("alk_date_text", PTR, I64)
def _date_text(rt: Runtime, fn: ir.Function) -> None:
    """'15 March 2024'."""
    b = ir.IRBuilder(fn.append_basic_block())
    year, month, day = _civil(b, fn.args[0])
    name = _pick_name(rt, b, "alk.months", _MONTH_NAMES, b.sub(month, ir.Constant(I64, 1)))
    text = _malloc(rt, b, ir.Constant(I64, 48))
    sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
    b.call(sprintf, [text, rt.text("%lld %s %lld"), day, name, year])
    b.ret(text)


@_helper("alk_show_date", VOID, I64)
def _show_date(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.call(rt.outside_function("puts", I32, [PTR]), [b.call(rt.helper("alk_date_text"), [fn.args[0]])])
    b.ret_void()


def _date_part(which: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        b = ir.IRBuilder(fn.append_basic_block())
        days = fn.args[0]
        if which == "weekday":  # 1 January 1970 was a Thursday
            index = b.srem(b.add(b.srem(days, ir.Constant(I64, 7)), ir.Constant(I64, 11)), ir.Constant(I64, 7))
            b.ret(_pick_name(rt, b, "alk.weekdays", _WEEKDAY_NAMES, index))
            return
        year, month, day = _civil(b, days)
        if which == "month":
            b.ret(_pick_name(rt, b, "alk.months", _MONTH_NAMES, b.sub(month, ir.Constant(I64, 1))))
        else:
            b.ret({"year": year, "day": day}[which])
    return body


_helper("alk_date_weekday", PTR, I64)(_date_part("weekday"))
_helper("alk_date_month", PTR, I64)(_date_part("month"))
_helper("alk_date_year", I64, I64)(_date_part("year"))
_helper("alk_date_day", I64, I64)(_date_part("day"))


@_helper("alk_json_text", PTR, PTR)
def _json_text(rt: Runtime, fn: ir.Function) -> None:
    """Text as a JSON string: in quotes, with \" \\ and control characters escaped."""
    entry, loop, step, done = (fn.append_basic_block(n) for n in ("entry", "loop", "step", "done"))
    text = fn.args[0]
    b = ir.IRBuilder(entry)
    length = _strlen(rt, b, text)
    out = _malloc(rt, b, b.add(b.mul(length, ir.Constant(I64, 6)), ir.Constant(I64, 3)))  # worst case: \u00XX each
    at, put = b.alloca(I64), b.alloca(I64)
    b.store(ir.Constant(I64, 0), at)
    b.store(ir.Constant(I64, 1), put)
    b.store(ir.Constant(I8, ord('"')), out)
    b.branch(loop)
    b.position_at_end(loop)
    here = b.load(at, typ=I64)
    b.cbranch(b.icmp_signed("<", here, length), step, done)
    b.position_at_end(step)
    char = b.load(b.gep(text, [here], source_etype=I8), typ=I8)
    where = b.gep(out, [b.load(put, typ=I64)], source_etype=I8)
    sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
    special = {ord('"'): '\\"', ord("\\"): "\\\\", 10: "\\n", 13: "\\r", 9: "\\t"}
    is_control = b.icmp_unsigned("<", char, ir.Constant(I8, 32))
    escape = is_control
    for code in special:
        escape = b.or_(escape, b.icmp_unsigned("==", char, ir.Constant(I8, code)))
    plain, escaped, next_char = (fn.append_basic_block(n) for n in ("plain", "escaped", "next"))
    b.cbranch(escape, escaped, plain)
    b.position_at_end(plain)
    b.store(char, where)
    b.store(b.add(b.load(put, typ=I64), ir.Constant(I64, 1)), put)
    b.branch(next_char)
    b.position_at_end(escaped)
    chosen = rt.text("\\u%04x")
    for code, written in special.items():
        chosen = b.select(b.icmp_unsigned("==", char, ir.Constant(I8, code)), rt.text(written), chosen)
    count = b.call(sprintf, [where, chosen, b.zext(char, I32)])
    b.store(b.add(b.load(put, typ=I64), b.sext(count, I64)), put)
    b.branch(next_char)
    b.position_at_end(next_char)
    b.store(b.add(here, ir.Constant(I64, 1)), at)
    b.branch(loop)
    b.position_at_end(done)
    end = b.load(put, typ=I64)
    b.store(ir.Constant(I8, ord('"')), b.gep(out, [end], source_etype=I8))
    b.store(ir.Constant(I8, 0), b.gep(out, [b.add(end, ir.Constant(I64, 1))], source_etype=I8))
    b.ret(out)


@_helper("alk_date_json", PTR, I64)
def _date_json(rt: Runtime, fn: ir.Function) -> None:
    """A date as JSON text: "2024-03-15"."""
    b = ir.IRBuilder(fn.append_basic_block())
    year, month, day = _civil(b, fn.args[0])
    text = _malloc(rt, b, ir.Constant(I64, 32))
    sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
    b.call(sprintf, [text, rt.text('"%04lld-%02lld-%02lld"'), year, month, day])
    b.ret(text)


@_helper("alk_wait", VOID, F64)
def _wait(rt: Runtime, fn: ir.Function) -> None:
    """Wait that many seconds. Windows' Sleep takes at most about 49.7 days of milliseconds (32 bits, and its
    largest is 'forever'), so a longer wait is made of waits of up to 24 days (it returned at once)."""
    from .emit import Emit
    e = Emit(rt, fn)
    b = e.b
    seconds = fn.args[0]
    positive = b.fcmp_ordered(">", seconds, ir.Constant(F64, 0))  # (and not 'not a number')
    left = e.var(F64, b.fmul(b.select(positive, seconds, ir.Constant(F64, 0)), ir.Constant(F64, 1000)))
    _flush_all(rt, b)  # show everything so far before pausing
    most = ir.Constant(F64, 2073600000.0)  # 24 days, in milliseconds

    def wait_some():
        part = b.select(b.fcmp_ordered(">", e.get(left), most), most, e.get(left))
        b.call(rt.outside_function("Sleep", VOID, [I32]), [b.fptoui(part, I32)])
        e.set(left, b.fsub(e.get(left), part))

    e.loop(lambda: b.fcmp_ordered(">=", e.get(left), ir.Constant(F64, 1.0)), wait_some)
    e.ret()


# --- Failures --------------------------------------------------------------------

def _failure(rt: Runtime) -> tuple[ir.GlobalVariable, ir.GlobalVariable]:
    # Each thread has its own: a failure in one thread is handled (or stops the program) in that thread.
    return (rt.global_value("alk.failed", ir.IntType(1), per_thread=True),
            rt.global_value("alk.failure", PTR, per_thread=True))


@_helper("alk_fail", VOID, PTR)
def _fail(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    failed, failure = _failure(rt)
    b.store(ir.Constant(ir.IntType(1), 1), failed)
    b.store(fn.args[0], failure)
    b.ret_void()


@_helper("alk_failed", ir.IntType(1))
def _failed(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.load(_failure(rt)[0], typ=ir.IntType(1)))


@_helper("alk_failure_message", PTR)
def _failure_message(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.load(_failure(rt)[1], typ=PTR))


@_helper("alk_test_result", VOID, ir.IntType(1), PTR, PTR)
def _test_result(rt: Runtime, fn: ir.Function) -> None:
    """Count a test and show it: 'passed: Line 4: test that ...' or 'FAILED: ... (detail)'."""
    entry, good, bad, with_detail, done = (fn.append_basic_block(n) for n in ("entry", "good", "bad", "detail", "done"))
    passed, description, detail = fn.args
    b = ir.IRBuilder(entry)
    total, failed = rt.global_value("alk.tests", I64), rt.global_value("alk.failed_tests", I64)
    b.store(b.add(b.load(total, typ=I64), ir.Constant(I64, 1)), total)
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    b.cbranch(passed, good, bad)
    b.position_at_end(good)
    b.call(printf, [rt.text("passed: %s\n"), description])
    b.branch(done)
    b.position_at_end(bad)
    b.store(b.add(b.load(failed, typ=I64), ir.Constant(I64, 1)), failed)
    plain = fn.append_basic_block("plain")
    b.cbranch(b.icmp_unsigned("==", detail, ir.Constant(PTR, None)), plain, with_detail)
    b.position_at_end(plain)
    b.call(printf, [rt.text("FAILED: %s\n"), description])
    b.branch(done)
    b.position_at_end(with_detail)
    b.call(printf, [rt.text("FAILED: %s (%s)\n"), description, detail])
    b.branch(done)
    b.position_at_end(done)
    b.ret_void()


@_helper("alk_test_summary", I32)
def _test_summary(rt: Runtime, fn: ir.Function) -> None:
    """'3 tests: 2 passed, 1 failed.' The exit code is 1 if any failed."""
    b = ir.IRBuilder(fn.append_basic_block())
    total = b.load(rt.global_value("alk.tests", I64), typ=I64)
    failed = b.load(rt.global_value("alk.failed_tests", I64), typ=I64)
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    b.call(printf, [rt.text("%lld test%s: %lld passed, %lld failed.\n"), total,
                    b.select(b.icmp_signed("==", total, ir.Constant(I64, 1)), rt.text(""), rt.text("s")),
                    b.sub(total, failed), failed])
    b.ret(b.zext(b.icmp_signed(">", failed, ir.Constant(I64, 0)), I32))


@_helper("alk_clear_failure", VOID)
def _clear_failure(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.store(ir.Constant(ir.IntType(1), 0), _failure(rt)[0])
    b.ret_void()


@_helper("alk_stop_if_failed", VOID, PTR)
def _stop_if_failed(rt: Runtime, fn: ir.Function) -> None:
    """A failure nothing handled: stop, saying where (fn.args[0]) and what the failure said."""
    entry, stop, fine = (fn.append_basic_block(n) for n in ("entry", "stop", "fine"))
    b = ir.IRBuilder(entry)
    failed, failure = _failure(rt)
    b.cbranch(b.load(failed, typ=ir.IntType(1)), stop, fine)
    b.position_at_end(stop)
    if getattr(rt, "serves", False):  # (as alk_stop: while answering a request, it goes back to the website)
        _flush_all(rt, b)
        said = b.call(rt.helper("alk_join"), [fn.args[0], b.load(failure, typ=PTR)])
        b.store(ir.Constant(ir.IntType(1), 0), failed)
        b.call(rt.c_function("alkw_stopped", VOID, [PTR]), [said])
        b.store(ir.Constant(ir.IntType(1), 1), failed)
    _flush_all(rt, b)
    if getattr(rt, "recording", False):
        join = rt.helper("alk_join")
        b.call(rt.helper("alk_log"), [b.call(join, [fn.args[0], b.load(failure, typ=PTR)])])
    fprintf = rt.outside_function("fprintf", I32, [PTR, PTR], var_arg=True)
    b.call(fprintf, [_stream(rt, b, STDERR), rt.text("%s%s\n"), fn.args[0], b.load(failure, typ=PTR)])
    b.call(rt.outside_function("exit", VOID, [I32]), [ir.Constant(I32, 1)])
    b.unreachable()
    b.position_at_end(fine)
    b.ret_void()


# --- Ask ------------------------------------------------------------------------

LINE_SIZE = 4096  # the longest answer that can be typed, in bytes

# Alankar Studio sets ALANKAR_ASK_SIGNAL when it runs a program. A program that then asks writes ASK_SIGNAL (one
# control byte, ENQ) after its question, just before it waits; Studio takes the byte out of what it shows, and
# focuses and highlights its Answer box. Anywhere else nothing changes.
ASK_SIGNAL_SETTING = "ALANKAR_ASK_SIGNAL"
ASK_SIGNAL = "\x05"


@_helper("alk_read_line", PTR, PTR)
def _read_line(rt: Runtime, fn: ir.Function) -> None:
    """Show the prompt, then read one line typed by the person (without its line ending), however long. (It
    was cut at 4095 bytes, and the rest became the next answer.)"""
    from .emit import Emit
    e = Emit(rt, fn)
    b = e.b
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    b.call(printf, [rt.text("%s"), fn.args[0]])
    if rt.target != "web":   # (run by Alankar Studio: tell it the program now waits, so it can show the Answer box)
        signal = b.call(rt.outside_function("getenv", PTR, [PTR]), [rt.text(ASK_SIGNAL_SETTING)])
        with e.when(b.icmp_unsigned("!=", signal, NULL)):
            b.call(printf, [rt.text(ASK_SIGNAL)])
    _flush_all(rt, b)
    size = e.var(I64, LINE_SIZE)
    buffer = e.var(PTR, _malloc(rt, b, ir.Constant(I64, LINE_SIZE)))
    fgets = rt.outside_function("fgets", PTR, [PTR, I32, PTR])
    got = b.call(fgets, [e.get(buffer), ir.Constant(I32, LINE_SIZE), _stream(rt, b, STDIN)])
    with e.when(b.icmp_unsigned("==", got, NULL)):
        b.call(rt.helper("alk_stop"), [rt.text(
            "\nThe program asked a question, but there was no answer to read. "
            "Run it in a terminal so you can type the answer.")])
        b.unreachable()
    strlen = rt.outside_function("strlen", I64, [PTR])
    used = e.var(I64, b.call(strlen, [e.get(buffer)]))
    more = e.var(ir.IntType(1), ir.Constant(ir.IntType(1), 1))

    def line_goes_on():  # the buffer filled up before the end of the line: make it bigger, read on
        full = b.icmp_signed("==", e.get(used), b.sub(e.get(size), ir.Constant(I64, 1)))
        last = e.load(e.get(buffer), b.sub(e.get(used), ir.Constant(I64, 1)), I8)
        return b.and_(e.get(more), b.and_(full, b.icmp_unsigned("!=", last, ir.Constant(I8, 10))))

    def read_more():
        e.set(size, b.mul(e.get(size), ir.Constant(I64, 2)))
        e.set(buffer, b.call(rt.outside_function("realloc", PTR, [PTR, I64]), [e.get(buffer), e.get(size)]))
        room = b.trunc(b.sub(e.get(size), e.get(used)), I32)
        again = b.call(fgets, [e.at(e.get(buffer), e.get(used), I8), room, _stream(rt, b, STDIN)])
        e.set(more, b.icmp_unsigned("!=", again, NULL))
        e.set(used, b.call(strlen, [e.get(buffer)]))

    e.loop(line_goes_on, read_more)
    strcspn = rt.outside_function("strcspn", I64, [PTR, PTR])
    length = b.call(strcspn, [e.get(buffer), rt.text("\r\n")])
    e.store(ir.Constant(I8, 0), e.get(buffer), length, I8)
    e.ret(e.get(buffer))


@_helper("alk_read_number", F64, PTR, I64)
def _read_number(rt: Runtime, fn: ir.Function) -> None:
    """Ask until the person types a number; spaces around it are fine. A whole number with more digits than a
    decimal keeps exactly is refused, saying why: asked again, or (strict 1) the program stops."""
    entry, ask, skip, check_space, after, good, bad = (fn.append_basic_block(n) for n in
        ("entry", "ask", "skip", "check_space", "after", "good", "bad"))
    b = ir.IRBuilder(entry)
    end_slot = b.alloca(PTR, name="end")
    b.branch(ask)

    b.position_at_end(ask)
    text = b.call(rt.helper("alk_read_line"), [fn.args[0]])
    strtod = rt.outside_function("strtod", F64, [PTR, PTR])
    number = b.call(strtod, [text, end_slot])
    end = b.load(end_slot, typ=PTR)
    b.cbranch(b.icmp_unsigned("==", end, text), bad, skip)  # nothing was a number

    b.position_at_end(skip)  # step over spaces after the number
    here = b.phi(PTR)
    here.add_incoming(end, ask)
    char = b.load(here, typ=I8)
    is_space = b.or_(b.icmp_unsigned("==", char, ir.Constant(I8, ord(" "))),
                     b.icmp_unsigned("==", char, ir.Constant(I8, ord("\t"))))
    b.cbranch(is_space, check_space, after)

    b.position_at_end(check_space)
    here.add_incoming(b.gep(here, [ir.Constant(I64, 1)], source_etype=I8), check_space)
    b.branch(skip)

    b.position_at_end(after)  # anything left over means it wasn't only a number (nan and inf aren't numbers)
    b.cbranch(b.and_(b.icmp_unsigned("==", char, ir.Constant(I8, 0)), _finite(rt, b, number)), good, bad)

    b.position_at_end(good)
    from .answers import NOT_EXACT, NOT_EXACT_STRICT
    kept, changed = fn.append_basic_block("kept"), fn.append_basic_block("changed")
    b.cbranch(b.call(rt.helper("alk_decimal_keeps"), [text, number]), kept, changed)
    b.position_at_end(kept)
    b.ret(number)
    b.position_at_end(changed)
    stopping, asking = fn.append_basic_block("stopping"), fn.append_basic_block("asking")
    b.cbranch(b.icmp_signed("!=", fn.args[1], ir.Constant(I64, 0)), stopping, asking)
    b.position_at_end(stopping)
    b.call(rt.helper("alk_stop"), [rt.text(NOT_EXACT_STRICT)])
    b.unreachable()
    b.position_at_end(asking)
    b.call(rt.outside_function("puts", I32, [PTR]), [rt.text(NOT_EXACT)])
    b.branch(ask)

    b.position_at_end(bad)
    b.call(rt.outside_function("puts", I32, [PTR]), [rt.text("Please type a number, for example 42 or 3.5.")])
    b.branch(ask)


# --- Text ---------------------------------------------------------------------------

@_helper("alk_join", PTR, PTR, PTR)
def _join(rt: Runtime, fn: ir.Function) -> None:
    """New text: the first piece followed by the second."""
    b = ir.IRBuilder(fn.append_basic_block())
    strlen = rt.outside_function("strlen", I64, [PTR])
    memcpy = rt.outside_function("memcpy", PTR, [PTR, PTR, I64])
    first, second = fn.args
    n1, n2 = b.call(strlen, [first]), b.call(strlen, [second])
    joined = _malloc(rt, b, b.add(b.add(n1, n2), ir.Constant(I64, 1)))
    b.call(memcpy, [joined, first, n1])
    b.call(memcpy, [b.gep(joined, [n1], source_etype=I8), second, b.add(n2, ir.Constant(I64, 1))])
    b.ret(joined)


def _number_to_text(form: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        b = ir.IRBuilder(fn.append_basic_block())
        text = _malloc(rt, b, ir.Constant(I64, 32))  # the longest number is 24 characters
        sprintf = rt.outside_function("sprintf", I32, [PTR, PTR], var_arg=True)
        value = fn.args[0]
        if isinstance(value.type, ir.DoubleType):
            value = b.fadd(value, ir.Constant(F64, 0.0))  # minus zero is written 0
        b.call(sprintf, [text, rt.text(form), value])
        b.ret(text)
    return body


# Written exactly as 'show' writes them.
def _whole_to_text(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.call(rt.helper("alk_whole_text"), [fn.args[0]]))


_helper("alk_whole_to_text", PTR, I64)(_whole_to_text)
_helper("alk_decimal_to_text", PTR, F64)(_number_to_text("%.15g"))
