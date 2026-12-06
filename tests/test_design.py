"""The design and 3D pillar: exact solid shapes through OpenCASCADE.

Volumes are checked against their formulas: OCCT's shapes are exact (a cylinder is a true cylinder), so a box's
volume is its width times depth times height to the last digit or two, not a mesh's approximation of it.
"""

import math
import os
import shutil
import struct
import sys
import subprocess
import zipfile
from collections import Counter
from xml.etree import ElementTree
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from alankar.tools.install import occt_installed, raylib_installed

sys.path.insert(0, str(Path(__file__).parent))
from game_pictures import Picture  # noqa: E402

needs_occt = pytest.mark.skipif(not occt_installed(), reason="OpenCASCADE isn't built (alankar install design)")


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path) -> list[str]:
    program = tmp_path / "program.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "program.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=tmp_path)
    output = done.stdout.decode().replace("\r\n", "\n")
    assert done.returncode == 0, output + done.stderr.decode()
    return output.splitlines()


def stopped(source, tmp_path) -> str:
    program = tmp_path / "program.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "program.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=60, cwd=tmp_path)
    assert done.returncode != 0
    return (done.stdout + done.stderr).decode().replace("\r\n", "\n")


def close(shown: str, expected: float, digits: float = 1e-9) -> bool:
    return abs(float(shown) - expected) <= digits * max(1.0, abs(expected))


# --- reading and checking ----------------------------------------------------------------------------------------

def test_shapes_and_measures_are_read_and_have_kinds():
    analysis = analyse('part is a box 10 by 20 by 5 millimetres\ntube is a cylinder of radius 3 and height 1 centimetre\n'
                       'ball is a sphere of diameter 1 inch\ntip is a cone of radius 5 and height 10 and top radius 2\n'
                       'block is a cube of side 4 centimetres\nw is 3\nother is a box w by w plus 1 by 2\n'
                       'v is the volume of part\na is the surface area of tube\nh is the height of ball\n')
    assert not analysis.problems, analysis.problems
    kinds = {s.name: str(s.value.kind) for s in analysis.program.sentences if hasattr(s, "name")}
    assert kinds["part"] == kinds["tube"] == kinds["ball"] == kinds["tip"] == kinds["block"] == "shape"
    assert kinds["v"] == kinds["a"] == kinds["h"] == "decimal number"


def test_units_are_millimetres_as_they_are_read(tmp_path):
    lines = run('show 2 centimetres\nshow 1 inch\nshow 1.5 metres\nshow 3 mm plus 1 cm\nshow 4 centimetres times 2\n',
                tmp_path)
    assert lines == ["20", "25.4", "1500", "13", "80"]


def test_a_unit_at_the_end_covers_the_lengths_of_a_shape():
    analysis = analyse('part is a box 1 by 2 by 3 centimetres\ntube is a cylinder of radius 3 mm and height 2 cm\n')
    assert not analysis.problems
    box, tube = (s.value for s in analysis.program.sentences)
    assert [v.value for v in box.values] == [10, 20, 30]
    assert [v.value for v in tube.values] == [3, 20]


def test_mistakes_are_explained():
    assert "'a box' needs a number" in problem('part is a box "big" by 2 by 3\n')
    assert "'the volume of' needs a shape here, but '5' is a whole number" in problem('show the volume of 5\n')
    assert "exact decimals" in problem('use exact decimals\npart is a box 1 by 2 by 3\n')
    assert "for web" in str(build_for_web('part is a box 1 by 2 by 3\nshow part\n'))


def build_for_web(source):
    from alankar.compiler import translate, check_source
    try:
        translate(check_source(source), target="web")
    except Exception as e:  # noqa: BLE001
        return e
    return "no problem"


# --- making and measuring (needs OpenCASCADE) ----------------------------------------------------------------------

@needs_occt
def test_shapes_are_exact(tmp_path):
    lines = run('part is a box 10 by 20 by 5 millimetres\nshow part\nshow the volume of part\n'
                'show the surface area of part\n'
                'tube is a cylinder of radius 3 and height 10 millimetres\nshow the volume of tube\nshow tube\n'
                'ball is a sphere of diameter 1 centimetre\nshow the volume of ball\nshow the height of ball\n'
                'tip is a cone of radius 5 and height 12 and top radius 2\nshow the volume of tip\n'
                'point is a cone of radius 3 and height 4\nshow the surface area of point\n'
                'block is a cube of side 1 inch\nshow the volume of block\nshow the width of block\n'
                'show the depth of part\n', tmp_path)
    assert lines[0] == "a solid 10 by 20 by 5 millimetres"
    assert close(lines[1], 1000) and close(lines[2], 700)
    assert close(lines[3], math.pi * 9 * 10) and lines[4] == "a solid 6 by 6 by 10 millimetres"
    assert close(lines[5], 4 / 3 * math.pi * 5 ** 3) and close(lines[6], 10)
    assert close(lines[7], math.pi * 12 / 3 * (25 + 10 + 4))            # a cut-off cone (frustum)
    assert close(lines[8], math.pi * 3 * (3 + 5))                        # base and slant: pi r (r + l)
    assert close(lines[9], 25.4 ** 3) and close(lines[10], 25.4)
    assert close(lines[11], 20)


