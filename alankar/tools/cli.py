"""The `alankar` command.

    alankar check hello.alk     report mistakes, build nothing
    alankar build hello.alk     make hello.exe next to hello.alk (or -o somewhere.exe); --name, --company,
                                --version and --description set what Windows shows in its Properties
    alankar build for web hello.alk       make hello_web/: the program as WebAssembly, and a page that runs it
    alankar build for esp32 blink.alk     make blink_esp32/: the board's program (also for uno or pico; 'for
                                          arduino' is an Uno, or --board arduino:avr:nano), with wokwi.toml and
                                          diagram.json to watch it in VS Code; --port COM3 puts it on the board
    alankar simulate blink.alk --board esp32   run it on a simulated board (Wokwi) and show what it sends
    alankar build for bare metal os.alk   make os.efi: the program with no operating system under it, which a
                                          PC's UEFI firmware starts directly (Alankar OS's kernel is built in)
    alankar run for bare metal os.alk     build it, then try it in a virtual machine (QEMU) in a window
    alankar run hello.alk       build, then run it straight away
    alankar write "..."         describe a program in English; the AI writes it,
                                the compiler checks it, and it is saved as a .alk file
                                (add --run to run it straight away)
    alankar test hello.alk      run the program's 'test that' sentences and say which pass
    alankar new my-app          a new project ready for AI assistants: a first program, the rulebook, and the
                                settings that connect Claude Code, VS Code and Codex to Alankar
    alankar rulebook            the rules an AI follows to write correct Alankar (--part basics, -o FILE)
    alankar assets              the built-in sounds and pictures; 'make hit.wav' makes one, 'missing game.alk'
                                makes a placeholder for each sound and picture a game names that isn't there
    alankar probe game.alk      build it and run it for 10 seconds (a game hidden): does it run without a problem?
    alankar mcp                 Alankar as an MCP server (stdio) for AI assistants: they write, check, build, run
                                (asking you, in a sandbox), test and package programs in one folder (docs/ai-assistants.md)
    alankar parity              which Python, Java and Rust concepts Alankar can do yet
    alankar tidy hello.alk      lay the program out the standard way, and warn about likely mistakes
    alankar docs hello.alk      write hello.md: documentation made from the program's notes
    alankar interactive         type one sentence at a time and see what it does straight away
    alankar debug hello.alk     run it, pausing at 'pause here' (and --stop-at lines) to look inside
    alankar update hello.alk    choose the newest versions of the packages it uses, and lock them
    alankar bench               time the same programs in Alankar and C++ (the plan's speed test)
    alankar bench --ai          time training the handwritten-digit reader, in Alankar and C++ LibTorch
    alankar bench --web         requests a second to the booking website, in Alankar and in C++
    alankar bench --media       a video player's frames, in Alankar and in C++ with FFmpeg
    alankar bench --science     satellite passes over a place, in Alankar and in C++ with the same SGP4
    alankar bench --design      a bracket, a wing and a drilled plate, in Alankar and in C++ with OpenCASCADE
    alankar bench --system      what each reading of the computer costs, in Alankar and in C++
    alankar bench --security    what encrypting, signing, fingerprints and stored passwords cost, against C++
    alankar bench --signals     what reading, examining and naming sounds cost, against C++ with the same model
    alankar bench --robotics    what a robot program's work costs in the simulator, against C++ on the same core
    alankar bench --healthcare  what reading heart signals and finding their beats cost, against C++ (educational)
    alankar bench --vision      what reading, editing and saving pictures and finding faces, things and text cost,
                                against C++ with the same libraries and models
    alankar bench --documents   what making, saving and reading PDFs (text, tables, charts, pictures, Hindi)
                                costs, against C++ with the same libraries
    alankar bench --speech      what hearing (on the graphics card and on the processor), translating, reading
                                aloud and matching commands cost, against C++ with the same libraries and models
    alankar install ai          get LibTorch and the handwritten digits for the AI pillar (it says how big,
                                and asks first), check them, then check the graphics card works
    alankar install vision      get the models that find faces, things and text in pictures (67.7 MiB; --small
                                for the int8 versions, 34 MiB, for slower computers; it asks first)
    alankar install speech      build whisper.cpp and get Whisper and Opus-MT, to hear and translate English and
                                Hindi (1.46 GB; --small: 731 MB, quicker, but its Hindi is weaker; it asks first)
    alankar install documents   get PDFium, to read the text in PDFs and print them (4 MB, BSD and Apache 2.0; it
                                asks first). Making PDFs needs nothing installed
    alankar install --sample    get the healthcare pillar's sample scan (a phantom CT, 40.5 MiB, CC BY 4.0; it asks)
    alankar install games       get raylib's source for the graphics and games pillar (it asks first), and build it
    alankar install media       get FFmpeg for the media pillar: video and sound in nearly every format (it asks first)
    alankar install design      get OpenCASCADE for the design and 3D pillar, and build it once (it asks first)
    alankar install security    get libsodium for the security and encryption pillar (it asks first)
    alankar install signals     get ONNX Runtime and the BirdNET+ V3.0 sound model, to name what is heard (it asks
                                first)
    alankar functions app.exe   the functions in a program you built: where each is, how big, what it calls
    alankar instructions app.exe   its machine instructions (--function main, or an address), names and text shown
    alankar outline app.exe     a plain-English outline of what a program you built does, from the program alone
    alankar doctor             check everything Alankar needs on this computer, and say how to fix what's missing
    alankar studio [app.alk]   open Alankar Studio: write, Run (F5), and see the output and mistakes (Windows)
    alankar bundle E:\\offline  every pillar's pinned files in a folder or on a USB drive (or only those named:
                                'alankar bundle E:\\offline games ai'), for a computer with no internet
    alankar install --from E:\\offline   there: each file checked against its SHA-256, then installed, nothing
                                downloaded

Pillars on demand: when build, run, test or debug needs a pillar that isn't installed, and it is run in a terminal,
it offers that pillar's 'alankar install' (which says the size and licence, and asks first), then carries on. With
--no-input (or ALANKAR_NO_INPUT set), or with no terminal, it stops instead and says the command.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from .. import __version__
from ..compiler import analyse, build, read_source, this_system
from ..errors import AlankarError, BuildError
from ..reader.tree import TestThat

NO_INPUT = "ALANKAR_NO_INPUT"   # (set, as --no-input: never ask; a missing pillar stops the build with its command)


def _no_input(p: argparse.ArgumentParser) -> None:
    p.add_argument("--no-input", action="store_true",
                   help="never ask anything: if the program needs a pillar that isn't installed, stop and say the "
                        "command that installs it (as in VS Code, scripts and tests)")


class _PillarWanted(Exception):
    """A build stopped because the program needs a pillar that isn't installed, and the person can be asked."""

    def __init__(self, problem: BuildError):
        super().__init__(str(problem))
        self.problem = problem


