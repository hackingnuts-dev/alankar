"""`alankar bench --security`: the security and encryption pillar's speed test. What each kind of secret work costs
(a SHA-256 fingerprint of a 16 MB file, encrypting and decrypting it with a password, signing it and checking the
signature, protecting a password for storing, a new key pair, a random key), in Alankar (bench/security.alk) and in
C++ (bench/security.cpp), which calls the same library, libsodium, directly and writes the same encrypted layout.
Both print each kind's time for one, then what the work gave (the file's SHA-256, the decrypted copy's, whether the
signature checks out, whether the password matches): those must agree, and the decrypted copy must be the file. C++
is built with cl /O2 against the same libsodium. For each kind the fastest of the runs counts; Alankar is judged on
the time for one of every kind.
"""

from __future__ import annotations

import hashlib
import random
import subprocess
import sys
from pathlib import Path

from ..errors import BuildError
from .bench import microsofts_objects, BENCH_DIR, TARGET, bench_folder, build_alankar, machine

KINDS = ("fingerprint", "encrypt", "decrypt", "sign", "check", "protect", "key_pair", "random_key")
NAMES = {"fingerprint": "SHA-256 of 16 MB", "encrypt": "encrypt 16 MB", "decrypt": "decrypt 16 MB",
         "sign": "sign 16 MB", "check": "check its signature", "protect": "protect a password",
         "key_pair": "a new key pair", "random_key": "a random key"}
FACTS = 4   # (the file's SHA-256, the decrypted copy's, the signature checks out, the password matches)
SIZE = 16 * 1024 * 1024


def data_file(folder: Path) -> str:
    """The 16 MB file both encrypt, sign and fingerprint (the same bytes every time); its SHA-256."""
    data = random.Random(2026).randbytes(SIZE)
    (folder / "data.bin").write_bytes(data)
    return hashlib.sha256(data).hexdigest()


@microsofts_objects
def build_cpp(source: Path, exe: Path) -> None:
    from ..backend.msvc_linker import msvc_environment
    from .install import sodium_folder
    cl, env = msvc_environment()
    sodium = sodium_folder(by_microsoft=True)  # (its C++ is built by Microsoft's compiler)
    done = subprocess.run([str(cl), "/nologo", "/O2", "/EHsc", "/std:c++17", "/MT", f"/I{sodium / 'include'}",
                           str(source), f"/Fe:{exe}", f"/Fo:{exe.with_suffix('.obj')}", "/link",
                           str(sodium / "lib" / "libsodium.lib")], capture_output=True, text=True, env=env,
                          cwd=exe.parent)
    if done.returncode != 0:
        raise BuildError(f"cl couldn't build {source.name}:\n{done.stdout}{done.stderr}".strip())


def parse(printed: str) -> tuple[dict[str, float], list[str]]:
    """Each kind's milliseconds for one, and the facts that follow."""
    lines = printed.replace("\r\n", "\n").strip().splitlines()
    times = {}
    for line in lines[:len(KINDS)]:
        kind, _, value = line.partition(" ")
        times[kind] = float(value)
    return times, lines[len(KINDS):]


def same_work(ours: list[str], theirs: list[str], expected: str | None = None) -> bool:
    """The same fingerprint, a decrypted copy that is the file, a signature that checks out, a password that matches."""
    if len(ours) != FACTS or ours != theirs:
        return False
    file_hash, copy_hash, checks, matches = ours
    return file_hash == copy_hash and checks == matches == "yes" and (expected is None or file_hash == expected)


def time_kinds(exe: Path, runs: int, work: Path) -> tuple[dict[str, float], list[str]]:
    best: dict[str, float] = {}
    facts: list[str] = []
    for _ in range(runs):
        done = subprocess.run([str(exe)], capture_output=True, cwd=work, timeout=900)
        if done.returncode != 0:
            raise BuildError(f"{exe.name} stopped: {done.stderr.decode(errors='replace')}".strip())
        times, facts = parse(done.stdout.decode("utf-8", "replace"))
        if set(times) != set(KINDS):
            raise BuildError(f"{exe.name} didn't time every kind of work: {sorted(times)}")
        for kind, ms in times.items():
            best[kind] = min(best.get(kind, float("inf")), ms)
    return best, facts


def run(runs: int, progress=lambda message: None) -> dict:
    with bench_folder("security") as work:
        work = Path(work)
        progress("Writing the 16 MB file both work on...")
        expected = data_file(work)
        progress("Building the C++ version (cl /O2, with libsodium)...")
        build_cpp(BENCH_DIR / "security.cpp", work / "security_cpp.exe")
        progress("Building the Alankar version...")
        build_alankar(BENCH_DIR / "security.alk", work / "security.exe")
        found = {"expected": expected}
        for name in ("security", "security_cpp"):
            progress(f"Running {name}.exe {runs} times...")
            found[name] = time_kinds(work / f"{name}.exe", runs, work)
    return found


def report(found: dict, runs: int) -> str:
    ours, facts = found["security"]
    theirs, their_facts = found["security_cpp"]
    alankar, cpp = sum(ours.values()), sum(theirs.values())
    ratio = alankar / cpp
    lines = [f"Security speed test on {machine()}: what one of each kind of secret work costs, the fastest of {runs} "
             "runs for each; C++ (cl /O2) calls the same library, libsodium, directly.", "",
             "| Work                 | Alankar      | C++          | Alankar / C++ |",
             "| ---                  | ---:         | ---:         | ---:          |"]
    for kind in KINDS:
        a, c = ours[kind], theirs[kind]
        lines.append(f"| {NAMES.get(kind, kind):20} | {a:9.4f} ms | {c:9.4f} ms | {a / c:13.2f} |")
    lines += [f"| {'one of each':20} | {alankar:9.3f} ms | {cpp:9.3f} ms | {ratio:13.2f} |", "",
              f"One of every kind takes Alankar {ratio:.2f} times as long as C++ "
              + (f"(the target is within {TARGET:.2f}: met)." if ratio <= TARGET else
                 f"(the target is within {TARGET:.2f}: NOT met)."),
              "Both did the same work: the same SHA-256 of the file, a decrypted copy that is the file exactly, a "
              "signature that checks out and a password that matches." if
              same_work(facts, their_facts, found.get("expected")) else
              f"PROBLEM: they gave different results: Alankar {facts}, C++ {their_facts}."]
    return "\n".join(lines)


def main(runs: int = 5, markdown: Path | None = None) -> int:
    found = run(runs, progress=lambda message: print(message, file=sys.stderr, flush=True))
    text = report(found, runs)
    print(text)
    if markdown:
        markdown.write_text("# Security speed test: Alankar and C++\n\n" + text + "\n", encoding="utf-8",
                            newline="\n")
    same = same_work(found["security"][1], found["security_cpp"][1], found["expected"])
    return 0 if same and sum(found["security"][0].values()) / sum(found["security_cpp"][0].values()) <= TARGET else 1
