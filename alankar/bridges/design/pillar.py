"""The design and 3D pillar's kinds of value and operations, and the bridge function each becomes.

    a box 10 by 20 by 5 millimetres             a cylinder of radius 3 and height 10 millimetres
    a sphere of radius 5 millimetres            a cone of radius 5 and height 10 millimetres
    the volume of part, the surface area of part, the width / depth / height of part
    plate plus post, plate minus peg, the overlap of a and b
    cut a hole of radius 3 through the top of plate (at 5, 10)     cut peg from plate      join post to plate
    round the edges of plate by 1 millimetre                         bevel the top edges of plate by 0.5
    part moved up by 5 (down, left, right, forwards, backwards), part moved by 1, 2, 3
    part rotated by 90 degrees around the z axis, part scaled by 2
    peg repeated 4 times 10 apart along x, spoke repeated 6 times around the z axis
    move part up by 5, move part by 1, 2, 3, rotate part by 90 degrees around the z axis, scale part by 2
    save part as "part.stl" (.3mf, .step)       a shape from "part.step"       show part in a window
    a NACA 2412 aerofoil with a chord of 150 millimetres          root extruded by 300      a loft from root to tip
    the print check of part, the print check of the file "part.stl"

Lengths are millimetres unless a unit says otherwise ('2 centimetres', '1 inch'). A shape stands on the ground
(z from 0 up), centred on x = 0, y = 0. Each operation is one call into the bridge (design_bridge.cpp, built into
alankar_design.dll), with the shape of a bridge call, as the AI and science pillars' are, so the checker, the
translator and the back end each need one rule for all of them.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, OutsideKind, RecordKind
from ..outside import register_text

SHAPE = OutsideKind("shape", "a shape")
PRINT_CHECK = RecordKind("print check", (("watertight", Kind.YES_NO), ("ready", Kind.YES_NO), ("problems", Kind.TEXT),
                                         ("triangles", Kind.WHOLE), ("volume", Kind.DECIMAL), ("width", Kind.DECIMAL),
                                         ("depth", Kind.DECIMAL), ("height", Kind.DECIMAL)))
RECORDS = (PRINT_CHECK,)

register_text("shape", "alk_dsg_text")

NUMBER = "number"     # takes: a whole or decimal number (given to the bridge as a decimal)

# Lengths written with a unit are made millimetres as they are read: how many millimetres each unit is.
UNITS = {"millimetre": 1.0, "millimetres": 1.0, "millimeter": 1.0, "millimeters": 1.0, "mm": 1.0,
         "centimetre": 10.0, "centimetres": 10.0, "centimeter": 10.0, "centimeters": 10.0, "cm": 10.0,
         "metre": 1000.0, "metres": 1000.0, "meter": 1000.0, "meters": 1000.0,
         "inch": 25.4, "inches": 25.4}


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # what each value must be: a kind, or NUMBER
    gives: object        # the kind of its answer (None: it gives nothing back)
    words: str           # how it is written, for messages


OPERATIONS = {
    "box": Operation("alk_dsg_box", (NUMBER, NUMBER, NUMBER), SHAPE, "a box"),
    "cylinder": Operation("alk_dsg_cylinder", (NUMBER, NUMBER), SHAPE, "a cylinder"),
    "sphere": Operation("alk_dsg_sphere", (NUMBER,), SHAPE, "a sphere"),
    "cone": Operation("alk_dsg_cone", (NUMBER, NUMBER, NUMBER), SHAPE, "a cone"),
    "combine": Operation("alk_dsg_combine", (SHAPE, SHAPE, Kind.WHOLE), SHAPE, "joining or cutting"),
    "hole": Operation("alk_dsg_hole", (SHAPE, NUMBER, NUMBER, Kind.WHOLE, Kind.WHOLE, NUMBER, NUMBER), SHAPE,
                      "cut a hole"),
    "round": Operation("alk_dsg_round", (SHAPE, NUMBER, Kind.WHOLE, Kind.WHOLE), SHAPE, "round the edges"),
    "move": Operation("alk_dsg_move", (SHAPE, NUMBER, NUMBER, NUMBER), SHAPE, "moved"),
    "rotate": Operation("alk_dsg_rotate", (SHAPE, NUMBER, Kind.WHOLE), SHAPE, "rotated"),
    "scale": Operation("alk_dsg_scale", (SHAPE, NUMBER), SHAPE, "scaled"),
    "repeat": Operation("alk_dsg_repeat", (SHAPE, Kind.WHOLE, NUMBER, Kind.WHOLE), SHAPE, "repeated"),
    "repeat around": Operation("alk_dsg_repeat_around", (SHAPE, Kind.WHOLE, Kind.WHOLE), SHAPE, "repeated"),
    "save": Operation("alk_dsg_save", (SHAPE, Kind.TEXT), None, "save"),
    "load": Operation("alk_dsg_load", (Kind.TEXT,), SHAPE, "a shape from"),
    "check": Operation("alk_dsg_check", (SHAPE,), PRINT_CHECK, "the print check of"),
    "check file": Operation("alk_dsg_check_file", (Kind.TEXT,), PRINT_CHECK, "the print check of the file"),
    "aerofoil": Operation("alk_dsg_aerofoil", (Kind.WHOLE, NUMBER), SHAPE, "a NACA aerofoil"),
    "extrude": Operation("alk_dsg_extrude", (SHAPE, NUMBER), SHAPE, "extruded"),
    "loft": Operation("alk_dsg_loft", (SHAPE, SHAPE), SHAPE, "a loft"),
    "view": Operation("alk_dsg_view", (SHAPE, Kind.TEXT), None, "show ... in a window"),
    "measure": Operation("alk_dsg_measure", (SHAPE, Kind.WHOLE), Kind.DECIMAL, "the volume of"),
}

# plate plus post, plate minus peg: the bridge's number for each
COMBINE = {"plus": 0, "minus": 1}

# 'the volume of part', ...: the bridge's number for each, and how it is written
MEASURES = {"volume": (0, "the volume of"), "surface area": (1, "the surface area of"), "width": (2, "the width of"),
            "depth": (3, "the depth of"), "height": (4, "the height of")}


def first_design_line(sentences):
    """The first line that uses the pillar (in taught sentences too), or None."""
    from ...checker.checker import _every_node
    from ...reader.tree import DesignStep, DesignValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, DesignValue) or (isinstance(node, DesignStep) and node.op not in ("health view",
                                                                                               "map view")):
            return node.line  # ('show ecg in a window' is the healthcare pillar's, 'show trip in a window' maps')
    for sentence in sentences:
        if isinstance(sentence, Teach) and (line := first_design_line(sentence.body)) is not None:
            return line
    return None


def uses_design(sentences) -> bool:
    return first_design_line(sentences) is not None


def shows_a_window(sentences) -> bool:
    """Does the program show a shape in a window ('show part in a window')?"""
    from ...checker.checker import _every_node
    from ...reader.tree import DesignStep, Teach
    for node in _every_node(sentences):
        if isinstance(node, DesignStep) and node.op == "view":
            return True
    return any(isinstance(s, Teach) and shows_a_window(s.body) for s in sentences)
