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
HEADER = HERE / "speech.h"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise"]
SYSTEM_LIBRARIES = ["ole32.lib", "sapi.lib", "winmm.lib"]
MODEL_FOLDER = "speech-models"
TRANSLATORS = ("english-hindi", "hindi-english")
TRANSLATOR_FILES = ("encoder.onnx", "decoder.onnx", "tokenizer.json", "config.json", "translator.toml", "README.md",
                    "LICENSE.txt")


class SpeechMissing(BuildError):
    pass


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
    Runtime's): what 'alankar install speech' checks at its end."""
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
