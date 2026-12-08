"""Building a self-contained Alankar: one folder that runs with nothing installed (docs/plan-self-contained.md).

    python -m alankar.tools.release windows OUT

OUT then holds:
    alankar.cmd            what the person runs: 'alankar build hello.alk'
    python/                Python's official embeddable package (alankar/toolchain/python.toml), private to
                           Alankar: not on PATH, not in the registry, no file associations
    python/Lib/site-packages/
                           Alankar, and the packages it runs with (llvmlite, ziglang, the language server's), at
                           the exact versions and hashes of requirements.lock
    LICENSE, NOTICE        Alankar's

Nothing in it is found through the computer's own settings: the embeddable Python reads only its ._pth file (no
PYTHONPATH, no user site-packages), and the launcher starts it with -E -s besides.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

from ..errors import BuildError

HERE = Path(__file__).resolve().parents[1]          # the alankar package
SOURCE = HERE.parent                                 # Alankar's own folder (LICENSE, NOTICE, requirements.lock)
PYTHON_PINNED = HERE / "toolchain" / "python.toml"

# What Alankar runs with (pyproject.toml's dependencies and its langserver and web extras), not its tests' tools.
RUNTIME = ["llvmlite", "ziglang", "pygls", "lsprotocol", "cattrs", "attrs", "typing-extensions"]

LAUNCHER = ('@echo off\r\n'
            'rem Alankar, with its own Python (python\\): nothing else is needed.\r\n'
            '"%~dp0python\\python.exe" -E -s -m alankar %*\r\n')


def python_download():
    from .install import Download
    with open(PYTHON_PINNED, "rb") as f:
        windows = tomllib.load(f)["windows"]
    return Download(windows["file"], windows["url"], windows["size"], windows["sha256"], what=windows["what"])


def _lock_entries(lock: Path) -> dict[str, str]:
    """Each package's entry in the lock file (its version, markers and hashes), by its name."""
    entries = re.split(r"\n(?=[A-Za-z])", lock.read_text(encoding="utf-8"))
    return {re.match(r"[A-Za-z0-9_.-]+", entry).group().lower(): entry.strip()
            for entry in entries if re.match(r"[A-Za-z0-9_.-]+==", entry)}


def runtime_requirements(lock: Path) -> str:
    """The RUNTIME packages' entries from the lock file (versions and hashes), as pip reads them."""
    entries = _lock_entries(lock)
    if missing := sorted(set(RUNTIME) - set(entries)):
        raise BuildError(f"requirements.lock has no entry for {missing}.")
    return "\n".join(entries[name] for name in RUNTIME) + "\n"


def test_tool_requirements(lock: Path) -> str:
    """Everything else in the lock file: only the tests use it (pytest, numpy, onnxruntime, ...)."""
    return "\n".join(entry for name, entry in _lock_entries(lock).items() if name not in RUNTIME) + "\n"


def _pip_install(requirements: str, target: Path, scratch: Path) -> None:
    """Put exactly these packages (with their hashes) into target, as Windows wheels for Python 3.14."""
    wanted = scratch / "requirements-for-pip.txt"
    wanted.write_text(requirements, encoding="utf-8")
    try:
        done = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                               "--target", str(target), "--no-deps", "--require-hashes", "--only-binary=:all:",
                               "--platform", "win_amd64", "--python-version", "3.14", "--implementation", "cp",
                               "--abi", "cp314", "--no-compile", "-r", str(wanted)],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=1800)
    finally:
        wanted.unlink()
    if done.returncode:
        raise BuildError(f"pip couldn't put the packages in place:\n{done.stdout}{done.stderr}".strip())


def test_tools(release: Path, say=print) -> Path:
    """The test tools, in test-tools/ beside a release's folder, never inside it: the release's Python runs the
    suite with them added to its path only for that run (docs/plan-self-contained.md, part 8)."""
    release = Path(release).resolve()
    tools = release.with_name(release.name + "-test-tools")
    if tools.exists():
        shutil.rmtree(tools)
    tools.mkdir(parents=True)
    say(f"The test tools, from requirements.lock, into {tools}:")
    _pip_install(test_tool_requirements(SOURCE / "requirements.lock"), tools, release.parent)
    return tools


def _unpack(archive: Path, folder: Path) -> None:
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            target = (folder / entry.filename).resolve()
            if not target.is_relative_to(folder.resolve()):   # (a name that would climb out of the folder)
                raise BuildError(f"{archive.name} has an entry outside its folder: {entry.filename}")
        z.extractall(folder)


def _private_paths(python: Path) -> None:
    """The ._pth file: the only places the embeddable Python looks (its standard library, its own folder, and
    Lib/site-packages), and no 'import site' (so no .pth files and no user site-packages)."""
    pth = next(python.glob("python3*._pth"))
    stdlib = next(python.glob("python3*.zip")).name
    pth.write_text(f"{stdlib}\n.\nLib\\site-packages\n", encoding="utf-8")


def windows(out: Path, say=print) -> Path:
    """Build the self-contained Alankar for Windows in out (made empty first)."""
    from .install import _get, size_text
    out = Path(out).resolve()
    if out.exists():
        shutil.rmtree(out)
    python = out / "python"
    site = python / "Lib" / "site-packages"
    site.mkdir(parents=True)

    download = python_download()
    say(f"Python {download.name} ({size_text(download.size)}, PSF licence):")
    _get(download, say)
    _unpack(download.cached, python)
    _private_paths(python)

    say("The packages Alankar runs with, from requirements.lock (versions and hashes):")
    _pip_install(runtime_requirements(SOURCE / "requirements.lock"), site, out)

    say("Alankar itself:")
    shutil.copytree(HERE, site / "alankar", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("LICENSE", "NOTICE"):
        shutil.copy2(SOURCE / name, out / name)
    (out / "alankar.cmd").write_bytes(LAUNCHER.encode("ascii"))
    say(f"Done: {out}")
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] not in ("windows", "test-tools"):
        print("Usage: python -m alankar.tools.release windows OUT\n"
              "       python -m alankar.tools.release test-tools OUT   (the test tools beside the release in OUT)",
              file=sys.stderr)
        return 2
    (windows if argv[0] == "windows" else test_tools)(Path(argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
