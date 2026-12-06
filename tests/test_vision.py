"""The images and vision pillar: pictures read, changed and saved (checked pixel by pixel on pictures the tests write),
and the trained models that find faces, things and text (checked on the public-domain photos in examples/photos,
and a sign drawn for the tests). Faces are only found and counted: nothing recognises who anyone is."""

import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "examples" / "photos"
ONNXRUNTIME = "libonnxruntime.so.1" if sys.platform.startswith("linux") else "onnxruntime.dll"  # (beside the program)


@pytest.fixture(autouse=True)
def needs_raylib():
    from alankar.bridges.games import RaylibMissing, raylib_source
    try:
        raylib_source()
    except RaylibMissing:
        pytest.skip("pictures are read with the stb_image files that come with raylib (alankar install games)")


def needs_models():
    from alankar.tools.install import vision_installed
    if not vision_installed():
        pytest.skip("the vision models aren't installed (alankar install vision)")


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, name="program", ok=True) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=tmp_path)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


# --- pictures written and read by the tests --------------------------------------------------------------------

def write_png(path, width, height, pixel):
    """A PNG (8-bit RGBA, no filter) whose pixel at x, y (from 0) is pixel(x, y): (r, g, b, a)."""
    rows = b"".join(b"\0" + bytes(c for x in range(width) for c in pixel(x, y)) for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def read_bmp(path):
    """A 24-bit BMP's width, height and pixels: rows from the top, each a list of (r, g, b)."""
    data = Path(path).read_bytes()
    assert data[:2] == b"BM"
    at, width, height, bits = struct.unpack_from("<I", data, 10)[0], *struct.unpack_from("<iiHH", data, 18)[:2], \
        struct.unpack_from("<H", data, 28)[0]
    assert bits == 24
    stride = (width * 3 + 3) & ~3
    rows = []
    for y in range(abs(height)):
        row = at + (abs(height) - 1 - y if height > 0 else y) * stride
        rows.append([(data[row + 3 * x + 2], data[row + 3 * x + 1], data[row + 3 * x]) for x in range(width)])
    return width, abs(height), rows


def quarters(x, y, w=8, h=6):
    """Red top left, green top right, blue bottom left, white bottom right (and a black dot at 1, 0)."""
    if (x, y) == (1, 0):
        return (0, 0, 0, 255)
    top, left = y < h // 2, x < w // 2
    return {(True, True): (255, 0, 0, 255), (True, False): (0, 255, 0, 255),
            (False, True): (0, 0, 255, 255), (False, False): (255, 255, 255, 255)}[top, left]


def test_a_picture_is_read_turned_flipped_cropped_and_saved(tmp_path):
    write_png(tmp_path / "q.png", 8, 6, quarters)
    lines = run("""
q is a picture from "q.png"
show q's width joined with " by " joined with q's height
show q's file
show q
save q to "same.bmp"
save q rotated 90 degrees clockwise to "right.bmp"
save q rotated 90 degrees anticlockwise to "left.bmp"
save q rotated 180 degrees to "half.bmp"
save q flipped to "mirror.bmp"
save q flipped upside down to "upside.bmp"
save q cropped from 2, 1 to 5, 4 to "crop.bmp"
""", tmp_path)
    assert lines == ["8 by 6", "q.png", "a picture with width 8 and height 6 and file q.png and pixels a picture of "
                                       "8 by 6 pixels, from q.png"]
    same = read_bmp(tmp_path / "same.bmp")[2]
    assert same[0][1] == (0, 0, 0) and same[0][0] == (255, 0, 0) and same[5][7] == (255, 255, 255)
    w, h, right = read_bmp(tmp_path / "right.bmp")
    assert (w, h) == (6, 8)
    assert right[0][5] == (255, 0, 0) and right[1][5] == (0, 0, 0)  # (the top left went to the top right)
    assert right[7][0] == (255, 255, 255)
    w, h, left = read_bmp(tmp_path / "left.bmp")
    assert (w, h) == (6, 8) and left[7][0] == (255, 0, 0) and left[6][0] == (0, 0, 0)
    half = read_bmp(tmp_path / "half.bmp")[2]
    assert half[5][7] == (255, 0, 0) and half[5][6] == (0, 0, 0)
    mirror = read_bmp(tmp_path / "mirror.bmp")[2]
    assert mirror[0][7] == (255, 0, 0) and mirror[0][6] == (0, 0, 0) and mirror[5][0] == (255, 255, 255)
    upside = read_bmp(tmp_path / "upside.bmp")[2]
    assert upside[5][0] == (255, 0, 0) and upside[5][1] == (0, 0, 0)
    w, h, crop = read_bmp(tmp_path / "crop.bmp")
    assert (w, h) == (4, 4)
    assert crop[0] == [(0, 0, 0), (255, 0, 0), (255, 0, 0), (0, 255, 0)]  # (the black dot is in it)
    assert crop[3] == [(0, 0, 255), (0, 0, 255), (0, 0, 255), (255, 255, 255)]


def test_sizes_and_any_angle(tmp_path):
    write_png(tmp_path / "q.png", 200, 100, lambda x, y: (x, y, 0, 255))
    lines = run("""
q is a picture from "q.png"
a is q resized to 50 by 30
b is q scaled to 25 percent
c is q scaled to 150 percent
d is q rotated 30 degrees clockwise
e is q rotated 30 degrees anticlockwise
show a's width joined with " " joined with a's height
show b's width joined with " " joined with b's height
show c's width joined with " " joined with c's height
show d's width joined with " " joined with d's height
show e's width joined with " " joined with e's height
save d to "d.png"
""", tmp_path)
    assert lines == ["50 30", "50 25", "300 150", "224 187", "224 187"]
    png = (tmp_path / "d.png").read_bytes()
    assert png[25] == 6  # (RGBA: the corners around the turned picture are see-through)


def test_filters(tmp_path):
    write_png(tmp_path / "flat.png", 40, 30, lambda x, y: (200, 100, 50, 255))
    write_png(tmp_path / "split.png", 40, 30, lambda x, y: (0, 0, 0, 255) if x < 20 else (255, 255, 255, 255))
    run("""
flat is a picture from "flat.png"
save flat in grey to "grey.bmp"
save flat in sepia to "sepia.bmp"
save flat brightened by 50 percent to "bright.bmp"
save flat darkened by 50 percent to "dark.bmp"
save flat blurred by 3 to "blur.bmp"
save flat sharpened to "sharp.bmp"
save the edges in flat to "flat_edges.bmp"
halves is a picture from "split.png"
save the edges in halves to "edges.bmp"
save halves blurred to "split_blur.bmp"
""", tmp_path)
    pixel = lambda name, x=10, y=10: read_bmp(tmp_path / name)[2][y][x]  # noqa: E731
    grey = round(0.299 * 200 + 0.587 * 100 + 0.114 * 50)
    assert pixel("grey.bmp") == (grey, grey, grey)
    assert pixel("sepia.bmp") == (165, 147, 114)  # (the usual sepia: r = 0.393 r + 0.769 g + 0.189 b, ...)
    assert pixel("bright.bmp") == (255, 150, 75) and pixel("dark.bmp") == (100, 50, 25)
    assert pixel("blur.bmp") == (200, 100, 50) and pixel("sharp.bmp") == (200, 100, 50)  # (nothing to change)
    assert pixel("flat_edges.bmp") == (0, 0, 0)
    assert pixel("edges.bmp", 19) == (255, 255, 255) and pixel("edges.bmp", 5) == (0, 0, 0)
    blurred = [pixel("split_blur.bmp", x)[0] for x in range(16, 24)]
    assert blurred == sorted(blurred) and 0 < blurred[3] < 128 < blurred[4] < 255  # (a soft step, still dark to light)


def test_a_phone_photo_is_turned_upright(tmp_path):
    """A JPEG whose Exif data says it was taken with the phone turned (orientation 6: a quarter turn clockwise to
    look right) is read upright."""
    write_png(tmp_path / "q.png", 8, 6, quarters)
    run('save a picture from "q.png" to "plain.jpg"\n', tmp_path, name="make")
    jpeg = (tmp_path / "plain.jpg").read_bytes()
    tiff = b"II*\0" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHII", 0x0112, 3, 1, 6) + b"\0" * 4
    app1 = b"Exif\0\0" + tiff
    (tmp_path / "phone.jpg").write_bytes(jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + jpeg[2:])
    lines = run("""
p is a picture from "phone.jpg"
show p's width joined with " by " joined with p's height
save p to "upright.bmp"
""", tmp_path)
    assert lines == ["6 by 8"]
    top_right = read_bmp(tmp_path / "upright.bmp")[2][0][5]
    assert top_right[0] > 200 and top_right[1] < 60 and top_right[2] < 60  # (red: the top left, turned)


def test_mistakes_are_explained(tmp_path):
    write_png(tmp_path / "q.png", 8, 6, quarters)
    (tmp_path / "notes.txt").write_text("not a picture", encoding="utf-8")
    lines = run('q is a picture from "q.png"\nshow q cropped from 1, 1 to 9, 6\n', tmp_path, ok=False)
    assert any("8 pixels across and 6 down" in line and "can't be cropped from 1, 1 to 9, 6" in line for line in lines)
    lines = run('q is a picture from "q.png"\nshow q cropped from 5, 5 to 2, 2\n', tmp_path, name="b", ok=False)
    assert any("from its top left corner to its bottom right" in line for line in lines)
    lines = run('show a picture from "nowhere.png"\n', tmp_path, name="c", ok=False)
    assert any('There is no picture file "nowhere.png"' in line for line in lines)
    lines = run('show a picture from "notes.txt"\n', tmp_path, name="d", ok=False)
    assert any('"notes.txt" couldn\'t be read as a picture' in line for line in lines)
    lines = run('save a picture from "q.png" to "no folder/q.png"\n', tmp_path, name="e", ok=False)
    assert any("I couldn't save the picture" in line for line in lines)
    lines = run('q is a picture from "q.png"\nshow q scaled to 0 percent\n', tmp_path, name="f", ok=False)
    assert any("more than 0 and at most 1000 percent" in line for line in lines)
    assert "doesn't end with .png, .jpg, .jpeg or .bmp" in problem('p is a picture from "a.png"\nsave p to "a.gif"\n')
    assert "needs a picture here, but '5' is a whole number" in problem("show the faces in 5\n")
    assert "needs a whole number here" in problem('p is a picture from "a.png"\nshow p resized to 10.5 by 3\n')


def test_many_large_photos_dont_fill_the_memory(tmp_path):
    """Pictures read from files are put aside once they hold more than 1 GB, and read again when wanted: 40
    pictures of 64 megabytes each are read, then the first is used again."""
    rows = zlib.compress(b"".join(b"\0" + bytes([7, 8, 9, 255]) * 4096 for _ in range(4096)), 1)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    (tmp_path / "big.png").write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4096, 4096, 8, 6,
                                                                                         0, 0, 0))
                                       + chunk(b"IDAT", rows) + chunk(b"IEND", b""))
    lines = run("""
first is a picture from "big.png"
total is 0
for each n from 1 to 40:
    p is a picture from "big.png"
    change total to total plus p's width
small is first cropped from 1, 1 to 2, 2
show small's width
show total
""", tmp_path)
    assert lines == ["2", str(40 * 4096)]


