"""The healthcare pillar: heart signals (ECGs), their beats, heart rate and irregular beats. An educational tool, not a
medical device.

Checked against things that don't depend on the bridge: WFDB and EDF files written here, from beats placed at known
times (with an early, wide beat where the test puts one), and their marks; the two MIT-BIH records in
examples/heart/mitdb against their cardiologists' marks and their pinned SHA-256 values. No other recording of
anyone is used.
"""

import hashlib
import math
import os
import random
import struct
import subprocess
from pathlib import Path

import pytest

from alankar.compiler import analyse, build, check_source
from alankar.errors import AlankarError

ROOT = Path(__file__).resolve().parents[1]
MITDB = ROOT / "examples" / "heart" / "mitdb"
NOTICE = "Educational tool, not a medical device."


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, name="program", ok=True, env=None) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=180, cwd=tmp_path,
                          env={**os.environ, **(env or {})})
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def needs_raylib():
    from alankar.bridges.games import RaylibMissing, raylib_source
    try:
        raylib_source()
    except RaylibMissing:
        pytest.skip("raylib isn't installed (alankar install games)")


# --- heart signals made by the test ---------------------------------------------------------------------------

def wave(t, centre, height, width):
    return height * math.exp(-((t - centre) / width) ** 2 / 2)


def ecg(times, rate=360, seconds=20.0, wide=(), seed=1):
    """Millivolts: a P, QRS and T wave for each beat time (a wide beat in 'wide': no P, a broad, tall QRS), with a
    little noise and baseline wander."""
    noise = random.Random(seed)
    out = [0.0] * int(rate * seconds)
    for k, beat in enumerate(times):
        broad = k in wide
        for i in range(max(0, int((beat - 0.4) * rate)), min(len(out), int((beat + 0.5) * rate))):
            t = i / rate
            if broad:
                v = wave(t, beat, 1.6, 0.03) - wave(t, beat + 0.08, 0.7, 0.04) - wave(t, beat + 0.3, 0.3, 0.06)
            else:
                v = (wave(t, beat - 0.16, 0.12, 0.02) - wave(t, beat - 0.025, 0.1, 0.008)
                     + wave(t, beat, 1.1, 0.01) - wave(t, beat + 0.03, 0.25, 0.009) + wave(t, beat + 0.25, 0.3, 0.04))
            out[i] += v
    for i in range(len(out)):
        out[i] += 0.1 * math.sin(2 * math.pi * 0.3 * i / rate) + noise.gauss(0, 0.01)
    return out


def regular_times(bpm, seconds, start=0.6):
    times, t = [], start
    while t < seconds - 0.6:
        times.append(t)
        t += 60 / bpm
    return times


def write_wfdb(folder, name, mv, rate=360, fmt=16, marks=(), gain=200, baseline=1024):
    """A WFDB record: NAME.hea, NAME.dat (format 16 or 212, one lead 'MLII'), and NAME.atr if marks are given (time
    in seconds, label 'N' or 'V')."""
    digital = [max(-2048, min(2047, round(v * gain) + baseline)) for v in mv]
    if fmt == 16:
        data = b"".join(struct.pack("<h", d) for d in digital)
    else:  # 212: two 12-bit samples in three bytes
        if len(digital) % 2:
            digital.append(baseline)
        data = bytearray()
        for a, b in zip(digital[0::2], digital[1::2]):
            a &= 0xFFF
            b &= 0xFFF
            data += bytes([a & 0xFF, ((a >> 8) & 0x0F) | (((b >> 8) & 0x0F) << 4), b & 0xFF])
        digital = digital[:len(mv)]
    (folder / f"{name}.dat").write_bytes(bytes(data))
    (folder / f"{name}.hea").write_text(
        f"{name} 1 {rate} {len(mv)}\n{name}.dat {fmt} {gain} 12 {baseline} {digital[0]} 0 0 MLII\n# made by a test\n",
        encoding="ascii", newline="\n")
    if marks:
        codes = {"N": 1, "V": 5, "A": 8}
        out, at = bytearray(), 0
        for time, label in marks:
            sample = round(time * rate)
            gap = sample - at
            if gap > 1023:
                out += struct.pack("<H", 59 << 10)
                out += struct.pack("<HH", (gap >> 16) & 0xFFFF, gap & 0xFFFF)
                gap = 0
            out += struct.pack("<H", (codes[label] << 10) | gap)
            at = sample
        out += b"\0\0"
        (folder / f"{name}.atr").write_bytes(bytes(out))