@needs_occt
def test_a_size_that_cant_be_made_stops_with_a_message(tmp_path):
    said = stopped('w is 0\npart is a box w by 2 by 3\nshow part\n', tmp_path)
    assert "A box's width must be more than 0 millimetres, but it is 0." in said
    said = stopped('part is a cone of radius 2 and height 3 and top radius 2\nshow part\n', tmp_path)
    assert "A cone whose top is as wide as its bottom is a cylinder: make a cylinder instead." in said


@needs_occt
def test_only_the_libraries_a_program_needs_are_put_next_to_it(tmp_path):
    run('show the volume of a box 1 by 2 by 3\n', tmp_path)
    if sys.platform.startswith("linux"):  # (libalankar_design.so and OCCT's .so files, found there: $ORIGIN)
        from alankar.bridges.design.linux import libraries
        placed = sorted(p.name for p in tmp_path.glob("*.so*"))
        assert placed == sorted(p.name for p in libraries())
        assert {"libalankar_design.so", "libTKernel.so.8.0", "libTKDESTEP.so.8.0"} <= set(placed)
        assert all(p.startswith("libTK") or p == "libalankar_design.so" for p in placed)  # (nothing else: no TBB,
        #                                                                     FreeType, X11, ... and no libstdc++)
        assert (tmp_path / "LICENSE_LGPL_21.txt").exists() and (tmp_path / "OCCT_LGPL_EXCEPTION.txt").exists()
        return
    placed = sorted(p.name.lower() for p in tmp_path.glob("*.dll"))
    assert "alankar_design.dll" in placed and "tkernel.dll" in placed and "tkdestep.dll" in placed
    assert "vcruntime140.dll" in placed and "msvcp140.dll" in placed  # (so it runs where Visual Studio isn't)
    others = [p for p in placed if not (p.startswith("tk") or p.startswith("vcruntime") or p.startswith("msvcp")
                                        or p == "alankar_design.dll")]
    assert others == []  # (no TBB, jemalloc, FreeType, FreeImage, FFmpeg or OpenVR)


# --- joining, cutting, holes and rounding ----------------------------------------------------------------------------

def test_joining_and_cutting_are_read():
    analysis = analyse('plate is a box 40 by 30 by 5\npost is a cylinder of radius 4 and height 20\n'
                       'cut a hole of radius 3 through the top of plate\n'
                       'cut a hole of diameter 4 through the front of plate at 15, 2\n'
                       'cut a hole of radius 2 and depth 3 millimetres into the top of plate at minus 15, 10\n'
                       'join post to plate\ncut a sphere of radius 3 from plate\ncut post out of plate\n'
                       'round the vertical edges of plate by 2\nbevel the top edges of plate by 0.5\n'
                       'a is plate plus post\nb is plate minus post\nc is the overlap of plate and post\n')
    assert not analysis.problems, analysis.problems
    ops = [s.value.op for s in analysis.program.sentences[2:10]]
    assert ops == ["hole", "hole", "hole", "combine", "combine", "combine", "round", "round"]
    assert [str(s.value.kind) for s in analysis.program.sentences[10:]] == ["shape"] * 3


def test_joining_and_cutting_mistakes_are_explained():
    assert "'cut a hole' needs a shape here, but 'n' is a whole number" in problem(
        'n is 5\ncut a hole of radius 3 through the top of n\n')
    assert "I don't know the side 'middle'. Write 'top', 'bottom', 'front', 'back', 'left' or 'right'." in problem(
        'p is a box 1 by 1 by 1\ncut a hole of radius 3 through the middle of p\n')
    assert "I don't know the edges 'side edges'" in problem('p is a box 1 by 1 by 1\nround the side edges of p by 1\n')
    assert "With shapes, 'plus' joins two shapes, but '2' is a whole number" in problem(
        'p is a box 1 by 1 by 1\nq is p plus 2\n')
    assert "always" in problem('p is always a box 1 by 1 by 1\ncut a hole of radius 0.1 through the top of p\n')


