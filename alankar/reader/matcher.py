"""Reader, step 3: match each line against the pattern table and build the tree.

A line that ends with a colon starts a group of steps (if, otherwise, the
loops, teach). The steps that belong to it are the lines below it that are
moved in further; they become its `body`:

    if age is at least 18:          <- If, body = the two shows
        show "adult"
        show "may vote"
    otherwise:                      <- attached to the If above
        show "minor"
"""

from __future__ import annotations

import contextvars
import difflib
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from ..errors import AlankarError, Fix
from .lexer import SourceLine, Token, TokenKind, read_lines
from .patterns import Pattern, Punct, Slot, Word, load_patterns
from .tree import Power, AiStep, ListLiteral, BoardAction, BoardEvent, BoardPin, PinReading, NumberLiteral, CreateWindow, AddControl, WhenEvent, WindowAction, ChangeItem, Item, TurnPin, MachineCode, UseC, CCall, CCallSentence, PauseHere, ShowMe, Pretend, AskAI, Send, Together, Meanwhile, GiveEach, GetPage, KeepRecord, RecordLine, RunProgram, FileAction, Measure, UseMode, StopProgram, Use, KeepPrivate, Variant, SentenceRef, Freeze, Unpack, YesNoLiteral, TestThat, Remember, Forget, KeepRemembered, Remove, SetEntry, ForRange, Choices, Depending, FailWith, MakeSure, ReadFile, Try, Wait, WriteFile, TextLiteral, FieldRef, Logic, When, AddToEnd, Ask, BinaryOp, Call, CallSentence, ForEach, GiveBack, If, NameRef, Otherwise, Teach, Program, Repeat, Sentence, Set, Show, Skip, Stop, While
from .values import CFUNCTIONS, CHOICES, TAUGHT, VARIANTS, read_call, read_value

Captured = dict[str, list[Token]]
# Steps for something that happens (written at the left edge): their first words ('every', 'when') can still start
# a taught sentence, as 'to every square:' does.
EVENT_SENTENCES = {"happens", "frame", "pressed", "scheduling"}  # (scheduling: every day at 9am:, which always ends
#                                                                    in a time and a colon, as a taught sentence never does)


def _makes_game_window(lines) -> bool:
    return any([t.value for t in line.tokens[:4]] == ["create", "a", "game", "window"] or
               [t.value for t in line.tokens[:5]] == ["create", "a", "resizable", "game", "window"] for line in lines)


def read_program(
    source: str,
    patterns: tuple[Pattern, ...] | None = None,
    problems: list[AlankarError] | None = None,
    path: Path | None = None,
) -> Program:
    """Reader entry point: program text in, sentence tree out.

    Without `problems`, the first mistake stops reading. With it, mistakes are
    collected and every line that can be read is still read.
    path: where the program is, so the files it uses ('use the sentences from ...') are found next to it.
    """
    from ..packages import RESOLVER, Resolver
    found: list[AlankarError] = []
    where = Path(path).resolve() if path else None
    resolver = RESOLVER.get()
    token = RESOLVER.set(Resolver.for_program(where)) if resolver is None else None
    loaded_token = _LOADED.set({}) if _LOADED.get() is None else None
    try:
        module = _read(source, load_patterns() if patterns is None else patterns, found, problems is not None,
                       where, ())
        resolver = RESOLVER.get()
    finally:
        if token is not None:
            RESOLVER.reset(token)
        if loaded_token is not None:
            _LOADED.reset(loaded_token)
    found.sort(key=lambda p: (bool(p.file), p.line or 0, (p.span or (0, 0))[0]))
    if problems is None:
        if found:
            raise found[0]
    else:
        problems.extend(found)
    program = Program(module.used + module.sentences)
    program.private = module.private_from_used
    program.c_files = list(module.c_files)
    program.packages = resolver  # the package versions chosen, for the lock file
    program.folder = str(where.parent) if where else ""
    return program


@dataclass
class _Module:
    """One file, read: its sentences, and what files that use it can use."""
    sentences: list
    taught: dict = field(default_factory=dict)    # words -> (name, takes input, line, named inputs)
    choices: dict = field(default_factory=dict)
    variants: dict = field(default_factory=dict)
    used: list = field(default_factory=list)      # the sentences it gets from files it uses
    private_from_used: dict = field(default_factory=dict)  # names those files keep private -> the file
    private_sentences: dict = field(default_factory=dict)  # of those, the taught sentences -> the file
    c_files: list = field(default_factory=list)   # .obj and .lib files its C functions are in


MACHINE_HEADER = "run these machine instructions:"


def _machine_code(source: str) -> tuple[str, dict]:
    """Take the lines below 'run these machine instructions:' out of the program (they are processor
    instructions, not Alankar): the program without them, and header line number -> [(number, text)]."""
    raws = source.splitlines()
    blocks: dict = {}
    i = 0
    while i < len(raws):
        if " ".join(raws[i].split()).lower() == MACHINE_HEADER:
            indent = len(raws[i]) - len(raws[i].lstrip())
            header, taken = i + 1, []
            i += 1
            while i < len(raws) and (not raws[i].strip() or len(raws[i]) - len(raws[i].lstrip()) > indent):
                if raws[i].strip():
                    taken.append((i + 1, raws[i].strip()))
                raws[i] = ""
                i += 1
            while taken and not taken[-1][1]:
                taken.pop()
            blocks[header] = taken
            continue
        i += 1
    return "\n".join(raws), blocks


def _read(source: str, patterns, found: list[AlankarError], collect: bool, path: Path | None,
          using: tuple[Path, ...], file: str = "") -> _Module:
    source, machine_code = _machine_code(source)
    lines = read_lines(source, found if collect else None)
    for line in lines:
        line.file = file
    uses = [line for line in lines if line.tokens and line.tokens[0].kind is TokenKind.WORD
            and line.tokens[0].value == "use" and find_match(line, patterns)
            and find_match(line, patterns)[0].sentence == "use" and not _is_c_function(line)]
    modules = [_use(line, patterns, found, collect, path, using) for line in uses]
    modules = [module for module in modules if module is not None]
    c_functions = _c_functions(lines, patterns, found, path)
    taught = _taught_sentences(lines, patterns)
    for module in modules:  # a used file's sentences can be used here too
        for words, entry in module.taught.items():
            taught.setdefault(words, entry)
    # (the forms of what happens on a board, 'every 2 seconds:', always end in a time and ':', which a taught
    # sentence never does, so 'to every square:' can still be taught: the built-in forms are tried first)
    # (a game's sentences, 'draw ...', 'fill ...', start with words other programs may teach: they are Alankar's own
    # only in a program that makes a game window; in any other, a taught sentence keeps its first word)
    taught_first = {words[0] for words in taught}
    if not _makes_game_window(lines):
        patterns = tuple(p for p in patterns if p.sentence not in _GAME_BUILDERS or p.first_word not in taught_first)
    # (the design pillar's sentences, 'scale part by 2', 'cut ... from', 'round the edges of ...', likewise give way to
    # a taught sentence with the same first word, so 'to scale a list:' still works; then 'part scaled by 2' does it)
    patterns = tuple(p for p in patterns if p.sentence not in _DESIGN_BUILDERS or p.first_word not in taught_first)
    # (the robotics pillar's, 'find the red ball in the camera', 'follow the line', give way in the same way, so 'to
    # find in a list:' still works)
    patterns = tuple(p for p in patterns if p.sentence not in _ROBOTICS_BUILDERS or p.first_word not in taught_first)
    # (and the automation pillar's, 'type ... into', 'click ... in', 'press ... in', 'plan these changes:', so 'to
    # press a flower:' still works)
    patterns = tuple(p for p in patterns if p.sentence not in _AUTOMATION_BUILDERS or p.first_word not in taught_first)
    # (and they are tried after Alankar's others, so 'hide is 3' still names a value)
    patterns = (tuple(p for p in patterns if p.sentence not in _GAME_BUILDERS)
                + tuple(p for p in patterns if p.sentence in _GAME_BUILDERS))
    # ('save {value} to {file}', for 'save photo in grey to "grey.jpg"', is tried last of all, so 'save the frame at
    # 2 seconds of clip to ...' stays the media pillar's)
    patterns = (tuple(p for p in patterns if not _saves_any_value(p))
                + tuple(p for p in patterns if _saves_any_value(p)))
    starters = {p.first_word for p in patterns if p.first_word and p.sentence not in EVENT_SENTENCES} - {"to"}
    clashing: set[str] = set()
    for words, (name, _, line_number, _) in list(taught.items()):
        if words[0] in starters:  # 'to say hello:' would clash with 'say' (show)
            line = next(l for l in lines if l.number == line_number)
            found.append(AlankarError(
                f"'{words[0]}' already starts one of Alankar's own sentences, so a taught sentence can't start "
                f"with it.", at=line,
                why=f"Then '{name} ...' could mean two different things.",
                fix="Choose another first word, for example 'to greet a person:'.", span=line.tokens[1].span,
            ))
            del taught[words]
            clashing.add(name)
    patterns = patterns + tuple(
        Pattern("call", tuple(Word(w) for w in words) + ((Slot("value"),) if with_value else ()),
                name + (" {value}" if takes_input else ""), f"taught on line {line_number}")
        for words, (name, takes_input, line_number, options) in taught.items()
        for with_value in ((True,) if takes_input else (False, True) if options else (False,)))
    patterns = patterns + tuple(  # 'srand of 42' on its own line
        Pattern("c call", (Word(name),) + ((Word("of"), Slot("value")) if f.params else ()), name, "C function")
        for name, (f, _) in c_functions.items())
    items: list[tuple[SourceLine, Sentence | None]] = []
    private_words = _private_uses(lines, modules)
    reading = TAUGHT.set({words: (name, takes_input, options)
                          for words, (name, takes_input, _, options) in taught.items()})
    choices, variants = _declared_choices(lines, patterns, found), _declared_variants(lines, patterns)
    for module in modules:
        choices = {**module.choices, **choices}
        variants = {**module.variants, **variants}
    choosing = CHOICES.set(choices)
    varying = VARIANTS.set(variants)
    c_using = CFUNCTIONS.set({name: f for name, (f, _) in c_functions.items()})
    machine_using = MACHINE_CODE.set(machine_code)
    try:
        for line in lines:
            try:
                if line in private_words:
                    raise private_words[line]
                sentence = match_line(line, patterns)
                if isinstance(sentence, Teach) and sentence.name in clashing:
                    sentence = None  # already reported; leave out its steps too, so they add no more mistakes
                items.append((line, sentence))
            except AlankarError as mistake:
                found.append(mistake)
                items.append((line, None))  # keep its place, so the lines moved in below it are still grouped
    finally:
        TAUGHT.reset(reading)
        CHOICES.reset(choosing)
        VARIANTS.reset(varying)
        CFUNCTIONS.reset(c_using)
        MACHINE_CODE.reset(machine_using)
    sentences, _ = _group(items, 0, 0, found)
    module = _Module(sentences, taught, choices, variants)
    module.c_files = sorted({str(where) for _, where in c_functions.values() if where is not None})
    for used in modules:
        module.used += used.used + used.sentences
        module.private_from_used.update(used.private_from_used)
        module.private_sentences.update(used.private_sentences)
    return module


