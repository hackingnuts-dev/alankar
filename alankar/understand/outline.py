"""What the three tools print: the functions in a program, their machine instructions, and a plain-English outline
of what the program does, worked out from the program alone.

The outline reads the program's own steps (main, in a program Alankar built) in order. Each call it makes is
described by what the called function does in the end: the Windows functions it reaches (writing to the console
is showing, reading from it is asking, opening files, getting web pages, ...), with the text it is given (found where
the program loads it, or writes it into memory a few bytes at a time). Repeated steps become one, and a jump back
is a loop. Taught sentences are the program's own functions that main calls: each gets its own outline.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..errors import AlankarError
from .machine import Analysis, Function, analyse, built_texts
from .program import Program, read_program

# What each Windows function says about a program, in plain words: (what kind of thing, the words).
WINDOWS = {
    # the console
    "WriteFile": ("show", "shows text"), "WriteConsoleW": ("show", "shows text"),
    "ReadFile": ("read", "reads what is typed, or a file"), "ReadConsoleW": ("ask", "reads what is typed"),
    "SetConsoleOutputCP": ("setup", "sets the console to show text in any language (UTF-8)"),
    "SetConsoleCP": ("setup", "sets the console to read text in any language (UTF-8)"),
    # files and folders
    "CreateFileW": ("file", "opens a file"), "CreateFileA": ("file", "opens a file"),
    "DeleteFileW": ("file", "deletes a file"), "MoveFileExW": ("file", "moves or renames a file"),
    "CreateDirectoryW": ("file", "makes a folder"), "FindFirstFileExW": ("file", "lists the files in a folder"),
    "FindFirstFileW": ("file", "lists the files in a folder"),
    # time
    "Sleep": ("wait", "waits"), "GetLocalTime": ("time", "reads the date and time"),
    "GetSystemTimeAsFileTime": ("time", "reads the time"),
    # other programs, threads
    "CreateProcessW": ("run", "runs another program"), "CreateThread": ("together", "does things at the same time"),
    # the web
    "InternetOpenUrlW": ("web", "gets a web page"), "InternetOpenUrlA": ("web", "gets a web page"),
    "HttpSendRequestW": ("web", "sends to a web page"), "WinHttpSendRequest": ("web", "sends to a web page"),
    "bind": ("serve", "serves a website (listens for connections)"), "listen": ("serve", "serves a website"),
    "accept": ("serve", "answers connections"), "connect": ("web", "connects to another computer"),
    # windows and drawing
    "CreateWindowExW": ("window", "opens a window"), "MessageBoxW": ("window", "shows a message box"),
    "GetMessageW": ("window", "waits for clicks and keys"),
    # secrets and randomness
    "SystemFunction036": ("random", "makes random numbers for secrets (the system's generator)"),
    "BCryptGenRandom": ("random", "makes random numbers for secrets (the system's generator)"),
    "BCryptOpenAlgorithmProvider": ("crypto", "uses Windows' cryptography"),
    "CryptAcquireContextW": ("crypto", "uses Windows' cryptography"),
    # the computer
    "PdhCollectQueryData": ("system", "reads the computer's performance counters"),
    "GlobalMemoryStatusEx": ("system", "reads how much memory is in use"),
    "PowerSetActiveScheme": ("system", "changes the power plan"),
    "SetPriorityClass": ("system", "changes a program's priority"),
    "LoadLibraryW": ("library", "loads a library (a DLL) while it runs"),
    "LoadLibraryExW": ("library", "loads a library (a DLL) while it runs"),
    "ExitProcess": ("stop", "stops the program"),
    # a program for Linux: Alankar's own runtime there (alankar/bridges/linux/outline_names.h names these)
    "_wpopen": ("run", "runs another program"), "_wsystem": ("run", "runs another program"),
    "fgets": ("ask", "reads what is typed"), "_getwch": ("ask", "reads a key"), "_wfopen": ("file", "opens a file"),
    "alkgtk_window": ("window", "opens a window"), "alkgtk_add": ("window", "puts a part in the window"),
    "alkgtk_menu": ("window", "adds a menu"), "alkgtk_menu_item": ("window", "adds a menu item"),
    "alkgtk_show": ("window", "shows its windows"), "alkgtk_next_event": ("window", "waits for clicks and keys"),
    "alkgtk_stop_box": ("window", "shows a message box"),
    "alk_net_request": ("web", "gets or sends a web page"), "alk_net_request_bytes": ("web", "gets a file from "
    "the web"), "alk_net_request_head": ("web", "sends to a web page"), "alk_net_exchange": ("web", "opens a live "
    "connection"),
}

# What a whole program uses, by library: the libraries' plain names.
LIBRARIES = {
    "kernel32.dll": "Windows itself (files, memory, the console, threads)",
    "user32.dll": "windows, buttons and menus", "gdi32.dll": "drawing text and shapes in windows",
    "comctl32.dll": "Windows' standard controls (text boxes, lists)", "shell32.dll": "the words typed after the "
    "program's name", "wininet.dll": "getting web pages", "winhttp.dll": "getting web pages",
    "ws2_32.dll": "network connections (a website, live connections)", "advapi32.dll": "the registry, "
    "security and the system's random numbers", "bcrypt.dll": "Windows' cryptography", "pdh.dll": "the computer's "
    "performance counters", "iphlpapi.dll": "network adapters", "setupapi.dll": "the computer's devices",
    "powrprof.dll": "power plans", "ntdll.dll": "Windows' lowest level", "winmm.dll": "sound and timers",
    "opengl32.dll": "3D graphics (OpenGL)", "ole32.dll": "COM objects", "oleaut32.dll": "COM objects",
}
UCRT_WORDS = "the C runtime: printing, memory, text and maths (part of Windows 10 and 11)"
# ... and a Linux program's (by the start of their names)
LINUX_LIBRARIES = {
    "libc.so": "the C library (glibc: files, memory, threads)", "libm.so": "the C library's maths",
    "libgtk-4.so": "windows, buttons and menus (GTK 4)", "libgio-2.0.so": "GTK's input and output (GIO)",
    "libglib-2.0.so": "GTK's foundations (GLib)", "libgobject-2.0.so": "GTK's objects (GObject)",
    "libpulse": "sound (PulseAudio)", "libcups.so": "printing (CUPS)", "libdbus-1.so": "the desktop's message bus "
    "(D-Bus)", "libatspi.so": "working other programs (AT-SPI)", "libcairo.so": "drawing (cairo)",
    "libpython3": "Python", "libpq.so": "PostgreSQL", "libonnxruntime.so": "trained models (ONNX Runtime)",
    "libtorch": "networks (LibTorch)", "libav": "sound and video (FFmpeg)", "libpdfium.so": "reading PDFs (PDFium)",
    "libTK": "shapes and 3D (OpenCASCADE)", "libstdc++.so": "the C++ library", "libspeechd.so": "voices "
    "(speech-dispatcher)", "libicu": "calendars and languages (ICU)", "libfontconfig.so": "fonts (fontconfig)",
    "libfreetype.so": "fonts (FreeType)", "libharfbuzz.so": "shaping text (HarfBuzz)",
    "libgdk_pixbuf": "reading pictures (gdk-pixbuf)", "libX11.so": "windows on X11", "ld-linux": "Linux's loader (it starts a program linked with libraries)",
}


def _linux_library(name: str) -> str:
    return next((words for start, words in LINUX_LIBRARIES.items() if name.startswith(start)), "a library")


@dataclass
class Examined:
    program: Program
    analysis: Analysis


def examine(path, mine: bool = False) -> Examined:
    """Read a program for these tools, keeping to the plan's boundary: an Alankar program freely; any other only
    when the person says it is theirs (or that they may examine it); never one that is packed or protected."""
    program = read_program(path)
    if (reason := program.packed_reason()) is not None:
        raise AlankarError(f"{program.path.name} is packed or protected: {reason}.",
                           why="Its real code is hidden until it runs. Alankar's tools read programs as they are, "
                               "and don't take protections apart, even on your own programs.",
                           fix="Examine the program as it was built, before it was packed.")
    if not program.made_by_alankar and not mine:
        raise AlankarError(f"{program.path.name} wasn't built by Alankar, so I don't know it is yours.",
                           why="These tools are for programs you own or have permission to examine, not for "
                               "taking apart other people's.",
                           fix="If it is yours, or you have permission to examine it, say so with --mine.")
    return Examined(program, analyse(program))


def _quote(text: str, longest: int = 70) -> str:
    one_line = text.replace("\r", "").replace("\n", "\\n")
    if len(one_line) > longest:
        one_line = one_line[:longest - 3] + "..."
    return f'"{one_line}"'


def _part_name(f: Function, program=None) -> str:
    linux = program is not None and program.kind == "elf"
    return {"program": "the program's own code", "runtime": "the C runtime and libraries",
            "thunk": "Alankar's runtime for Linux" if linux else "a jump to Windows", "code": "code"}[f.part]


# --- alankar functions ----------------------------------------------------------------------------------------

def functions_text(examined: Examined, every: bool = False) -> str:
    a, program = examined.analysis, examined.program
    thunks = sum(f.part == 'thunk' for f in a.functions)
    lines = [f"{program.path.name}: {len(a.functions)} functions ({thunks} of them "
             + ("Alankar's runtime's, named by the program)." if program.kind == "elf" else
                "jumps to Windows functions).")]
    if program.made_by_alankar:
        lines.append(f"{program.made_by_alankar}; the program's own code is first, then the libraries'.")
    lines.append("")
    lines.append(f"{'address':<18} {'bytes':>6} {'calls':>5}  what")
    shown = 0
    for f in a.functions:
        if not every and f.part in ("thunk", "runtime"):
            continue
        uses = sorted(f.imports)
        what = f.name or ("part of " + _part_name(f, program) if f.part != "code" else "")
        detail = []
        if uses:
            detail.append(("calls " if program.kind == "elf" else "calls Windows' ") + ", ".join(uses[:6])
                          + (", ..." if len(uses) > 6 else ""))
        if f.texts:
            detail.append("uses " + ", ".join(_quote(t, 30) for _, t in f.texts[:3]) + (", ..." if len(f.texts) > 3
                                                                                        else ""))
        lines.append(f"0x{f.start:016X} {f.size:>6} {len(set(f.calls)):>5}  {what}"
                     + (f" ({'; '.join(detail)})" if detail else ""))
        shown += 1
    if not every:
        hidden = len(a.functions) - shown
        lines.append("")
        lines.append(f"(and {hidden} functions of the C runtime and libraries, and "
                     + ("Alankar's runtime's" if program.kind == "elf" else "jumps to Windows")
                     + ": --all lists them too)")
    return "\n".join(lines)


# --- alankar instructions ---------------------------------------------------------------------------------------

def instructions_text(examined: Examined, which: str | None = None) -> str:
    """One function's instructions ('main', a name, or an address such as 0x140001190), or the program's own."""
    a = examined.analysis
    if which is None:
        chosen = [f for f in a.functions if f.part == "program"] or ([a.entry] if a.entry else [])
    elif which.lower() in ("main", "start"):
        f = a.main if which.lower() == "main" else a.entry
        if f is None:
            raise AlankarError(f"I don't know where {which} is in this program.",
                               why="Only a program Alankar built says where its own steps start.",
                               fix="Give the function's address, as 'alankar functions' lists them.")
        chosen = [f]
    else:
        try:
            address = int(which, 16)
        except ValueError:
            raise AlankarError(f"'{which}' isn't a function I can find.",
                               fix="Write main, start, or an address such as 0x140001190.") from None
        f = a.function_at(address)
        if f is None:
            raise AlankarError(f"No function is at 0x{address:X}.", fix="'alankar functions' lists them.")
        chosen = [f]
    lines = []
    for f in chosen:
        lines.append(f"{f.name or 'function'} at 0x{f.start:X} ({f.size} bytes, {_part_name(f, examined.program)})")
        for i in f.instructions:
            note = ""
            if i.target is not None and (i.mnemonic == "call" or a.function_at(i.target) is not f):
                note = a.label(i.target)
            elif i.memory is not None:
                if i.memory in examined.program.imports:
                    imported = examined.program.imports[i.memory]
                    note = f"{imported.name} (in {imported.library})"
                elif (text := examined.program.text_at(i.memory)) is not None:
                    note = _quote(text)
            lines.append(f"  0x{i.address:X}  {str(i):<48}" + (f"  ; {note}" if note else ""))
        lines.append("")
    return "\n".join(lines).rstrip()


# --- alankar outline --------------------------------------------------------------------------------------------

import re

_FILE_NAME = re.compile(r"^[^\s\"*?<>|]+\.[A-Za-z0-9]{1,5}$")
_MODES = {"r", "w", "a", "rb", "wb", "ab", "r+", "w+", "a+", "rt", "wt"}


def _kinds(f: Function) -> set[str]:
    return {WINDOWS[name][0] for name in f.reaches if name in WINDOWS}


def _wording(text: str) -> bool:
    """Text worth quoting in an outline: not a format ('%s'), a file mode ('wb'), a message to stop with, or the name
    of one of Alankar's settings that its helpers read (ALANKAR_ASK_SIGNAL, in the one that asks)."""
    return "%" not in text and text not in _MODES and not text.startswith(("Line ", "ALANKAR_"))


