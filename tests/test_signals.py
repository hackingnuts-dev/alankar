"""The signals pillar: sounds from WAV files and made up (tones, sweeps, noise, silence), their frequencies and their
events; the microphone.

Checked against things that don't depend on the bridge: frequencies against numpy's FFT and against the tones'
own frequencies, WAV files against Python's wave module, events against where the tones were put. No recording
of anyone is used: every sound here is made by the test. The microphone test runs only when
ALANKAR_TEST_MICROPHONE=1 (someone at the computer has agreed to it); it keeps nothing.
"""

import math
import os
import struct
import subprocess
import wave
from pathlib import Path

import numpy
import pytest

from alankar.compiler import analyse, build, check_source
from alankar.errors import AlankarError


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, name="program", ok=True) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=120, cwd=tmp_path)
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def numbers(lines) -> list[float]:
    return [float(line) for line in lines]


def write_wav(path, samples, rate, channels=1, width=2):
    """A WAV file written by Python's wave module (samples: one list per channel, from -1 to 1)."""
    frames = bytearray()
    top = 2 ** (8 * width - 1) - 1
    for i in range(len(samples[0])):
        for c in range(channels):
            v = max(-top - 1, min(top, round(samples[c][i] * top)))
            frames += v.to_bytes(width, "little", signed=True) if width > 1 else bytes([v + 128])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def test_a_tones_frequency_and_loudness_are_found(tmp_path):
    source = "".join(f"t is a tone of {hertz} hertz for 1 second at minus {db} decibels\n"
                     f"show the strongest frequency of t\nshow t's loudness\n"
                     f"top is item 1 of the frequencies of t\nshow top's strength\n"
                     for hertz, db in ((100, 6), (440, 12), (1234.5, 20), (8000, 30)))
    found = numbers(run(source, tmp_path))
    for (hertz, db), (heard, loudness, strength) in zip(((100, 6), (440, 12), (1234.5, 20), (8000, 30)),
                                                        zip(found[0::3], found[1::3], found[2::3])):
        assert abs(heard - hertz) < 0.5, (hertz, heard)
        assert abs(loudness + db) < 0.02, (db, loudness)
        assert abs(strength + db) < 0.5, (db, strength)


def test_the_frequencies_of_two_tones_together_strongest_first(tmp_path):
    lines = run("both is a tone of 300 hertz for 1 second plus a tone of 2500 hertz for 1 second at minus 30 "
                "decibels\nfor each f in the frequencies of both:\n    show f's hertz\n    show f's strength\n",
                tmp_path)
    found = numbers(lines)
    assert len(found) == 4, lines
    assert abs(found[0] - 300) < 0.5 and abs(found[1] + 12) < 0.5
    assert abs(found[2] - 2500) < 0.5 and abs(found[3] + 30) < 0.5


def test_frequencies_agree_with_numpy(tmp_path):
    """A WAV file of three tones written by Python: its peaks against numpy's FFT of the same samples."""
    rate = 44100
    t = numpy.arange(rate * 2) / rate
    wave_ = 0.4 * numpy.sin(2 * math.pi * 523.25 * t) + 0.2 * numpy.sin(2 * math.pi * 1760 * t) \
        + 0.05 * numpy.sin(2 * math.pi * 6000 * t)
    write_wav(tmp_path / "chord.wav", [wave_.tolist()], rate)
    lines = run('chord is a sound from "chord.wav"\nfor each f in the frequencies of chord:\n    show f\'s hertz\n',
                tmp_path)
    heard = numbers(lines)
    spectrum = numpy.abs(numpy.fft.rfft(wave_ * numpy.hanning(len(wave_)), n=1 << 20))
    hertz = numpy.fft.rfftfreq(1 << 20, 1 / rate)
    peaks = []
    for i in numpy.argsort(spectrum)[::-1]:  # (the strongest first, each at least 50 hertz from those before)
        if all(abs(hertz[i] - p) > 50 for p in peaks):
            peaks.append(hertz[i])
        if len(peaks) == 3:
            break
    assert len(heard) == 3 and len(peaks) == 3, (heard, peaks)
    for ours, theirs in zip(heard, peaks):
        assert abs(ours - theirs) < 1.0, (heard, peaks)


