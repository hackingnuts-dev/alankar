"""The AI pillar's bridge to LibTorch, PyTorch's C++ core: no Python anywhere.

    torch_bridge.cpp   the bridge itself, built once into alankar_torch.dll: networks, data sets, training,
                       saving and loading, and asking a network about a picture, each as a plain C function
    gpu_check.cpp      the check 'alankar install ai' runs on the graphics card

A program that uses a network links with alankar_torch.lib, and 'alankar build' puts alankar_torch.dll next to
the .exe, with only the LibTorch libraries it needs (see libraries_needed).

On Linux the bridge is libalankar_torch.so, built against LibTorch for Linux (for the processor, for now), with
torch_pictures.c reading pictures: see linux.py.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "torch_bridge.cpp"

# LibTorch is built with the C library as a DLL (/MD); a bridge built with it must be too. The bridge's
# functions are plain C, so the program (which has its own copy of the C library) never shares memory with it.
FLAGS = ["/O2", "/MD", "/EHsc", "/std:c++17", "/permissive-", "/Zc:__cplusplus", "/DNOMINMAX", "/DWIN32_LEAN_AND_MEAN",
         "/D_CRT_SECURE_NO_WARNINGS", "/wd4251", "/wd4275", "/wd4267", "/wd4244", "/wd4996", "/wd4624", "/wd4067",
         "/wd4068", "/wd4805"]
LIBRARIES = ["torch.lib", "torch_cpu.lib", "torch_cuda.lib", "c10.lib", "c10_cuda.lib"]
# Without this, the linker drops torch_cuda.dll (nothing in the program names it directly) and LibTorch never
# sees the graphics card. (LibTorch's own CMake files add the same.)
KEEP_CUDA = "/INCLUDE:?warp_size@cuda@at@@YAHXZ"


class LibTorchMissing(BuildError):
    pass


def _on_linux() -> bool:
    from ...platforms import on_linux
    return on_linux()


def libtorch() -> Path:
    from ...tools.install import libtorch_folder, libtorch_installed
    if not libtorch_installed():
        raise LibTorchMissing("This program uses the AI pillar, which is built on LibTorch, and LibTorch isn't "
                              "installed yet. Run 'alankar install ai' (it says how big the download is and asks "
                              "first).")
    return libtorch_folder()


def _compile_flags() -> list[str]:
    root = libtorch()
    return [*FLAGS, f"/I{root / 'include'}", f"/I{root / 'include' / 'torch' / 'csrc' / 'api' / 'include'}"]


def _link_flags() -> list[str]:
    return [f"/LIBPATH:{libtorch() / 'lib'}", *LIBRARIES, KEEP_CUDA, "user32.lib", "ole32.lib",
            "windowscodecs.lib"]


def build_tool(source: Path) -> Path:
    """A small C++ program built against LibTorch (kept in the cache, built again only if it changes)."""
    if _on_linux():
        from .linux import build_tool as for_linux
        return for_linux(source)
    from ..build import compile_once
    return compile_once(source, _compile_flags(), ".exe", link_flags=_link_flags(), fingerprint_extra=_extra())


def tool_environment() -> dict:
    """The settings a tool built against LibTorch runs with: LibTorch's folder first where Windows looks for DLLs
    (PATH), and where Linux looks for libraries (LD_LIBRARY_PATH)."""
    env = dict(os.environ)
    for name in ("PATH", "LD_LIBRARY_PATH"):
        env[name] = os.pathsep.join(part for part in (str(libtorch() / "lib"), env.get(name, "")) if part)
    return env


def run_tool(exe: Path, *words: str, timeout: float = 600) -> str:
    env = tool_environment()
    done = subprocess.run([str(exe), *words], capture_output=True, text=True, env=env, timeout=timeout)
    if done.returncode != 0:
        raise BuildError(f"{exe.name} didn't work:\n{done.stdout}{done.stderr}".strip())
    return done.stdout


def bridge_library() -> Path:
    """alankar_torch.dll, built (once) from torch_bridge.cpp; its .lib, for linking a program, is next to it.
    (On Linux: libalankar_torch.so, see linux.py.)"""
    if _on_linux():
        from .linux import bridge_library as for_linux
        return for_linux()
    from ..build import compile_once
    return compile_once(BRIDGE, [*_compile_flags(), "/LD"], ".dll", link_flags=_link_flags(),
                        fingerprint_extra=_extra(), named="alankar_torch.dll")


def _extra() -> str:
    """What else goes into a build's fingerprint: where LibTorch is, and the headers next to the sources."""
    return str(libtorch()) + "".join(h.read_text(encoding="utf-8") for h in sorted(HERE.glob("*.h")))


# DLLs LibTorch loads by name while it runs, not through an import table, so pe.needed can't see them.
# None so far: training the handwritten digits on the graphics card with every LibTorch DLL on PATH loaded
# exactly the 14 that pe.needed finds (LibTorch 2.12.1, CUDA 13.2). Add any found later here.
LOADED_LATER: list[str] = []


def libraries() -> list[Path]:
    """alankar_torch.dll and exactly the LibTorch DLLs it needs, to put next to a program that uses it."""
    if _on_linux():
        from .linux import libraries as for_linux
        return for_linux()
    from ..pe import needed
    lib = libtorch() / "lib"
    found = needed(bridge_library(), [lib])
    return found + [lib / name for name in LOADED_LATER if (lib / name).exists() and lib / name not in found]


def place_libraries(exe: Path) -> list[Path]:
    """Put the libraries next to the program: as hard links where the disk allows it (no copying, no extra
    space), otherwise as copies; ones already there and unchanged are left alone."""
    if _on_linux():
        from .linux import place_libraries as for_linux
        return for_linux(exe)
    import shutil
    placed = []
    for library in libraries():
        there = exe.parent / library.name
        if there.exists():
            if there.stat().st_size == library.stat().st_size and there.stat().st_mtime >= library.stat().st_mtime:
                placed.append(there)
                continue
            there.unlink()
        try:
            os.link(library, there)
        except OSError:
            shutil.copy2(library, there)
        placed.append(there)
    return placed
