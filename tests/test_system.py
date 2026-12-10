"""The system and device pillar: readings of the computer a program runs on, checked against what Windows tells
Python (through ctypes and the standard library) at the same moment, or on Linux, what /proc and /sys say.

Readings that change from moment to moment (usage, speeds, free memory) are checked to be in range and close to
Python's, not equal; ones that don't (the number of threads, a drive's size, the processor's name) must be equal.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

ON_LINUX = sys.platform.startswith("linux")
if not ON_LINUX:
    from ctypes import wintypes


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def built(source, tmp_path, name="program") -> Path:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    return build(source, tmp_path / (name if ON_LINUX else f"{name}.exe"), path=program).exe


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


if not ON_LINUX:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD), ("total", ctypes.c_ulonglong),
                    ("free", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                    ("page_free", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                    ("virtual_free", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]

    class PowerStatus(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                    ("saver", ctypes.c_ubyte), ("life", wintypes.DWORD), ("full_life", wintypes.DWORD)]


def memory_now():
    if ON_LINUX:  # (/proc/meminfo: MemAvailable is what Windows calls available)
        found = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in Path("/proc/meminfo").read_text().splitlines()}
        return type("MemoryStatus", (), {"total": found["MemTotal"], "free": found["MemAvailable"]})
    status = MemoryStatus()
    status.length = ctypes.sizeof(MemoryStatus)
    assert ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status


def power_now():
    status = PowerStatus()
    assert ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
    return status


def supplies() -> dict:
    """On Linux: each power supply's files (/sys/class/power_supply), by its name."""
    found = {}
    folder = Path("/sys/class/power_supply")
    for supply in sorted(folder.iterdir()) if folder.is_dir() else []:
        found[supply.name] = {}
        for item in supply.iterdir():
            try:
                found[supply.name][item.name] = item.read_text().strip() if item.is_file() else ""
            except OSError:
                pass
    return found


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
    if ON_LINUX:
        info = Path("/proc/cpuinfo").read_text()
        assert name == next(line.split(":", 1)[1].strip() for line in info.splitlines()
                            if line.startswith("model name"))
        assert int(threads) == os.cpu_count() == int(each)
        assert 1 <= int(cores) <= int(threads)
        assert 0 <= float(usage) <= 100
        bases = [int(f.read_text()) for f in Path("/sys/devices/system/cpu").glob("cpu*/cpufreq/base_frequency")]
        if bases:  # (Intel's driver gives each thread's base speed: their average, as Windows works it out)
            assert abs(float(base) - sum(bases) / len(bases) / 1e6) < 0.01, (base, bases)
        else:
            assert 0.1 < float(base) < 10
        assert 0.1 < float(speed) < 10
        return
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
    if ON_LINUX:  # (each disk's file systems, by where they are mounted: Linux itself is on "/")
        assert "/" in names, names
        for name, label, kind, model, total, free, usage, read, write in drives:
            disk = shutil.disk_usage(name)
            assert abs(float(total) - disk.total / GB) < 1e-6
            assert abs(float(free) - disk.free / GB) < 1, (name, free, disk.free / GB)
            assert 0 <= float(usage) <= 100
            assert float(read) >= 0 and float(write) >= 0
            assert kind in ("SSD", "hard disk", "drive", "RAM disk", "removable", "CD or DVD"), kind
        root = drives[names.index("/")]
        assert root[2] in ("SSD", "hard disk", "drive"), root
        return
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
    assert c[3], c  # (the drive Windows is on: its model is known, and its type, unless it is a virtual machine's)
    assert c[2] in ("SSD", "hard disk") or (c[2] == "drive" and "Virtual" in c[3]), c


