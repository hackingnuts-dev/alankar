"""Runtime helpers for huge whole numbers (2 to the power of 100 = 1267650600228229401496703205376).

A huge whole number is kept in memory as 8-byte slots: its sign (-1, 0 or 1), how many groups of digits it
has, then the groups, lowest first, each 0 to 999 999 999 (base 10^9, so it is quick to write out).
Values are never changed once made, so they are shared freely, like text.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, F64, I32, I64, I8, PTR, VOID
from .helpers import Runtime, _helper

BASE = 1_000_000_000
I128 = ir.IntType(128)


def huge_slots(number: int) -> list[int]:
    """A huge whole number written in the program, as its slots (sign, count, groups lowest first)."""
    groups, left = [], abs(number)
    while left:
        groups.append(left % BASE)
        left //= BASE
    return [(number > 0) - (number < 0), len(groups), *groups]


def _sign(e: Emit, h): return e.load(h, 0)
def _count(e: Emit, h): return e.load(h, 1)
def _group(e: Emit, h, i): return e.load(h, e.b.add(i, e.c(2)))
def _set_group(e: Emit, h, i, v): e.store(v, h, e.b.add(i, e.c(2)))


def _new(e: Emit, count, sign) -> ir.Value:
    made = e.malloc(e.b.mul(e.b.add(count, e.c(3)), e.c(8)))  # (a spare slot: 0 has no groups at all)
    e.store(sign, made, 0)
    e.store(count, made, 1)
    with e.counting(0, count) as i:
        _set_group(e, made, i, e.c(0))
    return made


def _trim(e: Emit, h) -> ir.Value:
    """Drop groups of 0 at the top; no groups left is the number 0 (sign 0)."""
    count = e.var(I64, _count(e, h))
    e.loop(lambda: e.b.and_(e.b.icmp_signed(">", e.get(count), e.c(0)),
                            e.b.icmp_signed("==", _group(e, h, e.b.sub(e.get(count), e.c(1))), e.c(0))),
           lambda: e.add_to(count, -1))
    e.store(e.get(count), h, 1)
    with e.when(e.b.icmp_signed("==", e.get(count), e.c(0))):
        e.store(e.c(0), h, 0)
    return h


@_helper("alk_huge_compare_size", I64, PTR, PTR)
def _compare_size(rt: Runtime, fn: ir.Function) -> None:
    """-1, 0 or 1: which is bigger, leaving out their signs."""
    e = Emit(rt, fn)
    a, b = fn.args
    ca, cb = _count(e, a), _count(e, b)
    with e.when(e.b.icmp_signed("!=", ca, cb)):
        e.ret(e.b.select(e.b.icmp_signed(">", ca, cb), e.c(1), e.c(-1)))
    with e.counting(e.b.sub(ca, e.c(1)), -1, step=-1) as i:
        ga, gb = _group(e, a, i), _group(e, b, i)
        with e.when(e.b.icmp_signed("!=", ga, gb)):
            e.ret(e.b.select(e.b.icmp_signed(">", ga, gb), e.c(1), e.c(-1)))
    e.ret(e.c(0))


@_helper("alk_huge_add_sizes", PTR, PTR, PTR, I64)
def _add_sizes(rt: Runtime, fn: ir.Function) -> None:
    """|a| + |b|, with this sign."""
    e = Emit(rt, fn)
    a, b, sign = fn.args
    ca, cb = _count(e, a), _count(e, b)
    longest = e.b.select(e.b.icmp_signed(">", ca, cb), ca, cb)
    made = _new(e, e.b.add(longest, e.c(1)), sign)
    carry = e.var(I64, 0)
    with e.counting(0, longest) as i:
        ga = e.b.select(e.b.icmp_signed("<", i, ca), _group(e, a, e.b.select(e.b.icmp_signed("<", i, ca), i, e.c(0))), e.c(0))
        gb = e.b.select(e.b.icmp_signed("<", i, cb), _group(e, b, e.b.select(e.b.icmp_signed("<", i, cb), i, e.c(0))), e.c(0))
        total = e.b.add(e.b.add(ga, gb), e.get(carry))
        _set_group(e, made, i, e.b.srem(total, e.c(BASE)))
        e.set(carry, e.b.sdiv(total, e.c(BASE)))
    _set_group(e, made, longest, e.get(carry))
    e.ret(_trim(e, made))


@_helper("alk_huge_take_sizes", PTR, PTR, PTR, I64)
def _take_sizes(rt: Runtime, fn: ir.Function) -> None:
    """|a| - |b| (|a| is at least |b|), with this sign."""
    e = Emit(rt, fn)
    a, b, sign = fn.args
    ca, cb = _count(e, a), _count(e, b)
    made = _new(e, ca, sign)
    borrow = e.var(I64, 0)
    with e.counting(0, ca) as i:
        gb = e.b.select(e.b.icmp_signed("<", i, cb), _group(e, b, e.b.select(e.b.icmp_signed("<", i, cb), i, e.c(0))), e.c(0))
        difference = e.b.sub(e.b.sub(_group(e, a, i), gb), e.get(borrow))
        negative = e.b.icmp_signed("<", difference, e.c(0))
        _set_group(e, made, i, e.b.select(negative, e.b.add(difference, e.c(BASE)), difference))
        e.set(borrow, e.b.zext(negative, I64))
    e.ret(_trim(e, made))


def _add(e: Emit, a, b, flip_b: bool) -> ir.Value:
    """a + b (or a - b): by the signs, add the sizes or take the smaller from the bigger."""
    sa = _sign(e, a)
    sb = _sign(e, b)
    if flip_b:
        sb = e.b.neg(sb)
    with e.when(e.b.icmp_signed("==", sb, e.c(0))):
        e.ret(a)
    with e.when(e.b.icmp_signed("==", sa, e.c(0))):
        e.ret(e.helper("alk_huge_add_sizes", b, _new(e, e.c(0), e.c(0)), sb))
    with e.when(e.b.icmp_signed("==", sa, sb)):
        e.ret(e.helper("alk_huge_add_sizes", a, b, sa))
    order = e.helper("alk_huge_compare_size", a, b)
    with e.when(e.b.icmp_signed("==", order, e.c(0))):
        e.ret(_new(e, e.c(0), e.c(0)))
    with e.when(e.b.icmp_signed(">", order, e.c(0))):
        e.ret(e.helper("alk_huge_take_sizes", a, b, sa))
    e.ret(e.helper("alk_huge_take_sizes", b, a, sb))


@_helper("alk_huge_plus", PTR, PTR, PTR)
def _huge_plus(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    _add(e, *fn.args, flip_b=False)


@_helper("alk_huge_minus", PTR, PTR, PTR)
def _huge_minus(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    _add(e, *fn.args, flip_b=True)


@_helper("alk_huge_times", PTR, PTR, PTR)
def _huge_times(rt: Runtime, fn: ir.Function) -> None:
    """Long multiplication, group by group (each product of two groups fits easily in 64 bits)."""
    e = Emit(rt, fn)
    a, b = fn.args
    ca, cb = _count(e, a), _count(e, b)
    made = _new(e, e.b.add(ca, cb), e.b.mul(_sign(e, a), _sign(e, b)))
    with e.counting(0, ca) as i:
        carry = e.var(I64, 0)
        with e.counting(0, cb) as j:
            at = e.b.add(i, j)
            total = e.b.add(e.b.add(_group(e, made, at), e.b.mul(_group(e, a, i), _group(e, b, j))), e.get(carry))
            _set_group(e, made, at, e.b.urem(total, e.c(BASE)))
            e.set(carry, e.b.udiv(total, e.c(BASE)))
        _set_group(e, made, e.b.add(i, cb), e.get(carry))
    e.ret(_trim(e, made))


@_helper("alk_huge_from_whole", PTR, I64)
def _huge_from_whole(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    number = fn.args[0]
    negative = e.b.icmp_signed("<", number, e.c(0))
    left = e.var(I64, e.b.select(negative, e.b.sub(e.c(0), number), number))  # as unsigned: even the smallest fits
    made = _new(e, e.c(3), e.b.select(negative, e.c(-1), e.c(1)))
    with e.counting(0, 3) as i:
        _set_group(e, made, i, e.b.urem(e.get(left), e.c(BASE)))
        e.set(left, e.b.udiv(e.get(left), e.c(BASE)))
    e.ret(_trim(e, made))


@_helper("alk_huge_divide", PTR, PTR, I64, PTR)
def _huge_divide(rt: Runtime, fn: ir.Function) -> None:
    """The whole part of a divided by a whole number (towards 0); the remainder goes into remainder[0]."""
    e = Emit(rt, fn)
    a, divisor, remainder_out = fn.args
    negative_d = e.b.icmp_signed("<", divisor, e.c(0))
    size = e.b.zext(e.b.select(negative_d, e.b.sub(e.c(0), divisor), divisor), I128)
    count = _count(e, a)
    made = _new(e, count, e.b.select(negative_d, e.b.neg(_sign(e, a)), _sign(e, a)))
    left = e.var(I128, 0)
    answers = e.var(ir.ArrayType(I128, 2))
    with e.counting(e.b.sub(count, e.c(1)), -1, step=-1) as i:
        current = e.b.add(e.b.mul(e.get(left), ir.Constant(I128, BASE)), e.b.zext(_group(e, a, i), I128))
        e.helper("alk_divide_128", current, size, answers)
        _set_group(e, made, i, e.b.trunc(e.load(answers, 0, I128), I64))
        e.set(left, e.load(answers, 1, I128))
    remainder = e.b.trunc(e.get(left), I64)
    e.store(e.b.select(e.b.icmp_signed("<", _sign(e, a), e.c(0)), e.b.sub(e.c(0), remainder), remainder),
            remainder_out, 0)
    e.ret(_trim(e, made))


@_helper("alk_huge_whole_divide", PTR, PTR, I64)
def _huge_whole_divide(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    spare = e.var(I64, 0)
    e.ret(e.helper("alk_huge_divide", fn.args[0], fn.args[1], spare))


@_helper("alk_huge_remainder", I64, PTR, I64)
def _huge_remainder(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    remainder = e.var(I64, 0)
    e.helper("alk_huge_divide", fn.args[0], fn.args[1], remainder)
    e.ret(e.get(remainder))


@_helper("alk_huge_power", PTR, PTR, I64)
def _huge_power(rt: Runtime, fn: ir.Function) -> None:
    """By squaring: the exponent is a whole number, 0 or more (checked by the caller)."""
    e = Emit(rt, fn)
    result = e.var(PTR, e.helper("alk_huge_from_whole", e.c(1)))
    base = e.var(PTR, fn.args[0])
    exponent = e.var(I64, fn.args[1])

    def step():
        with e.when(e.b.icmp_signed("!=", e.b.and_(e.get(exponent), e.c(1)), e.c(0))):
            e.set(result, e.helper("alk_huge_times", e.get(result), e.get(base)))
        e.set(exponent, e.b.ashr(e.get(exponent), e.c(1)))
        with e.when(e.b.icmp_signed(">", e.get(exponent), e.c(0))):
            e.set(base, e.helper("alk_huge_times", e.get(base), e.get(base)))
    e.loop(lambda: e.b.icmp_signed(">", e.get(exponent), e.c(0)), step)
    e.ret(e.get(result))


@_helper("alk_huge_compare", I64, PTR, PTR)
def _huge_compare(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    a, b = fn.args
    sa, sb = _sign(e, a), _sign(e, b)
    with e.when(e.b.icmp_signed("!=", sa, sb)):
        e.ret(e.b.select(e.b.icmp_signed(">", sa, sb), e.c(1), e.c(-1)))
    order = e.helper("alk_huge_compare_size", a, b)
    e.ret(e.b.select(e.b.icmp_signed("<", sa, e.c(0)), e.b.neg(order), order))


@_helper("alk_huge_text", PTR, PTR)
def _huge_text(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    h = fn.args[0]
    count = _count(e, h)
    with e.when(e.b.icmp_signed("==", count, e.c(0))):
        e.ret(e.text("0"))
    text = e.malloc(e.b.add(e.b.mul(count, e.c(9)), e.c(4)))
    at = e.var(I64, 0)
    sprintf = ("sprintf", I32, [PTR, PTR])
    with e.when(e.b.icmp_signed("<", _sign(e, h), e.c(0))):
        e.store(e.c(ord("-"), I8), text, 0, I8)
        e.set(at, 1)
    top = e.b.sub(count, e.c(1))
    written = e.outside(*sprintf, e.at(text, e.get(at), I8), e.text("%lld"), _group(e, h, top), var_arg=True)
    e.add_to(at, e.b.sext(written, I64))
    with e.counting(e.b.sub(count, e.c(2)), -1, step=-1) as i:
        e.outside(*sprintf, e.at(text, e.get(at), I8), e.text("%09lld"), _group(e, h, i), var_arg=True)
        e.add_to(at, 9)
    e.ret(text)


@_helper("alk_huge_show", VOID, PTR)
def _huge_show(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.helper("alk_show_text", e.helper("alk_huge_text", fn.args[0]))
    e.ret()


@_helper("alk_huge_to_double", F64, PTR)
def _huge_to_double(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    h = fn.args[0]
    total = e.var(F64, ir.Constant(F64, 0.0))
    with e.counting(e.b.sub(_count(e, h), e.c(1)), -1, step=-1) as i:
        e.set(total, e.b.fadd(e.b.fmul(e.get(total), ir.Constant(F64, float(BASE))), e.b.sitofp(_group(e, h, i), F64)))
    e.ret(e.b.fmul(e.get(total), e.b.sitofp(_sign(e, h), F64)))


@_helper("alk_huge_abs", PTR, PTR)
def _huge_abs(rt: Runtime, fn: ir.Function) -> None:
    """The absolute value: the same groups with a sign that isn't negative (values are never changed, so a copy)."""
    e = Emit(rt, fn)
    h = fn.args[0]
    made = _new(e, _count(e, h), e.b.select(e.b.icmp_signed("<", _sign(e, h), e.c(0)), e.c(1), _sign(e, h)))
    with e.counting(0, _count(e, h)) as i:
        _set_group(e, made, i, _group(e, h, i))
    e.ret(made)
