"""The time and scheduling pillar: steps at set times, notifications, schedules kept in Windows Task Scheduler (made
and removed by the tests themselves, in the user's own folder \\Alankar, with names no real program has), and
calendars (.ics files the tests write, read back, and compare with what other calendar programs write)."""

import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from alankar.compiler import analyse, build


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, name="program", ok=True, arguments=()) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe), *arguments], capture_output=True, timeout=300, cwd=tmp_path)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def local(utc: str) -> datetime:
    """A UTC time as this computer's own clock shows it."""
    return datetime.strptime(utc, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone()


def day_words(moment: datetime) -> str:
    return f"{moment.day} {moment.strftime('%B')} {moment.year}"


# --- reading -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("written, kind, values", [
    ("every day at 9am:", "daily", [540]),
    ("every day at 9:30pm:", "daily", [21 * 60 + 30]),
    ("every day at 21:05:", "daily", [21 * 60 + 5]),
    ("every day at noon:", "daily", [720]),
    ("every day at midnight:", "daily", [0]),
    ("every day at 12am:", "daily", [0]),
    ("every day at 12pm:", "daily", [720]),
    ("every Monday at 6pm:", "weekly", [1, 18 * 60]),
    ("every weekday at 8am:", "weekly", [0x1F, 480]),
    ("every Saturday and Sunday at 10am:", "weekly", [0x60, 600]),
    ("every Monday, Wednesday and Friday at 7am:", "weekly", [0b10101, 420]),
    ("on the third Monday of each month at 10am:", "monthly nth", [3, 0, 600]),
    ("on the last Friday of each month at 5pm:", "monthly nth", [-1, 4, 17 * 60]),
    ("on the 15th of each month at 9am:", "monthly day", [15, 540]),
    ("on the 1st of each month at 9am:", "monthly day", [1, 540]),
])
def test_schedules_are_read(written, kind, values):
    from alankar.reader.matcher import read_program
    schedule = read_program(f"{written}\n    show 1\n").sentences[0]
    assert schedule.kind == kind and [v.value for v in schedule.values] == values and not schedule.lasting


def test_lasting_and_once_only_schedules_are_read():
    from alankar.reader.matcher import read_program
    sentences = read_program("every day at 9am, even after a restart:\n    show a notification \"a\"\n"
                             "in 10 minutes:\n    show 1\n"
                             "on 25 December 2026 at 8am:\n    show 2\n").sentences
    assert sentences[0].lasting and sentences[0].kind == "daily"
    assert sentences[1].kind == "once in" and [v.value for v in sentences[1].values] == [10, 60_000]
    assert sentences[2].kind == "once on" and sentences[2].values[1].value == 480


@pytest.mark.parametrize("written, said", [
    ("every day at 25:00:", "Hours go from 0 to 23"),
    ("every day at 13pm:", "the hour goes from 1 to 12"),
    ("every day at 9:5am:", "two digits"),
    ("every Funday at 9am:", "a day of the week"),
    ("on the fifth Monday of each month at 9am:", "first to fourth, or last"),
    ("on the 32nd of each month at 9am:", "a day of the month"),
])
def test_wrong_times_are_explained(written, said):
    assert said in problem(f"{written}\n    show 1\n")


def test_schedules_are_checked():
    assert "left edge" in problem("if 1 is 1:\n    every day at 9am:\n        show 1\n")
    assert "needs a date" in problem("on 5 at 8am:\n    show 1\n")
    assert "write 5am or 5pm, or 05:00" in problem("every day at 5:\n    show 1\n")
    assert "A time of day is written" in problem("t is 5\nevery day at t:\n    show 1\n")
    said = problem("name is \"Asha\"\nevery day at 9am, even after a restart:\n    show a notification name\n")
    assert "'name' belongs to the program's other steps" in said
    assert "can't show text" in problem("every day at 9am, even after a restart:\n    show \"hello\"\n")
    assert "can't ask" in problem("every day at 9am, even after a restart:\n    ask \"x\" and call it y\n")
    assert "with a window" in problem("create a window called Main\nin 1 second:\n    show 1\n")
    assert "doesn't end with .ics" in problem(
        "a is an appointment \"x\" on 1 March 2027\nd is a list of a\nsave d to \"d.txt\"\n")


# --- running -------------------------------------------------------------------------------------------------------

