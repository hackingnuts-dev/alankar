"""Checker: works out the kind of every value and catches mistakes before building.

This is the only stage that knows about kinds (and, later, units and strict
mode), so every type rule lives here. It fills in `kind` on each value in
the tree and returns the same tree, now checked.

Two kinds are worked out from how the whole program uses a name, so the
Checker may read the program more than once (each read learns something,
and it stops as soon as a read learns nothing new):

  * A name that is ever given a decimal number holds decimal numbers for
    its whole life, even if it starts as a whole number: 'total is 10'
    then 'divide total by 4' makes total a decimal number from the start.
  * An answer from 'ask' is text, unless the program does maths with it;
    then it is a (decimal) number, and the program asks until one is typed.
"""

from __future__ import annotations

import dataclasses
import difflib
from dataclasses import dataclass, field

from ..errors import AlankarError, Fix
from .patterns import PatternError, compile_pattern
from .windows import WindowsChecks
from .board import BoardChecks
from .games import GameChecks
from .web import WebChecks
from .live import LiveChecks
from ..reader.tree import GameStep, Forget, KeepRemembered
from .given import (CHANGED_BY_SENTENCES, MAIN, call_inputs, changed_by_calls, root_of, same_thing,
                    thing_written, work_out_changes)
from ..bridges.games.pillar import uses_games
from ..bridges.json_reading.pillar import JSON
from ..reader.tree import JsonValue
from ..kinds import (OutsideKind, ChannelKind, MatrixKind, WHOLE_MAX, WHOLE_MIN, AnyKind, ChoiceKind, Kind, ListKind, RecordKind, SentenceKind, TableKind,
                     VariantKind, MaybeKind)
from ..reader.tree import (Power, NextKey, CloudValue, CloudStep, MapValue, MusicValue, AutoStep, AutoValue, FileMove, Plan, Schedule, TimeStep, TimeValue, DocumentValue, DocumentStep, SpeechValue, SpeechStep, VisionValue, HealthStep, HealthValue, RobotValue, RobotStep, SignalValue, SignalStep, SecurityValue, SecurityStep, AllowHardware, SystemValue, SystemStep, DesignValue, DesignStep, ScienceValue, UseSymbols, CopyOf, GameValue, ColourWords, AiStep, AiValue, BoardPin, FreeMemory, PinReading, ChangeItem, PinIsOn, TurnPin, MachineCode, BuildingFor, UseC, CCall, CCallSentence, PauseHere, ShowMe, Pretend, AskAI, ListTotal, Send, ChannelLiteral, NextMessage, Together, Meanwhile, GiveEach, AsHuge, MatrixLiteral, Imaginary, ComplexPart, Matches, GetPage, KeepRecord, RecordLine, RunProgram, FileAction, FolderFiles, PathExists, Measure, UseMode, Bytes, TypedWords, Setting, StopProgram, InBase, Use, KeepPrivate, OrIfNothing, Variant, OptionLiteral, SentenceRef, Freeze, Take, Unpack, KindOf, FieldsOf, AddToEnd, Ask, BinaryOp, Compare, Expr, ForEach, If, Item, Length, ListLiteral, Logic,
                           NothingLiteral, Repeat, Skip, Stop, While, NameRef, Negate, Not, NumberLiteral, Program, Sentence,
                           Set, Show, TextLiteral, YesNoLiteral, Call, CallSentence, GiveBack, Teach, FieldRef,
                           RecordLiteral, ChoiceLiteral, Choices, Depending, When, FailWith, Try,
                           MakeSure, TextChange, Replace, DecimalPlaces, Split, NumberIn, WriteFile, ReadFile, Wait, ForRange,
                           RandomWhole, RandomItem, Choose, WholePart, TableLiteral, Lookup, KeysOf, SetEntry,
                           SetLiteral, Remove, Slice, Every, Sort, Position, Remember, BuildList, CountEach, TestThat,
                           MathsFunction, Round, DateLiteral, DateNow, DatePart, Days, DaysBetween, AsJson)

NUMBERS = (Kind.WHOLE, Kind.DECIMAL, Kind.HUGE)
MIXABLE = {Kind.WHOLE, Kind.DECIMAL}  # whole numbers and decimals can share a list (as decimals)


@dataclass(frozen=True)
class NameInfo:
    name: str
    kind: Kind
    line: int  # where it was first given a value
    why: str = ""  # for an asked-for answer: why it is that kind (editors show it)


def check(program: Program) -> Program:
    Checker().check_program(program)
    return program


class _Learned(Exception):
    """This read of the program learned a new fact about a name; read it again."""


DEFAULTS = " defaults"  # the scope a named input's value is worked out in when it is left out


@dataclass
class Instance:
    """One taught sentence, checked (and built) for one set of input kinds."""
    id: str                      # its name in the built program: the sentence's words, made unique
    teach: Teach                 # the steps (a copy of them, for every instance but the first)
    kinds: tuple | None          # the kind of each input (the value, then each named one, in order)
    primary: bool = False        # the first instance: its mistakes are shown in its steps
    called: bool = False         # used somewhere, so it is built
    captures: list = field(default_factory=list)  # names of the sentence it is taught inside, which it uses
    maybe_nothing: set = field(default_factory=set)
    failure: AlankarError | None = None  # the first mistake in its steps (shown where it is used)
    template: Teach | None = None        # the sentence as written (teach may be a copy of it)
    result_kind: AnyKind | None = None   # what it gives back (None: nothing)
    generator: bool = False              # it gives each of its answers in turn ('give each'): a list made lazily


def copy_steps(teach: Teach) -> Teach:
    """A copy of a taught sentence's steps, to be checked for other kinds of input."""
    import copy
    return copy.deepcopy(teach)


