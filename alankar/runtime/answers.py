"""Reading numbers the person types, for 'ask': whole numbers, huge whole numbers and decimals.

An asked-for number's kind comes from how the program uses it (see the Checker): a whole number unless the
program uses it with decimals (or huge numbers), or the program says which ('ask for age as a whole number').
Each reader asks again, saying why in plain English, until an answer of its kind is typed:
  * a whole number: not 2.5, and not past 9223372036854775807 (or below -9223372036854775808);
  * a huge whole number: any number of digits;
  * a decimal: any number, but a whole number with more digits than a decimal can keep exactly
    (12345678901234567891 would become 12345678901234567168) is refused; in strict mode the program stops.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, F64, I32, I64, I8, PTR
from .helpers import Runtime, _helper

NOT_WHOLE = "Please type a whole number, for example 42 (not a decimal like 2.5)."
NOT_A_NUMBER = "Please type a whole number, for example 42."
TOO_BIG = ("That number is too big for a whole number: they go up to 9223372036854775807 (and down to "
           "-9223372036854775808). Please type a smaller one.")
NOT_EXACT = ("That whole number has too many digits for a decimal to keep exactly (a decimal keeps about 15 "
             "digits, so it would be changed). Please type it with fewer digits.")
NOT_EXACT_STRICT = ("That whole number has too many digits for a decimal to keep exactly (a decimal keeps about "
                    "15 digits, so it would be changed), and strict mode never lets a number change. Ask for it "
                    "as a whole number instead.")


def _say(e: Emit, text: str) -> None:
    e.outside("puts", I32, [PTR], e.text(text))


def _is_space(e: Emit, byte) -> ir.Value:
    return e.b.or_(e.b.icmp_unsigned("==", byte, e.c(32, I8)), e.b.icmp_unsigned("==", byte, e.c(9, I8)))


def _is_digit(e: Emit, byte) -> ir.Value:
    return e.b.and_(e.b.icmp_unsigned(">=", byte, e.c(48, I8)), e.b.icmp_unsigned("<=", byte, e.c(57, I8)))


def _digits(e: Emit, text):
    """Where a whole number written in text is: (negative, first digit, how many digits, it is only that)."""
    at = e.var(I64, 0)
    e.loop(lambda: _is_space(e, e.load(text, e.get(at), I8)), lambda: e.add_to(at))
    sign = e.load(text, e.get(at), I8)
    negative = e.b.icmp_unsigned("==", sign, e.c(45, I8))
    with e.when(e.b.or_(negative, e.b.icmp_unsigned("==", sign, e.c(43, I8)))):
        e.add_to(at)
    first = e.var(I64, e.get(at))
    e.loop(lambda: _is_digit(e, e.load(text, e.get(at), I8)), lambda: e.add_to(at))
    count = e.b.sub(e.get(at), e.get(first))
    e.loop(lambda: _is_space(e, e.load(text, e.get(at), I8)), lambda: e.add_to(at))
    only = e.b.and_(e.b.icmp_signed(">", count, e.c(0)), e.b.icmp_unsigned("==", e.load(text, e.get(at), I8),
                                                                           e.c(0, I8)))
    return negative, e.get(first), count, only


def _is_a_number(e: Emit, text) -> ir.Value:
    """Does the text hold a number of any kind (2.5, 1e3), and nothing else but spaces?"""
    end = e.var(PTR, ir.Constant(PTR, None))
    number = e.outside("strtod", F64, [PTR, PTR], text, end)
    rest = e.var(PTR, e.get(end))
    e.loop(lambda: _is_space(e, e.load(e.get(rest), 0, I8)), lambda: e.set(rest, e.at(e.get(rest), 1, I8)))
    finite = e.b.fcmp_ordered("<", e.outside("fabs", F64, [F64], number), ir.Constant(F64, float("inf")))
    moved = e.b.icmp_unsigned("!=", e.get(end), text)
    ended = e.b.icmp_unsigned("==", e.load(e.get(rest), 0, I8), e.c(0, I8))
    return e.b.and_(e.b.and_(moved, ended), finite)


@_helper("alk_read_whole", I64, PTR)
def _read_whole(rt: Runtime, fn: ir.Function) -> None:
    """Ask until the person types a whole number that fits."""
    e = Emit(rt, fn)
    answer, have = e.var(I64, 0), e.var(BOOL, e.c(0, BOOL))

    def attempt():
        text = e.helper("alk_read_line", fn.args[0])
        negative, first, count, only = _digits(e, text)
        # Worked out as a negative number (which reaches one further), digit by digit, noticing overflow.
        value, too_big = e.var(I64, 0), e.var(BOOL, e.c(0, BOOL))
        with e.counting(0, count) as i:
            digit = e.b.sub(e.b.zext(e.load(text, e.b.add(first, i), I8), I64), e.c(48))
            times = e.b.smul_with_overflow(e.get(value), e.c(10))
            less = e.b.ssub_with_overflow(e.b.extract_value(times, 0), digit)
            e.set(too_big, e.b.or_(e.get(too_big), e.b.or_(e.b.extract_value(times, 1), e.b.extract_value(less, 1))))
            e.set(value, e.b.extract_value(less, 0))
        smallest = e.b.icmp_signed("==", e.get(value), e.c(-9223372036854775808))
        e.set(too_big, e.b.or_(e.get(too_big), e.b.and_(smallest, e.b.not_(negative))))
        e.choose(e.b.and_(only, e.b.not_(e.get(too_big))),
                 lambda: (e.set(answer, e.b.select(negative, e.get(value), e.b.neg(e.get(value)))),
                          e.set(have, e.c(1, BOOL))),
                 lambda: e.choose(e.b.and_(only, e.get(too_big)), lambda: _say(e, TOO_BIG),
                                  lambda: e.choose(_is_a_number(e, text), lambda: _say(e, NOT_WHOLE),
                                                   lambda: _say(e, NOT_A_NUMBER))))

    e.loop(lambda: e.b.not_(e.get(have)), attempt)
    e.ret(e.get(answer))


@_helper("alk_read_huge", PTR, PTR)
def _read_huge(rt: Runtime, fn: ir.Function) -> None:
    """Ask until the person types a whole number, of any number of digits (a huge whole number)."""
    e = Emit(rt, fn)
    answer, have = e.var(PTR, ir.Constant(PTR, None)), e.var(BOOL, e.c(0, BOOL))

    def attempt():
        text = e.helper("alk_read_line", fn.args[0])
        negative, first, count, only = _digits(e, text)

        def read():
            value = e.var(PTR, e.helper("alk_huge_from_whole", e.c(0)))
            ten = e.helper("alk_huge_from_whole", e.c(10))
            with e.counting(0, count) as i:
                digit = e.b.sub(e.b.zext(e.load(text, e.b.add(first, i), I8), I64), e.c(48))
                e.set(value, e.helper("alk_huge_plus", e.helper("alk_huge_times", e.get(value), ten),
                                      e.helper("alk_huge_from_whole", digit)))
            e.set(answer, e.b.select(negative, e.helper("alk_huge_minus", e.helper("alk_huge_from_whole", e.c(0)),
                                                         e.get(value)), e.get(value)))
            e.set(have, e.c(1, BOOL))

        e.choose(only, read, lambda: e.choose(_is_a_number(e, text), lambda: _say(e, NOT_WHOLE),
                                              lambda: _say(e, NOT_A_NUMBER)))

    e.loop(lambda: e.b.not_(e.get(have)), attempt)
    e.ret(e.get(answer))


@_helper("alk_decimal_keeps", BOOL, PTR, F64)
def _decimal_keeps(rt: Runtime, fn: ir.Function) -> None:
    """Typed text and the decimal read from it: no, if the text is a whole number with more digits than the
    decimal kept (12345678901234567891 read as 12345678901234567168)."""
    e = Emit(rt, fn)
    text, number = fn.args
    _, first, count, only = _digits(e, text)
    with e.when(e.b.or_(e.b.not_(only), e.b.fcmp_ordered("<=", e.outside("fabs", F64, [F64], number),
                                                         ir.Constant(F64, 9007199254740992.0)))):
        e.ret(e.c(1, BOOL))  # not a whole number written out, or small enough that every one is kept
    start, digits = e.var(I64, first), e.var(I64, count)
    e.loop(lambda: e.b.and_(e.b.icmp_signed(">", e.get(digits), e.c(1)),  # leading zeros don't count
                            e.b.icmp_unsigned("==", e.load(text, e.get(start), I8), e.c(48, I8))),
           lambda: (e.add_to(start), e.add_to(digits, -1)))
    kept = e.malloc(e.c(400))
    e.outside("sprintf", I32, [PTR, PTR], kept, e.text("%.0f"), e.outside("fabs", F64, [F64], number), var_arg=True)
    same_length = e.b.icmp_signed("==", e.outside("strlen", I64, [PTR], kept), e.get(digits))
    same_digits = e.b.icmp_signed("==", e.outside("strncmp", I32, [PTR, PTR, I64], kept,
                                                  e.at(text, e.get(start), I8), e.get(digits)), e.c(0, I32))
    e.ret(e.b.and_(same_length, same_digits))
