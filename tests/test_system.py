"""The system and device pillar: readings of the computer a program runs on, checked against what Windows tells
Python (through ctypes and the standard library) at the same moment.

Readings that change from moment to moment (usage, speeds, free memory) are checked to be in range and close to
Python's, not equal; ones that don't (the number of threads, a drive's size, the processor's name) must be equal.
"""

import ctypes
import os
import shutil
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

import pytest

from alankar.compiler import analyse, build


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def built(source, tmp_path, name="program") -> Path:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    return build(source, tmp_path / f"{name}.exe", path=program).exe


def run(source, tmp_path) -> list[str]:
    exe = built(source, tmp_path)
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def build_for_web(source):
    from alankar.compiler import translate, check_source
    try:
        translate(check_source(source), target="web")
    except Exception as e:  # noqa: BLE001
        return e
    return "no problem"


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD), ("total", ctypes.c_ulonglong),
                ("free", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong), ("page_free", ctypes.c_ulonglong),
                ("virtual_total", ctypes.c_ulonglong), ("virtual_free", ctypes.c_ulonglong),
                ("extended", ctypes.c_ulonglong)]


def memory_now() -> MemoryStatus:
    status = MemoryStatus()
    status.length = ctypes.sizeof(MemoryStatus)
    assert ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status


class PowerStatus(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                ("saver", ctypes.c_ubyte), ("life", wintypes.DWORD), ("full_life", wintypes.DWORD)]


def power_now() -> PowerStatus:
    status = PowerStatus()
    assert ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
    return status


GB = 1024 ** 3


# --- reading and checking ----------------------------------------------------------------------------------------

def test_readings_are_read_and_have_kinds():
    analysis = analyse("p is the computer's processor\nm is the computer's memory\nd is the computer's drives\n"
                       "b is the computer's battery\nn is the computer's network\nr is the running programs\n"
                       "show p's base speed plus m's free plus item 1 of p's core usage\n"
                       "show b's plugged in and n's connected\nshow b's minutes left plus 1\n"
                       "first is item 1 of d\nbusiest is item 1 of r\n"
                       "show first's read speed plus busiest's memory\n")
    assert not analysis.problems, analysis.problems
    kinds = {name: str(info.kind) for name, info in analysis.names.items()}
    assert (kinds["p"], kinds["m"], kinds["b"], kinds["n"]) == ("processor", "memory", "battery", "network")
    assert (kinds["d"], kinds["r"]) == ("list of drives", "list of running programs")


def test_names_and_fields_with_the_same_words_still_work(tmp_path):
    # (the readings are 'the computer's ...' and 'the running programs': names called memory, programs and
    # running, and a record's field called read, are still what they were)
    assert run("memory is 5\nprograms is 3\nrunning is yes\nshow the memory plus 1\nshow programs\n"
               "show running\n"
               "b is a book with read yes and speed 2\nshow b's read\n", tmp_path) == ["6", "3", "yes", "yes"]


def test_a_mistake_with_a_reading_is_explained():
    assert "'the computer's processor' is a processor" in problem("x is the computer's processor plus 1\n")
    assert "'p's core usage' is a list of decimal numbers" in problem(
        "p is the computer's processor\nshow p's core usage plus 1\n")
    assert "Use one of: name, cores, threads, usage, speed, base speed, core usage" in problem(
        "p is the computer's processor\nshow p's temperature\n")


def test_readings_are_only_for_windows_programs():
    said = str(build_for_web("show the computer's memory\n"))
    assert "can only be taken in a program built for Windows" in said, said


# --- the readings, against Windows' own (through Python) -----------------------------------------------------------

def test_the_processor(tmp_path):
    lines = run("p is the computer's processor\nshow p's name\nshow p's cores\nshow p's threads\nshow p's usage\n"
                "show p's speed\nshow p's base speed\nshow the length of p's core usage\n"
                "for each usage in p's core usage:\n    if usage is less than 0 or usage is more than 100:\n"
                "        show \"out of range\"\n", tmp_path)
    name, cores, threads, usage, speed, base, each = lines
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
        assert name == winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    assert int(threads) == os.cpu_count() == int(each)
    assert 1 <= int(cores) <= int(threads)
    assert 0 <= float(usage) <= 100

    class Core(ctypes.Structure):  # (PROCESSOR_POWER_INFORMATION: each core's base speed, as Windows gives it)
        _fields_ = [(name, ctypes.c_ulong) for name in ("number", "max", "now", "limit", "idle_max", "idle_now")]
    each_core = (Core * os.cpu_count())()
    assert ctypes.windll.powrprof.CallNtPowerInformation(11, None, 0, each_core, ctypes.sizeof(each_core)) == 0
    average = sum(core.max for core in each_core) / len(each_core) / 1000  # (as Task Manager shows it)
    assert abs(float(base) - average) < 0.01, (base, average)
    assert 0.1 < float(speed) < 10