@needs_occt
def test_holes_take_away_exactly_their_volume(tmp_path):
    lines = run('plate is a box 40 by 30 by 5 millimetres\n'
                'cut a hole of radius 3 through the top of plate\nshow the volume of plate\n'
                'cut a hole of diameter 4 through the top of plate at 15, 10\nshow the volume of plate\n'
                'cut a hole of radius 2 and depth 3 millimetres into the top of plate at minus 15, 10\n'
                'show the volume of plate\n'
                'block is a box 20 by 20 by 20\ncut a hole of radius 1 through the front of block at 5, 15\n'
                'cut a hole of radius 1 through the left of block\ncut a hole of radius 1 and depth 4 into the '
                'bottom of block at minus 5, minus 5\nshow the volume of block\n', tmp_path)
    plate = 6000 - math.pi * 9 * 5
    assert close(lines[0], plate)
    assert close(lines[1], plate - math.pi * 4 * 5)
    assert close(lines[2], plate - math.pi * 4 * 5 - math.pi * 4 * 3)
    # two holes through the block cross each other? (one along y at x 5, z 15; one along x at y 0, z 10: no)
    assert close(lines[3], 8000 - math.pi * 20 - math.pi * 20 - math.pi * 4)


@needs_occt
def test_joining_cutting_and_overlap(tmp_path):
    lines = run('a is a box 10 by 10 by 10\nb is a cylinder of radius 2 and height 30\n'
                'u is a plus b\nshow the volume of u\nm is a minus b\nshow the volume of m\n'
                'show the volume of the overlap of a and b\n'
                'join b to a\nshow the volume of a\nshow the height of a\n'
                'c is a box 10 by 10 by 10\ncut a box 4 by 4 by 4 from c\nshow the volume of c\n', tmp_path)
    tube = math.pi * 4
    assert close(lines[0], 1000 + tube * 20)
    assert close(lines[1], 1000 - tube * 10)
    assert close(lines[2], tube * 10)
    assert close(lines[3], 1000 + tube * 20) and close(lines[4], 30)
    assert close(lines[5], 1000 - 64)


@needs_occt
def test_rounding_and_bevelling_edges(tmp_path):
    lines = run('a is a box 40 by 30 by 5\nround the vertical edges of a by 2\nshow the volume of a\n'
                'b is a box 10 by 20 by 5\nbevel the top edges of b by 1\nshow the volume of b\n'
                'c is a box 10 by 10 by 10\nround the edges of c by 1\nshow the volume of c\n'
                'd is a box 10 by 10 by 10\nround the bottom edges of d by 1\nshow the height of d\n', tmp_path)
    # a vertical edge rounded by r takes away (r squared minus a quarter circle) along its height
    assert close(lines[0], 6000 - 4 * (4 - math.pi) * 5)
    # bevelled top edges: a triangle of half d squared along each edge, less where two meet at a corner (d cubed
    # over 3 each, counted twice)
    assert close(lines[1], 1000 - (0.5 * 60 - 4 / 3))
    # every edge of a cube rounded: the cube less its edges' and corners' rounding (a sphere's worth of corners)
    r = 1
    edges = 12 * (r * r - math.pi * r * r / 4) * (10 - 2 * r)
    corners = 8 * r ** 3 - 4 / 3 * math.pi * r ** 3  # each corner: a cube of side r, less an eighth of a sphere
    assert close(lines[2], 1000 - edges - corners, 1e-7)
    assert close(lines[3], 10)


@needs_occt
def test_a_cut_that_cant_be_made_stops_with_a_message(tmp_path):
    said = stopped('p is a box 10 by 10 by 5\ncut a hole of radius 1 through the top of p at 50, 50\nshow p\n',
                   tmp_path)
    assert "A hole into the top at that place would miss the shape: nothing of it is there." in said
    said = stopped('p is a box 10 by 10 by 5\nround the edges of p by 3\nshow p\n', tmp_path)
    assert "the edges by 3 millimetres" in said and "try a smaller radius" in said
    said = stopped('p is a box 10 by 10 by 5\ncut a box 20 by 20 by 20 from p\nshow p\n', tmp_path)
    assert "Cutting this away leaves nothing of the shape." in said


def test_a_record_kind_called_box_is_still_a_record():
    analysis = analyse('q is a box with size 3 and label "x"\nshow q\'s size\n')
    assert not analysis.problems, analysis.problems


# --- moving, rotating, scaling and repeating -------------------------------------------------------------------------

def test_moving_rotating_and_repeating_are_read():
    analysis = analyse('p is a box 10 by 10 by 10\na is p moved up by 5\nb is p moved by 1, 2, 3 centimetres\n'
                       'c is p rotated by 45 degrees around the z axis\nd is p scaled by 2\n'
                       'e is p repeated 4 times 15 apart along x\nf is p repeated 6 times around the z axis\n'
                       'move p left by 2 cm\nmove p by 1, 2, 3 centimetres\nrotate p by 90 degrees around the x axis\n'
                       'scale p by 0.5\n')
    assert not analysis.problems, analysis.problems
    values = [s.value for s in analysis.program.sentences[1:]]
    assert [v.op for v in values] == ["move", "move", "rotate", "scale", "repeat", "repeat around",
                                      "move", "move", "rotate", "scale"]
    assert [v.value for v in values[1].values[1:]] == [10, 20, 30]  # (the unit at the end covers all three)
    assert [v.value for v in values[7].values[1:]] == [10, 20, 30]
    assert [v.value for v in values[4].values[1:]] == [4, 15, 0]


