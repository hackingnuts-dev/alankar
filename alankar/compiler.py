"""The whole journey of a program, stage by stage, in one place."""

from __future__ import annotations

import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .backend import build_module, compile_to_object, link
from .backend.llvm_backend import check_machine_code
from .checker import Checker, NameInfo, check
from .checker.reachable import unreachable_steps
from .checker.security import security_warnings
from .errors import AlankarError
from .reader import read_program
from .reader.tree import Program, Teach
from .translator import InstructionList, translate

# The reader, checker and translator follow a value inside a value by calling themselves, so a value nested
# very deeply (a line of a thousand 'plus', brackets hundreds deep) needs room: more than Python's usual 1000
# calls. Past this, it is a mistake explained in plain English (TooDeep), never a crash.
sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))


def too_deep() -> AlankarError:
    return AlankarError(
        "Something in this program is nested too deeply for me to work out.",
        why="For example a very long chain of 'plus' on one line, or brackets inside brackets hundreds deep.",
        fix="Split it into smaller steps, giving each part a name of its own.")


def _guarded(work):
    """Run a stage of the compiler; running out of room for a deeply nested value becomes a plain mistake."""
    def run(*args, **kwargs):
        try:
            return work(*args, **kwargs)
        except RecursionError:
            raise too_deep() from None
        except OverflowError as mistake:  # a number written out that exact decimals can't hold
            raise AlankarError(str(mistake), fix="Use fewer digits, or leave out 'use exact decimals'.") from None
    run.__doc__, run.__name__ = work.__doc__, work.__name__
    return run


def likely_mistakes(program: Program) -> list[AlankarError]:
    """The warnings: likely mistakes that don't stop the build (strict mode makes them mistakes): steps that can
    never run, weak security, and pictures and sounds a game names that aren't there."""
    return unreachable_steps(program.sentences) + security_warnings(program.sentences) + list(program.missing_files)


def read_source(path: Path) -> str:
    return Path(path).read_text(encoding="utf-8-sig")  # -sig: ignore the marker Notepad may add


@_guarded
def check_source(source: str, path: Path | None = None) -> Program:
    """Reader + Checker. Stops at the first mistake. path: where the program is (for the files it uses)."""
    program = check(read_program(source, path=path))
    if "strict" in program.modes:  # strict mode: warnings are mistakes
        for warning in likely_mistakes(program):
            warning.warning = False
            raise warning
    return program


@dataclass
class Analysis:
    program: Program                 # every sentence that could be read
    problems: list[AlankarError]     # every mistake found, in line order
    names: dict[str, NameInfo]       # every name given a value, and where
    warnings: list[AlankarError]     # likely mistakes that don't stop the build (steps that never run)
    controls: dict = field(default_factory=dict)  # every window and control, by its name (see checker/windows.py)

    @property
    def taught(self) -> dict[str, Teach]:
        """Every sentence this program teaches, by its words."""
        return {s.name: s for s in self.program.sentences if isinstance(s, Teach)}


def analyse(source: str, path: Path | None = None) -> Analysis:
    """Reader + Checker, finding every mistake instead of stopping at the first (a value nested too deeply to
    work out is one mistake about the whole program)."""
    try:
        return _analyse(source, path)
    except RecursionError:
        return Analysis(Program([]), [too_deep()], {}, [])


def _analyse(source: str, path: Path | None = None) -> Analysis:
    """Reader + Checker, finding every mistake instead of stopping at the first.
    This is what editors (through the language server) and `alankar check` use."""
    problems: list[AlankarError] = []
    program = read_program(source, problems=problems, path=path)
    checker = Checker()
    checker.check_program(program, problems=problems)
    warnings = likely_mistakes(program)
    warnings.sort(key=lambda w: w.line or 0)
    if "strict" in program.modes:  # strict mode: warnings are mistakes
        for warning in warnings:
            warning.warning = False
        problems, warnings = problems + warnings, []
    warnings = warnings + bridge_notes(program)  # (never mistakes, even in strict mode)
    problems.sort(key=lambda p: (bool(p.file), p.line or 0, (p.span or (0, 0))[0]))
    return Analysis(program, problems, checker.names, warnings, dict(checker.controls))


@_guarded
def to_instructions(source: str, testing: bool = False, path: Path | None = None) -> InstructionList:
    return translate(check_source(source, path), testing)


@dataclass
class BuildResult:
    exe: Path
    llvm_ir: str  # the optimised IR, for anyone curious what LLVM made of the program
    warnings: list[AlankarError] = field(default_factory=list)