def test_steps_run_when_due_in_order(tmp_path):
    started = time.monotonic()
    shown = run("count is 0\nin 2 seconds:\n    show \"second\"\n    show count\n"
                "in 1 second:\n    count is count plus 5\n    show \"first\"\n"
                "in 1500 milliseconds:\n    show \"middle\"\nshow \"steps\"\n", tmp_path)
    assert shown == ["steps", "first", "middle", "second", "5"]
    assert 1.5 < time.monotonic() - started < 30


def test_the_boards_timer_runs_on_windows_too(tmp_path):
    shown = run("count is 0\nevery 200 milliseconds:\n    count is count plus 1\n    show count\n"
                "    if count is 3:\n        stop the program\n", tmp_path)
    assert shown == ["1", "2", "3"]


def test_dates_of_a_month(tmp_path):
    shown = run("show the third Monday of the month of 4 December 2026\n"
                "show the last Friday of the month of 4 December 2026\n"
                "show the first Sunday of the month of 15 March 2027\n", tmp_path)
    assert shown == ["21 December 2026", "25 December 2026", "7 March 2027"]
    shown = run("show the fifth Monday of the month of 1 February 2027\n", tmp_path, "fifth", ok=False)
    assert any("no fifth Monday" in line for line in shown)


def test_a_time_of_day_as_text(tmp_path):
    shown = run("t is \"7:15pm\"\nin 1 millisecond:\n    show \"x\"\nevery day at t:\n    show 1\n"
                "stop the program\n", tmp_path)
    assert shown == []
    shown = run("t is \"quarter past\"\nevery day at t:\n    show 1\n", tmp_path, "wrong", ok=False)
    assert any("isn't a time of day" in line for line in shown)


# --- Task Scheduler ------------------------------------------------------------------------------------------------

@pytest.mark.windows_only("alankar-scheduled.exe, which Windows Task Scheduler starts (on Linux systemd starts the "
                          "program itself: test_only_the_scheduled_steps_run_when_systemd_starts_it)")
def test_only_the_scheduled_steps_run_when_task_scheduler_starts_it(tmp_path):
    source = ("every day at 9am, even after a restart:\n    write \"one\" to the file \"one.txt\"\n"
              "every Monday at 6pm, even after a restart:\n    write \"two\" to the file \"two.txt\"\n"
              "show \"normal run\"\n")
    program = tmp_path / "picked.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "picked.exe", path=program).exe
    assert (tmp_path / "alankar-scheduled.exe").exists()
    done = subprocess.run([str(tmp_path / "alankar-scheduled.exe"), str(exe), "--alankar-scheduled", "2"],
                          capture_output=True, timeout=120, cwd=tmp_path)
    assert done.returncode == 0
    assert (tmp_path / "two.txt").read_text().strip() == "two" and not (tmp_path / "one.txt").exists()


@pytest.mark.windows_only("Windows Task Scheduler (on Linux: test_schedules_are_kept_as_systemd_timers_listed_and_removed)")
def test_schedules_are_kept_listed_and_removed(tmp_path):
    from alankar.tools.schedules import kept, main
    name = f"alankar_test_{uuid.uuid4().hex[:8]}"
    source = ("every day at 9am, even after a restart:\n    write \"x\" to the file \"x.txt\"\n"
              "on the third Monday of each month at 10am, even after a restart:\n"
              "    show a notification \"Planning\"\n"
              "on 1 January 2020 at 8am, even after a restart:\n    write \"y\" to the file \"y.txt\"\n")
    try:
        shown = run(source, tmp_path, name)
        assert shown[0].startswith(f"Every day at 09:00, even after a restart: kept in Windows Task Scheduler as "
                                   f"\"Alankar\\{name} 1\"")
        assert shown[1].startswith("On the third Monday of each month at 10:00, even after a restart")
        assert "has already gone by" in shown[2]
        mine = {k.name: k for k in kept() if k.program == name}
        assert set(mine) == {f"{name} 1", f"{name} 2"}
        assert mine[f"{name} 1"].when == "every day at 09:00" and mine[f"{name} 1"].program_there
        assert mine[f"{name} 1"].next.endswith("09:00")
        # Run again with one schedule fewer: the one it no longer has is removed.
        (tmp_path / f"{name}.exe").unlink()
        run("every day at 9am, even after a restart:\n    write \"x\" to the file \"x.txt\"\n", tmp_path, name)
        assert {k.name for k in kept() if k.program == name} == {f"{name} 1"}
        # cancel this program's schedules
        (tmp_path / f"{name}.exe").unlink()
        shown = run("cancel this program's schedules\n", tmp_path, name)
        assert shown == [f"Removed 1 schedule of {name} from Windows Task Scheduler."]
        assert not [k for k in kept() if k.program == name]
        # alankar schedules remove NAME
        (tmp_path / f"{name}.exe").unlink()
        run("every weekday at 8am, even after a restart:\n    write \"x\" to the file \"x.txt\"\n", tmp_path, name)
        said = []
        assert main("remove", name, False, say=said.append) == 0
        assert said == [f"Removed {name} 1 (every weekday at 08:00)."]
    finally:
        for k in kept():
            if k.program == name:
                subprocess.run(["schtasks", "/delete", "/tn", f"\\Alankar\\{k.name}", "/f"], capture_output=True)
    assert not [k for k in kept() if k.program == name]