def write_edf(path, signals, seconds, units="uV"):
    """An EDF file: signals is a list of (label, rate, values in units). One-second data records."""
    ns = len(signals)

    def field(text, size):
        return str(text).ljust(size)[:size].encode("ascii")

    head = (field("0", 8) + field("X X X X", 80) + field("Startdate X X X X", 80) + field("01.01.00", 8)
            + field("00.00.00", 8) + field(256 + 256 * ns, 8) + field("", 44) + field(seconds, 8) + field(1, 8)
            + field(ns, 4))
    parts = [[field(label, 16) for label, _, _ in signals], [field("", 80)] * ns, [field(units, 8)] * ns,
             [field(-5000, 8)] * ns, [field(5000, 8)] * ns, [field(-32768, 8)] * ns, [field(32767, 8)] * ns,
             [field("", 80)] * ns, [field(rate, 8) for _, rate, _ in signals], [field("", 32)] * ns]
    head += b"".join(b"".join(p) for p in parts)
    scale = 65535 / 10000
    body = bytearray()
    for second in range(seconds):
        for _, rate, values in signals:
            for v in values[second * rate:(second + 1) * rate]:
                body += struct.pack("<h", max(-32768, min(32767, round((v + 5000) * scale - 32768))))
    path.write_bytes(head + bytes(body))


def numbers(text):
    return [float(x) for x in text.split()]


# --- made up heart signals ------------------------------------------------------------------------------------

def test_a_made_up_heart_signal_has_its_rate_and_its_early_beats(tmp_path):
    lines = run("""
ecg is a made up heart signal of 72 beats a minute for 60 seconds
show ecg's length
show ecg's rate
show the heart rate of ecg
show the length of the beats in ecg
show the length of the irregular beats in ecg
odd is a made up heart signal of 80 beats a minute for 60 seconds with an early beat every 5 beats
show the length of the irregular beats in odd
first is item 1 of the irregular beats in odd
show first's why
show first's irregular
""", tmp_path)
    assert lines[0] == NOTICE
    assert float(lines[1]) == 60 and float(lines[2]) == 360
    assert abs(float(lines[3]) - 72) < 1
    assert 70 <= int(lines[4]) <= 73
    assert lines[5] == "0"
    assert 14 <= int(lines[6]) <= 18  # about 80 / 5 early beats (and none of the others)
    assert lines[7].startswith("early")
    assert lines[8] == "yes"


# --- WFDB records written by the test -------------------------------------------------------------------------

@pytest.mark.parametrize("fmt", [16, 212])
def test_beats_are_found_where_they_were_put(tmp_path, fmt):
    times = regular_times(75, 30)
    wide = {12}
    times[12] -= 0.3  # early, and wide
    write_wfdb(tmp_path, "rec", ecg(times, seconds=30, wide=wide), fmt=fmt,
               marks=[(t, "V" if k in wide else "N") for k, t in enumerate(times)])
    lines = run("""
ecg is a heart signal from "rec.hea"
show ecg's lead
show ecg's leads
for each beat in the beats in ecg:
    show beat's time
show "odd"
for each beat in the irregular beats in ecg:
    show beat's time joined with " " joined with beat's why
marked is the marked beats in ecg
show the length of marked
m is item 13 of marked
show m's label joined with ": " joined with m's meaning
show (the heart rate of ecg) rounded to 0 decimal places
""", tmp_path)
    assert lines[:3] == [NOTICE, "MLII", "1"]
    split = lines.index("odd")
    found = [float(x) for x in lines[3:split]]
    assert len(found) == len(times)
    assert all(abs(f - t) < 0.02 for f, t in zip(found, times))
    odd = lines[split + 1:-3]
    assert len(odd) == 1 and abs(float(odd[0].split()[0]) - times[12]) < 0.02
    assert "early" in odd[0] and "wide" in odd[0]
    assert lines[-3] == str(len(times))
    assert lines[-2] == "V: premature ventricular contraction"
    assert lines[-1] == "75"


def test_the_part_of_a_heart_signal(tmp_path):
    write_wfdb(tmp_path, "rec", ecg(regular_times(60, 30), seconds=30))
    lines = run("""
ecg is a heart signal from "rec"
p is the part of ecg from 10 to 20 seconds
show p's length
show the length of the beats in p
first is item 1 of the beats in p
show first's time is less than 1.1
""", tmp_path)
    assert lines[1:] == ["10", "10", "yes"]


def test_an_edf_file_and_its_ecg_signal(tmp_path):
    seconds = 20
    heart = [v * 1000 for v in ecg(regular_times(90, seconds), rate=256, seconds=seconds)]  # microvolts
    breath = [300 * math.sin(2 * math.pi * 0.25 * i / 32) for i in range(32 * seconds)]
    write_edf(tmp_path / "night.edf", [("Resp chest", 32, breath), ("ECG II", 256, heart)], seconds)
    lines = run("""
ecg is a heart signal from "night.edf"
show ecg's lead
show ecg's leads
show ecg's rate
show ecg's length
show (the heart rate of ecg) rounded to 0 decimal places
""", tmp_path)
    assert lines[1:] == ["ECG II", "2", "256", "20", "90"]


# --- the two MIT-BIH records ----------------------------------------------------------------------------------