class Checker(WindowsChecks, BoardChecks, GameChecks, WebChecks, LiveChecks):
    def __init__(self) -> None:
        self.names: dict[str, NameInfo] = {}  # every name given a value so far
        self.decimal_names: set[str] = set()  # names that must hold decimal numbers
        self.controls, self.all_controls, self.handlers = {}, [], []  # windows and what is in them (windows.py)
        self.number_answers: set[str] = set() # asked-for names the program does maths with
        self.answer_why: dict[str, str] = {}  # why an asked-for number is the kind it is (learned; for editors)
        self._asked: set[str] = set()         # names whose value (so far) came from 'ask'
        self.given: set[str] = set()          # names certain to have a value at this point
        self.loops = 0                        # how many loops the current step is inside
        self.side_by_side = 0                 # how many 'do these at the same time' (or 'meanwhile') it is inside
        self.depth = 0                        # how many ifs, loops, cases and tries the current step is inside
        self.frozen: dict[tuple, tuple[int, str]] = {}  # (sentence or "", name) -> where 'freeze' is
        self.maybe: set[str] = set()          # names that may hold nothing (learned)
        self.nothing_kinds: dict[str, Kind] = {}  # the kind of a name first given nothing (learned)
        self.something: set[str] = set()      # names in `maybe` known to hold a value at this point
        self._nothing_lines: dict[str, int] = {}
        self._guessed: set[str] = set()       # names whose kind is still a guess this read
        self._remembered_kinds, self._remembered_wanted, self._remembered_learned = {}, set(), set()
        self._found: list[AlankarError] = []
        # Taught sentences. Each has its own names, so learned facts are kept per sentence ("" = the program).
        self._facts = {"": (self.decimal_names, self.number_answers, self.maybe, self.nothing_kinds,
                            self._nothing_lines)}
        self.empty_fields: dict[tuple[str, str], AnyKind] = {}  # (box, items): given an empty list, holds this
        self.decimal_fields: set[tuple[str, str]] = set()  # (person, age): record fields holding decimals (learned)
        self.option_fields: dict[tuple[str, str], AnyKind] = {}  # (circle, radius): a variant's field kinds (learned)
        self.maybe_fields: set[tuple[str, str]] = set()  # (person, home): fields that can be nothing (learned)
        self.field_inner: dict[tuple[str, str], AnyKind] = {}  # and what they hold when they aren't (learned)
        self._chaining = 0  # reading 'a's b's c': a field that can be nothing may be read through
        self.variant_names: set[tuple[str, str]] = set()  # (sentence, name): names that hold any kind of a variant
        self.huge_names: set[tuple[str, str]] = set()     # (sentence, name): names that hold huge whole numbers
        self.whole_answers: set[tuple[str, str]] = set()  # (sentence, name): asked-for numbers needed whole (learned)
        self.narrowed: dict[str, RecordKind] = {}  # names known (here) to hold one kind of their variant
        self.record_types: dict[str, tuple[RecordKind, int]] = {}  # each kind of record, and where it is first made
        # A taught sentence is checked (and built) once for each set of kinds it is used with: 'show the first
        # item of' a list of numbers and of a list of text are two instances of one sentence.
        self.signatures: dict[int, list[tuple]] = {}  # each sentence -> the kinds of inputs it is used with (learned)
        self.result_kinds: dict[str, Kind | None] = {}  # what each instance gives back; None: nothing (learned)
        self._copies: dict[tuple, Teach] = {}       # (sentence, kinds) -> its own copy of the steps
        self._ids: dict[tuple, str] = {}             # (sentence, kinds) -> the instance's name
        self.teach: dict[str, list[Teach]] = {}      # top-level taught sentences (several: one per kind of record)
        self.instances: dict[str, Instance] = {}
        self._current: str | None = None      # the instance being checked, if any
        self._outer: set[str] = set()         # names of the program around it
        self._captured: dict[str, AnyKind] = {}  # inside a sentence taught inside another: that one's names
        self._checked_bodies: set[str] = set()
        self._results: dict[str, list[tuple[Kind, int]]] = {}

    def check_program(self, program: Program, problems: list[AlankarError] | None = None) -> None:
        """Without `problems`, stop at the first mistake; with it, collect them all."""
        self.private = dict(program.private)  # names files it uses keep to themselves -> that file
        self.recording = program.recording = _keeps_a_record(program.sentences)
        self.exact = any(isinstance(s, UseMode) and s.mode == "exact" for s in program.sentences)
        self.program_sentences = program.sentences
        self.allows_hardware = bool(program.sentences) and isinstance(program.sentences[0], AllowHardware)
        self.program_folder = program.folder
        self.missing_files = {}   # (line, name) -> a warning: a picture or sound the program names isn't there
        from .robotics import prepare as prepare_robot
        try:
            prepare_robot(self, program)  # (the robot it drives, and the world it is simulated in)
        except AlankarError as mistake:
            if problems is None:
                raise
            problems.append(mistake)
            return
        self.makes_game = uses_games(program.sentences)
        program.changed_by = work_out_changes(program.sentences)  # (what sentences do to their inputs)
        changes = CHANGED_BY_SENTENCES.set(program.changed_by)
        try:
            self._check_program(program, problems)
        finally:
            CHANGED_BY_SENTENCES.reset(changes)

    def _check_program(self, program: Program, problems: list[AlankarError] | None) -> None:
        # what each kind of remembered record holds, as learned by any read: in a program that keeps its records,
        # or in a website's steps, 'every booking' may come before the 'remember' that says what a booking is
        self._remembered_kinds: dict[str, ListKind] = {}
        rereads = 0  # (reads again for remembered records: a few at most)
        while True:
            self._remembered_wanted: set[str] = set()   # (asked for this read before they were known)
            self._remembered_learned: set[str] = set()  # (learned this read)
            self._remembered_borrowed: set[str] = set()  # (their kind taken from an earlier read, this read)
            self.names, self._asked, self.given, self.loops, self.depth, self.frozen = {}, set(), set(), 0, 0, {}
            self.something, self._guessed = set(), set()
            self._stops: list[tuple[int, list[set[str]]]] = []
            self._answers_named: dict[str, str] = {}  # for-each names that aren't a list's item -> what they are
            self.explicit_answers: dict[str, str] = {}  # 'ask for age as a whole number': name -> what it was asked as  # 'repeat forever' loops: where each can stop
            self._answers_guessed: set[str] = set()  # instances whose answer was used before it was known
            self.teach, self._checked_bodies, self._results, self._current = {}, set(), {}, None
            self._yields: dict[str, list[tuple[Kind, int]]] = {}  # 'give each': what each instance gives
            self.instances, self._locals, self._snapshots, self._parents = {}, {}, {}, {}
            # a sentence's input given an answer whose kind is still a guess (text, unless it is used as a
            # number): (instance, input) -> where that answer's facts are learned, and its name there
            self._fed: dict[tuple[str, str], list[tuple[set, str]]] = {}
            self._parents_of_taught: dict[int, str] = {}  # a sentence taught inside another -> that instance
            self._nested: dict[str, str] = {}  # sentences taught inside others -> the one they are inside
            self.record_types = self._game_records()  # (a game's sprite)
            self.variants: dict[str, VariantKind] = {}
            self.narrowed = {}
            self.choices: dict[str, ChoiceKind] = {}
            self.constants: dict[str, tuple[int, str]] = {}  # name -> (line, the sentence that fixes it)
            self.constant_values: dict[str, Expr] = {}       # those whose value is written out
            self.remembered: dict[str, ListKind] = {}        # 'remember ...': hidden list -> its kind
            found = self._found = []
            try:
                from .scheduling import find as find_schedules, prepare as prepare_schedules
                prepare_schedules(program)  # (steps kept in Task Scheduler: a sentence of their own)
                self._find_taught(program.sentences)
                self._find_controls(program.sentences)
                self._find_board_handlers(program.sentences)
                find_schedules(self, program.sentences)
                self._find_game_handlers(program.sentences)
                self._find_web_handlers(program.sentences)
                self._find_live_handlers(program.sentences)
                self._find_keeping(program.sentences)
                self.check_steps(program.sentences)
                self._check_handlers()
                self._check_board_handlers()
                from .scheduling import check_after as check_schedules
                check_schedules(self)
                self._check_game_handlers()
                self._check_web_handlers()
                self._check_live_handlers()
                self._check_overloads()
                for overloads in list(self.teach.values()):  # a taught sentence that is never used is still checked
                    for teach in overloads:  # (one from a file this program uses is checked with that file)
                        if not self.signatures.get(id(teach)) and not teach.line.file:
                            self._check_body(self._instance(teach, None))
                for scope, local in list(self._locals.items()):  # and so is one taught inside another
                    for overloads in list(local.values()):
                        for teach in overloads:
                            if not self.signatures.get(id(teach)):
                                instance = self._instance(teach, None)
                                self._parents[instance.id] = scope
                                self._check_body(instance)
            except _Learned:
                continue
            except AlankarError as mistake:
                if self._remembered_wanted & self._remembered_learned and rereads < 8:
                    rereads += 1
                    continue
                # (a mistake in a taught sentence checked on its own, outside the program's steps: when collecting
                # mistakes, it is one more of them, not the end of checking)
                if problems is None:
                    raise
                if not any(str(m) == str(mistake) for m in found):
                    found.append(mistake)
            if self._remembered_wanted & self._remembered_learned and rereads < 8:
                rereads += 1
                continue  # read again, now knowing what those records hold
            for instance in self.instances.values():  # what editors show about each sentence
                if instance.primary:
                    instance.teach.param_kind = instance.kinds[0] if instance.teach.param and instance.kinds else None
                    instance.teach.result_kind = self.result_kinds.get(instance.id)
            for name, why in self.answer_why.items():  # (what editors show about an asked-for answer)
                if name in self.names:
                    self.names[name] = dataclasses.replace(self.names[name], why=why)
            program.instances = list(self.instances.values())
            program.modes = {s.mode for s in program.sentences if isinstance(s, UseMode) and not s.line.file}
            program.maybe_nothing = set(self.maybe)
            program.constants = dict(self.constant_values)
            program.remembered = dict(self.remembered)
            program.controls = list(self.all_controls)
            program.missing_files = list(self.missing_files.values())
            program.window_handlers = list(self.handlers)
            program.board_handlers = list(self.board_handlers)
            program.schedules = list(self.schedules)
            program.game_handlers = list(self.game_handlers)
            program.web_handlers = list(self.web_handlers)
            program.live_handlers = list(self.live_handlers)
            program.keeps_records = self.keeps_records
            if problems is None and found:
                raise found[0]
            if problems is not None:
                problems.extend(found)
            return

    # --- Taught sentences -------------------------------------------------------

    def _find_taught(self, sentences: list[Sentence], top: bool = True, inside: Teach | None = None) -> None:
        for sentence in sentences:
            if isinstance(sentence, Teach):
                if inside is not None:  # taught inside another sentence: only that one can use it
                    self._nested.setdefault(sentence.name, inside.name)
                elif not top:
                    self._found.append(AlankarError(
                        "A new sentence is taught at the top of the program, not inside other steps.",
                        at=sentence.line, why="Then it can be used anywhere in the program.",
                        fix="Move it (with its steps) to the left edge, outside the other steps.",
                    ))
                else:
                    clash = self._clash(self.teach.get(sentence.name, []), sentence)
                    if clash is not None:
                        self._found.append(clash)
                    else:
                        self.teach.setdefault(sentence.name, []).append(sentence)
                self._find_taught(sentence.body, top=False, inside=sentence)
                continue
            for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
                self._find_taught(inner, top=False)

    def _clash(self, others: list[Teach], teach: Teach) -> AlankarError | None:
        """Two sentences may have the same words only if each is for a different kind of record:
        'to speak a dog:' and 'to speak a cat:'."""
        for other in others:
            if teach.param is None or other.param is None or other.param == teach.param:
                return self._taught_twice(teach, other)
        return None

    def _taught_twice(self, teach: Teach, other: Teach) -> AlankarError:
        return AlankarError(
            f"'{teach.name}' is already taught on line {other.line.number}.",
            at=teach.line, why="Each taught sentence needs its own words, so it is clear which one is meant.",
            fix="Use different words for this one. (The same words are fine for different kinds of record, "
                "such as 'to speak a dog:' and 'to speak a cat:'.)")

    def _check_overloads(self) -> None:
        """Sentences with the same words must each be for a kind of record the program makes."""
        for name, overloads in self.teach.items():
            if len(overloads) < 2:
                continue
            for teach in overloads[1:]:
                if not all(t.param in self.record_types for t in (overloads[0], teach)):
                    self._found.append(self._taught_twice(teach, overloads[0]))

    def _instance(self, teach: Teach, kinds: tuple | None) -> "Instance":
        """The instance of a sentence for these kinds of input (None: never used; its kinds are guessed)."""
        signatures = self.signatures.get(id(teach), [])
        key = (id(teach), kinds)
        primary = kinds is None or (signatures and signatures[0] == kinds)
        ident = self._ids.get(key)
        if ident is None:
            taken = set(self._ids.values())
            ident = teach.name if teach.name not in taken else f"{teach.name} ({', '.join(map(str, kinds or ()))})"
            n = 2
            while ident in taken:
                ident, n = f"{teach.name} #{n}", n + 1
            self._ids[key] = ident
        if ident not in self.instances:
            copy = teach if primary else self._copies.setdefault(key, copy_steps(teach))
            self.instances[ident] = Instance(ident, copy, kinds, primary=bool(primary), template=teach)
        return self.instances[ident]

    def _enter(self, scope: str) -> tuple:
        """Start checking a taught sentence's steps: it has its own names, and its own learned facts."""
        saved = (self.names, self._asked, self.given, self.loops, self.something, self._guessed, self._current,
                 self._outer, self.decimal_names, self.number_answers, self.maybe, self.nothing_kinds,
                 self._nothing_lines, self.depth, self._captured, self.narrowed)
        self.depth = 0
        self._captured = {}
        self.narrowed = {}
        self._outer = set(self.names) | self._outer
        facts = self._facts.setdefault(scope, (set(), set(), set(), {}, {}))
        self.decimal_names, self.number_answers, self.maybe, self.nothing_kinds, self._nothing_lines = facts
        self.names, self._asked, self.given, self.loops, self.something, self._guessed = {}, set(), set(), 0, set(), set()
        self._current = scope
        for name, value in self.constant_values.items():  # fixed values written out: usable everywhere
            self.names[name] = NameInfo(name, value.kind, self.constants[name][0])
            self.given.add(name)
            self.something.add(name)
        return saved

    def _leave(self, saved: tuple) -> None:
        (self.names, self._asked, self.given, self.loops, self.something, self._guessed, self._current,
         self._outer, self.decimal_names, self.number_answers, self.maybe, self.nothing_kinds,
         self._nothing_lines, self.depth, self._captured, self.narrowed) = saved

    def _inputs(self, teach: Teach) -> list[tuple[str, tuple[int, int] | None]]:
        """The names a sentence's inputs go by inside it: its value, then each named input."""
        return ([(teach.param, teach.param_span)] if teach.param else []) + [(n, s) for n, _, s in teach.options]

    def _check_body(self, instance: "Instance") -> None:
        """Check an instance's steps (once per read), then learn what it gives back."""
        if instance.id in self._checked_bodies:
            return  # already checked, or being checked right now (it uses itself)
        self._checked_bodies.add(instance.id)
        teach = instance.teach
        saved = self._enter(instance.id)
        found_before = len(self._found)
        side_by_side, self.side_by_side = self.side_by_side, 0  # its steps run in whichever thread uses it
        try:
            self._captured = dict(self._snapshots.get(id(instance.template), {}))
            for name, kind in self._captured.items():  # a sentence taught inside another uses that one's names
                self.names[name] = NameInfo(name, kind, teach.line.number)
                self.given.add(name)
                self.something.add(name)
            instance.captures = list(self._captured.items())
            kinds = instance.kinds
            if kinds is None:  # never used: guess from how its steps use its inputs
                kinds = []
                if teach.param:
                    record = self.record_types.get(teach.param)
                    kinds.append(record[0] if record else self.variants[teach.param] if teach.param in self.variants
                                 else Kind.DECIMAL if teach.param in self.number_answers else Kind.TEXT)
                    self._asked.add(teach.param)
                for _, default, _ in teach.options:
                    kinds.append(self._default_kind(default) if default is not None else Kind.TEXT)
                instance.kinds = tuple(kinds)
            for (name, span), kind in zip(self._inputs(teach), kinds):
                self.give(name, kind, teach.line, span)
                self.something.add(name)
            self.check_steps(teach.body)
            self._check_changes(instance)
            instance.maybe_nothing = set(self.maybe)
        finally:
            self._leave(saved)
            self.side_by_side = side_by_side
        if not instance.primary and len(self._found) > found_before:
            instance.failure = self._found[found_before]  # told where it is used, not inside its steps
            del self._found[found_before:]
        kinds = [kind for kind, _ in self._results.get(instance.id, [])]
        result = None if not kinds else Kind.DECIMAL if Kind.DECIMAL in kinds else kinds[0]
        each = [kind for kind, _ in self._yields.get(instance.id, [])]
        instance.generator = bool(each)
        if each:  # 'give each': it is used like a list of its answers
            result = ListKind(Kind.DECIMAL if Kind.DECIMAL in each else each[0])
        # Read the program again only if something already used a different answer: a guess (a sentence that
        # uses itself, before its answer was known), or an answer learned on an earlier read. A first answer
        # nobody has used yet changes nothing read so far (reading again every time made a program with
        # hundreds of taught sentences take minutes to check).
        if instance.id in self.result_kinds:
            changed = self.result_kinds[instance.id] != result
        else:
            changed = instance.id in self._answers_guessed and result is not Kind.WHOLE
        self.result_kinds[instance.id] = result
        if changed:
            raise _Learned
        instance.result_kind = result

    def _check_changes(self, instance: "Instance") -> None:
        """What a sentence does to the real things it is given must be something whoever uses it can count on."""
        teach = instance.teach
        for name, how in teach.changes.items():
            if self._yields.get(instance.id):
                self._found.append(AlankarError(
                    f"'{teach.name}' gives each of its answers in turn, so it can't change '{name}', which it is "
                    f"given.", at=teach.line,
                    why="It makes its answers alongside the steps that use them, so whoever gave it the value couldn't "
                        "tell when it changed.",
                    fix=f"Change a value of its own: '{name}_now is {name}' gives it a copy to change."))
                return
            if how == "new" and name in self.maybe:
                self._found.append(AlankarError(
                    f"'{teach.name}' can leave '{name}' with nothing, so it can't change it.", at=teach.line,
                    why="A taught sentence works on the real thing it is given, so whoever gave it the value would be "
                        "left with nothing where they had a value.",
                    fix=f"Give back the answer instead ('give back nothing'), or use a name of its own for it."))
                return

    def _default_kind(self, default: Expr) -> AnyKind:
        """The kind of a named input's value when it is left out (worked out with no names around it)."""
        saved = self._enter(DEFAULTS)
        try:
            return self.kind_of(default)
        finally:
            self._leave(saved)

    def _overloads(self, name: str, call: Call) -> list[Teach]:
        """The sentences these words can mean here: one taught inside the sentence being checked (or one
        around it), else one taught at the top of the program."""
        scope = self._current
        while scope is not None:
            found = self._locals.get(scope, {}).get(name)
            if found:
                return found
            scope = self._parents.get(scope)
        found = self.teach.get(name)
        if found:
            return found
        if name in self._nested:
            raise AlankarError(
                f"'{name}' is taught inside '{self._nested[name]}', so only '{self._nested[name]}' can use it "
                f"(below the line that teaches it).", at=call.line,
                why="A sentence taught inside another belongs to it, and uses its names.",
                fix=f"Use it inside '{self._nested[name]}', or teach it at the left edge to use it anywhere.",
                span=call.span)
        raise AlankarError(f"'{name}' couldn't be taught, so it can't be used yet.", at=call.line,
                           fix=f"Fix the line that teaches '{name}' first.", span=call.span)

    def _call(self, call: Call):
        """Check a use of a taught sentence; the kind of what it gives back (None: nothing)."""
        name = call.name
        if call.via is not None:  # 'apply action to 5', where action holds a sentence
            held = self.kind_of(call.via)
            if not isinstance(held, SentenceKind):
                raise AlankarError(
                    f"'{call.line.text_at(call.via.span)}' isn't a sentence, so it can't be applied: it is {a(held)}.",
                    at=call.line, why="'apply' uses a taught sentence, such as 'apply double to 5'.",
                    fix="Name a taught sentence (or a name that holds one) after 'apply'.", span=call.via.span)
            name = held.name
        overloads = self._overloads(name, call)
        given = self.kind_of(call.argument) if call.argument is not None else None
        # 'to speak a dog:' taught once still means a dog: a pet that may be a fish is checked kind by kind (and
        # refused for a fish), as when 'to speak a cat:' is taught too. (It said woof for a fish.)
        for_one_kind = len(overloads) == 1 and isinstance(given, VariantKind) and any(
            option.type_name == overloads[0].param for option in given.options)
        if (len(overloads) > 1 or for_one_kind) and isinstance(given, VariantKind):
            return self._dispatch(name, overloads, given, call)
        if (len(overloads) == 1 and isinstance(given, RecordKind) and given.variant is not None
                and given.type_name != overloads[0].param and any(
                    isinstance(v, VariantKind) and any(o.type_name == overloads[0].param for o in v.options)
                    for v in self.variants.values())):
            raise AlankarError(
                f"There is no '{name}' for {a(given)}.", at=call.line,
                why=f"'{name}' is taught for {a(RecordKind(overloads[0].param, ()))} only.",
                fix=f"Teach 'to {name} {a(given)}:' too.", span=call.argument.span)
        teach = overloads[0]
        if len(overloads) > 1:
            fitting = [t for t in overloads if isinstance(given, RecordKind) and t.param == given.type_name]
            if not fitting:
                kinds = " and ".join(f"a {t.param}" for t in overloads)
                raise AlankarError(
                    f"There is no '{name}' for {a(given)}.", at=call.line,
                    why=f"'{name}' is taught for {kinds}.",
                    fix=f"Give it one of those, or teach 'to {name} a ...:' for {a(given)}.",
                    span=call.argument.span if call.argument is not None else call.span)
            teach = fitting[0]
        instance, result = self._use(name, teach, given, call)
        call.instance = instance.id
        return result

    def _dispatch(self, name: str, overloads: list[Teach], variant: VariantKind, call: Call):
        """'speak pet', where a pet is a dog or a cat: the running program asks which, and uses 'to speak a dog:'
        or 'to speak a cat:'. Every kind of the variant needs its own sentence."""
        targets, results = [], []
        for option in variant.options:
            teach = next((t for t in overloads if t.param == option.type_name), None)
            if teach is None:
                taught = " and ".join(f"'to {name} {a(RecordKind(t.param, ()))}:'" for t in overloads)
                raise AlankarError(
                    f"There is no '{name}' for {a(option)}, and '{call.line.text_at(call.argument.span)}' might be one.",
                    at=call.line, why=f"It is {a(variant)}, which is one of: "
                                      f"{', '.join(o.type_name for o in variant.options)}. Only {taught} {'is' if len(overloads) == 1 else 'are'} taught.",
                    fix=f"Teach 'to {name} {a(option)}:' too.", span=call.argument.span)
            instance, result = self._use(name, teach, option, call)
            targets.append((option.tag, instance.id))
            results.append(result)
        kinds = set(results)
        if len(kinds) > 1 and not kinds <= MIXABLE:
            described = ", ".join(f"{a(r) if r is not None else 'nothing'} for {a(o)}"
                                  for r, o in zip(results, variant.options))
            raise AlankarError(f"Each '{name}' must give back the same kind of answer, so this one is known.",
                               at=call.line, why=f"They give back {described}.",
                               fix="Make them give back the same kind of value.", span=call.span)
        call.dispatch = targets
        call.instance = targets[0][1]
        return Kind.DECIMAL if Kind.DECIMAL in kinds else results[0]

    def _use(self, name: str, teach: Teach, given, call: Call):
        """Check one use of one sentence with a value of kind `given`: (the instance it uses, what it gives back)."""
        if teach.param is not None and call.argument is None:
            raise AlankarError(f"'{name}' needs a value to work on.", at=call.line,
                               fix=f"Write the value after it, for example '{name} 5'.", span=call.span)
        kinds = [given] if teach.param is not None else []
        named = {n: (value, span) for n, value, span in call.named}
        for option, default, _ in teach.options:
            if option in named:
                kinds.append(self.kind_of(named.pop(option)[0]))
            elif default is not None:
                kinds.append(self._default_kind(default))
            else:
                raise AlankarError(f"'{name}' needs a value for '{option}'.", at=call.line,
                                   why=f"Its '{option}' has no value to use when it is left out.",
                                   fix=f"Add 'with {option} ...' after it.", span=call.span)
        for option, (_, span) in named.items():
            options = [o for o, _, _ in teach.options]
            raise AlankarError(f"'{name}' has no '{option}' to give a value.", at=call.line,
                               why=f"Its named values are: {', '.join(options)}." if options else
                                   f"It has no named values.",
                               fix="Use one of its named values." if options else f"Remove 'with {option} ...'.",
                               span=span)
        instance = self._instance(teach, self._signature(teach, tuple(kinds), call))
        for (input_name, _), value in zip(self._inputs(teach), self._given_values(teach, call)):
            if not isinstance(value, NameRef):
                continue
            if value.name in self._asked:  # an answer here
                origins = [] if value.name in self.number_answers else [(self.number_answers, value.name)]
            else:  # this sentence's own input, passed on: wherever its answer came from
                origins = self._fed.get((self._current, value.name), [])
            fed = self._fed.setdefault((instance.id, input_name), [])
            fed += [origin for origin in origins if origin not in fed]
        if id(teach) in self._parents_of_taught:
            self._parents[instance.id] = self._parents_of_taught[id(teach)]
        instance.called = True
        self._check_body(instance)
        if instance.failure is not None:
            inner = instance.failure
            raise AlankarError(
                f"'{name}' can't be used with {self._described(teach, instance.kinds)}.", at=call.line,
                why=f"Its steps don't work for that: line {inner.line} ('{inner.sentence}'): {inner.what}",
                fix=f"Give it something its steps can work with, or teach another sentence for it.",
                span=call.span)
        for captured, _ in instance.captures:  # names the sentence uses from the one it is taught inside
            self.kind_of(NameRef(call.line, captured, span=call.span))
        self._check_given(name, teach, call)  # (after its steps: so it counts as used, with these kinds)
        if instance.id in self.result_kinds:
            return instance, self.result_kinds[instance.id]
        self._answers_guessed.add(instance.id)
        return instance, Kind.WHOLE  # it uses itself before its answer's kind is known; the next read knows it

    @staticmethod
    def _given_values(teach: Teach, call: Call) -> list:
        """The values a use of a sentence gives its inputs, in the order of _inputs (None: its default)."""
        named = {n: value for n, value, _ in call.named}
        return ([call.argument] if teach.param else []) + [named.get(option) for option, _, _ in teach.options]

    def _learn_number_answer(self, expr: Expr) -> None:
        """Maths is done with this value, so if it is an answer whose kind was a guess, it is a number: here, or,
        for a sentence's input, wherever the answer it was given came from (read again, knowing)."""
        if not isinstance(expr, NameRef):
            return
        if expr.name in self._asked:
            self._learn(self.number_answers, expr.name)
        for facts, name in self._fed.get((self._current, expr.name), []):
            if name not in facts and self.names.get(expr.name) is not None and expr.name not in self._asked:
                self._learn(facts, name)

    def _check_given(self, name: str, teach: Teach, call: Call) -> None:
        """A taught sentence works on the real thing it is given: so the same thing can't be given to it twice,
        and what it changes must be something that can be changed."""
        line = call.line
        seen = []
        for key, value in call_inputs(call):
            what = "its value" if key == MAIN else f"its '{key}'"
            text = line.text_at(value.span)
            thing = thing_written(value)
            if thing is not None:
                for other_what, other_text, other in seen:
                    if same_thing(thing, other):
                        shorter = text if len(text) <= len(other_text) else other_text
                        raise AlankarError(
                            f"'{shorter}' is given to '{name}' twice: as {other_what} and as {what}.", at=line,
                            why="A taught sentence works on the real thing it is given, so both would be one and the "
                                "same thing, and changing one would change the other.",
                            fix=f"Give it a copy for one of them: 'a copy of {text}'.", span=value.span)
                seen.append((what, text, thing))
            how = teach.changes.get(teach.param if key == MAIN else key)
            root = root_of(value)
            if not how or root is None:
                continue  # (it changes nothing, or it is given a value made just now)
            changes = (f"'{name}' changes the value it is given" if key == MAIN else
                       f"'{name}' changes its '{key}'")
            copy = f"Give it a copy to change instead: 'a copy of {text}'."
            scope = self._current or ""
            if (scope, root.name) in self.frozen or root.name in self.constants:
                number, written = self.frozen.get((scope, root.name)) or self.constants[root.name]
                frozen = (scope, root.name) in self.frozen
                raise AlankarError(
                    f"{changes}, so it can't be given '{text}': line {number} ('{written}') "
                    f"{'froze' if frozen else 'fixes the value of'} '{root.name}'.", at=line,
                    why="A taught sentence works on the real thing it is given, and "
                        + ("a frozen name keeps its value, and everything in it, from that line on." if frozen else
                           "a name given a value with 'is always' keeps it for the whole program."),
                    fix=copy, span=value.span)
            if root.name in self._captured:
                around = self._parents.get(self._current, "")
                around = self.instances[around].teach.name if around in self.instances else "the sentence around it"
                raise AlankarError(
                    f"{changes}, so it can't be given '{text}': '{root.name}' belongs to '{around}', so this sentence "
                    f"can use it but not change it.", at=line,
                    why="A taught sentence works on the real thing it is given, and a sentence taught inside another "
                        "sees that one's names as they are when it is used.", fix=copy, span=value.span)
            if how != "new":
                continue
            if value is root and root.name in self._answers_named:
                raise AlankarError(
                    f"{changes}, giving it a new value, so it can't be given '{text}': it is "
                    f"{self._answers_named[root.name]}, not an item of a list.", at=line,
                    why="A taught sentence works on the real thing it is given; here there is nothing for the new "
                        "value to go back into.", fix=copy, span=value.span)
            if not _can_take_a_new_value(value):
                raise AlankarError(
                    f"{changes}, giving it a new value, and '{text}' can't be given one.", at=line,
                    why="A taught sentence works on the real thing it is given, so the new value goes back into it: "
                        "a name, a field of a record, or an item of a list can take one.", fix=copy, span=value.span)

    def _described(self, teach: Teach, kinds) -> str:
        inputs = [name for name, _ in self._inputs(teach)]
        return " and ".join(f"{a(kind)} as its '{name}'" for name, kind in zip(inputs, kinds or ()))

    def _signature(self, teach: Teach, kinds: tuple, call: Call) -> tuple:
        """The kinds of the instance this use needs: one already made if these kinds fit it (whole numbers fit
        where decimals are expected), otherwise a new one (learned, so the program is read again)."""
        signatures = self.signatures.setdefault(id(teach), [])
        for known in signatures:
            if known == kinds:
                return known
        # A use with other kinds gets a copy of its own: one given whole numbers keeps them whole, even when
        # another use gives it decimals ('double 4611686018427387903' stays exact). (Sharing the decimal copy
        # turned whole-number answers into decimals.) An empty list fits a copy made for a list of something.
        for known in signatures:
            if all(k == g or _empty_fits(k, g) for k, g in zip(known, kinds)):
                return known
        if len(signatures) >= 16:
            raise AlankarError(f"'{teach.name}' is used with too many different kinds of value.", at=call.line,
                               why="A copy of it is made for each kind it is used with.",
                               fix="Check for a sentence that keeps wrapping its value in a new list.", span=call.span)
        signatures.append(kinds)  # (a new copy: nothing read so far used it, so no need to read again)
        return kinds

    def _learn(self, facts: set[str], name: str) -> None:
        facts.add(name)
        raise _Learned

    # --- Sentences ------------------------------------------------------------

    keeps_records = False

    def _find_keeping(self, sentences: list) -> None:
        """'keep what is remembered': once, at the left edge of the program (it is about the whole program: every
        record remembered, from its first line to its last, is kept)."""
        found: list = []
        _find_keeping_in(sentences, True, found)
        self.keeps_records = False
        for sentence, top in found:
            if not top or sentence.line.file:
                self._found.append(AlankarError(
                    "'keep what is remembered' is written at the left edge of the program.", at=sentence.line,
                    why="It is about the whole program: every record it remembers is kept.",
                    fix="Move it to the left edge, near the top of the program."))
            elif self.keeps_records:
                self._found.append(AlankarError("This program already keeps what is remembered.",
                                                at=sentence.line, fix="Say it once."))
            self.keeps_records = True

    def check_steps(self, sentences: list[Sentence]) -> None:
        for sentence in sentences:
            try:
                self.check_sentence(sentence)
            except AlankarError as mistake:
                self._found.append(mistake)  # a later line may still teach us something

    def check_sentence(self, sentence: Sentence) -> None:
        changed = _changed_names(sentence, calls=None)  # (what a sentence it uses changes: checked where it is used)
        given_new = [n for n, _, how, _ in changed_by_calls(sentence) if how == "new"]
        for name, _ in changed:
            self.narrowed.pop(name, None)
        borrowed = next(((n, s) for n, s in changed if n in self._captured), None)
        if borrowed is not None:
            around = self._parents.get(self._current, "")
            around = self.instances[around].teach.name if around in self.instances else "the sentence around it"
            raise AlankarError(
                f"'{borrowed[0]}' belongs to '{around}', so this sentence can use it but not change it.",
                at=sentence.line, why="A sentence taught inside another sees that one's names as they are when it "
                                      "is used.", fix=f"Use a new name here, or change '{borrowed[0]}' in '{around}'.",
                span=borrowed[1])
        changed += [(n, s) for n, s, _, node in changed_by_calls(sentence) if isinstance(node, GameStep)]
        fixed = next(((n, s) for n, s in changed if self._is_fixed(n)), None)
        if fixed is not None:
            raise self._fixed(fixed[0], sentence.line, fixed[1])
        if isinstance(sentence, (If, Repeat, While, ForEach, ForRange, Depending, Try, Measure, Together,
                                 Meanwhile)):
            changed_inside = _changed_in([sentence], calls="new")
            if isinstance(sentence, (Repeat, While, ForEach, ForRange)):
                for name in changed_inside:  # a later time round may come after a change
                    self.narrowed.pop(name, None)
            self.depth += 1
            try:
                self._check_sentence(sentence)
            finally:
                self.depth -= 1
                for name in [*changed_inside, *given_new]:  # after it, a name it changed may hold any kind
                    self.narrowed.pop(name, None)
            return
        self._check_sentence(sentence)
        for name in given_new:  # a sentence gave it a new value, which may be another kind of a variant
            self.narrowed.pop(name, None)

    def _check_sentence(self, sentence: Sentence) -> None:
        if self._live_sentence(sentence):  # (live connections: before windows, as 'close chat' is one too)
            return
        if self._window_sentence(sentence):  # (windows, controls, and changing what a control shows)
            return
        if self._board_sentence(sentence):  # (what a board does: dimming, I2C, Wi-Fi, ...)
            return
        if self._game_sentence(sentence):  # (a game window, drawing, sprites, sound, ...)
            return
        if self._web_sentence(sentence):  # (serving a website, and replying)
            return
        match sentence:
            case Freeze(name=name, name_span=span, line=line):
                if self.depth:
                    raise AlankarError(
                        "'freeze' is used at the left edge of the steps, not inside an if, a loop or a case.",
                        at=line, why="Then it is certain that everything after it sees the name frozen.",
                        fix="Move it out of the steps it is inside.")
                self.kind_of(NameRef(line, name, span=span), may_be_nothing=True)
                self.frozen[(self._current or "", name)] = (line.number, line.text)
            case Show(value=value):
                self._not_a_sentence(value, self.kind_of(value, may_be_nothing=True), "shown")
            case Set(name=name, value=NothingLiteral() as value, line=line) if not sentence.path:
                value.kind = Kind.NOTHING
                if name not in self.maybe:
                    self._learn(self.maybe, name)
                self._nothing_lines.setdefault(name, line.number)
                known = self.names.get(name)
                if known is None:
                    self._guessed.add(name)
                self.give(name, known.kind if known else self.nothing_kinds.get(name, Kind.TEXT), line, value.span)
                self.something.discard(name)
                self._asked.discard(name)
                sentence.kind = self.names[name].kind
            case Set(name=name, value=value, line=line, constant=True):
                if name in self.names:
                    raise AlankarError(
                        f"'{name}' already has a value (line {self.names[name].line}), so it can't be fixed here.",
                        at=line, why="'is always' gives a name its one and only value.",
                        fix=f"Use 'is always' the first time '{name}' is given a value, or choose a new name.",
                        span=sentence.name_span)
                kind = self.kind_of(value)
                self.give(name, kind, line, value.span)
                self.something.add(name)
                sentence.kind = self.names[name].kind
                self.constants[name] = (line.number, line.text)
                if _written_out(value):
                    self.constant_values[name] = value
            case Set(name=name, line=line) if name in self.constants:
                raise self._fixed(name, line, sentence.name_span)
            case Set() if _document_added(self, sentence):
                pass  # add the heading "Invoice" to report: the documents and print pillar's (checker/documents.py)
            case Set(value=BinaryOp(op="plus", word="add", left=target, right=item), line=line) if self._is_set(target):
                kind = self.kind_of(target)  # 'add "green" to colours': a set gains an item
                given = self.kind_of(item)
                sentence.into_set = True
                sentence.kind = kind
                if not (given == kind.item or widens(kind.item, given)):
                    if isinstance(target, NameRef) and target.name in self._guessed:
                        self.nothing_kinds[target.name] = ListKind(given, True)
                        raise _Learned
                    raise AlankarError(
                        f"I can't add {a(given)} to '{line.text_at(target.span)}', {a(kind)}.", at=line,
                        why="Every item of a set has the same kind.", fix="Add a value of the same kind.",
                        span=item.span)
            case Unpack(names=names, line=line) if any(n in self.constants for n, _ in names):
                name, span = next((n, s) for n, s in names if n in self.constants)
                raise self._fixed(name, line, span)
            case Unpack(names=names, value=value, rest=rest, line=line):
                kind = self.kind_of(value)
                written = line.text_at(value.span)
                if isinstance(kind, RecordKind) and rest:
                    kinds = []
                    for name, span in names:
                        found = kind.field(name)
                        if found is None:
                            raise AlankarError(
                                f"{An(kind.type_name)} has no '{name}', so there is no part to give it.", at=line,
                                why=f"A record's parts go to the names that match its fields: "
                                    f"{' and '.join(f for f, _ in kind.fields)}.",
                                fix="Use the names of its fields.", span=span)
                        kinds.append(found[1])
                elif isinstance(kind, ListKind):
                    item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
                    kinds = [item] * len(names)
                    if rest:
                        kinds[-1] = ListKind(item)
                else:
                    raise AlankarError(
                        f"'{written}' is {a(kind)}, which has no {'parts' if rest else 'items'} to give out.", at=line,
                        why="'are the parts of' takes apart a list or a record; 'are the items of' takes apart a list.",
                        fix="Use a list (or a record) here.", span=value.span)
                sentence.kinds = []
                for (name, span), part in zip(names, kinds):
                    self.give(name, part, line, span)
                    self.something.add(name)
                    self._asked.discard(name)
                    sentence.kinds.append(self.names[name].kind)
            case TestThat(condition=condition):
                before = set(self.given)
                self.condition(condition, "test that")
                self.given = before  # tests are skipped when the program simply runs
            case Remember(value=value, line=line):
                kind = self.kind_of(value)
                if not isinstance(kind, RecordKind):
                    raise AlankarError("'remember' keeps a record, such as 'a student with name \"Asha\" and marks 88'.",
                                       at=line, why=f"'{line.text_at(value.span)}' is {a(kind)}.",
                                       fix="Remember a record.", span=value.span)
                hidden = remembered_name(kind.type_name)
                if (hidden in self._remembered_borrowed and self.remembered[hidden] != ListKind(kind)
                        and self._remembered_kinds.get(hidden) == self.remembered[hidden]):
                    # (what an earlier read learned, and this read knows better: a name's kind, now known)
                    self._remembered_kinds[hidden] = self.remembered[hidden] = ListKind(kind)
                    self._remembered_learned.add(hidden)
                    self._remembered_wanted.add(hidden)
                    self._remembered_borrowed.discard(hidden)
                if hidden in self.remembered and self.remembered[hidden] != ListKind(kind):
                    before = self.remembered[hidden].item
                    differs = next((f"Here its {name} is {a(this)}, but elsewhere it is {a(other)}."
                                    for (name, this), (other_name, other) in zip(kind.fields, before.fields)
                                    if name == other_name and this != other), "") if isinstance(
                        before, RecordKind) and [n for n, _ in kind.fields] == [n for n, _ in before.fields] else ""
                    raise AlankarError(f"Every remembered {kind.type_name} must have the same fields.", at=line,
                                       why=differs, fix=f"Give this {kind.type_name} the same fields as the others.",
                                       span=value.span)
                if self.keeps_records:
                    for field_name, field_kind in kind.fields:
                        if field_kind not in KEPT_KINDS:
                            raise AlankarError(
                                f"{An(kind.type_name)}'s {field_name} can't be kept in a database: it is "
                                f"{a(field_kind)}.", at=line,
                                why="What is remembered is kept (with 'keep what is remembered') as text, numbers, "
                                    "yes or no, and dates.",
                                fix=f"Keep {field_name} as one of those (a list as text: '... as JSON'), or "
                                    f"remember a {field_name} of its own for each.", span=value.span)
                self.remembered[hidden] = ListKind(kind)
                if hidden not in self._remembered_kinds:
                    self._remembered_kinds[hidden] = ListKind(kind)
                    self._remembered_learned.add(hidden)
                self.names.setdefault(hidden, NameInfo(hidden, ListKind(kind), line.number))
                self.given.add(hidden)
                self.something.add(hidden)
            case KeepRemembered():
                pass  # (found before the steps were checked: see _find_keeping)
            case Forget(value=value, line=line):
                if not isinstance(value, Every) or value.source is not None:
                    raise AlankarError("'forget' lets remembered records go: 'forget every student whose marks are "
                                       "less than 40'.", at=line, why=f"'{line.text_at(value.span)}' isn't "
                                       "records that were remembered.",
                                       fix="Forget 'every ...' (with 'whose', or all of them), without 'in'; to take "
                                           "an item out of a list, use 'remove'.", span=value.span)
                self.kind_of(value)  # (which checks there are such records, and the condition)
            case Remove(name=name, line=line) if name in self.constants:
                raise self._fixed(name, line, sentence.name_span)
            case Remove(target=target, value=value, line=line):
                kind = self.kind_of(target)
                given = self.kind_of(value)
                sentence.kind = kind
                if not isinstance(kind, (ListKind, TableKind)):
                    raise AlankarError(
                        f"I can't remove something from '{line.text_at(target.span)}': it is {a(kind)}.", at=line,
                        why="'remove' takes an item out of a list or set, or a key out of a table.",
                        fix="Use a list, set or table here.", span=target.span)
                if not (given == kind.item or {given, kind.item} <= MIXABLE):
                    raise AlankarError(
                        f"'{line.text_at(target.span)}' is {a(kind)}, so {a(given)} is never in it.", at=line,
                        fix="Remove a value of the same kind as its items (or keys).", span=value.span)
            case Set(name=name, line=line, path=path) if not path and name in self._answers_named:
                raise AlankarError(
                    f"'{name}' can't be given a new value here: it is {self._answers_named[name]}, not an item of a "
                    f"list.", at=line,
                    why=f"In 'for each', the name is the item itself, so giving it a new value changes the list; "
                        f"here there is no list item to change.",
                    fix=f"Use a name of your own: '{name}_now is ...'.", span=sentence.name_span)
            case Set(name=name, value=value, line=line, path=path) if path:
                self._set_field(sentence)
            case Set(name=name, value=value, line=line):
                kind = self.kind_of(value, may_be_nothing=True)
                copied = value.name if isinstance(value, NameRef) and value.name in self.maybe else None
                if isinstance(kind, MaybeKind):  # 'home is student's home': home may be nothing
                    kind = kind.inner
                    if name not in self.maybe:
                        self._learn(self.maybe, name)
                    self._nothing_lines.setdefault(name, line.number)
                    self.something.discard(name)
                elif copied and copied not in self.something:  # 'b is a', where a may be nothing
                    if name not in self.maybe:
                        self._learn(self.maybe, name)
                    self._nothing_lines.setdefault(name, self._nothing_lines.get(copied, line.number))
                    self.something.discard(name)
                else:
                    self.something.add(name)
                self.give(name, kind, line, value.span)
                self._asked.discard(name)
                sentence.kind = self.names[name].kind
                if isinstance(kind, RecordKind) and isinstance(sentence.kind, VariantKind):
                    self.narrowed[name] = kind  # just given a circle: known to be one until it changes
            case Ask(names=names, question=question, line=line):
                if question is not None and self.kind_of(question) is not Kind.TEXT:
                    raise AlankarError(
                        "The question to ask must be text.",
                        at=line, why=f"'{line.text_at(question.span)}' is a {question.kind}.",
                        fix='Put the question in double quotes, for example: ask "How old are you?" and call it age.',
                        span=question.span,
                    )
                sentence.kinds = []
                asked_as = sentence.asked_as
                if asked_as == "exact" and not self.exact:
                    raise AlankarError(
                        "An answer can only be asked for as an exact decimal in a program that uses exact decimals.",
                        at=line, why="Exact decimals are a way of working for the whole program, not one name.",
                        fix="Add 'use exact decimals' at the top, or ask for it as a decimal.")
                for name, span in names:
                    known = self.names.get(name)
                    if asked_as:  # said outright: it always wins
                        kind = Kind.WHOLE if asked_as == "whole" else Kind.DECIMAL
                        said = {"whole": "a whole number", "decimal": "a decimal", "exact": "an exact decimal"}
                        self.explicit_answers[name] = said[asked_as]
                        self.answer_why[name] = f"asked for as {said[asked_as]} on line {line.number}"
                    else:
                        wants_number = name in self.number_answers or (known is not None and known.kind in NUMBERS)
                        key = (self._current or "", name)
                        # A number typed is a decimal (4, or 5.5: shown without .0 when whole), unless the program
                        # needs a whole number (counting, item positions, remainder) or uses it with huge ones.
                        kind = (Kind.TEXT if not wants_number else Kind.WHOLE if key in self.whole_answers
                                or key in self.huge_names else Kind.DECIMAL)
                        if not wants_number:
                            self.answer_why[name] = "never used as a number, so it is the text typed"
                        elif name not in self.answer_why or self.answer_why[name].startswith("never"):
                            self.answer_why[name] = ("only used in plain maths and comparisons, so a decimal such "
                                                     "as 5.5 can be typed")
                    self.give(name, kind, line, span)
                    self._asked.add(name)
                    self.something.add(name)
                    sentence.kinds.append(self.names[name].kind)
            case If(condition=condition, body=body, otherwise=otherwise):
                self.condition(condition, "if")
                before, before_something = set(self.given), set(self.something)
                when_yes, when_no = _checked_for_nothing(condition)
                self.something = before_something | when_yes
                narrowed = dict(self.narrowed)
                if (isinstance(condition, Compare) and condition.op == "is" and isinstance(condition.left, NameRef)
                        and isinstance(condition.right, OptionLiteral)):
                    self.narrowed[condition.left.name] = condition.right.kind
                self.check_steps(body)
                self.narrowed = narrowed
                given_if_yes, self.given = self.given, set(before)
                something_if_yes, self.something = self.something, before_something | when_no
                self.check_steps(otherwise or [])
                # After the if, a name is certain to have a value only if both ways gave it one.
                self.given = before | (given_if_yes & self.given)
                self.something = something_if_yes & self.something
            case Repeat(count=count, line=line):
                kind = self.kind_of(count)
                self._needs_whole(count, line, "the number of times")
                if kind not in NUMBERS:
                    if isinstance(count, NameRef) and count.name in self._asked:
                        self._learn(self.number_answers, count.name)
                    raise AlankarError(
                        f"I can't do something '{line.text_at(count.span)}' times.", at=line,
                        why=f"'{line.text_at(count.span)}' is {a(kind)}, and the number of times must be a whole number.",
                        fix="Use a whole number, for example 'do this 3 times:'.", span=count.span,
                    )
                if isinstance(count, NumberLiteral) and isinstance(count.value, float) and not count.value.is_integer():
                    raise AlankarError(  # (written out, it is known now: no need to wait until the program runs)
                        f"I can't do something {line.text_at(count.span)} times.", at=line,
                        why="The number of times must be a whole number.",
                        fix=f"Use a whole number, for example 'do this {int(count.value)} times:'.", span=count.span)
                self.loop(sentence.body)
            case While(condition=condition, body=body):
                self.condition(condition, "while")
                self.loop(body, forever=isinstance(condition, YesNoLiteral) and condition.value is True)
            case Stop(line=line) | Skip(line=line) if not self.loops and self.side_by_side:  # (a loop's own
                # 'skip' inside 'for each ..., at the same time' is fine: self.loops counts that loop)
                word = "stop" if isinstance(sentence, Stop) else "skip"
                raise AlankarError(
                    f"'{word}' can't leave a loop from steps that run at the same time as others.", at=line,
                    why="The loop carries on only when all those steps have finished.",
                    fix=f"Use '{word}' in a loop inside these steps, or after them.")
            case Stop(line=line) | Skip(line=line) if not self.loops:
                word = "stop" if isinstance(sentence, Stop) else "skip"
                raise AlankarError(
                    f"'{word}' is only used inside a loop, and this line isn't inside one.", at=line,
                    why=("'stop' leaves a loop early." if word == "stop" else
                         "'skip' goes on to the next time round a loop."),
                    fix="Move it into the steps of a 'do this ... times', 'repeat', 'while' or 'for each' loop.",
                )
            case Stop() | Skip():
                if isinstance(sentence, Stop) and self._stops and self._stops[-1][0] == self.loops:
                    self._stops[-1][1].append(set(self.given))  # what has a value when 'repeat forever' ends here
            case PauseHere() | UseC() | Power():
                pass
            case ChangeItem(item=item, value=value, line=line):
                kind = self.kind_of(item)
                root = item.items
                while isinstance(root, (FieldRef, Item)):
                    root = root.record if isinstance(root, FieldRef) else root.items
                if not isinstance(root, NameRef):
                    raise AlankarError("Only an item of a list that has a name can be changed.", at=line,
                                       why="Otherwise the change would be made to a copy, and lost.",
                                       fix="Give the list a name first.", span=item.items.span)
                given = self.kind_of(value)
                sentence.kind = kind
                if not (given == kind or widens(kind, given)):
                    raise AlankarError(
                        f"I can't change '{line.text_at(item.span)}' to {a(given)}.", at=line,
                        why=f"It is {a(kind)}, and it keeps its kind.", fix=f"Give it {a(kind)}.", span=value.span)
            case TurnPin(pin=pin, line=line):
                self._pin(pin, line)
            case MachineCode(instructions=instructions, line=line):
                self._machine_code(sentence)
            case CCallSentence(call=call):
                self._c_call(call)
            case ShowMe(value=value):
                self._not_a_sentence(value, self.kind_of(value, may_be_nothing=True), "shown")
            case Pretend(what=what, key=key, value=value):
                if key is not None:
                    self._text(key, {"file": "the file", "page": "the page at", "ai": "to"}[what])
                self._text(value, "says" if what != "ai" else "answers")
            case AiStep() if _cloud_saved(self, sentence):
                pass  # save f to "copy.txt": the cloud pillar's (alankar/checker/cloud.py)
            case AiStep() if _map_saved(self, sentence):
                pass  # save trip to "trip.gpx": the maps and location pillar's (alankar/checker/maps.py)
            case AiStep() if _calendar_saved(self, sentence):
                pass  # save diary to "diary.ics": the time and scheduling pillar's (alankar/checker/scheduling.py)
            case AiStep() if _document_saved(self, sentence):
                pass  # save report to "report.pdf": the documents and print pillar's (alankar/checker/documents.py)
            case AiStep() if _picture_saved(self, sentence):
                pass  # save photo to "small.jpg": the images and vision pillar's (alankar/checker/vision.py)
            case AiStep() if _health_saved(self, sentence):
                pass  # save ecg to "trace.png": the healthcare pillar's (alankar/checker/healthcare.py)
            case AiStep() if _shape_saved(self, sentence):
                pass  # save part to "part.stl": the design pillar's (alankar/checker/design.py)
            case AiStep() if _sound_saved(self, sentence):
                pass  # save clip to "clip.wav": the signals pillar's (alankar/checker/signals.py)
            case AiStep():
                from .ai import check_step
                check_step(self, sentence)
            case DesignStep(op="view" | "map view") if _map_viewed(self, sentence):
                pass  # show trip in a window: the maps and location pillar's
            case DesignStep(op="view" | "health view") if _health_viewed(self, sentence):
                pass  # show ecg in a window: the healthcare pillar's
            case DesignStep():
                from .design import check_step as check_design_step
                check_design_step(self, sentence)
            case HealthStep():
                from .healthcare import check_step as health_step
                health_step(self, sentence)  # mark 120, 200 on slice 40 of scan as "a bead"
            case RobotStep():
                from .robotics import check_step as check_robot_step
                check_robot_step(self, sentence)  # move forward 2 metres, when something is closer than ...:
            case CloudStep():
                from .cloud import check_step as check_cloud_step
                check_cloud_step(self, sentence)  # clean up the cloud
            case SignalStep():
                from .signals import check_step as check_signal_step
                check_signal_step(self, sentence)  # stop listening
            case Schedule():
                from .scheduling import check_schedule
                check_schedule(self, sentence)  # every day at 9am: (its steps are checked after the program's others)
            case TimeStep():
                from .scheduling import check_step as check_time_step
                check_time_step(self, sentence)  # show a notification "Time for tea"
            case DocumentStep():
                from .documents import check_step as check_document_step
                check_document_step(self, sentence)  # print the PDF "invoice.pdf"
            case SpeechStep():
                from .speech import check_step as check_speech_step
                check_speech_step(self, sentence)  # read note aloud, read note aloud in Hindi
            case SecurityStep():
                from .security import check_step as check_security_step
                check_security_step(self, sentence)  # encrypt the file "notes.txt" with the password p
            case SystemStep():
                from .system import check_step as check_system_step
                check_system_step(self, sentence)  # set the power mode to best performance
            case AllowHardware():
                from .system import check_allow
                check_allow(self, sentence)
            case UseSymbols():
                from .science import check_symbols
                check_symbols(self, sentence)
            case AskAI(question=question, name=name, name_span=span, line=line):
                self._text(question, "ask the AI")
                self.give(name, Kind.TEXT, line, span)
                self.something.add(name)
                self._asked.discard(name)
            case GetPage(address=address, name=name, name_span=span, line=line, sending=sending):
                self._text(address, "send to the page at" if sending is not None else "get the page at")
                if sending is not None:
                    sent = self.kind_of(sending, may_be_nothing=True)
                    self._not_a_sentence(sending, sent, "sent")
                    if sent is Kind.NOTHING:
                        raise AlankarError("Nothing can't be sent to a page.", at=line,
                                           fix="Send a record, a list, a table or text.", span=sending.span)
                self.give(name, Kind.TEXT, line, span)
                self.something.add(name)
                self._asked.discard(name)
            case KeepRecord(path=path):
                if path is not None:
                    self._text(path, "the file")
            case RecordLine(value=value, line=line):
                self._not_a_sentence(value, self.kind_of(value, may_be_nothing=True), "recorded")
                from .security import never_written
                never_written(self, value, value.kind, "a record of what happens")
                if not self.recording:
                    raise AlankarError("Nothing is being recorded, so there is nowhere to add this.", at=line,
                                       why="'record ...' adds a line to the record that 'keep a record of what "
                                           "happens' starts.",
                                       fix="Add 'keep a record of what happens' near the top of the program.")
            case RunProgram(command=command, name=name, name_span=span, line=line):
                self._text(command, "run the program")
                if name is not None:
                    self.give(name, Kind.TEXT, line, span)
                    self.something.add(name)
                    self._asked.discard(name)
            case FileAction(path=path, action=action, target=target):
                self._text(path, "the folder" if action == "make_folder" else "the file")
                if target is not None:
                    self._text(target, "where the copy goes")
                from .automation import mark_planned
                mark_planned(self, sentence)  # (inside 'plan these changes:': planned, not done)
            case Plan():
                from .automation import check_plan
                check_plan(self, sentence)  # plan these changes:
            case FileMove():
                from .automation import check_move
                check_move(self, sentence)  # move the file "a.jpg" to "Pictures/" (inside a plan)
            case AutoStep():
                from .automation import check_step as check_auto_step
                check_auto_step(self, sentence)  # click "Save" in editor
            case Measure(name=name, name_span=span, body=body, line=line):
                self.check_steps(body)
                if name is not None:
                    self.give(name, Kind.DECIMAL, line, span)
                    self.something.add(name)
                    self._asked.discard(name)
            case UseMode(line=line, mode=mode):
                if mode == "wrapping" and any(isinstance(s, UseMode) and s.mode == "strict"
                                              for s in self.program_sentences):
                    raise AlankarError(
                        "A program can't use both strict mode and wrapping maths.", at=line,
                        why="Strict mode never lets maths go wrong quietly, and wrapping maths lets whole numbers "
                            "wrap round past the ends.",
                        fix="Keep one of them.")
                if self.depth or self._current is not None or line.file:
                    raise AlankarError(
                        f"'{line.text}' is written at the left edge of the program itself.", at=line,
                        why="It changes how the whole program works, so it can't be inside other steps, a taught "
                            "sentence or a file the program uses.",
                        fix="Move it to the top of the program, at the left edge.")
            case StopProgram(code=code, line=line):
                if code is not None and self._number(code, "with code") is not Kind.WHOLE:
                    raise AlankarError("The code a program stops with is a whole number.", at=line,
                                       fix="For example 'stop the program with code 3'.", span=code.span)
            case Use() | KeepPrivate():
                pass  # read with the program (see the Reader)
            case Teach(line=line) if self._current is not None and self._current != DEFAULTS:
                if self.depth:
                    raise AlankarError("A sentence taught inside another is taught at the left edge of its steps.",
                                       at=line, why="Then it is clear which names of the sentence around it it can use.",
                                       fix="Move it out of the steps it is inside.")
                local = self._locals.setdefault(self._current, {}).setdefault(sentence.name, [])
                if any(t is sentence for t in local):
                    return
                clash = self._clash(local, sentence)
                if clash is not None:
                    raise clash
                local.append(sentence)
                self._parents_of_taught[id(sentence)] = self._current
                # the names it can use: those of the sentence around it that certainly have a value here
                self._snapshots[id(sentence)] = {
                    n: info.kind for n, info in self.names.items()
                    if n in self.given and (n not in self.maybe or n in self.something) and n not in self.constant_values}
            case Teach():
                pass  # its steps are checked where it is used
            case Variant(name=name, options=options, line=line):
                if name in self.choices or name in self.variants or name in self.record_types:
                    raise AlankarError(f"'{name}' already has a meaning.", at=line,
                                       why="A variant needs a name of its own.", fix="Use another name.")
                made = []
                for tag, (option, fields, span) in enumerate(options):
                    if option in self.record_types:
                        raise AlankarError(
                            f"'{option}' is already a kind of record (made on line {self.record_types[option][1]}).",
                            at=line, why=f"Each kind of {name} is a new kind of record.",
                            fix=f"Use another name, or move this line above line {self.record_types[option][1]}.",
                            span=span)
                    kinds = []
                    for field_name in fields:
                        kind = self.option_fields.get((option, field_name), Kind.WHOLE)
                        if kind is Kind.WHOLE and (option, field_name) in self.decimal_fields:
                            kind = Kind.DECIMAL
                        kinds.append((field_name, kind))
                    record = RecordKind(option, tuple(kinds), tag=tag, variant=name)
                    self.record_types[option] = (record, line.number)
                    made.append(record)
                self.variants[name] = VariantKind(name, tuple(made))
            case Choices(name=name, options=options, line=line):
                if name in self.choices or name in self.names:
                    raise AlankarError(f"'{name}' already has a meaning.", at=line,
                                       why="A kind of choice needs a name of its own.", fix="Use another name.")
                self.choices[name] = ChoiceKind(name, tuple(option for option, _ in options))
            case Depending():
                self._depending(sentence)
            case Try(attempt=attempt, body=body):
                if isinstance(attempt, (Try, If, Repeat, While, ForEach, Depending, Teach)):
                    raise AlankarError("'try to' is followed by one simple sentence.", at=sentence.line,
                                       why="The steps after 'if that fails:' are for when that one sentence fails.",
                                       fix="Teach a sentence that does the steps, then 'try to' use it.")
                before = set(self.given)
                self.check_sentence(attempt)
                given_if_it_worked, self.given = self.given, set(before)
                self.check_steps(body)
                self.given = before | (given_if_it_worked & self.given)
            case WriteFile(value=value, path=path):
                from .security import never_written
                never_written(self, value, self.kind_of(value), "a file")
                self._text(path, "the file")
            case ReadFile(path=path, name=name, name_span=span, line=line):
                self._text(path, "the file")
                self.give(name, Kind.TEXT, line, span)
                self._asked.discard(name)
                self.something.add(name)
            case Wait(seconds=seconds):
                self._number(seconds, "wait")
            case MakeSure(condition=condition):
                self.condition(condition, "make sure")
            case FailWith(message=message):
                self.kind_of(message, may_be_nothing=True)
            case When(line=line):
                raise AlankarError("'when it is' is only used inside 'depending on'.", at=line,
                                   why="It gives the steps for one case of the value 'depending on' looks at.",
                                   fix="Put it below a 'depending on ...:' line, moved in.")
            case Send(value=value, channel=channel, line=line):
                kind = self.kind_of(channel)
                if not isinstance(kind, ChannelKind):
                    raise AlankarError(
                        f"I can't send something to '{line.text_at(channel.span)}', because it isn't a channel.",
                        at=line, why=f"It is {a(kind)}.",
                        fix=f"Make a channel first, for example '{line.text_at(channel.span)} is a channel'.",
                        span=channel.span)
                given = self._not_a_sentence(value, self.kind_of(value), "sent")
                sentence.kind = kind
                if (isinstance(channel, NameRef) and channel.name in self._guessed
                        and channel.name not in self.nothing_kinds):
                    self.nothing_kinds[channel.name] = ChannelKind(given)  # a new channel: the first send decides
                    if given != kind.item:
                        raise _Learned
                elif given == kind.item or widens(kind.item, given):
                    pass
                elif isinstance(channel, NameRef) and widens(given, kind.item) and (
                        self.nothing_kinds.get(channel.name) != ChannelKind(given)):
                    self.nothing_kinds[channel.name] = ChannelKind(given)
                    raise _Learned
                else:
                    raise AlankarError(
                        f"I can't send {a(given)} to '{line.text_at(channel.span)}'.", at=line,
                        why=f"It is {a(kind)}, and everything sent to a channel has the same kind.",
                        fix="Send a value of the same kind, or use another channel.", span=value.span)
            case Together(body=body, line=line):
                self._in_threads(body)  # (first: the sentences its steps use are checked, then how they share)
                self._apart([[step] for step in body], line)
            case Meanwhile(started=started, body=body, line=line):
                if isinstance(started, (Together, Meanwhile, Teach)):
                    raise AlankarError("'start' is followed by one simple sentence.", at=line,
                                       why="That sentence runs while the steps below it do.",
                                       fix="Teach a sentence that does the steps, then start it.")
                self._in_threads([started])
                self._in_threads(body)  # (it runs here, but it can't leave before the sentence is waited for)
                self._apart([[started], body], line)
            case GiveBack(line=line) | GiveEach(line=line) if self.side_by_side:
                word = "give back" if isinstance(sentence, GiveBack) else "give each"
                raise AlankarError(
                    f"'{word}' can't be used among steps that run at the same time as others.", at=line,
                    why="It would leave the taught sentence while the other steps are still running.",
                    fix="Give a name the answer here, and give it back after the steps.")
            case GiveEach(value=value, line=line):
                if self._current is None or self._current == DEFAULTS:
                    raise AlankarError(
                        "'give each' is only used inside a taught sentence.", at=line,
                        why="It hands one answer of many back to wherever the taught sentence is used.",
                        fix="Teach a sentence ('to count up to a limit:') and use 'give each' in its steps.")
                if self._results.get(self._current):
                    raise self._both_gives(line, self._results[self._current][0][1])
                kind = self.kind_of(value)
                if isinstance(kind, SentenceKind):
                    raise AlankarError("A taught sentence can't give each sentence.", at=line,
                                       why="A sentence is used with 'apply' where it is named.",
                                       fix="Give each value instead.", span=value.span)
                earlier = self._yields.setdefault(self._current, [])
                for other, number in earlier:
                    if not (other == kind or {other, kind} <= MIXABLE):
                        raise AlankarError(
                            f"'{self.instances[self._current].teach.name}' gives each {a(other)} on line {number}, "
                            f"but {a(kind)} here.", at=line,
                            why="The answers a taught sentence gives one at a time are all the same kind, like the "
                                "items of a list.",
                            fix="Give each the same kind of value everywhere.", span=value.span)
                earlier.append((kind, line.number))
            case GiveBack(line=line) if self._current is not None and self._yields.get(self._current):
                raise self._both_gives(line, self._yields[self._current][0][1], back=True)
            case GiveBack(value=value, line=line):
                if self._current is None:
                    raise AlankarError(
                        "'give back' is only used inside a taught sentence.", at=line,
                        why="It hands an answer back to wherever the taught sentence was used.",
                        fix="To show a value, write 'show ...'.",
                    )
                kind = self.kind_of(value)
                if isinstance(kind, SentenceKind):
                    raise AlankarError("A taught sentence can't give back a sentence.", at=line,
                                       why="A sentence is used with 'apply' where it is named.",
                                       fix="Give back a value, or use the sentence here with 'apply'.", span=value.span)
                earlier = self._results.setdefault(self._current, [])
                for other, number in earlier:
                    if not (other == kind or {other, kind} <= MIXABLE):
                        raise AlankarError(
                            f"'{self.instances[self._current].teach.name}' gives back {a(other)} on line {number}, but {a(kind)} here.",
                            at=line, why="A taught sentence always gives back the same kind of answer.",
                            fix="Give back the same kind of value everywhere.", span=value.span,
                        )
                earlier.append((kind, line.number))
            case CallSentence(call=call, line=line):
                if self._call(call) is not None:
                    raise AlankarError(
                        f"'{line.text}' works out an answer, but nothing uses it.", at=line,
                        why=f"'{call.name}' gives back an answer.",
                        fix=f"Did you mean 'show {line.text}'?", fixes=[Fix("Show the answer", f"show {line.text}")],
                        span=(line.tokens[0].span[0], line.tokens[-1].span[1]),
                    )
            case SetEntry(name=name, line=line) if name in self.constants:
                raise self._fixed(name, line, sentence.name_span)
            case SetEntry(name=name, table=table, key=key, value=value, line=line):
                kind = self.kind_of(table)
                if not isinstance(kind, TableKind):
                    raise AlankarError(
                        f"'{line.text_at(table.span)}' isn't a table, so it has nothing 'for' a key.", at=line,
                        why=f"It is {a(kind)}.", fix=f"To start a table, write '{name} is an empty table'.",
                        span=table.span)
                key_kind, value_kind = self.kind_of(key), self.kind_of(value)
                sentence.kind = kind
                fits = (key_kind == kind.key or widens(kind.key, key_kind)) and (
                    value_kind == kind.value or widens(kind.value, value_kind))
                if fits:
                    pass
                elif name in self._guessed and isinstance(table, NameRef):  # an empty table: now we know
                    self.nothing_kinds[name] = TableKind(key_kind, value_kind)
                    raise _Learned
                elif kind.key == key_kind and widens(value_kind, kind.value) and isinstance(table, NameRef):
                    self._learn(self.decimal_names, name)
                else:
                    raise AlankarError(
                        f"'{name}' is {a(kind)}, so it can't hold {a(key_kind)} to {a(value_kind)}.", at=line,
                        why="Every key of a table has one kind, and every value has one kind.",
                        fix="Use a key and a value of the same kinds as the rest of the table.", span=value.span)
            case AddToEnd(name=name, line=line) if name in self.constants:
                raise self._fixed(name, line, sentence.name_span)
            case ForEach(name=name, line=line) | ForRange(name=name, line=line) | ReadFile(name=name, line=line) if (
                    name in self.constants):
                raise self._fixed(name, line, sentence.name_span)
            case Ask(names=names, line=line) if any(n in self.constants for n, _ in names):
                name, span = next((n, s) for n, s in names if n in self.constants)
                raise self._fixed(name, line, span)
            case AddToEnd(name=name, value=value, line=line, target=FieldRef() as target):
                kind = self.kind_of(target)  # team's scores
                if not isinstance(kind, ListKind):
                    raise AlankarError(
                        f"I can't add something to the end of '{line.text_at(target.span)}', because it isn't a list.",
                        at=line, why=f"It is {a(kind)}.", fix="Use a list here.", span=target.span)
                given = self.kind_of(value)
                sentence.kind = kind
                record = self.kind_of(target.record)
                if kind.item is Kind.NOTHING and isinstance(record, RecordKind) and given is not Kind.NOTHING:
                    self.empty_fields[(record.type_name, target.field)] = ListKind(given, kind.unique)
                    raise _Learned  # a field given an empty list: now we know what it holds
                if not (given == kind.item or widens(kind.item, given)):
                    raise AlankarError(
                        f"I can't add {a(given)} to '{line.text_at(target.span)}'.", at=line,
                        why=f"It is {a(kind)}, and every item of a list has the same kind.",
                        fix="Add a value of the same kind.", span=value.span)
            case AddToEnd(name=name, value=value, line=line):
                known = self.names.get(name)
                if known is None:
                    raise self._unknown_name(NameRef(line, name, span=sentence.name_span))
                if not isinstance(known.kind, ListKind):
                    raise AlankarError(
                        f"I can't add something to the end of '{name}', because it isn't a list.", at=line,
                        why=f"'{name}' is {a(known.kind)}.",
                        fix=f"To add to a number, write 'add ... to {name}'. To start a list, write "
                            f"'{name} is an empty list'.", span=sentence.name_span,
                    )
                kind = self.kind_of(value)
                item = known.kind.item
                sentence.kind = known.kind
                if kind == item or widens(item, kind):
                    pass
                elif self._common(item, kind) is not None and name in self._guessed:
                    self.nothing_kinds[name] = ListKind(self._common(item, kind))
                    raise _Learned
                elif self._common(item, kind) is not None:
                    self.variant_names.add((self._current or "", name))
                    raise _Learned
                elif name in self._guessed:  # an empty list: now we know what it holds
                    self.nothing_kinds[name] = ListKind(kind)
                    raise _Learned
                elif widens(kind, item):
                    self._learn(self.decimal_names, name)
                else:
                    raise AlankarError(
                        f"I can't add {a(kind)} to '{name}'.", at=line,
                        why=f"'{name}' is a {known.kind}, and every item of a list has the same kind.",
                        fix="Add a value of the same kind, or use a new list.", span=value.span,
                    )
            case ForRange(name=name, start=start, end=end, body=body, line=line):
                for edge in (start, end):
                    self.kind_of(edge)
                    self._needs_whole(edge, line, "counting")
                    if self._number(edge, "from ... to") is Kind.DECIMAL and not (
                            isinstance(edge, NameRef) and edge.name in self.number_answers):
                        raise AlankarError("Counting goes from one whole number to another.", at=line,
                                           fix="Use whole numbers, for example 'for each number from 1 to 5:'.",
                                           span=edge.span)
                before = set(self.given)
                self.give(name, Kind.WHOLE, line, sentence.name_span)
                self.something.add(name)
                self.loop(body)
                self.given = before
            case ForEach(name=name, items=items, body=body, line=line):
                kind = self.kind_of(items)
                from_json = kind == JSON
                if from_json:  # for each day in data: a JSON list's items, each a JSON value
                    kind = ListKind(JSON)
                if not isinstance(kind, (ListKind, TableKind, ChannelKind)):
                    raise AlankarError(
                        f"'for each' goes through a list, but '{line.text_at(items.span)}' is {a(kind)}.",
                        at=line, why="It does the steps once for every item of a list.",
                        fix="Use a list, for example 'for each score in scores:'.", span=items.span,
                    )
                item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
                before = set(self.given)
                if sentence.together:
                    self._shared_out(sentence, kind)
                self.give(name, item, line, sentence.name_span)
                self.something.add(name)
                sentence.item_kind = self.names[name].kind
                scope = self._current or ""
                frozen_items = isinstance(items, NameRef) and (scope, items.name) in self.frozen
                if frozen_items:
                    self.frozen[(scope, name)] = self.frozen[(scope, items.name)]
                # The name is the list's own item, so giving it a new value changes the list. Going through a
                # table's keys, a channel's messages or a sentence's answers, there is no item to change.
                not_items = ("an item of a JSON list" if from_json else
                             "a key of the table" if isinstance(kind, TableKind) else
                             "a message from the channel" if isinstance(kind, ChannelKind) else
                             "one of the sentence's answers" if isinstance(items, Call) and items.instance in
                             self.instances and self.instances[items.instance].generator else None)
                outer_answer = self._answers_named.pop(name, None)
                if not_items:
                    self._answers_named[name] = not_items
                if sentence.together:
                    self.side_by_side += 1
                    try:
                        self.loop(body)
                    finally:
                        self.side_by_side -= 1
                else:
                    self.loop(body)
                if frozen_items:
                    del self.frozen[(scope, name)]
                self._answers_named.pop(name, None)
                if outer_answer:
                    self._answers_named[name] = outer_answer
                self.given = before
            case _:
                raise TypeError(f"Checker has no rule for {type(sentence).__name__}")

    def _in_threads(self, steps: list[Sentence]) -> None:
        """Check steps that each run in a thread of their own: 'stop' and 'skip' can't reach a loop outside."""
        saved = self.loops
        self.loops = 0
        self.side_by_side += 1
        try:
            self.check_steps(steps)
        finally:
            self.loops = saved
            self.side_by_side -= 1

    def _machine_code(self, sentence: MachineCode) -> None:
        """Instructions below 'run these machine instructions:', and the whole-number names they use."""
        import re
        if not sentence.instructions:
            raise AlankarError("Nothing is moved in below this line.", at=sentence.line,
                               why="The processor instructions to run are written below it, one per line, moved in.",
                               fix="Add an instruction below it, for example '    nop'.")
        for number, text in sentence.instructions:
            for name in re.findall(r"\{([^{}]*)\}", text):
                name = name.strip().lower()
                info = self.names.get(name)
                where = (number, sentence.line.indent + 4, text)
                if info is None or name not in self.given:
                    raise AlankarError(
                        f"'{name}' needs a value before the machine instructions on line {number} can use it.",
                        at=sentence.line, why=f"Line {number}: '{text}'.",
                        fix=f"Give it a value first, for example '{name} is 0'.")
                if info.kind is not Kind.WHOLE:
                    raise AlankarError(
                        f"'{name}' is {a(info.kind)}, but machine instructions can only use whole numbers.",
                        at=sentence.line, why=f"Line {number}: '{text}'. A whole number fits in one 64-bit register.",
                        fix="Use a whole-number name.")
                self.something.add(name)

    def _item_then_fields(self, item: Item) -> None:
        """'item 2 of planets's x' is read as item 2 of (planets's x); when planets is a list of records, it
        means (item 2 of planets)'s x. Regroup it then, by kinds."""
        if item.then or not isinstance(item.items, FieldRef):
            return
        chain, base = [], item.items
        while isinstance(base, FieldRef):
            chain.insert(0, base)
            base = base.record
        kind = self.kind_of(base)
        for at, ref in enumerate(chain):
            if isinstance(kind, ListKind) and isinstance(kind.item, RecordKind):
                item.items = chain[at - 1] if at else base
                item.then = [r.field for r in chain[at:]]
                return
            if not isinstance(kind, RecordKind) or kind.field(ref.field) is None:
                return
            kind = kind.field(ref.field)[1]

    def _pin(self, pin: Expr, line) -> None:
        if self.kind_of(pin) is not Kind.WHOLE:
            raise AlankarError("A pin is named by a whole number.", at=line, fix="For example 'turn pin 13 on'.",
                               span=pin.span)
        if isinstance(pin, NumberLiteral) and not 0 <= pin.value <= 69:
            raise AlankarError(f"There is no pin {pin.value} on an Arduino board.", at=line,
                               why="An Uno has pins 0 to 19 (A0 to A5 are 14 to 19); a Mega has 0 to 69.",
                               fix="Use the number printed next to the pin on the board.", span=pin.span)

    def _c_call(self, call: CCall):
        """Check the values given to a C function; the kind of its answer (None: nothing)."""
        function = call.function
        language = "Python" if function.bridged else "C"
        what = f"The Python method '{function.name}'" if function.method else f"The {language} function '{function.name}'"
        for argument, wanted in zip(call.arguments, function.param_kinds):
            given = self.kind_of(argument)
            if given == wanted or (wanted is Kind.DECIMAL and given is Kind.WHOLE) or (
                    wanted == ListKind(Kind.DECIMAL) and given == ListKind(Kind.WHOLE)):
                continue
            raise AlankarError(
                f"{what} takes {a(wanted)} here, but '{call.line.text_at(argument.span)}' is {a(given)}.",
                at=call.line, why=(f"This program said so in its 'use the {language} {'method' if function.method else 'function'} "
                                   f"{function.name}' line." if function.bridged else
                                   "C functions need exactly the kind of value they were written for."),
                fix="Give it a value of that kind.", span=argument.span)
        if function.bridged and self.exact and ListKind(Kind.DECIMAL) in (
                *function.param_kinds, function.result_kind):
            raise AlankarError(f"{what} takes or gives back a list of decimal numbers, which can't be exact.",
                               at=call.line, why="With 'use exact decimals', every decimal is kept digit by digit; "
                                                 "Python's are ordinary decimals.",
                               fix="Leave out 'use exact decimals', or give it single decimal numbers.")
        return function.result_kind

    def _shared_out(self, sentence: ForEach, kind) -> None:
        """'for each ..., at the same time:': the items are done side by side, so the steps can't change a name
        from outside the loop, and 'stop' can't end it."""
        from .reachable import _stops
        if not isinstance(kind, ListKind):
            raise AlankarError("Only the items of a list can be done at the same time.", at=sentence.line,
                               why=f"'{sentence.line.text_at(sentence.items.span)}' is {a(kind)}.",
                               fix="Leave out ', at the same time', or go through a list.", span=sentence.items.span)
        outside = sorted(n for n in _touched_in(sentence.body) if n in self.names or n == " remembered")
        if outside:
            name = outside[0]
            raise AlankarError(
                ("'remember' can't be used" if name == " remembered" else f"'{name}' can't be changed") +
                " in the steps of a loop whose items are done at the same time.", at=sentence.line,
                why="Every item's steps would change it at once, and which one got there first would be down to "
                    "chance.",
                fix="Send each answer to a channel ('send answer to results'), or use 'apply ... to each ... at the "
                    "same time', which makes a new list in order.")
        if _stops(sentence.body):
            raise AlankarError("'stop' can't end a loop whose items are done at the same time.", at=sentence.line,
                               why="The other items are already being done side by side.",
                               fix="Leave out ', at the same time', or use 'skip' to leave out an item.")

    def _apart(self, groups: list[list[Sentence]], line) -> None:
        """Groups of steps that run at the same time must not get in each other's way: a name one group
        changes can't be used (or changed) by another."""
        changed = [_touched_in(group) for group in groups]
        used = [_names_used(group) for group in groups]
        for i, group in enumerate(groups):
            for j in range(len(groups)):
                if i == j:
                    continue
                clash = sorted(changed[i] & (used[j] | changed[j]))
                if clash:
                    name = clash[0]
                    other = groups[j][0].line.number if groups[j] else line.number
                    what = "changes" if name in changed[j] else "uses"
                    raise AlankarError(
                        f"'{name}' is changed on line {group[0].line.number} and the step on line {other} {what} "
                        f"it, but they run at the same time.", at=line,
                        why="Steps that run at the same time can't share a name one of them changes: which one "
                            "gets there first would decide what happens.",
                        fix="Give each step its own names and put the answers together after the steps, or send "
                            "the values through a channel ('send total to results').")

    def _both_gives(self, line, other: int, back: bool = False) -> AlankarError:
        name = self.instances[self._current].teach.name
        return AlankarError(
            f"'{name}' uses 'give {'each' if back else 'back'}' on line {other}, so it can't also use "
            f"'give {'back' if back else 'each'}'.", at=line,
            why="A taught sentence either gives back one answer and finishes, or gives each of many answers "
                "in turn, like the items of a list.",
            fix="Use one of the two in this sentence.")

    def loop(self, body: list[Sentence], forever: bool = False) -> None:
        """A loop's steps may run any number of times, even none: names first given a value inside
        them aren't certain to have one after the loop. But 'repeat forever' runs until a 'stop' of its own:
        after it, a name has a value if it had one at every such 'stop'."""
        before = set(self.given)
        stops: list[set[str]] = []
        if forever:
            self._stops.append((self.loops + 1, stops))
        # A later time round may start after a step that gave a name nothing.
        given_nothing = _given_nothing_in(body)
        for name, number in given_nothing.items():
            self._nothing_lines.setdefault(name, number)
        self.something -= set(given_nothing)
        start = set(self.something)
        self.loops += 1
        try:
            self.check_steps(body)
        finally:
            self.loops -= 1
            if forever:
                self._stops.pop()
        self.given = before | (set.intersection(*stops) if stops else set())
        self.something &= start

    def condition(self, expr: Expr, word: str) -> None:
        """The condition of an if or a loop: yes or no."""
        self._yes_no(expr, word)

    def give(self, name: str, kind: AnyKind, line, span) -> None:
        """Give a name a value of this kind, keeping to 'one kind for a whole life'."""
        if name in getattr(self, "controls", {}):
            raise self._not_a_value(NameRef(line, name, span=span))
        if name in TAKEN_WORDS:  # ('yes is 5' was accepted, then 'show yes' still showed yes)
            raise AlankarError(
                f"'{name}' can't be a name: it is one of Alankar's own words.", at=line,
                why=f"Wherever '{name}' is written, it means {TAKEN_WORDS[name]}, so a value given to it could "
                    f"never be used.", fix=f"Choose another name, for example 'my_{name}'.", span=span)
        empty = {ChannelKind(Kind.NOTHING): ChannelKind(Kind.WHOLE), ListKind(Kind.NOTHING): ListKind(Kind.WHOLE), TableKind(Kind.NOTHING, Kind.NOTHING):
                 TableKind(Kind.TEXT, Kind.WHOLE), ListKind(Kind.NOTHING, True): ListKind(Kind.WHOLE, True)}
        if kind in empty:  # an empty list or table: what it holds comes from what is put in later
            known = self.names.get(name)
            if known is not None and type(known.kind) is type(kind) and getattr(known.kind, "unique", None) == getattr(kind, "unique", None):
                kind = known.kind
            else:
                kind = self.nothing_kinds.get(name, empty[kind])
                if known is None:
                    self._guessed.add(name)
        if (self._current or "", name) in self.variant_names:  # it holds circles and squares: shapes
            kind = self._widest(kind)
        known = self.names.get(name)
        if known is not None and known.kind != kind and not widens(known.kind, kind):
            common = self._common(known.kind, kind)
            if common is not None:
                self.variant_names.add((self._current or "", name))
                raise _Learned
        known_now = self.names.get(name)
        if known_now is not None and {known_now.kind, kind} == {Kind.WHOLE, Kind.HUGE}:
            if known_now.kind is Kind.WHOLE:  # a whole number that turns out huge: huge all along
                self._learn(self.huge_names, (self._current or "", name))
        if (self._current or "", name) in self.huge_names and kind is Kind.WHOLE:
            kind = Kind.HUGE
        if name in self.decimal_names and kind == MatrixKind(ListKind(Kind.WHOLE)):
            kind = MatrixKind(ListKind(Kind.DECIMAL))
        if name in self.decimal_names:  # whole numbers are stored as decimals in a decimal name
            kind = {Kind.WHOLE: Kind.DECIMAL, ListKind(Kind.WHOLE): ListKind(Kind.DECIMAL),
                    ListKind(Kind.WHOLE, True): ListKind(Kind.DECIMAL, True)}.get(kind, kind)
            if isinstance(kind, TableKind) and kind.value is Kind.WHOLE:
                kind = TableKind(kind.key, Kind.DECIMAL)
        known = self.names.get(name)
        self.given.add(name)
        if known is not None and name in self._guessed and known.kind != kind:
            if not widens(known.kind, kind):
                self.nothing_kinds[name] = kind
                raise _Learned  # the guess for a name first given nothing (or an empty list) was wrong
        if known is None:
            self.names[name] = NameInfo(name, kind, line.number)
        elif widens(known.kind, kind):
            pass  # same kind, or whole numbers stored in a decimal name (5 becomes 5.0)
        elif widens(kind, known.kind):  # a whole-number name given a decimal: it holds decimals all along
            self._learn(self.decimal_names, name)
        else:
            raise AlankarError(
                f"I can't give '{name}' a {kind} value.",
                at=line,
                why=f"'{name}' was given a {known.kind} on line {known.line}, "
                    f"and a name keeps one kind of value for its whole life.",
                fix=f"Use a new name for the {kind}.",
                span=span,
            )

    # --- Values ---------------------------------------------------------------

    def kind_of(self, expr: Expr, may_be_nothing: bool = False) -> Kind:
        """The kind of a value. `may_be_nothing`: the value is only shown, joined or copied, so a name
        that may hold nothing is fine here; anywhere else it must be checked first.

        Working out one value's kind can ask for the kinds of the values inside it several times (is it huge?
        a date? a matrix?), and each of those asks again, down the whole value: so each answer (or mistake) is
        remembered while one value is being worked out, and forgotten after it. Without this, a line such as
        'show 1 plus 1 plus ... plus 1' took twice as long for every 'plus'."""
        known = getattr(self, "_kinds_known", None)
        top = known is None
        if top:
            known = self._kinds_known = {}
        key = (id(expr), may_be_nothing, self._chaining, frozenset(self.narrowed.items()), id(self.something),
               len(self.something))
        try:
            if key in known and known[key][3] is self.something:  # (held, so its id can't be reused)
                _, kind, mistake, _ = known[key]
                if mistake is not None:
                    raise mistake
                return kind
            try:
                kind = self._kind_of(expr, may_be_nothing)
            except AlankarError as mistake:
                known[key] = (expr, None, mistake, self.something)  # (holding expr keeps its id from being reused)
                raise
            known[key] = (expr, kind, None, self.something)
            return kind
        finally:
            if top:
                self._kinds_known = None

    def _kind_of(self, expr: Expr, may_be_nothing: bool = False) -> Kind:
        match expr:
            case Call(name=name):
                result = self._call(expr)
                if result is None:
                    raise AlankarError(
                        f"'{name}' gives nothing back, so it can't be used as a value.", at=expr.line,
                        why="Its steps have no 'give back'.",
                        fix=f"Use it on its own line, or add 'give back ...' to its steps.", span=expr.span,
                    )
                expr.kind = result
            case OrIfNothing(value=value, default=default):
                kind = self.kind_of(value, may_be_nothing=True)
                if isinstance(kind, MaybeKind):
                    kind = kind.inner
                elif not (isinstance(value, NameRef) and value.name in self.maybe):
                    raise AlankarError(
                        f"'{expr.line.text_at(value.span)}' is never nothing, so it needs no 'or ... if nothing'.",
                        at=expr.line, fix="Use it as it is.", span=expr.span)
                other = self.kind_of(default)
                if other == kind or widens(kind, other):
                    expr.kind = kind
                elif widens(other, kind):
                    expr.kind = other
                else:
                    raise AlankarError(
                        f"The value to use when it is nothing must be the same kind: {a(kind)}, not {a(other)}.",
                        at=expr.line, why="Whichever is used is kept or shown the same way.",
                        fix=f"Give {a(kind)} after 'or'.", span=default.span)
            case OptionLiteral(variant=variant, option=option):
                record = self._option(expr)
                if record.fields:
                    raise AlankarError(
                        f"{An(option)} needs its {' and '.join(f for f, _ in record.fields)}.", at=expr.line,
                        why=f"'{an(option)}' on its own only works for a kind with no fields.",
                        fix=f"Give it its fields: '{an(option)} with {record.fields[0][0]} ...'.", span=expr.span)
                expr.kind = record
            case SentenceRef(name=name):
                teach = self._overloads(name, Call(expr.line, name, None, span=expr.span))[0]
                if teach.param is None:
                    raise AlankarError(f"'{name}' takes no value, so it can't be applied to one.", at=expr.line,
                                       fix=f"Use it on its own line: '{name}'.", span=expr.span)
                expr.kind = SentenceKind(name)
            case NothingLiteral():
                if not may_be_nothing:
                    raise AlankarError(
                        "'nothing' can't be used here.", at=expr.line,
                        why="'nothing' means there is no value, so there is nothing to work with.",
                        fix="Use 'nothing' to give a name no value ('middle_name is nothing'), or to check one "
                            "('if middle_name is nothing:').", span=expr.span,
                    )
                expr.kind = Kind.NOTHING
            case TextLiteral():
                expr.kind = Kind.TEXT
            case NumberLiteral(value=float()):
                expr.kind = Kind.DECIMAL
            case NumberLiteral(value=int() as number):
                # a bigger number written out is a huge whole number, with as many digits as it needs
                expr.kind = Kind.WHOLE if WHOLE_MIN <= number <= WHOLE_MAX else Kind.HUGE
            case AsHuge(operand=operand):
                if self._number(operand, "as a huge number") not in (Kind.WHOLE, Kind.HUGE):
                    raise AlankarError("Only a whole number can be made a huge number.", at=expr.line,
                                       fix="Use a whole number, or 'the whole part of' a decimal.", span=operand.span)
                expr.kind = Kind.HUGE
            case WholePart(operand=BinaryOp(op="divide", left=left, right=right) as division) if self._is_huge(left) \
                    or self._is_huge(right):
                self._huge_division(left, right, division)
                division.kind = expr.kind = Kind.HUGE
            case NameRef(name=name):
                if name not in self.names and name in self.controls:
                    raise self._not_a_value(expr)  # (a button's name: its text is button's text)
                if name not in self.names:
                    raise self._unknown_name(expr)
                if name not in self.given:
                    raise self._maybe_no_value(expr)
                if name in self.maybe and name not in self.something and not may_be_nothing:
                    raise self._maybe_nothing(expr)
                expr.kind = self.narrowed.get(name, self.names[name].kind)
            case Negate(operand=operand) if self._is_algebra(operand):
                from ..bridges.science.pillar import EXPRESSION
                expr.kind = EXPRESSION
            case Negate(operand=operand) if self._is_complex(operand):
                expr.kind = Kind.COMPLEX
            case Negate(operand=operand):
                expr.kind = self._number(operand, "minus")
            case Imaginary():
                expr.kind = Kind.COMPLEX
            case MatrixLiteral(rows=rows):
                kinds = [self._number(item, "a matrix of") for row in rows for item in row]
                for row in rows[1:]:
                    if len(row) != len(rows[0]):
                        raise AlankarError(
                            f"Every row of a matrix must have the same length, but one has {len(rows[0])} numbers and "
                            f"another {len(row)}.", at=expr.line, why="A matrix is a grid.",
                            fix="Give every row the same number of numbers.", span=expr.span)
                number = Kind.DECIMAL if Kind.DECIMAL in kinds else Kind.WHOLE
                if number is Kind.DECIMAL and self.exact:
                    raise AlankarError("A matrix of decimals can't be used with exact decimals yet.", at=expr.line,
                                       fix="Use whole numbers in the matrix, or leave out 'use exact decimals'.",
                                       span=expr.span)
                expr.kind = MatrixKind(ListKind(number))
            case ComplexPart(operand=operand, imaginary=imaginary):
                if self.kind_of(operand) is not Kind.COMPLEX:
                    self._number(operand, "the imaginary part of" if imaginary else "the real part of")
                expr.kind = Kind.DECIMAL
            case YesNoLiteral():
                expr.kind = Kind.YES_NO
            case WholePart(operand=operand):
                given = self._number(operand, "the whole part of")
                expr.kind = Kind.HUGE if given is Kind.HUGE else Kind.WHOLE  # (a huge number is whole already)
            case Choose(when_yes=when_yes, condition=condition, when_no=when_no):
                self._yes_no(condition, "if")
                # As with 'if': '"none" if middle is nothing, otherwise middle' knows middle has a value after
                # 'otherwise' (and 'middle if middle is not nothing, otherwise ...' before it).
                when_yes_has, when_no_has = _checked_for_nothing(condition)
                before = self.something
                try:
                    self.something = before | when_yes_has
                    first = self.kind_of(when_yes)
                    self.something = before | when_no_has
                    second = self.kind_of(when_no)
                finally:
                    self.something = before
                if first == second or widens(first, second):
                    expr.kind = first
                elif widens(second, first):
                    expr.kind = second
                else:
                    raise AlankarError(
                        f"The two choices are different kinds: {a(first)} and {a(second)}.", at=expr.line,
                        why="Whichever is chosen is stored or shown the same way, so both must be the same kind.",
                        fix="Make both choices text, or both numbers.", span=expr.span)
            case TextChange(text=text, op=op):
                self._text(text, {"upper": "in capitals", "lower": "in small letters",
                                  "trim": "without the spaces around it"}[op])
                expr.kind = Kind.TEXT
            case Replace(text=text, old=old, new=new):
                for part in (text, old, new):
                    self._text(part, "replaced by")
                expr.kind = Kind.TEXT
            case DecimalPlaces(number=number, places=places):
                self._number(number, "decimal places")
                if self._number(places, "decimal places") is not Kind.WHOLE:
                    raise AlankarError("The number of decimal places must be a whole number.", at=expr.line,
                                       fix="For example 'with 2 decimal places'.", span=places.span)
                if isinstance(places, Negate) or (isinstance(places, NumberLiteral) and places.value < 0):
                    raise AlankarError("The number of decimal places can't be negative.", at=expr.line,
                                       fix="Use 0 or more, for example 'with 2 decimal places'.", span=places.span)
                expr.kind = Kind.TEXT
            case Split(text=text, separator=separator):
                self._text(text, "split")
                self._text(separator, "split ... by")
                expr.kind = ListKind(Kind.TEXT)
            case RandomWhole(low=low, high=high):
                for end in (low, high):
                    self.kind_of(end)
                    self._needs_whole(end, expr.line, "a random whole number")
                    if self._number(end, "a random whole number") is not Kind.WHOLE and not (
                            isinstance(end, NameRef) and end.name in self.number_answers):
                        raise AlankarError("A random whole number is picked between whole numbers.", at=expr.line,
                                           fix="Use whole numbers, for example 'from 1 to 6'.", span=end.span)
                expr.kind = Kind.WHOLE
            case RandomItem(items=items):
                kind = self.kind_of(items)
                if not isinstance(kind, ListKind) or kind.item is Kind.NOTHING:
                    raise AlankarError(f"'{expr.line.text_at(items.span)}' has no items to pick from.",
                                       at=expr.line, fix="Use a list here.", span=items.span)
                expr.kind = kind.item
            case NumberIn(text=text):
                self._text(text, "the number in")
                expr.kind = Kind.DECIMAL
            case ChoiceLiteral(choice=choice, option=option):
                if choice not in self.choices:
                    raise AlankarError(f"'{option}' is used before '{choice} is one of ...' says what it is.",
                                       at=expr.line, fix=f"Move the '{choice} is one of ...' line above this one.",
                                       span=expr.span)
                expr.kind = self.choices[choice]
            case RecordLiteral():
                expr.kind = self._record(expr)
            case FieldRef() if (shown := self._control_field(expr)) is not None:
                expr.kind = shown  # display's text, basket's choice
            case FieldRef() if (found := self._web_field(expr)) is not None:  # the form's guest, request's path
                expr.kind = found
            case FieldRef(record=record) if self._chained(record) == JSON:  # data's daily (a JSON object's field)
                expr.kind = JSON
            case FieldRef(record=record, field=field) if isinstance(self._chained(record), MaybeKind):
                inner = record.kind.inner
                looked_at = FieldRef(expr.line, NameRef(expr.line, " inner", span=record.span), field,
                                     expr.field_span, span=expr.span)
                self.names[" inner"] = NameInfo(" inner", inner, expr.line.number)  # the record, when there is one
                self.given.add(" inner")
                try:
                    self._chaining += 1
                    found = self.kind_of(looked_at)
                finally:
                    self._chaining -= 1
                    del self.names[" inner"]
                    self.given.discard(" inner")
                expr.kind = found if isinstance(found, MaybeKind) else MaybeKind(found)
            case FieldRef(record=record, field=field) if isinstance(self._chained(record), VariantKind):
                kind = record.kind
                found = {o.field(field) for o in kind.options}
                if len(found) != 1 or None in found:
                    having = [o.type_name for o in kind.options if o.field(field) is not None]
                    lacking = [o.type_name for o in kind.options if o.field(field) is None]
                    written = expr.line.text_at(record.span)
                    raise AlankarError(
                        f"'{written}' is {a(kind)}, which might be {a(RecordKind(lacking[0], ()))}"
                        + (f" (only {a(RecordKind(having[0], ()))} has a {field})." if having else
                           f", and no kind of {kind} has a {field}."),
                        at=expr.line, why=f"{An(str(kind))} is one of: {', '.join(o.type_name for o in kind.options)}.",
                        fix=f"Check which it is first: 'depending on {written}:' with "
                            f"'when it is {a(RecordKind(having[0] if having else kind.options[0].type_name, ()))}:', "
                            f"and use its {field} there.", span=expr.span)
                expr.kind = found.pop()[1]
            case FieldRef(record=record, field=field):
                kind = self.kind_of(record)
                if not isinstance(kind, RecordKind):
                    raise AlankarError(
                        f"'{expr.line.text_at(record.span)}' has no '{field}': it is {a(kind)}, not a record.",
                        at=expr.line, why="Only a record, such as 'a person with name \"Asha\" and age 20', has fields.",
                        fix="Check the name before the 's.", span=expr.span,
                    )
                found = kind.field(field)
                if found is None:
                    raise self._no_field(kind, field, expr.line, expr.field_span)
                expr.kind = found[1]
            case TableLiteral(entries=[]):
                expr.kind = TableKind(Kind.NOTHING, Kind.NOTHING)
            case TableLiteral(entries=entries):
                key_kinds = [self.kind_of(k) for k, _ in entries]
                value_kinds = [self.kind_of(v) for _, v in entries]
                kinds = []
                for which, found, values in (("key", key_kinds, [k for k, _ in entries]),
                                             ("value", value_kinds, [v for _, v in entries])):
                    fullest = next((k for k in found if all(o == k or _empty_fits(k, o) for o in found)), None)
                    if fullest is not None and any(k != fullest for k in found):  # an empty list among lists
                        for value, kind in zip(values, found):
                            if kind != fullest:
                                value.kind = fullest
                        found = [fullest] * len(found)
                    for value, kind in zip(values, found):
                        if not (kind == found[0] or {kind, found[0]} <= MIXABLE) or kind is Kind.NOTHING:
                            raise AlankarError(
                                f"Every {which} of a table must have the same kind, but "
                                f"'{expr.line.text_at(value.span)}' is {a(kind)} and "
                                f"'{expr.line.text_at(values[0].span)}' is {a(found[0])}.", at=expr.line,
                                why="A table holds keys of one kind and values of one kind.",
                                fix=f"Make all the {which}s the same kind.", span=value.span)
                    kinds.append(Kind.DECIMAL if Kind.DECIMAL in found else found[0])
                expr.kind = TableKind(kinds[0], kinds[1])
            case Lookup(table=table, key=key):
                kind = self.kind_of(table)
                if not isinstance(kind, TableKind):
                    raise AlankarError(
                        f"'{expr.line.text_at(table.span)}' isn't a table, so it has nothing 'for' a key.",
                        at=expr.line, why=f"It is {a(kind)}. 'for' looks a value up in a table, like "
                                          "'prices for \"pen\"'.", fix="Use a table here.", span=table.span)
                key_kind = self.kind_of(key)
                if not (key_kind == kind.key or {key_kind, kind.key} <= MIXABLE):
                    raise AlankarError(
                        f"The keys of '{expr.line.text_at(table.span)}' are {_PLURAL_OF(kind.key)}, so there is "
                        f"nothing for {a(key_kind)}.", at=expr.line, fix="Look up a key of the right kind.",
                        span=key.span)
                expr.kind = kind.value
            case KeysOf(table=table, values=values):
                kind = self.kind_of(table)
                if not isinstance(kind, TableKind):
                    raise AlankarError(f"'{expr.line.text_at(table.span)}' isn't a table: it is {a(kind)}.",
                                       at=expr.line, fix="Use a table here.", span=table.span)
                expr.kind = kind.values if values else kind.keys
            case SetLiteral(items=[]):
                expr.kind = ListKind(Kind.NOTHING, True)
            case SetLiteral(items=items):
                as_list = ListLiteral(expr.line, items, span=expr.span)
                expr.kind = ListKind(self.kind_of(as_list).item, True)
            case ListLiteral(items=[]):
                expr.kind = ListKind(Kind.NOTHING)
            case ChannelLiteral():
                expr.kind = ChannelKind(Kind.NOTHING)
            case BuildingFor():
                expr.kind = Kind.YES_NO
            case BoardPin() | PinReading() | FreeMemory():
                expr.kind = self._board_expr(expr)
            case GameValue():
                expr.kind = self._game_expr(expr)
            case ColourWords():
                expr.kind = Kind.TEXT  # (sky blue: a colour's name)
            case PinIsOn(pin=pin, line=line):
                self._pin(pin, line)
                expr.kind = Kind.YES_NO
            case CCall(function=function, line=line):
                kind = self._c_call(expr)
                if kind is None:
                    raise AlankarError(f"The C function '{function.name}' gives nothing back, so it can't be used as "
                                       f"a value.", at=line, fix=f"Use it on its own line.", span=expr.span)
                expr.kind = kind
            case NextMessage(channel=channel, line=line):
                kind = self.kind_of(channel)
                if not isinstance(kind, ChannelKind):
                    raise AlankarError(
                        f"'{line.text_at(channel.span)}' isn't a channel, so it has no messages.", at=line,
                        why=f"It is {a(kind)}.",
                        fix="Take messages from a channel ('results is a channel', then 'send 5 to results').",
                        span=channel.span)
                expr.kind = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
            case ListLiteral(items=items):
                kinds = [self._not_a_sentence(item, self.kind_of(item), "kept in a list") for item in items]
                common = kinds[0]
                for kind in kinds[1:]:
                    common = self._common(common, kind) if common is not None else None
                if isinstance(common, VariantKind) or (isinstance(common, ListKind) and common not in kinds):
                    kinds = [common] * len(kinds)  # circles and squares: a list of shapes
                fullest = next((k for k in kinds if all(o == k or _empty_fits(k, o) for o in kinds)), None)
                if fullest is not None and any(k != fullest for k in kinds):
                    for item, kind in zip(items, kinds):  # an empty list among lists of numbers: one of them
                        if kind != fullest:
                            item.kind = fullest
                    kinds = [fullest] * len(kinds)
                for item, kind in zip(items, kinds):
                    if kind is Kind.NOTHING or not (kind == kinds[0] or {kind, kinds[0]} <= MIXABLE):
                        raise AlankarError(
                            f"Every item of a list must have the same kind, but '{expr.line.text_at(item.span)}' "
                            f"is {a(kind)} and '{expr.line.text_at(items[0].span)}' is {a(kinds[0])}.",
                            at=expr.line, why="A list holds values of one kind, so 'for each' can treat them all alike.",
                            fix="Make all the items the same kind, for example all numbers or all text.",
                            span=item.span,
                        )
                expr.kind = ListKind(Kind.DECIMAL if Kind.DECIMAL in kinds else kinds[0])
            case Length(operand=operand):
                kind = self.kind_of(operand)
                if kind is not Kind.TEXT and kind != JSON and not isinstance(kind, (ListKind, TableKind)):
                    raise AlankarError(
                        f"'{expr.line.text_at(operand.span)}' has no length: it is {a(kind)}.", at=expr.line,
                        why="'the length of' counts the items of a list, or the letters of a text.",
                        fix="Use a list or a text here.", span=operand.span,
                    )
                expr.kind = Kind.WHOLE
            case AsJson(operand=operand):
                self.kind_of(operand)
                expr.kind = Kind.TEXT
            case CopyOf(operand=operand):
                kind = self.kind_of(operand)
                if isinstance(kind, (SentenceKind, ChannelKind)):
                    raise AlankarError(f"'{expr.line.text_at(operand.span)}' is {a(kind)}, which can't be copied.",
                                       at=expr.line, why="A copy is a value of its own: a list, a record, a table, text "
                                                         "or a number.", fix="Leave out 'a copy of'.", span=expr.span)
                expr.kind = kind
            case Take(which=which, items=items, field=field):
                root = items
                while isinstance(root, FieldRef):
                    root = root.record
                if not isinstance(root, NameRef):
                    raise AlankarError(f"'take' takes an item out of a list a name holds, so the list must have a name.",
                                       at=expr.line, why="The list is changed: it has one item fewer afterwards.",
                                       fix="Give the list a name first, then take from it.", span=items.span)
                if self._is_fixed(root.name):
                    raise self._fixed(root.name, expr.line, root.span)
                kind = self.kind_of(items)
                if not isinstance(kind, ListKind):
                    raise AlankarError(f"I can't take an item from '{expr.line.text_at(items.span)}': it is {a(kind)}.",
                                       at=expr.line, why="'take ... item from' takes an item out of a list.",
                                       fix="Use a list here.", span=items.span)
                item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
                if which in ("smallest", "largest"):
                    self.kind_of(Sort(expr.line, items, field, span=expr.span))  # the same rules as sorting
                expr.kind = item
            case Setting():
                expr.kind = MaybeKind(Kind.TEXT)
            case Matches(text=text, pattern=pattern, regular=regular, find_all=find_all):
                self._text(text, "matches")
                written = pattern
                if isinstance(pattern, NameRef) and pattern.name in self.constant_values:
                    written = self.constant_values[pattern.name]
                if not isinstance(written, TextLiteral):
                    self.kind_of(pattern)
                    raise AlankarError("The pattern must be written out in quotes.", at=expr.line,
                                       why="It is checked and turned into a fast table when the program is built.",
                                       fix='For example: matches the pattern "*@*.*".', span=pattern.span)
                pattern.kind = Kind.TEXT
                try:
                    expr.dfa = compile_pattern(written.value, regular)
                except PatternError as mistake:
                    raise AlankarError(str(mistake), at=expr.line,
                                       why=None if regular else "In a pattern, * is any text, ? any one letter and # "
                                                                "any one digit.",
                                       fix="Change the pattern.", span=pattern.span) from None
                expr.kind = ListKind(Kind.TEXT) if find_all else Kind.YES_NO
            case FolderFiles(path=path):
                self._text(path, "the folder")
                expr.kind = ListKind(Kind.TEXT)
            case PathExists(path=path, folder=folder):
                self._text(path, "the folder" if folder else "the file")
                expr.kind = Kind.YES_NO
            case TypedWords():
                expr.kind = ListKind(Kind.TEXT)
            case NextKey():
                expr.kind = Kind.TEXT
            case Bytes(operand=operand, to_text=False):
                self._text(operand, "the bytes of")
                expr.kind = ListKind(Kind.WHOLE)
            case Bytes(operand=operand, to_text=True):
                kind = self.kind_of(operand)
                if kind not in (ListKind(Kind.WHOLE), ListKind(Kind.NOTHING)):
                    raise AlankarError(f"'the text from the bytes' needs a list of whole numbers, but "
                                       f"'{expr.line.text_at(operand.span)}' is {a(kind)}.", at=expr.line,
                                       fix="Use a list of whole numbers from 0 to 255.", span=operand.span)
                expr.kind = Kind.TEXT
            case AiValue():
                from .ai import kind_of_value
                expr.kind = kind_of_value(self, expr)
            case ScienceValue():
                from .science import kind_of_value as science_kind
                expr.kind = science_kind(self, expr)
            case DesignValue():
                from .design import kind_of_value as design_kind
                expr.kind = design_kind(self, expr)
            case SystemValue():
                from .system import kind_of_value as system_kind
                expr.kind = system_kind(self, expr)
            case SecurityValue():
                from .security import kind_of_value as security_kind
                expr.kind = security_kind(self, expr)
            case RobotValue():
                from .robotics import kind_of_value as robot_kind
                expr.kind = robot_kind(self, expr)
            case SignalValue(op="part" | "health part") if _health_part(self, expr):
                pass  # the part of ecg from 10 to 20 seconds: the healthcare pillar's
            case AutoValue():
                from .automation import kind_of_value as auto_kind
                expr.kind = auto_kind(self, expr)  # the window titled "Order form"
            case TimeValue():
                from .scheduling import kind_of_value as time_kind
                expr.kind = time_kind(self, expr)  # the appointments in the calendar "work.ics"
            case DocumentValue():
                from .documents import kind_of_value as document_kind
                expr.kind = document_kind(self, expr)  # a new document, the text of the PDF "report.pdf"
            case SpeechValue():
                from .speech import kind_of_value as speech_kind
                expr.kind = speech_kind(self, expr)  # the words in clip, note translated into Hindi
            case VisionValue():
                from .vision import kind_of_value as vision_kind
                expr.kind = vision_kind(self, expr)  # a picture from "photo.jpg", the faces in photo
            case HealthValue():
                from .healthcare import kind_of_value as health_kind
                expr.kind = health_kind(self, expr)  # a heart signal from "100.hea", the beats in ecg
            case CloudValue():
                from .cloud import kind_of_value as cloud_kind
                expr.kind = cloud_kind(self, expr)  # a cloud copy of "notes.txt", the result of counter on f
            case MapValue():
                from .maps import kind_of_value as map_kind
                expr.kind = map_kind(self, expr)  # the place "Paris", the route from a to b
            case JsonValue():
                from .json_reading import kind_of_value as json_kind
                expr.kind = json_kind(self, expr)  # the JSON in page, data as a list of numbers, data is null
            case MusicValue():
                from .music import kind_of_value as music_kind
                expr.kind = music_kind(self, expr)  # a note "A4" for 2 beats, the pitch of clip
            case SignalValue():
                from .signals import kind_of_value as signal_kind
                expr.kind = signal_kind(self, expr)
            case InBase(number=number, base=base):
                if self._number(number, "in hexadecimal") is not Kind.WHOLE:
                    raise AlankarError("Only a whole number can be written in another base.", at=expr.line,
                                       fix="Use a whole number, or 'the whole part of' a decimal.", span=number.span)
                expr.kind = Kind.TEXT
            case KindOf(operand=operand):
                self.kind_of(operand, may_be_nothing=True)
                expr.kind = Kind.TEXT
            case FieldsOf(operand=operand):
                kind = self.kind_of(operand)
                if not isinstance(kind, RecordKind) and kind != JSON:  # (a JSON object's: its fields' names)
                    raise AlankarError(f"'{expr.line.text_at(operand.span)}' has no fields: it is {a(kind)}, not a record.",
                                       at=expr.line, why="Only a record, such as 'a person with name \"Asha\"', has fields.",
                                       fix="Use a record here.", span=operand.span)
                expr.kind = ListKind(Kind.TEXT)
            case DateLiteral():
                expr.kind = Kind.DATE
            case DateNow(what=what):
                expr.kind = Kind.DATE if what == "today" else Kind.TEXT
            case DatePart(part=part, date=date):
                self._date(date, "the " + part + " of")
                expr.kind = Kind.TEXT if part in ("weekday", "month") else Kind.WHOLE
            case Days(count=count):
                if self._number(count, "days") is not Kind.WHOLE:
                    raise AlankarError("Days are counted in whole numbers.", at=expr.line,
                                       fix="Use a whole number of days.", span=count.span)
                expr.kind = Kind.WHOLE
            case DaysBetween(first=first, last=last):
                self._date(first, "the number of days from")
                self._date(last, "the number of days from")
                expr.kind = Kind.WHOLE
            case BinaryOp(op=op) if op in ("plus", "minus", "times", "join", "divide") and (
                    self._is_sound(expr.left) or self._is_sound(expr.right)):
                from .signals import arithmetic as sound_arithmetic
                sound_arithmetic(self, expr)  # a plus b, a joined with b, a times 0.5
            case BinaryOp(op=op) if op in ("plus", "minus") and (self._is_shape(expr.left) or
                                                                 self._is_shape(expr.right)):
                from .design import arithmetic as shape_arithmetic
                shape_arithmetic(self, expr)  # plate plus post, plate minus peg
            case BinaryOp(op=op) if op in ("plus", "minus", "times", "divide", "power") and (
                    self._is_algebra(expr.left) or self._is_algebra(expr.right)):
                from .science import arithmetic
                arithmetic(self, expr)  # x squared plus 1: algebra
            case BinaryOp(op=op, left=left, right=right) if op in ("plus", "minus") and self._is_date(left):
                if not isinstance(right, Days):
                    raise AlankarError(
                        f"To move a date, say how many days: '{expr.line.text_at(left.span)} {op} 3 days'.",
                        at=expr.line, why="A date changes by days or weeks.",
                        fix="Add 'days' or 'weeks' after the number. For the days between two dates, write 'the "
                            "number of days from a to b'.", span=right.span)
                self.kind_of(right)
                expr.kind = Kind.DATE
            case MathsFunction(operand=operand) if self._is_algebra(operand):
                from .science import maths_function
                maths_function(self, expr)
            case MathsFunction(name=name, operand=operand) if name in ("sqrt", "abs") and (
                    self._is_complex(operand) or (name == "sqrt" and _written_negative(operand))):
                self.kind_of(operand)  # the square root of minus 1 is i
                expr.kind = Kind.COMPLEX if name == "sqrt" else Kind.DECIMAL
            case MathsFunction(name=name, operand=operand):
                self._number(operand, {"sqrt": "the square root of", "abs": "the absolute value of"}.get(name, "the " + name))
                expr.kind = self.kind_of(operand) if name == "abs" else Kind.DECIMAL
            case Round(operand=operand, how=how, places=places):
                given = self._number(operand, "rounded")
                if places is not None and self._number(places, "decimal places") is not Kind.WHOLE:
                    raise AlankarError("The number of decimal places must be a whole number.", at=expr.line,
                                       fix="For example 'rounded to 2 decimal places'.", span=places.span)
                expr.kind = (Kind.DECIMAL if how == "places" else Kind.HUGE if given is Kind.HUGE else Kind.WHOLE)
            case CountEach(items=items):
                kind = self.kind_of(items)
                if not isinstance(kind, ListKind):
                    raise AlankarError(f"'count each' goes through a list, but '{expr.line.text_at(items.span)}' is "
                                       f"{a(kind)}.", at=expr.line, fix="Use a list after 'in'.", span=items.span)
                if isinstance(kind.item, (ListKind, RecordKind, TableKind)):
                    raise AlankarError(f"'count each' counts simple values, but these items are {_PLURAL_OF(kind.item)}.",
                                       at=expr.line, fix="Count a list of words, numbers or choices.", span=items.span)
                expr.kind = TableKind(Kind.WHOLE if kind.item is Kind.NOTHING else kind.item, Kind.WHOLE)
            case ListTotal(items=items, average=average, line=line):
                kind = self.kind_of(items)
                word = "the average of" if average else "the sum of"
                if not (isinstance(kind, ListKind) and kind.item in (Kind.WHOLE, Kind.DECIMAL, Kind.HUGE,
                                                                     Kind.NOTHING)):
                    raise AlankarError(f"'{word}' adds up a list of numbers, but '{line.text_at(items.span)}' is "
                                       f"{a(kind)}.", at=line, fix="Use a list of numbers, for example "
                                                                    f"'{word} scores'.", span=items.span)
                item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
                expr.kind = Kind.DECIMAL if average else item
            case BuildList(each=each, name=name, source=source, together=True) if any(
                    isinstance(node, Take) for node in _every_node(each)):
                raise AlankarError("Nothing can be taken from a list while the items are worked out at the same "
                                   "time.", at=expr.line, why="Which item gets taken first would be down to chance.",
                                   fix="Take the items before, or leave out 'at the same time'.", span=expr.span)
            case BuildList(each=each, name=name, source=source):
                kind = self.kind_of(source)
                if not isinstance(kind, (ListKind, TableKind)):
                    raise AlankarError(f"'for each' goes through a list, but '{expr.line.text_at(source.span)}' is "
                                       f"{a(kind)}.", at=expr.line, fix="Use a list after 'in'.", span=source.span)
                item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
                self.give(name, item, expr.line, expr.span)
                self.something.add(name)
                expr.kind = ListKind(self.kind_of(each))
            case Every(name=name, source=source, condition=condition):
                if source is None:
                    hidden = remembered_name(name)
                    if hidden not in self.remembered and hidden in self._remembered_kinds and (
                            self.keeps_records or self.web_handler is not None):
                        self.remembered[hidden] = self._remembered_kinds[hidden]  # (remembered further on)
                        self._remembered_borrowed.add(hidden)
                    if hidden not in self.remembered:
                        self._remembered_wanted.add(hidden)
                        raise AlankarError(f"No {name} is remembered (yet).", at=expr.line,
                                           why=f"'every {name}' without 'in' means every {name} kept with 'remember'.",
                                           fix=f"Remember some first ('remember a {name} with ...'), or say which list: "
                                               f"'every {name} in ...'.", span=expr.span)
                    kind = self.remembered[hidden]
                else:
                    kind = self.kind_of(source)
                    if not isinstance(kind, ListKind):
                        raise AlankarError(f"'every' goes through a list, but '{expr.line.text_at(source.span)}' is "
                                           f"{a(kind)}.", at=expr.line, fix="Use a list after 'in'.", span=source.span)
                item = Kind.WHOLE if kind.item is Kind.NOTHING else kind.item
                self.give(name, item, expr.line, expr.span)
                self.something.add(name)
                if condition is not None:
                    self._whose_fields(condition, name, item)
                    self._yes_no(condition, "that" if not isinstance(item, RecordKind) else "whose")
                expr.kind = ListKind(item)
            case Sort(items=items, field=field):
                kind = self.kind_of(items)
                if not isinstance(kind, ListKind):
                    raise AlankarError(f"Only a list can be sorted, but '{expr.line.text_at(items.span)}' is {a(kind)}.",
                                       at=expr.line, fix="Sort a list.", span=items.span)
                by = kind.item
                if field is not None:
                    if not isinstance(by, RecordKind):
                        raise AlankarError(f"'sorted by {field}' sorts records by a field, but these items are "
                                           f"{_PLURAL_OF(by)}.", at=expr.line,
                                           fix="Use 'sorted from smallest to largest' for these.", span=expr.span)
                    found = by.field(field)
                    if found is None:
                        raise self._no_field(by, field, expr.line, expr.span)
                    by = found[1]
                if not (by in NUMBERS or by in (Kind.TEXT, Kind.DATE, Kind.NOTHING)):
                    raise AlankarError(f"I can't put {_PLURAL_OF(by)} in order.", at=expr.line,
                                       why="Sorting puts numbers from smallest to largest, dates from earliest to latest, and text in alphabetical order.",
                                       fix="Sort numbers or text (for records, say which field: 'sorted by name').",
                                       span=expr.span)
                expr.kind = ListKind(kind.item)
            case Position(item=item, items=items):
                compare = Compare(expr.line, "in", item, items, "is in", span=expr.span)
                self._compare(compare)
                expr.kind = Kind.WHOLE
            case Slice(first=first, last=last, items=items):
                for edge in (first, last):
                    self._number(edge, "items ... to ... of")
                    self._needs_whole(edge, expr.line, "an item's position")
                kind = self.kind_of(items)
                if kind is Kind.TEXT:  # some letters of a text
                    expr.kind = Kind.TEXT
                    return expr.kind
                if not isinstance(kind, ListKind):
                    raise AlankarError(f"'{expr.line.text_at(items.span)}' has no items to take: it is {a(kind)}.",
                                       at=expr.line, why="'items 2 to 3 of scores' takes some items of a list.",
                                       fix="Use a list here.", span=items.span)
                expr.kind = ListKind(kind.item)
            case Item(position=position, items=items):
                self._number(position, "item")
                self._needs_whole(position, expr.line, "an item's position")
                self._item_then_fields(expr)
                items = expr.items
                kind = self.kind_of(items)
                if kind == JSON:  # item 2 of data (a JSON list's)
                    expr.kind = JSON
                    return expr.kind
                if kind is Kind.TEXT and not expr.then:  # one letter of a text, as text
                    expr.kind = Kind.TEXT
                    return expr.kind
                if not isinstance(kind, ListKind) or kind.item is Kind.NOTHING:
                    raise AlankarError(
                        f"'{expr.line.text_at(items.span)}' has no items to take: it is "
                        f"{a(kind) if not isinstance(kind, ListKind) else 'always empty'}.", at=expr.line,
                        why="'item 2 of scores' takes one item from a list.",
                        fix="Use a list here.", span=items.span,
                    )
                expr.kind = kind.item
                for field_name in expr.then:  # item 2 of planets's x
                    if not isinstance(expr.kind, RecordKind) or expr.kind.field(field_name) is None:
                        raise self._no_field(expr.kind, field_name, expr.line, expr.span) if isinstance(
                            expr.kind, RecordKind) else AlankarError(
                            f"The items of '{expr.line.text_at(items.span)}' have no '{field_name}'.", at=expr.line,
                            why=f"Each is {a(expr.kind)}, not a record.", fix="Check the field's name.",
                            span=expr.span)
                    expr.kind = expr.kind.field(field_name)[1]
            case Not(operand=operand):
                self._yes_no(operand, "not")
                expr.kind = Kind.YES_NO
            case Logic(op=op, left=left, right=right):
                self._yes_no(left, op)
                self._yes_no(right, op, beside=left)
                expr.kind = Kind.YES_NO
            case Compare():
                self._compare(expr)
                expr.kind = Kind.YES_NO
            case BinaryOp(op="join", left=left, right=right):
                self._not_a_sentence(left, self.kind_of(left, may_be_nothing=True), "joined with text")
                self._not_a_sentence(right, self.kind_of(right, may_be_nothing=True), "joined with text")
                expr.kind = Kind.TEXT
            case BinaryOp(op=op, left=left, right=right, word=word) if op in ("plus", "minus", "times") and (
                    self._is_matrix(left) or self._is_matrix(right)):
                kinds = [self.kind_of(side) for side in (left, right)]
                for side, kind in zip((left, right), kinds):
                    if not isinstance(kind, MatrixKind):
                        if op != "times":
                            raise AlankarError(
                                f"A matrix can only be added to (or taken from) another matrix, but "
                                f"'{expr.line.text_at(side.span)}' is {a(kind)}.", at=expr.line,
                                fix="Use two matrices of the same size.", span=side.span)
                        self._number(side, word)
                numbers = [k.number if isinstance(k, MatrixKind) else k for k in kinds]
                expr.kind = MatrixKind(ListKind(Kind.DECIMAL if Kind.DECIMAL in numbers else Kind.WHOLE))
            case BinaryOp(op=op, left=left, right=right, word=word) if op in ("plus", "minus", "times", "divide") and (
                    self._is_complex(left) or self._is_complex(right)):
                for side in (left, right):
                    if self.kind_of(side) is not Kind.COMPLEX:
                        self._number(side, word)
                expr.kind = Kind.COMPLEX
            case BinaryOp(op="power", left=NumberLiteral(value=int() as base), right=NumberLiteral(value=int() as power)) \
                    if power >= 0 and power <= 100_000 and not WHOLE_MIN <= base ** min(power, 64) <= WHOLE_MAX:
                expr.left.kind = expr.right.kind = Kind.WHOLE  # 2 to the power of 100: worked out now, as it is huge
                expr.worked_out = base ** power
                expr.kind = Kind.HUGE
            case BinaryOp(op="plus" | "minus" | "times") if (known := _whole_written_out(expr)) is not None and not (
                    WHOLE_MIN <= known <= WHOLE_MAX):
                # 9223372036854775807 plus 1, written out: worked out now, exactly; too big for a whole number, it
                # is a huge one (as 2 to the power of 64 is), instead of wrapping round
                for side in (expr.left, expr.right):
                    self.kind_of(side)
                expr.worked_out = known
                expr.kind = Kind.HUGE
            case BinaryOp(op=op, left=left, right=right, word=word) if op in ("plus", "minus", "times", "power",
                                                                              "remainder") and (
                    self._is_huge(left) or self._is_huge(right)):
                kinds = [self._number(side, word) for side in (left, right)]
                self._answer_meets(left, kinds[1], expr)
                self._answer_meets(right, kinds[0], expr)
                if Kind.DECIMAL in kinds and op != "remainder":
                    expr.kind = Kind.DECIMAL  # a decimal makes the answer a decimal (the huge number is rounded)
                elif op == "power":
                    if kinds[1] is not Kind.WHOLE:
                        raise AlankarError("A huge number can only be raised to a whole-number power.", at=expr.line,
                                           fix="Use a whole number after 'to the power of'.", span=right.span)
                    expr.kind = Kind.HUGE
                elif op == "remainder":
                    self._huge_division(left, right, expr)
                    expr.kind = Kind.WHOLE  # less than the whole number divided by
                else:
                    expr.kind = Kind.HUGE
            case BinaryOp(op=op, left=left, right=right, word=word) if op.startswith(("bit_", "shift_")):
                for side in (left, right):
                    self.kind_of(side)
                    self._needs_whole(side, expr.line, f"'{word}'")
                    if self._number(side, word) is not Kind.WHOLE:
                        raise AlankarError(f"'{word}' works on whole numbers, but '{expr.line.text_at(side.span)}' is "
                                           f"{a(side.kind)}.", at=expr.line,
                                           why="It works on the bits a whole number is kept in.",
                                           fix="Use whole numbers here.", span=side.span)
                expr.kind = Kind.WHOLE
            case BinaryOp(op=op, left=left, right=right, word=word):
                kinds = self._number(left, word), self._number(right, word)
                if op == "remainder":
                    for side in (left, right):
                        self._needs_whole(side, expr.line, "a remainder")
                self._answer_meets(left, kinds[1], expr)
                self._answer_meets(right, kinds[0], expr)
                if op in ("divide", "remainder") and isinstance(right, NumberLiteral) and right.value == 0:
                    raise AlankarError(
                        "I can't divide by zero.",
                        at=expr.line, why="Nothing can be shared out into 0 parts.",
                        fix="Divide by a number other than 0.", span=right.span,
                    )
                if op == "divide":
                    expr.kind = Kind.DECIMAL
                elif op == "power" and isinstance(right, Negate) and kinds[1] is Kind.WHOLE and kinds[0] is Kind.WHOLE:
                    raise AlankarError(
                        "A whole number to a negative power isn't a whole number.", at=expr.line,
                        why=f"For example 2 to the power of minus 1 is 0.5.",
                        fix=f"Write the first number as a decimal, for example "
                            f"'{expr.line.text_at(left.span)}.0', if you want a decimal answer.",
                        span=expr.span,
                    )
                else:
                    expr.kind = Kind.WHOLE if kinds == (Kind.WHOLE, Kind.WHOLE) else Kind.DECIMAL
            case _:
                raise TypeError(f"Checker has no rule for {type(expr).__name__}")
        if isinstance(expr.kind, MaybeKind) and not may_be_nothing and not self._chaining:
            written = expr.line.text_at(expr.span)
            raise AlankarError(
                f"'{written}' might be nothing here.", at=expr.line,
                why="It is read from a field that can be nothing, and this needs a real value.",
                fix=f"Say what to use when it is nothing: '{written}, or ... if nothing'. Or give it a name and "
                    f"check that first ('if ... is not nothing:').", span=expr.span)
        return expr.kind

    def _widest(self, kind):
        """A kind of a variant as the variant itself (also inside lists)."""
        if isinstance(kind, RecordKind) and kind.variant in self.variants:
            return self.variants[kind.variant]
        if isinstance(kind, ListKind):
            return ListKind(self._widest(kind.item), kind.unique)
        return kind

    def _chained(self, record: Expr):
        """The kind of the record in 'record's field', which may be read through a field that can be nothing."""
        self._chaining += 1
        try:
            return self.kind_of(record)
        finally:
            self._chaining -= 1

    def _option(self, expr: OptionLiteral) -> RecordKind:
        if expr.variant not in self.variants:
            raise AlankarError(f"'{expr.option}' is used before 'a {expr.variant} is ...' says what it is.",
                               at=expr.line, fix=f"Move the 'a {expr.variant} is ...' line above this one.",
                               span=expr.span)
        return self.variants[expr.variant].option(expr.option)

    def _common(self, first, second):
        """The kind that holds both: two kinds of one variant -> the variant (also for lists of them)."""
        if first == second:
            return first
        if isinstance(first, ListKind) and isinstance(second, ListKind) and first.unique == second.unique:
            item = self._common(first.item, second.item)
            return ListKind(item, first.unique) if item is not None else None
        names = [k.variant if isinstance(k, RecordKind) else k.name if isinstance(k, VariantKind) else None
                 for k in (first, second)]
        if names[0] is not None and names[0] == names[1] and names[0] in self.variants:
            return self.variants[names[0]]
        return None

    def _not_a_sentence(self, expr: Expr, kind, what: str):
        if isinstance(kind, SentenceKind):
            raise AlankarError(f"'{expr.line.text_at(expr.span)}' is a sentence, which can't be {what}.",
                               at=expr.line, why="A sentence named as a value is for 'apply', or to give to another "
                                                 "sentence.",
                               fix=f"Use it, for example 'apply {kind.name} to 5'.", span=expr.span)
        return kind

    def _answer_meets(self, side: Expr, other, expr: Expr) -> None:
        """An asked-for number used with a huge number is huge (read with every digit), unless it was asked for
        as one kind outright. (Its kind comes from how the program uses it.)"""
        if not (isinstance(side, NameRef) and side.name in self._asked and side.name not in self.explicit_answers):
            return
        known = self.names.get(side.name)
        if known is None or known.kind not in (Kind.WHOLE, Kind.DECIMAL) or other is not Kind.HUGE:
            return
        said = expr.line.text_at(expr.span) if expr.span else expr.line.text
        self.answer_why[side.name] = f"used with a huge whole number on line {expr.line.number} ('{said}')"
        self._learn(self.huge_names, (self._current or "", side.name))

    def _needs_whole(self, expr: Expr, line, what: str) -> None:
        """An asked-for number the program needs whole (to count with, as an item's position, for a remainder) is
        a whole number: typing 2.5 asks again. Elsewhere a typed number may be a decimal."""
        if not (isinstance(expr, NameRef) and expr.name in self._asked and expr.name not in self.explicit_answers):
            return
        key = (self._current or "", expr.name)
        known = self.names.get(expr.name)
        if known is None or known.kind is not Kind.DECIMAL or key in self.whole_answers:
            return
        self.answer_why[expr.name] = f"needed as a whole number for {what} on line {line.number} ('{line.text}')"
        self._learn(self.whole_answers, key)

    def _number(self, expr: Expr, word: str) -> Kind:
        """The kind of a value that maths is done with: it must be a number."""
        kind = self.kind_of(expr)
        if kind in NUMBERS:
            return kind
        self._learn_number_answer(expr)  # an answer used for maths must be a number
        line = expr.line
        written = line.text_at(expr.span)
        fixes: list[Fix] = []
        if isinstance(expr, TextLiteral) and _looks_like_number(expr.value):
            fix = f"If you meant the number, remove the quotes: {expr.value.strip()}."
            fixes = [Fix("Remove the quotes", expr.value.strip())]
        elif isinstance(kind, ListKind):
            fix = "To work with every item, go through the list with 'for each', for example 'for each score in scores:'."
        elif kind is Kind.TEXT and isinstance(expr, NameRef) and self._current in self.instances and expr.name in [
                n for n, _ in self._inputs(self.instances[self._current].template)]:
            # (a taught sentence's input: the text came from where the sentence is used)
            fix = (f"'{written}' is what the sentence is given, and where it is used, it is given text. Give it a "
                   f"number there.")
        elif kind is Kind.TEXT and not isinstance(expr, TextLiteral):
            # (text read from a file, typed, or from a web page, that holds a number)
            fix = (f"Use a number here. If '{written}' holds a number written as text, turn it into a number with "
                   f"'the number in {written}'.")
            if word in ("plus", "add", "the sum of"):
                fix += " To put text together, use 'joined with', for example: show \"Hello, \" joined with name."
            fixes = [Fix(f"Use 'the number in {written}'", f"the number in {written}")]
        elif word in ("plus", "add", "the sum of"):
            fix = "To put text together, use 'joined with', for example: show \"Hello, \" joined with name."
        else:
            fix = "Use a number here."
        raise AlankarError(
            f"I can't do maths with {'text' if kind is Kind.TEXT else a(kind)}.",
            at=line, why=f"'{written}' is {a(kind)}, and '{word}' needs numbers.", fix=fix,
            span=expr.span, fixes=fixes,
        )

    def _is_matrix(self, expr: Expr) -> bool:
        try:
            return isinstance(self.kind_of(expr), MatrixKind)
        except AlankarError:
            return False

    def _is_huge(self, expr: Expr) -> bool:
        try:
            return self.kind_of(expr) is Kind.HUGE
        except AlankarError:
            return False

    def _huge_division(self, left: Expr, right: Expr, expr: Expr) -> None:
        """A huge number is divided by a whole number (dividing by a huge number isn't built yet)."""
        self._number(left, "divided by")
        if self._number(right, "divided by") is not Kind.WHOLE:
            raise AlankarError("A huge number can only be divided by a whole number, for now.", at=expr.line,
                               fix="Divide by a whole number.", span=right.span)
        if isinstance(right, NumberLiteral) and right.value == 0:
            raise AlankarError("I can't divide by zero.", at=expr.line, why="Nothing can be shared out into 0 parts.",
                               fix="Divide by a number other than 0.", span=right.span)

    def _is_sound(self, expr: Expr) -> bool:
        from .signals import is_sound
        return is_sound(self, expr)

    def _is_shape(self, expr: Expr) -> bool:
        from .design import is_shape
        return is_shape(self, expr)

    def _is_algebra(self, expr: Expr) -> bool:
        from .science import is_algebra
        return is_algebra(self, expr)

    def _is_complex(self, expr: Expr) -> bool:
        try:
            return self.kind_of(expr) is Kind.COMPLEX
        except AlankarError:
            return False

    def _is_date(self, expr: Expr) -> bool:
        try:
            return self.kind_of(expr) is Kind.DATE
        except AlankarError:
            return False

    def _date(self, expr: Expr, word: str) -> None:
        kind = self.kind_of(expr)
        if kind is not Kind.DATE:
            raise AlankarError(f"'{word}' needs a date, but '{expr.line.text_at(expr.span)}' is {a(kind)}.",
                               at=expr.line, fix="Use a date, such as 15 March 2024 or today.", span=expr.span)

    def _is_set(self, target: Expr) -> bool:
        try:
            kind = self.kind_of(target)
        except AlankarError:
            return False
        return isinstance(kind, ListKind) and kind.unique

    def _membership(self, expr: Compare, left, right) -> None:
        """'85 is in scores' (a list), '"cat" is in sentence' (text in text)."""
        if left is right is Kind.TEXT:
            return
        if isinstance(right, (ListKind, TableKind)):
            item = right.item
            if left == item or {left, item} <= MIXABLE or item is Kind.NOTHING:
                return
            raise AlankarError(
                f"'{expr.right.line.text_at(expr.right.span)}' is a {right}, so {a(left)} is never in it.",
                at=expr.line, why="'is in' looks for a value among a list's items, which all have one kind.",
                fix="Look for a value of the same kind as the items.", span=expr.span)
        raise AlankarError(
            f"'is in' looks in a list or a text, but '{expr.right.line.text_at(expr.right.span)}' is {a(right)}.",
            at=expr.line, why="It says whether a value is among a list's items, or a text is inside another.",
            fix="Use a list (or text) after 'is in'.", span=expr.right.span)

    def _depending(self, sentence: Depending) -> None:
        subject = sentence.subject
        kind = self.kind_of(subject)
        if isinstance(kind, RecordKind) and kind.variant in self.variants:
            kind = self.variants[kind.variant]  # known to be a dot here, but the cases are about any shape
        written = sentence.line.text_at(subject.span)
        covered: set = set()
        has_otherwise = False
        before = set(self.given)
        after: set | None = None
        for index, case in enumerate(sentence.body):
            if not isinstance(case, When):
                self._found.append(AlankarError(
                    "Only 'when it is ...:' cases and 'otherwise:' go inside 'depending on'.", at=case.line,
                    why="Each case gives the steps for some values.",
                    fix="Put these steps inside a 'when it is ...:' case."))
                continue
            if case.values is None:
                if index != len(sentence.body) - 1:
                    self._found.append(AlankarError(
                        "'otherwise:' must be the last case.", at=case.line,
                        why="It handles every value the cases above it don't, so cases after it could never run.",
                        fix="Move it to the end."))
                has_otherwise = True
            else:
                try:
                    for value in case.values:
                        if (isinstance(kind, ChoiceKind) and isinstance(value, NameRef)
                                and value.name not in self.names):  # 'when it is purple:', purple not a light
                            raise AlankarError(
                                f"'{value.name}' isn't one of the choices for {written}.", at=case.line,
                                why=f"{written} is {a(kind)}, which is one of: {', '.join(kind.options)}.",
                                fix=f"Use one of those, or add '{value.name}' to the choices.", span=value.span)
                        self._case_matches(case, subject, kind, value, "is")
                        if isinstance(value, (ChoiceLiteral, YesNoLiteral, OptionLiteral)):
                            covered.add(value.value if isinstance(value, YesNoLiteral) else value.option)
                    for low, high in case.ranges:
                        if kind not in NUMBERS and kind is not Kind.TEXT:
                            raise AlankarError(
                                f"'{written}' is {a(kind)}, which has no 'from ... to ...'.", at=case.line,
                                why="Ranges only work for numbers (and text, in alphabetical order).",
                                fix="List the values instead: 'when it is a or b:'.")
                        self._case_matches(case, subject, kind, low, "at least")
                        self._case_matches(case, subject, kind, high, "at most")
                except AlankarError as mistake:
                    self._found.append(mistake)
            self.given = set(before)
            narrowed = dict(self.narrowed)
            if (isinstance(subject, NameRef) and isinstance(kind, VariantKind) and case.values
                    and len(case.values) == 1 and isinstance(case.values[0], OptionLiteral)
                    and isinstance(case.values[0].kind, RecordKind)):
                self.narrowed[subject.name] = case.values[0].kind
            self.check_steps(case.body)
            self.narrowed = narrowed
            after = self.given if after is None else after & self.given
        if isinstance(kind, ChoiceKind):
            missing = [o for o in kind.options if o not in covered]
        elif isinstance(kind, VariantKind):
            missing = [a(o) for o in kind.options if o.type_name not in covered]
        elif kind is Kind.YES_NO:
            missing = [w for v, w in ((True, "yes"), (False, "no")) if v not in covered]
        else:
            missing = None  # numbers and text can't all be listed: cases that don't match do nothing
        complete = has_otherwise or missing == []
        sentence.complete = complete  # (every value has a case: see reachable.py)
        self.given = before | (after or set()) if complete and after is not None else before
        if missing and not has_otherwise:
            listed = " or ".join(missing) if len(missing) <= 2 else ", ".join(missing[:-1]) + " or " + missing[-1]
            cases = [f"'when it is {m}:'" for m in missing]
            add = " and ".join(cases) if len(cases) <= 2 else ", ".join(cases[:-1]) + " and " + cases[-1]
            raise AlankarError(
                f"These steps don't say what to do when {written} is {listed}.", at=sentence.line,
                fix=f"Add {add}, or an 'otherwise:'.",
            )

    def _case_matches(self, sentence, subject: Expr, kind, value: Expr, op: str) -> None:
        """A case's value must be comparable with the value 'depending on' looks at."""
        self._compare(Compare(sentence.line, op, subject, value, f"is {op}", span=value.span))

    def _record(self, expr: RecordLiteral) -> RecordKind:
        """The kind of a new record; every record of one type (every person) has the same fields."""
        values: dict[str, AnyKind] = {}
        nothing_given: set[str] = set()
        for name, value, span in expr.fields:
            if name in values:
                raise AlankarError(f"This {expr.type_name} is given '{name}' twice.", at=expr.line,
                                   why="Each field has one value.", fix=f"Remove one of the '{name}' parts.", span=span)
            if isinstance(value, NothingLiteral):  # 'home nothing': this field can be nothing
                value.kind = Kind.NOTHING
                if (expr.type_name, name) not in self.maybe_fields:
                    self._learn(self.maybe_fields, (expr.type_name, name))
                nothing_given.add(name)
                values[name] = MaybeKind(self.field_inner.get((expr.type_name, name), Kind.TEXT))
                continue
            kind = self._not_a_sentence(value, self.kind_of(value), "kept in a record")
            if (expr.type_name, name) in self.maybe_fields:
                kind = MaybeKind(kind)
            if isinstance(kind, RecordKind) and kind.type_name == expr.type_name:
                raise AlankarError(f"{An(expr.type_name)} can't hold another {expr.type_name}.", at=expr.line,
                                   why="It would never end.", fix="Use a different kind of record inside.", span=value.span)
            if (expr.type_name, name) in self.decimal_fields and kind is Kind.WHOLE:
                kind = Kind.DECIMAL
            learned = self.empty_fields.get((expr.type_name, name))
            if learned is not None and _empty_fits(learned, kind):  # an empty list, known to hold numbers
                value.kind = kind = learned
            values[name] = kind
        known = self.record_types.get(expr.type_name)
        if known is None:
            made = RecordKind(expr.type_name, tuple(values.items()))
            self.record_types[expr.type_name] = (made, expr.line.number)
            return made
        made, line = known
        if set(values) != {f for f, _ in made.fields}:
            have = " and ".join(f for f, _ in made.fields)
            raise AlankarError(
                f"Every {expr.type_name} must have the same fields.", at=expr.line,
                why=f"The {expr.type_name} on line {line} has {have}; this one has {' and '.join(values)}.",
                fix=f"Give this {expr.type_name} {have}.", span=expr.span,
            )
        for field, kind in made.fields:
            given = values[field]
            if given == kind or widens(kind, given) or (field in nothing_given and isinstance(kind, MaybeKind)):
                continue
            if (isinstance(kind, MaybeKind) and isinstance(given, MaybeKind) and field not in nothing_given
                    and (expr.type_name, field) not in self.field_inner):
                self.field_inner[(expr.type_name, field)] = given.inner  # the first home says what a home is
                raise _Learned
            if isinstance(given, VariantKind) and made.variant == given.name:
                raise AlankarError(f"{An(expr.type_name)} can't hold {an(given.name)}, because {an(expr.type_name)} is a "
                                   f"{given.name} itself.", at=expr.line, why="It would never end.",
                                   fix="Use a different kind of record inside.", span=expr.span)
            if widens(given, kind) and (expr.type_name, field) not in self.decimal_fields and not isinstance(
                    given, VariantKind):  # whole numbers in one person, a decimal in another: decimals for all
                # (learned once: learning it again read the program again forever)
                self._learn(self.decimal_fields, (expr.type_name, field))
            if made.variant is not None and (expr.type_name, field) not in self.option_fields:
                self.option_fields[(expr.type_name, field)] = given  # the first circle says what a radius is
                raise _Learned
            raise AlankarError(
                f"This {expr.type_name}'s '{field}' is {a(given)}, but it is {a(kind)} in the {expr.type_name} on "
                f"line {line}.", at=expr.line, why=f"A field keeps one kind in every {expr.type_name}.",
                fix=f"Give '{field}' {a(kind)} here too.", span=expr.span,
            )
        return made

    def _no_field(self, kind: RecordKind, field: str, line, span) -> AlankarError:
        names = [f for f, _ in kind.fields]
        close = difflib.get_close_matches(field, names, n=1, cutoff=0.6)
        return AlankarError(
            f"{An(kind.type_name)} has no '{field}'.", at=line,
            why=f"{An(kind.type_name)} has {' and '.join(names)}.",
            fix=f"Did you mean '{close[0]}'?" if close else f"Use one of: {', '.join(names)}.",
            fixes=[Fix(f"Change to '{close[0]}'", close[0])] if close else [], span=span,
        )

    def _set_field(self, sentence: Set) -> None:
        """'change student's age to 21': the field keeps its kind."""
        line, value = sentence.line, sentence.value
        record = NameRef(line, sentence.name, span=sentence.name_span)
        kind = self.kind_of(record)
        walked = [sentence.name]
        for field in sentence.path:
            if isinstance(kind, MaybeKind):
                raise AlankarError(
                    f"'{"'s ".join(walked)}' might be nothing, so it may have no '{field}' to change.", at=line,
                    why=f"It can be given nothing.", fix=f"Check first: 'if {"'s ".join(walked)} is not nothing:', "
                                                       f"or give it a whole new value.", span=sentence.name_span)
            walked.append(field)
            if not isinstance(kind, RecordKind):
                raise AlankarError(f"'{line.text_at(record.span)}' has no '{field}': it is {a(kind)}, not a record.",
                                   at=line, why="Only a record has fields.", fix="Check the name before the 's.",
                                   span=sentence.name_span)
            found = kind.field(field)
            if found is None:
                raise self._no_field(kind, field, line, sentence.name_span)
            owner, kind = kind, found[1]
        sentence.kind = self.names[sentence.name].kind
        if isinstance(value, NothingLiteral):
            value.kind = Kind.NOTHING
            if not isinstance(kind, MaybeKind):
                self._learn(self.maybe_fields, (owner.type_name, sentence.path[-1]))
            return
        given = self.kind_of(value)
        field_at = (owner.type_name, sentence.path[-1])
        if (isinstance(kind, MaybeKind) and field_at not in self.field_inner and kind.inner is Kind.TEXT
                and given is not Kind.TEXT):  # first given nothing: its kind was only a guess, now known
            self.field_inner[field_at] = given
            raise _Learned
        if given == kind or widens(kind, given):
            return
        if widens(given, kind):
            self._learn(self.decimal_fields, field_at)
        raise AlankarError(
            f"I can't give '{sentence.name}'s {' '.join(sentence.path)}' {a(given)}.", at=line,
            why=f"{An(owner.type_name)}'s {sentence.path[-1]} is {a(kind)}, in every {owner.type_name}.",
            fix=f"Give it {a(kind)}.", span=value.span,
        )

    def _text(self, expr: Expr, word: str) -> None:
        kind = self.kind_of(expr)
        if kind is not Kind.TEXT:
            written = expr.line.text_at(expr.span)
            fix = (f"To turn it into text first, write '\"\" joined with {written}'." if kind in NUMBERS
                   else "Use text here.")
            raise AlankarError(f"'{word}' works on text, but '{written}' is {a(kind)}.", at=expr.line,
                               fix=fix, span=expr.span)

    def _whose_fields(self, condition: Expr, name: str, item) -> None:
        """'every student whose marks are more than 80 and paid is yes': each part after the first names a field on
        its own. A name that is no field of the record, but is a name in the program, is that name ('... and ready
        is yes'); one that is both is refused, as nobody could tell which is meant."""
        match condition:
            case Logic(left=left, right=right):
                self._whose_fields(left, name, item)
                self._whose_fields(right, name, item)
                return
            case Not(operand=operand):
                self._whose_fields(operand, name, item)
                return
            case Compare():
                attribute = "left"
            case Matches():
                attribute = "text"
            case _:
                return
        subject = getattr(condition, attribute)
        if not (isinstance(subject, FieldRef) and subject.shorthand):
            return
        field = subject.field
        is_field = isinstance(item, RecordKind) and item.field(field) is not None
        if field in self.names and field != name:
            if is_field:
                raise AlankarError(
                    f"'{field}' here could be the {name}'s {field} or the name '{field}'.", at=condition.line,
                    why=f"After 'whose', a field can be named on its own, but this program also has a name called "
                        f"'{field}'.",
                    fix=f"Say which: '{name}'s {field}' for the field, or rename the other '{field}'.",
                    fixes=[Fix(f"Change to '{name}'s {field}'", f"{name}'s {field}")],
                    span=subject.span)
            setattr(condition, attribute, NameRef(subject.line, field, span=subject.span))

    def _yes_no(self, expr: Expr, word: str, beside: Expr | None = None) -> None:
        """A value used with and, or, not (or as a condition): it must be yes or no."""
        kind = self.kind_of(expr)
        if kind is Kind.YES_NO:
            return
        written = expr.line.text_at(expr.span)
        fixes: list[Fix] = []
        if isinstance(beside, Compare) and beside.op == "is":
            # 'x is 1 or 2' means 'x is 1 or x is 2'
            said = beside.line.text_at(beside.left.span)
            fix = f"Did you mean '{said} is {written}'? Each side of '{word}' must be a whole comparison."
            fixes = [Fix(f"Change to '{said} is {written}'", f"{said} is {written}")]
        else:
            fix = "Compare it with something, for example 'total is more than 10'."
        raise AlankarError(
            f"'{written}' is {a(kind)}, not yes or no.", at=expr.line,
            why=f"'{word}' works on yes-or-no values, such as 'age is at least 18'.", fix=fix,
            span=expr.span, fixes=fixes,
        )

    def _compare(self, expr: Compare) -> None:
        if expr.op not in ("ends with", "starts with") and (self._is_algebra(expr.left) or self._is_algebra(expr.right)):
            from .science import compare
            compare(self, expr)  # f is x squared plus 1
            return
        if expr.op in ("ends with", "starts with"):
            self._text(expr.left, expr.op)
            self._text(expr.right, expr.op)
            return
        if isinstance(expr.right, OptionLiteral):  # thing is a circle: which kind of shape it is
            option = self._option(expr.right)
            expr.right.kind = option
            left = self.kind_of(expr.left)
            if expr.op not in ("is", "is not") or not (
                    (isinstance(left, VariantKind) and left.name == option.variant)
                    or (isinstance(left, RecordKind) and left.variant == option.variant)):
                raise AlankarError(
                    f"'{expr.left.line.text_at(expr.left.span)}' is {a(left)}, so it is never {a(option)}.",
                    at=expr.line, why=f"'is {a(option)}' asks which kind of {option.variant} a value is.",
                    fix=f"Ask it of {a(RecordKind(option.variant, ()))}.", span=expr.span)
            return
        if isinstance(expr.left, NothingLiteral) or isinstance(expr.right, NothingLiteral):
            self.kind_of(expr.left, may_be_nothing=True)
            self.kind_of(expr.right, may_be_nothing=True)
            if expr.op not in ("is", "is not"):
                raise AlankarError(
                    f"I can't tell whether something '{expr.word}' nothing.", at=expr.line,
                    why="nothing isn't a number, so it is only checked with 'is nothing' or 'is not nothing'.",
                    fix="Use 'is nothing' or 'is not nothing'.", span=expr.span,
                )
            return
        left, right = self.kind_of(expr.left), self.kind_of(expr.right)
        if expr.op in ("in", "not in"):
            self._membership(expr, left, right)
            return
        self._answer_meets(expr.left, right, expr)
        self._answer_meets(expr.right, left, expr)
        if left in NUMBERS and right in NUMBERS or left is right is Kind.TEXT or left is right is Kind.DATE:
            return
        if left is right is Kind.YES_NO and expr.op in ("is", "is not"):
            return
        if isinstance(left, (ListKind, RecordKind, TableKind)) and (
                left == right or widens(left, right) or widens(right, left)):
            if expr.op in ("is", "is not"):  # the same items in the same order (or the same fields)
                return
            raise AlankarError(
                f"I can't tell whether one {_plain_kind(left)} '{expr.word}' another.", at=expr.line,
                why=f"They have no order of their own, so they are only compared with 'is' and 'is not'.",
                fix="Compare their lengths, or particular items or fields, instead.", span=expr.span)
        if Kind.COMPLEX in (left, right) and {left, right} <= {Kind.COMPLEX, *NUMBERS}:
            if expr.op in ("is", "is not"):
                return
            raise AlankarError(f"I can't tell whether one complex number '{expr.word}' another.", at=expr.line,
                               why="Complex numbers have no order, so they are only compared with 'is' and 'is not'.",
                               fix="Compare their absolute values instead.", span=expr.span)
        if isinstance(left, ChoiceKind) and left == right and expr.op in ("is", "is not"):
            return
        if isinstance(left, ChoiceKind) and left == right:
            raise AlankarError(
                f"I can't tell whether one {left} '{expr.word}' another.", at=expr.line,
                why=f"Choices have no order, so they are only compared with 'is' and 'is not'.",
                fix="Use 'is' or 'is not'.", span=expr.span,
            )
        if left is right is Kind.YES_NO:
            raise AlankarError(
                f"I can't tell whether one yes-or-no value '{expr.word}' another.", at=expr.line,
                why="Yes and no can only be compared with 'is' and 'is not'.", fix="Use 'is' or 'is not'.",
                span=expr.span,
            )
        for side, other in ((expr.left, right), (expr.right, left)):  # an answer compared with a number
            if other in NUMBERS:
                self._learn_number_answer(side)
        fixes: list[Fix] = []
        fix = "Compare values of the same kind: numbers with numbers, text with text."
        for side in (expr.left, expr.right):
            if isinstance(side, TextLiteral) and _looks_like_number(side.value):
                fix = f"If you meant the number, remove the quotes: {side.value.strip()}."
                fixes = [Fix("Remove the quotes", side.value.strip())]
                break
        raise AlankarError(
            f"I can't compare {a(left)} with {a(right)}.", at=expr.line,
            why=f"'{expr.left.line.text_at(expr.left.span)}' is {a(left)} and "
                f"'{expr.right.line.text_at(expr.right.span)}' is {a(right)}.",
            fix=fix, span=expr.span, fixes=fixes,
        )

    def _is_fixed(self, name: str) -> bool:
        return name in self.constants or (self._current or "", name) in self.frozen

    def _fixed(self, name: str, line, span) -> AlankarError:
        if (self._current or "", name) in self.frozen:
            number, text = self.frozen[(self._current or "", name)]
            return AlankarError(
                f"'{name}' can't be changed: line {number} ('{text}') froze it.", at=line,
                why="A frozen name keeps its value, and everything in it, from that line on.",
                fix=f"To change a copy, give it a new name first ('new_{name} is {name}'), or move this step above "
                    f"line {number}.", span=span)
        number, text = self.constants[name]
        return AlankarError(
            f"'{name}' can't be changed: line {number} ('{text}') fixes its value.", at=line,
            why="A name given a value with 'is always' keeps it for the whole program.",
            fix=f"Use a new name for this value, or remove 'always' from line {number}.", span=span)

    def _maybe_nothing(self, ref: NameRef) -> AlankarError:
        line = self._nothing_lines.get(ref.name)
        return AlankarError(
            f"'{ref.name}' might be nothing here.", at=ref.line,
            why=(f"It is given nothing on line {line}" if line else "It may hold nothing") +
                ", and this needs a real value.",
            fix=f"Check it first, for example 'if {ref.name} is not nothing:', and use it in the steps below that.",
            span=ref.span,
        )

    def _maybe_no_value(self, ref: NameRef) -> AlankarError:
        info = self.names[ref.name]
        start = {Kind.TEXT: '""', Kind.DECIMAL: "0.0", Kind.YES_NO: "no"}.get(info.kind, "0")
        return AlankarError(
            f"'{ref.name}' might not have a value here.", at=ref.line,
            why=f"It is given one on line {info.line}, but only when the steps there run.",
            fix=f"Give it a value before those steps, for example '{ref.name} is {start}'.",
            span=ref.span,
        )

    def _unknown_name(self, ref: NameRef) -> AlankarError:
        if self._current in self.instances and ref.name in self._outer:
            from .scheduling import outer_name
            if (said := outer_name(self, ref)) is not None:
                return said
            teach = self.instances[self._current].teach
            given = f"the value it is given ('{teach.param}')" if teach.param else "nothing from outside"
            return AlankarError(
                f"'{ref.name}' belongs to the program, and a taught sentence can't see it.", at=ref.line,
                why=f"A taught sentence only knows {given} and the names it gives a value itself.",
                fix=f"Give '{ref.name}' to the sentence as its value, or give it a value inside the sentence.",
                span=ref.span,
            )
        if ref.name in getattr(self, "private", {}):
            file = self.private[ref.name]
            return AlankarError(f"'{ref.name}' is kept private to {file}, so it can't be used here.", at=ref.line,
                                why=f"{file} says 'keep {ref.name} private to this file'.",
                                fix=f"Give this program its own '{ref.name}'.", span=ref.span)
        quoted = f'"{ref.name}"'
        quote_fix = Fix(f"Put {quoted} in double quotes", quoted)
        close = difflib.get_close_matches(ref.name, self.names, n=1, cutoff=0.6)
        if close:
            fix = f"Did you mean '{close[0]}'?"
            fixes = [Fix(f"Change to '{close[0]}'", close[0]), quote_fix]
        else:
            fix = (f"Give it a value first, for example '{ref.name} is 5', or write 'ask for {ref.name}'. "
                   f"If you meant the word itself, put it in double quotes: {quoted}.")
            fixes = [quote_fix]
        return AlankarError(f"I don't know the name '{ref.name}'.", at=ref.line, fix=fix,
                            span=ref.span, fixes=fixes)


