"""The maps and location pillar: places, distances over the globe, routes by road, GPX and GeoJSON files, and maps in a
window or saved as pictures. Everything here works offline: the tests make a small map data folder of their own
(made-up towns and roads, written by the same code 'alankar install maps' uses) and build with it."""

import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from alankar.bridges.maps import data as mapdata
from alankar.compiler import analyse, build

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "examples"

# Made-up towns. Alpha to Gamma is joined only where two roads cross (no point is shared there), and Gamma to Delta
# only across a gap of about half a kilometre: both must be joined when the network is made. Island has no road.
TOWNS = [
    ("Alpha", "Alpha", "Testland", "TL", 10.0, 10.0, 500000),
    ("Beta", "Beta", "Testland", "TL", 10.0, 11.0, 200000),
    ("Gamma", "Gamma", "Testland", "TL", 11.0, 10.5, 100000),
    ("Delta", "Delta", "Testland", "TL", 11.0, 12.0, 50000),
    ("Island", "Island", "Testland", "TL", 20.0, 20.0, 1000),
    ("Springfield", "Springfield", "Testland", "TL", 12.0, 10.0, 90000),
    ("Springfield", "Springfield", "Otherland", "OL", 30.0, 30.0, 4000),
    ("São Paulo", "Sao Paulo", "Otherland", "OL", 31.0, 31.0, 3000),
]
ROADS = [
    [(10.0, 10.0), (10.0, 10.5), (10.0, 11.0)],     # Alpha to Beta
    [(9.5, 10.75), (11.0, 10.75), (11.0, 10.5)],    # crosses Alpha to Beta at (10.0, 10.75), then on to Gamma
    [(11.0, 10.5), (11.0, 11.995)],                 # Gamma towards Delta, stopping just short of the next road
    [(10.9, 12.0), (11.0, 12.0), (11.2, 12.0)],     # through Delta
]
LAND = [(9.0, 9.0), (13.0, 9.0), (13.0, 13.0), (9.0, 13.0), (9.0, 9.0)]  # (longitude, latitude)


@pytest.fixture
def sample(tmp_path_factory, monkeypatch):
    folder = tmp_path_factory.mktemp("map-sample")
    mapdata.write_places(folder, TOWNS)
    mapdata.write_roads(folder, ROADS)
    mapdata.write_shapes(folder, [(mapdata.LAND, LAND), (mapdata.BORDER, [(9.0, 11.5), (13.0, 11.5)])])
    mapdata.write_about(folder, "the test sample", "test roads", "Made with the test sample")
    (folder / "LICENCE.txt").write_text("Made up for the tests.\n", encoding="utf-8")
    monkeypatch.setenv("ALANKAR_MAP_DATA", str(folder))
    return folder


@pytest.fixture
def no_data(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("ALANKAR_MAP_DATA", str(tmp_path_factory.mktemp("no-map-data")))


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, folder, name="program", ok=True, arguments=()) -> list[str]:
    program = folder / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, folder / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe), *arguments], capture_output=True, timeout=300, cwd=folder)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


# --- the network the map data is made into -----------------------------------------------------------------------

def test_roads_are_joined_where_they_cross_and_where_they_nearly_meet():
    nodes, edges = mapdata.road_network(ROADS)
    keys = {mapdata._key(*n) for n in nodes}
    assert mapdata._key(10.0, 10.75) in keys  # the crossing, though neither road had a point there
    assert mapdata._key(11.0, 12.0) in keys   # where the road towards Delta was joined to the one through it
    assert all(a != b for a, b, _, _ in edges)


# --- places and distances ----------------------------------------------------------------------------------------

def vincenty_metres(lat1, lon1, lat2, lon2, a=6378137.0, f=1 / 298.257223563) -> float:
    """Vincenty's inverse formula (1975), written out here as he gives it, to check the bridge's against."""
    import math
    b = a * (1 - f)
    L = math.radians(lon2 - lon1)
    U1, U2 = math.atan((1 - f) * math.tan(math.radians(lat1))), math.atan((1 - f) * math.tan(math.radians(lat2)))
    lam = L
    for _ in range(200):
        sl, cl = math.sin(lam), math.cos(lam)
        ss = math.hypot(math.cos(U2) * sl, math.cos(U1) * math.sin(U2) - math.sin(U1) * math.cos(U2) * cl)
        cs = math.sin(U1) * math.sin(U2) + math.cos(U1) * math.cos(U2) * cl
        sigma = math.atan2(ss, cs)
        sa = math.cos(U1) * math.cos(U2) * sl / ss
        c2a = 1 - sa * sa
        c2m = cs - 2 * math.sin(U1) * math.sin(U2) / c2a
        C = f / 16 * c2a * (4 + f * (4 - 3 * c2a))
        before = lam
        lam = L + (1 - C) * f * sa * (sigma + C * ss * (c2m + C * cs * (-1 + 2 * c2m * c2m)))
        if abs(lam - before) < 1e-12:
            break
    u2 = c2a * (a * a - b * b) / (b * b)
    A = 1 + u2 / 16384 * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)))
    B = u2 / 1024 * (256 + u2 * (-128 + u2 * (74 - 47 * u2)))
    ds = B * ss * (c2m + B / 4 * (cs * (-1 + 2 * c2m * c2m) - B / 6 * c2m * (-3 + 4 * ss * ss) * (-3 + 4 * c2m * c2m)))
    return b * A * (sigma - ds)


