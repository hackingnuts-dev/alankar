"""Alankar's built-in sounds and pictures, and placeholders for the ones a game names but doesn't have.

A game that names a sound or picture that isn't there still runs (it says so once, and carries on without it), and
a placeholder can be made for it: a short generated sound, or a simple shape, chosen from its name ("boom.wav" is
an explosion, "hero.png" a player). They are made here, by code, so no binary file is kept in the repository, and
each comes out byte for byte the same on every computer (tests pin each one's SHA-256). They are Alankar's own,
under Apache 2.0 like the rest of it.

    alankar assets                     the built-in sounds and pictures
    alankar assets make NAME [KIND]    make one (KIND: one from the list; left out, chosen from NAME)
    alankar assets missing PROGRAM     make a placeholder for each picture and sound PROGRAM names that isn't there
"""

from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

RATE = 22050   # sound samples a second: plenty for short game sounds, and small files

SOUND_ENDINGS = (".wav",)
PICTURE_ENDINGS = (".png", ".bmp")
# (what a game can use, but a placeholder can't be made as: an OGG or MP3 encoder, or JPEG and GIF, would be far
# more code for no gain; the placeholder is made as .wav or .png instead, and the program's line changed to it)
OTHER_SOUND_ENDINGS = (".ogg", ".mp3", ".xm", ".mod", ".flac", ".qoa")
OTHER_PICTURE_ENDINGS = (".jpg", ".jpeg", ".gif", ".tga", ".qoi", ".hdr", ".psd")


@dataclass(frozen=True)
class Asset:
    name: str          # its kind, which is also the name it is known by: "explosion"
    what: str          # "sound" or "picture"
    says: str          # what it is, in a few words
    words: tuple       # words in a file's name that choose it ("boom", "blast")


SOUNDS = (
    Asset("beep", "sound", "a short, clear beep", ("beep", "blip", "click", "select", "menu")),
    Asset("shot", "sound", "a quick shot, falling in pitch", ("shot", "shoot", "fire", "gun", "laser", "pew", "zap",
                                                              "bullet")),
    Asset("hit", "sound", "a short thud", ("hit", "hurt", "damage", "punch", "ouch", "thud")),
    Asset("explosion", "sound", "a rumbling explosion that fades", ("explo", "boom", "blast", "bomb", "die",
                                                                    "death", "crash")),
    Asset("jump", "sound", "a rising boing", ("jump", "hop", "bounce", "spring")),
    Asset("coin", "sound", "two bright notes, rising", ("coin", "pick", "collect", "item", "point", "score",
                                                        "bonus", "power", "win")),
)
PICTURES = (
    Asset("player", "picture", "a blue figure", ("player", "hero", "me", "man", "soldier", "ship", "char",
                                                 "person", "runner")),
    Asset("enemy", "picture", "a red figure with angry eyes", ("enemy", "foe", "bad", "monster", "alien",
                                                               "zombie", "ghost", "boss", "robot")),
    Asset("bullet", "picture", "a small yellow bolt", ("bullet", "shot", "laser", "missile", "arrow", "bolt")),
    Asset("tile", "picture", "a brown block with a grassy top", ("tile", "ground", "block", "brick", "wall",
                                                                 "platform", "floor", "grass", "ledge")),
    Asset("coin", "picture", "a gold coin", ("coin", "gem", "star", "pickup", "item", "money")),
    Asset("heart", "picture", "a red heart", ("heart", "life", "lives", "health")),
)


def placeholder_note(name: str) -> str:
    """How to make a placeholder for a missing file, for a warning's fix."""
    return f"make a placeholder: alankar assets make \"{name}\" (in Alankar Studio: Run > Create placeholders)."


def kind_for(name: str, what: str) -> Asset:
    """The built-in sound or picture a file's name suggests: its words, else the first ('beep', 'player')."""
    stem = Path(name).stem.lower()
    choices = SOUNDS if what == "sound" else PICTURES
    for asset in choices:
        if stem == asset.name or any(word in stem for word in asset.words):
            return asset
    return choices[0]


def what_file(name: str) -> str | None:
    """'sound' or 'picture' for a file's name, by its ending; None if it is neither."""
    ending = Path(name).suffix.lower()
    if ending in SOUND_ENDINGS + OTHER_SOUND_ENDINGS:
        return "sound"
    if ending in PICTURE_ENDINGS + OTHER_PICTURE_ENDINGS:
        return "picture"
    return None


