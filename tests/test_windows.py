"""Phase 4, screens and buttons: windows, buttons, text boxes, labels, lists and menus, and the steps that run
when something happens to them. The programs are built into real apps, then driven through the system itself: on
Windows through Windows (tests/window_driver.py), on Linux through AT-SPI, the desktop's accessibility bus, with GTK
4's windows (tests/window_driver_linux.py). A window appears, a click runs the right steps, the layout holds when
the window is resized, and closing the window ends the program."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from alankar.compiler import build, read_source, to_instructions
from alankar.errors import AlankarError

sys.path.insert(0, str(Path(__file__).parent))
if sys.platform == "win32":
    from window_driver import finish, start  # noqa: E402
    NOT_HERE = None
else:
    from window_driver_linux import finish, ready, start  # noqa: E402
    NOT_HERE = ready()

pytestmark = pytest.mark.skipif(NOT_HERE is not None, reason=f"windows can't be shown here: {NOT_HERE}")
SUFFIX = ".exe" if sys.platform == "win32" else ""
EXAMPLES = Path(__file__).parent.parent / "examples"


def _tree(window) -> str:
    """The window as Linux's accessibility bus gives it, for a failed check's message (on Windows: nothing)."""
    return window.tree() if hasattr(window, "tree") else ""


def _built(source: str, folder: Path, name: str = "app") -> Path:
    return build(source, folder / f"{name}{SUFFIX}").exe


@pytest.fixture(scope="module")
def folder(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("windows")


# --- reading and checking ---------------------------------------------------------------------------------------

def _mistake(source: str) -> str:
    with pytest.raises(AlankarError) as mistake:
        to_instructions(source)
    return str(mistake.value)


@pytest.mark.parametrize("source, expected", [
    ("add a button called go", "There is no window to put this in yet"),
    ("create a window called w\nadd a button called go\nwhen stop is clicked:\n    show 1",
     "There is no window or control called 'stop'"),
    ("create a window called w\nadd a button called go\nadd a label called go",
     "There is already a button called 'go', made on line 2"),
    ("create a window called w\nadd a label called note\nwhen note is clicked:\n    show 1",
     "'note' is a label, so it can't be clicked"),
    ("create a window called w\nadd a button called go\nwhen go is clicked:\n    show 1\nwhen go is clicked:\n"
     "    show 2", "There are already steps for when 'go' is clicked, on line 3"),
    ("create a window called w\nadd a button called go\nshow go", "'go' is a button, not a value"),
    ("create a window called w\nadd a list called things\nset things's text to \"x\"",
     "'things's text' can't be changed: 'things' is a list"),
    ("create a window called w, 5 by 400", "A window can't be 5 points across"),
    ("create a window called w\nif yes:\n    add a button called go", "at the left edge of the program"),
    ("create a window called w\nadd a label called l\nwhen a button is clicked:\n    show button",
     "There is no button to click"),
    ("when go is clicked:\n    show 1", "There is no window for this to happen in"),
    ("create a window called w\nadd a label called l\nclose l", "Only a window can be closed"),
])
def test_mistakes_are_explained(source, expected):
    assert expected in _mistake(source)


def test_every_sentence_reads_and_checks():
    made = to_instructions(read_source(EXAMPLES / "calculator.alk"))
    assert made.windowed
    assert not to_instructions('show "no window here"').windowed


# --- running ----------------------------------------------------------------------------------------------------

def test_a_window_appears_with_its_title_and_size(folder):
    exe = _built('create a window called Hello, 300 by 200\nadd a label called greeting showing "Hi there"',
                 folder, "hello")
    window = start(exe)
    try:
        assert window.title == "Hello"
        width, height = window.client_size()
        assert (width, height) == (300 * window.dpi // 96, 200 * window.dpi // 96)
        assert window.find("Static").text == "Hi there"
    finally:
        assert window.close().returncode == 0
    assert exe.stat().st_size < 400_000  # (no toolkit shipped with it: Windows' own controls)


def test_a_click_runs_the_right_steps(folder):
    exe = _built('''create a window called Counter
add a label called shown showing "0"
add a button called up showing "Up"
add a button called down showing "Down"
count is 0
when up is clicked:
    add 1 to count
    set shown's text to count
when down is clicked:
    subtract 1 from count
    set shown's text to count
    show "down to " joined with count
''', folder, "counter")
    window = start(exe)
    for button in ["Up", "Up", "Up", "Down"]:
        window.click(button)
    assert window.find("Static").text == "2"
    result = window.close()
    assert result.returncode == 0 and result.stdout.decode().split() == ["down", "to", "2"]


def test_typing_in_a_text_box_and_one_step_for_every_button(folder):
    exe = _built('''create a window called Echo
add a text box called typed
add a label called copy
add a row of buttons showing "A", "B" and "C"
when typed is changed:
    set copy's text to typed's text in capitals
when a button is clicked:
    set typed's text to typed's text joined with button
''', folder, "echo")
    window = start(exe)
    window.type_into(window.find("Edit"), "hello")
    assert window.find("Static").text == "HELLO"
    window.click("B")
    window.click("C")
    assert window.find("Edit").text == "helloBC"
    assert window.find("Static").text == "HELLO"  # (the program's own change isn't counted as typing)
    window.close()


def test_lists_and_menus(folder):
    exe = _built('''create a window called Lists
add a menu called file with fill and empty
add a list called things
add a label called picked
when fill is clicked:
    add "Tea" to things
    add "Cake" to things
    add "Bread" to the start of things
when empty is chosen:
    clear things
    set picked's text to "emptied"
when things is chosen:
    set picked's text to things's choice joined with " of " joined with the length of things's items
''', folder, "lists")
    window = start(exe)
    menus = {name: [item if isinstance(item, str) else item[0] for item in items]
             for name, items in window.menu().items()}  # (Windows also gives each item's number)
    assert menus == {"File": ["Fill", "Empty"]}
    window.choose_menu("File", "Fill")
    things = window.find("ListBox")
    assert window.items(things) == ["Bread", "Tea", "Cake"]
    window.choose(things, 2)
    assert window.find("Static").text == "Cake of 3"
    window.choose_menu("File", "Empty")
    assert window.items(things) == [] and window.find("Static").text == "emptied"
    window.close()


def _gtk_version() -> tuple[int, ...]:
    import subprocess
    try:
        said = subprocess.run(["pkg-config", "--modversion", "gtk4"], capture_output=True, text=True, timeout=30)
        return tuple(int(n) for n in said.stdout.strip().split("."))
    except (OSError, ValueError, subprocess.SubprocessError):
        return ()


def test_the_layout_holds_when_the_window_is_resized(folder):
    if sys.platform != "win32" and () < _gtk_version() < (4, 15):
        pytest.skip("GTK 4.14 (Ubuntu 24.04's) tells AT-SPI wrong places for controls: a text box said to start 9 "
                    "pixels right of its own panel, with the panel's whole width. The window is laid out right; "
                    "only its measuring can't be trusted there (GTK 4.22 measures it as drawn).")
    exe = _built('''create a window called Layout, 300 by 300
add a text box called top
add a row of buttons showing "1", "2" and "3"
add a list called middle
add a button called bottom
''', folder, "layout")
    window = start(exe)
    try:
        for size in [(500, 600), (900, 400), (320, 260), (60, 60)]:
            window.resize(*size)
            width, height = window.client_size()
            places = {i: window.place(c) for i, c in enumerate(window.controls())}
            margin = 12 * window.dpi // 96
            for left, top, w, h in places.values():  # inside the window, with its margin
                assert left >= margin - 1 and top >= margin - 1, _tree(window)
                assert left + w <= width - margin + 1 and top + h <= height - margin + 1, _tree(window)
            boxes = list(places.values())
            for i, a in enumerate(boxes):  # nothing on top of anything else
                for b in boxes[i + 1:]:
                    assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]
            text_box, listbox = window.find("Edit"), window.find("ListBox")
            assert window.place(text_box)[2] == width - 2 * margin  # stretched across
            bottom = window.place(window.find("Button", "Bottom"))
            assert height - margin - 1 <= bottom[1] + bottom[3] <= height - margin + 1  # the list takes the rest
            assert window.place(listbox)[3] > 0
    finally:
        window.close()


def test_close_ends_the_program_and_stopping_says_why(folder):
    exe = _built('''create a window called Bye
add a button called go
add a button called broken
when go is clicked:
    show "closing"
    close Bye
when broken is clicked:
    fail with "something went wrong"
''', folder, "bye")
    window = start(exe)
    window.click("Go")
    result = finish(window.process)
    assert result.returncode == 0 and result.stdout.decode().strip() == "closing"
    window = start(exe)
    window.click("Broken")
    result = finish(window.process)
    assert result.returncode == 1 and "something went wrong" in result.stderr.decode()


# --- the milestones -----------------------------------------------------------------------------------------------

def test_the_calculator(folder):
    exe = _built(read_source(EXAMPLES / "calculator.alk"), folder, "calculator")
    window = start(exe)
    display = window.find("Edit")
    assert window.title == "Calculator" and display.text == "0"

    def press(*keys):
        for key in keys:
            window.click(key)
        return display.text
    assert press("1", "2", "+", "3", "=") == "15"
    assert press("7", "/", "2", "=") == "3.5"
    assert press("1", ".", "5", "*", "4", "=") == "6"
    assert press("9", "-", "1", "0", "=") == "-1"
    assert press("C") == "0"
    history = window.find("ListBox")
    assert window.items(history) == ["15", "3.5", "6", "-1"]
    window.choose_menu("File", "Reset")
    assert window.items(history) == []
    window.resize(600, 800)  # (bigger: the buttons stay in their grid, the history takes the extra height)
    seven, eight = window.place(window.find("Button", "7")), window.place(window.find("Button", "8"))
    assert seven[1] == eight[1] and seven[0] + seven[2] < eight[0]
    window.choose_menu("File", "Quit")
    assert finish(window.process).returncode == 0


def test_the_point_of_sale_screen(folder):
    exe = _built(read_source(EXAMPLES / "point_of_sale.alk"), folder, "shop")
    window = start(exe, cwd=folder)
    products, basket = window.find("ListBox", index=0), window.find("ListBox", index=1)
    assert window.items(products) == ["Tea", "Coffee", "Cake", "Sandwich"]
    window.click("Add to basket")
    assert window.find("Static").text == "Choose an item first."
    for item in [0, 2, 3]:
        window.choose(products, item)
        window.click("Add to basket")
    assert window.items(basket) == ["Tea", "Cake", "Sandwich"]
    assert window.find("Static", "Total: 12.25")
    window.click("Print receipt")
    window.click("Empty the basket")
    assert window.items(basket) == [] and window.find("Static", "Total: 0")
    result = window.close()
    assert result.returncode == 0 and result.stdout.decode().strip() == "Total: 12.25"
    assert (folder / "receipt.txt").read_text().split("\n")[:5] == [  # (files are written out by the end)
        "Receipt", "Tea  2.5", "Cake  4.25", "Sandwich  5.5", "Total: 12.25"]