def test_the_battery_and_power(tmp_path):
    present, plugged, charging, charge, power, minutes, capacity, full, design, health = run(
        "b is the computer's battery\nshow b's present\nshow b's plugged in\nshow b's charging\nshow b's charge\n"
        "show b's power\nshow b's minutes left\nshow b's capacity\nshow b's full capacity\n"
        "show b's design capacity\nshow b's health\n", tmp_path)
    if ON_LINUX:
        found = supplies()
        batteries = [s for s in found.values() if s.get("type") == "Battery" and s.get("scope") != "Device"
                     and s.get("present", "1") == "1"]
        mains = [s for s in found.values() if s.get("type") == "Mains" or s.get("type", "").startswith("USB")]
        assert present == ("yes" if batteries else "no")
        if mains and not (batteries and batteries[0].get("status") == "Charging"):
            assert plugged == ("yes" if any(s.get("online") == "1" for s in mains) else "no")
        if batteries:
            battery = batteries[0]
            if "capacity" in battery:
                assert abs(float(charge) - int(battery["capacity"])) <= 1
            assert 0 < float(full) <= float(design) * 1.2 and float(design) > 0
            assert 0 <= float(capacity) <= float(full) * 1.01
            assert abs(float(health) - float(full) / float(design) * 100) < 1e-6
            assert charging == ("yes" if battery.get("status") == "Charging" else "no")
            if plugged == "yes":
                assert int(minutes) == 0 and float(power) >= 0
            else:
                assert charging == "no" and float(power) <= 0
        else:
            assert charging == "no" and float(charge) == 0 and int(minutes) == 0
        return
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
    if ON_LINUX:  # (the interface: its name, and its link speed where /sys gives it; Wi-Fi's it doesn't)
        assert Path("/sys/class/net", name).is_dir(), name
        speed = Path("/sys/class/net", name, "speed")
        try:
            given = int(speed.read_text())
        except (OSError, ValueError):
            given = 0
        assert float(link) == max(given, 0)
        assert float(down) >= 0 and float(up) >= 0 and float(received) >= 0 and float(sent) >= 0
        return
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
    assert any(row[0] == ("program" if ON_LINUX else "program.exe") for row in rows)  # (itself, as Task Manager
    #                                                                                     lists it, or Linux's ps)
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
        library = ctypes.CDLL("libnvidia-ml.so.1") if ON_LINUX else ctypes.WinDLL("nvml.dll")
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
    # (the clock it runs at this moment: an idle card can read 0 MHz, as nvidia-smi shows too, in WSL)
    assert 0 <= float(clock) <= float(highest) * 1.2 and float(memory_clock) > 0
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


def _where_root_is(names: list[str]) -> str:
    """For a failed check: what Linux says about the disk "/" is on, in full (pytest shortens a tuple)."""
    said = [f"names: {names}", f"disks: {sorted(os.listdir('/sys/block'))}"]
    device = os.stat("/").st_dev
    link = f"/sys/dev/block/{os.major(device)}:{os.minor(device)}"
    said.append(f"/ is on device {os.major(device)}:{os.minor(device)}; {link} -> "
                f"{os.readlink(link) if os.path.islink(link) else '(no such link)'}")
    said.append(f"/dev/root -> {os.path.realpath('/dev/root') if os.path.exists('/dev/root') else '(no such file)'}")
    said.append("mounts:\n" + Path("/proc/self/mounts").read_text())
    return "\n".join(said)


def test_a_temperature_with_no_reading_says_why_and_never_gives_a_number(tmp_path):
    """A cloud machine's disk, or a virtual one: its degrees are never a made-up 0. Read anyway, the program stops
    with the reason in words (and 'try to ... if that fails' carries on instead)."""
    source = ("for each t in the computer's temperatures:\n    if t's readable:\n        show \"read\"\n"
              "    otherwise:\n        show t's degrees\n")
    exe = built(source, tmp_path, "unread")
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path)
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    if done.returncode == 0:
        pytest.skip("every temperature on this computer gives a reading, so none is without one")
    assert "has no reading: " in said and len(said.split("has no reading: ")[1].strip()) > 40, said
    assert "Line 5" in said, said  # (where, as for any problem)
    assert not any(line.strip().replace(".", "").isdigit() for line in said.splitlines()), said  # (no number)
    kept_on = run("for each t in the computer's temperatures:\n    try to show t's degrees; if that fails:\n"
                  "        show \"no reading\"\nshow \"finished\"\n", tmp_path)
    assert "no reading" in kept_on and kept_on[-1] == "finished", kept_on


