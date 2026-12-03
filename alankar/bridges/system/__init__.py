"""The system and device pillar's bridge: readings of the computer a program runs on, built into the program.

    system_bridge.c   the processor, memory, drives, battery, network and running programs, through Windows' own
                      functions (performance counters, device queries), as an ordinary program may make them
    graphics_card.c   NVIDIA graphics cards, through NVIDIA's management library (loaded when first read)
    heat.c            temperatures and fans: each one Windows lets a program read, and why not for the others
    changes.c         the power plan, the power mode and a program's priority (in a program that starts with
                      'allow hardware changes'), each put back by a guard when the program ends

It is built once into an .obj (kept in Alankar's cache) and linked into a program that uses the pillar, with the
Windows libraries it calls; nothing needs installing.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

HERE = Path(__file__).parent
BRIDGE = HERE / "system_bridge.c"
PARTS = ["graphics_card.c", "heat.c", "changes.c"]   # the files system_bridge.c includes
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-"]
SYSTEM_LIBRARIES = ["pdh.lib", "iphlpapi.lib", "setupapi.lib", "advapi32.lib", "ntdll.lib", "ws2_32.lib", "powrprof.lib"]


def _parts() -> str:
    """The files the bridge includes (its own fingerprint covers only itself), so a change to any rebuilds it."""
    made = hashlib.sha256()
    for name in PARTS:
        made.update((HERE / name).read_bytes())
    return made.hexdigest()


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(BRIDGE, FLAGS, fingerprint_extra=_parts())


def link_inputs() -> list:
    """What a program that uses the pillar is linked with."""
    return [bridge_object(), *SYSTEM_LIBRARIES]
