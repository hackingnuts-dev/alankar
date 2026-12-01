"""Runtime helpers for the system, number formats and other newer parts of the language.

Written with Emit (see emit.py), which gives IR variables, ifs and loops.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, F64, I32, I64, I8, PTR, VOID
from .helpers import Runtime, _helper


@_helper("alk_in_base", PTR, I64, I64)
def _in_base(rt: Runtime, fn: ir.Function) -> None:
    """A whole number written in base 2, 8 or 16 ('ff'; '-ff' for a negative number)."""
    e = Emit(rt, fn)
    number, base = fn.args
    text = e.malloc(72)
    digits = e.text("0123456789abcdef")
    negative = e.b.icmp_signed("<", number, e.c(0))
    # work with the number as unsigned and positive (minus the smallest whole number is too big otherwise)
    left = e.var(I64, e.b.select(negative, e.b.sub(e.c(0), number), number))
    at = e.var(I64, 71)
    e.store(e.c(0, I8), text, 71, I8)
    def step():
        e.add_to(at, -1)
        digit = e.b.urem(e.get(left), base)
        e.store(e.b.load(e.at(digits, digit, I8), typ=I8), text, e.get(at), I8)
        e.set(left, e.b.udiv(e.get(left), base))
    step()
    e.loop(lambda: e.b.icmp_unsigned("!=", e.get(left), e.c(0)), step)
    with e.when(negative):
        e.add_to(at, -1)
        e.store(e.c(ord("-"), I8), text, e.get(at), I8)
    e.ret(e.at(text, e.get(at), I8))


@_helper("alk_setting", PTR, PTR)
def _setting(rt: Runtime, fn: ir.Function) -> None:
    """An environment setting's text (a copy), or nothing (an empty pointer) if there is no such setting."""
    e = Emit(rt, fn)
    found = e.outside("getenv", PTR, [PTR], fn.args[0])
    with e.when(e.b.icmp_unsigned("==", found, ir.Constant(PTR, None))):
        e.ret(ir.Constant(PTR, None))
    e.ret(e.outside("_strdup", PTR, [PTR], found))
