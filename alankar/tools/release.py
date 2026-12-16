"""Building a self-contained Alankar: one folder that runs with nothing installed (docs/plan-self-contained.md).

    python -m alankar.tools.release windows OUT        then: installer OUT DIST
    python -m alankar.tools.release linux OUT          (on Linux; also makes the .tar.xz)

OUT then holds:
    alankar.cmd            what the person runs: 'alankar build hello.alk' (Linux: bin/alankar)
    python/                Python's official embeddable package (alankar/toolchain/python.toml), private to
                           Alankar: not on PATH, not in the registry, no file associations (Linux:
                           python-build-standalone's)
    python/Lib/site-packages/
                           Alankar, and the packages it runs with (llvmlite, ziglang, the language server's), at
                           the exact versions and hashes of requirements.lock
    bench/, examples/, tests/parity/, docs/reference/, CONCEPTS.md, requirements.lock, LICENSE, NOTICE
                           Alankar's own files beside the package (SHIPPED; own_folder.py finds them)

Nothing in it is found through the computer's own settings: the embeddable Python reads only its ._pth file (no
PYTHONPATH, no user site-packages), and the launcher starts it with -E -s besides. (A program that uses Python
still honours PYTHONPATH: its bridge adds those folders itself.)
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

from ..errors import BuildError
from ..own_folder import OWN_FOLDER

HERE = Path(__file__).resolve().parents[1]          # the alankar package
SOURCE = OWN_FOLDER                                  # Alankar's source (LICENSE, NOTICE, requirements.lock)
PYTHON_PINNED = HERE / "toolchain" / "python.toml"

# Alankar's own files beside the package, which a release carries in its own folder (own_folder.py), as git has
# them: 'alankar bench', 'alankar parity', the reference, the examples, and the lock file 'alankar doctor' checks
# the packages against. (bench/scripts: tools for comparing builds, used only from the source.)
SHIPPED = ["bench", "examples", "tests/parity", "tests/automation_form.c", "docs/reference", "CONCEPTS.md",
           "requirements.lock", "LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"]
NOT_SHIPPED = ["bench/scripts/"]


def shipped_files() -> list[str]:
    """SHIPPED's files, as git lists them (so nothing built or downloaded into those folders goes along)."""
    listed = subprocess.run(["git", "-C", str(SOURCE), "ls-files", "-z", "--", *SHIPPED], capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=120)
    if listed.returncode:
        raise BuildError("A release is built from Alankar's git checkout: git couldn't list its files.")
    names = [name for name in listed.stdout.decode("utf-8").split("\0") if name]
    return [name for name in names if not any(name.startswith(skip) for skip in NOT_SHIPPED)]


RELEASE_EXTRAS = ["langserver", "web"]   # (pyproject.toml's extras a release carries: not dev, the tests' tools)


def _package_record(site: Path) -> None:
    """Alankar's record in the release's Python (its .dist-info), as pip would write it for 'alankar[langserver,web]':
    'alankar doctor' reads what Alankar needs from it (doctor.requirements)."""
    with open(SOURCE / "pyproject.toml", "rb") as f:
        project = tomllib.load(f)["project"]
    lines = ["Metadata-Version: 2.1", f"Name: {project['name']}", f"Version: {project['version']}",
             f"Summary: {project['description']}", f"License-Expression: {project['license']}",
             f"Requires-Python: {project['requires-python']}"]
    lines += [f"Requires-Dist: {needed}" for needed in project["dependencies"]]
    for extra in RELEASE_EXTRAS:
        lines.append(f"Provides-Extra: {extra}")
        lines += [f'Requires-Dist: {needed} ; extra == "{extra}"' for needed in project["optional-dependencies"][extra]]
    record = site / f"{project['name']}-{project['version']}.dist-info"
    record.mkdir()
    (record / "METADATA").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (record / "INSTALLER").write_text("alankar-release\n", encoding="utf-8")
    (record / "RECORD").write_text("", encoding="utf-8")


def _copy_shipped(out: Path) -> None:
    for name in shipped_files():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SOURCE / name, target)

# What Alankar runs with (pyproject.toml's dependencies, Capstone among them, and its langserver and web extras), not
# its tests' tools.
RUNTIME = ["llvmlite", "capstone", "ziglang", "pygls", "lsprotocol", "cattrs", "attrs", "typing-extensions",
           # 'alankar mcp': the MCP Python SDK and what it needs (pywin32 on Windows only, by its marker)
           "mcp", "mcp-types", "anyio", "pydantic", "pydantic-core", "annotated-types", "typing-inspection",
           "starlette", "uvicorn", "sse-starlette", "click", "httpx2", "httpcore2", "h11", "idna", "truststore",
           "jsonschema", "jsonschema-specifications", "referencing", "rpds-py", "pyjwt", "python-multipart",
           "cryptography", "cffi", "pycparser", "opentelemetry-api", "pywin32"]

