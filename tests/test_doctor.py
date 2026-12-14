"""alankar doctor: what it checks, and that each missing thing comes with the command that fixes it."""

import json
import sys

import pytest

from alankar.boards import boards
from alankar.tools import cli, doctor
from alankar.tools.doctor import Finding


def test_it_is_a_command():
    assert "doctor" in cli.command_names()


@pytest.mark.parametrize("version, spec, fits", [
    ("0.17.1", "==0.17.1", True), ("0.17.0", "==0.17.1", False), ("0.17.1", "0.17.1", True),
    ("2.1.1", "<3,>=2.1", True), ("3.0.0", "<3,>=2.1", False), ("2.0.9", ">=2.1", False),
    ("0.50.0", ">=0.50", True), ("0.50.0rc1", ">=0.50", True), ("8", ">=8", True),
    ("2.5", "~=2.1", True), ("3.0", "~=2.1", False), ("1.0", "!=1.0", False), ("1.0", "", True),
])
def test_version_specs(version, spec, fits):
    assert doctor.satisfies(version, spec) is fits


def test_requirements_come_from_alankars_own_record():
    reqs = {r.name: r for r in doctor.requirements()}
    assert reqs["ziglang"].spec == "==0.17.1" and reqs["ziglang"].extra == "web"
    assert reqs["llvmlite"].extra == "" and reqs["pygls"].extra == "langserver"
    assert "alankar" not in reqs  # (dev is alankar[langserver,web])
    assert reqs["ziglang"].pip == '"ziglang==0.17.1"'


def test_a_missing_package_says_how_to_install_it_into_this_python(monkeypatch):
    real = doctor.installed_version
    monkeypatch.setattr(doctor, "installed_version", lambda name: None if name == "llvmlite" else real(name))
    found = next(f for f in doctor.check_python() if f.what == "llvmlite")
    assert not found.ok and "isn't installed" in found.detail
    assert found.fix == f'{doctor.python_command()} -m pip install "llvmlite>=0.50"'


def test_zig_too_old_is_caught(monkeypatch):
    monkeypatch.setattr(doctor, "installed_version", lambda name: "0.16.0")
    [found] = doctor.check_zig()
    assert not found.ok and "==0.17.1" in found.detail and found.fix.endswith('pip install "ziglang==0.17.1"')


def test_a_path_with_a_space_is_typed_with_the_call_operator():
    assert doctor.command(r"C:\Program Files\Arduino CLI\arduino-cli.exe") == \
        r'& "C:\Program Files\Arduino CLI\arduino-cli.exe"'
    assert doctor.command(r"C:\dev\python.exe") == r"C:\dev\python.exe"


def test_board_tools_from_elsewhere_say_where_they_are():
    esp32, uno = boards()["esp32"], boards()["uno"]
    assert esp32.core == "esp32:esp32" and esp32.index_url.startswith("https://")
    assert doctor.core_fix("arduino-cli", esp32, []) == (
        f"arduino-cli config add board_manager.additional_urls {esp32.index_url}; "
        "arduino-cli core update-index; arduino-cli core install esp32:esp32")
    assert doctor.core_fix("arduino-cli", esp32, [esp32.index_url]).startswith("arduino-cli core update-index")
    assert doctor.core_fix("arduino-cli", uno, []) == "arduino-cli core update-index; arduino-cli core install arduino:avr"


def test_installed_cores_reads_both_of_arduino_clis_layouts():
    new = json.dumps({"platforms": [{"id": "arduino:avr", "installed_version": "1.8.8"},
                                    {"id": "esp32:esp32", "installed_version": ""}]})
    old = json.dumps([{"id": "rp2040:rp2040", "installed": "6.4.0"}])
    assert doctor.installed_cores(new) == {"arduino:avr": "1.8.8"}
    assert doctor.installed_cores(old) == {"rp2040:rp2040": "6.4.0"}
    assert doctor.installed_cores("") == {}


def test_the_extension_is_found_and_replaced_ones_are_not(tmp_path, monkeypatch):
    assert doctor.installed_extension(tmp_path) is None
    (tmp_path / "alankar.alankar-0.1.0").mkdir()
    (tmp_path / "alankar.alankar-0.10.0").mkdir()
    (tmp_path / "someone.else-9.9.9").mkdir()
    assert doctor.installed_extension(tmp_path) == "0.10.0"  # (by number, not by letters)
    (tmp_path / ".obsolete").write_text(json.dumps({"alankar.alankar-0.10.0": True}))
    assert doctor.installed_extension(tmp_path) == "0.1.0"


def test_an_old_extension_is_caught(tmp_path, monkeypatch):
    (tmp_path / "alankar.alankar-0.0.1").mkdir()
    monkeypatch.setattr(doctor, "source_extension_version", lambda: "0.3.0")
    found = doctor.check_editor(tmp_path)[1]
    assert not found.ok and "0.3.0" in found.detail
    assert "code --install-extension alankar-0.3.0.vsix --force" in found.fix


def test_the_wokwi_token_is_never_shown(monkeypatch):
    monkeypatch.setenv("WOKWI_CLI_TOKEN", "secret-token-value")
    said = []
    doctor.report(doctor.check_wokwi(), said.append)
    assert "secret-token-value" not in "\n".join(said)


