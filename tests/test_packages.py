"""Packages with versions: 'use the shapes package, version 1', a packages folder, and alankar.lock."""

import subprocess

from alankar.compiler import analyse, build
from alankar.tools import cli


def _package(root, version, answer):
    folder = root / "packages" / "shapes" / version
    folder.mkdir(parents=True)
    (folder / "shapes.alk").write_text(f"to square a number:\n    give back number times number plus {answer}\n",
                                       encoding="utf-8")


def _project(tmp_path, *versions):
    for version in versions:
        _package(tmp_path, version, int(version.replace(".", "")))
    program = tmp_path / "game" / "game.alk"  # a folder below: the packages folder above it is found
    program.parent.mkdir()
    return program


def _run(program, source):
    program.write_text(source, encoding="utf-8")
    exe = build(source, program.with_suffix(".exe"), path=program).exe
    return subprocess.run([str(exe)], capture_output=True, timeout=30).stdout.decode().strip()


def test_a_version_means_the_newest_that_fits(tmp_path):
    program = _project(tmp_path, "1.0.0", "1.2.0", "1.10.3", "2.0.0")
    assert _run(program, "use the shapes package, version 1\nshow square 4\n") == str(16 + 1103)
    (program.parent / "alankar.lock").unlink()
    assert _run(program, "use the shapes package, version 1.2\nshow square 4\n") == str(16 + 120)
    (program.parent / "alankar.lock").unlink()
    assert _run(program, "use the shapes package, version 1.0.0\nshow square 4\n") == str(16 + 100)
    (program.parent / "alankar.lock").unlink()
    assert _run(program, "use the shapes package\nshow square 4\n") == str(16 + 200)


def test_the_lock_file_keeps_the_version_until_update(tmp_path, capsys):
    program = _project(tmp_path, "1.0.0")
    source = "use the shapes package, version 1\nshow square 4\n"
    assert _run(program, source) == "116"
    lock = (program.parent / "alankar.lock").read_text(encoding="utf-8")
    assert "shapes 1.0.0 sha256:" in lock
    _package(tmp_path, "1.1.0", 110)  # a newer version arrives: the locked one is still used
    assert _run(program, source) == "116"
    assert cli.main(["update", str(program)]) == 0
    assert "shapes 1.1.0" in capsys.readouterr().out
    assert _run(program, source) == "126"


def test_a_locked_package_that_changed_is_a_mistake(tmp_path):
    program = _project(tmp_path, "1.0.0")
    source = "use the shapes package, version 1\nshow square 4\n"
    _run(program, source)
    (tmp_path / "packages" / "shapes" / "1.0.0" / "shapes.alk").write_text(
        "to square a number:\n    give back 0\n", encoding="utf-8")
    problem = analyse(source, program).problems[0]
    assert str(problem).startswith("Line 1: 'use the shapes package, version 1'. The shapes package 1.0.0 has "
                                   "changed since alankar.lock was written.")


def test_missing_packages_and_versions_are_explained(tmp_path):
    program = _project(tmp_path, "1.0.0", "1.2.0")
    assert "I can't find the circles package." in str(analyse("use the circles package\n", program).problems[0])
    assert str(analyse("use the shapes package, version 3\n", program).problems[0]).endswith(
        "There is no version 3 of the shapes package. The versions there are: 1.2.0, 1.0.0. Ask for one of "
        "those, or add the version you need to the packages folder.")
    assert "'1.x' isn't a version." in str(analyse('use the shapes package, version "1.x"\n', program).problems[0])


def test_a_mistake_inside_a_package_says_which_package(tmp_path):
    folder = tmp_path / "packages" / "broken" / "1.0.0"
    folder.mkdir(parents=True)
    (folder / "broken.alk").write_text("to oops a number:\n    give back totl\n", encoding="utf-8")
    program = tmp_path / "p.alk"
    problems = analyse("use the broken package\nshow oops 1\n", program).problems
    assert any(str(p).startswith("packages/broken/1.0.0/broken.alk, line 2:") for p in problems)


def test_a_folder_is_a_project_with_one_lock_file(tmp_path, capsys):
    # two programs in one folder share alankar.lock: one can't quietly change the version the other is built with
    first = _project(tmp_path, "1.9.0", "1.10.0")
    assert _run(first, "use the shapes package, version 1\nshow square 4\n") == str(16 + 1100)
    second = first.parent / "other.alk"
    source = "use the shapes package, version 1.9\nshow square 4\n"
    second.write_text(source, encoding="utf-8")
    problem = analyse(source, second).problems[0]
    assert "This folder's alankar.lock uses the shapes package 1.10.0, which isn't version 1.9 of the shapes " \
           "package." in str(problem)
    assert "A folder is one project" in str(problem)
    assert _run(first, "use the shapes package, version 1\nshow square 4\n") == str(16 + 1100)  # unchanged
    # a version the lock fits is fine; 'alankar update' chooses again for the whole folder
    assert _run(second, "use the shapes package, version 1.10\nshow square 4\n") == str(16 + 1100)
    assert cli.main(["update", str(second)]) == 0
    capsys.readouterr()
