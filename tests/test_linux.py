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
from alankar.errors import AlankarError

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
    assert "for Linux" in done.stdout


def test_the_internet_is_refused_by_its_line_on_linux(tmp_path):
    source = 'show "start"\ntry to get the page at "http://example.com/"; if that fails:\n    show "no connection"\n'
    with pytest.raises(AlankarError) as refused:
        build(source, tmp_path / "net", target="linux")
    assert refused.value.line == 2
    assert "the internet" in refused.value.what and "Linux" in refused.value.what
    assert "libcurl" in refused.value.why


def test_steps_for_windows_only_are_left_out_of_a_linux_build(tmp_path):
    source = ('if building for windows:\n    try to get the page at "http://example.com/"; if that fails:\n'
              '        show "no connection"\nshow "ok"\n')
    assert build(source, tmp_path / "fine", target="linux").exe.is_file()


@pytest.mark.parametrize("pillar, source, says", [
    ("security", 'ask "Password?" and call it password\nencrypt the file "a.txt" with the password password\n',
     "Encryption"),
    ("science", "use the symbols x and y\nf is x squared plus 3 times x minus 4\nshow f factored\n", "Algebra"),
])
def test_windows_only_pillars_say_so_for_linux(tmp_path, pillar, source, says):
    with pytest.raises(AlankarError) as refused:
        build(source, tmp_path / pillar, target="linux")
    assert says in refused.value.what and "linux" in refused.value.what