def _can_take_a_new_value(value) -> bool:
    """Can a new value go into this (a name, a field of a record that is there, an item of a list)?"""
    match value:
        case NameRef():
            return True
        case FieldRef(record=record):
            return isinstance(record.kind, RecordKind)  # (not through a record that may be nothing)
        case Item(items=items):
            return isinstance(items.kind, ListKind)
    return False


def _changed_names(sentence, calls: str | None = "all") -> list[tuple[str, tuple[int, int]]]:
    """The names a sentence gives a new value or changes inside (with where each is written). calls: also those
    it gives to a taught sentence (or a game operation) that changes them ("all"), or that gives them a new
    value ("new"), or neither (None)."""
    written = _written_changes(sentence)
    if calls:
        written += [(name, span) for name, span, how, _ in changed_by_calls(sentence) if calls == "all" or how == "new"]
    return written


def _written_changes(sentence) -> list[tuple[str, tuple[int, int]]]:
    match sentence:
        case Set(constant=True):
            return []  # 'is always' says itself if the name already has a value
        case Set() | SetEntry() | Remove() | AddToEnd() | ForEach() | ForRange() | ReadFile():
            return [(sentence.name, sentence.name_span)]
        case Ask(names=names) | Unpack(names=names):
            return list(names)
        case (Measure(name=str() as name, name_span=span) | RunProgram(name=str() as name, name_span=span)
              | GetPage(name=name, name_span=span) | AskAI(name=name, name_span=span)
              | AiStep(name=str() as name, name_span=span)):
            return [(name, span)]
        case ChangeItem(name=str() as name, name_span=span) if name:
            return [(name, span)]
    return []


