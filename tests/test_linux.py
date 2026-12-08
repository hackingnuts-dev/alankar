"""Programs for Linux (x86-64): 'alankar build for linux' (on Windows, by cross-compiling with Zig) and every build
on Linux. See docs/linux.md.

Here: what the built file is (a static x86-64 Linux program), 'if building for linux:', the command, and what isn't
there on Linux yet (refused while building, by its line)."""

import struct
import subprocess
import sys
from pathlib import Path

import pytest

from alankar.compiler import build
from alankar.errors import AlankarError, BuildError
from alankar.platforms import WindowsOnlyForNow, reason

ROOT = Path(__file__).parents[1]
ALANKAR = [sys.executable, "-m", "alankar.tools.cli"]


def elf_facts(path: Path) -> dict:
    """What the ELF header and program headers say: 64-bit, the machine, and whether it needs a dynamic loader."""
    data = path.read_bytes()
    assert data[:4] == b"\x7fELF", f"{path.name} isn't an ELF file"
    bits, endian = data[4], data[5]
    kind, machine = struct.unpack_from("<HH", data, 16)
    at, size, count = struct.unpack_from("<Q", data, 32)[0], *struct.unpack_from("<HH", data, 54)
    types = [struct.unpack_from("<I", data, at + i * size)[0] for i in range(count)]
    return {"64-bit": bits == 2, "little-endian": endian == 1, "machine": machine, "kind": kind,
            "dynamic loader": 3 in types}  # (PT_INTERP: a program linked against shared libraries)


def test_a_program_for_linux_is_one_static_x86_64_file(tmp_path):
    exe = build('show "Hello from Alankar"\n', tmp_path / "hello", target="linux").exe
    facts = elf_facts(exe)
    assert facts["64-bit"] and facts["little-endian"]
    assert facts["machine"] == 62  # EM_X86_64
    assert facts["kind"] in (2, 3)  # an executable (ET_EXEC, or ET_DYN for one that may be put anywhere)
    assert not facts["dynamic loader"]  # static: musl is in it, so it needs nothing installed


def test_building_for_linux_leaves_out_the_other_computers_steps(tmp_path):
    from alankar.compiler import check_source
    from alankar.translator import translate
    source = ('if building for linux:\n    show "on linux"\nif building for windows:\n    show "on windows"\n'
              'if not building for linux:\n    show "not linux"\n')
    built = translate(check_source(source), target="linux")
    shown = [str(step) for step in built.instructions]
    assert any("on linux" in s for s in shown) and not any("on windows" in s or "not linux" in s for s in shown)