def test_temperatures(tmp_path):
    lines = run("for each t in the computer's temperatures:\n    if t's readable:\n"
                "        show t's name joined with \"|\" joined with t's degrees joined with \"|yes|\" joined with "
                "t's why\n    otherwise:\n        show t's name joined with \"|-|no|\" joined with t's why\n",
                tmp_path)
    rows = [line.split("|") for line in lines]
    names = [row[0] for row in rows]
    for name, degrees, readable, why in rows:
        if readable == "yes":
            assert 5 <= float(degrees) <= 110 and why == "", (name, degrees)
        else:
            assert len(why) > 40, (name, why)  # (a reason, in words)
    if ON_LINUX:  # (the disk Linux is on, named by where its file systems are: "drive / (...)")
        assert any(name.startswith("drive ") and "/" in name.split(" (")[0][6:].split(" and ") for name in names), \
            _where_root_is(names)
        assert "processor" in names or any(name.startswith(("thermal zone", "processor (")) for name in names), names
    else:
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
    lines = run("for each f in the computer's fans:\n    if f's readable:\n"
                "        show f's name joined with \"|\" joined with f's speed joined with \"|yes|\" joined with "
                "f's why\n    otherwise:\n        show f's name joined with \"|-|no|\" joined with f's why\n", tmp_path)
    for name, speed, readable, why in (line.split("|") for line in lines):
        if readable == "yes":
            assert 0 <= float(speed) <= 100 and why == ""
        else:
            assert len(why) > 40, (name, why)  # (a reason, in words: never a made-up speed)


@pytest.mark.windows_only("what Windows gives on the laptop the notes were written on (in WSL, Linux is given none of its sensors)")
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


# --- safe changes: the power plan and mode, and priorities, always put back -------------------------------------------

def power_mode() -> str:
    """Windows 11's power mode now, as the pillar names it."""
    import uuid
    guid = (ctypes.c_byte * 16)()
    assert ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme(ctypes.byref(guid)) == 0
    return {"00000000-0000-0000-0000-000000000000": "balanced",
            "961cc777-2547-4f9d-8174-7d86181b8a7a": "best power efficiency",
            "ded574b5-45a0-4f42-8737-46345c09c238": "best performance"}.get(str(uuid.UUID(bytes_le=bytes(guid))),
                                                                          "other")


@pytest.fixture
def mode_kept():
    """The power mode as it was before the test, put back after it whatever happens (as the guard should)."""
    import uuid
    before = (ctypes.c_byte * 16)()
    ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme(ctypes.byref(before))
    started = power_mode()
    if not _modes_can_change(before):
        pytest.skip("this computer's power mode can't be changed (Windows Server, or a virtual machine, keeps one)")
    yield started
    if power_mode() != started:
        ctypes.windll.powrprof.PowerSetActiveOverlayScheme(ctypes.byref(before))
        pytest.fail(f"the power mode was left changed (put back to {started} by the test)")


def _modes_can_change(before) -> bool:
    """Whether Windows takes a new power mode here (Windows Server accepts one and keeps its own)."""
    import uuid
    other = uuid.UUID("ded574b5-45a0-4f42-8737-46345c09c238" if power_mode() != "best performance"
                      else "00000000-0000-0000-0000-000000000000")
    wanted = (ctypes.c_byte * 16).from_buffer_copy(other.bytes_le)
    if ctypes.windll.powrprof.PowerSetActiveOverlayScheme(ctypes.byref(wanted)) != 0:
        return False
    changed = (ctypes.c_byte * 16)()
    ctypes.windll.powrprof.PowerGetEffectiveOverlayScheme(ctypes.byref(changed))
    ctypes.windll.powrprof.PowerSetActiveOverlayScheme(ctypes.byref(before))
    return bytes(changed) == other.bytes_le


