"""Which parts of Alankar work on which systems: the core language everywhere; the pillars whose bridges are built
for Windows only on Windows, for now.

This table is the one place that says so. A program for Linux that uses one of these is refused while it is built,
by its line (see refuse_for_linux); 'alankar doctor' on Linux lists them; the tests about them are skipped on Linux
with the same words (tests/conftest.py); and docs/linux-status.md says the same (tests/test_linux.py keeps it in
step).

For each: what it is, what it uses on Windows, and what it would use on Linux.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from .errors import AlankarError


@dataclass(frozen=True)
class WindowsOnly:
    key: str
    what: str                 # what a program does with it, in plain words
    windows: str              # what it is made with on Windows
    linux: str                # what it would be made with on Linux
    nodes: tuple = ()         # the sentences and values that use it (alankar/reader/tree.py's class names)
    tests: tuple = ()         # the test files about it (skipped on Linux)


WINDOWS_ONLY = [
    WindowsOnly("windows", "windows, buttons, text boxes and menus", "Windows' own controls (user32, common controls)",
                "GTK 4", ("CreateWindow", "AddControl", "WhenEvent", "WindowAction"),
                ("test_windows.py", "test_booking.py")),
    WindowsOnly("internet", "the internet (getting web pages, asking the AI)", "WinINet",
                "libcurl, with the system's certificates", ("GetPage", "AskAI"), ("test_ask_ai.py",)),
    WindowsOnly("python", "Python functions inside a program", "the Python bridge and python3.dll",
                "the same bridge, built with Zig, embedding libpython3", (), ("test_python_bridge.py",)),
    WindowsOnly("c", "C functions from .obj and .lib files", "Microsoft's object files (COFF)",
                ".o and .a files built for Linux", (), ("test_c_functions.py",)),
    WindowsOnly("ai", "networks (training and using them)", "LibTorch for Windows (CUDA)",
                "LibTorch for Linux (CUDA or the processor)", ("AiValue", "AiStep"), ("test_ai.py",)),
    WindowsOnly("games", "games, sounds and videos", "raylib and FFmpeg, built for Windows",
                "raylib for Linux (X11 or Wayland) and FFmpeg's Linux libraries",
                ("GameValue", "GameStep", "GameEvent"), ("test_games.py", "test_media.py")),
    WindowsOnly("websites", "websites and live connections", "Winsock, WinHTTP and Windows' cryptography (BCrypt)",
                "POSIX sockets (nearly the same code), and libsodium for hashes",
                ("ServeWebsite", "WebEvent", "Reply", "PagePart", "TemplateLoop", "TemplateChoice", "OpenLive",
                 "SendEveryone", "LiveEvent", "StopWebsite"), ("test_website.py", "test_live.py")),
    WindowsOnly("records", "keeping remembered records (in a file, SQLite or PostgreSQL)",
                "Windows' own SQLite (winsqlite3.dll) and PostgreSQL's libpq.dll",
                "SQLite built in (its C, with Zig) and libpq.so", ("KeepRemembered",), ("test_database.py",)),
    WindowsOnly("design", "shapes and 3D (design)", "OpenCASCADE, built for Windows", "OpenCASCADE built for Linux",
                ("DesignValue", "DesignStep"), ("test_design.py",)),
    WindowsOnly("security", "encryption, signatures and stored passwords", "libsodium, built for Windows",
                "libsodium built with Zig", ("SecurityValue", "SecurityStep"),
                ("test_security.py", "test_healthcare_records.py")),
    WindowsOnly("science", "algebra, calculus and astronomy", "Alankar's C and C++ bridge, built with Microsoft's compiler",
                "the same C and C++, built with Zig", ("ScienceValue", "UseSymbols"), ("test_science.py",)),
    WindowsOnly("system", "readings of the computer and its settings", "Windows' own functions (PDH, WMI, the registry)",
                "/proc and /sys", ("SystemValue", "SystemStep", "AllowHardware"), ("test_system.py",)),
    WindowsOnly("signals", "sounds: the microphone, WAV files, and naming what is heard",
                "WASAPI and ONNX Runtime for Windows", "PipeWire or ALSA, and ONNX Runtime for Linux",
                ("SignalValue", "SignalStep"), ("test_signals.py", "test_signals_identify.py", "test_dawn_chorus.py")),
    WindowsOnly("music", "notes, tunes, pitch and tempo", "Alankar's C, built with Microsoft's compiler, and WASAPI",
                "the same C built with Zig, and PipeWire or ALSA", ("MusicValue",), ("test_music.py",)),
    WindowsOnly("robotics", "robots and the simulator", "Alankar's robot core and simulator, built with Microsoft's "
                "compiler, and raylib", "the same C built with Zig, and raylib for Linux",
                ("RobotValue", "RobotStep"), ("test_robotics.py",)),
    WindowsOnly("healthcare", "heart signals and scans", "Alankar's C, built with Microsoft's compiler, and raylib",
                "the same C built with Zig, and raylib for Linux", ("HealthValue", "HealthStep"),
                ("test_healthcare.py", "test_healthcare_scans.py")),
    WindowsOnly("vision", "pictures, and finding faces, things and text in them",
                "stb_image and ONNX Runtime for Windows", "the same, with ONNX Runtime for Linux", ("VisionValue",),
                ("test_vision.py",)),
    WindowsOnly("speech", "reading aloud, and hearing and translating speech",
                "Windows' voices (SAPI), whisper.cpp and ONNX Runtime for Windows",
                "speech-dispatcher or Piper for voices, and whisper.cpp and ONNX Runtime for Linux",
                ("SpeechValue", "SpeechStep"), ("test_speech.py",)),
    WindowsOnly("documents", "making, reading and printing PDFs",
                "Windows' fonts and pictures (WIC), PDFium for Windows, and Windows' printing",
                "fontconfig and FreeType, PDFium for Linux, and CUPS", ("DocumentValue", "DocumentStep"),
                ("test_documents.py",)),
    WindowsOnly("scheduling", "schedules, notifications, Task Scheduler and calendars",
                "Task Scheduler, Windows' notifications and its ICU",
                "systemd user timers (or cron), desktop notifications over D-Bus, and libicu",
                ("TimeValue", "TimeStep", "Schedule"), ("test_scheduling.py",)),
    WindowsOnly("automation", "planned file changes, and working other programs", "UI Automation",
                "AT-SPI (Linux desktops' accessibility bus)", ("AutoValue", "AutoStep", "Plan"),
                ("test_automation.py",)),
    WindowsOnly("maps", "places, distances, routes and maps", "Alankar's C, and Windows' drawing (GDI+)",
                "the same C built with Zig, and cairo for drawing", ("MapValue",), ("test_maps.py",)),
    WindowsOnly("cloud", "files and functions in the cloud (AWS)", "WinHTTP and Windows' cryptography (CNG)",
                "libcurl and libsodium", ("CloudValue", "CloudStep"), ("test_cloud.py",)),
]

class WindowsOnlyForNow(AlankarError):
    """A program for Linux uses a pillar that is Windows only, for now. entry: which (WINDOWS_ONLY)."""

    def __init__(self, *args, entry: WindowsOnly, **kwargs):
        super().__init__(*args, **kwargs)
        self.entry = entry


BY_KEY = {entry.key: entry for entry in WINDOWS_ONLY}
BY_NODE = {node: entry for entry in WINDOWS_ONLY for node in entry.nodes}
BY_TEST = {test: entry for entry in WINDOWS_ONLY for test in entry.tests}


def on_linux() -> bool:
    return sys.platform.startswith("linux")


def reason(entry: WindowsOnly) -> str:
    """The words a test skipped on Linux, or the doctor, says."""
    return (f"Windows only for now: {entry.what} ({entry.windows}). On Linux this would use {entry.linux}. "
            f"See docs/linux-status.md.")


def refuse_for_linux(program) -> None:
    """A program for Linux that uses a pillar that is Windows only (for now) is refused, by the first line that
    uses it (steps inside 'if building for windows:' are left out, so they don't count)."""
    from .checker.bare_metal import _nodes
    from .reader.tree import UseC
    for node in _nodes(program.sentences, "linux"):
        entry = BY_NODE.get(type(node).__name__)
        if entry is None and isinstance(node, UseC):
            function = getattr(node, "function", None)
            entry = BY_KEY["python"] if function is not None and getattr(function, "bridged", False) else None
        if entry is not None:
            raise windows_only_for_now(entry, node.line)


def windows_only_for_now(entry: WindowsOnly, line=None):
    """The mistake a program for Linux gets for using it (line: the first line that does, if it is known)."""
    return WindowsOnlyForNow(
        f"This program uses {entry.what}, which Alankar can only build for Windows, not for Linux, for now.",
        at=line, why=f"On Windows it is made with {entry.windows}; on Linux it will be made with {entry.linux}.",
        fix="Build it for Windows, or put those steps inside 'if building for windows:', so they are left out of "
            "the Linux build.", entry=entry)


def markdown_table() -> str:
    """The table in docs/linux-status.md (tests/test_linux.py checks the document has exactly this)."""
    rows = ["| Pillar | On Windows | On Linux it would use |", "| --- | --- | --- |"]
    rows += [f"| {entry.what[0].upper() + entry.what[1:]} | {entry.windows} | {entry.linux} |" for entry in WINDOWS_ONLY]
    return "\n".join(rows) + "\n"
