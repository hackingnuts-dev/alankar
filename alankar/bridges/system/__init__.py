"""The system and device pillar's bridge: readings of the computer a program runs on, built into the program.

    system_bridge.c   the processor, memory, drives, battery, network and running programs, through Windows' own
                      functions (performance counters, device queries), as an ordinary program may make them
    graphics_card.c   NVIDIA graphics cards, through NVIDIA's management library (loaded when first read)
    heat.c            temperatures and fans: each one Windows lets a program read, and why not for the others
    changes.c         the power plan, the power mode and a program's priority (in a program that starts with
                      'allow hardware changes'), each put back by a guard when the program ends

It is built once into an .obj (kept in Alankar's cache) and linked into a program that uses the pillar, with the
Windows libraries it calls; nothing needs installing.

For Linux (linux_inputs), the same readings come from /proc and /sys:

    system_linux.c          the processor, memory, drives, battery, network and running programs
    system_linux_card.c     NVIDIA graphics cards, through NVIDIA's management library (libnvidia-ml.so.1)
    system_linux_heat.c     temperatures and fans (hwmon, thermal zones), and why not, where Linux isn't told
    system_linux_changes.c  the power mode (power-profiles-daemon) and priorities (nice), each put back by a guard;
                            Linux has no power plans, and says so

Built by Zig, as one file that needs nothing installed (musl, static); a program that reads graphics cards,
temperatures or fans is linked with glibc instead, so it can load NVIDIA's library as it reads one (as on Windows).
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


LINUX = HERE / "system_linux.c"
LINUX_PARTS = ["system_linux_card.c", "system_linux_heat.c", "system_linux_changes.c"]  # (what it includes)


def linux_inputs() -> list:
    """The bridge, built for Linux by Zig (for glibc, when the program loads NVIDIA's library: see loads_nvml)."""
    from ..linux import compile_bridge
    return [compile_bridge(LINUX, flags=[f"-I{HERE}"], parts=[HERE / name for name in LINUX_PARTS])]