def _c_functions(lines, patterns, found: list[AlankarError], path: Path | None) -> dict:
    """The C functions this file uses ('use the C function ...'): name -> (CFunction, the file it is in or None)."""
    from ..cfunctions import C_LIBRARY, CFunction, SignatureError, read_signature
    known: dict = {}
    for line in lines:
        if not (len(line.tokens) > 4 and line.tokens[0].value == "use" and _is_c_function(line)):
            continue
        match = find_match(line, patterns)
        if match is None or "name" not in match[1]:
            continue
        captured = match[1]
        name = captured["name"][0].text
        if line.tokens[2].value == "python":
            function = _python_function(line, captured, found)
            if "name2" in captured:  # 'as letters': called that here
                name = captured["name2"][0].text
            if function is not None:
                if name.lower() in known:
                    found.append(AlankarError(f"'{name}' is already used, a few lines above.", at=line,
                                              fix="Use each function once.", span=captured["name"][0].span))
                    continue
                known[name.lower()] = (function, None)
            continue
        where = None
        if "words" in captured:
            try:
                params, returns = read_signature([t.value for t in captured["words"]])
            except SignatureError as problem:
                found.append(AlankarError(
                    f"I can't tell what '{name}' takes and gives back: {problem}.", at=line,
                    fix="For example: 'which takes a whole number and a decimal number and gives back text' "
                        "(or 'takes nothing', 'gives back nothing').", span=captured["words"][0].span))
                continue
            function = CFunction(name, params, returns)
        elif name.lower() in C_LIBRARY:
            function = C_LIBRARY[name.lower()]
        else:
            found.append(AlankarError(
                f"I don't know what the C function '{name}' takes and gives back.", at=line,
                why="The functions of the C library that I know are: " + ", ".join(sorted(C_LIBRARY)) + ".",
                fix=f"Say it in words: 'use the C function {name} from myfile.obj, which takes a whole number and "
                    f"gives back a whole number'.", span=captured["name"][0].span))
            continue
        if "file" in captured:
            written = captured["file"][0].text if captured["file"][0].kind is TokenKind.WORD else captured["file"][0].value
            where = ((path.parent if path else Path.cwd()) / written).resolve()
            if where.suffix.lower() not in (".obj", ".lib", ".o", ".a"):
                found.append(AlankarError(
                    f"'{written}' isn't a file a C function can be linked from.", at=line,
                    why="C functions are built into the program from a .obj or .lib file (a .dll is used through "
                        "the .lib made with it).", fix="Name the .obj or .lib file.", span=captured["file"][0].span))
                continue
            if not where.is_file():
                found.append(AlankarError(f"I can't find the file '{written}'.", at=line,
                                          why=f"It is looked for in {where.parent}.",
                                          fix="Check the name, and that the file is next to this program.",
                                          span=captured["file"][0].span))
                continue
            function = CFunction(function.name, function.params, function.returns, written)
        known[name.lower()] = (function, where)
    return known


def _python_function(line: SourceLine, captured, found: list[AlankarError]):
    """'use the Python function median from statistics, which takes ... and gives back ...' (or a method)."""
    from ..cfunctions import CFunction, SignatureError, read_signature
    name = captured["name"][0].text
    method = line.tokens[3].value == "method"
    what = "method" if method else "function"
    if "words" not in captured:
        found.append(AlankarError(
            f"I don't know what the Python {what} '{name}' takes and gives back.", at=line,
            why="Python doesn't say what kinds of value its functions take, so the program has to.",
            fix=(f"Say it in words: 'use the Python method {name}, which takes a Python value and gives back text'."
                 if method else f"Say it in words: 'use the Python function {name} from "
                 f"{captured['file'][0].text if 'file' in captured else 'statistics'}, which takes a list of decimal "
                 f"numbers and gives back a decimal number'."), span=captured["name"][0].span))
        return None
    try:
        params, returns = read_signature([t.value for t in captured["words"]], python=True)
    except SignatureError as problem:
        found.append(AlankarError(
            f"I can't tell what '{name}' takes and gives back: {problem}.", at=line,
            fix="For example: 'which takes a list of decimal numbers and gives back a decimal number' (or 'takes "
                "nothing', 'gives back nothing', 'a Python value').", span=captured["words"][0].span))
        return None
    if method and not params:
        found.append(AlankarError(
            f"A Python method is used on the first value it is given, so '{name}' must take at least one.", at=line,
            fix=f"For example: 'use the Python method {name}, which takes a Python value and gives back text'.",
            span=captured["words"][0].span))
        return None
    library = ""
    if not method:
        token = captured["file"][0]
        library = "".join(t.text for t in captured["file"]) if len(captured["file"]) > 1 else (
            token.text if token.kind is TokenKind.WORD else token.value)
    called = captured["name2"][0].text if "name2" in captured else name
    return CFunction(called, params, returns, python=library, method=method, python_name=name)


MACHINE_CODE: contextvars.ContextVar[dict] = contextvars.ContextVar("machine_code", default={})
# Files already read while reading one program: a file used twice (or by two files the program uses) is read
# once, so its sentences are taught once; a later use only learns their words.
_LOADED: contextvars.ContextVar[dict | None] = contextvars.ContextVar("loaded", default=None)


def _is_c_function(line: SourceLine) -> bool:
    """'use the C function ...', or a Python function or method (alankar/bridges/python.py), which are used
    the same way."""
    return [t.value for t in line.tokens[1:4]] in (["the", "c", "function"], ["the", "python", "function"],
                                                    ["the", "python", "method"])


