"""The automation pillar: changes to files planned, shown, agreed to and undone; and other programs used through
Windows' UI Automation, on a small test window of the tests' own (tests/automation_form.c), never on anything else
on the computer. Each test works in its own folder; the answers to questions are typed in."""

import shutil
import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

HERE = Path(__file__).resolve().parent


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, folder, name="program", ok=True, typed="", arguments=()) -> list[str]:
    program = folder / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, folder / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe), *arguments], capture_output=True, timeout=300, cwd=folder,
                          input=typed.encode("utf-8"))
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def files(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)).replace("\\", "/") for p in folder.rglob("*"))


def downloads(folder: Path) -> Path:
    made = folder / "dl"
    (made / "Pictures").mkdir(parents=True)
    for name in ("a.jpg", "b.PNG", "c.pdf", "d.txt", "e.mp3", "f"):
        (made / name).write_text(name, encoding="utf-8")
    (made / "Pictures" / "a.jpg").write_text("there already", encoding="utf-8")
    return made


TIDY = '''kinds is a table of ".jpg" to "Pictures", ".png" to "Pictures", ".pdf" to "Documents", ".txt" to "Documents"
plan these changes, keeping the undo in "tidy.undo":
    for each name in the folder "dl":
        small is name in small letters
        for each ending in the keys of kinds:
            if small ends with ending:
                move the file "dl/" joined with name to "dl/" joined with kinds for ending joined with "/"
'''


# --- changes to files ----------------------------------------------------------------------------------------------

def test_a_plan_is_shown_and_changes_nothing_without_yes(tmp_path):
    dl = downloads(tmp_path)
    before = files(tmp_path)
    shown = run(TIDY, tmp_path, typed="no\n")
    assert shown[0].startswith("5 changes would be made, in ")
    assert '    1. Move "dl\\a.jpg" to "dl\\Pictures\\a (2).jpg" (a file with that name is there already, so it gets ' \
           'a name of its own)' in shown
    assert '    3. Make the folder "dl\\Documents"' in shown
    assert shown[-1].endswith("Nothing was changed.")
    assert files(tmp_path) == before + ["program.alk", "program.exe"] or set(before) <= set(files(tmp_path))
    assert not (tmp_path / "tidy.undo").exists() and not (dl / "Documents").exists()
    assert (dl / "Pictures" / "a.jpg").read_text(encoding="utf-8") == "there already"


def test_a_plan_is_carried_out_on_yes_and_undone(tmp_path):
    dl = downloads(tmp_path)
    shown = run(TIDY, tmp_path, typed="yes\n")
    assert shown[-1].endswith('Made 5 changes. To put everything back: undo the changes in "tidy.undo".')
    assert files(dl) == ["Documents", "Documents/c.pdf", "Documents/d.txt", "Pictures", "Pictures/a (2).jpg",
                         "Pictures/a.jpg", "Pictures/b.PNG", "e.mp3", "f"]
    assert (dl / "Pictures" / "a.jpg").read_text(encoding="utf-8") == "there already"  # (never overwritten)
    undo = 'undo the changes in "tidy.undo"\n'
    shown = run(undo, tmp_path, "undo", typed="no\n")
    assert shown[0] == 'Undoing the changes in "tidy.undo" would make 5 changes:' and shown[-1].endswith(
        "Nothing was changed.")
    assert (dl / "Documents").exists()
    shown = run(undo, tmp_path, "undo", typed="yes\n")
    assert shown[-1].endswith("Undid 5 changes.")
    assert files(dl) == ["Pictures", "Pictures/a.jpg", "a.jpg", "b.PNG", "c.pdf", "d.txt", "e.mp3", "f"]
    assert (dl / "a.jpg").read_text(encoding="utf-8") == "a.jpg"
    assert not (tmp_path / "tidy.undo").exists()
    shown = run(undo, tmp_path, "undo", ok=False)
    assert any("There is no undo file" in line for line in shown)