FLINDERS = (-(37 + 57 / 60 + 3.72030 / 3600), 144 + 25 / 60 + 29.52440 / 3600)
BUNINYONG = (-(37 + 39 / 60 + 10.15610 / 3600), 143 + 55 / 60 + 35.38390 / 3600)


def test_the_check_is_right():
    # The usual worked example of Vincenty's formula: Flinders Peak to Buninyong, on WGS-84, is 54,972.271 m.
    assert round(vincenty_metres(*FLINDERS, *BUNINYONG), 3) == 54972.271


def test_distances_over_the_globe(tmp_path, no_data):
    # Vincenty's example again (on WGS-84 this time, as every place is), and two points on the equator a degree apart.
    shown = run(f'flinders is a place "Flinders Peak" at latitude minus {-FLINDERS[0]!r} and longitude '
                f'{FLINDERS[1]!r}\n'
                f'buninyong is a place "Buninyong" at latitude minus {-BUNINYONG[0]!r} and longitude '
                f'{BUNINYONG[1]!r}\n'
                'show (the distance from flinders to buninyong) times 1000 rounded to 2 decimal places\n'
                'a is a place "a" at latitude 0 and longitude 0\n'
                'b is a place "b" at latitude 0 and longitude 1\n'
                'show the distance from a to b rounded to 4 decimal places\n'
                'show the distance from a to b in miles rounded to 4 decimal places\n'
                'show the distance from a to a\n'
                'show flinders\'s name\n', tmp_path)
    assert shown[0] == f"{vincenty_metres(*FLINDERS, *BUNINYONG):.2f}"
    assert shown[1] == "111.3195"  # (a degree of the equator: 2 pi 6378.137 / 360)
    assert shown[2] == str(round(111.3195079 / 1.609344, 4))
    assert shown[3] == "0"
    assert shown[4] == "Flinders Peak"
    assert not (tmp_path / "map-data").exists()  # (nothing here needs the map data)


def test_antipodes_and_the_poles(tmp_path, no_data):
    shown = run('a is a place "a" at latitude 0 and longitude 0\n'
                'b is a place "b" at latitude 0 and longitude 180\n'
                'show the distance from a to b rounded\n'
                'n is a place "North Pole" at latitude 90 and longitude 0\n'
                's is a place "South Pole" at latitude minus 90 and longitude 0\n'
                'show the distance from n to s rounded\n', tmp_path)
    # Exactly opposite points: Vincenty's formula can't settle there, so the distance is the sphere's (half of
    # 2 pi 6371.0088 km), within 0.1% of the true 20,004 km over the poles. From pole to pole it is exact.
    assert shown == ["20015", "20004"]


def test_places_are_found_by_name(tmp_path, sample):
    shown = run('a is the place "Alpha"\n'
                'show a\'s name joined with " " joined with a\'s latitude joined with " " joined with a\'s longitude\n'
                's is the place "springfield"\n'            # the bigger of the two
                'show s\'s latitude\n'
                's is the place "Springfield, Otherland"\n'
                'show s\'s latitude\n'
                's is the place "Springfield, OL"\n'
                'show s\'s latitude\n'
                's is the place "Sao Paulo"\n'              # (in plain letters too)
                'show s\'s name\n'
                'try to show the place "Nowhere"; if that fails:\n'
                '    show "not found"\n', tmp_path)
    assert shown == ["Alpha 10 10", "12", "30", "30", "São Paulo", "not found"]
    assert sorted(p.name for p in (tmp_path / "map-data").iterdir()) == sorted(
        ["about.txt", "places.txt", "roads.bin", "shapes.bin", "LICENCE.txt"])