def test_memory(tmp_path):
    total, used, free, usage = (float(x) for x in run(
        "m is the computer's memory\nshow m's total\nshow m's used\nshow m's free\nshow m's usage\n", tmp_path))
    now = memory_now()
    assert abs(total - now.total / GB) < 1e-6
    assert abs(free - now.free / GB) < 2, (free, now.free / GB)  # (in the moment between the two readings)
    assert abs(used + free - total) < 1e-6
    assert abs(usage - used / total * 100) < 1e-6


def test_drives(tmp_path):
    lines = run("for each d in the computer's drives:\n    show d's name\n    show d's label\n    show d's type\n"
                "    show d's model\n    show d's total\n    show d's free\n    show d's usage\n"
                "    show d's read speed\n    show d's write speed\n", tmp_path)
    drives = [lines[i:i + 9] for i in range(0, len(lines), 9)]
    names = [d[0] for d in drives]
    assert "C:" in names
    for name, label, kind, model, total, free, usage, read, write in drives:
        if kind in ("CD or DVD", "removable"):
            continue
        disk = shutil.disk_usage(name + "\\")
        assert abs(float(total) - disk.total / GB) < 1e-6
        assert abs(float(free) - disk.free / GB) < 1, (name, free, disk.free / GB)
        assert 0 <= float(usage) <= 100
        assert float(read) >= 0 and float(write) >= 0
        assert kind in ("SSD", "hard disk", "drive", "RAM disk")
    c = drives[names.index("C:")]
    assert c[2] in ("SSD", "hard disk") and c[3], c  # (the drive Windows is on: its type and model are known)


def test_the_battery_and_power(tmp_path):
    present, plugged, charging, charge, power, minutes, capacity, full, design, health = run(
        "b is the computer's battery\nshow b's present\nshow b's plugged in\nshow b's charging\nshow b's charge\n"
        "show b's power\nshow b's minutes left\nshow b's capacity\nshow b's full capacity\n"
        "show b's design capacity\nshow b's health\n", tmp_path)
    now = power_now()
    assert plugged == ("yes" if now.ac == 1 else "no")
    has_one = now.flag not in (128, 255)
    assert present == ("yes" if has_one else "no")
    if has_one:
        assert abs(float(charge) - now.percent) <= 1
        assert 0 < float(full) <= float(design) * 1.2 and float(design) > 0
        assert 0 <= float(capacity) <= float(full) * 1.01
        assert abs(float(health) - float(full) / float(design) * 100) < 1e-6
        if plugged == "yes":
            assert int(minutes) == 0 and float(power) >= 0
        else:
            assert charging == "no" and float(power) <= 0
    else:
        assert charging == "no" and float(charge) == 0 and int(minutes) == 0


def test_the_network(tmp_path):
    connected, name, kind, link, down, up, received, sent = run(
        "n is the computer's network\nwait 0.3 seconds\nn is the computer's network\nshow n's connected\n"
        "show n's name\nshow n's type\nshow n's link speed\nshow n's download\nshow n's upload\n"
        "show n's received\nshow n's sent\n", tmp_path)
    if connected == "no":
        assert name == "" and float(link) == 0
        return
    assert name and kind in ("Wi-Fi", "Ethernet", "mobile", "other")
    assert float(link) > 0
    assert 0 <= float(down) <= float(link) * 1.5 and 0 <= float(up) <= float(link) * 1.5
    assert float(received) >= 0 and float(sent) >= 0


