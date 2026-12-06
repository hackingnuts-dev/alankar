"""The signals pillar: naming what is heard, with the BirdNET+ V3.0 model ("Powered by BirdNET") run by ONNX
Runtime.

Checked against Python's own onnxruntime (the same version) running the same model on the same samples, so the
bridge's cutting into 3-second pieces, its quiet pieces left out, and its scores are each checked. No recording of
any bird or person is used: the sounds are made by the test (noise, tones, sweeps).
"""

import csv
import subprocess
import sys
import wave
from pathlib import Path

import numpy
import pytest

from alankar.compiler import analyse, build
from alankar.tools.install import signals_installed, sound_model_folder

pytestmark = pytest.mark.skipif(not signals_installed(),
                                reason="the sound model isn't installed (alankar install signals)")


def run(source, tmp_path, name="program", ok=True) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=tmp_path)
    output = (done.stdout + (b"" if ok else done.stderr)).decode("utf-8").replace("\r\n", "\n")
    assert (done.returncode == 0) == ok, output + done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def write_float_wav(path: Path, samples: numpy.ndarray, rate: int = 32000) -> None:
    """A 32-bit decimal WAV file, so the program reads exactly these samples."""
    data = samples.astype("<f4").tobytes()
    head = (b"RIFF" + (36 + len(data)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
            + (3).to_bytes(2, "little") + (1).to_bytes(2, "little") + rate.to_bytes(4, "little")
            + (rate * 4).to_bytes(4, "little") + (4).to_bytes(2, "little") + (32).to_bytes(2, "little")
            + b"data" + len(data).to_bytes(4, "little"))
    path.write_bytes(head + data)


def python_says(samples: numpy.ndarray, least: float):
    """What Python's onnxruntime says for the same samples, cut the same way: (piece, English name, percent)."""
    onnxruntime = pytest.importorskip("onnxruntime")
    folder = sound_model_folder()
    labels = [line.split("\t") for line in (folder / "labels.txt").read_text(encoding="utf-8").splitlines()]
    session = onnxruntime.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"])
    piece = 96000
    pieces = []
    for p in range(0, len(samples), piece):
        chunk = numpy.zeros(piece, numpy.float32)
        part = samples[p:p + piece]
        chunk[:len(part)] = part
        if 10 * numpy.log10(numpy.mean(part.astype(numpy.float64) ** 2) + 1e-30) >= -70:
            pieces.append((p // piece, chunk))
    if not pieces:
        return []
    scores = session.run(["predictions"], {"input": numpy.stack([c for _, c in pieces])})[0]
    found = []
    for (number, _), row in zip(pieces, scores):
        for k in numpy.argsort(-row, kind="stable"):
            if row[k] < least / 100:
                break
            found.append((number, labels[k][1], round(float(row[k]) * 100, 1), labels[k][2]))
    return found


def made_sounds() -> numpy.ndarray:
    """9 seconds: a sweep with noise, a silent piece (left out), a warbling tone."""
    rate = 32000
    t = numpy.arange(3 * rate) / rate
    rng = numpy.random.default_rng(7)
    sweep = 0.2 * numpy.sin(2 * numpy.pi * (2000 * t + 600 * t ** 2)) + 0.02 * rng.standard_normal(len(t))
    warble = 0.25 * numpy.sin(2 * numpy.pi * 4000 * t + 8 * numpy.sin(2 * numpy.pi * 12 * t))
    return numpy.concatenate([sweep, numpy.zeros(3 * rate), warble]).astype(numpy.float32)


def test_scores_match_pythons_onnxruntime_on_the_same_samples(tmp_path):
    samples = made_sounds()
    write_float_wav(tmp_path / "made.wav", samples)
    lines = run('clip is a sound from "made.wav"\n'
                'for each s in the sounds in clip with at least 1 percent confidence:\n'
                '    show s\'s start\n    show s\'s name\n    show s\'s confidence\n    show s\'s group\n', tmp_path)
    ours = [(int(float(lines[i])) // 3, lines[i + 1], float(lines[i + 2]), lines[i + 3])
            for i in range(0, len(lines), 4)]
    theirs = python_says(samples, 1)
    assert theirs, "the made sounds should give some scores above 1%"
    assert [(p, n, g) for p, n, _, g in ours] == [(p, n, {"Aves": "bird", "Insecta": "insect", "Amphibia":
                                                           "amphibian", "Mammalia": "mammal"}.get(g, g if g in (
        "fish", "reptile") else "other sound")) for p, n, _, g in theirs]
    for (_, name, a, _), (_, _, b, _) in zip(ours, theirs):
        assert abs(a - b) <= 0.15, (name, a, b)
    assert 1 not in {p for p, *_ in ours}  # (the silent piece is left out)


def test_the_birds_in_a_sound_are_only_birds_and_silence_has_none(tmp_path):
    samples = made_sounds()
    write_float_wav(tmp_path / "made.wav", samples)
    lines = run('clip is a sound from "made.wav"\n'
                'birds is the birds in clip with at least 1 percent confidence\n'
                'for each b in birds:\n    show b\'s group\n'
                'show the length of birds is the length of the birds in clip with at least 1 percent confidence\n'
                'show the length of the sounds in a silence for 10 seconds with at least 0.1 percent confidence\n'
                'show the length of the birds in a noise for 3 seconds at minus 80 decibels\n', tmp_path)
    *groups, same, silence, faint = lines
    expected = [n for p, n, _, g in python_says(samples, 1) if g == "Aves"]
    assert len(groups) == len(expected) and set(groups) <= {"bird"}
    assert (same, silence, faint) == ("yes", "0", "0")


def test_the_usual_confidence_is_50_percent(tmp_path):
    lines = run("music is a tone of 3000 hertz for 3 seconds at minus 10 decibels\n"
                "show the length of the sounds in music\n"
                "show the length of the sounds in music with at least 20 percent confidence\n"
                "heard is item 1 of the sounds in music with at least 20 percent confidence\n"
                "show heard's name\nshow heard's scientific name\nshow heard's end\n", tmp_path)
    assert lines[:2] == ["0", "1"] and lines[2:4] == ["Music", "Music"] and lines[4] == "3", lines


def test_the_model_and_every_notice_go_next_to_the_program(tmp_path):
    run("show the length of the birds in a silence for 1 second\n", tmp_path, name="quiet")
    assert (tmp_path / ("libonnxruntime.so.1" if sys.platform.startswith("linux") else "onnxruntime.dll")).exists()
    folder = tmp_path / "sound-model"
    for name in ("model.onnx", "labels.txt", "MODEL_LICENSE.txt", "ACCEPTABLE_USE.txt", "NOTICE.txt",
                 "ONNXRUNTIME-LICENSE.txt", "ONNXRUNTIME-ThirdPartyNotices.txt"):
        assert (folder / name).exists(), name
    notice = (folder / "NOTICE.txt").read_text(encoding="utf-8")
    assert notice.startswith("Powered by BirdNET") and "Apache License 2.0" in notice
    assert "not made or endorsed by the BirdNET team" in notice
    assert "Apache License" in (folder / "MODEL_LICENSE.txt").read_text(encoding="utf-8")
    assert len((folder / "labels.txt").read_text(encoding="utf-8").splitlines()) == 11725


def test_without_the_model_folder_the_program_says_so(tmp_path):
    run("show the length of the birds in a tone of 500 hertz for 1 second\n", tmp_path, name="moved")
    import shutil
    shutil.rmtree(tmp_path / "sound-model")
    done = subprocess.run([str(tmp_path / "moved.exe")], capture_output=True, timeout=60, cwd=tmp_path)
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    assert done.returncode != 0 and "sound-model next to this program" in said


def test_a_confidence_that_isnt_a_percentage_is_refused(tmp_path):
    said = "\n".join(run("show the birds in a tone of 500 hertz for 1 second with at least 150 percent confidence\n",
                         tmp_path, ok=False))
    assert "percentage from 0 to 100" in said
    assert "needs a sound" in str(analyse('show the birds in "x.wav"\n').problems[0])


def test_the_labels_were_made_from_the_pinned_labels_file():
    """labels.txt has, for each score in order, the scientific name, English name and taxon group of the CSV."""
    from alankar.tools.install import cache_folder, signals_pinned
    model = signals_pinned()["birdnet"]
    source = cache_folder() / f"birdnet-{model['version']}-{model['labels']}"
    if not source.exists():
        pytest.skip("the labels file isn't in the download cache")
    with open(source, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    made = [line.split("\t") for line in (sound_model_folder() / "labels.txt").read_text(encoding="utf-8").splitlines()]
    assert made == [[r["scientific_name"], r["common_name_en"] or r["common_name"], r["taxon_group"]] for r in rows]



def test_the_pinned_files_and_installing_again_changes_nothing():
    from alankar.tools.install import install_signals, onnxruntime_download, signals_pinned, sound_model_downloads
    pinned = signals_pinned()
    assert pinned["birdnet"]["credit"] == "Powered by BirdNET" and "Apache" in pinned["birdnet"]["licence"]
    for download in [onnxruntime_download(), *sound_model_downloads()]:
        assert len(download.sha256) == 64 and download.size > 0 and download.url.startswith("https://")
    assert [d.md5 for d in sound_model_downloads()] == [f["md5"] for f in pinned["birdnet"]["files"]]
    said = []
    assert install_signals(yes=True, say=lambda *a, **k: said.append(" ".join(map(str, a)))) == 0
    assert "already installed" in said[0] and "Powered by BirdNET" in said[-1]