def other_mode(mode: str) -> str:
    return "best performance" if mode != "best performance" else "balanced"


def put_back_soon(started: str) -> bool:
    """The guard puts the changes back just after the program ends."""
    deadline = time.monotonic() + 10
    while power_mode() != started:
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def test_changes_need_allow_hardware_changes_first():
    said = problem("set the power mode to best performance\n")
    assert "'set the power mode to' changes the computer, so a program does it only when it starts with 'allow " \
           "hardware changes'" in said
    assert "must be the program's first line" in problem("show 1\nallow hardware changes\n")
    assert "doesn't give a program realtime priority" in problem(
        "allow hardware changes\nset the priority of this program to realtime\n")
    assert "There is no power mode called 'fastest'" in problem("allow hardware changes\nset the power mode to fastest\n")
    assert "There is no priority called 'very high'" in problem(
        "allow hardware changes\nset the priority of this program to very high\n")
    assert "needs text here" in problem("allow hardware changes\nset the power plan to 5\n")
    assert "needs a running program or its id here" in problem(
        "allow hardware changes\nset the priority of \"chrome\" to low\n")
    analysis = analyse("allow hardware changes\nset the power plan to \"Balanced\"\nset the power mode to balanced\n"
                       "p is item 1 of the running programs\nset the priority of p to below normal\n"
                       "set the priority of 1234 to normal\nset the priority of this program to high\n"
                       "undo the hardware changes\nshow the priority of p joined with the priority of this program\n"
                       "show the computer's power plans\n")
    assert not analysis.problems, analysis.problems


def test_set_still_gives_names_values(tmp_path):
    assert run("set total to 5\nset total to total plus 1\nshow total\n", tmp_path) == ["6"]
    # (and a mistake with 'set' still shows the ordinary forms first)
    assert "'set a name to ...'" in problem("set the total to 6\n")


@pytest.mark.windows_only("Windows' power plans (Linux has none, and says so: test_linux_has_no_power_plans)")
def test_the_power_plan(tmp_path):
    plan, *plans = run("allow hardware changes\nshow the computer's power plan\nfor each plan in the computer's "
                       "power plans:\n    show plan\nset the power plan to the computer's power plan\n", tmp_path)
    assert plan in plans
    said = str(problem_running("allow hardware changes\nset the power plan to \"No such plan\"\n", tmp_path))
    assert "There is no power plan called \"No such plan\" on this computer. Its plans are: " in said
    assert f'"{plan}"' in said


def problem_running(source, tmp_path) -> str:
    exe = built(source, tmp_path, "stops")
    done = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path)
    assert done.returncode != 0
    return (done.stdout + done.stderr).decode("utf-8", "replace")


@pytest.mark.windows_only("Windows' power modes (on Linux, power-profiles-daemon's: test_power_modes_on_linux)")
def test_the_power_mode_is_put_back_when_the_program_ends(tmp_path, mode_kept):
    wanted = other_mode(mode_kept)
    assert run(f"allow hardware changes\nset the power mode to {wanted}\nshow the computer's power mode\n",
               tmp_path) == [wanted]
    assert put_back_soon(mode_kept)


@pytest.mark.windows_only("Windows' power modes (on Linux, power-profiles-daemon's: test_power_modes_on_linux)")
def test_the_power_mode_is_put_back_when_the_program_stops_at_a_mistake(tmp_path, mode_kept):
    said = problem_running(f"allow hardware changes\nset the power mode to {other_mode(mode_kept)}\n"
                           "show 1 divided by (2 minus 2)\n", tmp_path)
    assert "divide by zero" in said
    assert put_back_soon(mode_kept)


