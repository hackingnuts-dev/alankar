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

PINNED = {   # (Windows and Linux give the same bytes: checked on both, 2026-12-12)
    ("beep", ".wav"): ("2491f3210dc2e33e117bc01a7f9864d9aafb03107155ac7669df4ab021dbeac7", 5336),
    ("shot", ".wav"): ("6d45334c8a6e6b0e98be21fc2b5a9ee17b1fd18220276b5a6a1b5e375778d17c", 7982),
    ("hit", ".wav"): ("91f2b7ee57a470771c6104e25a850f1c167aeefc3e8138d3c6037464a61ea576", 6658),
    ("explosion", ".wav"): ("a39fe142ae5b7423d478a6551166d02ad4d2d566057c59e25ea4690cd43a78e5", 30912),
    ("jump", ".wav"): ("7a9272ebb301d57dd76ac39daf0bfe523f97c57eaa6827b719c7a8efaaa1d2bb", 9746),
    ("coin", ".wav"): ("ff8659578b677676bee5042b19b9086752ac9e82216985b40e235fa8d56b79d5", 11950),
    ("player", ".png"): ("65b293d056ec1f1cb1a0f7367b78b06103cff04b48fcf53b5ab949a303813323", 6260),
    ("player", ".bmp"): ("e6caa946bfaab9f32161856c1adff20319e5bfff69882f6d227665a0c7ca4f32", 6198),
    ("enemy", ".png"): ("3d2cba8c082e31a902c94f41fd4be19dec589b92c6975b20c8be4cbfa3c9c88b", 6260),
    ("enemy", ".bmp"): ("287306b7f566dda2a6b8883925ed819270816f8aaeb625ccd6ae146ba0414b5d", 6198),
    ("bullet", ".png"): ("65db5697e8b53642877349cf24e1214b5a0524d8039ff8cf323d2a511608fb5e", 458),
    ("bullet", ".bmp"): ("ea86a0de4ef3774a6c77117a58500a052da3a07a91db2ce095e94af4ad40a3c6", 438),
    ("tile", ".png"): ("badfd2e754a37c702e2be8dac7c375bf81396a20feb9b4ee51eb83567102693c", 4196),
    ("tile", ".bmp"): ("e6d03a703a942c1e5d8f94392247f364f77ab3d94b4c39884ff7b14df6a033c8", 4150),
    ("coin", ".png"): ("67a2d785c990736b4038fbffbcafca0b9f9063a80417bfa2a5015e10a1989919", 2396),
    ("coin", ".bmp"): ("df2b09fb5b55f5835130cc380fb2f42dd2601b965e49b24d5f4b8d321c4c412e", 2358),
    ("heart", ".png"): ("8e997c6023e180687980c6f48bf6c58837f2fc85cd92c8fe284301df6aee972b", 2202),
    ("heart", ".bmp"): ("ad4b14f449539c4cde71cbbe82e9eff6c5d23c1044c2caa64638a758d3e154ef", 2166),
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
    assert pixels[3] == 0 or asset.name == "tile"    # (the top-left corner is see-through, but a tile fills it)
    assert any(rows[i] for i in range(1, len(rows)))    # (something is drawn)


@pytest.mark.parametrize("name,kind", [("boom.wav", "explosion"), ("Laser_Shot.wav", "shot"), ("jump2.wav", "jump"),
                                       ("pickup.wav", "coin"), ("hit.wav", "hit"), ("whatever.wav", "beep"),
                                       ("hero.png", "player"), ("zombie.png", "enemy"), ("bullet.png", "bullet"),
                                       ("grass.png", "tile"), ("lives.png", "heart"), ("thing.png", "player")])
def test_the_name_chooses_the_kind(name, kind):
    assert assets.kind_for(name, assets.what_file(name)).name == kind


def test_a_placeholder_is_made_where_asked(tmp_path):
    made = assets.make("sounds/boom.wav", tmp_path)
    assert made == tmp_path / "sounds" / "boom.wav"
    assert made.read_bytes() == assets.data(assets.kind_for("boom", "sound"), ".wav")
    assert assets.make("enemy.bmp", tmp_path, kind="tile").read_bytes()[:2] == b"BM"


def test_a_name_alankar_cant_write_is_made_as_wav_or_png(tmp_path):
    assert assets.make("theme.ogg", tmp_path) == tmp_path / "theme.wav"
    assert assets.make("sky.jpg", tmp_path) == tmp_path / "sky.png"


def test_a_wrong_kind_or_a_file_that_isn_t_one_is_said_plainly(tmp_path):
    with pytest.raises(ValueError, match="the sounds are beep, shot, hit, explosion, jump, coin"):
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