def _package(line: SourceLine, captured, found: list[AlankarError], path: Path | None) -> tuple[Path, str] | None:
    """The file a 'use the shapes package, version 1' line means, and how to name it in messages."""
    from ..packages import RESOLVER, Resolver
    name = captured["name"][0].text
    wanted = None
    if "value" in captured:
        wanted = "".join(t.value if t.kind is TokenKind.TEXT else t.text for t in captured["value"])
        from ..packages import is_version
        if not is_version(wanted):
            found.append(AlankarError(f"'{wanted}' isn't a version.", at=line,
                                      why="A version is one to three whole numbers with dots between: 1, 1.2 or 1.2.3.",
                                      fix=f"For example 'use the {name} package, version 1'.",
                                      span=(captured["value"][0].span[0], captured["value"][-1].span[1])))
            return None
    resolver = RESOLVER.get() or Resolver.for_program(path)
    start = path.parent if path else Path.cwd()
    chosen = resolver.choose(name, wanted, start)
    asked = f"version {wanted} of the {name} package" if wanted else f"the {name} package"
    lock = "alankar.lock"
    if isinstance(chosen, tuple):
        pass
    elif chosen == "missing":
        found.append(AlankarError(
            f"I can't find the {name} package.", at=line,
            why=f"Packages are looked for in a 'packages' folder next to the program or in a folder above it, one "
                f"folder for each version: packages/{name}/1.0.0/{name}.alk; then among the packs installed with "
                f"'alankar pack add'.",
            fix=f"Put the package there, or install its pack (or check its name).", span=captured["name"][0].span))
        return None
    elif chosen.startswith("pack "):
        _, version, problem = chosen.split(" ", 2)
        found.append(AlankarError(
            f"The installed {name} pack {version} can't be used: {problem}.", at=line,
            why="An installed pack is checked each time it is used: its signature, and every file against the "
                "SHA-256 its signed pack.toml lists, so a pack changed after it was installed is never built in.",
            fix=f"Install the pack again from its .alkpack ('alankar pack add'), or remove it ('alankar pack "
                f"remove {name}').", span=captured["name"][0].span))
        return None
    elif chosen.startswith("no version "):
        found.append(AlankarError(
            f"There is no {asked}.", at=line, why=f"The versions there are: {chosen[len('no version '):]}.",
            fix="Ask for one of those, or add the version you need to the packages folder."))
        return None
    elif chosen.startswith("locked "):
        found.append(AlankarError(
            f"{lock} says to use the {name} package {chosen.split()[1]}, but it isn't in the packages folder.",
            at=line, why="The lock file records the exact version this program was built with.",
            fix="Put that version back, or choose again with 'alankar update' and the program's name."))
        return None
    elif chosen.startswith("other "):
        found.append(AlankarError(
            f"This folder's {lock} uses the {name} package {chosen.split()[1]}, which isn't {asked}.", at=line,
            why=f"A folder is one project: every program in it shares {lock}, so they all use the same version of "
                f"each package (another program here locked {chosen.split()[1]}).",
            fix=f"Ask for a version {chosen.split()[1]} fits, put this program in a folder of its own, or choose "
                f"again for the whole folder with 'alankar update' and this program's name."))
        return None
    elif chosen.startswith("changed "):
        found.append(AlankarError(
            f"The {name} package {chosen.split()[1]} has changed since {lock} was written.", at=line,
            why="A locked package must stay exactly as it was, so the program is built the same way every time "
                "and on every computer.",
            fix="Put it back as it was, or, if the change is meant, lock it again with 'alankar update' and the "
                "program's name."))
        return None
    version, folder = chosen
    from ..packs import is_installed_pack
    if is_installed_pack(folder):
        return folder / f"{name}.alk", f"the {name} pack {version} ({name}.alk)"
    return folder / f"{name}.alk", f"packages/{name}/{version}/{name}.alk"


def _use(line: SourceLine, patterns, found: list[AlankarError], collect: bool, path: Path | None,
         using: tuple[Path, ...]) -> "_Module | None":
    """Read the file a 'use the sentences from ...' line names (or the package a 'use the ... package' line
    names): what this program can use from it."""
    pattern, captured = find_match(line, patterns)
    if "file" not in captured:
        resolved = _package(line, captured, found, path)
        if resolved is None:
            return None
        target, written = resolved
        return _load(target, written, line, patterns, found, path, using)
    tokens = captured["file"]
    if len(tokens) != 1 or (tokens[0].kind is TokenKind.WORD and "." not in tokens[0].text):
        found.append(AlankarError("Write the file's name itself, for example 'use the sentences from shapes.alk'.",
                                  at=line, why="The file is read when the program is built, not when it runs.",
                                  fix="Write the name of an Alankar file, ending in .alk."))
        return None
    written = tokens[0].text if tokens[0].kind is TokenKind.WORD else tokens[0].value
    base = path.parent if path else Path.cwd()
    target = (base / written).resolve()
    if target in using or target == path:
        found.append(AlankarError(f"'{written}' uses this file, so this file can't use it back.", at=line,
                                  why="Each file would need the other to be read first.",
                                  fix="Move the sentences both need into a third file, and use that from both."))
        return None
    if not target.is_file():
        found.append(AlankarError(f"I can't find the file '{written}'.", at=line,
                                  why=f"It is looked for in {base}.",
                                  fix="Check the name, and that the file is next to this program (or in a folder "
                                      "next to it, like lib/shapes.alk)."))
        return None
    return _load(target, written, line, patterns, found, path, using)


def _load(target: Path, written: str, line, patterns, found, path, using) -> "_Module | None":
    if target in using or target == path:
        found.append(AlankarError(f"'{written}' uses this file, so this file can't use it back.", at=line,
                                  why="Each file would need the other to be read first.",
                                  fix="Move the sentences both need into a third file, and use that from both."))
        return None
    loaded = _LOADED.get()
    if loaded is not None and target in loaded:  # read already: its words, without teaching them again
        known = loaded[target]
        return _Module([], dict(known.taught), dict(known.choices), dict(known.variants),
                       private_from_used=dict(known.private_from_used),
                       private_sentences=dict(known.private_sentences))
    source = target.read_text(encoding="utf-8-sig")
    inner_found: list[AlankarError] = []
    module = _read(source, patterns, inner_found, True, target, using + ((path,) if path else ()), file=written)
    for mistake in inner_found:
        if not mistake.file:  # a mistake with no line (it can't be shown in that file): show it here
            mistake.file = written
    found.extend(inner_found)
    exported = _exported(module, written, found)
    if loaded is not None:
        loaded[target] = exported
    return exported


def _exported(module: "_Module", file: str, found: list[AlankarError]) -> "_Module":
    """What a program can use from a file it uses: its taught sentences, fixed values, choices and variants,
    except those it keeps private (they are renamed, so only that file's own sentences can use them)."""
    private = {s.name for s in module.sentences if isinstance(s, KeepPrivate)}
    kept: list = []
    for sentence in module.sentences:
        if isinstance(sentence, (Teach, Choices, Variant)) or (isinstance(sentence, Set) and sentence.constant):
            kept.append(sentence)
        elif not isinstance(sentence, (KeepPrivate, TestThat, Use)):
            found.append(AlankarError(
                "A file that other programs use only teaches sentences and fixes values, so this step would never "
                "run.", at=sentence.line,
                why="'use the sentences from ...' takes its sentences, fixed values, choices and variants, not "
                    "its other steps.",
                fix="Move this step into a program of its own, or into a taught sentence."))
    names = {s.name for s in kept if isinstance(s, (Teach, Set))}
    for name in sorted(private - names):
        line = next(s.line for s in module.sentences if isinstance(s, KeepPrivate) and s.name == name)
        found.append(AlankarError(f"This file teaches no sentence and fixes no value called '{name}'.", at=line,
                                  fix="Use the words of a sentence it teaches, or a name it fixes with 'is always'."))
    hidden = {name: f"{file}: {name}" for name in private & names}
    taught_names = {s.name for s in kept if isinstance(s, Teach)}
    _rename(kept, hidden)
    taught = {words: entry for words, entry in module.taught.items() if entry[0] not in private}
    exported = _Module(kept, taught, module.choices, module.variants)
    exported.used = module.used
    exported.private_from_used = {**module.private_from_used, **{name: file for name in private & names}}
    exported.private_sentences = {**module.private_sentences, **{name: file for name in private & taught_names}}
    return exported