LAUNCHER = ('@echo off\r\n'
            'rem Alankar, with its own Python (python\\): nothing else is needed.\r\n'
            '"%~dp0python\\python.exe" -E -s -m alankar %*\r\n')

# An installed Alankar keeps each version in versions\X.Y.Z, and runs the one 'current' names (alankar/tools/
# upgrade.py): these launchers are the ones on the PATH. ('current' holds only the version, with no line end.)
INSTALLED_LAUNCHER = ('@echo off\r\n'
                      'rem Alankar: runs the version named in "current" (versions\\X.Y.Z), which "alankar upgrade" '
                      'changes.\r\n'
                      'setlocal\r\n'
                      'set /p ALANKAR_IN_USE=<"%~dp0current"\r\n'
                      '"%~dp0versions\\%ALANKAR_IN_USE%\\python\\python.exe" -E -s -m alankar %*\r\n')
INSTALLED_LINUX_LAUNCHER = """#!/bin/sh
# Alankar: runs the version named in ../current (../versions/X.Y.Z), which 'alankar upgrade' changes.
here=$(dirname "$(readlink -f "$0")")
exec "$here/../versions/$(cat "$here/../current")/bin/alankar" "$@"
"""


def installed_layout(top: Path, version: str, system: str = "windows") -> None:
    """The files beside versions/ in an installed Alankar: the launcher on the PATH, and 'current'."""
    top.mkdir(parents=True, exist_ok=True)
    (top / "current").write_bytes(version.encode("ascii"))
    if system == "windows":
        (top / "alankar.cmd").write_bytes(INSTALLED_LAUNCHER.encode("ascii"))
    else:
        (top / "bin").mkdir(exist_ok=True)
        launcher = top / "bin" / "alankar"
        launcher.write_text(INSTALLED_LINUX_LAUNCHER, encoding="utf-8", newline="\n")
        launcher.chmod(0o755)


def archive(release: Path, packed: Path, system: str, say=print) -> Path:
    """A release folder packed as an installed Alankar is laid out (alankar/versions/X.Y.Z, the launcher and
    'current'), as .tar.xz: the Linux package, and on both systems what 'alankar upgrade' downloads."""
    import io
    import lzma
    import tarfile
    from .install import size_text
    release = Path(release).resolve()
    v = version()
    say(f"Packing {packed.name} (xz, its strongest setting)...")

    def small(archive_file, name: str, data: bytes, mode: int) -> None:
        info = tarfile.TarInfo(name)
        info.size, info.mode, info.mtime = len(data), mode, 1767225600
        archive_file.addfile(info, io.BytesIO(data))

    with tarfile.open(packed, "w:xz", preset=9 | lzma.PRESET_EXTREME) as archive_file:
        archive_file.add(release, arcname=f"alankar/versions/{v}",
                         filter=lambda entry: None if "__pycache__" in entry.name else entry)
        small(archive_file, "alankar/current", v.encode("ascii"), 0o644)
        if system == "windows":
            small(archive_file, "alankar/alankar.cmd", INSTALLED_LAUNCHER.encode("ascii"), 0o755)
        else:
            small(archive_file, "alankar/bin/alankar", INSTALLED_LINUX_LAUNCHER.encode("utf-8"), 0o755)
    say(f"Done: {packed} ({size_text(packed.stat().st_size)})")
    return packed


def python_pinned(system: str = "windows") -> dict:
    with open(PYTHON_PINNED, "rb") as f:
        return tomllib.load(f)[system]


