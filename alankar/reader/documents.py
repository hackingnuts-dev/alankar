"""Reading the documents and print pillar's values and sentences (alankar/bridges/documents/pillar.py).

Before a value:

    a new document                  a new landscape document         ... on letter paper (A4, A5, A3, legal)
    a new document of 100 by 150 millimetres                         a new sheet of 3 by 7 labels (on letter paper)
    the text of the PDF F           the pages of the PDF F
    the printers on this computer   the default printer

and the parts, written only in 'add ... to report' (the checker says so anywhere else):

    the heading X                   the subheading X                 the text X        the bold text X
                                    (each may end 'on the right', 'in the middle' or 'on the left')
    the table of X                  ..., with the headings "Item", "Price"
    the bar chart of X              the line chart of X              the pie chart of X        ..., titled "Sales"
    the picture F                   the picture F 40 millimetres wide (and 'on the right', 'in the middle')
    the footer X                    a new page                       a line across

Sentences (patterns/core.patterns: 'printing'):
    print the PDF F                 print the PDF F on the printer P            print the PDF F to the file G"""

from __future__ import annotations

from .lexer import SourceLine, TokenKind
from .tree import DocumentStep, DocumentValue, NumberLiteral, TextLiteral

UNITS = ("millimetres", "millimeters", "mm")
PAPERS = {"a4": "A4", "a5": "A5", "a3": "A3", "letter": "letter", "legal": "legal"}


def _number(parser, value: int) -> NumberLiteral:
    return NumberLiteral(parser.line, value, span=parser.span(max(parser.i - 1, 0)))


def _text(parser, value: str) -> TextLiteral:
    return TextLiteral(parser.line, value, span=parser.span(max(parser.i - 1, 0)))


def _comma(parser, *words: str) -> bool:
    """At these words, or at a comma and then them? (moved past them if so)"""
    at = parser.i
    if at < len(parser.tokens) and parser.tokens[at].kind is TokenKind.COMMA:
        at += 1
    if all(at + k < len(parser.tokens) and parser.tokens[at + k].kind is TokenKind.WORD
           and parser.tokens[at + k].value == w for k, w in enumerate(words)):
        parser.i = at + len(words)
        return True
    return False


def _paper(parser) -> str:
    """'on letter paper', or "" (the bridge's A4)."""
    if parser.word() == "on" and parser.word(1) in PAPERS and parser.word(2) == "paper":
        paper = PAPERS[parser.word(1)]
        parser.i += 3
        return paper
    return ""


def _aligned(parser) -> int:
    """'on the right' 2, 'in the middle' 1, 'on the left' 0 (or nothing: 0)."""
    for words, where in ((("on", "the", "right"), 2), (("in", "the", "middle"), 1), (("on", "the", "left"), 0),
                         (("centred",), 1), (("centered",), 1)):
        if _comma(parser, *words):
            return where
    return 0


def documents_value(parser, start: int):
    """One of the pillar's values starting here, or None (and the parser where it was)."""
    line = parser.line
    if parser.at("a", "new"):
        return _new(parser, start)
    if parser.at("a", "line", "across"):
        parser.i += 3
        return DocumentValue(line, "line", [], span=parser.span(start))
    if parser.word() != "the":
        return None
    if parser.at("the", "text", "of", "the", "pdf") or parser.at("the", "pages", "of", "the", "pdf"):
        op = "pdf text" if parser.word(1) == "text" else "pdf pages"
        parser.i += 5
        return DocumentValue(line, op, [parser.file_name()], span=parser.span(start))
    if parser.at("the", "printers", "on", "this", "computer"):
        parser.i += 5
        return DocumentValue(line, "printers", [], span=parser.span(start))
    if parser.at("the", "default", "printer"):
        parser.i += 3
        return DocumentValue(line, "default printer", [], span=parser.span(start))
    for words, op, level, bold in ((("the", "heading"), "heading", 1, 1), (("the", "subheading"), "heading", 2, 1),
                                   (("the", "bold", "text"), "text", 0, 1), (("the", "text"), "text", 0, 0)):
        if parser.at(*words) and parser.i + len(words) < len(parser.tokens) and \
                parser.word(len(words)) not in ("from", "in", "of", "at"):  # (the text from the bytes b, ...)
            parser.i += len(words)
            text = parser.join()
            where = _aligned(parser)
            third = _number(parser, level if op == "heading" else bold)
            return DocumentValue(line, op, [text, third, _number(parser, where)], span=parser.span(start))
    if parser.at("the", "table", "of"):
        parser.i += 3
        rows = parser.join()
        headings = None
        if _comma(parser, "with", "the", "headings") or _comma(parser, "with", "the", "columns"):
            headings = _list_after(parser)
        return DocumentValue(line, "table", [rows, headings], span=parser.span(start))
    if parser.word(1) in ("bar", "line", "pie") and parser.word(2) == "chart" and parser.word(3) == "of":
        kind = parser.word(1)
        parser.i += 4
        numbers = parser.join()
        title = _text(parser, "")
        if _comma(parser, "titled") or _comma(parser, "called"):
            title = parser.join()
        return DocumentValue(line, "chart", [_text(parser, kind), numbers, title], span=parser.span(start))
    if parser.at("the", "picture") and parser.i + 2 < len(parser.tokens):
        parser.i += 2
        file = parser.file_name()
        width = _number(parser, 0)
        unit = next((j for j in range(parser.i + 1, len(parser.tokens) - 1)
                     if parser.tokens[j].kind is TokenKind.WORD and parser.tokens[j].value in UNITS
                     and parser.tokens[j + 1].kind is TokenKind.WORD and parser.tokens[j + 1].value == "wide"), None)
        if unit is not None:  # '40 millimetres wide' (read here: the design pillar reads '40 millimetres' as a length)
            from .values import read_value
            width = read_value(parser.tokens[parser.i:unit], line)
            parser.i = unit + 2
        where = _aligned(parser)
        return DocumentValue(line, "picture", [file, width, _number(parser, where)], span=parser.span(start))
    if parser.at("the", "footer") and parser.i + 2 < len(parser.tokens):
        parser.i += 2
        return DocumentValue(line, "footer", [parser.join()], span=parser.span(start))
    return None


