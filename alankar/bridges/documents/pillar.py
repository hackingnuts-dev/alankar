"""The documents and print pillar's values and sentences, and the bridge function each becomes.

Making a document:

    a new document                        A4, upright ('a new landscape document', 'on letter paper', on A5, A3 or
                                          legal paper, or 'a new document of 100 by 150 millimetres')
    a new sheet of 3 by 7 labels          (A4, or 'on letter paper'): each 'add' fills the next label (a list of
                                          text fills one, a line for each item: an address)
    add X to report                       text: a paragraph; a list of text or numbers: a list with bullets; a list
                                          of records: a table, a column for each field; a list of lists: a table
    add the heading X to report           the subheading X, the text X, the bold text X ('on the right', 'in the
                                          middle' after any of them)
    add the table of rows to report       ', with the headings "Item", "Price"' names its columns
    add the bar chart of sales to report  the line chart of, the pie chart of: a table of names to numbers, a list
                                          of numbers, or a list of records (its first text field names each, its
                                          first number field is drawn); ', titled "Sales"'
    add the picture "logo.png" to report  PNG, JPEG, BMP, GIF or TIFF; '40 millimetres wide'
    add a new page to report              add a line across to report
    add the footer "..." to report        on every page (page numbers are added when there is more than one)
    save report to "report.pdf"

Reading and printing (with PDFium: 'alankar install documents'):

    the text of the PDF "report.pdf"      every page's text, a blank line between pages
    the pages of the PDF "report.pdf"     a list: each page's text
    print the PDF "invoice.pdf"           on the default printer, after asking: nothing prints unless the answer is yes
    print the PDF "a.pdf" on the printer "Office"     print the PDF "a.pdf" to the file "copy.pdf" (Windows' own
                                          Microsoft Print to PDF, so nothing goes to paper; on Linux, a copy of
                                          its pages written by PDFium: "Alankar's own Print to PDF")
    the printers on this computer         the default printer

A document is held by the program as an outside value (a pointer to it, kept by documents_make.c); the parts added
to it are laid out on pages when it is saved. Tables and charts reach the bridge as text: the checker turns a list of
records (or a table, or a list of numbers) into its headings and rows, or its names and numbers, before the call.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, OutsideKind
from ..outside import register_text

DOCUMENT = OutsideKind("document", "a document")
TEXTS = ListKind(Kind.TEXT)
ROWS = ListKind(ListKind(Kind.TEXT))

register_text("document", "alk_doc_document_text")

PAPERS = ("a4", "a5", "a3", "letter", "legal")
ALIGNED = {"": 0, "left": 0, "middle": 1, "right": 2}
CHARTS = ("bar", "line", "pie")


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # the kind of each value it is given (after the document, for the parts)
    gives: object        # the kind of its answer (None: it gives nothing back)
    words: str           # how it is written, for messages
    reads: bool = False  # uses PDFium (documents_read.c; 'alankar install documents')


OPERATIONS = {
    "new": Operation("alk_doc_new", (Kind.TEXT, Kind.WHOLE, Kind.WHOLE, Kind.WHOLE), DOCUMENT, "a new document"),
    "labels": Operation("alk_doc_labels", (Kind.WHOLE, Kind.WHOLE, Kind.TEXT), DOCUMENT,
                        "a new sheet of ... by ... labels"),
    # the parts, each 'add ... to report': the document first, then these
    "text": Operation("alk_doc_add_text", (Kind.TEXT, Kind.WHOLE, Kind.WHOLE), None, "the text"),
    "heading": Operation("alk_doc_add_heading", (Kind.TEXT, Kind.WHOLE, Kind.WHOLE), None, "the heading"),
    "bullets": Operation("alk_doc_add_bullets", (TEXTS,), None, "a list"),
    "table": Operation("alk_doc_add_table", (TEXTS, ROWS), None, "the table of"),
    "chart": Operation("alk_doc_add_chart", (Kind.TEXT, Kind.TEXT, TEXTS, TEXTS), None, "the chart of"),
    "picture": Operation("alk_doc_add_picture", (Kind.TEXT, Kind.WHOLE, Kind.WHOLE), None, "the picture"),
    "page": Operation("alk_doc_add_page", (), None, "a new page"),
    "line": Operation("alk_doc_add_line", (), None, "a line across"),
    "footer": Operation("alk_doc_set_footer", (Kind.TEXT,), None, "the footer"),
    "save": Operation("alk_doc_save", (DOCUMENT, Kind.TEXT), None, "save ... to"),
    # reading and printing
    "pdf text": Operation("alk_doc_pdf_text", (Kind.TEXT,), Kind.TEXT, "the text of the PDF", reads=True),
    "pdf pages": Operation("alk_doc_pdf_pages", (Kind.TEXT,), TEXTS, "the pages of the PDF", reads=True),
    "print question": Operation("alk_doc_print_question", (Kind.TEXT, Kind.TEXT, Kind.TEXT), Kind.TEXT,
                                "print the PDF", reads=True),
    "print": Operation("alk_doc_print", (Kind.TEXT, Kind.TEXT, Kind.TEXT, Kind.TEXT), Kind.TEXT, "print the PDF",
                       reads=True),
    "printers": Operation("alk_doc_printers", (), TEXTS, "the printers on this computer"),
    "default printer": Operation("alk_doc_default_printer", (), Kind.TEXT, "the default printer"),
}

# The parts that are only written inside 'add ... to report'.
PARTS = ("text", "heading", "table", "chart", "picture", "page", "line", "footer")


def documents_nodes(sentences):
    """Every node of the pillar's in these steps (and in taught sentences)."""
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, DocumentStep, DocumentValue, Set, Teach
    for node in _every_node(sentences):
        if isinstance(node, (DocumentValue, DocumentStep)) or (isinstance(node, Set) and node.into_document) or \
                (isinstance(node, AiStep) and node.op == "document save"):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from documents_nodes(sentence.body)


def uses_documents(sentences) -> bool:
    return next(documents_nodes(sentences), None) is not None


def reads(sentences) -> bool:
    """Does the program read or print PDFs (so it needs PDFium)?"""
    from ...reader.tree import DocumentStep, DocumentValue
    return any(isinstance(node, (DocumentValue, DocumentStep)) and node.op in OPERATIONS
               and OPERATIONS[node.op].reads for node in documents_nodes(sentences))
