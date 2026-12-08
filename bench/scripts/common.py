"""What the Zig-against-Microsoft scripts share: where the repository and the output folder are, building with one
toolchain or the other, and the empty libraries a Microsoft-compiled bridge needs when Zig links it."""
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BENCH = REPO / "bench"
OUT = Path(__file__).resolve().parent / "out"   # (ignored by Git: built programs and results)
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def out(name: str) -> Path:
    """A folder of its own under bench/scripts/out/."""
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def with_toolchain(chain: str, work):
    """work() with ALANKAR_TOOLCHAIN set to chain ("zig" or "msvc"), then as it was."""
    before = os.environ.get("ALANKAR_TOOLCHAIN")
    os.environ["ALANKAR_TOOLCHAIN"] = chain
    try:
        return work()
    finally:
        if before is None:
            os.environ.pop("ALANKAR_TOOLCHAIN", None)
        else:
            os.environ["ALANKAR_TOOLCHAIN"] = before


def run_python(code: str, chain: str, timeout: int = 900) -> None:
    """Runs code in a Python process of its own with ALANKAR_TOOLCHAIN=chain (so changes it makes to Alankar's
    modules stay there); stops the script with its output if it fails."""
    done = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(REPO)!r})\n" + code],
                          env=dict(os.environ, ALANKAR_TOOLCHAIN=chain), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout)
    if done.returncode:
        print(done.stdout[-3000:], done.stderr[-3000:])
        sys.exit(1)


def empty_libraries() -> Path:
    """A folder with an empty libuuid.a. A bridge compiled by cl with /Zl still asks for uuid.lib by name; Zig's
    linker then finds this instead of failing."""
    folder = out("emptylibs")
    library = folder / "libuuid.a"
    if not library.exists():
        from alankar.backend.zig_windows import zig
        (folder / "nothing.c").write_text("", encoding="utf-8")
        subprocess.run([*zig(), "cc", "-target", "x86_64-windows-gnu", "-c", str(folder / "nothing.c"),
                        "-o", str(folder / "nothing.o")], check=True, stdin=subprocess.DEVNULL, timeout=300)
        subprocess.run([*zig(), "ar", "rcs", str(library), str(folder / "nothing.o")], check=True,
                       stdin=subprocess.DEVNULL, timeout=300)
    return folder


def cl_bridge_code(pillar: str) -> str:
    """Python, for run_python, that makes one pillar's bridge C come from Microsoft's compiler while Zig links (for
    a bridge with FLAGS and bridge_object(), as most have)."""
    # (/Zl only while cl compiles: a bridge may give FLAGS to Zig's compiler for its other files)
    return (f"import alankar.bridges.{pillar} as bridge, alankar.backend.zig_windows as zw\n"
            "from alankar.tools.bench import microsofts_objects\n"
            "plain, by_zig = bridge.FLAGS, bridge.bridge_object\n"
            "def by_cl(*args, **named):\n"
            # (the C runtime headers' printf and scanf options, shared by name with MinGW's: kept apart, or one
            # side's %s in wide text means the other's)
            "    bridge.FLAGS = plain + ['/Zl', '/D__local_stdio_printf_options=alk_cl_printf_options',\n"
            "                            '/D__local_stdio_scanf_options=alk_cl_scanf_options']\n"
            "    try: return microsofts_objects(by_zig)(*args, **named)\n"
            "    finally: bridge.FLAGS = plain\n"
            "bridge.bridge_object = by_cl\n"
            f"zw.LIBRARIES = zw.LIBRARIES + [r'-L{empty_libraries()}']\n")


def pct(zig: float, msvc: float) -> str:
    """Zig's difference (+ is slower) and whether it is within 3%."""
    return f"{(zig / msvc - 1) * 100:+.1f}% | {'yes' if zig / msvc - 1 <= 0.03 else '**no**'}"
