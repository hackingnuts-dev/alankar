"""The speech and language pillar's bridge: hearing what was said, translating between English and Hindi, reading
text aloud, and understanding simple commands.

    speech_common.c     what the others share, and matching what was said to a list of commands (Windows only)
    speech_voice.c      reading aloud with Windows' own voices, through SAPI (Windows only)
    speech_devices.c    the microphone's name, through Windows' Core Audio (Windows only)
    speech_hear.c       hearing, with whisper.cpp and OpenAI's Whisper ('alankar install speech' builds and gets them;
                        pinned in alankar/toolchain/speech.toml)
    speech_translate.c  translating, with Opus-MT run by ONNX Runtime (the same install)

A program that hears speech is linked with whisper.cpp's import library; when it is built, whisper.dll and ggml's
DLLs (the processor's, one for each generation of x86 processor, and Vulkan's for the graphics card where it was
built) are put next to it with the C++ runtime they need, and the folder speech-models with whisper.bin. A program
that translates gets onnxruntime.dll and the translators in speech-models too. Everything goes with the program
wherever it is copied (as hard links where the disk allows: no copying).

On Linux (built by Zig; see linux_inputs):
    speech_common.c, speech_hear.c, speech_translate.c   the same files, with Linux's few differences in them
    speech_voice_linux.c   reading aloud: eSpeak NG (its program, espeak-ng) makes the speech, and speech-dispatcher
                           (the desktop's speech service, libspeechd) reads aloud when it has a voice for the language
    speech_sound_linux.c   playing sounds and the microphone's name, through the sound server (libpulse: PulseAudio,
                           PipeWire or WSLg)
A program that reads aloud or plays a sound is linked with those of Linux's own libraries, and so with glibc. One that
hears gets whisper.cpp's shared libraries beside it (libwhisper.so.1, libggml.so.1, libggml-base.so.1 and
libggml-cpu-*.so, built for the processor by 'alankar install speech' on Linux), and one that translates
libonnxruntime.so.1; speech-models is the same folder as on Windows.
"""

from __future__ import annotations

from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
COMMON = HERE / "speech_common.c"
VOICE = HERE / "speech_voice.c"
DEVICES = HERE / "speech_devices.c"
HEAR = HERE / "speech_hear.c"
TRANSLATE = HERE / "speech_translate.c"
VOICE_LINUX = HERE / "speech_voice_linux.c"
SOUND_LINUX = HERE / "speech_sound_linux.c"
HEADER = HERE / "speech.h"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise"]
SYSTEM_LIBRARIES = ["ole32.lib", "sapi.lib", "winmm.lib"]
MODEL_FOLDER = "speech-models"
TRANSLATORS = ("english-hindi", "hindi-english")
TRANSLATOR_FILES = ("encoder.onnx", "decoder.onnx", "tokenizer.json", "config.json", "translator.toml", "README.md",
                    "LICENSE.txt")


class SpeechMissing(BuildError):
    pillar = "speech"   # (what 'alankar install' gets it with: offered when a program needs it)


def _compile(source: Path, include: list[Path] = (), extra: str = "") -> Path:
    from ..build import compile_once
    return compile_once(source, [*FLAGS, f"/I{HERE}", *(f"/I{folder}" for folder in include)],
                        fingerprint_extra=HEADER.read_text(encoding="utf-8") + extra)


def common_object() -> Path:
    return _compile(COMMON)


def voice_object() -> Path:
    return _compile(VOICE)


def devices_object() -> Path:
    return _compile(DEVICES)


def _installed() -> Path:
    from ...tools.install import speech_folder, speech_installed
    if not speech_installed():
        raise SpeechMissing("This program hears speech or translates, with whisper.cpp, OpenAI's Whisper and "
                            "Opus-MT, which aren't installed yet. Run 'alankar install speech' (it says how big the "
                            "download is and asks first; 'alankar install speech --small' gets smaller models for "
                            "slower computers, whose Hindi is weaker). Reading text aloud needs nothing installed.")
    return speech_folder()


def bridge_object() -> Path:
    """speech_hear.obj, built (once) against whisper.cpp's headers (and speech_translate.obj, against ONNX
    Runtime's): what 'alankar install speech' checks at its end (on Linux, the same two built for Linux)."""
    from ...platforms import on_linux
    if on_linux():
        from ..linux import for_glibc
        with for_glibc():
            return _linux_model_inputs(True, True)[0]
    translate_object()
    return hear_object()


def hear_object() -> Path:
    whisper = _installed() / "whisper"
    return _compile(HEAR, [whisper / "include"], (whisper / "include" / "whisper.h").read_text(encoding="utf-8"))


def translate_object() -> Path:
    from ...tools.install import onnxruntime_folder
    _installed()
    ort = onnxruntime_folder()
    return _compile(TRANSLATE, [ort / "include"],
                    (ort / "include" / "onnxruntime_c_api.h").read_text(encoding="utf-8", errors="replace"))