# How Alankar's own messages start (the ones a program stops with, from the helpers Alankar adds to it)
_ALANKAR_MESSAGES = ("The program ", "Windows couldn't", "Windows didn't", "\nThe program", "There was no ",
                     "GTK couldn't", "There is no screen")


def _message(text: str) -> bool:
    """A message the program stops with: one naming a line of the program ('Line 4: ...'), or one of Alankar's
    own ('Windows couldn't make a control.')."""
    return text.startswith("Line ") or text.startswith(_ALANKAR_MESSAGES)


def _describe_call(a: Analysis, callee: Function, texts: list[str], own: dict[int, int],
                   windowed: list[bool]) -> str | None:
    """A step: what calling this function does, in words (None: nothing worth saying, such as making room)."""
    texts = [t for t in dict.fromkeys(texts) if _wording(t) and not _message(t)]
    quoted = ", ".join(_quote(t) for t in texts)
    if callee.part == "thunk":
        name = callee.name.split(" ")[0]
        if name in ("CreateWindowExW", "alkgtk_window"):
            windowed[0] = True
            return "opens a window" + (f" called {quoted}" if quoted else "")
        if name == "alkgtk_add" and quoted:
            return f"puts a part in the window showing {quoted}"
        if name in WINDOWS:
            return WINDOWS[name][1] + (f": {quoted}" if quoted else "")
        return None
    if callee.start in own:
        return f"does part {own[callee.start]} (below)" + (f", with {quoted}" if quoted else "")
    kinds = _kinds(callee)
    files = [t for t in texts if _FILE_NAME.match(t)]
    if files:
        writes = "show" in kinds or "WriteFile" in callee.reaches
        return f"works with the file {', '.join(_quote(t) for t in files)}" + (" (reads or writes it)" if writes
                                                                             else "")
    if texts and ("ask" in kinds or "read" in kinds) and "show" in kinds:
        return f"asks {quoted} and keeps what is typed"
    if "web" in kinds:
        return "gets or sends a web page" + (f": {quoted}" if quoted else "")
    if "serve" in kinds:
        return "serves a website" + (f" ({quoted})" if quoted else "")
    if "window" in kinds:
        if not texts:  # (a helper that only loads a cursor, or shows a problem, says nothing worth a step)
            if windowed[0] or "CreateWindowExW" not in callee.reaches:
                return None
            windowed[0] = True
            return "opens a window"
        first = not windowed[0]
        windowed[0] = True
        return (f"opens a window called {quoted}" if first else f"puts a part in the window showing {quoted}")
    if "run" in kinds:
        return "runs another program" + (f": {quoted}" if quoted else "")
    if "random" in kinds:
        return "uses random numbers made for secrets, or cryptography" + (f" ({quoted})" if quoted else "")
    if "show" in kinds:
        return f"shows {quoted}" if quoted else "shows something (text, or a number it worked out)"
    if "wait" in kinds:
        return "waits"
    if quoted:
        return f"works with {quoted}"
    return None