def made_name(name: str) -> str:
    """The name a placeholder is made as: the same, unless its ending is one Alankar can't write (.ogg, .jpg),
    which becomes .wav or .png."""
    path = Path(name)
    ending = path.suffix.lower()
    if ending in OTHER_SOUND_ENDINGS:
        return str(path.with_suffix(".wav")).replace("\\", "/") if "/" in name else path.with_suffix(".wav").name
    if ending in OTHER_PICTURE_ENDINGS:
        return str(path.with_suffix(".png")).replace("\\", "/") if "/" in name else path.with_suffix(".png").name
    return name


def make(name: str, folder: Path, kind: str | None = None) -> Path:
    """Write the placeholder for `name` into folder (as made_name(name)); its kind from `kind` or the name."""
    what = what_file(name)
    if what is None:
        raise ValueError(f"\"{name}\" isn't a sound or a picture: a sound ends in .wav (or .ogg, .mp3), a picture "
                         f"in .png (or .bmp, .jpg).")
    choices = {a.name: a for a in (SOUNDS if what == "sound" else PICTURES)}
    if kind is not None and kind not in choices:
        raise ValueError(f"There is no built-in {what} called \"{kind}\": the {what}s are "
                         f"{', '.join(choices)}.")
    asset = choices[kind] if kind else kind_for(name, what)
    target = Path(folder) / made_name(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data(asset, target.suffix.lower()))
    return target


def data(asset: Asset, ending: str) -> bytes:
    """A built-in sound or picture's bytes: a WAV file, or a PNG or BMP file."""
    if asset.what == "sound":
        return _wav(_SOUND_MAKERS[asset.name]())
    pixels, width, height = _PICTURE_MAKERS[asset.name]()
    return _bmp(pixels, width, height) if ending == ".bmp" else _png(pixels, width, height)


# --- sounds: 16-bit mono WAV ----------------------------------------------------------------------------------

class _Noise:
    """The same 'random' noise every time (a fixed linear congruential generator), so a sound's bytes never
    change from one computer or Python to the next."""

    def __init__(self, seed: int):
        self.state = seed

    def next(self) -> float:
        self.state = (self.state * 1103515245 + 12345) & 0x7FFFFFFF
        return self.state / 0x3FFFFFFF - 1.0


def _wav(samples: list[float]) -> bytes:
    frames = b"".join(struct.pack("<h", int(round(max(-1.0, min(1.0, s)) * 30000))) for s in samples)
    return (b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVE"
            + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16)
            + b"data" + struct.pack("<I", len(frames)) + frames)


def _envelope(i: int, count: int, attack: float = 0.005) -> float:
    """Up quickly, then down to nothing at the end, so a sound never clicks."""
    t, rise = i / RATE, attack * RATE
    return min(1.0, i / rise if rise else 1.0) * (1 - i / count)


def _square(phase: float) -> float:
    return 1.0 if (phase % 1.0) < 0.5 else -1.0


def _beep() -> list[float]:
    count = int(RATE * 0.12)
    return [0.5 * _square(880 * i / RATE) * _envelope(i, count) for i in range(count)]


def _shot() -> list[float]:
    count, noise, phase, out = int(RATE * 0.18), _Noise(7), 0.0, []
    for i in range(count):
        phase += (1400 - 1100 * i / count) / RATE
        out.append((0.55 * _square(phase) + 0.25 * noise.next()) * _envelope(i, count) ** 1.5)
    return out


def _hit() -> list[float]:
    count, noise, phase, out = int(RATE * 0.15), _Noise(11), 0.0, []
    for i in range(count):
        phase += (180 - 100 * i / count) / RATE
        out.append((0.7 * math.sin(2 * math.pi * phase) + 0.3 * noise.next()) * _envelope(i, count) ** 2)
    return out


def _explosion() -> list[float]:
    count, noise, low, out = int(RATE * 0.7), _Noise(23), 0.0, []
    for i in range(count):
        low += (noise.next() - low) * (0.08 - 0.06 * i / count)   # (noise, ever more muffled: a rumble)
        out.append(3.0 * low * _envelope(i, count, 0.002) ** 1.3)
    return out


def _jump() -> list[float]:
    count, phase, out = int(RATE * 0.22), 0.0, []
    for i in range(count):
        phase += (300 + 600 * i / count) / RATE
        out.append(0.45 * _square(phase) * _envelope(i, count))
    return out


