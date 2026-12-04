"""The healthcare pillar's scans: DICOM series, contrast, values, distances, marks, the viewer and slice pictures, and
the sample scan's download (only ever refused here: these tests never download it). An educational tool, not a
medical device.

Every DICOM file here is written by the test (explicit and implicit VR little endian, with the facts a scanner
writes), so what Alankar reads can be checked against what was put in.
"""

import os
import random
import re
import struct
import subprocess
import tomllib
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from test_healthcare import NOTICE, needs_raylib, problem

ROOT = Path(__file__).resolve().parents[1]
EXPLICIT, IMPLICIT = "1.2.840.10008.1.2.1", "1.2.840.10008.1.2"
LONG = {"OB", "OD", "OF", "OL", "OV", "OW", "SQ", "UC", "UN", "UR", "UT"}


def run(source, tmp_path, name="program", ok=True, env=None, given="") -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=180, cwd=tmp_path, input=given.encode(),
                          env={**os.environ, **(env or {})})
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


# --- writing DICOM files ----------------------------------------------------------------------------------------

def element(group, number, vr, value: bytes, explicit=True) -> bytes:
    if len(value) % 2:
        value += b"\0" if vr in ("UI", "OB") else b" "
    if not explicit and group != 2:
        return struct.pack("<HHI", group, number, len(value)) + value
    if vr in LONG:
        return struct.pack("<HH2sHI", group, number, vr.encode(), 0, len(value)) + value
    return struct.pack("<HH2sH", group, number, vr.encode(), len(value)) + value


def write_dicom(path, pixels, rows, columns, *, z=0.0, instance=1, spacing=(0.5, 0.5), slope=1, intercept=0,
                series="1.2.3.4", syntax=EXPLICIT, signed=True, photometric="MONOCHROME2", window=None,
                modality="CT", with_sequence=False, bits=16):
    """One slice: pixels a list of stored values, row by row."""
    explicit = syntax != IMPLICIT
    meta = (element(2, 0x0001, "OB", b"\0\1") + element(2, 0x0002, "UI", b"1.2.840.10008.5.1.4.1.1.2")
            + element(2, 0x0003, "UI", f"1.2.3.4.{instance}".encode()) + element(2, 0x0010, "UI", syntax.encode()))
    meta = element(2, 0x0000, "UL", struct.pack("<I", len(meta))) + meta

    def e(group, number, vr, value):
        return element(group, number, vr, value, explicit)

    body = e(0x0008, 0x0060, "CS", modality.encode()) + e(0x0008, 0x103E, "LO", b"test series")
    if with_sequence:  # a sequence of undefined length, with an item of undefined length (to be skipped)
        item = e(0x0008, 0x1150, "UI", b"1.2.3") + struct.pack("<HHI", 0xFFFE, 0xE00D, 0)
        sequence = struct.pack("<HHI", 0xFFFE, 0xE000, 0xFFFFFFFF) + item + struct.pack("<HHI", 0xFFFE, 0xE0DD, 0)
        head = (struct.pack("<HH2sHI", 0x0008, 0x1140, b"SQ", 0, 0xFFFFFFFF) if explicit
                else struct.pack("<HHI", 0x0008, 0x1140, 0xFFFFFFFF))
        body += head + sequence
    body += (e(0x0018, 0x0050, "DS", b"2.5") + e(0x0020, 0x000E, "UI", series.encode())
             + e(0x0020, 0x0013, "IS", str(instance).encode())
             + e(0x0020, 0x0032, "DS", f"-64\\-64\\{z}".encode())
             + e(0x0020, 0x0037, "DS", b"1\\0\\0\\0\\1\\0")
             + e(0x0028, 0x0002, "US", struct.pack("<H", 1)) + e(0x0028, 0x0004, "CS", photometric.encode())
             + e(0x0028, 0x0010, "US", struct.pack("<H", rows)) + e(0x0028, 0x0011, "US", struct.pack("<H", columns))
             + e(0x0028, 0x0030, "DS", f"{spacing[1]}\\{spacing[0]}".encode())
             + e(0x0028, 0x0100, "US", struct.pack("<H", bits)) + e(0x0028, 0x0101, "US", struct.pack("<H", bits))
             + e(0x0028, 0x0103, "US", struct.pack("<H", 1 if signed else 0)))
    if window:
        body += e(0x0028, 0x1050, "DS", str(window[0]).encode()) + e(0x0028, 0x1051, "DS", str(window[1]).encode())
    body += e(0x0028, 0x1052, "DS", str(intercept).encode()) + e(0x0028, 0x1053, "DS", str(slope).encode())
    if bits == 8:
        data = bytes(pixels)
    else:
        data = struct.pack(f"<{len(pixels)}{'h' if signed else 'H'}", *pixels)
    body += e(0x7FE0, 0x0010, "OW" if bits == 16 else "OB", data)
    Path(path).write_bytes(b"\0" * 128 + b"DICM" + meta + body)


