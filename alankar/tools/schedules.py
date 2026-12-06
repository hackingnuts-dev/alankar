"""alankar schedules: the schedules Alankar programs keep in Windows Task Scheduler (', even after a restart'), and
removing them.

    alankar schedules                       every one, with when it next happens and whether its program is still there
    alankar schedules remove daily_reminder every one of that program's
    alankar schedules remove --all          every one

They are all in Task Scheduler's folder \\Alankar, named after the program ("daily_reminder 1"), so they can be seen
and removed in Task Scheduler itself too. Nothing here needs an administrator.

On Linux they are systemd user timers instead, in ~/.config/systemd/user, each named "alankar-daily_reminder-1"
(.timer and .service: alankar/bridges/scheduling/scheduling_timers_linux.c), so 'systemctl --user list-timers' shows
them too; only the ones named "alankar-..." are ever looked at or removed."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ON_LINUX = sys.platform.startswith("linux")
PLACE = "systemd's user timers" if ON_LINUX else "Windows Task Scheduler"  # (where they are kept, in messages)
WHERE = "~/.config/systemd/user, each named alankar-..." if ON_LINUX else r"its folder \Alankar"
TIMER = re.compile(r"^alankar-(?P<program>.+)-(?P<number>\d+)\.timer$")

FOLDER = "\\Alankar\\"
NAMED = re.compile(r"^(?P<program>.+) (?P<number>\d+)$")

LIST = r"""
$ErrorActionPreference = 'Stop'
$found = @()
try { $tasks = @(Get-ScheduledTask -TaskPath '\Alankar\' -ErrorAction Stop) } catch { $tasks = @() }
foreach ($t in $tasks) {
    $info = $t | Get-ScheduledTaskInfo
    $action = @($t.Actions)[0]
    $next = $null; if ($info.NextRunTime) { $next = $info.NextRunTime.ToString('yyyy-MM-dd HH:mm') }
    $last = $null; if ($info.LastRunTime -and $info.LastRunTime.Year -gt 2000) { $last = $info.LastRunTime.ToString('yyyy-MM-dd HH:mm') }
    $found += [pscustomobject]@{ name = $t.TaskName; description = $t.Description; state = [string]$t.State;
        next = $next; last = $last; result = $info.LastTaskResult; execute = $action.Execute; arguments = $action.Arguments }
}
ConvertTo-Json -InputObject @($found) -Depth 3 -Compress
"""


@dataclass
class Kept:
    name: str          # "daily_reminder 1"
    program: str       # "daily_reminder"
    when: str          # "every day at 09:00", from the task's description
    next: str | None   # "2026-12-05 09:00"
    last: str | None
    result: int | None
    exe: str           # the program it starts
    enabled: bool

    @property
    def program_there(self) -> bool:
        return bool(self.exe) and Path(self.exe).exists()


def _powershell(script: str) -> str:
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or done.stdout.strip())
    return done.stdout


def unit_folder() -> Path:
    """Where systemd keeps a person's own timers (Linux)."""
    config = os.environ.get("XDG_CONFIG_HOME", "")
    return (Path(config) if config.startswith("/") else Path.home() / ".config") / "systemd" / "user"


def _unit_escape(name: str) -> str:
    """A program's name as part of a unit's name, as the bridge writes it (systemd-escape's way)."""
    return "".join(c if c.isascii() and (c.isalnum() or c in "_.:-") else "".join(f"\\x{b:02x}" for b in c.encode())
                   for c in name)


def _unit_unescape(name: str) -> str:
    return re.sub(rb"\\x([0-9a-f]{2})", lambda m: bytes([int(m[1], 16)]), name.encode()).decode("utf-8", "replace")


def _systemctl(*words: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *words], capture_output=True, text=True, errors="replace",
                          stdin=subprocess.DEVNULL, timeout=60)


def _shown(unit: str, *properties: str) -> dict[str, str]:
    """Some of what systemd says about a unit ({} if it can't be asked)."""
    try:
        done = _systemctl("show", unit, *(f"--property={p}" for p in properties))
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)


def _minute(said: str | None) -> str | None:
    """'Sun 2026-12-06 09:00:00 EST' -> '2026-12-06 09:00'"""
    found = re.search(r"(\d{4}-\d\d-\d\d \d\d:\d\d)", said or "")
    return found[1] if found else None


def _kept_on_linux() -> list[Kept]:
    """Every systemd user timer an Alankar program keeps (named alankar-PROGRAM-N)."""
    found = []
    folder = unit_folder()
    for timer in sorted(folder.glob("alankar-*.timer")) if folder.is_dir() else []:
        named = TIMER.match(timer.name)
        if not named:
            continue
        fields = {}
        for line in timer.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("X-Alankar-") and "=" in line:
                key, value = line.split("=", 1)
                fields[key] = value.replace("%%", "%")
        unit = timer.stem
        about = _shown(timer.name, "NextElapseUSecRealtime", "LastTriggerUSec", "UnitFileState")
        result = _shown(unit + ".service", "ExecMainStatus").get("ExecMainStatus")
        last = _minute(about.get("LastTriggerUSec"))
        found.append(Kept(f"{_unit_unescape(named['program'])} {named['number']}", _unit_unescape(named["program"]),
                          fields.get("X-Alankar-When", "?"), _minute(about.get("NextElapseUSecRealtime")), last,
                          int(result) if last and result and result.isdigit() else None,
                          fields.get("X-Alankar-Program", ""), about.get("UnitFileState", "enabled") != "disabled"))
    return found


