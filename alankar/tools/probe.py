"""Does a program run? Build it and run it for a few seconds, to see that it starts and doesn't stop with a problem
(Fix with AI tries each program it gets this way; see alankar/ai/fixer.py).

    alankar probe game.alk                 build it, run it for 10 seconds, say how it went
    alankar probe game.alk --seconds 30

A game runs hidden, for that many seconds of game time at 60 frames a second, as fast as the computer can draw
them (ALANKAR_GAME_HIDDEN, _FRAMES and _STEP: see games_bridge.c), so 10 seconds of a game takes about a second.
It may take up to a minute of real time (or 6 times its game time, if longer), for a busy or slow computer; a game
that hasn't finished by then is stopped, and that is a problem (it seems stuck), not running well.
A frame each second is looked at (ALANKAR_GAME_CHECK_DRAWN): a game that runs but shows just one colour all over
(nothing drawn) has a problem too, though it didn't crash.
Any other program runs for real: one still running when the time is up is stopped, and that counts as running
well. A program that asks a question gets no answer (it would wait for one for ever): it stops there, and that is
said, not called a crash. It runs in its own folder, so it finds its files as it does when it is run.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

FPS = 60
# A game's seconds are game time, drawn as fast as the computer can (10 s of a game: about 1 s here). The real time
# it may take is much longer, so a busy or slow computer (a GitHub runner, a laptop on battery) doesn't stop a game
# that is merely slow; one that really hangs is still stopped, and said to.
GAME_REAL_SECONDS = 60.0
GAME_REAL_TIMES = 6.0   # (or 6 times its game time, if that is longer)
NO_ANSWER = "The program asked a question, but there was no answer to read."
OUTPUT_KEPT = 4000   # (characters of what it showed and said, from the end: enough to see what went wrong)


@dataclass
class Probe:
    ok: bool            # it built, and ran for the whole time (or finished) without a problem
    built: bool         # False: it has mistakes (in problems), and didn't run
    seconds: float      # how long it ran (of game time, for a game)
    code: int | None    # its exit code; None if it was still running when the time was up
    output: str         # the end of what it showed
    errors: str         # the end of what it said on stderr (a problem that stopped it, its warnings)
    asked: bool = False  # it stopped at a question (no answer can be given here)
    problems: list[str] | None = None   # the checker's mistakes, when it didn't build
    game: bool = False   # it opened a game window (seconds: game time)
    wanted: float = 0.0  # how long it was to run
    blank: bool = False  # a game whose window showed one colour all over (nothing drawn), on every frame looked at
    hung: bool = False   # a game that didn't finish its game time within the real time allowed (limit): stopped
    limit: float = 0.0   # the real time it was allowed, in seconds

    def summary(self) -> str:
        """One line, for a person (and for the AI that is fixing it)."""
        if not self.built:
            n = len(self.problems or [])
            return f"It didn't build: the checker found {n} mistake{'s' if n != 1 else ''}."
        if self.hung:
            return (f"The game didn't finish {self.wanted:g} s of game time within {self.limit:g} s of real time, so "
                    "it was stopped: it seems stuck (look for a step inside 'every frame:' that never ends, such as "
                    "a loop that waits for something that doesn't change).")
        if self.blank:
            return (f"It ran for {self.seconds:.1f} s of game time, but its window showed just one colour all over: "
                    "nothing was drawn on it (check the 'every frame:' steps draw something, inside the window).")
        if self.asked:
            return (f"It ran for {self.seconds:.1f} s and stopped at a question (nothing can answer it in a test "
                    "run), with no other problem.")
        if self.ok:
            if self.code is None or (self.game and self.seconds >= self.wanted - 1.5 / FPS):   # (the last frame ends it)
                return f"It ran for {self.wanted:g} s{' of game time' if self.game else ''} without a problem."
            return f"It ran and finished without a problem after {self.seconds:.1f} s."
        last = _last_problem(self.errors) or _last_problem(self.output)
        return (f"It stopped after {self.seconds:.1f} s with exit code {self.code}"
                + (f": {last}" if last else "."))


def _last_problem(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r\n", "\n").split("\n") if line.strip()
             and not line.startswith(("ALANKAR_GAME_", "Warning:", "Note:"))]
    return lines[-1] if lines else ""


def _game_stats(errors: str) -> dict | None:
    """A game's stats line (ALANKAR_GAME_STATS: frames, and with the drawing check looked_at and drawn)."""
    import json
    for line in errors.split("\n"):
        if line.startswith("ALANKAR_GAME_STATS "):
            try:
                stats = json.loads(line.removeprefix("ALANKAR_GAME_STATS "))
                int(stats["frames"])
                return stats
            except (ValueError, KeyError, TypeError):
                return None
    return None


