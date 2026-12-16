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
                                                        "bonus", "win")),
    Asset("powerup", "sound", "a quick rising run of notes", ("power", "upgrade", "boost", "levelup", "level_up",
                                                              "1up", "extra")),
)
PICTURES = (
    Asset("player", "picture", "a blue soldier with a gun, facing right", ("player", "hero", "me", "man", "soldier",
                                                                           "ship", "char", "person", "runner")),
    Asset("enemy", "picture", "a red creature with angry eyes, facing left", ("enemy", "foe", "bad", "monster",
                                                                              "alien", "zombie", "ghost", "boss",
                                                                              "robot")),
    Asset("bullet", "picture", "a small glowing bolt", ("bullet", "shot", "laser", "missile", "arrow", "bolt")),
    Asset("tile", "picture", "a block of earth with grass on top", ("tile", "ground", "block", "brick", "wall",
                                                                    "platform", "floor", "grass", "ledge")),
    Asset("coin", "picture", "a shining gold coin", ("coin", "gem", "pickup", "item", "money")),
    Asset("heart", "picture", "a red heart", ("heart", "life", "lives", "health")),
    Asset("background", "picture", "a sky with a sun, clouds and hills, 960 by 540", ("background", "backdrop",
                                                                                      "sky", "scenery", "scene",
                                                                                      "bg")),
    Asset("explosion", "picture", "an orange burst", ("explo", "boom", "blast", "bang", "burst", "fireball")),
    Asset("powerup", "picture", "a glowing star in a bubble", ("power", "upgrade", "boost", "star", "bubble",
                                                               "extra")),
)


MAKE_MISSING = "Create the missing pictures and sounds"   # (Studio's button, shown when a game says one is missing)


def placeholder_note(name: str) -> str:
    """How to make a placeholder for a missing file, for a warning's fix."""
    return (f"To make one: in Alankar Studio, press \"{MAKE_MISSING}\"; in a terminal, alankar assets make "
            f"\"{name}\".")


def kind_for(name: str, what: str) -> Asset:
    """The built-in sound or picture a file's name suggests: its own name, else the longest of its words in the name
    ("level_background" is a background, not ground), else the first ('beep', 'player')."""
    stem = Path(name).stem.lower()
    choices = SOUNDS if what == "sound" else PICTURES
    for asset in choices:
        if stem == asset.name:
            return asset
    best, longest = choices[0], 0
    for asset in choices:
        for word in asset.words:
            if word in stem and len(word) > longest:
                best, longest = asset, len(word)
    return best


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
    pixels, width, height = _picture(asset.name)
    return _bmp(pixels, width, height) if ending == ".bmp" else _png(pixels, width, height)


# --- sounds: 16-bit mono WAV ----------------------------------------------------------------------------------
# Each is a few waves shaped by hand: a pulse or a sine whose pitch slides, some noise, a quick rise and a fall to
# nothing (so it never clicks), smoothed a little (so it isn't harsh), then made as loud as the others.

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


def _envelope(i: int, count: int, decay: float = 0.0, attack: float = 0.004) -> float:
    """Up quickly, then (with decay) falling away, and always down to nothing at the end."""
    t = i / RATE
    return min(1.0, t / attack) * math.exp(-decay * t) * (1 - i / count)


def _pulse(phase: float, duty: float = 0.5) -> float:
    return 1.0 if (phase % 1.0) < duty else -1.0


def _smooth(samples: list[float], amount: float) -> list[float]:
    """A gentle low-pass (amount 0 to 1: how much of each new sample comes through), to take the edge off."""
    out, level = [], 0.0
    for s in samples:
        level += amount * (s - level)
        out.append(level)
    return out


def _loud(samples: list[float], peak: float = 0.85) -> list[float]:
    top = max(abs(s) for s in samples) or 1.0
    return [s * peak / top for s in samples]


def _beep() -> list[float]:
    count = int(RATE * 0.12)
    return _loud(_smooth([(0.7 * _pulse(880 * i / RATE, 0.25) + 0.3 * _pulse(1760 * i / RATE, 0.5))
                          * _envelope(i, count, 12) for i in range(count)], 0.35))


