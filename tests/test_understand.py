"""Understanding your own programs (the security and encryption pillar's tools): the functions in a program, its
machine instructions, and a plain-English outline, all from the built program alone. The milestone: a readable
outline of one of the examples, with its source removed. And the plan's boundary: only programs you own, never
changed, never a packed or protected one."""

import hashlib
import shutil
from pathlib import Path

import pytest

from alankar.compiler import build
from alankar.errors import AlankarError
from alankar.tools.cli import main as cli
from alankar.understand.outline import examine, functions_text, instructions_text, outline_text

EXAMPLES = Path(__file__).parents[1] / "examples"


def built_example(name: str, tmp_path: Path) -> Path:
    """The example built, and then its source taken away: only the program is left."""
    source = (EXAMPLES / f"{name}.alk").read_text(encoding="utf-8")
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    program.unlink()
    return exe


@pytest.mark.windows_only("it reads Windows programs (PE files); reading Linux programs (ELF) is to come")
def test_milestone_a_readable_outline_of_an_example_with_its_source_removed(tmp_path):
    exe = built_example("point_of_sale", tmp_path)
    assert not list(tmp_path.glob("*.alk"))
    before = hashlib.sha256(exe.read_bytes()).hexdigest()
    outline = outline_text(examine(exe))
    print(outline)
    assert "Made with Alankar" in outline
    assert "USER32.dll: windows, buttons and menus" in outline
    assert "It opens a window" in outline
    for label in ("Choose an item, then click Add.", "Add to basket", "Total: 0", "Print receipt",
                  "Empty the basket"):
        assert f'puts a part in the window showing "{label}"' in outline, label
    assert '"Tea", "Coffee", "Cake", "Sandwich"' in outline
    assert "It waits for clicks and keys." in outline
    assert 'works with the file "receipt.txt"' in outline
    # the program's own lines, which it keeps to say which line stopped it
    assert "line 25: write \"Receipt\" to the file receipt.txt" in outline
    assert "line 28: add \"Total: \" joined with sum to the end of the file receipt.txt" in outline
    assert hashlib.sha256(exe.read_bytes()).hexdigest() == before  # (read, never changed)


@pytest.mark.windows_only("it reads Windows programs (PE files); reading Linux programs (ELF) is to come")
def test_an_outline_says_what_is_asked_and_shown(tmp_path):
    outline = outline_text(examine(built_example("ask_my_name_age", tmp_path)))
    assert '1. It sets the console to show text in any language (UTF-8).' in outline
    assert 'It asks "What is your name? " and keeps what is typed.' in outline
    assert 'It asks "What is your age? " and keeps what is typed.' in outline
    assert '"Hello, "' in outline  # (written into memory a few bytes at a time: put back together)
    assert outline.index("What is your name") < outline.index("What is your age") < outline.index("Hello, ")


@pytest.mark.windows_only("it reads Windows programs (PE files); reading Linux programs (ELF) is to come")
def test_the_functions_and_their_machine_instructions(tmp_path):
    examined = examine(built_example("ask_my_name_age", tmp_path))
    listing = functions_text(examined)
    assert "main (the program's own steps)" in listing
    assert '"What is your name? "' in listing
    assert "--all lists them too" in listing
    everything = functions_text(examined, every=True)
    assert "start (where Windows starts the program" in everything and "WriteFile (in KERNEL32.dll)" in everything
    main = instructions_text(examined, "main")
    assert main.startswith("main (the program's own steps) at 0x")
    assert '; SetConsoleOutputCP (in KERNEL32.dll)' in main
    assert '; "What is your name? "' in main
    assert examined.analysis.main.start == examined.program.code.address  # (Alankar puts main first)
    by_address = instructions_text(examined, f"0x{examined.analysis.main.start:X}")
    assert by_address == main
    with pytest.raises(AlankarError, match="No function is at"):
        instructions_text(examined, "0x10")


@pytest.mark.windows_only("it reads Windows programs (PE files); reading Linux programs (ELF) is to come")
def test_the_commands(tmp_path, capsys):
    exe = built_example("ask_my_name_age", tmp_path)
    assert cli(["outline", str(exe)]) == 0
    assert 'asks "What is your name? "' in capsys.readouterr().out
    assert cli(["functions", str(exe)]) == 0
    assert "main (the program's own steps)" in capsys.readouterr().out
    assert cli(["instructions", str(exe), "--function", "main"]) == 0
    assert "SetConsoleOutputCP" in capsys.readouterr().out


def test_a_program_alankar_did_not_build_needs_mine(tmp_path, capsys):
    other = Path(r"C:\Windows\System32\where.exe")
    if not other.exists():
        pytest.skip("no where.exe here")
    copy = tmp_path / "where.exe"
    shutil.copy2(other, copy)
    with pytest.raises(AlankarError, match="wasn't built by Alankar, so I don't know it is yours"):
        examine(copy)
    assert cli(["outline", str(copy)]) == 1
    assert "--mine" in capsys.readouterr().err
    examined = examine(copy, mine=True)  # (yours, or you may examine it: read, but its own steps aren't known)
    assert examined.analysis.main is None
    assert "wasn't built by Alankar, so I don't know where its own steps start" in outline_text(examined)


@pytest.mark.windows_only("it reads Windows programs (PE files); reading Linux programs (ELF) is to come")
def test_a_packed_program_is_refused_even_with_mine(tmp_path):
    exe = built_example("ask_my_name_age", tmp_path)
    data = bytearray(exe.read_bytes())
    at = data.index(b".text\0\0\0")
    data[at:at + 8] = b"UPX0\0\0\0\0"  # (named as UPX names the code it packs)
    packed = tmp_path / "packed.exe"
    packed.write_bytes(bytes(data))
    for mine in (False, True):
        with pytest.raises(AlankarError, match="packed or protected: it was packed with UPX"):
            examine(packed, mine=mine)


def test_not_a_program(tmp_path):
    (tmp_path / "notes.exe").write_text("hello", encoding="utf-8")
    with pytest.raises(AlankarError, match="isn't a Windows program"):
        examine(tmp_path / "notes.exe")