def _touched_in(sentences) -> set[str]:
    """Every name these steps give a value or change in place (adding to a list, taking an item from it, ...)."""
    found = set(_changed_in(sentences))
    for node in _every_node(sentences):
        if isinstance(node, Take) and isinstance(node.items, NameRef):
            found.add(node.items.name)
        elif isinstance(node, (Remember, Forget)):
            found.add(" remembered")  # what 'remember' keeps, shared by everyone
        elif isinstance(node, (AddToEnd, SetEntry, Remove)):
            found.add(node.name)
    return found


def _names_used(sentences) -> set[str]:
    """Every name these steps use or change."""
    found = {node.name for node in _every_node(sentences) if isinstance(node, NameRef)} | _touched_in(sentences)
    if any(isinstance(node, Every) for node in _every_node(sentences)):
        found.add(" remembered")
    return found


_NOT_INSIDE = {"line", "kind", "item_kind", "kinds", "param_kind", "result_kind", "dispatch"}


KEPT_KINDS = (Kind.TEXT, Kind.WHOLE, Kind.DECIMAL, Kind.YES_NO, Kind.DATE)  # (what a database keeps of a record)


def _find_keeping_in(sentences, top: bool, found: list) -> None:
    for sentence in sentences:
        if isinstance(sentence, KeepRemembered):
            found.append((sentence, top))
        for inner in _blocks_of(sentence):
            _find_keeping_in(inner, False, found)


