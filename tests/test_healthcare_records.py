"""Patients' records kept encrypted by default (the healthcare pillar, with the security pillar's libsodium): what
'keep what is remembered' writes for a healthcare program, or one that remembers patients, is sealed record by
record with a key made from a password; the right password reads it back, a wrong one or a changed line is refused,
and 'keep what is remembered, unencrypted' turns it off (with a warning)."""

import os
import re
import subprocess

import pytest

from alankar.compiler import build

NOTICE = "Educational tool, not a medical device."
CLINIC = """keep what is remembered
remember a patient with name "Asha" and age 34 and note "follow up in May"
for each p in every patient:
    show p's name joined with ": " joined with p's note
"""


@pytest.fixture(autouse=True)
def needs_sodium():
    from alankar.tools.install import security_ready
    if not security_ready():
        pytest.skip("libsodium isn't installed (alankar install security)")


def made(source, tmp_path, name="clinic"):
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    result = build(source, tmp_path / f"{name}.exe", path=program)
    return result


def run(exe, password=None, given="", ok=True, env=None):
    environment = {k: v for k, v in os.environ.items() if k not in ("ALANKAR_RECORDS_PASSWORD", "ALANKAR_DATABASE")}
    if password is not None:
        environment["ALANKAR_RECORDS_PASSWORD"] = password
    environment.update(env or {})
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=exe.parent, input=given.encode(),
                          env=environment)
    output = (done.stdout + done.stderr).decode("utf-8", "replace").replace("\r\n", "\n")
    assert (done.returncode == 0) == ok, output
    return output.splitlines()