def series(folder, slices=6, rows=16, columns=20, **options):
    """Slice k (from 1, by position) holds 100 * k everywhere, and 5000 at its pixel (k, 1); files are written in a
    shuffled order, with instance numbers the reverse of their positions."""
    folder.mkdir(parents=True, exist_ok=True)
    order = list(range(1, slices + 1))
    random.Random(7).shuffle(order)
    for n, k in enumerate(order):
        pixels = [100 * k] * (rows * columns)
        pixels[k - 1] = 5000
        stored = [(v - options.get("intercept", 0)) // options.get("slope", 1) for v in pixels]
        write_dicom(folder / f"file{n:03}.dcm", stored, rows, columns, z=2.5 * k, instance=slices + 1 - k,
                    **options)
    (folder / "README.txt").write_text("not a DICOM file", encoding="utf-8")


# --- reading ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("syntax", [EXPLICIT, IMPLICIT])
def test_a_series_is_read_in_order(tmp_path, syntax):
    series(tmp_path / "study", syntax=syntax, with_sequence=True, intercept=-1024)
    lines = run("""
scan is a scan from "study"
show scan's slices
show scan's columns joined with " " joined with scan's rows
show scan's width joined with " " joined with scan's height joined with " " joined with scan's depth
show scan's modality
show scan's description
for each k from 1 to 6:
    show the value at 2, 2 on slice k of scan
show the value at 3, 1 on slice 3 of scan
""", tmp_path)
    assert lines[0] == NOTICE
    assert lines[1:6] == ["6", "20 16", "10 8 15", "CT", "test series"]
    assert lines[6:12] == ["100", "200", "300", "400", "500", "600"]
    assert lines[12] == "5000"


def test_one_file_and_contrast_from_the_file(tmp_path):
    write_dicom(tmp_path / "one.dcm", [i for i in range(64)], 8, 8, window=(40, 400), modality="MR")
    lines = run("""
scan is a scan from "one.dcm"
show scan's slices
show scan's low joined with " " joined with scan's high
show the value at 8, 8 on slice 1 of scan
""", tmp_path)
    assert lines[1:] == ["1", "-160 240", "63"]


def test_unsigned_eight_bit_and_monochrome1(tmp_path):
    write_dicom(tmp_path / "a.dcm", [10] * 16, 4, 4, signed=False, bits=8, photometric="MONOCHROME1",
                modality="DX")
    write_dicom(tmp_path / "b.dcm", [60000] * 16, 4, 4, signed=False)
    lines = run("""
show the value at 1, 1 on slice 1 of a scan from "a.dcm"
show the value at 1, 1 on slice 1 of a scan from "b.dcm"
""", tmp_path)
    assert lines[1:] == ["245", "32767"]  # (inverted; and kept within what a scan's values hold)


def test_negative_values_stay_negative(tmp_path):
    write_dicom(tmp_path / "n.dcm", [-8192] * 16, 4, 4)
    assert run('show the value at 1, 1 on slice 1 of a scan from "n.dcm"\n', tmp_path)[1:] == ["-8192"]


def test_compressed_and_missing_scans_are_explained(tmp_path):
    write_dicom(tmp_path / "jpeg.dcm", [0] * 16, 4, 4, syntax="1.2.840.10008.1.2.4.50")
    lines = run('scan is a scan from "jpeg.dcm"\n', tmp_path, ok=False)
    assert lines[0] == NOTICE
    assert any("compressed (JPEG" in line and "uncompressed" in line for line in lines)
    (tmp_path / "empty").mkdir()
    lines = run('scan is a scan from "empty"\n', tmp_path, name="other", ok=False)
    assert any('There is no DICOM file in "empty"' in line for line in lines)
    lines = run('scan is a scan from "nowhere"\n', tmp_path, name="third", ok=False)
    assert any('There is no scan "nowhere"' in line for line in lines)


def test_the_series_with_most_slices_is_read(tmp_path):
    series(tmp_path / "study", slices=4)
    write_dicom(tmp_path / "study" / "scout.dcm", [7] * 16, 4, 4, series="9.9.9")
    assert run('scan is a scan from "study"\nshow scan\'s slices\n', tmp_path)[1:] == ["4"]


# --- contrast, values, distances, marks -------------------------------------------------------------------------

def test_contrast_values_distances_and_marks(tmp_path):
    lines = run("""
scan is a made up scan of 20 slices
l is scan with lung contrast
show l's low joined with " " joined with l's high
b is scan with bone contrast
show b's low joined with " " joined with b's high
t is scan with soft tissue contrast
show t's low joined with " " joined with t's high
r is scan with contrast from minus 100 to 100
show r's low joined with " " joined with r's high
show the distance from 10, 20 to 40, 60 on scan
show (the value at 128, 128 on slice 1 of scan) is less than 20
show (the value at 78, 128 on slice 1 of scan) is more than 680
show (the value at 178, 128 on slice 1 of scan) is less than minus 780
show (the value at 3, 3 on slice 1 of scan) is less than minus 980
mark 120, 200 on slice 4 of l as "a bead"
for each m in the marks on scan:
    show m's slice joined with " " joined with m's x joined with " " joined with m's y joined with " " joined with m's label
""", tmp_path)
    assert lines[1:5] == ["-1350 150", "-500 1300", "-160 240", "-100 100"]
    assert lines[5] == "50"  # (30, 40) pixels of 1 millimetre
    assert lines[6:10] == ["yes"] * 4
    assert lines[10] == "4 120 200 a bead"  # (marks made on one contrast of a scan are on the scan)


def test_points_off_the_scan_are_explained(tmp_path):
    lines = run("show the value at 300, 1 on slice 1 of a made up scan of 2 slices\n", tmp_path, ok=False)
    assert any("isn't on the scan" in line and "256 pixels across" in line for line in lines)
    lines = run("show the value at 1, 1 on slice 3 of a made up scan of 2 slices\n", tmp_path, name="b", ok=False)
    assert any("slices 1 to 2, so there is no slice 3" in line for line in lines)


def test_mistakes_are_explained():
    assert "needs a scan here, but '5' is a whole number" in problem("show the marks on 5\n")
    assert "doesn't end with .png" in problem('s is a made up scan of 2 slices\nsave slice 1 of s to "s.jpg"\n')
    assert "needs a whole number here" in problem("s is a made up scan of 2 slices\n"
                                                  "show the value at 1, 1 on slice 1.5 of s\n")


# --- the window and pictures ----------------------------------------------------------------------------------

def test_a_slice_picture_and_the_viewer(tmp_path):
    needs_raylib()
    series(tmp_path / "study", rows=64, columns=64)
    (tmp_path / "study" / "NOTICE.txt").write_text("A test series, written by a test.\n", encoding="utf-8")
    lines = run("""
scan is a scan from "study"
mark 10, 10 on slice 2 of scan as "here"
save slice 2 of scan to "slice.png"
show scan in a window
show "closed"
""", tmp_path, env={"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_SCREENSHOT": "shot.png", "ALANKAR_SCAN_ABOUT": "1"})
    assert lines == [NOTICE, "closed"]
    png = (tmp_path / "slice.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", png[16:24]) == (700, 512 + 60)
    assert (tmp_path / "shot.png").stat().st_size > 5000


# --- the sample scan --------------------------------------------------------------------------------------------

def test_the_sample_scan_asks_first_and_answering_no_downloads_nothing(tmp_path):
    home = tmp_path / "home"
    lines = run("scan is the sample scan\nshow scan's slices\n", tmp_path, ok=False, given="no\n",
                env={"ALANKAR_HOME": str(home)})
    said = "\n".join(lines)
    assert lines[0] == NOTICE
    assert "40.5 MiB (42,462,485 bytes)" in said and "CC BY 4.0" in said and "not a person" in said
    assert "Download it now? (yes or no)" in said
    assert "The sample scan wasn't downloaded" in said and "alankar install --sample" in said
    cache = home / "cache"
    assert not cache.exists() or not [p for p in cache.iterdir() if p.name != "bridges"]


def test_the_sample_is_pinned_the_same_in_c_and_python():
    from alankar.tools.install import SAMPLE_NOTICE, healthcare_pinned
    sample = healthcare_pinned()["sample"]
    c = (ROOT / "alankar" / "bridges" / "healthcare" / "healthcare_sample.c").read_text(encoding="utf-8")
    assert f'#define SAMPLE_SIZE {sample["size"]}LL' in c
    assert f'#define SAMPLE_MD5 "{sample["md5"]}"' in c
    assert f'#define SAMPLE_SHA256 "{sample["sha256"]}"' in c
    assert f'"{sample["url"]}"' in c and f'#define SAMPLE_NAME "{sample["name"]}"' in c
    literal = re.search(r"SAMPLE_NOTICE =\s*(.*?);", c, re.S).group(1)
    written = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', literal)).replace("\\n", "\n")
    assert written == SAMPLE_NOTICE
    assert sample["citation"] in SAMPLE_NOTICE.replace("\n", " ")


def test_alankar_install_sample_asks_first(tmp_path, monkeypatch):
    from alankar.tools import install
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path))
    said = []
    assert install.install_sample(say=said.append, ask=lambda question: said.append(question) or "no") == 1
    text = "\n".join(said)
    assert "40.5 MiB" in text and "CC BY 4.0" in text and "Download it? (yes or no)" in text
    assert "Nothing was downloaded." in text
    assert not (tmp_path / "cache").exists() or not list((tmp_path / "cache").iterdir())


