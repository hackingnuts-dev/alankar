"""Back end, part 2, on Windows: link a program with Zig (LLVM's linker, lld, and MinGW-w64), and compile the
bridges' C with Zig's clang. Zig comes with Alankar (the ziglang package), so building a Windows program needs
nothing else installed: no Visual Studio, no Windows SDK, no administrator rights.

Programs use the Universal C Runtime (ucrtbase.dll), which is part of Windows 10 and 11, so a built program still
runs on any of them with nothing installed.

ALANKAR_TOOLCHAIN=msvc builds as before, with Microsoft's linker and compiler (msvc_linker.py): to compare speed
with, and for the few bridges whose libraries are built by Microsoft's C++ (LibTorch, OpenCASCADE), which keep
Microsoft's compiler where it is installed and come prebuilt where it isn't.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from ..errors import BuildError

TARGET = "x86_64-windows-gnu"         # Zig's name: x86-64 Windows, MinGW-w64's headers and libraries, the UCRT
TRIPLE = "x86_64-w64-windows-gnu"     # LLVM's name for the same, for the program's own machine code

# Windows' own libraries a program may use (the same as with Microsoft's linker: msvc_linker._LIBRARIES)
LIBRARIES = ["-lkernel32", "-lshell32", "-lwininet", "-luser32", "-lgdi32", "-lcomctl32"]

STACK = 268435456  # 256 MB for a sentence that uses itself deeply (only what is used is taken)


def use_msvc() -> bool:
    """Whether to build with Microsoft's tools instead (ALANKAR_TOOLCHAIN=msvc)."""
    return os.environ.get("ALANKAR_TOOLCHAIN", "").strip().lower() == "msvc"


def zig() -> list[str]:
    from .web import zig as zig_command
    return zig_command()


def program_triple() -> str:
    """The LLVM triple a Windows program's own machine code is made for."""
    if use_msvc():
        import llvmlite.binding as llvm
        return llvm.get_process_triple()
    return TRIPLE


# The C runtime's functions that Zig would otherwise build into a program from its own code, taken instead from
# Windows' ucrtbase.dll, as Microsoft's build takes them (from the same code, built in): Zig's own are much slower
# (fmod 12 times, strlen 5 times, a large memcpy 2.5 times, sinf, exp and floor 2 to 3.5 times), and Windows'
# give exactly the answers Microsoft's build gives: all of the double and float maths Windows has, so a robot
# simulation ends in the same place to the last digit (with Zig's own atan and pow it differed in the 12th).
# Only double and float maths: MinGW's long double has 80 bits where Windows' has 64, so those stay Zig's, as do
# the floating-point settings (fe...), which are MinGW's own. (Windows has no sincos, which the compiler makes of a
# sin and a cos: windows_runtime.c has it, from Windows' sin and cos. memcpy, memmove, memset, memcmp and strlen
# are windows_runtime.c's too: Windows' are slower at the small sizes text is made of.)
WINDOWS_OWN = (
    "strnlen", "wcsnlen",
    "sin", "sinf", "cos", "cosf", "tan", "tanf", "asin", "asinf", "acos", "acosf", "atan", "atanf", "atan2", "atan2f",
    "sinh", "sinhf", "cosh", "coshf", "tanh", "tanhf", "asinh", "asinhf", "acosh", "acoshf", "atanh", "atanhf",
    "exp", "expf", "exp2", "exp2f", "expm1", "expm1f", "pow", "powf", "sqrt", "sqrtf", "cbrt", "cbrtf", "hypot",
    "log", "logf", "log10", "log10f", "log2", "log2f", "log1p", "log1pf", "logb", "logbf", "ilogb", "ilogbf",
    "lgamma", "lgammaf", "tgamma", "tgammaf", "erf", "erff", "erfc", "erfcf",
    "floor", "floorf", "ceil", "ceilf", "trunc", "truncf", "round", "roundf", "fmod", "fmodf",
    "rint", "rintf", "nearbyint", "nearbyintf", "lrint", "lrintf", "llrint", "llrintf",
    "lround", "lroundf", "llround", "llroundf", "remainder", "remainderf", "remquo", "remquof",
    "fma", "fmaf", "fmax", "fmaxf", "fmin", "fminf", "fdim", "fdimf", "copysign", "copysignf",
    "ldexp", "frexp", "modf", "modff", "scalbn", "scalbnf", "scalbln", "scalblnf", "nextafter", "nextafterf",
)