def _blocks_of(sentence) -> list:
    """The steps inside a sentence (an if's, a loop's, a handler's ...), not a taught sentence's."""
    blocks = []
    for name in getattr(sentence, "__dataclass_fields__", {}):
        value = getattr(sentence, name)
        if isinstance(value, list) and value and hasattr(value[0], "line") and not isinstance(sentence, Teach):
            blocks.append(value)
    return blocks


def _every_node(node):
    """Every sentence and value in these steps (not the steps of sentences they teach)."""
    if isinstance(node, list):
        for item in node:
            yield from _every_node(item)
        return
    if isinstance(node, tuple):
        for item in node:
            yield from _every_node(item)
        return
    if isinstance(node, dict):  # (a board sentence's values, by role)
        for item in node.values():
            yield from _every_node(item)
        return
    if isinstance(node, Teach) or not hasattr(node, "__dataclass_fields__") or isinstance(node, Kind):
        return
    yield node
    for name in node.__dataclass_fields__:
        if name not in _NOT_INSIDE:
            yield from _every_node(getattr(node, name, None))


def _keeps_a_record(sentences) -> bool:
    for sentence in sentences:
        if isinstance(sentence, KeepRecord):
            return True
        inner = (getattr(sentence, "body", None) or []) + (getattr(sentence, "otherwise", None) or [])
        if isinstance(sentence, Depending):
            inner = [s for case in sentence.body for s in getattr(case, "body", [])]
        if _keeps_a_record(inner):
            return True
    return False


