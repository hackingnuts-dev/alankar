"""Checking the maps and location pillar's values (alankar/bridges/maps/pillar.py): each is given values of the kinds
its operation takes. 'show trip in a window' (read as the design pillar's) and 'save trip to "trip.gpx"' (read as the
AI pillar's) are this pillar's when given a place, a list of places or a route; a file name written out must end
with .gpx, .geojson or .png."""

from __future__ import annotations

from ..bridges.maps.pillar import KINDS, NUMBER, OPERATIONS, PLACE, PLACES, ROUTE, SAVE_ENDINGS
from ..errors import AlankarError
from ..kinds import Kind
from .signals import NUMBERS, not_exact

_HOW = {PLACE: "Make one first: 'home is a place \"Home\" at latitude 51.5 and longitude minus 0.12' or 'paris is "
               "the place \"Paris\"'.",
        ROUTE: "Make one first: 'trip is the route from a to b' or 'walk is the route in \"walk.gpx\"'.",
        PLACES: "Make one first: 'stops is a list of a, b, c' (places) or 'stops is the places in \"walk.gpx\"'."}


def _a(kind) -> str:
    from .checker import a
    return "a number" if kind is NUMBER else "a list of places" if kind == PLACES else a(kind)


def check_values(checker, op: str, values: list, line, span) -> None:
    operation = OPERATIONS[op]
    not_exact(checker, line, span, operation.words)
    for value, wanted in zip(values, operation.takes):
        given = checker.kind_of(value)
        if given in NUMBERS if wanted is NUMBER else given == wanted:
            continue
        written = line.text_at(value.span) if value.span else "this"
        raise AlankarError(f"'{operation.words}' needs {_a(wanted)} here, but '{written}' is {_a(given)}.", at=line,
                           why=_HOW.get(wanted, ""), fix="Give it a value of that kind.", span=value.span)


def kind_of_value(checker, expr):
    from ..reader.tree import NumberLiteral, TextLiteral
    check_values(checker, expr.op, expr.values, expr.line, expr.span)
    if expr.op == "place":
        for value, what, top in ((expr.values[1], "latitude", 90), (expr.values[2], "longitude", 180)):
            if isinstance(value, NumberLiteral) and abs(float(value.value)) > top:
                raise AlankarError(f"A {what} is from -{top} to {top}, not {value.value}.", at=expr.line,
                                   why="Latitudes go from -90 (the South Pole) to 90 (the North Pole); longitudes "
                                       "from -180 to 180, west of Greenwich is minus.", span=value.span)
    if expr.op in ("places in", "route in"):
        name = expr.values[0]
        if isinstance(name, TextLiteral) and not name.value.lower().endswith((".gpx", ".geojson", ".json")):
            raise AlankarError(f"Places and routes are read from GPX or GeoJSON files, but \"{name.value}\" doesn't "
                               f"end with .gpx or .geojson.", at=expr.line, fix="Give a .gpx or .geojson file.",
                               span=name.span)
    return OPERATIONS[expr.op].gives


def _kind(checker, expr):
    try:
        return checker.kind_of(expr)
    except AlankarError:
        return None


def viewed(checker, step) -> bool:
    """'show trip in a window' is read as the design pillar's; with a place, places or a route it is this pillar's."""
    if step.op not in ("view", "map view"):
        return False
    which = KINDS.get(_kind(checker, step.values[0]))
    if which is None:
        return False
    step.op = "map view"
    step.map_op = f"view {which}"
    check_values(checker, step.map_op, step.values, step.line, None)
    return True


def saved(checker, step) -> bool:
    """'save trip to "trip.gpx"' is read as the AI pillar's 'save'; with a place, places or a route it is this
    pillar's."""
    from ..reader.tree import TextLiteral
    if step.op not in ("save", "map save") or len(step.values) < 2:
        return False
    which = KINDS.get(_kind(checker, step.values[0]))
    if which is None:
        return False
    step.op = "map save"
    step.map_op = f"save {which}"
    check_values(checker, step.map_op, step.values, step.line, None)
    name = step.values[1]
    if isinstance(name, TextLiteral) and not name.value.lower().endswith(SAVE_ENDINGS):
        raise AlankarError(f"A {'route' if which == 'route' else 'place'} is saved as GPX (.gpx), GeoJSON (.geojson) "
                           f"or a picture of the map (.png), but \"{name.value}\" ends with none of them.",
                           at=step.line, why="GPX is what GPS devices and walking apps read; GeoJSON is what web "
                                             "maps and GIS programs read.",
                           fix="End the name with .gpx, .geojson or .png.", span=name.span)
    return True