def _rename(node, hidden: dict[str, str]) -> None:
    """Give private names their hidden names, everywhere in these sentences."""
    if not hidden:
        return
    if isinstance(node, list):
        for item in node:
            _rename(item, hidden)
        return
    if not hasattr(node, "__dataclass_fields__"):
        return
    if isinstance(node, (Teach, Call, SentenceRef, NameRef, Set)) and getattr(node, "name", None) in hidden:
        node.name = hidden[node.name]
    for name in node.__dataclass_fields__:
        value = getattr(node, name)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, tuple):
                    for part in item:
                        _rename(part, hidden)
                else:
                    _rename(item, hidden)
        elif isinstance(value, dict):  # (a board sentence's values, by role)
            for item in value.values():
                _rename(item, hidden)
        elif hasattr(value, "__dataclass_fields__") and not isinstance(value, SourceLine):
            _rename(value, hidden)


def _private_uses(lines, modules) -> dict:
    """Lines of this file that start with the words of a sentence a used file keeps private."""
    private = {}
    for module in modules:
        for name, file in module.private_sentences.items():
            private[tuple(name.split())] = (name, file)
    found = {}
    for line in lines:
        words = tuple(t.value for t in line.tokens if t.kind is TokenKind.WORD)
        for private_words, (name, file) in private.items():
            size = len(private_words)
            if any(words[i:i + size] == private_words for i in range(len(words) - size + 1)):
                found[line] = AlankarError(
                    f"'{name}' is kept private to {file}, so it can't be used here.", at=line,
                    why=f"{file} says 'keep {name} private to this file': only its own sentences use it.",
                    fix=f"Use the sentences {file} doesn't keep private.")
    return found


def _taught_sentences(lines, patterns) -> dict[tuple[str, ...], tuple[str, bool, int, tuple[str, ...]]]:
    """Every 'to ...:' line, read first so a taught sentence can be used above where it is taught.
    Several with the same words ('to speak a dog:', 'to speak a cat:') share one entry."""
    taught = {}
    for line in lines:
        first = line.tokens[0] if line.tokens else None
        if first is None or first.kind is not TokenKind.WORD or first.value != "to" or not opens_block(line):
            continue
        found = find_match(line, patterns)
        if found and found[0].sentence == "teach":
            words = tuple(t.value for t in found[1]["words"])
            try:
                options = tuple(n.value for n, _ in _option_parts(found[1].get("value", []), line))
            except AlankarError:
                options = ()  # reported when the line itself is read
            name, takes, number, known = taught.get(words, (" ".join(words), "name" in found[1], line.number, ()))
            taught[words] = (name, takes, number, known + tuple(o for o in options if o not in known))
    return taught


def _option_parts(tokens: list[Token], line: SourceLine) -> list[tuple[Token, list[Token]]]:
    """'greeting "Hello" and times 2' -> each named input with the tokens of its value (none: no value)."""
    parts, current = [], []
    for token in tokens + [None]:
        if token is None or token.kind is TokenKind.COMMA or (token.kind is TokenKind.WORD and token.value == "and"):
            if current:
                if current[0].kind is not TokenKind.WORD:
                    raise AlankarError("Each named value starts with its name.", at=line,
                                       why="For example 'to greet a person with greeting \"Hello\":' names 'greeting' "
                                           "and gives \"Hello\" as the value used when it is left out.",
                                       fix="Put a name after 'with'.", span=current[0].span)
                parts.append((current[0], current[1:]))
            current = []
        else:
            current.append(token)
    return parts


def _declared_choices(lines, patterns, problems) -> dict[str, str]:
    """Every 'light is one of red, amber, green', read first: each choice word -> its kind."""
    options: dict[str, str] = {}
    for line in lines:
        words = [t.value if t.kind is TokenKind.WORD else None for t in line.tokens[:4]]
        if len(words) < 4 or words[1:4] != ["is", "one", "of"]:
            continue
        found = find_match(line, patterns)
        if not found or found[0].sentence != "choices":
            continue
        for token in found[1]["names"]:
            if token.kind is TokenKind.WORD and token.value != "and":
                if token.value in options and options[token.value] != words[0]:
                    problems.append(AlankarError(
                        f"'{token.value}' is already a choice of '{options[token.value]}'.", at=line,
                        why="Each choice word belongs to one kind, so it is always clear what it means.",
                        fix="Use a different word for this choice.", span=token.span))
                    continue
                options[token.value] = words[0]
    return options


def _declared_variants(lines, patterns) -> dict[str, str]:
    """Every 'a shape is a circle with radius, or a square with side', read first: 'circle' -> 'shape'."""
    kinds: dict[str, str] = {}
    for line in lines:
        words = [t.value if t.kind is TokenKind.WORD else None for t in line.tokens[:4]]
        if len(words) < 4 or words[0] not in ("a", "an") or words[2] != "is" or words[3] not in ("a", "an"):
            continue
        found = find_match(line, patterns)
        if not found or found[0].sentence != "variant":
            continue
        try:
            for option, _, _ in _variant_options(found[1]["value"], line):
                kinds.setdefault(option, words[1])
        except AlankarError:
            pass  # reported when the line itself is read
    return kinds


def _variant_options(tokens: list[Token], line: SourceLine) -> list[tuple[str, list[str], tuple[int, int]]]:
    """'a circle with radius, or a square with side' -> [('circle', ['radius'], ...), ('square', ['side'], ...)]."""
    parts, current = [], []
    for token in tokens + [None]:
        if token is None or (token.kind is TokenKind.WORD and token.value == "or"):
            while current and current[-1].kind is TokenKind.COMMA:
                current.pop()
            parts.append(current)
            current = []
        else:
            current.append(token)
    options = []
    for part in parts:
        words = [t for t in part if t.kind is TokenKind.WORD]
        if (len(part) < 2 or part[0].kind is not TokenKind.WORD or part[0].value not in ("a", "an")
                or part[1].kind is not TokenKind.WORD or (len(part) > 2 and part[2].value != "with")
                or any(t.kind not in (TokenKind.WORD, TokenKind.COMMA) for t in part)):
            span = (part[0].span[0], part[-1].span[1]) if part else None
            raise AlankarError(
                "Each kind is written 'a name with field, field', and the kinds are separated by 'or'.", at=line,
                why="For example: 'a shape is a circle with radius, or a square with side'.",
                fix="Write each kind as 'a ...' followed by 'with' and its fields (or nothing, for a kind with no "
                    "fields).", span=span)
        fields = [t.value for t in words[3:] if t.value != "and"]
        options.append((part[1].value, fields, (part[0].span[0], part[-1].span[1])))
    return options


def opens_block(line: SourceLine) -> bool:
    return bool(line.tokens) and line.tokens[-1].kind is TokenKind.COLON


def _group(items, start: int, indent: int, problems: list[AlankarError],
           in_depending: bool = False) -> tuple[list[Sentence], int]:
    """The sentences from items[start:] that are moved in by exactly `indent`, with their own steps
    gathered into them. Stops at the first line that is moved in less."""
    out: list[Sentence] = []
    i = start
    while i < len(items):
        line, sentence = items[i]
        if line.indent < indent:
            break
        if line.indent > indent:
            problems.append(_moved_in_too_far(line, indent, out))
            _, i = _group(items, i + 1, line.indent + 1, [])  # skip anything moved in under it too
            continue
        i += 1
        if isinstance(sentence, MachineCode):
            pass  # its instructions were taken out before the program was read
        elif opens_block(line):
            if i < len(items) and items[i][0].indent > indent:
                body, i = _group(items, i, items[i][0].indent, problems, isinstance(sentence, Depending))
            else:
                body = []
                if sentence is not None:
                    problems.append(AlankarError(
                        "Nothing is moved in below this line.", at=line,
                        why="A line that ends with a colon starts a group of steps, and those steps are written "
                            "below it, moved in by four spaces.",
                        fix="Add the steps below it, each starting with four spaces.",
                    ))
            if sentence is not None:
                sentence.body = body
        if sentence is None:
            continue
        if isinstance(sentence, Otherwise):
            _attach_otherwise(sentence, out, problems, in_depending)
        else:
            out.append(sentence)
    return out, i