def test_events_are_found_where_the_tones_were_put(tmp_path):
    lines = run("quiet is a silence for 1 second\n"
                "clip is quiet joined with a tone of 440 hertz for 0.5 seconds joined with quiet joined with a tone "
                "of 3000 hertz for 0.25 seconds at minus 30 decibels joined with a silence for 0.5 seconds\n"
                "for each e in the events in clip:\n    show e's start\n    show e's end\n    show e's frequency\n"
                "    show e's loudness\n",
                tmp_path)
    found = numbers(lines)
    assert len(found) == 8, lines
    first, second = found[:4], found[4:]
    assert abs(first[0] - 1.0) <= 0.02 and abs(first[1] - 1.5) <= 0.02 and abs(first[2] - 440) < 1
    assert abs(first[3] + 12) < 0.3
    assert abs(second[0] - 2.5) <= 0.02 and abs(second[1] - 2.75) <= 0.02 and abs(second[2] - 3000) < 2
    assert abs(second[3] + 30) < 0.3


def test_events_above_background_noise_and_none_in_silence_or_noise_alone(tmp_path):
    lines = run("hiss is a noise for 3 seconds at minus 50 decibels\n"
                "calls is a silence for 1 second joined with a sweep from 2000 to 4000 hertz for 0.3 seconds at "
                "minus 20 decibels joined with a silence for 1 second\n"
                "heard is the events in (hiss plus calls)\n"
                "show the length of heard\nfirst is item 1 of heard\nshow first's start\n"
                "show the length of the events in a silence for 2 seconds\n"
                "show the length of the events in hiss\n", tmp_path)
    assert lines[0] == "1" and abs(float(lines[1]) - 1.0) <= 0.03 and lines[2:] == ["0", "0"], lines


def test_a_noise_is_as_loud_as_asked_and_the_same_every_run(tmp_path):
    source = "hiss is a noise for 2 seconds at minus 20 decibels\nshow hiss's loudness\nsave hiss to \"hiss.wav\"\n"
    lines = run(source, tmp_path)
    assert abs(float(lines[0]) + 20) < 0.05
    first = (tmp_path / "hiss.wav").read_bytes()
    run(source, tmp_path)
    assert (tmp_path / "hiss.wav").read_bytes() == first


def test_a_saved_sound_is_a_wav_file_python_reads_back(tmp_path):
    run('beep is a tone of 1000 hertz for 0.5 seconds at minus 9 decibels\nsave beep to "beep.wav"\n', tmp_path)
    with wave.open(str(tmp_path / "beep.wav")) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 32000, 16000)
        samples = struct.unpack(f"<{w.getnframes()}h", w.readframes(w.getnframes()))
    amplitude = 10 ** (-9 / 20) * math.sqrt(2)
    for i in range(0, 16000, 97):
        assert abs(samples[i] / 32768 - amplitude * math.sin(2 * math.pi * 1000 * i / 32000)) < 2 / 32768


def test_wav_files_of_other_kinds_are_read_with_their_channels_averaged(tmp_path):
    rate = 44100
    left = [0.5 * math.sin(2 * math.pi * 700 * i / rate) for i in range(rate)]
    right = [0.5 * math.sin(2 * math.pi * 700 * i / rate) for i in range(rate)]
    write_wav(tmp_path / "stereo24.wav", [left, right], rate, channels=2, width=3)
    write_wav(tmp_path / "mono8.wav", [left], 8000 * 2, channels=1, width=1)
    lines = run('a is a sound from "stereo24.wav"\nshow a\'s rate\nshow a\'s length\nshow the strongest frequency '
                'of a\nshow a\'s loudness\nb is a sound from "mono8.wav"\nshow b\'s rate\n', tmp_path)
    assert lines[0] == "44100" and lines[1] == "1" and abs(float(lines[2]) - 700) < 0.5
    assert abs(float(lines[3]) - 20 * math.log10(0.5 / math.sqrt(2))) < 0.05 and lines[4] == "16000"


