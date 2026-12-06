"""Which parts of Alankar work on which systems: the core language everywhere; the pillars whose bridges are built
for Windows only on Windows, for now.

This table is the one place that says so. A program for Linux that uses one of these is refused while it is built,
by its line (see refuse_for_linux); 'alankar doctor' on Linux lists them; the tests about them are skipped on Linux
with the same words (tests/conftest.py); and docs/linux-status.md says the same (tests/test_linux.py keeps it in
step).

For each: what it is, what it uses on Windows, and what it would use on Linux.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from .errors import AlankarError


@dataclass(frozen=True)
class WindowsOnly:
    key: str
    what: str                 # what a program does with it, in plain words
    windows: str              # what it is made with on Windows
    linux: str                # what it would be made with on Linux
    nodes: tuple = ()         # the sentences and values that use it (alankar/reader/tree.py's class names)
    tests: tuple = ()         # the test files about it (skipped on Linux)
    ops: tuple = ()           # only these of the nodes' operations (their 'op'), when the rest of the pillar is on
    #                           Linux already; left out, all of them
    not_ops: tuple = ()       # all of the nodes' operations but these (another pillar's, read with this one's words)
    also: tuple = ()          # (node, op) pairs of another pillar's nodes that are this one's: the checker gives a
    #                           sentence to the pillar its value belongs to ('save clip to ...' is the AI pillar's
    #                           'save' until clip is found to be a sound, then 'sound save'; checker/*.py)


WINDOWS_ONLY = [
    WindowsOnly("ai", "networks (training and using them)", "LibTorch for Windows (CUDA)",
                "LibTorch for Linux (CUDA or the processor)", ("AiValue", "AiStep"), ("test_ai.py",),
                not_ops=("sound save", "map save", "health save", "shape save", "document save", "calendar save", "cloud save", "picture save")),
]

class WindowsOnlyForNow(AlankarError):
    """A program for Linux uses a pillar that is Windows only, for now. entry: which (WINDOWS_ONLY)."""

    def __init__(self, *args, entry: WindowsOnly, **kwargs):
        super().__init__(*args, **kwargs)
        self.entry = entry


BY_KEY = {entry.key: entry for entry in WINDOWS_ONLY}
BY_NODE: dict[str, list[WindowsOnly]] = {}
for _entry in sorted(WINDOWS_ONLY, key=lambda entry: not (entry.ops or entry.also)):  # (parts are looked for first)
    for _node in (*_entry.nodes, *(node for node, _ in _entry.also)):
        if _entry not in BY_NODE.get(_node, []):
            BY_NODE.setdefault(_node, []).append(_entry)
BY_TEST = {test: entry for entry in WINDOWS_ONLY for test in entry.tests}


def entry_for(node) -> WindowsOnly | None:
    """The Windows-only pillar (or part of one) this sentence or value uses, if any."""
    name, op = type(node).__name__, getattr(node, "op", None)
    for entry in BY_NODE.get(name, ()):
        if (name, op) in entry.also:
            return entry
        if name in entry.nodes and (not entry.ops or op in entry.ops) and op not in entry.not_ops:
            return entry
    return None


def on_linux() -> bool:
    return sys.platform.startswith("linux")


def reason(entry: WindowsOnly) -> str:
    """The words a test skipped on Linux, or the doctor, says."""
    return (f"Windows only for now: {entry.what} ({entry.windows}). On Linux this would use {entry.linux}. "
            f"See docs/linux-status.md.")


def refuse_for_linux(program) -> None:
    """A program for Linux that uses a pillar that is Windows only (for now) is refused, by the first line that
    uses it (steps inside 'if building for windows:' are left out, so they don't count)."""
    from .checker.bare_metal import _nodes
    for node in _nodes(program.sentences, "linux"):
        entry = entry_for(node)
        if entry is not None:
            raise windows_only_for_now(entry, node.line)


def windows_only_for_now(entry: WindowsOnly, line=None):
    """The mistake a program for Linux gets for using it (line: the first line that does, if it is known)."""
    return WindowsOnlyForNow(
        f"This program uses {entry.what}, which Alankar can only build for Windows, not for Linux, for now.",
        at=line, why=f"On Windows it is made with {entry.windows}; on Linux it will be made with {entry.linux}.",
        fix="Build it for Windows, or put those steps inside 'if building for windows:', so they are left out of "
            "the Linux build.", entry=entry)


def markdown_table() -> str:
    """The table in docs/linux-status.md (tests/test_linux.py checks the document has exactly this)."""
    rows = ["| Pillar | On Windows | On Linux it would use |", "| --- | --- | --- |"]
    rows += [f"| {entry.what[0].upper() + entry.what[1:]} | {entry.windows} | {entry.linux} |" for entry in WINDOWS_ONLY]
    return "\n".join(rows) + "\n"