def test_running_programs_the_largest_first(tmp_path):
    exe = built("programs is the running programs\nshow the length of programs\n"
                "for each p in programs:\n    show p's name joined with \"|\" joined with p's id joined with \"|\" "
                "joined with p's memory joined with \"|\" joined with p's processor\n", tmp_path)
    process = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path)
    lines = process.stdout.decode("utf-8").replace("\r\n", "\n").splitlines()
    count, rows = int(lines[0]), [line.split("|") for line in lines[1:]]
    assert count == len(rows) > 10
    memories = [float(row[2]) for row in rows]
    assert memories == sorted(memories, reverse=True)
    assert all(0 <= float(row[3]) <= 100 for row in rows)
    assert any(row[0] == "program.exe" for row in rows)  # (itself, as Task Manager lists it)
    assert all(int(row[1]) > 0 for row in rows)  # (no System Idle Process: it is the processor's idle time)


def test_readings_after_the_first_are_quick(tmp_path):
    """A usage or speed is measured since the last reading: the first waits a quarter of a second to have
    something to measure, and the readings after it take only as long as asking Windows."""
    lines = run("p is the computer's processor\nd is the computer's drives\nn is the computer's network\n"
                "r is the running programs\nmeasure how long this takes and call it seconds:\n"
                "    repeat 20 times:\n        p is the computer's processor\n        m is the computer's memory\n"
                "        d is the computer's drives\n        b is the computer's battery\n"
                "        n is the computer's network\nshow seconds\n", tmp_path)
    assert float(lines[-1]) < 2.0, lines  # (20 rounds of all five; the running programs are read only once)


# --- the graphics card (NVIDIA's management library) ------------------------------------------------------------------

def nvml():
    """NVIDIA's management library, called directly (None where there is no NVIDIA driver)."""
    try:
        library = ctypes.WinDLL("nvml.dll")
    except OSError:
        return None
    return library if library.nvmlInit_v2() == 0 else None


needs_nvidia = pytest.mark.skipif(nvml() is None, reason="no NVIDIA graphics card driver here")


def test_the_graphics_card_is_read_and_has_a_kind():
    analysis = analyse("card is the graphics card\ncards is the graphics cards\nalso is the computer's graphics card\n"
                       "show card's temperature plus card's memory free plus card's highest clock\n"
                       "show card's limited by joined with card's performance state\n")
    assert not analysis.problems, analysis.problems
    kinds = {name: str(info.kind) for name, info in analysis.names.items()}
    assert (kinds["card"], kinds["cards"], kinds["also"]) == ("graphics card", "list of graphics cards",
                                                             "graphics card")


@needs_nvidia
def test_the_graphics_card(tmp_path):
    lines = run("card is the graphics card\nshow card's name\nshow card's driver\nshow card's usage\n"
                "show card's memory activity\nshow card's temperature\nshow card's memory total\n"
                "show card's memory used\nshow card's memory free\nshow card's power\nshow card's power limit\n"
                "show card's clock speed\nshow card's memory clock\nshow card's highest clock\n"
                "show card's performance state\nshow card's limited by\nshow the length of the graphics cards\n",
                tmp_path)
    (name, driver, usage, activity, temperature, total, used, free, power, limit, clock, memory_clock, highest, state,
     limited, count) = lines
    nv = nvml()
    card = ctypes.c_void_p()
    assert nv.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(card)) == 0
    buffer = ctypes.create_string_buffer(96)
    nv.nvmlDeviceGetName(card, buffer, 96)
    assert name == buffer.value.decode()
    nv.nvmlSystemGetDriverVersion(buffer, 96)
    assert driver == buffer.value.decode()
    memory = (ctypes.c_ulonglong * 3)()
    nv.nvmlDeviceGetMemoryInfo(card, memory)
    assert abs(float(total) - memory[0] / GB) < 1e-6
    assert abs(float(used) + float(free) - float(total)) < 0.01
    highest_now = ctypes.c_uint()
    nv.nvmlDeviceGetMaxClockInfo(card, 0, ctypes.byref(highest_now))
    assert float(highest) == highest_now.value
    count_now = ctypes.c_uint()
    nv.nvmlDeviceGetCount_v2(ctypes.byref(count_now))
    assert int(count) == count_now.value
    assert 0 <= float(usage) <= 100 and 0 <= float(activity) <= 100
    assert 10 <= float(temperature) <= 110
    assert 0 < float(power) <= float(limit) * 1.5 and float(limit) > 0
    assert 0 < float(clock) <= float(highest) * 1.2 and float(memory_clock) > 0
    assert 0 <= int(state) <= 15
    assert limited in ("nothing", "nothing to do", "power limit", "temperature", "power supply",
                       "temperature or power supply", "clock setting", "sync boost", "a reason NVIDIA doesn't name",
                       "not known")


