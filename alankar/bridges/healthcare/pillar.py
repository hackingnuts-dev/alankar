"""The healthcare pillar's kinds of value and operations, and the bridge function each becomes.

Everything here is for learning and prototypes, never diagnosis: every program that uses the pillar shows
"Educational tool, not a medical device" when it starts, and in each window and picture it makes.

    a heart signal from "100.hea"                       an ECG: a WFDB record (NAME.hea with NAME.dat, and NAME.atr's
                                                        marked beats if it is there) or an EDF file (.edf)
    a made up heart signal of 72 beats a minute for 30 seconds
                                                        (and 'with an early beat every 6 beats'), for tests and
                                                        learning
    the beats in ecg                                    each beat found: time, interval, rate, width, irregular, why
    the irregular beats in ecg                          only those that look irregular (early, after a long pause, an
                                                        unusual shape, wide)
    the heart rate of ecg                               beats a minute (from the median interval between beats)
    the marked beats in ecg                             the beats someone marked in the recording: time, label,
                                                        meaning
    the part of ecg from 10 to 20 seconds               (the signals pillar's words)

and the sentences:

    show ecg in a window                                the trace, live, as a monitor shows it, with its beats and
                                                        heart rate (the design pillar's words; needs raylib)
    save ecg to "trace.png"                             a picture of the trace (up to its first minute), on ECG paper

A heart signal is a record (length in seconds, rate in samples a second, leads (how many the file has), lead (the
one read, the first), and its samples, which the program holds but can't look inside). Each operation is one call
into the bridge (healthcare_bridge.c, built into the program).
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, OutsideKind, RecordKind
from ..outside import register_text

NOTICE = "Educational tool, not a medical device"

HEART_SAMPLES = OutsideKind("heart samples", "a heart signal's samples")
HEART = RecordKind("heart signal", (("length", Kind.DECIMAL), ("rate", Kind.DECIMAL), ("leads", Kind.WHOLE),
                                    ("lead", Kind.TEXT), ("samples", HEART_SAMPLES)))
BEAT = RecordKind("beat", (("time", Kind.DECIMAL), ("interval", Kind.DECIMAL), ("rate", Kind.DECIMAL),
                           ("width", Kind.DECIMAL), ("irregular", Kind.YES_NO), ("why", Kind.TEXT)))
MARKED = RecordKind("marked beat", (("time", Kind.DECIMAL), ("label", Kind.TEXT), ("meaning", Kind.TEXT)))
RECORDS = (HEART, BEAT, MARKED)

register_text("heart samples", "alk_hc_samples_text")

NUMBER = "number"      # takes: a whole or decimal number (given to the bridge as a decimal)


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # what each value must be: a kind, or NUMBER
    gives: object        # the kind of its answer (None: it gives nothing back)
    words: str           # how it is written, for messages
    view: bool = False   # drawn with raylib (healthcare_view.c)


OPERATIONS = {
    "load": Operation("alk_hc_load", (Kind.TEXT,), HEART, "a heart signal from"),
    "made up": Operation("alk_hc_made_up", (NUMBER, NUMBER, Kind.WHOLE), HEART,
                         "a made up heart signal of ... beats a minute for ... seconds"),
    "beats": Operation("alk_hc_beats", (HEART,), ListKind(BEAT), "the beats in"),
    "irregular": Operation("alk_hc_irregular", (HEART,), ListKind(BEAT), "the irregular beats in"),
    "rate": Operation("alk_hc_rate", (HEART,), Kind.DECIMAL, "the heart rate of"),
    "marked": Operation("alk_hc_marked", (HEART,), ListKind(MARKED), "the marked beats in"),
    "part": Operation("alk_hc_part", (HEART, NUMBER, NUMBER), HEART, "the part of ... from ... to ... seconds"),
    # (the sentences)
    "view heart": Operation("alk_hc_view_heart", (HEART, Kind.TEXT), None, "show ... in a window", view=True),
    "save heart": Operation("alk_hc_save_heart", (HEART, Kind.TEXT), None, "save ... to", view=True),
}


def health_nodes(sentences):
    """Every node of the pillar's in these steps (and in taught sentences)."""
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, DesignStep, HealthValue, SignalValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, HealthValue):
            yield node
        elif isinstance(node, (AiStep, DesignStep)) and node.op in ("health view", "health save"):
            yield node
        elif isinstance(node, SignalValue) and node.op == "health part":
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from health_nodes(sentence.body)


def first_health_line(sentences):
    return next((node.line for node in health_nodes(sentences)), None)


def uses_healthcare(sentences) -> bool:
    return first_health_line(sentences) is not None


def draws(sentences) -> bool:
    """Does the program show a window or save a picture (so it needs raylib)?"""
    from ...reader.tree import AiStep, DesignStep
    return any(isinstance(n, (AiStep, DesignStep)) and n.op in ("health view", "health save")
               for n in health_nodes(sentences))
