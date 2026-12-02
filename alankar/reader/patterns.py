"""Reader, step 2: load the sentence pattern table from patterns/*.patterns.

Keeping the patterns as data means a new sentence or synonym is one new
line in a text file. The same table drives the editor (completion, hover,
colouring) and can later generate the phrase book and teach AI tools the
language, so there is one source of truth.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from functools import cache
from pathlib import Path

PATTERNS_DIR = Path(__file__).resolve().parent.parent / "patterns"
SLOT_KINDS = {"value", "name", "names", "sentence", "words", "target", "file"}


@dataclass(frozen=True)
class Word:
    """A word that must appear exactly, e.g. 'show'."""
    word: str


@dataclass(frozen=True)
class Slot:
    """A gap filled by the program, e.g. {value}."""
    name: str          # the kind of gap: value, name or names
    key: str = ""      # what the captured tokens are called; a second {value} in a form is "value2"

    def __post_init__(self):
        if not self.key:
            object.__setattr__(self, "key", self.name)


@dataclass(frozen=True)
class Punct:
    """A punctuation mark that must appear exactly: ':' ends a line that starts a group of steps."""
    mark: str


@dataclass(frozen=True)
class Pattern:
    sentence: str                  # which kind of sentence this builds, e.g. "show"
    parts: tuple[Word | Slot | Punct, ...]
    written: str                   # the form as written in the table, e.g. "show {value}"
    origin: str                    # "core.patterns:20", for messages about the table itself

    @property
    def first_word(self) -> str | None:
        first = self.parts[0] if self.parts else None
        return first.word if isinstance(first, Word) else None

    @property
    def words(self) -> set[str]:
        return {p.word for p in self.parts if isinstance(p, Word)}


@dataclass(frozen=True)
class SentenceInfo:
    """Everything the table says about one kind of sentence."""
    name: str                      # "show"
    meaning: str
    examples: tuple[str, ...]
    forms: tuple[Pattern, ...]     # the first is the main form; the rest are synonyms


@dataclass(frozen=True)
class PatternTable:
    sentences: tuple[SentenceInfo, ...]

    @property
    def patterns(self) -> tuple[Pattern, ...]:
        """Every form, in table order: the order the Reader tries them."""
        return tuple(p for s in self.sentences for p in s.forms)

    def sentence(self, name: str) -> SentenceInfo:
        return next(s for s in self.sentences if s.name == name)

    @property
    def starter_words(self) -> list[str]:
        return sorted({p.first_word for p in self.patterns if p.first_word})


class PatternTableError(Exception):
    """The pattern table itself is badly written (a problem for language authors)."""


def parse_form(text: str, sentence: str, origin: str) -> Pattern:
    parts: list[Word | Slot | Punct] = []
    for piece in re.findall(r"\{[^}]*\}|[:,;]|[^\s:,;{]+", text):
        if piece in (":", ",", ";"):
            parts.append(Punct(piece))
        elif piece.endswith("'s") and len(piece) > 2:  # the controller's: a word, then 's
            parts += [Word(piece[:-2].lower()), Punct("'s")]
        elif piece.startswith("{") and piece.endswith("}"):
            slot = piece[1:-1]
            if slot not in SLOT_KINDS:
                raise PatternTableError(f"{origin}: unknown slot {piece}; known slots are {sorted(SLOT_KINDS)}")
            seen = sum(1 for p in parts if isinstance(p, Slot) and p.name == slot)
            parts.append(Slot(slot, slot if not seen else f"{slot}{seen + 1}"))
        else:
            parts.append(Word(piece.lower()))
    return Pattern(sentence, tuple(parts), text, origin)


def parse_pattern_file(text: str, filename: str) -> list[SentenceInfo]:
    sentences: list[SentenceInfo] = []
    current: dict | None = None

    def finish() -> None:
        if current is None:
            return
        where = f"{filename}:{current['line']}"
        if not current["forms"]:
            raise PatternTableError(f"{where}: sentence '{current['name']}' has no forms")
        if not current["meaning"]:
            raise PatternTableError(f"{where}: sentence '{current['name']}' needs a 'means:' line")
        sentences.append(SentenceInfo(current["name"], current["meaning"],
                                      tuple(current["examples"]), tuple(current["forms"])))

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        origin = f"{filename}:{number}"
        if not raw[0].isspace():
            name, colon, rest = line.partition(":")
            if not colon or rest.strip() or not name.strip() or " " in name.strip():
                raise PatternTableError(f"{origin}: expected a sentence name followed by ':', got {line!r}")
            finish()
            current = {"name": name.strip().lower(), "line": number, "meaning": "", "examples": [], "forms": []}
            continue
        if current is None:
            raise PatternTableError(f"{origin}: indented line outside any sentence: {line!r}")
        lowered = line.lower()
        if lowered.startswith("means:"):
            current["meaning"] = line[len("means:"):].strip()
        elif lowered.startswith("example:"):
            current["examples"].append(line[len("example:"):].strip())
        else:
            current["forms"].append(parse_form(line, current["name"], origin))
    finish()
    return sentences


@cache
def load_table(directory: Path = PATTERNS_DIR) -> PatternTable:
    sentences: list[SentenceInfo] = []
    for path in sorted(directory.glob("*.patterns")):
        sentences += parse_pattern_file(path.read_text(encoding="utf-8"), path.name)
    return PatternTable(tuple(sentences))


def load_patterns() -> tuple[Pattern, ...]:
    return load_table().patterns
