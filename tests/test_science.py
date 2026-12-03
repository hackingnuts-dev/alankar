"""The science and mathematics pillar: exact algebra, calculus, physics constants and astronomy.

The satellite tests check Alankar's answers against published data:
- tests/science/SGP4-VER.TLE and tcppver.out: David Vallado's SGP4 verification cases and the positions and
  velocities his reference code gives for them (from python-sgp4 2.27).
- tests/science/iss_passes_skyfield.txt: the passes of the International Space Station (its real elements of
  2 December 2026, iss.tle, from Celestrak) over Greenwich and Sydney for a week, as Skyfield, an independent
  astronomy library, predicts them (made by tests/science/make_reference.py).
"""

import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

HERE = Path(__file__).parent
SCIENCE = HERE / "science"
EXAMPLE = HERE.parent / "examples" / "satellite_pass"


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, files=()) -> list[str]:
    for name in files:
        shutil.copy(SCIENCE / name, tmp_path / name)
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


# --- reading and checking ----------------------------------------------------------------------------------------

def test_the_sentences_and_values_are_read_and_have_kinds():
    analysis = analyse('use the symbols x and y\nf is x squared plus 3 times x minus 4\na is f factored\n'
                       'b is the derivative of f with respect to x\nc is the integral of f from 0 to 1\n'
                       'd is the solutions of x squared is 2 for x\ne is the value of f where x is 2\n'
                       'g is f where x is y and y is 3\nh is f is x times x\nk is the speed of light\n'
                       'iss is a satellite from "1" and "2"\nhere is a place at latitude 51.5 and longitude 0\n'
                       'm is where iss is at "now"\nn is where iss is in the sky from here at "now"\n'
                       'o is where the sun is in the sky from here at "now"\n'
                       'p is where iss is in space 360 minutes after its epoch\n'
                       'q is the passes of iss over here from "2026-12-02" to "2026-12-03" above 10 degrees\n'
                       'r is item 1 of q\'s rise azimuth\n')
    assert not analysis.problems, analysis.problems
    kinds = {name: str(info.kind) for name, info in analysis.names.items()}
    assert kinds["x"] == kinds["f"] == kinds["a"] == kinds["b"] == kinds["c"] == kinds["g"] == "expression"
    assert kinds["d"] == "list of expressions" and kinds["e"] == "decimal number" and kinds["h"] == "yes or no"
    assert kinds["k"] == "decimal number" and kinds["iss"] == "satellite" and kinds["here"] == "place"
    assert kinds["m"] == "ground position" and kinds["n"] == kinds["o"] == "sky position"
    assert kinds["p"] == "list of decimal numbers" and kinds["q"] == "list of passes"
    assert kinds["r"] == "decimal number"


def test_mistakes_are_explained():
    assert "angles are in radians" in problem("use the symbol x\nshow the sine of x")
    assert "only compared with 'is' and 'is not'" in problem("use the symbol x\nshow x is more than 2")
    assert "needs an equation with a symbol" in problem("show the solutions of 2 is 3")
    assert "with 'is' between its two sides" in problem("use the symbol x\nshow the solutions of x is more than 2")
    assert "needs a satellite here" in problem('here is a place at latitude 1 and longitude 2\n'
                                               'show the passes of 3 over here from "a" to "b"')
    assert "needs a place here" in problem('iss is a satellite from "1" and "2"\n'
                                           'show where iss is in the sky from 3 at "now"')
    assert "can't be used with exact decimals" in problem("use exact decimals\nuse the symbol x\nshow x")
    assert "an expression or a number on each side" in problem('use the symbol x\nshow x plus "a"')
    assert "can't be taken of an expression" in problem("use the symbol x\nshow the absolute value of x")


def test_only_for_windows(tmp_path):
    from alankar.compiler import translate, check_source
    from alankar.errors import AlankarError
    with pytest.raises(AlankarError, match="only be used in a program built for Windows"):
        translate(check_source("use the symbol x\nshow x"), False, False, "web")


# --- algebra and calculus ----------------------------------------------------------------------------------------

