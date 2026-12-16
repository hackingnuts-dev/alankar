"""The self-contained Alankar's builder (alankar/tools/release.py): its private Python is pinned, and it takes
exactly the packages Alankar runs with from the lock file, with their hashes."""

import re
import sys
import tomllib
from pathlib import Path

import pytest

from alankar.tools.release import LAUNCHER, PYTHON_PINNED, RUNTIME, SOURCE, _private_paths, runtime_requirements


def test_the_private_python_is_pinned_by_size_and_sha256():
    with open(PYTHON_PINNED, "rb") as f:
        windows = tomllib.load(f)["windows"]
    assert windows["url"].startswith("https://www.python.org/ftp/python/")
    assert windows["file"] == windows["url"].rsplit("/", 1)[1] and windows["version"] in windows["file"]
    assert windows["size"] > 1_000_000 and len(windows["sha256"]) == 64
    assert windows["version"].startswith("3.14.")   # (requirements.lock is for Python 3.14)


def test_only_the_packages_alankar_runs_with_are_taken_with_their_hashes():
    wanted = runtime_requirements(SOURCE / "requirements.lock")
    names = {line.split("==")[0].lower() for line in wanted.splitlines() if "==" in line}
    assert names == set(RUNTIME)
    assert not names & {"pytest", "numpy", "onnxruntime", "colorama"}   # (the tests' tools)
    assert wanted.count("--hash=sha256:") >= len(RUNTIME)


def test_the_test_tools_are_everything_else_and_never_in_the_release():
    from alankar.tools.release import test_tool_requirements
    tools = {line.split("==")[0].lower() for line in test_tool_requirements(SOURCE / "requirements.lock").splitlines()
             if "==" in line}
    assert {"pytest", "numpy", "onnxruntime"} <= tools and not tools & set(RUNTIME)


def test_the_private_python_looks_only_in_its_own_folder(tmp_path):
    (tmp_path / "python314._pth").write_text("python314.zip\n.\n\n# import site\n", encoding="utf-8")
    (tmp_path / "python314.zip").write_bytes(b"")
    _private_paths(tmp_path)
    lines = (tmp_path / "python314._pth").read_text(encoding="utf-8").splitlines()
    assert lines == ["python314.zip", ".", "Lib\\site-packages", "Lib\\site-packages\\win32",   # (pywin32's, as
                     "Lib\\site-packages\\win32\\lib"]                    # its .pth would add) (and no 'import site')


def test_alankars_own_folder_is_its_source_or_the_releases(tmp_path):
    import alankar
    from alankar.own_folder import OWN_FOLDER, find
    source = Path(__file__).resolve().parents[1]
    if Path(alankar.__file__).resolve().parent == source / "alankar":   # (run from the source)
        assert OWN_FOLDER == source
    else:                                                               # (run with a release's Python)
        assert (OWN_FOLDER / "python") in Path(alankar.__file__).resolve().parents
        assert (OWN_FOLDER / "bench" / "sort_numbers.alk").is_file()
    windows = tmp_path / "Alankar"
    (windows / "python" / "Lib" / "site-packages" / "alankar").mkdir(parents=True)
    (windows / "alankar.cmd").write_text("", encoding="utf-8")
    assert find(windows / "python" / "Lib" / "site-packages" / "alankar") == windows
    linux = tmp_path / "alankar-linux"
    (linux / "python" / "lib" / "python3.14" / "site-packages" / "alankar").mkdir(parents=True)
    (linux / "bin").mkdir()
    (linux / "bin" / "alankar").write_text("", encoding="utf-8")
    assert find(linux / "python" / "lib" / "python3.14" / "site-packages" / "alankar") == linux
    # (an alankar command somewhere above, such as /usr/bin/alankar beside a pip install, isn't a release)
    usr = tmp_path / "usr"
    (usr / "lib" / "python3" / "site-packages" / "alankar").mkdir(parents=True)
    (usr / "bin").mkdir()
    (usr / "bin" / "alankar").write_text("", encoding="utf-8")
    assert find(usr / "lib" / "python3" / "site-packages" / "alankar") == usr / "lib" / "python3" / "site-packages"


def test_a_release_carries_benchs_programs_but_not_the_comparison_scripts():
    import pytest
    from alankar.tools.release import SOURCE, shipped_files
    if not (SOURCE / ".git").exists():
        pytest.skip("run with a release's Python: a release is made from Alankar's git checkout, not from a release")
    files = shipped_files()
    assert "bench/sort_numbers.cpp" in files and "bench/sort_numbers.alk" in files
    assert any(name.startswith("tests/parity/") for name in files) and "docs/reference/index.md" in files
    assert "requirements.lock" in files and "examples/booking/booking.alk" in files
    assert not [name for name in files if name.startswith("bench/scripts/")]


