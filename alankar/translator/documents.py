"""Translating the documents and print pillar: each of its values and sentences is one call into its bridge
(alankar/bridges/documents); 'add X to report' is the call for the part the checker worked out, given the document
first. Printing is three steps: the question (which PDF, how many pages, which printer), asked with the program's
own 'ask', and the printing, which happens only if the answer was yes; then what happened is shown."""

from __future__ import annotations

from ..bridges.documents.pillar import OPERATIONS, TEXTS
from ..kinds import Kind
from . import instructions as ins
from .instructions import Constant


def call(translator, op: str, given: list):
    operation = OPERATIONS[op]
    target = translator.temporary(operation.gives) if operation.gives is not None else None
    translator.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
    translator.after_risky()  # a picture that isn't there, a PDF that can't be saved or read, no such printer, ...
    return target


def value(translator, expr):
    return call(translator, expr.op, [translator.value(v) for v in expr.values])


def _nothing(translator):
    """An empty list of text (a table with no headings, a chart with no names)."""
    made = translator.temporary(TEXTS)
    translator.out.append(ins.MakeList(made, ()))
    return made


def add(translator, sentence) -> None:
    document = translator.value(sentence.value.left)
    given = [document] + [translator.value(v) if v is not None else _nothing(translator)
                          for v in sentence.document_values]
    call(translator, sentence.document_op, given)


def save(translator, values) -> None:
    call(translator, "save", [translator.value(v) for v in values])


def step(translator, sentence) -> None:
    """print the PDF F (on the printer P, to the file G): asks first, and prints only if the answer is yes."""
    given = [translator.value(v) for v in sentence.values]
    question = call(translator, "print question", given)
    answer = translator.temporary(Kind.TEXT)
    translator.out.append(ins.AskFor(answer, translator.calculate("join", question, Constant(Kind.TEXT, " "),
                                                                  Kind.TEXT)))
    said = call(translator, "print", [*given, answer])
    translator.out.append(ins.ShowValue(said))