def _shot() -> list[float]:
    count, noise, phase, out = int(RATE * 0.2), _Noise(7), 0.0, []
    for i in range(count):
        t = i / RATE
        phase += (300 + 1500 * math.exp(-t * 22)) / RATE           # (a 'pew': high, sliding quickly down)
        burst = noise.next() * math.exp(-t * 60)                     # (the crack at the start)
        out.append((0.7 * _pulse(phase, 0.3) + 0.6 * burst) * _envelope(i, count, 9, 0.001))
    return _loud(_smooth(out, 0.45))


def _hit() -> list[float]:
    count, noise, phase, out, low = int(RATE * 0.18), _Noise(11), 0.0, [], 0.0
    for i in range(count):
        t = i / RATE
        phase += (55 + 140 * math.exp(-t * 30)) / RATE               # (a thump, dropping in pitch)
        low += 0.25 * (noise.next() - low)
        out.append((0.9 * math.sin(2 * math.pi * phase) + 0.8 * low * math.exp(-t * 45))
                   * _envelope(i, count, 14, 0.001))
    return _loud(out)


def _explosion() -> list[float]:
    count, noise, out = int(RATE * 0.9), _Noise(23), []
    low = mid = phase = 0.0
    for i in range(count):
        t = i / RATE
        n = noise.next()
        low += (0.02 + 0.06 * math.exp(-t * 4)) * (n - low)        # (the rumble, ever more muffled)
        mid += 0.3 * (n - mid)                                       # (the crack at the start)
        phase += (30 + 50 * math.exp(-t * 6)) / RATE                 # (the deep boom under it)
        out.append((3.0 * low + 0.8 * mid * math.exp(-t * 18) + 0.5 * math.sin(2 * math.pi * phase))
                   * _envelope(i, count, 3.2, 0.002))
    return _loud(out, 0.9)


def _jump() -> list[float]:
    count, phase, out = int(RATE * 0.24), 0.0, []
    for i in range(count):
        t = i / RATE
        phase += (220 + 700 * (1 - math.exp(-t * 14))) / RATE        # (a 'boing': rising fast, then easing)
        out.append((0.6 * _pulse(phase, 0.25) + 0.4 * math.sin(2 * math.pi * phase)) * _envelope(i, count, 5))
    return _loud(_smooth(out, 0.4))


def _coin() -> list[float]:
    out = []
    for frequency, seconds, decay in ((988, 0.07, 6), (1319, 0.28, 9)):   # (B5, then E6, ringing like a bell)
        count = int(RATE * seconds)
        out += [(0.6 * _pulse(frequency * i / RATE, 0.25) + 0.4 * math.sin(2 * math.pi * 2 * frequency * i / RATE))
                * (min(1.0, i / (0.002 * RATE)) * math.exp(-decay * i / RATE) * (1 - i / count if seconds > 0.1
                                                                                     else 1.0))
                for i in range(count)]
    return _loud(_smooth(out, 0.5))


def _powerup() -> list[float]:
    out, phase = [], 0.0
    notes = (523.25, 659.25, 783.99, 1046.5, 1318.5)            # (C, E, G, C, E: up and up)
    for n, frequency in enumerate(notes):
        last = n == len(notes) - 1
        count = int(RATE * (0.2 if last else 0.055))
        for i in range(count):
            t = i / RATE
            wobble = 1 + (0.012 * math.sin(2 * math.pi * 7 * t) if last else 0)
            phase += frequency * wobble / RATE
            level = min(1.0, i / (0.002 * RATE)) * (1 - i / count if last else 0.85)
            out.append((0.55 * _pulse(phase, 0.25) + 0.45 * math.sin(2 * math.pi * phase)) * level)
    return _loud(_smooth(out, 0.45))


_SOUND_MAKERS = {"beep": _beep, "shot": _shot, "hit": _hit, "explosion": _explosion, "jump": _jump, "coin": _coin,
                 "powerup": _powerup}


