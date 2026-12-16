"""'alankar run' (and Alankar Studio's Run) keeps the programs it builds (alankar/saved_runs.py): the same program,
with nothing it depends on changed, runs again without being built again; anything different is built again; a
missing or damaged saved program is built again without a word; they stay under a size limit in Alankar's cache
folder, and 'alankar clear-runs' deletes them."""

import json
import os
from pathlib import Path

import pytest

import alankar
import alankar.saved_runs as saved_runs
import alankar.tools.cli as cli
from alankar.errors import AlankarError

HELLO = 'show "Hello from a saved program"\n'


@pytest.fixture
def builds(tmp_path, monkeypatch):
    """Saving turned on (tests/conftest.py turns it off for every other test), in this test's own folder; and every
    real build, counted."""
    monkeypatch.setenv(saved_runs.SETTING, str(saved_runs.LIMIT_MB))
    monkeypatch.setattr(saved_runs, "folder", lambda: tmp_path / "runs")
    made, real = [], cli.build
    monkeypatch.setattr(cli, "build", lambda source, exe, **how: made.append(Path(exe)) or real(source, exe, **how))
    return made


def program(tmp_path: Path, text: str, name: str = "hello.alk") -> Path:
    file = tmp_path / "programs" / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return file


def run(file: Path, capfd, times: Path | None = None) -> tuple[int, str, str]:
    code = cli._run(file.read_text(encoding="utf-8"), file, times_file=times)
    said = capfd.readouterr()
    return code, said.out, said.err


def saved(tmp_path: Path) -> list[Path]:
    runs = tmp_path / "runs"
    return sorted(runs.iterdir()) if runs.is_dir() else []


def built_seconds(times: Path) -> float:
    return float(dict(line.split("=") for line in times.read_text(encoding="ascii").split())["built"])


def test_the_second_run_reuses_the_saved_program(builds, tmp_path, capfd):
    file = program(tmp_path, HELLO)
    first, second = tmp_path / "first.txt", tmp_path / "second.txt"
    assert run(file, capfd, first) == (0, "Hello from a saved program\n", "")
    assert len(builds) == 1
    [entry] = saved(tmp_path)
    assert sorted(p.name for p in entry.iterdir()) == ["hello.exe" if os.name == "nt" else "hello", "saved.json"]
    assert run(file, capfd, second) == (0, "Hello from a saved program\n", "")
    assert len(builds) == 1   # (not built again)
    assert built_seconds(second) < built_seconds(first)
    print(f"built in {built_seconds(first):.3f} s, then ready in {built_seconds(second):.3f} s")


def test_a_changed_text_is_built_again_and_each_text_keeps_its_own(builds, tmp_path, capfd):
    file = program(tmp_path, HELLO)
    run(file, capfd)
    file.write_text('show "Changed"\n', encoding="utf-8")
    assert run(file, capfd)[1] == "Changed\n" and len(builds) == 2
    file.write_text(HELLO, encoding="utf-8")   # (back as it was: that build is still saved)
    assert run(file, capfd)[1] == "Hello from a saved program\n" and len(builds) == 2
    assert len(saved(tmp_path)) == 2


def test_the_same_text_somewhere_else_is_built_again(builds, tmp_path, capfd):
    run(program(tmp_path, HELLO), capfd)
    run(program(tmp_path / "elsewhere", HELLO), capfd)
    assert len(builds) == 2


