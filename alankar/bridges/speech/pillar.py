"""The speech and language pillar's operations, and the bridge function each becomes.

    the words in clip                     what was said, as text (English or Hindi, whichever it sounds more like;
                                          Hindi is always written in Devanagari, even when Whisper hears Urdu)
    the Hindi words in clip               (or English: when the language is known, it is heard more surely)
    clip turned into Hindi text           the same, written the other way round ('turned into text': either)
    the language spoken in clip           "English", "Hindi", ... (whichever it sounds like)
    note translated into Hindi            on this computer (Opus-MT); "into English" too
    note translated into French by the AI any language, by the AI ('ask the AI': OPENROUTER_API_KEY)
    the speech of note                    a sound: the text read aloud by a Windows voice (in Hindi if it is
                                          written in Devanagari); 'the speech of note in Hindi' says which
    the command in heard out of commands  whichever of the commands (a list of text) was said, or "" if none was
    the voices on this computer           each Windows voice's name and language
    the name of the microphone            the microphone recordings are made with, as Windows names it ("" if none)

and the sentences 'read note aloud' (through the speakers; 'read note aloud in Hindi') and 'play clip' (a sound, such
as a recording from the microphone, through the speakers).

A clip is the signals pillar's sound (alankar/bridges/signals): 'a recording of 5 seconds from the microphone', or
'a sound from "note.wav"'. Each operation is one call into the bridge (alankar/bridges/speech).
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind
from ..signals.pillar import SOUND

LANGUAGES = ("English", "Hindi")


@dataclass(frozen=True)
class Operation:
    symbol: str             # the bridge's function
    takes: tuple            # the kind of each value
    gives: object           # the kind of its answer (None: it gives nothing back)
    words: str              # how it is written, for messages
    hears: bool = False     # uses Whisper (whisper.cpp)
    translates: bool = False  # uses Opus-MT (ONNX Runtime)


OPERATIONS = {
    "words": Operation("alk_sp_words", (SOUND, Kind.TEXT), Kind.TEXT, "the words in", hears=True),
    "language": Operation("alk_sp_language", (SOUND,), Kind.TEXT, "the language spoken in", hears=True),
    "translate": Operation("alk_sp_translate", (Kind.TEXT, Kind.TEXT), Kind.TEXT, "... translated into",
                           translates=True),
    "speech": Operation("alk_sp_speech", (Kind.TEXT, Kind.TEXT), SOUND, "the speech of"),
    "command": Operation("alk_sp_command", (Kind.TEXT, ListKind(Kind.TEXT)), Kind.TEXT,
                         "the command in ... out of"),
    "voices": Operation("alk_sp_voices", (), ListKind(Kind.TEXT), "the voices on this computer"),
    "microphone": Operation("alk_sp_microphone", (), Kind.TEXT, "the name of the microphone"),
    "translate by ai": Operation("", (Kind.TEXT, Kind.TEXT), Kind.TEXT, "... translated into ... by the AI"),
    # (the sentences)
    "speak": Operation("alk_sp_speak", (Kind.TEXT, Kind.TEXT), None, "read ... aloud"),
    "play sound": Operation("alk_sp_play", (SOUND,), None, "play"),
}


def speech_nodes(sentences):
    """Every node of the pillar's in these steps (and in taught sentences)."""
    from ...checker.checker import _every_node
    from ...reader.tree import GameStep, SpeechStep, SpeechValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, (SpeechValue, SpeechStep)) or (isinstance(node, GameStep) and node.op == "play sound"):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from speech_nodes(sentence.body)


def _ops(sentences) -> set[str]:
    from ...reader.tree import GameStep
    return {"play sound" if isinstance(node, GameStep) else node.op for node in speech_nodes(sentences)}


def uses_speech(sentences) -> bool:
    return next(speech_nodes(sentences), None) is not None


def hears(sentences) -> bool:
    """Does the program hear speech (so it needs whisper.cpp and Whisper)?"""
    return any(OPERATIONS[op].hears for op in _ops(sentences))


def translates(sentences) -> bool:
    """Does the program translate on this computer (so it needs Opus-MT and ONNX Runtime)?"""
    return any(OPERATIONS[op].translates for op in _ops(sentences))


VOICE_OPS = {"speak", "speech", "voices"}
SOUND_OPS = {"play sound", "microphone"}


def speaks(sentences) -> bool:
    """Does the program use a voice (reading aloud, the speech of a text, the voices)? On Linux: eSpeak NG and
    speech-dispatcher, and the sound server."""
    return bool(_ops(sentences) & VOICE_OPS)


def plays(sentences) -> bool:
    """Does the program play a sound, or ask for the microphone's name? On Linux: the sound server (libpulse)."""
    return bool(_ops(sentences) & SOUND_OPS)