@pytest.mark.windows_only("Windows' power modes (on Linux, power-profiles-daemon's: test_power_modes_on_linux)")
def test_the_power_mode_is_put_back_when_the_program_is_closed_from_outside(tmp_path, mode_kept):
    """As Task Manager closes a program: at once, with nothing of it run after."""
    wanted = other_mode(mode_kept)
    exe = built(f"allow hardware changes\nset the power mode to {wanted}\nshow \"changed\"\nwait 60 seconds\n",
                tmp_path)
    process = subprocess.Popen([str(exe)], stdout=subprocess.PIPE, cwd=tmp_path)
    try:
        assert process.stdout.readline().strip() == b"changed"
        assert power_mode() == wanted
    finally:
        process.kill()  # (TerminateProcess)
        process.wait()
    assert put_back_soon(mode_kept)


@pytest.mark.windows_only("Windows' power modes and priority classes (on Linux: the tests after test_power_modes_on_linux)")
def test_undo_puts_changes_back_at_once(tmp_path, mode_kept):
    wanted = other_mode(mode_kept)
    assert run(f"allow hardware changes\nset the power mode to {wanted}\nshow the computer's power mode\n"
               "set the priority of this program to high\nshow the priority of this program\n"
               "undo the hardware changes\nshow the computer's power mode\nshow the priority of this program\n",
               tmp_path) == [wanted, "high", mode_kept, PRIORITIES[priority_of(os.getpid())]]


# (a program starts with the priority of what started it: on a CI runner, below normal)
PRIORITIES = {0x20: "normal", 0x4000: "below normal", 0x8000: "above normal", 0x80: "high", 0x40: "low"}


def priority_of(pid: int) -> int:
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # (PROCESS_QUERY_LIMITED_INFORMATION)
    assert handle
    try:
        return ctypes.windll.kernel32.GetPriorityClass(handle)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


@pytest.mark.windows_only("Windows' priority classes (on Linux, nice values: test_a_priority_left_changed_is_put_back_on_linux)")
def test_another_programs_priority_is_put_back(tmp_path):
    import sys
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                             creationflags=subprocess.NORMAL_PRIORITY_CLASS)  # (a CI runner's own is below normal)
    try:
        assert priority_of(other.pid) == 0x20  # (NORMAL_PRIORITY_CLASS)
        exe = built(f"allow hardware changes\nfor each p in the running programs:\n    if p's id is {other.pid}:\n"
                    f"        set the priority of p to below normal\n        show the priority of p\n"
                    f"show \"changed\"\nwait 60 seconds\n", tmp_path)
        program = subprocess.Popen([str(exe)], stdout=subprocess.PIPE, cwd=tmp_path)
        try:
            assert program.stdout.readline().strip() == b"below normal"
            assert program.stdout.readline().strip() == b"changed"
            assert priority_of(other.pid) == 0x4000  # (BELOW_NORMAL_PRIORITY_CLASS)
        finally:
            program.kill()
            program.wait()
        deadline = time.monotonic() + 10
        while priority_of(other.pid) != 0x20:
            assert time.monotonic() < deadline, "the priority wasn't put back"
            time.sleep(0.05)
    finally:
        other.kill()
        other.wait()


def test_a_program_that_isnt_running_is_said_plainly(tmp_path):
    said = problem_running("allow hardware changes\nset the priority of 4 to low\n", tmp_path)
    assert "Windows didn't let this program change program 4" in said or "There is no running program with id" \
        in said or "Linux lets a program lower a priority, but not raise it again" in said \
        or "Linux didn't let this program change program 4" in said, said


# --- safe changes on Linux: power modes (power-profiles-daemon), priorities (nice), and the guard ---------------------

linux_only = pytest.mark.skipif(not ON_LINUX, reason="about Linux (the tests above are Windows')")