ALGEBRA = """use the symbols x and y
f is x squared plus 3 times x minus 4
show f
show f factored
show (x plus 1) cubed expanded
show (x plus 1) cubed expanded factored
show 6 times x squared minus x minus 2 factored
show 2 times x squared plus 4 times x factored
show x squared times y minus x times y squared factored
show x divided by 2 plus y divided by 3
show 3 divided by (x plus 1)
show x times y times x
show x squared divided by x
show 0.25 times x
show f where x is 2
show f where x is y plus 1 expanded
show the value of f where x is 0.5
show (x plus 1) squared is x squared plus 2 times x plus 1
show (x plus 1) squared is not x squared plus 1
show the solutions of f
show the solutions of x squared is 2
show the solutions of 2 times x plus 3
show the solutions of x to the power of 4 minus 5 times x squared plus 4
show the solutions of x cubed minus x is 1
show the solutions of x squared plus 1
show the solutions of x plus y is 3 for y
"""


def test_algebra_is_exact(tmp_path):
    assert run(ALGEBRA, tmp_path) == [
        "x^2 + 3x - 4", "(x - 1)(x + 4)", "x^3 + 3x^2 + 3x + 1", "(x + 1)^3", "(2x + 1)(3x - 2)", "2x(x + 2)",
        "xy(x - y)", "x/2 + y/3", "3/(x + 1)", "x^2y", "x", "x/4", "6", "y^2 + 5y", "-2.25", "yes", "yes",
        "-4, 1", "-sqrt(2), sqrt(2)", "-3/2", "-2, -1, 1, 2", "1.32471795724475", "an empty list", "-x + 3"]


CALCULUS = """use the symbols x and t
f is x squared plus 3 times x minus 4
show the derivative of f
show the derivative of x cubed plus 2 times x with respect to x
show the derivative of the sine of x squared radians
show the derivative of x to the power of x
show the derivative of the natural logarithm of x
show the derivative of 1 divided by x
show the derivative of x times t with respect to t
show the integral of f
show the integral of f from 0 to 1
show the integral of x times the cosine of x squared radians
show the integral of 1 divided by x
show the integral of 1 divided by x from 1 to 2
show the integral of (2 times x plus 1) to the power of 5
show the integral of the sine of x squared radians from 0 to 1
show the value of the integral of the natural logarithm of x from 0 to 1 with 9 decimal places
show the value of the integral of x from 0 to 3
"""


def test_calculus(tmp_path):
    assert run(CALCULUS, tmp_path) == [
        "2x + 3", "3x^2 + 2", "2x cos(x^2)", "x^x(ln(x) + 1)", "1/x", "-1/x^2", "x", "x^3/3 + 3x^2/2 - 4x",
        "-13/6", "sin(x^2)/2", "ln(x)", "ln(2)", "(2x + 1)^6/12", "0.310268301723381", "-1.000000000", "4.5"]


def test_physics_constants(tmp_path):
    assert run("show the speed of light\nshow the planck constant\nshow the avogadro constant\n"
               "show the gravitational constant times 5.9722e24 divided by 6371000 squared\n", tmp_path) == [
        "299792458", "6.62607015e-34", "6.02214076e+23", "9.82030229338564"]


def test_mistakes_stop_the_program_or_fail(tmp_path):
    lines = run('use the symbol x\ntry to show x divided by 0; if that fails:\n    show "no"\n'
                'try to show the solutions of the sine of x radians; if that fails:\n    show "no"\n'
                'try to show the integral of the sine of x squared radians; if that fails:\n    show "no"\n'
                'try to show the value of x; if that fails:\n    show "no"\n', tmp_path)
    assert lines == ["no"] * 4
    said = stopped("use the symbol x\nshow the integral of the sine of x squared radians\n", tmp_path)
    assert "Line 2" in said and "couldn't find the integral of sin(x^2) exactly" in said
    said = stopped("use the symbol x\nshow the solutions of the sine of x radians\n", tmp_path)
    assert "only solve equations that are polynomials in x" in said


# --- astronomy -----------------------------------------------------------------------------------------------------

