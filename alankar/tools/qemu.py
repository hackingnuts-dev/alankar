"""Booting a program built for bare metal in a virtual machine: QEMU, with OVMF (EDK II's UEFI firmware).

    alankar run for bare metal hello.alk     opens it in a QEMU window, to try it with the keyboard

and the tests use a Machine with no window: what the program shows comes back through the virtual computer's
serial port (the firmware sends what is on the screen there too), keys are pressed through QEMU's own control
channel (QMP), and pictures of the screen are taken the same way.

QEMU is a separate tool, used only for this and for tests: nothing from it is ever part of a program Alankar
builds. Its licence is the GPL (version 2); OVMF's is BSD-2-Clause-Patent. See docs/bare-metal-licences.md.

Safety: the program only ever runs inside the virtual machine, never on this computer's own hardware. The virtual
machine's only disk is a read-only view of a temporary folder holding the program (EFI/BOOT/BOOTX64.EFI, where
UEFI firmware looks for a program to start); its firmware settings are a temporary copy, thrown away afterwards;
it has no network. Nothing on a real disk, partition or boot setting is touched.
"""

from __future__ import annotations

import codecs
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from ..errors import BuildError

QEMU_FOLDERS = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "qemu"]
# OVMF on Linux, where the ovmf package puts it: (the firmware, the template for its settings)
LINUX_FIRMWARE = [(Path("/usr/share/OVMF/OVMF_CODE_4M.fd"), Path("/usr/share/OVMF/OVMF_VARS_4M.fd")),
                  (Path("/usr/share/OVMF/OVMF_CODE.fd"), Path("/usr/share/OVMF/OVMF_VARS.fd")),
                  (Path("/usr/share/edk2/x64/OVMF_CODE.4m.fd"), Path("/usr/share/edk2/x64/OVMF_VARS.4m.fd"))]
INSTALL_HINT = ("QEMU runs programs built for bare metal in a virtual machine. Install QEMU for Windows from "
                "https://qemu.weilnetz.de/w64/ (the newest stable installer, such as qemu-w64-setup-20260811.exe "
                "for QEMU 11.1.0; it asks for administrator rights), or with: winget install "
                "SoftwareFreedomConservancy.QEMU. Its OVMF firmware (share\\edk2-x86_64-code.fd) comes with it. "
                "'alankar doctor' checks it.")


@dataclass
class Qemu:
    program: Path          # qemu-system-x86_64.exe
    firmware: Path         # OVMF: edk2-x86_64-code.fd
    settings: Path         # the template for the firmware's settings: edk2-i386-vars.fd

    def version(self) -> str:
        done = subprocess.run([str(self.program), "--version"], capture_output=True, text=True, timeout=30)
        first = (done.stdout or "").splitlines()[0] if done.stdout else ""
        return first.replace("QEMU emulator version", "").strip().split(" ")[0] or "unknown"


def find_qemu() -> Qemu | None:
    """QEMU and its OVMF firmware: ALANKAR_QEMU (QEMU's folder), then PATH, then C:\\Program Files\\qemu."""
    places = []
    if os.environ.get("ALANKAR_QEMU"):
        places.append(Path(os.environ["ALANKAR_QEMU"]))
    on_path = shutil.which("qemu-system-x86_64")
    if on_path:
        places.append(Path(on_path).parent)
    places += QEMU_FOLDERS
    for folder in places:
        program = folder / "qemu-system-x86_64.exe"
        firmware = folder / "share" / "edk2-x86_64-code.fd"
        settings = folder / "share" / "edk2-i386-vars.fd"
        if program.exists() and firmware.exists() and settings.exists():
            return Qemu(program, firmware, settings)
    if on_path and sys.platform.startswith("linux"):  # (Ubuntu's and Debian's packages: qemu-system-x86, ovmf)
        for code, variables in LINUX_FIRMWARE:
            if code.exists() and variables.exists():
                return Qemu(Path(on_path), code, variables)
    return None


def need_qemu() -> Qemu:
    found = find_qemu()
    if found is None:
        raise BuildError("QEMU isn't installed. " + INSTALL_HINT)
    return found


def _listener() -> socket.socket:
    """A socket on this computer, already listening, that QEMU connects to. (Not a port found free and let go for
    QEMU to listen on: something else could take it in between, as happened with four QEMUs started at once.)"""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    return s