def _attach_otherwise(otherwise: Otherwise, out: list[Sentence], problems: list[AlankarError],
                      in_depending: bool = False) -> None:
    """Put 'otherwise' (or 'otherwise if') on the end of the if just above it."""
    if in_depending:  # 'otherwise:' as the last case of 'depending on'
        if otherwise.condition is not None:
            problems.append(AlankarError(
                "'otherwise if' can't be used inside 'depending on'.", at=otherwise.line,
                why="Each case of 'depending on' is a 'when it is ...:' line.",
                fix="Write another 'when it is ...:' case instead."))
        else:
            out.append(When(otherwise.line, None, body=otherwise.body))
        return
    target = out[-1] if out and isinstance(out[-1], If) else None
    while target is not None and target.otherwise is not None:
        nested = target.otherwise
        target = nested[0] if len(nested) == 1 and isinstance(nested[0], If) and nested[0].chained else None
    if target is None:
        problems.append(AlankarError(
            "This 'otherwise' has no 'if' to belong to.", at=otherwise.line,
            why="'otherwise' gives the steps for when the condition of the if just above it is no, so it must "
                "come straight after that if's steps, as far from the left as the if itself.",
            fix="Move it to just below the steps of an if, lined up with the if.",
        ))
        return
    if otherwise.condition is None:
        target.otherwise = otherwise.body
    else:
        target.otherwise = [If(otherwise.line, otherwise.condition, otherwise.body, chained=True)]


def _moved_in_too_far(line: SourceLine, indent: int, above: list[Sentence]) -> AlankarError:
    if indent == 0:
        why = "Only steps that belong to an if, repeat or teach sentence are moved in."
    else:
        why = (f"The steps around it are moved in by {indent} spaces, and nothing above it ends with a colon "
               "to start a new group.")
    return AlankarError(
        "This line is moved in, but nothing above it starts a group of steps.",
        at=line, why=why,
        fix="Remove the spaces at the start of the line." if indent == 0 else
            f"Line it up with the steps around it ({indent} spaces).",
        span=(0, line.indent),
        fixes=[Fix("Remove the spaces at the start" if indent == 0 else "Line it up", " " * indent)],
    )


# --- Matching one line against the pattern table ------------------------------

def find_match(line: SourceLine, patterns: tuple[Pattern, ...]) -> tuple[Pattern, Captured] | None:
    """The first form that fits this line, with the tokens each slot captured."""
    for pattern in patterns:
        captured = _match(pattern.parts, line.tokens, 0, 0, {}, line, patterns)
        if captured is not None:
            return pattern, captured
    return None


def match_line(line: SourceLine, patterns: tuple[Pattern, ...]) -> Sentence:
    found = find_match(line, patterns)
    if found is None:
        raise _unknown_sentence(line, patterns)
    pattern, captured = found
    if pattern.sentence == "c call":
        return CCallSentence(line, read_value(line.tokens, line))
    if pattern.sentence == "call":
        words = tuple(p.word for p in pattern.parts if isinstance(p, Word))
        call = read_call(line.tokens, line, words)
        if isinstance(call, SentenceRef):
            raise AlankarError(f"'{call.name}' needs a value to work on.", at=line,
                               fix=f"Write the value after it, for example '{call.name} 5'.")
        return CallSentence(line, call)
    return _BUILDERS[pattern.sentence](line, captured, patterns)


def _as_sentence(line: SourceLine, piece: list[Token], patterns) -> list[Token] | None:
    """The piece if it is a sentence. Its first word may be written with -ing ('start getting the page at ...,
    and meanwhile:'): then the piece with that word as it starts a sentence ('get')."""
    if find_match(_part_of(line, piece), patterns) is not None:
        return piece
    first = piece[0]
    if first.kind is not TokenKind.WORD or not first.value.endswith("ing") or len(first.value) < 6:
        return None
    stem = first.value[:-3]
    for plain in (stem, stem + "e", stem[:-1] if stem[-1] == stem[-2] else None):
        if plain:
            changed = [replace(first, value=plain), *piece[1:]]
            if find_match(_part_of(line, changed), patterns) is not None:
                return changed
    return None


def _part_of(line: SourceLine, tokens: list[Token]) -> SourceLine:
    """A piece of a line, e.g. the 'show "big"' in 'if total is more than 100, show "big"'."""
    return SourceLine(line.number, line.indent, line.span(tokens), tokens, line.raw)


def _match(parts, tokens, p: int, t: int, captured: Captured, line, patterns) -> Captured | None:
    """Try to fit tokens[t:] to parts[p:]. A slot takes the fewest tokens that let the rest fit."""
    if p == len(parts):
        return captured if t == len(tokens) else None
    part = parts[p]
    token = tokens[t] if t < len(tokens) else None
    if isinstance(part, Word):
        if token and token.kind is TokenKind.WORD and token.value == part.word:
            return _match(parts, tokens, p + 1, t + 1, captured, line, patterns)
        return None
    if isinstance(part, Punct):
        if token and (token.text == part.mark or (part.mark == "'s" and token.kind is TokenKind.POSSESSIVE)):
            return _match(parts, tokens, p + 1, t + 1, captured, line, patterns)
        return None
    if part.name == "name":  # a name is exactly one word
        if token and token.kind is TokenKind.WORD:
            return _match(parts, tokens, p + 1, t + 1, {**captured, part.key: [token]}, line, patterns)
        return None
    for end in range(t + 1, len(tokens) + 1):  # other slots need at least one token
        piece = tokens[t:end]
        if part.name == "sentence":
            piece = _as_sentence(line, piece, patterns)
            if piece is None:
                continue  # a {sentence} must itself be a sentence
        if part.name == "words" and any(t.kind is not TokenKind.WORD for t in piece):
            break  # {words} are plain words only
        if part.name == "target" and not _is_target(piece):
            continue  # a name, or name's field's field
        result = _match(parts, tokens, p + 1, end, {**captured, part.key: piece}, line, patterns)
        if result is not None:
            return result
    return None


# --- Turning matched slots into values and sentences ---------------------------

def _build_show(line: SourceLine, captured: Captured, patterns) -> Show:
    return Show(line, read_value(captured["value"], line))


def _build_show_on_the_line(line: SourceLine, captured: Captured, patterns) -> Show:
    if "value" not in captured:  # rub out the last letter shown: back, a space over it, and back again
        return Show(line, TextLiteral(line, "\b \b", span=(0, len(line.text))), new_line=False)
    return Show(line, read_value(captured["value"], line), new_line=False)


def _build_power(line: SourceLine, captured: Captured, patterns) -> Power:
    return Power(line, restart=line.tokens[0].value == "restart")


def _is_target(tokens: list[Token]) -> bool:
    kinds = [t.kind for t in tokens]
    return (len(kinds) % 2 == 1 and all(k is TokenKind.WORD for k in kinds[::2])
            and all(k is TokenKind.POSSESSIVE for k in kinds[1::2]))


def _target(tokens: list[Token], line: SourceLine):
    """'student's age' -> ('student', ['age'], where 'student' is, the value it names)."""
    root = tokens[0]
    expr = NameRef(line, root.value, span=root.span)
    for field in tokens[2::2]:
        expr = FieldRef(line, expr, field.value, field.span, span=(root.span[0], field.span[1]))
    return root.value, [t.value for t in tokens[2::2]], root.span, expr


def _build_remove(line: SourceLine, captured: Captured, patterns) -> Remove:
    name, _, span, target = _target(captured["target"], line)
    return Remove(line, name, span, target, read_value(captured["value"], line))


def _build_append(line: SourceLine, captured: Captured, patterns) -> AddToEnd:
    name, _, span, target = _target(captured["target"], line)
    at_start = any(t.kind is TokenKind.WORD and t.value == "start" for t in line.tokens[-len(captured["target"]) - 3:])
    return AddToEnd(line, name, span, read_value(captured["value"], line), target=target, at_start=at_start)


def _build_set(line: SourceLine, captured: Captured, patterns) -> Set:
    if "target" not in captured:  # change item 2 of numbers to 5
        return _change_item(line, captured)
    name, path, span, target = _target(captured["target"], line)
    if "value2" in captured:  # set prices for "pen" to 20
        return SetEntry(line, name, span, target, read_value(captured["value"], line),
                        read_value(captured["value2"], line))
    return Set(line, name, span, read_value(captured["value"], line), path=path)


def _build_ask(line: SourceLine, captured: Captured, patterns) -> Ask:
    words = [t.value for t in line.tokens if t.kind is TokenKind.WORD]
    asked_as = None
    tail = words[-4:]  # 'as a whole number', 'as decimals', 'as an exact decimal'
    if "as" in tail and tail[-1] in ("number", "numbers", "decimal", "decimals"):
        said = tail[tail.index("as"):]
        asked_as = "exact" if "exact" in said else "whole" if "whole" in said else "decimal"
    if "names" in captured:
        return Ask(line, read_names(captured["names"], line), asked_as=asked_as)
    [name] = captured["name"]
    return Ask(line, [(name.value, name.span)], read_value(captured["value"], line), asked_as=asked_as)


