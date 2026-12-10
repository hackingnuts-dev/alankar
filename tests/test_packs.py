"""Packs (alankar/packs.py): signed add-ons, installed with 'alankar pack add' and used as packages.

The shapes pack in tests/data/packs/shapes was signed by minisign 2.0.1 with a test key (test.pub there), whose
secret key was deleted after signing."""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from alankar import packs
from alankar.compiler import build
from alankar.errors import BuildError
from alankar.packs import PackProblem
from alankar.tools import pack as pack_tool

DATA = Path(__file__).parent / "data" / "packs"
SHAPES = DATA / "shapes"
TEST_KEY_NUMBER = "A8B38A14EE81E99B"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A new Alankar home, with Alankar's signature check already in it (as a release has it)."""
    from alankar.bridges import signatures
    try:
        made = signatures.library_path()
    except BuildError as problem:
        pytest.skip(f"the signature check isn't built here: {problem}")
    folder = tmp_path / "home"
    copy = folder / "signatures" / signatures.prebuilt_name()
    copy.mkdir(parents=True)
    shutil.copy2(made, copy / made.name)
    monkeypatch.setenv("ALANKAR_HOME", str(folder))
    return folder


def _trust_test_key(home):
    (home / "trusted-keys").mkdir(parents=True, exist_ok=True)
    shutil.copy2(DATA / "test.pub", home / "trusted-keys" / f"{TEST_KEY_NUMBER}.pub")


def _copy(tmp_path, name="shapes_copy") -> Path:
    return Path(shutil.copytree(SHAPES, tmp_path / name))


def _run(program: Path, source: str) -> str:
    program.write_text(source, encoding="utf-8")
    exe = build(source, program.with_suffix(".exe"), path=program).exe
    return subprocess.run([str(exe)], capture_output=True, timeout=60).stdout.decode().strip()


def test_versions_alankar_fits():
    assert packs.fits("0.1.0", ">=0.1") and packs.fits("0.1.5", "0.1") and packs.fits("0.2.0", ">=0.1, <0.3")
    assert not packs.fits("0.3.0", ">=0.1, <0.3") and not packs.fits("0.2.0", "0.1") and not packs.fits("0.0.9", ">=0.1")
    assert packs.fits("1.2.3", "==1.2.3") and not packs.fits("1.2.4", "1.2.3")
    with pytest.raises(PackProblem, match="isn't a version"):
        packs.fits("0.1.0", "about 0.1")


def test_alankar_s_own_key_is_trusted_first(home):
    who, key = packs.trusted_keys()[0]
    assert who == "Alankar's own key" and key.number == "3158CAE1E2DD2F8B"


def test_a_pack_signed_with_a_key_nobody_trusted_is_refused(home):
    with pytest.raises(PackProblem, match=f"a key you don't trust \\(number {TEST_KEY_NUMBER}\\).*alankar pack trust"):
        packs.examine(SHAPES)
    assert not (home / "packs").exists()


def test_a_signed_pack_is_installed_and_used_as_a_package(home, tmp_path):
    _trust_test_key(home)
    said = []
    target = packs.install(SHAPES, say=said.append)
    assert target == home / "packs" / "shapes" / "1.0.0"
    assert f"a key you trusted ({TEST_KEY_NUMBER}.pub) (number {TEST_KEY_NUMBER})" in said[1]
    assert "licences: Apache-2.0" in said[2]
    assert packs.problem_with(target) is None
    program = tmp_path / "work" / "areas.alk"
    program.parent.mkdir()
    assert _run(program, "use the shapes package, version 1\nshow square 5\nshow cube 2\n").split() == ["25", "8"]