def test_a_place_that_is_not_there_is_explained(tmp_path, sample):
    lines = run('show the place "Atlantis"\n', tmp_path, ok=False)
    assert any('The map data (the test sample: 8 towns and cities) has no place called "Atlantis"' in line
               for line in lines)


# --- routes ------------------------------------------------------------------------------------------------------

def test_a_route_by_road(tmp_path, sample):
    shown = run('trip is the route from the place "Alpha" to the place "Gamma"\n'
                'show trip\'s description\n'
                'show trip\'s kilometres rounded to 1 decimal place\n'
                'show trip\'s start\'s name joined with " to " joined with trip\'s end\'s name\n'
                'for each p in trip\'s points:\n'
                '    show p\'s latitude joined with " " joined with p\'s longitude\n'
                'far is the route from the place "Gamma" to the place "Delta"\n'
                'show far\'s description\n', tmp_path)
    corners = [(10.0, 10.0), (10.0, 10.5), (10.0, 10.75), (11.0, 10.75), (11.0, 10.5)]
    along = sum(vincenty_metres(*corners[k - 1], *corners[k]) for k in range(1, 5)) / 1000  # (on WGS-84)
    assert shown[0] == f"about {round(along / 10) * 10} km by test roads"  # (said as the map data says its roads)
    assert shown[1] == str(round(along, 1))
    assert shown[2] == "Alpha to Gamma"
    assert shown[3:8] == ["10 10", "10 10.5", "10 10.75", "11 10.75", "11 10.5"]
    assert shown[8].startswith("about ") and shown[8].endswith(" km by test roads")


def test_no_road_between_is_explained(tmp_path, sample):
    lines = run('show the route from the place "Alpha" to the place "Island"\n', tmp_path, ok=False)
    assert any("No road in the map data joins Alpha and Island" in line and "'the distance from' gives that" in line
               for line in lines)


def test_routes_need_the_map_data(tmp_path, no_data):
    from alankar.bridges.maps import MapDataMissing
    source = 'show the route from the place "Alpha" to the place "Beta"\n'
    (tmp_path / "p.alk").write_text(source, encoding="utf-8")
    with pytest.raises(MapDataMissing, match="alankar install maps"):
        build(source, tmp_path / "p.exe", path=tmp_path / "p.alk")


# --- GPX and GeoJSON ---------------------------------------------------------------------------------------------

GPX = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="someone else" xmlns="http://www.topografix.com/GPX/1/1">
  <wpt lat="51.5" lon="-0.12"><name>Home &amp; garden</name></wpt>
  <wpt lat='48.85' lon='2.35'><ele>35</ele><name>Paris</name></wpt>
  <trk><name>A walk</name><trkseg>
    <trkpt lat="51.0" lon="0.0"><ele>10</ele></trkpt>
    <trkpt lat="51.0" lon="0.1"/>
    <trkpt lat="51.1" lon="0.1"></trkpt>
  </trkseg></trk>
