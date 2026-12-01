"""Runtime helpers for exact decimals ('use exact decimals').

An exact decimal is kept in 8 bytes: its digits as a whole number (the coefficient, up to about 17 digits),
shifted left by 5 bits, and in the low 5 bits how many of those digits come after the point (its scale):
0.30 is 30 with scale 2, so it shows as 0.30, and 0.10 times 3 is exactly 0.30. Maths is done in 128 bits,
so nothing is lost on the way. Division follows Python's Decimal: the exact answer with the fewest places
after the point (at least as many as the first number has, less the second's); an answer that never ends is
rounded (halves to even) to as many places as fit.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, F64, I32, I64, I8, PTR, VOID
from .helpers import Runtime, _helper

I128 = ir.IntType(128)
MAX_SCALE = 18
COEFFICIENT_LIMIT = 1 << 58  # the coefficient must fit in the 59 bits left
TOO_MANY_DIGITS = ("This number has too many digits for an exact decimal: they can have about 17 digits in all, "
                   "and up to 18 after the point.")


def _where(e: Emit, message: str) -> ir.Value:
    """The message after the line being worked on ('Line 4: 'show x times x'. '), which exact-decimal programs
    keep up to date (see ExactWhere)."""
    where = e.b.load(e.rt.global_value("alk_exact_where", PTR), typ=PTR)
    known = e.b.icmp_unsigned("!=", where, ir.Constant(PTR, None))
    return e.b.select(known, e.helper("alk_join", e.b.select(known, where, e.text("")), e.text(message)),
                      e.text(message))


def pack_constant(value) -> int:
    """An exact decimal written in the program (a Python Decimal, int or float), as its 8 bytes."""
    from decimal import Decimal, ROUND_HALF_EVEN
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # a whole number made a decimal has no places after the point
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    scale = max(0, -number.as_tuple().exponent)
    while True:
        coefficient = int(number.scaleb(scale))
        if scale <= MAX_SCALE and -COEFFICIENT_LIMIT <= coefficient < COEFFICIENT_LIMIT:
            return (coefficient << 5) | scale if coefficient >= 0 else ((coefficient << 5) | scale)
        if scale == 0:
            raise OverflowError(TOO_MANY_DIGITS)
        scale -= 1
        number = number.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_EVEN)


@_helper("alk_divide_128", VOID, I128, I128, PTR)
def _divide_128(rt: Runtime, fn: ir.Function) -> None:
    """Divide two 128-bit whole numbers (towards 0, as C does): quotient and remainder into answers[0] and [1].
    Written out (long division, one bit at a time) because the linker has no 128-bit division of its own."""
    e = Emit(rt, fn)
    numerator, denominator, answers = fn.args
    zero = ir.Constant(I128, 0)
    negative_n = e.b.icmp_signed("<", numerator, zero)
    negative_d = e.b.icmp_signed("<", denominator, zero)
    n = e.b.select(negative_n, e.b.neg(numerator), numerator)
    d = e.b.select(negative_d, e.b.neg(denominator), denominator)
    quotient, remainder = e.var(I128, 0), e.var(I128, 0)
    with e.counting(127, -1, step=-1) as bit:
        wide_bit = e.b.zext(bit, I128)
        e.set(remainder, e.b.or_(e.b.shl(e.get(remainder), ir.Constant(I128, 1)),
                                 e.b.and_(e.b.lshr(n, wide_bit), ir.Constant(I128, 1))))
        with e.when(e.b.icmp_unsigned(">=", e.get(remainder), d)):
            e.set(remainder, e.b.sub(e.get(remainder), d))
            e.set(quotient, e.b.or_(e.get(quotient), e.b.shl(ir.Constant(I128, 1), wide_bit)))
    q, r = e.get(quotient), e.get(remainder)
    e.store(e.b.select(e.b.xor(negative_n, negative_d), e.b.neg(q), q), answers, 0, I128)
    e.store(e.b.select(negative_n, e.b.neg(r), r), answers, 1, I128)
    e.ret()


def _divmod(e: Emit, numerator: ir.Value, denominator: ir.Value) -> tuple[ir.Value, ir.Value]:
    answers = e.var(ir.ArrayType(I128, 2))
    e.helper("alk_divide_128", numerator, denominator, answers)
    return e.load(answers, 0, I128), e.load(answers, 1, I128)


def _unpack(e: Emit, packed: ir.Value) -> tuple[ir.Value, ir.Value]:
    return e.b.ashr(packed, e.c(5)), e.b.and_(packed, e.c(31))


def _ten_to(e: Emit, power: ir.Value) -> ir.Value:
    """10 to the power (0 to 38), as a 128-bit number."""
    result = e.var(I128, 1)
    with e.counting(0, power):
        e.set(result, e.b.mul(e.get(result), ir.Constant(I128, 10)))
    return e.get(result)


def _fits(e: Emit, coefficient: ir.Value) -> ir.Value:
    return e.b.and_(e.b.icmp_signed(">=", coefficient, ir.Constant(I128, -COEFFICIENT_LIMIT)),
                    e.b.icmp_signed("<", coefficient, ir.Constant(I128, COEFFICIENT_LIMIT)))


def _rounded_tenth(e: Emit, coefficient: ir.Value) -> ir.Value:
    """coefficient divided by 10, rounded to the nearest (halves to the even one, as Python's Decimal does)."""
    ten, zero = ir.Constant(I128, 10), ir.Constant(I128, 0)
    quotient, remainder = _divmod(e, coefficient, ten)
    size = e.b.select(e.b.icmp_signed("<", remainder, zero), e.b.neg(remainder), remainder)
    odd = e.b.icmp_signed("!=", e.b.and_(quotient, ir.Constant(I128, 1)), zero)
    up = e.b.or_(e.b.icmp_signed(">", size, ir.Constant(I128, 5)),
                 e.b.and_(e.b.icmp_signed("==", size, ir.Constant(I128, 5)), odd))
    sign = e.b.select(e.b.icmp_signed("<", coefficient, zero), ir.Constant(I128, -1), ir.Constant(I128, 1))
    return e.b.select(up, e.b.add(quotient, sign), quotient)


def _pack(e: Emit, coefficient: ir.Value, scale: ir.Value) -> ir.Value:
    """Keep a 128-bit coefficient and its scale in 8 bytes, rounding away digits after the point if there are
    too many; too big even then: stop."""
    c, s = e.var(I128, coefficient), e.var(I64, scale)

    def round_one():
        e.set(c, _rounded_tenth(e, e.get(c)))
        e.add_to(s, -1)
    e.loop(lambda: e.b.and_(e.b.icmp_signed(">", e.get(s), e.c(0)), e.b.or_(
        e.b.icmp_signed(">", e.get(s), e.c(MAX_SCALE)), e.b.not_(_fits(e, e.get(c))))), round_one)
    with e.when(e.b.not_(_fits(e, e.get(c)))):
        e.stop(_where(e, TOO_MANY_DIGITS))
    return e.b.or_(e.b.shl(e.b.trunc(e.get(c), I64), e.c(5)), e.get(s))


def _aligned(e: Emit, a: ir.Value, b: ir.Value):
    """Both coefficients at the larger scale (128 bits), and that scale."""
    (ca, sa), (cb, sb) = _unpack(e, a), _unpack(e, b)
    scale = e.b.select(e.b.icmp_signed(">", sa, sb), sa, sb)
    wide_a = e.b.mul(e.b.sext(ca, I128), _ten_to(e, e.b.sub(scale, sa)))
    wide_b = e.b.mul(e.b.sext(cb, I128), _ten_to(e, e.b.sub(scale, sb)))
    return wide_a, wide_b, scale


def _exact_maths(op: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        e = Emit(rt, fn)
        a, b = fn.args
        if op == "times":
            (ca, sa), (cb, sb) = _unpack(e, a), _unpack(e, b)
            e.ret(_pack(e, e.b.mul(e.b.sext(ca, I128), e.b.sext(cb, I128)), e.b.add(sa, sb)))
            return
        wide_a, wide_b, scale = _aligned(e, a, b)
        result = {"plus": e.b.add, "minus": e.b.sub, "remainder": lambda x, y: _divmod(e, x, y)[1]}[op](wide_a, wide_b)
        e.ret(_pack(e, result, scale))
    return body


for _op in ("plus", "minus", "times", "remainder"):
    _helper(f"alk_exact_{_op}", I64, I64, I64)(_exact_maths(_op))


@_helper("alk_exact_divide", I64, I64, I64)
def _exact_divide(rt: Runtime, fn: ir.Function) -> None:
    """The caller has already made sure the second number isn't 0."""
    e = Emit(rt, fn)
    (ca, sa), (cb, sb) = _unpack(e, fn.args[0]), _unpack(e, fn.args[1])
    start = e.b.select(e.b.icmp_signed(">", sa, sb), e.b.sub(sa, sb), e.c(0))
    denominator = e.b.sext(cb, I128)
    best_q, best_r, best_k = e.var(I128, 0), e.var(I128, 0), e.var(I64, -1)
    k, going = e.var(I64, start), e.var(BOOL, 1)

    def attempt():
        power = e.b.sub(e.b.add(e.get(k), sb), sa)
        product = e.b.smul_with_overflow(e.b.sext(ca, I128), _ten_to(e, power))
        numerator = e.b.extract_value(product, 0)
        quotient, remainder = _divmod(e, numerator, denominator)
        too_big = e.b.or_(e.b.extract_value(product, 1), e.b.not_(_fits(e, quotient)))
        with e.when(too_big):
            e.set(going, 0)
        with e.when(e.b.not_(too_big)):
            with e.when(e.b.icmp_signed("==", remainder, ir.Constant(I128, 0))):
                e.ret(_pack(e, quotient, e.get(k)))
            e.set(best_q, quotient)
            e.set(best_r, remainder)
            e.set(best_k, e.get(k))
            e.add_to(k)
    e.loop(lambda: e.b.and_(e.get(going), e.b.icmp_signed("<=", e.get(k), e.c(MAX_SCALE))), attempt)
    with e.when(e.b.icmp_signed("<", e.get(best_k), e.c(0))):
        e.stop(_where(e, TOO_MANY_DIGITS))
    zero = ir.Constant(I128, 0)
    magnitude = lambda x: e.b.select(e.b.icmp_signed("<", x, zero), e.b.neg(x), x)
    twice = e.b.mul(magnitude(e.get(best_r)), ir.Constant(I128, 2))
    q = e.get(best_q)
    odd = e.b.icmp_signed("!=", e.b.and_(q, ir.Constant(I128, 1)), zero)
    up = e.b.or_(e.b.icmp_signed(">", twice, magnitude(denominator)),
                 e.b.and_(e.b.icmp_signed("==", twice, magnitude(denominator)), odd))
    negative = e.b.xor(e.b.icmp_signed("<", e.b.sext(ca, I128), zero), e.b.icmp_signed("<", denominator, zero))
    step = e.b.select(negative, ir.Constant(I128, -1), ir.Constant(I128, 1))
    e.ret(_pack(e, e.b.select(up, e.b.add(q, step), q), e.get(best_k)))


@_helper("alk_exact_compare", I64, I64, I64)
def _exact_compare(rt: Runtime, fn: ir.Function) -> None:
    """-1, 0 or 1: 0.10 and 0.1 are the same number."""
    e = Emit(rt, fn)
    wide_a, wide_b, _ = _aligned(e, *fn.args)
    less = e.b.zext(e.b.icmp_signed("<", wide_a, wide_b), I64)
    more = e.b.zext(e.b.icmp_signed(">", wide_a, wide_b), I64)
    e.ret(e.b.sub(more, less))


@_helper("alk_exact_negate", I64, I64)
def _exact_negate(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    c, s = _unpack(e, fn.args[0])
    e.ret(_pack(e, e.b.neg(e.b.sext(c, I128)), s))


@_helper("alk_exact_abs", I64, I64)
def _exact_abs(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    c, s = _unpack(e, fn.args[0])
    wide = e.b.sext(c, I128)
    e.ret(_pack(e, e.b.select(e.b.icmp_signed("<", wide, ir.Constant(I128, 0)), e.b.neg(wide), wide), s))


@_helper("alk_exact_is_zero", BOOL, I64)
def _exact_is_zero(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(e.b.icmp_signed("==", _unpack(e, fn.args[0])[0], e.c(0)))


@_helper("alk_exact_from_whole", I64, I64)
def _exact_from_whole(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(_pack(e, e.b.sext(fn.args[0], I128), e.c(0)))


@_helper("alk_exact_to_whole", I64, I64)
def _exact_to_whole(rt: Runtime, fn: ir.Function) -> None:
    """The whole part (towards 0)."""
    e = Emit(rt, fn)
    c, s = _unpack(e, fn.args[0])
    e.ret(e.b.trunc(_divmod(e, e.b.sext(c, I128), _ten_to(e, s))[0], I64))


@_helper("alk_exact_is_whole", BOOL, I64)
def _exact_is_whole(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    c, s = _unpack(e, fn.args[0])
    e.ret(e.b.icmp_signed("==", _divmod(e, e.b.sext(c, I128), _ten_to(e, s))[1], ir.Constant(I128, 0)))


@_helper("alk_exact_to_double", F64, I64)
def _exact_to_double(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    c, s = _unpack(e, fn.args[0])
    power = e.outside("pow", F64, [F64, F64], ir.Constant(F64, 10.0), e.b.sitofp(s, F64))
    e.ret(e.b.fdiv(e.b.sitofp(c, F64), power))


@_helper("alk_exact_from_text", I64, PTR)
def _exact_from_text(rt: Runtime, fn: ir.Function) -> None:
    """'-12.50', or '1e-05' (as %.15g writes small numbers) -> an exact decimal."""
    e = Emit(rt, fn)
    text = fn.args[0]
    at, coefficient, scale = e.var(I64, 0), e.var(I128, 0), e.var(I64, 0)
    negative, after_point, digits = e.var(BOOL, 0), e.var(BOOL, 0), e.var(I64, 0)
    byte = lambda: e.load(text, e.get(at), I8)
    with e.when(e.b.icmp_unsigned("==", byte(), e.c(ord("-"), I8))):
        e.set(negative, 1)
        e.add_to(at)

    def read_one():
        ch = byte()
        is_digit = e.b.and_(e.b.icmp_unsigned(">=", ch, e.c(ord("0"), I8)),
                            e.b.icmp_unsigned("<=", ch, e.c(ord("9"), I8)))

        def digit():
            value = e.b.zext(e.b.sub(ch, e.c(ord("0"), I8)), I128)
            e.set(coefficient, e.b.add(e.b.mul(e.get(coefficient), ir.Constant(I128, 10)), value))
            e.add_to(digits)
            with e.when(e.get(after_point)):
                e.add_to(scale)
        e.choose(is_digit, digit, lambda: e.set(after_point, 1))
        e.add_to(at)
    more = lambda: e.b.and_(e.b.and_(e.b.icmp_unsigned("!=", byte(), e.c(0, I8)),
                                     e.b.icmp_unsigned("!=", byte(), e.c(ord("e"), I8))),
                            e.b.icmp_signed("<", e.get(digits), e.c(36)))
    e.loop(more, read_one)
    with e.when(e.b.icmp_unsigned("==", byte(), e.c(ord("e"), I8))):  # 1e-05: move the point
        exponent = e.outside("atoi", I32, [PTR], e.at(text, e.b.add(e.get(at), e.c(1)), I8))
        e.set(scale, e.b.sub(e.get(scale), e.b.sext(exponent, I64)))
    with e.when(e.b.icmp_signed("<", e.get(scale), e.c(0))):
        e.set(coefficient, e.b.mul(e.get(coefficient), _ten_to(e, e.b.neg(e.get(scale)))))
        e.set(scale, 0)
    value = e.b.select(e.get(negative), e.b.neg(e.get(coefficient)), e.get(coefficient))
    e.ret(_pack(e, value, e.get(scale)))


@_helper("alk_exact_from_double", I64, F64)
def _exact_from_double(rt: Runtime, fn: ir.Function) -> None:
    """A decimal worked out the usual way (a square root, a time), as an exact decimal of its 15 digits."""
    e = Emit(rt, fn)
    number = fn.args[0]
    finite = e.b.fcmp_ordered("<", e.outside("fabs", F64, [F64], number), ir.Constant(F64, 1e300))
    with e.when(e.b.not_(finite)):
        e.stop(_where(e, "This answer isn't a number an exact decimal can hold."))
    e.ret(e.helper("alk_exact_from_text", e.format("%.15g", number, size=40)))


@_helper("alk_exact_text", PTR, I64)
def _exact_text(rt: Runtime, fn: ir.Function) -> None:
    """0.30, -2.5, 120: as many places after the point as it keeps."""
    e = Emit(rt, fn)
    c, s = _unpack(e, fn.args[0])
    negative = e.b.icmp_signed("<", c, e.c(0))
    digits = e.format("%lld", e.b.select(negative, e.b.neg(c), c), size=24)
    length = e.outside("strlen", I64, [PTR], digits)
    text = e.malloc(48)
    at = e.var(I64, 0)

    def put(byte):
        e.store(byte, text, e.get(at), I8)
        e.add_to(at)
    with e.when(negative):
        put(e.c(ord("-"), I8))
    with e.when(e.b.icmp_signed("<=", length, s)):  # 0.05: a 0 before the point, and 0s after it
        put(e.c(ord("0"), I8))
        put(e.c(ord("."), I8))
        with e.counting(0, e.b.sub(s, length)):
            put(e.c(ord("0"), I8))
        with e.counting(0, length) as i:
            put(e.load(digits, i, I8))
        e.store(e.c(0, I8), text, e.get(at), I8)
        e.ret(text)
    point = e.b.sub(length, s)
    with e.counting(0, length) as i:
        with e.when(e.b.and_(e.b.icmp_signed("==", i, point), e.b.icmp_signed(">", s, e.c(0)))):
            put(e.c(ord("."), I8))
        put(e.load(digits, i, I8))
    e.store(e.c(0, I8), text, e.get(at), I8)
    e.ret(text)


@_helper("alk_exact_show", VOID, I64)
def _exact_show(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.helper("alk_show_text", e.helper("alk_exact_text", fn.args[0]))
    e.ret()


@_helper("alk_list_to_exact", PTR, PTR)
def _list_to_exact(rt: Runtime, fn: ir.Function) -> None:
    """A new list with every whole number made an exact decimal."""
    e = Emit(rt, fn)
    length = e.helper("alk_list_length", fn.args[0])
    made = e.helper("alk_list_new", length)
    with e.counting(0, length) as i:
        whole = e.helper("alk_list_get", fn.args[0], e.b.add(i, e.c(1)), e.text(""))
        e.helper("alk_list_push", made, e.helper("alk_exact_from_whole", whole))
    e.ret(made)
