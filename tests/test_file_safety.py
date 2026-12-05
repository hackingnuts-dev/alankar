"""Deleting and copying files safely: 'delete the file' puts it in the Recycle Bin (only '... permanently' removes it
for good), and 'copy the file' never overwrites a file unless the program says ', replacing it'. The Recycle Bin
test takes its file back out of the bin afterwards, so nothing is left there."""

import subprocess
import uuid

import pytest

from alankar.compiler import analyse, build


def run(source, folder, name="program", ok=True) -> list[str]:
    program = folder / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, folder / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=folder, stdin=subprocess.DEVNULL)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def _in_the_bin(folder, name: str, restore: bool) -> bool:
    """Is the file deleted from this folder in the Recycle Bin? (and, if restore, put it back in the folder)"""
    script = (f"$shell = New-Object -ComObject Shell.Application; $found = $false; "
              f"foreach ($item in @($shell.NameSpace(10).Items())) {{ "
              f"if ($item.Name -like '{name}*' -and $item.ExtendedProperty('System.Recycle.DeletedFrom') -eq "
              f"'{folder}') {{ $found = $true; "
              + (f"$shell.NameSpace('{folder}').MoveHere($item, 20); " if restore else "")
              + "} }; if ($found) { 'yes' } else { 'no' }")
    done = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                          timeout=120)
    return done.stdout.strip().endswith("yes")


@pytest.mark.windows_only("Windows' Recycle Bin (on Linux a deleted file goes to the desktop's Trash: tests/test_linux.py)")
def test_deleting_puts_a_file_in_the_recycle_bin(tmp_path):
    name = f"keep me {uuid.uuid4().hex[:8]}.txt"
    (tmp_path / name).write_text("still here", encoding="utf-8")
    shown = run(f'delete the file "{name}"\nshow the file "{name}" exists\n', tmp_path)
    assert shown == ["no"]
    assert _in_the_bin(tmp_path, name.removesuffix(".txt"), restore=True)
    assert (tmp_path / name).read_text(encoding="utf-8") == "still here"  # (restored from the bin)


@pytest.mark.windows_only("Windows' Recycle Bin (on Linux a deleted file goes to the desktop's Trash: tests/test_linux.py)")
def test_deleting_permanently_removes_it_for_good(tmp_path):
    name = f"gone {uuid.uuid4().hex[:8]}.txt"
    (tmp_path / name).write_text("bye", encoding="utf-8")
    shown = run(f'delete the file "{name}" permanently\nshow the file "{name}" exists\n', tmp_path)
    assert shown == ["no"]
    assert not _in_the_bin(tmp_path, name.removesuffix(".txt"), restore=False)


def test_deleting_what_isnt_there_or_a_folder_fails(tmp_path):
    (tmp_path / "inner").mkdir()
    shown = run('try to delete the file "missing.txt"; if that fails:\n    show "missing"\n'
                'try to delete the file "inner"; if that fails:\n    show "folder"\n'
                'try to delete the file "missing.txt" permanently; if that fails:\n    show "missing again"\n',
                tmp_path)
    assert shown == ["missing", "folder", "missing again"]
    assert (tmp_path / "inner").is_dir()


def test_a_copy_never_overwrites_unless_told(tmp_path):
    (tmp_path / "new.txt").write_text("new", encoding="utf-8")
    (tmp_path / "old.txt").write_text("old", encoding="utf-8")
    shown = run('try to copy the file "new.txt" to "old.txt"; if that fails:\n    show "refused"\n'
                'copy the file "new.txt" to "other.txt"\n', tmp_path)
    assert shown == ["refused"]
    assert (tmp_path / "old.txt").read_text(encoding="utf-8") == "old"
    assert (tmp_path / "other.txt").read_text(encoding="utf-8") == "new"
    shown = run('copy the file "new.txt" to "old.txt"\n', tmp_path, "unasked", ok=False)
    assert any("there is a file there already" in line and "replacing it" in line for line in shown), shown
    run('copy the file "new.txt" to "old.txt", replacing it\n', tmp_path, "asked")
    assert (tmp_path / "old.txt").read_text(encoding="utf-8") == "new"


def test_plans_never_delete_for_good_or_overwrite():
    assert "isn't deleted permanently inside" in problem('plan these changes:\n    delete the file "a" permanently\n')
    assert "doesn't replace a file inside" in problem(
        'plan these changes:\n    copy the file "a" to "b", replacing it\n')
