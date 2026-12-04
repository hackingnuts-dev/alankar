"""The map data the maps pillar's bridge reads (maps.c), and making it.

A map-data folder holds:

    about.txt     what the data is: 'name = ...', 'roads = major roads' (said in every route's description: "about
                  420 km by major roads"), 'credit = ...' (drawn on every map)
    places.txt    towns and cities, one a line: name, name in plain letters, country, country code, latitude,
                  longitude, population (separated by tabs)
    roads.bin     the road network: points where roads meet or end, the roads between them with their lengths, and
                  the points along each road
    shapes.bin    what is drawn under a map: land, lakes and country borders, as rings of points
    LICENCE.txt   where it comes from and its licence

'alankar install maps' makes one from Natural Earth (public domain; alankar/toolchain/maps.toml pins the files). The
tests make a small one of their own with the same writers. A more detailed source (an OpenStreetMap extract of a
region, say) would be written in the same form, with its own 'roads =' and 'credit =', and no program would need to
change.

Shapefiles (.shp with its .dbf) are read here, by Alankar's own code: nothing else is needed.
"""

from __future__ import annotations

import math
import struct
from collections import defaultdict
from pathlib import Path

EARTH_KM = 6371.0088
SNAP_KM = 2.0  # a road that ends this close to another road is joined to it (Natural Earth's lines don't always
#                quite meet)


def great_circle_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(min(1.0, h)))


# --- writing -------------------------------------------------------------------------------------------------------

def write_about(folder: Path, name: str, roads: str, credit: str) -> None:
    (folder / "about.txt").write_text(f"name = {name}\nroads = {roads}\ncredit = {credit}\n", encoding="utf-8",
                                      newline="\n")


def _clean(text: str) -> str:
    return " ".join(str(text).replace("\t", " ").split())


