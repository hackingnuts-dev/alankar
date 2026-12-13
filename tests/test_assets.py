"""Alankar's built-in sounds and pictures, and placeholders for missing ones (alankar/assets, alankar assets).

They are made by code (no binary file is kept in the repository), and come out byte for byte the same on every
computer: each one's SHA-256 is pinned here, so a change to one is never silent."""

import hashlib
import io
import struct
import subprocess
import sys
import wave
import zlib

import pytest

from alankar import assets
from alankar.tools.assets import make_missing, missing_files

PINNED = {   # (Windows and Linux give the same bytes: checked on both)
    ("beep", ".wav"): ("951a85f4e5a9627b18932ec60b763a1dfcead979b55d20fd40bb74ea6688d11e", 5336),
    ("shot", ".wav"): ("4f3cca49ddebdb69415f0b38c81189d94f26b273129f086b6e56be6be5a67a81", 8864),
    ("hit", ".wav"): ("e60f795823c1a91066c1225566d6bf60b666acf6fdc47a82b7e14268cf241270", 7982),
    ("explosion", ".wav"): ("20b7cc0088bbb91da33f893b69c95e9262b2bd35007fcdcd1b6718033ac66982", 39734),
    ("jump", ".wav"): ("a68757e87210f992148eca6b9bdf2242a27c2fc37f5f9bbb9b0de9978545001c", 10628),
    ("coin", ".wav"): ("8cfa234b213f39314a1746141eee1e942f525dd925ecade91501b5e793521246", 15478),
    ("powerup", ".wav"): ("6e2ad2fcaf5be866c0f23ee3d754d310127b3ba34bb8a52dae873073f123b907", 18560),
    ("player", ".png"): ("4aa162d64214a6e9f66008a001a51b10f4738c91479d4fce7e4fb61e5bc5a411", 473),
    ("player", ".bmp"): ("0508bd474596025d543227361a0138b38c7ec07141c56c5b1e1ddda23249ee0a", 6198),
    ("enemy", ".png"): ("b465a57a60a588ff16a30941c989d04ae54d48394be70d3e9cf96f4f5e2db259", 653),
    ("enemy", ".bmp"): ("794e9d59218419545deefa3cd8acc9e5a4e14555f78e1cd8966eb14a85db46a3", 6198),
    ("bullet", ".png"): ("a683c1013b592d4a3b4d5c5141ec50f04349977a3f852e86c8f3dad50c92a391", 104),
    ("bullet", ".bmp"): ("c0de607ad1a8f0f086454f254369df8f0a677f4bacfd495fd00a3152fed6d6e0", 438),
    ("tile", ".png"): ("c468ed025dc60eb7c1c26927f2e1fa6653eb3d461722e77aa27b75c13026858d", 522),
    ("tile", ".bmp"): ("d1f9aaa17c054a75509924f8849ccfda0110799f2fb67094c14fefe05a7eddfd", 4150),
    ("coin", ".png"): ("a4a84c849e97e2794c6956557df2084c0689df589e63b74064059f4423780667", 447),
    ("coin", ".bmp"): ("ec64fc011bd2c1d17597eeffe8313e16376e6098f92143f762e9d927e4fa5a45", 2358),
    ("heart", ".png"): ("7c457b12cbab9b08c672beacff31dca85641e2dd7129cdcadda315f844b59817", 394),
    ("heart", ".bmp"): ("a28abbe5d6c3c99c8601b759ab3de6e95e9b2b4f3382d9142c34bea633030a4d", 2166),
    ("background", ".png"): ("4713dc6681ca98d97aefa3f3c8a933f7677958f10eb54eed313fbac9b55ad482", 24659),
    ("background", ".bmp"): ("a104e170992c7a2480079f6e07d9ffcb837793feddf547fc3811fc29705f9a68", 2073654),
    ("explosion", ".png"): ("63b7b8c548f8381322a55ce24e3e3e61afc3e6dd25b76135cf97abb9b6a1c0e9", 1359),
    ("explosion", ".bmp"): ("896e74d1273f7c82b4fbb8f90a785e696dccd1b8cea91af94b651f48e2db3ed7", 9270),
    ("powerup", ".png"): ("0a0c1ef25ce53996b0814e8c0dda43f131f8a155233b44e2351efcf56678c73b", 537),
    ("powerup", ".bmp"): ("7c5f889f95dcb90c57f9b0eb4b3d6e18579a7b9472a2f0a10d0c8310a6405190", 2358),
}


@pytest.mark.parametrize("name,ending", list(PINNED))
def test_each_built_in_one_is_exactly_as_pinned(name, ending):
    asset = next(a for a in assets.SOUNDS + assets.PICTURES if a.name == name and
                 (a.what == "sound") == (ending == ".wav"))
    data = assets.data(asset, ending)
    assert (hashlib.sha256(data).hexdigest(), len(data)) == PINNED[(name, ending)]


def test_the_list_is_every_one_pinned():
    made = {(a.name, e) for a in assets.SOUNDS for e in (".wav",)} | {
        (a.name, e) for a in assets.PICTURES for e in (".png", ".bmp")}
    assert made == set(PINNED)


@pytest.mark.parametrize("asset", assets.SOUNDS, ids=lambda a: a.name)
def test_a_sound_is_a_real_wav_file_that_starts_and_ends_quietly(asset):
    with wave.open(io.BytesIO(assets.data(asset, ".wav"))) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, assets.RATE)
        frames = w.readframes(w.getnframes())
    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    assert 0.05 < len(samples) / assets.RATE < 1.0             # (short, as game sounds are)
    assert max(abs(s) for s in samples) > 3000                 # (heard)
    assert abs(samples[-1]) < 200                              # (no click at the end)


