"""The AI pillar: networks made, trained, saved, loaded and asked from Alankar, through LibTorch (PyTorch's C++
core) directly, on the graphics card when there is one. The tests that run a network need 'alankar install ai';
the others don't."""

import os
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from alankar.compiler import analyse, build
from alankar.errors import AlankarError
from alankar.tools.install import libtorch_installed, mnist_installed, mnist_folder, raylib_installed

needs_libtorch = pytest.mark.skipif(not libtorch_installed(), reason="LibTorch isn't installed (alankar install ai)")
needs_digits = pytest.mark.skipif(not (libtorch_installed() and mnist_installed()),
                                  reason="LibTorch or the handwritten digits aren't installed (alankar install ai)")
# (on Linux, a network is asked about a picture read with stb_image, from raylib's source: Windows reads it with WIC)
needs_picture_reading = pytest.mark.skipif(
    sys.platform.startswith("linux") and not raylib_installed(),
    reason="On Linux, pictures are read with stb_image from raylib's source, which isn't installed "
           "(alankar install games)")

TINY = ("low is a list of 0, 0\nhigh is a list of 1, 1\nrows is a list of low, high\nanswers is a list of 0, 1\n"
        "tiny is a data set from rows and answers\n"
        "create a network called small with layers of 2, 4 and 2\n")


def _run(source, tmp_path, env=None, name="program"):
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    return subprocess.run([str(exe)], capture_output=True, timeout=300, cwd=tmp_path,
                          env=None if env is None else {**os.environ, **env})


def _out(result):
    return result.stdout.decode("utf-8").replace("\r\n", "\n")


def _problem(source):
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


# What the reader and checker do (no LibTorch needed)

def test_the_sentences_read_and_check():
    analysis = analyse(TINY + "train small on tiny 3 times, showing progress\ntrain small on tiny once\n"
                       "ask small about low and call it guess\nshow guess plus 1\n"
                       "ask small about a list of 0.5, 0.5\nshow answer\n"
                       "save small to small.net\nload the network from small.net and call it again\n"
                       "show the accuracy of again on tiny plus 1.5\nshow where networks run\n"
                       'ask again about the picture "seven.png" and call it digit\n'
                       "training is the handwritten digits for training\nsizes is a list of 2, 3\n"
                       "create a network called other with layers of sizes\n")
    assert not analysis.problems, analysis.problems


@pytest.mark.parametrize("source, said", [
    ("train low on tiny 3 times\n", "'train' needs a network here, but 'low' is a list of whole numbers"),
    ("train small on low 3 times\n", "needs a data set here"),
    ('ask small about "seven"\n', "needs a list of numbers here"),
    ("create a network called n with layers of 784, 12.5 and 10\n", "needs a list of whole numbers"),
    ("tiny2 is a data set from low and answers\n", "a list of lists of numbers"),
    ('ask small about the picture 7\n', "needs text here"),
    ("use exact decimals\nask small about a list of 0.5, 0.5\n", "can't take exact decimals"),
])
def test_the_wrong_kind_is_refused(source, said):
    assert said in _problem(TINY + source)


def test_networks_can_only_be_built_for_windows(tmp_path):
    from alankar.backend.web import build_for_web
    program = tmp_path / "p.alk"
    program.write_text(TINY + "show small\n", encoding="utf-8")
    with pytest.raises(AlankarError, match="Networks can only be used in a program built for Windows"):
        build_for_web(program.read_text(), program, tmp_path / "web")


@pytest.mark.windows_only("it reads the imports of Windows' own notepad.exe.")
def test_the_imports_of_a_windows_library_are_read():
    from alankar.bridges.pe import imports
    found = [name.lower() for name in imports(Path(os.environ["WINDIR"]) / "System32" / "notepad.exe")]
    assert "user32.dll" in found and "gdi32.dll" in found


# Running networks (LibTorch needed)

@needs_libtorch
def test_a_network_learns_saves_and_loads(tmp_path):
    result = _run(TINY + "train small on tiny 200 times\nask small about high\nshow answer\n"
                  "ask small about low and call it guess\nshow guess\nshow small\nshow tiny\n"
                  "save small to small.net\nload the network from small.net and call it again\n"
                  "ask again about a list of 1.0, 1.0\nshow answer\nshow the accuracy of again on tiny\n", tmp_path)
    lines = _out(result).splitlines()
    assert result.returncode == 0, result.stderr
    assert lines[:2] == ["1", "0"]
    assert lines[2].startswith("a network with layers of 2, 4 and 2, on ")
    assert lines[3] == "2 examples of 2 numbers each"
    assert lines[4:] == ["1", "100"]
    assert (tmp_path / "small.net").exists()