def _coin() -> list[float]:
    first, second = int(RATE * 0.07), int(RATE * 0.2)
    return ([0.4 * _square(988 * i / RATE) * (1 - 0.3 * i / first) for i in range(first)]
            + [0.4 * _square(1319 * i / RATE) * _envelope(i, second) for i in range(second)])


_SOUND_MAKERS = {"beep": _beep, "shot": _shot, "hit": _hit, "explosion": _explosion, "jump": _jump, "coin": _coin}


# --- pictures: RGBA, written as PNG (stored, not compressed, so the bytes are the same everywhere) or BMP ---------

CLEAR = (0, 0, 0, 0)


def _canvas(width: int, height: int) -> list[list[tuple]]:
    return [[CLEAR] * width for _ in range(height)]


def _box(p, x0, y0, x1, y1, colour) -> None:
    for y in range(max(0, y0), min(len(p), y1)):
        for x in range(max(0, x0), min(len(p[0]), x1)):
            p[y][x] = colour


def _disc(p, cx, cy, r, colour) -> None:
    for y in range(len(p)):
        for x in range(len(p[0])):
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r:
                p[y][x] = colour


def _figure(body, dark, angry: bool):
    p = _canvas(32, 48)
    _disc(p, 16, 9, 7, (255, 220, 177, 255))                      # head
    _box(p, 9, 2, 23, 6, dark)                                    # hair, or a helmet
    _box(p, 12, 8, 14, 10, (20, 20, 20, 255))                     # eyes
    _box(p, 18, 8, 20, 10, (20, 20, 20, 255))
    if angry:
        _box(p, 11, 6, 15, 7, (20, 20, 20, 255))
        _box(p, 17, 6, 21, 7, (20, 20, 20, 255))
    _box(p, 9, 16, 23, 32, body)                                  # body
    _box(p, 5, 17, 9, 29, body)                                   # arms
    _box(p, 23, 17, 27, 29, body)
    _box(p, 10, 32, 15, 46, dark)                                 # legs
    _box(p, 17, 32, 22, 46, dark)
    return p, 32, 48


def _player():
    return _figure((37, 99, 235, 255), (30, 58, 138, 255), angry=False)


def _enemy():
    return _figure((220, 38, 38, 255), (127, 29, 29, 255), angry=True)


def _bullet():
    p = _canvas(16, 6)
    _box(p, 0, 1, 12, 5, (250, 204, 21, 255))
    _box(p, 12, 2, 16, 4, (254, 240, 138, 255))
    return p, 16, 6


def _tile():
    p = _canvas(32, 32)
    _box(p, 0, 0, 32, 32, (146, 94, 52, 255))
    _box(p, 0, 0, 32, 7, (34, 139, 34, 255))
    for x, y in ((5, 14), (20, 12), (12, 24), (26, 26)):
        _box(p, x, y, x + 3, y + 3, (110, 70, 38, 255))
    return p, 32, 32


def _coin_picture():
    p = _canvas(24, 24)
    _disc(p, 12, 12, 11, (180, 130, 10, 255))
    _disc(p, 12, 12, 9, (250, 204, 21, 255))
    _box(p, 11, 6, 13, 18, (180, 130, 10, 255))
    return p, 24, 24


def _heart():
    p = _canvas(24, 22)
    red = (220, 38, 38, 255)
    _disc(p, 7, 7, 6, red)
    _disc(p, 17, 7, 6, red)
    for y in range(7, 22):
        half = int(11.5 * (21 - y) / 14)
        _box(p, 12 - half, y, 12 + half, y + 1, red)
    return p, 24, 22


_PICTURE_MAKERS = {"player": _player, "enemy": _enemy, "bullet": _bullet, "tile": _tile, "coin": _coin_picture,
                   "heart": _heart}


def _png(pixels, width: int, height: int) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + bytes(v for colour in row for v in colour) for row in pixels)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 0)) + chunk(b"IEND", b""))


def _bmp(pixels, width: int, height: int) -> bytes:
    rows = b"".join(bytes(v for r, g, b, a in row for v in (b, g, r, a)) for row in reversed(pixels))
    header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 32, 0, len(rows), 2835, 2835, 0, 0)
    return b"BM" + struct.pack("<IHHI", 14 + len(header) + len(rows), 0, 0, 14 + len(header)) + header + rows