def _change(word: str, op: str):
    """'add 5 to total' means 'total is total plus 5'."""
    def build(line: SourceLine, captured: Captured, patterns) -> Set:
        name, path, span, target = _target(captured["target"], line)
        value = read_value(captured["value"], line)
        whole = (line.tokens[0].span[0], line.tokens[-1].span[1])
        return Set(line, name, span, BinaryOp(line, op, target, value, word, span=whole), path=path)
    return build


def _build_add(line: SourceLine, captured: Captured, patterns) -> Set:
    if "value2" not in captured:
        return _change("add", "plus")(line, captured, patterns)
    # 'add a and b' adds two values and remembers the answer as 'result'.
    left, right = read_value(captured["value"], line), read_value(captured["value2"], line)
    whole = (line.tokens[0].span[0], line.tokens[-1].span[1])
    return Set(line, RESULT, line.tokens[0].span, BinaryOp(line, "plus", left, right, "add", span=whole))


RESULT = "result"
CONTENTS = "contents"  # 'read the file notes.txt' gives the text this name


def read_file_name(tokens: list[Token], line: SourceLine):
    """notes.txt (one word with a dot, kept exactly as written), or a value: "my notes.txt", a name."""
    if len(tokens) == 1 and tokens[0].kind is TokenKind.WORD and "." in tokens[0].text:
        return TextLiteral(line, tokens[0].text, span=tokens[0].span)
    return read_value(tokens, line)


def _build_if(line: SourceLine, captured: Captured, patterns) -> If:
    condition = read_value(captured["value"], line)
    if "sentence" in captured:  # 'if total is more than 100, show total'
        return If(line, condition, [match_line(_part_of(line, captured["sentence"]), patterns)])
    return If(line, condition)


def _build_otherwise(line: SourceLine, captured: Captured, patterns) -> Otherwise:
    return Otherwise(line, read_value(captured["value"], line) if "value" in captured else None)


def _build_for(line: SourceLine, captured: Captured, patterns):
    [name] = captured["name"]
    if "value2" in captured:  # for each number from 1 to 5 (or from 5 down to 1)
        down = any(t.kind is TokenKind.WORD and t.value == "down" for t in line.tokens)
        return ForRange(line, name.value, name.span, read_value(captured["value"], line),
                        read_value(captured["value2"], line), down)
    together = [t.text.lower() for t in line.tokens[-6:-1]] == [",", "at", "the", "same", "time"]
    return ForEach(line, name.value, name.span, read_value(captured["value"], line), together=together)


def _build_pretend(line: SourceLine, captured: Captured, patterns) -> Pretend:
    words = [t.value for t in line.tokens]
    if "file" in captured:
        return Pretend(line, "file", read_file_name(captured["file"], line), read_value(captured["value"], line))
    if words[5] == "page":
        return Pretend(line, "page", read_value(captured["value"], line), read_value(captured["value2"], line))
    question = read_value(captured["value2"], line) if "value2" in captured else None
    return Pretend(line, "ai", question, read_value(captured["value"], line))


def _build_when(line: SourceLine, captured: Captured, patterns) -> When:
    if "value2" in captured:  # when it is from 90 to 100
        return When(line, [], ranges=[(read_value(captured["value"], line), read_value(captured["value2"], line))])
    values, value = [], read_value(captured["value"], line)
    while isinstance(value, Logic) and value.op == "or":  # when it is 6 or 7
        values.insert(0, value.right)
        value = value.left
    return When(line, [value] + values)


def read_names(tokens: list[Token], line: SourceLine) -> list[tuple[str, tuple[int, int]]]:
    """'a', 'a and b', 'a, b and c' -> the names, each with where it is written."""
    names, expect_name = [], True
    for token in tokens:
        separator = token.kind is TokenKind.COMMA or (token.kind is TokenKind.WORD and token.value == "and")
        if expect_name and token.kind is TokenKind.WORD and not separator:
            names.append((token.value, token.span))
            expect_name = False
        elif not expect_name and separator:
            expect_name = True
        else:
            break
    else:
        if not expect_name:
            return names
    written = line.span(tokens)
    raise AlankarError(
        f"I can't read '{written}' as names to ask for.",
        at=line,
        why="Each name is one word. Several names are separated by 'and' or commas.",
        fix="For example: 'ask for age', or 'ask for a and b'. To ask a question, write "
            "'ask \"What is your name?\" and call it name'.",
        span=(tokens[0].span[0], tokens[-1].span[1]),
    )


def _change_item(line: SourceLine, captured: Captured) -> ChangeItem:
    item = Item(line, read_value(captured["value"], line), read_value(captured["value2"], line),
                span=(line.tokens[1].span[0], captured["value2"][-1].span[1]))
    root = item.items
    while hasattr(root, "record") or isinstance(root, Item):
        root = root.items if isinstance(root, Item) else root.record
    name = getattr(root, "name", "")
    return ChangeItem(line, item, read_value(captured["value3"], line), name, getattr(root, "span", None))


def _build_window(line: SourceLine, captured: Captured, patterns) -> CreateWindow:
    [name] = captured["name"]
    made = CreateWindow(line, name.value, name.span)
    made.title = read_value(captured["value"], line) if "value" in captured and "value2" not in captured else None
    if "value2" in captured:  # , 320 by 460
        made.width, made.height = read_value(captured["value"], line), read_value(captured["value2"], line)
    if made.title is None:  # the title is the name as it is written: Calculator
        made.title = TextLiteral(line, name.text, span=name.span)
    return made


def _build_control(line: SourceLine, captured: Captured, patterns) -> AddControl:
    words = [t.value for t in line.tokens[:6] if t.kind is TokenKind.WORD]
    what = ("row of buttons" if words[2:5] == ["row", "of", "buttons"] else "text box" if words[2:4] == ["text", "box"]
            else words[2])
    if what == "row of buttons":
        return AddControl(line, what, None, None, texts=_values_in_a_row(captured["value"], line))
    [name] = captured["name"]
    if what == "menu":
        return AddControl(line, what, name.value, name.span, TextLiteral(line, name.text.capitalize(), span=name.span),
                          items=read_names(captured["names"], line))
    text = read_value(captured["value"], line) if "value" in captured else None
    return AddControl(line, what, name.value, name.span, text)


def _values_in_a_row(tokens: list[Token], line: SourceLine) -> list:
    """'"7", "8", "9" and "+"': each value, split at the commas and the 'and's outside brackets."""
    parts, part, depth = [], [], 0
    for token in tokens:
        depth += token.kind is TokenKind.LEFT_BRACKET
        depth -= token.kind is TokenKind.RIGHT_BRACKET
        if depth == 0 and (token.kind is TokenKind.COMMA or (token.kind is TokenKind.WORD and token.value == "and")):
            if part:
                parts.append(part)
            part = []
        else:
            part.append(token)
    if part:
        parts.append(part)
    return [read_value(part, line) for part in parts]


def _build_board(line: SourceLine, captured: Captured, patterns):
    """A board doing something (the 'board' sentences)."""
    words = [t.value for t in line.tokens if t.kind is TokenKind.WORD]
    value = lambda slot: read_value(captured[slot], line)
    named = (captured["name"][0].value, captured["name"][0].span) if "name" in captured else (None, None)
    if words[:3] == ["turn", "the", "built-in"]:
        return TurnPin(line, BoardPin(line, "built-in light", span=line.tokens[2].span), words[-1] == "on")
    if words[0] == "dim":
        if words[1:3] == ["the", "built-in"]:
            pin = BoardPin(line, "built-in light", span=line.tokens[2].span)
            return BoardAction(line, "dim", {"pin": pin, "percent": value("value")})
        return BoardAction(line, "dim", {"pin": value("value"), "percent": value("value2")})
    if words[0] == "set":
        return BoardAction(line, "volts", {"pin": value("value"), "volts": value("value2")})
    if words[0] == "sleep":
        seconds = value("value")
        if words[-1].startswith("minute"):
            seconds = BinaryOp(line, "times", seconds, NumberLiteral(line, 60, span=seconds.span), "times",
                               span=seconds.span)
        return BoardAction(line, "sleep", {"seconds": seconds})
    if words[0] == "read":  # I2C: read N bytes [from register R] of/from the device at address A
        roles = ["count", "register", "address"] if "register" in words else ["count", "address"]
        slots = ["value", "value2", "value3"]
        return BoardAction(line, "i2c read", {r: value(slot) for r, slot in zip(roles, slots)}, *named)
    if words[0] == "send" and "i2c" in words:
        roles = ["value", "register", "address"] if "register" in words else ["value", "address"]
        return BoardAction(line, "i2c write", {r: value(slot) for r, slot in zip(roles, ["value", "value2", "value3"])})
    if words[0] == "send" and "over" in words:
        over = words[words.index("over") + 1]
        return BoardAction(line, {"spi": "spi", "serial": "serial", "bluetooth": "bluetooth"}[over],
                           {"value": value("value")}, *named)
    if words[0] == "send":
        return BoardAction(line, "post", {"value": value("value"), "url": value("value2")})
    if words[0] == "connect":
        values = {"network": value("value")}
        if "value2" in captured:
            values["password"] = value("value2")
        return BoardAction(line, "wifi", values)
    return BoardAction(line, "advertise", {"name": value("value")})