def test_a_changed_file_an_added_file_or_a_changed_manifest_is_refused(home, tmp_path):
    _trust_test_key(home)
    changed = _copy(tmp_path, "changed")
    (changed / "shapes.alk").write_bytes((changed / "shapes.alk").read_bytes().replace(b"number times number\n",
                                                                                       b"number plus number\n", 1))
    with pytest.raises(PackProblem, match="shapes.alk isn't the file pack.toml lists"):
        packs.examine(changed)
    added = _copy(tmp_path, "added")
    (added / "extra.alk").write_text("show 1\n", encoding="utf-8")
    with pytest.raises(PackProblem, match="files its pack.toml doesn't list: extra.alk"):
        packs.examine(added)
    manifest = _copy(tmp_path, "manifest")
    text = (manifest / "pack.toml").read_bytes().replace(b"squares and cubes", b"squares, cubes")
    (manifest / "pack.toml").write_bytes(text)
    with pytest.raises(PackProblem, match="signature is wrong"):
        packs.examine(manifest)
    assert not (home / "packs").exists()


def test_an_unsigned_pack_only_when_asked_for_by_name(home, tmp_path):
    unsigned = _copy(tmp_path, "unsigned")
    (unsigned / "pack.toml.minisig").unlink()
    with pytest.raises(PackProblem, match="isn't signed.*--unsigned"):
        packs.examine(unsigned)
    target = packs.install(unsigned, unsigned=True, say=lambda *a: None)
    assert "signed = false" in (target / "installed.toml").read_text(encoding="utf-8")
    assert packs.problem_with(target) is None


def test_an_installed_pack_changed_afterwards_is_not_built_in(home, tmp_path):
    _trust_test_key(home)
    target = packs.install(SHAPES, say=lambda *a: None)
    (target / "shapes.alk").write_text("to square a number:\n    give back 0\n", encoding="utf-8")
    assert packs.problem_with(target) == "shapes.alk has been changed since it was installed"
    program = tmp_path / "areas.alk"
    with pytest.raises(Exception, match="The installed shapes pack 1.0.0 can't be used: shapes.alk has been changed"):
        _run(program, "use the shapes package\nshow square 5\n")
    shutil.copy2(SHAPES / "shapes.alk", target / "shapes.alk")
    (target / "notes.txt").write_text("x", encoding="utf-8")
    assert packs.problem_with(target) == "notes.txt was added since it was installed"
    (target / "notes.txt").unlink()
    (target / "pack.toml.minisig").unlink()
    assert packs.problem_with(target) == "its signature (pack.toml.minisig) is gone"


def test_a_pack_s_own_packages_folder_comes_first(home, tmp_path):
    _trust_test_key(home)
    packs.install(SHAPES, say=lambda *a: None)
    mine = tmp_path / "project" / "packages" / "shapes" / "1.0.0"
    mine.mkdir(parents=True)
    (mine / "shapes.alk").write_text("to square a number:\n    give back 7\n", encoding="utf-8")
    assert _run(tmp_path / "project" / "p.alk", "use the shapes package\nshow square 5\n") == "7"


def test_an_alkpack_is_made_from_the_signed_folder_and_installed(home, tmp_path):
    _trust_test_key(home)
    made = packs.zip_pack(_copy(tmp_path), say=lambda *a: None)
    assert made.name == "shapes-1.0.0.alkpack"
    with zipfile.ZipFile(made) as z:
        assert sorted(z.namelist()) == ["pack.toml", "pack.toml.minisig", "shapes.alk", "tests/shapes_test.alk"]
    assert packs.install(made, say=lambda *a: None) == home / "packs" / "shapes" / "1.0.0"


def test_an_alkpack_that_reaches_outside_itself_is_refused(home, tmp_path):
    bad = tmp_path / "bad.alkpack"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("pack.toml", '[pack]\nname = "bad"\nversion = "1.0.0"\nalankar = ">=0.1"\ndescription = "x"\n'
                                'licence = "MIT"\n\n[[file]]\npath = "../evil.alk"\nsize = 1\n'
                                'sha256 = "' + "0" * 64 + '"\nlicence = "MIT"\n')
    with pytest.raises(PackProblem, match="isn't a path a pack may hold"):
        packs.examine(bad, unsigned=True)