def _steps(a: Analysis, f: Function, own: dict[int, int], longest: int = 40) -> list[str]:
    steps: list[str] = []
    last_call = None
    loops = 0
    windowed = [False]
    for i in f.instructions:
        if (i.mnemonic == "jmp" or i.mnemonic.startswith("j")) and i.target is not None and \
                f.start <= i.target < i.address:
            loops += 1
        if i.mnemonic != "call" or i.target is None:
            continue
        callee = a.by_start.get(i.target)
        if callee is None:
            continue
        texts = [t for at, t in f.texts if (last_call is None or at > last_call) and at < i.address]
        texts += built_texts(f, upto=i.address, after=last_call)
        last_call = i.address
        said = _describe_call(a, callee, texts, own, windowed)
        if said is None or (steps and steps[-1] == said):
            continue  # (the same step again, with nothing new to say)
        if steps and said.startswith("works with \"") and steps[-1].startswith("works with \""):
            have = steps[-1]
            for piece in said.removeprefix("works with ").split('", "'):
                piece = piece.strip('"')
                if f'"{piece}"' not in have:
                    have += f', "{piece}"'
            steps[-1] = have  # (one step for several pieces of text, each once)
            continue
        steps.append(said)
    if len(steps) > longest:
        steps = steps[:longest] + [f"... and {len(steps) - longest} more steps"]
    return steps


