"""A small structured layer over LLVM's IR builder, for writing the bigger runtime helpers.

LLVM IR has only blocks and jumps. Helpers such as huge-number maths or reading a web page are far easier
to read (and to get right) written with variables, ifs and loops:

    e = Emit(rt, fn)
    total = e.var(I64, 0)
    with e.counting(0, length) as i:
        e.set(total, e.b.add(e.get(total), i))
    e.ret(e.get(total))
"""

from __future__ import annotations

from contextlib import contextmanager

from llvmlite import ir

from .helpers import F64, I32, I64, I8, PTR, VOID, Runtime

BOOL = ir.IntType(1)


class Emit:
    def __init__(self, rt: Runtime, fn: ir.Function):
        self.rt, self.fn = rt, fn
        entry = fn.append_basic_block("entry")
        self._vars = ir.IRBuilder(entry)
        body = fn.append_basic_block("body")
        self._vars.branch(body)
        self._vars.position_before(entry.terminator)
        self.b = ir.IRBuilder(body)

    # --- values ---------------------------------------------------------------
    @staticmethod
    def c(value, kind: ir.Type = I64) -> ir.Constant:
        return ir.Constant(kind, value)

    def var(self, kind: ir.Type, start=None) -> ir.AllocaInstr:
        """A variable (a slot in memory LLVM turns into a register), optionally with a first value."""
        slot = self._vars.alloca(kind)
        if start is not None:
            self.set(slot, start if isinstance(start, ir.Value) else ir.Constant(kind, start))
        return slot

    def get(self, slot: ir.AllocaInstr) -> ir.Value:
        return self.b.load(slot, typ=slot.allocated_type)

    def set(self, slot: ir.AllocaInstr, value) -> None:
        if not isinstance(value, ir.Value):
            value = ir.Constant(slot.allocated_type, value)
        self.b.store(value, slot)

    def add_to(self, slot: ir.AllocaInstr, amount=1) -> None:
        self.set(slot, self.b.add(self.get(slot), amount if isinstance(amount, ir.Value) else self.c(amount)))

    # --- memory -----------------------------------------------------------------
    def at(self, memory: ir.Value, index, kind: ir.Type = I64) -> ir.Value:
        """The address of item `index` of memory holding items of this kind."""
        index = index if isinstance(index, ir.Value) else self.c(index)
        return self.b.gep(memory, [index], source_etype=kind)

    def load(self, memory: ir.Value, index=0, kind: ir.Type = I64) -> ir.Value:
        return self.b.load(self.at(memory, index, kind), typ=kind)

    def store(self, value, memory: ir.Value, index=0, kind: ir.Type = I64) -> None:
        if not isinstance(value, ir.Value):
            value = ir.Constant(kind, value)
        self.b.store(value, self.at(memory, index, kind))

    def malloc(self, size) -> ir.Value:
        size = size if isinstance(size, ir.Value) else self.c(size)
        return self.b.call(self.rt.outside_function("malloc", PTR, [I64]), [size])

    # --- calls ------------------------------------------------------------------
    def helper(self, name: str, *args: ir.Value) -> ir.Value:
        return self.b.call(self.rt.helper(name), list(args))

    def outside(self, name: str, returns: ir.Type, params: list[ir.Type], *args, var_arg: bool = False) -> ir.Value:
        return self.b.call(self.rt.outside_function(name, returns, params, var_arg=var_arg), list(args))

    def text(self, value: str) -> ir.Value:
        return self.rt.text(value)

    # --- control ----------------------------------------------------------------
    def _carry_on(self, block: ir.Block) -> None:
        if not self.b.block.is_terminated:
            self.b.branch(block)

    @contextmanager
    def when(self, condition: ir.Value):
        """if condition: (the steps inside the with)"""
        then, done = self.fn.append_basic_block("then"), self.fn.append_basic_block("endif")
        self.b.cbranch(condition, then, done)
        self.b.position_at_end(then)
        yield
        self._carry_on(done)
        self.b.position_at_end(done)

    def choose(self, condition: ir.Value, when_yes, when_no) -> None:
        """if condition: when_yes() otherwise: when_no()"""
        yes, no, done = (self.fn.append_basic_block(n) for n in ("yes", "no", "endchoose"))
        self.b.cbranch(condition, yes, no)
        for block, steps in ((yes, when_yes), (no, when_no)):
            self.b.position_at_end(block)
            steps()
            self._carry_on(done)
        self.b.position_at_end(done)

    def loop(self, condition, body) -> None:
        """while condition(): body() -- condition is a function, worked out before each time round."""
        top, inside, done = (self.fn.append_basic_block(n) for n in ("while", "do", "endwhile"))
        self.b.branch(top)
        self.b.position_at_end(top)
        self.b.cbranch(condition(), inside, done)
        self.b.position_at_end(inside)
        self._leave = done
        body()
        self._carry_on(top)
        self.b.position_at_end(done)

    @contextmanager
    def counting(self, start, end, step: int = 1):
        """for i from start while i < end (or i > end when step is negative), by step."""
        counter = self.var(I64, start if isinstance(start, ir.Value) else self.c(start))
        end = end if isinstance(end, ir.Value) else self.c(end)
        top, inside, done = (self.fn.append_basic_block(n) for n in ("for", "each", "endfor"))
        self.b.branch(top)
        self.b.position_at_end(top)
        going = self.b.icmp_signed("<" if step > 0 else ">", self.get(counter), end)
        self.b.cbranch(going, inside, done)
        self.b.position_at_end(inside)
        yield self.get(counter)
        if not self.b.block.is_terminated:
            self.add_to(counter, step)
            self.b.branch(top)
        self.b.position_at_end(done)

    def ret(self, value: ir.Value | None = None) -> None:
        if value is None:
            self.b.ret_void()
        else:
            self.b.ret(value)

    def finish(self) -> None:
        """End the function if its last block is still open (a helper that gives nothing back)."""
        if not self.b.block.is_terminated:
            if isinstance(self.fn.function_type.return_type, ir.VoidType):
                self.b.ret_void()
            else:
                self.b.unreachable()

    # --- failures and stops -----------------------------------------------------
    def fail(self, message: ir.Value) -> None:
        """Say the helper failed (see 'try to'); the caller checks and goes where a failure should go."""
        self.helper("alk_fail", message)

    def stop(self, message: ir.Value) -> None:
        self.helper("alk_stop", message)
        self.b.unreachable()

    def format(self, form: str, *values: ir.Value, size: int = 512) -> ir.Value:
        """New text made with sprintf (form is a printf form; the result must fit in `size` bytes)."""
        made = self.malloc(size)
        self.outside("sprintf", I32, [PTR, PTR], made, self.text(form), *values, var_arg=True)
        return made


__all__ = ["Emit", "BOOL", "I8", "I32", "I64", "F64", "PTR", "VOID"]
