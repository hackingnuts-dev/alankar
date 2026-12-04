"""The signals pillar's milestone: Dawn Chorus (examples/dawn_chorus), a bird-call identifier written in Alankar,
powered by BirdNET. It is given a made-up cuckoo (no recording of a real bird), and what it says is checked against
Python's own onnxruntime running the same model on the same samples."""

import subprocess
from pathlib import Path

import numpy
import pytest

from alankar.compiler import build
from alankar.tools.install import signals_installed

from test_signals_identify import python_says, write_float_wav  # noqa: E402

pytestmark = pytest.mark.skipif(not signals_installed(),
                                reason="the sound model isn't installed (alankar install signals)")


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "dawn_chorus" / "dawn_chorus.alk"


def cuckoo_calls(seconds: int = 6) -> numpy.ndarray:
    """A made-up cuckoo: 'cu-coo' (630 hertz, then 542, each falling a little), once a second. Not a recording."""
    rate = 32000

    def note(high, sec):
        t = numpy.arange(int(sec * rate)) / rate
        frequency = numpy.linspace(high, high * 0.97, len(t))
        envelope = numpy.minimum(1, numpy.minimum(t / 0.02, (sec - t) / 0.04))
        return 0.3 * envelope * numpy.sin(2 * numpy.pi * numpy.cumsum(frequency) / rate)

    call = numpy.concatenate([note(630, 0.15), numpy.zeros(int(0.1 * rate)), note(630 * 0.86, 0.25)])
    call = numpy.concatenate([call, numpy.zeros(rate - len(call))])
    return numpy.tile(call, seconds).astype(numpy.float32)


def test_milestone_dawn_chorus_names_a_cuckoo(tmp_path):
    samples = cuckoo_calls()
    write_float_wav(tmp_path / "cuckoo.wav", samples)
    source = EXAMPLE.read_text(encoding="utf-8")
    exe = build(source, tmp_path / "dawn_chorus.exe", path=EXAMPLE).exe
    said = subprocess.run([str(exe), "cuckoo.wav", "10"], capture_output=True, timeout=300, cwd=tmp_path)
    lines = said.stdout.decode("utf-8").replace("\r\n", "\n").splitlines()
    assert said.returncode == 0, lines
    assert lines[:2] == ["Dawn Chorus: which birds are singing?",
                         "Powered by BirdNET (BirdNET+ V3.0, by The BirdNET Team, Apache License 2.0)"]
    expected = [(p, n, c) for p, n, c, g in python_says(samples, 10) if g == "Aves"]
    assert [n for _, n, _ in expected] == ["Common Cuckoo", "Common Cuckoo"], expected
    named = [line for line in lines if line.startswith("  0:")]
    assert named == [f"  0:0{3 * p}  Common Cuckoo (Cuculus canorus), {round(c)}% likely" for p, _, c in expected]
    assert lines[-2:] == ["Heard 1 kind of bird:", "  Common Cuckoo, 2 times"]
    # at the usual 50%, a made-up cuckoo isn't enough: it says so, rather than guessing
    usual = subprocess.run([str(exe), "cuckoo.wav"], capture_output=True, timeout=300, cwd=tmp_path)
    assert usual.stdout.decode("utf-8").splitlines()[-1] == ("Something was heard, but no bird I could name with "
                                                             "at least 50% confidence.")
