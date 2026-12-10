"""The images and vision pillar's bridge: pictures read, changed and saved, and trained models that find faces,
things and text in them.

    vision_bridge.c   pictures: built once into vision_bridge.obj against stb_image, stb_image_resize2 and
                      stb_image_write from raylib's source folder ('alankar install games'), compiled in privately
    vision_models.c   faces, things and text, through ONNX Runtime and the OpenCV Zoo's models ('alankar install
                      vision' gets them; pinned in alankar/toolchain/vision.toml)

A program that finds faces, things or text is linked with ONNX Runtime's import library; when it is built,
onnxruntime.dll is put next to it, and the folder vision-models with the four models, their licences, the text
reader's characters, a NOTICE and ONNX Runtime's licence (as hard links where the disk allows: no copying). The
folder goes with the program wherever it is copied.

On Linux both are built by Zig (linux_inputs). A program that only works with pictures stays one static file; one
that finds faces, things or text is linked with glibc and ONNX Runtime for Linux (libonnxruntime.so.1, from the
same pinned package: 'alankar install vision' unpacks it), which is put next to it with the same folder.
"""

from __future__ import annotations

from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "vision_bridge.c"
MODELS = HERE / "vision_models.c"
HEADER = HERE / "vision.h"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise"]
MODEL_FOLDER = "vision-models"
MODEL_FILES = ("faces.onnx", "things.onnx", "text.onnx", "reading.onnx", "characters.txt", "NOTICE.txt",
               "faces-LICENSE.txt", "things-LICENSE.txt", "text-LICENSE.txt", "reading-LICENSE.txt")


class VisionModelsMissing(BuildError):
    pillar = "vision"   # (what 'alankar install' gets it with: offered when a program needs it)


def _stb() -> Path:
    """raylib's external folder, where stb_image and its companions are."""
    from ..games import raylib_source, RaylibMissing
    try:
        return raylib_source() / "external"
    except RaylibMissing:
        raise RaylibMissing("This program works with pictures, which are read and written with the stb_image files "
                            "that come with raylib, and raylib isn't installed yet. Run 'alankar install games' (it "
                            "says how big the download is and asks first).") from None


def bridge_object() -> Path:
    """vision_bridge.obj, built (once) from vision_bridge.c."""
    from ..build import compile_once
    stb = _stb()
    return compile_once(BRIDGE, [*FLAGS, f"/I{stb}", f"/I{HERE}"],
                        fingerprint_extra=HEADER.read_text(encoding="utf-8") + "".join(
                            (stb / name).read_text(encoding="utf-8", errors="replace")[:4000]
                            for name in ("stb_image.h", "stb_image_write.h", "stb_image_resize2.h")))


def _installed() -> tuple[Path, Path]:
    from ...platforms import on_linux
    from ...tools.install import onnxruntime_folder, onnxruntime_linux_folder, vision_folder, vision_installed
    if not vision_installed():
        raise VisionModelsMissing("This program finds faces, things or text in pictures, with trained models run by "
                                  "ONNX Runtime, which aren't installed yet. Run 'alankar install vision' (it says "
                                  "how big the download is and asks first; 'alankar install vision --small' gets "
                                  "smaller ones for slower computers).")
    return onnxruntime_linux_folder() if on_linux() else onnxruntime_folder(), vision_folder()


def models_object() -> Path:
    """vision_models.obj, built (once) from vision_models.c against ONNX Runtime's headers (on Linux: the object
    built for Linux, linked with glibc)."""
    from ..build import compile_once
    from ...platforms import on_linux
    if on_linux():
        from ..linux import for_glibc
        with for_glibc():
            return _linux_models_object()
    ort, _ = _installed()
    return compile_once(MODELS, [*FLAGS, f"/I{ort / 'include'}", f"/I{HERE}"],
                        fingerprint_extra=HEADER.read_text(encoding="utf-8") + (
                            ort / "include" / "onnxruntime_c_api.h").read_text(encoding="utf-8", errors="replace"))


def link_inputs(models: bool = False) -> list:
    """What a program that uses the pillar is linked with."""
    found = [bridge_object()]
    if models:
        ort, _ = _installed()
        found += [models_object(), ort / "lib" / "onnxruntime.lib"]
    return found


LINUX = Path(__file__).parents[1] / "linux"


def linux_inputs(models: bool = False) -> list:
    """vision_bridge.c built for Linux by Zig (pictures: a program that only reads, changes and saves them stays one
    static file), and vision_models.c too for one that finds faces, things or text (built for glibc, as such a
    program is linked with ONNX Runtime's libonnxruntime.so.1: see linux_libraries)."""
    from ..linux import compile_bridge
    stb = _stb()
    found = [compile_bridge(BRIDGE, flags=[f"-I{stb}", f"-I{HERE}", f"-I{LINUX}"],
                            parts=[HEADER, LINUX / "windows_files.h",
                                   *(stb / name for name in ("stb_image.h", "stb_image_write.h",
                                                             "stb_image_resize2.h"))])]
    if models:
        found.append(_linux_models_object())
    return found


def _linux_models_object() -> Path:
    from ..linux import compile_bridge
    ort, _ = _installed()
    return compile_bridge(MODELS, flags=[f"-I{ort / 'include'}", f"-I{HERE}", f"-I{LINUX}"],
                          parts=[HEADER, LINUX / "windows_files.h", ort / "include" / "onnxruntime_c_api.h"])


def linux_libraries() -> list[str]:
    """The linker's settings for ONNX Runtime for Linux (a program that finds faces, things or text)."""
    ort, _ = _installed()
    return [f"-L{ort / 'lib'}", "-lonnxruntime"]


def place_linux_files(exe: Path) -> list[Path]:
    """libonnxruntime.so.1 next to the program for Linux (it looks beside itself: $ORIGIN), and the folder
    vision-models, as on Windows."""
    from ..signals import _place
    from ...tools.install import ONNXRUNTIME_LINUX_SONAME
    ort, models = _installed()
    placed = [_place(ort / "lib" / ONNXRUNTIME_LINUX_SONAME, exe.parent / ONNXRUNTIME_LINUX_SONAME)]
    folder = exe.parent / MODEL_FOLDER
    folder.mkdir(exist_ok=True)
    for name in MODEL_FILES:
        placed.append(_place(models / name, folder / name))
    placed.append(_place(ort / "LICENSE", folder / "ONNXRUNTIME-LICENSE.txt"))
    placed.append(_place(ort / "ThirdPartyNotices.txt", folder / "ONNXRUNTIME-ThirdPartyNotices.txt"))
    return placed


def place_files(exe: Path) -> list[Path]:
    """onnxruntime.dll next to the program, and the folder vision-models with the models and every notice that goes
    with them."""
    from ..signals import _place
    ort, models = _installed()
    placed = [_place(ort / "bin" / "onnxruntime.dll", exe.parent / "onnxruntime.dll")]
    folder = exe.parent / MODEL_FOLDER
    folder.mkdir(exist_ok=True)
    for name in MODEL_FILES:
        placed.append(_place(models / name, folder / name))
    placed.append(_place(ort / "LICENSE", folder / "ONNXRUNTIME-LICENSE.txt"))
    placed.append(_place(ort / "ThirdPartyNotices.txt", folder / "ONNXRUNTIME-ThirdPartyNotices.txt"))
    return placed
