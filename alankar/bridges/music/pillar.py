"""The sound and music pillar's kinds of value and operations, and the bridge function each becomes (music.c).

    a note "A4" for 2 beats                  (or 'for 0.5 seconds')                   a sound
    a chord "C major" for 1 beat             ("Am", "G7", "Fmaj7", "Dm7", "Bdim", ...)  a sound
    a tune "C4 D4 E4:2 - [C major]:4"        notes (':' beats), rests, notes together  a sound
    a rhythm "k.h.s.h."                      k kick, s snare, h hi-hat, c clap, . rest  a sound
        (each may end 'on the piano' (organ, flute, guitar, bell, plain; a rhythm's 'x' on the drum, snare, hihat or
        clap) and 'at 100 beats a minute'; the usual is the piano, the drum, and 120)
    clip faded in over 1 second              clip faded out over 2 seconds             a sound
    the pitch of clip                        hertz, note ("A4"; "" if none), cents      a pitch
    the notes in clip                        each: note, hertz, start, length           a list of notes heard
    the tempo of clip                        beats a minute (0: no steady beat)         a decimal
    the note of 440 hertz                    "A4"                                       text
    the frequency of the note "A4"           440                                        a decimal

The sounds are the signals pillar's (32,000 samples a second, one channel): 'plus' mixes them, 'joined with' puts
one after another, 'times' makes one louder or quieter, 'save clip to "tune.wav"' saves one, and 'play clip' plays
one (the speech pillar's).
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, RecordKind
from ..signals.pillar import NUMBER, SOUND

PITCH = RecordKind("pitch", (("hertz", Kind.DECIMAL), ("note", Kind.TEXT), ("cents", Kind.DECIMAL)))
NOTE_HEARD = RecordKind("note heard", (("note", Kind.TEXT), ("hertz", Kind.DECIMAL), ("start", Kind.DECIMAL),
                                       ("length", Kind.DECIMAL)))
RECORDS = (PITCH, NOTE_HEARD)

INSTRUMENTS = ("piano", "organ", "flute", "guitar", "bell", "plain")
DRUMS = ("drum", "kick", "snare", "hihat", "hat", "clap")
USUAL_TEMPO = 120


@dataclass(frozen=True)
class Operation:
    symbol: str
    takes: tuple
    gives: object
    words: str


OPERATIONS = {
    "note": Operation("alk_mu_note", (Kind.TEXT, NUMBER, Kind.WHOLE, NUMBER, Kind.TEXT), SOUND, "a note ... for"),
    "chord": Operation("alk_mu_chord", (Kind.TEXT, NUMBER, Kind.WHOLE, NUMBER, Kind.TEXT), SOUND, "a chord ... for"),
    "tune": Operation("alk_mu_tune", (Kind.TEXT, NUMBER, Kind.TEXT), SOUND, "a tune"),
    "rhythm": Operation("alk_mu_rhythm", (Kind.TEXT, NUMBER, Kind.TEXT), SOUND, "a rhythm"),
    "fade": Operation("alk_mu_fade", (SOUND, NUMBER, Kind.WHOLE), SOUND, "faded in over / faded out over"),
    "pitch": Operation("alk_mu_pitch", (SOUND,), PITCH, "the pitch of"),
    "notes": Operation("alk_mu_notes", (SOUND,), ListKind(NOTE_HEARD), "the notes in"),
    "tempo": Operation("alk_mu_tempo", (SOUND,), Kind.DECIMAL, "the tempo of"),
    "note of": Operation("alk_mu_note_of", (NUMBER,), Kind.TEXT, "the note of ... hertz"),
    "frequency of": Operation("alk_mu_frequency_of", (Kind.TEXT,), Kind.DECIMAL, "the frequency of the note"),
}


def music_nodes(sentences):
    from ...checker.checker import _every_node
    from ...reader.tree import MusicValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, MusicValue):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from music_nodes(sentence.body)


def uses_music(sentences) -> bool:
    return next(music_nodes(sentences), None) is not None