def _list_after(parser):
    """"Item", "Quantity", "Price" (or a name holding a list), after 'with the headings'."""
    from .tree import ListLiteral
    start = parser.i
    first = parser.join()
    items = [first]
    while parser.i < len(parser.tokens) and parser.tokens[parser.i].kind is TokenKind.COMMA and \
            parser.i + 1 < len(parser.tokens) and parser.tokens[parser.i + 1].kind is TokenKind.TEXT:
        parser.i += 1
        items.append(parser.join())
    if len(items) == 1 and first.__class__.__name__ != "TextLiteral":
        return first
    return ListLiteral(parser.line, items, span=parser.span(start))


def _new(parser, start: int):
    line = parser.line
    if parser.at("a", "new", "page"):
        parser.i += 3
        return DocumentValue(line, "page", [], span=parser.span(start))
    if parser.at("a", "new", "sheet", "of"):
        back = parser.i
        parser.i += 4
        across = parser.unary()
        if not parser.at("by"):
            parser.i = back
            return None
        parser.i += 1
        down = parser.unary()
        if not parser.at("labels"):
            parser.i = back
            return None
        parser.i += 1
        paper = _paper(parser)
        return DocumentValue(line, "labels", [across, down, _text(parser, paper)], span=parser.span(start))
    landscape = 0
    if parser.at("a", "new", "landscape", "document"):
        landscape = 1
        parser.i += 4
    elif parser.at("a", "new", "document"):
        parser.i += 3
    else:
        return None
    paper = _paper(parser)
    width, height = _number(parser, 0), _number(parser, 0)
    if parser.at("of"):
        back = parser.i
        parser.i += 1
        by = next((j for j in range(parser.i, len(parser.tokens)) if parser.tokens[j].kind is TokenKind.WORD
                   and parser.tokens[j].value == "by"), None)
        unit = next((j for j in range(by or parser.i, len(parser.tokens)) if parser.tokens[j].kind is TokenKind.WORD
                     and parser.tokens[j].value in UNITS), None)
        if by is None or unit is None:
            parser.i = back
        else:  # (read here: the design pillar reads '150 millimetres' as a length)
            from .values import read_value
            width = read_value(parser.tokens[parser.i:by], line)
            height = read_value(parser.tokens[by + 1:unit], line)
            parser.i = unit + 1
    return DocumentValue(line, "new", [_text(parser, paper), _number(parser, landscape), width, height],
                         span=parser.span(start))


# --- the sentences ------------------------------------------------------------------------------------------------

def build_printing(line: SourceLine, captured, patterns) -> DocumentStep:
    """print the PDF F; print the PDF F on the printer P; print the PDF F to the file G."""
    from .matcher import read_file_name
    from .values import read_value
    span = line.tokens[-1].span
    file = read_file_name(captured["value"], line)
    printer = TextLiteral(line, "", span=span)
    copy = TextLiteral(line, "", span=span)
    if "value2" in captured:
        at = next(k for k, token in enumerate(line.tokens) if token is captured["value2"][0])
        if line.tokens[at - 1].kind is TokenKind.WORD and line.tokens[at - 1].value == "printer":
            printer = read_value(captured["value2"], line)
        else:
            copy = read_file_name(captured["value2"], line)
    return DocumentStep(line, "print", [file, printer, copy])


BUILDERS = {"printing": build_printing}