def _changed_in(sentences, calls: str | None = "all") -> set[str]:
    """Every name these steps (and the steps inside them) give a value or change (calls: see _changed_names)."""
    found: set[str] = set()
    for sentence in sentences:
        found |= {name for name, _ in _changed_names(sentence, calls)}
        inner = [getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []]
        if isinstance(sentence, Try):
            inner.append([sentence.attempt])
        for steps in inner:
            found |= _changed_in([s for s in steps if not isinstance(s, Teach)], calls)
    return found


TAKEN_WORDS = {"yes": "yes", "no": "no", "true": "yes", "false": "no", "nothing": "no value at all",
               "the": "the start of 'the sum of', 'the length of' and others",
               "minus": "a negative number, as in 'minus 5'", "not": "the opposite of a condition"}


def _plain_kind(kind) -> str:
    return "list" if isinstance(kind, ListKind) else "table" if isinstance(kind, TableKind) else kind.type_name


def _whole_written_out(value: Expr) -> int | None:
    """The whole number a sum written only with whole numbers comes to (9223372036854775807 plus 1), or None."""
    match value:
        case NumberLiteral(value=int() as number):
            return number
        case Negate(operand=operand):
            inner = _whole_written_out(operand)
            return None if inner is None else -inner
        case BinaryOp(op="plus" | "minus" | "times" as op, left=left, right=right):
            a, b = _whole_written_out(left), _whole_written_out(right)
            if a is None or b is None or max(abs(a), abs(b)).bit_length() > 4096:
                return None
            return a + b if op == "plus" else a - b if op == "minus" else a * b
        case BinaryOp(op="power", worked_out=int() as answer):
            return answer
    return None


