"""End to end: start the language server as its own process and talk LSP to it,
exactly as VS Code (or any other editor) does."""

import asyncio
import sys

import pytest
from lsprotocol import types as lsp
from pygls.lsp.client import LanguageClient

URI = "file:///C:/example/test.alk"


async def _session(text: str, ask):
    """Open `text` in the server, collect its diagnostics, then run `ask(client)`."""
    client = LanguageClient("alankar-test", "1")
    diagnostics: asyncio.Queue = asyncio.Queue()

    @client.feature(lsp.TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
    def _diag(params: lsp.PublishDiagnosticsParams):
        diagnostics.put_nowait(params.diagnostics)

    await client.start_io(sys.executable, "-m", "alankar.langserver")
    try:
        await client.initialize_async(lsp.InitializeParams(capabilities=lsp.ClientCapabilities()))
        client.initialized(lsp.InitializedParams())
        client.text_document_did_open(lsp.DidOpenTextDocumentParams(
            lsp.TextDocumentItem(uri=URI, language_id="alankar", version=1, text=text)))
        found = await asyncio.wait_for(diagnostics.get(), timeout=20)
        answer = await ask(client) if ask else None
        await client.shutdown_async(None)
        client.exit(None)
        return found, answer
    finally:
        await client.stop()


def run(text, ask=None):
    return asyncio.run(_session(text, ask))


def doc():
    return lsp.TextDocumentIdentifier(uri=URI)


def test_mistakes_are_underlined_with_plain_english():
    found, _ = run('total is 5\nshow totl\nshw "hi"\n')
    assert [(d.range.start.line, d.range.start.character, d.range.end.character) for d in found] == [
        (1, 5, 9),  # 'totl'
        (2, 0, 3),  # 'shw'
    ]
    assert found[0].message == "I don't know the name 'totl'. Did you mean 'total'?"
    assert found[0].severity == lsp.DiagnosticSeverity.Error


def test_clean_program_has_no_underlines():
    found, _ = run('show "Hello, world"\n')
    assert not found


def test_did_you_mean_quick_fix():
    text = "total is 5\nshow totl\n"

    async def ask(client):
        diag = lsp.Diagnostic(
            range=lsp.Range(lsp.Position(1, 5), lsp.Position(1, 9)), message="", source="alankar",
            data={"fixes": [{"title": "Change to 'total'", "replacement": "total"}]})
        return await client.text_document_code_action_async(lsp.CodeActionParams(
            text_document=doc(), range=diag.range, context=lsp.CodeActionContext(diagnostics=[diag])))

    found, actions = run(text, ask)
    assert found[0].data["fixes"][0]["replacement"] == "total"
    assert actions[0].title == "Change to 'total'"
    assert actions[0].is_preferred
    [edit] = actions[0].edit.changes[URI]
    assert edit.new_text == "total"


def test_completion_offers_sentences_from_the_table_and_names_above():
    text = 'total is 5\n\nprice is 2.5\n'

    async def ask(client):
        return await client.text_document_completion_async(lsp.CompletionParams(
            text_document=doc(), position=lsp.Position(1, 0)))

    _, result = run(text, ask)
    labels = {i.label for i in result.items}
    assert {"show {value}", "print {value}", "say {value}", "set {target} to {value}"} <= labels
    assert "total" in labels          # defined above line 2
    assert "price" not in labels      # defined below it
    show = next(i for i in result.items if i.label == "show {value}")
    assert show.insert_text == "show ${1:value}"
    assert 'show "Hello, world"' in show.documentation.value


def test_completion_after_first_word_offers_names_only():
    async def ask(client):
        return await client.text_document_completion_async(lsp.CompletionParams(
            text_document=doc(), position=lsp.Position(1, 5)))

    _, result = run("total is 5\nshow \n", ask)
    assert [i.label for i in result.items] == ["total"]


def test_no_completion_inside_text():
    async def ask(client):
        return await client.text_document_completion_async(lsp.CompletionParams(
            text_document=doc(), position=lsp.Position(0, 8)))

    _, result = run('show "Hel\n', ask)
    assert not result.items


@pytest.mark.parametrize("line,column,expect", [
    (1, 1, "**Show**: Writes a value on the screen"),        # 'show'
    (1, 7, "**total**: a name holding a whole number"),       # the name
    (0, 7, "**Set**: Gives a name a value"),                  # 'is' in 'total is 5'
    (2, 0, "**Set**"),                                        # 'set' in set ... to ...
])
def test_hover_help(line, column, expect):
    async def ask(client):
        return await client.text_document_hover_async(lsp.HoverParams(
            text_document=doc(), position=lsp.Position(line, column)))

    _, hover = run('total is 5\nshow total\nset b to "x"\n', ask)
    assert hover.contents.value.startswith(expect)


def test_positions_count_utf16_like_editors_do():
    # '😀' is one character to Python but two UTF-16 units to an editor,
    # so the '$' at character 9 must be underlined at editor column 10.
    found, _ = run('show "😀" $\n')
    assert (found[0].range.start.character, found[0].range.end.character) == (10, 11)


def test_completion_snippets_keep_the_colon_of_block_sentences():
    from alankar.langserver.server import _snippet
    from alankar.reader.patterns import load_table
    forms = {f.written: _snippet(f) for f in load_table().sentence("if").forms}
    assert forms["if {value}:"] == "if ${1:value}:"
    assert forms["if {value}, {sentence}"] == "if ${1:value}, ${2:sentence}"


TAUGHT = "to double a number:\n    give back number times 2\n\nshow double 21\n"


def test_completion_offers_the_programs_own_taught_sentences():
    async def ask(client):
        return await client.text_document_completion_async(lsp.CompletionParams(
            text_document=doc(), position=lsp.Position(4, 0)))
    _, answer = run(TAUGHT, ask)
    [double] = [i for i in answer.items if i.label == "double"]
    assert double.insert_text == "double ${1:number}"
    assert "taught on line 1" in double.detail


def test_hover_on_a_taught_sentence_says_where_it_was_taught():
    async def ask(client):
        return await client.text_document_hover_async(lsp.HoverParams(
            text_document=doc(), position=lsp.Position(3, 7)))
    _, answer = run(TAUGHT, ask)
    assert "taught on line 1" in answer.contents.value
    assert "gives back a whole number" in answer.contents.value


def test_steps_that_can_never_run_are_warnings():
    found, _ = run('do this 2 times:\n    stop\n    show "never"\n')
    [warning] = found
    assert warning.severity == lsp.DiagnosticSeverity.Warning
    assert warning.message.startswith("This step can never run, because 'stop' on line 2 always leaves first.")


def test_format_document_tidies_the_program():
    async def ask(client):
        return await client.text_document_formatting_async(lsp.DocumentFormattingParams(
            text_document=doc(), options=lsp.FormattingOptions(tab_size=4, insert_spaces=True)))

    _, edits = run('total is 5\nif total is more than 3 :\n  Show  "big"\n', ask)
    assert [e.new_text for e in edits] == ['total is 5\nif total is more than 3:\n    show "big"\n']


def test_hover_on_an_asked_number_says_its_kind_and_why():
    source = "ask for price\nshow price times 1.5\nask for age\ndo this age times:\n    show \"hi\"\n"

    async def ask(client, line):
        return await client.text_document_hover_async(lsp.HoverParams(
            text_document=doc(), position=lsp.Position(line, 9)))

    _, price = run(source, lambda client: ask(client, 0))
    assert ("It is a decimal number because it is only used in plain maths and comparisons, so a decimal such as "
            "5.5 can be typed.") in price.contents.value
    _, age = run(source, lambda client: ask(client, 2))
    assert ("It is a whole number because it is needed as a whole number for the number of times on line 4 "
            "('do this age times:').") in age.contents.value


def test_python_functions_are_labelled_as_running_at_python_speed():
    source = ("use the Python function median from statistics, which takes a list of decimal numbers and gives "
              "back a decimal number\nshow median of a list of 1, 2\n")

    async def hover(client):
        return await client.text_document_hover_async(lsp.HoverParams(
            text_document=doc(), position=lsp.Position(1, 7)))
    found, answer = run(source, hover)
    note = next(d for d in found if d.range.start.line == 0)
    assert note.severity == lsp.DiagnosticSeverity.Information and "at Python speed" in note.message
    assert "`median` from Python's `statistics` library" in answer.contents.value
    assert "**at Python speed**" in answer.contents.value


def test_hover_knows_networks():
    source = ("create a network called reader with layers of 784, 128 and 10\n"
              "training is the handwritten digits for training\n"
              "train reader on training 5 times\n"
              "show the accuracy of reader on training\n")

    async def hover(client):
        answers = []
        for line, column in ((2, 1), (3, 10), (3, 23), (1, 20)):
            answers.append(await client.text_document_hover_async(lsp.HoverParams(
                text_document=doc(), position=lsp.Position(line, column))))
        return answers
    found, (train, accuracy, name, digits) = run(source, hover)
    assert not found
    assert "**Train**: Teaches a network from a data set" in train.contents.value
    assert "How often a network gives the right answer" in accuracy.contents.value
    assert "**reader**: a name holding a network" in name.contents.value
    assert "60,000" in digits.contents.value


def test_hover_knows_games():
    source = ('create a game window showing "Coins", 640 by 360\n'
              "every frame:\n"
              "    show the time since the last frame\n"
              "    draw a circle of radius 5 in gold at 1, 1\n"
              "box is a sprite 10 by 10 in gold at 1, 1\n"
              "when the space key is pressed:\n    show 1\n"
              "show box touches box\n")

    async def hover(client):
        answers = []
        for line, column in ((0, 3), (1, 3), (2, 20), (3, 6), (4, 11), (5, 2), (7, 11)):
            answers.append(await client.text_document_hover_async(lsp.HoverParams(
                text_document=doc(), position=lsp.Position(line, column))))
        return answers
    found, (window, frame, since, draw, sprite, pressed, touches) = run(source, hover)
    assert not found
    assert "**Game**: Makes the window a game is drawn in" in window.contents.value
    assert "once for every frame of the game" in frame.contents.value
    assert "how long the frame before took" in since.contents.value
    assert "**Draw**: Draws in the game window" in draw.contents.value
    assert "Something in a game" in sprite.contents.value
    assert "when a key is pressed" in pressed.contents.value
    assert "yes when two sprites overlap" in touches.contents.value


def test_hover_and_completion_know_windows_and_controls():
    source = ('create a window called Shop\nadd a list called basket\nadd a button called buy\n'
              'when buy is clicked:\n    add "Tea" to basket\n    show basket\n')

    async def hover(client):
        return await client.text_document_hover_async(lsp.HoverParams(
            text_document=doc(), position=lsp.Position(4, 19)))
    _, answer = run(source, hover)
    assert answer.contents.value.startswith("**basket**: a list in the window 'shop', made on line 2.")
    assert "'basket's choice', 'basket's items'" in answer.contents.value

    async def complete(client):
        return await client.text_document_completion_async(lsp.CompletionParams(
            text_document=doc(), position=lsp.Position(5, 9)))
    _, offered = run(source, complete)
    assert {"shop", "basket", "buy"} <= {i.label for i in offered.items}