def this_system() -> str:
    """The kind of computer Alankar is running on, which is what a build is for unless it says otherwise."""
    return "linux" if sys.platform.startswith("linux") else "windows"


@_guarded
def build(source: str, exe: Path, optimise: int = 2, testing: bool = False, path: Path | None = None,
          debugging: bool = False, target: str | None = None, for_this_computer: bool = False,
          about: "About | None" = None) -> BuildResult:
    """All stages: text -> tree -> checked tree -> instructions -> LLVM -> .obj -> .exe
    testing: for 'alankar test', where the 'test that' sentences run. path: where the program is.
    debugging: for 'alankar debug', where each line may pause (see alankar/runtime/debug.py).
    target: "windows" or "linux" (x86-64 both); left out, the system Alankar is running on.
    about: the program's name, company, version and description (see backend/version_info.py)."""
    target = target or this_system()
    if target == "linux":
        return _build_for_linux(source, exe, optimise, testing, path, debugging, for_this_computer)
    from .backend.version_info import About, version_numbers
    about = about or About()
    version_numbers(about.version)  # (a version Windows can't keep is a mistake before anything is built)
    program = check_source(source, path)
    if program.packages is not None:
        program.packages.write_lock()  # the exact package versions it was built with
    instructions = translate(program, testing, debugging, target)
    check_machine_code(instructions)  # (only programs with machine instructions have any to check)
    module = build_module(instructions)
    object_code, optimised_ir = compile_to_object(module, optimise, for_this_computer)
    exe = Path(exe).resolve()
    exe.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="alankar-") as work:
        obj = Path(work) / (exe.stem + ".obj")
        obj.write_bytes(object_code)
        from .backend.version_info import version_resource
        version = version_resource(exe, about, Path(work), windowed=instructions.windowed)
        link(obj, exe, [*program.c_files, *bridge_objects(program), version], windowed=instructions.windowed)
    if _uses_ai(program):
        from .bridges.torch import place_libraries
        place_libraries(exe)  # alankar_torch.dll and only the LibTorch DLLs it needs, next to the program
    from .bridges.media.pillar import uses_media
    if uses_media(program.sentences):
        from .bridges.media import place_libraries as place_ffmpeg
        place_ffmpeg(exe)  # FFmpeg's DLLs (LGPL, shared), next to the program
    from .bridges.healthcare.pillar import uses_healthcare as _uses_healthcare
    if _uses_healthcare(program.sentences):
        from .bridges.healthcare import place_notices
        place_notices(program, exe)  # the licences of the data it reads (examples/heart/mitdb: ODC-By), beside it
    from .bridges.vision.pillar import uses_models as _sees
    if _sees(program.sentences):
        from .bridges.vision import place_files as place_vision_models
        place_vision_models(exe)  # onnxruntime.dll, and the folder vision-models (the models and their notices)
    from .bridges.scheduling.pillar import keeps_schedules
    if keeps_schedules(program.sentences):  # (alankar-scheduled.exe, which Task Scheduler starts it with)
        from .bridges.scheduling import place_files as place_launcher
        place_launcher(exe)
    from .bridges.documents.pillar import reads as _reads_pdfs
    if _reads_pdfs(program.sentences):
        from .bridges.documents import place_files as place_pdfium
        place_pdfium(exe)  # pdfium.dll, and the folder pdfium-licences (every licence that goes with it)
    from .bridges.speech.pillar import hears as _hears, translates as _translates
    if _hears(program.sentences) or _translates(program.sentences):
        from .bridges.speech import place_files as place_speech
        place_speech(exe, _hears(program.sentences), _translates(program.sentences))  # whisper.cpp's DLLs,
        #                     onnxruntime.dll, and the folder speech-models (Whisper, the translators, their notices)
    from .bridges.cloud.pillar import functions as _cloud_functions
    if made := _cloud_functions(program.sentences):
        from .bridges.cloud import place_functions
        place_functions(exe, made, path)  # each cloud function's package (its program, for WebAssembly), beside it
    from .bridges.maps.pillar import needs_data as _needs_map_data, uses_maps as _maps
    if _maps(program.sentences):
        from .bridges.maps import place_files as place_map_data
        place_map_data(exe, _needs_map_data(program.sentences))  # the folder map-data (places, roads, outlines)
    from .bridges.design.pillar import uses_design
    from .bridges.signals.pillar import identifies
    if identifies(program.sentences):
        from .bridges.signals import place_files as place_sound_model
        place_sound_model(exe)  # onnxruntime.dll, and the folder sound-model (the model, its labels and notices)
    if uses_design(program.sentences):
        from .bridges.design import place_libraries as place_occt
        place_occt(exe)  # alankar_design.dll, the OpenCASCADE DLLs it needs and the C++ runtime, next to the program
    return BuildResult(exe, optimised_ir, likely_mistakes(program)
                       + bridge_notes(program))