def _build_happens(line: SourceLine, captured: Captured, patterns) -> BoardEvent:
    """Steps that run when something happens on a board (the 'happens' sentences)."""
    words = [t.value for t in line.tokens if t.kind is TokenKind.WORD]
    if words[0] == "every":
        unit = words[-1]
        every = read_value(captured["value"], line) if "value" in captured else NumberLiteral(
            line, 1, span=line.tokens[-2].span)
        scale = {"milliseconds": 1, "seconds": 1000, "second": 1000, "minutes": 60000, "minute": 60000}[unit]
        if scale != 1:
            every = BinaryOp(line, "times", every, NumberLiteral(line, scale, span=every.span), "times", span=every.span)
        return BoardEvent(line, "every", every)
    if words[:2] == ["when", "pin"]:
        return BoardEvent(line, "pin", read_value(captured["value"], line), high=words[-1] == "high")
    if "serial" in words:
        return BoardEvent(line, "serial")
    return BoardEvent(line, "phone " + words[-1])


def _build_event(line: SourceLine, captured: Captured, patterns) -> WhenEvent:
    event = line.tokens[-2].value  # clicked, chosen, changed (before the colon)
    if "name" not in captured:  # when a button is clicked:
        return WhenEvent(line, None, None, event)
    [name] = captured["name"]
    return WhenEvent(line, name.value, name.span, event)


def _saves_any_value(pattern) -> bool:
    return pattern.sentence == "save" and len(pattern.parts) > 1 and getattr(pattern.parts[1], "name", "") == "value"


def _build_save(line: SourceLine, captured) -> "AiStep":
    """save reader to digits.net; save photo cropped from 1, 1 to 200, 100 to "crop.jpg" (what is saved may have
    'to' in it: the file is what comes after the last 'to')."""
    if "name" in captured:
        return AiStep(line, "save", [_named(captured, "name", line), read_file_name(captured["file"], line)])
    tokens = line.tokens[1:]
    last = max(i for i, t in enumerate(tokens) if t.kind is TokenKind.WORD and t.value == "to")
    return AiStep(line, "save", [read_value(tokens[:last], line), read_file_name(tokens[last + 1:], line)])


def _named(captured, slot: str, line: SourceLine):
    """A {name} slot's name, as a value ('reader' in 'train reader on training 5 times')."""
    return read_value(captured[slot], line)


def _layers(tokens: list[Token], line: SourceLine):
    """'784, 128 and 10' (a list of numbers written out), or a value holding a list ('sizes')."""
    parts, part, depth = [], [], 0
    for token in tokens:
        depth += token.kind is TokenKind.LEFT_BRACKET
        depth -= token.kind is TokenKind.RIGHT_BRACKET
        if depth == 0 and (token.kind is TokenKind.COMMA or (token.kind is TokenKind.WORD and token.value == "and")):
            parts.append(part)
            part = []
        else:
            part.append(token)
    parts.append(part)
    if len(parts) == 1:
        return read_value(tokens, line)
    if any(not p for p in parts):
        raise AlankarError("Each layer is a number, with commas and 'and' between them.", at=line,
                           fix="For example 'with layers of 784, 128 and 10'.", span=(tokens[0].span[0], tokens[-1].span[1]))
    return ListLiteral(line, [read_value(p, line) for p in parts], span=(tokens[0].span[0], tokens[-1].span[1]))


def _build_network(line: SourceLine, captured, patterns) -> AiStep:
    name, span = captured["name"][0].value, captured["name"][0].span
    if line.tokens[0].value == "create":
        return AiStep(line, "create", [_layers(captured["value"], line)], name, span)
    return AiStep(line, "load", [read_file_name(captured["file"], line)], name, span)


def _build_train(line: SourceLine, captured, patterns) -> AiStep:
    if "value" in captured:
        times = read_value(captured["value"], line)
    else:  # once
        word = next(t for t in line.tokens if t.kind is TokenKind.WORD and t.value == "once")
        times = NumberLiteral(line, 1, span=word.span, written="1")
    return AiStep(line, "train", [_named(captured, "name", line), _named(captured, "name2", line), times],
                  progress=line.tokens[-1].kind is TokenKind.WORD and line.tokens[-1].value == "progress")


def _build_ask_network(line: SourceLine, captured, patterns) -> AiStep:
    picture = [t.value for t in line.tokens[2:5]] == ["about", "the", "picture"]
    name, span = ((captured["name2"][0].value, captured["name2"][0].span) if "name2" in captured
                  else ("answer", line.tokens[0].span))
    return AiStep(line, "ask picture" if picture else "ask",
                  [_named(captured, "name", line), read_value(captured["value"], line)], name, span)


from .games import BUILDERS as _GAME_BUILDERS  # (the graphics and games pillar's sentences)
from .web import BUILDERS as _WEB_BUILDERS  # (the web pillar's)
from .science import BUILDERS as _SCIENCE_BUILDERS  # (the science and mathematics pillar's)
from .design import BUILDERS as _DESIGN_BUILDERS  # (the design and 3D pillar's)
from .system import BUILDERS as _SYSTEM_BUILDERS  # (the system and device pillar's)
from .security import BUILDERS as _SECURITY_BUILDERS  # (the security and encryption pillar's)
from .signals import BUILDERS as _SIGNALS_BUILDERS  # (the signals pillar's)
from .speech import BUILDERS as _SPEECH_BUILDERS  # (the speech and language pillar's)
from .documents import BUILDERS as _DOCUMENTS_BUILDERS  # (the documents and print pillar's)
from .scheduling import BUILDERS as _SCHEDULING_BUILDERS  # (the time and scheduling pillar's)
from .automation import BUILDERS as _AUTOMATION_BUILDERS  # (the automation pillar's)
from .robotics import BUILDERS as _ROBOTICS_BUILDERS  # (the robotics pillar's)
from .healthcare import BUILDERS as _HEALTH_BUILDERS  # (the healthcare pillar's)
from .cloud import BUILDERS as _CLOUD_BUILDERS  # (the cloud pillar's)