def _loops(f: Function) -> int:
    """How many times a function jumps back (each is a loop, or a step done again)."""
    return sum(1 for i in f.instructions if i.mnemonic.startswith("j") and i.target is not None
               and f.start <= i.target < i.address)


def outline_text(examined: Examined) -> str:
    a, program = examined.analysis, examined.program
    about = program.about
    lines = [f"Outline of {program.path.name}"]
    name = about.get("ProductName") or about.get("FileDescription")
    version = about.get("ProductVersion")
    if name:
        lines.append(f"  It calls itself {name}" + (f", version {version}" if version else "")
                     + (f", by {about['CompanyName']}" if about.get("CompanyName") else "") + ".")
    if program.made_by_alankar:
        lines.append(f"  {program.made_by_alankar}.")
    lines.append(f"  {len(a.functions)} functions, {program.code.size:,} bytes of machine code.")
    lines.append("")

    if program.kind == "elf":
        lines.append("What it uses from Linux:")
        if not program.libraries:
            lines.append("  only Linux itself: it is one file, with everything it uses built in")
        for library in program.libraries:
            lines.append(f"  {library}: {_linux_library(library)}"
                         + (" (loaded when first used)" if library in program.loaded_when_used else ""))
    else:
        libraries = sorted({imp.library for imp in program.imports.values()}, key=str.lower)
        lines.append("What it uses from Windows:")
        runtime = [name for name in libraries if name.lower().startswith("api-ms-win-crt-")]
        if runtime:  # (the Universal C Runtime, reached through these names: one line for all of them)
            lines.append(f"  {UCRT_WORDS} ({len(runtime)} of its parts, api-ms-win-crt-*.dll)")
        for library in libraries:
            if library not in runtime:
                lines.append(f"  {library}: {LIBRARIES.get(library.lower(), 'a library')}")
    lines.append("")

    if a.main is None:
        lines.append("Its steps: this program wasn't built by Alankar, so I don't know where its own steps start.")
        lines.append("Text it contains:")
        texts = []
        for f in a.functions:
            texts += [t for _, t in f.texts if len(t) > 4]
        for t in list(dict.fromkeys(texts))[:30]:
            lines.append(f"  {_quote(t)}")
        return "\n".join(lines)

    own_functions = [f for f in a.functions if f.part == "program" and f is not a.main]
    main_calls = set(a.main.calls)

    def its_own_text(f: Function) -> bool:
        return any(_wording(t) and not _message(t) for _, t in f.texts)

    # Parts: the program's own functions with text of their own (steps that run when something happens, such as a
    # click, or a taught sentence that shows something).
    parts = [f for f in own_functions if its_own_text(f) or (f.start in main_calls and any(
        t.startswith("Line ") for _, t in f.texts))]
    own = {f.start: n + 1 for n, f in enumerate(parts)}
    lines.append("What it does, in order:")
    for n, step in enumerate(_steps(a, a.main, own), 1):
        lines.append(f"  {n}. It {step}.")
    if loops := _loops(a.main):
        lines.append(f"  (Some of these steps repeat: its steps jump back {loops} "
                     f"{'time' if loops == 1 else 'times'}.)")
    for f in parts:
        steps = _steps(a, f, {})
        how = "which main uses" if f.start in main_calls else "which runs when something happens (a click, a " \
                                                               "key, a message), or is used by another part"
        lines.append("")
        lines.append(f"Part {own[f.start]} (at 0x{f.start:X}, {f.size} bytes), {how}:")
        for step in steps or ["works things out, without showing, asking or using files"]:
            lines.append(f"  - It {step}.")
    # Lines of the program it was built from: an Alankar program keeps a risky line's words, to say which line
    # stopped it ("Line 25: 'write "Receipt" to the file receipt.txt'. ...").
    kept: dict[int, str] = {}
    others = []
    for f in [a.main, *own_functions]:
        for _, t in f.texts:
            if m := re.match(r"Line (\d+): '(.*?)'\.", t, re.S):
                kept.setdefault(int(m.group(1)), m.group(2))
            elif _message(t):
                others.append(t)
    if kept:
        lines.append("")
        lines.append("Lines of the program it was built from, kept in its messages (to say which line stopped "
                     "it):")
        for number in sorted(kept):
            lines.append(f"  line {number}: {kept[number]}")
    if others:
        lines.append("")
        lines.append("Other messages it can stop with:")
        for t in list(dict.fromkeys(others))[:12]:
            lines.append(f"  {_quote(t.strip(), 110)}")
    return "\n".join(lines)