def test_every_setting_and_alankar_itself_are_part_of_the_fingerprint(tmp_path, monkeypatch):
    file = program(tmp_path, HELLO)
    settings = dict(optimise=3, testing=False, for_this_computer=True, target="windows", program="hello.exe")
    base = saved_runs.key(HELLO, file, settings)
    assert saved_runs.key(HELLO, file, dict(settings)) == base   # (the same: the same fingerprint)
    different = [saved_runs.key(HELLO + "\n", file, settings), saved_runs.key(HELLO, file.with_name("x.alk"), settings)]
    for name, value in (("optimise", 2), ("testing", True), ("for_this_computer", False), ("target", "linux"),
                        ("program", "other.exe")):
        different.append(saved_runs.key(HELLO, file, {**settings, name: value}))
    with monkeypatch.context() as m:
        m.setattr(alankar, "__version__", "9.9.9")
        different.append(saved_runs.key(HELLO, file, settings))
    with monkeypatch.context() as m:
        from alankar.backend import llvm_backend
        m.setattr(llvm_backend, "this_computer", lambda: ("another-processor", "+avx512f", "generic"))
        different.append(saved_runs.key(HELLO, file, settings))
    with monkeypatch.context() as m:
        m.setenv("ALANKAR_USE_MSVC", "1")   # (an Alankar setting)
        different.append(saved_runs.key(HELLO, file, settings))
    with monkeypatch.context() as m:   # (one of Alankar's own files changed, with the same version number)
        package = tmp_path / "package"
        (package / "backend").mkdir(parents=True)
        (package / "backend" / "llvm_backend.py").write_text("# one\n", encoding="utf-8")
        m.setattr(saved_runs, "_PACKAGE", package)
        before = saved_runs.key(HELLO, file, settings)
        (package / "backend" / "llvm_backend.py").write_text("# two, longer\n", encoding="utf-8")
        different += [before, saved_runs.key(HELLO, file, settings)]
    assert len(set(different + [base])) == len(different) + 1, "each change gives a fingerprint of its own"
    with monkeypatch.context() as m:   # (where work is done, and the size limit, change no program)
        m.setenv("ALANKAR_WORK_FOLDER", str(tmp_path / "w"))
        m.setenv(saved_runs.SETTING, "5")
        assert saved_runs.key(HELLO, file, settings) == base


def test_a_changed_file_the_program_uses_is_built_again(builds, tmp_path, capfd):
    helpers = program(tmp_path, "to double a number:\n    give back number times 2\n", "helpers.alk")
    file = program(tmp_path, "use the sentences from helpers.alk\nshow double 21\n", "main.alk")
    assert run(file, capfd)[1] == "42\n"
    [entry] = saved(tmp_path)
    depends = json.loads((entry / saved_runs.MANIFEST).read_text(encoding="utf-8"))["depends on"]
    assert {"kind": "file", "path": str(helpers.resolve())} in [{k: d[k] for k in ("kind", "path")} for d in depends]
    assert run(file, capfd)[1] == "42\n" and len(builds) == 1   # (nothing changed: not built again)
    helpers.write_text("to double a number:\n    give back number times 3\n", encoding="utf-8")
    assert run(file, capfd)[1] == "63\n" and len(builds) == 2   # (the main program's text is the same)
    assert run(file, capfd)[1] == "63\n" and len(builds) == 2
    helpers.unlink()   # (gone: built again, and the mistake says so)
    with pytest.raises(AlankarError):
        run(file, capfd)


def _object_file(file: Path, answer: int) -> None:
    from llvmlite import binding as llvm
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()
    triple = llvm.get_process_triple()
    module = llvm.parse_assembly(f'target triple = "{triple}"\ndefine i64 @answer() {{ ret i64 {answer} }}\n')
    machine = llvm.Target.from_triple(triple).create_target_machine(reloc="default", codemodel="default")
    file.write_bytes(machine.emit_object(module))


@pytest.mark.skipif(os.name != "nt", reason="(a .obj file: a C function's object file on Windows)")
def test_a_changed_c_object_file_is_built_again(builds, tmp_path, capfd):
    file = program(tmp_path, "use the C function answer from answer.obj, which takes nothing and gives back a whole "
                             "number\nshow answer\n")
    _object_file(file.parent / "answer.obj", 41)
    assert run(file, capfd)[1] == "41\n" and run(file, capfd)[1] == "41\n" and len(builds) == 1
    _object_file(file.parent / "answer.obj", 42)   # (only the linker reads it: it is still noticed)
    assert run(file, capfd)[1] == "42\n" and len(builds) == 2