# --- pictures: RGBA, written as PNG or BMP ----------------------------------------------------------------------
# Small pixel art drawn with shapes, then given a dark outline (so each stands out on any background) and some
# light and shade.

CLEAR = (0, 0, 0, 0)
INK = (24, 20, 37, 255)          # (the outline)


def _canvas(width: int, height: int, fill: tuple = CLEAR) -> list[list[tuple]]:
    return [[fill] * width for _ in range(height)]


def _box(p, x0, y0, x1, y1, colour) -> None:
    for y in range(max(0, y0), min(len(p), y1)):
        row = p[y]
        for x in range(max(0, x0), min(len(row), x1)):
            row[x] = colour


def _disc(p, cx, cy, r, colour, squash: float = 1.0) -> None:
    """A filled circle (or, with squash, an ellipse: its height times squash)."""
    for y in range(max(0, int(cy - r * squash) - 1), min(len(p), int(cy + r * squash) + 2)):
        for x in range(max(0, int(cx - r) - 1), min(len(p[0]), int(cx + r) + 2)):
            if (x + 0.5 - cx) ** 2 + ((y + 0.5 - cy) / squash) ** 2 <= r * r:
                p[y][x] = colour


def _outline(p, colour=INK) -> None:
    """A one-pixel line around everything drawn (each see-through pixel beside a drawn one)."""
    height, width = len(p), len(p[0])
    edge = [(x, y) for y in range(height) for x in range(width) if p[y][x][3] == 0 and any(
        0 <= x + dx < width and 0 <= y + dy < height and p[y + dy][x + dx][3] and p[y + dy][x + dx] != colour
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
    for x, y in edge:
        p[y][x] = colour


def _shade(colour, by: float):
    """Lighter (by > 0) or darker (by < 0)."""
    r, g, b, a = colour
    if by >= 0:
        return (round(r + (255 - r) * by), round(g + (255 - g) * by), round(b + (255 - b) * by), a)
    return (round(r * (1 + by)), round(g * (1 + by)), round(b * (1 + by)), a)


def _player():
    p = _canvas(32, 48)
    skin, blue, navy = (241, 194, 150, 255), (52, 120, 246, 255), (30, 58, 138, 255)
    green, boot, gun = (71, 85, 105, 255), (60, 40, 30, 255), (55, 65, 81, 255)
    _disc(p, 14, 11, 7, skin)                                     # head
    _box(p, 6, 3, 22, 8, green)                                   # helmet, and its brim
    _box(p, 5, 7, 24, 9, _shade(green, -0.25))
    _box(p, 16, 10, 18, 13, INK)                                  # an eye, looking right
    _box(p, 19, 14, 21, 15, _shade(skin, -0.3))                   # mouth
    _box(p, 7, 18, 21, 33, blue)                                  # body, lit from the left
    _box(p, 7, 18, 10, 33, _shade(blue, 0.25))
    _box(p, 18, 18, 21, 33, _shade(blue, -0.2))
    _box(p, 10, 20, 18, 28, navy)                                 # vest
    _box(p, 7, 30, 21, 32, (120, 80, 40, 255))                    # belt
    _box(p, 13, 30, 15, 32, (250, 204, 21, 255))
    _box(p, 16, 22, 27, 26, blue)                                 # arm, forward
    _box(p, 20, 21, 31, 24, gun)                                  # gun
    _box(p, 22, 24, 25, 28, gun)
    _box(p, 29, 21, 31, 22, _shade(gun, 0.4))
    _box(p, 8, 33, 13, 43, navy)                                  # legs
    _box(p, 15, 33, 20, 43, navy)
    _box(p, 7, 43, 14, 47, boot)                                  # boots
    _box(p, 15, 43, 22, 47, boot)
    _outline(p)
    return p, 32, 48


def _enemy():
    p = _canvas(32, 48)
    red, dark, belly = (220, 38, 38, 255), (127, 29, 29, 255), (252, 165, 165, 255)
    _box(p, 9, 2, 12, 9, dark)                                    # horns
    _box(p, 20, 2, 23, 9, dark)
    _disc(p, 16, 14, 9, red)                                      # head
    _disc(p, 13, 11, 3, _shade(red, 0.3))                         # (light on it)
    _box(p, 8, 12, 14, 14, INK)                                   # angry brows, and eyes looking left
    _box(p, 17, 11, 23, 13, INK)
    _box(p, 9, 14, 13, 17, (254, 240, 138, 255))
    _box(p, 9, 15, 11, 17, INK)
    _box(p, 18, 14, 22, 17, (254, 240, 138, 255))
    _box(p, 18, 15, 20, 17, INK)
    _box(p, 10, 19, 21, 21, INK)                                  # a mouth with teeth
    _box(p, 11, 19, 13, 20, (255, 255, 255, 255))
    _box(p, 18, 19, 20, 20, (255, 255, 255, 255))
    _disc(p, 16, 32, 9, red, 1.15)                                # body
    _disc(p, 15, 33, 5, belly, 1.2)
    _box(p, 2, 26, 8, 30, red)                                    # claws, reaching left
    _box(p, 1, 24, 4, 27, dark)
    _box(p, 24, 27, 28, 33, red)
    _box(p, 9, 41, 14, 47, dark)                                  # feet
    _box(p, 18, 41, 23, 47, dark)
    _outline(p)
    return p, 32, 48


def _bullet():
    p = _canvas(16, 6)
    _box(p, 0, 2, 5, 4, (249, 115, 22, 160))                      # trail
    _box(p, 3, 1, 13, 5, (250, 204, 21, 255))                     # glow
    _box(p, 5, 2, 15, 4, (254, 249, 195, 255))                    # hot core
    _box(p, 13, 1, 15, 5, (250, 204, 21, 255))
    _box(p, 15, 2, 16, 4, (250, 204, 21, 255))
    return p, 16, 6


def _tile():
    earth, grass = (146, 94, 52, 255), (52, 168, 83, 255)
    p = _canvas(32, 32, earth)
    noise = _Noise(5)
    for _ in range(40):                                           # stones and darker earth
        x, y = int((noise.next() + 1) * 15.5), 9 + int((noise.next() + 1) * 11)
        _box(p, x, y, x + 2, y + 1 + (x % 2), _shade(earth, -0.25 if x % 3 else 0.2))
    _box(p, 0, 29, 32, 32, _shade(earth, -0.3))                   # the bottom edge, in shade
    _box(p, 0, 0, 32, 7, grass)                                   # grass, with blades hanging over the earth
    _box(p, 0, 0, 32, 2, _shade(grass, 0.3))
    for x in range(0, 32, 3):
        _box(p, x, 7, x + 2, 8 + (x * 7) % 4, grass if x % 2 else _shade(grass, -0.2))
    return p, 32, 32


def _coin_picture():
    p = _canvas(24, 24)
    gold, rim = (250, 204, 21, 255), (180, 120, 10, 255)
    _disc(p, 12, 12, 11, rim)
    _disc(p, 12, 12, 9, gold)
    _disc(p, 10, 10, 5, _shade(gold, 0.35))                       # shine
    _box(p, 11, 6, 13, 18, rim)                                   # a raised line
    _box(p, 7, 5, 9, 7, (255, 255, 255, 255))                     # sparkle
    _outline(p)
    return p, 24, 24


def _heart():
    p = _canvas(24, 22)
    red = (225, 29, 72, 255)
    _disc(p, 7, 7, 6, red)
    _disc(p, 17, 7, 6, red)
    for y in range(7, 21):
        half = int(11.5 * (20 - y) / 13)
        _box(p, 12 - half, y, 12 + half, y + 1, red)
    for y in range(9, 21):                                        # shade on the right
        half = int(11.5 * (20 - y) / 13)
        _box(p, 12 + half - 3, y, 12 + half, y + 1, _shade(red, -0.25))
    _disc(p, 6, 6, 2.5, _shade(red, 0.6))                         # shine
    _outline(p)
    return p, 24, 22


def _background():
    width, height = 960, 540
    p = []
    top, horizon = (56, 132, 220), (186, 225, 250)
    for y in range(height):                                       # sky: deep blue above, pale at the horizon
        k = min(1.0, y / 420)
        p.append([(round(top[0] + (horizon[0] - top[0]) * k), round(top[1] + (horizon[1] - top[1]) * k),
                   round(top[2] + (horizon[2] - top[2]) * k), 255)] * width)
    _disc(p, 780, 110, 70, (255, 236, 160, 255))                  # the sun, with a glow
    _disc(p, 780, 110, 52, (255, 214, 64, 255))
    for cx, cy, size in ((170, 90, 1.0), (470, 150, 0.7), (650, 60, 0.55)):   # clouds
        for dx, dy, r in ((0, 0, 34), (38, 8, 28), (-36, 10, 26), (16, -16, 26)):
            _disc(p, cx + dx * size, cy + dy * size, r * size, (255, 255, 255, 255))
        _box(p, int(cx - 50 * size), int(cy + 14 * size), int(cx + 56 * size), int(cy + 30 * size), (255, 255, 255, 255))
    for far, base, colour, waves in ((True, 330, (120, 170, 210, 255), ((0.006, 46), (0.017, 14))),
                                     (False, 400, (64, 150, 90, 255), ((0.009, 40), (0.023, 12)))):
        for x in range(width):                                    # hills: far and pale, then near and green
            hill = base - sum(size * math.sin(x * speed + (1.7 if far else 0.4)) for speed, size in waves)
            for y in range(max(0, int(hill)), height):
                p[y][x] = colour if y > hill + 3 or not far else _shade(colour, 0.15)
    for y in range(470, height):                                  # the land in front, darker toward the bottom
        k = (y - 470) / 70
        p[y] = [_shade((52, 120, 70, 255), -0.35 * k)] * width
    return p, width, height


def _explosion_picture():
    p = _canvas(48, 48)
    for r, colour in ((22, (220, 38, 38, 255)), (16, (249, 115, 22, 255)), (10, (250, 204, 21, 255)),
                      (5, (255, 251, 235, 255))):
        for y in range(48):                                       # a burst: spikes all round, layer on layer
            for x in range(48):
                dx, dy = x + 0.5 - 24, y + 0.5 - 24
                angle = math.atan2(dy, dx)
                reach = r * (0.78 + 0.22 * math.cos(9 * angle + r)) if r > 5 else r
                if dx * dx + dy * dy <= reach * reach:
                    p[y][x] = colour
    for cx, cy in ((9, 10), (39, 12), (8, 38), (40, 37)):         # sparks
        _box(p, cx, cy, cx + 3, cy + 3, (250, 204, 21, 255))
    _outline(p, (127, 29, 29, 255))
    return p, 48, 48


def _powerup_picture():
    p = _canvas(24, 24)
    _disc(p, 12, 12, 11, (167, 139, 250, 150))                    # a see-through bubble
    _disc(p, 12, 12, 9, (196, 181, 253, 110))
    star = (250, 204, 21, 255)
    corners = [(12 + (9 if k % 2 == 0 else 4) * math.sin(k * math.pi / 5),       # a five-pointed star: points 9
                12.6 - (9 if k % 2 == 0 else 4) * math.cos(k * math.pi / 5)) for k in range(10)]   # out, dips 4
    for y in range(24):
        for x in range(24):
            px, py, inside = x + 0.5, y + 0.5, False
            for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
                if (y1 > py) != (y2 > py) and px < x1 + (py - y1) * (x2 - x1) / (y2 - y1):
                    inside = not inside
            if inside:
                p[y][x] = star
    _disc(p, 10, 10, 2, (254, 249, 195, 255))
    _box(p, 5, 5, 7, 7, (255, 255, 255, 230))                     # the bubble's shine
    _outline(p, (91, 33, 182, 255))
    return p, 24, 24


_PICTURE_MAKERS = {"player": _player, "enemy": _enemy, "bullet": _bullet, "tile": _tile, "coin": _coin_picture,
                   "heart": _heart, "background": _background, "explosion": _explosion_picture,
                   "powerup": _powerup_picture}


def _picture(name: str):
    """A picture's pixels, width and height (made once, then kept: the background takes a moment)."""
    if name not in _MADE:
        _MADE[name] = _PICTURE_MAKERS[name]()
    return _MADE[name]


_MADE: dict = {}


def _png(pixels, width: int, height: int) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + b"".join(bytes(colour) for colour in row) for row in pixels)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", _zlib(rows, 1 + width * 4)) + chunk(b"IEND", b""))


def _bmp(pixels, width: int, height: int) -> bytes:
    rows = b"".join(bytes(v for r, g, b, a in row for v in (b, g, r, a)) for row in reversed(pixels))
    header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 32, 0, len(rows), 2835, 2835, 0, 0)
    return b"BM" + struct.pack("<IHHI", 14 + len(header) + len(rows), 0, 0, 14 + len(header)) + header + rows