def test_moving_mistakes_are_explained():
    assert "I don't know the way to move 'sideways'" in problem('p is a box 1 by 1 by 1\nmove p sideways by 2\n')
    assert "I don't know the axis 'w'. Write 'x', 'y' or 'z'." in problem(
        'p is a box 1 by 1 by 1\nrotate p by 9 degrees around the w axis\n')
    assert "'repeated' needs a whole number here" in problem('p is a box 1 by 1 by 1\nq is p repeated 2.5 times '
                                                             'around the z axis\n')


def test_a_sprite_still_moves():
    analysis = analyse('create a game window showing "G", 800 by 450\n'
                       'player is a sprite from "hero.png" at 100, 200\nevery frame:\n    move player\n')
    assert not analysis.problems, analysis.problems


@needs_occt
def test_moving_rotating_scaling_and_repeating(tmp_path):
    lines = run('p is a box 10 by 20 by 5\n'
                'a is p moved up by 5\nshow a\nboth is a plus p\nshow the volume of both\n'  # one on the other
                'b is p rotated by 90 degrees around the z axis\nshow b\n'
                'c is p rotated by 90 degrees around the x axis\nshow c\n'
                'd is p scaled by 2\nshow the volume of d\n'
                'e is a cube of side 2 repeated 5 times 10 apart along x\nshow e\nshow the volume of e\n'
                'peg is a cylinder of radius 1 and height 3 moved right by 10\n'
                'f is peg repeated 6 times around the z axis\nshow the volume of f\nshow the height of f\n'
                'g is a cube of side 2 repeated 3 times 1 apart along z\nshow g\nshow the volume of g\n'
                'move p by 1, 2, 3 centimetres\nlow is a box 100 by 100 by 32\n'
                'show the volume of the overlap of p and low\n', tmp_path)
    assert lines[0] == "a solid 10 by 20 by 5 millimetres"
    assert close(lines[1], 2000)
    assert lines[2] == "a solid 20 by 10 by 5 millimetres"
    assert lines[3] == "a solid 10 by 5 by 20 millimetres"
    assert close(lines[4], 8000)
    assert lines[5] == "solids 42 by 2 by 2 millimetres"  # (apart: five, not one) and close(lines[6], 40)
    assert close(lines[7], 6 * math.pi * 3) and close(lines[8], 3)
    assert lines[9] == "a solid 2 by 2 by 4 millimetres" and close(lines[10], 16)  # (overlapping copies joined)
    assert close(lines[11], 10 * 20 * 2)  # (moved 30 up: z 30 to 35, of which 30 to 32 is in low)


@needs_occt
def test_repeating_too_many_times_stops_with_a_message(tmp_path):
    said = stopped('p is a box 1 by 1 by 1\nn is 0\nq is p repeated n times 2 apart along x\nshow q\n', tmp_path)
    assert "A shape is repeated at least once, but this asks for 0 times." in said


@needs_occt
def test_the_overlap_of_shapes_that_dont_meet_stops_with_a_message(tmp_path):
    said = stopped('p is a box 1 by 1 by 1\nq is p moved up by 5\nshow the overlap of p and q\n', tmp_path)
    assert "These shapes don't overlap at all, so their overlap is nothing." in said


def test_a_taught_sentence_can_still_start_with_a_shape_sentences_word():
    analysis = analyse('to scale a number with factor 2:\n    give back number times factor\nshow scale 5\n'
                       'to round a number with step 2:\n    give back number\nshow round 7\n'
                       'p is a box 1 by 2 by 3\nq is p scaled by 2\n')
    assert not analysis.problems, analysis.problems



# --- saving and the print check --------------------------------------------------------------------------------------
# Each file is checked here by Python, independently of the bridge that wrote it.

def stl_triangles(path: Path) -> list:
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    assert len(data) == 84 + 50 * count, "a binary STL is 84 bytes and 50 for each triangle"
    return [[struct.unpack_from("<3f", data, 84 + 50 * i + 12 + 12 * k) for k in range(3)] for i in range(count)]