# --- calendars -----------------------------------------------------------------------------------------------------

APPOINTMENT_LINE = ('    show a\'s name joined with "|" joined with a\'s day joined with "|" joined with a\'s starts '
                    'joined with "|" joined with a\'s ends joined with "|" joined with a\'s last day joined with "|" '
                    'joined with a\'s repeats\n')


def test_a_calendar_is_saved_and_read_back(tmp_path):
    shown = run(
        'diary is a list of an appointment "Dentist, again" on 15 March 2027 at 9:30am for 90 minutes, at the place '
        '"Clinic; room 2", with the notes "Bring the card", every week on Monday and Wednesday, 3 times\n'
        'add an appointment "Holiday" on 1 April 2027 for 3 days to the end of diary\n'
        'add an appointment "Late" on 2 May 2027 at 11pm for 2 hours to the end of diary\n'
        'add an appointment "Standup" on 3 May 2027 at 9am for 15 minutes, every weekday to the end of diary\n'
        'save diary to "diary.ics"\n'
        'for each a in the appointments in the calendar "diary.ics":\n' + APPOINTMENT_LINE +
        'show "--"\n'
        'for each a in the appointments in the calendar "diary.ics" from 1 March 2027 to 4 May 2027:\n'
        + APPOINTMENT_LINE, tmp_path)
    stored = shown[:shown.index("--")]
    assert stored == [
        "Dentist, again|15 March 2027|09:30|11:00|15 March 2027|every week on Monday and Wednesday, 3 times",
        "Holiday|1 April 2027|||3 April 2027|",
        "Late|2 May 2027|23:00|01:00|3 May 2027|",
        "Standup|3 May 2027|09:00|09:15|3 May 2027|every weekday"]
    worked_out = [line.split("|")[0] + " " + line.split("|")[1] for line in shown[shown.index("--") + 1:]]
    assert worked_out == ["Dentist, again 15 March 2027", "Dentist, again 17 March 2027",
                          "Dentist, again 22 March 2027", "Holiday 1 April 2027", "Late 2 May 2027",
                          "Standup 3 May 2027", "Standup 4 May 2027"]
    text = (tmp_path / "diary.ics").read_bytes().decode("utf-8")
    assert text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "SUMMARY:Dentist\\, again\r\n" in text and "LOCATION:Clinic\\; room 2\r\n" in text
    assert "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;COUNT=3\r\n" in text and "RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR\r\n" in text
    assert "DTSTART;VALUE=DATE:20270401\r\nDTEND;VALUE=DATE:20270404\r\n" in text
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))


def test_long_lines_are_folded(tmp_path):
    notes = "नमस्ते " * 40
    run(f'd is a list of an appointment "x" on 1 March 2027, with the notes "{notes}"\nsave d to "f.ics"\n'
        'for each a in the appointments in the calendar "f.ics":\n    show a\'s notes\n', tmp_path)
    text = (tmp_path / "f.ics").read_bytes()
    assert all(len(line) <= 75 for line in text.split(b"\r\n"))
    text.decode("utf-8")  # (never folded inside a letter)


