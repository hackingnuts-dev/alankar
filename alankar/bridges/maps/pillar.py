"""The maps and location pillar's kinds of value and operations, and the bridge function each becomes (maps.c).

    a place "Home" at latitude 51.5 and longitude -0.12       a place, with its name
        (without a name, 'a place at latitude ... and longitude ...' is the science pillar's: the same kind)
    the place "Paris"                       the town or city in the map data ("Paris, France" to choose)  a place
    the distance from a to b                kilometres over the globe ('... in miles' for miles)            a decimal
    the route from a to b                   by road: start, end, kilometres, description ("about 420 km by
                                            major roads"), points (places along it)                          a route
    the places in "walk.gpx"                every point in a GPX or GeoJSON file                    a list of places
    the route in "walk.gpx"                 its track (or route, or line), with its length along it          a route

and the sentences (each the general one, given a place, a list of places or a route):

    show trip in a window                   a map of it, in a window (drag to move, the wheel to come closer,
                                            R for all of it again); the program waits until it is closed (on
                                            Linux: GTK 4's window, drawn by cairo)
    save trip to "trip.gpx"                 a GPX file, a GeoJSON file (.geojson) or a picture of the map (.png)

Finding a place by name and finding a route use the map data ('alankar install maps'), which the program carries
next to it; nothing here uses the network, and no place is ever sent anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, RecordKind
from ..science.pillar import PLACE

NUMBER = "number"  # takes: a whole or decimal number (given to the bridge as a decimal)
PLACES = ListKind(PLACE)
ROUTE = RecordKind("route", (("start", PLACE), ("end", PLACE), ("kilometres", Kind.DECIMAL),
                             ("description", Kind.TEXT), ("points", PLACES)))
RECORDS = (PLACE, ROUTE)


@dataclass(frozen=True)
class Operation:
    symbol: str
    takes: tuple
    gives: object
    words: str


OPERATIONS = {
    "place": Operation("alk_map_place", (Kind.TEXT, NUMBER, NUMBER), PLACE, "a place ... at latitude"),
    "find": Operation("alk_map_find", (Kind.TEXT,), PLACE, "the place"),
    "distance": Operation("alk_map_distance", (PLACE, PLACE, NUMBER), Kind.DECIMAL, "the distance from ... to"),
    "route": Operation("alk_map_route", (PLACE, PLACE), ROUTE, "the route from ... to"),
    "places in": Operation("alk_map_read_places", (Kind.TEXT,), PLACES, "the places in"),
    "route in": Operation("alk_map_read_route", (Kind.TEXT,), ROUTE, "the route in"),
    # (the sentences: one for each kind of value, chosen by the checker)
    "save route": Operation("alk_map_save_route", (ROUTE, Kind.TEXT), None, "save ... to"),
    "save places": Operation("alk_map_save_places", (PLACES, Kind.TEXT), None, "save ... to"),
    "save place": Operation("alk_map_save_place", (PLACE, Kind.TEXT), None, "save ... to"),
    "view route": Operation("alk_map_show_route", (ROUTE,), None, "show ... in a window"),
    "view places": Operation("alk_map_show_places", (PLACES,), None, "show ... in a window"),
    "view place": Operation("alk_map_show_place", (PLACE,), None, "show ... in a window"),
}

KINDS = {ROUTE: "route", PLACES: "places", PLACE: "place"}  # which save and view each kind of value has
NEEDS_DATA = ("find", "route")
SAVE_ENDINGS = (".gpx", ".geojson", ".json", ".png")


def map_nodes(sentences):
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, DesignStep, MapValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, MapValue) or (isinstance(node, (AiStep, DesignStep)) and node.op in ("map save",
                                                                                                    "map view")):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from map_nodes(sentence.body)


def uses_maps(sentences) -> bool:
    return next(map_nodes(sentences), None) is not None


def needs_data(sentences) -> bool:
    """Does the program find places by name or routes by road (so it can't work without the map data)?"""
    from ...reader.tree import MapValue
    return any(isinstance(n, MapValue) and n.op in NEEDS_DATA for n in map_nodes(sentences))


def draws(sentences) -> bool:
    """Does the program save a map as a picture (.png, or a name only known when it runs)? On Linux that needs cairo."""
    from ...reader.tree import AiStep, TextLiteral
    for node in map_nodes(sentences):
        if isinstance(node, AiStep) and node.op == "map save":
            name = node.values[1] if len(node.values) > 1 else None
            if not (isinstance(name, TextLiteral) and not name.value.lower().endswith(".png")):
                return True
    return False


def shows(sentences) -> bool:
    """Does the program show a map in a window? On Linux that needs GTK 4."""
    from ...reader.tree import DesignStep
    return any(isinstance(node, DesignStep) and node.op == "map view" for node in map_nodes(sentences))
