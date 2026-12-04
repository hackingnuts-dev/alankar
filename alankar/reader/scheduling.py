"""Reading the time and scheduling pillar's values, blocks and sentences (alankar/bridges/scheduling/pillar.py).

Blocks (patterns/core.patterns: 'scheduling'), each run after the program's other steps, at its times:

    every day at 9am:                     every Monday at 6pm:          every weekday at 8:30am:
    every Saturday and Sunday at 10am:    on the third Monday of each month at 10am:   (first ... fourth, last)
    on the 15th of each month at 9am:     on 25 December 2026 at 8am:   in 10 minutes:   (seconds, hours)

  and any of those (but 'every 5 seconds') with ', even after a restart' before the colon: kept in Windows Task
  Scheduler, so it happens even when the program isn't running.

A time of day: 9am, 9:30pm, 21:30, noon, midnight, or a value holding text like "9:30pm".

Before a value:

    the third Monday of the month of d                       (first ... fifth, last; 3rd)
    the appointments in the calendar F                       ... from d1 to d2
    an appointment "Dentist" on d at 9:30am for 1 hour       (for 30 minutes, for 2 days; no time: all day;
                                                             ', at the place "Clinic"', ', with the notes "..."',
                                                             ', every week' and the other ways it repeats)

Sentences: show a notification X (titled T); cancel this program's schedules."""

from __future__ import annotations

from ..errors import AlankarError
from .lexer import SourceLine, Token, TokenKind
from .tree import NumberLiteral, Schedule, Teach, TextLiteral, TimeStep, TimeValue

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}
UNITS = {"millisecond": 1, "milliseconds": 1, "second": 1000, "seconds": 1000, "minute": 60_000, "minutes": 60_000, "hour": 3_600_000,
         "hours": 3_600_000}
KINDS = {"every": 1, "daily": 2, "weekly": 3, "monthly nth": 4, "monthly day": 5, "once in": 6, "once on": 7}


def _words(tokens: list[Token]) -> list[str]:
    return [t.value if t.kind is TokenKind.WORD else str(t.value) if t.kind is TokenKind.NUMBER else t.text
            for t in tokens]


def _span(tokens: list[Token]) -> tuple[int, int]:
    return tokens[0].span[0], tokens[-1].span[1]


def _number(line: SourceLine, value: int, tokens: list[Token]) -> NumberLiteral:
    return NumberLiteral(line, value, span=_span(tokens))


def _stuck(line: SourceLine, tokens: list[Token], what: str, fix: str) -> AlankarError:
    return AlankarError(f"'{line.text_at(_span(tokens))}' isn't {what}.", at=line, fix=fix, span=_span(tokens))


def time_of_day(tokens: list[Token], line: SourceLine):
    """9am, 9:30pm, 21:30, noon, midnight: minutes since midnight (a NumberLiteral); or a value holding text, which
    the program works out when it runs."""
    from .values import read_value
    words = _words(tokens)
    kinds = [t.kind for t in tokens]
    if words in (["noon"], ["midday"]):
        return _number(line, 12 * 60, tokens)
    if words == ["midnight"]:
        return _number(line, 0, tokens)
    if kinds and kinds[0] is TokenKind.NUMBER:
        hours, minutes, rest = tokens[0].value, 0, tokens[1:]
        if not rest or (rest[0].kind is TokenKind.WORD and rest[0].value == "o'clock"):
            raise _stuck(line, tokens, "a time of day on its own", f"It could be morning or evening: write "
                         f"{hours}am or {hours}pm, or {hours:02}:00 for the 24-hour clock." if isinstance(hours, int)
                         else "Write it like 9am, 9:30pm, 21:30 or noon.")
        if len(rest) >= 2 and rest[0].kind is TokenKind.COLON and rest[1].kind is TokenKind.NUMBER:
            if len(rest[1].text) != 2:
                raise _stuck(line, tokens, "a time of day", "Write the minutes with two digits: 9:05am, 21:30.")
            minutes, rest = rest[1].value, rest[2:]
        half = [t.value for t in rest if t.kind is TokenKind.WORD]
        if [t for t in rest if t.kind is not TokenKind.WORD] or half not in ([], ["am"], ["pm"], ["o'clock"]):
            raise _stuck(line, tokens, "a time of day", "Write it like 9am, 9:30pm, 21:30 or noon.")
        if not isinstance(hours, int) or not isinstance(minutes, int) or not 0 <= minutes <= 59:
            raise _stuck(line, tokens, "a time of day", "Write it like 9am, 9:30pm, 21:30 or noon.")
        if half in (["am"], ["pm"]):
            if not 1 <= hours <= 12:
                raise _stuck(line, tokens, "a time of day", "With am or pm, the hour goes from 1 to 12.")
            hours = hours % 12 + (12 if half == ["pm"] else 0)
        elif not 0 <= hours <= 23:
            raise _stuck(line, tokens, "a time of day", "Hours go from 0 to 23 (or write 9pm).")
        return _number(line, hours * 60 + minutes, tokens)
    value = read_value(tokens, line)
    return TimeValue(line, "time of day", [value], span=value.span)


