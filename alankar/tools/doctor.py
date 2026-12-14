"""alankar doctor: check everything Alankar needs on this computer, and say how to fix what is missing.

    Python             this Python, the packages Alankar is installed with (pyproject.toml), and that they are the
                       exact versions in requirements.lock (the same on Windows and Linux)
    Alankar's files    the sentence table, and the C, C++ and JavaScript files the bridges build or load
    Windows programs   Microsoft's linker, its C++ compiler and rc.exe (Visual Studio Build Tools, Windows SDK)
    Linux programs     Zig, by building and running a small program for Linux (on Linux; on Windows, WSL's Ubuntu,
                       which runs them for the tests)
    Other computers    Zig (building for the web), arduino-cli and each board's tools, wokwi-cli and its token
    AI                 LibTorch and the handwritten digits (alankar install ai), and the graphics card
    Games              raylib (alankar install games)
    Design and 3D      OpenCASCADE, built here (alankar install design), and what building it and running a design
                       program need
    Security           libsodium (alankar install security)
    Signals            ONNX Runtime and the BirdNET+ V3.0 sound model (alankar install signals), and a
                       microphone to record from (counted, never turned on)
    Robotics           the robots' and worlds' files, and raylib for 'show the simulation'
    Editor             VS Code and the Alankar extension

On Linux, the pillars that are Windows only for now (alankar/platforms.py) are listed as notes, with what Linux
would use for each, instead of being checked. Each check uses the same code as the build that needs it, so a check
that passes means that build will find what it looks for. Nothing is installed or changed: a missing thing comes with the exact command that fixes it. The Wokwi
token is only checked for; it is never shown.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from ..errors import BuildError
from ..own_folder import OWN_FOLDER

SOURCE = OWN_FOLDER                                   # Alankar's own folder: its source, or a release's (own_folder.py)
PACKAGE = Path(__file__).parents[1]                   # where the alankar package is (installed or not)

# Every file that isn't Python which Alankar reads while it runs, by where it is in the package. pyproject.toml
# ships each one; tests/test_packaging.py keeps the two lists in step.
OWN_FILES = [
    "backend/msvc_compat.c", "backend/windows_runtime.c", "bridges/scheduling/icu_windows.h", "bridges/bare_metal/efi.h", "bridges/bare_metal/kernel.h", "bridges/bare_metal/kernel.c",
    "bridges/bare_metal/memory.c", "bridges/bare_metal/tasks.c", "bridges/bare_metal/libc.c", "bridges/bare_metal/maths.c",
    "bridges/linux/windows_api.c", "bridges/linux/msvc_names.h", "bridges/linux/windows_threads.h",
    "bridges/internet/https.c", "bridges/internet/http_answer.c", "bridges/internet/http_answer.h",
    "bridges/internet/net.h", "bridges/internet/alankar_mbedtls.h", "toolchain/internet.toml", "toolchain/python.toml",
    "bridges/cloud/cloud_tool.c",
    "patterns/core.patterns", "boards/uno.toml", "boards/esp32.toml", "boards/pico.toml", "toolchain/ai.toml",
    "toolchain/games.toml", "toolchain/media.toml", "toolchain/design.toml", "toolchain/build_tools.toml",
    "toolchain/signing.toml", "toolchain/alankar-signing.pub", "bridges/signatures/signatures.c",
    "bridges/python_bridge.c", "bridges/torch/torch_bridge.cpp",
    "bridges/torch/gpu_check.cpp", "bridges/torch/card.h", "bridges/games/games_bridge.c",
    "bridges/games/games_web.js", "bridges/media/media_bridge.c", "bridges/page/page_web.js",
    "bridges/web/web_bridge.c", "bridges/database/database_bridge.c", "bridges/science/science_bridge.c",
    "bridges/science/algebra.h", "bridges/science/algebra.c", "bridges/science/calculus.c",
    "bridges/science/solving.c", "bridges/science/astronomy.cpp", "bridges/science/sgp4/SGP4.cpp",
    "bridges/science/sgp4/SGP4.h", "bridges/science/sgp4/LICENSE", "bridges/design/design_bridge.cpp",
    "bridges/design/design_view.c", "bridges/system/system_bridge.c", "bridges/system/graphics_card.c",
    "bridges/system/heat.c", "bridges/system/changes.c", "bridges/system/system_linux.c",
    "bridges/system/system_linux_card.c", "bridges/system/system_linux_heat.c",
    "bridges/system/system_linux_changes.c", "toolchain/security.toml", "toolchain/records.toml",
    "bridges/security/security_bridge.c", "bridges/security/old_hashes.h", "bridges/security/LICENSE-libsodium",
    "bridges/signals/signals_bridge.c", "bridges/signals/signals_classify.c", "toolchain/signals.toml",
    "bridges/robotics/robot_core.h", "bridges/robotics/robot_core.c", "bridges/robotics/robot_sim.h",
    "bridges/robotics/robot_sim.c", "bridges/robotics/robotics_bridge.c", "bridges/robotics/robot_view.c",
    "bridges/robotics/robot_esp32.cpp", "robots/rover.toml", "robots/camera_rover.toml", "robots/arm.toml",
    "robots/balancer.toml", "robots/worlds/empty.toml", "robots/worlds/wall.toml", "robots/worlds/oval_track.toml",
    "robots/worlds/red_ball.toml", "robots/worlds/flat.toml",
    "bridges/healthcare/healthcare.h", "bridges/healthcare/healthcare_bridge.c",
    "bridges/healthcare/healthcare_view.c", "bridges/healthcare/healthcare_scan.h",
    "bridges/healthcare/healthcare_scan.c", "bridges/healthcare/healthcare_sample.c",
    "bridges/healthcare/healthcare_scan_view.c", "toolchain/healthcare.toml",
    "bridges/security/sealed_records.c",
    "bridges/vision/vision.h", "bridges/vision/vision_bridge.c", "bridges/vision/vision_models.c",
    "toolchain/vision.toml",
    "bridges/speech/speech.h", "bridges/speech/speech_common.c", "bridges/speech/speech_devices.c",
    "bridges/speech/speech_hear.c", "bridges/speech/speech_translate.c", "bridges/speech/speech_voice.c",
    "toolchain/speech.toml",
    "bridges/documents/documents.h", "bridges/documents/documents_common.c", "bridges/documents/documents_fonts.c",
    "bridges/documents/documents_make.c", "bridges/documents/documents_read.c", "toolchain/documents.toml",
    "bridges/scheduling/scheduling.h", "bridges/scheduling/scheduling_common.c", "bridges/scheduling/scheduling_clock.c",
    "bridges/scheduling/scheduling_tasks.c", "bridges/scheduling/scheduling_calendar.c",
    "bridges/scheduling/scheduling_launcher.c", "bridges/scheduling/scheduling_timers_linux.c",
    "bridges/scheduling/scheduling_notify_linux.c",
    "bridges/automation/automation.h", "bridges/automation/automation_common.c",
    "bridges/automation/automation_files.c", "bridges/automation/automation_ui.c",
    "bridges/music/music.c", "bridges/json_reading/json.c", "bridges/maps/maps.c", "toolchain/maps.toml", "bridges/cloud/cloud.c", "bridges/cloud/function_runner.mjs",
    # (Linux's, step 4 and 5)
    "bridges/linux/gtk_ui.c", "bridges/linux/outline_names.h", "bridges/linux/windows_files.h",
    "bridges/linux/lazy_libraries.c", "bridges/linux/system_libraries.toml",
    "bridges/automation/automation_files_posix.c", "bridges/automation/automation_ui_atspi.c",
    "bridges/database/postgres_helper.c", "bridges/documents/documents_fonts_linux.c", "bridges/games/raylib_linux.c",
    "bridges/speech/speech_sound_linux.c", "bridges/speech/speech_voice_linux.c", "bridges/torch/torch_pictures.c",
]
EXTENSION_SOURCE = SOURCE / "editor" / "vscode"
EXTENSION_ID = "alankar.alankar"

BUILD_TOOLS = ('winget install Microsoft.VisualStudio.BuildTools --override "--passive --wait '
               '--add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"')
WINDOWS_SDK = "winget install Microsoft.WindowsSDK.10.0.26100"
ON_LINUX = sys.platform.startswith("linux")
WOKWI_INSTALL = ("curl -L https://wokwi.com/ci/install.sh | sh" if ON_LINUX else
                 "iwr https://wokwi.com/ci/install.ps1 -useb | iex")
WOKWI_TOKEN = ("add  export WOKWI_CLI_TOKEN='your token'  to ~/.profile   (make the token at "
               "https://wokwi.com/dashboard/ci, then open a new terminal)" if ON_LINUX else
               '[Environment]::SetEnvironmentVariable("WOKWI_CLI_TOKEN", "your token", "User")   '
               '(make the token at https://wokwi.com/dashboard/ci, then open a new terminal)')
ARDUINO_INSTALL = ("curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | "
                   "BINDIR=~/.local/bin sh" if ON_LINUX else "winget install ArduinoSA.CLI")
LOCK = SOURCE / "requirements.lock"
UV = "~/.local/bin/uv"

# What each group of packages is for (the extras in pyproject.toml).
EXTRAS = {"": "compiling programs", "langserver": "the VS Code extension's language server",
          "web": "building for the web", "dev": "running Alankar's own tests"}
CHECKED_ELSEWHERE = {"ziglang"}  # (has a check of its own, that also runs it)


@dataclass
class Finding:
    what: str            # what was checked: "Microsoft's linker (link.exe)"
    ok: bool
    detail: str = ""     # what was found, or what is wrong, in plain English
    fix: str = ""        # the exact command that fixes it
    note: bool = False   # fine, but worth knowing (no graphics card: networks run on the processor)


def command(path: Path | str) -> str:
    """A program's path as it is typed in PowerShell (a path with a space needs & and quotes)."""
    path = str(path)
    return f'& "{path}"' if " " in path else path


def python_command() -> str:
    return command(sys.executable)


