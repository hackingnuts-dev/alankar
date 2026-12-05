"""The signals pillar's bridge: sounds from the microphone and from WAV files, sounds made up for tests, their
frequencies and their events, and what is heard in them.

    signals_bridge.c     the bridge itself, built once into signals_bridge.obj; it needs only Windows (winmm.dll
                         and WASAPI, for the microphone), so it is ready without installing anything
    signals_classify.c   naming what is heard, through ONNX Runtime and the BirdNET+ V3.0 model ('alankar install
                         signals' gets both; pinned in alankar/toolchain/signals.toml)

A program that names what it hears is linked with ONNX Runtime's import library; when it is built, onnxruntime.dll
is put next to it, and the folder sound-model with the model, its labels, its licence, the BirdNET team's
acceptable-use guidance, a NOTICE crediting it ("Powered by BirdNET") and ONNX Runtime's licence (as hard links
where the disk allows: no copying). The folder goes with the program wherever it is copied.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "signals_bridge.c"
CLASSIFY = HERE / "signals_classify.c"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise"]
SYSTEM_LIBRARIES = ["winmm.lib", "ole32.lib"]
MODEL_FOLDER = "sound-model"


class SoundModelMissing(BuildError):
    pass


def bridge_object() -> Path:
    """signals_bridge.obj, built (once) from signals_bridge.c."""
    from ..build import compile_once
    return compile_once(BRIDGE, FLAGS)


def _installed() -> tuple[Path, Path]:
    from ...tools.install import onnxruntime_folder, signals_installed, sound_model_folder
    if not signals_installed():
        raise SoundModelMissing("This program names what it hears, with a trained sound model run by ONNX Runtime, "
                                "which isn't installed yet. Run 'alankar install signals' (it says how big the "
                                "download is and asks first).")
    return onnxruntime_folder(), sound_model_folder()


def classify_object() -> Path:
    """signals_classify.obj, built (once) from signals_classify.c against ONNX Runtime's headers."""
    from ..build import compile_once
    ort, _ = _installed()
    return compile_once(CLASSIFY, [*FLAGS, f"/I{ort / 'include'}"],
                        fingerprint_extra=(ort / "include" / "onnxruntime_c_api.h").read_text(encoding="utf-8",
                                                                                            errors="replace"))


def link_inputs(classifies: bool = False) -> list:
    """What a program that uses the pillar is linked with."""
    found = [bridge_object(), *SYSTEM_LIBRARIES]
    if classifies:
        ort, _ = _installed()
        found += [classify_object(), ort / "lib" / "onnxruntime.lib"]
    return found


def linux_inputs() -> list:
    """signals_bridge.c built for Linux by Zig: everything but the microphone and naming what is heard, which are
    still Windows only (alankar/platforms.py)."""
    from ..linux import compile_bridge
    return [compile_bridge(BRIDGE)]


def _place(source: Path, there: Path) -> Path:
    """One file at there: a hard link where the disk allows it, otherwise a copy; one already there and the same
    size is left alone."""
    if there.exists():
        if there.stat().st_size == source.stat().st_size:
            return there
        there.unlink()
    try:
        os.link(source, there)
    except OSError:
        shutil.copy2(source, there)
    return there


def place_files(exe: Path) -> list[Path]:
    """onnxruntime.dll next to the program, and the folder sound-model with the model, its labels and every notice
    that goes with them."""
    ort, model = _installed()
    placed = [_place(ort / "bin" / "onnxruntime.dll", exe.parent / "onnxruntime.dll")]
    folder = exe.parent / MODEL_FOLDER
    folder.mkdir(exist_ok=True)
    for name in ("model.onnx", "labels.txt", "MODEL_LICENSE.txt", "ACCEPTABLE_USE.txt", "NOTICE.txt"):
        placed.append(_place(model / name, folder / name))
    placed.append(_place(ort / "LICENSE", folder / "ONNXRUNTIME-LICENSE.txt"))
    placed.append(_place(ort / "ThirdPartyNotices.txt", folder / "ONNXRUNTIME-ThirdPartyNotices.txt"))
    return placed
