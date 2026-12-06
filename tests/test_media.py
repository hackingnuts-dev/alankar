"""The media pillar: video and sound through FFmpeg, shown and played in a game window. The tests that build and
run a program need 'alankar install media' and 'alankar install games'; the others don't. tests/media/clip.mp4 is
8 seconds of FFmpeg's test picture (testsrc2, 160 by 120, 25 pictures a second, H.264) with a 440 Hz tone (AAC);
beep.m4a is half a second of 660 Hz (AAC)."""

import math
import os
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from alankar.tools.install import ffmpeg_installed, raylib_installed
from game_pictures import Picture

MEDIA = Path(__file__).parent / "media"
needs_ffmpeg = pytest.mark.skipif(not (ffmpeg_installed() and raylib_installed()),
                                  reason="FFmpeg or raylib isn't installed (alankar install media, alankar install games)")
FFMPEG_EXE = shutil.which("ffmpeg")  # (only to compare with: the program never uses it)


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, frames=0, step=0.03125, env=None, files=("clip.mp4",)):
    """Build the program next to copies of the media files, and run it (hidden, frames of `step` seconds)."""
    for name in files:
        shutil.copy(MEDIA / name, tmp_path / name)
    program = tmp_path / "program.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "program.exe", path=program).exe
    settings = {"ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_STEP": str(step), **(env or {})}
    if frames:
        settings["ALANKAR_GAME_FRAMES"] = str(frames)
    done = subprocess.run([str(exe)], capture_output=True, timeout=180, cwd=tmp_path, env={**os.environ, **settings})
    return done


def lines(done) -> list[str]:
    assert done.returncode == 0, done.stdout.decode() + done.stderr.decode()
    return done.stdout.decode().replace("\r\n", "\n").splitlines()


# --- reading and checking (no FFmpeg needed) -----------------------------------------------------------------

def test_the_sentences_and_values_are_read_and_have_kinds():
    analysis = analyse('clip is a video from "clip.mp4"\nplay clip\npause clip\ngo forward 5 seconds in clip\n'
                       'go back 2.5 seconds in clip\ngo to 30 seconds in clip\n'
                       'save the frame at 2 seconds of clip to "frame.png"\nsave the sound of clip to "s.wav"\n'
                       'a is clip\'s width\nb is clip\'s length\nc is clip\'s frame rate\nd is clip\'s has sound\n'
                       'e is clip\'s position\nf is clip\'s playing\ng is clip\'s ended\n')
    assert not analysis.problems, analysis.problems
    kinds = {name: str(info.kind) for name, info in analysis.names.items()}
    assert kinds["clip"] == "video"
    assert [kinds[n] for n in "abcdefg"] == ["whole number", "decimal number", "decimal number", "yes or no",
                                             "decimal number",
                                             "yes or no", "yes or no"]
    ops = [s.op for s in analysis.program.sentences[1:8]]
    assert ops == ["play video", "pause video", "seek video", "seek video", "seek video", "save frame", "save sound"]
    assert [s.values[2].value for s in analysis.program.sentences[3:6]] == [1, -1, 0]


def test_draw_and_play_are_told_apart_by_what_they_are_given():
    analysis = analyse('create a game window\nclip is a video from "clip.mp4"\nplayer is a sprite 10 by 10 in red '
                       'at 0, 0\nplay the video "intro.mp4"\nplay the sound "beep.m4a"\nplay the sound "coin.wav"\n'
                       'play the music "song.opus"\nevery frame:\n    draw clip\n    draw player\n'
                       '    draw clip at 10, 20\n    draw clip at 10, 20, 320 by 180\n')
    assert not analysis.problems, analysis.problems
    sentences = analysis.program.sentences
    assert [s.op for s in sentences[3:7]] == ["play video file", "media sound", "sound", "media music"]
    frame = analysis.program.game_handlers[0].body
    assert [s.op for s in frame] == ["draw video", "draw sprite", "draw video", "draw video"]
    assert [v.value for v in frame[0].values[1:]] == [0, 0, -2, -2]   # as big as fits in the window
    assert [v.value for v in frame[2].values[3:]] == [-1, -1]          # as big as it is


@pytest.mark.parametrize("source, said", [
    ("pause 5\n", "'pause' needs a video here, but '5' is a whole number"),
    ('clip is a video from 3\n', "'a video from' needs text here"),
    ('clip is a video from "a.mp4"\ngo forward "far" seconds in clip\n', "needs a number here"),
    ('clip is a video from "a.mp4"\nsave the frame at 1 seconds of clip to 5\n', "needs text here"),
])
def test_values_of_the_wrong_kind_are_explained(source, said):
    assert said in problem(source)


def test_a_missing_video_is_found_before_it_is_built(tmp_path):
    program = tmp_path / "p.alk"
    source = 'clip is a video from "nowhere.mp4"\n'
    program.write_text(source)
    said = str(analyse(source, program).problems[0])
    assert "I can't find the video \"nowhere.mp4\" next to the program" in said


