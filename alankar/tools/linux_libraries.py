"""Write alankar/bridges/linux/system_libraries.toml: every function the Linux bridges call in Linux's own libraries.

    python -m alankar.tools.linux_libraries OBJECT_OR_LIBRARY...

Run on Linux, on the computer that makes releases (it has the libraries, and their -dev packages for building the
bridges): it reads which functions each bridge object (and raylib) leaves undefined, and finds each in the
libraries below by their exported names. A program built by Alankar is linked with a trampoline for each
(alankar/bridges/linux/lazy.py) instead of with the libraries, so building one needs no -dev package and no
pkg-config, and a library is loaded only when the program first uses it.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

TABLE = Path(__file__).resolve().parents[1] / "bridges" / "linux" / "system_libraries.toml"
FOLDER = Path("/usr/lib/x86_64-linux-gnu")

# key, what a program uses it for, its sonames (ICU: with %d for its version), Ubuntu's (Debian's) packages that
# bring it (newest naming first: 24.04 renamed some to ...t64), and its name for the linker (lib<name>.so).
LIBRARIES = [
    ("gtk4", "windows (GTK 4)", ["libgtk-4.so.1"], ["libgtk-4-1"], "gtk-4"),
    ("gio", "windows (GTK 4's GIO)", ["libgio-2.0.so.0"], ["libglib2.0-0t64", "libglib2.0-0"], "gio-2.0"),
    ("gobject", "windows or other programs (GObject)", ["libgobject-2.0.so.0"], ["libglib2.0-0t64", "libglib2.0-0"],
     "gobject-2.0"),
    ("glib", "windows or other programs (GLib)", ["libglib-2.0.so.0"], ["libglib2.0-0t64", "libglib2.0-0"],
     "glib-2.0"),
    ("atspi", "working other programs (AT-SPI)", ["libatspi.so.0"], ["libatspi2.0-0t64", "libatspi2.0-0"], "atspi"),
    ("cairo", "maps drawn as pictures (cairo)", ["libcairo.so.2"], ["libcairo2"], "cairo"),
    ("gdk_pixbuf", "pictures in PDFs (gdk-pixbuf)", ["libgdk_pixbuf-2.0.so.0"],
     ["libgdk-pixbuf-2.0-0", "libgdk-pixbuf2.0-0"], "gdk_pixbuf-2.0"),
    ("dbus", "notifications (D-Bus)", ["libdbus-1.so.3"], ["libdbus-1-3"], "dbus-1"),
    ("fontconfig", "PDFs' fonts (fontconfig)", ["libfontconfig.so.1"], ["libfontconfig1"], "fontconfig"),
    ("freetype", "PDFs' fonts (FreeType)", ["libfreetype.so.6"], ["libfreetype6"], "freetype"),
    ("harfbuzz", "PDFs' text (HarfBuzz)", ["libharfbuzz.so.0"], ["libharfbuzz0b"], "harfbuzz"),
    ("cups", "printing (CUPS)", ["libcups.so.2"], ["libcups2t64", "libcups2"], "cups"),
    ("icuuc", "calendars' time zones (ICU)", ["libicuuc.so.%d"],
     ["libicu78", "libicu76", "libicu74", "libicu72", "libicu70"], "icuuc"),
    ("icui18n", "calendars' time zones (ICU)", ["libicui18n.so.%d"],
     ["libicu78", "libicu76", "libicu74", "libicu72", "libicu70"], "icui18n"),
    ("pulse_simple", "sound (PulseAudio or PipeWire)", ["libpulse-simple.so.0"], ["libpulse0"], "pulse-simple"),
    ("pulse", "sound (PulseAudio or PipeWire)", ["libpulse.so.0"], ["libpulse0"], "pulse"),
    ("speechd", "reading aloud (speech-dispatcher)", ["libspeechd.so.2"], ["libspeechd2"], "speechd"),
    ("x11", "game and 3D windows (X11)", ["libX11.so.6"], ["libx11-6"], "X11"),
]
VERSIONED = {"icuuc", "icui18n"}   # (ICU: every function's name ends in its version, ucal_open_74)


def _exported(link_name: str, versioned: bool) -> set[str]:
    library = (FOLDER / f"lib{link_name}.so").resolve()
    listed = subprocess.run(["nm", "-D", "--defined-only", str(library)], capture_output=True, text=True, check=True)
    names = {line.split()[-1].split("@")[0] for line in listed.stdout.splitlines() if len(line.split()) == 3
             and line.split()[1] in "TtWi"}
    return {re.sub(r"_\d+$", "", name) for name in names} if versioned else names


def _undefined(path: Path) -> set[str]:
    listed = subprocess.run(["nm", "-u", str(path)], capture_output=True, text=True, check=True)
    return {line.split()[-1] for line in listed.stdout.splitlines()
            if line.strip() and not line.rstrip().endswith(":")}   # (an archive's member: "rcore.o:")


# What the bridges call that comes neither from Linux's libraries nor glibc's shared ones: Alankar's own C shared
# between a pillar's files (documents_common.c, speech_common.c, its byte buffers), PDFium (linked with the copy
# 'alankar install documents' brings), and atexit (glibc's static part, libc_nonshared.a).
NOT_SYSTEM = re.compile(r"(bytes_|doc_|sp_|FPDF)\w*|atexit")


def _defined(path: Path) -> set[str]:
    listed = subprocess.run(["nm", "--defined-only", str(path)], capture_output=True, text=True, check=True)
    return {line.split()[-1] for line in listed.stdout.splitlines() if len(line.split()) == 3}


def unaccounted(objects: list[Path]) -> list[str]:
    """Functions the objects call that nothing gives them: not each other, not glibc, not a library in the table
    (one there would be: a library LIBRARIES should list)."""
    wanted = set().union(*(_undefined(path) for path in objects))
    have = set().union(*(_defined(path) for path in objects))
    for glibc in ("libc.so.6", "libm.so.6", "libpthread.so.0", "libdl.so.2", "librt.so.1", "ld-linux-x86-64.so.2"):
        listed = subprocess.run(["nm", "-D", "--defined-only", str(FOLDER / glibc)], capture_output=True, text=True)
        have |= {line.split()[-1].split("@")[0] for line in listed.stdout.splitlines() if len(line.split()) == 3}
    for key, _, _, _, link_name in LIBRARIES:
        have |= _exported(link_name, key in VERSIONED)
    return sorted(name for name in wanted - have if not NOT_SYSTEM.fullmatch(name))


def table_text(objects: list[Path]) -> str:
    wanted = set().union(*(_undefined(path) for path in objects)) if objects else set()
    lines = ["# Linux's own libraries the bridges use, loaded when a program first calls one of their functions",
             "# (alankar/bridges/linux/lazy.py). Written by 'python -m alankar.tools.linux_libraries' from the bridges",
             "# themselves: don't change the functions by hand.", ""]
    taken: set[str] = set()
    for key, what, names, packages, link_name in LIBRARIES:
        found = sorted((wanted & _exported(link_name, key in VERSIONED)) - taken)
        taken |= set(found)
        lines += ["[[library]]", f'key = "{key}"', f'what = "{what}"',
                  "names = [" + ", ".join(f'"{n}"' for n in names) + "]",
                  "packages = [" + ", ".join(f'"{p}"' for p in packages) + "]"]
        if key in VERSIONED:
            lines.append("versioned = true")
        lines.append("functions = [")
        lines += [f'    "{name}",' for name in found]
        lines += ["]", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    objects = [Path(a) for a in argv]
    TABLE.write_text(table_text(objects), encoding="utf-8", newline="\n")
    print(f"wrote {TABLE}")
    missing = unaccounted(objects)
    if missing:
        print(f"{len(missing)} function(s) the bridges call that nothing gives them (add their library to "
              f"LIBRARIES):\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