def _build_for_linux(source: str, exe: Path, optimise: int, testing: bool, path: Path | None, debugging: bool,
                     for_this_computer: bool) -> BuildResult:
    """The same program for Linux (x86-64): one file, linked statically by Zig (see alankar/bridges/linux); or,
    when it uses Linux's own libraries (GTK 4, sound, printing, ...), linked with glibc and them, dynamically. Each
    pillar that is still Windows only says so, by its line, when the program is translated."""
    from .bridges.linux import for_glibc, link as link_for_linux, triple
    from .platforms import refuse_for_linux
    program = check_source(source, path)
    refuse_for_linux(program)  # (the pillars that are Windows only for now: by the line that uses one)
    needs = linux_system_needs(program)
    if needs and not sys.platform.startswith("linux"):
        from .bridges.linux import built_on_linux_only
        raise built_on_linux_only(needs)
    if program.packages is not None:
        program.packages.write_lock()
    instructions = translate(program, testing, debugging, "linux")
    check_machine_code(instructions)
    from .runtime.linux import NotOnLinuxYet, with_its_line
    with for_glibc(bool(needs)):
        try:
            module = build_module(instructions, triple=triple())
        except NotOnLinuxYet as mistake:
            raise with_its_line(mistake, program) from None
        object_code, optimised_ir = compile_to_object(module, optimise, for_this_computer)
        exe = Path(exe).resolve()
        exe.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="alankar-") as work:
            obj = Path(work) / (exe.stem + ".o")
            obj.write_bytes(object_code)
            # (Linux's own libraries aren't linked: each of their functions the program calls is a trampoline that
            # loads the library when first called, alankar/bridges/linux/lazy.py; so building needs none of them,
            # nor their -dev packages, nor pkg-config)
            from .bridges.linux.lazy import lazy_objects
            inputs, libraries = [*program.c_files, *linux_bridge_objects(program)], linux_bundled_libraries(program)
            link_for_linux(obj, exe, [*inputs, *lazy_objects([*inputs, *libraries])], libraries)
        place_linux_files(program, exe, path)
    from .bridges.linux.c_objects import notes as c_notes
    return BuildResult(exe, optimised_ir, likely_mistakes(program)
                       + bridge_notes(program) + c_notes(program))