@pytest.mark.parametrize("asset", assets.PICTURES, ids=lambda a: a.name)
def test_a_picture_is_a_real_png_with_see_through_corners(asset):
    data = assets.data(asset, ".png")
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    at = data.index(b"IDAT")
    size = struct.unpack(">I", data[at - 4:at])[0]
    rows = zlib.decompress(data[at + 4:at + 4 + size])
    assert len(rows) == height * (1 + width * 4)
    pixels = rows[1:1 + width * 4]
    assert pixels[3] == 0 or asset.name in ("tile", "background")   # (the top-left corner is see-through, but a
    #                                                                  tile or a background fills it)
    assert any(rows[i] for i in range(1, len(rows)))    # (something is drawn)


@pytest.mark.parametrize("name,kind", [("boom.wav", "explosion"), ("Laser_Shot.wav", "shot"), ("jump2.wav", "jump"),
                                       ("pickup.wav", "coin"), ("hit.wav", "hit"), ("whatever.wav", "beep"),
                                       ("hero.png", "player"), ("zombie.png", "enemy"), ("bullet.png", "bullet"),
                                       ("grass.png", "tile"), ("lives.png", "heart"), ("thing.png", "player"),
                                       ("power_up.wav", "powerup"), ("background.png", "background"),
                                       ("level1_background.png", "background"), ("sky.png", "background"),
                                       ("boom.png", "explosion"), ("star.png", "powerup")])
def test_the_name_chooses_the_kind(name, kind):
    # (the longest word wins: 'level1_background' has 'ground' in it too, but it is a background, not a tile)
    assert assets.kind_for(name, assets.what_file(name)).name == kind


def test_a_png_is_small_and_reads_back_exactly():
    # (Alankar's own deflate: repeats one pixel back or one row up; zlib reads it back to the same pixels)
    for asset in assets.PICTURES:
        pixels, width, height = assets._picture(asset.name)
        data = assets.data(asset, ".png")
        at = data.index(b"IDAT")
        rows = zlib.decompress(data[at + 4:at + 4 + struct.unpack(">I", data[at - 4:at])[0]])
        assert rows == b"".join(b"\x00" + b"".join(bytes(c) for c in row) for row in pixels), asset.name
    assert len(assets.data(next(a for a in assets.PICTURES if a.name == "background"), ".png")) < 40_000
    for sample in (b"", b"a", b"abcabcabcabc" * 100, bytes(range(256)) * 3, b"\x00" * 70000):
        assert zlib.decompress(assets._zlib(sample, 7)) == sample


def test_a_placeholder_is_made_where_asked(tmp_path):
    made = assets.make("sounds/boom.wav", tmp_path)
    assert made == tmp_path / "sounds" / "boom.wav"
    assert made.read_bytes() == assets.data(assets.kind_for("boom", "sound"), ".wav")
    assert assets.make("enemy.bmp", tmp_path, kind="tile").read_bytes()[:2] == b"BM"


def test_a_name_alankar_cant_write_is_made_as_wav_or_png(tmp_path):
    assert assets.make("theme.ogg", tmp_path) == tmp_path / "theme.wav"
    assert assets.make("sky.jpg", tmp_path) == tmp_path / "sky.png"


def test_a_wrong_kind_or_a_file_that_isn_t_one_is_said_plainly(tmp_path):
    with pytest.raises(ValueError, match="the sounds are beep, shot, hit, explosion, jump, coin, powerup"):
        assets.make("a.wav", tmp_path, kind="dragon")
    with pytest.raises(ValueError, match="isn't a sound or a picture"):
        assets.make("notes.txt", tmp_path)


GAME = ('create a game window showing "Run", 320 by 200\nhero is a sprite from "hero.png" at 10, 10\n'
        'every frame:\n    draw hero\n    play the sound "boom.wav"\n    play the music "theme.ogg"\n'
        '    draw the picture "hero.png" at 0, 0\n')


def test_missing_files_are_found_and_made_in_the_program_s_folder(tmp_path):
    program = tmp_path / "run.alk"
    program.write_text(GAME, encoding="utf-8")
    assert missing_files(program) == ["hero.png", "boom.wav", "theme.ogg"]   # (in line order, each once)
    made = make_missing(program)
    assert [(n, p.name) for n, p in made] == [("hero.png", "hero.png"), ("boom.wav", "boom.wav"),
                                              ("theme.ogg", "theme.wav")]
    assert missing_files(program) == ["theme.ogg"]   # (its line must use theme.wav now)


def test_the_command(tmp_path):
    program = tmp_path / "run.alk"
    program.write_text(GAME, encoding="utf-8")

    def alankar(*words):
        return subprocess.run([sys.executable, "-m", "alankar.tools.cli", "assets", *words], cwd=tmp_path,
                              capture_output=True, text=True, timeout=300)

    listed = alankar()
    assert listed.returncode == 0 and "explosion  a rumbling explosion that fades" in listed.stdout
    made = alankar("missing", "run.alk")
    assert made.returncode == 0, made.stderr
    assert "Made " in made.stdout and "change \"theme.ogg\" to \"theme.wav\" in the program" in made.stdout
    assert (tmp_path / "boom.wav").is_file()
    assert alankar("make", "zap.wav", "coin").returncode == 0
    assert (tmp_path / "zap.wav").read_bytes() == assets.data(assets.SOUNDS[5], ".wav")
    assert alankar("make", "zap.wav", "dragon").returncode == 1