def _run(*words, timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run([str(w) for w in words], capture_output=True, text=True, timeout=timeout)


# --- Python and its packages ------------------------------------------------------------------------

_OPERATORS = (">=", "<=", "==", "!=", "~=", "<", ">")


def _version(text: str) -> tuple[int, ...]:
    """'2.1.1' -> (2, 1, 1); '0.50.0rc1' -> (0, 50, 0): the numbers at the start of each part."""
    numbers = []
    for part in text.split("."):
        digits = re.match(r"\d+", part)
        if not digits:
            break
        numbers.append(int(digits.group()))
    return tuple(numbers)


def _padded(a: tuple, b: tuple) -> tuple[tuple, tuple]:
    size = max(len(a), len(b))
    return a + (0,) * (size - len(a)), b + (0,) * (size - len(b))


def satisfies(version: str, spec: str) -> bool:
    """Does this version fit a pip version spec such as '>=2.1,<3' or '==0.17.1'?"""
    for part in filter(None, (p.strip() for p in spec.split(","))):
        operator = next((o for o in _OPERATORS if part.startswith(o)), "")
        wanted = part[len(operator):].strip()
        have, want = _padded(_version(version), _version(wanted))
        if operator == "~=":  # ~=2.1: 2.1 or newer, but still 2.x
            prefix = _version(wanted)[:-1]
            fits = have >= want and _version(version)[:len(prefix)] == prefix
        else:
            fits = {">=": have >= want, "<=": have <= want, "==": have == want, "": have == want,
                    "!=": have != want, "<": have < want, ">": have > want}[operator]
        if not fits:
            return False
    return True


@dataclass(frozen=True)
class Requirement:
    name: str
    spec: str        # '>=2.1,<3', or '' for any version
    extra: str       # '' (always needed), 'langserver', 'web', 'dev'

    @property
    def pip(self) -> str:
        return f'"{self.name}{self.spec}"'


def parse_requirement(line: str) -> Requirement | None:
    """'pygls<3,>=2.1; extra == "langserver"' -> Requirement('pygls', '<3,>=2.1', 'langserver')."""
    wanted, _, marker = line.partition(";")
    extra = re.search(r"""extra\s*==\s*['"]([^'"]+)['"]""", marker)
    found = re.match(r"\s*([A-Za-z0-9_.\-]+)\s*(\[[^\]]*\])?\s*\(?([^)]*)\)?", wanted)
    if not found:
        return None
    return Requirement(found.group(1), found.group(3).replace(" ", ""), extra.group(1) if extra else "")


def requirements() -> list[Requirement]:
    """What Alankar is installed with, from its own package's record (pyproject.toml's dependencies and extras),
    leaving out Alankar itself (dev is 'alankar[langserver,web]')."""
    found = [parse_requirement(line) for line in metadata.requires("alankar") or []]
    return [r for r in found if r is not None and r.name.lower() != "alankar"]


def installed_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def check_python() -> list[Finding]:
    version = ".".join(map(str, sys.version_info[:3]))
    found = [Finding(f"Python {version}", sys.version_info >= (3, 11), f"at {sys.executable}",
                     f"{UV} python install 3.14   (then make the venv again with it: docs/linux.md)" if ON_LINUX else
                     "winget install Python.Python.3.14   (then make the .venv again with it)")]
    if not ON_LINUX:  # (Python functions inside a program)
        dll = Path(sys.base_prefix) / "python3.dll"
        found.append(Finding("python3.dll", dll.exists(), f"for programs that use Python functions; "
                             + (f"in {dll.parent}" if dll.exists() else f"not in {dll.parent}"),
                             "winget install Python.Python.3.14   (the python.org Python has it)"))
    else:  # (on Linux: Python's shared library, which such a program loads)
        found.append(check_libpython())
    try:
        reqs = requirements()
    except metadata.PackageNotFoundError:
        return found + [Finding("Alankar's packages", False, "Alankar isn't installed into this Python",
                                f'cd "{SOURCE}"; {python_command()} -m pip install -e ".[dev]"')]
    for req in reqs:
        if req.name.lower() in CHECKED_ELSEWHERE:
            continue
        have = installed_version(req.name)
        purpose = EXTRAS.get(req.extra, f"the '{req.extra}' extra")
        fix = f"{python_command()} -m pip install {req.pip}"
        if have is None:
            found.append(Finding(req.name, False, f"for {purpose}; it isn't installed", fix))
        elif req.spec and not satisfies(have, req.spec):
            found.append(Finding(f"{req.name} {have}", False, f"for {purpose}; Alankar needs {req.spec}", fix))
        else:
            found.append(Finding(f"{req.name} {have}", True, f"for {purpose}"))
    return found + check_lock()


def lock_pins(text: str, platform: str | None = None) -> dict[str, str]:
    """requirements.lock's packages for this kind of computer: name -> version (a pin with a marker, such as
    colorama's "; sys_platform == 'win32'", only where the marker holds)."""
    platform = platform or sys.platform
    pins = {}
    for line in text.splitlines():
        found = re.match(r"([A-Za-z0-9_.\-]+)==([^\s;\\]+)\s*(?:;\s*([^\\]+?))?\s*\\?$", line)
        if not found:
            continue
        name, version, marker = found.groups()
        if marker:
            wanted = re.match(r"sys_platform\s*(==|!=)\s*'([^']+)'$", marker.strip())
            if wanted is None or (platform == wanted.group(2)) != (wanted.group(1) == "=="):
                continue
        pins[name.lower().replace("_", "-")] = version
    return pins


def lock_fix() -> str:
    if ON_LINUX:
        return (f'cd "{SOURCE}"; {UV} pip sync --python {sys.executable} requirements.lock; '
                f"{UV} pip install --python {sys.executable} --no-deps -e .")
    return (f'cd "{SOURCE}"; {python_command()} -m pip install --require-hashes -r requirements.lock; '
            f"{python_command()} -m pip install --no-deps -e .")


def check_lock() -> list[Finding]:
    """Every package is the exact version requirements.lock says, so Windows and Linux test the same thing (only
    when Alankar is installed from its source, where the lock is)."""
    if not LOCK.is_file():
        return []
    pins = lock_pins(LOCK.read_text(encoding="utf-8"))
    if not (SOURCE / "pyproject.toml").is_file():   # (a self-contained Alankar: only what it runs with is in it)
        from .release import RUNTIME
        pins = {name: version for name, version in pins.items() if name.lower() in RUNTIME}
    different = []
    for name, version in sorted(pins.items()):
        have = installed_version(name)
        if have != version:
            different.append(f"{name} {have or 'missing'} (the lock says {version})")
    if different:
        return [Finding("requirements.lock", False, "these aren't the versions it pins: " + ", ".join(different),
                        lock_fix())]
    return [Finding(f"requirements.lock ({len(pins)} packages)", True, "every package is the exact version it pins")]


def check_own_files() -> list[Finding]:
    """Alankar's own files that aren't Python: an install that left any out (as one built from an older
    pyproject.toml did) builds some programs and fails on others."""
    missing = [name for name in OWN_FILES if not (PACKAGE / name).is_file()]
    if (SOURCE / "pyproject.toml").is_file() and (SOURCE / "alankar") == PACKAGE:
        fix = f'cd "{SOURCE}"; {python_command()} -m pip install -e ".[dev]"'
    else:
        fix = (f"{python_command()} -m pip install --force-reinstall --no-deps <the Alankar folder or wheel it was "
               f"installed from>")
    if not missing:
        return [Finding(f"Alankar's own files ({len(OWN_FILES)})", True,
                        f"the sentence table and the bridges' C, C++ and JavaScript, in {PACKAGE}")]
    return [Finding(f"Alankar's own files", False, f"{len(missing)} of {len(OWN_FILES)} weren't installed: "
                    + ", ".join(missing), fix)]


# --- Microsoft's tools, for Windows programs --------------------------------------------------------------

def _visual_studio_without_cpp() -> str | None:
    """Where Visual Studio is, if it is installed but without the C++ tools."""
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio/Installer/vswhere.exe"
    if not vswhere.exists():
        return None
    found = _run(vswhere, "-latest", "-products", "*", "-property", "installationPath").stdout.strip().splitlines()
    return found[0] if found else None


def _add_cpp_tools(path: str) -> str:
    setup = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio/Installer/setup.exe"
    return (f'{command(setup)} modify --installPath "{path}" --add Microsoft.VisualStudio.Workload.VCTools '
            f"--includeRecommended --passive")


def check_microsoft() -> list[Finding]:
    from ..backend.msvc_linker import find_msvc, msvc_environment
    try:
        tools = find_msvc()
    except BuildError as problem:
        said = str(problem)
        if "Windows SDK" in said:
            return [Finding("Microsoft's linker (link.exe)", False,
                            "Visual Studio's C++ tools are here, but the Windows SDK libraries aren't", WINDOWS_SDK)]
        existing = _visual_studio_without_cpp()
        return [Finding("Microsoft's linker (link.exe)", False,
                        "needed to make every Windows program; " + said.split(". Install")[0].rstrip(".") + ".",
                        _add_cpp_tools(existing) if existing else BUILD_TOOLS)]
    msvc_version = tools.link_exe.parents[3].name
    found = [Finding(f"Microsoft's linker (link.exe), MSVC {msvc_version}", True, str(tools.link_exe))]
    try:
        msvc_environment()
        found.append(Finding("Microsoft's C++ compiler (cl.exe)", True, "for the Python and AI bridges"))
    except BuildError:
        found.append(Finding("Microsoft's C++ compiler (cl.exe)", False,
                             "for the Python and AI bridges; it should be next to the linker, but isn't",
                             _add_cpp_tools(str(tools.link_exe.parents[7]))))
    rc = next((d / "rc.exe" for d in tools.tool_dirs if (d / "rc.exe").exists()), None)
    sdk = tools.library_dirs[1].parents[1].name
    found.append(Finding(f"rc.exe (Windows SDK {sdk})", rc is not None,
                         "for programs with windows, buttons and menus; "
                         + (str(rc) if rc else "it isn't with the Windows SDK's other tools"), WINDOWS_SDK))
    return found


# --- other computers: the web, boards, the simulator ----------------------------------------------------

def check_zig() -> list[Finding]:
    pin = next((r for r in _requirements_or_empty() if r.name.lower() == "ziglang"), None)
    spec = pin.spec if pin else ""
    fix = f"{python_command()} -m pip install {pin.pip if pin else 'ziglang'}"
    have = installed_version("ziglang")
    if have is None:
        return [Finding("Zig's linker (ziglang)", False, "for 'alankar build for web'; it isn't installed", fix)]
    if spec and not satisfies(have, spec):
        return [Finding(f"Zig's linker (ziglang {have})", False, f"for 'alankar build for web'; Alankar needs {spec}",
                        fix)]
    ran = _run(sys.executable, "-m", "ziglang", "version")
    if ran.returncode != 0:
        return [Finding(f"Zig's linker (ziglang {have})", False, "it is installed but doesn't run: "
                        + (ran.stderr or ran.stdout).strip(), f"{fix} --force-reinstall")]
    return [Finding(f"Zig's linker (ziglang {have})", True, "for programs for Linux, and 'alankar build for web' and "
                    "'build for bare metal'")]


QEMU_INSTALL = ("sudo apt install qemu-system-x86 ovmf   (sudo asks for your password: run it yourself)" if ON_LINUX
                else "winget install SoftwareFreedomConservancy.QEMU   (or the installer from "
                     "https://qemu.weilnetz.de/w64/; either asks for administrator rights)")


def check_qemu() -> list[Finding]:
    """QEMU and its OVMF firmware, which 'alankar run for bare metal' and the bare-metal tests start programs in."""
    from .qemu import find_qemu
    found = find_qemu()
    if found is None:
        return [Finding("QEMU with OVMF (UEFI firmware)", False,
                        "for 'alankar run for bare metal', which tries a program built for bare metal in a virtual "
                        "machine; it isn't installed", QEMU_INSTALL)]
    try:
        version = found.version()
    except (OSError, subprocess.SubprocessError) as problem:
        return [Finding("QEMU with OVMF (UEFI firmware)", False, f"it is installed but doesn't run: {problem}",
                        QEMU_INSTALL)]
    return [Finding(f"QEMU {version} with OVMF (UEFI firmware)", True,
                    f"for 'alankar run for bare metal', in {found.program.parent}")]


def _requirements_or_empty() -> list[Requirement]:
    try:
        return requirements()
    except metadata.PackageNotFoundError:
        return []


def core_fix(cli: str, board, configured_urls: list[str]) -> str:
    """The commands that install a board's tools with arduino-cli (telling it where they are, if it must)."""
    steps = []
    if board.index_url and board.index_url not in configured_urls:
        steps.append(f"{cli} config add board_manager.additional_urls {board.index_url}")
    steps += [f"{cli} core update-index", f"{cli} core install {board.core}"]
    return "; ".join(steps)


def installed_cores(said: str) -> dict[str, str]:
    """arduino-cli core list --format json -> {'arduino:avr': '1.8.8', ...} (old and new layouts)."""
    data = json.loads(said or "{}")
    platforms = data.get("platforms", []) if isinstance(data, dict) else data
    return {p["id"]: p.get("installed_version") or p.get("installed", "")
            for p in platforms or [] if p.get("installed_version") or p.get("installed")}


def check_arduino() -> list[Finding]:
    from ..backend.arduino import arduino_cli
    from ..boards import boards
    every = sorted(boards().values(), key=lambda b: b.key)
    try:
        found_cli = arduino_cli()
    except BuildError:
        return [Finding("arduino-cli", False, "for 'alankar build for uno' (esp32, pico) and 'alankar simulate'",
                        f"{ARDUINO_INSTALL}   (then open a new terminal, and run 'alankar doctor' again for each "
                        "board's tools)")]
    cli = command(found_cli) if not shutil.which("arduino-cli") else "arduino-cli"
    version = ""
    try:
        version = json.loads(_run(found_cli, "version", "--format", "json").stdout).get("VersionString", "")
    except (ValueError, AttributeError):
        pass
    findings = [Finding(f"arduino-cli {version}".strip(), True, found_cli)]
    try:
        cores = installed_cores(_run(found_cli, "core", "list", "--format", "json", timeout=60).stdout)
        config = json.loads(_run(found_cli, "config", "dump", "--format", "json").stdout or "{}")
        urls = (config.get("config", config).get("board_manager") or {}).get("additional_urls") or []
    except (ValueError, subprocess.TimeoutExpired) as problem:
        return findings + [Finding("the boards' tools", False, f"arduino-cli didn't say which are installed: {problem}",
                                   f"{cli} core list")]
    for board in every:
        have = cores.get(board.core)
        findings.append(Finding(f"{board.name} tools ({board.core}{' ' + have if have else ''})", bool(have),
                                f"for 'alankar build for {board.key}'" + ("" if have else "; they aren't installed"),
                                core_fix(cli, board, urls)))
    return findings


def check_wokwi() -> list[Finding]:
    from ..backend.wokwi import token, wokwi_cli
    try:
        found = wokwi_cli()
        said = _run(found, "--version").stdout.strip().split()
        findings = [Finding(f"wokwi-cli {said[0] if said else ''}".strip(), True, "for 'alankar simulate'")]
    except BuildError:
        findings = [Finding("wokwi-cli", False, "for 'alankar simulate'", WOKWI_INSTALL)]
    has_token = bool(token())  # (only whether there is one: it is never shown)
    findings.append(Finding("Wokwi token (WOKWI_CLI_TOKEN)", has_token,
                            "set (not shown)" if has_token else "wokwi-cli needs it to simulate; it isn't set",
                            WOKWI_TOKEN))
    return findings


# --- the AI pillar ----------------------------------------------------------------------------------

NO_NVIDIA_CARD = ("There is no NVIDIA graphics card here, so this is LibTorch built for the processor only: "
                  "networks train and run on the processor, more slowly, and everything else works.")

def check_ai(check_card: bool = True) -> list[Finding]:
    from ..platforms import on_linux
    from .install import (_folder_of, _installed_as, check_gpu, libtorch_folder, libtorch_installed,
                          libtorch_pinned, mnist_folder, mnist_installed, nvidia_card_here, pinned)
    torch = libtorch_pinned()
    installed, folder = libtorch_installed(), libtorch_folder()
    card_here = nvidia_card_here()
    if not card_here and not installed and "libtorch_cpu" in pinned() and not on_linux():
        torch = pinned()["libtorch_cpu"]   # (what 'alankar install ai' gets here, without an NVIDIA card)
        installed, folder = _installed_as(torch), _folder_of(torch)
    where = f"{'in' if installed else 'not yet in'} {folder}"
    if "cuda" in torch:
        libtorch = Finding(f"LibTorch {torch['version']} (CUDA {torch['cuda']})", installed,
                           f"for networks; {where}" + ("" if card_here else
                                                       "; with no NVIDIA card here, networks run on the processor"),
                           "alankar install ai")
    else:   # (built for the processor only: say so plainly)
        libtorch = Finding(f"LibTorch {torch['version']} (built for the processor)", installed,
                           f"{NO_NVIDIA_CARD} ({where})" if not card_here else f"for networks, on the processor; {where}",
                           "alankar install ai")
    findings = [
        libtorch,
        Finding("The handwritten digits (MNIST)", mnist_installed(),
                f"for 'the handwritten digits'; {'in' if mnist_installed() else 'not yet in'} {mnist_folder()}",
                "alankar install ai"),
    ]
    if not libtorch_installed():
        findings.append(Finding("The graphics card", True, "not checked until LibTorch is installed", note=True))
        return findings
    if not check_card:
        return findings
    try:
        card = check_gpu()
    except BuildError as problem:
        findings.append(Finding("The graphics card", False, "the small LibTorch program that checks it couldn't be "
                                f"built or run: {str(problem).splitlines()[0]}",
                                "Fix the Microsoft tools above first, then run 'alankar doctor' again"))
        return findings
    if card.processor_only:
        findings.append(Finding("The graphics card", card.right, (
            f"this LibTorch is built for the processor, so networks run there (a 1024 by 1024 matrix multiply took "
            f"{card.seconds * 1000:.1f} ms, and its answer was right)") if card.right else
            "the processor gave a wrong answer to a matrix multiply", "" if card.right else "alankar install ai",
            note=card.right))
    elif card.cuda and card.right:
        findings.append(Finding(f"The graphics card: {card.device}", True,
                                f"networks run on it (a 4096 by 4096 matrix multiply took {card.seconds * 1000:.1f} "
                                f"ms, and its answer was right)"))
    elif card.cuda:
        findings.append(Finding(f"The graphics card: {card.device}", False,
                                "it gave a wrong answer to a matrix multiply, so networks can't be trusted on it",
                                "Install the newest driver from https://www.nvidia.com/drivers, restart, then run "
                                "'alankar doctor' again"))
    else:
        findings.append(Finding("The graphics card", True, "there is no NVIDIA card LibTorch can use, so networks "
                                "run on the processor (slower, but they work)", note=True))
    return findings


# --- the graphics and games pillar ------------------------------------------------------------------------

def check_games() -> list[Finding]:
    from .install import games_pinned, raylib_folder, raylib_installed
    version = games_pinned()["raylib"]["version"]
    installed = raylib_installed()
    found = [Finding(f"raylib {version}", installed,
                     f"for game windows; {'in' if installed else 'not yet in'} {raylib_folder()}",
                     "alankar install games")]
    from . import opengl
    offered = opengl.offered()
    if offered and opengl.number(offered[0]) >= opengl.NEEDED:
        found.append(Finding("OpenGL 3.3", True, f"for game windows and 3D views: the graphics driver offers "
                                                 f"OpenGL {offered[0]} ({offered[1]})"))
    else:   # (a note, not a failure: everything else works without it)
        has = f"offers only OpenGL {offered[0]} ({offered[1]})" if offered else "offers no OpenGL"
        found.append(Finding("OpenGL 3.3", True, f"this computer's graphics driver {has}, so games and 3D views "
                                                 f"can't open their windows. To fix it: {opengl.what_to_do()}",
                             note=True))
    return found


def check_games_linux() -> list[Finding]:
    """On Linux: raylib built by Zig (games, the robot simulator in 3D, heart signals' and scans' pictures), X11's
    headers to build it, a desktop to draw on, and FFmpeg's Linux libraries (the LGPL build) for video."""
    from .install import ffmpeg_folder, ffmpeg_installed, games_pinned, media_pinned, raylib_installed
    from ..bridges.games import RAYLIB_X11, raylib_linux_folder, raylib_prebuilt_name
    from ..bridges.linux import PREBUILT
    version = games_pinned()["raylib"]["version"]
    source = raylib_installed()
    prebuilt = (PREBUILT / raylib_prebuilt_name()).exists()
    built = prebuilt or (raylib_linux_folder() / "lib" / "libraylib.a").exists()
    found = [Finding(f"raylib {version}, built for Linux", source and built,
                     f"for game windows, the robot simulator in 3D and heart signals' pictures; "
                     + ("prebuilt with this release" if prebuilt else f"in {raylib_linux_folder()}" if built else
                        "its source is there, and it is built by the first program that draws" if source else
                        "not yet installed"), "alankar install games")]
    found.append(linux_libraries_finding("X11", RAYLIB_X11, ["x11"], "game windows (raylib's, on X11)"))
    desktop = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    found.append(Finding("A desktop to draw on", True, (
        f"games, views and pictures are drawn on it (DISPLAY={os.environ.get('DISPLAY', '')!r}, "
        f"WAYLAND_DISPLAY={os.environ.get('WAYLAND_DISPLAY', '')!r})") if desktop else
        "neither DISPLAY nor WAYLAND_DISPLAY is set here, so programs can't open game windows or draw pictures",
        note=not desktop))
    ffmpeg = media_pinned()["ffmpeg_linux"]
    has = ffmpeg_installed()
    checked = has and (ffmpeg_folder() / ".alankar-lgpl-check").exists()
    found.append(Finding(f"FFmpeg {ffmpeg['version']} for Linux (LGPL only)", has and checked,
                         f"for video and sound in other formats; " + (
                             f"in {ffmpeg_folder()}, checked to have no GPL code" if checked else "not yet installed"),
                         "alankar install media"))
    return found


def check_ai_linux() -> list[Finding]:
    """On Linux: LibTorch for Linux (built for NVIDIA graphics cards, or for the processor only), the digits, and
    libstdc++'s headers, which the bridge to LibTorch is built against (alankar/bridges/torch/linux.py)."""
    from .install import (libtorch_folder, libtorch_installed, libtorch_pinned, mnist_folder, mnist_installed,
                          nvidia_card_here)
    from ..bridges.torch.linux import APT_PACKAGE, libstdcxx_headers
    torch = libtorch_pinned()
    cuda = "cuda" in torch
    card = nvidia_card_here()
    built_for = f"CUDA {torch['cuda']}" if cuda else "the processor"
    found = [Finding(f"LibTorch {torch['version']} for Linux ({built_for})", libtorch_installed(),
                     ("for networks, which run on the NVIDIA graphics card" if cuda else
                      "for networks, which run on the processor"
                      + (" (there is an NVIDIA card here: 'alankar install ai' gets the build for it)" if card else ""))
                     + f"; {'in' if libtorch_installed() else 'not yet in'} {libtorch_folder()}",
                     "alankar install ai"),
             Finding("The handwritten digits (MNIST)", mnist_installed(),
                     f"for 'the handwritten digits'; {'in' if mnist_installed() else 'not yet in'} {mnist_folder()}",
                     "alankar install ai")]
    from ..bridges.linux import in_a_release
    if in_a_release():   # (its bridge to LibTorch comes prebuilt, for each LibTorch build: no headers needed)
        found.append(Finding("The bridge to LibTorch", True, "prebuilt with this release; it uses the system's own "
                             "C++ library (libstdc++6, which every Ubuntu has) at run time"))
        return found
    try:
        headers = libstdcxx_headers()[0]
        found.append(Finding("GCC's C++ library's headers (libstdc++)", True,
                             f"to build the bridge to LibTorch, which is built with them; in {headers}"))
    except BuildError:
        found.append(Finding("GCC's C++ library's headers (libstdc++)", False,
                             "LibTorch for Linux is built with libstdc++, so the bridge to it is built against its "
                             "headers, which aren't here", f"sudo apt install {APT_PACKAGE}"))
    return found


def check_design_linux() -> list[Finding]:
    """On Linux: OpenCASCADE built by Zig. (The CMake and Ninja its build needs, 'alankar install design' downloads
    itself where they aren't here, saying so first.)"""
    from .install import design_pinned
    from ..bridges.design.linux import occt_linux_folder, occt_linux_installed
    version = design_pinned()["occt"]["version"]
    installed = occt_linux_installed()
    return [Finding(f"OpenCASCADE {version} for Linux", installed,
                    f"for shapes; {'built, in' if installed else 'not yet built into'} {occt_linux_folder()}",
                    "alankar install design")]


def check_design() -> list[Finding]:
    from ..bridges.design import prebuilt_folder, runtime_folder, shipped
    from .install import build_tools, design_pinned, occt_folder, occt_installed, InstallError
    version = design_pinned()["occt"]["version"]
    if shipped():   # (a Windows release: OCCT, the bridge and Microsoft's C++ runtime came with it, built)
        runtime = runtime_folder()
        return [Finding(f"OpenCASCADE {version}", True, f"for shapes; came with Alankar, built, in "
                        f"{prebuilt_folder()}"),
                Finding("Microsoft's C++ runtime, to copy", runtime is not None,
                        "put next to a design program, so it runs anywhere; "
                        + (f"in {runtime}" if runtime else "it should have come with Alankar, and isn't there"),
                        reinstall_fix())]
    installed = occt_installed()
    found = [Finding(f"OpenCASCADE {version}", installed,
                     f"for shapes; {'built, in' if installed else 'not yet built into'} {occt_folder()}",
                     "alankar install design")]
    if not installed:
        try:
            build_tools()
            found.append(Finding("CMake and Ninja", True, "to build OpenCASCADE (they come with the Build Tools)"))
        except InstallError as problem:
            found.append(Finding("CMake and Ninja", False, str(problem),
                                 "Visual Studio Installer: Modify the Build Tools, and tick 'C++ CMake tools for "
                                 "Windows'"))
    runtime = runtime_folder()
    found.append(Finding("Microsoft's C++ runtime, to copy", runtime is not None,
                         f"put next to a design program, so it runs where Visual Studio isn't; "
                         + (f"in {runtime}" if runtime else "the Build Tools have no VC/Redist folder"),
                         BUILD_TOOLS))
    return found


def check_security() -> list[Finding]:
    from .install import security_pinned, sodium_folder, sodium_installed
    version = security_pinned()["libsodium"]["version"]
    installed = sodium_installed()
    return [Finding(f"libsodium {version}", installed,
                    f"for encryption, signatures and stored passwords; {'in' if installed else 'not yet in'} "
                    f"{sodium_folder()}", "alankar install security")]


def check_security_linux() -> list[Finding]:
    """On Linux: libsodium built from its source by Zig (alankar install security)."""
    from .install import security_pinned, sodium_linux_folder, sodium_linux_installed
    version = security_pinned()["libsodium_source"]["version"]
    installed = sodium_linux_installed()
    return [Finding(f"libsodium {version}, built for Linux", installed,
                    f"for encryption, signatures and stored passwords; {'in' if installed else 'not yet in'} "
                    f"{sodium_linux_folder()}", "alankar install security")]


def _pkg_config_has(module: str) -> bool:
    return shutil.which("pkg-config") is not None and subprocess.run(["pkg-config", "--exists", module]).returncode == 0


def _loadable(key: str) -> bool:
    """Can a program load this of Linux's own libraries (system_libraries.toml's key), as it would when it first
    uses it?"""
    import ctypes
    from ..bridges.linux.lazy import libraries
    library = next(each for each in libraries() if each["key"] == key)
    for name in library["names"]:
        for each in ([name % v for v in range(99, 49, -1)] if library.get("versioned") else [name]):
            try:
                ctypes.CDLL(each)
                return True
            except OSError:
                pass
    return False


def apt_package(packages: list[str]) -> str:
    """The first of a library's packages (newest naming first) this system's apt knows."""
    if shutil.which("apt-cache"):
        for package in packages:
            if subprocess.run(["apt-cache", "show", "--no-all-versions", package], capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=60).returncode == 0:
                return package
    return packages[0]


def linux_libraries_finding(what: str, modules: list[str], keys: list[str], used_for: str) -> Finding:
    """Some of Linux's own libraries a pillar uses. In a release, its bridges come prebuilt, and a program loads
    the libraries when it first uses them: are they there (on a desktop, they are)? From Alankar's source, building
    the bridges needs their headers (-dev packages, found by pkg-config)."""
    from ..bridges.linux import SYSTEM, in_a_release
    if in_a_release():
        from ..bridges.linux.lazy import libraries
        missing = [each for each in libraries() if each["key"] in keys and not _loadable(each["key"])]
        packages = list(dict.fromkeys(apt_package(each["packages"]) for each in missing))
        return Finding(what, not missing,
                       f"there, for {used_for} (a program loads them when it first uses them)" if not missing else
                       f"{', '.join(each['names'][0].replace('%d', 'N') for each in missing)} "
                       f"{'is' if len(missing) == 1 else 'are'} not on this computer: "
                       f"a program that uses {used_for} says so, and offers to install it",
                       f"sudo apt install {' '.join(packages)}" if missing else "")
    absent = [m for m in modules if not _pkg_config_has(m)
              and not (m == "cups" and Path("/usr/include/cups/cups.h").exists())]
    return Finding(what, not absent,
                   f"headers for building {used_for} (Alankar's source; a release has these bridges prebuilt)"
                   if not absent else f"{', '.join(absent)} isn't installed for building (from Alankar's source)",
                   f"sudo apt install {' '.join(dict.fromkeys(SYSTEM[m] for m in absent))}" if absent else "")


def linux_printers() -> tuple[list[str], str]:
    """The printers CUPS knows of, and the default one ("" if there is none): empty if CUPS's own commands (lpstat)
    aren't installed or CUPS isn't running."""
    if shutil.which("lpstat") is None:
        return [], ""
    names = subprocess.run(["lpstat", "-e"], capture_output=True, text=True, timeout=20)
    default = subprocess.run(["lpstat", "-d"], capture_output=True, text=True, timeout=20)
    found = [line.strip() for line in names.stdout.splitlines() if line.strip()] if names.returncode == 0 else []
    said = default.stdout.strip() if default.returncode == 0 else ""
    return found, said.split(":", 1)[1].strip() if ":" in said and found else ""


def check_documents_linux() -> list[Finding]:
    """On Linux: making PDFs (Alankar's own C, with fontconfig, FreeType and HarfBuzz for fonts, and gdk-pixbuf for
    pictures), the fonts it may put in them, reading and printing them (PDFium for Linux), and CUPS."""
    findings = []
    for module, key, what in (("fontconfig", "fontconfig", "finding fonts (fontconfig)"),
                              ("freetype2", "freetype", "reading fonts (FreeType)"),
                              ("harfbuzz", "harfbuzz", "shaping words, such as Hindi's joined letters (HarfBuzz)"),
                              ("gdk-pixbuf-2.0", "gdk_pixbuf", "pictures in documents (gdk-pixbuf)"),
                              ("cups", "cups", "printing (CUPS)")):
        findings.append(linux_libraries_finding(f"PDFs: {what}", [module], [key], what))
    if shutil.which("fc-list"):
        for what, language, package in (("English text", "en", "fonts-dejavu-core"),
                                        ("Hindi text", "hi", "fonts-noto-core")):
            listed = subprocess.run(["fc-list", f":lang={language}:outline=true", "family"], capture_output=True,
                                    text=True, timeout=60).stdout.split("\n")
            families = sorted({line.split(",")[0].strip() for line in listed if line.strip()})
            findings.append(Finding(f"A font for {what} in PDFs", bool(families) or language == "hi",
                                    ", ".join(families[:4]) + (" and more" if len(families) > 4 else "")
                                    if families else f"there is no font for {what} on this computer",
                                    "" if families else f"sudo apt install {package}",
                                    note=not families and language == "hi"))
    from .install import pdfium_folder, pdfium_installed
    ready = pdfium_installed()
    findings.append(Finding("Reading and printing PDFs", ready,
                            f"PDFium for Linux, in {pdfium_folder()}" if ready else
                            "PDFium for Linux (4 MB) isn't installed", "" if ready else "alankar install documents"))
    names, default = linux_printers()
    findings.append(Finding("Printers", True,
                            f"{len(names)} (CUPS); the default is {default or 'not chosen'}" if names else
                            "none that CUPS knows of (or CUPS isn't running): PDFs can still be printed to a file",
                            note=not names))
    return findings


def check_maps_linux() -> list[Finding]:
    """On Linux: maps drawn as pictures (cairo) and shown in windows (GTK 4), and the map data."""
    findings = [linux_libraries_finding("Maps saved as pictures (cairo)", ["cairo"], ["cairo"], "maps as pictures"),
                linux_libraries_finding("Maps shown in a window (GTK 4)", ["gtk4"], ["gtk4"], "maps in windows")]
    from .install import maps_folder, maps_installed
    findings.append(Finding("Map data (towns, major roads, outlines)", maps_installed(),
                            f"Natural Earth, public domain, in {maps_folder()}" if maps_installed() else
                            "not installed: needed only to find places by name and routes by road",
                            "" if maps_installed() else "alankar install maps (about 11 MB; it asks first)"))
    return findings


def check_internet_linux() -> list[Finding]:
    """On Linux: Mbed TLS, built into programs that reach the internet (alankar install internet), and the
    certificates this computer trusts, which they check every server against."""
    from ..bridges.internet import TRUST_STORES
    from .install import internet_pinned, mbedtls_folder, mbedtls_installed
    version = internet_pinned()["mbedtls"]["version"]
    installed = mbedtls_installed()
    store = next((Path(p) for p in TRUST_STORES if Path(p).is_file()), None)
    return [Finding(f"Mbed TLS {version}, built into programs", installed,
                    f"for getting pages, asking the AI, live connections and the cloud; "
                    f"{'in' if installed else 'not yet in'} {mbedtls_folder()}", "alankar install internet"),
            Finding("The certificates this computer trusts", store is not None,
                    f"every HTTPS server is checked against them: {store}" if store else
                    "none were found, so no HTTPS server can be checked (and none is trusted)",
                    "sudo apt install ca-certificates")]


def check_scheduling_linux() -> list[Finding]:
    """On Linux: systemd's user manager (schedules kept after a restart, as timers), and the libraries a program
    that shows notifications (libdbus-1) or reads calendars (libicu, for their time zones) is built with."""
    import shutil
    findings = []
    try:
        said = subprocess.run(["systemctl", "--user", "is-system-running"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=30).stdout.strip() if shutil.which("systemctl") else ""
    except (OSError, subprocess.TimeoutExpired):
        said = ""
    ready = said in ("running", "degraded", "starting", "initializing")
    findings.append(Finding("systemd for this user", True,  # (without it, only ', even after a restart' is missing)
                            f"schedules kept after a restart are its timers ({said}; 'alankar schedules' lists them)"
                            if ready else f"not running here ({said or 'no systemctl'}), so ', even after a "
                            "restart' can't be kept (schedules a program runs itself still work). On WSL: "
                            "[boot] systemd=true in /etc/wsl.conf, then wsl --shutdown", note=not ready))
    try:
        from .schedules import kept
        gone = [k for k in kept() if not k.program_there]
        if gone:
            findings.append(Finding("Schedules whose program is gone", False, ", ".join(k.name for k in gone),
                                    "alankar schedules remove " + gone[0].program, note=True))
    except Exception:  # noqa: BLE001 (only a note: the timers themselves are checked above)
        pass
    for modules, keys, what in ((["dbus-1"], ["dbus"], "notifications (D-Bus, libdbus-1)"),
                                (["icu-i18n", "icu-uc"], ["icuuc", "icui18n"], "calendars' time zones (ICU)")):
        findings.append(linux_libraries_finding(f"Programs with {what}", modules, keys, what))
    if shutil.which("busctl"):
        try:
            names = subprocess.run(["busctl", "--user", "list", "--acquired"], capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            names = ""
        shows = "org.freedesktop.Notifications" in names
        findings.append(Finding("The desktop's notification service", True,
                                "running (notifications are shown)" if shows else "not running in this session, so "
                                "'show a notification' stops with a plain message (a desktop such as GNOME or KDE "
                                "has one)", note=not shows))
    return findings


def check_records_linux() -> list[Finding]:
    """On Linux: SQLite's source, built into programs that keep records in SQLite (alankar install records)."""
    from .install import records_pinned, sqlite_folder, sqlite_installed
    version = records_pinned()["sqlite"]["version"]
    installed = sqlite_installed()
    return [Finding(f"SQLite {version}, built into programs", installed,
                    f"for records kept in SQLite (ALANKAR_DATABASE=sqlite:PATH); {'in' if installed else 'not yet in'} "
                    f"{sqlite_folder()}", "alankar install records"), check_libpq_linux()]


def check_system_linux() -> list[Finding]:
    """On Linux: what the system pillar reads (/proc and /sys), and what it can read and change here: NVIDIA's
    management library (graphics cards), the sensors Linux is given (temperatures and fans), power-profiles-daemon
    (power modes) and whether a priority lowered could be raised again (so changed at all). All but /proc are notes:
    a program says plainly what it can't read or change."""
    import ctypes
    import resource
    import shutil
    readable = all(os.access(path, os.R_OK) for path in ("/proc/stat", "/proc/meminfo", "/proc/self/mounts"))
    found = [Finding("/proc and /sys", readable, "the processor, memory, drives, battery, network and running programs"
                     if readable else "/proc can't be read here, so a program can't read the computer",
                     "mount -t proc proc /proc (in a container: give it /proc)")]
    try:
        ctypes.CDLL("libnvidia-ml.so.1")
        found.append(Finding("NVIDIA's management library (libnvidia-ml.so.1)", True, "for the graphics card"))
    except OSError:
        found.append(Finding("NVIDIA's management library (libnvidia-ml.so.1)", True, "not here (it comes with "
                             "NVIDIA's driver), so a program says there is no NVIDIA graphics card to read", note=True))
    sensors = any(Path("/sys/class/hwmon").glob("hwmon*/temp*_input")) or any(
        Path("/sys/class/thermal").glob("thermal_zone*/temp"))
    found.append(Finding("Temperature sensors", True, "Linux is given some (hwmon, thermal zones)" if sensors else
                         "Linux is given none here (in WSL, Windows keeps them), so each says why it can't be read",
                         note=not sensors))
    found.append(Finding("Power modes (power-profiles-daemon)", True, "for the computer's power mode"
                         if shutil.which("powerprofilesctl") else "not here, so a program says the computer has no "
                         "power modes for Linux to read (Linux has no power plans: they are Windows')",
                         note=not shutil.which("powerprofilesctl")))
    soft = resource.getrlimit(resource.RLIMIT_NICE)[0]
    raises = os.geteuid() == 0 or soft == resource.RLIM_INFINITY or soft >= 20
    found.append(Finding("Changing priorities", True, "a program may lower and raise them" if raises else
                         "Linux lets this user lower a priority but not raise it again, so a program that would "
                         "lower one says it can't put it back, and changes nothing", note=not raises))
    return found


def check_libpq_linux() -> Finding:
    """On Linux: PostgreSQL's libpq.so.5, which alankar-postgres (beside a program that keeps records) loads when the
    program is asked for PostgreSQL. Without it, records are still kept in a file or SQLite: a note, not missing."""
    import ctypes
    try:
        ctypes.CDLL("libpq.so.5")
        return Finding("PostgreSQL's libpq.so.5", True, "for records kept in PostgreSQL (ALANKAR_DATABASE=postgresql://...)")
    except OSError:
        return Finding("PostgreSQL's libpq.so.5", True, "not here, so a program asked for PostgreSQL says how to get it "
                       "(sudo apt install libpq5); records are still kept in a file or SQLite", note=True)


def check_libpython() -> Finding:
    """On Linux: the shared library of the Python a program that uses Python functions loads (python_setup)."""
    from ..bridges.python import python_setup
    from ..errors import BuildError
    try:
        setup = python_setup()
    except BuildError as problem:
        return Finding("Python's library (libpython3)", False, f"for programs that use Python functions: {problem}",
                       f"sudo apt install libpython{sys.version_info[0]}.{sys.version_info[1]}")
    return Finding(f"Python's library ({Path(setup.library).name})", True,
                   f"for programs that use Python functions; in {Path(setup.library).parent}")


def check_models_linux() -> list[Finding]:
    """On Linux: pictures (stb_image, from raylib's source), and ONNX Runtime for Linux with the models it runs: the
    OpenCV Zoo's (faces, things and text) and BirdNET+ V3.0 (naming what is heard)."""
    from .install import (ONNXRUNTIME_LINUX_SONAME, onnxruntime_linux_folder, onnxruntime_linux_installed,
                          raylib_folder, raylib_installed, signals_installed, signals_pinned, sound_model_folder,
                          vision_folder, vision_installed, vision_is_small)
    stb = raylib_installed()
    findings = [Finding("Reading and saving pictures", stb,
                        "PNG, JPEG, BMP and more, with stb_image (from raylib's source, in "
                        f"{raylib_folder()})" if stb else "pictures are read and written with the stb_image files "
                        "that come with raylib's source", "alankar install games")]
    ort = onnxruntime_linux_installed()
    version = signals_pinned()["onnxruntime"]["version"]
    findings.append(Finding(f"ONNX Runtime {version} for Linux", ort,
                            f"{ONNXRUNTIME_LINUX_SONAME}, which runs the trained models; "
                            f"{'in' if ort else 'not yet in'} {onnxruntime_linux_folder()}",
                            "alankar install vision (or alankar install signals)"))
    ready = vision_installed()
    findings.append(Finding("Finding faces, things and text", ready,
                            f"the OpenCV Zoo's models{' (the smaller int8 ones)' if ready and vision_is_small() else ''}"
                            f", in {vision_folder()}; faces are found and counted, never recognised"
                            if ready else "the trained models (67.7 MiB, or 34 MiB with --small) aren't installed",
                            "" if ready else "alankar install vision"))
    ready = signals_installed()
    findings.append(Finding("Naming what is heard (BirdNET+ V3.0)", ready,
                            f"{'in' if ready else 'not yet in'} {sound_model_folder()}",
                            "" if ready else "alankar install signals"))
    return findings


def check_signals() -> list[Finding]:
    """The signals pillar: a microphone Windows can record from (counted, never turned on)."""
    import ctypes
    try:
        microphones = ctypes.WinDLL("winmm").waveInGetNumDevs()
    except (OSError, AttributeError):
        microphones = 0
    from .install import onnxruntime_folder, signals_installed, signals_pinned, sound_model_folder
    pinned = signals_pinned()
    ready = signals_installed()
    found = [Finding(f"ONNX Runtime {pinned['onnxruntime']['version']} and BirdNET+ V3.0", ready,
                     f"for naming what is heard; {'in' if ready else 'not yet in'} {onnxruntime_folder()} and "
                     f"{sound_model_folder()}", "alankar install signals")]
    return found + [Finding("A microphone", True,
                    f"Windows has {microphones} device{'s' if microphones != 1 else ''} to record from" if microphones
                    else "Windows has nothing to record from, so 'a recording ... from the microphone' fails; "
                         "sounds from WAV files and made-up sounds still work",
                    note=not microphones)]


def check_vision() -> list[Finding]:
    """The images and vision pillar: pictures (stb_image, with raylib), and the models that find faces, things and
    text (ONNX Runtime and the OpenCV Zoo's models)."""
    findings = []
    from ..bridges.games import RaylibMissing
    try:
        from ..bridges.vision import bridge_object
        bridge_object()
        findings.append(Finding("Reading and saving pictures", True, "PNG, JPEG, BMP and more, with stb_image "
                                "(from raylib's source)"))
    except RaylibMissing:
        findings.append(Finding("Reading and saving pictures", False, "pictures are read and written with the "
                                "stb_image files that come with raylib", "alankar install games"))
    except Exception as problem:  # (the C compiler's own message)
        findings.append(Finding("Reading and saving pictures", False, str(problem).splitlines()[0][:200],
                                "check the C compiler above"))
    from .install import vision_folder, vision_installed, vision_is_small
    ready = vision_installed()
    findings.append(Finding("Finding faces, things and text", ready,
                            f"the OpenCV Zoo's models{' (the smaller int8 ones)' if ready and vision_is_small() else ''}"
                            f" and ONNX Runtime, in {vision_folder()}; faces are found and counted, never recognised"
                            if ready else "the trained models (67.7 MiB, or 34 MiB with --small) aren't installed",
                            "" if ready else "alankar install vision"))
    return findings


def font_embedding(path: Path) -> int | None:
    """A font file's embedding permission (the fsType of its OS/2 table; the first font of a .ttc), or None if it
    can't be read. 0x2: it may not be put in documents; 0x100: only whole, not the letters used; 0x200: only as
    pictures of its letters."""
    import struct
    try:
        with open(path, "rb") as f:
            data = f.read(1 << 16)
            start = 0
            if data[:4] == b"ttcf":
                start = struct.unpack(">I", data[12:16])[0]
            f.seek(start)
            head = f.read(12)
            tables = struct.unpack(">H", head[4:6])[0]
            entries = f.read(16 * tables)
            for k in range(tables):
                tag, _, offset, _ = struct.unpack(">4sIII", entries[16 * k: 16 * k + 16])
                if tag == b"OS/2":
                    f.seek(offset + 8)
                    return struct.unpack(">H", f.read(2))[0]
    except (OSError, struct.error):
        return None
    return None


def windows_printers() -> tuple[list[str], str]:
    """The printers Windows knows of, and the default one ("" if there is none)."""
    import winreg
    names: list[str] = []
    default = ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Devices") as key:
            for i in range(winreg.QueryInfoKey(key)[1]):
                names.append(winreg.EnumValue(key, i)[0])
    except OSError:
        pass
    # The default as programs get it (GetDefaultPrinterW): the registry's copy isn't there for every account.
    import ctypes
    from ctypes import wintypes
    size = wintypes.DWORD(0)
    get_default = ctypes.WinDLL("winspool.drv").GetDefaultPrinterW
    get_default.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    get_default(None, ctypes.byref(size))
    if size.value:
        buffer = ctypes.create_unicode_buffer(size.value)
        if get_default(buffer, ctypes.byref(size)):
            default = buffer.value
    return names, default


VIRTUAL_PRINTERS = ("Microsoft Print to PDF", "Microsoft XPS Document Writer", "OneNote", "Fax", "Send To OneNote")


def check_scheduling() -> list[Finding]:
    """The time and scheduling pillar: its C (with ICU, which comes with Windows, for calendars' time zones), the
    program Task Scheduler starts, and Task Scheduler itself (a user's own folder Alankar: no administrator)."""
    findings = []
    try:
        from ..bridges.scheduling import calendar_object, clock_object, common_object, launcher, tasks_object
        common_object(), clock_object(), tasks_object(), calendar_object(), launcher()
        findings.append(Finding("Schedules, notifications and calendars", True,
                                "Alankar's own C, with Windows' Task Scheduler, notifications and ICU (time zones)"))
    except Exception as problem:  # (the C compiler's own message)
        findings.append(Finding("Schedules, notifications and calendars", False, str(problem).splitlines()[0][:200],
                                "check the C compiler above"))
    try:
        from .schedules import kept
        found = kept()
        gone = [k for k in found if not k.program_there]
        findings.append(Finding("Windows Task Scheduler", True,
                                f"{len(found)} schedule(s) kept by Alankar programs ('alankar schedules' lists them)"
                                if found else "reachable; no Alankar program keeps a schedule there"))
        if gone:
            findings.append(Finding("Schedules whose program is gone", False, ", ".join(k.name for k in gone),
                                    "alankar schedules remove " + gone[0].program, note=True))
    except Exception as problem:
        findings.append(Finding("Windows Task Scheduler", False, str(problem).splitlines()[0][:200] if str(problem)
                                else "it couldn't be asked", "check that the Task Scheduler service is running"))
    return findings


def check_automation() -> list[Finding]:
    """The automation pillar: its C, with Windows' own UI Automation (nothing to install)."""
    try:
        from ..bridges.automation import common_object, files_object, ui_object
        common_object(), files_object(), ui_object()
        return [Finding("Planned file changes and UI Automation", True,
                        "Alankar's own C, with Windows' UI Automation and Recycle Bin")]
    except Exception as problem:  # (the C compiler's own message)
        return [Finding("Planned file changes and UI Automation", False, str(problem).splitlines()[0][:200],
                        "check the C compiler above")]


def check_automation_linux() -> list[Finding]:
    """On Linux: planned file changes (Alankar's own C, nothing needed), and other programs through AT-SPI (its
    development files, for building; the bus itself, at run time) with X11's XTest for keys."""
    findings = [Finding("Planned file changes", True, "Alankar's own C, with the desktop's Trash: nothing needed"),
                linux_libraries_finding("AT-SPI, for working other programs", ["atspi-2", "gobject-2.0"],
                                        ["atspi", "gobject"], "working other programs (libatspi, Linux desktops' "
                                        "accessibility bus)")]
    bus = bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
    x11 = bool(os.environ.get("DISPLAY")) and any(
        Path(folder, "libXtst.so.6").exists() for folder in ("/usr/lib/x86_64-linux-gnu", "/lib/x86_64-linux-gnu",
                                                             "/usr/lib64", "/usr/lib"))
    findings.append(Finding("Using other programs here", True, "a desktop session (its D-Bus) is here" +
                            ("; keys and clicks in X11 windows through XTest" if x11 else
                             "; keys can't be pressed in other programs' windows here (Wayland only, or no "
                             "libXtst): typing, filling in and clicking buttons still work") if bus else
                            "no desktop session here (DBUS_SESSION_BUS_ADDRESS isn't set): programs that use other "
                            "programs need to run on the desktop", note=not (bus and x11)))
    return findings


def check_music() -> list[Finding]:
    """The sound and music pillar: its C (nothing else; sounds are recorded, saved and played by other pillars)."""
    try:
        from ..bridges.music import bridge_object
        bridge_object()
        return [Finding("Notes, tunes, pitch and tempo", True, "Alankar's own C (nothing to install)")]
    except Exception as problem:  # (the C compiler's own message)
        return [Finding("Notes, tunes, pitch and tempo", False, str(problem).splitlines()[0][:200],
                        "check the C compiler above")]


def check_maps() -> list[Finding]:
    """The maps and location pillar: its C, and the map data ('alankar install maps') that finding places by name and
    routes need."""
    found = []
    try:
        from ..bridges.maps import bridge_object
        bridge_object()
        found.append(Finding("Places, distances, GPX, GeoJSON and maps", True, "Alankar's own C (nothing to install)"))
    except Exception as problem:  # (the C compiler's own message)
        found.append(Finding("Places, distances, GPX, GeoJSON and maps", False, str(problem).splitlines()[0][:200],
                             "check the C compiler above"))
    from .install import maps_folder, maps_installed
    if maps_installed():
        found.append(Finding("Map data (towns, major roads, outlines)", True,
                             f"Natural Earth, public domain, in {maps_folder()}"))
    else:
        found.append(Finding("Map data (towns, major roads, outlines)", False,
                             "not installed: needed only to find places by name and routes by road",
                             "alankar install maps (about 11 MB; it asks first)"))
    return found


def check_cloud() -> list[Finding]:
    """The cloud pillar: its C, the AWS CLI it gets short-lived credentials through, and the alankar profile. Nothing
    here signs in or reaches AWS."""
    found = []
    try:
        from ..bridges.cloud import bridge_object
        bridge_object()
        found.append(Finding("Files and functions in the cloud", True, "Alankar's own C, with Windows' WinHTTP"))
    except Exception as problem:  # (the C compiler's own message)
        found.append(Finding("Files and functions in the cloud", False, str(problem).splitlines()[0][:200],
                             "check the C compiler above"))
    aws = shutil.which("aws") or next((str(p) for p in [Path(os.environ.get("ProgramFiles", ""), "Amazon", "AWSCLIV2",
                                                                 "aws.exe")] if p.exists()), None)
    if aws is None:
        # (someone else's tool, needed only by programs that use the cloud: worth knowing, not a problem)
        found.append(Finding("The AWS CLI", True, "not here; only programs that use the cloud need it (see "
                             "docs/cloud.md)", note=True))
        return found
    found.append(Finding("The AWS CLI", True, f"at {aws}"))
    profile = os.environ.get("ALANKAR_CLOUD_PROFILE") or "alankar"
    try:
        region = subprocess.run([aws, "configure", "get", "region", "--profile", profile], capture_output=True,
                                text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        region = ""
    if region:
        found.append(Finding(f"The AWS profile \"{profile}\"", True, f"in {region} (Alankar signs in through it "
                             "with 'aws login'; it never stores a key)"))
    else:
        found.append(Finding(f"The AWS profile \"{profile}\"", False, "not set up: needed only by programs that use "
                             "the cloud", "follow docs/cloud.md (it gives Alankar only what the cloud pillar needs)"))
    return found


def check_documents() -> list[Finding]:
    """The documents and print pillar: making PDFs (Alankar's own C, with Windows' fonts), the fonts it may put in
    them, and reading and printing them (PDFium)."""
    findings = []
    try:
        from ..bridges.documents import fonts_object, make_object
        fonts_object(), make_object()
        findings.append(Finding("Making PDFs", True, "text, tables, charts and pictures, with Windows' own fonts"))
    except Exception as problem:  # (the C compiler's own message)
        findings.append(Finding("Making PDFs", False, str(problem).splitlines()[0][:200], "check the C compiler above"))
    fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for what, files in (("English text", ("arial.ttf", "segoeui.ttf", "calibri.ttf")),
                        ("Hindi text", ("Nirmala.ttc", "Nirmala.ttf", "mangal.ttf", "aparaj.ttf"))):
        found = [(name, font_embedding(fonts / name)) for name in files if (fonts / name).exists()]
        usable = [name for name, kind in found if kind is not None and not kind & 0x302]
        findings.append(Finding(f"A font for {what} in PDFs", bool(usable) or what == "Hindi text",
                                f"{usable[0]} (its maker allows it to be put in documents; only the letters used are)"
                                if usable else f"Windows has no font for {what} that may be put in a PDF",
                                "" if usable else "add the font in Settings: Personalisation, Fonts",
                                note=not usable and what == "Hindi text"))
    from .install import pdfium_folder, pdfium_installed
    ready = pdfium_installed()
    findings.append(Finding("Reading and printing PDFs", ready,
                            f"PDFium, in {pdfium_folder()}" if ready else "PDFium (4 MB) isn't installed",
                            "" if ready else "alankar install documents"))
    try:
        names, default = windows_printers()
    except Exception:  # (not Windows)
        names, default = [], ""
    real = [name for name in names if not any(name.startswith(v) for v in VIRTUAL_PRINTERS)]
    findings.append(Finding("Printers", True,
                            (f"{', '.join(names)}; the default is {default or 'not set'}" if names else "none") +
                            ("" if real else ". No printer for paper is connected: 'print the PDF ... to the file "
                             "...' still works, with Microsoft Print to PDF"), note=not real))
    return findings


def windows_voices() -> list[tuple[str, set[int]]]:
    """Each Windows voice: its name, and the languages it speaks (Windows' language numbers' low 10 bits: English is
    0x09, Hindi 0x39). The newer voices that Settings adds first, then the older desktop ones."""
    import winreg
    found: dict[str, set[int]] = {}
    for where in (r"SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens", r"SOFTWARE\Microsoft\Speech\Voices\Tokens"):
        try:
            tokens = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, where)
        except OSError:
            continue
        with tokens:
            for i in range(winreg.QueryInfoKey(tokens)[0]):
                try:
                    with winreg.OpenKey(tokens, winreg.EnumKey(tokens, i)) as token:
                        name = winreg.QueryValueEx(token, "")[0]
                        with winreg.OpenKey(token, "Attributes") as attributes:
                            languages = winreg.QueryValueEx(attributes, "Language")[0]
                except OSError:
                    continue
                numbers = {int(part, 16) & 0x3FF for part in str(languages).split(";") if part.strip()}
                found.setdefault(name, numbers)
    return list(found.items())


def check_speech() -> list[Finding]:
    """The speech and language pillar: Windows' voices (a Hindi one too?), and hearing and translating
    (whisper.cpp, built for the graphics card with the Vulkan SDK where it is installed, Whisper and Opus-MT)."""
    from .install import speech_folder, speech_has_vulkan, speech_installed, speech_is_small, vulkan_sdk
    try:
        voices = windows_voices()
    except Exception:  # (not Windows, or the registry can't be read)
        voices = []
    english = [name for name, languages in voices if 0x09 in languages]
    hindi = [name for name, languages in voices if 0x39 in languages]
    findings = [Finding("Reading English aloud", bool(english),
                        f"{len(english)} Windows voice{'s' if len(english) != 1 else ''}: {', '.join(english[:3])}"
                        if english else "Windows has no English voice", "" if english else
                        "add one in Settings: Time & language, Speech, Add voices"),
                Finding("Reading Hindi aloud", True,
                        f"{', '.join(hindi)}" if hindi else
                        "Windows has no Hindi voice yet. To add one: Settings, 'Time & language', 'Speech', "
                        "'Add voices', tick 'Hindi (India)', 'Add'", note=not hindi)]
    from .install import whisper_prebuilt
    sdk = None if whisper_prebuilt() else vulkan_sdk()   # (a release's whisper.cpp came built for Vulkan)
    if not whisper_prebuilt():
        findings.append(Finding("The Vulkan SDK (to build speech for the graphics card)", True,
                                f"{sdk.name}, in {sdk}" if sdk else
                                "not installed: speech is heard on the processor, more slowly. The LunarG Vulkan "
                                "SDK (vulkan.lunarg.com; it needs an administrator), then 'alankar install speech' "
                                "again", note=sdk is None))
    ready = speech_installed()
    where = "the graphics card (Vulkan) or the processor" if ready and speech_has_vulkan() else "the processor"
    findings.append(Finding("Hearing and translating speech", ready,
                            f"whisper.cpp with Whisper {'small (its Hindi is weaker)' if speech_is_small() else 'large-v3-turbo'}"
                            f" and Opus-MT, in {speech_folder()}; speech is heard on {where}"
                            if ready else "whisper.cpp, Whisper and Opus-MT aren't installed",
                            "" if ready else "alankar install speech"))
    if ready and sdk and not speech_has_vulkan():
        findings.append(Finding("Speech on the graphics card", True, "the Vulkan SDK is installed, but speech was "
                                "built before it was; 'alankar install speech' builds it again for the card",
                                note=True))
    return findings


def check_robotics() -> list[Finding]:
    """The robotics pillar: its robots and worlds can be read, and what showing the simulation and a real robot
    need (raylib from the games pillar; the ESP32's tools, checked with the boards)."""
    from ..robots import HERE, RobotFileError, find_robot, find_world
    findings = []
    try:
        robots = [find_robot(p.stem).name for p in sorted(HERE.glob("*.toml"))]
        worlds = [find_world(p.stem.replace("_", " ")).name for p in sorted((HERE / "worlds").glob("*.toml"))]
        findings.append(Finding(f"{len(robots)} robots and {len(worlds)} worlds", True,
                                f"{', '.join(robots)}; simulated in {', '.join(worlds)}"))
    except RobotFileError as problem:
        findings.append(Finding("The robots' and worlds' files", False, str(problem),
                                reinstall_fix() if in_a_release() else "reinstall Alankar (pip install -e .)"))
    from ..bridges.games import RaylibMissing, raylib_source
    try:
        raylib_source()
        findings.append(Finding("Showing the simulation in 3D", True, "raylib, from the games pillar"))
    except RaylibMissing:
        findings.append(Finding("Showing the simulation in 3D", False, "'show the simulation' needs raylib; robot "
                                "programs without it still run", "alankar install games"))
    return findings


def check_healthcare() -> list[Finding]:
    """The healthcare pillar (educational, not a medical device): its bridge builds, and what showing a heart
    signal needs (raylib, from the games pillar)."""
    findings = []
    try:
        from ..bridges.healthcare import bridge_object
        bridge_object()
        findings.append(Finding("Reading heart signals", True, "WFDB and EDF files, beats and the heart rate; "
                                "an educational tool, not a medical device"))
    except Exception as problem:  # (the C compiler's own message)
        findings.append(Finding("Reading heart signals", False, str(problem).splitlines()[0][:200],
                                "check the C compiler above"))
    from ..bridges.games import RaylibMissing, raylib_source
    try:
        raylib_source()
        findings.append(Finding("Showing a heart signal", True, "raylib, from the games pillar"))
    except RaylibMissing:
        findings.append(Finding("Showing a heart signal", False, "'show ecg in a window' and saving its picture "
                                "need raylib; reading and measuring work without it", "alankar install games"))
    try:
        from ..bridges.healthcare import scan_objects
        scan_objects()
        findings.append(Finding("Reading scans", True, "uncompressed DICOM series, contrast, values and distances"))
    except Exception as problem:
        findings.append(Finding("Reading scans", False, str(problem).splitlines()[0][:200],
                                "check the C compiler above"))
    from .install import sample_installed
    findings.append(Finding("The sample scan", True,
                            "downloaded (TAM-ARa phantom CT, CC BY 4.0)" if sample_installed() else
                            "not downloaded yet: 'the sample scan' asks first (40.5 MiB), or run "
                            "alankar install --sample"))
    from .install import sodium_installed
    findings.append(Finding("Encrypted patient records", sodium_installed(),
                            "libsodium, from the security pillar" if sodium_installed() else
                            "a program that keeps patients' records encrypts them, and needs libsodium",
                            "" if sodium_installed() else "alankar install security"))
    return findings


# --- the editor -------------------------------------------------------------------------------------

def vscode() -> str | None:
    found = shutil.which("code")
    if found:
        return found
    default = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "bin" / "code.cmd"
    return str(default) if default.exists() else None


def extensions_folder() -> Path:
    return Path(os.environ.get("VSCODE_EXTENSIONS") or Path.home() / ".vscode" / "extensions")


def installed_extension(folder: Path | None = None) -> str | None:
    """The version of the Alankar extension VS Code has, or None. (An uninstalled or replaced one can stay on the
    disk until VS Code tidies up: VS Code lists those in .obsolete.)"""
    folder = folder or extensions_folder()
    try:
        obsolete = set(json.loads((folder / ".obsolete").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        obsolete = set()
    versions = [d.name.removeprefix(EXTENSION_ID + "-") for d in folder.glob(EXTENSION_ID + "-*")
                if d.is_dir() and d.name not in obsolete]
    return max(versions, key=_version, default=None)


def source_extension_version() -> str | None:
    try:
        return json.loads((EXTENSION_SOURCE / "package.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return None


def extension_fix(version: str | None) -> str:
    if version is None:
        return ("The extension is built from editor/vscode in Alankar's source: get a copy of the source, then run "
                "'alankar doctor' from its .venv")
    build = (f'cd "{EXTENSION_SOURCE}"; npm ci; npm run package; '
             f"code --install-extension alankar-{version}.vsix --force")
    if shutil.which("npm"):
        return build
    if ON_LINUX:
        return f"install Node.js 22 LTS (https://nodejs.org); then, in a new terminal: {build}"
    return f"winget install OpenJS.NodeJS.LTS; then, in a new terminal: {build}"


def check_editor(folder: Path | None = None) -> list[Finding]:
    code = vscode()
    findings = [Finding("VS Code", code is not None, code or "for writing Alankar with the extension",
                        "install VS Code from https://code.visualstudio.com (in WSL: VS Code on Windows, with its WSL "
                        "extension)" if ON_LINUX else "winget install Microsoft.VisualStudioCode")]
    have, newest = installed_extension(folder), source_extension_version()
    if have is None:
        findings.append(Finding("The Alankar extension for VS Code", False, "colours, mistakes as you type, running "
                                "and debugging; it isn't installed", extension_fix(newest)))
    elif newest and _version(have) < _version(newest):
        findings.append(Finding(f"The Alankar extension {have}", False, f"the source here is version {newest}",
                                extension_fix(newest)))
    else:
        findings.append(Finding(f"The Alankar extension {have}", True, "installed in VS Code"))
    return findings


# --- the command ------------------------------------------------------------------------------------

# --- programs for Linux ---------------------------------------------------------------------------

def check_linux_programs() -> list[Finding]:
    """On Linux: build a small program for Linux and run it (Zig, windows_api.c and musl, the whole way)."""
    from ..compiler import build
    from ..errors import AlankarError
    import tempfile
    with tempfile.TemporaryDirectory(prefix="alankar-doctor-") as work:
        try:
            exe = build('show "Hello from Alankar"\nshow 1.5 times 3\n', Path(work) / "hello", target="linux").exe
            done = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
        except (AlankarError, BuildError, OSError, subprocess.SubprocessError) as problem:
            return [Finding("Building and running a program for Linux", False, str(problem).strip(),
                            f"{python_command()} -m pip install --force-reinstall ziglang==0.17.1")]
    worked = done.returncode == 0 and done.stdout == "Hello from Alankar\n4.5\n"
    return [Finding("Building and running a program for Linux", worked,
                    "a static x86-64 program, linked by Zig with musl; it ran and showed what it should" if worked else
                    f"it ran, but showed {done.stdout!r} (code {done.returncode}): {done.stderr.strip()}",
                    "please report this: tests/test_linux.py says more")]


def check_wsl() -> list[Finding]:
    """On Windows: WSL's Ubuntu, where tests/test_linux.py runs the programs it builds for Linux."""
    try:
        done = subprocess.run(["wsl.exe", "-d", "Ubuntu", "--", "true"], capture_output=True, timeout=120)
        there = done.returncode == 0
    except (OSError, subprocess.SubprocessError):
        there = False
    return [Finding("WSL with Ubuntu", True, "the tests run the programs they build for Linux there" if there else
                    "not installed: the tests build programs for Linux but can't run them (wsl --install -d Ubuntu, "
                    "which asks for administrator rights, adds it)", note=not there)]


def linux_voices() -> list[tuple[str, str]]:
    """On Linux: eSpeak NG's voices (the ones 'the voices on this computer' gives, and 'the speech of' speaks with),
    each one's name and language ("en-us", "hi"); none if eSpeak NG isn't installed. (Those that need MBROLA are
    left out, as the bridge leaves them out: speech_voice_linux.c.)"""
    try:
        done = subprocess.run(["espeak-ng", "--voices"], capture_output=True, text=True, timeout=30,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for line in done.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 5 and not parts[4].startswith("mb/"):
            found.append((parts[3].replace("_", " "), parts[1]))
    return found


def _speaks(language: str, code: str) -> bool:
    return language == code or language.startswith(code + "-")


def check_speech_linux() -> list[Finding]:
    """On Linux: the voices (eSpeak NG, and speech-dispatcher's), the sound server that plays sounds and records
    from the microphone, what building such programs needs, and hearing and translating (whisper.cpp built for
    Linux, Whisper, Opus-MT and ONNX Runtime for Linux)."""
    from .install import onnxruntime_linux_installed, speech_folder, speech_installed, speech_is_small
    voices = linux_voices()
    english = [name for name, language in voices if _speaks(language, "en")]
    hindi = [name for name, language in voices if _speaks(language, "hi")]
    findings = [Finding("Reading English aloud", bool(english),
                        f"{len(english)} eSpeak NG voice{'s' if len(english) != 1 else ''}: {', '.join(english[:3])}"
                        if english else "eSpeak NG isn't installed, so there is no voice",
                        "" if english else "sudo apt install espeak-ng"),
                Finding("Reading Hindi aloud", True, f"eSpeak NG: {', '.join(hindi)}" if hindi else
                        "there is no Hindi voice yet: eSpeak NG speaks Hindi (sudo apt install espeak-ng)",
                        note=not hindi)]
    modules: list[str] = []
    try:
        done = subprocess.run(["spd-say", "-O"], capture_output=True, text=True, timeout=30,
                              stdin=subprocess.DEVNULL)
        modules = [line.strip() for line in done.stdout.splitlines()[1:] if line.strip()]
    except (OSError, subprocess.SubprocessError):
        pass
    findings.append(Finding("The desktop's speech service (speech-dispatcher)", True,
                            f"it speaks with {', '.join(modules)}" if modules else
                            "it has no voices of its own, so 'read ... aloud' reads with eSpeak NG directly. So that "
                            "it speaks too (screen readers use it): sudo apt install speech-dispatcher-espeak-ng",
                            note=not modules))
    findings.append(sound_server_finding())
    findings.append(linux_libraries_finding("Programs that speak, play or record",
                                            ["speech-dispatcher", "libpulse-simple", "libpulse"],
                                            ["speechd", "pulse_simple", "pulse"],
                                            "speaking, playing and recording (libspeechd, libpulse)"))
    ready = speech_installed() and onnxruntime_linux_installed()
    findings.append(Finding("Hearing and translating speech", ready,
                            f"whisper.cpp (built for Linux, for the processor) with Whisper "
                            f"{'small (its Hindi is weaker)' if speech_is_small() else 'large-v3-turbo'} and Opus-MT, "
                            f"in {speech_folder()}" if ready else
                            "whisper.cpp, Whisper and Opus-MT aren't installed for Linux",
                            "" if ready else "alankar install speech"))
    return findings


def pulse_socket() -> Path | None:
    """The sound server's socket, where programs reach it (PulseAudio's, or PipeWire's that speaks the same):
    PULSE_SERVER's unix: path, or $XDG_RUNTIME_DIR/pulse/native."""
    server = os.environ.get("PULSE_SERVER", "")
    if server.startswith("unix:"):
        path = Path(server[5:])
    else:
        runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        path = Path(runtime) / "pulse" / "native"
    return path if path.exists() else None


def sound_server_finding() -> Finding:
    """Playing and recording go through the desktop's sound server. With pactl here it says which; without it,
    its socket is enough to know one is running. A desktop starts one itself: nothing to install."""
    details = {}
    try:
        done = subprocess.run(["pactl", "info"], capture_output=True, text=True, timeout=30,
                              stdin=subprocess.DEVNULL)
        details = dict(line.split(": ", 1) for line in done.stdout.splitlines() if ": " in line)
    except (OSError, subprocess.SubprocessError):
        pass
    server, socket = details.get("Server Name", ""), pulse_socket()
    if server:
        return Finding("Playing sounds and the microphone", True,
                       f"the sound server is {server}: speakers {details.get('Default Sink', 'none')}, "
                       f"microphone {details.get('Default Source', 'none')}")
    if socket:
        return Finding("Playing sounds and the microphone", True, f"a sound server is running (its socket: {socket})")
    return Finding("Playing sounds and the microphone", False,
                   "no sound server is running here, so programs can't play sounds or record; a desktop session "
                   "starts one itself (PipeWire or PulseAudio), so this is usual only on a server or over SSH")


def windows_only_notes() -> list[Finding]:
    """On Linux: what is Windows only for now, and what Linux would use (alankar/platforms.py)."""
    from ..platforms import WINDOWS_ONLY
    return [Finding(entry.what[0].upper() + entry.what[1:], True,
                    f"Windows only for now ({entry.windows}); on Linux it would use {entry.linux}", note=True)
            for entry in WINDOWS_ONLY]


SECTIONS = [
    ("Python", check_python),
    ("Alankar's files", check_own_files),
    ("Windows programs", check_microsoft),
    ("Linux programs", check_wsl),
    ("Building for other computers", lambda: [*check_zig(), *check_arduino(), *check_wokwi(), *check_qemu()]),
    ("The AI pillar", check_ai),
    ("The games pillar", check_games),
    ("The design and 3D pillar", check_design),
    ("The security pillar", check_security),
    ("The signals pillar", check_signals),
    ("The robotics pillar", check_robotics),
    ("The healthcare pillar", check_healthcare),
    ("The images and vision pillar", check_vision),
    ("The speech and language pillar", check_speech),
    ("The documents and print pillar", check_documents),
    ("The time and scheduling pillar", check_scheduling),
    ("The automation pillar", check_automation),
    ("The sound and music pillar", check_music),
    ("The maps and location pillar", check_maps),
    ("The cloud pillar", check_cloud),
    ("The editor", check_editor),
]


LINUX_SECTIONS = [
    ("Python", check_python),
    ("Alankar's files", check_own_files),
    ("Linux programs", check_linux_programs),
    ("Security and encryption", check_security_linux),
    ("Remembered records", check_records_linux),
    ("The internet", check_internet_linux),
    ("Readings of the computer and its settings", check_system_linux),
    ("Schedules, notifications and calendars", check_scheduling_linux),
    ("Planned file changes, and other programs (AT-SPI)", check_automation_linux),
    ("Documents and printing (PDFs)", check_documents_linux),
    ("Maps", check_maps_linux),
    ("Games, video, and drawing (raylib and FFmpeg)", check_games_linux),
    ("Pictures, and trained models (vision, naming what is heard)", check_models_linux),
    ("Networks (AI, with LibTorch)", check_ai_linux),
    ("Shapes and 3D (design, with OpenCASCADE)", check_design_linux),
    ("Speech and sound (voices, playing, the microphone)", check_speech_linux),
    ("Building for other computers", lambda: [*check_zig(), *check_arduino(), *check_wokwi(), *check_qemu()]),
    ("Windows only, for now (see docs/linux-status.md)", windows_only_notes),
    ("The editor", check_editor),
]


# --- a release: only what it needs, and only Alankar's own fixes ----------------------------------------------------

def in_a_release() -> bool:
    """Is this Alankar a release (its own Python, its bridges prebuilt), not its source?"""
    from ..bridges.linux import in_a_release as release
    return release()


def reinstall_fix() -> str:
    """The fix for a part of a release itself (its Python, its packages, its files, its Zig): the release again."""
    if ON_LINUX:
        from ..own_folder import OWN_FOLDER
        return f"unpack Alankar's release again into {OWN_FOLDER} (your programs and ~/.alankar are kept)"
    return "run Alankar's installer again (your programs and what 'alankar install' added are kept)"


def _reinstalled(findings: list[Finding]) -> list[Finding]:
    """A release's own parts: anything wrong with them is fixed by the release, never by pip, uv or winget."""
    return [f if f.ok else Finding(f.what, False, f.detail, reinstall_fix(), f.note) for f in findings]


def _present_only(findings: list[Finding]) -> list[Finding]:
    """Other people's tools (arduino-cli, wokwi-cli, QEMU, VS Code): a release says how it uses them when they are
    here, and never tells anyone to install them."""
    return [f for f in findings if f.ok]


def _other_tools() -> list[Finding]:
    return _present_only([*check_arduino(), *check_wokwi(), *check_qemu()])


# (The sections a release checks differently. "Linux programs" on Windows is WSL, which only Alankar's own tests use,
# and "Windows programs" is Microsoft's Build Tools, which a Windows release doesn't need: Zig makes its programs, and
# what Microsoft's compiler must build comes prebuilt. A release leaves both out.)
_NOT_AS_THEY_ARE = {"Python", "Alankar's files", "Windows programs", "Linux programs", "Building for other computers",
                    "The editor"}

RELEASE_SECTIONS = [
    ("Python (Alankar's own)", lambda: _reinstalled(check_python())),
    ("Alankar's files", lambda: _reinstalled(check_own_files())),
    *(section for section in SECTIONS if section[0] not in _NOT_AS_THEY_ARE),
    ("Building for other computers", lambda: [*_reinstalled(check_zig()), *_other_tools()]),
    ("The editor", lambda: _present_only(check_editor())),
]

RELEASE_LINUX_SECTIONS = [
    ("Python (Alankar's own)", lambda: _reinstalled(check_python())),
    ("Alankar's files", lambda: _reinstalled(check_own_files())),
    ("Linux programs", lambda: _reinstalled(check_linux_programs())),
    *(section for section in LINUX_SECTIONS if section[0] not in _NOT_AS_THEY_ARE),
    ("Building for other computers", lambda: [*_reinstalled(check_zig()), *_other_tools()]),
    ("The editor", lambda: _present_only(check_editor())),
]


def check_builds() -> list[Finding]:
    """Build and run a one-line program: the whole of Alankar's core working together on this computer."""
    import tempfile
    with tempfile.TemporaryDirectory() as scratch:
        program = Path(scratch) / "doctor_hello.alk"
        program.write_text('show "Alankar works"\n', encoding="utf-8")
        try:
            ran = subprocess.run([sys.executable, "-I", "-m", "alankar", "run", str(program), "--no-input"],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 stdin=subprocess.DEVNULL, timeout=900, cwd=scratch)
        except (OSError, subprocess.TimeoutExpired) as problem:
            return [Finding("Building and running a program", False, f"it didn't finish: {problem}")]
    if ran.returncode == 0 and "Alankar works" in ran.stdout:
        return [Finding("Building and running a program", True, "a one-line program was built and ran")]
    said = (ran.stdout + ran.stderr).strip().splitlines()
    return [Finding("Building and running a program", False, " / ".join(said[-4:]) or f"exit code {ran.returncode}")]


def check_packs() -> list[Finding]:
    """Each installed pack: its signature and files as installed, and its tests passing."""
    from .. import packs
    from .pack import run_tests
    findings = []
    for name, version, folder in packs.installed():
        problem = packs.problem_with(folder)
        if problem:
            findings.append(Finding(f"The {name} pack {version}", False, f"it can't be used: {problem}",
                                    f"alankar pack add (its .alkpack) again, or alankar pack remove {name}"))
            continue
        said: list[str] = []
        passed = run_tests(name, version, folder, say=said.append)
        findings.append(Finding(f"The {name} pack {version}", passed,
                                "signed and as installed; its tests pass" if passed else
                                "its tests fail: " + " / ".join(s.strip() for s in said[:4]),
                                "" if passed else f"alankar pack check {name}   (to see why)"))
    return findings


def core_sections() -> list:
    """'alankar doctor --core': only Alankar's own core, as 'alankar upgrade' checks a new version before using it."""
    if in_a_release():
        return [("Python (Alankar's own)", lambda: _reinstalled(check_python())),
                ("Alankar's files", lambda: _reinstalled(check_own_files())),
                ("Building programs", lambda: [*_reinstalled(check_zig()), *check_builds()])]
    return [("Python", check_python), ("Alankar's files", check_own_files),
            ("Building programs", lambda: [*check_zig(), *check_builds()])]


def sections_here() -> list:
    from ..packs import installed
    if in_a_release():
        sections = RELEASE_LINUX_SECTIONS if ON_LINUX else RELEASE_SECTIONS
    else:
        sections = LINUX_SECTIONS if ON_LINUX else SECTIONS
    return sections + [("Packs", check_packs)] if installed() else sections


INSTALL_LATER = "alankar install"


def on_demand(f: Finding) -> bool:
    """A pillar (or a part of one) that simply isn't installed yet: the first program that needs it offers to download
    it (saying its size and licence, and asking first), so it isn't a problem. Every such check gives 'alankar install
    ...' as its fix; anything else that fails (Alankar's own files, a wrong answer from the graphics card, a pack whose
    tests fail) is a real problem."""
    return not f.ok and not f.note and f.fix.startswith(INSTALL_LATER)


def report(findings: list[Finding], say=print) -> None:
    for f in findings:
        mark = "note" if f.note else "ok" if f.ok else "not yet" if on_demand(f) else "MISSING"
        say(f"  {mark:<8} {f.what}" + (f": {f.detail}" if f.detail else ""))
        if on_demand(f):
            say(f"           Not installed yet: downloads on first use (it asks first), or now: {f.fix}")
        elif not f.ok and f.fix:
            say(f"           Fix: {f.fix}")


def main(say=print, sections=None) -> int:
    """0 when everything Alankar needs is here (pillars not installed yet don't count: they download on first use);
    1 when something is really missing or broken."""
    say("Alankar doctor: checking what Alankar needs on this computer.")
    missing = later = 0
    for title, check in sections or sections_here():
        try:
            findings = check()
        except Exception as problem:  # (a check that breaks must not hide the others)
            findings = [Finding(title, False, f"I couldn't check this: {type(problem).__name__}: {problem}")]
        if not findings:   # (a section with nothing to say here, such as the editor in a release without VS Code)
            continue
        say("")
        say(title)
        report(findings, say)
        later += sum(on_demand(f) for f in findings)
        missing += sum(not f.ok and not on_demand(f) for f in findings)
    say("")
    if not missing:
        say("Everything Alankar needs is here.")
        if later:
            say(f"{later} {'part of a pillar is' if later == 1 else 'parts of pillars are'} not installed yet: each "
                f"downloads the first time a program needs it, and asks first.")
        return 0
    say(f"{missing} {'thing is' if missing == 1 else 'things are'} missing or not working. Each one says the "
        f"command that fixes it; run 'alankar doctor' again afterwards.")
    return 1