def linux_system_needs(program: Program) -> dict[str, list[str]]:
    """Linux's own libraries the program uses (pkg-config's names), by what it uses them for (alankar/bridges/linux:
    SYSTEM). Any at all, and the program is linked with glibc, dynamically."""
    needs: dict[str, list[str]] = {}
    from .reader.tree import CreateWindow
    from .checker.bare_metal import _nodes
    if any(isinstance(node, CreateWindow) for node in _nodes(program.sentences, "linux")):
        needs["windows (GTK 4)"] = ["gtk4"]
    from .bridges.automation.pillar import works_other_programs as _works_other_programs
    if _works_other_programs(program.sentences):  # (finding, reading, typing into and clicking other programs)
        needs["other programs (AT-SPI)"] = ["atspi-2", "gobject-2.0"]
    from .bridges.documents.pillar import uses_documents as _uses_documents
    if _uses_documents(program.sentences):  # (fonts: fontconfig, FreeType, HarfBuzz; pictures; printers: CUPS)
        from .bridges.documents import linux_system_modules as _document_modules
        needs["PDFs (fonts, pictures and printers)"] = _document_modules(program.sentences)
    from .bridges.maps import linux_system_modules as _map_modules
    if _map_modules(program.sentences):
        needs["maps drawn (cairo) or shown in a window (GTK 4)"] = _map_modules(program.sentences)
    from .bridges.games import LINUX_SYSTEM as _RAYLIB_SYSTEM, draws_on_linux
    if draws_on_linux(program.sentences):
        needs["game windows and pictures (raylib, on X11)"] = _RAYLIB_SYSTEM
    from .bridges.vision.pillar import uses_models as _sees
    from .bridges.signals.pillar import identifies as _identifies
    if _sees(program.sentences) or _identifies(program.sentences):
        needs["trained models (ONNX Runtime)"] = []  # (no library of Linux's own: libonnxruntime.so.1 needs glibc)
    from .bridges.scheduling.pillar import notifies as _notifies, reads_calendars as _reads_calendars
    if _notifies(program.sentences):
        needs["notifications (D-Bus)"] = ["dbus-1"]
    if _reads_calendars(program.sentences):
        needs["calendars' time zones (ICU)"] = ["icu-i18n", "icu-uc"]
    from .bridges.system.pillar import loads_nvml as _reads_cards
    if _reads_cards(program.sentences):
        needs["graphics cards (NVIDIA's management library)"] = []  # (libnvidia-ml.so.1, loaded with dlopen: glibc)
    from .bridges import python as _python
    if _python.uses_python(program.sentences):
        needs["Python functions (Python's own library, libpython3)"] = []  # (loaded with dlopen: it needs glibc)
    from .bridges.linux.c_objects import needs_glibc as _c_needs_glibc
    if why := _c_needs_glibc(program):  # (each C function's .o or .a file is read: made for Linux, and has it)
        needs[why] = []
    if _uses_ai(program):
        needs["networks (LibTorch)"] = []  # (libalankar_torch.so and LibTorch's libraries need glibc)
    from .bridges.design.pillar import shows_a_window as _shows_shape, uses_design as _makes_shapes
    if _makes_shapes(program.sentences):
        needs["shapes (OpenCASCADE)"] = []  # (libalankar_design.so and OCCT's libraries need glibc)
        from .bridges.games import LINUX_SYSTEM as _RAYLIB_SYSTEM, draws_on_linux as _draws
        if _shows_shape(program.sentences) and not _draws(program.sentences):
            needs["game windows and pictures (raylib, on X11)"] = _RAYLIB_SYSTEM  # (the 3D window)
    from .bridges.speech.pillar import uses_speech as _uses_speech
    if _uses_speech(program.sentences):
        from .bridges.speech import linux_needs as _speech_needs
        needs.update(_speech_needs(program.sentences))  # voices (speech-dispatcher), the sound server (libpulse);
        #                                 hearing and translating (whisper.cpp's and ONNX Runtime's libraries: glibc)
    from .bridges.signals.pillar import records as _records
    if _records(program.sentences):
        from .bridges.signals import MICROPHONE_LINUX
        needs["the microphone (PulseAudio or PipeWire)"] = MICROPHONE_LINUX
    return needs


def linux_bundled_libraries(program: Program) -> list[str]:
    """The linker's settings for libraries that come with Alankar's downloads rather than with Linux (ONNX Runtime,
    LibTorch, FFmpeg, PDFium, ...), each placed beside the program (place_linux_files)."""
    found: list[str] = []
    from .bridges.vision.pillar import uses_models as _sees
    from .bridges.signals.pillar import identifies as _identifies
    if _identifies(program.sentences):
        from .bridges.signals import linux_libraries as sound_model_libraries
        found += sound_model_libraries()  # ONNX Runtime (libonnxruntime.so.1), for the sound model
    if _sees(program.sentences):
        from .bridges.vision import linux_libraries as vision_libraries
        found += [flag for flag in vision_libraries() if flag not in found]  # ONNX Runtime, for the vision models
    from .bridges.games import draws_on_linux
    if draws_on_linux(program.sentences):
        from .bridges.games import linux_libraries as raylib_libraries
        found += raylib_libraries()  # raylib, built in: games, the robot simulator in 3D, heart signals' pictures
        from .bridges.media.pillar import uses_media
        if uses_media(program.sentences):
            from .bridges.media import linux_libraries as ffmpeg_libraries
            found += map(str, ffmpeg_libraries())  # FFmpeg's five libraries (LGPL), placed beside the program
    from .bridges.documents.pillar import uses_documents as _uses_documents
    if _uses_documents(program.sentences):
        from .bridges.documents import linux_libraries as pdfium_libraries
        found += pdfium_libraries(program.sentences)  # PDFium (libpdfium.so), placed beside the program; CUPS
    if _uses_ai(program):
        from .bridges.torch.linux import asks_about_pictures, link_libraries as torch_libraries
        found += torch_libraries(asks_about_pictures(program.sentences))  # libalankar_torch.so, placed beside it
    from .bridges.design.pillar import shows_a_window as _shows_shape, uses_design as _makes_shapes
    if _makes_shapes(program.sentences):
        from .bridges.design.linux import link_libraries as occt_libraries
        found += occt_libraries()  # libalankar_design.so (and OpenCASCADE's libraries), placed beside the program
        if _shows_shape(program.sentences) and not draws_on_linux(program.sentences):
            from .bridges.games import linux_libraries as raylib_libraries
            found += raylib_libraries()  # raylib, built in, for the 3D window
    from .bridges.speech.pillar import uses_speech as _uses_speech
    if _uses_speech(program.sentences):
        from .bridges.speech import linux_libraries as speech_libraries
        found += speech_libraries(program.sentences)  # whisper.cpp's and ONNX Runtime's, placed beside the program
    return found