def test_patients_are_kept_encrypted_without_being_asked(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    assert run(exe, "sesame") == ["Asha: follow up in May"]
    kept = (tmp_path / "clinic.data").read_text(encoding="utf-8")
    assert kept.startswith("alankar sealed records 2 ")
    outside = re.sub(r"[A-Za-z0-9+/]{16,}={0,2}", "", kept)   # (the sealed parts: random base64 can spell "May")
    assert "Asha" not in outside and "patient" not in outside and "May" not in outside
    assert run(exe, "sesame") == ["Asha: follow up in May", "Asha: follow up in May"]  # (added to, and read back)
    lines = run(exe, "wrong", ok=False)
    assert any("That isn't the password (or the recovery key) for the encrypted records" in line for line in lines)


def test_a_changed_record_is_refused(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    run(exe, "sesame")
    data = tmp_path / "clinic.data"
    header, record = data.read_text(encoding="utf-8").splitlines()
    data.write_text(header + "\n" + record[:20] + ("A" if record[20] != "A" else "B") + record[21:] + "\n",
                    encoding="utf-8")
    lines = run(exe, "sesame", ok=False)
    assert any("couldn't be opened: it has been changed, or was sealed with another password" in line
               for line in lines)


def test_the_password_is_asked_for_twice_for_a_new_file(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    lines = run(exe, given="sesame\nsesame\n")
    said = "\n".join(lines)
    assert "A password for the encrypted records in" in said and "The same password again:" in said
    assert lines[-1].endswith("Asha: follow up in May")
    lines = run(exe, given="sesame\n")
    assert "The password for the encrypted records in" in "\n".join(lines)
    (tmp_path / "clinic.data").unlink()
    lines = run(exe, given="one\ntwo\n", ok=False)
    assert any("The two passwords weren't the same, so no records were kept" in line for line in lines)
    assert not (tmp_path / "clinic.data").exists()


def test_forgetting_keeps_the_file_encrypted(tmp_path):
    source = """keep what is remembered
remember a patient with name "Asha" and age 34
remember a patient with name "Ravi" and age 51
forget every patient whose age is more than 40
show the length of every patient
"""
    exe = made(source, tmp_path).exe
    assert run(exe, "sesame") == ["1"]
    kept = (tmp_path / "clinic.data").read_text(encoding="utf-8")
    assert kept.startswith("alankar sealed records 2 ") and "Asha" not in kept
    assert run(exe, "sesame") == ["2"]  # (Asha from before, and Asha again)


def test_a_healthcare_program_keeps_any_records_encrypted(tmp_path):
    source = """keep what is remembered
ecg is a made up heart signal of 60 beats a minute for 10 seconds
remember a reading with rate (the heart rate of ecg)
show the length of every reading
"""
    exe = made(source, tmp_path).exe
    assert run(exe, "sesame") == [NOTICE, "1"]
    assert (tmp_path / "clinic.data").read_text(encoding="utf-8").startswith("alankar sealed records")


def test_unencrypted_on_purpose_warns(tmp_path):
    result = made(CLINIC.replace("keep what is remembered", "keep what is remembered, unencrypted"), tmp_path)
    assert any("keeps patients' records unencrypted" in str(note) for note in result.warnings)
    assert run(result.exe) == ["Asha: follow up in May"]
    assert 'patient {"name":"Asha"' in (tmp_path / "clinic.data").read_text(encoding="utf-8")
    # and the same file can't be opened by a program that keeps its records encrypted
    exe = made(CLINIC, tmp_path, name="sealed").exe
    lines = run(exe, "sesame", ok=False, env={"ALANKAR_DATABASE": f"file:{tmp_path / 'clinic.data'}"})
    assert any("aren't encrypted, but this program keeps its records encrypted" in line for line in lines)


def test_other_programs_choose(tmp_path):
    plain = 'keep what is remembered\nremember a book with title "Gita"\nshow the length of every book\n'
    exe = made(plain, tmp_path, name="books").exe
    assert run(exe) == ["1"]
    assert "Gita" in (tmp_path / "books.data").read_text(encoding="utf-8")
    exe = made(plain.replace("remembered\n", "remembered, encrypted\n", 1), tmp_path, name="secret").exe
    assert run(exe, "sesame") == ["1"]
    assert "Gita" not in (tmp_path / "secret.data").read_text(encoding="utf-8")


def test_encrypted_records_are_kept_only_in_a_file(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    lines = run(exe, "sesame", ok=False, env={"ALANKAR_DATABASE": f"sqlite:{tmp_path / 'x.db'}"})
    assert any("encrypted records are kept in a file" in line for line in lines)


# --- the recovery key -------------------------------------------------------------------------------------------

RECOVERY = re.compile(r"\b[A-HJ-NP-Z2-9]{4}(?:-[A-HJ-NP-Z2-9]{4}){7}\b")


def recovery_key(lines) -> str:
    found = RECOVERY.findall("\n".join(lines))
    assert len(found) == 1, lines
    return found[0]


def test_a_recovery_key_opens_the_records_when_the_password_is_lost(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    lines = run(exe, "sesame", env={"ALANKAR_RECORDS_RECOVERY": "yes"})
    assert any("shown only this once" in line for line in lines) and lines[-1] == "Asha: follow up in May"
    code = recovery_key(lines)
    # never kept: not in the records' file, nor anywhere beside it
    for kept in tmp_path.iterdir():
        if kept.is_file():
            data = kept.read_bytes()
            assert code.encode() not in data and code.replace("-", "").encode() not in data, kept.name
    # the password is lost: the recovery key (small letters and spaces are fine) opens them, with a new password
    typed = code.lower().replace("-", " ")
    lines = run(exe, typed, env={"ALANKAR_RECORDS_NEW_PASSWORD": "open sesame"})
    assert "The records were opened with the recovery key." in lines
    assert "The records have the new password now. The recovery key still opens them too." in lines
    assert lines[-2:] == ["Asha: follow up in May"] * 2
    assert any("isn't the password" in line for line in run(exe, "sesame", ok=False))
    assert run(exe, "open sesame")[-1] == "Asha: follow up in May"
    lines = run(exe, code, env={"ALANKAR_RECORDS_NEW_PASSWORD": "third"})
    assert "The records were opened with the recovery key." in lines
    assert run(exe, "third")[-1] == "Asha: follow up in May"


def test_the_recovery_key_is_offered_when_the_password_is_typed(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    lines = run(exe, given="sesame\nsesame\nyes\n")
    said = "\n".join(lines)
    assert "Make a recovery key, to open the records if the password is ever lost? (yes or no)" in said
    code = recovery_key(lines)
    lines = run(exe, given=f"{code}\nnew one\nnew one\n")
    said = "\n".join(lines)
    assert "opened with the recovery key" in said and "A new password for the encrypted records in" in said
    assert run(exe, "new one")[-1] == "Asha: follow up in May"
    (tmp_path / "clinic.data").unlink()
    lines = run(exe, given="sesame\nsesame\nno\n")
    assert not RECOVERY.findall("\n".join(lines)) and "- -" in (tmp_path / "clinic.data").read_text()


def test_no_recovery_key_is_shown_into_a_file(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    environment = {k: v for k, v in os.environ.items() if k != "ALANKAR_DATABASE"}
    environment.update(ALANKAR_RECORDS_PASSWORD="sesame", ALANKAR_RECORDS_RECOVERY="yes")
    with open(tmp_path / "output.txt", "wb") as output:
        done = subprocess.run([str(exe)], stdout=output, stderr=subprocess.PIPE, timeout=120, cwd=tmp_path,
                              env=environment)
    assert done.returncode == 0
    assert "No recovery key was made: it is only ever shown on the screen" in done.stderr.decode()
    assert not RECOVERY.findall((tmp_path / "output.txt").read_text(encoding="utf-8"))
    assert " - - " in (tmp_path / "clinic.data").read_text(encoding="utf-8").splitlines()[0]


def test_a_wrong_recovery_key_is_refused(tmp_path):
    exe = made(CLINIC, tmp_path).exe
    code = recovery_key(run(exe, "sesame", env={"ALANKAR_RECORDS_RECOVERY": "yes"}))
    other = ("B" if code[0] != "B" else "C") + code[1:]
    lines = run(exe, other, ok=False, env={"ALANKAR_RECORDS_NEW_PASSWORD": "x"})
    assert any("isn't the password (or the recovery key)" in line for line in lines)
    assert run(exe, "sesame")[-1] == "Asha: follow up in May"  # (nothing changed)
