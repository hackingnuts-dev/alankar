"""The cloud pillar's bridge (cloud.c): files in Amazon S3, small functions in AWS Lambda, and everything Alankar made
there, listed and cleaned up. It reaches AWS with Windows' own WinHTTP (on Linux, Alankar's own HTTPS client,
alankar/bridges/internet), signs requests itself (Signature Version 4, with Windows' CNG; on Linux, Mbed TLS), and
gets short-lived credentials from the AWS CLI's profile (ALANKAR_CLOUD_PROFILE, usually "alankar"). It never stores
a credential.

The same C is built two ways: as an object linked into programs that use the pillar, and for 'alankar cloud list'
and 'alankar cloud cleanup': on Windows a library (alankar_cloud.dll) called through ctypes, on Linux a small
program of its own (cloud_tool.c, run by ask_text and ask_texts), so there is one implementation of signing,
listing and deleting.

A cloud function is an Alankar program built for WebAssembly (alankar/backend/web.py) and packed, with a small
Node.js runner (function_runner.mjs) and Alankar's WASI shim, into <name>.function.zip next to the program.
"""

from __future__ import annotations

import ctypes
import functools
import os
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / "cloud.c"
RUNNER = HERE / "function_runner.mjs"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/utf-8", "/we4013", "/we4047", "/we4024"]
SYSTEM_LIBRARIES = ["winhttp.lib", "bcrypt.lib"]
FUNCTION_ZIP = ".function.zip"


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(SOURCE, FLAGS)


def link_inputs() -> list:
    return [bridge_object(), *SYSTEM_LIBRARIES]


@functools.cache
def library() -> ctypes.CDLL:
    """cloud.c as a library, for 'alankar cloud' and the tests."""
    from ..build import compile_once
    dll = compile_once(SOURCE, ["/LD", *FLAGS], output_suffix=".dll", link_flags=SYSTEM_LIBRARIES,
                       named="alankar_cloud.dll")
    return ctypes.CDLL(str(dll))


class CloudProblem(Exception):
    pass


def linux_inputs() -> list:
    """cloud.c built for Linux by Zig, with Mbed TLS's headers (the HTTPS client and Mbed TLS itself are linked in
    by alankar/bridges/internet, as a program that uses the cloud uses the internet)."""
    from ...tools.install import mbedtls_flags
    from ..internet import HERE as INTERNET, mbedtls
    from ..linux import compile_bridge
    include = mbedtls() / "include"
    return [compile_bridge(SOURCE, flags=[*mbedtls_flags(), f"-I{include}"],
                           parts=[INTERNET / "net.h", INTERNET / "http_answer.h", INTERNET / "alankar_mbedtls.h",
                                  include / "mbedtls" / "build_info.h"])]


@functools.cache
def linux_tool() -> Path:
    """'alankar cloud' on Linux: cloud.c's calls in a program of their own (cloud_tool.c), built once."""
    import hashlib
    import subprocess
    from ...errors import BuildError
    from ..internet import linux_inputs as internet_inputs
    from ..linux import LINK_FLAGS, compile_bridge, zig
    pieces = [*linux_inputs(), compile_bridge(HERE / "cloud_tool.c"), *internet_inputs()]
    made = hashlib.sha256("\0".join(str(p) for p in pieces).encode())
    for piece in pieces:
        made.update(piece.read_bytes() if piece.suffix != ".a" else str(piece.stat().st_size).encode())
    tool = pieces[0].parent / f"alankar-cloud-{made.hexdigest()[:16]}"
    if not tool.exists():
        done = subprocess.run([*zig(), "cc", *LINK_FLAGS, "-o", str(tool), *map(str, pieces)], capture_output=True,
                              text=True)
        if done.returncode != 0:
            raise BuildError(f"Zig couldn't build 'alankar cloud' for Linux:\n{done.stdout}{done.stderr}".strip())
        tool.chmod(0o755)
    return tool


def ask_text(name: str, *values: str) -> str:
    """The text one bridge call gives back (values are text). A problem becomes CloudProblem."""
    from ...platforms import on_linux
    if not on_linux():
        return text_at(call(name, *values))
    return _ask_tool("text", name, values)