def run_with_state(source, tmp_path, name="program"):
    """Build and run a program whose notes of what it changes go in the test's own folder (XDG_STATE_HOME)."""
    exe = built(source, tmp_path, name)
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path,
                          env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "state")})
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


def notes(tmp_path) -> list[Path]:
    folder = tmp_path / "state" / "alankar" / "hardware"
    return sorted(folder.glob("*.txt")) if folder.is_dir() else []


@linux_only
def test_linux_has_no_power_plans(tmp_path):
    for source in ("show the computer's power plan\n", "show the computer's power plans\n",
                   "allow hardware changes\nset the power plan to \"Balanced\"\n"):
        code, said = run_with_state(source, tmp_path)
        assert code != 0
        assert "Linux has no power plans" in said and "power-profiles-daemon" in said, said
    assert not notes(tmp_path)  # (nothing was changed, so nothing is noted)


@linux_only
def test_power_modes_on_linux(tmp_path):
    names = {"power-saver": "best power efficiency", "balanced": "balanced", "performance": "best performance"}
    try:
        now = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True, timeout=30)
    except OSError:
        now = None
    if now is None or now.returncode != 0:  # (no power-profiles-daemon: as in WSL)
        for source in ("show the computer's power mode\n",
                       "allow hardware changes\nset the power mode to best performance\n"):
            code, said = run_with_state(source, tmp_path)
            assert code != 0
            assert "Linux in WSL has no power modes" in said or "power-profiles-daemon (which Linux desktops' power " \
                "modes come from) isn't installed or isn't running" in said, said
        assert not notes(tmp_path)
        return
    started = names.get(now.stdout.strip(), "other")
    code, said = run_with_state("show the computer's power mode\n", tmp_path)
    assert code == 0 and said.strip() == started, said
    wanted = "best performance" if started != "best performance" else "balanced"
    code, said = run_with_state(f"allow hardware changes\nset the power mode to {wanted}\n"
                                f"show the computer's power mode\n", tmp_path)
    deadline = time.monotonic() + 10
    while names.get(subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True,
                                   timeout=30).stdout.strip(), "other") != started:
        assert time.monotonic() < deadline, "the power mode wasn't put back"
        time.sleep(0.1)
    assert code != 0 or said.strip() == wanted, said  # (or the computer hasn't that mode: said plainly)
    assert code == 0 or "Linux didn't change the power mode to" in said, said


@linux_only
def test_priorities_on_linux(tmp_path):
    if os.getpriority(os.PRIO_PROCESS, 0) != 0:
        pytest.skip("the tests run at a priority that isn't normal")
    code, said = run_with_state("allow hardware changes\nshow the priority of this program\n"
                                "set the priority of this program to below normal\n"
                                "show the priority of this program\nundo the hardware changes\n"
                                "show the priority of this program\n", tmp_path)
    lines = said.splitlines()
    assert lines[0] == "normal", said
    if code == 0:  # (a program that may raise a priority again: an administrator, or with a 'nice' limit)
        assert lines[1:] == ["below normal", "normal"], said
    else:  # (an ordinary user's: the change couldn't be put back, so it isn't made)
        assert "Linux lets a program lower a priority, but not raise it again without administrator rights" in said
        assert "couldn't put this program's priority back when it ends, as it promises: it changes nothing" in said
    code, said = run_with_state("allow hardware changes\nset the priority of this program to high\n", tmp_path)
    if code != 0:
        assert "Linux didn't let this program give this program a higher priority: that needs administrator " \
               "rights" in said, said
    assert "doesn't give a program realtime priority" in problem(
        "allow hardware changes\nset the priority of this program to realtime\n")
    assert not notes(tmp_path)  # (each guard put back what there was, and took its note away)