def _written_negative(value: Expr) -> bool:
    """minus 1, minus 2.5: a negative number written out (its square root is a complex number)."""
    return isinstance(value, Negate) and isinstance(value.operand, NumberLiteral) and value.operand.value > 0


def _written_out(value: Expr) -> bool:
    """A value that is the same wherever it is worked out: 7, "text", yes, minus 2, a list of those."""
    if isinstance(value, (NumberLiteral, TextLiteral, YesNoLiteral, ChoiceLiteral)):
        return True
    if isinstance(value, Negate):
        return _written_out(value.operand)
    if isinstance(value, ListLiteral):
        return all(_written_out(item) for item in value.items)
    return False


def _checked_for_nothing(condition: Expr) -> tuple[set[str], set[str]]:
    """Names a condition proves hold a value: (when it is yes, when it is no).
    'x is not nothing' proves x when yes; 'x is nothing' proves it when no."""
    match condition:
        case Compare(op="is not", left=NameRef(name=name), right=NothingLiteral()):
            return {name}, set()
        case Compare(op="is", left=NameRef(name=name), right=NothingLiteral()):
            return set(), {name}
        case Logic(op="and", left=left, right=right):
            return _checked_for_nothing(left)[0] | _checked_for_nothing(right)[0], set()
    return set(), set()


