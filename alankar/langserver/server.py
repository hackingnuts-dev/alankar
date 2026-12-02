"""The Alankar language server.

Any editor that speaks the Language Server Protocol (VS Code, Neovim, Helix,
Zed, Sublime, Emacs, ...) can start this with

    python -m alankar.langserver

and talk to it over standard input/output. It gives:

  * diagnostics  - the Checker's plain-English mistakes, underlined where they are
  * code actions - "did you mean" and other quick fixes carried on each mistake
  * completion   - every sentence form from the pattern table, plus names in the file
  * hover        - what a sentence means, with an example; what a name holds

Everything comes from the compiler itself (Reader, Checker, pattern table), so
the editor can never disagree with `alankar build`.
"""

from __future__ import annotations

import re
from pathlib import Path

from lsprotocol import types as lsp
from pygls.lsp.server import LanguageServer
from pygls.workspace import TextDocument

from .. import __version__
from ..checker.checker import a as a_kind
from ..compiler import analyse
from ..errors import AlankarError
from ..reader.lexer import Token, TokenKind, is_comment, read_line
from ..reader.matcher import find_match
from ..reader.patterns import Pattern, Punct, SentenceInfo, Slot, load_table
from ..reader.values import operator_help

server = LanguageServer("alankar-language-server", __version__)

SOURCE = "alankar"


# --- Positions --------------------------------------------------------------
# The compiler counts columns in characters; LSP counts in UTF-16 units.
# pygls converts between the two at the edges, so text like नमस्ते lines up.

def _server_range(doc: TextDocument, line0: int, start: int, end: int) -> lsp.Range:
    server_range = lsp.Range(lsp.Position(line0, start), lsp.Position(line0, end))
    return doc.range_to_client_units(server_range)


def _line_text(doc: TextDocument, line0: int) -> str:
    return doc.lines[line0].rstrip("\r\n") if 0 <= line0 < len(doc.lines) else ""


def _path(doc: TextDocument):
    """Where the document is on disk, so the files it uses are found next to it (None if it isn't saved)."""
    try:
        path = Path(doc.path)
    except (TypeError, ValueError):
        return None
    return path if path.is_absolute() else None


# --- Diagnostics (red underlines) ----------------------------------------------

def problem_to_diagnostic(doc: TextDocument, problem: AlankarError) -> lsp.Diagnostic:
    line0 = (problem.line or 1) - 1
    raw = _line_text(doc, line0)
    if problem.file:  # a mistake in a file this one uses: shown on the line that uses it
        line0 = next((i for i, text in enumerate(doc.lines) if problem.file in text), 0)
        raw = _line_text(doc, line0)
        start, end = len(raw) - len(raw.lstrip()), len(raw.rstrip())
        return lsp.Diagnostic(range=_server_range(doc, line0, start, max(end, start + 1)), message=str(problem),
                              severity=lsp.DiagnosticSeverity.Warning if problem.warning else
                              lsp.DiagnosticSeverity.Error, source=SOURCE)
    if problem.span:
        start, end = problem.span
    else:  # the whole sentence, without surrounding spaces
        start, end = len(raw) - len(raw.lstrip()), len(raw.rstrip())
    return lsp.Diagnostic(
        range=_server_range(doc, line0, start, max(end, start + 1)),
        message=problem.explanation(),
        severity=(lsp.DiagnosticSeverity.Information if getattr(problem, "note", False) else
                  lsp.DiagnosticSeverity.Warning if problem.warning else lsp.DiagnosticSeverity.Error),
        source=SOURCE,
        data={"fixes": [{"title": f.title, "replacement": f.replacement} for f in problem.fixes]},
    )


def _publish(ls: LanguageServer, uri: str) -> None:
    doc = ls.workspace.get_text_document(uri)
    analysis = analyse(doc.source, _path(doc))
    problems = analysis.problems + analysis.warnings
    ls.text_document_publish_diagnostics(lsp.PublishDiagnosticsParams(
        uri=uri, version=doc.version,
        diagnostics=[problem_to_diagnostic(doc, p) for p in problems],
    ))


