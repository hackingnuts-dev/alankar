"""The operating systems pillar: 'alankar build for bare metal' and Alankar OS, booted in a virtual machine.

The tests that boot Alankar OS need QEMU with its OVMF firmware ('alankar doctor' checks for it); without it they
are skipped, saying so. They only ever start programs inside QEMU, whose only disk is a read-only view of a
temporary folder: nothing touches this computer's own disks or boot settings.
"""

from __future__ import annotations

import concurrent.futures
import ctypes
import math
import random
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from alankar.backend.bare_metal import build_for_bare_metal
from alankar.errors import AlankarError
from alankar.tools.qemu import Machine, find_qemu, screen_has_text

ROOT = Path(__file__).resolve().parents[1]
KERNEL = ROOT / "alankar" / "bridges" / "bare_metal"
PARITY = ROOT / "tests" / "parity"
EXAMPLES = ROOT / "examples" / "alankar_os"

needs_qemu = pytest.mark.skipif(
    find_qemu() is None,
    reason="QEMU with OVMF isn't installed, so Alankar OS can't be booted in a virtual machine here "
           "(winget install SoftwareFreedomConservancy.QEMU; 'alankar doctor' checks it)")

STARTED = 'starting Boot0001 "UEFI Misc Device" from PciRoot(0x0)/Pci(0x2,0x0)\n'
FINISHED = "\nAlankar OS has finished. Press any key to switch the computer off."
STOPPED = "\nAlankar OS stopped because of the problem above. Press any key to switch the computer off."


def build(tmp_path: Path, source: str, name: str = "program") -> Path:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    return build_for_bare_metal(source, program).efi


def refused(tmp_path: Path, source: str) -> AlankarError:
    with pytest.raises(AlankarError) as caught:
        build(tmp_path, source)
    return caught.value


def run(efi: Path, typed: str = "") -> tuple[str, str]:
    """Boot it, type what is given, and give back what it showed and how it ended (FINISHED or STOPPED)."""
    with Machine(efi) as machine:
        machine.read_until(STARTED, 120)
        if typed:
            machine.type(typed)
        machine.read_until("Press any key to switch the computer off.", 120)
        shown = machine.output[machine.output.index(STARTED) + len(STARTED):]
        shown = shown[:shown.index("Press any key to switch the computer off.") + 41]
        machine.press("ret")
        assert machine.wait_until_off(30) == "guest-shutdown"
    for ending in (FINISHED, STOPPED):
        if shown.endswith(ending):
            return shown[:-len(ending)], ending
    raise AssertionError(f"It ended some other way:\n{shown}")


# --- the program it makes ---------------------------------------------------------------------------------------

def pe_header(efi: Path) -> dict:
    data = efi.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[pe:pe + 4] == b"PE\0\0"
    optional = pe + 24
    magic = struct.unpack_from("<H", data, optional)[0]
    directories = optional + 112
    imports = struct.unpack_from("<II", data, directories + 8)
    tls = struct.unpack_from("<II", data, directories + 9 * 8)
    return {"machine": struct.unpack_from("<H", data, pe + 4)[0], "magic": magic,
            "subsystem": struct.unpack_from("<H", data, optional + 68)[0], "imports": imports, "tls": tls,
            "characteristics": struct.unpack_from("<H", data, pe + 22)[0],
            "dll characteristics": struct.unpack_from("<H", data, optional + 70)[0]}


def test_it_makes_a_uefi_program_for_x86_64(tmp_path):
    efi = build(tmp_path, 'show "Hello from Alankar OS"\n', "hello")
    assert efi == tmp_path / "hello.efi"
    header = pe_header(efi)
    assert header["machine"] == 0x8664       # x86-64
    assert header["magic"] == 0x20B          # PE32+
    assert header["subsystem"] == 10         # an EFI application: what UEFI firmware starts
    assert header["imports"] == (0, 0)       # nothing from Windows, or from anything else
    assert header["tls"] == (0, 0)           # no thread-local storage (one thing runs at a time)
    assert not header["characteristics"] & 1           # it can be put anywhere in memory, as the firmware
    assert header["dll characteristics"] & 0x40        # chooses (its addresses are all relative to where it is)
    assert efi.stat().st_size < 200_000


def test_the_usual_helpers_and_automatic_memory_are_switched_off(tmp_path):
    source = 'name is "Alankar"\nshow "Hello, " joined with name\nshow 0.1 plus 0.2\nshow 6 times 7\n'
    made = build_for_bare_metal(source, tmp_path / "helpers.alk")
    ir = made.llvm_ir
    assert "alk.arena" not in ir and "thread_local" not in ir   # no memory arena, one per thread
    assert "alk.out" not in ir                                   # no output buffer
    for windows in ("WriteFile", "GetStdHandle", "SetConsoleOutputCP", "ExitProcess", "malloc", "AcquireSRWLock"):
        assert windows not in ir
    # what the program needs comes from the kernel, by the runtime's own names
    declared = set(re.findall(r"^declare [^@]*@\"?([\w.]+)", ir, re.M))
    assert {"alk_out_line", "alk_alloc"} <= declared
    assert declared <= {"alk_out_line", "alk_alloc", "alk_printf", "alk_stop", "memcpy", "strlen", "sprintf",
                        "snprintf", "vsnprintf", "alk_out_text", "alk_out_write"} | {d for d in declared if d.startswith("llvm.")}