def three_mf_triangles(path: Path) -> list:
    with zipfile.ZipFile(path) as zipped:
        names = set(zipped.namelist())
        assert {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"} <= names
        assert "3D/3dmodel.model" in zipped.read("_rels/.rels").decode()
        model = ElementTree.fromstring(zipped.read("3D/3dmodel.model"))
    core = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    assert model.tag == core + "model" and model.get("unit") == "millimeter"
    points = [(float(v.get("x")), float(v.get("y")), float(v.get("z"))) for v in model.iter(core + "vertex")]
    return [[points[int(t.get(k))] for k in ("v1", "v2", "v3")] for t in model.iter(core + "triangle")]


def watertight(triangles) -> bool:
    """Every edge is two triangles' (closed), once each way round (outward faces agree)."""
    directed = Counter()
    for a, b, c in triangles:
        for edge in ((a, b), (b, c), (c, a)):
            directed[edge] += 1
    return all(n == 1 and directed[(b, a)] == 1 for (a, b), n in directed.items())


def volume(triangles) -> float:
    """The divergence theorem: the sum of each triangle's signed tetrahedron with 0, 0, 0."""
    total = 0.0
    for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in triangles:
        total += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
    return total / 6


DRILLED = ('plate is a box 40 by 30 by 5 millimetres\ncut a hole of radius 3 through the top of plate\n'
           'round the vertical edges of plate by 2\n')
DRILLED_VOLUME = 6000 - math.pi * 9 * 5 - 4 * (4 - math.pi) * 5
# A mesh's triangles are no more than 0.01 mm from the true surface, so its volume is out by at most the curved
# surfaces' area (the hole's wall, the four rounded corners) times 0.01.
MESH_SLACK = (2 * math.pi * 3 * 5 + 4 * (math.pi / 2) * 2 * 5) * 0.01


def test_saving_is_read_and_checked():
    analysis = analyse('p is a box 1 by 1 by 1\nsave p as "p.stl"\nsave p to "p.3mf"\nsave p as p.step\n'
                       'c is the print check of p\nshow c\'s watertight\nd is the print check of the file "p.stl"\n'
                       'q is a shape from "p.step"\n')
    assert not analysis.problems, analysis.problems
    assert "A shape is saved as an STL, 3MF or STEP file, but \"p.obj\" ends with none of those." in problem(
        'p is a box 1 by 1 by 1\nsave p as "p.obj"\n')
    assert "'save' needs a shape here, but '5' is a whole number" in problem('save 5 as "p.stl"\n')
    assert "'the print check of' needs a shape here" in problem('c is the print check of 5\n')


@needs_occt
def test_saved_files_are_watertight_and_hold_the_shape(tmp_path):
    run(DRILLED + 'save plate as "plate.stl"\nsave plate to "plate.3mf"\nsave plate as "plate.step"\n', tmp_path)
    for read in (stl_triangles(tmp_path / "plate.stl"), three_mf_triangles(tmp_path / "plate.3mf")):
        assert watertight(read)
        assert abs(volume(read) - DRILLED_VOLUME) < MESH_SLACK
    step = (tmp_path / "plate.step").read_text(errors="replace")
    assert step.startswith("ISO-10303-21;") and "MANIFOLD_SOLID_BREP" in step and "CYLINDRICAL_SURFACE" in step
    lines = run('again is a shape from "plate.step"\nshow the volume of again\nshow again\n', tmp_path)
    assert close(lines[0], DRILLED_VOLUME) and lines[1] == "a solid 40 by 30 by 5 millimetres"  # (exact, as saved)


@needs_occt
def test_the_print_check(tmp_path):
    lines = run(DRILLED + 'check is the print check of plate\nshow check\'s watertight\nshow check\'s ready\n'
                'show check\'s problems\nshow check\'s volume\nshow check\'s height\nsave plate as "plate.stl"\n'
                'again is the print check of the file "plate.stl"\nshow again\'s ready\nshow again\'s triangles is '
                'check\'s triangles\n', tmp_path)
    assert lines[:3] == ["yes", "yes", "none"]
    assert abs(float(lines[3]) - DRILLED_VOLUME) < MESH_SLACK and close(lines[4], 5)
    assert lines[5:] == ["yes", "yes"]
    assert len(stl_triangles(tmp_path / "plate.stl")) > 100


@needs_occt
def test_the_print_check_finds_a_broken_file(tmp_path):
    run('save a box 10 by 10 by 10 as "box.stl"\n', tmp_path)
    data = bytearray((tmp_path / "box.stl").read_bytes())
    count = struct.unpack_from("<I", data, 80)[0]
    broken = data[:80] + struct.pack("<I", count - 1) + data[84 + 50:]  # (one triangle taken away: a hole)
    (tmp_path / "open.stl").write_bytes(bytes(broken))
    lines = run('c is the print check of the file "open.stl"\nshow c\'s watertight\nshow c\'s ready\n'
                'show c\'s problems\n', tmp_path)
    assert lines[0] == "no" and lines[1] == "no"
    assert "edge" in lines[2]


@needs_occt
def test_a_file_that_cant_be_read_stops_with_a_message(tmp_path):
    said = stopped('p is a shape from "missing.step"\nshow p\n', tmp_path)
    assert 'I can\'t find the file "missing.step".' in said



# --- the 3D window ---------------------------------------------------------------------------------------------------

needs_a_window = pytest.mark.skipif(not (occt_installed() and raylib_installed()),
                                    reason="OpenCASCADE and raylib are needed (alankar install design, games)")
PLATE = 'plate is a box 40 by 30 by 5 millimetres\ncut a hole of radius 6 through the top of plate\n'


def look(source, tmp_path, frames=8, mouse="", name="shot") -> tuple[Picture, str]:
    """Run a program that shows a shape in a window, hidden, for some frames (with the mouse doing what the script
    says); the last frame, and what the program wrote."""
    program = tmp_path / "view.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "view.exe", path=program).exe
    shot = tmp_path / f"{name}.png"
    settings = {"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": str(frames), "ALANKAR_GAME_SCREENSHOT": str(shot)}
    if mouse:
        settings["ALANKAR_GAME_INPUT"] = mouse
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path, env={**os.environ, **settings})
    assert done.returncode == 0, done.stdout.decode() + done.stderr.decode()
    return Picture(shot), done.stdout.decode().replace("\r\n", "\n")