# --- a small deflate of Alankar's own (zlib format, fixed codes), so a PNG is small and its bytes are the same with
# every zlib: zlib's own compression is free to change from one version to the next. It repeats what came one
# pixel before or one row above, which is most of a picture drawn with shapes.

_LENGTHS = (3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195,
            227, 258)
_LENGTH_EXTRA = (0,) * 8 + (1,) * 4 + (2,) * 4 + (3,) * 4 + (4,) * 4 + (5,) * 4 + (0,)
_DISTANCES = (1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073,
              4097, 6145, 8193, 12289, 16385, 24577)
_DISTANCE_EXTRA = (0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13)


def _zlib(data: bytes, stride: int) -> bytes:
    from bisect import bisect_right
    out, bits = bytearray(), [0, 0]          # (bits: what is waiting to be written, and how many)

    def put(value: int, count: int) -> None:           # (deflate packs bits from the lowest up)
        bits[0] |= value << bits[1]
        bits[1] += count
        while bits[1] >= 8:
            out.append(bits[0] & 0xFF)
            bits[0] >>= 8
            bits[1] -= 8

    def code(value: int, count: int) -> None:          # (a Huffman code goes in highest bit first)
        put(int(format(value, f"0{count}b")[::-1], 2), count)

    def symbol(v: int) -> None:
        if v < 144:
            code(0x30 + v, 8)
        elif v < 256:
            code(0x190 + v - 144, 9)
        elif v < 280:
            code(v - 256, 7)
        else:
            code(0xC0 + v - 280, 8)

    def same(i: int, back: int) -> int:                # (how many bytes from i repeat those `back` before)
        if i < back:
            return 0
        most = min(258, len(data) - i)
        if data[i:i + most] == data[i - back:i - back + most]:
            return most
        low, high = 0, most
        while low < high:
            middle = (low + high + 1) // 2
            if data[i:i + middle] == data[i - back:i - back + middle]:
                low = middle
            else:
                high = middle - 1
        return low

    put(1, 1)                                # (the last block)
    put(1, 2)                                # (fixed codes)
    i = 0
    while i < len(data):
        length, back = max((same(i, b), b) for b in (4, stride, 1) if b <= 32768)
        if length < 3:
            symbol(data[i])
            i += 1
            continue
        n = bisect_right(_LENGTHS, length) - 1
        symbol(257 + n)
        put(length - _LENGTHS[n], _LENGTH_EXTRA[n])
        d = bisect_right(_DISTANCES, back) - 1
        code(d, 5)
        put(back - _DISTANCES[d], _DISTANCE_EXTRA[d])
        i += length
    symbol(256)
    if bits[1]:
        out.append(bits[0] & 0xFF)
    return b"\x78\x01" + bytes(out) + struct.pack(">I", zlib.adler32(data) & 0xFFFFFFFF)