def test_the_kernel_never_names_a_disk_or_a_boot_setting():
    sources = {p.name: p.read_text(encoding="utf-8") for p in KERNEL.glob("*.[ch]")}
    code = re.sub(r"/\*.*?\*/", "", "\n".join(sources.values()), flags=re.S)  # (what it does, not what it says)
    for never in ("set_variable", "SetVariable", "BLOCK_IO", "block_io", "FILE_SYSTEM", "file_system",
                  "exit_boot_services("):
        assert never not in code.replace("not_used_set_variable", ""), never
    assert "not_used_set_variable" in sources["efi.h"]  # (its slot, so the table's other services are in place)


# --- what needs an operating system --------------------------------------------------------------------------

@pytest.mark.parametrize("sentence, says", [
    ('write "x" to the file notes.txt', "files and folders"),
    ('make the folder "reports"', "files and folders"),
    ("show this folder", "files and folders"),
    ('get the page at "https://example.com" and call it home', "the internet"),
    ("create a window called Hello, 300 by 200", "windows and pictures"),
    ('run the program "notepad.exe"', "other programs"),
    ("show the words typed after the program's name", "what the program was started with"),
    ('remember a student with name "Asha" and marks 88', "files and folders"),
    ('ask the AI "What is the capital of France?" and call it capital', "the AI"),
    ("show the computer's processor", "readings of the computer"),
])
def test_sentences_that_need_an_operating_system_are_refused_by_their_line(tmp_path, sentence, says):
    mistake = refused(tmp_path, f'show "first"\n{sentence}\n')
    assert mistake.line == 2
    assert f"uses {says}, which needs an operating system, so it can't be built for bare metal" in mistake.what
    assert mistake.why and mistake.fix
    assert "if building for windows:" in mistake.fix


def test_why_is_said_in_plain_english(tmp_path):
    mistake = refused(tmp_path, 'write "x" to the file notes.txt\n')
    assert str(mistake) == (
        "Line 1: 'write \"x\" to the file notes.txt'. This sentence uses files and folders, which needs an operating "
        "system, so it can't be built for bare metal. Files are looked after by an operating system: it is what "
        "knows where each one is kept on a disk. On bare metal there is none, and Alankar OS never reads or writes "
        "a disk. Leave it out of the bare-metal program, or put it inside 'if building for windows:' so the "
        "bare-metal build skips it.")


@pytest.mark.parametrize("source, line", [
    ('results is a channel\nsend 5 to results\n', 1),
    ('numbers is a list of 1, 2 and 3\nfor each n in numbers, at the same time:\n    show n\n', 2),
])
def test_threads_an_operating_system_switches_between_are_refused(tmp_path, source, line):
    mistake = refused(tmp_path, source)
    assert mistake.line == line
    assert "doing things at the same time" in mistake.what
    assert "take turns only with 'do these at the same time:'" in mistake.why


def test_a_value_inside_a_sentence_is_named(tmp_path):
    mistake = refused(tmp_path, 'show "Hello " joined with the words typed after the program\'s name\n')
    assert mistake.what.startswith("'the words typed after the program's name' uses what the program was started with")
    assert mistake.span is not None


def test_building_for_windows_leaves_those_steps_out(tmp_path):
    efi = build(tmp_path, 'if building for windows:\n    write "x" to the file notes.txt\n'
                          'if building for bare metal:\n    show "no operating system here"\n')
    assert efi.exists()


def test_building_for_bare_metal_is_known(tmp_path):
    from alankar.compiler import check_source
    check_source('if building for bare metal:\n    show "yes"\n')
    with pytest.raises(AlankarError) as caught:
        check_source('if building for bare wood:\n    show "yes"\n')
    assert "bare metal (a computer with no operating system)" in caught.value.why


def test_machine_instructions_can_be_used(tmp_path):
    efi = build(tmp_path, "n is 20\nrun these machine instructions:\n    add {n}, 22\nshow n\n")
    assert efi.exists()


# --- the kernel's own C library, checked on this computer ---------------------------------------------------------