def python_download(system: str = "windows"):
    from .install import Download
    pin = python_pinned(system)
    return Download(pin["file"], pin["url"], pin["size"], pin["sha256"], what=pin["what"])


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
    """Put exactly these packages (with their hashes) into target, as wheels for Python 3.14 on this system."""
    wanted = scratch / "requirements-for-pip.txt"
    wanted.write_text(requirements, encoding="utf-8")
    if sys.platform.startswith("linux"):   # (WSL's environment is uv's, which has no pip: docs/linux.md)
        uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")   # (where uv's installer puts it)
        command = [uv, "pip", "install", "--quiet", "--target", str(target), "--no-deps",
                   "--require-hashes", "--only-binary", ":all:", "--python-version", "3.14",
                   "--python-platform", "x86_64-manylinux_2_28", "-r", str(wanted)]
    else:
        command = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                   "--target", str(target), "--no-deps", "--require-hashes", "--only-binary=:all:",
                   "--platform", "win_amd64", "--python-version", "3.14", "--implementation", "cp",
                   "--abi", "cp314", "--no-compile", "-r", str(wanted)]
    try:
        done = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=1800)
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
    Lib/site-packages), and no 'import site' (so no .pth files and no user site-packages).

    Without 'import site', pywin32.pth isn't read, so its two folders are named here: the MCP SDK imports pywintypes
    (in win32\\lib) on Windows, and pywintypes finds its own DLLs through pywin32_system32."""
    pth = next(python.glob("python3*._pth"))
    stdlib = next(python.glob("python3*.zip")).name
    pth.write_text(f"{stdlib}\n.\nLib\\site-packages\nLib\\site-packages\\win32\nLib\\site-packages\\win32\\lib\n",
                   encoding="utf-8")


# The bridges a Windows release ships made by Microsoft's compiler, as objects Zig's linker joins in, because Zig's
# clang makes them more than 3% slower (docs/plan-self-contained.md: "Parts that stay built by Microsoft's
# compiler"). Users need no Microsoft tools: only the computer that makes releases does.
MICROSOFT_MADE = ["signals"]
NOT_COPIED = shutil.ignore_patterns("__pycache__", "*.pyc", "prebuilt", "prebuilt-linux")  # (made for each release)


def prebuild_bridges(package: Path, say=print) -> None:
    """Put each MICROSOFT_MADE bridge's object into the release's copy of the package (bridges/prebuilt), named as
    build.microsofts_object looks for it."""
    import importlib
    from ..backend.zig_windows import use_msvc
    from ..bridges.build import microsofts_object, prebuilt_name
    if use_msvc():
        raise BuildError("Unset ALANKAR_TOOLCHAIN to make a release: its prebuilt bridges are for Zig's linker.")
    folder = package / "bridges" / "prebuilt"
    folder.mkdir(parents=True, exist_ok=True)
    # (Microsoft's compiler writes the object's own path into it: so it is built with Alankar's home in the release's
    # build folder, not this person's, whose name is in it)
    neutral = package.parents[3].parent / "prebuild-home"
    if neutral.exists():
        shutil.rmtree(neutral)
    from .install import cache_folder
    downloaded = cache_folder()   # (this person's: the pinned sources already downloaded are used from there)
    before = os.environ.get("ALANKAR_HOME")
    os.environ["ALANKAR_HOME"] = str(neutral)
    try:
        for name in MICROSOFT_MADE:
            bridge = importlib.import_module(f"alankar.bridges.{name}")
            made = microsofts_object(bridge.BRIDGE, bridge.FLAGS)
            if made is None:
                raise BuildError("Making a Windows release needs Microsoft's C compiler (the Build Tools), for the "
                                 f"{name} bridge it ships prebuilt. 'alankar doctor' says what is missing.")
            shutil.copy2(made, folder / prebuilt_name(bridge.BRIDGE, bridge.FLAGS))
            say(f"  {name}: {prebuilt_name(bridge.BRIDGE, bridge.FLAGS)}, by Microsoft's compiler")
        _prebuild_design_and_speech(folder, downloaded, say)
        _prebuild_signatures(folder, downloaded, say)
    finally:
        if before is None:
            del os.environ["ALANKAR_HOME"]
        else:
            os.environ["ALANKAR_HOME"] = before
        shutil.rmtree(neutral, ignore_errors=True)
    _prebuild_torch_for_windows(folder, say)
    _keep_microsofts_runtime(folder, say)
    _nothing_of_this_computer(sorted(path for path in folder.rglob("*") if path.is_file()))


def _prebuild_design_and_speech(folder: Path, downloaded: Path, say=print) -> None:
    """OpenCASCADE and the bridge to it (alankar_design.dll, with exactly the OCCT DLLs it needs and OCCT's
    licence), and whisper.cpp (for the processor and, through Vulkan, graphics cards): built from their pinned
    sources by Microsoft's compiler, so a person's computer needs no Build Tools, no Vulkan SDK and no time building
    for the design and speech pillars. Run with ALANKAR_HOME in the release's build folder, so what they say of
    where they were built (__FILE__) doesn't name this person's home."""
    from . import install
    from ..bridges.design import bridge_library
    from ..bridges.linux import RECORD
    install.cache_folder().mkdir(parents=True, exist_ok=True)
    for download in (install.occt_download(), install.whisper_source_download()):
        if (downloaded / download.name).exists() and not download.cached.exists():
            shutil.copy2(downloaded / download.name, download.cached)   # (checked again by _get: size and SHA-256)
    occt = install.occt_download()
    say(f"  OpenCASCADE {install.design_pinned()['occt']['version']}, and the bridge to it, by Microsoft's compiler")
    install._get(occt, say)
    install._build_occt(occt, say)
    os.environ[RECORD] = str(folder)
    try:
        bridge_library()
    finally:
        del os.environ[RECORD]
    say(f"  whisper.cpp {install.speech_pinned()['whisper_cpp']['version']}, for the processor and Vulkan, by "
        f"Microsoft's compiler")
    install.prebuild_whisper(folder, say)


def _prebuild_signatures(folder: Path, downloaded: Path | None, say=print) -> None:
    """Alankar's signature check (alankar/bridges/signatures: libsodium, from its pinned source, with signatures.c),
    with libsodium's licence: packs and 'alankar upgrade' check signatures with it, on a computer with nothing
    else installed. downloaded: the cache the pinned source is copied from (Windows builds in a neutral home)."""
    from . import install
    from ..bridges import signatures
    from ..bridges.linux import RECORD
    source = install.sodium_source_download()
    if downloaded is not None and (downloaded / source.name).exists() and not source.cached.exists():
        source.cached.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(downloaded / source.name, source.cached)   # (checked again when it is built: size and SHA-256)
    say(f"  the signature check: libsodium {install.security_pinned()['libsodium_source']['version']}, by Zig")
    os.environ[RECORD] = str(folder)
    try:
        signatures.library_path()
    finally:
        del os.environ[RECORD]


def _keep_microsofts_runtime(folder: Path, say=print) -> None:
    """Microsoft's C++ runtime DLLs (Microsoft.VC143.CRT, from the Build Tools' VC\\Redist folder, unchanged), which
    the design and speech pillars' DLLs need, and which Microsoft allows to be passed on with a program
    (THIRD_PARTY_NOTICES.md): a program that uses them gets the ones it needs next to it."""
    from ..bridges.design import RUNTIME_PREFIX, build_tools_runtime
    runtime = build_tools_runtime()
    if runtime is None:
        raise BuildError("Making a Windows release needs Microsoft's C++ runtime from the Build Tools "
                         "(VC\\Redist\\MSVC\\<version>\\x64\\Microsoft.VC143.CRT).")
    kept = folder / f"{RUNTIME_PREFIX}{runtime.parts[-3]}"
    if kept.exists():
        shutil.rmtree(kept)
    shutil.copytree(runtime, kept)
    say(f"  Microsoft's C++ runtime {runtime.parts[-3]} ({len(list(kept.glob('*.dll')))} DLLs, unchanged)")


def _prebuild_torch_for_windows(folder: Path, say=print) -> None:
    """The bridge to LibTorch (alankar_torch.dll and the .lib a program links with), and the tools built against it
    (the graphics card's check, bench's C++ trainer): built by Microsoft's compiler, which LibTorch's C++ needs, so a
    person's computer needs no Build Tools for the AI pillar. LibTorch must be installed on the computer making the
    release ('alankar install ai')."""
    from . import install
    from ..bridges.linux import RECORD
    from ..bridges.torch import BRIDGE, bridge_library, build_tool
    from .bench import BENCH_DIR
    # (each LibTorch for Windows: for NVIDIA graphics cards, and, once pinned, the one built for the processor)
    for choice in [c for c in ("libtorch", "libtorch_cpu") if c in install.pinned()]:
        install._windows_choice = choice
        try:
            if not install.libtorch_installed():
                command = "alankar install ai" if choice == "libtorch" else "alankar install ai-for-processor"
                raise BuildError(f"Making a Windows release needs LibTorch for Windows ([{choice}] in ai.toml) "
                                 f"installed, to prebuild the bridge to it: '{command}'.")
            say(f"  the bridge to LibTorch ({install.libtorch_folder().name}), and its tools, by Microsoft's "
                f"compiler")
            os.environ[RECORD] = str(folder)
            try:
                bridge_library()
                build_tool(BRIDGE.parent / "gpu_check.cpp")
                build_tool(BENCH_DIR / "train_digits.cpp")
            finally:
                del os.environ[RECORD]
        finally:
            install._windows_choice = None


def prebuild_linux_bridges(package: Path, say=print) -> list[Path]:
    """Build every Linux bridge that is compiled against Linux's own libraries' headers (GTK 4, cairo, PulseAudio,
    CUPS, ICU, ...), and raylib, into the release's copy of the package (bridges/prebuilt-linux), named as
    compile_bridge looks for them: so a person's computer needs no -dev packages and no pkg-config. Each is for
    glibc 2.28 and calls those libraries through trampolines (bridges/linux/lazy.py), whose table must list every
    function they call: if it doesn't, this says to write it again."""
    from ..bridges import automation, documents, maps, scheduling, signals, speech
    from ..bridges.games import raylib_linux_library
    from ..bridges.linux import PREBUILT, RECORD, for_glibc, gtk_inputs, lazy
    from .linux_libraries import table_text
    folder = package / "bridges" / PREBUILT.name
    if folder.exists():
        shutil.rmtree(folder)
    os.environ[RECORD] = str(folder)
    try:
        with for_glibc():
            gtk_inputs()
            automation.linux_inputs(other_programs=True)
            documents.linux_system_objects()
            documents.linux_read_object()
            maps.linux_draw_object()
            scheduling.linux_inputs(notifies=True, reads_calendars=True)
            signals.linux_inputs(records=True)
            speech.linux_voice_object()
            speech.linux_sound_object()
            raylib_linux_library(say)
        _prebuild_torch(say)
    finally:
        del os.environ[RECORD]
    _prebuild_signatures(folder, None, say)
    every = sorted(path for path in folder.rglob("*") if path.is_file())
    for piece in every:
        say(f"  {piece.relative_to(folder)}")
    _nothing_of_this_computer(every)
    made = [path for path in every if path.suffix in (".o", ".a")]
    shutil.copy2(_raylib_licence(), folder / "raylib-LICENSE.txt")   # (raylib's zlib licence goes with its copy)
    if table_text(made) != lazy.TABLE.read_text(encoding="utf-8"):
        raise BuildError("The bridges call functions of Linux's libraries that alankar/bridges/linux/"
                         "system_libraries.toml doesn't list (or no longer call some it does). Write it again with "
                         "'python -m alankar.tools.linux_libraries' on these objects, check it, and commit it:\n  "
                         + " ".join(str(p) for p in made))
    return made