def test_the_records_are_the_ones_pinned():
    pinned = {}
    for line in (MITDB / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split()
        pinned[name] = digest
    assert sorted(pinned) == ["100.atr", "100.dat", "100.hea", "119.atr", "119.dat", "119.hea"]
    for name, digest in pinned.items():
        assert hashlib.sha256((MITDB / name).read_bytes()).hexdigest() == digest, name
    assert (MITDB / "LICENSE-ODC-By-1.0.txt").read_text(encoding="utf-8").startswith(
        "Open Data Commons Attribution License")
    assert "https://doi.org/10.13026/C2F305" in (MITDB / "NOTICE.txt").read_text(encoding="utf-8")


def test_record_119s_early_beats_are_found(tmp_path):
    lines = run(f"""
ecg is a heart signal from "{(MITDB / '119.hea').as_posix()}"
show (the heart rate of ecg) rounded to 1 decimal place
show the length of the beats in ecg
show the length of the irregular beats in ecg
wide is 0
for each mark in the marked beats in ecg:
    if mark's label is "V":
        add 1 to wide
show wide
""", tmp_path)
    assert lines[1] == "66.5"
    assert abs(int(lines[2]) - 1987) <= 2
    assert int(lines[4]) == 444
    assert 444 <= int(lines[3]) <= 444 + 10  # every ventricular beat, and few others


# --- windows and pictures -------------------------------------------------------------------------------------

def test_a_picture_of_the_trace(tmp_path):
    needs_raylib()
    lines = run("""
ecg is a made up heart signal of 72 beats a minute for 20 seconds with an early beat every 4 beats
save ecg to "trace.png"
""", tmp_path)
    assert lines == [NOTICE]
    png = (tmp_path / "trace.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", png[16:24])
    assert width == 20 * 100 + 40 and height == 470  # 25 millimetres a second, 4 pixels a millimetre


def test_the_live_window(tmp_path):
    needs_raylib()
    lines = run("""
ecg is a made up heart signal of 72 beats a minute for 20 seconds
show ecg in a window
show "closed"
""", tmp_path, env={"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_SCREENSHOT": "shot.png"})
    assert lines == [NOTICE, "closed"]
    assert (tmp_path / "shot.png").stat().st_size > 5000


def test_only_its_own_libraries_and_the_data_notices_go_with_it(tmp_path):
    needs_raylib()
    data = tmp_path / "data"
    data.mkdir()
    write_wfdb(data, "rec", ecg(regular_times(60, 10), seconds=10))
    (data / "NOTICE.txt").write_text("Where the data comes from.\n", encoding="utf-8")
    (data / "LICENSE-test.txt").write_text("Its licence.\n", encoding="utf-8")
    source = 'name is "data/rec.hea"\necg is a heart signal from name\nsave ecg to "t.png"\nshow ecg in a window\n'
    program = tmp_path / "p.alk"
    program.write_text(source, encoding="utf-8")
    build(source, tmp_path / "p.exe", path=program)
    assert sorted(p.name for p in (tmp_path / "data-notices" / "data").iterdir()) == ["LICENSE-test.txt",
                                                                                     "NOTICE.txt"]
    assert not list(tmp_path.glob("*.dll"))  # not the AI pillar's or the design pillar's


# --- mistakes -------------------------------------------------------------------------------------------------

def test_mistakes_are_explained(tmp_path):
    assert "'the beats in' needs a heart signal here, but '5' is a whole number" in problem("show the beats in 5\n")
    assert "doesn't end with .png" in problem('ecg is a made up heart signal of 60 beats a minute for 5 seconds\n'
                                              'save ecg to "trace.wav"\n')
    assert "needs a number here" in problem('ecg is a made up heart signal of "fast" beats a minute for 5 seconds\n')
    lines = run('ecg is a heart signal from "nowhere.hea"\n', tmp_path, ok=False)
    assert lines[0] == NOTICE
    assert any('There is no heart signal "nowhere.hea"' in line for line in lines)
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    lines = run('ecg is a heart signal from "notes.txt"\n', tmp_path, name="other", ok=False)
    assert any("WFDB records" in line and "EDF" in line for line in lines)


def test_only_for_windows_for_now():
    from alankar.compiler import translate
    with pytest.raises(AlankarError, match="only be read in a program built for Windows"):
        translate(check_source("ecg is a made up heart signal of 60 beats a minute for 5 seconds\n"), target="web")


def test_the_notice_comes_first_and_only_in_healthcare_programs(tmp_path):
    lines = run('show "hello"\necg is a made up heart signal of 60 beats a minute for 5 seconds\n', tmp_path)
    assert lines == [NOTICE, "hello"]
    assert run('show "hello"\n', tmp_path, name="plain") == ["hello"]


def test_the_rulebook_says_it_is_not_a_medical_device():
    from alankar.ai import writer
    rules = Path(writer.__file__).read_text(encoding="utf-8")
    assert "not a medical device" in rules and "never call a result a diagnosis" in rules