# --- the trained models: faces, things and text ------------------------------------------------------------------

def test_faces_are_found_and_counted(tmp_path):
    needs_models()
    for name in ("crew.jpg", "astronaut_and_dogs.jpg", "parked_car.jpg", "sign.png"):
        (tmp_path / name).write_bytes((PHOTOS / name).read_bytes())
    lines = run("""
for each name in this folder:
    if name ends with ".jpg" or name ends with ".png":
        faces is the faces in a picture from name
        show name joined with " " joined with the length of faces
crew is a picture from "crew.jpg"
first is item 1 of the faces in crew
show first's x joined with " " joined with first's y joined with " " joined with first's width
show first's confidence is more than 0.75
private is crew with the faces blurred
show the length of the faces in private
save private to "private.jpg"
save crew with boxes around the faces to "boxes.png"
""", tmp_path)
    assert sorted(lines[:4]) == ["astronaut_and_dogs.jpg 1", "crew.jpg 7", "parked_car.jpg 0", "sign.png 0"]  # (a
    #                                       folder's names come in the order its disk keeps them: by name on Windows)
    x, y, width = map(int, lines[4].split())
    assert 190 <= x <= 205 and 560 <= y <= 575 and 85 <= width <= 110  # (the face at the bottom left)
    assert lines[5] == "yes"
    assert lines[6] == "0"  # (blurred so that no face can be found)
    assert (tmp_path / "private.jpg").stat().st_size > 10000 and (tmp_path / "boxes.png").stat().st_size > 10000