def _no_secret_keys(out: Path, say=print) -> None:
    """Refuse to finish a release if the repository it is made from, or the release itself, holds a secret key
    (alankar/tools/secrets_check.py): the signing key never leaves the owner's computer and USB drive."""
    from .secrets_check import check_folder, check_repository
    if (SOURCE / ".git").exists():
        check_repository(SOURCE)
    check_folder(out)
    say("  No secret keys in the repository or the release.")


def _nothing_of_this_computer(files: list[Path]) -> None:
    """A release is public: what it ships prebuilt must not name this person's home folder (with their name in
    it), as debugging information or __FILE__ would. (Not the name alone: 'alank' is in 'alankar'.)"""
    from ..bridges.build import alankar_home
    homes = {str(Path.home()), str(alankar_home())}
    telling = {variant.encode(coding) for home in homes for variant in (home, home.replace("\\", "/"))
               for coding in ("utf-8", "utf-16-le")}
    for path in files:
        data = path.read_bytes()
        found = sorted(text.decode() for text in telling if text in data)
        if found:
            raise BuildError(f"{path.name}, which the release ships prebuilt, names this computer's folders "
                             f"({', '.join(found)}): it must be built without them (-g0, -ffile-prefix-map).")


RELOCATABLE = """#!/bin/sh
'''exec' "$(dirname -- "$(realpath -- "$0")")"/'{name}' "$0" "$@"
' '''
"""