@needs_libtorch
def test_only_the_libraries_it_needs_are_put_next_to_it(tmp_path):
    from alankar.bridges.torch import libraries, libtorch
    if sys.platform.startswith("linux"):  # (libalankar_torch.so and LibTorch's .so files, found there: $ORIGIN)
        result = _run(TINY + "show small\n", tmp_path)
        assert result.returncode == 0, result.stderr
        placed = {p.name for p in tmp_path.glob("*.so*")}
        assert placed == {p.name for p in libraries()}
        assert {"libalankar_torch.so", "libtorch_cpu.so", "libc10.so"} <= placed
        everything = {p.name for p in (libtorch() / "lib").glob("*.so*")}
        assert len(placed) < len(everything) and "libtorchbind_test.so" not in placed
        _run(TINY + "show small\n", tmp_path)  # built again, the ones there are kept
        return
    _run(TINY + "show small\n", tmp_path)
    placed = {p.name for p in tmp_path.glob("*.dll")}
    assert placed == {p.name for p in libraries()}
    assert "alankar_torch.dll" in placed and "torch_cpu.dll" in placed
    from alankar.tools.install import libtorch_pinned   # (CUDA's part only with LibTorch for NVIDIA cards)
    assert ("torch_cuda.dll" in placed) == ("cuda" in libtorch_pinned())
    # (Microsoft's C++ runtime, which LibTorch needs: a clean Windows hasn't got it, so the program carries it)
    assert {"msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"} <= {n.lower() for n in placed}
    from alankar.bridges.torch import tool_environment
    from alankar.bridges.design import runtime_folder
    assert str(runtime_folder()) in tool_environment()["PATH"].split(os.pathsep)
    everything = {p.name for p in (libtorch() / "lib").glob("*.dll")}
    assert len(placed) < len(everything) and "torch_python.dll" not in placed
    _run(TINY + "show small\n", tmp_path)  # built again, the ones there are kept


@needs_libtorch
def test_without_a_graphics_card_it_runs_on_the_processor_and_says_so(tmp_path):
    result = _run(TINY + "show where networks run\ntrain small on tiny 200 times\nask small about high\n"
                  "show answer\nshow small\n", tmp_path, env={"ALANKAR_AI_DEVICE": "processor"})
    assert _out(result).splitlines() == ["the processor", "1", "a network with layers of 2, 4 and 2, on the processor"]
    assert b"Note: networks are running on the processor" in result.stderr


@needs_libtorch
def test_with_a_graphics_card_networks_run_on_it(tmp_path):
    """With an NVIDIA card and LibTorch built for it (on Linux: [libtorch_linux_cuda], NVIDIA's libraries placed
    beside the program, the ones LibTorch loads while it runs included), networks run on the card."""
    from alankar.bridges.torch import libtorch
    from alankar.tools.install import nvidia_card_here
    if sys.platform.startswith("linux"):
        if not (nvidia_card_here() and (libtorch() / "lib" / "libtorch_cuda.so").exists()):
            pytest.skip("no NVIDIA graphics card here, or LibTorch for Linux built for the processor only")
    elif not (libtorch() / "lib" / "torch_cuda.dll").exists() or not nvidia_card_here_windows():
        pytest.skip("no NVIDIA graphics card here")
    result = _run(TINY + "show where networks run\ntrain small on tiny 200 times\nask small about high\n"
                  "show answer\n", tmp_path)
    assert result.returncode == 0, result.stderr
    where, answer = _out(result).splitlines()
    assert where.startswith("the graphics card (NVIDIA ") and answer == "1", where
    assert b"Note:" not in result.stderr
    if sys.platform.startswith("linux"):
        placed = {p.name for p in tmp_path.glob("*.so*")}
        assert {"libtorch_cuda.so", "libcudart.so.13", "libcublas.so.13", "libcudnn.so.9",
                "libcudnn_engines_precompiled.so.9", "libnvrtc-builtins.so.13.2"} <= placed
        assert "libcuda.so.1" not in placed  # (the driver's: the system's own, never copied)


def nvidia_card_here_windows() -> bool:
    import ctypes
    try:
        driver = ctypes.WinDLL("nvcuda.dll")
        count = ctypes.c_int(0)
        return driver.cuInit(0) == 0 and driver.cuDeviceGetCount(ctypes.byref(count)) == 0 and count.value > 0
    except OSError:
        return False


@needs_libtorch
@needs_picture_reading
def test_problems_are_failures_that_try_can_handle(tmp_path):
    result = _run(TINY + 'try to ask small about the picture "missing.png"; if that fails:\n    show "no picture"\n'
                  "try to ask small about a list of 1, 2, 3; if that fails:\n    show \"wrong size\"\n"
                  "try to load the network from nothing.net and call it other; if that fails:\n"
                  "    show \"no file\"\n"
                  "ask small about a list of 1\n", tmp_path)
    assert _out(result).splitlines() == ["no picture", "wrong size", "no file"]
    assert result.returncode != 0
    assert b"The network takes 2 numbers, but it was given 1." in result.stderr