def test_another_programs_calendar_is_worked_out(tmp_path):
    (tmp_path / "other.ics").write_bytes((
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Someone else//EN\r\n"
        "BEGIN:VEVENT\r\nUID:a1\r\nDTSTART:20270104T140000Z\r\nDTEND:20270104T143000Z\r\nSUMMARY:Stand-up\r\n"
        "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270120T235959Z\r\nEXDATE:20270106T140000Z\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:a1\r\nRECURRENCE-ID:20270111T140000Z\r\nDTSTART:20270111T190000Z\r\n"
        "DTEND:20270111T193000Z\r\nSUMMARY:Stand-up (moved)\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:b2\r\nDTSTART;TZID=Etc/UTC:20270118T170000\r\nDURATION:PT1H\r\nSUMMARY:Call with\r\n"
        "  New York\r\nRRULE:FREQ=MONTHLY;BYDAY=3MO;COUNT=2\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:c3\r\nDTSTART;VALUE=DATE:20270113\r\nSUMMARY:Cancelled\r\nSTATUS:CANCELLED\r\n"
        "END:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:d4\r\nDTSTART;VALUE=DATE:20270201\r\nSUMMARY:Pay day\r\n"
        "RRULE:FREQ=MONTHLY;BYMONTHDAY=-1\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n").encode())
    shown = run('for each a in the appointments in the calendar "other.ics" from 1 January 2027 to 31 March 2027:\n'
                '    show a\'s name joined with "|" joined with a\'s day joined with "|" joined with a\'s starts\n'
                'for each a in the appointments in the calendar "other.ics":\n    show a\'s repeats\n', tmp_path)

    def at(utc):
        moment = local(utc)
        return f"{day_words(moment)}|{moment:%H:%M}"
    expected = [
        ("Stand-up", "20270104T140000Z"), ("Stand-up (moved)", "20270111T190000Z"),
        ("Stand-up", "20270113T140000Z"), ("Stand-up", "20270118T140000Z"), ("Call with New York", "20270118T170000Z"),
        ("Stand-up", "20270120T140000Z"), ("Call with New York", "20270215T170000Z")]
    worked_out = shown[:-3]
    timed = [line for line in worked_out if not line.startswith("Pay day")]
    assert sorted(timed) == sorted(f"{name}|{at(utc)}" for name, utc in expected)
    assert [line for line in worked_out if line.startswith("Pay day")] == [
        "Pay day|28 February 2027|", "Pay day|31 March 2027|"]
    assert shown[-3:] == ["every week on Monday and Wednesday, until 20 January 2027",
                          "every month on the third Monday, 2 times", "every month on the last day"]


def test_calendar_mistakes_are_explained(tmp_path):
    (tmp_path / "not.ics").write_text("hello", encoding="utf-8")
    for number, (source, said) in enumerate([
            ('show the appointments in the calendar "missing.ics"\n', "isn't there"),
            ('show the appointments in the calendar "not.ics"\n', "isn't a calendar"),
            ('x is an appointment "x" on 1 March 2027, every fortnight\nshow x\n',
             "isn't a way an appointment repeats"),
            ('show the appointments in the calendar "not.ics" from 2 March 2027 to 1 March 2027\n',
             "give the earlier day first")]):
        shown = run(source, tmp_path, f"wrong{number}", ok=False)
        assert any(said in line for line in shown), shown
    shown = run('try to x is the appointments in the calendar "missing.ics"; if that fails:\n    show "none"\n',
                tmp_path, "tried")
    assert shown == ["none"]


# --- on Linux: systemd user timers, and notifications over D-Bus ----------------------------------------------------

ON_LINUX = __import__("sys").platform.startswith("linux")