def test_libraries_for_each_system_install_only_this_computer_s(home, tmp_path):
    folder = tmp_path / "sys"
    (folder / "systems" / packs.this_system()).mkdir(parents=True)
    (folder / "systems" / "other-arm64").mkdir(parents=True)
    (folder / "systems" / packs.this_system() / "lib.txt").write_text("mine", encoding="utf-8")
    (folder / "systems" / "other-arm64" / "lib.txt").write_text("not mine", encoding="utf-8")
    (folder / "sys.alk").write_text("to double a number:\n    give back number times 2\n", encoding="utf-8")
    (folder / "pack.toml").write_text('[pack]\nname = "sys"\nversion = "1.0.0"\nalankar = ">=0.1"\n'
                                      'description = "x"\nlicence = "MIT"\n', encoding="utf-8")
    packs.make(folder, say=lambda *a: None)
    target = packs.install(folder, unsigned=True, say=lambda *a: None)
    assert (target / "lib.txt").read_text(encoding="utf-8") == "mine"
    assert not (target / "systems").exists()
    assert packs.problem_with(target) is None


def test_a_pack_for_another_alankar_is_refused(home, tmp_path):
    folder = tmp_path / "old"
    folder.mkdir()
    (folder / "old.alk").write_text("show 1\n", encoding="utf-8")
    (folder / "pack.toml").write_text('[pack]\nname = "old"\nversion = "1.0.0"\nalankar = "<0.1"\n'
                                      'description = "x"\nlicence = "MIT"\n', encoding="utf-8")
    packs.make(folder, say=lambda *a: None)
    with pytest.raises(PackProblem, match="works with Alankar <0.1, and this is Alankar"):
        packs.examine(folder, unsigned=True)


def test_with_nobody_to_ask_nothing_is_installed(home):
    _trust_test_key(home)
    said = []
    assert pack_tool.main("add", str(SHAPES), can_ask=False, say=said.append) == 1
    assert said[0].startswith("The shapes pack, version 1.0.0") and "--yes" in said[-1]
    assert not (home / "packs").exists()
    assert pack_tool.main("add", str(SHAPES), can_ask=False, yes=True, say=said.append) == 0


def test_trusting_a_key_says_its_number_and_asks(home):
    said = []
    assert pack_tool.main("trust", str(DATA / "test.pub"), can_ask=False, say=said.append) == 1
    assert packs.trust(DATA / "test.pub", ask=lambda q: False, say=said.append) == 1
    assert not (home / "trusted-keys").exists()
    assert packs.trust(DATA / "test.pub", ask=lambda q: True, say=said.append) == 0
    assert any(TEST_KEY_NUMBER in line for line in said)
    assert (home / "trusted-keys" / f"{TEST_KEY_NUMBER}.pub").is_file()


def test_check_runs_a_pack_s_tests_and_doctor_reports_it(home):
    _trust_test_key(home)
    target = packs.install(SHAPES, say=lambda *a: None)
    said = []
    assert pack_tool.check("shapes", say=said.append) == 0
    assert "passed: tests/shapes_test.alk" in "\n".join(said)
    assert packs.problem_with(target) is None, "running the tests must not write into the pack"
    from alankar.tools.doctor import check_packs
    (finding,) = check_packs()
    assert finding.ok and "its tests pass" in finding.detail
    assert pack_tool.main("remove", "shapes", say=said.append) == 0
    assert packs.installed() == []


def test_the_command_line_lists_packs(home):
    _trust_test_key(home)
    packs.install(SHAPES, say=lambda *a: None)
    done = subprocess.run([sys.executable, "-m", "alankar", "pack", "list"], capture_output=True, text=True,
                          timeout=120, stdin=subprocess.DEVNULL)
    assert done.returncode == 0 and f"shapes 1.0.0: as installed; signed by a key you trusted" in done.stdout
