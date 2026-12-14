"""Alankar Studio: a small editor that writes and runs Alankar programs, so nobody needs a terminal.

On Windows it is studio/windows/studio.c: Windows' own controls (the RichEdit control for the code), compiled by
the Zig that comes with Alankar into alankar-studio.exe, which a release carries beside python\\ and examples\\
(alankar/tools/release.py) and the installer puts in the Start menu, on the desktop if asked, and behind .alk files.
Why C and not Alankar itself: a window made in Alankar has buttons, one-line text boxes, labels, lists and menus,
but not yet a code area with colours and line numbers, Open and Save dialogs, keys like F5, or a way to run another
program and read what it shows. Studio needs all of those.

Its colours come from the pattern table (keywords.h, made here at build time), so Studio colours exactly the
words the compiler knows: the words a sentence starts with, when they start a line, and the maths words.

    alankar studio [FILE]       opens Studio (the release's; from Alankar's source, built first into ~/.alankar)
    python -m alankar.tools.studio build OUT.exe
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..errors import BuildError
from ..own_folder import OWN_FOLDER

SOURCE = OWN_FOLDER   # (Alankar's source: Studio is built from a checkout)
STUDIO_SOURCE = SOURCE / "studio" / "windows"
ICON = SOURCE / "installer" / "branding" / "alankar.ico"
EXE = "alankar-studio.exe"

# Maths inside a value (alankar/reader/values.py): coloured wherever they are. Each is one of the reader's own
# words (a test checks), and not every one of those: words such as 'list' or 'item' are names as often as not.
MATHS_WORDS = ("plus", "minus", "times", "divided", "by", "joined", "with", "and", "or", "not", "is", "than",
               "more", "less", "least", "most", "remainder", "rounded", "sorted")


def sentence_words() -> list[str]:
    """The words a sentence can start with, from the pattern table: coloured when they start a line."""
    from ..reader.patterns import load_table
    words = {p.first_word.lower() for s in load_table().sentences for p in s.forms if p.first_word}
    return sorted(w for w in words if w.isascii())


def _c_list(name: str, words) -> str:
    items = ", ".join(f'L"{w}"' for w in words)
    return f"static const wchar_t *const {name}[] = {{{items}, NULL}};\n"


def keywords_header(version: str) -> str:
    numbers = ",".join((version.split("-")[0].split(".") + ["0", "0", "0"])[:3] + ["0"])
    return ("/* Made by alankar/tools/studio.py from the pattern table: don't edit. */\n"
            + _c_list("SENTENCE_WORDS", sentence_words()) + _c_list("MATHS_WORDS", MATHS_WORDS)
            + f'#define STUDIO_VERSION L"{version}"\n#define STUDIO_VERSION_NUMBERS {numbers}\n')


def build(out: Path, version: str | None = None, say=print) -> Path:
    """Compile Alankar Studio for Windows (x86-64) into out, with Zig."""
    from ..backend.web import zig
    if version is None:
        from .release import version as release_version
        version = release_version()
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        for name in ("studio.c", "ask_ai.c", "pictures.c", "review.c", "debugger.c", "tabs.c", "studio.rc",
                     "studio.manifest"):   # (studio.c includes the .c files)
            shutil.copy2(STUDIO_SOURCE / name, work / name)
        shutil.copy2(ICON, work / "alankar.ico")
        header = keywords_header(version)
        (work / "keywords.h").write_text(header, encoding="utf-8")
        # (the resource compiler reads only the version line: it doesn't know C's wide strings)
        numbers = header.split("STUDIO_VERSION_NUMBERS ")[1].strip()
        (work / "version.h").write_text(f"#define STUDIO_VERSION_NUMBERS {numbers}\n", encoding="ascii")
        # (a window program: no console window opens with it)
        command = zig() + ["cc", "-target", "x86_64-windows-gnu", "-O2", "-municode", "-std=c11",
                           "-Wall", "-Wno-missing-braces", "-Wl,--subsystem,windows", "-o", str(out), "studio.c",
                           "studio.rc",
                           "-lcomctl32", "-lcomdlg32", "-lgdi32", "-luser32", "-lshell32", "-lole32", "-luuid",
                           "-ladvapi32",   # (advapi32: Credential Manager for AI keys, the registry for settings)
                           # (Ask AI's pictures: Windows Imaging Component, and Media Foundation's names (mfuuid);
                           # Media Foundation itself is loaded only when a video is added: pictures.c)
                           "-lwindowscodecs", "-lmfuuid"]
        done = subprocess.run(command, cwd=work, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              timeout=600)
        if done.returncode or not out.is_file():
            raise BuildError(f"Alankar Studio couldn't be built:\n{done.stdout}{done.stderr}".strip())
        if "warning:" in done.stderr:
            raise BuildError(f"Alankar Studio built with warnings, which are fixed before it ships:\n{done.stderr}")
        for leftover in out.parent.glob(out.stem + ".pdb"):
            leftover.unlink()
    say(f"  Alankar Studio: {out.name} ({out.stat().st_size // 1024} KB)")
    return out


def find() -> Path | None:
    """The Studio that comes with this Alankar: beside a release's python\\ folder."""
    for folder in (OWN_FOLDER, Path(sys.executable).resolve().parent.parent):
        if (folder / EXE).is_file():
            return folder / EXE
    return None


def main(file: Path | None = None, say=print) -> int:
    if sys.platform != "win32":
        say("Alankar Studio is for Windows for now; Linux comes next. Write programs in any editor and run them "
            "with 'alankar run'.")
        return 1
    studio = find()
    env = dict(os.environ)
    if studio is None:
        # From Alankar's source: built into ~/.alankar/studio, and running programs with this Python.
        from ..bridges.build import alankar_home
        studio = alankar_home() / "studio" / EXE
        if not studio.is_file() or studio.stat().st_mtime < (STUDIO_SOURCE / "studio.c").stat().st_mtime:
            say("Building Alankar Studio (once)...")
            build(studio, say=say)
        env["ALANKAR_STUDIO_PYTHON"] = sys.executable
    args = [str(studio)] + ([str(Path(file).resolve())] if file else [])
    subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, close_fds=True)
    say("Alankar Studio is open.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"] and len(sys.argv) == 3:
        build(Path(sys.argv[2]))
        sys.exit(0)
    print("Usage: python -m alankar.tools.studio build OUT.exe")
    sys.exit(2)