def _systemd_user() -> str | None:
    """Why systemd's user manager can't keep timers here (None when it can)."""
    if not ON_LINUX:
        return "on Linux only"
    try:
        said = subprocess.run(["systemctl", "--user", "is-system-running"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return "this computer has no systemd"
    return None if said in ("running", "degraded") else f"systemd isn't running for this user here ({said})"


needs_systemd = pytest.mark.skipif(_systemd_user() is not None, reason=_systemd_user() or "")
linux_only = pytest.mark.skipif(not ON_LINUX, reason="on Linux only")


@linux_only
def test_only_the_scheduled_steps_run_when_systemd_starts_it(tmp_path):
    """systemd starts the program itself, told which schedule is due: no launcher is put beside it."""
    source = ("every day at 9am, even after a restart:\n    write \"one\" to the file \"one.txt\"\n"
              "every Monday at 6pm, even after a restart:\n    write \"two\" to the file \"two.txt\"\n"
              "show \"normal run\"\n")
    program = tmp_path / "picked.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "picked.exe", path=program).exe
    assert not (tmp_path / "alankar-scheduled.exe").exists()
    done = subprocess.run([str(exe), "--alankar-scheduled", "2"], capture_output=True, timeout=120, cwd=tmp_path)
    assert done.returncode == 0 and done.stdout == b""
    assert (tmp_path / "two.txt").read_text().strip() == "two" and not (tmp_path / "one.txt").exists()


@linux_only
def test_a_computer_without_systemd_is_said_plainly(tmp_path):
    """Where there is no systemd (here: systemctl can't be found), a schedule kept after a restart says so, and
    what to do; nothing is written."""
    from alankar.tools.schedules import unit_folder
    name = f"alankar_test_{uuid.uuid4().hex[:8]}"
    program = tmp_path / f"{name}.alk"
    source = "every day at 9am, even after a restart:\n    write \"x\" to the file \"x.txt\"\n"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path,
                          env={**__import__("os").environ, "PATH": str(tmp_path)})
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    assert done.returncode != 0
    assert ("This computer has no systemd (systemctl isn't here), which Linux keeps schedules in, so 'every day at "
            "09:00, even after a restart' couldn't be kept.") in said, said
    assert not list(unit_folder().glob(f"alankar-{name}-*"))


@needs_systemd
def test_schedules_are_kept_as_systemd_timers_listed_and_removed(tmp_path):
    """Made, listed and removed in the person's own systemd folder, with names no real program has; the test removes
    exactly the timers it made, whatever happens."""
    from alankar.tools.schedules import kept, main, remove, unit_folder
    name = f"alankar_test_{uuid.uuid4().hex[:8]}"
    source = ("every day at 9am, even after a restart:\n    write \"x\" to the file \"x.txt\"\n"
              "on the third Monday of each month at 10am, even after a restart:\n"
              "    show a notification \"Planning\"\n"
              "on the last Friday of each month at 5pm, even after a restart:\n"
              "    write \"z\" to the file \"z.txt\"\n"
              "on 1 January 2020 at 8am, even after a restart:\n    write \"y\" to the file \"y.txt\"\n")
    try:
        shown = run(source, tmp_path, name)
        assert shown[0] == (f"Every day at 09:00, even after a restart: kept as the systemd user timer "
                            f"\"alankar-{name}-1.timer\" ('alankar schedules' lists it; 'alankar schedules remove "
                            f"{name}' removes it).")
        assert shown[1].startswith("On the third Monday of each month at 10:00, even after a restart")
        assert shown[2].startswith("On the last Friday of each month at 17:00, even after a restart")
        assert "has already gone by" in shown[3]
        folder = unit_folder()
        timer = (folder / f"alankar-{name}-1.timer").read_text()
        service = (folder / f"alankar-{name}-1.service").read_text()
        assert "OnCalendar=*-*-* 09:00:00\n" in timer and "Persistent=true\n" in timer
        assert "OnCalendar=Mon *-*-15..21 10:00:00\n" in (folder / f"alankar-{name}-2.timer").read_text()
        assert "OnCalendar=Fri *-*~07/1 17:00:00\n" in (folder / f"alankar-{name}-3.timer").read_text()
        assert f"ExecStart=\"{tmp_path / name}.exe\" --alankar-scheduled 1\n" in service
        assert f"WorkingDirectory={tmp_path}\n" in service
        listed = subprocess.run(["systemctl", "--user", "list-timers", "--all", f"alankar-{name}-*"],
                                capture_output=True, text=True, timeout=30).stdout
        assert f"alankar-{name}-1.timer" in listed and f"alankar-{name}-3.timer" in listed
        mine = {k.name: k for k in kept() if k.program == name}
        assert set(mine) == {f"{name} 1", f"{name} 2", f"{name} 3"}
        assert mine[f"{name} 1"].when == "every day at 09:00" and mine[f"{name} 1"].program_there
        assert mine[f"{name} 1"].next.endswith("09:00") and mine[f"{name} 1"].enabled
        # (when the last Friday of each month falls, by systemd's own reckoning)
        friday = datetime.strptime(mine[f"{name} 3"].next, "%Y-%m-%d %H:%M")
        assert friday.weekday() == 4 and (friday.day + 7 > 28) and friday.hour == 17
        # Run again with one schedule fewer: the ones it no longer has are removed.
        (tmp_path / f"{name}.exe").unlink()
        run("every day at 9am, even after a restart:\n    write \"x\" to the file \"x.txt\"\n", tmp_path, name)
        assert {k.name for k in kept() if k.program == name} == {f"{name} 1"}
        assert not (folder / f"alankar-{name}-2.timer").exists() and not (folder / f"alankar-{name}-2.service").exists()
        # cancel this program's schedules
        (tmp_path / f"{name}.exe").unlink()
        shown = run("cancel this program's schedules\n", tmp_path, name)
        assert shown == [f"Removed 1 schedule of {name} from systemd's user timers."]
        assert not [k for k in kept() if k.program == name]
        # alankar schedules remove NAME
        (tmp_path / f"{name}.exe").unlink()
        run("every weekday at 8am, even after a restart:\n    write \"x\" to the file \"x.txt\"\n", tmp_path, name)
        assert "OnCalendar=Mon,Tue,Wed,Thu,Fri *-*-* 08:00:00\n" in (folder / f"alankar-{name}-1.timer").read_text()
        said = []
        assert main("remove", name, False, say=said.append) == 0
        assert said == [f"Removed {name} 1 (every weekday at 08:00)."]
    finally:
        for k in kept():
            if k.program == name:
                remove(k.name)
    assert not [k for k in kept() if k.program == name]
    assert not list(unit_folder().glob(f"alankar-{name}-*"))


@needs_systemd
def test_a_timer_that_is_due_runs_the_program(tmp_path):
    """systemd itself starts the program for a schedule that is due (once, a few seconds from now), with only that
    schedule's steps; a timer that happens once removes itself after it has run."""
    from alankar.tools.schedules import kept, remove, unit_folder
    name = f"alankar_test_{uuid.uuid4().hex[:8]}"
    try:
        shown = run("in 3 seconds, even after a restart:\n    write \"ran\" to the file \"ran.txt\"\n"
                    "show \"normal run\"\n", tmp_path, name)
        assert "kept as the systemd user timer" in shown[0] and shown[1] == "normal run"
        deadline = time.monotonic() + 60
        while not (tmp_path / "ran.txt").exists():
            assert time.monotonic() < deadline, "systemd didn't start the program"
            time.sleep(0.2)
        assert (tmp_path / "ran.txt").read_text().strip() == "ran"
        while list(unit_folder().glob(f"alankar-{name}-*")):
            assert time.monotonic() < deadline, "the timer that happens once wasn't removed after it ran"
            time.sleep(0.2)
    finally:
        for k in kept():
            if k.program == name:
                remove(k.name)
    assert not list(unit_folder().glob(f"alankar-{name}-*"))


SYSTEM_PYTHON = "/usr/bin/python3"

# A stand-in for the desktop's notification service, on a D-Bus of the test's own: it writes each notification it is
# given (as JSON, one a line) and answers as a desktop does. (The system's Python, which has PyGObject.)
FAKE_NOTIFICATIONS = r'''
import json, sys
from gi.repository import Gio, GLib
XML = """<node><interface name="org.freedesktop.Notifications">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
<arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
</interface></node>"""
out = open(sys.argv[1], "a")
def called(connection, sender, path, interface, method, given, invocation):
    app, replaces, icon, summary, body, actions, hints, expires = given.unpack()
    out.write(json.dumps({"app": app, "summary": summary, "body": body, "expires": expires}) + "\n")
    out.flush()
    invocation.return_value(GLib.Variant("(u)", (1,)))
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
bus.register_object("/org/freedesktop/Notifications", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], called)
Gio.bus_own_name_on_connection(bus, "org.freedesktop.Notifications", 0, lambda *a: print("ready", flush=True), None)
GLib.MainLoop().run()
'''


def _private_bus(tmp_path):
    """A D-Bus of the test's own (dbus-daemon), so nothing is shown on the real desktop: its address, and it."""
    daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"], stdout=subprocess.PIPE,
                              text=True, cwd=tmp_path)
    return daemon.stdout.readline().strip(), daemon


