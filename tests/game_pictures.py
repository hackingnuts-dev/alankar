"""Small pictures and sounds for the games tests, made and read with nothing but the standard library: PNG files
(written, and read back from a game's screenshot) and WAV files."""

from __future__ import annotations

import math
import struct
import wave
import zlib
from pathlib import Path


def png(width: int, height: int, colour_at) -> bytes:
    """A PNG picture: colour_at(x, y) gives (red, green, blue, alpha) for each pixel."""
    rows = b"".join(b"\0" + bytes(c for x in range(width) for c in colour_at(x, y)) for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class Picture:
    """A PNG read back: its size, and the colour (red, green, blue) at a pixel."""

    def __init__(self, path: Path):
        data = Path(path).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
        at, chunks, idat = 8, {}, b""
        while at < len(data):
            length, kind = struct.unpack(">I4s", data[at:at + 8])
            body = data[at + 8:at + 8 + length]
            if kind == b"IDAT":
                idat += body
            else:
                chunks[kind] = body
            at += 12 + length
        self.width, self.height, depth, colour_type = struct.unpack(">IIBB", chunks[b"IHDR"][:10])
        assert depth == 8 and colour_type in (2, 6), (depth, colour_type)
        self.channels = 4 if colour_type == 6 else 3
        raw, stride = zlib.decompress(idat), self.width * self.channels
        self.pixels = bytearray()
        previous = bytearray(stride)
        for y in range(self.height):
            start = y * (stride + 1)
            kind, row = raw[start], bytearray(raw[start + 1:start + 1 + stride])
            for i in range(stride):  # undo the row's filter
                left = row[i - self.channels] if i >= self.channels else 0
                up = previous[i]
                corner = previous[i - self.channels] if i >= self.channels else 0
                if kind == 1:
                    row[i] = (row[i] + left) & 255
                elif kind == 2:
                    row[i] = (row[i] + up) & 255
                elif kind == 3:
                    row[i] = (row[i] + (left + up) // 2) & 255
                elif kind == 4:
                    p = left + up - corner
                    pa, pb, pc = abs(p - left), abs(p - up), abs(p - corner)
                    row[i] = (row[i] + (left if pa <= pb and pa <= pc else up if pb <= pc else corner)) & 255
            self.pixels += row
            previous = row

    def at(self, x: int, y: int) -> tuple[int, int, int]:
        i = (y * self.width + x) * self.channels
        return tuple(self.pixels[i:i + 3])


def near(colour, wanted, by: int = 12) -> bool:
    return all(abs(a - b) <= by for a, b in zip(colour, wanted))


def wav(seconds: float = 0.1, pitch: float = 880, rate: int = 22050) -> bytes:
    """A short beep, as a WAV file (16-bit, one channel)."""
    import io
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(12000 * math.sin(2 * math.pi * pitch * i / rate)))
                               for i in range(int(seconds * rate))))
    return out.getvalue()