def test_joining_mixing_and_parts_of_sounds_at_different_rates(tmp_path):
    rate = 44100
    write_wav(tmp_path / "a.wav", [[0.3 * math.sin(2 * math.pi * 1500 * i / rate) for i in range(rate)]], rate)
    lines = run('a is a sound from "a.wav"\nb is a tone of 500 hertz for 0.5 seconds\n'
                'joined is a joined with b\nshow joined\'s rate\nshow joined\'s length\n'
                'show the strongest frequency of the part of joined from 1 to 1.5 seconds\n'
                'mixed is b plus a\nshow mixed\'s rate\nshow mixed\'s length\n'
                'show the length of the frequencies of mixed\n'
                'louder is b times 2\nshow louder\'s loudness minus b\'s loudness\n'
                'softer is 0.5 times b\nshow softer\'s loudness\n', tmp_path)
    assert lines[:2] == ["44100", "1.5"], lines
    assert abs(float(lines[2]) - 500) < 0.5          # (b, made at 32,000, at 44,100 a second: still 500 hertz)
    assert lines[3:6] == ["32000", "1", "2"]
    assert abs(float(lines[6]) - 6.02) < 0.02 and abs(float(lines[7]) + 18.02) < 0.02


def test_mistakes_are_explained(tmp_path):
    assert "needs a number" in problem('t is a tone of "high" hertz for 1 second\n')
    assert "needs a sound" in problem('show the events in "clip.wav"\n')
    assert "WAV file" in problem('t is a tone of 440 hertz for 1 second\nsave t to "t.mp3"\n')
    assert "With sounds, 'minus'" in problem('t is a tone of 440 hertz for 1 second\nshow t minus t\n')
    assert "With sounds" in problem('t is a tone of 440 hertz for 1 second\nshow t plus 2\n')
    (tmp_path / "not.wav").write_text("hello")
    stops = {'s is a sound from "not.wav"': "isn't a WAV file",
             's is a sound from "missing.wav"': "couldn't be opened",
             't is a tone of 440 hertz for 1 second\nshow the part of t from 2 to 3 seconds': "before its end",
             'show a tone of 20000 hertz for 1 second': "from 0 to 16000 hertz",
             'show a silence for 0 seconds': "longer than 0 seconds"}
    for n, (source, said) in enumerate(stops.items()):
        assert said in "\n".join(run(source + "\n", tmp_path, name=f"stops{n}", ok=False)), source


def test_names_that_are_ordinary_words_still_work(tmp_path):
    lines = run("tone is 3\nnoise is \"loud\"\nevents is a list of 1, 2\nshow tone\nshow noise\nshow the length of events\n",
                tmp_path)
    assert lines == ["3", "loud", "2"]


def test_only_for_windows_for_now():
    from alankar.compiler import translate
    with pytest.raises(AlankarError, match="only be recorded and examined in a program built for Windows"):
        translate(check_source("show a tone of 440 hertz for 1 second's length\n"), target="web")


FAKE_MODES = {
    # mode: (opened through waveIn, through WASAPI, what was asked of WASAPI, the note shown)
    "wavein 1": (1, 0, None, False),
    "wavein 3": (1, 0, None, False),
    "raw": (0, 1, "asked for raw: yes; as: media", False),
    "raw-unsupported": (0, 1, "asked for raw: no; as: media", True),
    "raw-refused": (0, 1, "asked for raw: no; as: media", True),
    "switch": (2, 1, "asked for raw: yes; as: media", False),
}


@pytest.mark.windows_only("Windows' waveIn and WASAPI, against a fake microphone (Linux's microphone, through the "
                           "sound server, is tested with a made-up one in tests/test_speech.py)")