@pytest.mark.skipif(not ON_LINUX or not Path(SYSTEM_PYTHON).exists() or not __import__("shutil").which("dbus-daemon"),
                    reason="on Linux, with dbus-daemon and the system's Python")
def test_a_notification_is_shown_by_the_desktop(tmp_path):
    address, daemon = _private_bus(tmp_path)
    service = None
    try:
        environment = {**__import__("os").environ, "DBUS_SESSION_BUS_ADDRESS": address}
        program = tmp_path / "walks.alk"
        source = ('show a notification "Time for a walk & a <stretch>"\n'
                  'show a notification "Stand up" titled "Reminder"\nshow "done"\n')
        program.write_text(source, encoding="utf-8")
        exe = build(source, tmp_path / "walks.exe", path=program).exe
        # with no notification service on the bus: said plainly
        done = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path, env=environment)
        said = (done.stdout + done.stderr).decode("utf-8", "replace")
        assert done.returncode != 0
        assert "this desktop has no notification service (nothing answers as org.freedesktop.Notifications" in said
        # with one: each is given to it, titled the program's name or as asked
        (tmp_path / "fake.py").write_text(FAKE_NOTIFICATIONS, encoding="utf-8")
        service = subprocess.Popen([SYSTEM_PYTHON, str(tmp_path / "fake.py"), str(tmp_path / "shown.jsonl")],
                                   stdout=subprocess.PIPE, text=True, env=environment)
        assert service.stdout.readline().strip() == "ready"
        done = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path, env=environment)
        assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
        assert done.stdout.decode().splitlines() == ["done"]
        import json
        shown = [json.loads(line) for line in (tmp_path / "shown.jsonl").read_text().splitlines()]
        assert shown == [
            {"app": "walks", "summary": "walks", "body": "Time for a walk &amp; a &lt;stretch&gt;", "expires": -1},
            {"app": "walks", "summary": "Reminder", "body": "Stand up", "expires": -1}]
    finally:
        if service is not None:
            service.kill()
            service.wait()
        daemon.kill()
        daemon.wait()