def _png(path: Path, pixels: bytes, invert: bool) -> None:
    rows = b"".join(b"\0" + bytes(255 - p if invert else p for p in pixels[r * 28:(r + 1) * 28]) for r in range(28))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 28, 28, 8, 0, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


@needs_digits
@needs_picture_reading
def test_the_handwritten_digit_reader(tmp_path):
    """The milestone: a network learns the handwritten digits on the graphics card and reads pictures."""
    images = (mnist_folder() / "t10k-images-idx3-ubyte").read_bytes()
    labels = (mnist_folder() / "t10k-labels-idx1-ubyte").read_bytes()
    for i in range(3):  # the first is light on dark, as the digits are; the second dark on light, as on paper
        _png(tmp_path / f"digit{i}.png", images[16 + 784 * i:16 + 784 * (i + 1)], invert=i == 1)
    result = _run("training is the handwritten digits for training\ntesting is the handwritten digits for testing\n"
                  "show testing\ncreate a network called reader with layers of 784, 128 and 10\n"
                  "train reader on training 2 times, showing progress\n"
                  "show the accuracy of reader on testing\nsave reader to digits.net\n"
                  "load the network from digits.net and call it again\n"
                  'ask again about the picture "digit0.png" and call it first\n'
                  'ask again about the picture "digit1.png" and call it second\n'
                  'ask again about the picture "digit2.png" and call it third\n'
                  "show a list of first, second, third\n", tmp_path)
    lines = _out(result).splitlines()
    assert result.returncode == 0, result.stderr
    assert lines[0] == "10000 handwritten digits for testing (pictures of 28 by 28)"
    assert lines[1].startswith("Round 1 of 2: average loss ") and lines[2].startswith("Round 2 of 2")
    assert float(lines[3]) > 95
    assert lines[4] == ", ".join(str(b) for b in labels[8:11])


# 'alankar install ai' (nothing is downloaded by these tests)

def test_the_downloads_are_pinned_with_where_and_when_they_came_from():
    from alankar.tools.install import downloads, pinned
    torch = pinned()["libtorch"]
    assert torch["version"] == "2.12.1" and torch["url"].startswith("https://download.pytorch.org/")
    assert torch["downloaded_on"] and torch["downloaded_from"]
    processor = pinned()["libtorch_cpu"]   # (Windows, built for the processor only)
    assert processor["version"] == torch["version"] and processor["device"] == "cpu" and "cuda" not in processor
    assert processor["url"].startswith("https://download.pytorch.org/libtorch/cpu/libtorch-win-")
    assert processor["size"] == 201827583 and len(processor["sha256"]) == 64 and processor["downloaded_on"]
    for download in downloads():
        assert len(download.sha256) == 64 and int(download.sha256, 16) >= 0 and download.size > 0
    digits = [d for d in downloads() if d.name.startswith("mnist-")]
    assert len(digits) == 4 and all(len(d.md5) == 32 for d in digits)  # torchvision's MD5 for each of the digits' files
    assert all(f["downloaded_on"] for f in pinned()["mnist"]["files"])


def test_linux_s_build_for_graphics_cards_pins_nvidia_s_libraries():
    """LibTorch for Linux with CUDA comes without NVIDIA's libraries: each of their packages is pinned (from PyPI,
    by size and SHA-256), with its licence, and none is GPL."""
    cuda = __import__("alankar.tools.install", fromlist=["pinned"]).pinned()["libtorch_linux_cuda"]
    assert cuda["version"] == pinned_version() and cuda["cuda"] == "13.2"
    assert cuda["url"].startswith("https://download.pytorch.org/libtorch/cu132/")
    names = {n["name"] for n in cuda["nvidia"]}
    assert {"nvidia-cublas", "nvidia-cudnn-cu13", "nvidia-cuda-runtime", "nvidia-nccl-cu13"} <= names
    for package in cuda["nvidia"]:
        assert package["url"].startswith("https://files.pythonhosted.org/") and package["file"].endswith(".whl")
        assert len(package["sha256"]) == 64 and package["size"] > 0
        assert package["licence"] and "GPL" not in package["licence"]


PROCESSOR = {"version": "2.12.1", "device": "cpu", "file": "libtorch-win-shared-with-deps-2.12.1+cpu.zip",
             "url": "https://download.pytorch.org/libtorch/cpu/libtorch-win-shared-with-deps-2.12.1%2Bcpu.zip",
             "size": 201827583, "sha256": "0" * 64, "unpacked_size": 746522648, "what": "LibTorch"}