def shape_pixels(picture: Picture) -> set:
    """Where the shape is: its blue, not the pale background and grid."""
    return {(x, y) for y in range(0, picture.height, 2) for x in range(0, picture.width, 2)
            if (lambda r, g, b: b > r + 60 and b > 120)(*picture.at(x, y))}


def test_showing_a_shape_in_a_window_is_read():
    analysis = analyse(PLATE + 'show plate in a window\nshow plate\n')
    assert not analysis.problems, analysis.problems
    step = analysis.program.sentences[2]
    assert step.op == "view" and step.values[1].value == "plate"
    assert "'show ... in a window' needs a shape here, but '5' is a whole number" in problem('show 5 in a window\n')


@needs_a_window
def test_the_window_shows_the_shape_and_the_program_goes_on(tmp_path):
    picture, said = look(PLATE + 'show plate in a window\nshow "after"\n', tmp_path)
    assert said == "after\n"
    seen = shape_pixels(picture)
    assert len(seen) > 5000  # (a good part of the window)
    xs, ys = [x for x, _ in seen], [y for _, y in seen]
    middle = ((min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2)
    assert abs(middle[0] - picture.width / 2) < 60 and abs(middle[1] - picture.height / 2) < 60  # (centred)
    # (the hole: in the middle of the plate, the background or the hole's wall shows, not the top)
    assert picture.at(*middle) != picture.at(middle[0] + 150, middle[1])


@needs_a_window
def test_dragging_turns_the_shape_and_the_wheel_comes_closer(tmp_path):
    still, _ = look(PLATE + 'show plate in a window\n', tmp_path, name="still")
    turned, _ = look(PLATE + 'show plate in a window\n', tmp_path, name="turned",
                     mouse="1:mouse 480 320; 2:mouse down; 3:mouse 560 300; 4:mouse 640 280; 5:mouse up")
    closer, _ = look(PLATE + 'show plate in a window\n', tmp_path, name="closer", mouse="2:wheel 4")
    slid, _ = look(PLATE + 'show plate in a window\n', tmp_path, name="slid",
                   mouse="1:mouse 480 320; 2:mouse right down; 3:mouse 380 320; 4:mouse 280 320; 5:mouse right up")
    before, after, near, moved = (shape_pixels(p) for p in (still, turned, closer, slid))
    assert len(before ^ after) > 0.3 * len(before)        # (turned: much of it is somewhere else)
    assert len(near) > 1.5 * len(before)                   # (closer: bigger)
    shift = sum(x for x, _ in moved) / len(moved) - sum(x for x, _ in before) / len(before)
    assert shift < -100                                    # (slid: dragged left, it goes left)



@needs_occt
def test_only_corners_are_rounded_not_a_holes_seam(tmp_path):
    # (a hole's wall has a straight upright seam, where its face meets itself: it isn't a corner)
    lines = run('b is a box 60 by 40 by 5\ncut a hole of diameter 5 through the top of b at 15, 5\n'
                'round the vertical edges of b by 3\nshow the volume of b\n', tmp_path)
    assert close(lines[0], 12000 - math.pi * 6.25 * 5 - 4 * (9 - math.pi * 9 / 4) * 5)


# --- the milestone: a printable bracket (examples/bracket) -------------------------------------------------------

BRACKET = Path(__file__).parents[1] / "examples" / "bracket"


def bracket_volume() -> float:
    """Worked out by hand: the two plates (60 by 40 by 5, overlapping in 60 by 5 by 5), less their rounded upright
    corners (2 mm, along 160 mm of edges: 2 by 5 at the front, 2 by 40 at the back, 2 by 35 where the wall plate
    stands up from the base), plus two braces (a 12 by 12 block, 5 thick, less a quarter circle of radius 10), less
    four holes of diameter 5 through 5 mm."""
    plates = 60 * 40 * 5 + 60 * 5 * 40 - 60 * 5 * 5
    corners = (2 * 2 - math.pi * 2 * 2 / 4) * (2 * 5 + 2 * 40 + 2 * 35)
    braces = 2 * (12 * 12 - math.pi * 10 * 10 / 4) * 5
    holes = 4 * math.pi * 2.5 ** 2 * 5
    return plates - corners + braces - holes


@needs_occt
def test_the_bracket_is_ready_to_print(tmp_path):
    shutil.copy(BRACKET / "bracket.alk", tmp_path)
    exe = build((tmp_path / "bracket.alk").read_text(encoding="utf-8"), tmp_path / "bracket.exe",
                path=tmp_path / "bracket.alk").exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=tmp_path)
    lines = done.stdout.decode().replace("\r\n", "\n").splitlines()
    assert done.returncode == 0, lines
    assert lines[0] == "a solid 60 by 40 by 40 millimetres"
    assert close(lines[1], bracket_volume(), 1e-10)
    assert lines[2:] == ["ready to print", "saved bracket.stl, bracket.3mf and bracket.step"]

    # Each file checked here, by Python, not by the bridge that wrote it
    slack = 0.01 * 2 * (2 * math.pi * 2.5 * 5 * 4 + (math.pi / 2) * 2 * 160 + (math.pi / 2) * 10 * 5 * 2)
    for triangles in (stl_triangles(tmp_path / "bracket.stl"), three_mf_triangles(tmp_path / "bracket.3mf")):
        assert len(triangles) > 1000
        assert watertight(triangles)                                  # closed, and every face agrees which way is out
        assert abs(volume(triangles) - bracket_volume()) < slack      # (positive: the faces point outward)
        for a, b, c in triangles:                                     # no triangle without area
            ab = [b[k] - a[k] for k in range(3)]
            ac = [c[k] - a[k] for k in range(3)]
            cross = (ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0])
            assert math.sqrt(sum(v * v for v in cross)) / 2 > 1e-9
        corners = [p for t in triangles for p in t]
        size = [max(p[k] for p in corners) - min(p[k] for p in corners) for k in range(3)]
        assert all(abs(got - wanted) < 1e-4 for got, wanted in zip(size, (60, 40, 40)))
        assert abs(min(p[2] for p in corners)) < 1e-6                 # (standing on the ground)
    lines = run('again is a shape from "bracket.step"\nshow the volume of again\n'
                'check is the print check of the file "bracket.stl"\nshow check\'s ready\n', tmp_path)
    assert close(lines[0], bracket_volume(), 1e-9) and lines[1] == "yes"



