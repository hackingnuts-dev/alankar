"""The AI pillar on Linux: the bridge (torch_bridge.cpp) built against LibTorch for Linux into libalankar_torch.so.

LibTorch for Linux is the build for NVIDIA graphics cards ([libtorch_linux_cuda] in alankar/toolchain/ai.toml, with
NVIDIA's libraries unpacked beside it) on a computer with such a card, otherwise the build for the processor only
([libtorch_linux]); 'alankar install ai' chooses. Either way it is C++ built by GCC, with GCC's C++ library, libstdc++, and its
functions take and give that library's strings, vectors and shared pointers. Zig's C++ compiler (clang) would use
its own C++ library, libc++, whose strings and vectors are laid out differently, and the bridge would not work with
LibTorch at all. So the bridge is built by Zig's compiler with libc++ turned off (-nostdinc++, -nostdlib++),
against libstdc++'s headers (Ubuntu's libstdc++-15-dev: the only thing it needs from the system that a desktop
doesn't already have), and linked with the system's own libstdc++.so.6 and libgcc_s.so.1 (its exceptions'
unwinder), exactly as LibTorch itself is. What the program calls is plain C, so a program, which may have other
bridges built with libc++ in it, never shares a C++ object with it: the two C++ libraries keep apart (libc++'s
names are all in std::__1).

A program that uses networks is linked with glibc, dynamically, and 'alankar build' puts libalankar_torch.so and
exactly the LibTorch libraries it needs beside it (the program finds them there: $ORIGIN).
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
BRIDGE = HERE / "torch_bridge.cpp"
PICTURES = HERE / "torch_pictures.c"
BRIDGE_NAME = "libalankar_torch.so"
SYSTEM = Path("/usr/lib/x86_64-linux-gnu")
LIBRARIES = ["-ltorch", "-ltorch_cpu", "-lc10"]
FLAGS = ["-O2", "-std=c++17", "-fPIC", "-fno-sanitize=all", "-fvisibility=hidden", "-D_GNU_SOURCE",
         "-D_GLIBCXX_USE_CXX11_ABI=1", "-nostdinc++", "-Wno-deprecated-declarations", "-Wno-unused-command-line-argument"]
APT_PACKAGE = "libstdc++-15-dev"


def _target() -> str:
    from ..linux import glibc_version
    return f"x86_64-linux-gnu.{glibc_version()}"


def _version(name: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", name)) or (0,)


def libstdcxx_headers() -> list[Path]:
    """libstdc++'s headers (the newest there is), and the ones for x86-64 beside them."""
    found = sorted((p for p in Path("/usr/include/c++").glob("*") if (p / "vector").exists()),
                   key=lambda p: _version(p.name)) if Path("/usr/include/c++").is_dir() else []
    for folder in reversed(found):
        machine = Path("/usr/include/x86_64-linux-gnu/c++") / folder.name
        if (machine / "bits" / "c++config.h").exists():
            return [folder, machine, folder / "backward"]
    raise BuildError("This program uses networks, and LibTorch for Linux is built with GCC's C++ library "
                     "(libstdc++), so Alankar's bridge to it is built against that library's headers, which this "
                     f"computer doesn't have yet. Install them with: sudo apt install {APT_PACKAGE}")


def _runtime() -> list[str]:
    """The system's C++ library and its unwinder, which LibTorch uses (and so the bridge does)."""
    found = []
    for name in ("libstdc++.so.6", "libgcc_s.so.1"):
        for folder in (SYSTEM, Path("/lib/x86_64-linux-gnu"), Path("/usr/lib64")):
            if (folder / name).exists():
                found.append(str(folder / name))
                break
        else:
            raise BuildError(f"This program uses networks, and LibTorch needs GCC's {name}, which this computer "
                             f"doesn't have. Install it with: sudo apt install "
                             f"{'libstdc++6' if 'stdc' in name else 'libgcc-s1'}")
    return found


def _compile_flags() -> list[str]:
    from . import libtorch
    root = libtorch()
    # (-I, not -isystem: Zig puts its own glibc headers first among the system folders, and libstdc++'s
    # '#include_next <stdlib.h>' must find them after its own, so libstdc++'s folders go before every system one.
    # An empty --system-header-prefix= then treats every header included as a system header again, as GCC's
    # libstdc++ expects: clang accepts its GCC-only constexpr maths there, and LibTorch's warnings stay quiet.)
    return ["-target", _target(), *FLAGS, *(f"-I{h}" for h in libstdcxx_headers()), "--system-header-prefix=",
            f"-I{root / 'include'}", f"-I{root / 'include' / 'torch' / 'csrc' / 'api' / 'include'}", f"-I{HERE}"]


