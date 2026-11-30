"""Back end: internal instructions in, runnable Windows program out (via LLVM + link.exe)."""

from .llvm_backend import build_module, compile_to_object
from .msvc_linker import link

__all__ = ["build_module", "compile_to_object", "link"]
