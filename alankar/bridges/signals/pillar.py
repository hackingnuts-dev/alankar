"""The signals pillar's kinds of value and operations, and the bridge function each becomes.

    a recording of 3 seconds from the microphone       the next 3 seconds it hears (32,000 samples a second),
                                                        cleaned up by Windows for a voice
    a raw recording of 3 seconds from the microphone   the same, as the microphone gives it (for music: a held
                                                        note isn't taken for noise and faded out)
    a sound from "call.wav"                             a WAV file's sound (its channels averaged)
    a tone of 440 hertz for 2 seconds                   (and 'at -20 decibels'; the usual is -12)
    a sweep from 500 to 4000 hertz for 2 seconds        a tone that rises (or falls) evenly
    a noise for 1 second                                white noise, the same every run
    a silence for 1 second
    the part of clip from 1 to 2.5 seconds
    a plus b (heard together), a joined with b (one after the other), a times 0.5 (quieter)
    the strongest frequency of clip                     in hertz
    the frequencies of clip                             its peaks, the strongest first: hertz, strength (decibels)
    the events in clip                                  where something is heard: start, end, length, loudness,
                                                        frequency
    the birds in clip                                   the birds heard, named by a trained model (BirdNET+ V3.0):
                                                        name, scientific name, group, confidence (%), start, end
    the sounds in clip                                  everything it names: birds, insects, frogs, mammals, and
                                                        other sounds (a siren, an engine, music)
        (either may end 'with at least 80 percent confidence'; the usual is 50)

and the sentences:

    save clip to "clip.wav"                             a WAV file (16 bits, mono, at the sound's own rate)
    stop listening                                      the microphone is turned off

A sound is a record (length in seconds, rate in samples a second, loudness in decibels, and its samples, which the
program holds but can't look inside). Each operation is one call into the bridge (signals_bridge.c, built into the
program), with the shape of a bridge call, as the security pillar's are, so the checker, the translator and the
back end each need one rule for all of them.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, OutsideKind, RecordKind
from ..outside import register_text

SAMPLES = OutsideKind("samples", "a sound's samples")
SOUND = RecordKind("sound", (("length", Kind.DECIMAL), ("rate", Kind.WHOLE), ("loudness", Kind.DECIMAL),
                             ("samples", SAMPLES)))
FREQUENCY = RecordKind("frequency", (("hertz", Kind.DECIMAL), ("strength", Kind.DECIMAL)))
EVENT = RecordKind("event", (("start", Kind.DECIMAL), ("end", Kind.DECIMAL), ("length", Kind.DECIMAL),
                             ("loudness", Kind.DECIMAL), ("frequency", Kind.DECIMAL)))
HEARD = RecordKind("sound heard", (("name", Kind.TEXT), ("scientific name", Kind.TEXT), ("group", Kind.TEXT),
                                   ("confidence", Kind.DECIMAL), ("start", Kind.DECIMAL), ("end", Kind.DECIMAL)))
RECORDS = (SOUND, FREQUENCY, EVENT, HEARD)

register_text("samples", "alk_sig_samples_text")

NUMBER = "number"      # takes: a whole or decimal number (given to the bridge as a decimal)
USUAL_LOUDNESS = -12   # decibels: a made-up sound's, unless 'at ... decibels' says
USUAL_CONFIDENCE = 50  # percent: the least a sound heard is named with, unless 'with at least ... percent' says


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # what each value must be: a kind, or NUMBER
    gives: object        # the kind of its answer (None: it gives nothing back)
    words: str           # how it is written, for messages


OPERATIONS = {
    "record": Operation("alk_sig_record", (NUMBER, NUMBER), SOUND, "a recording of ... seconds from the microphone"),
    "load": Operation("alk_sig_load", (Kind.TEXT,), SOUND, "a sound from"),
    "tone": Operation("alk_sig_tone", (NUMBER, NUMBER, NUMBER), SOUND, "a tone of ... hertz for ... seconds"),
    "sweep": Operation("alk_sig_sweep", (NUMBER, NUMBER, NUMBER, NUMBER), SOUND,
                       "a sweep from ... to ... hertz for ... seconds"),
    "noise": Operation("alk_sig_noise", (NUMBER, NUMBER), SOUND, "a noise for ... seconds"),
    "silence": Operation("alk_sig_silence", (NUMBER,), SOUND, "a silence for ... seconds"),
    "part": Operation("alk_sig_part", (SOUND, NUMBER, NUMBER), SOUND, "the part of ... from ... to ... seconds"),
    "join": Operation("alk_sig_join", (SOUND, SOUND), SOUND, "joined with"),
    "mix": Operation("alk_sig_mix", (SOUND, SOUND), SOUND, "plus"),
    "scale": Operation("alk_sig_scale", (SOUND, NUMBER), SOUND, "times"),
    "strongest": Operation("alk_sig_strongest", (SOUND,), Kind.DECIMAL, "the strongest frequency of"),
    "frequencies": Operation("alk_sig_frequencies", (SOUND,), ListKind(FREQUENCY), "the frequencies of"),
    "events": Operation("alk_sig_events", (SOUND,), ListKind(EVENT), "the events in"),
    "identify": Operation("alk_sig_identify", (SOUND, NUMBER, Kind.WHOLE), ListKind(HEARD), "the birds in"),
    # (the sentences)
    "save": Operation("alk_sig_save", (SOUND, Kind.TEXT), None, "save ... to"),
    "stop listening": Operation("alk_sig_stop_listening", (), None, "stop listening"),
}


def signal_nodes(sentences):
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, BinaryOp, SignalStep, SignalValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, (SignalValue, SignalStep)):
            yield node
        elif isinstance(node, AiStep) and node.op == "sound save":
            yield node
        elif isinstance(node, BinaryOp) and str(getattr(node, "kind", "")) == "sound":
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from signal_nodes(sentence.body)


def identifies(sentences) -> bool:
    """Does the program name what it hears (so it needs ONNX Runtime and the sound model)?"""
    from ...reader.tree import SignalValue
    return any(isinstance(node, SignalValue) and node.op == "identify" for node in signal_nodes(sentences))


def records(sentences) -> bool:
    """Does the program record from the microphone (so, on Linux, it needs the sound server's library)?"""
    from ...reader.tree import SignalValue
    return any(isinstance(node, SignalValue) and node.op == "record" for node in signal_nodes(sentences))


def first_signals_line(sentences):
    """The first line that uses the pillar (in taught sentences too), or None."""
    return next((node.line for node in signal_nodes(sentences)), None)


def uses_signals(sentences) -> bool:
    return first_signals_line(sentences) is not None
