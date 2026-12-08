"""`alankar bench --documents`: the documents and print pillar's speed test. What each kind of work with documents
costs (making and saving a report of several pages, with English and Hindi text, a picture, a bar chart and a table of
200 rows; making and saving three sheets of address labels; reading the report's text back), in Alankar
(bench/documents.alk) and in C++ (bench/documents.cpp). The PDF writer is Alankar's own C, so the C++ calls the very
same C functions, with the same values, and reads with the same PDFium in the same way: the difference is what the
Alankar language adds around that work. Both print each kind's time for one, then what the work made (the pages of
each PDF, and how many characters of text each has): those must agree. C++ is built with cl /O2. Each program runs
in turn, runs times; for each kind the fastest counts. The picture in the report is made here (a 240 by 120 PNG).
Nothing is printed.
"""

from __future__ import annotations

import struct
import subprocess
import sys
import zlib
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("report", "labels", "read")
NAMES = {"report": "make and save a report", "labels": "make and save 63 labels", "read": "read a report's text"}
FACTS = 4


def picture(path: Path, width: int = 240, height: int = 120) -> None:
    """A PNG made here: a colour gradient."""
    rows = b"".join(b"\0" + b"".join(bytes((x * 255 // width, y * 255 // height, 160)) for x in range(width))
                    for y in range(height))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
                     chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from ..bridges.documents import HERE, SYSTEM_LIBRARIES, common_object, fonts_object, make_object
    from .install import pdfium_folder
    cl, env = msvc_environment()
    pdfium = pdfium_folder()
    objects = [str(common_object()), str(fonts_object()), str(make_object())]
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", "/W0", "/utf-8",
                           f"/I{HERE}", f"/I{pdfium / 'include'}", str(source), *objects, f"/Fe:{exe}",
                           f"/Fo:{exe.with_suffix('.obj')}", "/link", str(pdfium / "lib" / "pdfium.dll.lib"),
                           *SYSTEM_LIBRARIES],
                          capture_output=True, text=True, env=env, cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    lines = printed.replace("\r\n", "\n").strip("\n").splitlines()
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_work(ours: list[str], theirs: list[str]) -> bool:
    return len(ours) == FACTS and ours == theirs and all(line.strip() for line in ours)


def time_kinds(exes: dict[str, Path], runs: int, work: Path) -> dict:
    """Each program run in turn, runs times; the fastest time for each kind. Gives {name: (times, facts)}."""
    best: dict = {}
    facts: dict = {}
    for _ in range(runs):
        for name, exe in exes.items():
            done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=1800, stdin=subprocess.DEVNULL)
            if done.returncode != 0:
                raise BuildError(f"{exe.name} stopped: {(done.stdout + done.stderr).decode('utf-8', 'replace')}"
                                 .strip())
            times, facts[name] = parse(done.stdout.decode("utf-8", "replace"))
            if set(times) != set(KINDS):
                raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
            kept = best.setdefault(name, {})
            for kind, ms in times.items():
                kept[kind] = min(kept.get(kind, float("inf")), ms)
    return {name: (best[name], facts[name]) for name in best}


def run(runs: int, progress=lambda message: None) -> dict:
    from .install import pdfium_installed
    if not pdfium_installed():
        raise BuildError("The speed test reads PDFs back with PDFium, which isn't installed. Run 'alankar install "
                         "documents' first.")
    with bench_folder("documents") as work:
        work = Path(work)
        picture(work / "logo.png")
        progress("Building the Alankar version (it puts pdfium.dll beside it)...")
        build_alankar(BENCH_DIR / "documents.alk", work / "documents.exe")
        progress("Building the C++ version (cl /O2)...")
        build_cpp(BENCH_DIR / "documents.cpp", work / "documents_cpp.exe")
        progress(f"Running documents.exe and documents_cpp.exe in turn, {runs} times each...")
        return time_kinds({name: work / f"{name}.exe" for name in ("documents", "documents_cpp")}, runs, work)


def report(found: dict, runs: int) -> str:
    ours, facts = found["documents"]
    theirs, their_facts = found["documents_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Documents and print speed test on {machine()}: what one of each kind of work with documents costs, "
             f"the fastest of {runs} runs for each. The PDF writer is Alankar's own C, so C++ (cl /O2) calls the same "
             f"C functions with the same values, and reads with the same PDFium: the difference is what the Alankar "
             f"language adds around the work.", "",
             "| Work                      | Alankar      | C++          | Alankar / C++ |",
             "| ---                       | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES[kind]:25} | {a:9.3f} ms | {c:9.3f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':25} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."), ""]
    if same_work(facts, their_facts):
        lines.append(f"Both made the same: a report of {facts[0]} pages with {facts[2]} characters of text, and "
                     f"{facts[1]} sheets of labels with {facts[3]} characters.")
    else:
        lines.append(f"PROBLEM: they made different things: Alankar {facts}, C++ {their_facts}.")
    return "\n".join(lines)


def main(runs: int = 3, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Documents and print speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    ours, theirs = found["documents"], found["documents_cpp"]
    same = same_work(ours[1], theirs[1])
    return 0 if same and sum(ours[0].values()) / sum(theirs[0].values()) <= TARGET else 1
