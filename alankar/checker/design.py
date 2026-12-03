"""Checking the design and 3D pillar's values and sentences (alankar/bridges/design/pillar.py: OPERATIONS): each is
given values of the kinds its operation takes."""

from __future__ import annotations

from ..bridges.design.pillar import NUMBER, OPERATIONS, SHAPE
from ..errors import AlankarError
from ..kinds import Kind

NUMBERS = (Kind.WHOLE, Kind.DECIMAL)
_SAID = {NUMBER: "a number (a length, in millimetres unless a unit says otherwise)"}
_HOW = {"a shape": "Make one first: 'part is a box 10 by 20 by 5 millimetres'."}


def not_exact(checker, line, span, words: str) -> None:
    if checker.exact:
        raise AlankarError(f"'{words}' can't be used with exact decimals.", at=line,
                           why="Shapes are worked out with ordinary decimals; 'use exact decimals' keeps every decimal "
                               "in this program exact.",
                           fix="Leave out 'use exact decimals'.", span=span)


def is_shape(checker, expr) -> bool:
    """Is this value a shape (so plus and minus join and cut it)?"""
    try:
        return checker.kind_of(expr) == SHAPE
    except AlankarError:
        return False


def check_values(checker, op: str, values: list, line, span) -> None:
    """Refuse a value of the wrong kind, saying what was wanted."""
    from .checker import a
    operation = OPERATIONS[op]
    not_exact(checker, line, span, operation.words)
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        fits = given in NUMBERS if wanted is NUMBER else given == wanted
        if fits:
            continue
        written = line.text_at(value.span) if value.span else "this"
        wants = _SAID.get(wanted) or a(wanted)
        raise AlankarError(f"'{operation.words}' needs {wants} here, but '{written}' is {a(given)}.", at=line,
                           why=_HOW.get(wants, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    return OPERATIONS[expr.op].gives


def check_step(checker, step) -> None:
    """save part as "part.stl": a shape, and a file's name ending as the bridge can write."""
    check_values(checker, step.op, step.values, step.line, None)
    if step.op == "save":
        _file_ending(step.line, step.values[1])


_ENDINGS = (".stl", ".3mf", ".step", ".stp")


def _file_ending(line, name) -> None:
    from ..reader.tree import TextLiteral
    if isinstance(name, TextLiteral) and not name.value.lower().endswith(_ENDINGS):
        raise AlankarError(f"A shape is saved as an STL, 3MF or STEP file, but \"{name.value}\" ends with none of "
                           f"those.", at=line,
                           why="The ending says what is written: \".stl\" and \".3mf\" are triangles for printing, "
                               "\".step\" is the exact shape for CAD programs.",
                           fix="End the name with .stl, .3mf or .step.", span=name.span)


def save_to(checker, step) -> bool:
    """'save part to "part.stl"' is read as the AI pillar's 'save reader to digits.net'; with a shape it is this
    pillar's (and becomes a DesignStep's work). Is it?"""
    if step.op != "save" or not is_shape(checker, step.values[0]):
        return False
    step.op = "shape save"
    check_values(checker, "save", step.values, step.line, None)
    _file_ending(step.line, step.values[1])
    return True


def arithmetic(checker, expr) -> None:
    """plate plus post (joined), plate minus peg (cut): a shape on each side."""
    from .checker import a
    for side in (expr.left, expr.right):
        kind = checker.kind_of(side)
        if kind != SHAPE:
            what = "joins" if expr.op == "plus" else "cuts"
            raise AlankarError(f"With shapes, '{expr.word}' {what} two shapes, but '{expr.line.text_at(side.span)}' is "
                               f"{a(kind)}.", at=expr.line,
                               why="A shape's last length is a single number or name, so 'a sphere of radius r plus 1' "
                                   "is a sphere, plus 1.",
                               fix="Use a shape on each side. For a length that is a sum, use brackets: 'a sphere of "
                                   "radius (r plus 1)'. To move a shape, write 'part moved up by 5'.",
                               span=side.span)
    not_exact(checker, expr.line, expr.span, expr.word)
    expr.kind = SHAPE
