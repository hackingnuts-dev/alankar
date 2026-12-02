"""The web pillar's bridge: a website served by the program itself (web_bridge.c, on Windows sockets).

    web_bridge.c   built once into web_bridge.obj (kept in Alankar's cache), and linked into a program that serves
                   a website, with Windows' ws2_32 (its sockets): the website is part of the program's one .exe.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
BRIDGE = HERE / "web_bridge.c"
BRIDGE_FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-"]
SYSTEM_LIBRARIES = ["ws2_32.lib", "bcrypt.lib", "winhttp.lib"]


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(BRIDGE, BRIDGE_FLAGS)


def link_inputs() -> list:
    """What a program that serves a website is linked with."""
    return [bridge_object(), *SYSTEM_LIBRARIES]