def test_the_sample_is_unpacked_and_checked(tmp_path, monkeypatch):
    """A made up archive in place of the real one (pinned to its own fingerprint): unpacked into the cache with its
    notice and marker; a name that climbs out of its folder is refused."""
    import hashlib
    import zipfile
    from alankar.tools import install
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path))
    archive = tmp_path / "cache" / "TAM-ARa-CT-Supine.zip"
    archive.parent.mkdir(parents=True)
    with zipfile.ZipFile(archive, "w") as z:
        for k in range(3):
            z.writestr(f"TAM-ARa-CT-Supine/DICOM/IMG{k:04}.dcm", b"x")
    data = archive.read_bytes()
    pinned = {"sample": {**install.healthcare_pinned()["sample"], "size": len(data), "slices": 3,
                         "sha256": hashlib.sha256(data).hexdigest(), "md5": hashlib.md5(data).hexdigest()}}
    monkeypatch.setattr(install, "healthcare_pinned", lambda: pinned)
    assert install.install_sample(yes=True, say=lambda *a, **k: None) == 0
    folder = tmp_path / "cache" / "TAM-ARa-CT-Supine"
    assert sorted(p.name for p in (folder / "DICOM").iterdir()) == ["IMG0000.dcm", "IMG0001.dcm", "IMG0002.dcm"]
    assert (folder / "NOTICE.txt").read_text(encoding="utf-8") == install.SAMPLE_NOTICE
    assert install.sample_installed()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("TAM-ARa-CT-Supine/../../escape.dcm", b"x")
    data = archive.read_bytes()
    pinned["sample"].update(size=len(data), sha256=hashlib.sha256(data).hexdigest(), md5=hashlib.md5(data).hexdigest())
    (folder / ".alankar-installed").unlink()
    with pytest.raises(install.InstallError, match="unsafe name"):
        install.install_sample(yes=True, say=lambda *a, **k: None)
    assert not (tmp_path / "escape.dcm").exists()


def test_the_milestone_has_no_mistakes():
    source = ROOT / "examples" / "scans" / "scan_viewer.alk"
    assert not analyse(source.read_text(encoding="utf-8"), path=source).problems


def test_the_pinned_file_reads():
    with open(ROOT / "alankar" / "toolchain" / "healthcare.toml", "rb") as f:
        sample = tomllib.load(f)["sample"]
    assert sample["size"] == 42462485 and sample["licence"].endswith("(CC BY 4.0)")