@pytest.mark.parametrize("damage", ["program deleted", "program changed", "record deleted", "record garbled",
                                    "record of another program"])
def test_a_missing_or_damaged_saved_program_is_built_again_without_a_word(builds, tmp_path, capfd, damage):
    file = program(tmp_path, HELLO)
    run(file, capfd)
    [entry] = saved(tmp_path)
    exe = next(p for p in entry.iterdir() if p.name != saved_runs.MANIFEST)
    record = entry / saved_runs.MANIFEST
    if damage == "program deleted":
        exe.unlink()
    elif damage == "program changed":
        exe.write_bytes(exe.read_bytes()[:-1] + b"\x01")
    elif damage == "record deleted":
        record.unlink()
    elif damage == "record garbled":
        record.write_text("{not json", encoding="utf-8")
    else:
        record.write_text(json.dumps({"program": "another.exe"}), encoding="utf-8")
    assert run(file, capfd) == (0, "Hello from a saved program\n", "")   # (nothing said about it)
    assert len(builds) == 2
    assert run(file, capfd) == (0, "Hello from a saved program\n", "") and len(builds) == 2   # (saved again)


def test_its_warnings_are_shown_each_time_it_runs(builds, tmp_path, capfd):
    file = program(tmp_path, 'do this 2 times:\n    stop\n    show "never"\n')
    first = run(file, capfd)
    second = run(file, capfd)
    assert "This step can never run" in first[2] and second == first and len(builds) == 1


def test_a_file_looked_for_counts_whether_it_is_there_or_not(tmp_path):
    # (0.1.4: a game's picture is only looked for, not opened, before it is built: missing is recorded too, so its
    # coming later is a change; outside a watched build, looking for one records nothing)
    picture = tmp_path / "game" / "player.png"
    picture.parent.mkdir()
    saved_runs.looked_for(picture)
    with saved_runs._watching() as seen:
        saved_runs.looked_for(picture)
    assert saved_runs._depends_on(seen, tmp_path / "work") == [
        {"kind": "file", "path": str(picture.resolve()), "holds": "missing"}]
    picture.write_bytes(b"a picture")
    with saved_runs._watching() as seen:
        saved_runs.looked_for(picture)
    [depended] = saved_runs._depends_on(seen, tmp_path / "work")
    assert depended["holds"] == saved_runs._fingerprint(picture)


def test_a_games_missing_picture_made_later_builds_it_again_without_the_warning(builds, tmp_path, capfd,
                                                                                 monkeypatch):
    # (0.1.4, found on the clean computer: after "Create the missing pictures and sounds", Run reused the saved game,
    # and its warnings and the button came back; 0.1.1 to 0.1.3 kept the warning too, until the text changed)
    from alankar import assets
    from alankar.tools.install import raylib_installed
    if not raylib_installed():
        pytest.skip("raylib isn't installed (alankar install games)")
    for name, value in (("ALANKAR_GAME_HIDDEN", "1"), ("ALANKAR_GAME_FRAMES", "3"), ("ALANKAR_GAME_STEP", "0.1")):
        monkeypatch.setenv(name, value)
    file = program(tmp_path, 'create a game window showing "Coins", 320 by 200\nevery frame:\n'
                             '    fill the screen with black\n    draw the picture "coin.png" at 100, 100\n', "coins.alk")
    first = run(file, capfd)
    assert "coin.png isn't in your game's folder" in first[2] and len(builds) == 1, first
    kept = bool(saved(tmp_path))   # (where a game needs files beside it, it isn't kept: built each time)
    second = run(file, capfd)
    assert "coin.png isn't in your game's folder" in second[2] and len(builds) == (1 if kept else 2)
    (file.parent / "coin.png").write_bytes(assets.data(assets.kind_for("coin.png", "picture"), ".png"))
    third = run(file, capfd)
    assert "isn't in your game's folder" not in third[2] and len(builds) == (2 if kept else 3), third
    assert run(file, capfd)[2] == third[2] and len(builds) == (2 if kept else 4)
    (file.parent / "coin.png").unlink()   # (gone again: built again, and the warning is back)
    assert "coin.png isn't in your game's folder" in run(file, capfd)[2]
    assert len(builds) == (3 if kept else 5)