def test_video_isnt_built_for_the_web_yet(tmp_path):
    from alankar.backend.web import build_for_web
    from alankar.errors import AlankarError
    source = 'create a game window\nclip is a video from "clip.mp4"\nevery frame:\n    draw clip\n'
    shutil.copy(MEDIA / "clip.mp4", tmp_path / "clip.mp4")
    with pytest.raises(AlankarError, match="can't be built for web yet"):
        build_for_web(source, tmp_path / "p.alk", tmp_path / "out")


# --- decoding: pictures and sound, against FFmpeg's own command line --------------------------------------------

@needs_ffmpeg
def test_a_video_is_opened_and_its_frames_and_sound_saved(tmp_path):
    source = ('clip is a video from "clip.mp4"\nshow clip\'s width joined with " by " joined with clip\'s height\n'
              'show clip\'s length\nshow clip\'s frame rate\nshow clip\'s has sound\n'
              'save the frame at 1 seconds of clip to "one.png"\nsave the frame at 6.5 seconds of clip to "late.png"\n'
              'save the sound of clip to "sound.wav"\nshow clip\'s position\nshow clip\'s playing\n')
    assert lines(run(source, tmp_path)) == ["160 by 120", "8", "25", "yes", "0", "no"]
    for name in ("one.png", "late.png"):
        picture = Picture(tmp_path / name)
        assert (picture.width, picture.height) == (160, 120)
    assert Picture(tmp_path / "one.png").pixels != Picture(tmp_path / "late.png").pixels
    with wave.open(str(tmp_path / "sound.wav")) as sound:
        assert (sound.getnchannels(), sound.getsampwidth(), sound.getframerate()) == (2, 2, 48000)
        assert abs(sound.getnframes() - 8 * 48000) <= 48  # (within a millisecond)
        samples = struct.unpack(f"<{sound.getnframes() * 2}h", sound.readframes(sound.getnframes()))
    left = samples[48000 * 2:48000 * 4:2]  # (the second second, left channel)
    crossings = sum(1 for a, b in zip(left, left[1:]) if a < 0 <= b)
    assert 438 <= crossings <= 442  # the 440 Hz tone
    assert max(left) > 3000


