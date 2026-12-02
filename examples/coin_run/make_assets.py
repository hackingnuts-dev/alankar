"""Makes Coin Run's pictures and sounds (all drawn and played by this script; nothing is copied from anywhere), with
Python's standard library alone:

    python examples/coin_run/make_assets.py

hero.png    the runner: 4 pictures side by side, 28 by 36 each (standing is the first; running is all four)
coin.png    a spinning coin: 6 pictures side by side, 20 by 20 each
cloud.png   a cloud for the sky, 96 by 40
jump.wav    a rising chirp
coin.wav    a two-note ping
music.wav   a short tune that loops (8 bars)
"""

from __future__ import annotations

import io
import math
import struct
import wave
import zlib
from pathlib import Path

HERE = Path(__file__).parent


# --- pictures -------------------------------------------------------------------------------------------------

def png(width: int, height: int, pixels: list[list[tuple[int, int, int, int]]]) -> bytes:
    rows = b"".join(b"\0" + bytes(c for pixel in row for c in pixel) for row in pixels)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


CLEAR = (0, 0, 0, 0)
INK = (34, 32, 52, 255)
SKIN = (255, 204, 170, 255)
SHIRT = (230, 72, 46, 255)
TROUSERS = (48, 96, 170, 255)
HAIR = (90, 52, 30, 255)
GOLD = (255, 200, 40, 255)
GOLD_LIGHT = (255, 240, 150, 255)
GOLD_DARK = (200, 130, 20, 255)
WHITE = (255, 255, 255, 255)


def canvas(width, height):
    return [[CLEAR] * width for _ in range(height)]


def box(picture, x, y, w, h, colour):
    for row in range(y, y + h):
        for column in range(x, x + w):
            if 0 <= row < len(picture) and 0 <= column < len(picture[0]):
                picture[row][column] = colour


def hero() -> bytes:
    """A small runner, facing right; the legs and arms swing over 4 pictures."""
    w, h, frames = 28, 36, 4
    sheet = canvas(w * frames, h)
    swings = [(0, 0), (4, -4), (0, 0), (-4, 4)]  # front and back leg, forward (+) or back (-)
    for f, (front, back) in enumerate(swings):
        x0 = f * w
        lift = 1 if f % 2 else 0  # (a little bounce while running)
        box(sheet, x0 + 9, 2 - lift + 2, 11, 3, HAIR)             # hair
        box(sheet, x0 + 9, 5 - lift + 2, 11, 9, SKIN)             # head
        box(sheet, x0 + 17, 8 - lift + 2, 2, 2, INK)              # eye
        box(sheet, x0 + 8, 15 - lift + 2, 13, 10, SHIRT)          # body
        box(sheet, x0 + 13 + back // 2, 17 - lift + 2, 3, 7, SKIN)    # back arm
        box(sheet, x0 + 13 + front // 2, 17 - lift + 2, 3, 7, SKIN)   # front arm
        box(sheet, x0 + 10 + back, 27 - lift, 4, 8 + lift, TROUSERS)  # back leg
        box(sheet, x0 + 15 + front, 27 - lift, 4, 8 + lift, TROUSERS)  # front leg
        box(sheet, x0 + 10 + back, 34, 5, 2, INK)                 # shoes
        box(sheet, x0 + 15 + front, 34, 5, 2, INK)
    return png(w * frames, h, sheet)


def coin() -> bytes:
    """A coin seen turning: as wide as it is tall, then thinner, then edge on, then wide again."""
    size, widths = 20, [1.0, 0.75, 0.4, 0.12, 0.4, 0.75]
    sheet = canvas(size * len(widths), size)
    for f, across in enumerate(widths):
        cx, cy, r = f * size + 9.5, 9.5, 9.0
        for y in range(size):
            for x in range(f * size, (f + 1) * size):
                dx, dy = (x - cx) / max(across, 0.12), y - cy
                d = math.hypot(dx, dy)
                if d <= r:
                    colour = GOLD_DARK if d > r - 1.6 else GOLD
                    if across > 0.3 and -4 < dx < -1 and -5 < dy < 2:
                        colour = GOLD_LIGHT  # (the shine)
                    sheet[y][x] = colour
    return png(size * len(widths), size, sheet)


def cloud() -> bytes:
    w, h = 96, 40
    picture = canvas(w, h)
    for cx, cy, r in ((26, 24, 14), (46, 17, 17), (68, 23, 14), (48, 28, 12)):
        for y in range(h):
            for x in range(w):
                if math.hypot(x - cx, y - cy) <= r:
                    picture[y][x] = WHITE
    return png(w, h, picture)


# --- sounds -----------------------------------------------------------------------------------------------------

RATE = 22050


def wav(samples: list[float]) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 20000)) for s in samples))
    return out.getvalue()


def tone(pitch_at, seconds: float, loudness: float = 0.6, square: bool = False) -> list[float]:
    samples, phase = [], 0.0
    count = int(seconds * RATE)
    for i in range(count):
        t = i / RATE
        phase += 2 * math.pi * pitch_at(t) / RATE
        wave_value = (1.0 if math.sin(phase) >= 0 else -1.0) * 0.5 if square else math.sin(phase)
        fade = min(1.0, i / 200) * min(1.0, (count - i) / 400)  # (no clicks)
        samples.append(wave_value * loudness * fade)
    return samples


def jump() -> bytes:
    return wav(tone(lambda t: 300 + 900 * t / 0.18, 0.18, square=True))


def coin_sound() -> bytes:
    return wav(tone(lambda t: 988, 0.07, square=True) + tone(lambda t: 1319, 0.2, square=True))


def music() -> bytes:
    """8 bars at 132 beats a minute: a simple tune over a bass line, made of notes by number (A4 = 440)."""
    beat = 60 / 132
    melody = [76, 79, 81, 79, 76, 74, 72, 74, 76, 76, 74, 72, 74, 76, 79, 0,
              76, 79, 81, 84, 83, 81, 79, 76, 74, 76, 79, 76, 74, 72, 72, 0]  # (half beats; 0 is a rest)
    bass = [48, 48, 55, 55, 53, 53, 55, 55, 48, 48, 55, 55, 53, 55, 48, 48]  # (one a beat)
    length = int(len(melody) * beat / 2 * RATE)
    mix = [0.0] * length

    def add(notes, each, loudness, square):
        at = 0
        for note in notes:
            seconds = each
            if note:
                pitch = 440 * 2 ** ((note - 69) / 12)
                for i, s in enumerate(tone(lambda t: pitch, seconds * 0.9, loudness, square)):
                    if at + i < length:
                        mix[at + i] += s
            at += int(seconds * RATE)
    add(melody, beat / 2, 0.25, True)
    add(bass * 1, beat, 0.3, False)
    return wav(mix)


if __name__ == "__main__":
    for name, made in (("hero.png", hero()), ("coin.png", coin()), ("cloud.png", cloud()), ("jump.wav", jump()),
                       ("coin.wav", coin_sound()), ("music.wav", music())):
        (HERE / name).write_bytes(made)
        print(f"{name}: {len(made):,} bytes")