def _relocatable_scripts(python: Path, say=print) -> None:
    """pip's commands in python/bin (mcp, uvicorn, jsonschema...) begin '#!' and the Python's path where the release
    was built, which names this computer's home folder and is wrong on any other: each is given the first lines
    that find the Python beside it instead, wherever the release is unpacked (sh runs the exec; Python reads the
    rest as a string, then the script)."""
    made = 0
    for script in sorted((python / "bin").iterdir()):
        if script.is_symlink() or not script.is_file():
            continue
        data = script.read_bytes()
        first, _, rest = data.partition(b"\n")
        if not first.startswith(b"#!") or str(python).encode() not in first:
            continue
        name = Path(first[2:].strip().decode()).name
        script.write_bytes(RELOCATABLE.format(name=name).encode() + rest)
        made += 1
    say(f"  {made} of pip's commands made to find the Python beside them")


def _ships_nothing_of_this_computer(out: Path, say=print) -> None:
    """Every file the release ships (not __pycache__, which isn't packed): none may name this computer's home
    folder."""
    _nothing_of_this_computer(sorted(path for path in out.rglob("*")
                                     if path.is_file() and not path.is_symlink() and "__pycache__" not in path.parts))
    say("  Nothing in the release names this computer's home folder.")


def _prebuild_torch(say=print) -> None:
    """The bridge to LibTorch, and the tools built against it (the graphics card's check, bench's C++ trainer), for
    each LibTorch for Linux (the processor's, and CUDA's): built against libstdc++'s headers, which a person's
    computer then doesn't need. Both LibTorch builds must be installed on the computer making the release."""
    from . import install
    from ..bridges.torch.linux import BRIDGE, bridge_library, build_tool
    from .bench import BENCH_DIR
    for choice in ("libtorch_linux", "libtorch_linux_cuda"):
        install._linux_choice = choice
        try:
            if not install.libtorch_installed():
                raise BuildError(f"Making a Linux release needs LibTorch for Linux ([{choice}] in ai.toml) installed, "
                                 f"to prebuild the bridge to it: 'alankar install ai' (on a computer with an NVIDIA "
                                 f"card for CUDA's).")
            say(f"  the bridge to LibTorch ({install.libtorch_folder().name}), and its tools")
            bridge_library()
            build_tool(BRIDGE.parent / "gpu_check.cpp")
            build_tool(BENCH_DIR / "train_digits.cpp")
        finally:
            install._linux_choice = None


def _raylib_licence() -> Path:
    from ..bridges.games import raylib_source
    return raylib_source().parent / "LICENSE"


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
    shutil.copytree(HERE, site / "alankar", ignore=NOT_COPIED)
    _package_record(site)
    say("The bridges shipped made by Microsoft's compiler:")
    prebuild_bridges(site / "alankar", say)
    _copy_shipped(out)
    (out / "alankar.cmd").write_bytes(LAUNCHER.encode("ascii"))
    say("Alankar Studio, the editor beginners write and run programs in (built here with Zig):")
    from .studio import EXE, build as build_studio
    build_studio(out / EXE, say=say)
    _no_secret_keys(out, say)
    _ships_nothing_of_this_computer(out, say)
    say(f"Done: {out}")
    return out