def windows_c_functions() -> Path:
    """An import library, made once by Zig's dlltool, that takes WINDOWS_OWN from Windows' ucrtbase.dll. Given to
    the linker before Zig's own C library, it is the one the linker uses."""
    import hashlib
    from ..bridges.build import _zig_version, cache_folder
    definition = "LIBRARY ucrtbase.dll\nEXPORTS\n" + "".join(f"{name}\n" for name in WINDOWS_OWN)
    fingerprint = hashlib.sha256((_zig_version() + "\1" + definition).encode()).hexdigest()[:16]
    made = cache_folder() / "zig" / f"windows-c-functions-{fingerprint}.a"
    if made.exists():
        return made
    made.parent.mkdir(parents=True, exist_ok=True)
    work = made.with_name(f"{made.stem}.{os.getpid()}.building")
    work.mkdir(exist_ok=True)
    try:
        (work / "ucrtbase.def").write_text(definition, encoding="ascii")
        done = subprocess.run([*zig(), "dlltool", "-d", "ucrtbase.def", "-l", "made.a", "-m", "i386:x86-64"],
                              capture_output=True, text=True, cwd=work)
        if done.returncode != 0 or not (work / "made.a").exists():
            raise BuildError(f"Zig couldn't make the list of Windows' C functions a program uses:\n"
                             f"{done.stdout}{done.stderr}".strip())
        os.replace(work / "made.a", made)
    finally:
        for piece in work.iterdir():
            piece.unlink()
        work.rmdir()
    return made


def compat_object() -> Path:
    """msvc_compat.c, compiled once: what objects made by Microsoft's compiler ask of its C runtime."""
    from ..bridges.build import compile_once
    return compile_once(Path(__file__).with_name("msvc_compat.c"), ["/O2"])


WINDOWS_RUNTIME = Path(__file__).with_name("windows_runtime.c")


def windows_runtime_object() -> Path:
    """windows_runtime.c, compiled once: the character classes, tolower, strchr and the case-blind comparisons as
    they are in the C locale (Microsoft's build has them fast in its own C runtime; ucrtbase.dll's are slower), and
    sincos from Windows' sin and cos."""
    from ..bridges.build import compile_once
    return compile_once(WINDOWS_RUNTIME, ["/O2", "/Oy"])   # (/Oy: memcpy of a few bytes saves no frame pointer)


def is_cplusplus(piece) -> bool:
    return str(piece).lower().endswith((".cpp.obj", ".cpp.o"))


def link(object_file: Path, exe_file: Path, extra: list | tuple = (), windowed: bool = False) -> None:
    """extra: objects (.obj, .o), libraries (.lib, .a) and resources (.res) the program is joined with.
    windowed: it makes a window (no console window of its own; it still starts at main)."""
    if use_msvc():
        from .msvc_linker import link as msvc_link
        return msvc_link(object_file, exe_file, extra, windowed)
    cplusplus = any(is_cplusplus(piece) for piece in extra)
    inputs = [f"-l{piece[:-4]}" if piece.lower().endswith(".lib") and not re.search(r"[/\\]", piece) else piece
              for piece in map(str, extra)]   # (winmm.lib, one of Windows' own, is -lwinmm; a path stays a path)
    command = [*zig(), "c++" if cplusplus else "cc", "-target", TARGET, "-o", str(exe_file), str(object_file),
               *inputs, str(compat_object()), str(windows_runtime_object()), str(windows_c_functions()), *LIBRARIES,
               f"-Wl,--stack,{STACK}", "-s",
               *(["-Wl,--subsystem,windows"] if windowed else ["-Wl,--subsystem,console"])]
    # (MinGW's linker leaves an import library beside a program that exports something, as a game does for the
    # faster graphics card: only the program is wanted, as Microsoft's linker with /NOIMPLIB leaves it)
    leftovers = [p for p in (exe_file.with_suffix(".lib"), exe_file.with_suffix(".pdb")) if not p.exists()]
    done = subprocess.run(command, capture_output=True, text=True)
    for leftover in leftovers:
        leftover.unlink(missing_ok=True)
    if done.returncode != 0:
        said = done.stdout + done.stderr
        missing = sorted(set(re.findall(r"undefined symbol: (\S+)", said)))
        if missing:
            raise BuildError("This program needs something Alankar can't find to join it with: "
                             + ", ".join(missing) + ". Please report this: it is a mistake in Alankar.\n" + said.strip())
        raise BuildError(f"The linker failed:\n{said}".rstrip())


