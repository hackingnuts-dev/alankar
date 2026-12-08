"""Back end: internal instructions in, runnable Windows program out (via LLVM, then Zig's linker; or Microsoft's
linker with ALANKAR_TOOLCHAIN=msvc: see zig_windows.py)."""

from .llvm_backend import build_module, compile_to_object
from .zig_windows import link

__all__ = ["build_module", "compile_to_object", "link"]