LINUX_LAUNCHER = """#!/bin/sh
# Alankar, with its own Python (../python): nothing else is needed. -I: no PYTHON* settings, no user packages.
here=$(dirname "$(readlink -f "$0")")
exec "$here/../python/bin/python3" -I -m alankar "$@"
"""


def linux(out: Path, say=print) -> Path:
    """Build the self-contained Alankar for Linux in out (made empty first), and out's .tar.xz beside it. Run it on
    Linux: the Python comes with its own pip, which installs the packages for this system and is then removed, and
    the tar keeps the files' modes and links."""
    import tarfile
    from .install import _get, size_text
    if not sys.platform.startswith("linux"):
        raise BuildError("Build the Linux release on Linux (WSL will do): its files' modes and links must be kept.")
    out = Path(out).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    pin, download = python_pinned("linux"), python_download("linux")
    say(f"Python {download.name} ({size_text(download.size)}):")
    _get(download, say)
    with tarfile.open(download.cached) as python_archive:   # (not 'archive': that is the function used below)
        python_archive.extractall(out, filter="data")          # (its one folder, python/: 'data' refuses anything outside)
    python = out / "python"
    for name in pin.get("drop", []):
        (python / name).unlink()
        say(f"  left out {name}")

    say("The packages Alankar runs with, from requirements.lock (versions and hashes):")
    wanted = out / "requirements-for-pip.txt"
    wanted.write_text(runtime_requirements(SOURCE / "requirements.lock"), encoding="utf-8")
    interpreter = python / "bin" / "python3"
    done = subprocess.run([str(interpreter), "-I", "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                           "--no-deps", "--require-hashes", "--only-binary=:all:", "--no-compile", "-r", str(wanted)],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=1800)
    wanted.unlink()
    if done.returncode:
        raise BuildError(f"pip couldn't put the packages in place:\n{done.stdout}{done.stderr}".strip())
    gone = subprocess.run([str(interpreter), "-I", "-m", "pip", "uninstall", "--yes", "--quiet", "pip"],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
    if gone.returncode:
        raise BuildError(f"pip couldn't be taken out again:\n{gone.stdout}{gone.stderr}".strip())
    for script in (python / "bin").glob("pip*"):
        script.unlink()
    _relocatable_scripts(python, say)

    say("Alankar itself:")
    site = next((python / "lib").glob("python3.*/site-packages"))
    shutil.copytree(HERE, site / "alankar", ignore=NOT_COPIED)
    _package_record(site)
    say("The bridges built against Linux's own libraries (a person's computer needs no -dev packages for them):")
    prebuild_linux_bridges(site / "alankar", say)
    _copy_shipped(out)
    (out / "bin").mkdir()
    launcher = out / "bin" / "alankar"
    launcher.write_text(LINUX_LAUNCHER, encoding="utf-8", newline="\n")
    launcher.chmod(0o755)
    _no_secret_keys(out, say)
    _ships_nothing_of_this_computer(out, say)

    archive(out, out.with_name(f"alankar-{version()}-linux-x64.tar.xz"), "linux", say)
    say(f"Done: {out}")
    return out


INSTALLER_SCRIPT = SOURCE / "installer" / "alankar.iss"


def inno_compiler() -> Path:
    """Inno Setup 7's compiler, installed for the person on the computer that makes releases (ALANKAR_ISCC chooses
    another). Users of Alankar never need it."""
    import os
    for place in (os.environ.get("ALANKAR_ISCC"),
                  Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 7" / "ISCC.exe",
                  Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 7" / "ISCC.exe"):
        if place and Path(place).is_file():
            return Path(place)
    raise BuildError("Making the installer needs Inno Setup 7 (free: https://jrsoftware.org/isdl.php), installed "
                     "for this user, or ALANKAR_ISCC set to its ISCC.exe.")


def version() -> str:
    with open(SOURCE / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def installer(release: Path, out: Path, say=print) -> Path:
    """The installer .exe for a release's folder, made by Inno Setup (installer/alankar.iss), and the same release
    as .tar.xz, which 'alankar upgrade' downloads."""
    import tempfile
    release, out = Path(release).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as top:
        installed_layout(Path(top), version(), "windows")
        done = subprocess.run([str(inno_compiler()), "/Q", f"/DRelease={release}", f"/DTop={top}",
                               f"/DVersion={version()}", f"/O{out}", str(INSTALLER_SCRIPT)],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=7200)
    if done.returncode:
        raise BuildError(f"Inno Setup couldn't make the installer:\n{done.stdout}{done.stderr}".strip())
    made = out / f"alankar-{version()}-windows-x64.exe"
    say(f"Done: {made}")
    archive(release, out / f"alankar-{version()}-windows-x64.tar.xz", "windows", say)
    return made


def versions_add(listed: Path, channel: str, archives: list[Path], changes: list[str], date: str,
                 url_base: str | None = None, say=print) -> Path:
    """Add this version to the list 'alankar upgrade' reads (versions.toml, published with the releases), with each
    archive's size and SHA-256. The list is then signed by the owner (minisign -S -m versions.toml), and both files
    are uploaded to the release tagged 'versions'."""
    import hashlib
    import tarfile
    from .upgrade import read_list, version_order
    v = version()
    version_order(v)
    if channel not in ("stable", "preview"):
        raise BuildError("The channel is stable or preview.")
    for change in changes:   # (installed versions print the list as it is: 0.1.2 stopped on a ✕ in 0.1.3's)
        odd = sorted({c for c in change if ord(c) > 126 or (ord(c) < 32 and c != "\t")})
        if odd:
            raise BuildError(f"A change line has characters an older Alankar may not be able to print "
                             f"({', '.join(repr(c) for c in odd)}): write them in plain letters. {change!r}")
    base = url_base or f"https://github.com/hackingnuts-dev/alankar/releases/download/v{v}"
    text = listed.read_text(encoding="utf-8") if listed.is_file() else (
        "# The versions of Alankar 'alankar upgrade' can install: written by 'python -m alankar.tools.release "
        "versions-add',\n# signed with Alankar's key (versions.toml.minisig).\n")
    if any(r.version == v for r in read_list(text)):
        raise BuildError(f"{listed.name} already lists {v}.")
    licences = ", ".join(f'"{x}"' for x in release_licences())
    block = [f'\n[[version]]\nversion = "{v}"\nchannel = "{channel}"\ndate = "{date}"\nchanges = [\n']
    block += [f'  "{c.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}",\n' for c in changes]
    block.append("]\n")
    for packed in archives:
        packed = Path(packed)
        system = "windows-x86_64" if "-windows-" in packed.name else "linux-x86_64"
        digest = hashlib.sha256()
        with open(packed, "rb") as f:
            while chunk := f.read(1 << 22):
                digest.update(chunk)
        with tarfile.open(packed) as opened:
            unpacked = sum(m.size for m in opened.getmembers() if m.isfile())
        block.append(f'\n[[version.file]]\nsystem = "{system}"\nname = "{packed.name}"\nurl = "{base}/{packed.name}"\n'
                     f'size = {packed.stat().st_size}\ninstalled = {unpacked}\nsha256 = "{digest.hexdigest()}"\n'
                     f'licences = [{licences}]\n')
    text = text.rstrip("\n") + "\n" + "".join(block)
    read_list(text)
    listed.write_text(text, encoding="utf-8", newline="\n")
    say(f"Added {v} ({channel}) to {listed}. Sign it: minisign -S -s <Alankar's secret key> -m \"{listed}\"")
    return listed


VERSIONS_RELEASE = "versions"
LIST_FILES = ("versions.toml", "versions.toml.minisig")


def _gh(run, *words: str) -> str:
    done = run(["gh", *words], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
               timeout=600)
    if done.returncode != 0:
        raise BuildError(f"gh {' '.join(words)} failed: {(done.stderr or done.stdout).strip()}")
    return done.stdout


def versions_publish(folder: Path, repo: str = "hackingnuts-dev/alankar", run=None, say=print,
                     key: str | None = None) -> Path:
    """Put a signed list of versions (FOLDER's versions.toml and versions.toml.minisig) in the release tagged
    'versions', without the gap 'gh release upload --clobber' leaves (it deletes each file, then uploads the new
    one: for seconds the list answers 404, or the new list meets the old signature).

    1. the pair's signature is checked with Alankar's key, and the list is read as 'alankar upgrade' reads it;
    2. the files there now are kept in FOLDER/replaced (downloaded);
    3. the new pair is uploaded under other names (*.next);
    4. for each file: the one there is renamed *.previous, and at once the new one takes its name (the gap is one
       rename, not an upload; 'alankar upgrade' asks again on a 404 or a signature that doesn't match);
    5. the previous pair is deleted, and the pair is downloaded back into FOLDER/downloaded and compared.
    Returns the downloaded folder."""
    import filecmp
    import json
    import tempfile
    from ..bridges.signatures import SignatureProblem, verify
    from ..packs import ALANKAR_KEY
    from .upgrade import read_list
    run = run or subprocess.run
    folder = Path(folder)
    listed, signature = (folder / name for name in LIST_FILES)
    for path in (listed, signature):
        if not path.is_file():
            raise BuildError(f"{path} isn't there: the folder needs versions.toml and its signature.")
    try:
        verify(listed, signature.read_text(encoding="utf-8"), key or ALANKAR_KEY.read_text(encoding="utf-8"))
    except SignatureProblem as problem:
        raise BuildError(f"{listed} isn't signed with Alankar's key, so it isn't published: {problem}") from None
    text = listed.read_text(encoding="utf-8")
    read_list(text)
    if any(ord(c) > 126 for c in text):
        raise BuildError(f"{listed} has characters an older Alankar may not be able to print: plain letters only.")

    def assets() -> dict[str, int]:
        found = json.loads(_gh(run, "api", f"repos/{repo}/releases/tags/{VERSIONS_RELEASE}"))
        return {a["name"]: a["id"] for a in found.get("assets", [])}

    def rename(asset_id: int, name: str) -> None:
        _gh(run, "api", "-X", "PATCH", f"repos/{repo}/releases/assets/{asset_id}", "-f", f"name={name}")

    there = assets()
    leftover = [n for n in there if n.endswith((".next", ".previous"))]
    if leftover:
        raise BuildError(f"The release '{VERSIONS_RELEASE}' still has {', '.join(sorted(leftover))} from an earlier "
                         "try: look at it first.")
    replaced = folder / "replaced"
    if any(n in there for n in LIST_FILES):
        replaced.mkdir(exist_ok=True)
        _gh(run, "release", "download", VERSIONS_RELEASE, "--repo", repo, "-D", str(replaced), "--clobber",
            *[f"--pattern={n}" for n in LIST_FILES if n in there])
        say(f"The list there now is kept in {replaced}")
    with tempfile.TemporaryDirectory() as scratch:
        nexts = []
        for path in (listed, signature):
            copy = Path(scratch) / (path.name + ".next")
            copy.write_bytes(path.read_bytes())
            nexts.append(str(copy))
        _gh(run, "release", "upload", VERSIONS_RELEASE, "--repo", repo, *nexts)
    uploaded = assets()
    for name in LIST_FILES:
        if name + ".next" not in uploaded:
            raise BuildError(f"{name}.next didn't arrive in the release '{VERSIONS_RELEASE}'; nothing was swapped.")
    for name in LIST_FILES:
        if name in there:
            rename(there[name], name + ".previous")
        rename(uploaded[name + ".next"], name)
        say(f"{name}: the new one is in place")
    for name in LIST_FILES:
        if name in there:
            _gh(run, "api", "-X", "DELETE", f"repos/{repo}/releases/assets/{there[name]}")
    back = folder / "downloaded"
    back.mkdir(exist_ok=True)
    _gh(run, "release", "download", VERSIONS_RELEASE, "--repo", repo, "-D", str(back), "--clobber",
        *[f"--pattern={n}" for n in LIST_FILES])
    for name in LIST_FILES:
        if not filecmp.cmp(folder / name, back / name, shallow=False):
            raise BuildError(f"The {name} downloaded back isn't the one published: look at the release now.")
    say(f"Published, and downloaded back the same into {back}")
    return back


def release_licences() -> list[str]:
    """The licences of what a release carries (THIRD_PARTY_NOTICES.md's table, and Alankar's own)."""
    found = {"Apache 2.0"}
    notices = SOURCE / "THIRD_PARTY_NOTICES.md"
    if notices.is_file():
        for line in notices.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not line.startswith("|") or len(cells) < 3 or cells[2] in ("Licence", "---") or set(cells[2]) <= {"-"}:
                continue
            first = re.split(r"[;,(]", cells[2])[0].strip()
            if first:
                found.add(first)
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    usage = ("Usage: python -m alankar.tools.release windows OUT\n"
             "       python -m alankar.tools.release linux OUT        (on Linux; also makes OUT's .tar.xz)\n"
             "       python -m alankar.tools.release test-tools OUT   (the test tools beside the release in OUT)\n"
             "       python -m alankar.tools.release installer RELEASE OUT   (and OUT's .tar.xz, for upgrades)\n"
             "       python -m alankar.tools.release versions-add LIST stable|preview DATE ARCHIVE... "
             "[--change TEXT]...\n"
             "       python -m alankar.tools.release versions-publish FOLDER   (its signed versions.toml, swapped "
             "in without a gap)")
    if argv[:1] == ["versions-publish"] and len(argv) == 2:
        versions_publish(Path(argv[1]))
        return 0
    if argv[:1] == ["installer"] and len(argv) == 3:
        installer(Path(argv[1]), Path(argv[2]))
        return 0
    if argv[:1] == ["versions-add"] and len(argv) >= 5:
        words, changes = argv[1:], []
        while "--change" in words:
            at = words.index("--change")
            changes.append(words[at + 1])
            del words[at:at + 2]
        versions_add(Path(words[0]), words[1], [Path(a) for a in words[3:]], changes, words[2])
        return 0
    makers = {"windows": windows, "linux": linux, "test-tools": test_tools}
    if len(argv) != 2 or argv[0] not in makers:
        print(usage, file=sys.stderr)
        return 2
    makers[argv[0]](Path(argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
