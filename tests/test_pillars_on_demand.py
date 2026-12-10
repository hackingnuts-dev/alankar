"""Pillars on demand: when 'alankar build' or 'run' stops because the program needs a pillar that isn't installed,
the pillar's own 'alankar install' is offered (it says the size and licence and asks first), and the command carries
on once it is installed. Where nobody can answer (no terminal, --no-input, ALANKAR_NO_INPUT), it stops with the
command instead."""

import pytest

from alankar.bridges.design import OcctMissing
from alankar.bridges.games import RaylibMissing
from alankar.bridges.torch import LibTorchMissing
from alankar.tools import cli, install


@pytest.fixture
def program(tmp_path):
    made = tmp_path / "hello.alk"
    made.write_text('show "hello"\n', encoding="utf-8")
    return made


@pytest.fixture
def missing_then_installed(monkeypatch):
    """A build that needs the design pillar until 'alankar install design' has run."""
    state = {"installed": False, "installs": [], "builds": 0}

    def build(source, exe, **how):
        state["builds"] += 1
        if not state["installed"]:
            raise OcctMissing("This program makes shapes, and the design and 3D pillar is built on OpenCASCADE, "
                              "which isn't installed yet. Run 'alankar install design' (it says how big the "
                              "download is and asks first).")
        exe.write_bytes(b"built")
        return type("Built", (), {"exe": exe, "warnings": [], "llvm_ir": ""})()

    def install_main(what, yes=False, **_):
        state["installs"].append((what, yes))
        state["installed"] = state.get("answer", True)
        return 0 if state["installed"] else 1

    monkeypatch.setattr(cli, "build", build)
    monkeypatch.setattr(install, "main", install_main)
    monkeypatch.delenv(cli.NO_INPUT, raising=False)
    return state


def test_every_missing_pillar_names_the_install_that_gets_it():
    assert (OcctMissing.pillar, RaylibMissing.pillar, LibTorchMissing.pillar) == ("design", "games", "ai")
    from alankar.tools.install import main
    import inspect
    source = inspect.getsource(main)
    for pillar in ("design", "games", "ai", "media", "security", "signals", "vision", "speech", "documents", "maps",
                   "internet"):
        assert f'"{pillar}"' in source, pillar


def test_a_missing_pillar_is_offered_then_the_build_carries_on(program, missing_then_installed, monkeypatch,
                                                                capsys):
    monkeypatch.setattr(cli, "can_ask", lambda args: True)
    assert cli.main(["build", str(program)]) == 0
    out = capsys.readouterr().out
    assert missing_then_installed["installs"] == [("design", False)]   # (asked: never --yes)
    assert missing_then_installed["builds"] == 2
    assert "isn't installed yet" in out and "It can be installed now ('alankar install design')" in out
    assert "Carrying on." in out and "Built " in out


def test_saying_no_stops_with_the_command(program, missing_then_installed, monkeypatch, capsys):
    monkeypatch.setattr(cli, "can_ask", lambda args: True)
    missing_then_installed["answer"] = False
    assert cli.main(["build", str(program)]) == 2
    assert missing_then_installed["builds"] == 1
    assert "Not built: it needs the design pillar ('alankar install design' installs it)." in capsys.readouterr().err


@pytest.mark.parametrize("how", ["--no-input", "environment", "no terminal"])
def test_where_nobody_can_answer_nothing_is_offered(program, missing_then_installed, monkeypatch, capsys, how):
    words = ["build", str(program)]
    if how == "--no-input":
        words.insert(1, "--no-input")
        monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    elif how == "environment":
        monkeypatch.setenv(cli.NO_INPUT, "1")
    assert cli.main(words) == 2
    assert missing_then_installed["installs"] == []
    assert "Run 'alankar install design'" in capsys.readouterr().err


def test_no_input_on_its_own_never_asks():
    parsed = cli.make_parser().parse_args(["run", "--no-input", "hello.alk", "a", "b"])
    assert parsed.no_input and cli.can_ask(parsed) is False and parsed.words == ["a", "b"]