</gpx>
"""

GEOJSON = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"name": "Tower \"one\""}, "geometry": {"type": "Point", "coordinates": [2.29, 48.86]}},
    {"type": "Feature", "properties": {}, "geometry": {"type": "LineString",
                                                        "coordinates": [[0, 0], [0, 1], [1, 1, 50]]}},
]}


def test_gpx_and_geojson_files_are_read(tmp_path, no_data):
    (tmp_path / "walk.gpx").write_text(GPX, encoding="utf-8")
    (tmp_path / "things.geojson").write_text(json.dumps(GEOJSON), encoding="utf-8")
    shown = run('stops is the places in "walk.gpx"\n'
                'show the length of stops\n'
                'first is item 1 of stops\n'
                'second is item 2 of stops\n'
                'show first\'s name joined with " " joined with second\'s height\n'
                'walk is the route in "walk.gpx"\n'
                'show walk\'s description\n'
                'show the length of walk\'s points\n'
                'show walk\'s kilometres rounded to 3 decimal places\n'
                'things is the places in "things.geojson"\n'
                'show the length of things\n'
                'first is item 1 of things\n'
                'show first\'s name\n'
                'line is the route in "things.geojson"\n'
                'show the length of line\'s points\n', tmp_path)
    assert shown[0] == "2"
    assert shown[1] == "Home & garden 35"
    assert shown[2].startswith("about ") and shown[2].endswith(" km along the track")
    assert shown[3] == "3"
    track = vincenty_metres(51.0, 0.0, 51.0, 0.1) + vincenty_metres(51.0, 0.1, 51.1, 0.1)
    assert shown[4] == f"{track / 1000:.3f}"
    assert shown[5] == "1"
    assert shown[6] == 'Tower "one"'
    assert shown[7] == "3"


def test_routes_and_places_are_saved_and_read_back(tmp_path, sample):
    shown = run('trip is the route from the place "Alpha" to the place "Gamma"\n'
                'save trip to "trip.gpx"\n'
                'save trip to "trip.geojson"\n'
                'back is the route in "trip.gpx"\n'
                'show the length of back\'s points\n'
                'show back\'s kilometres rounded to 3 decimal places\n'
                'again is the route in "trip.geojson"\n'
                'show again\'s kilometres rounded to 3 decimal places\n'
                'stops is a list of the place "Alpha", the place "Beta", a place "<Odd> & \'name\'" at latitude 1 '
                'and longitude 2\n'
                'save stops to "stops.gpx"\n'
                'save stops to "stops.geojson"\n'
                'save the place "Beta" to "beta.gpx"\n'
                'read is the places in "stops.gpx"\n'
                'odd is item 3 of read\n'
                'show odd\'s name\n'
                'read is the places in "stops.geojson"\n'
                'odd is item 3 of read\n'
                'show odd\'s name joined with " " joined with odd\'s longitude\n'
                'show the length of the places in "beta.gpx"\n'
                'show trip\'s kilometres rounded to 3 decimal places\n', tmp_path)
    assert shown[0] == "5"
    assert shown[1] == shown[2] == shown[6]
    assert shown[3] == "<Odd> & 'name'"
    assert shown[4] == "<Odd> & 'name' 2"
    assert shown[5] == "1"
    gpx = (tmp_path / "trip.gpx").read_text(encoding="utf-8")
    assert gpx.startswith('<?xml version="1.0" encoding="UTF-8"?>') and "<trkpt" in gpx and "creator=" in gpx
    geo = json.loads((tmp_path / "trip.geojson").read_text(encoding="utf-8"))
    line = [f for f in geo["features"] if f["geometry"]["type"] == "LineString"][0]
    assert line["geometry"]["coordinates"][0][:2] == [10, 10]  # (longitude first, as GeoJSON has it)
    assert "&lt;Odd&gt; &amp; 'name'" in (tmp_path / "stops.gpx").read_text(encoding="utf-8")
    json.loads((tmp_path / "stops.geojson").read_text(encoding="utf-8"))


def test_a_file_that_is_not_gpx_is_explained(tmp_path, no_data):
    (tmp_path / "bad.gpx").write_text("hello", encoding="utf-8")
    (tmp_path / "empty.gpx").write_text('<gpx version="1.1"></gpx>', encoding="utf-8")
    lines = run('show the places in "missing.gpx"\n', tmp_path, ok=False)
    assert any('"missing.gpx"' in line for line in lines)
    lines = run('show the route in "empty.gpx"\n', tmp_path, name="empty", ok=False)
    assert any("no track" in line.lower() or "no route" in line.lower() for line in lines)


# --- maps --------------------------------------------------------------------------------------------------------

def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_a_picture_of_the_map(tmp_path, sample):
    run('trip is the route from the place "Alpha" to the place "Gamma"\n'
        'save trip to "trip.png"\n'
        'save the place "Beta" to "beta.png"\n'
        'save a list of the place "Alpha", the place "Delta" to "both.png"\n', tmp_path)
    for name in ("trip.png", "beta.png", "both.png"):
        assert png_size(tmp_path / name) == (1200, 800)
        assert (tmp_path / name).stat().st_size > 5000


def png_pixels(path: Path) -> tuple[int, int, list[tuple[int, int, int]]]:
    """A PNG's width, height and pixels (red, green, blue), read here (8 bits a colour, RGB or RGBA)."""
    data = path.read_bytes()
    width, height, depth, kind = struct.unpack(">IIBB", data[16:26])
    assert depth == 8 and kind in (2, 6), (depth, kind)
    at, packed = 8, b""
    while at < len(data):
        length, name = struct.unpack(">I4s", data[at:at + 8])
        if name == b"IDAT":
            packed += data[at + 8:at + 8 + length]
        at += 12 + length
    raw, size = zlib.decompress(packed), 3 if kind == 2 else 4
    stride, rows, previous = width * size, [], bytearray(width * size)
    for y in range(height):
        kind_of_filter, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - size] if i >= size else 0
            b, c = previous[i], previous[i - size] if i >= size else 0
            if kind_of_filter == 1:
                line[i] = (line[i] + a) & 255
            elif kind_of_filter == 2:
                line[i] = (line[i] + b) & 255
            elif kind_of_filter == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind_of_filter == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line))
        previous = line
    return width, height, [tuple(row[x * size:x * size + 3]) for row in rows for x in range(width)]