def test_a_prebuilt_bridge_is_found_by_the_name_the_release_gives_it(monkeypatch, tmp_path):
    import alankar.bridges.build as build
    from alankar.bridges.signals import BRIDGE, FLAGS
    monkeypatch.delenv("ALANKAR_TOOLCHAIN", raising=False)
    monkeypatch.setattr(build, "PREBUILT", tmp_path)
    shipped = tmp_path / build.prebuilt_name(BRIDGE, FLAGS)
    shipped.write_bytes(b"made by Microsoft's compiler at release time")
    assert build.microsofts_object(BRIDGE, FLAGS) == shipped
    assert build.prebuilt_name(BRIDGE, FLAGS) != build.prebuilt_name(BRIDGE, [*FLAGS, "/DOTHER"])


def test_a_linux_bridge_is_named_the_same_wherever_alankar_is(monkeypatch, tmp_path):
    """The name of a Linux bridge built against Linux's own libraries' headers leaves out the folders it was built
    from (Alankar's package, its home folder), so the release's prebuilt copy is found on any computer; and in a
    release, one that isn't there is a plain message, never a build that would need -dev packages."""
    import alankar.bridges.linux as linux
    from alankar.bridges.build import alankar_home
    from alankar.bridges.maps import LINUX_DRAW_FLAGS, LINUX_DRAW_MODULES, SOURCE
    from alankar.errors import BuildError
    package = str(Path(linux.__file__).parents[2])
    here = linux._portable(f"-I{package}/x -include {linux.MSVC_NAMES} -L{alankar_home()}/lib")
    assert here == "-I<alankar>/x -include <msvc_names.h> -L<home>/lib"
    monkeypatch.setattr(linux, "PREBUILT", tmp_path)
    monkeypatch.setattr(linux, "in_a_release", lambda: True)
    monkeypatch.delenv(linux.RECORD, raising=False)
    import alankar.bridges.build as build
    monkeypatch.setattr(build, "cache_folder", lambda: tmp_path / "cache")
    with linux.for_glibc():
        try:
            made = linux.compile_bridge(SOURCE, flags=LINUX_DRAW_FLAGS, modules=LINUX_DRAW_MODULES, what="maps")
        except BuildError as missing:
            assert "should have come prebuilt with this release" in str(missing)
            name = str(missing).split("(")[-1].split(")")[0]
        else:
            raise AssertionError(f"built {made} instead of saying the prebuilt one is missing")
        (tmp_path / name).write_bytes(b"prebuilt when the release was made")
        assert linux.compile_bridge(SOURCE, flags=LINUX_DRAW_FLAGS, modules=LINUX_DRAW_MODULES,
                                    what="maps") == tmp_path / name


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="the Windows release's bridge (Linux's: torch/linux.py)")
def test_the_windows_bridge_to_libtorch_is_named_by_what_it_is_built_from(monkeypatch, tmp_path):
    """The Windows release prebuilds the bridge to LibTorch (Microsoft's compiler, which LibTorch's C++ needs): its
    name leaves out every folder, so it is found wherever Alankar and LibTorch are; in a release, one that isn't
    there is a plain message, never a build that would need the Build Tools."""
    import alankar.bridges.build as build
    import alankar.bridges.linux as linux
    import alankar.bridges.torch as torch
    from alankar.errors import BuildError
    name = torch.prebuilt_folder(torch.BRIDGE)
    assert re.fullmatch(r"torch-torch_bridge-\d+\.\d+\.\d+-cu\d+-[0-9a-f]{16}", name)
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path / "elsewhere"))
    assert torch.prebuilt_folder(torch.BRIDGE) == name
    assert torch.prebuilt_folder(torch.BRIDGE.parent / "gpu_check.cpp") != name
    monkeypatch.setattr(build, "PREBUILT", tmp_path)
    monkeypatch.setattr(linux, "in_a_release", lambda: True)
    monkeypatch.delenv(linux.RECORD, raising=False)
    monkeypatch.setattr(torch, "_compile_flags", lambda: [*torch.FLAGS])
    monkeypatch.setattr(torch, "_link_flags", lambda: [])
    monkeypatch.setattr(torch, "_extra", lambda: "")
    with pytest.raises(BuildError, match="should have come prebuilt with this release"):
        torch._build(torch.BRIDGE, ".dll", "alankar_torch.dll", [*torch.FLAGS, "/LD"])
    (tmp_path / name).mkdir()
    (tmp_path / name / "alankar_torch.dll").write_bytes(b"prebuilt when the release was made")
    assert torch._build(torch.BRIDGE, ".dll", "alankar_torch.dll", []) == tmp_path / name / "alankar_torch.dll"