def test_alankar_build_for_linux_makes_a_program_with_no_ending(tmp_path):
    program = tmp_path / "hello.alk"
    program.write_text('show "hi"\n', encoding="utf-8")
    done = subprocess.run([*ALANKAR, "build", "for", "linux", str(program)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "hello").is_file() and not (tmp_path / "hello.exe").exists()
    assert elf_facts(tmp_path / "hello")["machine"] == 62
    if not sys.platform.startswith("linux"):  # (from Windows, it says how to run it there)
        assert "for Linux" in done.stdout


def test_a_windows_only_pillar_is_refused_by_its_line_on_linux(tmp_path, monkeypatch):
    """(The way a pillar that is Windows only for now is refused: shown with one made up for the test, as every
    pillar works on Linux.)"""
    from alankar import platforms
    made_up = platforms.WindowsOnly("windows", "windows, buttons, text boxes and menus", "Windows' own controls",
                                    "GTK 4", ("CreateWindow",))
    monkeypatch.setitem(platforms.BY_NODE, "CreateWindow", [made_up])
    source = 'show "start"\ncreate a window called Talk\nadd a button called go showing "Go"\n'
    with pytest.raises(AlankarError) as refused:
        build(source, tmp_path / "window", target="linux")
    assert refused.value.line == 2
    assert "windows, buttons" in refused.value.what and "Linux" in refused.value.what
    assert "GTK 4" in refused.value.why


def _loads_when_used(exe: Path) -> tuple[list[str], list[str]]:
    """The libraries a program for Linux is linked with (its ELF's NEEDED), and those it loads when it first uses
    them (alankar/bridges/linux/lazy.py)."""
    from alankar.understand.program import read_program
    program = read_program(exe)
    return ([name for name in program.libraries if name not in program.loaded_when_used],
            sorted(program.loaded_when_used))


def test_a_program_with_a_window_uses_gtk_on_linux(tmp_path):
    """A window: on Linux, GTK 4, so the program is linked with glibc dynamically, and loads GTK when it first opens
    a window (building it needs no GTK at all); from Windows, it can't be built for Linux (GTK is Linux's own), and
    says where it can be."""
    from alankar.bridges.linux import builds_with
    source = 'create a window called Talk\nadd a button called go showing "Go"\n'
    if sys.platform != "linux":
        with pytest.raises((AlankarError, BuildError)) as refused:
            build(source, tmp_path / "window", target="linux")
        assert "can only be built on Linux" in str(refused.value)
        return
    if not builds_with(["gtk4"]):
        pytest.skip("From Alankar's source, building GTK 4's bridge needs its headers (sudo apt install "
                    "libgtk-4-dev); a release has it prebuilt")
    linked, loaded = _loads_when_used(build(source, tmp_path / "window", target="linux").exe)
    assert "libc.so.6" in linked and not any(name.startswith("libgtk") for name in linked)
    assert "libgtk-4.so.1" in loaded


def test_steps_for_windows_only_are_left_out_of_a_linux_build(tmp_path):
    source = ('if building for windows:\n    try to get the page at "http://example.com/"; if that fails:\n'
              '        show "no connection"\nshow "ok"\n')
    assert build(source, tmp_path / "fine", target="linux").exe.is_file()


def test_a_map_window_uses_gtk_and_cairo_on_linux(tmp_path):
    """A map in a window: on Linux, drawn by cairo in GTK 4's window, so the program is linked with glibc, and loads
    GTK and cairo when it first uses them; a program that only measures distances stays one static file."""
    source = 'home is a place "Home" at latitude 51.5 and longitude 0\nshow home in a window\n'
    if sys.platform != "linux":
        from alankar.errors import BuildError
        with pytest.raises((AlankarError, BuildError)) as refused:
            build(source, tmp_path / "map", target="linux")
        assert "can only be built on Linux" in str(refused.value)
        return
    from alankar.bridges.linux import builds_with
    if not builds_with(["gtk4", "cairo"]):
        pytest.skip("From Alankar's source, building the maps' bridge for windows needs GTK 4's and cairo's headers "
                    "(sudo apt install libgtk-4-dev); a release has it prebuilt")
    linked, loaded = _loads_when_used(build(source, tmp_path / "map", target="linux").exe)
    assert "libc.so.6" in linked and not any(name.startswith(("libgtk", "libcairo")) for name in linked)
    assert "libgtk-4.so.1" in loaded and "libcairo.so.2" in loaded


@pytest.mark.parametrize("pillar, source", [
    ("science", "use the symbols x and y\nf is x squared plus 3 times x minus 4\nshow f factored\n"),
    ("music", 'n is a note "A4" for 1 second\nshow n\'s length\n'),
    ("maps", 'a is a place "a" at latitude 1 and longitude 2\nshow the distance from a to a\n'),
    ("robotics", 'use the robot "arm"\nmove the hand to 20, 0, 15\n'),
    ("healthcare", 'heart is a made up heart signal of 70 beats a minute for 10 seconds\nshow heart\'s rate\n'),
    ("website", 'serve a website on port 8000\nwhen someone asks for /:\n    reply with "hi"\n'),
    ("records", 'keep what is remembered\nremember a visit with who "Asha"\nshow every visit\n'),
])
def test_alankars_own_bridges_build_for_linux(tmp_path, pillar, source):
    assert elf_facts(build(source, tmp_path / pillar, target="linux").exe)["machine"] == 62


def test_security_builds_for_linux_with_libsodium_built_from_source(tmp_path):
    from alankar.tools.install import sodium_linux_installed
    if not sodium_linux_installed():
        pytest.skip("libsodium isn't built for Linux (alankar install security, or security-for-linux on Windows)")
    source = 'show the SHA-256 of "abc"\nshow the MD5 of "abc"\n'
    assert elf_facts(build(source, tmp_path / "security", target="linux").exe)["machine"] == 62


# --- Running them: on Linux itself, or (on Windows) in WSL's Ubuntu ------------------------------------------------

DISTRIBUTION = "Ubuntu"


def _linux_path(path: Path) -> str:
    """C:\\dev\\x -> /mnt/c/dev/x (how WSL sees Windows' drives)."""
    path = Path(path).resolve()
    if sys.platform.startswith("linux"):
        return str(path)
    path = Path(str(path).removeprefix("\\\\?\\"))  # (\\?\C:\..., Windows' way of writing long paths)
    drive, rest = path.drive, path.as_posix()[len(path.drive):]
    return f"/mnt/{drive.rstrip(':').lower()}{rest}"


def _wsl_works() -> bool:
    try:
        done = subprocess.run(["wsl.exe", "-d", DISTRIBUTION, "--", "true"], capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


@pytest.fixture(scope="session")
def linux():
    """Runs programs built for Linux: here, on Linux; on Windows, in WSL's Ubuntu (skipped if it isn't there)."""
    if not sys.platform.startswith("linux") and not _wsl_works():
        pytest.skip(f"Running programs for Linux on Windows needs WSL with {DISTRIBUTION} (wsl --install -d "
                    f"{DISTRIBUTION}); building them was checked above.")
    return run_on_linux


def run_on_linux(jobs: list[dict], work: Path) -> list[dict]:
    """Each job: program (a Path), folder (a Path), and optionally typed, words, environment, seconds."""
    import json
    given = [{**job, "program": _linux_path(job["program"]), "folder": _linux_path(job["folder"])} for job in jobs]
    asked, answered = work / "jobs.json", work / "results.json"
    asked.write_text(json.dumps(given), encoding="utf-8")
    runner = Path(__file__).parent / "linux_runner.py"
    if sys.platform.startswith("linux"):
        command = [sys.executable, str(runner), str(asked), str(answered)]
    else:  # (the paths go to WSL as words: never through a shell, which would change them)
        command = ["wsl.exe", "-d", DISTRIBUTION, "--exec", "python3", _linux_path(runner), _linux_path(asked),
                   _linux_path(answered)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads(answered.read_text(encoding="utf-8"))


def _expected_programs() -> list[tuple[Path, Path, int]]:
    """Every parity and edge program with the output it must show: (program, expected output, exit code)."""
    from alankar.tools.parity import expected_file
    found = []
    for program in sorted((ROOT / "tests" / "parity").glob("*.alk")):
        if program.with_suffix(".out").exists():
            found.append((program, expected_file(program, ".out", "linux"), 0))
    for program in sorted(p for p in (ROOT / "tests" / "edge").glob("*.alk") if not p.name.endswith(".linux.alk")):
        exit_file = expected_file(program, ".exit", "linux")
        found.append((program, expected_file(program, ".out", "linux"),
                      int(exit_file.read_text()) if exit_file.exists() else 0))
    return found


PROGRAMS = _expected_programs()


@pytest.fixture(scope="module")
def ran_on_linux(linux, tmp_path_factory):
    """Every parity and edge program, built for Linux (from here) and run there: name -> (what it showed, code), or
    the mistake that stopped it being built."""
    from concurrent.futures import ThreadPoolExecutor
    from alankar.compiler import read_source
    work = tmp_path_factory.mktemp("linux-programs")

    def built(item):
        from alankar.tools.parity import expected_file
        program = expected_file(item[0], ".alk", "linux")  # (NAME.linux.alk: one about Windows' own commands)
        try:
            return build(read_source(program), work / program.parent.name / item[0].stem, path=program,
                         target="linux").exe
        except AlankarError as mistake:
            return mistake

    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(built, PROGRAMS))
    jobs, names = [], []
    for (program, _, _), exe in zip(PROGRAMS, made):
        if isinstance(exe, Path):
            typed = program.with_suffix(".in")
            jobs.append({"program": exe, "folder": work / "run" / program.parent.name / program.stem,
                         "typed": typed.read_text(encoding="utf-8") if typed.exists() else "",
                         "environment": {"XDG_DATA_HOME": _linux_path(work / "data")}})  # (its own Trash)
            names.append(program)
    results = dict(zip(names, run_on_linux(jobs, work))) if jobs else {}
    return {program: results.get(program, exe) for (program, _, _), exe in zip(PROGRAMS, made)}


@pytest.mark.parametrize("program, expected, code", PROGRAMS, ids=lambda v: v.stem if isinstance(v, Path) else "")
def test_built_for_linux_it_shows_exactly_what_it_should(ran_on_linux, program, expected, code):
    got = ran_on_linux[program]
    if isinstance(got, WindowsOnlyForNow):
        pytest.skip(reason(got.entry))
    if isinstance(got, AlankarError):
        from alankar.tools.parity import read_concept
        if program.parent.name == "parity" and read_concept(program).by_design:
            return  # (refused by design, on Linux as on Windows)
        pytest.fail(f"it wasn't built for Linux: {got}")
    shown = got["out"] + (got["err"] if program.parent.name == "parity" or code else "")
    assert shown.replace("\r\n", "\n") == expected.read_text(encoding="utf-8"), got["err"]
    if program.parent.name == "edge":  # (parity says what a program shows, not how it ends)
        assert got["code"] == code, got["err"]


def test_a_sentence_that_goes_too_deep_stops_with_a_message(linux, tmp_path):
    """Linux sends SIGSEGV when the stack runs out; windows_api.c turns it into what Windows says, so Alankar's
    message is shown and the program stops with code 1, as on Windows. The stack is 256 MB, as on Windows."""
    source = ('show "start"\nto deep a number:\n    give back 1 plus (deep (number plus 1))\nshow deep 1\n'
              'to depth a number:\n    if number is 0:\n        give back 0\n    give back 1 plus (depth (number minus 1))\n')
    exe = build(source, tmp_path / "deep", target="linux").exe
    [result] = linux([{"program": exe, "folder": tmp_path / "run"}], tmp_path)
    assert result["out"] == "start\n"
    assert result["err"].startswith("The program went too deep: a sentence used itself")
    assert result["code"] == 1
    deep_enough = build('to depth a number:\n    if number is 0:\n        give back 0\n'
                        '    give back 1 plus (depth (number minus 1))\nshow depth 1000000\n', tmp_path / "million",
                        target="linux").exe  # (a million deep fits in 256 MB, as on Windows; Linux's own 8 MB doesn't)
    [result] = linux([{"program": deep_enough, "folder": tmp_path / "run"}], tmp_path)
    assert (result["out"], result["code"]) == ("1000000\n", 0), result["err"]


def test_the_words_after_its_name_arrive_as_they_were_typed(linux, tmp_path):
    source = "words is the words typed after the program's name\nshow the length of words\nfor each word in words:\n    show word\n"
    exe = build(source, tmp_path / "words", target="linux").exe
    [result] = linux([{"program": exe, "folder": tmp_path / "run", "words": ["one", "two words", "नमस्ते", ""]}],
                     tmp_path)
    assert result["out"] == "4\none\ntwo words\nनमस्ते\n\n", result["err"]


def test_a_deleted_file_goes_to_the_trash(linux, tmp_path):
    """On Windows a deleted file goes to the Recycle Bin; on Linux, to the desktop's Trash, with the note a file
    manager reads to put it back (the freedesktop.org Trash specification)."""
    source = 'write "keep me" to the file "note.txt"\ndelete the file "note.txt"\nshow "gone"\n'
    exe = build(source, tmp_path / "trash", target="linux").exe
    [result] = linux([{"program": exe, "folder": tmp_path / "run",
                       "environment": {"XDG_DATA_HOME": _linux_path(tmp_path / "data")}}], tmp_path)
    assert result["out"] == "gone\n", result["err"]
    assert not (tmp_path / "run" / "note.txt").exists()
    assert (tmp_path / "data" / "Trash" / "files" / "note.txt").read_text() == "keep me\n"
    info = (tmp_path / "data" / "Trash" / "info" / "note.txt.trashinfo").read_text()
    assert info.startswith("[Trash Info]\nPath=/") and "note.txt\nDeletionDate=" in info


def test_the_status_page_lists_exactly_what_is_windows_only():
    """docs/linux-status.md's table comes from alankar/platforms.py: change that, then the page."""
    from alankar.platforms import markdown_table
    page = (ROOT / "docs" / "linux-status.md").read_text(encoding="utf-8")
    assert markdown_table() in page, "docs/linux-status.md's table is out of date: paste alankar.platforms.markdown_table()"


def test_finding_text_in_text_is_right(linux, tmp_path):
    """windows_api.c's own strstr, strcspn and strlen (Zig's C library's are slow: see there) give the same
    answers as the plainest way, for 200,000 random texts and parts at every alignment."""
    from alankar.bridges.linux import FLAGS, LINK_FLAGS
    exe = tmp_path / "string_check"
    done = subprocess.run([sys.executable, "-m", "ziglang", "cc", *FLAGS, *LINK_FLAGS, "-o", str(exe),
                           str(ROOT / "alankar" / "bridges" / "linux" / "windows_api.c"),
                           str(ROOT / "tests" / "linux_string_check.c")], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    [result] = linux([{"program": exe, "folder": tmp_path / "run"}], tmp_path)
    assert (result["out"], result["code"]) == ("600000 checks\n", 0), result["err"]


@pytest.mark.timing
def test_splitting_a_long_text_into_lines_is_quick(linux, tmp_path):
    """100,000 lines, split: each piece is found where it is (it took 8 seconds when finding the next line break
    read to the end of the text each time; on Windows it takes a few hundredths of a second)."""
    source = ('write "0" to the file numbers.txt\nfor each n from 1 to 100000:\n'
              '    add n times 3 to the end of the file numbers.txt\nread the file numbers.txt and call it text\n'
              'show the length of split text by lines\nshow the length of split text by ","\n')
    exe = build(source, tmp_path / "lines", target="linux").exe
    [result] = linux([{"program": exe, "folder": tmp_path / "run", "seconds": 5}], tmp_path)
    assert (result["out"], result["code"]) == ("100001\n1\n", 0), result["err"]


def test_a_folder_is_listed_by_name_as_on_windows(tmp_path):
    """A folder's files come in the order Windows (NTFS) lists them: by name, small letters taken as capitals, on
    Linux too (where the disk keeps them in no order)."""
    files = tmp_path / "files"
    files.mkdir()
    for name in ["b.txt", "Zebra.txt", "a10.txt", "A2.txt", "_under.txt", "éclair.txt", "Apple.txt", "a1.txt"]:
        (files / name).write_text("x", encoding="utf-8")
    exe = build('for each name in the folder "files":\n    show name\n', tmp_path / "listing").exe
    shown = subprocess.run([str(exe)], capture_output=True, cwd=tmp_path, timeout=60).stdout.decode("utf-8").split()
    assert shown == ["a1.txt", "a10.txt", "A2.txt", "Apple.txt", "b.txt", "Zebra.txt", "_under.txt", "éclair.txt"]


# --- Linux's own libraries, loaded when first used (alankar/bridges/linux/lazy.py) ----------------------------------

TRY_TABLE = [  # (zlib and libm: on every Ubuntu, even a minimal one; and one no computer has)
    {"key": "z", "what": "compressing (zlib)", "names": ["libz.so.1"], "packages": ["zlib1g"], "functions": ["crc32"]},
    {"key": "m", "what": "maths", "names": ["libm.so.6"], "packages": ["libc6"], "functions": ["pow", "ldexp"]},
    {"key": "none", "what": "a test's made-up library", "names": ["libalankar-not-here.so.9"],
     "packages": ["libc6"], "functions": ["alk_not_here"]},
]
TRY_MAIN = r"""
#include <stdio.h>
unsigned long crc32(unsigned long crc, const unsigned char *bytes, unsigned length);
double pow(double x, double y);
double ldexp(double x, int e);
int alk_not_here(void);
volatile double base = 1.5, power = 2.0, fraction = 0.75;   /* (volatile: not worked out when compiled) */
volatile int shift = 3;
int main(int argc, char **argv) {
    printf("%lx %.1f %.1f\n", crc32(0, (const unsigned char *)"abc", 3), pow(base, power), ldexp(fraction, shift));
    if (argc > 1) printf("%d\n", alk_not_here());
    return 0;
}
"""


def _with_lazy_libraries(tmp_path) -> Path:
    from alankar.bridges.linux import BRIDGE_GLIBC, zig
    from alankar.bridges.linux.lazy import lazy_objects
    target = f"x86_64-linux-gnu.{BRIDGE_GLIBC}"
    (tmp_path / "main.c").write_text(TRY_MAIN, encoding="utf-8")
    piece = tmp_path / "main.o"
    done = subprocess.run([*zig(), "cc", "-target", target, "-c", str(tmp_path / "main.c"), "-o", str(piece)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    lazy = lazy_objects([piece], TRY_TABLE)
    assert len(lazy) == 2
    exe = tmp_path / "lazy"
    done = subprocess.run([*zig(), "cc", "-target", target, "-o", str(exe), str(piece), *map(str, lazy)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return exe


def test_a_program_names_only_the_libraries_it_calls():
    from alankar.bridges.linux.lazy import lazy_source
    text = lazy_source({"crc32"}, TRY_TABLE)
    assert '"libz.so.1"' in text and "libm.so.6" not in text and "alk_not_here" not in text


def test_a_library_is_loaded_when_first_used_and_its_calls_arrive_whole(tmp_path):
    """crc32 (whole numbers and a pointer), pow and ldexp (floating point in xmm registers, and an int beside one),
    through trampolines: built with no -l and no headers of theirs, and each library is loaded on the first call."""
    exe = _with_lazy_libraries(tmp_path)
    if not sys.platform.startswith("linux"):
        return
    linked, loaded = _loads_when_used(exe)
    assert not any(name.startswith("libz") for name in linked)
    assert loaded == ["libalankar-not-here.so.9", "libm.so.6", "libz.so.1"]   # (named: loaded only if called)
    done = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert (done.stdout, done.returncode) == ("352441c2 2.2 6.0\n", 0), done.stderr


def test_a_missing_library_says_what_is_missing_and_installs_nothing_unasked(tmp_path):
    """Not at a terminal, it can't ask: it says which library is missing, what for, the package that brings it and
    the command, and stops; nothing is installed."""
    if not sys.platform.startswith("linux"):
        pytest.skip("runs the program on Linux")
    exe = _with_lazy_libraries(tmp_path)
    done = subprocess.run([str(exe), "missing"], capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL)
    assert done.returncode == 1 and done.stdout.startswith("352441c2")
    said = done.stderr
    assert "a test's made-up library" in said and "libalankar-not-here.so.9" in said
    if Path("/usr/bin/apt-cache").exists():
        assert "sudo apt install libc6" in said and "Run that, then run the program again." in said
    else:
        assert "package manager" in said
    assert "Installed" not in said and "Install it now?" not in said