@needs_nvidia
def test_reading_the_graphics_card_is_quick(tmp_path):
    lines = run("card is the graphics card\nmeasure how long this takes and call it seconds:\n"
                "    repeat 100 times:\n        card is the graphics card\nshow seconds\n", tmp_path)
    assert float(lines[-1]) < 1.0, lines  # (NVIDIA's library is started once; each reading after is quick)


def test_no_graphics_card_is_said_plainly(tmp_path):
    """Without NVIDIA's driver (as here, with the library hidden), the program says so in plain words."""
    exe = built("show the length of the graphics cards\ncard is the graphics card\n", tmp_path)
    done = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path,
                          env={**os.environ, "ALANKAR_NO_NVML": "1"})
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    assert done.returncode != 0
    assert said.startswith("0"), said
    assert "There is no NVIDIA graphics card to read here" in said, said


# --- temperatures and fans: what Windows lets a program read, and why not where it doesn't --------------------------

def test_temperatures_and_fans_are_read_and_have_kinds():
    analysis = analyse("t is the computer's temperatures\nf is the computer's fans\nfirst is item 1 of t\n"
                       "fan is item 1 of f\nshow first's degrees plus fan's speed\n"
                       "show first's readable and fan's readable\nshow first's why joined with fan's name\n")
    assert not analysis.problems, analysis.problems
    kinds = {name: str(info.kind) for name, info in analysis.names.items()}
    assert (kinds["t"], kinds["f"]) == ("list of temperatures", "list of fans")


def test_temperatures(tmp_path):
    lines = run("for each t in the computer's temperatures:\n    show t's name joined with \"|\" joined with "
                "t's degrees joined with \"|\" joined with t's readable joined with \"|\" joined with t's why\n",
                tmp_path)
    rows = [line.split("|") for line in lines]
    names = [row[0] for row in rows]
    for name, degrees, readable, why in rows:
        if readable == "yes":
            assert 5 <= float(degrees) <= 110 and why == "", (name, degrees)
        else:
            assert float(degrees) == 0 and len(why) > 40, (name, why)  # (a reason, in words)
    assert any(name.startswith("drive C:") for name in names), names  # (Windows' own drive: always listed)
    assert "processor" in names or any(name.startswith("thermal zone") for name in names), names
    if nvml() is not None:
        card = next(row for row in rows if row[0].startswith("graphics card ("))
        assert card[2] == "yes"
        degrees = ctypes.c_uint()
        handle = ctypes.c_void_p()
        nvml().nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle))
        nvml().nvmlDeviceGetTemperature(handle, 0, ctypes.byref(degrees))
        assert abs(float(card[1]) - degrees.value) <= 3


def test_fans(tmp_path):
    lines = run("for each f in the computer's fans:\n    show f's name joined with \"|\" joined with f's speed "
                "joined with \"|\" joined with f's readable joined with \"|\" joined with f's why\n", tmp_path)
    for name, speed, readable, why in (line.split("|") for line in lines):
        if readable == "yes":
            assert 0 <= float(speed) <= 100 and why == ""
        else:
            assert float(speed) == 0 and len(why) > 40, (name, why)


def test_temperatures_are_left_out_of_nothing_on_this_laptop(tmp_path):
    """What this laptop gives, as the pillar's notes say (skipped on another computer)."""
    lines = run("for each t in the computer's temperatures:\n    show t's name joined with \"|\" joined with "
                "t's readable\n", tmp_path)
    found = dict(line.split("|") for line in lines)
    if "graphics card (NVIDIA GeForce RTX 5090 Laptop GPU)" not in found:
        pytest.skip("not the laptop the notes were written on")
    assert found["graphics card (NVIDIA GeForce RTX 5090 Laptop GPU)"] == "yes"
    assert found["drive C: (3500 SED Micron 2048GB)"] == "yes"
    assert found["processor"] == "no" and found["battery"] == "no"