def _vallado():
    """Each verification satellite's two lines (69 characters each; what follows on the second line says which
    times to try) with the positions and velocities published for it, in the order of the files (20413 is in both
    twice, with different elements)."""
    tle = (SCIENCE / "SGP4-VER.TLE").read_text().splitlines()
    sets = [(line[:69], tle[i + 1][:69]) for i, line in enumerate(tle) if line.startswith("1 ")]
    sections = []
    for line in (SCIENCE / "tcppver.out").read_text().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == "xx":
            sections.append((parts[0], []))
        elif parts and sections:
            sections[-1][1].append([float(v) for v in parts[:7]])
    assert len(sets) == len(sections) == 33
    for (one, _), (number, _) in zip(sets, sections):
        assert one[2:7].strip().lstrip("0") == number
    return [(one, two, rows) for (one, two), (_, rows) in zip(sets, sections)]


def _check_digit_right(line: str) -> bool:
    return sum(int(c) if c.isdigit() else c == "-" for c in line[:68]) % 10 == int(line[68])


def test_satellites_match_vallados_published_verification(tmp_path):
    """Every position and velocity in tcppver.out, for each of the verification satellites (the three whose
    elements have a wrong check digit, 33333 to 33335, are refused instead: see below)."""
    program, wanted = [], []
    for one, two, rows in _vallado():
        if not (_check_digit_right(one) and _check_digit_right(two)):
            continue
        program.append(f'sat is a satellite from "{one}" and "{two}"')
        for row in rows:
            minutes = f"minus {-row[0]!r}" if row[0] < 0 else repr(row[0])
            program.append(f"show where sat is in space {minutes} minutes after its epoch")
            wanted.append(row[1:])
    assert len(wanted) == 588
    got = run("\n".join(program) + "\n", tmp_path)
    assert len(got) == len(wanted)
    for line, row in zip(got, wanted):
        values = [float(v) for v in line.split(", ")]
        assert max(abs(a - b) for a, b in zip(values[:3], row[:3])) < 1e-5, (line, row)   # 1 cm
        assert max(abs(a - b) for a, b in zip(values[3:], row[3:])) < 1e-8, (line, row)   # 0.01 mm/s


def test_elements_with_a_wrong_check_digit_are_refused(tmp_path):
    one, two, _ = next(found for found in _vallado() if found[0].startswith("1 33334"))
    said = stopped(f'sat is a satellite from "{one}" and "{two}"\nshow sat\n', tmp_path)
    assert "wrong check digit" in said and "Line 1" in said
    said = stopped('show a satellite from "1 25544U" and "2 25544"\n', tmp_path)
    assert "69 characters long" in said


def _passes_program(place: str) -> str:
    return (f'read the file iss.tle and call it elements\niss is a satellite from elements\n'
            f'here is {place}\n'
            'for each pass in the passes of iss over here from "2026-12-02 20:00" to "2026-12-09 20:00" above 10 '
            'degrees:\n'
            '    show pass\'s rises joined with " " joined with pass\'s rise azimuth joined with " " joined with '
            'pass\'s highest joined with " " joined with pass\'s elevation joined with " " joined with pass\'s '
            'azimuth joined with " " joined with pass\'s sets joined with " " joined with pass\'s set azimuth '
            'joined with " " joined with pass\'s visible\n')


PLACES = {"greenwich": "a place at latitude 51.4769 and longitude minus 0.0005 and height 46",
          "sydney": "a place at latitude minus 33.8688 and longitude 151.2093"}


