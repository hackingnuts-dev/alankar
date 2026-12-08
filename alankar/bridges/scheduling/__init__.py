"""The time and scheduling pillar's bridge: steps that run at set times, notifications, Windows Task Scheduler for
schedules that last after a restart, and calendars (.ics files).

    scheduling_common.c     what the others share: dates, times of day, the clock; 'the third Monday of the month of
                            d'
    scheduling_clock.c      steps that run at set times while the program runs (every day at 9am:, in 10 minutes:,
                            ...), and notifications (Windows' own, from a small icon of the program's)
    scheduling_tasks.c      schedules kept in Windows Task Scheduler (', even after a restart'), in its folder
                            \\Alankar; and which one is due, when Task Scheduler starts the program
    scheduling_calendar.c   reading and writing .ics calendars, repeats worked out, time zones moved into this
                            computer's with ICU (which comes with Windows)
    scheduling_launcher.c   alankar-scheduled.exe: what Task Scheduler starts, so the program runs with no window

Everything is part of Windows (Task Scheduler, the notification area, ICU): nothing is downloaded. A program with a
schedule that lasts after a restart has alankar-scheduled.exe put next to it when it is built.

On Linux (linux_inputs), the same C, with Linux's own in place of Windows':

    scheduling_timers_linux.c   schedules kept after a restart as systemd user timers (~/.config/systemd/user,
                                each named "alankar-PROGRAM-N"), included in scheduling_tasks.c; systemd starts the
                                program itself, so no launcher is needed
    scheduling_notify_linux.c   notifications, from the desktop's notification service over D-Bus (libdbus-1)

and calendars' time zones with the system's ICU (libicu). Nothing is downloaded.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).parent
HEADER = HERE / "scheduling.h"
COMMON = HERE / "scheduling_common.c"
CLOCK = HERE / "scheduling_clock.c"
TASKS = HERE / "scheduling_tasks.c"
CALENDAR = HERE / "scheduling_calendar.c"
LAUNCHER = HERE / "scheduling_launcher.c"
LAUNCHER_NAME = "alankar-scheduled.exe"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise", "/utf-8",
         "/we4013", "/we4047", "/we4024"]  # (a function used before it is declared is an error: its answer would be
#                                          cut to an int, as CommandLineToArgvW's once was)
SYSTEM_LIBRARIES = ["user32.lib", "shell32.lib", "ole32.lib", "oleaut32.lib", "taskschd.lib", "winmm.lib",
                    "icu.lib", "advapi32.lib"]


def _compile(source: Path) -> Path:
    from ..build import compile_once
    return compile_once(source, [*FLAGS, f"/I{HERE}"], fingerprint_extra=HEADER.read_text(encoding="utf-8")
                        + (HERE / "icu_windows.h").read_text(encoding="utf-8"))


def common_object() -> Path:
    return _compile(COMMON)


def clock_object() -> Path:
    return _compile(CLOCK)


def tasks_object() -> Path:
    return _compile(TASKS)


def calendar_object() -> Path:
    return _compile(CALENDAR)


def launcher() -> Path:
    """alankar-scheduled.exe, built once: a Windows program (no console window) that starts the Alankar program."""
    from ..build import compile_once
    return compile_once(LAUNCHER, ["/O2", "/MT", "/W3", "/utf-8", "/DUNICODE", "/D_UNICODE", "/we4013"],
                        output_suffix=".exe",
                        link_flags=["/SUBSYSTEM:WINDOWS", "shell32.lib", "user32.lib", "kernel32.lib"],
                        named=LAUNCHER_NAME)


def link_inputs() -> list:
    """What a program that uses the pillar is linked with."""
    from ...backend.zig_windows import use_msvc
    libraries = [n for n in SYSTEM_LIBRARIES if use_msvc() or n != "taskschd.lib"]  # (MinGW: in the bridge)
    return [common_object(), clock_object(), tasks_object(), calendar_object(), *libraries]


NOTIFY_LINUX = HERE / "scheduling_notify_linux.c"
TIMERS_LINUX = HERE / "scheduling_timers_linux.c"
LINUX_NOTIFICATIONS = ["dbus-1"]          # (pkg-config's names: the desktop's notifications, over D-Bus)
LINUX_TIME_ZONES = ["icu-i18n", "icu-uc"]  # (reading calendars: their times moved between time zones)


def linux_inputs(notifies: bool = False, reads_calendars: bool = False) -> list[Path]:
    """The pillar's bridge, built for Linux by Zig: the clock and dates (Alankar's own C), schedules kept after a
    restart as systemd user timers (scheduling_timers_linux.c, which runs systemctl --user), calendars, and, only in
    a program that uses them, notifications over D-Bus (libdbus-1) and time zones with the system's ICU (libicu):
    those two make the program one linked with glibc (alankar/compiler.py: linux_system_needs)."""
    from ..linux import compile_bridge
    found = [compile_bridge(source, flags=[f"-I{HERE}"], parts=[HEADER, TIMERS_LINUX])
             for source in (COMMON, CLOCK, TASKS)]
    if reads_calendars:
        # (ICU's headers, in /usr/include/unicode: after Zig's glibc's. U_DISABLE_RENAMING: ICU's functions by their
        # plain names, not this ICU's (ucal_open_74): the program finds the ICU each computer has, when it runs)
        found.append(compile_bridge(CALENDAR, flags=[f"-I{HERE}", "-DU_DISABLE_RENAMING=1", "-idirafter",
                                                     "/usr/include"], parts=[HEADER],
                                    modules=LINUX_TIME_ZONES, what="calendars' time zones (ICU)"))
    else:
        found.append(compile_bridge(CALENDAR, flags=[f"-I{HERE}", "-DALANKAR_NO_ICU"], parts=[HEADER]))
    if notifies:
        found.append(compile_bridge(NOTIFY_LINUX, flags=[f"-I{HERE}"], parts=[HEADER], modules=LINUX_NOTIFICATIONS,
                                    what="notifications (D-Bus)"))
    return found


def place_files(exe: Path) -> list[Path]:
    """Next to a program with a schedule that lasts after a restart: alankar-scheduled.exe."""
    from ..signals import _place
    return [_place(launcher(), exe.parent / LAUNCHER_NAME)]