def _prepare(efi: Path, qemu: Qemu, work: Path) -> list[str]:
    """The boot disk (a temporary folder, seen read-only) and a temporary copy of the firmware's settings."""
    boot = work / "disk" / "EFI" / "BOOT"
    boot.mkdir(parents=True)
    shutil.copyfile(efi, boot / "BOOTX64.EFI")
    settings = work / "firmware-settings.fd"
    shutil.copyfile(qemu.settings, settings)
    return ["-machine", "q35", "-m", "256M", "-nodefaults", "-vga", "std", "-nic", "none",
            "-rtc", "base=localtime",  # (the clock in local time, as Windows keeps a PC's clock)
            "-drive", f"if=pflash,format=raw,readonly=on,file={qemu.firmware}",
            "-drive", f"if=pflash,format=raw,file={settings}",
            "-drive", f"if=virtio,format=raw,readonly=on,file=fat:{work / 'disk'}"]


def run_in_window(efi: Path, title: str) -> int:
    """Open the program in a QEMU window and wait until the window is closed or the program switches the
    computer off. A restart starts the program again, as a real computer would."""
    qemu = need_qemu()
    with tempfile.TemporaryDirectory(prefix="alankar-os-") as work:
        command = [str(qemu.program), *_prepare(efi, qemu, Path(work)), "-name", title]
        return subprocess.run(command).returncode


