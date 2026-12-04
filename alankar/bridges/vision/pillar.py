"""The images and vision pillar's kinds of value and operations, and the bridge function each becomes.

    a picture from "photo.jpg"                 PNG, JPEG, BMP, GIF, TGA, PSD or HDR (a phone's JPEG turned upright)
    photo resized to 640 by 480                photo scaled to 50 percent
    photo cropped from 10, 20 to 200, 150      pixels from 1, 1 at the top left; both corners kept
    photo rotated 90 degrees clockwise         (or anticlockwise; any angle)
    photo flipped                              (left to right), photo flipped upside down
    photo in grey                              photo in sepia
    photo blurred                              photo blurred by 5 (pixels)
    photo sharpened                            the edges in photo
    photo brightened by 20 percent             photo darkened by 20 percent
    the faces in photo                         where each face is, and how sure: x, y, width, height, confidence
    photo with the faces blurred               photo with boxes around the faces (or the things)
    the things in photo                        each thing's name (80 everyday kinds), where it is, and how sure
    the text in photo                          what it says (English letters, digits and punctuation)

and the sentence 'save photo to "small.jpg"' (PNG, JPEG or BMP, by its ending: the AI pillar's 'save' words).

Faces are only ever found and counted. Nothing in Alankar recognises who a person is, and no sentence will: a face
gives only where it is and how sure the model is that it is a face.

A picture is a record (width, height, the file it was read from, and its pixels, which the program holds but can't
look inside). Each operation is one call into the bridge: vision_bridge.c for pictures (stb_image, from raylib's
source), vision_models.c for the trained models (ONNX Runtime; 'alankar install vision').
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, OutsideKind, RecordKind
from ..outside import register_text

PICTURE_PIXELS = OutsideKind("picture pixels", "a picture's pixels")
PICTURE = RecordKind("picture", (("width", Kind.WHOLE), ("height", Kind.WHOLE), ("file", Kind.TEXT),
                                 ("pixels", PICTURE_PIXELS)))
FACE = RecordKind("face", (("x", Kind.WHOLE), ("y", Kind.WHOLE), ("width", Kind.WHOLE), ("height", Kind.WHOLE),
                           ("confidence", Kind.DECIMAL)))
THING = RecordKind("thing", (("name", Kind.TEXT), ("x", Kind.WHOLE), ("y", Kind.WHOLE), ("width", Kind.WHOLE),
                             ("height", Kind.WHOLE), ("confidence", Kind.DECIMAL)))
RECORDS = (PICTURE, FACE, THING)

register_text("picture pixels", "alk_vis_pixels_text")

NUMBER = "number"      # takes: a whole or decimal number (given to the bridge as a decimal)


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # what each value must be: a kind, or NUMBER
    gives: object        # the kind of its answer (None: it gives nothing back)
    words: str           # how it is written, for messages
    model: bool = False  # uses a trained model (vision_models.c, ONNX Runtime)


OPERATIONS = {
    "load": Operation("alk_vis_load", (Kind.TEXT,), PICTURE, "a picture from"),
    "resize": Operation("alk_vis_resize", (PICTURE, Kind.WHOLE, Kind.WHOLE), PICTURE, "... resized to ... by ..."),
    "scale": Operation("alk_vis_scale", (PICTURE, NUMBER), PICTURE, "... scaled to ... percent"),
    "crop": Operation("alk_vis_crop", (PICTURE, Kind.WHOLE, Kind.WHOLE, Kind.WHOLE, Kind.WHOLE), PICTURE,
                      "... cropped from ... to ..."),
    "rotate": Operation("alk_vis_rotate", (PICTURE, NUMBER), PICTURE, "... rotated ... degrees"),
    "flip": Operation("alk_vis_flip", (PICTURE,), PICTURE, "... flipped"),
    "flip upside down": Operation("alk_vis_flip_upside_down", (PICTURE,), PICTURE, "... flipped upside down"),
    "grey": Operation("alk_vis_grey", (PICTURE,), PICTURE, "... in grey"),
    "sepia": Operation("alk_vis_sepia", (PICTURE,), PICTURE, "... in sepia"),
    "blur": Operation("alk_vis_blur", (PICTURE, NUMBER), PICTURE, "... blurred by"),
    "sharpen": Operation("alk_vis_sharpen", (PICTURE,), PICTURE, "... sharpened"),
    "brighten": Operation("alk_vis_brighten", (PICTURE, NUMBER), PICTURE, "... brightened by ... percent"),
    "edges": Operation("alk_vis_edges", (PICTURE,), PICTURE, "the edges in"),
    "faces": Operation("alk_vis_faces", (PICTURE,), ListKind(FACE), "the faces in", model=True),
    "faces blurred": Operation("alk_vis_faces_blurred", (PICTURE,), PICTURE, "... with the faces blurred",
                               model=True),
    "boxes": Operation("alk_vis_boxes", (PICTURE, Kind.TEXT), PICTURE, "... with boxes around the ...", model=True),
    "things": Operation("alk_vis_things", (PICTURE,), ListKind(THING), "the things in", model=True),
    "text": Operation("alk_vis_text", (PICTURE,), Kind.TEXT, "the text in", model=True),
    # (the sentence)
    "save": Operation("alk_vis_save", (PICTURE, Kind.TEXT), None, "save ... to"),
}

SAVED_AS = (".png", ".jpg", ".jpeg", ".bmp")


def vision_nodes(sentences):
    """Every node of the pillar's in these steps (and in taught sentences)."""
    from ...checker.checker import _every_node
    from ...reader.tree import AiStep, Teach, VisionValue
    for node in _every_node(sentences):
        if isinstance(node, VisionValue) or (isinstance(node, AiStep) and node.op == "picture save"):
            yield node
    for sentence in sentences:
        if isinstance(sentence, Teach):
            yield from vision_nodes(sentence.body)


def first_vision_line(sentences):
    return next((node.line for node in vision_nodes(sentences)), None)


def uses_vision(sentences) -> bool:
    return first_vision_line(sentences) is not None


def uses_models(sentences) -> bool:
    """Does the program find faces, things or text (so it needs the trained models and ONNX Runtime)?"""
    from ...reader.tree import VisionValue
    return any(isinstance(node, VisionValue) and OPERATIONS[node.op].model for node in vision_nodes(sentences))