def test_a_face_says_only_where_it_is():
    from alankar.bridges.vision.pillar import FACE, OPERATIONS
    assert [name for name, _ in FACE.fields] == ["x", "y", "width", "height", "confidence"]
    assert not any(word in operation.words for operation in OPERATIONS.values()
                   for word in ("who", "recognis", "recogniz", "identif", "name of", "person called"))
    assert "A face has no 'name'" in problem('p is a picture from "a.png"\nf is item 1 of the faces in p\n'
                                            'show f\'s name\n')


def test_things_are_found_and_named(tmp_path):
    needs_models()
    for name in ("astronaut_and_dogs.jpg", "parked_car.jpg"):
        (tmp_path / name).write_bytes((PHOTOS / name).read_bytes())
    lines = run("""
dogs is the things in a picture from "astronaut_and_dogs.jpg"
for each thing in dogs:
    show thing's name
car is item 1 of the things in a picture from "parked_car.jpg"
show car's name joined with " " joined with (car's confidence is more than 0.8)
show car's width is more than 100
""", tmp_path)
    names = lines[:-2]
    assert "person" in names and "dog" in names
    assert lines[-2:] == ["car yes", "yes"]


def test_text_is_read(tmp_path):
    needs_models()
    (tmp_path / "sign.png").write_bytes((PHOTOS / "sign.png").read_bytes())
    lines = run("""
words is the text in a picture from "sign.png"
show words
show the text in a picture from "sign.png" rotated 180 degrees is words
""", tmp_path)
    assert lines[:2] == ["OPEN 24 HOURS", "Tea and Coffee"]
    assert lines[2] == "no"  # (upside down it reads differently, if at all)