def linux_bridge_objects(program: Program) -> list[Path]:
    """The bridges a program for Linux needs built in: each pillar's own C and C++, built by Zig. (A pillar, or a
    part of one, that is still Windows only was refused before this: alankar/platforms.py.)"""
    found = []
    from .reader.tree import CreateWindow
    from .checker.bare_metal import _nodes
    if any(isinstance(node, CreateWindow) for node in _nodes(program.sentences, "linux")):
        from .bridges.linux import gtk_inputs
        found += gtk_inputs()  # windows, buttons, text boxes, labels, lists and menus, on GTK 4
    from .bridges.games.pillar import uses_games
    if uses_games(program.sentences):
        from .bridges.games import linux_inputs as games_inputs
        found += games_inputs()  # the games bridge (raylib itself: linux_bundled_libraries)
        from .bridges.media.pillar import uses_media
        if uses_media(program.sentences):
            from .bridges.media import linux_inputs as media_inputs
            found += media_inputs()  # the media bridge (FFmpeg's libraries: linux_bundled_libraries)
    from .bridges.science.pillar import uses_science
    if uses_science(program.sentences):
        from .bridges.science import linux_inputs as science_inputs
        found += science_inputs()  # algebra, calculus and astronomy (with Vallado's SGP4)
    from .bridges.music.pillar import uses_music
    from .bridges.signals.pillar import uses_signals
    if uses_music(program.sentences):
        from .bridges.music import linux_inputs as music_inputs
        found += music_inputs()  # notes, chords, tunes, rhythms, fades, and pitch and tempo heard
    from .bridges.json_reading.pillar import uses_json
    if uses_json(program.sentences):
        from .bridges.json_reading import linux_inputs as json_inputs
        found += json_inputs()  # reading JSON
    if uses_signals(program.sentences) or uses_music(program.sentences):  # (music's sounds are the signals pillar's)
        from .bridges.signals import linux_inputs as signals_inputs
        from .bridges.signals.pillar import identifies as _identifies
        from .bridges.signals.pillar import records as _records
        found += signals_inputs(_identifies(program.sentences), _records(program.sentences))  # sounds: WAV files,
        #           made-up sounds, frequencies and events (naming what is heard, and the microphone)
    from .bridges.speech.pillar import uses_speech as _uses_speech
    if _uses_speech(program.sentences):
        from .bridges.speech import linux_inputs as speech_inputs
        found += speech_inputs(program.sentences)  # commands; voices (eSpeak NG, speech-dispatcher), playing sounds
        #                                            (libpulse); hearing (whisper.cpp) and translating (ONNX Runtime)
    from .bridges.vision.pillar import uses_models as _sees, uses_vision
    if uses_vision(program.sentences):
        from .bridges.vision import linux_inputs as vision_inputs
        found += vision_inputs(_sees(program.sentences))  # pictures (stb_image), and the models that find faces,
        #                                                   things and text (ONNX Runtime)
    from .bridges.maps.pillar import needs_data as _needs_map_data, uses_maps as _maps
    if _maps(program.sentences):
        from .bridges.maps import linux_inputs as maps_inputs
        found += maps_inputs(_needs_map_data(program.sentences), program.sentences)  # places, distances, routes,
        #                                    GPX and GeoJSON, and maps drawn with cairo and shown in GTK 4's windows
    from .bridges.documents.pillar import uses_documents as _uses_documents
    if _uses_documents(program.sentences):
        from .bridges.documents import linux_inputs as documents_inputs
        found += documents_inputs(program.sentences)  # making PDFs (fontconfig, FreeType, HarfBuzz, gdk-pixbuf),
        #                                               and reading and printing them (PDFium, CUPS)
    from .bridges.robotics.pillar import uses_robotics
    if uses_robotics(program.sentences):
        from .bridges.robotics import linux_inputs as robotics_inputs
        from .bridges.robotics.pillar import shows_simulation as _shows_simulation
        found += robotics_inputs(_shows_simulation(program.sentences))  # a robot's core, and the simulator it is
        #                                                                  driven in (and shown in 3D, with raylib)
    from .bridges.healthcare.pillar import scans, uses_healthcare, uses_sample
    if uses_healthcare(program.sentences):
        from .bridges.healthcare import linux_inputs as health_inputs
        from .bridges.healthcare.pillar import draws as _health_draws
        found += health_inputs(scans(program.sentences), uses_sample(program.sentences),
                               _health_draws(program.sentences))  # heart signals, their beats and rhythms, CT
        #   scans, the sample scan's first download, and showing them or saving them as pictures (with raylib)
    from .bridges.security.pillar import uses_security
    if uses_security(program.sentences):
        from .bridges.security import linux_inputs as security_inputs
        found += security_inputs()  # encryption, signatures and stored passwords, through libsodium
    from .bridges.web.pillar import opens_live_connections, serves_a_website
    opens = opens_live_connections(program.sentences)
    if serves_a_website(program.sentences) or opens:
        from .bridges.web import linux_inputs as web_inputs
        found += web_inputs(internet=opens)  # the website's server and live connections, on POSIX sockets
    from .bridges.cloud.pillar import uses_cloud
    if uses_cloud(program.sentences):
        from .bridges.cloud import linux_inputs as cloud_inputs
        found += cloud_inputs()  # files in S3, functions in Lambda (over the HTTPS client, signed with Mbed TLS)
    from .bridges.internet import uses_internet
    if uses_internet(program.sentences):
        from .bridges.internet import linux_inputs as internet_inputs
        found += internet_inputs()  # Alankar's own HTTPS client, on Mbed TLS
    from .bridges.database import keeps_records
    if keeps_records(program.sentences):
        from .bridges.database import linux_inputs as database_inputs
        found += database_inputs()  # where 'remember' keeps records: a file, or SQLite built in
        from .bridges.healthcare.records import seals_records
        if seals_records(program.sentences):
            from .bridges.security import sealed_linux_inputs
            found += sealed_linux_inputs(uses_security(program.sentences))  # records kept encrypted
    from .bridges.system.pillar import uses_system as _reads_the_computer
    if _reads_the_computer(program.sentences):
        from .bridges.system import linux_inputs as system_inputs
        found += system_inputs()  # readings of the computer, from /proc and /sys (and NVIDIA's library, if any)
    from .bridges.automation.pillar import uses_automation as _automates, works_other_programs as _other_programs
    if _automates(program.sentences):
        from .bridges.automation import linux_inputs as automation_inputs
        found += automation_inputs(_other_programs(program.sentences))  # planned changes to files (the Trash), and
        #                                                    other programs through AT-SPI (and X11's XTest, for keys)
    from .bridges import python as _python
    if _python.uses_python(program.sentences):
        found.append(_python.linux_glue_object())  # Python functions: libpython3, loaded when first needed
    from .bridges.scheduling.pillar import notifies as _notifies, reads_calendars as _reads, uses_scheduling
    if uses_scheduling(program.sentences):
        from .bridges.scheduling import linux_inputs as scheduling_inputs
        found += scheduling_inputs(_notifies(program.sentences), _reads(program.sentences))  # schedules (systemd
        #                user timers), notifications (D-Bus), calendars (with ICU for time zones)
    if _uses_ai(program):
        from .bridges.torch.linux import asks_about_pictures, picture_inputs
        if asks_about_pictures(program.sentences):
            found += picture_inputs()  # pictures for networks (stb_image), lent to libalankar_torch.so
    from .bridges.design.pillar import shows_a_window as _shows_shape
    if _shows_shape(program.sentences):
        from .bridges.design.linux import view_inputs
        found += view_inputs()  # the 3D window a shape is shown in (raylib: linux_bundled_libraries)
    return found