@needs_ffmpeg
@pytest.mark.skipif(FFMPEG_EXE is None, reason="ffmpeg.exe isn't installed to compare with")
def test_frames_and_sound_are_what_ffmpeg_itself_gives(tmp_path):
    source = ('clip is a video from "clip.mp4"\nsave the frame at 1 seconds of clip to "f25.png"\n'
              'save the frame at 3.39 seconds of clip to "f84.png"\nsave the frame at 7.96 seconds of clip to '
              '"f199.png"\nsave the sound of clip to "sound.wav"\n')
    lines(run(source, tmp_path))
    for n in (25, 84, 199):  # (3.39 seconds: picture 84, shown from 3.36 to 3.40)
        wanted = subprocess.run([FFMPEG_EXE, "-v", "error", "-i", str(tmp_path / "clip.mp4"), "-vf",
                                 f"select=eq(n\\,{n})", "-fps_mode", "passthrough", "-frames:v", "1", "-pix_fmt",
                                 "rgba", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        assert bytes(Picture(tmp_path / f"f{n}.png").pixels) == wanted, f"picture {n}"
    reference = tmp_path / "reference.wav"
    subprocess.run([FFMPEG_EXE, "-v", "error", "-i", str(tmp_path / "clip.mp4"), "-vn", "-ar", "48000", "-ac", "2",
                    "-c:a", "pcm_s16le", str(reference)], check=True)
    with wave.open(str(tmp_path / "sound.wav")) as ours, wave.open(str(reference)) as theirs:
        a = struct.unpack(f"<{ours.getnframes() * 2}h", ours.readframes(ours.getnframes()))
        b = struct.unpack(f"<{theirs.getnframes() * 2}h", theirs.readframes(theirs.getnframes()))
    assert abs(len(a) - len(b)) <= 2 * 48
    differences = [abs(x - y) for x, y in zip(a, b)]
    assert sum(differences) / len(differences) < 1 and max(differences) <= 16


# --- playing in a game -----------------------------------------------------------------------------------------

@needs_ffmpeg
def test_a_playing_video_shows_the_picture_due_each_frame(tmp_path):
    """20 frames of 1/32 second: 0.625 seconds in, picture 15 (from 0.60) is shown, the same as the frame saved for
    that time; the FFmpeg DLLs are put next to the program."""
    source = ('create a game window showing "Video", 160 by 120\nclip is a video from "clip.mp4"\n'
              'save the frame at 0.625 seconds of clip to "due.png"\nplay clip\nevery frame:\n    draw clip\n')
    done = run(source, tmp_path, frames=20, env={"ALANKAR_GAME_SCREENSHOT": "shot.png"})
    lines(done)
    shot, due = Picture(tmp_path / "shot.png"), Picture(tmp_path / "due.png")
    assert all(shot.at(x, y) == due.at(x, y) for x in range(0, 160, 7) for y in range(0, 120, 7))
    if sys.platform.startswith("linux"):  # (libavcodec.so.62, ...: only the five, and the LGPL beside them)
        assert {p.name.split(".")[0].removeprefix("lib") for p in tmp_path.glob("*.so*")} == {
            "avcodec", "avformat", "avutil", "swscale", "swresample"}
        assert "GNU LESSER GENERAL PUBLIC LICENSE" in (tmp_path / "FFMPEG-LICENSE.txt").read_text(encoding="utf-8")
        return
    assert {p.name.split("-")[0] for p in tmp_path.glob("*.dll")} == {"avcodec", "avformat", "avutil", "swscale",
                                                                      "swresample"}


@needs_ffmpeg
def test_pausing_going_to_a_time_and_ending(tmp_path):
    source = ('create a game window showing "Video", 160 by 120\nclip is a video from "clip.mp4"\nplay clip\n'
              'count is 0\nevery frame:\n    count is count plus 1\n    draw clip\n'
              '    if count is 8:\n        pause clip\n        show clip\'s position joined with " " joined with '
              'clip\'s playing\n'
              '    if count is 16:\n        show clip\'s position\n        play clip\n'
              '    if count is 24:\n        show clip\'s position\n        go forward 5 seconds in clip\n'
              '        show clip\'s position\n'
              '    if count is 25:\n        go back 1 seconds in clip\n        show clip\'s position\n'
              '    if count is 26:\n        go to 7.5 seconds in clip\n        show clip\'s position\n'
              '    if clip\'s ended:\n        show "ended at " joined with clip\'s position joined with " after " '
              'joined with count\n        close the game window\n')
    assert lines(run(source, tmp_path, frames=200, step=0.0625)) == [
        "0.5 no",    # 8 frames of 1/16 second, then paused
        "0.5",       # still 0.5, 8 frames later
        "1",         # playing again for 8 frames
        "6",         # 5 seconds forward
        "5.0625",    # a frame on, then back 1 second
        "7.5",
        "ended at 8 after 34",  # 8 frames of 1/16 second to the end
    ]


@needs_ffmpeg
def test_playing_a_whole_video_file_then_going_on(tmp_path):
    """'play the video' in a window of its own, closed after; the program goes on. Space pauses it for 8 frames of
    1/16 second, so it takes 128 + 8 frames."""
    source = 'show "before"\nplay the video "clip.mp4"\nshow "after"\n'
    done = run(source, tmp_path, frames=500, step=0.0625, env={
        "ALANKAR_GAME_SOUNDS": "1", "ALANKAR_GAME_STATS": "1", "ALANKAR_GAME_INPUT": "10:key 32 down; 11:key 32 up; "
                                                                                     "18:key 32 down; 19:key 32 up"})
    assert lines(done) == ["before", "after"]
    said = done.stderr.decode()
    assert "ALANKAR_GAME_SOUND video clip.mp4" in said
    assert '"frames": 135' in said  # (128 frames of video and 8 paused; the first isn't counted)


@needs_ffmpeg
def test_sounds_and_music_in_other_formats_play_through_ffmpeg(tmp_path):
    source = ('create a game window showing "Sound", 160 by 120\nplay the sound "beep.m4a"\nplay the music "clip.mp4"\n'
              'every frame:\n    fill the screen with black\n')
    done = run(source, tmp_path, frames=10, env={"ALANKAR_GAME_SOUNDS": "1"}, files=("clip.mp4", "beep.m4a"))
    lines(done)
    said = done.stderr.decode()
    assert "ALANKAR_GAME_SOUND sound beep.m4a" in said and "ALANKAR_GAME_SOUND music clip.mp4" in said


@needs_ffmpeg
def test_a_file_that_isnt_a_video_is_explained(tmp_path):
    done = run('clip is a video from "beep.m4a"\n', tmp_path, files=("beep.m4a",))
    said = done.stdout.decode() + done.stderr.decode()
    assert done.returncode != 0 and "\"beep.m4a\" has no pictures: it isn't a video." in said


@needs_ffmpeg
def test_the_video_player_example_plays_pauses_and_seeks(tmp_path):
    """examples/video_player: played hidden, with Space, the arrows, M and a click on the bar pressed."""
    example = Path(__file__).parents[1] / "examples" / "video_player"
    source = (example / "player.alk").read_text(encoding="utf-8")
    shutil.copy(MEDIA / "clip.mp4", tmp_path / "video.mp4")
    keys = ("5:key 32 down; 6:key 32 up; 9:key 32 down; 10:key 32 up; 12:key 262 down; 13:key 262 up; "
            "14:key 263 down; 15:key 263 up; 16:key 77 down; 17:key 77 up; 18:mouse 480 560; 18:mouse down; "
            "19:mouse up")
    done = run(source, tmp_path, frames=30, files=(), env={"ALANKAR_GAME_INPUT": keys,
                                                           "ALANKAR_GAME_SCREENSHOT": "shot.png"})
    lines(done)
    shot = Picture(tmp_path / "shot.png")
    assert (shot.width, shot.height) == (960, 600)
    assert shot.at(480, 270) != (0, 0, 0)    # the video, scaled to fit above the bar
    bar = [shot.at(x, 558) for x in range(20, 940, 4)]
    assert any(c[2] > 200 for c in bar)       # the part played, in sky blue: about halfway, after the click
