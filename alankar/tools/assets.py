"""alankar assets: the built-in sounds and pictures, and placeholders for missing ones (see alankar/assets)."""

from __future__ import annotations

import sys
from pathlib import Path

from .. import assets


def missing_files(program: Path) -> list[str]:
    """The pictures and sounds a program names that aren't next to it, in line order."""
    from ..compiler import analyse, read_source
    analysis = analyse(read_source(program), path=program)
    return list(dict.fromkeys(w.missing_file for w in analysis.program.missing_files))


def make_missing(program: Path) -> list[tuple[str, Path]]:
    """Make a placeholder for each picture and sound the program names that isn't there: (the name the program
    uses, the file made). A name Alankar can't write (hit.ogg) is made as .wav or .png: the program's line must
    then use that name."""
    return [(name, assets.make(name, program.parent)) for name in missing_files(program)
            if assets.what_file(name)]


def main(action: str, name: str | None, kind: str | None, folder: Path | None) -> int:
    if action == "list":
        print("Alankar's built-in sounds and pictures (made by Alankar, Apache 2.0, free to use in any program):")
        for heading, group in (("Sounds (.wav)", assets.SOUNDS), ("Pictures (.png or .bmp)", assets.PICTURES)):
            print(f"\n{heading}:")
            for asset in group:
                print(f"  {asset.name:<10} {asset.says}")
        print("\nMake one with 'alankar assets make boom.wav explosion' (or let the name choose: 'boom.wav' is an "
              "explosion), or a placeholder for each one a game names but doesn't have: 'alankar assets missing "
              "game.alk'.")
        return 0
    if not name:
        print(f"'alankar assets {action}' needs a {'program' if action == 'missing' else 'file name'}: for "
              f"example 'alankar assets {action} {'game.alk' if action == 'missing' else 'hit.wav'}'.",
              file=sys.stderr)
        return 2
    if action == "make":
        try:
            made = assets.make(name, folder or Path("."), kind)
        except ValueError as problem:
            print(problem, file=sys.stderr)
            return 1
        _said_made(name, made)
        return 0
    program = Path(name)
    if not program.is_file():
        print(f"I can't find the program \"{name}\".", file=sys.stderr)
        return 1
    made = make_missing(program)
    if not made:
        print(f"Every picture and sound {program.name} names is there: nothing to make.")
    for named, file in made:
        _said_made(named, file)
    return 0


def _said_made(named: str, made: Path) -> None:
    what = assets.what_file(named)
    print(f"Made {made} (a placeholder {what}: {assets.kind_for(named, what).says}).")
    if made.name != Path(named).name:
        print(f"  Alankar can't write a {Path(named).suffix} file, so it is a {made.suffix} file: change "
              f"\"{named}\" to \"{assets.made_name(named)}\" in the program.")