def windows_copy(tmp_path: Path, name: str) -> ctypes.CDLL:
    """The kernel's libc.c or maths.c, built for this computer (Windows, or Linux), with each function named
    alk_test_..."""
    if sys.platform.startswith("linux"):
        dll, target = tmp_path / f"{name}_test.so", ["-fPIC"]
    else:
        dll, target = tmp_path / f"{name}_test.dll", ["-target", "x86_64-windows-gnu"]
    done = subprocess.run([sys.executable, "-m", "ziglang", "cc", *target, "-O2", "-shared",
                           "-DALANKAR_TESTING", "-fno-sanitize=all", "-o", str(dll), str(KERNEL / f"{name}.c")],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return ctypes.CDLL(str(dll))


def test_decimals_become_the_same_text_as_on_windows(tmp_path):
    library = windows_copy(tmp_path, "libc")

    def made(form: str, *values) -> str:
        into = ctypes.create_string_buffer(2000)
        library.alk_test_snprintf(into, 2000, form.encode(), *values)
        return into.value.decode()
    random.seed(7)
    values = [0.0, -0.0, 0.1 + 0.2, 1 / 3, 1e300, 5e-324, 1.7976931348623157e308, 0.5, 1.5, 2.5, 2.675, 1e15, 1e16,
              1e-5, 123.456, 9.9999999999999995, 1e21, -7.25]
    values += [random.uniform(-1e6, 1e6) for _ in range(500)]
    values += [struct.unpack("<d", struct.pack("<Q", random.getrandbits(63)))[0] for _ in range(500)]
    for value in values:
        for form in ("%.15g", "%.0f", "%.3f", "%g", "%.17g", "%e"):
            assert made(form, ctypes.c_double(value)) == form % value, (form, value)
    assert made("%lld", ctypes.c_longlong(-9223372036854775808)) == "-9223372036854775808"
    assert made("%09lld", ctypes.c_longlong(-42)) == "-00000042"
    assert made("%04x", 255) == "00ff"
    assert made("%.*s", 3, b"abcdef") == "abc"
    assert made("%04d-%02d-%02d %02d:%02d:%02d  %s\n", 2026, 12, 5, 9, 3, 7, b"x") == "2026-12-05 09:03:07  x\n"
    assert made("%5s|%-5s|", b"ab", b"cd") == "   ab|cd   |"


def test_numbers_are_read_from_text_as_on_windows(tmp_path):
    library = windows_copy(tmp_path, "libc")
    library.alk_test_strtod.restype = ctypes.c_double
    library.alk_test_strtod.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
    for text in ("3.14", "-2.5e3", "0.1", "1e-7", "123456789", "  42", "0.30000000000000004", "1e22"):
        assert library.alk_test_strtod(text.encode(), None) == float(text)


def test_the_maths_functions_agree_with_python(tmp_path):
    library = windows_copy(tmp_path, "maths")
    library.alk_test_x87_extended()  # (as the firmware sets it)

    def function(name: str, count: int = 1):
        f = getattr(library, f"alk_test_{name}")
        f.restype, f.argtypes = ctypes.c_double, [ctypes.c_double] * count
        return f
    random.seed(11)
    # (an angle of 100,000 radians is placed in its turn with the x87's 66-bit pi: the sine is right to 1e-16 or
    # so, as an amount, which is less than 1e-14 of a sine near 0)
    for name, reference, low, high in [("sin", math.sin, -1e5, 1e5), ("cos", math.cos, -100, 100),
                                       ("tan", math.tan, -1.5, 1.5), ("exp", math.exp, -700, 700),
                                       ("log", math.log, 1e-300, 1e300), ("log10", math.log10, 1e-9, 1e9),
                                       ("atan", math.atan, -1e3, 1e3), ("asin", math.asin, -1, 1),
                                       ("acos", math.acos, -1, 1), ("sqrt", math.sqrt, 0, 1e10),
                                       ("sinh", math.sinh, -10, 10), ("tanh", math.tanh, -5, 5)]:
        f = function(name)
        for _ in range(500):
            x = random.uniform(low, high)
            assert math.isclose(f(x), reference(x), rel_tol=1e-14, abs_tol=1e-14 if name == "sin" else 1e-300), (name, x)
    power, round_ = function("pow", 2), function("round")
    for _ in range(500):
        x, y = random.uniform(0, 100), random.uniform(-50, 50)
        assert math.isclose(power(x, y), x ** y, rel_tol=1e-14)
    assert power(2.0, 10.0) == 1024.0 and power(-2.0, 3.0) == -8.0 and power(10.0, -2.0) == 0.01
    assert round_(2.5) == 3.0 and round_(-2.5) == -3.0 and round_(0.49999999999999994) == 0.0
    assert function("log10")(1000.0) == 3.0 and function("cbrt")(27.0) == 3.0
    assert function("fmod", 2)(10.0, 3.0) == 1.0


# --- the command line ----------------------------------------------------------------------------------------

def test_build_for_bare_metal_from_the_command_line(tmp_path, capsys):
    from alankar.tools import cli
    program = tmp_path / "hello.alk"
    program.write_text('show "Hello from Alankar OS"\n', encoding="utf-8")
    assert cli.main(["build", "for", "bare", "metal", str(program)]) == 0
    assert (tmp_path / "hello.efi").exists()
    said = capsys.readouterr().out
    assert "a UEFI program for x86-64 computers, with no operating system under it" in said
    assert "alankar run for bare metal" in said
    assert {"build for bare metal", "run for bare metal"} <= cli.command_names()


def test_run_for_bare_metal_opens_qemu_safely(tmp_path, monkeypatch, capsys):
    from alankar.tools import cli, qemu
    program = tmp_path / "hello.alk"
    program.write_text('show "Hello from Alankar OS"\n', encoding="utf-8")
    ran = {}
    monkeypatch.setattr(qemu, "need_qemu", lambda: qemu.Qemu(Path("qemu-system-x86_64.exe"), Path("code.fd"),
                                                              Path(__file__)))

    real_run = subprocess.run

    def fake_run(command, **how):
        if "qemu" not in str(command[0]):  # (Zig, building it)
            return real_run(command, **how)
        ran["command"] = command
        disk = Path(next(c for c in command if c.startswith("if=virtio")).split("file=fat:")[1])
        ran["booted"] = (disk / "EFI" / "BOOT" / "BOOTX64.EFI").read_bytes()[:2]
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(qemu.subprocess, "run", fake_run)
    assert cli.main(["run", "for", "bare", "metal", str(program)]) == 0
    command = ran["command"]
    assert ran["booted"] == b"MZ"
    drives = [command[i + 1] for i, c in enumerate(command) if c == "-drive"]
    assert drives[0].startswith("if=pflash,format=raw,readonly=on")                  # the firmware, unchanged
    assert "firmware-settings.fd" in drives[1]                                       # a temporary copy of its settings
    assert drives[2].startswith("if=virtio,format=raw,readonly=on,file=fat:")        # the only disk: read-only
    assert len(drives) == 3
    assert command[command.index("-nic") + 1] == "none" and "-nodefaults" in command
    assert "Nothing runs on this computer's own hardware" in capsys.readouterr().out


def test_a_bare_metal_program_takes_no_words(tmp_path, capsys):
    from alankar.tools import cli
    program = tmp_path / "hello.alk"
    program.write_text('show "hi"\n', encoding="utf-8")
    assert cli.main(["run", "for", "bare", "metal", str(program), "extra"]) == 1
    assert "can't be given words after its name" in capsys.readouterr().err


def test_doctor_says_how_to_install_qemu(monkeypatch):
    from alankar.tools import doctor, qemu
    monkeypatch.setattr(qemu, "find_qemu", lambda: None)
    [finding] = doctor.check_qemu()
    assert not finding.ok
    assert finding.fix.startswith("sudo apt install qemu-system-x86 ovmf" if sys.platform.startswith("linux") else
                                  "winget install SoftwareFreedomConservancy.QEMU")


# --- booted in a virtual machine -------------------------------------------------------------------------------

@needs_qemu
def test_milestone_a_it_boots_and_says_hello_on_the_screen(tmp_path):
    efi = build(tmp_path, (EXAMPLES / "hello.alk").read_text(encoding="utf-8"), "hello")
    with Machine(efi) as machine:
        machine.read_until(STARTED, 120)
        assert machine.read_until("Hello from Alankar OS", 60) == "Hello from Alankar OS"
        machine.read_until(FINISHED, 60)
        assert screen_has_text(machine.screen(tmp_path / "screen.ppm"))
        machine.press("ret")
        assert machine.wait_until_off(30) == "guest-shutdown"


@needs_qemu
def test_a_problem_stops_it_and_says_why(tmp_path):
    efi = build(tmp_path, 'show "before"\nitems is a list of 1, 2 and 3\nshow item 5 of items\nshow "after"\n')
    shown, ending = run(efi)
    assert ending == STOPPED
    assert shown.startswith("before\n")
    assert "after" not in shown


@needs_qemu
def test_maths_and_text_show_as_on_windows(tmp_path):
    efi = build(tmp_path, "show 0.1 plus 0.2\nshow 1 divided by 3\nshow 2 to the power of 0.5\n"
                          "show the square root of 2\nshow minus 6 times 0.0\nshow 9223372036854775807\n"
                          'show "café" in capitals\nshow "नमस्ते"\n')
    shown, ending = run(efi)
    assert ending == FINISHED
    assert shown == ("0.3\n0.333333333333333\n1.4142135623731\n1.4142135623731\n0\n9223372036854775807\nCAFé\n"
                     "??????\n")  # (capitals: English letters, as on Windows; the firmware's font has no Hindi)


KNOWN_DIFFERENCES = {
    "11_06_conditional_compilation": "",                 # it shows 'windows' only when built for Windows
    "15_02_unicode": "??????, ??????\n?????\n",          # the firmware's font has no Hindi or Japanese letters
}


@needs_qemu
def test_every_parity_program_that_builds_shows_what_it_shows_on_windows(tmp_path):
    built = []
    for program in sorted(PARITY.glob("*.alk")):
        expected = program.with_suffix(".out")
        if not expected.exists():
            continue
        try:
            efi = build_for_bare_metal(program.read_text(encoding="utf-8-sig"), program,
                                       tmp_path / (program.stem + ".efi")).efi
        except AlankarError:
            continue  # (it needs an operating system, or is a mistake on purpose)
        built.append((program, efi))
    assert len(built) >= 170

    def compare(pair):
        program, efi = pair
        typed = program.with_suffix(".in").read_text(encoding="utf-8") if program.with_suffix(".in").exists() else ""
        shown, _ = run(efi, typed)
        for line in typed.splitlines():
            shown = shown.replace(line + "\n", "", 1)  # (what is typed is shown as it is typed)
        want = KNOWN_DIFFERENCES.get(program.stem, program.with_suffix(".out").read_text(encoding="utf-8"))
        return program.stem, shown, want

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        different = [(name, shown, want) for name, shown, want in pool.map(compare, built) if shown != want]
    assert not different, different[:5]


# --- milestone (b): the keyboard -------------------------------------------------------------------------------

ECHO = '''show "Type, and Escape to stop:"
repeat forever:
    key is the next key pressed
    if key is "escape":
        stop
    if key is "enter":
        show ""
    otherwise if key is "backspace":
        rub out the last letter shown
    otherwise if key is "up":
        show "(up)" without a new line
    otherwise:
        show key without a new line
show ""
show "Done."
'''


def test_keys_on_windows_come_one_at_a_time(tmp_path):
    from alankar.compiler import build as build_for_windows
    exe = build_for_windows(ECHO, tmp_path / "echo.exe").exe
    done = subprocess.run([str(exe)], input="hé\r\nab\bc\x1b".encode(), capture_output=True, timeout=30)
    assert done.returncode == 0, done.stderr
    assert done.stdout.decode().replace("\r\n", "\n") == "Type, and Escape to stop:\nhé\nab\b \bc\nDone.\n"


def test_waiting_for_a_key_when_there_are_none_left_stops_saying_why(tmp_path):
    from alankar.compiler import build as build_for_windows
    exe = build_for_windows('key is the next key pressed\nshow key\n', tmp_path / "waits.exe").exe
    done = subprocess.run([str(exe)], input=b"", capture_output=True, timeout=30)
    assert done.returncode != 0
    assert "waited for a key, but there was nothing more to read" in done.stderr.decode()


def test_the_next_key_pressed_is_text():
    from alankar.compiler import check_source
    program = check_source('key is the next key pressed\nshow key joined with "!"\n')
    assert program is not None
    with pytest.raises(AlankarError) as caught:
        check_source('key is the next key pressed\nshow key plus 1\n')
    assert "text" in str(caught.value)


def test_a_board_has_no_keyboard_but_shows_on_one_line(tmp_path):
    from alankar.backend.arduino import build_for_arduino
    with pytest.raises(AlankarError) as caught:
        build_for_arduino('key is the next key pressed\nshow key\n', tmp_path / "board.alk", compile_it=False)
    assert "The keyboard can't be built for a board" in str(caught.value)
    sketch = build_for_arduino('show "a" without a new line\nshow "b"\n', tmp_path / "board.alk", compile_it=False)
    assert "alk_print_on_the_line(" in sketch.sketch.read_text(encoding="utf-8")


@needs_qemu
def test_milestone_b_it_reads_the_keyboard_and_shows_what_is_typed(tmp_path):
    efi = build(tmp_path, ECHO, "echo")
    with Machine(efi) as machine:
        machine.read_until("Escape to stop:", 120)
        machine.type("Hello, Alankar OS!\nab\bc")
        machine.press("up", "f1", "esc")
        machine.read_until(FINISHED, 60)
        shown = machine.output[machine.output.index("Type,"):]
        assert shown.startswith("Type, and Escape to stop:\nHello, Alankar OS!\nab\b \bc(up)f1\nDone.\n")
        machine.press("ret")
        assert machine.wait_until_off(30) == "guest-shutdown"


@needs_qemu
def test_the_keyboard_example(tmp_path):
    efi = build(tmp_path, (EXAMPLES / "keyboard.alk").read_text(encoding="utf-8"), "keyboard")
    shown, ending = run(efi, "Hi\ba there\n\x1bAsha\n")
    assert ending == FINISHED
    assert shown == ("Hello from Alankar OS. Type anything; press Escape to stop.\n\nHi\b \ba there\n\n"
                     "You typed 8 letters and spaces.\nname? Asha\nGoodbye, Asha.\n")


def test_the_keyboard_example_on_windows(tmp_path):
    from alankar.compiler import build as build_for_windows
    exe = build_for_windows((EXAMPLES / "keyboard.alk").read_text(encoding="utf-8"), tmp_path / "keyboard.exe").exe
    done = subprocess.run([str(exe)], input=b"Hi\x08a there\n\x1bAsha\n", capture_output=True, timeout=30)
    assert done.stdout.decode().replace("\r\n", "\n") == (
        "Hello from Alankar OS. Type anything; press Escape to stop.\n\nHi\b \ba there\n\n"
        "You typed 8 letters and spaces.\nname? Goodbye, Asha.\n")


@needs_qemu
def test_asking_shows_each_letter_as_it_is_typed(tmp_path):
    efi = build(tmp_path, 'ask for name\nshow "Hello, " joined with name joined with "."\n'
                          'ask for age as a whole number\nshow age plus 1\n')
    shown, ending = run(efi, "Asha\b\ba\n41\n")
    assert ending == FINISHED
    # each letter is shown as it is typed, and Backspace takes one back
    assert shown == "name? Asha\b \b\b \ba\nHello, Asa.\nage? 41\n42\n"


# --- milestone (c): the memory manager --------------------------------------------------------------------------

def memory_manager(tmp_path: Path, size: int = 1 << 20):
    library = windows_copy(tmp_path, "memory")
    for name in ("alk_alloc", "alk_calloc", "alk_realloc"):
        getattr(library, f"alk_test_{name}").restype = ctypes.c_void_p
    library.alk_test_alk_alloc.argtypes = [ctypes.c_longlong]
    library.alk_test_alk_calloc.argtypes = [ctypes.c_longlong, ctypes.c_longlong]
    library.alk_test_alk_realloc.argtypes = [ctypes.c_void_p, ctypes.c_longlong]
    library.alk_test_alk_free.argtypes = [ctypes.c_void_p]
    for name in ("alk_free_memory", "alk_used_memory", "alk_os_pieces_in_use", "alk_os_largest_free"):
        getattr(library, f"alk_test_{name}").restype = ctypes.c_longlong
    block = ctypes.create_string_buffer(size + 16)
    start = (ctypes.addressof(block) + 15) & ~15
    library.alk_test_memory_start(ctypes.c_void_p(start), ctypes.c_ulonglong(size))
    library.block = block  # (kept alive with it)
    return library


def problem(library) -> str | None:
    said = ctypes.c_char_p.in_dll(library, "alk_test_problem").value
    return said.decode() if said else None


def test_memory_given_back_is_used_again_and_joined_up(tmp_path):
    memory = memory_manager(tmp_path)
    everything = memory.alk_test_alk_free_memory()
    assert memory.alk_test_alk_used_memory() == 0 and memory.alk_test_alk_os_memory_is_sound()
    first = memory.alk_test_alk_alloc(100)
    second = memory.alk_test_alk_alloc(100)
    third = memory.alk_test_alk_alloc(100)
    assert first % 16 == 0 and second - first == 128 and third - second == 128  # (16-byte header, 16-byte steps)
    assert memory.alk_test_alk_os_pieces_in_use() == 3
    memory.alk_test_alk_free(second)
    assert memory.alk_test_alk_alloc(50) == second  # a free piece is used again
    memory.alk_test_alk_free(first)
    memory.alk_test_alk_free(second)
    memory.alk_test_alk_free(third)  # first, second and third join up again with the rest
    assert memory.alk_test_alk_free_memory() == everything and memory.alk_test_alk_os_memory_is_sound()
    assert memory.alk_test_alk_os_largest_free() == everything - 16


def test_memory_grows_in_place_when_it_can(tmp_path):
    memory = memory_manager(tmp_path)
    piece = memory.alk_test_alk_alloc(32)
    ctypes.memmove(piece, b"Alankar OS", 10)
    assert memory.alk_test_alk_realloc(piece, 10_000) == piece  # (nothing after it: it grows into the free memory)
    blocker = memory.alk_test_alk_alloc(16)
    moved = memory.alk_test_alk_realloc(piece, 20_000)
    assert moved != piece and ctypes.string_at(moved, 10) == b"Alankar OS"
    assert memory.alk_test_alk_alloc(9_000) == piece  # (where it was is free again)
    assert blocker and memory.alk_test_alk_os_memory_is_sound()


def test_the_memory_manager_agrees_with_a_model(tmp_path):
    memory = memory_manager(tmp_path, 4 << 20)
    everything = memory.alk_test_alk_free_memory()
    random.seed(3)
    held: dict[int, bytes] = {}
    for step in range(20_000):
        choice = random.random()
        if choice < 0.45 or not held:
            size = random.choice([1, 8, 16, 40, 100, 500, 4000, random.randrange(1, 70_000)])
            piece = memory.alk_test_alk_alloc(size) if random.random() < 0.8 else memory.alk_test_alk_calloc(1, size)
            if piece is None:  # (full: that's right only when no free piece is big enough)
                assert problem(memory).startswith("The program has used all of its memory")
                assert memory.alk_test_alk_os_largest_free() < size + 32
                continue
            assert all(abs(piece - other) >= 16 for other in held)
            data = bytes([step % 251]) * min(size, 64)
            ctypes.memmove(piece, data, len(data))
            held[piece] = data
        elif choice < 0.75:
            piece = random.choice(list(held))
            assert ctypes.string_at(piece, len(held[piece])) == held[piece]  # nothing else wrote over it
            memory.alk_test_alk_free(piece)
            del held[piece]
        else:
            piece = random.choice(list(held))
            size = random.randrange(1, 50_000)
            moved = memory.alk_test_alk_realloc(piece, size)
            if moved is None:
                continue
            kept = held.pop(piece)[:size]
            assert ctypes.string_at(moved, len(kept)) == kept
            held[moved] = kept
        if step % 500 == 0:
            assert memory.alk_test_alk_os_memory_is_sound(), step
    assert memory.alk_test_alk_os_pieces_in_use() == len(held)
    for piece in list(held):
        memory.alk_test_alk_free(piece)
    assert memory.alk_test_alk_free_memory() == everything and memory.alk_test_alk_os_memory_is_sound()
    assert memory.alk_test_alk_os_largest_free() == everything - 16  # all joined up into one piece again


def test_memory_given_back_twice_is_caught(tmp_path):
    memory = memory_manager(tmp_path)
    piece = memory.alk_test_alk_alloc(64)
    memory.alk_test_alk_free(piece)
    memory.alk_test_alk_free(piece)
    assert problem(memory).startswith("Alankar OS was given back memory that wasn't in use")
    memory.alk_test_memory_start(ctypes.c_void_p((ctypes.addressof(memory.block) + 15) & ~15), ctypes.c_ulonglong(1 << 20))
    memory.alk_test_alk_free(ctypes.c_void_p((ctypes.addressof(memory.block) + 15 & ~15) + 4096))
    assert problem(memory).startswith("Alankar OS was given back memory that wasn't in use")


@needs_qemu
def test_milestone_c_the_memory_manager(tmp_path):
    efi = build(tmp_path, (EXAMPLES / "memory.alk").read_text(encoding="utf-8"), "memory")
    shown, ending = run(efi)
    assert ending == FINISHED
    lines = shown.splitlines()
    assert lines[0] == "Alankar OS looks after 64 MB of memory."
    used = int(re.search(r"After making a list of 100,000 numbers: (\d+) bytes in use", shown).group(1))
    assert 800_000 < used < 1_200_000  # the list (100,000 numbers of 8 bytes) and little more: the rest was reused
    assert "The numbers add up to 333338333350000." in lines
    assert lines[-1] in ("Free: 63 MB.", "Free: 62 MB.")


@needs_qemu
def test_running_out_of_memory_stops_the_program_saying_why(tmp_path):
    efi = build(tmp_path, 'show "Filling the memory..."\nnumbers is an empty list\nrepeat forever:\n'
                          '    add 1 to the end of numbers\n')
    shown, ending = run(efi)
    assert ending == STOPPED
    assert shown == "Filling the memory...\nThe program has used all of its memory (64 MB), so it can't go on.\n"


def test_the_used_memory_is_alankar_os_own(tmp_path):
    from alankar.compiler import to_instructions
    with pytest.raises(AlankarError) as caught:
        to_instructions("show the used memory\n")
    assert "'the used memory' is Alankar OS's, so it can only be built for bare metal" in str(caught.value)
    with pytest.raises(AlankarError, match="'the free memory' needs a board or bare metal"):
        to_instructions("show the free memory\n")
    assert build(tmp_path, "if building for bare metal:\n    show the free memory\n").exists()


# --- milestone (d): two programs taking turns -------------------------------------------------------------------

TURNS_ON_BARE_METAL = """Two programs, taking turns:
  clock:   1 seconds
  counter: 1 squared is 1
  counter: 2 squared is 4
  counter: 3 squared is 9
  clock:   2 seconds
  counter: 4 squared is 16
  counter: 5 squared is 25
  counter: 6 squared is 36
  clock:   3 seconds
Both programs have finished.
"""


@needs_qemu
def test_milestone_d_two_programs_take_turns(tmp_path):
    efi = build(tmp_path, (EXAMPLES / "turns.alk").read_text(encoding="utf-8"), "turns")
    shown, ending = run(efi)
    assert ending == FINISHED
    assert shown == TURNS_ON_BARE_METAL  # (the programs start in the order they are written)


def test_the_turns_example_on_windows(tmp_path):
    from alankar.compiler import build as build_for_windows
    exe = build_for_windows((EXAMPLES / "turns.alk").read_text(encoding="utf-8"), tmp_path / "turns.exe").exe
    lines = subprocess.run([str(exe)], capture_output=True, timeout=60).stdout.decode().replace("\r\n", "\n")
    lines, expected = lines.splitlines(), TURNS_ON_BARE_METAL.splitlines()
    assert sorted(lines[1:3]) == sorted(expected[1:3]) and lines[3:] == expected[3:]  # (threads start either way)


BUSY = """to count up a number:
    x is 0.5
    for each n from 1 to number:
        x is x times 1.001 plus 0.25
        show "A " joined with n joined with " " joined with x
to count down a number:
    y is 1.5
    for each m from 1 to number:
        y is y times 0.999 plus 0.5
        show "B " joined with m joined with " " joined with y
do these at the same time:
    count up 300
    count down 300
show "both done"
"""


@needs_qemu
def test_programs_that_never_wait_still_take_turns(tmp_path):
    from alankar.compiler import build as build_for_windows
    exe = build_for_windows(BUSY, tmp_path / "busy.exe").exe
    on_windows = subprocess.run([str(exe)], capture_output=True, timeout=60).stdout.decode().splitlines()
    shown, ending = run(build(tmp_path, BUSY, "busy"))
    assert ending == FINISHED
    lines = shown.splitlines()
    for who in ("A ", "B "):  # each worked out the same as on Windows (its registers kept safe while the other ran)
        assert [l for l in lines if l.startswith(who)] == [l for l in on_windows if l.startswith(who)]
    a = [i for i, l in enumerate(lines) if l.startswith("A ")]
    b = [i for i, l in enumerate(lines) if l.startswith("B ")]
    assert b[0] < a[-1] and a[0] < b[-1]  # they took turns: neither finished before the other began
    assert lines[-1] == "both done"


@needs_qemu
def test_waiting_for_a_key_lets_the_other_program_run(tmp_path):
    efi = build(tmp_path, 'do these at the same time:\n    key is the next key pressed\n'
                          '    for each n from 1 to 5:\n        show "tick " joined with n\n        wait 0.2 seconds\n'
                          'show "done"\n')
    with Machine(efi) as machine:
        machine.read_until("tick 3", 120)  # (no key has been pressed: the ticks go on)
        machine.press("x")
        machine.read_until(FINISHED, 60)
        assert "tick 1\ntick 2\ntick 3\ntick 4\ntick 5\ndone\n" in machine.output
        machine.press("ret")
        assert machine.wait_until_off(30) == "guest-shutdown"


TASK_FAILS = """items is a list of 1, 2 and 3
do these at the same time:
    for each n from 1 to 5:
        show "fine " joined with n
        wait 0.1 seconds
    for each m from 1 to 5:
        wait 0.25 seconds
        show item (m plus 2) of items
show "after"
"""


@needs_qemu
def test_a_problem_in_one_program_stops_it_as_on_windows(tmp_path):
    from alankar.compiler import build as build_for_windows
    exe = build_for_windows(TASK_FAILS, tmp_path / "fails.exe").exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=60)
    on_windows = (done.stdout + done.stderr).decode().replace("\r\n", "\n")
    shown, ending = run(build(tmp_path, TASK_FAILS, "fails"))
    assert ending == STOPPED
    assert shown == on_windows == ("fine 1\nfine 2\nfine 3\n3\nfine 4\nfine 5\nLine 8: 'show item (m plus 2) of items'. "
                                   "There is no item 4: the list has 3 items. Check the length first, with 'the "
                                   "length of'.\n")