def link_inputs(hears: bool = False, translates: bool = False) -> list:
    """What a program that uses the pillar is linked with."""
    found = [common_object(), voice_object(), devices_object(), *SYSTEM_LIBRARIES]
    if hears:
        lib = _installed() / "whisper" / "lib"
        found += [hear_object(), lib / "whisper.lib", lib / "ggml.lib", lib / "ggml-base.lib"]
    if translates:
        from ...tools.install import onnxruntime_folder
        found += [translate_object(), onnxruntime_folder() / "lib" / "onnxruntime.lib"]
    return found


def whisper_libraries() -> list[Path]:
    """whisper.dll, ggml's backends (each loaded when the program starts, so each is named), and exactly the DLLs
    they need: ggml's own and Microsoft's C++ runtime."""
    from ..design import runtime_folder
    from ..pe import needed
    whisper = _installed() / "whisper"
    folders = [whisper] + ([runtime] if (runtime := runtime_folder()) is not None else [])
    found: dict[str, Path] = {}
    for dll in [whisper / "whisper.dll", *sorted(whisper.glob("ggml-cpu-*.dll")), *whisper.glob("ggml-vulkan.dll")]:
        for library in needed(dll, folders):
            found.setdefault(library.name.lower(), library)
    return list(found.values())


def place_files(exe: Path, hears: bool, translates: bool) -> list[Path]:
    """Next to the program: whisper.cpp's DLLs (if it hears) and onnxruntime.dll (if it translates); and the folder
    speech-models with Whisper, the translators and every notice that goes with them."""
    from ..signals import _place
    from ...tools.install import onnxruntime_folder
    speech = _installed()
    placed = []
    folder = exe.parent / MODEL_FOLDER
    folder.mkdir(exist_ok=True)
    placed.append(_place(speech / "NOTICE.txt", folder / "NOTICE.txt"))
    if hears:
        for library in whisper_libraries():
            placed.append(_place(library, exe.parent / library.name))
        placed.append(_place(speech / "whisper.bin", folder / "whisper.bin"))
        placed.append(_place(speech / "WHISPER-LICENSE.txt", folder / "WHISPER-LICENSE.txt"))
        placed.append(_place(speech / "vad.bin", folder / "vad.bin"))
        placed.append(_place(speech / "VAD-LICENSE.txt", folder / "VAD-LICENSE.txt"))
        placed.append(_place(speech / "whisper" / "LICENSE", folder / "WHISPER-CPP-LICENSE.txt"))
    if translates:
        ort = onnxruntime_folder()
        placed.append(_place(ort / "bin" / "onnxruntime.dll", exe.parent / "onnxruntime.dll"))
        placed.append(_place(ort / "LICENSE", folder / "ONNXRUNTIME-LICENSE.txt"))
        placed.append(_place(ort / "ThirdPartyNotices.txt", folder / "ONNXRUNTIME-ThirdPartyNotices.txt"))
        for name in TRANSLATORS:
            (folder / name).mkdir(exist_ok=True)
            for file in TRANSLATOR_FILES:
                placed.append(_place(speech / name / file, folder / name / file))
    return placed


# --- Linux ------------------------------------------------------------------------------------------------------

LINUX_VOICES = ["speech-dispatcher", "libpulse-simple", "libpulse"]  # (pkg-config's names: alankar/bridges/linux)
LINUX_SOUND = ["libpulse-simple", "libpulse"]
WHISPER_LINUX_LIBRARIES = ("libwhisper.so.1", "libggml.so.1", "libggml-base.so.1")
SYSTEM_HEADERS = ["-idirafter", "/usr/include"]  # (libpulse's and libspeechd's headers: after Zig's glibc's)


def linux_needs(sentences) -> dict[str, list[str]]:
    """Linux's own libraries a program that uses the pillar needs (pkg-config's names), by what for: a voice needs
    speech-dispatcher and the sound server, playing a sound the sound server; hearing and translating need none, but
    whisper.cpp's and ONNX Runtime's libraries are built for glibc, so the program is too."""
    from .pillar import hears, plays, speaks, translates
    needs: dict[str, list[str]] = {}
    if speaks(sentences):
        needs["reading aloud (speech-dispatcher, and PulseAudio or PipeWire)"] = LINUX_VOICES
    elif plays(sentences):
        needs["playing sounds (PulseAudio or PipeWire)"] = LINUX_SOUND
    if hears(sentences) or translates(sentences):
        needs["hearing and translating speech (whisper.cpp and ONNX Runtime)"] = []
    return needs


def _whisper_linux() -> Path:
    return _installed() / "whisper"