def test_the_report_and_its_answer():
    def good():
        return [Finding("a", True, "here"), Finding("b", True, "no card", note=True)]

    def bad():
        return [Finding("c", False, "gone", "do this")]

    def broken():
        raise RuntimeError("oops")

    said = []
    assert doctor.main(said.append, [("Good", good)]) == 0
    assert said[-1] == "Everything Alankar needs is here." and "  note     b: no card" in said
    said.clear()
    assert doctor.main(said.append, [("Bad", bad), ("Broken", broken)]) == 1
    text = "\n".join(said)
    assert "  MISSING  c: gone\n           Fix: do this" in text
    assert "I couldn't check this: RuntimeError: oops" in text
    assert said[-1].startswith("2 things are missing")


def test_a_pillar_not_installed_yet_is_not_a_problem():
    """A fresh install: pillars that download on first use are shown as 'not yet', and doctor still answers 0."""
    def core():
        return [Finding("Python 3.14", True, "here")]

    def pillars():
        return [Finding("raylib 6.2", False, "not yet in C:\\x", "alankar install games"),
                Finding("Map data", False, "not installed", "alankar install maps (about 11 MB; it asks first)")]

    def nothing_here():   # (the editor, in a release without VS Code)
        return []

    said = []
    assert doctor.main(said.append, [("Core", core), ("Pillars", pillars), ("The editor", nothing_here)]) == 0
    text = "\n".join(said)
    assert "  not yet  raylib 6.2: not yet in C:\\x" in text
    assert ("           Not installed yet: downloads on first use (it asks first), or now: alankar install games"
            in text)
    assert "MISSING" not in text and "Fix:" not in text and "The editor" not in text
    assert said[-2] == "Everything Alankar needs is here."
    assert said[-1].startswith("2 parts of pillars are not installed yet")


def test_a_real_problem_still_fails_beside_pillars_not_installed_yet():
    """A broken core, a wrong answer from the graphics card or a check that breaks still answer 1, whatever pillars
    are waiting to be installed."""
    def core():
        return [Finding("Alankar's own files", False, "2 are missing", "run Alankar's installer again")]

    def pillars():
        return [Finding("raylib 6.2", False, "not yet in C:\\x", "alankar install games"),
                Finding("The graphics card", False, "it gave a wrong answer", "Install the newest driver")]

    def broken():
        raise RuntimeError("oops")

    said = []
    assert doctor.main(said.append, [("Core", core), ("Pillars", pillars), ("Broken", broken)]) == 1
    text = "\n".join(said)
    assert "  MISSING  Alankar's own files: 2 are missing\n           Fix: run Alankar's installer again" in text
    assert "  MISSING  The graphics card" in text and "  not yet  raylib 6.2" in text
    assert said[-1].startswith("3 things are missing")   # (not the pillar waiting to be installed)


@pytest.mark.parametrize("card", [False, True])
def test_libtorch_is_named_plainly_with_and_without_an_nvidia_card(monkeypatch, card):
    """Without an NVIDIA card, doctor doesn't just say "CUDA": on Windows it names LibTorch built for the processor,
    what 'alankar install ai' gets there (since 0.1.3), and says networks run on the processor."""
    from alankar.tools import install
    monkeypatch.setattr(install, "nvidia_card_here", lambda: card)
    monkeypatch.setattr(install, "libtorch_installed", lambda: False)
    monkeypatch.setattr(install, "_installed_as", lambda torch: False)
    monkeypatch.setattr(install, "libtorch_pinned", lambda: install.pinned()["libtorch"])   # (none installed)
    monkeypatch.setattr("alankar.platforms.on_linux", lambda: False)
    libtorch = doctor.check_ai()[0]
    assert libtorch.what.startswith("LibTorch ") and ("(CUDA " in libtorch.what) == card
    assert ("(built for the processor)" in libtorch.what) == (not card)
    assert ("built for the processor only: networks train and run on the processor" in libtorch.detail) == (not card)
    assert ("2.12.1-cpu" in libtorch.detail) == (not card) and "not yet in" in libtorch.detail
    assert libtorch.fix == "alankar install ai"


def test_a_missing_aws_cli_is_a_note_not_a_problem(monkeypatch):
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    monkeypatch.setenv("ProgramFiles", "C:\\nowhere-at-all")
    aws = [f for f in doctor.check_cloud() if f.what == "The AWS CLI"]
    assert aws and aws[0].ok and aws[0].note and not aws[0].fix


@pytest.mark.skipif(sys.platform != "win32", reason="the checks are for Windows")
def test_the_whole_check_runs_here(capsys):
    """Every check runs on this computer without breaking (what it finds depends on the computer)."""
    said = []
    code = doctor.main(said.append, [(t, c) for t, c in doctor.SECTIONS if t != "The AI pillar"]
                       + [("The AI pillar", lambda: doctor.check_ai(check_card=False))])
    text = "\n".join(said)
    assert "I couldn't check this" not in text
    assert code == (0 if "MISSING" not in text else 1)


def test_the_lock_is_read_for_this_kind_of_computer():
    text = "\n".join(["attrs==26.1.0 \\", "    --hash=sha256:aa",
                      "colorama==0.4.6 ; sys_platform == 'win32' \\", "    --hash=sha256:bb",
                      "typing-extensions==4.16.0 \\", "    --hash=sha256:cc"])
    assert doctor.lock_pins(text, "win32") == {"attrs": "26.1.0", "colorama": "0.4.6", "typing-extensions": "4.16.0"}
    assert doctor.lock_pins(text, "linux") == {"attrs": "26.1.0", "typing-extensions": "4.16.0"}


def test_this_computer_has_exactly_what_the_lock_pins():
    """Windows and Linux install the same versions (requirements.lock); the doctor says when they don't."""
    [finding] = doctor.check_lock()
    assert finding.ok, finding.detail
