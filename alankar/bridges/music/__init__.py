"""The sound and music pillar's bridge (music.c): notes, chords, tunes and rhythms made as sounds, sounds faded in
and out, and the pitch, notes and tempo heard in a sound. Its sounds are the signals pillar's, so a program that
uses this pillar is linked with that pillar's bridge too (to record, save and mix them), and with the speech
pillar's to play them. Only the C library is used: nothing is downloaded.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / "music.c"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/utf-8", "/fp:precise", "/we4013", "/we4047",
         "/we4024"]


def bridge_object() -> Path:
    from ..build import compile_once
    return compile_once(SOURCE, FLAGS)


def link_inputs() -> list:
    return [bridge_object()]


def linux_inputs() -> list:
    """The same, built for Linux by Zig."""
    from ..linux import compile_bridge
    return [compile_bridge(SOURCE)]