def _given_nothing_in(sentences) -> dict[str, int]:
    found: dict[str, int] = {}  # each name, and the line where it is first given nothing
    for sentence in sentences:
        if isinstance(sentence, Set) and isinstance(sentence.value, NothingLiteral):
            found.setdefault(sentence.name, sentence.line.number)
        for inner in (getattr(sentence, "body", None) or [], getattr(sentence, "otherwise", None) or []):
            found = {**_given_nothing_in(inner), **found}
    return found


def remembered_name(type_name: str) -> str:
    """The hidden list 'remember a student ...' adds to (a space keeps it apart from real names)."""
    return f"remembered {type_name}"


def _PLURAL_OF(kind) -> str:
    return str(ListKind(kind))[len("list of "):]


def widens(old: AnyKind, new: AnyKind) -> bool:
    if isinstance(old, MaybeKind):  # a field that can be nothing takes a value of its kind (or nothing)
        return widens(old.inner, new.inner if isinstance(new, MaybeKind) else new)
    return _widens(old, new)


def _empty_fits(old: AnyKind, new: AnyKind) -> bool:
    """An empty list (or table) where a list (or table) of something is kept: 'add an empty list to the end of
    rows', where rows holds lists of numbers. It holds nothing, so it can be a list of anything."""
    if isinstance(old, ListKind) and isinstance(new, ListKind) and old.unique == new.unique:
        return new.item is Kind.NOTHING or _empty_fits(old.item, new.item)
    if isinstance(old, TableKind) and isinstance(new, TableKind):
        return (new.key is Kind.NOTHING and new.value is Kind.NOTHING) or (
            old.key == new.key and _empty_fits(old.value, new.value))
    return False


def _widens(old: AnyKind, new: AnyKind) -> bool:
    if old is Kind.HUGE and new is Kind.WHOLE:  # a whole number kept where huge ones are
        return True
    if isinstance(old, MatrixKind) or isinstance(new, MatrixKind):  # a whole-number matrix where decimals are kept
        return old == new or (old == MatrixKind(ListKind(Kind.DECIMAL)) and new == MatrixKind(ListKind(Kind.WHOLE)))
    """Can a value of kind `new` be stored where `old` is kept? Same kind, whole into decimal, or one kind of a
    variant where the variant is kept (a circle where shapes are)."""
    if old == new:
        return True
    if _empty_fits(old, new):
        return True
    if isinstance(old, VariantKind) and isinstance(new, RecordKind):
        return new.variant == old.name
    if isinstance(old, ListKind) and isinstance(new, ListKind) and isinstance(old.item, VariantKind):
        return old.unique == new.unique and widens(old.item, new.item)
    if isinstance(old, TableKind) and isinstance(new, TableKind):
        return old.key == new.key and widens(old.value, new.value)
    if isinstance(old, ListKind) and isinstance(new, ListKind):
        return old.item is Kind.DECIMAL and new.item is Kind.WHOLE
    return old is Kind.DECIMAL and new is Kind.WHOLE


def an(word: str) -> str:
    """'an expense', 'an hour', 'a unit', 'a book': the word with 'a' or 'an' before it, as it sounds."""
    w = word.lower()
    vowel_sound = (w[:1] in "aeiou" and not w.startswith(("uni", "use", "usu", "uti", "eu", "one", "once"))
                   or w.startswith(("hour", "honest", "honour", "heir")))
    return ("an " if vowel_sound else "a ") + word


def An(word: str) -> str:
    """The same, at the start of a sentence: 'An expense'."""
    made = an(word)
    return made[0].upper() + made[1:]


def a(kind: Kind) -> str:
    """'a whole number', 'a decimal number', 'a yes or no value', 'an address', but just 'text'."""
    if isinstance(kind, RecordKind):
        return an(kind.type_name)
    if isinstance(kind, (ChoiceKind, VariantKind)):
        return an(kind.name)
    if isinstance(kind, MaybeKind):
        return f"{a(kind.inner)} (or nothing)"
    if isinstance(kind, TableKind):
        return f"a {kind}"
    if isinstance(kind, OutsideKind):  # 'an expression', 'a Python value'
        return kind.a
    return {Kind.TEXT: "text", Kind.YES_NO: "a yes-or-no value"}.get(kind, f"a {kind}")


def _looks_like_number(text: str) -> bool:
    try:
        float(text.strip())
        return True
    except ValueError:
        return False


def _calendar_saved(checker, step) -> bool:
    from .scheduling import saved
    return saved(checker, step)


def _document_saved(checker, step) -> bool:
    from .documents import saved
    return saved(checker, step)


def _document_added(checker, sentence) -> bool:
    from .documents import added
    return added(checker, sentence)


def _picture_saved(checker, step) -> bool:
    from .vision import saved
    return saved(checker, step)


def _health_saved(checker, step) -> bool:
    from .healthcare import saved
    return saved(checker, step)


def _cloud_saved(checker, step) -> bool:
    from .cloud import saved
    return saved(checker, step)


def _map_viewed(checker, step) -> bool:
    from .maps import viewed
    return viewed(checker, step)


def _map_saved(checker, step) -> bool:
    from .maps import saved
    return saved(checker, step)


def _health_viewed(checker, step) -> bool:
    from .healthcare import viewed
    return viewed(checker, step)


def _health_part(checker, expr) -> bool:
    from .healthcare import part
    return part(checker, expr)


def _sound_saved(checker, step) -> bool:
    from .signals import save_to
    return save_to(checker, step)


def _shape_saved(checker, step) -> bool:
    from .design import save_to
    return save_to(checker, step)