def test_a_release_records_alankar_with_what_it_needs_but_not_the_test_tools(tmp_path):
    import pytest
    from importlib import metadata
    from alankar.tools.release import SOURCE, _package_record
    if not (SOURCE / "pyproject.toml").is_file():
        pytest.skip("run with a release's Python: the record is made from the source's pyproject.toml")
    _package_record(tmp_path)
    [found] = metadata.distributions(path=[str(tmp_path)])
    assert found.metadata["Name"] == "alankar"
    needs = found.requires
    assert any(n.startswith("llvmlite") for n in needs) and any("ziglang==0.17.1" in n for n in needs)
    assert not any("pytest" in n or 'extra == "dev"' in n for n in needs)


def test_the_launcher_starts_the_private_python_ignoring_the_computers_settings():
    assert '"%~dp0python\\python.exe" -E -s -m alankar %*' in LAUNCHER


def test_pip_s_commands_find_the_python_beside_them_wherever_the_release_is(tmp_path):
    # (0.1.4: the Linux releases up to 0.1.3 shipped mcp, uvicorn and five more whose '#!' line named the folder the
    # release was built in, under the builder's home folder; and on any other computer they couldn't start)
    from alankar.tools.release import _relocatable_scripts
    python = tmp_path / "built" / "python"
    (python / "bin").mkdir(parents=True)
    script = python / "bin" / "hello"
    script.write_bytes(f"#!{python}/bin/python3\n# -*- coding: utf-8 -*-\nimport sys\nprint('hi from', sys.argv[1:])\n"
                       .encode())
    other = python / "bin" / "own"
    other.write_bytes(b"#!/bin/sh\necho mine\n")   # (not pip's: left as it is)
    said = []
    _relocatable_scripts(python, said.append)
    text = script.read_text(encoding="utf-8")
    assert str(python) not in text and text.startswith("#!/bin/sh\n'''exec' ")
    assert "/'python3' \"$0\" \"$@\"" in text and "print('hi from', sys.argv[1:])" in text
    assert other.read_bytes() == b"#!/bin/sh\necho mine\n" and said == ["  1 of pip's commands made to find the Python "
                                                                         "beside them"]
    if sys.platform.startswith("linux"):   # (run it, moved elsewhere, with a Python beside it)
        import os
        import shutil
        import subprocess
        moved = tmp_path / "elsewhere" / "bin"
        moved.mkdir(parents=True)
        shutil.copy(script, moved / "hello")
        os.symlink(sys.executable, moved / "python3")
        (moved / "hello").chmod(0o755)
        ran = subprocess.run([str(moved / "hello"), "a", "b"], capture_output=True, text=True, timeout=60,
                             stdin=subprocess.DEVNULL)
        assert ran.stdout.strip() == "hi from ['a', 'b']", ran.stderr


def test_a_shipped_file_that_names_this_computer_s_home_folder_stops_the_build(tmp_path):
    from alankar.tools.release import BuildError, _ships_nothing_of_this_computer
    out = tmp_path / "release"
    (out / "python" / "__pycache__").mkdir(parents=True)
    (out / "python" / "__pycache__" / "x.pyc").write_bytes(str(Path.home()).encode())   # (not packed: not looked at)
    (out / "python" / "fine.txt").write_text("nothing of this computer", encoding="utf-8")
    said = []
    _ships_nothing_of_this_computer(out, said.append)
    assert said == ["  Nothing in the release names this computer's home folder."]
    (out / "python" / "tool").write_bytes(b"#!" + str(Path.home()).replace("\\", "/").encode() + b"/x/python3\n")
    with pytest.raises(BuildError, match="tool, which the release ships prebuilt, names this computer's folders"):
        _ships_nothing_of_this_computer(out, said.append)


def test_no_function_hides_one_of_the_builders_own_functions():
    """A local name (a with ... as, a loop variable, an assignment) that is also one of release.py's functions hides
    it for the rest of that function: linux() once named its tar file 'archive', then couldn't call archive()."""
    import ast
    from alankar.tools import release
    tree = ast.parse(Path(release.__file__).read_text(encoding="utf-8"))
    functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    hidden = []
    for function in (node for node in tree.body if isinstance(node, ast.FunctionDef)):
        for node in ast.walk(function):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in functions:
                hidden.append(f"{function.name}: {node.id}")
    assert not hidden, hidden
