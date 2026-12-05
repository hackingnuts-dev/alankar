"""Reading the cloud pillar's values and sentence (alankar/bridges/cloud/pillar.py).

    a cloud copy of "notes.txt"             the cloud files
    everything Alankar made in the cloud

Sentences (patterns/core.patterns: 'cleaning'): clean up the cloud. ('save f to "copy.txt"' is the general sentence,
made this pillar's by the checker when f is a cloud file.)"""

from __future__ import annotations

from .lexer import SourceLine
from .tree import CloudStep, CloudValue


def cloud_value(parser, start: int):
    """One of the pillar's values starting here, or None."""
    line = parser.line
    if parser.at("a", "cloud", "copy", "of"):
        parser.i += 4
        return CloudValue(line, "upload", [parser.power()], span=parser.span(start))
    if parser.at("the", "cloud", "files"):
        parser.i += 3
        return CloudValue(line, "files", [], span=parser.span(start))
    if parser.at("everything", "alankar", "made", "in", "the", "cloud"):
        parser.i += 6
        return CloudValue(line, "everything", [], span=parser.span(start))
    return None


def build_cleaning(line: SourceLine, captured, patterns) -> CloudStep:
    """clean up the cloud."""
    return CloudStep(line, "cleanup", [])


BUILDERS = {"cleaning": build_cleaning}