def _weekdays(tokens: list[Token], line: SourceLine) -> int:
    """monday; weekday; saturday and sunday; monday, wednesday and friday: the days, as bits (bit 0: Monday)."""
    words = [w for w in _words(tokens) if w not in ("and", ",")]
    if words in (["weekday"], ["working", "day"]):
        return 0x1F
    if words in (["weekend", "day"], ["weekend"]):
        return 0x60
    mask = 0
    for word in words:
        if word not in WEEKDAYS:
            raise _stuck(line, tokens, "a day of the week", "Write a day (every Monday at 6pm), 'every weekday', or "
                                                            "days with 'and' (every Saturday and Sunday at 10am).")
        mask |= 1 << WEEKDAYS.index(word)
    return mask


def _ordinal(tokens: list[Token]) -> int | None:
    """third; 3rd: 3 (last: -1)."""
    words = _words(tokens)
    if len(words) == 1 and words[0] in ORDINALS:
        return ORDINALS[words[0]]
    if len(tokens) == 2 and tokens[0].kind is TokenKind.NUMBER and words[1] in ("st", "nd", "rd", "th"):
        return tokens[0].value
    return None


def build_schedule(line: SourceLine, captured, patterns) -> Schedule:
    from .values import read_value
    words = [t.value for t in line.tokens if t.kind is TokenKind.WORD]
    lasting = "restart" in words and "even" in words
    first = captured["value"]
    second = captured.get("value2")
    head = words[0]
    if head == "in":  # in 10 minutes:
        unit = next(w for w in words if w in UNITS)
        amount = read_value(first, line)
        return Schedule(line, "once in", [amount, NumberLiteral(line, UNITS[unit], span=amount.span)], lasting)
    if head == "every" and words[1] == "day" and second is None:  # every day at 9am:
        return Schedule(line, "daily", [time_of_day(first, line)], lasting)
    if head == "every":  # every Monday at 6pm:
        mask = _weekdays(first, line)
        if mask == 0x7F:
            return Schedule(line, "daily", [time_of_day(second, line)], lasting)
        return Schedule(line, "weekly", [_number(line, mask, first), time_of_day(second, line)], lasting)
    if head == "on" and words[1:2] == ["the"] and "each" in words and "month" in words:
        # on the third Monday of each month at 10am:, on the 15th of each month at 9am:
        parts = first
        if parts and parts[-1].kind is TokenKind.WORD and parts[-1].value in WEEKDAYS:
            n = _ordinal(parts[:-1])
            if n is None or n == 5 or not (n == -1 or 1 <= n <= 4):
                raise _stuck(line, parts, "the first, second, third, fourth or last of a weekday",
                             "Write 'on the third Monday of each month at 10am' (first to fourth, or last).")
            return Schedule(line, "monthly nth", [_number(line, n, parts),
                                                  _number(line, WEEKDAYS.index(parts[-1].value), parts),
                                                  time_of_day(second, line)], lasting)
        n = _ordinal(parts)
        if n is None or not 1 <= n <= 31:
            raise _stuck(line, parts, "a day of the month", "Write 'on the 15th of each month at 9am' (the 1st to "
                                                            "the 31st), or 'on the last Friday of each month'.")
        return Schedule(line, "monthly day", [_number(line, n, parts), time_of_day(second, line)], lasting)
    # on 25 December 2026 at 8am:
    return Schedule(line, "once on", [read_value(first, line), time_of_day(second, line)], lasting)


def build_notification(line: SourceLine, captured, patterns) -> TimeStep:
    from .values import read_value
    text = read_value(captured["value"], line)
    title = read_value(captured["value2"], line) if "value2" in captured else TextLiteral(line, "", span=text.span)
    return TimeStep(line, "notify", [title, text])


def build_cancel(line: SourceLine, captured, patterns) -> TimeStep:
    return TimeStep(line, "cancel", [])


BUILDERS = {"scheduling": build_schedule, "notification": build_notification, "cancelling": build_cancel}


# --- values --------------------------------------------------------------------------------------------------------

def scheduling_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    if parser.at("the", "appointments", "in", "the", "calendar"):
        parser.i += 5
        file = parser.file_name()
        if parser.at("from"):
            parser.i += 1
            first = parser.join()
            parser.expect("to")
            last = parser.join()
            ranged = 1
        else:
            from .tree import DateLiteral
            first = last = DateLiteral(line, 0, span=file.span)
            ranged = 0
        return TimeValue(line, "calendar", [file, first, last, NumberLiteral(line, ranged, span=file.span)],
                         span=parser.span(start))
    if parser.word() == "the" and parser.word(2) in WEEKDAYS and parser.at("the", parser.word(1), parser.word(2),
                                                                          "of", "the", "month", "of"):
        n = ORDINALS.get(parser.word(1))
        if n is not None:
            weekday = WEEKDAYS.index(parser.word(2))
            parser.i += 7
            day = parser.unary()
            return TimeValue(line, "nth weekday", [NumberLiteral(line, n, span=day.span),
                                                   NumberLiteral(line, weekday, span=day.span), day],
                             span=parser.span(start))
    if parser.at("an", "appointment") and parser.i + 2 < len(parser.tokens):
        return _appointment(parser, start)
    return None