def place_linux_files(program: Program, exe: Path, path: Path | None = None) -> None:
    """What a program for Linux needs next to it, as on Windows (see _build)."""
    from .bridges.media.pillar import uses_media as _uses_media
    if _uses_media(program.sentences):
        from .bridges.media import place_linux_libraries as place_ffmpeg
        place_ffmpeg(exe)  # FFmpeg's five libraries (LGPL, shared) and its licence, next to the program
    from .bridges.cloud.pillar import functions as _cloud_functions
    if made := _cloud_functions(program.sentences):
        from .bridges.cloud import place_functions
        place_functions(exe, made, path)  # each cloud function's package (its program, for WebAssembly), beside it
    from .bridges.maps.pillar import needs_data as _needs_map_data, uses_maps as _maps
    if _maps(program.sentences):
        from .bridges.maps import place_files as place_map_data
        place_map_data(exe, _needs_map_data(program.sentences))  # the folder map-data (places, roads, outlines)
    from .bridges.documents.pillar import reads as _reads_pdfs
    if _reads_pdfs(program.sentences):
        from .bridges.documents import place_linux_files as place_pdfium
        place_pdfium(exe)  # libpdfium.so, and the folder pdfium-licences (every licence that goes with it)
    from .bridges.healthcare.pillar import uses_healthcare
    if uses_healthcare(program.sentences):
        from .bridges.healthcare import place_notices
        place_notices(program, exe)  # the licences of the data it reads, beside it
    from .bridges.vision.pillar import uses_models as _sees
    if _sees(program.sentences):
        from .bridges.vision import place_linux_files as place_vision_models
        place_vision_models(exe)  # libonnxruntime.so.1, and the folder vision-models (the models and their notices)
    from .bridges.signals.pillar import identifies as _identifies
    if _identifies(program.sentences):
        from .bridges.signals import place_linux_files as place_sound_model
        place_sound_model(exe)  # libonnxruntime.so.1, and the folder sound-model (the model, its labels, notices)
    from .bridges.speech.pillar import hears as _hears, translates as _translates
    if _hears(program.sentences) or _translates(program.sentences):
        from .bridges.speech import place_linux_files as place_speech
        place_speech(exe, _hears(program.sentences), _translates(program.sentences))  # whisper.cpp's libraries,
        #              libonnxruntime.so.1, and the folder speech-models (Whisper, the translators, their notices)
    from .bridges.database import keeps_records as _keeps_records
    if _keeps_records(program.sentences):
        from .bridges.database import place_linux_files as place_postgres_helper
        place_postgres_helper(exe)  # alankar-postgres, through which it keeps records in PostgreSQL (with libpq)
    if _uses_ai(program):
        from .bridges.torch.linux import place_libraries as place_libtorch
        place_libtorch(exe)  # libalankar_torch.so and only the LibTorch libraries it needs, next to the program
    from .bridges.design.pillar import uses_design as _makes_shapes
    if _makes_shapes(program.sentences):
        from .bridges.design.linux import place_libraries as place_occt
        place_occt(exe)  # libalankar_design.so, the OpenCASCADE libraries it needs and their licence