def kept() -> list[Kept]:
    """Every schedule in Task Scheduler's folder \\Alankar (on Linux: every systemd user timer named alankar-...)."""
    if ON_LINUX:
        return sorted(_kept_on_linux(), key=lambda k: (k.program.lower(), int(NAMED.match(k.name)["number"])))
    out = _powershell(LIST).strip()
    found = []
    for task in json.loads(out) if out else []:
        name = task.get("name") or ""
        match = NAMED.match(name)
        arguments = task.get("arguments") or ""
        exe = re.match(r'\s*"([^"]+)"', arguments)
        description = task.get("description") or ""
        found.append(Kept(name, match["program"] if match else name, description.split(", from the Alankar program")[0] or "?",
                          task.get("next"), task.get("last"), task.get("result"), exe[1] if exe else "",
                          task.get("state") != "Disabled"))
    return sorted(found, key=lambda k: (k.program.lower(), int(NAMED.match(k.name)["number"])
                                        if NAMED.match(k.name) else 0))


def remove(name: str) -> None:
    if ON_LINUX:  # (alankar-PROGRAM-N: stopped, disabled, and its two files removed)
        named = NAMED.match(name)
        if not named:
            raise RuntimeError(f"'{name}' isn't the name of a schedule an Alankar program keeps.")
        unit = f"alankar-{_unit_escape(named['program'])}-{named['number']}"
        try:
            _systemctl("disable", "--now", unit + ".timer")
        except (OSError, subprocess.TimeoutExpired):
            pass  # (no systemd here: its files are removed all the same)
        for ending in (".timer", ".service"):
            (unit_folder() / (unit + ending)).unlink(missing_ok=True)
        try:
            _systemctl("daemon-reload")
        except (OSError, subprocess.TimeoutExpired):
            pass
        return
    done = subprocess.run(["schtasks", "/delete", "/tn", FOLDER + name, "/f"], capture_output=True, text=True,
                          errors="replace")
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or done.stdout.strip())


def _ended(result) -> str:
    """How the last run ended, if not well: 0 is well; 267011 is 'not run yet', 267009 'still running'; a number
    from 0xC0000000 is Windows stopping it (0xC0000005: it crashed)."""
    if result in (0, None, 267011, 267009):
        return ""
    if result >= 0xC0000000 or result < 0:
        return f" (Windows stopped it: error 0x{result & 0xFFFFFFFF:08X})"
    return f" (it ended with exit code {result})"


def main(action: str | None, program: str | None, everything: bool, say=print) -> int:
    try:
        schedules = kept()
    except (RuntimeError, OSError, json.JSONDecodeError) as problem:
        say(f"{PLACE[0].upper() + PLACE[1:]} couldn't be asked which schedules there are: {problem}")
        return 1
    if action is None:
        if not schedules:
            say(f"No Alankar program keeps a schedule in {PLACE}.")
            return 0
        say(f"Schedules kept in {PLACE} ({WHERE}), {len(schedules)} in all:")
        for k in schedules:
            say(f"\n  {k.name}: {k.when}")
            say(f"      next: {k.next or 'not again'}" + (f"   last: {k.last}{_ended(k.result)}" if k.last else ""))
            if not k.enabled:
                say("      turned off in " + ("systemd" if ON_LINUX else "Task Scheduler"))
            if not k.program_there:
                say(f"      its program isn't there any more ({k.exe or 'unknown'}): "
                    f"'alankar schedules remove {k.program}' removes it")
            else:
                say(f"      runs {k.exe}")
        programs = sorted({k.program for k in schedules})
        say(f"\nTo remove one program's: alankar schedules remove {programs[0]}. To remove every one: "
            f"alankar schedules remove --all.")
        return 0
    if action != "remove":
        say(f"'{action}' isn't something 'alankar schedules' does: 'alankar schedules' lists them, "
            f"'alankar schedules remove NAME' removes a program's.")
        return 2
    if everything == bool(program):
        say("Say which program's schedules to remove (alankar schedules remove daily_reminder), or --all for every "
            "one.")
        return 2
    wanted = program.removesuffix(".exe").removesuffix(".alk").lower() if program else None
    chosen = [k for k in schedules if everything or k.program.lower() == wanted]
    if not chosen:
        names = ", ".join(sorted({k.program for k in schedules})) or "none"
        say(f"{program} keeps no schedules in {PLACE} (the programs that do: {names}).")
        return 1
    failed = 0
    for k in chosen:
        try:
            remove(k.name)
            say(f"Removed {k.name} ({k.when}).")
        except (RuntimeError, OSError) as problem:
            failed += 1
            say(f"{k.name} couldn't be removed: {problem}")
    return 1 if failed else 0
