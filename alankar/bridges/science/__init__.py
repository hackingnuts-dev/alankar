"""The science and mathematics pillar's bridge: algebra, calculus and astronomy, built into the program.

    science_bridge.c   algebra and calculus (with algebra.c, calculus.c and solving.c, built as one piece)
    astronomy.cpp      satellites, places and the Sun (with sgp4/SGP4.cpp, David Vallado's SGP4, unchanged)

Each is built once into an .obj (kept in Alankar's cache) and linked into a program that uses the pillar; nothing
needs installing.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

HERE = Path(__file__).parent
ALGEBRA = HERE / "science_bridge.c"
ASTRONOMY = HERE / "astronomy.cpp"
ALGEBRA_PARTS = ["algebra.h", "algebra.c", "calculus.c", "solving.c"]
ASTRONOMY_PARTS = ["sgp4/SGP4.cpp", "sgp4/SGP4.h"]
C_FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/std:c11"]
CPP_FLAGS = ["/O2", "/MT", "/W3", "/EHsc", "/std:c++17", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/wd4477"]


def _parts(names) -> str:
    """The files a bridge includes (its own fingerprint covers only itself), so a change to any rebuilds it."""
    made = hashlib.sha256()
    for name in names:
        made.update((HERE / name).read_bytes())
    return made.hexdigest()


def algebra_object() -> Path:
    from ..build import compile_once
    return compile_once(ALGEBRA, C_FLAGS, fingerprint_extra=_parts(ALGEBRA_PARTS))


def astronomy_object() -> Path:
    from ..build import compile_once
    return compile_once(ASTRONOMY, CPP_FLAGS, fingerprint_extra=_parts(ASTRONOMY_PARTS))


def link_inputs() -> list:
    """What a program that uses the pillar is linked with."""
    return [algebra_object(), astronomy_object()]


def linux_inputs() -> list:
    """The same, built for Linux by Zig (the C++ with Zig's libc++)."""
    from ..linux import compile_bridge
    return [compile_bridge(ALGEBRA, parts=[HERE / name for name in ALGEBRA_PARTS]),
            compile_bridge(ASTRONOMY, parts=[HERE / name for name in ASTRONOMY_PARTS])]