def write_places(folder: Path, towns) -> int:
    """towns: (name, plain name, country, country code, latitude, longitude, population) each; the biggest first."""
    rows = sorted(towns, key=lambda t: -float(t[6] or 0))
    lines = ["# name\tplain name\tcountry\tcode\tlatitude\tlongitude\tpopulation"]
    for name, plain, country, code, lat, lon, population in rows:
        lines.append("\t".join((_clean(name), _clean(plain or name), _clean(country), _clean(code),
                                f"{float(lat):.6f}", f"{float(lon):.6f}", str(int(float(population or 0))))))
    (folder / "places.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(rows)


def _key(lat: float, lon: float) -> tuple[int, int]:
    return round(lat * 1e6), round(lon * 1e6)


def _crossing(p, q, r, s):
    """Where segment p-q crosses segment r-s (points as (latitude, longitude)), as the fractions along each, or
    None."""
    d1 = (q[0] - p[0], q[1] - p[1])
    d2 = (s[0] - r[0], s[1] - r[1])
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if den == 0:
        return None
    e = (r[0] - p[0], r[1] - p[1])
    t = (e[0] * d2[1] - e[1] * d2[0]) / den
    u = (e[0] * d1[1] - e[1] * d1[0]) / den
    if 0 < t < 1 and 0 < u < 1:
        return t, u
    return None


def _join_lines(lines: list) -> list:
    """The lines, with a point added to both wherever two of them cross, and wherever a line's end is within SNAP_KM
    of another line (the nearest point on it), so they meet there."""
    cell = 0.1  # degrees
    grid = defaultdict(list)  # cell: (line, segment)
    for n, line in enumerate(lines):
        for k in range(len(line) - 1):
            (a0, b0), (a1, b1) = line[k], line[k + 1]
            for gy in range(int(min(a0, a1) // cell), int(max(a0, a1) // cell) + 1):
                for gx in range(int(min(b0, b1) // cell), int(max(b0, b1) // cell) + 1):
                    grid[(gy, gx)].append((n, k))
    added = defaultdict(list)  # (line, segment): [(fraction, point)]
    checked = set()
    for members in grid.values():
        for i in range(len(members)):
            n, k = members[i]
            p, q = lines[n][k], lines[n][k + 1]
            for j in range(i + 1, len(members)):
                m, h = members[j]
                if m == n:
                    continue
                pair = (n, k, m, h) if (n, k) < (m, h) else (m, h, n, k)
                if pair in checked:
                    continue
                checked.add(pair)
                r, s = lines[m][h], lines[m][h + 1]
                if (found := _crossing(p, q, r, s)) is not None:
                    t, u = found
                    point = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
                    added[(n, k)].append((t, point))
                    added[(m, h)].append((u, point))
    # ends that stop short of (or just past) another line
    snap_degrees = SNAP_KM / 111.0
    for n, line in enumerate(lines):
        for end in (line[0], line[-1]):
            gy, gx = int(end[0] // cell), int(end[1] // cell)
            best = None
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for m, h in grid.get((gy + dy, gx + dx), ()):
                        if m == n:
                            continue
                        r, s = lines[m][h], lines[m][h + 1]
                        scale = math.cos(math.radians(end[0]))
                        vy, vx = s[0] - r[0], (s[1] - r[1]) * scale
                        wy, wx = end[0] - r[0], (end[1] - r[1]) * scale
                        length = vy * vy + vx * vx
                        t = 0.0 if length == 0 else max(0.0, min(1.0, (wy * vy + wx * vx) / length))
                        dist = math.hypot(wy - t * vy, wx - t * vx)
                        if dist < snap_degrees and (best is None or dist < best[0]):
                            best = (dist, m, h, t)
            if best is not None:
                _, m, h, t = best
                r, s = lines[m][h], lines[m][h + 1]
                if t <= 0.0:
                    point = r
                elif t >= 1.0:
                    point = s
                else:
                    point = (r[0] + t * (s[0] - r[0]), r[1] + t * (s[1] - r[1]))
                    added[(m, h)].append((t, point))
                added[("end", n, 0 if end is line[0] else 1)].append((0.0, point))
    joined = []
    for n, line in enumerate(lines):
        out = []
        start = added.get(("end", n, 0))
        if start and _key(*start[0][1]) != _key(*line[0]):
            out.append(start[0][1])  # (a short piece to the road it nearly meets)
        for k in range(len(line)):
            out.append(line[k])
            if k < len(line) - 1:
                out.extend(point for _, point in sorted(added.get((n, k), ())))
        finish = added.get(("end", n, 1))
        if finish and _key(*finish[0][1]) != _key(*line[-1]):
            out.append(finish[0][1])
        joined.append(out)
    return joined


def road_network(lines) -> tuple[list, list]:
    """Lines of (latitude, longitude) points, as a network: the points where roads meet or end (nodes), and the roads
    between them (edges: a, b, kilometres, points). Roads meet where they share a point, where they cross, and where
    one ends within SNAP_KM of another (Natural Earth's lines often stop just short)."""
    lines = [[(float(a), float(b)) for a, b in line] for line in lines if len(line) >= 2]
    lines = _join_lines(lines)
    seen = defaultdict(int)
    for line in lines:
        for point in {_key(*p) for p in line}:
            seen[point] += 1
    nodes, number = [], {}

    def node(p) -> int:
        k = _key(*p)
        if k not in number:
            number[k] = len(nodes)
            nodes.append(p)
        return number[k]

    edges = []
    for line in lines:
        start = 0
        for i in range(1, len(line)):
            if i == len(line) - 1 or seen[_key(*line[i])] > 1:
                piece = line[start:i + 1]
                km = sum(great_circle_km(*piece[k - 1], *piece[k]) for k in range(1, len(piece)))
                a, b = node(piece[0]), node(piece[-1])
                if a != b:
                    edges.append((a, b, km, piece))
                start = i
    return nodes, edges


def write_roads(folder: Path, lines) -> tuple[int, int]:
    """roads.bin from lines of (latitude, longitude) points; gives back how many nodes and roads it has."""
    nodes, edges = road_network(lines)
    points = []
    out = bytearray(b"ALKRD001")
    total_points = sum(len(e[3]) for e in edges)
    out += struct.pack("<iii", len(nodes), len(edges), total_points)
    for lat, lon in nodes:
        out += struct.pack("<dd", lat, lon)
    first = 0
    for a, b, km, piece in edges:
        out += struct.pack("<iidii", a, b, km, first, len(piece))
        first += len(piece)
        points.extend(piece)
    for lat, lon in points:
        out += struct.pack("<ff", lat, lon)
    (folder / "roads.bin").write_bytes(bytes(out))
    return len(nodes), len(edges)


LAND, LAKE, BORDER = 1, 2, 3


def write_shapes(folder: Path, rings) -> int:
    """shapes.bin from (kind, [(longitude, latitude), ...]) each: LAND and LAKE are filled, BORDER is a line."""
    rings = [(kind, ring) for kind, ring in rings if len(ring) >= 2]
    out = bytearray(b"ALKSH001") + struct.pack("<i", len(rings))
    for kind, ring in rings:
        out += struct.pack("<Bi", kind, len(ring))
        for lon, lat in ring:
            out += struct.pack("<ff", lon, lat)
    (folder / "shapes.bin").write_bytes(bytes(out))
    return len(rings)


# --- reading shapefiles --------------------------------------------------------------------------------------------

def read_shp(data: bytes) -> list[list[list[tuple[float, float]]]]:
    """A shapefile's shapes (polylines and polygons): each a list of parts, each a list of (x, y) points (x is the
    longitude, y the latitude). Other kinds of shape are given as no parts."""
    if len(data) < 100 or struct.unpack(">i", data[:4])[0] != 9994:
        raise ValueError("this isn't a shapefile (.shp)")
    shapes, at = [], 100
    while at + 8 <= len(data):
        _, words = struct.unpack(">ii", data[at:at + 8])
        body = data[at + 8:at + 8 + 2 * words]
        at += 8 + 2 * words
        kind = struct.unpack("<i", body[:4])[0] if len(body) >= 4 else 0
        if kind not in (3, 5, 13, 15, 23, 25):  # polyline or polygon (with Z or M, which are left out)
            shapes.append([])
            continue
        parts_count, points_count = struct.unpack("<ii", body[36:44])
        starts = list(struct.unpack(f"<{parts_count}i", body[44:44 + 4 * parts_count]))
        xy = struct.unpack(f"<{2 * points_count}d", body[44 + 4 * parts_count:44 + 4 * parts_count + 16 * points_count])
        points = list(zip(xy[0::2], xy[1::2]))
        starts.append(points_count)
        shapes.append([points[starts[i]:starts[i + 1]] for i in range(parts_count)])
    return shapes


def read_points(data: bytes) -> list[tuple[float, float] | None]:
    """A point shapefile's points: (x, y) each (None for a shape that isn't a point)."""
    if len(data) < 100 or struct.unpack(">i", data[:4])[0] != 9994:
        raise ValueError("this isn't a shapefile (.shp)")
    points, at = [], 100
    while at + 8 <= len(data):
        _, words = struct.unpack(">ii", data[at:at + 8])
        body = data[at + 8:at + 8 + 2 * words]
        at += 8 + 2 * words
        kind = struct.unpack("<i", body[:4])[0] if len(body) >= 4 else 0
        points.append(struct.unpack("<dd", body[4:20]) if kind in (1, 11, 21) else None)
    return points


def read_dbf(data: bytes, encoding: str = "utf-8") -> list[dict]:
    """A dBASE table's rows (a shapefile's .dbf), as dictionaries of text (numbers left as text)."""
    count, header, length = struct.unpack("<IHH", data[4:12])
    fields, at = [], 32
    while data[at] != 0x0D:
        name = data[at:at + 11].split(b"\0")[0].decode("ascii")
        fields.append((name, data[at + 16]))
        at += 32
    rows = []
    for r in range(count):
        record = data[header + r * length:header + (r + 1) * length]
        if not record or record[:1] == b"*":  # (deleted)
            continue
        row, offset = {}, 1
        for name, size in fields:
            row[name] = record[offset:offset + size].decode(encoding, "replace").strip()
            offset += size
        rows.append(row)
    return rows


# --- Natural Earth -------------------------------------------------------------------------------------------------

def from_natural_earth(zips: dict[str, Path], folder: Path, say=print) -> dict:
    """The map data, made from the pinned Natural Earth zips (each named by its layer: roads, places, countries,
    land, lakes). Gives back what it holds."""
    import zipfile

    def layer(name: str, suffix: str) -> bytes:
        with zipfile.ZipFile(zips[name]) as z:
            wanted = [n for n in z.namelist() if n.lower().endswith(suffix)]
            if len(wanted) != 1:
                raise ValueError(f"the {name} zip has no single {suffix} file")
            return z.read(wanted[0])

    folder.mkdir(parents=True, exist_ok=True)
    say("  Reading the towns and cities...")
    rows = read_dbf(layer("places", ".dbf"))
    points = read_points(layer("places", ".shp"))
    towns = []
    for row, xy in zip(rows, points):
        if xy is None:
            continue
        lat = float(row.get("latitude") or xy[1])
        lon = float(row.get("longitude") or xy[0])
        towns.append((row["name"], row.get("nameascii") or row["name"], row.get("adm0name", ""),
                      row.get("iso_a2", ""), lat, lon, row.get("pop_max") or 0))
    places = write_places(folder, towns)
    say("  Joining the roads into a network...")
    road_rows = read_dbf(layer("roads", ".dbf"))
    lines = []
    for row, shape in zip(road_rows, read_shp(layer("roads", ".shp"))):
        if "ferry" in (row.get("featurecla", "") + " " + row.get("type", "")).lower():
            continue  # (by road only)
        for part in shape:
            lines.append([(y, x) for x, y in part])
    nodes, roads = write_roads(folder, lines)
    say("  Drawing the land, lakes and borders...")
    rings = []
    for name, kind in (("land", LAND), ("lakes", LAKE), ("countries", BORDER)):
        for shape in read_shp(layer(name, ".shp")):
            rings += [(kind, part) for part in shape]
    shapes = write_shapes(folder, rings)
    write_about(folder, "Natural Earth", "major roads", "Made with Natural Earth")  # (versions: LICENCE.txt)
    return {"places": places, "nodes": nodes, "roads": roads, "shapes": shapes}