def _link_flags(rpath: str) -> list[str]:
    from . import libtorch
    return ["-nostdlib++", f"-L{libtorch() / 'lib'}", *LIBRARIES, *_runtime(), f"-Wl,-rpath,{rpath}",
            "-Wl,--enable-new-dtags"]


def _fingerprint(source: Path, flags: list[str]) -> str:
    from . import libtorch
    made = hashlib.sha256()
    for part in (source.read_bytes(), (HERE / "card.h").read_bytes(), "\0".join(flags).encode(),
                 str(libtorch()).encode(), _stamp().encode()):
        made.update(part + b"\1")
    try:
        import ziglang
        made.update(str(Path(ziglang.__file__).parent).encode())
    except ImportError:
        pass
    return made.hexdigest()[:16]


def _stamp() -> str:
    from . import libtorch
    marker = libtorch() / ".alankar-installed"
    return marker.read_text() if marker.exists() else ""


def _build(source: Path, named: str, extra: list[str], what: str) -> Path:
    from ..build import cache_folder
    from ..linux import zig
    flags = [*_compile_flags(), *extra]
    result = cache_folder() / "linux-bridges" / f"{source.stem}-{_fingerprint(source, flags)}" / named
    if result.exists():
        return result
    result.parent.mkdir(parents=True, exist_ok=True)
    partly = result.with_name(f"{named}.{os.getpid()}.part")
    done = subprocess.run([*zig(), "c++", *flags, "-o", str(partly), str(source)], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    if done.returncode != 0:
        partly.unlink(missing_ok=True)
        raise BuildError(f"Zig's compiler couldn't build Alankar's {what} for Linux:\n{done.stdout}{done.stderr}"
                         .strip())
    os.replace(partly, result)
    return result


def bridge_library() -> Path:
    """libalankar_torch.so, built (once) from torch_bridge.cpp, and kept in the cache in a folder named by a
    fingerprint of what went into it."""
    return _build(BRIDGE, BRIDGE_NAME, ["-shared", f"-Wl,-soname,{BRIDGE_NAME}", "-s", *_link_flags("$ORIGIN")],
                  "torch_bridge.cpp")


def build_tool(source: Path) -> Path:
    """A small C++ program built against LibTorch (gpu_check.cpp), which finds LibTorch's libraries where they
    are."""
    from . import libtorch
    return _build(Path(source), Path(source).stem, _link_flags(str(libtorch() / "lib")), Path(source).name)


def link_libraries(pictures: bool) -> list[str]:
    """The linker's settings for a program that uses networks: the bridge (found beside the program when it runs),
    and, for one that asks about a picture, the program lending it its picture reader (torch_pictures.c)."""
    from . import libtorch
    return [str(bridge_library()), f"-Wl,-rpath-link,{libtorch() / 'lib'}",
            *(["-rdynamic"] if pictures else [])]  # (Zig's linker has no --export-dynamic-symbol: export them all)


def asks_about_pictures(sentences) -> bool:
    """Does the program ask a network about a picture (in its taught sentences too)?"""
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, AiValue, Teach
    if any(isinstance(node, (AiStep, AiValue)) and node.op == "ask picture" for node in _every_node(sentences)):
        return True
    return any(isinstance(s, Teach) and asks_about_pictures(s.body) for s in sentences)


def picture_inputs() -> list[Path]:
    """torch_pictures.c, built for Linux (with glibc) against stb_image from raylib's source."""
    from ..linux import compile_bridge
    from ..vision import _stb
    stb = _stb()
    return [compile_bridge(PICTURES, flags=[f"-I{stb}"], parts=[stb / "stb_image.h", stb / "stb_image_resize2.h"])]


# LibTorch built for NVIDIA graphics cards loads these itself while it runs (dlopen), so no library names them as
# needed: cuDNN's parts (its engines and kinds of layer), NVRTC's built-in functions, and LibTorch's linear algebra
# on the card. (The patterns are matched against the names in LibTorch's lib/.)
LOADED_WHILE_RUNNING = ["libcudnn_*.so.*", "libnvrtc-builtins.so.*", "libtorch_cuda_linalg.so", "libcaffe2_nvrtc.so",
                        "libnvJitLink.so.*"]


def libraries() -> list[Path]:
    """libalankar_torch.so and exactly the LibTorch libraries it needs (and they need), and with LibTorch for NVIDIA
    graphics cards, the ones it loads while it runs."""
    from . import libtorch
    from ..linux.shared import needed
    lib = libtorch() / "lib"
    found = needed(bridge_library(), [lib])
    if (lib / "libtorch_cuda.so").exists():
        for pattern in LOADED_WHILE_RUNNING:
            for library in sorted(lib.glob(pattern)):
                found += [p for p in needed(library, [lib]) if p.name not in {f.name for f in found}]
    return found


def place_libraries(exe: Path) -> list[Path]:
    from ..linux.shared import place
    return place(libraries(), exe.parent)