# --- the milestone: a wing from the NACA 2412 aerofoil (examples/wing) --------------------------------------------
# The bridge's outlines are checked against the NACA four-digit formula as written here, independently of the bridge:
# NACA Report 460 (Jacobs, Ward and Pinkerton, 1933), with its original, slightly open trailing edge.

WING = Path(__file__).parents[1] / "examples" / "wing"


def naca_outline(code: int, chord: float, n: int = 200001):
    """The outline's points, from the trailing edge over the top to the nose and back under: x and z arrays."""
    import numpy as np
    m, p, t = code // 1000 / 100, code // 100 % 10 / 10, code % 100 / 100
    x = 0.5 * (1 - np.cos(np.linspace(0, np.pi, n)))
    yt = 5 * t * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1015 * x ** 4)
    if m > 0:
        yc = np.where(x < p, m / p ** 2 * (2 * p * x - x ** 2), m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x ** 2))
        slope = np.where(x < p, 2 * m / p ** 2 * (p - x), 2 * m / (1 - p) ** 2 * (p - x))
    else:
        yc = slope = np.zeros_like(x)
    theta = np.arctan(slope)
    xu, zu = chord * (x - yt * np.sin(theta)), chord * (yc + yt * np.cos(theta))
    xl, zl = chord * (x + yt * np.sin(theta)), chord * (yc - yt * np.cos(theta))
    return np.concatenate([xu[::-1], xl[1:]]), np.concatenate([zu[::-1], zl[1:]])


def outline_area(x, z) -> float:
    import numpy as np
    return float(0.5 * abs(np.dot(x, np.roll(z, -1)) - np.dot(z, np.roll(x, -1))))  # (closed by the trailing edge)


def test_wings_are_read():
    analysis = analyse('root is a NACA 2412 aerofoil with a chord of 200 millimetres\n'
                       'tip is a naca 0012 airfoil with a chord of 12 cm moved by 40, 600, 0\n'
                       'wing is a loft from root to tip\nstraight is root extruded by 30 cm\n')
    assert not analysis.problems, analysis.problems
    values = [s.value for s in analysis.program.sentences]
    assert [v.op for v in values] == ["aerofoil", "move", "loft", "extrude"]
    assert [v.value for v in values[0].values] == [2412, 200] and values[3].values[1].value == 300
    assert "I expected 'aerofoil' before 'wing'" in problem('r is a NACA 2412 wing with a chord of 2\n')
    assert "'a loft' needs a shape here, but '5' is a whole number" in problem('w is a loft from 5 to 6\n')