@pytest.fixture
def windows_choices(tmp_path, monkeypatch):
    """ai.toml as if [libtorch_cpu] were pinned (a stand-in SHA-256), in an empty ALANKAR_HOME, on Windows."""
    from alankar.tools import install
    real = install.pinned()
    monkeypatch.setattr(install, "pinned", lambda: {**real, "libtorch_cpu": PROCESSOR})
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path))
    monkeypatch.delenv("ALANKAR_LIBTORCH", raising=False)
    monkeypatch.setattr(install, "_windows_choice", None)
    monkeypatch.setattr("alankar.platforms.on_linux", lambda: False)
    return install


def _unpacked(install, torch):
    folder = install._folder_of(torch)
    folder.mkdir(parents=True)
    install._marker(folder).write_text(install._stamp_of(torch))
    return folder


def test_windows_uses_the_libtorch_for_nvidia_cards_unless_only_the_processor_s_is_installed(windows_choices):
    install = windows_choices
    assert install.libtorch_pinned() is install.pinned()["libtorch"]   # (neither installed: as before)
    processor = _unpacked(install, PROCESSOR)
    assert processor.name == "2.12.1-cpu"
    assert install.libtorch_pinned() == PROCESSOR and install.libtorch_folder() == processor
    assert install.libtorch_installed()
    _unpacked(install, install.pinned()["libtorch"])   # (both: the one for NVIDIA cards)
    assert install.libtorch_pinned() is install.pinned()["libtorch"]
    assert install.libtorch_folder().name == "2.12.1-cu132"


@pytest.mark.parametrize("card, processor, chosen, said", [
    (False, False, "libtorch_cpu", "There is no NVIDIA graphics card here, so this is LibTorch built for the "
                                   "processor only"),
    (True, False, "libtorch", "There is an NVIDIA graphics card here"),
    (True, True, "libtorch_cpu", None)])
def test_install_ai_on_windows_chooses_by_the_graphics_card(windows_choices, monkeypatch, card, processor, chosen,
                                                            said):
    install = windows_choices
    seen = []
    monkeypatch.setattr(install, "nvidia_card_here", lambda: card)
    monkeypatch.setattr(install, "_install_ai", lambda yes, say, ask: seen.append(install.libtorch_pinned()) or 0)
    told = []
    assert install.install_ai(yes=True, say=told.append, processor=processor) == 0
    assert seen == [install.pinned()[chosen]]
    assert (said is None and not told) or (said is not None and told[0].startswith(said))
    assert install._windows_choice is None


def test_the_bridge_links_cuda_s_libraries_only_with_libtorch_for_nvidia_cards(windows_choices):
    install = windows_choices
    from alankar.bridges import torch
    assert "torch_cuda.lib" in torch._libraries() and torch.KEEP_CUDA in torch._libraries()
    assert "-cu132-" in torch.prebuilt_folder(torch.BRIDGE)
    _unpacked(install, PROCESSOR)
    assert torch._libraries() == ["torch.lib", "torch_cpu.lib", "c10.lib"]
    assert "-cpu-" in torch.prebuilt_folder(torch.BRIDGE)


def pinned_version() -> str:
    from alankar.tools.install import pinned
    return pinned()["libtorch"]["version"]


@pytest.mark.parametrize("content, said", [(b"x" * 4542, "its SHA-256 is"), (b"short", "it is 5 bytes")])
def test_a_download_that_isnt_the_pinned_file_is_deleted_and_stops(tmp_path, content, said):
    from alankar.tools.install import InstallError, check_file, downloads
    labels = next(d for d in downloads() if d.name == "mnist-t10k-labels-idx1-ubyte.gz")
    file = tmp_path / labels.name
    file.write_bytes(content)
    with pytest.raises(InstallError, match=said):
        check_file(labels, file)
    assert not file.exists()


def test_the_pinned_file_passes(tmp_path):
    from alankar.tools.install import check_file, downloads
    labels = next(d for d in downloads() if d.name == "mnist-t10k-labels-idx1-ubyte.gz")
    if not labels.cached.exists():
        pytest.skip("the digits haven't been downloaded")
    copy = tmp_path / labels.name
    copy.write_bytes(labels.cached.read_bytes())
    check_file(labels, copy)


def test_install_says_how_big_and_asks_first(tmp_path, monkeypatch):
    from alankar.tools.install import install_ai
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path))
    monkeypatch.delenv("ALANKAR_LIBTORCH", raising=False)
    said = []
    assert install_ai(say=said.append, ask=lambda question: "no") == 1
    text = "\n".join(said)
    assert re.search(r"That is [\d.]+ [GM]B to download", text) and "Nothing was downloaded." in text  # (Linux's
    #                                                                     LibTorch, for the processor, is 128 MB)
    assert not any(tmp_path.rglob("*.zip"))