@server.feature(lsp.TEXT_DOCUMENT_DID_OPEN)
def did_open(ls: LanguageServer, params: lsp.DidOpenTextDocumentParams) -> None:
    _publish(ls, params.text_document.uri)


@server.feature(lsp.TEXT_DOCUMENT_DID_CHANGE)
def did_change(ls: LanguageServer, params: lsp.DidChangeTextDocumentParams) -> None:
    _publish(ls, params.text_document.uri)


@server.feature(lsp.TEXT_DOCUMENT_DID_CLOSE)
def did_close(ls: LanguageServer, params: lsp.DidCloseTextDocumentParams) -> None:
    ls.text_document_publish_diagnostics(lsp.PublishDiagnosticsParams(uri=params.text_document.uri, diagnostics=[]))


# --- Quick fixes ----------------------------------------------------------------

@server.feature(
    lsp.TEXT_DOCUMENT_CODE_ACTION,
    lsp.CodeActionOptions(code_action_kinds=[lsp.CodeActionKind.QuickFix]),
)
def code_actions(ls: LanguageServer, params: lsp.CodeActionParams) -> list[lsp.CodeAction]:
    actions = []
    for diagnostic in params.context.diagnostics:
        if diagnostic.source != SOURCE or not isinstance(diagnostic.data, dict):
            continue
        for i, fix in enumerate(diagnostic.data.get("fixes", [])):
            edit = lsp.TextEdit(range=diagnostic.range, new_text=fix["replacement"])
            actions.append(lsp.CodeAction(
                title=fix["title"],
                kind=lsp.CodeActionKind.QuickFix,
                diagnostics=[diagnostic],
                is_preferred=(i == 0),
                edit=lsp.WorkspaceEdit(changes={params.text_document.uri: [edit]}),
            ))
    return actions


# --- Help text, shared by completion and hover --------------------------------

def sentence_help(sentence: SentenceInfo) -> str:
    """Markdown describing one sentence, straight from the pattern table."""
    parts = [f"**{sentence.name.capitalize()}**: {sentence.meaning}"]
    if sentence.examples:
        parts.append("```alankar\n" + "\n".join(sentence.examples) + "\n```")
    if len(sentence.forms) > 1:
        parts.append("Can be written: " + " · ".join(f"`{f.written}`" for f in sentence.forms))
    return "\n\n".join(parts)


def _snippet(form: Pattern) -> str:
    pieces, n = [], 0
    for part in form.parts:
        if isinstance(part, Punct):
            pieces[-1] += part.mark  # 'if ${1:value}:'
            continue
        if isinstance(part, Slot):
            n += 1
            pieces.append(f"${{{n}:{part.name}}}")
        else:
            pieces.append(part.word)
    return " ".join(pieces)


# --- Completion -----------------------------------------------------------------

def _inside_text(before_cursor: str) -> bool:
    return len(re.findall(r'["“”]', before_cursor)) % 2 == 1