def _linux_model_inputs(hears: bool, translates: bool) -> list[Path]:
    """speech_hear.c built against whisper.cpp's headers, and speech_translate.c against ONNX Runtime's, for Linux."""
    from ..linux import compile_bridge
    found = []
    if hears:
        include = _whisper_linux() / "include"
        found.append(compile_bridge(HEAR, flags=[f"-I{HERE}", f"-I{include}"],
                                    parts=[HEADER, include / "whisper.h", include / "ggml-backend.h"]))
    if translates:
        from ...tools.install import onnxruntime_linux_folder
        _installed()
        include = onnxruntime_linux_folder() / "include"
        found.append(compile_bridge(TRANSLATE, flags=[f"-I{HERE}", f"-I{include}"],
                                    parts=[HEADER, include / "onnxruntime_c_api.h"]))
    return found


def linux_inputs(sentences) -> list[Path]:
    """The pillar's bridge built for Linux by Zig: what every program that uses it has (understanding commands), and
    the parts it uses: a voice (speech_voice_linux.c), the sound server (speech_sound_linux.c), hearing and
    translating."""
    from ..linux import compile_bridge
    from .pillar import hears, plays, speaks, translates
    found = [compile_bridge(COMMON, flags=[f"-I{HERE}"], parts=[HEADER])]
    if speaks(sentences):
        found.append(linux_voice_object())
    if speaks(sentences) or plays(sentences):
        found.append(linux_sound_object())
    return found + _linux_model_inputs(hears(sentences), translates(sentences))


def linux_voice_object() -> Path:
    from ..linux import compile_bridge
    return compile_bridge(VOICE_LINUX, flags=[f"-I{HERE}", *SYSTEM_HEADERS], parts=[HEADER], modules=LINUX_VOICES,
                          what="reading aloud (speech-dispatcher, and PulseAudio or PipeWire)")


def linux_sound_object() -> Path:
    from ..linux import compile_bridge
    return compile_bridge(SOUND_LINUX, flags=[f"-I{HERE}", *SYSTEM_HEADERS], parts=[HEADER], modules=LINUX_SOUND,
                          what="playing sounds (PulseAudio or PipeWire)")


def linux_libraries(sentences) -> list[str]:
    """whisper.cpp's and ONNX Runtime's shared libraries, by their paths (each is found beside the program when it
    runs, by its own name: libwhisper.so.1, ..., libonnxruntime.so.1)."""
    from .pillar import hears, translates
    found = []
    if hears(sentences):
        found += [str(_whisper_linux() / name) for name in WHISPER_LINUX_LIBRARIES]
    if translates(sentences):
        from ...tools.install import ONNXRUNTIME_LINUX_SONAME, onnxruntime_linux_folder
        _installed()
        found.append(str(onnxruntime_linux_folder() / "lib" / ONNXRUNTIME_LINUX_SONAME))
    return found


def place_linux_files(exe: Path, hears: bool, translates: bool) -> list[Path]:
    """As place_files, for Linux: whisper.cpp's shared libraries (and ggml's processor backends, which it loads
    from beside the program) or libonnxruntime.so.1 next to it, and the folder speech-models."""
    from ..signals import _place
    from ...tools.install import ONNXRUNTIME_LINUX_SONAME, onnxruntime_linux_folder
    speech = _installed()
    placed = []
    folder = exe.parent / MODEL_FOLDER
    folder.mkdir(exist_ok=True)
    placed.append(_place(speech / "NOTICE.txt", folder / "NOTICE.txt"))
    if hears:
        whisper = speech / "whisper"
        for library in [*(whisper / name for name in WHISPER_LINUX_LIBRARIES),
                        *sorted(whisper.glob("libggml-cpu-*.so"))]:
            placed.append(_place(library, exe.parent / library.name))
        placed.append(_place(speech / "whisper.bin", folder / "whisper.bin"))
        placed.append(_place(speech / "WHISPER-LICENSE.txt", folder / "WHISPER-LICENSE.txt"))
        placed.append(_place(speech / "vad.bin", folder / "vad.bin"))
        placed.append(_place(speech / "VAD-LICENSE.txt", folder / "VAD-LICENSE.txt"))
        placed.append(_place(whisper / "LICENSE", folder / "WHISPER-CPP-LICENSE.txt"))
    if translates:
        ort = onnxruntime_linux_folder()
        placed.append(_place(ort / "lib" / ONNXRUNTIME_LINUX_SONAME, exe.parent / ONNXRUNTIME_LINUX_SONAME))
        placed.append(_place(ort / "LICENSE", folder / "ONNXRUNTIME-LICENSE.txt"))
        placed.append(_place(ort / "ThirdPartyNotices.txt", folder / "ONNXRUNTIME-ThirdPartyNotices.txt"))
        for name in TRANSLATORS:
            (folder / name).mkdir(exist_ok=True)
            for file in TRANSLATOR_FILES:
                placed.append(_place(speech / name / file, folder / name / file))
    return placed