# --- the bridges' C, compiled by Zig's clang ---------------------------------------------------------------------

# Each bridge says how to build it in Microsoft's compiler's words (cl.exe's /O2 /MT ...): the same settings, in
# clang's words. A setting not here is refused, so none is silently dropped.
_SAME = {
    "/O2": ["-O2"], "/Ox": ["-O2"], "/O1": ["-Os"],
    "/GS-": ["-fno-stack-protector"],
    "/Oy": ["-fomit-frame-pointer"],  # (no frame pointer, as Microsoft's compiler for x64 never keeps one)
    "/MT": [], "/MD": [],            # (the C runtime is chosen by the target: the UCRT, as a DLL that Windows has)
    "/W3": [], "/W4": [],            # (warnings: clang's own defaults)
    "/W0": ["-w"],                   # (no warnings: someone else's library)
    "/Gy": ["-ffunction-sections"],  # (each function on its own, so the linker keeps only those used)
    "/utf-8": [],                    # (clang reads source as UTF-8 and keeps text as UTF-8)
    "/fp:precise": [],               # (clang's default)
    "/EHsc": [],                     # (C++ exceptions: clang's default)
    "/permissive-": [], "/Zc:__cplusplus": [],
    "/std:c11": ["-std=c11"], "/std:c17": ["-std=c17"], "/std:c++17": ["-std=c++17"], "/std:c++20": ["-std=c++20"],
    # warnings Microsoft's compiler is told to treat as mistakes, as clang names them
    "/we4013": ["-Werror=implicit-function-declaration"],  # a function used before it is declared
    "/we4047": ["-Werror=int-conversion"],                  # a pointer where a number is wanted, or the other way
    "/we4024": ["-Werror=incompatible-pointer-types"],      # an argument of the wrong pointer kind
}
_IGNORED = re.compile(r"^/wd\d+$")   # Microsoft's compiler's warnings turned off: clang's are different ones


def gnu_flags(flags) -> list[str]:
    """A bridge's settings for Microsoft's compiler, in Zig's clang's words."""
    made = []
    for flag in map(str, flags):
        if flag in _SAME:
            made += _SAME[flag]
        elif _IGNORED.match(flag):
            continue
        elif flag.startswith(("/D", "-D")):
            made.append("-D" + flag[2:])
        elif flag.startswith(("/I", "-I")):
            made.append("-I" + flag[2:])
        elif flag.startswith("-"):
            made.append(flag)           # (already clang's)
        else:
            raise BuildError(f"Alankar doesn't know how to give Zig's compiler the setting {flag} (a mistake in "
                             f"Alankar: please report it).")
    return made


# -fno-sanitize=all: Zig's clang would otherwise check for undefined behaviour. -fno-math-errno: as Microsoft's
# compiler (and clang for Microsoft's Windows) build it, sqrt, sin and the rest are treated as maths, not as
# something that may set errno, so they can be kept in registers, moved and joined: the satellite passes take 0.44 s
# instead of 0.58 s (Microsoft's build: 0.52 s), with the same answers. No bridge reads errno after a maths function.
COMMON = ["-target", TARGET, "-fno-sanitize=all", "-fno-math-errno"]


def compile_c(source: Path, flags, output: Path, cwd: Path) -> None:
    """One bridge's C or C++ file, compiled to an object file for Windows by Zig."""
    cplusplus = source.suffix.lower() in (".cpp", ".cc", ".cxx")
    command = [*zig(), "c++" if cplusplus else "cc", *COMMON, *gnu_flags(flags), "-c", str(source),
               "-o", str(output)]
    done = subprocess.run(command, capture_output=True, text=True, cwd=cwd)
    if done.returncode != 0:
        raise BuildError(f"Zig's compiler couldn't build Alankar's {source.name}:\n"
                         f"{done.stdout}{done.stderr}".strip())