def _part(parser, stops: tuple):
    """The value from here up to the first of these words (or a comma) outside brackets: an appointment's parts are
    read one at a time, so 'on 1 April 2027 for 3 days' isn't read as a lookup ('2027 for 3')."""
    from .values import read_value
    begin, depth = parser.i, 0
    while parser.i < len(parser.tokens):
        token = parser.tokens[parser.i]
        if token.kind is TokenKind.LEFT_BRACKET:
            depth += 1
        elif token.kind is TokenKind.RIGHT_BRACKET:
            depth -= 1
        elif depth == 0 and (token.kind is TokenKind.COMMA or (token.kind is TokenKind.WORD and token.value in stops)):
            break
        parser.i += 1
    if parser.i == begin:
        raise AlankarError("An appointment is written like: an appointment \"Dentist\" on 15 March 2027 at 9:30am "
                           "for 1 hour.", at=parser.line, span=_span(parser.tokens[begin - 1:begin]))
    return read_value(parser.tokens[begin:parser.i], parser.line)


def _appointment(parser, start: int):
    """an appointment "Dentist" on d at 9:30am for 1 hour, at the place "Clinic", with the notes "...", every week"""
    line = parser.line
    parser.i += 2
    name = _part(parser, ("on",))
    parser.expect("on")
    day = _part(parser, ("at", "for"))
    minute = NumberLiteral(line, -1, span=day.span)
    if parser.at("at") and not parser.at("at", "the", "place"):
        parser.i += 1
        begin = parser.i
        while parser.i < len(parser.tokens) and not parser.at("for") and \
                parser.tokens[parser.i].kind is not TokenKind.COMMA:
            parser.i += 1
        minute = time_of_day(parser.tokens[begin:parser.i], line)
    minutes = NumberLiteral(line, 0, span=day.span)
    days = NumberLiteral(line, 0, span=day.span)
    if parser.at("for"):
        parser.i += 1
        begin = parser.i
        while parser.i < len(parser.tokens) and parser.word() not in ("minute", "minutes", "hour", "hours", "day",
                                                                       "days"):
            parser.i += 1
        if parser.i >= len(parser.tokens):
            raise AlankarError("How long an appointment lasts is written in minutes, hours or days.", at=line,
                               fix="For example 'for 1 hour', 'for 30 minutes' or 'for 3 days'.",
                               span=_span(parser.tokens[begin - 1:]))
        from .values import read_value
        amount = read_value(parser.tokens[begin:parser.i], line)
        unit = parser.word()
        parser.i += 1
        from .tree import BinaryOp
        if unit.startswith("day"):
            days = amount
        elif unit.startswith("hour"):
            minutes = BinaryOp(line, "times", amount, NumberLiteral(line, 60, span=amount.span), "times",
                               span=amount.span)
        else:
            minutes = amount
    place = TextLiteral(line, "", span=day.span)
    notes = TextLiteral(line, "", span=day.span)
    repeats = TextLiteral(line, "", span=day.span)
    while parser.i < len(parser.tokens) and parser.tokens[parser.i].kind is TokenKind.COMMA:
        if parser.word(1) == "at" and parser.word(2) == "the" and parser.word(3) == "place":
            parser.i += 4
            place = _part(parser, ())
        elif parser.word(1) == "with" and parser.word(2) == "the" and parser.word(3) == "notes":
            parser.i += 4
            notes = _part(parser, ())
        elif parser.word(1) == "every":
            begin = parser.i + 1
            parser.i += 1
            while parser.i < len(parser.tokens) and not (
                    parser.tokens[parser.i].kind is TokenKind.COMMA and (
                        (parser.word(1) == "at" and parser.word(2) == "the" and parser.word(3) == "place") or
                        (parser.word(1) == "with" and parser.word(2) == "the" and parser.word(3) == "notes"))):
                parser.i += 1
            repeats = TextLiteral(line, line.text_at(_span(parser.tokens[begin:parser.i])),
                                  span=_span(parser.tokens[begin:parser.i]))
        else:
            break
    return TimeValue(line, "appointment", [name, day, minute, minutes, days, place, notes, repeats],
                     span=parser.span(start))


def lasting_teach(schedule: Schedule, number: int) -> Teach:
    """The steps of a schedule kept in Task Scheduler, as a sentence of their own (so they have their own names: they
    run without the program's other steps)."""
    return Teach(schedule.line, f"the steps of schedule {number}, even after a restart", None, None,
                 body=schedule.body)