def test_the_models_go_with_the_program(tmp_path):
    needs_models()
    exe = build('show the length of the faces in a picture from "x.png"\n', tmp_path / "faces.exe").exe
    folder = tmp_path / "vision-models"
    assert (tmp_path / ONNXRUNTIME).exists()
    for name in ("faces.onnx", "things.onnx", "text.onnx", "reading.onnx", "characters.txt", "NOTICE.txt",
                 "faces-LICENSE.txt", "things-LICENSE.txt", "text-LICENSE.txt", "reading-LICENSE.txt",
                 "ONNXRUNTIME-LICENSE.txt"):
        assert (folder / name).exists(), name
    assert "MIT License" in (folder / "faces-LICENSE.txt").read_text(encoding="utf-8")
    assert "Apache License" in (folder / "things-LICENSE.txt").read_text(encoding="utf-8")
    notice = (folder / "NOTICE.txt").read_text(encoding="utf-8")
    assert "nothing in Alankar recognises who a person is" in notice and "WIDER FACE" in notice
    plain = tmp_path / "plain"
    build('save a picture from "x.png" in grey to "y.png"\n', plain / "plain.exe")
    assert not (plain / ONNXRUNTIME).exists() and not (plain / "vision-models").exists()
    assert exe.exists()


# --- installing ------------------------------------------------------------------------------------------------