# --- milestone (e): a tiny command shell ------------------------------------------------------------------------

SHELL_TYPED = "help\ntime\ndate\nmemory\necho Hello   from Alankar OS\nfly\n\n"
SHELL_HELP = """  help      shows this list
  time      the time now
  date      today's date
  memory    how much memory is free and in use
  echo ...  shows the words after it
  reboot    restarts the computer
  off       switches the computer off
"""


def close_to_now(shown: str) -> None:
    import datetime
    said = re.search(r"It is (\d+):(\d\d)\.", shown)
    now = datetime.datetime.now()
    minutes = int(said.group(1)) * 60 + int(said.group(2))
    assert min(abs(minutes - (now.hour * 60 + now.minute)) % 1440, 1440 - abs(minutes - (now.hour * 60 + now.minute)) % 1440) <= 2
    assert f"Today is {now.day} {now:%B} {now.year}." in shown or now.hour == 0  # (unless it is just past midnight)


@needs_qemu
@pytest.mark.parametrize("last, reason, said", [("reboot", "guest-reset", "Alankar OS is restarting the computer."),
                                                ("off", "guest-shutdown", "Alankar OS is switching the computer off.")])
def test_milestone_e_a_tiny_command_shell(tmp_path, last, reason, said):
    efi = build(tmp_path, (EXAMPLES / "shell.alk").read_text(encoding="utf-8"), "shell")
    with Machine(efi) as machine:  # (a restart is reported, not carried out)
        machine.read_until("alankar> ", 120)
        machine.type(SHELL_TYPED + last + "\n")
        assert machine.wait_until_off(60) == reason
        shown = machine.output[machine.output.index("Alankar OS shell."):]
    assert shown.startswith("Alankar OS shell. Type help to see the commands.\nalankar> help\n" + SHELL_HELP +
                            "alankar> time\nIt is ")
    close_to_now(shown)  # (the virtual computer's clock is this computer's, in local time)
    assert re.search(r"alankar> memory\nFree: 6553\d KB\nIn use: \d+ KB\n", shown)
    assert ("alankar> echo Hello   from Alankar OS\nHello from Alankar OS\nalankar> fly\nI don't know the command 'fly'. "
            "Type help to see the commands.\nalankar> \nalankar> " + last + "\n\n" + said + "\n") in shown


