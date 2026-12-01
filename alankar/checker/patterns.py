"""Text patterns, turned into a table the built program matches with.

'x matches the regular expression "[a-z]+@[a-z]+\\.com"' and 'x matches the pattern "*@*.*"' are worked out
while the program is built: the pattern is read (with Python's own reader of regular expressions, so a
mistake in it is found before the program runs), made into a machine of states (an NFA, then a DFA), and the
program carries just a table of states and a small loop that walks it, one byte of text at a time.

Text is UTF-8, so a letter outside English is several bytes; '.', '?' and '[^...]' take a whole letter.
Backreferences and look-ahead can't be made into such a table, so they are reported as mistakes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

try:  # Python 3.11 and later
    from re import _parser as sre_parse
    from re import _constants as C
except ImportError:  # pragma: no cover
    import sre_parse  # type: ignore
    import sre_constants as C  # type: ignore

MAX_STATES = 4000      # more than this and the table would be too big to carry
MAX_REPEAT = 200       # 'a{1,1000}' is spelled out copy by copy, so keep it sensible


class PatternError(Exception):
    """A pattern that can't be used, said for people."""


@dataclass(frozen=True)
class Dfa:
    """next[state * 256 + byte] is the state after that byte (-1: no match possible); accepting[state]."""
    next: tuple[int, ...]
    accepting: tuple[bool, ...]


def compile_pattern(source: str, regular_expression: bool) -> Dfa:
    """A wildcard pattern (* any text, ? any one letter, # any one digit) or a regular expression, as a DFA."""
    if regular_expression:
        expression, any_includes_new_line = source, False
    else:
        pieces = {"*": "(?:.)*", "?": ".", "#": "[0-9]"}
        expression = "".join(pieces.get(ch, re.escape(ch)) for ch in source)
        any_includes_new_line = True
    try:
        parsed = sre_parse.parse(expression)
    except re.error as mistake:
        raise PatternError(f"This regular expression has a mistake: {mistake.msg}.") from None
    if parsed.state.flags & (re.IGNORECASE | re.MULTILINE | re.VERBOSE):
        raise PatternError("Flags such as (?i) aren't supported in patterns yet.")
    nfa = _Nfa(any_includes_new_line or bool(parsed.state.flags & re.DOTALL))
    start = nfa.state()
    end = nfa.sequence(list(parsed), start, first=True)
    return nfa.to_dfa(start, end)


ASCII = range(128)
SPACES = {9, 10, 11, 12, 13, 32}
WORD = set(range(ord("a"), ord("z") + 1)) | set(range(ord("A"), ord("Z") + 1)) | set(range(48, 58)) | {95}
DIGITS = set(range(48, 58))
CATEGORIES = {
    C.CATEGORY_DIGIT: (DIGITS, False), C.CATEGORY_NOT_DIGIT: (DIGITS, True),
    C.CATEGORY_WORD: (WORD, False), C.CATEGORY_NOT_WORD: (WORD, True),
    C.CATEGORY_SPACE: (SPACES, False), C.CATEGORY_NOT_SPACE: (SPACES, True),
}


