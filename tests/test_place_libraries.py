"""Libraries put next to a program on Linux (alankar/bridges/linux/shared.py's place): never a second copy where
that can be helped. LibTorch's are 3.3 GB: a hard link, else a symbolic link, and a copy only with a note."""
from __future__ import annotations

import os
import sys

import pytest

from alankar.bridges.linux import shared
from alankar.bridges.linux.shared import place

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux's libraries (Windows: hard link or copy)")


@pytest.fixture
def library(tmp_path):
    made = tmp_path / "cache" / "libtorch_cpu.so"
    made.parent.mkdir()
    made.write_bytes(b"\x7fELF" + b"\0" * 1000)
    return made


def test_a_hard_link_on_the_same_file_system(tmp_path, library, capsys):
    program = tmp_path / "program"
    program.mkdir()
    [there] = place([library], program)
    assert there.stat().st_ino == library.stat().st_ino and not there.is_symlink()  # (the one file, twice named)
    assert capsys.readouterr().err == ""


def test_a_symbolic_link_where_a_hard_link_cant_be_made(tmp_path, library, monkeypatch, capsys):
    def no_hard_links(*_):
        raise OSError(18, "Invalid cross-device link")
    monkeypatch.setattr(shared.os, "link", no_hard_links)
    program = tmp_path / "program"
    program.mkdir()
    [there] = place([library], program)
    assert there.is_symlink() and there.resolve() == library.resolve()
    assert place([library], program) == [there] and there.is_symlink()  # (left alone the second time)
    assert capsys.readouterr().err == ""


def test_a_copy_only_where_no_link_can_be_made_and_it_says_so(tmp_path, library, monkeypatch, capsys):
    def refused(*_):
        raise OSError(1, "Operation not permitted")
    monkeypatch.setattr(shared.os, "link", refused)
    monkeypatch.setattr(shared.os, "symlink", refused)
    program = tmp_path / "program"
    program.mkdir()
    [there] = place([library], program)
    assert not there.is_symlink() and there.read_bytes() == library.read_bytes()
    assert there.stat().st_ino != library.stat().st_ino
    note = capsys.readouterr().err
    assert "libtorch_cpu.so" in note and "copied" in note and "neither a hard link nor a symbolic link" in note


def test_a_stale_copy_is_replaced_by_a_link(tmp_path, library):
    program = tmp_path / "program"
    program.mkdir()
    (program / library.name).write_bytes(b"old")
    [there] = place([library], program)
    assert there.stat().st_ino == library.stat().st_ino
    assert os.path.samefile(there, library)