_BUILDERS: dict[str, Callable[[SourceLine, Captured, tuple[Pattern, ...]], Sentence]] = {
    **_GAME_BUILDERS,
    **_WEB_BUILDERS,
    **_SCIENCE_BUILDERS,
    **_DESIGN_BUILDERS,
    **_SYSTEM_BUILDERS,
    **_SECURITY_BUILDERS,
    **_SIGNALS_BUILDERS,
    **_SPEECH_BUILDERS,
    **_DOCUMENTS_BUILDERS,
    **_SCHEDULING_BUILDERS,
    **_AUTOMATION_BUILDERS,
    **_HEALTH_BUILDERS,
    **_ROBOTICS_BUILDERS,
    **_CLOUD_BUILDERS,
    "network": _build_network,
    "train": _build_train,
    "save": lambda line, captured, patterns: _build_save(line, captured),
    "consult": _build_ask_network,
    "window": _build_window,
    "control": _build_control,
    "event": _build_event,
    "board": _build_board,
    "happens": _build_happens,
    "windows": lambda line, captured, patterns: WindowAction(
        line, line.tokens[0].value, captured["name"][0].value, captured["name"][0].span),
    "show": _build_show,
    "same_line": _build_show_on_the_line,
    "power": _build_power,
    "set": _build_set,
    "ask": _build_ask,
    "add": _build_add,
    "subtract": _change("subtract", "minus"),
    "multiply": _change("multiply", "times"),
    "divide": _change("divide", "divide"),
    "if": _build_if,
    "otherwise": _build_otherwise,
    "repeat": lambda line, captured, patterns: Repeat(line, read_value(captured["value"], line)),
    "while": lambda line, captured, patterns: While(
        line, read_value(captured["value"], line) if "value" in captured else  # repeat forever:
        YesNoLiteral(line, True, span=(line.tokens[1].span[0], line.tokens[1].span[1]))),
    "append": _build_append,
    "for": _build_for,
    "try": lambda line, captured, patterns: Try(line, match_line(_part_of(line, captured["sentence"]), patterns)),
    "fail": lambda line, captured, patterns: FailWith(line, read_value(captured["value"], line)),
    "make": lambda line, captured, patterns: MakeSure(line, read_value(captured["value"], line)),
    "wait": lambda line, captured, patterns: Wait(line, read_value(captured["value"], line)),
    "write": lambda line, captured, patterns: WriteFile(
        line, read_value(captured["value"], line), read_file_name(captured["file"], line),
        append=line.tokens[0].value == "add"),
    "read": lambda line, captured, patterns: ReadFile(
        line, read_file_name(captured["file"], line),
        *((captured["name"][0].value, captured["name"][0].span) if "name" in captured
          else (CONTENTS, line.tokens[0].span))),
    "always": lambda line, captured, patterns: Set(
        line, captured["name"][0].value, captured["name"][0].span, read_value(captured["value"], line), constant=True),
    "remove": _build_remove,
    "get": lambda line, captured, patterns: GetPage(
        line, read_value(captured["value2" if "value2" in captured else "value"], line),
        *((captured["name"][0].value, captured["name"][0].span) if "name" in captured
          else ("page", line.tokens[0].span)),
        sending=read_value(captured["value"], line) if "value2" in captured else None),
    "record": lambda line, captured, patterns: (
        RecordLine(line, read_value(captured["value"], line)) if line.tokens[0].value == "record" else
        KeepRecord(line, read_file_name(captured["file"], line) if "file" in captured else None)),
    "run": lambda line, captured, patterns: RunProgram(
        line, read_value(captured["value"], line), captured["name"][0].value if "name" in captured else None,
        captured["name"][0].span if "name" in captured else None),
    "folders": lambda line, captured, patterns: FileAction(
        line, {"make": "make_folder", "delete": "delete_file", "copy": "copy_file"}[line.tokens[0].value]
        + ("_permanently" if line.tokens[-1].value == "permanently" else
           "_replacing" if line.tokens[-1].value == "it" and line.tokens[-2].value == "replacing" else ""),
        read_file_name(captured["file"], line),
        read_file_name(captured["file2"], line) if "file2" in captured else None),
    "measure": lambda line, captured, patterns: Measure(
        line, captured["name"][0].value if "name" in captured else None,
        captured["name"][0].span if "name" in captured else None),
    "mode": lambda line, captured, patterns: UseMode(
        line, {"strict": "strict", "exact": "exact", "wrapping": "wrapping"}[line.tokens[1].value]),
    "exit": lambda line, captured, patterns: StopProgram(
        line, read_value(captured["value"], line) if "value" in captured else None),
    "use": lambda line, captured, patterns: (
        UseC(line, CFUNCTIONS.get().get(captured["name"][0].value)) if _is_c_function(line)
        else Use(line, f"the {captured['name'][0].value} package") if "name" in captured
        else Use(line, captured["file"][0].text)),
    "private": lambda line, captured, patterns: KeepPrivate(line, " ".join(t.value for t in captured["words"])),
    "freeze": lambda line, captured, patterns: Freeze(line, captured["name"][0].value, captured["name"][0].span),
    "unpack": lambda line, captured, patterns: Unpack(
        line, read_names(captured["names"], line), read_value(captured["value"], line),
        rest=any(t.kind is TokenKind.WORD and t.value == "parts" for t in line.tokens)),
    "test": lambda line, captured, patterns: TestThat(line, read_value(captured["value"], line)),
    "remember": lambda line, captured, patterns: (
        KeepRemembered(line, line.tokens[-1].value if line.tokens[-1].value in ("encrypted", "unencrypted")
                       else None) if not captured else
        Forget(line, read_value(captured["value"], line)) if line.tokens[0].value == "forget" else
        Remember(line, read_value(captured["value"], line))),
    "variant": lambda line, captured, patterns: Variant(
        line, captured["name"][0].value, _variant_options(captured["value"], line)),
    "choices": lambda line, captured, patterns: Choices(
        line, captured["name"][0].value, read_names(captured["names"], line)),
    "depending": lambda line, captured, patterns: Depending(line, read_value(captured["value"], line)),
    "when": _build_when,
    "teach": lambda line, captured, patterns: Teach(
        line, " ".join(t.value for t in captured["words"]),
        captured["name"][0].value if "name" in captured else None,
        captured["name"][0].span if "name" in captured else None,
        options=[(name.value, read_value(value, line) if value else None, name.span)
                 for name, value in _option_parts(captured.get("value", []), line)]),
    "together": lambda line, captured, patterns: Together(line),
    "pin": lambda line, captured, patterns: TurnPin(line, read_value(captured["value"], line),
                                                    line.tokens[-1].value == "on"),
    "machine": lambda line, captured, patterns: MachineCode(line, MACHINE_CODE.get().get(line.number, [])),
    "pretend": _build_pretend,
    "pause": lambda line, captured, patterns: PauseHere(line),
    "inspect": lambda line, captured, patterns: ShowMe(line, read_value(captured["value"], line)),
    "ai": lambda line, captured, patterns: AskAI(
        line, read_value(captured["value"], line),
        *((captured["name"][0].value, captured["name"][0].span) if "name" in captured
          else ("answer", line.tokens[0].span))),
    "send": lambda line, captured, patterns: Send(
        line, read_value(captured["value"], line),
        read_value(captured["target"], line) if "target" in captured else
        NameRef(line, captured["name"][0].value, span=captured["name"][0].span)),
    "start": lambda line, captured, patterns: Meanwhile(
        line, match_line(_part_of(line, captured["sentence"]), patterns)),
    "give": lambda line, captured, patterns: (GiveEach if line.tokens[1].value == "each" else GiveBack)(
        line, read_value(captured["value"], line)),
    "stop": lambda line, captured, patterns: Stop(line),
    "skip": lambda line, captured, patterns: Skip(line),
}


def _unknown_sentence(line: SourceLine, patterns: tuple[Pattern, ...]) -> AlankarError:
    colon = Token(TokenKind.COLON, ":", ":", len(line.raw.rstrip()) + 1)
    with_colon = SourceLine(line.number, line.indent, line.text + ":", [*line.tokens, colon], line.raw + ":")
    if not opens_block(line) and find_match(with_colon, patterns):
        end = len(line.raw.rstrip())
        return AlankarError(
            "This line starts a group of steps, so it needs a colon at the end.", at=line,
            why="The colon shows that the lines moved in below it belong to it.",
            fix="Add a : at the end of the line.", span=(end - 1, end),
            fixes=[Fix("Add the colon", line.raw.rstrip()[end - 1] + ":")],
        )
    starters = sorted({p.first_word for p in patterns if p.first_word})
    first = line.tokens[0]
    fix = f"Sentences start with a known word, such as {', '.join(starters)}."
    fixes = []
    if first.kind is TokenKind.WORD:
        close = difflib.get_close_matches(first.value, starters, n=1, cutoff=0.6)
        if first.value in starters:  # the first word is right ('subtract 1 to count'): how its sentences go
            forms = []
            for p in patterns:
                if p.first_word == first.value:
                    form = re.sub(r"\{(\w+?)\d*\}", lambda m: {"target": "a name", "name": "a name",
                                                              "names": "names"}.get(m.group(1), "..."), p.written)
                    if form not in forms:
                        forms.append(form)
            shown = "; ".join(f"'{f}'" for f in forms[:4])
            return AlankarError(f"I don't recognise this '{first.value}' sentence.", at=line,
                                why=f"A sentence starting with '{first.value}' is written like this: {shown}.",
                                fix="Check the words after it, and their order.", span=first.span)
        if close:
            fix = f"Did you mean '{close[0]}'?"
            fixes = [Fix(f"Change to '{close[0]}'", close[0])]
    return AlankarError("I don't recognise this sentence.", at=line, fix=fix, span=first.span, fixes=fixes)
