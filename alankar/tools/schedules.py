"""alankar schedules: the schedules Alankar programs keep in Windows Task Scheduler (', even after a restart'), and
removing them.

    alankar schedules                       every one, with when it next happens and whether its program is still there
    alankar schedules remove daily_reminder every one of that program's
    alankar schedules remove --all          every one

They are all in Task Scheduler's folder \\Alankar, named after the program ("daily_reminder 1"), so they can be seen
and removed in Task Scheduler itself too. Nothing here needs an administrator."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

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


def kept() -> list[Kept]:
    """Every schedule in Task Scheduler's folder \\Alankar."""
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
        say(f"Windows Task Scheduler couldn't be asked which schedules there are: {problem}")
        return 1
    if action is None:
        if not schedules:
            say("No Alankar program keeps a schedule in Windows Task Scheduler.")
            return 0
        say(f"Schedules kept in Windows Task Scheduler (its folder \\Alankar), {len(schedules)} in all:")
        for k in schedules:
            say(f"\n  {k.name}: {k.when}")
            say(f"      next: {k.next or 'not again'}" + (f"   last: {k.last}{_ended(k.result)}" if k.last else ""))
            if not k.enabled:
                say("      turned off in Task Scheduler")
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
        say(f"{program} keeps no schedules in Windows Task Scheduler (the programs that do: {names}).")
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
