"""What each line of a program does, in plain English, for Alankar Studio's debugger: shown beside the code while
the program is paused there ("Works out total plus n, and keeps the answer in total.").

The common sentences have their own words, with the program's own names and values in them; any other sentence
says the first sentence of what the pattern table says it means (alankar/patterns/core.patterns), so a sentence
added there is explained too.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..errors import AlankarError
from ..reader.lexer import SourceLine, read_line
from ..reader.matcher import find_match
from ..reader.patterns import load_table

MOST = 300  # characters in one explanation, at most


def _text(line: SourceLine, tokens) -> str:
    """What a slot captured, exactly as written."""
    return line.raw[tokens[0].span[0]:tokens[-1].span[1]] if tokens else ""


def _first_sentence(meaning: str) -> str:
    found = re.match(r"(.+?[.!?])(\s|$)", meaning.strip())
    return (found.group(1) if found else meaning.strip()) or ""


def _plain(value: str) -> bool:
    """A number or a quoted text: nothing to work out."""
    return bool(re.fullmatch(r'-?\d[\d,]*(\.\d+)?|"[^"]*"', value.strip()))


def _keeps(target: str, value: str) -> str:
    if _plain(value):
        return f"Puts {value} in {target}."
    return f"Works out {value}, and keeps the answer in {target}."


def explain_line(line: SourceLine, taught: dict[str, int] | None = None) -> str:
    """One line's explanation, or "" when there is nothing to say."""
    table = load_table()
    found = find_match(line, table.patterns)
    if found is None:
        words = line.text.lower()
        for name, where in (taught or {}).items():
            if re.search(rf"\b{re.escape(name)}\b", words):
                return (f"Uses '{name}', taught on line {where}: the program goes through that sentence's steps, "
                        f"then comes back here.")
        return ""
    pattern, captured = found
    slot = lambda name: _text(line, captured.get(name, []))
    value, value2, value3 = slot("value"), slot("value2"), slot("value3")
    target, name, names = slot("target"), slot("name"), slot("names")
    written = pattern.written
    match pattern.sentence:
        case "pause":
            return "A 'pause here' line: the program stops here, so you can look at every name's value."
        case "show":
            return f"Shows {value} in the Output panel."
        case "set" if written.startswith(("change item", "set item")):
            return f"Changes item {value} of {value2}: it becomes {value3}."
        case "set" if " for " in written:
            return f"In {target}, keeps {value2} for {value}."
        case "set":
            return _keeps(target, value)
        case "ask" if name:
            return (f"Asks {value}, then waits until you type the answer in the Answer box and press Enter. "
                    f"The answer is kept in {name}.")
        case "ask":
            return (f"Asks for {names}, then waits until you type each answer in the Answer box and press Enter.")
        case "add" if target:
            return f"Adds {value} to {target}: {target} becomes {target} plus {value}."
        case "subtract":
            return f"Takes {value} away from {target}: {target} becomes {target} minus {value}."
        case "multiply" if not written.startswith("multiply matrix"):
            return f"Multiplies {target} by {value}: {target} becomes {target} times {value}."
        case "divide":
            return f"Divides {target} by {value}: {target} becomes {target} divided by {value}."
        case "if" if slot("sentence"):
            return f"Checks whether {value}. Only if it is true, it does this: {slot('sentence')}."
        case "if":
            return f"Checks whether {value}. The lines moved in below it run only if it is true."
        case "otherwise" if value:
            return f"The check above wasn't true, so this checks whether {value}."
        case "otherwise":
            return "The check above wasn't true, so the lines moved in below this run instead."
        case "repeat":
            return f"Repeats the lines moved in below it, {value} times."
        case "while" if written == "repeat forever:":
            return "Repeats the lines moved in below it again and again, until 'stop' or the program ends."
        case "while":
            return f"Checks whether {value}. While it is, the lines moved in below it run, then it checks again."
        case "for" if " down to " in written:
            return (f"Repeats the lines moved in below it once for each {name} from {value} down to {value2}: "
                    f"{name} is 1 less each time round.")
        case "for" if " from " in written:
            return (f"Repeats the lines moved in below it once for each {name} from {value} to {value2}: "
                    f"{name} is 1 more each time round.")
        case "for":
            return f"Repeats the lines moved in below it once for each {name} in {value}, in order."
        case "teach":
            return (f"Teaches the program the sentence '{slot('words')}'. Its lines run only when the program "
                    f"uses it.")
        case "give":
            return f"Gives {value} back to the line that used this sentence, and goes back there."
        case "wait":
            return f"Waits {value} {'second' if value.strip() == '1' else 'seconds'}, then goes on."
        case "stop":
            return "Stops the repeating it is in: the program goes on after it."
        case "skip":
            return "Skips the rest of this time round: the repeating goes straight on to the next time."
        case "exit":
            return "Stops the whole program here."
    sentence = table.sentence(pattern.sentence)
    return _first_sentence(sentence.meaning)


def explain(source: str, path: Path | None = None) -> dict[int, str]:
    """Each line's explanation, by line number (a line with nothing to say isn't there)."""
    taught: dict[str, int] = {}
    try:
        from ..compiler import analyse
        taught = {name: teach.line.number for name, teach in analyse(source, path).taught.items()}
    except (AlankarError, Exception):  # (a program with mistakes still gets the explanations it can)
        pass
    said: dict[int, str] = {}
    for number, raw in enumerate(source.splitlines(), start=1):
        try:
            line = read_line(number, raw)
        except AlankarError:
            continue
        if line is None:
            continue
        try:
            text = explain_line(line, taught)
        except (AlankarError, LookupError):
            continue
        if text:
            said[number] = text if len(text) <= MOST else text[:MOST - 3].rstrip() + "..."
    return said