@linux_only
def test_a_notification_with_no_desktop_is_said_plainly(tmp_path):
    environment = {k: v for k, v in __import__("os").environ.items()
                   if k not in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")}
    program = tmp_path / "alone.alk"
    source = 'show a notification "Time for a walk"\n'
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "alone.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path, env=environment)
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    assert done.returncode != 0
    assert "isn't running in anyone's desktop session" in said, said


@linux_only
def test_only_what_is_used_is_linked_on_linux(tmp_path):
    """A program with schedules alone is one static file; one that shows notifications or reads calendars is linked
    with libdbus-1 or libicu (and so glibc)."""
    from alankar.compiler import check_source, linux_system_needs
    assert linux_system_needs(check_source("in 1 second:\n    show 1\n")) == {}
    assert linux_system_needs(check_source('show a notification "x"\n')) == {"notifications (D-Bus)": ["dbus-1"]}
    assert linux_system_needs(check_source('show the appointments in the calendar "a.ics"\n')) == {
        "calendars' time zones (ICU)": ["icu-i18n", "icu-uc"]}
    assert linux_system_needs(check_source(
        'a is an appointment "x" on 1 March 2027\nd is a list of a\nsave d to "d.ics"\n')) == {}
    program = tmp_path / "plain.alk"
    program.write_text("in 1 millisecond:\n    show 1\n", encoding="utf-8")
    exe = build(program.read_text(), tmp_path / "plain.exe", path=program).exe
    assert b"libdbus" not in exe.read_bytes() and b"libicu" not in exe.read_bytes()
    assert subprocess.run([str(exe)], capture_output=True, timeout=60).stdout == b"1\n"


@pytest.mark.parametrize("zone", ["Europe/London", "GMT Standard Time", "America/New_York"])
def test_a_calendars_time_zone_is_moved_into_this_computers(tmp_path, zone):
    """ICU moves a time written in another zone (an IANA name, or Outlook's own Windows name) into this computer's."""
    (tmp_path / "zoned.ics").write_bytes((
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:z1\r\n"
        f"DTSTART;TZID={zone}:20270705T150000\r\nDTEND;TZID={zone}:20270705T160000\r\nSUMMARY:Call\r\n"
        "END:VEVENT\r\nEND:VCALENDAR\r\n").encode())
    shown = run('for each a in the appointments in the calendar "zoned.ics":\n'
                '    show a\'s day joined with "|" joined with a\'s starts\n', tmp_path)
    ahead = {"America/New_York": -4}.get(zone, 1)  # (hours ahead of UTC in July: summer time in both)
    moment = local(f"20270705T{15 - ahead:02d}0000Z")
    assert shown == [f"{day_words(moment)}|{moment:%H:%M}"]