def _tail(data: bytes) -> str:
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return text[-OUTPUT_KEPT:]


def probe(program: Path, seconds: float = 10.0, source: str | None = None, input_script: str | None = None,
          screenshot: Path | None = None) -> Probe:
    """Build PROGRAM (its text from source, if given, as if it were saved there) and run it for up to SECONDS.
    screenshot: a game's last frame is saved there, as a PNG (nothing is saved for a program that isn't a game)."""
    from ..compiler import analyse, build, read_source
    from ..errors import AlankarError
    from ..workfolders import work_folder
    program = Path(program).resolve()
    source = read_source(program) if source is None else source
    analysis = analyse(source, path=program)
    if analysis.problems:
        return Probe(False, False, 0.0, None, "", "", problems=[str(p) for p in analysis.problems])
    with work_folder("alankar-probe-") as work:
        try:
            exe = build(source, work / program.with_suffix(".exe" if sys.platform == "win32" else "").name,
                        path=program).exe
        except AlankarError as problem:
            return Probe(False, False, 0.0, None, "", "", problems=[str(problem)])
        frames = max(1, round(seconds * FPS))
        env = {**os.environ, "ALANKAR_GAME_HIDDEN": "1", "ALANKAR_GAME_FRAMES": str(frames),
               "ALANKAR_GAME_STEP": f"{1 / FPS:.7f}", "ALANKAR_GAME_STATS": "1", "ALANKAR_GAME_CHECK_DRAWN": "1"}
        env.pop("ALANKAR_ASK_SIGNAL", None)
        if input_script:
            env["ALANKAR_GAME_INPUT"] = input_script
        env.pop("ALANKAR_GAME_SCREENSHOT", None)
        if screenshot:
            env["ALANKAR_GAME_SCREENSHOT"] = str(Path(screenshot).resolve())
        from ..bridges.games.pillar import uses_games
        game = uses_games(analysis.program.sentences)
        limit = max(GAME_REAL_SECONDS, seconds * GAME_REAL_TIMES) if game else seconds
        started = time.perf_counter()
        running = subprocess.Popen([str(exe)], cwd=program.parent, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            out, err = running.communicate(timeout=limit)
            code = running.returncode
        except subprocess.TimeoutExpired:
            running.kill()
            out, err = running.communicate()
            code = None
        ran = time.perf_counter() - started
    output, errors = _tail(out), _tail(err)
    stats = _game_stats(errors)
    blank = False
    if stats is not None:   # (a game: how long it ran is its game time)
        ran = int(stats["frames"]) / FPS
        errors = "\n".join(line for line in errors.split("\n") if not line.startswith("ALANKAR_GAME_STATS "))
        # (the frames looked at, one a second: one colour all over on each of them)
        blank = int(stats.get("looked_at", 0)) > 0 and int(stats.get("drawn", 0)) == 0
    asked = code not in (0, None) and NO_ANSWER in output + errors
    hung = game and code is None   # (a game ends itself after its frames: one stopped at the limit didn't)
    return Probe((code in (0, None) or asked) and not blank and not hung, True,
                 seconds if code is None and not hung else ran, code, output, errors, asked,
                 game=stats is not None, wanted=seconds, blank=blank, hung=hung, limit=limit)


def main(program: Path, seconds: float) -> int:
    if not program.exists():
        print(f"I can't find the file '{program}'.", file=sys.stderr)
        return 1
    result = probe(program, seconds)
    for problem in result.problems or []:
        print(problem, file=sys.stderr)
    if result.built and not result.ok:
        shown = (result.errors.strip() or result.output.strip())
        if shown:
            print(shown, file=sys.stderr)
    print(result.summary())
    return 0 if result.ok else 1
