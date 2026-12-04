"""The sound and music pillar: notes, chords, tunes and rhythms made as sounds, fading, and the pitch, notes and tempo
heard in a sound. Nothing here plays through the speakers or uses the microphone: sounds are made, measured and saved
in each test's own folder (and deleted with it)."""

import subprocess
import wave
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "examples"


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, folder, name="program", ok=True, arguments=(), typed="") -> list[str]:
    program = folder / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, folder / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe), *arguments], capture_output=True, timeout=300, cwd=folder,
                          input=typed.encode("utf-8"))
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def test_notes_have_the_right_pitch_on_every_instrument(tmp_path):
    shown = run('n is a note "A4" for 1 second\n'
                'show n\'s length\n'
                'p is the pitch of n\n'
                'show p\'s note joined with " " joined with (p\'s hertz rounded)\n'
                'p is the pitch of a note "C4" for 1 second on the organ\nshow p\'s note\n'
                'p is the pitch of a note "Bb3" for 2 beats on the flute\nshow p\'s note\n'
                'p is the pitch of a note "F#5" for 0.5 seconds on the guitar\nshow p\'s note\n'
                'p is the pitch of a note "E2" for 1 second on the plain\nshow p\'s note\n'
                'p is the pitch of a note "G5" for 1 second on the bell\nshow p\'s note\n'
                'n is a note "A4" for 2 beats at 60 beats a minute\nshow n\'s length\n'
                'show the note of 261.63 hertz\n'
                'show the frequency of the note "A5"\n', tmp_path)
    assert shown == ["1", "A4 440", "C4", "A#3", "F#5", "E2", "G5", "2", "C4", "880"]


def test_chords_tunes_and_what_is_heard_in_them(tmp_path):
    shown = run('c is a chord "C major" for 1 second on the organ\n'
                'for each f in the frequencies of c:\n'
                '    if f\'s strength is more than minus 30:\n'
                '        show the note of f\'s hertz\n'
                'tune is a tune "C4 D4 E4:2 | - G4:1/2 A4:1/2 [C4 E4 G4]:2 [A minor]" on the flute at 120 beats a minute\n'
                'show tune\'s length\n'
                'for each n in the notes in tune:\n'
                '    show n\'s note joined with " " joined with (n\'s start with 1 decimal places) joined with " " '
                'joined with (n\'s length with 1 decimal places)\n', tmp_path)
    assert {"C4", "E4", "G4"} <= set(shown[:shown.index("4.5")])
    heard = shown[shown.index("4.5") + 1:]
    assert [line.split()[0] for line in heard][:5] == ["C4", "D4", "E4", "G4", "A4"], heard  # (a melody's notes)
    starts = [float(line.split()[1]) for line in heard]
    assert abs(starts[1] - 0.5) <= 0.05 and abs(starts[2] - 1.0) <= 0.05 and abs(starts[3] - 2.5) <= 0.05


def test_the_tempo_of_a_rhythm(tmp_path):
    shown = run('bar is a rhythm "k.h.s.h.K.h.s.h." at 100 beats a minute\n'
                'four is bar joined with bar joined with bar joined with bar\n'
                'show four\'s length\n'
                'show (the tempo of four) rounded\n'
                'show (the tempo of a rhythm "x.x.x.x.x.x.x.x.x.x.x.x.x.x.x.x." on the snare at 90 beats a minute) rounded\n'
                'show the tempo of a note "A4" for 1 second\n', tmp_path)
    assert shown == ["19.2", "100", "90", "0"]


def test_mixing_fading_and_saving(tmp_path):
    shown = run('tune is a tune "C4 E4 G4 C5" on the piano\n'
                'drums is a rhythm "k.h.s.h."\n'
                'song is (tune plus drums times 0.5) faded in over 0.5 seconds\n'
                'song is song faded out over 1 second\n'
                'show song\'s length\n'
                'first is the part of song from 0 to 0.1 seconds\n'
                'middle is the part of song from 0.6 to 0.7 seconds\n'
                'last is the part of song from 1.9 to 2 seconds\n'
                'show first\'s loudness is less than middle\'s loudness\n'
                'show last\'s loudness is less than minus 40\n'
                'save song to "song.wav"\n'
                'back is a sound from "song.wav"\n'
                'show back\'s length\n', tmp_path)
    assert shown == ["2", "yes", "yes", "2"]
    with wave.open(str(tmp_path / "song.wav")) as saved:
        assert (saved.getnchannels(), saved.getframerate(), saved.getsampwidth()) == (1, 32000, 2)
        assert saved.getnframes() == 64000


def test_the_same_notes_make_the_same_sound(tmp_path):
    shown = run('a is a tune "C4 E4 [G minor]:2" on the guitar\n'
                'b is a tune "C4 E4 [G minor]:2" on the guitar\n'
                'save a to "a.wav"\nsave b to "b.wav"\n', tmp_path)
    assert shown == []
    assert (tmp_path / "a.wav").read_bytes() == (tmp_path / "b.wav").read_bytes()


def test_silence_has_no_pitch(tmp_path):
    shown = run('p is the pitch of a silence for 1 second\n'
                'show "[" joined with p\'s note joined with "] " joined with p\'s hertz\n'
                'show the length of the notes in a noise for 1 second\n', tmp_path)
    assert shown == ["[] 0", "0"]


def test_wrong_music_is_found_before_it_runs():
    assert "isn't a note" in problem('n is a note "H4" for 1 beat\n')
    assert "isn't an instrument" in problem('n is a note "A4" for 1 beat on the kazoo\n')
    assert "isn't a drum" in problem('r is a rhythm "k.s." on the piano\n')
    assert "needs a sound" in problem('show the pitch of "A4"\n')
    assert "needs a sound" in problem('x is "a" faded out over 2 seconds\n')
    assert "isn't a note" in problem('show the frequency of the note "do"\n')


@pytest.mark.parametrize("source, said", [
    ('x is a chord "C mega" for 1 beat', "isn't a chord"),
    ('x is a tune "C4 D4 X4"', "\"X4\" in the tune isn't a note"),
    ('x is a tune "C4:zero"', "doesn't say how many beats"),
    ('x is a tune "[C4 E4"', "without a ']'"),
    ('x is a rhythm "k.q."', "'q' isn't part of a rhythm"),
    ('x is a note "A4" for 2 beats at 1000 beats a minute', "from 20 to 400 beats a minute"),
    ('x is a note "A4" for 0 seconds', "lasts more than 0"),
    ('show the note of 0 hertz', "Notes go from about 8"),
])
def test_wrong_music_found_while_running(tmp_path, source, said):
    shown = run(source + "\n", tmp_path, ok=False)
    assert any(said in line for line in shown), shown


def test_the_milestones(tmp_path):
    for name in ("little_tune", "tuner"):
        analysis = analyse((EXAMPLES / name / f"{name}.alk").read_text(encoding="utf-8"))
        assert not analysis.problems, analysis.problems
    tone = 'save a note "A4" for 1 second on the flute joined with a note "C5" for 1 second on the flute to "sung.wav"\n'
    run(tone, tmp_path, "make")
    source = (EXAMPLES / "tuner" / "tuner.alk").read_text(encoding="utf-8")
    shown = run(source, tmp_path, "tuner", arguments=["sung.wav"])
    notes = [line.split()[0] for line in shown if line.startswith("   ") and "hertz" in line]
    assert notes == ["A4", "A4", "C5", "C5"], shown
    assert all("in tune" in line for line in shown if "hertz" in line)
    (tmp_path / "sung.wav").unlink()  # (the recording made for the test is deleted, as recordings are)