@server.feature(lsp.TEXT_DOCUMENT_COMPLETION, lsp.CompletionOptions(trigger_characters=[" "]))
def completion(ls: LanguageServer, params: lsp.CompletionParams) -> lsp.CompletionList:
    doc = ls.workspace.get_text_document(params.text_document.uri)
    pos = doc.position_from_client_units(params.position)
    before = _line_text(doc, pos.line)[: pos.character]
    if is_comment(before.strip()) or _inside_text(before):
        return lsp.CompletionList(is_incomplete=False, items=[])

    typing_first_word = not re.search(r"\s", before.lstrip())
    items: list[lsp.CompletionItem] = []

    # Names given a value above this line (using a name before that is a mistake).
    for info in analyse(doc.source, _path(doc)).names.values():
        if info.line - 1 < pos.line:
            items.append(lsp.CompletionItem(
                label=info.name,
                kind=lsp.CompletionItemKind.Variable,
                detail=f"{info.kind}, given a value on line {info.line}",
                sort_text=("2" if typing_first_word else "0") + info.name,
            ))

    # Windows and controls made above this line.
    for name, control in analyse(doc.source, _path(doc)).controls.items():
        if control.line.number - 1 < pos.line:
            items.append(lsp.CompletionItem(
                label=name, kind=lsp.CompletionItemKind.Field,
                detail=f"{control.what}, made on line {control.line.number}",
                sort_text=("2" if typing_first_word else "0") + name))

    # Sentences this program teaches, usable as a sentence or inside a value.
    for name, teach in analyse(doc.source, _path(doc)).taught.items():
        written = teach.line.text.rstrip(":")
        items.append(lsp.CompletionItem(
            label=name,
            label_details=lsp.CompletionItemLabelDetails(description="taught here"),
            kind=lsp.CompletionItemKind.Function,
            detail=f"taught on line {teach.line.number}: {written}",
            insert_text=f"{name} ${{1:{teach.param}}}" if teach.param else name,
            insert_text_format=lsp.InsertTextFormat.Snippet,
            sort_text="05" + name,
        ))

    if typing_first_word:
        table = load_table()
        for order, sentence in enumerate(table.sentences):
            help_text = lsp.MarkupContent(kind=lsp.MarkupKind.Markdown, value=sentence_help(sentence))
            for i, form in enumerate(sentence.forms):
                items.append(lsp.CompletionItem(
                    label=form.written,
                    label_details=lsp.CompletionItemLabelDetails(description=sentence.name.capitalize()),
                    kind=lsp.CompletionItemKind.Keyword if i == 0 else lsp.CompletionItemKind.Text,
                    detail=sentence.meaning,
                    documentation=help_text,
                    insert_text=_snippet(form),
                    insert_text_format=lsp.InsertTextFormat.Snippet,
                    filter_text=form.first_word or form.written,
                    sort_text=f"1{order:03d}{i:03d}",
                ))
    return lsp.CompletionList(is_incomplete=False, items=items)


# --- Hover ------------------------------------------------------------------------

def _function_used(analysis, word: str):
    from ..reader.tree import UseC
    return next((s.function for s in analysis.program.sentences
                 if isinstance(s, UseC) and s.function is not None and s.function.name.lower() == word), None)


def function_help(function) -> str:
    """What hovering over a C or Python function's name says: where it comes from, its kinds, and for Python
    that it runs at Python speed."""
    from ..checker.checker import a
    takes = " and ".join(a(k) for k in function.param_kinds) or "nothing"
    gives = a(function.result_kind) if function.result_kind is not None else "nothing"
    if function.bridged:
        where = (f"the Python method `{function.outside_name}`, used on the first value it is given" if function.method
                 else f"`{function.outside_name}` from Python's `{function.python}` library")
        return (f"**{function.name}**: {where}. It takes {takes} and gives back {gives}.\n\n"
                f"It runs through the Python bridge, **at Python speed** (everything else runs at full speed). "
                f"A Python error is a failure that 'try to' can handle.")
    where = f"from {function.library}" if function.library else "from the C library"
    return f"**{function.name}**: a C function {where}. It takes {takes} and gives back {gives}."


def _token_at(tokens: list[Token], column: int) -> Token | None:
    return next((t for t in tokens if t.span[0] <= column < t.span[1]), None)