def ask_texts(name: str, *values: str) -> list[str]:
    """The list of texts one bridge call gives back."""
    from ...platforms import on_linux
    if not on_linux():
        return texts_at(call(name, *values))
    said = _ask_tool("texts", name, values)
    return said.split("\0")[:-1] if said else []


def _ask_tool(kind: str, name: str, values) -> str:
    import subprocess
    done = subprocess.run([str(linux_tool()), kind, name, *values], capture_output=True)
    if done.returncode != 0:
        raise CloudProblem(done.stderr.decode("utf-8", "replace") or "the cloud call failed")
    return done.stdout.decode("utf-8", "replace")


def call(name: str, *values) -> int:
    """One bridge call through the library: values are text (str) or whole numbers; what it gives back is a raw
    value (a pointer, for text, records and lists). A problem becomes CloudProblem with the bridge's message."""
    lib = library()
    keep = []
    raw = (ctypes.c_int64 * max(1, len(values)))()
    for i, v in enumerate(values):
        if isinstance(v, str):
            b = ctypes.create_string_buffer(v.encode("utf-8"))
            keep.append(b)
            raw[i] = ctypes.addressof(b)
        else:
            raw[i] = int(v)
    answer = ctypes.c_int64(0)
    problem = ctypes.c_char_p()
    allocate = ctypes.cast(lib.alk_cloud_allocate, ctypes.c_void_p)  # (the library's own: calloc)
    function = getattr(lib, name)
    function.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_char_p),
                         ctypes.c_void_p]
    function.restype = ctypes.c_int
    if function(raw, ctypes.byref(answer), ctypes.byref(problem), allocate):
        raise CloudProblem(problem.value.decode("utf-8", "replace") if problem.value else "the cloud call failed")
    return answer.value


def text_at(pointer: int) -> str:
    return ctypes.string_at(pointer).decode("utf-8", "replace") if pointer else ""


def texts_at(pointer: int) -> list[str]:
    """A list of text the bridge gave back."""
    length = ctypes.c_int64.from_address(pointer).value
    items = ctypes.c_void_p.from_address(pointer + 16).value
    return [text_at(ctypes.c_int64.from_address(items + 8 * i).value) for i in range(length)]


def made_file() -> Path:
    from ..build import alankar_home
    return alankar_home() / "cloud" / "made.txt"


def environment_note() -> str:
    """Which AWS the pillar would use (for 'alankar cloud' and 'alankar doctor')."""
    if os.environ.get("ALANKAR_CLOUD_ENDPOINT"):
        return f"a fake AWS at {os.environ['ALANKAR_CLOUD_ENDPOINT']}"
    return f"the AWS profile {os.environ.get('ALANKAR_CLOUD_PROFILE') or 'alankar'}"


def function_package(program: Path) -> bytes:
    """A cloud function's package: the Alankar program built for WebAssembly, Alankar's WASI shim and the runner, as
    a zip AWS Lambda takes. The same program always makes the same bytes (fixed dates), so a function is made in the
    cloud only once, until the program changes."""
    import io
    import tempfile
    import zipfile
    from ...backend.web import SHIM, build_for_web
    from ...compiler import read_source
    with tempfile.TemporaryDirectory(prefix="alankar-function-") as work:
        built = build_for_web(read_source(program), program, Path(work))
        wasm = built.wasm.read_bytes()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in (("index.mjs", RUNNER.read_bytes()), ("alankar.cjs", SHIM.encode("utf-8")),
                           ("program.wasm", wasm)):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    return out.getvalue()


def place_functions(exe: Path, programs: list, source: Path | None) -> None:
    """Each cloud function's package next to the program (name.function.zip), built from its program: a file's name
    is found next to the program that uses it."""
    from ...errors import AlankarError
    folder = source.parent if source is not None else Path.cwd()
    for literal in programs:
        program = (folder / literal.value).resolve()
        if not program.is_file():
            raise AlankarError(f"There is no program \"{literal.value}\" for the cloud function.",
                               fix=f"Put {literal.value} next to {source.name if source else 'this program'}.",
                               at=literal.line, span=literal.span)
        (exe.parent / f"{program.stem}{FUNCTION_ZIP}").write_bytes(function_package(program))