@pytest.mark.parametrize("mode", list(FAKE_MODES))
def test_every_recording_from_a_fake_microphone_has_its_sound_in_order(mode):
    """The bridge's microphone code against a fake microphone (tests/fake_microphone.c; no real one): half seconds
    one after another, as the tuner records them, with work in between, each checked sample for sample against
    what the microphone heard, so a recording that is silent, short, late or out of order is caught, not only the
    first. Through waveIn ('a recording', cleaned up for a voice) with one buffer handed back at a time and with
    three (some drivers give several); through WASAPI ('a raw recording'), asking for the raw sound as music,
    from a microphone that gives it, one that can't (a note says so) and one that refuses when asked; and
    switching from one to the other and back."""
    from alankar.bridges.build import compile_once
    here = Path(__file__).resolve().parent
    bridge = here.parent / "alankar" / "bridges" / "signals" / "signals_bridge.c"
    exe = compile_once(here / "fake_microphone.c", ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/fp:precise"],
                       output_suffix=".exe", link_flags=["winmm.lib", "ole32.lib"],
                       fingerprint_extra=bridge.read_text(encoding="utf-8"), named="fake_microphone.exe")
    done = subprocess.run([str(exe), *mode.split()], capture_output=True, text=True, timeout=60)
    lines = done.stdout.splitlines()
    assert done.returncode == 0 and lines[-1] == "ok", done.stdout + done.stderr
    wave_in, wasapi, asked, noted = FAKE_MODES[mode]
    assert len([line for line in lines if line.startswith("recording ")]) in (9, 10), lines
    assert f"waveIn opened: {wave_in}" in lines and f"WASAPI opened: {wasapi}" in lines, lines
    if asked:
        said = next(line for line in lines if line.startswith("asked for raw"))
        assert said.startswith(asked) and "format and flags: right" in said, said
        assert said.endswith("COM: 1 started, 1 ended"), said
    notes = [line for line in lines if line.startswith("Note: this microphone can't give its raw sound")]
    assert len(notes) == (1 if noted else 0), lines


def test_a_raw_recording_is_read_and_checked():
    """'a raw recording of ... from the microphone' is the pillar's recording, asked for raw; seconds must be a
    number; the tuner records raw."""
    from alankar.reader.tree import SignalValue
    analysis = analyse("clip is a raw recording of 0.5 seconds from the microphone\nshow clip's length\n")
    assert not analysis.problems, analysis.problems
    found = [node for node in signal_nodes_of("clip is a raw recording of 0.5 seconds from the microphone\n")
             if isinstance(node, SignalValue)]
    assert [(node.op, node.values[1].value) for node in found] == [("record", 1)]
    found = [node for node in signal_nodes_of("clip is a recording of 0.5 seconds from the microphone\n")
             if isinstance(node, SignalValue)]
    assert [(node.op, node.values[1].value) for node in found] == [("record", 0)]
    assert "needs a number" in problem('clip is a raw recording of "x" seconds from the microphone\n')
    tuner = (Path(__file__).resolve().parent.parent / "examples" / "tuner" / "tuner.alk").read_text(encoding="utf-8")
    assert "report a raw recording of 0.5 seconds from the microphone" in tuner


def signal_nodes_of(source):
    from alankar.bridges.signals.pillar import signal_nodes
    return list(signal_nodes(check_source(source).sentences))


@pytest.mark.skipif(os.environ.get("ALANKAR_TEST_MICROPHONE") != "1",
                    reason="the microphone is turned on only when someone has agreed (ALANKAR_TEST_MICROPHONE=1)")
def test_the_microphone_records_one_second_after_another(tmp_path):
    """One second, then another straight after: each is a second at 32,000 a second. Nothing is saved."""
    lines = run("first is a recording of 1 second from the microphone\n"
                "second is a recording of 1 second from the microphone\nstop listening\n"
                "show first's length\nshow second's rate\nshow first's loudness is more than minus 120\n",
                tmp_path)
    assert lines == ["1", "32000", "yes"], lines
    assert not list(tmp_path.glob("*.wav"))