def test_they_stay_under_the_size_limit_least_recently_run_first(builds, tmp_path, capfd, monkeypatch):
    one, two, three = (program(tmp_path, f'show "{n}"\n', f"{n}.alk") for n in ("one", "two", "three"))
    run(one, capfd)
    run(two, capfd)
    sizes = [saved_runs._size(e) for e in saved(tmp_path)]
    monkeypatch.setenv(saved_runs.SETTING, str((sum(sizes) + max(sizes) // 2) / 1024 / 1024))   # (room for two)
    run(one, capfd)   # (run again: now two was run longest ago)
    run(three, capfd)
    assert len(builds) == 3 and len(saved(tmp_path)) == 2
    run(one, capfd)
    run(three, capfd)
    assert len(builds) == 3   # (one and three were kept)
    run(two, capfd)
    assert len(builds) == 4   # (two had gone, and was built again)
    assert sum(saved_runs._size(e) for e in saved(tmp_path)) <= saved_runs.limit_bytes()


def test_a_limit_of_nothing_keeps_nothing_and_still_runs(builds, tmp_path, capfd, monkeypatch):
    monkeypatch.setenv(saved_runs.SETTING, "0")
    file = program(tmp_path, HELLO)
    assert run(file, capfd)[1] == run(file, capfd)[1] == "Hello from a saved program\n"
    assert len(builds) == 2 and saved(tmp_path) == []


def test_a_program_that_needs_files_beside_it_is_not_kept(tmp_path, monkeypatch):
    monkeypatch.setenv(saved_runs.SETTING, "200")
    monkeypatch.setattr(saved_runs, "folder", lambda: tmp_path / "runs")

    def build(where):
        (where / "library.dll").write_bytes(b"a library")
        (where / "game.exe").write_bytes(b"a program")
        return where / "game.exe", []

    exe, warnings = saved_runs.build_and_save("k" * 40, build, tmp_path / "work")
    assert exe == tmp_path / "work" / "built" / "game.exe" and exe.exists() and warnings == []
    assert not (tmp_path / "runs").exists()


def test_clear_runs_deletes_them_all(builds, tmp_path, capfd):
    run(program(tmp_path, HELLO), capfd)
    run(program(tmp_path, 'show "two"\n', "two.alk"), capfd)
    assert len(saved(tmp_path)) == 2
    assert cli.main(["clear-runs"]) == 0
    said = capfd.readouterr().out
    assert said.startswith("Deleted 2 saved programs (") and str(tmp_path / "runs") in said
    assert saved(tmp_path) == []
    assert cli.main(["clear-runs"]) == 0 and capfd.readouterr().out.startswith("Deleted 0 saved programs (0.0 MB)")
    run(program(tmp_path, HELLO), capfd)
    assert len(builds) == 3   # (built again after clearing)


def test_they_are_kept_in_alankars_own_cache_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "home"))
    assert saved_runs.folder() == tmp_path / "home" / "cache" / "runs"
    monkeypatch.delenv(saved_runs.SETTING, raising=False)
    assert saved_runs.limit_bytes() == saved_runs.LIMIT_MB * 1024 * 1024
    monkeypatch.setenv(saved_runs.SETTING, "not a number")
    assert saved_runs.limit_bytes() == saved_runs.LIMIT_MB * 1024 * 1024