def test_renaming_copying_and_deleting_in_a_plan(tmp_path):
    for name in ("IMG_1.jpg", "IMG_2.jpg", "old.tmp"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    shown = run('plan these changes:\n'
                '    copy the file "IMG_1.jpg" to "backup/"\n'
                '    for each name in this folder:\n'
                '        if name starts with "IMG_":\n'
                '            rename the file name to "Holiday " joined with (name with "IMG_" replaced by "")\n'
                '    delete the file "old.tmp"\n', tmp_path, typed="yes\n")
    assert '    1. Make the folder "backup"' in shown and '    2. Copy "IMG_1.jpg" to "backup\\IMG_1.jpg"' in shown
    assert '    3. Rename "IMG_1.jpg" to "Holiday 1.jpg"' in shown
    assert '    5. Delete "old.tmp" (to the Recycle Bin)' in shown
    assert {"Holiday 1.jpg", "Holiday 2.jpg", "backup/IMG_1.jpg"} <= set(files(tmp_path))
    assert not (tmp_path / "old.tmp").exists() and not (tmp_path / "IMG_1.jpg").exists()
    shown = run('undo the changes in "changes.undo"\n', tmp_path, "undo", typed="yes\n")
    assert '  "old.tmp" was put in the Recycle Bin: restore it from there if it\'s wanted.' in shown
    assert {"IMG_1.jpg", "IMG_2.jpg"} <= set(files(tmp_path)) and not (tmp_path / "backup").exists()


def test_an_empty_plan_asks_nothing(tmp_path):
    shown = run("plan these changes:\n    for each name in the folder \".\":\n        if name is \"x\":\n"
                "            delete the file name\nshow \"after\"\n", tmp_path)
    assert shown[0].startswith("There is nothing to change in ") and shown[1] == "after"


def test_plans_are_checked():
    assert "only inside 'plan these changes:'" in problem('move the file "a" to "b/"\n')
    assert "only inside 'plan these changes:'" in problem('rename the file "a" to "b"\n')
    assert "can't be written inside" in problem('plan these changes:\n    write "x" to the file "a.txt"\n')
    assert "inside another" in problem('plan these changes:\n    plan these changes:\n        make the folder "a"\n')
    assert "can't be undone inside" in problem('plan these changes:\n    undo the changes in "a.undo"\n')


def test_plan_mistakes_stop_before_anything_changes(tmp_path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    for number, (body, said) in enumerate([
            ('move the file "missing.txt" to "b/"', 'There is no file "missing.txt" to be moved.'),
            ('rename the file "a.txt" to "x/y.txt"', "can't be a file's name"),
            ('move the file "a.txt" to "b/"\n    delete the file "a.txt"', "is already being moved or deleted")]):
        shown = run(f"plan these changes:\n    {body}\n", tmp_path, f"wrong{number}", ok=False)
        assert any(said in line for line in shown), shown
    assert files(tmp_path) == sorted(["a.txt"] + [f"wrong{n}.{e}" for n in range(3) for e in ("alk", "exe")])


# --- other programs ----------------------------------------------------------------------------------------------

@pytest.fixture
def form(tmp_path):
    from alankar.bridges.build import compile_once
    exe = compile_once(HERE / "automation_form.c", ["/O2", "/MT", "/W3", "/DUNICODE", "/D_UNICODE"],
                       output_suffix=".exe", link_flags=["/SUBSYSTEM:WINDOWS", "user32.lib"],
                       named="automation_form.exe")
    shutil.copy(exe, tmp_path / "form.exe")
    yield tmp_path
    for name in ("form.exe", "chrome.exe"):  # (a test that stopped early may leave its window open)
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Get-Process | Where-Object {{ $_.Path -eq '{tmp_path / name}' }} | Stop-Process -Force"],
                       capture_output=True)


def test_a_form_is_read_filled_in_and_sent(form):
    shown = run('open the program "form.exe" and call it form\n'
                'show form\'s title\n'
                'for each c in the controls in form:\n    show c\n'
                'show the text in the box "Total" of form\n'
                'details is a table of "Name" to "Asha Rao", "City" to "पुणे"\n'
                'fill in form with details\n'
                'type "Line one" joined with a new line joined with "line two" into the box "Notes" of form\n'
                'show the text in the box "City" of form\n'
                'click "Gift wrap" in form\n'
                'click "Send" in form\n'
                'press "tab" in form\n'
                'close the program window form\n', form, typed="yes\nyes\n")
    assert shown[0] == "Alankar test form"
    assert {'box "Name"', 'box "City"', 'box "Password"', 'box "Notes"', 'tick box "Gift wrap"', 'button "Send"'} \
        <= set(shown)
    assert "42.50" in shown and "पुणे" in shown, "\n".join(shown)
    sent = (form / "sent.txt").read_bytes().decode("utf-8-sig").replace("\r", "")
    assert sent == "Asha Rao|पुणे|Line one\nline two|1"


def test_the_rules_nothing_can_get_round(form):
    shutil.copy(form / "form.exe", form / "chrome.exe")
    shown = run('open the program "form.exe" and call it form\n'
                'try to type "hunter2" into the box "Password" of form; if that fails:\n    show "password"\n'
                'try to fill in form with a table of "Password" to "x"; if that fails:\n    show "password filled"\n'
                'try to type "a" joined with a new line joined with "b" into the box "Name" of form; if that fails:\n'
                '    show "line break"\n'
                'try to click "Send" in form; if that fails:\n    show "said no"\n'
                'try to press "win+r" in form; if that fails:\n    show "windows key"\n'
                'try to click "Nothing like this" in form; if that fails:\n    show "no such button"\n'
                'close the program window form\n'
                'try to open the program "chrome.exe" and call it browser; if that fails:\n    show "browser"\n',
                form, typed="no\n")
    assert [line.split(": ")[-1] for line in shown] == [
        "password", "password filled", "line break", "said no", "windows key", "no such button", "browser"]
    assert not (form / "sent.txt").exists()
    gone = subprocess.run(["tasklist", "/fi", "imagename eq chrome.exe", "/fo", "csv", "/nh"], capture_output=True,
                          text=True).stdout
    assert str(form).lower() not in gone.lower()


def test_all_agrees_to_the_rest(form):
    shown = run('open the program "form.exe" and call it form\n'
                'click "Gift wrap" in form\nclick "Gift wrap" in form\npress "ctrl+a" in form\n'
                'click "Send" in form\nclose the program window form\n', form, typed="all\n")
    assert len([line for line in shown if "Type yes" in line]) == 1
    assert (form / "sent.txt").read_text(encoding="utf-8-sig").endswith("|0")


def test_windows_are_checked():
    assert "needs a program window" in problem('type "x" into "Notepad"\n')
    assert "a table of box names to text" in problem(
        'open the program "notepad" and call it e\nfill in e with a list of "a"\n')
