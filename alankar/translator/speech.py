"""Translating the speech and language pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/speech); a translation by the AI is a question to it ('ask the AI'), asking for the translation
alone."""

from __future__ import annotations

from ..bridges.speech.pillar import OPERATIONS
from ..kinds import Kind
from . import instructions as ins
from .instructions import Constant

ASK = ("Translate the text after the line of dashes into {language}. Answer with the translation alone: no "
       "explanation, no quotation marks, nothing before or after it. Keep its line breaks.\n----------\n")


def call(translator, op: str, values: list):
    operation = OPERATIONS[op]
    given = tuple(translator.value(value) for value in values)
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, given))
    translator.after_risky()  # no model, no voice for the language, a sound it can't hear, ...
    return target


def value(translator, expr):
    if expr.op == "translate by ai":
        text, language = expr.values
        asked = translator.calculate("join", Constant(Kind.TEXT, ASK.format(language=language.value)),
                                     translator.as_text(translator.value(text)), Kind.TEXT)
        answer = translator.text_tool("ask_ai", Kind.TEXT, asked)
        translator.after_risky()  # no key, no internet, a refusal
        return answer
    return call(translator, expr.op, expr.values)


def step(translator, sentence) -> None:
    call(translator, sentence.op, sentence.values)