def test_the_models_are_pinned():
    from alankar.tools.install import VISION_MODELS, vision_downloads, vision_pinned
    full, small = vision_downloads(False), vision_downloads(True)
    assert len(full) == len(small) == 8
    assert sum(d.size for d in full if d.name.endswith(".onnx")) == 70986475
    assert sum(d.size for d in small if d.name.endswith(".onnx")) == 35668195
    for d in full + small:
        assert len(d.sha256) == 64 and "/resolve/" in d.url and d.url.startswith("https://huggingface.co/opencv/")
        commit = d.url.split("/resolve/")[1].split("/")[0]
        assert len(commit) == 40  # (a fixed commit, never 'main')
    assert len(vision_pinned()["reading"]["characters"]) == 94
    assert set(VISION_MODELS) == {"faces", "things", "text", "reading"}


def test_installing_asks_first(tmp_path, monkeypatch):
    from alankar.tools import install
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path))
    monkeypatch.delenv("ALANKAR_VISION", raising=False)
    monkeypatch.delenv("ALANKAR_ONNXRUNTIME", raising=False)
    said = []
    assert install.install_vision(say=said.append, ask=lambda q: said.append(q) or "no") == 1
    text = "\n".join(said)
    assert "MIT licence" in text and "Apache License 2.0" in text and "never recognised" in text
    assert "Download it? (yes or no)" in text and "Nothing was downloaded." in text
    said.clear()
    assert install.install_vision(say=said.append, ask=lambda q: "no", small=True) == 1
    assert "smaller (int8)" in "\n".join(said)
    cache = tmp_path / "cache"
    assert not cache.exists() or not any(p.name.startswith("vision-") for p in cache.iterdir())


# --- copying files (for the photo organiser) ---------------------------------------------------------------------

def test_copying_a_file(tmp_path):
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    lines = run("""
make the folder "out"
copy the file "a.txt" to "out/b.txt"
read the file "out/b.txt" and call it got
show got
try to copy the file "missing.txt" to "out/c.txt"; if that fails:
    show "refused"
""", tmp_path)
    assert lines == ["hello", "refused"]


MILESTONE = ROOT / "examples" / "photo_organiser" / "organise_photos.alk"


def test_the_milestone_has_no_mistakes():
    assert not analyse(MILESTONE.read_text(encoding="utf-8"), path=MILESTONE).problems


def test_the_photo_organiser_sorts_the_photos(tmp_path):
    needs_models()
    (tmp_path / "photos").mkdir()
    for photo in PHOTOS.iterdir():
        if photo.suffix in (".jpg", ".png"):
            (tmp_path / "photos" / photo.name).write_bytes(photo.read_bytes())
    (tmp_path / "photos" / "notes.txt").write_text("not a picture", encoding="utf-8")
    exe = build(MILESTONE.read_text(encoding="utf-8"), tmp_path / "organise_photos.exe", path=MILESTONE).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=tmp_path)
    output = done.stdout.decode("utf-8")
    assert done.returncode == 0, output
    assert "Sorted 5 pictures into sorted:" in output
    found = sorted(str(p.relative_to(tmp_path / "sorted")).replace("\\", "/")
                   for p in (tmp_path / "sorted").rglob("*") if p.is_file())
    assert found == ["animals/astronaut_and_dogs.jpg", "documents/sign.png", "people/crew.jpg", "people/kitten.jpg",
                     "vehicles/parked_car.jpg"]
    assert (tmp_path / "photos" / "crew.jpg").exists()  # (copied, never moved)
    done = subprocess.run([str(exe), "nowhere"], capture_output=True, timeout=60, cwd=tmp_path)
    assert done.returncode == 1 and "There is no folder called nowhere." in done.stdout.decode("utf-8")