def can_ask(args) -> bool:
    """Pillars on demand: only when a person is there to answer (a terminal, both ways), and not --no-input."""
    import os
    if getattr(args, "no_input", False) or os.environ.get(NO_INPUT):
        return False
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def offer_pillar(problem: BuildError, say=print) -> bool:
    """The program needs a pillar that isn't installed: say so, and run its 'alankar install', which says what it
    downloads, how big and under which licence (each file pinned by its SHA-256), and asks before downloading
    anything. True when it was installed, so the command can carry on."""
    from . import install
    say(str(problem))
    say(f"It can be installed now ('alankar install {problem.pillar}'):")
    return install.main(problem.pillar) == 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="alankar", description="Alankar: programs written in plain English.")
    parser.add_argument("--version", action="version", version=f"alankar {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    p = commands.add_parser("check", help="report mistakes without building")
    p.add_argument("program", type=Path)

    p = commands.add_parser("build", help="make a program you can run ('build for web' or 'build for arduino' "
                                          "for other computers)")
    p.add_argument("program", nargs="+", metavar="[for web|esp32|uno|pico|arduino|bare metal] program",
                   help="the program, after 'for web', 'for esp32' (uno, pico) or 'for bare metal' to build it for "
                        "that computer")
    p.add_argument("-o", "--output", type=Path, help="where to put the .exe (default: next to the program; "
                                                     "for the web, a folder)")
    p.add_argument("--show-ir", action="store_true", help="also print the optimised LLVM IR")
    p.add_argument("--for-this-computer", action="store_true",
                   help="use every instruction this computer's processor has: faster, but the program may not run "
                        "on older computers")
    p.add_argument("--board", default=None, help="for arduino: the board (uno, esp32, pico, or arduino-cli's "
                                                 "name for another, such as arduino:avr:nano)")
    p.add_argument("--port", default=None, help="for arduino: put the program on the board on this port (COM3)")
    p.add_argument("--name", default=None, help="the program's name, as Windows shows it (default: the file's name)")
    p.add_argument("--company", default=None, help="who made it, as Windows shows it (default: none)")
    p.add_argument("--version", dest="program_version", default=None, metavar="VERSION",
                   help="its version, such as 1.2 or 2.0.1 (default: 1.0.0.0)")
    p.add_argument("--description", default=None, help="what it is, as Windows shows it (default: its name)")
    _no_input(p)

    p = commands.add_parser("simulate", help="run a board's program on a simulated board (Wokwi), with no board "
                                             "at all, and show what it sends over serial")
    p.add_argument("program", type=Path)
    p.add_argument("--board", default="uno", help="the board: uno (the default), esp32 or pico")
    p.add_argument("--seconds", type=float, default=10, help="the most it runs for, in seconds (default 10); each second counts against the Wokwi plan's minutes")
    p.add_argument("--expect", default=None, help="stop as soon as the board sends this text")
    p.add_argument("--scenario", type=Path, default=None, help="a Wokwi scenario file: press buttons, send text, "
                                                               "check pins")
    p.add_argument("--most-seconds", type=float, default=None,
                   help="stop it after this many seconds of clock time, however far the simulated board has got "
                        "(default: twice --seconds, and at least 30): the plan's minutes are counted by the clock")
    p.set_defaults(output=None, port=None)

    p = commands.add_parser("run", help="build the program and run it ('run for bare metal': in a virtual machine)")
    _no_input(p)
    # (Alankar Studio's: where it reads how long building and running took)
    p.add_argument("--times-file", type=Path, default=None, help=argparse.SUPPRESS)
    p.add_argument("program", type=Path, metavar="[for bare metal] program")
    p.add_argument("words", nargs=argparse.REMAINDER,
                   help="words to type after the program's name (it sees them as 'the words typed after the "
                        "program's name')")

    p = commands.add_parser("test", help="run the program's 'test that' sentences and say which pass")
    p.add_argument("program", type=Path)
    _no_input(p)

    p = commands.add_parser("write", help="describe a program in English and let the AI write it")
    p.add_argument("description", help='what the program should do, e.g. "say hello to the world"')
    p.add_argument("-o", "--output", type=Path, help="where to save the program (default: a name made from the description)")
    p.add_argument("--force", action="store_true", help="replace the output file if it already exists")
    p.add_argument("--attempts", type=int, default=4, help="how many times the AI may try to fix mistakes (default: 4)")
    p.add_argument("--model", default=None, help="the OpenRouter model to use")
    p.add_argument("--run", action="store_true", help="run the program straight after saving it")

    p = commands.add_parser("tidy", help="lay programs out the standard way, and warn about likely mistakes")
    p.add_argument("programs", type=Path, nargs="+")
    p.add_argument("--check", action="store_true", help="only say whether they are tidy (exit code 1 if not)")

    p = commands.add_parser("docs", help="write documentation made from the program's notes")
    p.add_argument("program", type=Path)
    p.add_argument("-o", "--output", type=Path, help="where to write it (default: next to the program, as .md)")

    p = commands.add_parser("debug", help="run the program, pausing at 'pause here' lines to look inside it")
    p.add_argument("program", type=Path)
    p.add_argument("--stop-at", type=int, action="append", default=[], metavar="LINE",
                   help="also pause at this line (can be given more than once)")
    p.add_argument("--step", action="store_true", help="pause at the very first line")
    p.add_argument("--studio", action="store_true", help=argparse.SUPPRESS)  # (Alankar Studio's debugger)
    _no_input(p)

    p = commands.add_parser("update", help="choose the newest versions of the packages a program uses, and lock them")
    p.add_argument("program", type=Path)

    commands.add_parser("interactive", help="type one sentence at a time and see what it does straight away")

    p = commands.add_parser("bench", help="time the same programs written in Alankar and in C++")
    p.add_argument("--runs", type=int, default=5, help="how many times to run each program (the fastest counts)")
    p.add_argument("--task", default=None, help="only the tasks whose file name has this in it (e.g. primes)")
    p.add_argument("--markdown", type=Path, metavar="FILE", help="also write the table as Markdown")
    p.add_argument("--ai", action="store_true", help="the AI speed test: training the handwritten-digit reader "
                                                     "on the graphics card, against C++ LibTorch")
    p.add_argument("--games", action="store_true", help="the games speed test: Coin Run's frames, against the same "
                                                        "game in C++ with raylib")
    p.add_argument("--web", action="store_true", help="the web speed test: requests a second to the booking "
                                                      "website, against the same website in C++")
    p.add_argument("--media", action="store_true", help="the media speed test: a video player's frames, against "
                                                        "the same player in C++ with FFmpeg")
    p.add_argument("--science", action="store_true", help="the science speed test: a week of satellite passes, "
                                                          "against C++ calling the same SGP4")
    p.add_argument("--design", action="store_true", help="the design speed test: a bracket, a wing and a drilled "
                                                         "plate made and saved, against C++ with OpenCASCADE")
    p.add_argument("--system", action="store_true", help="the system speed test: what each reading of the computer "
                                                         "costs, against C++ calling the same Windows functions")
    p.add_argument("--signals", action="store_true", help="the signals speed test: reading, frequencies, events and "
                                                          "naming sounds, against C++ with the same ONNX Runtime")
    p.add_argument("--robotics", action="store_true", help="the robotics speed test: a camera, following a line "
                                                           "and driving, against C++ on the same robot core")
    p.add_argument("--healthcare", action="store_true", help="the healthcare speed test: reading a heart signal, "
                                                             "making one up and finding its beats, against C++")
    p.add_argument("--vision", action="store_true", help="the images and vision speed test: pictures read, edited "
                                                         "and saved, faces, things and text, against C++")
    p.add_argument("--scheduling", action="store_true", help="the time and scheduling speed test: calendars made, "
                                                             "read and worked out, and dates found, against C++")
    p.add_argument("--music", action="store_true", help="the sound and music speed test: notes, tunes, pitch, "
                                                        "notes heard and tempo, against C++")
    p.add_argument("--cloud", action="store_true", help="the cloud speed test: files put in the cloud, listed and "
                                                        "fetched, and cloud functions run, against C++ (on a fake AWS "
                                                        "on this computer)")
    p.add_argument("--maps", action="store_true", help="the maps and location speed test: towns found, distances, "
                                                       "routes, GPX files and pictures of maps, against C++")
    p.add_argument("--automation", action="store_true", help="the automation speed test: planned file changes "
                                                             "and other programs' windows, against C++")
    p.add_argument("--documents", action="store_true", help="the documents speed test: PDFs made, saved and "
                                                            "read, against C++")
    p.add_argument("--speech", action="store_true", help="the speech speed test: hearing on the graphics card and "
                                                         "the processor, translating, reading aloud and matching "
                                                         "commands, against C++")
    p.add_argument("--security", action="store_true", help="the security speed test: fingerprints, encrypting, "
                                                           "signing and stored passwords, against C++ with libsodium")

    p = commands.add_parser("install", help="get what a pillar needs: 'alankar install ai' or 'alankar install "
                                            "games' (it asks first)")
    p.add_argument("what", nargs="?", default=None, help="ai: LibTorch (PyTorch's C++ core) and the handwritten digits; games: raylib; "
                                        "media: FFmpeg; design: OpenCASCADE; security: libsodium; "
                                        "signals: ONNX Runtime and the BirdNET+ V3.0 sound model; vision: the "
                                        "models that find faces, things and text; speech: whisper.cpp, Whisper and "
                                        "Opus-MT; documents: PDFium; maps: Natural Earth's map data; "
                                        "internet: Mbed TLS (Linux); records: SQLite (Linux)")
    p.add_argument("--sample", action="store_true", help="the healthcare pillar's sample scan: a CT of a test object "
                                                         "(the TAM-ARa phantom, 40.5 MiB, CC BY 4.0), kept in "
                                                         "~/.alankar/cache (it asks first)")
    p.add_argument("--small", action="store_true", help="with vision: the smaller int8 models (34 MiB, a little "
                                                        "less accurate), for slower computers; with speech: Whisper "
                                                        "small and the int8 translators (731 MB in all), quicker, "
                                                        "but noticeably weaker at Hindi")
    p.add_argument("--yes", action="store_true", help="don't ask before downloading")
    p.add_argument("--from", dest="bundle", type=Path, default=None, metavar="FOLDER",
                   help="install from an offline bundle made by 'alankar bundle' (every pillar in it, or the one "
                        "named): each file checked against its SHA-256, nothing downloaded")

    p = commands.add_parser("bundle", help="put every pillar's pinned files in a folder (or on a USB drive), for "
                                           "a computer with no internet: 'alankar install --from' there")
    p.add_argument("folder", type=Path)
    p.add_argument("pillars", nargs="*", help="only these pillars (default: all of them)")
    p.add_argument("--small", action="store_true", help="also the smaller models for vision and speech")
    p.add_argument("--yes", action="store_true", help="don't ask before downloading")

    p = commands.add_parser("pack", help="add-on packs, signed: 'alankar pack add shapes-1.0.0.alkpack', or list, "
                                         "check, remove, trust, make, zip")
    p.add_argument("action", choices=["add", "list", "check", "remove", "trust", "make", "zip"])
    p.add_argument("target", nargs="?", default=None, help="add: the .alkpack or folder; check, remove: the pack's "
                                                           "name; trust: a public key file; make, zip: the folder")
    p.add_argument("version", nargs="?", default=None, help="remove: only this version")
    p.add_argument("--unsigned", action="store_true", help="add: install a pack that isn't signed (only one you "
                                                           "know and trust)")
    p.add_argument("--yes", action="store_true", help="don't ask")

    p = commands.add_parser("demos", help="build and run the five demos (examples/demos): a desktop app, AI on "
                                          "the graphics card, a website, speed against C++, a 3D model")
    p.add_argument("--only", choices=["desktop", "ai", "website", "speed", "model"], default=None,
                   help="just one of them")
    p.add_argument("--out", type=Path, default=None, help="the folder to work in (default: ~/.alankar/demos)")

    p = commands.add_parser("studio", help="open Alankar Studio: write a program, press Run (F5), see what it shows "
                                           "(Windows)")
    p.add_argument("file", nargs="?", type=Path, default=None, help="the .alk program to open")

    p = commands.add_parser("ask-ai", help="what Alankar Studio's Ask AI runs (models, estimate, write: see "
                                           "alankar/tools/ask_ai.py)")
    p.add_argument("words", nargs=argparse.REMAINDER)

    commands.add_parser("clear-runs", help="delete the programs 'alankar run' saved so they start at once (each is "
                                           "built again the next time it runs)")

    p = commands.add_parser("new", help="a new project, ready for AI assistants: a first program, the rulebook, "
                                        "and settings that connect Claude Code, VS Code and Codex to 'alankar mcp'")
    p.add_argument("folder", type=Path, help="the project's folder (made if it isn't there)")
    p.add_argument("--force", action="store_true", help="add the project's files to a folder that already has "
                                                        "files (none already there is replaced)")

    p = commands.add_parser("assets", help="Alankar's built-in sounds and pictures, and placeholders for the ones a "
                                           "game names but doesn't have")
    p.add_argument("action", nargs="?", choices=["list", "make", "missing"], default="list",
                   help="list: the built-in sounds and pictures (the default); make NAME [KIND]: make one; "
                        "missing PROGRAM: a placeholder for each picture and sound PROGRAM names that isn't there")
    p.add_argument("name", nargs="?", default=None, help="make: the file to make (hit.wav, hero.png); missing: "
                                                         "the program")
    p.add_argument("kind", nargs="?", default=None, help="make: which built-in one (explosion, player...); left "
                                                         "out, chosen from the file's name")
    p.add_argument("--folder", type=Path, default=None, help="make: where to put it (default: this folder)")

    p = commands.add_parser("probe", help="build a program and run it for a few seconds (a game hidden), to see that "
                                          "it runs without a problem")
    p.add_argument("program", type=Path)
    p.add_argument("--seconds", type=float, default=10.0, help="how long (of game time, for a game; default 10)")

    p = commands.add_parser("rulebook", help="the rules an AI assistant follows to write correct Alankar (made "
                                             "from the language itself)")
    p.add_argument("--part", choices=["all", "basics", "rules", "sentences"], default="all",
                   help="basics: what an assistant reads first; rules: every rule and the maths; sentences: every "
                        "sentence (default: all)")
    p.add_argument("-o", "--output", type=Path, default=None, help="write it to this file (default: show it)")

    p = commands.add_parser("mcp", help="Alankar as an MCP server over stdio, for AI assistants (Claude Code, "
                                        "Claude Desktop, Codex, VS Code): they write, check, build, run (asking "
                                        "you, in a sandbox), test and package programs in one folder")
    p.add_argument("--root", type=Path, default=None, help="the folder it works in (default: the current folder)")
    p.add_argument("--allow-run", action="store_true",
                   help="for assistants that can't ask you first (no MCP elicitation): let them run programs in "
                        "the sandbox without asking (a run with the network still needs your yes)")
    p.add_argument("--settings", action="store_true",
                   help="don't start the server: show the settings that connect each assistant to it")

    p = commands.add_parser("upgrade", help="update Alankar itself to its newest version (it shows what changed "
                                            "and asks first)")
    p.add_argument("--preview", action="store_true", help="the preview channel: versions not yet stable")
    p.add_argument("--check", action="store_true", help="only say whether there is a newer version")
    p.add_argument("--back", action="store_true", help="go back to the version used before the last upgrade")
    p.add_argument("--yes", action="store_true", help="don't ask")

    p = commands.add_parser("schedules", help="list the schedules programs keep in Windows Task Scheduler (', even "
                                              "after a restart'), or remove them: 'alankar schedules remove NAME'")
    p.add_argument("action", nargs="?", choices=["remove"], help="remove a program's schedules")
    p.add_argument("program", nargs="?", help="the program whose schedules are removed (its name, e.g. daily_reminder)")
    p.add_argument("--all", action="store_true", dest="everything", help="remove every program's schedules")

    p = commands.add_parser("cloud", help="list everything Alankar programs made in the cloud (AWS), or delete it all: "
                                          "'alankar cloud cleanup' (it asks first)")
    p.add_argument("action", choices=["list", "cleanup"], help="list what was made, or delete it")

    p = commands.add_parser("doctor", help="check everything Alankar needs on this computer, and say the command "
                                           "that fixes whatever is missing")
    p.add_argument("--core", action="store_true", help="only Alankar's own core (its Python, its files, building "
                                                       "and running a program), as 'alankar upgrade' checks a new "
                                                       "version")

    mine_help = ("say the program is yours, or that you have permission to examine it (needed for a program "
                 "Alankar didn't build)")
    p = commands.add_parser("functions", help="list the functions in a program you built (from the program alone)")
    p.add_argument("program", type=Path)
    p.add_argument("--all", action="store_true", help="the C runtime's and libraries' functions too")
    p.add_argument("--mine", action="store_true", help=mine_help)
    p = commands.add_parser("instructions", help="show the machine instructions of a program you built")
    p.add_argument("program", type=Path)
    p.add_argument("--function", metavar="WHICH", help="main, start, or an address such as 0x140001190 (without "
                                                       "it: the program's own code)")
    p.add_argument("--mine", action="store_true", help=mine_help)
    p = commands.add_parser("outline", help="a plain-English outline of what a program you built does, worked out "
                                            "from the program alone")
    p.add_argument("program", type=Path)
    p.add_argument("--mine", action="store_true", help=mine_help)

    p = commands.add_parser("parity",help="compare Alankar with Python, Java and Rust, concept by concept")
    p.add_argument("--details", action="store_true", help="say why each concept isn't working")
    p.add_argument("--markdown", type=Path, metavar="FILE", help="also write the table as Markdown (CONCEPTS.md)")

    return parser


BUILD_TARGETS = ("linux", "web", "arduino", "uno", "esp32", "pico", "bare metal")  # 'alankar build for web'


def command_names() -> set[str]:
    """Every command that exists, e.g. {'check', 'build', 'build for web', ...}."""
    parser = make_parser()
    return {name for action in parser._actions if isinstance(action, argparse._SubParsersAction)
            for name in action.choices} | {f"build for {target}" for target in BUILD_TARGETS} | {
        "run for bare metal"}


def _understand(args) -> int:
    """alankar functions / instructions / outline: read a program you built, never changing it."""
    from ..understand.outline import examine, functions_text, instructions_text, outline_text
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    try:
        examined = examine(args.program, mine=args.mine)
        if args.command == "functions":
            print(functions_text(examined, every=args.all))
        elif args.command == "instructions":
            print(instructions_text(examined, args.function))
        else:
            print(outline_text(examined))
        return 0
    except (AlankarError, BuildError) as problem:
        print(problem, file=sys.stderr)
        return 1


def _main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    if args.command == "write":
        return _write(args)
    if args.command == "tidy":
        from .tidy import main as tidy
        return tidy(args.programs, check=args.check)
    if args.command == "interactive":
        from .interactive import main as interactive
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(errors="replace")
        return interactive()
    if args.command == "docs":
        from .docs import main as docs
        return docs(args.program, args.output)
    if args.command == "bench" and args.music:
        from .bench_music import main as bench_music
        return bench_music(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.cloud:
        from .bench_cloud import main as bench_cloud
        return bench_cloud(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.maps:
        from .bench_maps import main as bench_maps
        return bench_maps(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.automation:
        from .bench_automation import main as bench_automation
        return bench_automation(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.scheduling:
        from .bench_scheduling import main as bench_scheduling
        return bench_scheduling(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.documents:
        from .bench_documents import main as bench_documents
        return bench_documents(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.speech:
        from .bench_speech import main as bench_speech
        return bench_speech(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.vision:
        from .bench_vision import main as bench_vision
        return bench_vision(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.healthcare:
        from .bench_healthcare import main as bench_healthcare
        return bench_healthcare(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.robotics:
        from .bench_robotics import main as bench_robotics
        return bench_robotics(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.signals:
        from .bench_signals import main as bench_signals
        return bench_signals(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.security:
        from .bench_security import main as bench_security
        return bench_security(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.system:
        from .bench_system import main as bench_system
        return bench_system(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.design:
        from .bench_design import main as bench_design
        return bench_design(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.science:
        from .bench_science import main as bench_science
        return bench_science(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.media:
        from .bench_media import main as bench_media
        return bench_media(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.games:
        from .bench_games import main as bench_games
        return bench_games(max(1, args.runs), args.markdown)
    if args.command == "bench" and args.web:
        from .bench_web import main as bench_web
        return bench_web(max(1, args.runs) if args.runs != 5 else 3, args.markdown)
    if args.command == "bench" and args.ai:
        from .bench_ai import main as bench_ai
        return bench_ai(max(1, args.runs), args.markdown)
    if args.command == "bench":
        from .bench import main as bench
        return bench(max(1, args.runs), args.task, args.markdown)
    if args.command == "bundle":
        from .bundle import main as bundle
        return bundle(args.folder, [p.lower() for p in args.pillars], small=args.small, yes=args.yes)
    if args.command == "install" and args.bundle:
        from .bundle import install_from
        from .install import InstallError
        try:
            return install_from(args.bundle, args.what.lower() if args.what else None, yes=True)
        except (InstallError, OSError) as problem:
            print(f"Install problem: {problem}", file=sys.stderr)
            return 2
    if args.command == "install":
        from .install import main as install
        return install(args.what.lower() if args.what else None, yes=args.yes, sample=args.sample,
                       small=args.small)
    if args.command == "pack":
        from .pack import main as pack
        if args.action in ("add", "remove", "trust", "make", "zip") and not args.target:
            print(f"'alankar pack {args.action}' needs what to {args.action}: see 'alankar pack --help'.",
                  file=sys.stderr)
            return 2
        return pack(args.action, args.target, args.version, unsigned=args.unsigned, yes=args.yes,
                    can_ask=can_ask(args), say=lambda *words, **how: print(*words, **how, flush=True))
    if args.command == "demos":
        from .demos import main as demos
        return demos(args.only, args.out, say=lambda *words, **how: print(*words, **how, flush=True))
    if args.command == "ask-ai":
        from .ask_ai import main as ask_ai
        return ask_ai(args.words, say=lambda *words: print(*words, flush=True))
    if args.command == "clear-runs":
        from ..saved_runs import clear, folder
        count, size = clear()
        print(f"Deleted {count} saved program{'' if count == 1 else 's'} ({size / 1024 / 1024:.1f} MB) from "
              f"{folder()}. Each is built again the next time it runs.")
        return 0
    if args.command == "studio":
        from .studio import main as studio
        return studio(args.file)
    if args.command == "new":
        from .new import make
        return make(args.folder, args.force)
    if args.command == "assets":
        from .assets import main as assets
        return assets(args.action, args.name, args.kind, args.folder)
    if args.command == "probe":
        from .probe import main as probe
        return probe(args.program, args.seconds)
    if args.command == "rulebook":
        from ..ai.rulebook import basics, rulebook
        text = basics() if args.part == "basics" else rulebook(part=args.part)
        if args.output:
            args.output.write_text(text, encoding="utf-8", newline="\n")
            print(f"Wrote {args.output} ({len(text):,} characters).")
        else:
            sys.stdout.reconfigure(errors="replace")
            print(text, end="")
        return 0
    if args.command == "mcp":
        if args.settings:
            from .new import client_settings
            root = str(args.root.resolve()) if args.root else None
            for name, text in client_settings(root).items():
                print(f"{name}:\n{text}")
            return 0
        from .mcp_server import main as mcp
        return mcp(args.root, args.allow_run)
    if args.command == "upgrade":
        from .upgrade import main as upgrade
        return upgrade(preview=args.preview, check_only=args.check, back=args.back, yes=args.yes,
                       can_ask=can_ask(args), say=lambda *words, **how: print(*words, **how, flush=True))
    if args.command == "schedules":
        from .schedules import main as schedules
        return schedules(args.action, args.program, args.everything)
    if args.command == "cloud":
        from .cloud import main as cloud
        return cloud(args.action, say=lambda *words, **how: print(*words, **how, flush=True))
    if args.command == "doctor":
        from .doctor import core_sections, main as doctor
        return doctor(say=lambda *words, **how: print(*words, **how, flush=True),
                      sections=core_sections() if args.core else None)
    if args.command in ("functions", "instructions", "outline"):
        return _understand(args)
    if args.command == "parity":
        from .parity import main as parity
        return parity(details=args.details, markdown=args.markdown)
    target = "windows"
    if args.command == "build":
        words = args.program
        if len(words) == 4 and words[0].lower() == "for" and [w.lower() for w in words[1:3]] == ["bare", "metal"]:
            target, words = "bare metal", words[3:]
        elif len(words) == 3 and words[0].lower() == "for":
            target, words = words[1].lower(), words[2:]
        elif len(words) == 1:
            target = this_system()  # (no 'for': a program for the computer Alankar runs on)
        if len(words) != 1 or target not in ("windows", *BUILD_TARGETS):
            print("Write 'alankar build hello.alk', 'alankar build for linux hello.alk', "
                  "'alankar build for web hello.alk', "
                  "'alankar build for esp32 hello.alk' (or uno, pico, arduino) or "
                  "'alankar build for bare metal hello.alk'.", file=sys.stderr)
            return 1
        args.program = Path(words[0])
    if args.command == "run" and str(args.program).lower() == "for":
        words = args.words or []
        if len(words) < 3 or [w.lower() for w in words[:2]] != ["bare", "metal"]:
            print("Write 'alankar run hello.alk', or 'alankar run for bare metal hello.alk' to try a program built "
                  "for bare metal in a virtual machine.", file=sys.stderr)
            return 1
        if len(words) > 3:
            print("A program built for bare metal can't be given words after its name: the computer's firmware "
                  "starts it, with nothing at all.", file=sys.stderr)
            return 1
        target, args.program, args.words = "bare metal", Path(words[2]), []
    try:
        if not args.program.exists():
            raise AlankarError(f"I can't find the file '{args.program}'.",
                               fix="Check the name and the folder, then try again.")
        source = read_source(args.program)

        if args.command == "check":
            analysis = analyse(source, args.program)
            for mistake in analysis.problems:
                print(mistake, file=sys.stderr)
            _warn(analysis.warnings)
            if analysis.problems:
                return 1
            print(f"{args.program.name}: no mistakes found.")
            return 0

        if target == "bare metal":
            return _bare_metal(source, args.program, args.command == "run", getattr(args, "output", None))

        if args.command == "build" and target == "windows" and this_system() != "windows":
            raise AlankarError("Programs for Windows can only be built on Windows, for now.",
                               why="They are linked by Microsoft's linker, which runs on Windows.",
                               fix=f"Build it for this computer: alankar build {args.program}")

        if (args.command == "build" and target not in ("windows", "linux", "web")) or args.command == "simulate":
            from ..backend.arduino import DEFAULT_BOARD, build_for_arduino
            from ..backend.wokwi import simulate, usage_text, write_project
            board = args.board or (target if target not in ("arduino", "windows", "linux") else DEFAULT_BOARD)
            made = build_for_arduino(source, args.program.resolve(), args.output, board,
                                     getattr(args, "port", None))
            folder = write_project(made, args.program.resolve())
            size = (f" It uses {made.program_bytes:,} of the board's {made.board.flash:,} bytes of program memory"
                    + (f" and {made.ram_bytes:,} of its {made.board.ram:,} bytes of RAM" if made.ram_bytes else "")
                    + "." if made.program_bytes else "")
            if args.command == "simulate":
                print(f"Running it on a simulated {made.board.name} for {args.seconds:g} seconds.{size}")
                ran = simulate(folder, args.seconds, args.expect, scenario=args.scenario, echo=True,
                               wall_seconds=args.most_seconds)
                print(usage_text(ran))
                return 0 if ran.code in (0, 42) else ran.code  # (42: it ran for the whole time, as boards do)
            print(f"Built {folder} for the {made.board.name}: {made.sketch.name} (the sketch)"
                  + (f" and {made.firmware.name}" if made.firmware else "") + f".{size}")
            print(f"Put it on the board on {args.port}." if made.uploaded else
                  "To put it on a board, add --port and the board's port (for example --port COM3); "
                  "'arduino-cli board list' shows it. To watch it on a simulated board, run 'alankar simulate', "
                  "or open that folder in VS Code and run 'Wokwi: Start Simulator'.")
            return 0

        if args.command == "build" and target == "web":
            from ..backend.web import build_for_web
            made = build_for_web(source, args.program.resolve(), args.output)
            _warn(made.warnings)
            print(f"Built {made.folder}: open {made.page.name} in a browser to run it ({made.wasm.name} is the "
                  f"program itself).")
            return 0

        if args.command == "build":
            from ..backend.version_info import About
            about = About(args.name, args.company, args.program_version, args.description)
            result = build(source, args.output or program_file(args.program, target), path=args.program,
                           for_this_computer=args.for_this_computer, about=about, target=target)
            _warn(result.warnings)
            if args.show_ir:
                print(result.llvm_ir)
            if target == "linux" and this_system() != "linux":
                print(f"Built {result.exe}: a program for Linux (x86-64), one file that needs nothing installed. "
                      f"Run it on a Linux computer, or in WSL: ./{result.exe.name}")
            else:
                print(f"Built {result.exe}")
            return 0

        if args.command == "run":
            return _run(source, args.program, words=args.words, times_file=args.times_file)

        if args.command == "update":
            return _update(source, args.program)

        if args.command == "debug":
            return _debug(source, args.program, args.stop_at, args.step, studio=args.studio)

        if args.command == "test":
            if not any(isinstance(s, TestThat) for s in _every_sentence(analyse(source, args.program).program.sentences)):
                print(f"{args.program.name} has no 'test that' sentences yet. Add one, for example: "
                      f"test that double 21 is 42")
                return 0
            return _run(source, args.program, testing=True)

    except AlankarError as mistake:
        print(mistake, file=sys.stderr)
        return 1
    except BuildError as problem:
        if getattr(problem, "pillar", None) and can_ask(args):
            raise _PillarWanted(problem) from problem
        print(f"Build problem: {problem}", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    """Pillars on demand: when 'build', 'run', 'test' or 'debug' stops because the program needs a pillar that isn't
    installed, and a person is there to answer, its 'alankar install' is offered (it says the size and licence, and
    asks first); once it is installed, the command carries on. Each pillar is offered once."""
    offered: set[str] = set()
    while True:
        try:
            return _main(argv)
        except _PillarWanted as wanted:
            problem = wanted.problem
            if problem.pillar in offered:   # (installed, and still missing: say why, as without asking)
                print(f"Build problem: {problem}", file=sys.stderr)
                return 2
            if not offer_pillar(problem):
                print(f"Not built: it needs the {problem.pillar} pillar ('alankar install {problem.pillar}' installs "
                      f"it).", file=sys.stderr)
                return 2
            offered.add(problem.pillar)
            print("Carrying on.", flush=True)


def program_file(program: Path, target: str | None = None) -> Path:
    """Where a built program goes: hello.alk -> hello.exe for Windows, hello for Linux (which has no .exe)."""
    return program.with_suffix(".exe" if (target or this_system()) == "windows" else "")


def _warn(warnings) -> None:
    """Likely mistakes that don't stop the build, such as steps that can never run."""
    for line in _warning_lines(warnings):
        print(line, file=sys.stderr, flush=True)


def own_handles() -> dict:
    """This process's own input, output and error streams, handed to a program it starts by name. A console program
    gets them anyway, but a window program (a game) gets them only when they are handed over, so without this,
    whatever a game showed, its warnings and why it stopped were lost whenever the output went to a file or a pipe
    (Alankar Studio's output panel). A stream that isn't there (pythonw) is left out."""
    import os
    handles = {}
    for name, number in (("stdin", 0), ("stdout", 1), ("stderr", 2)):
        try:
            os.fstat(number)
        except OSError:
            continue
        handles[name] = number
    return handles


def _warning_lines(warnings) -> list[str]:
    return [f"{'Note' if getattr(warning, 'note', False) else 'Warning'}: {warning}" for warning in warnings]


def _every_sentence(sentences):
    for sentence in sentences:
        yield sentence
        for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
            yield from _every_sentence(inner)


def _run(source: str, program: Path, testing: bool = False, words: list[str] | None = None,
         times_file: Path | None = None) -> int:
    """Build into a work folder (see workfolders.py) and run it here, so the person can answer its questions. It is
    built as fast as it can be for this computer (as 'alankar demos' compares it with C++): it runs only here.
    times_file: where Alankar Studio reads how long building and running took ('built=S' and 'ran=S' lines).
    A program built before, with nothing it depends on changed, isn't built again (saved_runs.py)."""
    import time
    from .. import saved_runs
    from ..workfolders import work_folder
    settings = dict(optimise=3, testing=testing, for_this_computer=True)
    name = program_file(program).name
    with work_folder("alankar-run-") as work:
        started = time.perf_counter()
        this_key = saved_runs.key(source, program, {**settings, "target": this_system(), "program": name})

        def build_into(where: Path) -> tuple[Path, list[str]]:
            result = build(source, where / name, path=program, **settings)
            return Path(result.exe), _warning_lines(result.warnings)

        exe, warnings = saved_runs.find(this_key, name) or saved_runs.build_and_save(this_key, build_into, work)
        built = time.perf_counter() - started
        for line in warnings:
            print(line, file=sys.stderr, flush=True)
        sys.stdout.flush()
        started = time.perf_counter()
        code = subprocess.run([str(exe), *(words or [])], **own_handles()).returncode
        ran = time.perf_counter() - started
        if times_file:
            Path(times_file).write_text(f"built={built:.3f}\nran={ran:.3f}\n", encoding="ascii")
        return code


def _bare_metal(source: str, program: Path, run: bool, output: Path | None) -> int:
    """'alankar build for bare metal' (and 'run for bare metal': then it opens in QEMU, in a window)."""
    from ..backend.bare_metal import build_for_bare_metal
    if not run:
        made = build_for_bare_metal(source, program.resolve(), output)
        _warn(made.warnings)
        print(f"Built {made.efi}: a UEFI program for x86-64 computers, with no operating system under it. Try it "
              f"in a virtual machine with 'alankar run for bare metal {program}'.")
        return 0
    from ..tools.qemu import need_qemu, run_in_window
    from ..workfolders import work_folder
    need_qemu()  # (before building: say what's missing first)
    with work_folder("alankar-os-run-") as work:
        made = build_for_bare_metal(source, program.resolve(), work / program.with_suffix(".efi").name)
        _warn(made.warnings)
        print(f"Starting {program.name} in a virtual machine (QEMU), in a window. Nothing runs on this computer's "
              f"own hardware; close the window to stop it.", flush=True)
        run_in_window(made.efi, f"Alankar OS: {program.stem}")
    return 0


def _update(source: str, program: Path) -> int:
    """Choose the newest version of each package (that fits what the program asks for), and lock them."""
    from ..packages import LOCK_NAME, RESOLVER, Resolver
    resolver = Resolver.for_program(program.resolve(), updating=True)
    token = RESOLVER.set(resolver)
    try:
        problems = analyse(source, program).problems
    finally:
        RESOLVER.reset(token)
    for mistake in problems:
        print(mistake, file=sys.stderr)
    if not resolver.chosen:
        print(f"{program.name} uses no packages.")
        return 1 if problems else 0
    for name, locked in sorted(resolver.chosen.items()):
        print(f"{name} {locked.version}")
    resolver.write_lock()
    print(f"Locked in {program.resolve().parent / LOCK_NAME}")
    return 1 if problems else 0


def _debug(source: str, program: Path, stop_at: list[int], step: bool, studio: bool = False) -> int:
    """Build for debugging and run it here: it pauses, and the person types commands (see runtime/debug.py).

    With studio (Alankar Studio's debugger, studio/windows/debugger.c): first each line's plain-English
    explanation, as "01 line TAB N TAB words" lines, then the program runs in the protocol mode, Studio sending
    its commands and answers."""
    import os
    from ..workfolders import work_folder
    with work_folder("alankar-debug-") as work:
        result = build(source, work / program_file(program).name, path=program, debugging=True)
        _warn(result.warnings)
        if studio:
            from ..debugger.explain import explain
            for number, words in explain(source, program).items():
                print(f"\x01line\t{number}\t{words}")
            print("\x01ready", flush=True)
        else:
            where = f"line {', '.join(map(str, stop_at))}" if stop_at else "'pause here' lines"
            print(f"Debugging {program.name}. It pauses at {'its first line and ' if step else ''}{where}; "
                  f"type 'help' when it does.", flush=True)
        # (Studio gives its breakpoints in ALANKAR_BREAKPOINTS itself: there can be more than a command line holds)
        lines = ",".join(map(str, stop_at)) if stop_at or not studio else os.environ.get("ALANKAR_BREAKPOINTS", "")
        env = dict(os.environ, ALANKAR_DEBUG="protocol" if studio else "terminal", ALANKAR_BREAKPOINTS=lines)
        if step:
            env["ALANKAR_DEBUG_STEP"] = "1"
        return subprocess.run([str(result.exe)], env=env, **own_handles()).returncode


def run_command(program: Path) -> str:
    """The exact command that runs this program from the current folder."""
    try:
        where = str(program.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        where = str(program.resolve())
    if " " in where:
        where = f'"{where}"'
    if shutil.which("alankar"):
        return f"alankar run {where}"
    python = sys.executable
    on_path = shutil.which("python")
    if on_path and Path(on_path).resolve() == Path(python).resolve():
        python = "python"
    elif " " in python:
        python = f'"{python}"'
    return f"{python} -m alankar run {where}"


def _write(args) -> int:
    from ..ai import DEFAULT_MODEL, AIError, file_name_for, write_program

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # a console that cannot show some letters still works

    output: Path = args.output or Path(file_name_for(args.description))
    if output.suffix.lower() != ".alk":
        output = output.with_suffix(".alk")
    if output.exists() and not args.force:
        if args.output:
            print(f"'{output}' already exists. Choose another name, or add --force to replace it.", file=sys.stderr)
            return 1
        stem, n = output.stem, 2
        while output.exists():
            output, n = output.with_name(f"{stem}_{n}.alk"), n + 1

    try:
        result = write_program(args.description, attempts=max(1, args.attempts),
                               model=args.model or DEFAULT_MODEL,
                               progress=lambda message: print(message, file=sys.stderr, flush=True))
    except AIError as problem:
        print(f"AI problem: {problem}", file=sys.stderr)
        return 3

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(result.program, encoding="utf-8")
    print(result.program, end="", flush=True)
    print("", file=sys.stderr)
    if not result.clean:
        print(f"Saved {output}, but the AI couldn't fix every mistake after {result.attempts} tries:", file=sys.stderr)
        for problem in result.problems:
            print(f"  {problem}", file=sys.stderr)
        if args.run:
            print("Not running it until the mistakes are fixed.", file=sys.stderr)
        return 1

    print(f"Saved {output} (checked by the compiler: no mistakes).", file=sys.stderr)
    if not args.run:
        print(f"To run it:  {run_command(output)}", file=sys.stderr)
        return 0
    print("Running it now:", file=sys.stderr)
    print("", file=sys.stderr, flush=True)
    try:
        return _run(result.program, output)
    except BuildError as problem:
        print(f"Build problem: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