def test_the_shell_on_this_computer(tmp_path):
    """The same shell, built for this computer (Windows, or Linux), whose system looks after its memory."""
    from alankar.compiler import build as build_for_this_computer
    system = "Linux" if sys.platform.startswith("linux") else "Windows"
    exe = build_for_this_computer((EXAMPLES / "shell.alk").read_text(encoding="utf-8"), tmp_path / "shell.exe").exe
    done = subprocess.run([str(exe)], input=(SHELL_TYPED + "reboot\n").encode(), capture_output=True, timeout=30)
    shown = done.stdout.decode().replace("\r\n", "\n")
    assert shown.startswith("Alankar OS shell. Type help to see the commands.\nalankar> " + SHELL_HELP)
    close_to_now(shown)
    assert f"alankar> {system} looks after this program's memory.\n" in shown
    assert shown.endswith("alankar> Hello from Alankar OS\nalankar> I don't know the command 'fly'. Type help to see the "
                          "commands.\nalankar> alankar> Restarting is only for Alankar OS.\nGoodbye.\n")


@pytest.mark.parametrize("sentence", ["restart the computer", "switch the computer off"])
def test_only_alankar_os_restarts_or_switches_off_the_computer(sentence):
    from alankar.compiler import to_instructions
    with pytest.raises(AlankarError) as caught:
        to_instructions(f'show "bye"\n{sentence}\n')
    assert caught.value.line == 2
    assert "is only for a program built for bare metal (Alankar OS), so it can't be built for windows" in caught.value.what
    assert "only the person using it decides" in caught.value.why
    to_instructions(f"if building for bare metal:\n    {sentence}\n")  # (left out of a Windows build)