class Machine:
    """A virtual computer running a program built for bare metal, with no window, for tests: what it shows comes
    back through its serial port, and keys are pressed through QEMU's control channel (QMP)."""

    def __init__(self, efi: Path, qemu: Qemu | None = None, restart: bool = False):
        self.qemu = qemu or need_qemu()
        self._work = tempfile.TemporaryDirectory(prefix="alankar-os-test-")
        work = Path(self._work.name)
        # (QEMU connects to both before the virtual computer starts, so nothing it shows is missed)
        serial_listener, control_listener = _listener(), _listener()
        serial_port, control_port = serial_listener.getsockname()[1], control_listener.getsockname()[1]
        command = [str(self.qemu.program), *_prepare(efi, self.qemu, work), "-display", "none",
                   "-serial", f"tcp:127.0.0.1:{serial_port}",
                   "-qmp", f"tcp:127.0.0.1:{control_port}"]
        # Switching off pauses the virtual computer instead of ending QEMU, so a test can still ask it why it
        # stopped (and a key press that switches it off is still answered); without restart, restarting does too.
        command += ["-action", "shutdown=pause"]
        if not restart:
            command += ["-action", "reboot=shutdown"]
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            self.serial = _accept(serial_listener, self.process)
            self.control = _accept(control_listener, self.process)
        finally:
            serial_listener.close()
            control_listener.close()
        self.serial.settimeout(0.2)
        self.control.settimeout(30)
        self._control_text = b""
        self._answers: list[dict] = []
        self.events: list[dict] = []
        self._ask({"execute": "qmp_capabilities"}, greeting=True)
        self._letters = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._held = ""    # (part of a screen code, not shown yet)
        self.output = ""   # everything the serial port has sent, with the firmware's screen codes left out
        self._seen = 0     # how much of it read_until has gone past

    # --- what it shows -------------------------------------------------------------------------------------
    def _read(self) -> bool:
        try:
            data = self.serial.recv(65536)
        except (TimeoutError, socket.timeout):
            return False
        except OSError:
            return False
        if not data:
            return False
        # (a letter, or a screen code, cut in two by the network: the rest of it comes next time)
        text = self._held + self._letters.decode(data)
        cut = text.rfind("\x1b")
        if cut >= 0 and not re.match(r"\x1b\[[0-9;=?]*[A-Za-z]", text[cut:]) and len(text) - cut < 16:
            self._held = text[cut:]
            text = text[:cut]
        else:
            self._held = ""
        self.output += _plain(text)
        return True

    def read_until(self, text: str, seconds: float = 60) -> str:
        """Wait until the program has shown this text (after what was waited for last), and give back what it
        showed up to and including it."""
        end = time.monotonic() + seconds
        while True:
            found = self.output.find(text, self._seen)
            if found >= 0:
                shown = self.output[self._seen:found + len(text)]
                self._seen = found + len(text)
                return shown
            if time.monotonic() > end or (self.process.poll() is not None and not self._read()):
                raise AssertionError(f"Alankar OS didn't show {text!r} within {seconds:g} seconds. It showed:\n"
                                     + self.output[-3000:])
            self._read()

    # --- the keyboard and the screen ---------------------------------------------------------------------------
    def press(self, *keys: str) -> None:
        """Press keys, one after another, on the virtual computer's keyboard: QEMU's names for them ('a', 'shift-a',
        'ret', 'spc', 'backspace', 'minus')."""
        for key in keys:
            names = key.split("-")
            self._ask({"execute": "send-key", "arguments": {
                "keys": [{"type": "qcode", "data": name} for name in names], "hold-time": 30}})
            time.sleep(0.06)

    def type(self, text: str) -> None:
        """Type text on the virtual computer's keyboard, letter by letter (\\n is Enter)."""
        self.press(*[_KEYS.get(c) or (f"shift-{c.lower()}" if c.isupper() else c) for c in text])

    def screen(self, into: Path) -> Path:
        """A picture of the screen (a PPM file)."""
        self._ask({"execute": "screendump", "arguments": {"filename": str(into)}})
        return into

    # --- ending ---------------------------------------------------------------------------------------------
    def wait_until_off(self, seconds: float = 60) -> str:
        """Wait until the virtual computer switches itself off (or restarts, with restart=False); give back why,
        as QEMU says it: 'guest-shutdown' or 'guest-reset' (or 'ended' if QEMU itself ended)."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self._read()
            for event in self.events:
                if event.get("event") == "SHUTDOWN":
                    return event.get("data", {}).get("reason", "")
            if self.process.poll() is not None:
                return "ended"
            try:
                self.control.settimeout(0.2)
                self._take_control_text()
            except (TimeoutError, socket.timeout):
                pass
            finally:
                self.control.settimeout(30)
        raise AssertionError(f"The virtual computer didn't switch off within {seconds:g} seconds. It showed:\n"
                             + self.output[-3000:])

    def close(self) -> None:
        if self.process.poll() is None:
            try:
                self._ask({"execute": "quit"})
            except OSError:
                pass
            try:
                self.process.wait(15)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(15)
        for s in (self.serial, self.control):
            try:
                s.close()
            except OSError:
                pass
        if self.process.stdout:
            self.process.stdout.close()
        self._work.cleanup()

    def __enter__(self) -> "Machine":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    # --- QMP --------------------------------------------------------------------------------------------------
    def _take_control_text(self) -> None:
        data = self.control.recv(65536)
        if not data:
            raise OSError("QEMU closed its control channel")
        self._control_text += data
        while b"\n" in self._control_text:
            line, self._control_text = self._control_text.split(b"\n", 1)
            if line.strip():
                message = json.loads(line)
                if "event" in message:
                    self.events.append(message)
                else:
                    self._answers.append(message)

    def _ask(self, request: dict, greeting: bool = False) -> dict:
        if greeting:
            while not self._answers:
                self._take_control_text()
            self._answers.clear()
        self.control.sendall(json.dumps(request).encode() + b"\n")
        while not self._answers:
            self._take_control_text()
        answer = self._answers.pop(0)
        if "error" in answer:
            raise AssertionError(f"QEMU refused {request['execute']}: {answer['error'].get('desc')}")
        return answer.get("return", {})


_KEYS = {" ": "spc", "\n": "ret", "-": "minus", "=": "equal", ".": "dot", ",": "comma", "/": "slash",
         ";": "semicolon", "'": "apostrophe", "!": "shift-1", "?": "shift-slash", ":": "shift-semicolon",
         "\b": "backspace", "\"": "shift-apostrophe", "(": "shift-9", ")": "shift-0", "_": "shift-minus",
         "+": "shift-equal", "*": "shift-8", "\x1b": "esc"}


def _accept(listener: socket.socket, process: subprocess.Popen) -> socket.socket:
    """QEMU's connection to the listener, once it makes it (it gives up after 30 seconds, or if QEMU stops)."""
    listener.settimeout(0.2)
    end = time.monotonic() + 30
    while True:
        try:
            connection, _ = listener.accept()
            connection.settimeout(None)
            return connection
        except TimeoutError:
            if process.poll() is not None:
                said = process.stdout.read().decode(errors="replace") if process.stdout else ""
                raise BuildError(f"QEMU stopped before it started the virtual computer:\n{said}".strip()) from None
            if time.monotonic() > end:
                raise BuildError("QEMU didn't connect to Alankar within 30 seconds.") from None


def _plain(text: str) -> str:
    """What the serial port sent, without the firmware's codes for the screen (ESC [ ... letter) or \\r."""
    return re.sub(r"\x1b\[[0-9;=?]*[A-Za-z]", "", text).replace("\r", "")


def screen_has_text(picture: Path) -> bool:
    """Whether a picture of the screen (PPM) has anything on it other than its background."""
    data = picture.read_bytes()
    # header: P6 <width> <height> <max>, then the pixels
    parts, at = [], 0
    while len(parts) < 4:
        while data[at:at + 1].isspace():
            at += 1
        start = at
        while not data[at:at + 1].isspace():
            at += 1
        parts.append(data[start:at])
    pixels = data[at + 1:]
    background = pixels[:3]
    return any(pixels[i:i + 3] != background for i in range(0, len(pixels), 3 * 7))