def bridge_objects(program: Program) -> list[Path]:
    """The bridges' glue a program needs built in (only the ones it uses)."""
    from .bridges import python
    found = [python.glue_object()] if python.uses_python(program.sentences) else []
    if _uses_ai(program):
        from .bridges.torch import bridge_library
        found.append(bridge_library().with_suffix(".lib"))
    from .bridges.games.pillar import uses_games
    if uses_games(program.sentences):
        from .bridges.games import link_inputs
        found += link_inputs()  # the games bridge and raylib, built in: a game is one .exe
        from .bridges.media.pillar import uses_media
        if uses_media(program.sentences):
            from .bridges.media import link_inputs as media_inputs
            found += media_inputs()  # the media bridge, and FFmpeg's import libraries
    from .bridges.web.pillar import opens_live_connections, serves_a_website
    if serves_a_website(program.sentences) or opens_live_connections(program.sentences):
        from .bridges.web import link_inputs as web_inputs
        found += web_inputs()  # the website's bridge, and Windows' sockets
    from .bridges.science.pillar import uses_science
    if uses_science(program.sentences):
        from .bridges.science import link_inputs as science_inputs
        found += science_inputs()  # algebra, calculus and astronomy (with Vallado's SGP4)
    from .bridges.security.pillar import uses_security
    if uses_security(program.sentences):
        from .bridges.security import link_inputs as security_inputs
        found += security_inputs()  # encryption, signatures and stored passwords, through libsodium
    from .bridges.cloud.pillar import uses_cloud
    if uses_cloud(program.sentences):
        from .bridges.cloud import link_inputs as cloud_inputs
        found += cloud_inputs()  # files in S3, functions in Lambda (Windows' own WinHTTP and CNG)
    from .bridges.maps.pillar import needs_data as needs_map_data, uses_maps
    if uses_maps(program.sentences):
        from .bridges.maps import link_inputs as maps_inputs
        found += maps_inputs(needs_map_data(program.sentences))  # places, distances, routes, GPX and GeoJSON, and maps (Windows' own drawing)
    from .bridges.signals.pillar import uses_signals
    from .bridges.music.pillar import uses_music
    if uses_music(program.sentences):
        from .bridges.music import link_inputs as music_inputs
        found += music_inputs()  # notes, chords, tunes, rhythms, fades, and pitch and tempo heard (Alankar's own C)
    from .bridges.json_reading.pillar import uses_json
    if uses_json(program.sentences):
        from .bridges.json_reading import link_inputs as json_inputs
        found += json_inputs()  # reading JSON (Alankar's own C)
    if uses_signals(program.sentences) or uses_music(program.sentences):  # (music's sounds are the signals pillar's)
        from .bridges.signals import link_inputs as signals_inputs
        from .bridges.signals.pillar import identifies
        found += signals_inputs(identifies(program.sentences))  # sounds: the microphone, WAV files, frequencies,
        #                                                         events, and naming what is heard (ONNX Runtime)
    from .bridges.healthcare.pillar import draws as health_draws, scans as health_scans, uses_healthcare
    if uses_healthcare(program.sentences):
        from .bridges.healthcare import link_inputs as health_inputs
        found += health_inputs(health_draws(program.sentences), health_scans(program.sentences))  # heart signals and their beats (and raylib, to
        #                                                           show them or save pictures)
    from .bridges.vision.pillar import uses_models, uses_vision
    if uses_vision(program.sentences):
        from .bridges.vision import link_inputs as vision_inputs
        found += vision_inputs(uses_models(program.sentences))  # pictures (stb_image), and the models that find
        #                                                         faces, things and text (ONNX Runtime)
    from .bridges.automation.pillar import uses_automation
    if uses_automation(program.sentences):
        from .bridges.automation import link_inputs as automation_inputs
        found += automation_inputs()  # planned changes to files, and other programs (Windows' UI Automation)
    from .bridges.scheduling.pillar import uses_scheduling
    if uses_scheduling(program.sentences):
        from .bridges.scheduling import link_inputs as scheduling_inputs
        found += scheduling_inputs()  # schedules, notifications, Task Scheduler, calendars (ICU, from Windows)
    from .bridges.documents.pillar import reads as reads_pdfs, uses_documents
    if uses_documents(program.sentences):
        from .bridges.documents import link_inputs as documents_inputs
        found += documents_inputs(reads_pdfs(program.sentences))  # making PDFs (Windows' fonts and pictures), and
        #                                                           reading and printing them (PDFium)
    from .bridges.speech.pillar import hears, translates, uses_speech
    if uses_speech(program.sentences):
        from .bridges.speech import link_inputs as speech_inputs
        found += speech_inputs(hears(program.sentences), translates(program.sentences))  # Windows' voices, and
        #                                                       whisper.cpp and Opus-MT (ONNX Runtime) where used
    from .bridges.robotics.pillar import shows_simulation, uses_robotics
    if uses_robotics(program.sentences):
        from .bridges.robotics import link_inputs as robotics_inputs
        found += robotics_inputs(shows_simulation(program.sentences))  # the robot's core and its simulator (and
        #                                                                 raylib, to show it in 3D)
    from .bridges.system.pillar import uses_system
    if uses_system(program.sentences):
        from .bridges.system import link_inputs as system_inputs
        found += system_inputs()  # readings of the computer, through Windows' own functions
    from .bridges.design.pillar import shows_a_window, uses_design
    if uses_design(program.sentences):
        from .bridges.design import link_inputs as design_inputs
        found += design_inputs(shows_a_window(program.sentences), uses_games(program.sentences))
    from .bridges.database import keeps_records
    if keeps_records(program.sentences):
        from .bridges.database import link_inputs as database_inputs
        found += database_inputs()  # where 'remember' keeps records: a file, SQLite or PostgreSQL
        from .bridges.healthcare.records import seals_records
        if seals_records(program.sentences):
            from .bridges.security import sealed_inputs
            found += sealed_inputs(uses_security(program.sentences))  # patients' records, kept encrypted
    return found


def _uses_ai(program: Program) -> bool:
    from .bridges.torch.pillar import uses_ai
    return uses_ai(program.sentences)


def bridge_notes(program: Program) -> list[AlankarError]:
    """Notes that aren't mistakes: each line that uses Python runs at Python speed."""
    from .bridges import python
    from .bridges.healthcare.records import unencrypted_warning
    return python.notes_for(program.sentences) + unencrypted_warning(program.sentences)