@linux_only
def test_the_guard_ends_with_the_program_on_linux(tmp_path):
    """The guard starts with the first change, keeps its note while the program runs, and puts back what it says
    (and takes it away) when the program ends, however it ends: here, killed (kill -9), with nothing of it run
    after."""
    if os.getpriority(os.PRIO_PROCESS, 0) != 0:
        pytest.skip("the tests run at a priority that isn't normal")
    exe = built("allow hardware changes\nset the priority of this program to normal\nshow \"changed\"\n"
                "wait 60 seconds\n", tmp_path)
    program = subprocess.Popen([str(exe)], stdout=subprocess.PIPE, cwd=tmp_path,
                               env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "state")})
    try:
        assert program.stdout.readline().strip() == b"changed"
        kept = notes(tmp_path)
        assert [note.name.split("-")[0] for note in kept] == [str(program.pid)], kept
    finally:
        program.kill()
        program.wait()
    deadline = time.monotonic() + 10
    while notes(tmp_path):
        assert time.monotonic() < deadline, "the guard didn't end with the program"
        time.sleep(0.05)


@linux_only
def test_a_priority_left_changed_is_put_back_on_linux(tmp_path):
    """A note whose program and guard have both ended (here: one written by hand, for a program that can't be
    running) is put back by the next program that changes something: another program's priority, lowered back to
    what the note says (an ordinary user may lower one)."""
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        assert os.getpriority(os.PRIO_PROCESS, other.pid) == 0
        stat = Path(f"/proc/{other.pid}/stat").read_text()
        started = stat[stat.rindex(")") + 2:].split()[19]
        folder = tmp_path / "state" / "alankar" / "hardware"
        folder.mkdir(parents=True)
        (folder / "999999999-1.txt").write_text(f"priority {other.pid} {started} 10\n")
        if os.getpriority(os.PRIO_PROCESS, 0) == 0:
            code, said = run_with_state("allow hardware changes\nset the priority of this program to normal\n",
                                        tmp_path)
            assert code == 0, said
            assert os.getpriority(os.PRIO_PROCESS, other.pid) == 10
            assert not notes(tmp_path)
        code, said = run_with_state(f"allow hardware changes\nshow the priority of {other.pid}\n", tmp_path)
        assert said.strip() == ("below normal" if os.getpriority(os.PRIO_PROCESS, 0) == 0 else "normal"), said
    finally:
        other.kill()
        other.wait()


# --- the examples ---------------------------------------------------------------------------------------------

EXAMPLES = Path(__file__).resolve().parent.parent / "examples" / "system"


def test_the_bottleneck_log_has_no_mistakes():
    source = (EXAMPLES / "bottleneck.alk").read_text(encoding="utf-8")
    assert not analyse(source, EXAMPLES / "bottleneck.alk").problems


@pytest.mark.skipif(not __import__("alankar.tools.install", fromlist=["x"]).raylib_installed(),
                    reason="raylib isn't installed (alankar install games)")
def test_the_dashboard_draws_the_computer(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from game_pictures import Picture, near
    source = (EXAMPLES / "dashboard.alk").read_text(encoding="utf-8")
    exe = build(source, tmp_path / "dashboard.exe", path=EXAMPLES / "dashboard.alk").exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path,
                          env={**os.environ, "ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": "80",
                               "ALANKAR_GAME_STEP": "0.02", "ALANKAR_GAME_SCREENSHOT": "shot.png"})
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    shot = Picture(tmp_path / "shot.png")
    assert (shot.width, shot.height) == (1000, 680)
    assert near(shot.at(990, 670), (80, 80, 80))                 # the background
    assert near(shot.at(31, 247), (102, 191, 255))               # the start of the memory bar: some is used
    assert near(shot.at(429, 127), (130, 130, 130), by=60) or near(shot.at(429, 127), (0, 228, 48), by=60)
    white = sum(near(shot.at(x, y), (255, 255, 255), by=40) for x in range(30, 200) for y in range(25, 50))
    assert white > 50                                            # the title