@needs_occt
def test_an_aerofoil_is_the_naca_formulas_shape(tmp_path):
    import numpy as np
    lines = run('root is a NACA 2412 aerofoil with a chord of 200 millimetres\nshow root\n'
                'show the surface area of root\nshow the width of root\nshow the height of root\n'
                'show the volume of root\n'
                'thin is a NACA 0012 aerofoil with a chord of 1 metre\nshow the surface area of thin\n'
                'save root extruded by 50 as "straight.stl"\n', tmp_path)
    x, z = naca_outline(2412, 200)
    assert lines[0] == "a flat shape 200.032 by 0 by 24.319 millimetres"
    assert abs(float(lines[1]) - outline_area(x, z)) < 1e-6 * outline_area(x, z)
    assert abs(float(lines[2]) - (x.max() - x.min())) < 1e-4 and abs(float(lines[3]) - (z.max() - z.min())) < 1e-4
    assert float(lines[4]) == 0
    x0, z0 = naca_outline(12, 1000)
    assert abs(float(lines[5]) - outline_area(x0, z0)) < 1e-6 * outline_area(x0, z0)
    # Every point of the saved wing's root end (y = 0) lies on the formula's outline: within 0.001 mm of it.
    points = np.array(sorted({p for t in stl_triangles(tmp_path / "straight.stl") for p in t if abs(p[1]) < 1e-6}))
    assert len(points) > 100  # (as many as keep it within 0.01 mm of the curve)
    curve = np.stack([x, z], axis=1)
    for px, _, pz in points:
        near = curve[np.abs(curve[:, 0] - px) < 2]
        assert np.min(np.hypot(near[:, 0] - px, near[:, 1] - pz)) < 1e-3, (px, pz)


@needs_occt
def test_extruding_and_lofting_have_the_volumes_of_their_outlines(tmp_path):
    lines = run('root is a NACA 2412 aerofoil with a chord of 200 millimetres\n'
                'show the volume of root extruded by 600\n'
                'tip is a NACA 2412 aerofoil with a chord of 120 millimetres moved by 40, 600, 0\n'
                'wing is a loft from root to tip\nshow the volume of wing\nshow wing\n', tmp_path)
    area = outline_area(*naca_outline(2412, 200))
    assert abs(float(lines[0]) - area * 600) < 1e-6 * area * 600
    # Each section of the loft is the root's outline made k times smaller (k from 1 to 0.6) and moved: so its
    # volume is the length times the root's area times (1 + k + k squared) / 3, at the tip's k.
    assert abs(float(lines[1]) - 600 * area * (1 + 0.6 + 0.36) / 3) < 1e-6 * 600 * area
    assert lines[2] == "a solid 200.032 by 600 by 24.319 millimetres"


@needs_occt
def test_a_naca_code_that_cant_be_made_stops_with_a_message(tmp_path):
    said = stopped('r is a NACA 2400 aerofoil with a chord of 100\nshow r\n', tmp_path)
    assert "NACA 2400 has no thickness: its last two digits are its thickness." in said
    said = stopped('r is a NACA 2012 aerofoil with a chord of 100\nshow r\n', tmp_path)
    assert "its first digit (the camber) and second (where the camber is highest) must both be 0 or neither" in said


@needs_occt
def test_the_wing_example(tmp_path):
    shutil.copy(WING / "wing.alk", tmp_path)
    exe = build((tmp_path / "wing.alk").read_text(encoding="utf-8"), tmp_path / "wing.exe",
                path=tmp_path / "wing.alk").exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=tmp_path)
    lines = done.stdout.decode().replace("\r\n", "\n").splitlines()
    assert done.returncode == 0, lines
    area = outline_area(*naca_outline(2412, 200))
    wing = 600 * area * (1 + 0.6 + 0.36) / 3
    assert lines[0] == "a flat shape 200.032 by 0 by 24.319 millimetres"
    assert abs(float(lines[1]) - area) < 1e-6 * area
    assert lines[2] == "a solid 200.032 by 600 by 24.319 millimetres"
    assert abs(float(lines[3]) - wing) < 1e-6 * wing
    assert lines[5:] == ["ready to print", "saved wing.step and wing.stl"]
    triangles = stl_triangles(tmp_path / "wing.stl")
    assert watertight(triangles)
    assert abs(volume(triangles) - wing) < 0.01 * float(lines[4])  # (within 0.01 mm over its whole surface)
    lines = run('again is a shape from "wing.step"\nshow the volume of again\n', tmp_path)
    assert abs(float(lines[0]) - wing) < 1e-6 * wing


def test_a_shapes_last_length_is_one_value_so_minus_cuts():
    analysis = analyse('pins is a cylinder of radius 1 and height 3\nplate is a box 100 by 100 by 5 minus pins\n'
                       'r is 2\nball is a sphere of radius (r plus 1)\nwide is a box r plus 1 by 2 by 3\n')
    assert not analysis.problems, analysis.problems
    assert analysis.program.sentences[1].value.op == "minus"  # (the box, minus pins)
    said = problem('r is 2\nball is a sphere of radius r plus 1\n')
    assert "'plus' joins two shapes, but '1' is a whole number" in said
    assert "use brackets: 'a sphere of radius (r plus 1)'" in said