@pytest.mark.parametrize("place", PLACES)
def test_iss_passes_match_skyfield(place, tmp_path):
    """The milestone: the ISS's real passes for a week, as an independent library predicts them: every pass, its
    times within a second (Alankar gives them to the second), elevations within 0.01 degrees, directions within
    0.1 degrees, and whether it can be seen."""
    reference = [line.split() for line in (SCIENCE / "iss_passes_skyfield.txt").read_text().splitlines()
                 if line.startswith(place + " ")]
    got = run(_passes_program(PLACES[place]), tmp_path, files=("iss.tle",))
    assert len(got) == len(reference) > 20
    seen = 0
    for line, want in zip(got, reference):
        p = line.split()
        ours = {"rises": f"{p[0]}T{p[1]}", "highest": f"{p[3]}T{p[4]}", "sets": f"{p[7]}T{p[8]}"}
        theirs = {"rises": want[1], "highest": want[3], "sets": want[6]}
        for which in ours:
            gap = datetime.fromisoformat(ours[which]) - datetime.fromisoformat(theirs[which])
            assert abs(gap.total_seconds()) <= 1.0, (which, line, want)
        assert abs(float(p[5]) - float(want[4])) < 0.01, (line, want)        # highest elevation
        assert abs(float(p[2]) - float(want[2])) < 0.1, (line, want)         # rise azimuth
        assert abs(float(p[9]) - float(want[7])) < 0.1, (line, want)         # set azimuth
        assert p[10] == want[8], (line, want)                                 # visible
        seen += p[10] == "yes"
    assert seen == {"greenwich": 0, "sydney": 18}[place]


def test_where_a_satellite_and_the_sun_are(tmp_path):
    """Checked against Skyfield too (the ISS 3 December 2026 00:00 UTC; the Sun over Greenwich at noon)."""
    got = run('read the file iss.tle and call it elements\niss is a satellite from elements\nshow iss\n'
              'greenwich is a place at latitude 51.4769 and longitude minus 0.0005 and height 46\n'
              'ground is where iss is at "2026-12-03"\n'
              'show ground\'s latitude with 4 decimal places joined with " " joined with ground\'s longitude with 4 '
              'decimal places joined with " " joined with ground\'s height with 2 decimal places\n'
              'sun is where the sun is in the sky from greenwich at "2026-12-03 12:00:00Z"\n'
              'show sun\'s azimuth with 2 decimal places joined with " " joined with sun\'s elevation with 2 '
              'decimal places\n'
              'sky is where iss is in the sky from greenwich at "2026-12-03T11:16:49"\n'
              'show sky\'s elevation with 2 decimal places joined with " " joined with sky\'s sunlit\n',
              tmp_path, files=("iss.tle",))
    assert got[0] == "ISS (ZARYA) (number 25544, elements of 2026-12-02 19:29:51 UTC)"
    latitude, longitude, height = map(float, got[1].split())
    skyfield = (-25.16743, 91.09941, 427.467)  # (it takes UT1 from its tables; Alankar takes UT1 as UTC: 0.1 s)
    assert abs(latitude - skyfield[0]) < 0.0005 and abs(longitude - skyfield[1]) < 0.001
    assert abs(height - skyfield[2]) < 0.01
    assert got[2:] == ["182.47 16.35", "43.06 yes"]


def test_times_that_cant_be_read_are_explained(tmp_path):
    said = stopped('iss is a satellite from "1 25544U 98067A   26336.81239735  .00006265  00000+0  11889-3 0  9996" '
                   'and "2 25544  51.6311 185.5790 0007431  88.8101 271.3739 15.49691666597898"\n'
                   'show where iss is at "tomorrow"\n', tmp_path)
    assert "'tomorrow' isn't a time I can read" in said


def test_the_example_predicts_the_week_of_passes(tmp_path):
    for name in ("passes.alk", "iss.tle"):
        shutil.copy(EXAMPLE / name, tmp_path / name)
    source = (tmp_path / "passes.alk").read_text(encoding="utf-8")
    exe = build(source, tmp_path / "passes.exe", path=tmp_path / "passes.alk").exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path)
    lines = done.stdout.decode().replace("\r\n", "\n").splitlines()
    assert done.returncode == 0, done.stderr.decode()
    assert lines[0] == "Passes of ISS (ZARYA) (number 25544, elements of 2026-12-02 19:29:51 UTC)"
    assert "2026-12-03 12:50:08 to 2026-12-03 12:56:49, highest 88 degrees at 2026-12-03 12:53:29, from W to E" in lines
    assert any(line.startswith("2026-12-06 11:07:34") and line.endswith("VISIBLE") for line in lines)


def test_where_on_its_own_is_still_a_name():
    analysis = analyse('where is "notes.txt"\nwrite 3.5 to the file where\nshow where\nshow where joined with "!"\n')
    assert not analysis.problems, analysis.problems