class _Nfa:
    def __init__(self, dot_all: bool):
        self.edges: list[list[tuple[frozenset[int] | None, int]]] = []
        self.dot_all = dot_all

    def state(self) -> int:
        self.edges.append([])
        if len(self.edges) > MAX_STATES * 4:
            raise PatternError("This pattern is too complicated to use.")
        return len(self.edges) - 1

    def empty(self, a: int, b: int) -> None:
        self.edges[a].append((None, b))

    def on(self, a: int, byte_values, b: int) -> None:
        self.edges[a].append((frozenset(byte_values), b))

    # --- building ---------------------------------------------------------------
    def sequence(self, items, start: int, first: bool = False) -> int:
        current = start
        for index, (op, value) in enumerate(items):
            if op is C.AT:
                at_edge = (index == 0 and value in (C.AT_BEGINNING, C.AT_BEGINNING_STRING)) or (
                    index == len(items) - 1 and value in (C.AT_END, C.AT_END_STRING))
                if not at_edge:
                    raise PatternError("'^' and '$' can only be at the start and the end of a pattern.")
                continue  # the whole text is matched, so they say nothing more
            current = self.item(op, value, current)
        return current

    def item(self, op, value, start: int) -> int:
        if op is C.LITERAL:
            return self.text(chr(value), start)
        if op is C.NOT_LITERAL:
            return self.letters({value}, True, [], start)
        if op is C.ANY:
            return self.letters(set() if self.dot_all else {10}, True, [], start)
        if op is C.IN:
            return self.char_set(value, start)
        if op is C.BRANCH:
            end = self.state()
            for choice in value[1]:
                begin = self.state()
                self.empty(start, begin)
                self.empty(self.sequence(list(choice), begin), end)
            return end
        if op is C.SUBPATTERN:
            _, add_flags, del_flags, inner = value
            if add_flags or del_flags:
                raise PatternError("Flags such as (?i) aren't supported in patterns yet.")
            return self.sequence(list(inner), start)
        if op in (C.MAX_REPEAT, C.MIN_REPEAT, getattr(C, "POSSESSIVE_REPEAT", None)):
            low, high, inner = value
            if low > MAX_REPEAT or (high is not C.MAXREPEAT and high > MAX_REPEAT):
                raise PatternError(f"A pattern can repeat something at most {MAX_REPEAT} times.")
            current = start
            for _ in range(low):
                current = self.sequence(list(inner), current)
            if high is C.MAXREPEAT:  # any number more
                loop = self.state()
                self.empty(current, loop)
                self.empty(self.sequence(list(inner), loop), loop)
                return loop
            end = self.state()
            self.empty(current, end)
            for _ in range(high - low):
                current = self.sequence(list(inner), current)
                self.empty(current, end)
            return end
        if op is C.CATEGORY:
            chosen, negated = CATEGORIES[value]
            return self.letters(chosen, negated, [], start)
        names = {C.GROUPREF: "Backreferences (\\1)", C.ASSERT: "Look-ahead (?=...)", C.ASSERT_NOT: "Look-ahead (?!...)"}
        raise PatternError(f"{names.get(op, 'This part of the pattern')} can't be used in Alankar patterns yet.")

    def text(self, letters: str, start: int) -> int:
        current = start
        for byte in letters.encode("utf-8"):
            following = self.state()
            self.on(current, {byte}, following)
            current = following
        return current

    def char_set(self, parts, start: int) -> int:
        ascii_set: set[int] = set()
        others: list[str] = []
        negated = False
        for op, value in parts:
            if op is C.NEGATE:
                negated = True
            elif op is C.LITERAL:
                (ascii_set.add(value) if value < 128 else others.append(chr(value)))
            elif op is C.RANGE:
                low, high = value
                if high < 128:
                    ascii_set |= set(range(low, high + 1))
                elif high - low <= 256 and not negated:
                    ascii_set |= set(range(low, min(high, 127) + 1))
                    others += [chr(c) for c in range(max(low, 128), high + 1)]
                else:
                    raise PatternError("A range in [ ] can only be letters and digits of English (or a few others).")
            elif op is C.CATEGORY:
                chosen, opposite = CATEGORIES[value]
                if opposite:
                    raise PatternError("\\D, \\W and \\S can't be used inside [ ] yet.")
                ascii_set |= chosen
            else:
                raise PatternError("This part of [ ] can't be used in Alankar patterns yet.")
        if negated and others:
            raise PatternError("[^...] can only leave out English letters, digits and signs for now.")
        return self.letters(ascii_set, negated, others, start)

    def letters(self, ascii_set: set[int], negated: bool, others: list[str], start: int) -> int:
        """One letter: from the set (or, negated, anything but it, letters outside English included)."""
        end = self.state()
        self.on(start, (set(ASCII) - ascii_set) if negated else ascii_set, end) if (negated or ascii_set) else None
        for other in others:
            self.empty(self.text(other, start), end)
        if negated:  # any letter outside English: a UTF-8 lead byte and its continuation bytes
            continuation = range(0x80, 0xC0)
            for lead, count in ((range(0xC2, 0xE0), 1), (range(0xE0, 0xF0), 2), (range(0xF0, 0xF5), 3)):
                current = self.state()
                self.on(start, lead, current)
                for _ in range(count - 1):
                    following = self.state()
                    self.on(current, continuation, following)
                    current = following
                self.on(current, continuation, end)
        return end

    # --- the table ----------------------------------------------------------------
    def closure(self, states) -> frozenset[int]:
        seen, waiting = set(states), list(states)
        while waiting:
            for label, target in self.edges[waiting.pop()]:
                if label is None and target not in seen:
                    seen.add(target)
                    waiting.append(target)
        return frozenset(seen)

    def to_dfa(self, start: int, end: int) -> Dfa:
        first = self.closure([start])
        numbers = {first: 0}
        order = [first]
        table: list[int] = []
        for current in order:
            by_byte: dict[int, set[int]] = {}
            for state in current:
                for label, target in self.edges[state]:
                    if label is not None:
                        for byte in label:
                            by_byte.setdefault(byte, set()).add(target)
            row = [-1] * 256
            for byte, targets in by_byte.items():
                following = self.closure(targets)
                if following not in numbers:
                    if len(order) >= MAX_STATES:
                        raise PatternError("This pattern is too complicated to use.")
                    numbers[following] = len(order)
                    order.append(following)
                row[byte] = numbers[following]
            table += row
        return Dfa(tuple(table), tuple(end in states for states in order))