@server.feature(lsp.TEXT_DOCUMENT_HOVER)
def hover(ls: LanguageServer, params: lsp.HoverParams) -> lsp.Hover | None:
    doc = ls.workspace.get_text_document(params.text_document.uri)
    pos = doc.position_from_client_units(params.position)
    try:
        line = read_line(pos.line + 1, _line_text(doc, pos.line))
    except AlankarError:
        return None
    if line is None:
        return None
    token = _token_at(line.tokens, pos.character)
    if token is None or token.kind is not TokenKind.WORD:
        return None
    where = _server_range(doc, pos.line, *token.span)
    table = load_table()

    # A word that belongs to the sentence itself (show, set, to, is, ...).
    sentence: SentenceInfo | None = None
    found = find_match(line, table.patterns)
    if found:
        pattern, captured = found
        if not any(t is token for tokens in captured.values() for t in tokens):
            sentence = table.sentence(pattern.sentence)
    elif token is line.tokens[0]:
        sentence = next((s for s in table.sentences if any(f.first_word == token.value for f in s.forms)), None)
    if sentence:
        return lsp.Hover(contents=lsp.MarkupContent(kind=lsp.MarkupKind.Markdown, value=sentence_help(sentence)),
                         range=where)

    # A maths word inside a value (plus, times, divided by, joined with, ...).
    # (a name the program uses is that name, even if a maths example has the word: 'age' in 'a person with ...')
    if found and (op := operator_help(token.value)) and token.value not in analyse(doc.source, _path(doc)).names:
        text = f"**{op.written}**: {op.meaning}\n\n```alankar\n{op.example}\n```"
        return lsp.Hover(contents=lsp.MarkupContent(kind=lsp.MarkupKind.Markdown, value=text), range=where)

    # A sentence this program teaches.
    analysis = analyse(doc.source, _path(doc))
    for name, teach in analysis.taught.items():
        words = name.split()
        starts = [i for i, t in enumerate(line.tokens) if t.kind is TokenKind.WORD and t.value == words[0]]
        for i in starts:
            covered = line.tokens[i : i + len(words)]
            if [t.value for t in covered] == words and token in covered:
                takes = f", given a {teach.param_kind or 'value'} called '{teach.param}'" if teach.param else ""
                gives = f" and gives back a {teach.result_kind}" if teach.result_kind is not None else ""
                text = (f"**{name}**: a sentence taught on line {teach.line.number}{takes}{gives}.\n\n"
                        f"```alankar\n{teach.line.text}\n```")
                return lsp.Hover(contents=lsp.MarkupContent(kind=lsp.MarkupKind.Markdown, value=text), range=where)

    # A window or control.
    if (control := analysis.controls.get(token.value)) is not None:
        from ..checker.windows import describe
        return lsp.Hover(contents=lsp.MarkupContent(kind=lsp.MarkupKind.Markdown,
                                                    value=describe(control, analysis.controls)), range=where)

    # A C or Python function the program uses.
    if (function := _function_used(analysis, token.value)) is not None:
        return lsp.Hover(contents=lsp.MarkupContent(kind=lsp.MarkupKind.Markdown, value=function_help(function)),
                         range=where)

    # A name.
    info = analyse(doc.source, _path(doc)).names.get(token.value)
    if info:
        text = f"**{info.name}**: a name holding a {info.kind}, first given a value on line {info.line}."
        if info.why:  # an asked-for answer: the kind the compiler chose, and why
            text += f"\n\nIt is {a_kind(info.kind)} because it is {info.why}."
        return lsp.Hover(contents=lsp.MarkupContent(kind=lsp.MarkupKind.Markdown, value=text), range=where)
    return None


@server.feature(lsp.TEXT_DOCUMENT_FORMATTING)
def formatting(ls: LanguageServer, params: lsp.DocumentFormattingParams) -> list[lsp.TextEdit]:
    """Format Document: what 'alankar tidy' does, as one edit of the whole text."""
    from ..tools.tidy import tidy_text, _shape
    doc = ls.workspace.get_text_document(params.text_document.uri)
    tidied = tidy_text(doc.source)
    if tidied == doc.source.replace("\r\n", "\n") or _shape(tidied) != _shape(doc.source):
        return []
    lines = doc.source.split("\n")
    end = lsp.Position(len(lines) - 1, len(lines[-1].encode("utf-16-le")) // 2)
    return [lsp.TextEdit(range=lsp.Range(lsp.Position(0, 0), end), new_text=tidied)]


def main() -> None:
    server.start_io()