def test_the_picture_shows_the_map(tmp_path, sample):
    """What is in the picture, as Windows draws it: the land (the sample's covers the route's view) with the route in
    red on it, and the sea round the land when the view is wider. (Each colour's share is checked only roughly: the
    fonts differ from one computer to another, and edges are smoothed differently on Windows and Linux.)"""
    run('trip is the route from the place "Alpha" to the place "Gamma"\nsave trip to "trip.png"\n'
        'save a list of the place "Alpha", the place "Island" to "wide.png"\n', tmp_path)
    land, sea, route = (242, 239, 233), (170, 211, 223), (200, 40, 50)
    for name, wanted in (("trip.png", {land: 0.3, route: 0.0005}), ("wide.png", {sea: 0.1, land: 0.01})):
        width, height, pixels = png_pixels(tmp_path / name)
        assert (width, height) == (1200, 800)
        count = {}
        for pixel in pixels:
            count[pixel] = count.get(pixel, 0) + 1
        for colour, share in wanted.items():
            assert count.get(colour, 0) > share * len(pixels), (name, colour, count.get(colour, 0))


def test_a_map_without_the_map_data_is_still_drawn(tmp_path, no_data):
    run('home is a place "Home" at latitude 51.5 and longitude minus 0.12\n'
        'save home to "home.png"\n', tmp_path)
    assert png_size(tmp_path / "home.png") == (1200, 800)


def test_the_map_window(tmp_path, sample):
    if sys.platform.startswith("linux"):  # (GTK 4's window, driven through AT-SPI)
        from window_driver_linux import ready, start
        if why := ready():
            pytest.skip(f"Windows can't be tested here: {why}")
    else:
        from window_driver import start
    source = ('trip is the route from the place "Alpha" to the place "Gamma"\n'
              'show trip in a window\n'
              'show "closed"\n')
    (tmp_path / "w.alk").write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "w.exe", path=tmp_path / "w.alk").exe
    window = start(exe, cwd=tmp_path)
    assert window.title == "Map: Alpha to Gamma"
    window.resize(700, 500)
    window.settle()
    done = window.close()
    assert done.returncode == 0
    assert done.stdout.decode("utf-8").split() == ["closed"]


# --- mistakes ----------------------------------------------------------------------------------------------------

def test_mistakes_are_explained():
    assert "A latitude is from -90 to 90, not 95" in problem('p is a place "x" at latitude 95 and longitude 0\n')
    assert "A longitude is from -180 to 180" in problem('p is a place "x" at latitude 5 and longitude 200\n')
    assert "'the distance from ... to' needs a place here, but '5' is a whole number" in problem(
        'a is a place "a" at latitude 1 and longitude 2\nshow the distance from a to 5\n')
    assert "'the route from ... to' needs a place here" in problem('show the route from "Paris" to "Berlin"\n')
    assert "doesn't end with .gpx or .geojson" in problem('show the places in "walk.txt"\n')
    assert "ends with none of them" in problem('p is a place "x" at latitude 1 and longitude 2\n'
                                               'save p to "p.txt"\n')


def test_the_other_pillars_sentences_still_work():
    # (no name: the science pillar's place; numbers after 'from': the healthcare pillar's distance)
    assert not analyse('p is a place at latitude 1 and longitude 2\nshow p\'s latitude\n').problems


def test_only_for_windows_for_now():
    from alankar.compiler import check_source, translate
    from alankar.errors import AlankarError
    with pytest.raises(AlankarError, match="Places, routes and maps can only be used in a program built for Windows"):
        translate(check_source('p is a place "x" at latitude 1 and longitude 2\nshow the distance from p to p\n'),
                  target="web")


# --- the trip planner --------------------------------------------------------------------------------------------

def test_the_trip_planner(tmp_path, sample):
    source = (EXAMPLES / "trip_planner" / "trip_planner.alk").read_text(encoding="utf-8")
    shown = run(source, tmp_path, name="trip_planner", arguments=["Alpha", "Gamma", "trip.png"])
    assert shown[0] == "From Alpha to Gamma:"
    assert any(line.strip().startswith("by road: about ") and line.endswith("km by test roads") for line in shown)
    assert any("as the crow flies" in line for line in shown)
    assert png_size(tmp_path / "trip.png") == (1200, 800)
    shown = run(source, tmp_path, name="trip_planner2", arguments=["Alpha", "Atlantis"], ok=True)
    assert any("Atlantis" in line for line in shown)
