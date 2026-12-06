"""The AI pillar's sentences and values, and the bridge function each becomes.

    create a network called reader with layers of 784, 128 and 10
    training is the handwritten digits for training
    train reader on training 5 times
    show the accuracy of reader on testing
    ask reader about the picture "seven.png" and call it guess
    save reader to digits.net
    load the network from digits.net and call it reader

Each is one call into alankar_torch.dll (torch_bridge.cpp), all with the same shape, so the checker, the
translator and the back end each need one rule for all of them, driven by OPERATIONS.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, OutsideKind
from ..outside import register_text

NETWORK = OutsideKind("network", "a network")
DATA = OutsideKind("data set", "a data set")
NUMBERS = "numbers"            # a list of whole or decimal numbers (the bridge is told which)
ROWS = "rows"                  # a list of lists of whole or decimal numbers (likewise)

register_text("network", "alk_ai_network_text")
register_text("data set", "alk_ai_data_text")


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # the kinds of the values written in the program (NUMBERS/ROWS: either kind of number)
    gives: object        # the kind of its answer (None: nothing)
    words: str           # how the sentence starts, for messages


OPERATIONS = {
    "create": Operation("alk_ai_network_new", (ListKind(Kind.WHOLE),), NETWORK, "create a network"),
    "load": Operation("alk_ai_load", (Kind.TEXT,), NETWORK, "load the network from"),
    "save": Operation("alk_ai_save", (NETWORK, Kind.TEXT), None, "save"),
    "train": Operation("alk_ai_train", (NETWORK, DATA, Kind.WHOLE), None, "train"),
    "ask": Operation("alk_ai_ask", (NETWORK, NUMBERS), Kind.WHOLE, "ask"),
    "ask picture": Operation("alk_ai_ask_picture", (NETWORK, Kind.TEXT), Kind.WHOLE, "ask ... about the picture"),
    "accuracy": Operation("alk_ai_accuracy", (NETWORK, DATA), Kind.DECIMAL, "the accuracy of"),
    "digits": Operation("alk_ai_digits", (), DATA, "the handwritten digits"),
    "data": Operation("alk_ai_data_from_lists", (ROWS, ListKind(Kind.WHOLE)), DATA, "a data set from"),
    "device": Operation("alk_ai_device", (), Kind.TEXT, "where networks run"),
}


OTHER_PILLARS_SAVES = ("sound save", "shape save", "health save", "picture save", "map save", "cloud save",
                       "calendar save", "document save")  # 'save ... to': a sound's, a shape's, a heart
#                                                                    signal's (they need no network)


def first_ai_line(sentences):
    """The first line that uses a network or a data set (in taught sentences too), or None."""
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, AiValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, AiValue) or (isinstance(node, AiStep) and node.op not in OTHER_PILLARS_SAVES):
            return node.line
    for sentence in sentences:
        if isinstance(sentence, Teach) and (line := first_ai_line(sentence.body)) is not None:
            return line
    return None


def uses_ai(sentences) -> bool:
    """Does the program use a network or a data set anywhere (in its taught sentences too)?"""
    return first_ai_line(sentences) is not None
