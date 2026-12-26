"""Translator: checked sentence tree in, internal instructions out."""

from __future__ import annotations

from ..kinds import ChannelKind, MatrixKind, AnyKind, ChoiceKind, Kind, ListKind, MaybeKind, RecordKind, TableKind, VariantKind
from ..reader.tree import (Power, NextKey, CloudValue, CloudStep, MapValue, MusicValue, AutoStep, AutoValue, FileMove, Plan, Schedule, TimeStep, TimeValue, DocumentValue, DocumentStep, SpeechValue, SpeechStep, VisionValue, HealthStep, HealthValue, RobotValue, RobotStep, SignalValue, SignalStep, SecurityValue, SecurityStep, AllowHardware, SystemValue, SystemStep, DesignValue, DesignStep, ScienceValue, UseSymbols, CopyOf, GameValue, ColourWords, AiStep, AiValue, BoardPin, FreeMemory, PinReading, ChangeItem, PinIsOn, TurnPin, MachineCode, BuildingFor, UseC, CCall, CCallSentence, PauseHere, ShowMe, Pretend, AskAI, ListTotal, Send, ChannelLiteral, NextMessage, Together, Meanwhile, GiveEach, AsHuge, MatrixLiteral, Imaginary, ComplexPart, Matches, GetPage, KeepRecord, RecordLine, RunProgram, FileAction, FolderFiles, PathExists, Measure, UseMode, Bytes, TypedWords, Setting, StopProgram, InBase, Use, KeepPrivate, OrIfNothing, Variant, OptionLiteral, SentenceRef, Freeze, Take, Unpack, KindOf, FieldsOf, Choose, WholePart, TableLiteral, Lookup, KeysOf, SetEntry, SetLiteral, Remove, Slice, Every, Sort, Position, Remember, BuildList, CountEach, TestThat, MathsFunction, Round, DateLiteral, DateNow, DatePart, Days, DaysBetween, AsJson, WebEvent,
                           AddToEnd, Ask, BinaryOp, Call, CallSentence, Compare, Expr, FieldRef, GiveBack,
                           RecordLiteral, Teach, ChoiceLiteral, Choices, Depending, FailWith, Try, MakeSure,
                           TextChange, Replace, DecimalPlaces, Split, NumberIn, WriteFile, ReadFile, Wait, ForRange, RandomWhole,
                           RandomItem, ForEach, If, Item, Length, ListLiteral, Logic,
                           NothingLiteral, Repeat, Skip, Stop, While, NameRef, Negate, Not, NumberLiteral, Program,
                           Set, Show, TextLiteral, YesNoLiteral)
from .windows import WindowsTranslation
from .board import BoardTranslation
from .games import GameTranslation
from .web import WebTranslation, remembering_sentences, _given_in
from .live import LiveTranslation
from .database import DatabaseTranslation
from ..reader.tree import KeepRemembered
from ..bridges.games.pillar import F11, makes_a_window, uses_escape, uses_games, uses_key
from ..bridges.json_reading.pillar import JSON
from ..reader.tree import JsonValue
from . import instructions as ins
from .checks import plan
from .instructions import Constant, Instruction, InstructionList, NamedValue, Operand, Place, Temporary
from ..checker.given import MAIN, root_of


def translate(program: Program, testing: bool = False, debugging: bool = False,
              target: str = "windows") -> InstructionList:
    """testing: for 'alankar test', where 'test that' sentences run (otherwise they are left out).
    debugging: for 'alankar debug', where each line of the program may pause."""
    from ..checker.given import CHANGED_BY_SENTENCES
    known = CHANGED_BY_SENTENCES.set(getattr(program, "changed_by", {}))  # (what each sentence does to its inputs)
    try:
        return _translate(program, testing, debugging, target)
    finally:
        CHANGED_BY_SENTENCES.reset(known)


from .science import use_symbols, value as science_value  # (the science and mathematics pillar)

_SCIENCE_FORMS = (ScienceValue, BinaryOp, Negate, MathsFunction, Compare)
# A reading the computer may not give (a cloud machine's drive has no sensor): read when it isn't there, it fails
# with its reason in words, never giving a made-up 0 (alankar/bridges/system/pillar.py's temperature and fan)
_READINGS = {("temperature", "degrees"), ("fan", "speed")}


def _translate(program: Program, testing: bool, debugging: bool, target: str) -> InstructionList:
    if target not in ("windows", "linux"):  # (for Linux, alankar/platforms.py says what isn't there yet, part by
        #                                      part, and the build refused it before this: refuse_for_linux)
        from ..errors import AlankarError
        for used in (s for s in program.sentences if isinstance(s, UseC) and s.function and s.function.bridged):
            raise AlankarError(f"A Python function can only be used in a program built for Windows, not for {target}.",
                               at=used.line, why="Python runs inside the program, and there is no Python there.",
                               fix="Build it for Windows, or do this step in Alankar itself.") from None
        from ..bridges.torch.pillar import first_ai_line
        if (line := first_ai_line(program.sentences)) is not None:
            raise AlankarError(f"Networks can only be used in a program built for Windows, not for {target}.",
                               at=line, why="They run through LibTorch, which runs on Windows computers.",
                               fix="Build it for Windows; a network trained there can be saved and its answers "
                                   "used elsewhere.") from None
        from ..bridges.design.pillar import first_design_line
        if (line := first_design_line(program.sentences)) is not None:
            raise AlankarError(f"Shapes can only be made in a program built for Windows, not for {target}, for now.",
                               at=line, why="They are made by OpenCASCADE, through a bridge built for Windows.",
                               fix="Build it for Windows, and save the shape as a file (STL, 3MF or STEP) to use "
                                   "elsewhere.") from None
        from ..bridges.security.pillar import first_security_line
        if (line := first_security_line(program.sentences)) is not None:
            raise AlankarError(f"Encryption, signatures and stored passwords can only be used in a program built for "
                               f"Windows, not for {target}, for now.", at=line,
                               why="They are made by libsodium, through a bridge built for Windows.",
                               fix="Build it for Windows.") from None
        from ..bridges.robotics.pillar import first_robotics_line
        if target != "arduino" and (line := first_robotics_line(program.sentences)) is not None:
            raise AlankarError(f"A robot can be driven by a program built for Windows (in the simulator) or for a "
                               f"board, not for {target}, for now.", at=line,
                               fix="Build it for Windows, or for a board: alankar build for esp32 program.alk")
        from ..bridges.vision.pillar import first_vision_line
        if (line := first_vision_line(program.sentences)) is not None:
            raise AlankarError(f"Pictures can only be worked with in a program built for Windows, not for {target}, "
                               f"for now.", at=line,
                               why="They are read, changed and looked at by a bridge built for Windows.",
                               fix="Build it for Windows.") from None
        from ..bridges.healthcare.pillar import first_health_line
        if (line := first_health_line(program.sentences)) is not None:
            raise AlankarError(f"Heart signals and scans can only be read in a program built for Windows, not for "
                               f"{target}, for now.", at=line,
                               why="They are read and worked out by a bridge built for Windows.",
                               fix="Build it for Windows.") from None
        from ..bridges.signals.pillar import first_signals_line
        if (line := first_signals_line(program.sentences)) is not None:
            raise AlankarError(f"Sounds can only be recorded and examined in a program built for Windows, not for "
                               f"{target}, for now.", at=line,
                               why="The microphone is read, and sounds worked out, by a bridge built for Windows.",
                               fix="Build it for Windows.") from None
        from ..bridges.maps.pillar import map_nodes
        if (node := next(map_nodes(program.sentences), None)) is not None:
            raise AlankarError(f"Places, routes and maps can only be used in a program built for Windows, not for "
                               f"{target}, for now.", at=node.line,
                               why="They are worked out and drawn by a bridge built for Windows.",
                               fix="Build it for Windows.") from None
        from ..bridges.system.pillar import first_system_line
        if (line := first_system_line(program.sentences)) is not None:
            raise AlankarError(f"Readings of the computer can only be taken in a program built for Windows or "
                               f"Linux, not for {target}, for now.", at=line,
                               why="They are taken through the system's own functions (Windows', or Linux's /proc "
                                   "and /sys), by a bridge built for each.",
                               fix="Build it for Windows or Linux.") from None
        from ..bridges.science.pillar import first_science_line
        if (line := first_science_line(program.sentences)) is not None:
            raise AlankarError(f"Algebra and astronomy can only be used in a program built for Windows, not for "
                               f"{target}, for now.", at=line,
                               why="They are worked out by a bridge written in C and C++, built for Windows.",
                               fix="Build it for Windows.") from None
    taught = {instance.id: instance for instance in program.instances}
    t = _Translator(program.maybe_nothing, taught)
    t.strict = "strict" in program.modes
    t.wrapping = "wrapping" in program.modes
    t.exact = "exact" in program.modes
    t.constants = program.constants
    t.testing = testing
    pretending = testing and _pretends(program.sentences)
    t.pretending = pretending
    t.debugging = debugging
    t.target = target
    t.robot, t.world = getattr(program, "robot", None), getattr(program, "world", None)  # (the robotics pillar's)
    for hidden, kind in program.remembered.items():  # 'remember' adds to these: they start empty
        empty = t.temporary(kind)
        t.out.append(ins.MakeList(empty, ()))
        t.out.append(ins.StoreName(hidden, empty))
    t.lazy_names = _lazy_answers(program.sentences, taught)
    t.controls, t.window_handlers = list(program.controls), list(program.window_handlers)
    t.board_handlers = list(program.board_handlers)
    t.game_handlers = list(program.game_handlers)
    t.makes_game = uses_games(program.sentences)
    if t.makes_game:  # (the bridge is given the program's own stop and folder before anything else)
        t.game_begin(program.folder, escape_closes=not uses_escape(program.sentences),
                     f11_toggles=not uses_key(program.sentences, F11))
    from ..bridges.web.pillar import serves_a_website
    t.serves = serves_a_website(program.sentences)
    t.web_handlers = list(program.web_handlers)
    t.live_handlers = list(program.live_handlers)
    if t.serves:  # (likewise the website's bridge, with how to end a request's memory)
        t.remembering = remembering_sentences(program.sentences)
        t.web_begin(program.folder)
    t.keeps_records = program.keeps_records
    if t.keeps_records:  # (the database's bridge is given the program's own stop)
        t.program_sentences = program.sentences
        t.database_begin(next(s.line for s in program.sentences if isinstance(s, KeepRemembered)))
    from ..bridges.healthcare.pillar import uses_healthcare
    if uses_healthcare(program.sentences):  # ("Educational tool, not a medical device", before anything else)
        from .healthcare import notice
        notice(t)
    from .scheduling import keep_done, loop as schedule_loop, scheduled_run
    scheduled_run(t, program.schedules)  # (started by Task Scheduler for one schedule: only its steps)
    t.steps(program.sentences)
    keep_done(t, program.schedules)  # (schedules kept in Task Scheduler that the program no longer has: removed)
    schedule_loop(t, program.schedules)  # (every day at 9am: the steps of each when it is due, until none is left)
    t.event_loop()  # (a program with a window: the steps for each click, until the last window is closed)
    t.live_loop()  # (live connections, without a window: the steps for each message, until they close)
    t.board_loop()  # (a board: the steps for each timer, pin change or line over serial, for as long as it runs)
    t.game_loop()  # (a game: the steps for each frame, until its window is closed)
    t.web_loop()  # (a website: the steps for each request, until it is stopped)
    functions = []
    if t.serves:  # (the names that outlive a request: the program's own, and what 'remember' keeps)
        outer = _given_in([s for s in program.sentences if not isinstance(s, WebEvent)])
        functions += t.web_functions(outer | set(program.remembered) | {" remembered"})
    for instance in taught.values():
        if not instance.called:
            continue  # never used, so it needs no machine code
        teach = instance.teach
        result_kind = None if instance.generator else _result_kind(instance)
        inside = _Translator(instance.maybe_nothing, taught, result_kind, in_sentence=True)
        inside.generator = instance.generator
        inside.item_kind = result_kind_of_each(instance)
        inside.strict = t.strict
        inside.wrapping = t.wrapping
        inside.exact = t.exact
        inside.keeps_records = t.keeps_records
        inside.controls = t.controls  # (a taught sentence can change what a window's controls show)
        inside.constants = program.constants
        inside.testing = testing
        inside.pretending = pretending
        inside.debugging = debugging
        inside.target = target
        inside.robot, inside.world = t.robot, t.world
        inside.lazy_names = _lazy_answers(teach.body, taught)
        inside.inputs = {teach.param, *(name for name, _, _ in teach.options)} - {None}
        inside.steps(teach.body)
        inside.finish()
        inputs = ([teach.param] if teach.param else []) + [name for name, _, _ in teach.options]
        params = list(zip(inputs, instance.kinds)) + list(instance.captures)
        if instance.generator:
            params.append((PIPE, Kind.TEXT))  # held like text: where the pipe is
        functions.append(ins.Function(
            instance.id, params, result_kind, inside.out,
            f"'{teach.name}' (taught on line {teach.line.number}) finished without giving back an answer. "
            f"Make sure every way through its steps ends with 'give back'.", generator=instance.generator,
            places=frozenset() if instance.generator else frozenset(
                name for name, how in teach.changes.items() if how == "new")))
    if testing:
        t.out.append(ins.TestSummary())
    made = InstructionList(t.out, functions, testing)
    made.recording = program.recording
    made.windowed = target == "windows" and (any(c.what == "window" for c in program.controls)
                                             or makes_a_window(program.sentences))  # (a page has no console either way)
    made.exact = "exact" in program.modes
    made.strict = "strict" in program.modes
    made.debugging = debugging
    made.target = target
    made.shared = made.serves = t.serves
    return made


def _lazy_answers(steps, taught) -> set[str]:
    """Names given a 'give each' sentence's answers by one sentence, and never changed anywhere else in these steps
    (nor used by a sentence taught inside them): their answers can be made only when asked for."""
    from ..checker.checker import _every_node, _touched_in
    givers: dict[str, list] = {}
    for node in _every_node(steps):
        if (isinstance(node, Set) and not node.path and isinstance(node.value, Call) and not node.value.dispatch
                and node.value.instance in taught and taught[node.value.instance].generator):
            givers.setdefault(node.name, []).append(node)
    captured = {name for instance in taught.values() for name, _ in instance.captures}
    found = set()
    for name, nodes in givers.items():
        if len(nodes) != 1 or name in captured:
            continue
        node = nodes[0]
        node.name, real = " (the one giving it answers)", node.name  # changed anywhere else?
        try:
            changed = real in _touched_in(steps)
        finally:
            node.name = real
        if not changed:
            found.add(name)
    return found


def _result_kind(instance):
    return instance.result_kind


def number_as_text(kind: Kind, value: int | float | bool) -> str:
    """A value written the way 'show' writes it (the runtime uses the same %.15g for decimals)."""
    if kind is Kind.YES_NO:
        return "yes" if value else "no"
    if kind in (Kind.WHOLE, Kind.HUGE):  # (a huge number is written with every digit)
        return str(value)
    return f"{value + 0.0:.15g}"  # (minus zero is written 0)


PIPE = "pipe.0"  # inside a generator: the hidden name of the pipe its answers go through


def result_kind_of_each(instance):
    """The kind of each answer a sentence that uses 'give each' gives (None for other sentences)."""
    return instance.result_kind.item if instance.generator else None


_NOT_STEPS = (Teach, Choices, Variant, Use, KeepPrivate, UseMode)  # lines that do nothing when the program runs

def _register_names() -> dict[str, str]:
    """Every x86-64 general and vector register name -> the register it is part of (eax -> rax)."""
    found = {}
    for letter in "abcd":
        for name in (f"r{letter}x", f"e{letter}x", f"{letter}x", f"{letter}l", f"{letter}h"):
            found[name] = f"r{letter}x"
    for base in ("si", "di", "bp", "sp"):
        for name in (f"r{base}", f"e{base}", base, base + "l"):
            found[name] = f"r{base}"
    for n in range(8, 16):
        for name in (f"r{n}", f"r{n}d", f"r{n}w", f"r{n}b"):
            found[name] = f"r{n}"
    for n in range(16):
        found[f"xmm{n}"] = found[f"ymm{n}"] = f"xmm{n}"
    return found


_REGISTERS = _register_names()

PRETENDABLE = {"read_file", "write_file", "path_exists", "delete_file", "delete_file_permanently", "get_page",
               "ask_ai"}


def _pretends(sentences) -> bool:
    """Does the program pretend anything for its tests?"""
    for sentence in sentences:
        if isinstance(sentence, Pretend):
            return True
        if any(_pretends(inner) for inner in (getattr(sentence, "body", None) or [],
                                              getattr(sentence, "otherwise", None) or [])):
            return True
    return False


def has_value(name: str) -> str:
    """The hidden name that says whether a name that may be nothing holds a value."""
    return f"has.{name}"


class _Translator(WindowsTranslation, BoardTranslation, GameTranslation, WebTranslation, LiveTranslation,
                  DatabaseTranslation):
    def __init__(self, maybe_nothing: set[str] = frozenset(), taught: dict | None = None,
                 result_kind: AnyKind | None = None, in_sentence: bool = False) -> None:
        self.in_sentence = in_sentence  # translating a taught sentence's steps
        self.generator = False          # translating a sentence that uses 'give each'
        self.item_kind = None           # and the kind of each answer it gives
        self.in_thread = False          # translating steps that run in a thread of their own
        self.constants: dict = {}       # fixed values written out ('days is always 7')
        self.strict = False             # 'use strict mode': warnings are mistakes, decimals never fused
        self.wrapping = False           # 'use wrapping maths': whole-number maths past the ends wraps round
        self.exact = False              # 'use exact decimals': decimals written out keep every digit
        self.testing = False            # 'alankar test': run the 'test that' sentences
        self.pretending = False         # and the tests pretend some things ('while testing, pretend ...')
        self.debugging = False          # 'alankar debug': each line may pause
        self.target = "windows"         # the kind of computer it is built for ('if building for arduino:')
        self.robot = self.world = None  # the robot it drives, and its simulated world (the robotics pillar)
        self.robot_watchers = []        # the 'when something is ...' in force here
        self.direct: dict[int, str] = {}  # items read or changed with no check: Item/ChangeItem -> hidden data name
        self.handlers: list[int] = []   # for each 'try to' we are inside: where its 'if that fails' steps are
        self.leave_label: int | None = None
        self.line = None                # the sentence being translated, for messages
        self.loop_items: dict = {}       # a for-each name -> (its list, the position it is at): it IS that item
        self.inputs: set = set()         # in a taught sentence: the names its inputs go by (the real things given)
        self.lazy_names: set = set()     # names given a 'give each' sentence's answers once, never changed
        self.lazy: dict = {}             # of those, given so far -> (the instance, what it was given, kept)
        self.maybe = set(maybe_nothing)
        self.taught = taught or {}
        self.result_kind = result_kind  # inside a taught sentence: the kind of what it gives back
        self.out: list[Instruction] = []
        self.count = 0
        self.labels = 0
        self.loops: list[tuple[int, int]] = []  # for each loop we are inside: (where skip goes, where stop goes)
        self.building: dict[int, str] = {}  # Set sentences whose text is built in a builder: its hidden name

    def label(self) -> int:
        self.labels += 1
        return self.labels

    def hidden_name(self, what: str) -> str:
        """A name the program itself uses to carry a value across a jump."""
        self.count += 1
        return f"{what}.{self.count}"

    def temporary(self, kind: Kind) -> Temporary:
        self.count += 1
        return Temporary(self.count, kind)

    def sentence(self, sentence) -> None:
        if isinstance(sentence, (Repeat, While, ForRange, ForEach)) and not getattr(sentence, "together", False):
            built = self._built_in_loop(sentence)
            try:
                self._sentence(sentence)
            finally:
                for set_sentence in built:
                    del self.building[id(set_sentence)]
            return
        if id(sentence) in self.building:
            self._add_to_built(sentence)
            return
        self._sentence(sentence)

    def _built_in_loop(self, loop) -> list:
        """Text built up in a loop, 'lines is lines joined with ...': joining copies all of lines each time round
        (so n times round takes time n squared). Where nothing else in the loop uses that name (or could: a taught
        sentence it uses), it is built in a text builder instead (alk_build_...), which keeps spare room: the name
        is given the builder's text after each change, so it always has its value. The Set sentences done so."""
        from ..checker.checker import _every_node
        nodes = list(_every_node(loop))
        if any(isinstance(node, (Call, CallSentence, Together, Meanwhile, GiveEach)) for node in nodes):
            return []
        built = []
        candidates = {}
        for node in nodes:
            if (isinstance(node, Set) and not node.path and node.kind is Kind.TEXT and not node.constant
                    and not node.into_set and not node.into_list_box and id(node) not in self.building
                    and _first_joined(node.value) == node.name):
                candidates.setdefault(node.name, []).append(node)
        for name, sets in candidates.items():
            if (name in self.maybe or name in self.inputs or name in self.loop_items
                    or (self.web_outer is not None and name in self.web_outer)
                    or (self.controls and name in self._controls_named())):
                continue
            mentions = sum(1 for node in nodes if isinstance(node, NameRef) and node.name == name)
            named = sum(1 for node in nodes if getattr(node, "name", None) == name and not isinstance(node, NameRef))
            if mentions != len(sets) or named != len(sets):
                continue  # (read, or changed another way, somewhere else in the loop)
            builder = self.hidden_name("builder")
            made = self.text_tool("build_from", Kind.TEXT, NamedValue(name, Kind.TEXT))
            self.out.append(ins.StoreName(builder, made))
            for set_sentence in sets:
                self.building[id(set_sentence)] = builder
                built.append(set_sentence)
        return built

    def _add_to_built(self, sentence: Set) -> None:
        """'lines is lines joined with a joined with b', with lines in a builder: a and b are worked out first (one
        may fail, and then lines is as it was), then added to it."""
        pieces = []
        value = sentence.value
        while isinstance(value, BinaryOp) and value.op == "join":
            pieces.append(value.right)
            value = value.left
        texts = [self.as_text(self.text_or_value(piece)) for piece in reversed(pieces)]
        builder = NamedValue(self.building[id(sentence)], Kind.TEXT)
        for text in texts:
            self.text_tool("build_add", Kind.YES_NO, builder, text)
        self.out.append(ins.StoreName(sentence.name, self.text_tool("build_text", Kind.TEXT, builder)))

    def _sentence(self, sentence) -> None:
        if self.live_sentence(sentence):  # (live connections: before windows, as 'close chat' is one too)
            return
        if self.database_sentence(sentence):  # (keep what is remembered, forget ...; remember, when it is kept)
            return
        if self.controls and self.window_sentence(sentence):  # (windows, controls, and changing what one shows)
            return
        if self.board_sentence(sentence):  # (what a board does: dimming, I2C, Wi-Fi, ...)
            return
        if self.game_sentence(sentence):  # (a game window, drawing, sprites, sound, ...)
            return
        if self.web_keeps(sentence):  # (in a request's steps: changing what outlives the request)
            return
        if self.web_sentence(sentence):  # (serving a website, and replying)
            return
        match sentence:
            case Power(restart=restart, line=line):
                if self.target != "bare metal":
                    from ..errors import AlankarError
                    what ="Restarting the computer" if restart else "Switching the computer off"
                    raise AlankarError(
                        f"{what} is only for a program built for bare metal (Alankar OS), so it can't be built for "
                        f"{self.target}.", at=line,
                        why="On bare metal the program is the only thing running, so it decides. Anywhere else it "
                            "shares the computer with other programs, and only the person using it decides when it "
                            "restarts or switches off.",
                        fix="Build it for bare metal ('alankar build for bare metal program.alk'), or put it inside "
                            "'if building for bare metal:'.")
                self.text_tool("restart" if restart else "switch_off", Kind.WHOLE)
            case Show(value=value, new_line=False):
                self.out.append(ins.ShowValue(self.as_text(self.text_or_value(value)), new_line=False))
            case Show(value=value):
                shown = self.text_or_value(value)
                self.out.append(ins.ShowValue(self.as_text(shown) if isinstance(shown.kind, (RecordKind, VariantKind))
                                              else shown))
            case Set(into_document=True):
                from .documents import add as add_to_document
                add_to_document(self, sentence)  # add the heading "Invoice" to report
            case Set(value=BinaryOp(left=target, right=item), kind=kind, into_set=True):
                self.out.append(ins.ListAdd(self.value(target), self.as_kind(self.owned(self.value(item)), kind.item)))
            case TestThat(condition=condition, line=line):
                if self.testing:
                    self.test(condition, f"{line.where}: {line.text}")
            case Unpack(names=names, value=value, rest=rest, kinds=kinds, line=line):
                self.unpack(names, value, rest, kinds, line)
            case Remember(value=value):
                kept = self.owned(self.value(value))
                self.out.append(ins.ListAdd(NamedValue(f"remembered {kept.kind.type_name}", ListKind(kept.kind)), kept))
            case Remove(target=target, value=value, kind=kind):
                self.out.append(ins.Remove(self.value(target), self.as_kind(self.value(value), kind.item)))
            case Set(name=name, value=NothingLiteral(), path=path) if not path:
                self.out.append(ins.StoreName(has_value(name), Constant(Kind.YES_NO, False)))
            case Set(name=name, value=value, kind=kind, path=path) if path:
                record: Operand = NamedValue(name, kind)
                for field in path[:-1]:
                    index, inner = kind.field(field)
                    target = self.temporary(inner)
                    self.out.append(ins.GetField(target, record, index))
                    record, kind = target, inner
                index, field_kind = kind.field(path[-1])
                self.out.append(ins.SetField(record, index, self.as_kind(self.owned(self.value(value)), field_kind)))
            case Set(name=name, value=Call() as value, kind=kind, path=path) if (
                    not path and name in self.lazy_names and self.makes_each(value)):
                # 'all is count up to 1000000': what the sentence is given is worked out now; its answers are made
                # only when first asked for, and kept ('for each n in all' takes them one at a time, so even an
                # endless one works; a second loop, or using it as a list, uses those already made).
                instance = self.taught[value.instance]
                given = self.owned(self.value(value.argument)) if instance.teach.param is not None else None
                kept = []
                for argument in self.arguments(instance, given, value):
                    hidden = self.hidden_name("given")
                    self.out.append(ins.StoreName(hidden, argument))
                    kept.append(NamedValue(hidden, argument.kind))
                made, pipe = self.hidden_name("made"), self.hidden_name("pipe")
                started, finished = self.hidden_name("started"), self.hidden_name("finished")
                empty = self.temporary(_checked(kind))
                self.out.append(ins.MakeList(empty, ()))
                self.out.append(ins.StoreName(made, empty))
                self.out.append(ins.StoreName(name, empty))  # (the name itself is never read: see 'lazy')
                self.out.append(ins.StoreName(pipe, Constant(Kind.TEXT, "")))
                self.out.append(ins.StoreName(started, Constant(Kind.YES_NO, False)))
                self.out.append(ins.StoreName(finished, Constant(Kind.YES_NO, False)))
                self.lazy[name] = dict(instance=instance, kept=tuple(kept), made=NamedValue(made, _checked(kind)),
                                       pipe=pipe, started=started, finished=finished)
            case Set(name=name, value=value, kind=kind) if isinstance(value.kind, MaybeKind):
                held = self.value(value)  # 'home is student's home': home may be nothing
                has = self.temporary(Kind.YES_NO)
                self.out.append(ins.IsSomething(has, held))
                self.out.append(ins.StoreName(has_value(name), has))
                yes, done = self.label(), self.label()
                self.out.append(ins.Branch(has, yes, done))
                self.out.append(ins.Label(yes))
                inner = self.temporary(value.kind.inner)
                self.out.append(ins.Unwrap(inner, held))
                self.out.append(ins.StoreName(name, self.as_kind(self.owned(inner), _checked(kind))))
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(done))
            case Set(name=name, value=value, kind=kind):
                if name in self.maybe:
                    copied = isinstance(value, NameRef) and value.name in self.maybe
                    self.out.append(ins.StoreName(has_value(name), NamedValue(has_value(value.name), Kind.YES_NO)
                                                  if copied else Constant(Kind.YES_NO, True)))
                if isinstance(value, TableLiteral) and value.entries and kind != value.kind:
                    value.kind = kind  # a table written out is built with decimals straight away
                stored = self.owned(self.value(value))  # 'b is a' gives b its own copy of a list or record
                self.out.append(ins.StoreName(name, self.as_kind(stored, _checked(kind))))
                self.write_back(name, kind)
            case Ask(names=names, question=question, kinds=kinds):
                for (name, _span), kind in zip(names, kinds, strict=True):
                    answer = self.temporary(kind)
                    self.out.append(ins.AskFor(answer, self.prompt(name, question)))
                    self.out.append(ins.StoreName(name, answer))
                    self.write_back(name, kind)
                    if name in self.maybe:
                        self.out.append(ins.StoreName(has_value(name), Constant(Kind.YES_NO, True)))
            case If(condition=BuildingFor(target=target), body=body, otherwise=otherwise):
                self.steps(body if target == self.target else otherwise or [])  # the other steps are left out
            case If(condition=Not(operand=BuildingFor(target=target)), body=body, otherwise=otherwise):
                self.steps(otherwise or [] if target == self.target else body)
            case If(condition=condition, body=body, otherwise=otherwise):
                yes, no, done = self.label(), self.label(), self.label()
                self.out.append(ins.Branch(self.value(condition), yes, no))
                self.out.append(ins.Label(yes))
                self.steps(body)
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(no))
                self.steps(otherwise or [])
                self.out.append(ins.Label(done))
            case Repeat(count=count, body=body, line=line):
                times = self.value(count)
                if times.kind is Kind.DECIMAL:
                    whole = self.temporary(Kind.WHOLE)
                    said = line.text.replace("{", "{{").replace("}", "}}")  # the message is filled in with {}
                    self.out.append(ins.ToWhole(whole, times, f"{line.where}: '{said}'. "
                                                f"I can't do something {{}} times: the number of times must be a whole number."))
                    times = whole
                limit, done_so_far = self.hidden_name("times"), self.hidden_name("round")
                self.out.append(ins.StoreName(limit, times))
                self.out.append(ins.StoreName(done_so_far, Constant(Kind.WHOLE, 0)))
                top, inside, next_round, end = self.label(), self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                more = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(more, "less", NamedValue(done_so_far, Kind.WHOLE), NamedValue(limit, Kind.WHOLE)))
                self.out.append(ins.Branch(more, inside, end))
                self.out.append(ins.Label(inside))
                self.loop_steps(body, next_round, end)
                self.out.append(ins.Label(next_round))
                added = self.calculate("plus", NamedValue(done_so_far, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
                self.out.append(ins.StoreName(done_so_far, added))
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
            case While(condition=condition, body=body):
                top, inside, end = self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                self.out.append(ins.Branch(self.value(condition), inside, end))
                self.out.append(ins.Label(inside))
                self.loop_steps(body, top, end)
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
            case AddToEnd(name=name, value=value, kind=kind, target=target, at_start=at_start):
                items = self.value(target) if isinstance(target, FieldRef) else NamedValue(name, kind)
                added = self.as_kind(self.owned(self.value(value)), kind.item)
                self.out.append((ins.ListAddFirst if at_start else ins.ListAdd)(items, added))
            case ForRange(name=name, start=start, end=end, down=down, body=body, line=line) as loop:
                edges = []
                for edge in (start, end):
                    value = self.value(edge)
                    if value.kind is Kind.DECIMAL:  # an answer from ask: it must be whole
                        whole = self.temporary(Kind.WHOLE)
                        said = line.text.replace("{", "{{").replace("}", "}}")
                        self.out.append(ins.ToWhole(whole, value, f"{line.where}: '{said}'. "
                                                    f"I can't count from or to {{}}: use whole numbers."))
                        value = whole
                    edges.append(value)
                counter, last = self.hidden_name("count"), self.hidden_name("last")
                self.out.append(ins.StoreName(counter, edges[0]))
                self.out.append(ins.StoreName(last, edges[1]))
                if self.target != "arduino" and (found := plan(loop)) is not None:
                    self.counting_without_checks(loop, found, counter, last)
                    return
                top, inside, next_round, end_label = self.label(), self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                more = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(more, "at least" if down else "at most",
                                            NamedValue(counter, Kind.WHOLE), NamedValue(last, Kind.WHOLE)))
                self.out.append(ins.Branch(more, inside, end_label))
                self.out.append(ins.Label(inside))
                self.out.append(ins.StoreName(name, NamedValue(counter, Kind.WHOLE)))
                self.loop_steps(body, next_round, end_label)
                self.out.append(ins.Label(next_round))
                # The last number done: stop before counting past it (counting to the largest whole number,
                # 9223372036854775807, one more would wrap round to the smallest and never end).
                at_last, go_on = self.temporary(Kind.YES_NO), self.label()
                self.out.append(ins.Compare(at_last, "is", NamedValue(counter, Kind.WHOLE), NamedValue(last, Kind.WHOLE)))
                self.out.append(ins.Branch(at_last, end_label, go_on))
                self.out.append(ins.Label(go_on))
                step = self.calculate("minus" if down else "plus", NamedValue(counter, Kind.WHOLE),
                                      Constant(Kind.WHOLE, 1), Kind.WHOLE)
                self.out.append(ins.StoreName(counter, step))
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end_label))
            case SetEntry(table=table, key=key, value=value, kind=kind):
                self.out.append(ins.TablePut(self.value(table), self.as_kind(self.value(key), kind.key),
                                             self.as_kind(self.owned(self.value(value)), kind.value)))
            case ForEach(name=name, items=items, body=body, item_kind=item_kind) if isinstance(items.kind, ChannelKind):
                channel = self.hidden_name("channel")
                self.out.append(ins.StoreName(channel, self.value(items)))
                top, inside, end = self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                more = self.text_tool("channel_next", Kind.YES_NO, NamedValue(channel, items.kind))
                self.out.append(ins.Branch(more, inside, end))
                self.out.append(ins.Label(inside))
                item = self.temporary(items.kind.item)
                self.out.append(ins.ChannelTake(item, None, ""))
                self.out.append(ins.StoreName(name, self.as_kind(item, item_kind)))
                self.loop_steps(body, top, end)
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
            case ForEach(name=name, items=items, body=body, item_kind=item_kind, together=True):
                each = self.hidden_name("list")
                going_through, kind = self.value(items), items.kind
                if kind == JSON:  # a JSON list: its items, each a JSON value
                    from .json_reading import items_of
                    going_through, kind = items_of(self, going_through)
                self.out.append(ins.StoreName(each, going_through))
                end = self.label()

                def item_steps(next_item: int) -> None:
                    self.loop_steps(body, next_item, end)  # (stop can't be used here: see the Checker)

                self.spread(NamedValue(each, kind), name, item_kind, item_steps)
            case ForEach(name=name, items=NameRef() as items, body=body, item_kind=item_kind) if (
                    items.name in self.lazy):
                lazy = self.lazy[items.name]  # the answers made so far first, then the next ones as needed
                made, position = lazy["made"], self.hidden_name("position")
                self.out.append(ins.StoreName(position, Constant(Kind.WHOLE, 1)))
                top, have, pull, inside, next_round, end = (self.label() for _ in range(6))
                self.out.append(ins.Label(top))
                length, there = self.temporary(Kind.WHOLE), self.temporary(Kind.YES_NO)
                self.out.append(ins.ListLength(length, made))
                self.out.append(ins.Compare(there, "at most", NamedValue(position, Kind.WHOLE), length))
                self.out.append(ins.Branch(there, inside, have))
                self.out.append(ins.Label(have))
                self.out.append(ins.Branch(NamedValue(lazy["finished"], Kind.YES_NO), end, pull))
                self.out.append(ins.Label(pull))
                self.next_answer(lazy)
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(inside))
                item = self.temporary(made.kind.item)
                self.out.append(ins.ListItem(item, made, NamedValue(position, Kind.WHOLE), ""))
                self.out.append(ins.StoreName(name, self.as_kind(item, item_kind)))
                outer_item, self.loop_items[name] = self.loop_items.get(name), (made, position)
                try:
                    self.loop_steps(body, next_round, end)
                finally:
                    self.loop_items.pop(name, None)
                    if outer_item is not None:
                        self.loop_items[name] = outer_item
                self.out.append(ins.Label(next_round))
                self.out.append(ins.StoreName(position, self.calculate(
                    "plus", NamedValue(position, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)))
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
            case ForEach(name=name, items=Call() as items, body=body, item_kind=item_kind) if self.makes_each(items):
                pipe = self.hidden_name("pipe")
                self.out.append(ins.StoreName(pipe, self.start_generator(items)))
                top, inside, end = self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                more = self.text_tool("pipe_next", Kind.YES_NO, NamedValue(pipe, Kind.TEXT))
                self.after_risky()  # the sentence may have failed
                self.out.append(ins.Branch(more, inside, end))
                self.out.append(ins.Label(inside))
                item = self.temporary(_checked(items.kind).item)
                self.out.append(ins.PipeValue(item, NamedValue(pipe, Kind.TEXT)))
                self.out.append(ins.StoreName(name, self.as_kind(item, item_kind)))
                self.loop_steps(body, top, end)
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
            case ForEach(name=name, items=items, body=body, item_kind=item_kind):
                kind = _checked(items.kind)
                each = self.hidden_name("list")
                going_through = self.value(items)
                if kind == JSON:  # a JSON list: its items, each a JSON value
                    from .json_reading import items_of
                    going_through, kind = items_of(self, going_through)
                if isinstance(kind, TableKind):  # a table: go through its keys
                    keys = self.temporary(kind.keys)
                    self.out.append(ins.TableKeys(keys, going_through))
                    going_through, kind = keys, kind.keys
                self.out.append(ins.StoreName(each, going_through))
                length, position = self.hidden_name("length"), self.hidden_name("position")
                counted = self.temporary(Kind.WHOLE)
                self.out.append(ins.ListLength(counted, NamedValue(each, kind)))
                self.out.append(ins.StoreName(length, counted))
                self.out.append(ins.StoreName(position, Constant(Kind.WHOLE, 1)))
                top, inside, next_round, end = self.label(), self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                more = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(more, "at most", NamedValue(position, Kind.WHOLE), NamedValue(length, Kind.WHOLE)))
                still_there = self.label()
                self.out.append(ins.Branch(more, still_there, end))
                # Items taken from the list inside the loop: it ends early, instead of reading past the list's
                # end (items that grow it are not gone through: only the items it had when the loop began).
                self.out.append(ins.Label(still_there))
                now, fits = self.temporary(Kind.WHOLE), self.temporary(Kind.YES_NO)
                self.out.append(ins.ListLength(now, NamedValue(each, kind)))
                self.out.append(ins.Compare(fits, "at most", NamedValue(position, Kind.WHOLE), now))
                self.out.append(ins.Branch(fits, inside, end))
                self.out.append(ins.Label(inside))
                item = self.temporary(Kind.WHOLE if kind.item is Kind.NOTHING else kind.item)
                self.out.append(ins.ListItem(item, NamedValue(each, kind), NamedValue(position, Kind.WHOLE), ""))
                self.out.append(ins.StoreName(name, self.as_kind(item, item_kind)))  # the list's own item
                outer_item = self.loop_items.get(name)
                if kind.item is not Kind.NOTHING and not isinstance(items.kind, TableKind):
                    self.loop_items[name] = (NamedValue(each, kind), position)
                try:
                    self.loop_steps(body, next_round, end)
                finally:
                    self.loop_items.pop(name, None)
                    if outer_item is not None:
                        self.loop_items[name] = outer_item
                self.out.append(ins.Label(next_round))
                added = self.calculate("plus", NamedValue(position, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
                self.out.append(ins.StoreName(position, added))
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
            case Try(attempt=attempt, body=body):
                handler, done = self.label(), self.label()
                self.handlers.append(handler)
                self.sentence(attempt)
                self.handlers.pop()
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(handler))
                self.out.append(ins.ClearFailure())
                self.steps(body)
                self.out.append(ins.Label(done))
            case WriteFile(value=value, path=path, append=append):
                text = self.as_text(self.text_or_value(value))
                self.text_tool("write_file", Kind.YES_NO, self.value(path), text, Constant(Kind.WHOLE, int(append)))
                self.after_risky()
            case ReadFile(path=path, name=name):
                text = self.text_tool("read_file", Kind.TEXT, self.value(path))
                self.after_risky()
                self.out.append(ins.StoreName(name, text))
                if name in self.maybe:
                    self.out.append(ins.StoreName(has_value(name), Constant(Kind.YES_NO, True)))
            case Wait(seconds=seconds) if self.robot is not None:
                from .robotics import wait as robot_wait
                robot_wait(self, seconds)  # (time passes for the robot, and what it watches for is checked)
            case Wait(seconds=seconds):
                self.text_tool("wait", Kind.YES_NO, self.as_kind(self.value(seconds), Kind.DECIMAL))
            case MakeSure(condition=condition, line=line):
                fine, wrong = self.label(), self.label()
                self.out.append(ins.Branch(self.value(condition), fine, wrong))
                self.out.append(ins.Label(wrong))
                self.out.append(ins.Stop(f"{line.where}: '{line.text}'. This isn't true, so the program "
                                         f"stopped here."))
                self.out.append(ins.Label(fine))
            case FailWith(message=message):
                self.out.append(ins.Fail(self.as_text(self.text_or_value(message))))
                self.after_risky()
            case Teach() | Choices() | Freeze() | Variant() | Use() | KeepPrivate() | UseMode():
                pass  # a taught sentence becomes a function of its own (see translate); choices need no code
            case Depending(subject=subject, body=cases):
                looked_at = self.hidden_name("subject")
                value = self.value(subject)
                self.out.append(ins.StoreName(looked_at, value))
                subject_value = NamedValue(looked_at, value.kind)
                end = self.label()
                for case in cases:
                    run, next_case = self.label(), self.label()
                    if case.values is None:
                        self.out.append(ins.Jump(run))
                    for option in case.values or []:
                        try_next = self.label()
                        self.out.append(ins.Branch(self.compared("is", subject_value, option), run, try_next))
                        self.out.append(ins.Label(try_next))
                    for low, high in case.ranges:
                        high_check, try_next = self.label(), self.label()
                        self.out.append(ins.Branch(self.compared("at least", subject_value, low), high_check, try_next))
                        self.out.append(ins.Label(high_check))
                        self.out.append(ins.Branch(self.compared("at most", subject_value, high), run, try_next))
                        self.out.append(ins.Label(try_next))
                    self.out.append(ins.Jump(next_case))
                    self.out.append(ins.Label(run))
                    self.steps(case.body)
                    self.out.append(ins.Jump(end))
                    self.out.append(ins.Label(next_case))
                self.out.append(ins.Label(end))
            case GiveBack(value=value):
                answer = self.value(value)
                root = root_of(value)
                if root is not None and root.name in self.inputs:  # (the real thing it was given: a copy of it)
                    answer = self.owned(answer)
                self.out.append(ins.GiveBack(self.as_kind(answer, self.result_kind)))
            case Send(value=value, channel=channel, kind=kind):
                sent = self.as_kind(self.owned(self.value(value)), kind.item)
                self.out.append(ins.ChannelSend(self.value(channel), sent))
            case Together(body=body):
                started = [self.start_work([step]) for step in body]
                for thread in started:
                    self.out.append(ins.FinishWork(NamedValue(thread, Kind.TEXT)))
            case Meanwhile(started=started, body=body):
                thread = self.start_work([started])
                failed, done = self.label(), self.label()
                self.handlers.append(failed)  # if the steps fail, wait for the sentence before going on
                self.steps(body)
                self.handlers.pop()
                self.out.append(ins.FinishWork(NamedValue(thread, Kind.TEXT)))
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(failed))
                self.out.append(ins.FinishWork(NamedValue(thread, Kind.TEXT)))
                self.after_risky()  # still failed: go where a failure goes
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(done))
            case GiveEach(value=value):
                kind = self.item_kind
                self.out.append(ins.GiveEach(NamedValue(PIPE, Kind.TEXT), self.as_kind(self.owned(self.value(value)), kind)))
            case CallSentence(call=call):
                self.call(call)
            case PauseHere() | UseC():
                pass  # (see steps: only a program built for debugging pauses; C functions are linked in)
            case CCallSentence(call=call):
                self.c_call(call, None)
            case MachineCode(instructions=instructions, line=line):
                self.machine_code(instructions, line)
            case ChangeItem(item=item, value=value, kind=kind) if id(sentence) in self.direct:
                data = NamedValue(self.direct[id(sentence)], Kind.TEXT)
                where = self.value(item.position)
                given = self.as_kind(self.owned(self.value(value)), kind)
                if not item.then:
                    self.out.append(ins.DataPut(data, where, given))
                else:
                    record = self.temporary(item.items.kind.item)
                    self.out.append(ins.DataGet(record, data, where))
                    for field_name in item.then[:-1]:
                        index, inner = record.kind.field(field_name)
                        part = self.temporary(inner)
                        self.out.append(ins.GetField(part, record, index))
                        record = part
                    self.out.append(ins.SetField(record, record.kind.field(item.then[-1])[0], given))
            case ChangeItem(item=item, value=value, kind=kind, line=line):
                said = line.text.replace("%", "%%")
                where = self.whole_position(item.position, line)
                items = self.value(item.items)
                given = self.as_kind(self.owned(self.value(value)), kind)
                message = (f"{line.where}: '{said}'. There is no item %lld to change: the list has %lld items. "
                           f"Check the length first, with 'the length of'.")
                if not item.then:
                    self.out.append(ins.ListPut(items, where, given, message))
                else:
                    record = self.temporary(items.kind.item)
                    self.out.append(ins.ListItem(record, items, where, message))
                    for field_name in item.then[:-1]:
                        index, inner = record.kind.field(field_name)
                        part = self.temporary(inner)
                        self.out.append(ins.GetField(part, record, index))
                        record = part
                    self.out.append(ins.SetField(record, record.kind.field(item.then[-1])[0], given))
            case TurnPin(pin=pin, on=on):
                if self.target == "arduino":  # a computer has no pins: nothing to do
                    self.text_tool("pin_on" if on else "pin_off", Kind.YES_NO, self.value(pin))
            case ShowMe(value=value, line=line):
                said = line.text_at(value.span) if value.span else "it"
                shown = self.as_text(self.text_or_value(value))
                self.out.append(ins.ShowValue(self.calculate("join", Constant(Kind.TEXT, said + " is "), shown,
                                                             Kind.TEXT)))
            case Pretend(what=what, key=key, value=value):
                if self.testing:
                    which = self.as_text(self.text_or_value(key)) if key is not None else Constant(Kind.TEXT, "")
                    self.text_tool("pretend", Kind.YES_NO, Constant(Kind.TEXT, what), which,
                                   self.as_text(self.text_or_value(value)))
            case UseSymbols():
                use_symbols(self, sentence)
            case SecurityStep():
                from .security import step as security_step
                security_step(self, sentence)  # encrypt the file "notes.txt" with the password p
            case SystemStep():
                from .system import step as system_step
                system_step(self, sentence)  # set the power mode to best performance
            case AllowHardware():
                pass  # (it lets the program make the changes; the checker has made sure of that)
            case DesignStep(op="view", values=values):
                from .design import call as design_call, given as design_given
                design_call(self, "view", design_given(self, "view", values))  # show part in a window
            case AiStep(op="cloud save") | CloudStep():
                from .cloud import step as cloud_step
                cloud_step(self, sentence)  # save f to "copy.txt", clean up the cloud
            case AiStep(op="map save") | DesignStep(op="map view"):
                from .maps import step as map_step
                map_step(self, sentence)  # save trip to "trip.gpx", show trip in a window
            case AiStep(op="health save") | DesignStep(op="health view"):
                from .healthcare import step as health_step
                health_step(self, sentence)  # save ecg to "trace.png", show ecg in a window
            case AiStep(op="calendar save", values=values):
                from .scheduling import save as calendar_save
                calendar_save(self, values)  # save diary to "diary.ics"
            case Schedule():
                from .scheduling import where_written
                where_written(self, sentence)  # every day at 9am: (its steps run after the program's other steps)
            case TimeStep():
                from .scheduling import step as time_step
                time_step(self, sentence)  # show a notification "Time for tea"
            case AiStep(op="document save", values=values):
                from .documents import save as document_save
                document_save(self, values)  # save report to "report.pdf"
            case AiStep(op="picture save", values=values):
                from .vision import call as vision_call, given as vision_given
                vision_call(self, "save", vision_given(self, "save", values))  # save photo to "small.jpg"
            case AiStep(op="sound save", values=values):
                from .signals import save as sound_save
                sound_save(self, values)  # save clip to "clip.wav"
            case HealthStep():
                from .healthcare import scan_step
                scan_step(self, sentence)  # mark 120, 200 on slice 40 of scan as "a bead"
            case RobotStep():
                from .robotics import step as robot_step
                robot_step(self, sentence)  # move forward 2 metres, when something is closer than ...:
            case SignalStep():
                from .signals import step as signal_step
                signal_step(self, sentence)  # stop listening
            case DocumentStep():
                from .documents import step as document_step
                document_step(self, sentence)  # print the PDF "invoice.pdf" (asking first)
            case SpeechStep():
                from .speech import step as speech_step
                speech_step(self, sentence)  # read note aloud, read note aloud in Hindi
            case AiStep(op="shape save", values=values) | DesignStep(op="save", values=values):
                from .design import call as design_call, given as design_given
                design_call(self, "save", design_given(self, "save", values))  # save part as "part.stl"
            case AiStep(op=op, values=values, name=name):
                answer = self.ai_call(op, values, sentence)
                if name is not None and answer is not None:
                    self.store(name, answer)
            case AskAI(question=question, name=name):
                answer = self.text_tool("ask_ai", Kind.TEXT, self.as_text(self.text_or_value(question)))
                self.after_risky()  # no key, no internet, a refusal
                self.store(name, answer)
            case GetPage(address=address, name=name, sending=sending) if sending is not None:
                kind = sending.kind
                if isinstance(kind, (ListKind, RecordKind, TableKind, VariantKind, MaybeKind)) or isinstance(
                        sending, AsJson):
                    body = self.temporary(Kind.TEXT)
                    self.out.append(ins.ToJson(body, self.value(sending.operand if isinstance(sending, AsJson)
                                                                else sending)))
                    json = 1
                else:
                    body, json = self.as_text(self.text_or_value(sending)), 0
                page = self.text_tool("send_page", Kind.TEXT, self.value(address), body, Constant(Kind.WHOLE, json))
                self.after_risky()  # there may be no answer
                self.store(name, page)
            case GetPage(address=address, name=name):
                page = self.text_tool("get_page", Kind.TEXT, self.value(address))
                self.after_risky()  # there may be no answer
                self.store(name, page)
            case KeepRecord(path=path):
                where = self.value(path) if path is not None else Constant(Kind.TEXT, "log.txt")
                self.text_tool("log_to", Kind.YES_NO, where)
            case RecordLine(value=value):
                self.text_tool("log", Kind.YES_NO, self.as_text(self.text_or_value(value)))
            case RunProgram(command=command, name=name):
                printed = self.text_tool("run_program", Kind.TEXT, self.value(command),
                                         Constant(Kind.WHOLE, int(name is not None)))
                self.after_risky()  # it may not start, or may finish with a code other than 0
                if name is not None:
                    self.store(name, printed)
            case FileAction(planned=True):
                from .automation import planned as planned_change
                planned_change(self, sentence)  # copy, delete, make the folder, inside 'plan these changes:'
            case Plan():
                from .automation import plan as plan_changes
                plan_changes(self, sentence)  # plan these changes: (shown, asked about, then carried out)
            case FileMove():
                from .automation import file_move
                file_move(self, sentence)  # move the file "a.jpg" to "Pictures/"
            case AutoStep():
                from .automation import step as auto_step
                auto_step(self, sentence)  # click "Save" in editor (asking first)
            case FileAction(action=action, path=path, target=target):
                self.text_tool(action, Kind.YES_NO, self.value(path),
                               *([] if target is None else [self.value(target)]))
                self.after_risky()
            case Measure(name=name, body=body):
                started = self.hidden_name("started")
                self.out.append(ins.StoreName(started, self.text_tool("clock", Kind.DECIMAL)))
                self.steps(body)
                took = self.calculate("minus", self.text_tool("clock", Kind.DECIMAL),
                                      NamedValue(started, Kind.DECIMAL), Kind.DECIMAL)
                if name is not None:
                    self.store(name, took)
                else:
                    seconds = self.text_tool("decimal_places", Kind.TEXT, took, Constant(Kind.WHOLE, 3))
                    said = self.calculate("join", Constant(Kind.TEXT, "That took "), seconds, Kind.TEXT)
                    self.out.append(ins.ShowValue(self.calculate("join", said, Constant(Kind.TEXT, " seconds."),
                                                                 Kind.TEXT)))
            case StopProgram(code=code):
                self.out.append(ins.ExitProgram(self.value(code) if code is not None else Constant(Kind.WHOLE, 0)))
            case Stop():
                self.out.append(ins.Jump(self.loops[-1][1]))
            case Skip():
                self.out.append(ins.Jump(self.loops[-1][0]))
            case _:
                raise TypeError(f"Translator has no rule for {type(sentence).__name__}")

    def unpack(self, names, value, rest: bool, kinds, line) -> None:
        taken_apart = self.hidden_name("parts")
        whole = self.value(value)
        self.out.append(ins.StoreName(taken_apart, whole))
        source = NamedValue(taken_apart, whole.kind)
        said = line.text.replace("%", "%%")
        if isinstance(whole.kind, RecordKind):
            for (name, _), kind in zip(names, kinds):
                part = self.temporary(kind)
                self.out.append(ins.GetField(part, source, whole.kind.field(name)[0]))
                self.store(name, self.owned(part))
            return
        count = len(names) - 1 if rest else len(names)
        if not rest:
            length = self.temporary(Kind.WHOLE)
            self.out.append(ins.ListLength(length, source))
            same, fine, different = self.temporary(Kind.YES_NO), self.label(), self.label()
            self.out.append(ins.Compare(same, "is", length, Constant(Kind.WHOLE, count)))
            self.out.append(ins.Branch(same, fine, different))
            self.out.append(ins.Label(different))
            said_here = line.text.replace("%", "%%")
            self.out.append(ins.Stop(f"{line.where}: '{said_here}'. There are {count} names, so the list must "
                                     f"have exactly {count} items, but it has %.0f.", length))
            self.out.append(ins.Label(fine))
        for position, ((name, _), kind) in enumerate(zip(names[:count], kinds), start=1):
            part = self.temporary(whole.kind.item if whole.kind.item is not Kind.NOTHING else Kind.WHOLE)
            self.out.append(ins.ListItem(part, source, Constant(Kind.WHOLE, position),
                                         f"{line.where}: '{said}'. There is no item %lld to give '{name}': "
                                         f"the list has %lld items."))
            self.store(name, self.owned(self.as_kind(part, kind)))
        if rest:
            length = self.temporary(Kind.WHOLE)
            self.out.append(ins.ListLength(length, source))
            remaining = self.temporary(ListKind(part_kind := (whole.kind.item if whole.kind.item is not Kind.NOTHING
                                                               else Kind.WHOLE)))
            self.out.append(ins.ListSlice(remaining, source, Constant(Kind.WHOLE, count + 1), length,
                                          f"{line.where}: '{said}'. The list has too few items to give "
                                          f"each name one (items %lld to %lld of %lld)."))
            copied = self.temporary(remaining.kind)
            self.out.append(ins.CopyList(copied, remaining))  # its own items, not shared ones
            self.store(names[-1][0], self.as_kind(copied, kinds[-1]))

    def store(self, name: str, value: Operand) -> None:
        """Give a name a value (and, if it may be nothing, mark that it now has one)."""
        self.out.append(ins.StoreName(name, value))
        if name in self.maybe:
            self.out.append(ins.StoreName(has_value(name), Constant(Kind.YES_NO, True)))

    def loop_steps(self, body, skip_to: int, stop_to: int) -> None:
        self.loops.append((skip_to, stop_to))
        self.steps(body)
        self.loops.pop()

    def steps(self, sentences) -> None:
        watching = self.robot_watchers  # (a 'when something is ...' is in force to the end of its group of steps)
        try:
            self._steps(sentences)
        finally:
            self.robot_watchers = watching

    def _steps(self, sentences) -> None:
        for sentence in sentences:
            if ((self.debugging or self.target == "arduino") and not sentence.line.file
                    and not isinstance(sentence, _NOT_STEPS)):  # (for a board: which line each step is from)
                self.out.append(ins.DebugLine(sentence.line.number, sentence.line.text, isinstance(sentence, PauseHere)))
            outer, self.line = self.line, sentence.line
            made_before = len(self.out)
            if (self.exact or self.strict) and not isinstance(sentence, Teach):  # (for messages while running)
                self.out.append(ins.ExactWhere(f"{sentence.line.where}: '{sentence.line.text}'. "))
            self.sentence(sentence)
            if self.exact:
                self.exact_numbers_fit(self.out[made_before:], sentence.line)
            self.line = outer

    def finish(self) -> None:
        """End of a taught sentence: the way out when something inside it failed."""
        if self.leave_label is not None:
            done = self.label()
            self.out.append(ins.Jump(done))
            self.out.append(ins.Label(self.leave_label))
            self.out.append(ins.LeaveFailed())
            self.out.append(ins.Label(done))

    def reading_is_there(self, reading: Operand) -> None:
        """Before a temperature's degrees or a fan's speed: if it isn't readable, fail, saying which and why
        ("drive / (Virtual Disk) has no reading: This drive lists a temperature sensor, but ...")."""
        fields = dict((name, i) for i, (name, _) in enumerate(reading.kind.fields))
        readable, fine, missing = self.temporary(Kind.YES_NO), self.label(), self.label()
        self.out.append(ins.GetField(readable, reading, fields["readable"]))
        self.out.append(ins.Branch(readable, fine, missing))
        self.out.append(ins.Label(missing))
        name, why = self.temporary(Kind.TEXT), self.temporary(Kind.TEXT)
        self.out.append(ins.GetField(name, reading, fields["name"]))
        self.out.append(ins.GetField(why, reading, fields["why"]))
        said = self.calculate("join", name, self.calculate("join", Constant(Kind.TEXT, " has no reading: "), why,
                                                            Kind.TEXT), Kind.TEXT)
        self.out.append(ins.Fail(said))
        self.after_risky()
        self.out.append(ins.Jump(fine))
        self.out.append(ins.Label(fine))

    def after_risky(self) -> None:
        """After something that can fail: go where a failure should go, if one happened."""
        if self.handlers:
            self.out.append(ins.IfFailed(self.handlers[-1]))
        elif self.in_sentence and not self.in_thread:
            if self.leave_label is None:
                self.leave_label = self.label()
            self.out.append(ins.IfFailed(self.leave_label))
        else:
            self.out.append(ins.StopIfFailed(f"{self.line.where}: '{self.line.text}'. " if self.line else ""))

    def prompt(self, name: str, question: Expr | None) -> Operand:
        """'ask for first_name' asks 'first name? '; a question gets a space after it."""
        if question is None:
            return Constant(Kind.TEXT, name.replace("_", " ") + "? ")
        asked = self.value(question)
        if isinstance(asked, Constant):
            text = str(asked.value)
            return Constant(Kind.TEXT, text if text.endswith((" ", "\n")) else text + " ")
        return self.calculate("join", asked, Constant(Kind.TEXT, " "), Kind.TEXT)

    def value(self, expr: Expr) -> Operand:
        if isinstance(expr, (BoardPin, PinReading, FreeMemory)):
            return self.board_value(expr)
        if isinstance(expr, GameValue):
            return self.game_value(expr)
        if isinstance(expr, ColourWords):  # the colour sky blue: its name, as text
            return Constant(Kind.TEXT, expr.name)
        if isinstance(expr, SystemValue):
            from .system import value as system_value
            return system_value(self, expr)  # the computer's memory, the running programs
        if isinstance(expr, RobotValue):
            from .robotics import value as robot_value
            return robot_value(self, expr)  # the robot's heading, the red ball was found
        if isinstance(expr, AutoValue):
            from .automation import value as auto_value
            return auto_value(self, expr)  # the window titled "Order form", the text showing in editor
        if isinstance(expr, TimeValue):
            from .scheduling import value as time_value
            return time_value(self, expr)  # the third Monday of the month of d, the appointments in the calendar
        if isinstance(expr, DocumentValue):
            from .documents import value as document_value
            return document_value(self, expr)  # a new document, the text of the PDF "report.pdf"
        if isinstance(expr, SpeechValue):
            from .speech import value as speech_value
            return speech_value(self, expr)  # the words in clip, note translated into Hindi
        if isinstance(expr, VisionValue):
            from .vision import value as vision_value
            return vision_value(self, expr)  # a picture from "photo.jpg", the faces in photo
        if isinstance(expr, HealthValue) or (isinstance(expr, SignalValue) and expr.op == "health part"):
            from .healthcare import value as health_value
            return health_value(self, expr)  # a heart signal from "100.hea", the beats in ecg
        if isinstance(expr, CloudValue):
            from .cloud import value as cloud_value
            return cloud_value(self, expr)  # a cloud copy of "notes.txt", the result of counter on f
        if isinstance(expr, MapValue):
            from .maps import value as map_value
            return map_value(self, expr)  # the place "Paris", the route from a to b
        if isinstance(expr, MusicValue):
            from .music import value as music_value
            return music_value(self, expr)  # a note "A4" for 2 beats, the pitch of clip
        if isinstance(expr, JsonValue) or (isinstance(expr, (FieldRef, Item, Length, FieldsOf, KindOf)) and getattr(
                expr.record if isinstance(expr, FieldRef) else expr.items if isinstance(expr, Item) else expr.operand,
                "kind", None) == JSON):
            from .json_reading import value as json_value
            return json_value(self, expr)  # the JSON in page, data's name, item 2 of data, data as text
        if isinstance(expr, SignalValue):
            from .signals import value as signal_value
            return signal_value(self, expr)  # a tone of 440 hertz for 2 seconds, the events in clip
        if isinstance(expr, BinaryOp) and str(expr.kind) == "sound":
            from .signals import arithmetic as sound_arithmetic
            return sound_arithmetic(self, expr)  # a plus b, a joined with b, a times 0.5
        if isinstance(expr, SecurityValue):
            from .security import value as security_value
            return security_value(self, expr)  # encrypt "hi" with the password p, a new key pair
        if isinstance(expr, DesignValue):
            from .design import value as design_value
            return design_value(self, expr)  # a box 10 by 20 by 5 millimetres, the volume of part
        if isinstance(expr, BinaryOp) and str(expr.kind) == "shape":
            from .design import combine
            return combine(self, expr)  # plate plus post, plate minus peg
        if isinstance(expr, _SCIENCE_FORMS) and (made := science_value(self, expr)) is not None:
            return made  # the derivative of f, x squared plus 1 (algebra), a satellite from tle
        if self.controls and isinstance(expr, FieldRef) and (shown := self.control_value(expr)) is not None:
            return shown  # display's text, basket's choice
        kind = _checked(expr.kind)
        match expr:
            case NumberLiteral(value=float(), written=str() as written) if self.exact:
                from decimal import Decimal
                return Constant(kind, Decimal(written))  # 0.10 keeps its two places
            case TextLiteral(value=v) | NumberLiteral(value=v) | YesNoLiteral(value=v):
                return Constant(kind, v)
            case NameRef(name=name) if name in self.lazy:  # used as a list: the rest of the answers made now
                lazy = self.lazy[name]
                top, pull, done = self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                self.out.append(ins.Branch(NamedValue(lazy["finished"], Kind.YES_NO), done, pull))
                self.out.append(ins.Label(pull))
                self.next_answer(lazy)
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(done))
                return lazy["made"]
            case NameRef(name=name) if self.in_sentence and name in self.constants:
                return self.value(self.constants[name])  # a taught sentence works out the fixed value itself
            case NameRef(name=name):
                return NamedValue(name, kind)
            case AsHuge(operand=operand):
                return self.as_kind(self.value(operand), Kind.HUGE)
            case WholePart(operand=BinaryOp(op="divide", left=left, right=right)) if kind is Kind.HUGE:
                return self.huge_division("huge_whole_divide", kind, left, right, expr)
            case BinaryOp(worked_out=int() as answer):
                return Constant(Kind.HUGE, answer)
            case BinaryOp(op="remainder", left=left, right=right) if Kind.HUGE in (left.kind, right.kind) and \
                    kind is Kind.WHOLE:
                return self.huge_division("huge_remainder", kind, left, right, expr)
            case BinaryOp(op="power", left=left, right=right) if kind is Kind.HUGE:
                exponent = self.value(right)
                line = expr.line
                if not (isinstance(exponent, Constant) and exponent.value >= 0):
                    zero = self.temporary(Kind.YES_NO)
                    fine, wrong = self.label(), self.label()
                    self.out.append(ins.Compare(zero, "at least", exponent, Constant(Kind.WHOLE, 0)))
                    self.out.append(ins.Branch(zero, fine, wrong))
                    self.out.append(ins.Label(wrong))
                    self.out.append(ins.Stop(f"{line.where}: '{line.text}'. A huge number to a negative power isn't a "
                                             f"whole number."))
                    self.out.append(ins.Label(fine))
                return self.text_tool("huge_power", kind, self.as_kind(self.value(left), kind), exponent)
            case BinaryOp(op=op, left=left, right=right) if kind is Kind.HUGE:
                return self.text_tool(f"huge_{op}", kind, self.as_kind(self.value(left), kind),
                                      self.as_kind(self.value(right), kind))
            case Compare(op=op, left=left, right=right) if Kind.HUGE in (left.kind, right.kind) and \
                    Kind.DECIMAL not in (left.kind, right.kind) and op not in ("in", "not in"):
                order = self.text_tool("huge_compare", Kind.WHOLE, self.as_kind(self.value(left), Kind.HUGE),
                                       self.as_kind(self.value(right), Kind.HUGE))
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(target, op, order, Constant(Kind.WHOLE, 0)))
                return target
            case MatrixLiteral(rows=rows):
                target = self.temporary(kind)
                made_rows = []
                for row in rows:
                    made = self.temporary(kind.item)
                    self.out.append(ins.MakeList(made, tuple(self.as_kind(self.value(i), kind.number) for i in row)))
                    made_rows.append(made)
                self.out.append(ins.MakeList(target, tuple(made_rows)))
                return target
            case BinaryOp(op=op, left=left, right=right) if isinstance(kind, MatrixKind):
                line = expr.line
                decimal = Constant(Kind.WHOLE, 1 if kind.number is Kind.DECIMAL else 0 if self.wrapping else 2)
                if decimal.value == 2 and not (self.exact or self.strict):  # (its overflow message says the line)
                    self.out.append(ins.ExactWhere(f"{line.where}: '{line.text}'. "))
                sides = []
                for side in (left, right):
                    value = self.value(side)
                    if isinstance(value.kind, MatrixKind):
                        sides.append(self.as_kind(value, kind))
                    else:  # a number: every number in the matrix is multiplied by it
                        sides.append(self.as_kind(value, kind.number))
                if not isinstance(sides[0].kind, MatrixKind):
                    sides.reverse()  # 2 times a is a times 2
                if not isinstance(sides[1].kind, MatrixKind):
                    return self.text_tool("matrix_scale", kind, sides[0], sides[1] if kind.number is Kind.WHOLE else
                                          self.text_tool("decimal_bits", Kind.WHOLE, sides[1]), decimal)
                said = (f"{line.where}: '{line.text}'. "
                        + ("To multiply two matrices, the first must have as many columns as the second has rows "
                           "(%lld and %lld here)." if op == "times" else
                           "To add or take away matrices, they must be the same size."))
                return self.text_tool(f"matrix_{op}", kind, sides[0], sides[1], decimal, Constant(Kind.TEXT, said))
            case Imaginary(value=value):
                return Constant(Kind.COMPLEX, complex(0, value))
            case ComplexPart(operand=operand, imaginary=imaginary):
                number = self.as_kind(self.value(operand), Kind.COMPLEX)
                return self.text_tool("complex_part", Kind.DECIMAL, number, Constant(Kind.WHOLE, int(imaginary)))
            case Negate(operand=operand) if kind is Kind.HUGE:
                return self.text_tool("huge_minus", kind, Constant(Kind.HUGE, 0), self.value(operand))
            case Negate(operand=operand) if kind is Kind.COMPLEX:
                return self.text_tool("complex_minus", kind, Constant(Kind.COMPLEX, complex(0, 0)),
                                      self.as_kind(self.value(operand), kind))
            case Negate(operand=operand) if not self.wrapping and kind is Kind.WHOLE:  # minus the smallest: too big
                return self.calculate("minus", Constant(Kind.WHOLE, 0), self.value(operand), kind,
                                      *self.overflow_messages(expr.line))
            case Negate(operand=operand):
                target = self.temporary(kind)
                self.out.append(ins.Negate(target, self.as_kind(self.value(operand), kind)))
                return target
            case Call():
                return self.call(expr)
            case SentenceRef():
                return Constant(kind, 0)  # which sentence is known from its kind: nothing to keep
            case NothingLiteral():
                return Constant(Kind.NOTHING, None)
            case OrIfNothing(value=value, default=default):
                chosen, yes, no, done = self.hidden_name("value"), self.label(), self.label(), self.label()
                if isinstance(value.kind, MaybeKind):
                    held = self.value(value)
                    has = self.temporary(Kind.YES_NO)
                    self.out.append(ins.IsSomething(has, held))
                else:  # a name that may hold nothing
                    held, has = None, NamedValue(has_value(value.name), Kind.YES_NO)
                self.out.append(ins.Branch(has, yes, no))
                self.out.append(ins.Label(yes))
                if held is not None:
                    inner = self.temporary(value.kind.inner)
                    self.out.append(ins.Unwrap(inner, held))
                else:
                    inner = self.value(value)
                self.out.append(ins.StoreName(chosen, self.as_kind(self.owned(inner), kind)))
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(no))
                self.out.append(ins.StoreName(chosen, self.as_kind(self.owned(self.value(default)), kind)))
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(done))
                return NamedValue(chosen, kind)
            case FieldRef() if (made := self.web_field(expr)) is not None:  # the form's guest, request's path
                return made
            case FieldRef(record=record, field=field) if isinstance(record.kind, MaybeKind):
                owner = self.value(record)  # read through a field that can be nothing
                answer, yes, no, done = self.hidden_name("through"), self.label(), self.label(), self.label()
                has = self.temporary(Kind.YES_NO)
                self.out.append(ins.IsSomething(has, owner))
                self.out.append(ins.Branch(has, yes, no))
                self.out.append(ins.Label(yes))
                inner = self.temporary(record.kind.inner)
                self.out.append(ins.Unwrap(inner, owner))
                index, field_kind = record.kind.inner.field(field)
                got = self.temporary(field_kind)
                self.out.append(ins.GetField(got, inner, index))
                self.out.append(ins.StoreName(answer, self.as_kind(got, kind)))
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(no))
                self.out.append(ins.StoreName(answer, Constant(kind, None)))
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(done))
                return NamedValue(answer, kind)
            case OptionLiteral():
                target = self.temporary(kind)  # a kind with no fields: 'a no'
                self.out.append(ins.MakeRecord(target, ()))
                return target
            case Compare(op=op, left=left, right=OptionLiteral() as option):
                same = self.is_option(self.value(left), option.kind)
                if op == "is":
                    return same
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Not(target, same))
                return target
            case WholePart(operand=BinaryOp(op="divide", left=left, right=right) as division) if (
                    left.kind is Kind.WHOLE and right.kind is Kind.WHOLE):
                line = division.line
                stop = (f"{line.where}: '{line.text}'. I can't divide by zero: "
                        f"'{line.text_at(right.span)}' is 0 here. Make sure it isn't 0 before dividing.")
                too_big = "" if self.wrapping else self.overflow_messages(line)[1]
                return self.calculate("whole_divide", self.value(left), self.value(right), Kind.WHOLE, stop, too_big)
            case WholePart(operand=operand) if operand.kind in (Kind.WHOLE, Kind.HUGE):
                return self.value(operand)  # already whole
            case WholePart(operand=operand):
                return self.to_whole(self.as_kind(self.value(operand), Kind.DECIMAL), expr.line)
            case Choose(when_yes=when_yes, condition=condition, when_no=when_no):
                chosen = self.hidden_name("chosen")
                yes, no, done = self.label(), self.label(), self.label()
                self.out.append(ins.Branch(self.value(condition), yes, no))
                for label, value in ((yes, when_yes), (no, when_no)):
                    self.out.append(ins.Label(label))
                    self.out.append(ins.StoreName(chosen, self.as_kind(self.owned(self.value(value)), kind)))
                    self.out.append(ins.Jump(done))
                self.out.append(ins.Label(done))
                return NamedValue(chosen, kind)
            case TextChange(op=op, text=text):
                return self.text_tool(op, Kind.TEXT, self.value(text))
            case Replace(text=text, old=old, new=new):
                return self.text_tool("replace", Kind.TEXT, self.value(text), self.value(old), self.value(new))
            case DecimalPlaces(number=number, places=places) if number.kind is Kind.WHOLE:
                return self.text_tool("whole_places", Kind.TEXT, self.value(number), self.value(places))
            case DecimalPlaces(number=number, places=places):
                return self.text_tool("decimal_places", Kind.TEXT, self.as_kind(self.value(number), Kind.DECIMAL),
                                      self.value(places))
            case Split(text=text, separator=separator, mode=mode):
                modes = {"plain": 0, "words": 1, "lines": 2}
                return self.text_tool("split", kind, self.value(text), self.value(separator),
                                      Constant(Kind.WHOLE, modes[mode]))
            case RandomWhole(low=low, high=high):
                ends = []
                for end in (low, high):
                    value = self.value(end)
                    if value.kind is Kind.DECIMAL:  # an answer from ask: it must be whole
                        whole = self.temporary(Kind.WHOLE)
                        line = expr.line.text.replace("{", "{{").replace("}", "}}")
                        self.out.append(ins.ToWhole(whole, value, f"{expr.line.where}: '{line}'. "
                                                    f"I can't pick between {{}}: use whole numbers."))
                        value = whole
                    ends.append(value)
                return self.text_tool("random_whole", Kind.WHOLE, *ends)
            case RandomItem(items=items):
                chosen = self.value(items)
                length = self.temporary(Kind.WHOLE)
                self.out.append(ins.ListLength(length, chosen))
                position = self.text_tool("random_whole", Kind.WHOLE, Constant(Kind.WHOLE, 1), length)
                target = self.temporary(kind)
                line = expr.line
                self.out.append(ins.ListItem(target, chosen, position,
                                             f"{line.where}: '{line.text.replace('%', '%%')}'. The list is "
                                             f"empty (picked %lld of %lld), so there is nothing to pick."))
                return target
            case NumberIn(text=text):
                answer = self.text_tool("number_in", Kind.DECIMAL, self.value(text))
                self.after_risky()  # fails if the text isn't a number
                return answer
            case ChoiceLiteral(option=option):
                return Constant(kind, option)  # a choice is kept as its own word
            case RecordLiteral(fields=fields):
                given = {name: value for name, value, _ in fields}
                target = self.temporary(kind)
                values = tuple(self.as_kind(self.owned(self.value(given[f])), k) for f, k in kind.fields)
                self.out.append(ins.MakeRecord(target, values))
                return target
            case FieldRef(record=record, field=field):
                owner = self.value(record)
                index, _ = owner.kind.field(field)
                if (owner.kind.type_name, field) in _READINGS:
                    self.reading_is_there(owner)
                target = self.temporary(kind)
                self.out.append(ins.GetField(target, owner, index))
                return target
            case TableLiteral(entries=entries):
                target = self.temporary(kind)
                made = tuple((self.as_kind(self.value(k), kind.key), self.as_kind(self.owned(self.value(v)), kind.value))
                             for k, v in entries)
                self.out.append(ins.MakeTable(target, made))
                return target
            case Lookup(table=table, key=key):
                looked_in = self.value(table)
                target = self.temporary(kind)
                name = expr.line.text_at(table.span)
                self.out.append(ins.TableGet(target, looked_in, self.as_kind(self.value(key), looked_in.kind.key), name))
                self.after_risky()  # there may be no value for that key
                return target
            case KeysOf(table=table, values=values):
                target = self.temporary(kind)
                self.out.append(ins.TableKeys(target, self.value(table), values))
                return target
            case Take(which=which, items=items, field=field):
                taken_from = self.value(items)
                index = taken_from.kind.item.field(field)[0] if field is not None else None
                target = self.temporary(kind)
                line = expr.line
                self.out.append(ins.TakeItem(target, taken_from, which, index,
                                             f"{line.where}: '{line.text}'. There is nothing to take: "
                                             f"'{line.text_at(items.span)}' is empty."))
                return target
            case TypedWords():
                return self.text_tool("typed_words", kind)
            case NextKey():
                return self.text_tool("next_key", kind)
            case Bytes(operand=operand, to_text=False):
                return self.text_tool("bytes_of", kind, self.value(operand))
            case Bytes(operand=operand, to_text=True):
                line = expr.line
                return self.text_tool("text_from_bytes", kind, self.value(operand), Constant(
                    Kind.TEXT, f"{line.where}: '{line.text}'. A byte is a whole number from 0 to 255, not %g."))
            case Matches(text=text, negated=negated, find_all=find_all, dfa=dfa):
                target = self.temporary(kind)
                self.out.append(ins.PatternMatch(target, self.value(text), dfa, find_all))
                if not negated:
                    return target
                opposite = self.temporary(Kind.YES_NO)
                self.out.append(ins.Not(opposite, target))
                return opposite
            case AiValue(op=op, values=values):
                return self.ai_call(op, values, expr)
            case FolderFiles(path=path):
                files = self.text_tool("folder_files", kind, self.value(path))
                self.after_risky()  # there may be no such folder
                return files
            case PathExists(path=path, folder=folder):
                return self.text_tool("path_exists", Kind.YES_NO, self.value(path), Constant(Kind.WHOLE, int(folder)))
            case Compare(op=op, left=left, right=right) if op in ("ends with", "starts with"):
                return self.text_tool(op.replace(" ", "_"), Kind.YES_NO, self.value(left), self.value(right))
            case Setting(name=name):
                return self.text_tool("setting", kind, Constant(Kind.TEXT, name))
            case InBase(number=number, base=base):
                return self.text_tool("in_base", Kind.TEXT, self.value(number), Constant(Kind.WHOLE, base))
            case KindOf(operand=operand) if isinstance(operand.kind, VariantKind):
                looked_at, chosen, done = self.value(operand), self.hidden_name("kind"), self.label()
                for option in operand.kind.options:
                    yes, no = self.label(), self.label()
                    self.out.append(ins.Branch(self.is_option(looked_at, option), yes, no))
                    self.out.append(ins.Label(yes))
                    self.out.append(ins.StoreName(chosen, Constant(Kind.TEXT, option.type_name)))
                    self.out.append(ins.Jump(done))
                    self.out.append(ins.Label(no))
                self.out.append(ins.Label(done))
                return NamedValue(chosen, Kind.TEXT)
            case KindOf(operand=operand):
                described = Constant(Kind.TEXT, kind_name(operand.kind))
                if not (isinstance(operand, NameRef) and operand.name in self.maybe):
                    return described
                chosen, has, has_not, done = self.hidden_name("kind"), self.label(), self.label(), self.label()
                self.out.append(ins.Branch(NamedValue(has_value(operand.name), Kind.YES_NO), has, has_not))
                for label, text in ((has, described), (has_not, Constant(Kind.TEXT, "nothing"))):
                    self.out.append(ins.Label(label))
                    self.out.append(ins.StoreName(chosen, text))
                    self.out.append(ins.Jump(done))
                self.out.append(ins.Label(done))
                return NamedValue(chosen, Kind.TEXT)
            case FieldsOf(operand=operand):
                target = self.temporary(kind)
                self.out.append(ins.MakeList(target, tuple(Constant(Kind.TEXT, f) for f, _ in operand.kind.fields)))
                return target
            case CopyOf(operand=operand):
                copied = self.value(operand)  # a value of its own, with copies of everything inside it
                if not isinstance(copied.kind, (ListKind, RecordKind, TableKind, VariantKind, MaybeKind)):
                    return copied
                target = self.temporary(copied.kind)
                self.out.append((ins.CopyRecord if isinstance(copied.kind, (RecordKind, VariantKind, MaybeKind))
                                 else ins.CopyList)(target, copied))
                return target
            case AsJson(operand=operand):
                target = self.temporary(Kind.TEXT)
                self.out.append(ins.ToJson(target, self.value(operand)))
                return target
            case DateLiteral(days=days):
                return Constant(Kind.DATE, days)
            case DateNow(what=what):
                return self.text_tool("today" if what == "today" else "time_now", kind)
            case DatePart(part=part, date=date):
                return self.text_tool(f"date_{part}", kind, self.value(date))
            case Days(count=count, per=per):
                days = self.value(count)
                return days if per == 1 else self.calculate("times", days, Constant(Kind.WHOLE, per), Kind.WHOLE)
            case DaysBetween(first=first, last=last):
                start_day, end_day = self.value(first), self.value(last)
                return self.calculate("minus", _retyped(end_day, Kind.WHOLE), _retyped(start_day, Kind.WHOLE), Kind.WHOLE)
            case BinaryOp(op=op, left=left, right=right) if kind is Kind.COMPLEX:
                left_value, right_value = self.as_kind(self.value(left), kind), self.as_kind(self.value(right), kind)
                if op == "divide":  # dividing by 0 (0 + 0i) stops, as with other numbers (it gave nan + nani)
                    size, zero = self.text_tool("complex_abs", Kind.DECIMAL, right_value), self.temporary(Kind.YES_NO)
                    stop, fine = self.label(), self.label()
                    self.out.append(ins.Compare(zero, "is", size, Constant(Kind.DECIMAL, 0.0)))
                    self.out.append(ins.Branch(zero, stop, fine))
                    self.out.append(ins.Label(stop))
                    line = expr.line
                    self.out.append(ins.Stop(f"{line.where}: '{line.text}'. I can't divide by zero: "
                                             f"'{line.text_at(right.span)}' is 0 here. Make sure it isn't 0 before "
                                             f"dividing."))
                    self.out.append(ins.Label(fine))
                return self.text_tool(f"complex_{op}", kind, left_value, right_value)
            case Compare(op=op, left=left, right=right) if Kind.COMPLEX in (left.kind, right.kind):
                same = self.text_tool("complex_equal", Kind.YES_NO, self.as_kind(self.value(left), Kind.COMPLEX),
                                      self.as_kind(self.value(right), Kind.COMPLEX))
                if op == "is":
                    return same
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Not(target, same))
                return target
            case BinaryOp(op=op, left=left, right=right) if kind is Kind.DATE:
                day, moved = self.value(left), self.value(right)
                return self.calculate(op, day, moved, Kind.DATE)
            case MathsFunction(name=name, operand=operand) if kind is Kind.COMPLEX or operand.kind is Kind.COMPLEX:
                number = self.as_kind(self.value(operand), Kind.COMPLEX)
                return self.text_tool("complex_sqrt" if name == "sqrt" else "complex_abs", kind, number)
            case MathsFunction(name=name, operand=operand, radians=radians):
                number = self.value(operand)
                if name == "abs" and kind is Kind.HUGE:
                    return self.text_tool("huge_abs", kind, number)
                if name == "abs" and kind is Kind.WHOLE and not self.wrapping:  # 0 minus it overflows just when its
                    self.calculate("minus", Constant(Kind.WHOLE, 0), number, kind,  # absolute value would
                                   *self.overflow_messages(expr.line))
                if name == "abs":
                    target = self.temporary(kind)
                    self.out.append(ins.MathsFunction(target, "abs", number))
                    return target
                number = self.as_kind(number, Kind.DECIMAL)
                if name in ("sin", "cos", "tan") and not radians:  # in degrees: exact at 0, 90, 180, ...
                    return self.text_tool("trig_degrees", Kind.DECIMAL, number,
                                          Constant(Kind.WHOLE, ("sin", "cos", "tan").index(name)))
                line = expr.line
                said = line.text.replace("%", "%%")
                stop = {"sqrt": f"{line.where}: '{said}'. A negative number (%g) has no square root.",
                        "log10": f"{line.where}: '{said}'. Only a number more than 0 has a logarithm (not %g).",
                        "ln": f"{line.where}: '{said}'. Only a number more than 0 has a logarithm (not %g)."}
                target = self.temporary(Kind.DECIMAL)
                self.out.append(ins.MathsFunction(target, name, number, stop.get(name, "")))
                return target
            case Round(operand=operand, how=how) if how != "places" and operand.kind in (Kind.WHOLE, Kind.HUGE):
                return self.value(operand)  # a whole number rounded is itself
            case Round(operand=operand, how=how, places=places):
                number = self.as_kind(self.value(operand), Kind.DECIMAL)
                if how == "places":
                    return self.text_tool("round_places", Kind.DECIMAL, number, self.value(places))
                target = self.temporary(Kind.DECIMAL)
                self.out.append(ins.MathsFunction(target, {"nearest": "round", "up": "ceil", "down": "floor"}[how], number))
                return self.to_whole(target, expr.line)
            case CountEach(items=items):
                target = self.temporary(kind)
                self.out.append(ins.CountItems(target, self.value(items)))
                return target
            case ListTotal(items=items, average=average):
                return self.list_total(self.value(items), average, kind)
            case BuildList(each=each, name=name, source=source, together=True):
                looked_through = self.value(source)
                if isinstance(looked_through.kind, TableKind):
                    keys = self.temporary(looked_through.kind.keys)
                    self.out.append(ins.TableKeys(keys, looked_through))
                    looked_through = keys
                each_list = self.hidden_name("list")
                self.out.append(ins.StoreName(each_list, looked_through))
                length = self.temporary(Kind.WHOLE)
                self.out.append(ins.ListLength(length, NamedValue(each_list, looked_through.kind)))
                made, kept = self.text_tool("list_sized", kind, length), self.hidden_name("made")
                self.out.append(ins.StoreName(kept, made))
                item_kind = looked_through.kind.item if looked_through.kind.item is not Kind.NOTHING else Kind.WHOLE

                def item_steps(next_item: int) -> None:
                    answer = self.as_kind(self.owned(self.value(each)), kind.item)
                    self.out.append(ins.ListPut(NamedValue(kept, kind), NamedValue(self.position, Kind.WHOLE), answer))

                self.spread(NamedValue(each_list, looked_through.kind), name, item_kind, item_steps)
                return NamedValue(kept, kind)
            case BuildList(each=each, name=name, source=source):
                made = self.temporary(kind)
                self.out.append(ins.MakeList(made, ()))
                kept = self.hidden_name("made")
                self.out.append(ins.StoreName(kept, made))
                looked_through = self.value(source)
                if isinstance(looked_through.kind, TableKind):
                    keys = self.temporary(looked_through.kind.keys)
                    self.out.append(ins.TableKeys(keys, looked_through))
                    looked_through = keys
                each_list = self.hidden_name("list")
                self.out.append(ins.StoreName(each_list, looked_through))
                length, position = self.hidden_name("length"), self.hidden_name("position")
                counted = self.temporary(Kind.WHOLE)
                self.out.append(ins.ListLength(counted, NamedValue(each_list, looked_through.kind)))
                self.out.append(ins.StoreName(length, counted))
                self.out.append(ins.StoreName(position, Constant(Kind.WHOLE, 1)))
                top, inside, end = self.label(), self.label(), self.label()
                self.out.append(ins.Label(top))
                more = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(more, "at most", NamedValue(position, Kind.WHOLE), NamedValue(length, Kind.WHOLE)))
                self.out.append(ins.Branch(more, inside, end))
                self.out.append(ins.Label(inside))
                item_kind = looked_through.kind.item if looked_through.kind.item is not Kind.NOTHING else Kind.WHOLE
                item = self.temporary(item_kind)
                self.out.append(ins.ListItem(item, NamedValue(each_list, looked_through.kind), NamedValue(position, Kind.WHOLE), ""))
                self.out.append(ins.StoreName(name, item))  # the list's own item, as in for each
                self.out.append(ins.ListAdd(NamedValue(kept, kind), self.as_kind(self.owned(self.value(each)), kind.item)))
                added = self.calculate("plus", NamedValue(position, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
                self.out.append(ins.StoreName(position, added))
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
                return NamedValue(kept, kind)
            case Every(name=name, source=source, condition=condition):
                found = self.temporary(kind)
                self.out.append(ins.MakeList(found, ()))
                kept = self.hidden_name("found")
                self.out.append(ins.StoreName(kept, found))
                looked_through = (self.value(source) if source is not None else
                                  self.stored_records(expr) if self.keeps_records else  # (asked of the database)
                                  NamedValue(f"remembered {kind.item.type_name}", ListKind(kind.item)))
                each = self.hidden_name("list")
                self.out.append(ins.StoreName(each, looked_through))
                length, position = self.hidden_name("length"), self.hidden_name("position")
                counted = self.temporary(Kind.WHOLE)
                self.out.append(ins.ListLength(counted, NamedValue(each, looked_through.kind)))
                self.out.append(ins.StoreName(length, counted))
                self.out.append(ins.StoreName(position, Constant(Kind.WHOLE, 1)))
                top, inside, keep, next_round, end = (self.label() for _ in range(5))
                self.out.append(ins.Label(top))
                more = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(more, "at most", NamedValue(position, Kind.WHOLE), NamedValue(length, Kind.WHOLE)))
                self.out.append(ins.Branch(more, inside, end))
                self.out.append(ins.Label(inside))
                item = self.temporary(looked_through.kind.item if looked_through.kind.item is not Kind.NOTHING else Kind.WHOLE)
                self.out.append(ins.ListItem(item, NamedValue(each, looked_through.kind), NamedValue(position, Kind.WHOLE), ""))
                self.out.append(ins.StoreName(name, self.as_kind(item, kind.item)))  # the list's own item, as in for each
                if condition is not None:
                    self.out.append(ins.Branch(self.value(condition), keep, next_round))
                self.out.append(ins.Label(keep))
                self.out.append(ins.ListAdd(NamedValue(kept, kind), self.owned(NamedValue(name, kind.item))))
                self.out.append(ins.Label(next_round))
                added = self.calculate("plus", NamedValue(position, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
                self.out.append(ins.StoreName(position, added))
                self.out.append(ins.Jump(top))
                self.out.append(ins.Label(end))
                return NamedValue(kept, kind)
            case Sort(items=items, field=field, largest_first=largest_first):
                sorted_list = self.temporary(kind)
                index = kind.item.field(field)[0] if field is not None else None
                self.out.append(ins.SortList(sorted_list, self.value(items), index, largest_first))
                return sorted_list
            case Position(item=item, items=items):
                looked_in, looked_for = self.value(items), self.value(item)
                if isinstance(looked_in.kind, ListKind) and looked_in.kind.item is Kind.DECIMAL:
                    looked_for = self.as_kind(looked_for, Kind.DECIMAL)
                target = self.temporary(Kind.WHOLE)
                self.out.append(ins.Position(target, looked_in, looked_for))
                return target
            case Slice(first=first, last=last, items=items):
                line = expr.line
                edges = []
                for edge in (first, last):
                    value = self.value(edge)
                    if value.kind is Kind.DECIMAL:
                        whole = self.temporary(Kind.WHOLE)
                        said = line.text.replace("{", "{{").replace("}", "}}")
                        self.out.append(ins.ToWhole(whole, value, f"{line.where}: '{said}'. There is no item {{}}: "
                                                    f"items are counted in whole numbers."))
                        value = whole
                    edges.append(value)
                if items.kind is Kind.TEXT:
                    return self.text_tool("text_slice", Kind.TEXT, self.value(items), edges[0], edges[1], Constant(
                        Kind.TEXT, f"{line.where}: '{line.text.replace('%', '%%')}'. Letters %lld to %lld aren't "
                                   f"all in the text, which has %lld letters."), Constant(Kind.WHOLE, 0))
                target = self.temporary(kind)
                self.out.append(ins.ListSlice(target, self.value(items), edges[0], edges[1],
                                              f"{line.where}: '{line.text.replace('%', '%%')}'. Items %lld to %lld "
                                              f"aren't all in the list, which has %lld items."))
                return target
            case SetLiteral(items=items):
                target = self.temporary(kind)
                self.out.append(ins.MakeList(target, tuple(self.as_kind(self.owned(self.value(i)), kind.item) for i in items)))
                return target
            case ChannelLiteral():
                return self.text_tool("channel_new", kind)
            case CCall():
                return self.c_call(expr, kind)
            case BuildingFor(target=target):
                return Constant(Kind.YES_NO, target == self.target)
            case PinIsOn(pin=pin, on=on):
                if self.target != "arduino":  # a computer's pins are always off
                    return Constant(Kind.YES_NO, not on)
                return self.text_tool("pin_is_on" if on else "pin_is_off", Kind.YES_NO, self.value(pin))
            case NextMessage(channel=channel, line=line):
                target = self.temporary(kind)
                said = line.text_at(channel.span) if channel.span else "the channel"
                self.out.append(ins.ChannelTake(target, self.value(channel),
                                                f"Nothing more can arrive on '{said}': it is empty, and nothing "
                                                f"else is running that could send to it."))
                self.after_risky()
                return target
            case ListLiteral(items=items):
                target = self.temporary(kind)
                item_kind = kind.item
                self.out.append(ins.MakeList(target, tuple(self.as_kind(self.owned(self.value(i)), item_kind) for i in items)))
                return target
            case Length(operand=operand):
                target = self.temporary(Kind.WHOLE)
                measured = self.value(operand)
                if measured.kind is Kind.TEXT:
                    self.out.append(ins.TextLength(target, measured))
                else:
                    self.out.append(ins.ListLength(target, measured))
                return target
            case Item(position=position, items=items) if id(expr) in self.direct:
                target = self.temporary(items.kind.item if expr.then else kind)
                self.out.append(ins.DataGet(target, NamedValue(self.direct[id(expr)], Kind.TEXT), self.value(position)))
                for field_name in expr.then:
                    index, inner = target.kind.field(field_name)
                    part = self.temporary(inner)
                    self.out.append(ins.GetField(part, target, index))
                    target = part
                return target
            case Item(position=position, items=items):
                line = expr.line
                said = line.text.replace("%", "%%")
                where = self.value(position)
                if where.kind is Kind.DECIMAL:
                    whole = self.temporary(Kind.WHOLE)
                    self.out.append(ins.ToWhole(whole, where, f"{line.where}: '{said.replace('{', '{{').replace('}', '}}')}'"
                                                f". There is no item {{}}: items are counted in whole numbers."))
                    where = whole
                if items.kind is Kind.TEXT:  # one letter
                    return self.text_tool("text_slice", Kind.TEXT, self.value(items), where, where, Constant(
                        Kind.TEXT, f"{line.where}: '{said}'. There is no letter %lld: the text has %lld letters."),
                        Constant(Kind.WHOLE, 1))
                target = self.temporary(items.kind.item if expr.then else kind)
                self.out.append(ins.ListItem(target, self.value(items), where,
                                             f"{line.where}: '{said}'. There is no item %lld: the list has %lld "
                                             f"items. Check the length first, with 'the length of'."))
                for field_name in expr.then:  # item 2 of planets's x
                    index, inner = target.kind.field(field_name)
                    part = self.temporary(inner)
                    self.out.append(ins.GetField(part, target, index))
                    target = part
                return target
            case Not(operand=operand):
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Not(target, self.value(operand)))
                return target
            case Compare(op=op, left=left, right=right) if NothingLiteral in (type(left), type(right)):
                other = right if isinstance(left, NothingLiteral) else left
                if isinstance(other.kind, MaybeKind):
                    has = self.temporary(Kind.YES_NO)
                    self.out.append(ins.IsSomething(has, self.value(other)))
                elif isinstance(other, NameRef) and other.name in self.maybe:
                    has = NamedValue(has_value(other.name), Kind.YES_NO)
                else:  # nothing, or a value that is never nothing
                    has = Constant(Kind.YES_NO, not isinstance(other, NothingLiteral))
                if op == "is not":
                    return has
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Not(target, has))
                return target
            case Compare(op=op, left=left, right=right) if op in ("in", "not in"):
                container, item = self.value(right), self.value(left)
                if isinstance(container.kind, TableKind):
                    item = self.as_kind(item, container.kind.key) if container.kind.key is Kind.DECIMAL else item
                elif isinstance(container.kind, ListKind) and container.kind.item is Kind.DECIMAL:
                    item = self.as_kind(item, Kind.DECIMAL)
                elif isinstance(container.kind, ListKind) and container.kind.item is Kind.WHOLE and item.kind is Kind.DECIMAL:
                    container = self.as_kind(container, ListKind(Kind.DECIMAL))
                if isinstance(container.kind, ListKind) and container.kind.item is Kind.HUGE:
                    found = self.huge_in_list(self.as_kind(item, Kind.HUGE), container)
                else:
                    found = self.temporary(Kind.YES_NO)
                    self.out.append(ins.Contains(found, container, item))
                if op == "in":
                    return found
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Not(target, found))
                return target
            case Compare(op=op, left=left, right=right) if isinstance(left.kind, (ListKind, RecordKind, TableKind)):
                # Two lists (records, tables) are the same if they hold the same: compared as JSON, which writes
                # every item unmistakably (text in quotes). Whole numbers in one and decimals in the other: decimals.
                from ..checker.checker import widens
                wider = right.kind if widens(right.kind, left.kind) and right.kind != left.kind else left.kind
                texts = []
                for side in (left, right):
                    made = self.temporary(Kind.TEXT)
                    self.out.append(ins.ToJson(made, self.as_kind(self.value(side), wider)))
                    texts.append(made)
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(target, op, *texts))
                return target
            case Compare(op=op, left=left, right=right):
                left_value, right_value = self.value(left), self.value(right)
                if Kind.DECIMAL in (left_value.kind, right_value.kind):
                    left_value = self.as_kind(left_value, Kind.DECIMAL)
                    right_value = self.as_kind(right_value, Kind.DECIMAL)
                target = self.temporary(Kind.YES_NO)
                self.out.append(ins.Compare(target, op, left_value, right_value))
                return target
            case Logic(op=op, left=left, right=right):
                # The right side is only worked out when it can change the answer.
                answer = self.hidden_name(op)
                self.out.append(ins.StoreName(answer, self.value(left)))
                right_side, done = self.label(), self.label()
                if op == "and":
                    self.out.append(ins.Branch(NamedValue(answer, Kind.YES_NO), right_side, done))
                else:
                    self.out.append(ins.Branch(NamedValue(answer, Kind.YES_NO), done, right_side))
                self.out.append(ins.Label(right_side))
                self.out.append(ins.StoreName(answer, self.value(right)))
                self.out.append(ins.Jump(done))
                self.out.append(ins.Label(done))
                return NamedValue(answer, Kind.YES_NO)
            case BinaryOp(op="join", left=left, right=right):
                # 'lines joined with code joined with ": " joined with ...': every piece is worked out first, in
                # order, then they are joined from the right, so the first (often long: text being built up) is
                # copied once, not once for each 'joined with'
                pieces = [right]
                while isinstance(left, BinaryOp) and left.op == "join":
                    pieces.append(left.right)
                    left = left.left
                pieces.append(left)
                texts = [self.as_text(self.text_or_value(piece)) for piece in reversed(pieces)]
                joined = texts[-1]
                for text in reversed(texts[:-1]):
                    joined = self.calculate("join", text, joined, kind)
                return joined
            case BinaryOp(op=op, left=left, right=right):
                left_value = self.as_kind(self.value(left), kind)
                right_value = self.as_kind(self.value(right), kind)
                stop = ""
                too_big = ""
                if op == "power" and kind is Kind.WHOLE:
                    stop = (f"{line_of(expr).where}: '{line_of(expr).text}'. A whole number to a negative "
                            f"power isn't a whole number. Write the first number as a decimal, for example 2.0, "
                            f"if you want a decimal answer.")
                    too_big = (f"{line_of(expr).where}: '{line_of(expr).text}'. The answer is too big for a "
                               f"whole number, which can go up to 9223372036854775807. Write the first number as a "
                               f"decimal, for example 2.0, for an approximate answer.")
                if not self.wrapping and op in ("plus", "minus", "times") and kind is Kind.WHOLE:
                    stop, too_big = self.overflow_messages(expr.line)  # past the largest (or smallest): stop
                if op.startswith("shift_"):
                    stop = (f"{expr.line.where}: '{expr.line.text}'. Bits can only be shifted by 0 to 63 places, not "
                            f"%g.")
                if op in ("divide", "remainder"):
                    line = expr.line
                    stop = (f"{line.where}: '{line.text}'. I can't divide by zero: "
                            f"'{line.text_at(right.span)}' is 0 here. Make sure it isn't 0 before dividing.")
                return self.calculate(op, left_value, right_value, kind, stop, too_big)
        raise TypeError(f"Translator has no rule for {type(expr).__name__}")

    def call(self, call: Call) -> Operand | None:
        if call.dispatch:
            return self.dispatch(call)
        instance = self.taught[call.instance]
        if instance.generator:  # (it runs alongside: it gets its own copy, which it can't change)
            given = self.owned(self.value(call.argument)) if instance.teach.param is not None else None
            return self.use(instance, given, call)
        places: list = []
        given = (self.give(instance, MAIN, call.argument, instance.kinds[0], places)
                 if instance.teach.param is not None else None)
        return self.use(instance, given, call, places)  # the sentence works on the real thing it is given

    def give(self, instance, key: str, expr, kind, places: list) -> Operand:
        """What a taught sentence is given for one input: the real thing (a sentence works on the real thing it
        is given, as 'for each' works on the list's own items). If its steps give the input a new value, it is
        given where the value is kept (a Place), and afterwards the new value goes back into the name, field or
        item it was given (noted in places)."""
        teach = instance.teach
        how = teach.changes.get(teach.param if key == MAIN else key)
        if how != "new":
            return self.as_kind(self.value(expr), kind)
        if isinstance(expr, NameRef) and _checked(expr.kind) == kind and expr.name not in self.constants:
            places.append((expr, None))
            return Place(expr.name, kind)
        hidden = self.hidden_name("given")
        self.out.append(ins.StoreName(hidden, self.as_kind(self.value(expr), kind)))
        if root_of(expr) is not None:  # (a field or an item of a list: the new value goes back there)
            places.append((expr, NamedValue(hidden, kind)))
        return Place(hidden, kind)

    def put_back(self, places: list) -> None:
        """After a taught sentence: the new values it gave its inputs go back where they came from."""
        for expr, held in places:
            if held is None:  # (it changed the name itself; a for-each name is also the list's item)
                self.write_back(expr.name, expr.kind)
            else:
                self.store_into(expr, held)

    def store_into(self, expr, value: Operand) -> None:
        """Put a value into a name, a field of a record, or an item of a list."""
        match expr:
            case NameRef(name=name):
                self.out.append(ins.StoreName(name, self.as_kind(value, _checked(expr.kind))))
                self.write_back(name, expr.kind)
            case FieldRef(record=record, field=field):
                owner = self.value(record)
                index, field_kind = owner.kind.field(field)
                self.out.append(ins.SetField(owner, index, self.as_kind(value, field_kind)))
            case Item(position=position, items=items):
                line = expr.line
                said = line.text.replace("%", "%%")
                where = self.value(position)
                if where.kind is Kind.DECIMAL:
                    whole = self.temporary(Kind.WHOLE)
                    braced = said.replace("{", "{{").replace("}", "}}")
                    self.out.append(ins.ToWhole(whole, where, f"{line.where}: '{braced}'. There is no item {{}}: "
                                                              f"items are counted in whole numbers."))
                    where = whole
                listed = self.value(items)
                message = f"{line.where}: '{said}'. There is no item %lld: the list has %lld items."
                if not expr.then:
                    self.out.append(ins.ListPut(listed, where, self.as_kind(value, listed.kind.item), message))
                    return
                record = self.temporary(listed.kind.item)  # item 2 of planets's x
                self.out.append(ins.ListItem(record, listed, where, message))
                for field_name in expr.then[:-1]:
                    index, inner = record.kind.field(field_name)
                    part = self.temporary(inner)
                    self.out.append(ins.GetField(part, record, index))
                    record = part
                index, field_kind = record.kind.field(expr.then[-1])
                self.out.append(ins.SetField(record, index, self.as_kind(value, field_kind)))
            case _:
                raise TypeError(f"A new value can't go into {type(expr).__name__}")

    def dispatch(self, call: Call) -> Operand | None:
        """Ask which kind of its variant the value is, and use the sentence for that kind."""
        given = self.value(call.argument)  # (the real thing: see give)
        kept = self.hidden_name("given")
        self.out.append(ins.StoreName(kept, given))
        tag = self.temporary(Kind.WHOLE)
        self.out.append(ins.RecordTag(tag, NamedValue(kept, given.kind)))
        kinds = {self.taught[i].result_kind for _, i in call.dispatch}
        result_kind = Kind.DECIMAL if Kind.DECIMAL in kinds else next(iter(kinds))
        answer, done = self.hidden_name("answer"), self.label()
        for option_tag, instance_id in call.dispatch:
            instance = self.taught[instance_id]
            this, other, same = self.label(), self.label(), self.temporary(Kind.YES_NO)
            self.out.append(ins.Compare(same, "is", tag, Constant(Kind.WHOLE, option_tag)))
            self.out.append(ins.Branch(same, this, other))
            self.out.append(ins.Label(this))
            changes = instance.teach.changes.get(instance.teach.param)
            real = (Place(kept, instance.kinds[0]) if changes == "new" else
                    _retyped(NamedValue(kept, given.kind), instance.kinds[0]))
            got = self.use(instance, real, call, [])
            if changes == "new" and root_of(call.argument) is not None:
                self.store_into(call.argument, NamedValue(kept, given.kind))
            if result_kind is not None:
                self.out.append(ins.StoreName(answer, self.as_kind(got, result_kind)))
            self.out.append(ins.Jump(done))
            self.out.append(ins.Label(other))
        self.out.append(ins.Label(done))
        return NamedValue(answer, result_kind) if result_kind is not None else None

    def spread(self, items: NamedValue, name: str, item_kind, item_steps) -> None:
        """Share out a list's items among the cores: each thread does every so-many-th item (its first, then
        one for each thread further on), giving `name` the item and doing item_steps(where 'skip' goes)."""
        length = self.hidden_name("length")
        counted = self.temporary(Kind.WHOLE)
        self.out.append(ins.ListLength(counted, items))
        self.out.append(ins.StoreName(length, counted))
        workers, cores = self.hidden_name("threads"), self.text_tool("cores", Kind.WHOLE)
        fewer, use_cores, use_items, chosen = self.temporary(Kind.YES_NO), self.label(), self.label(), self.label()
        self.out.append(ins.Compare(fewer, "less", cores, NamedValue(length, Kind.WHOLE)))
        self.out.append(ins.Branch(fewer, use_cores, use_items))
        self.out.append(ins.Label(use_cores))
        self.out.append(ins.StoreName(workers, cores))
        self.out.append(ins.Jump(chosen))
        self.out.append(ins.Label(use_items))
        self.out.append(ins.StoreName(workers, NamedValue(length, Kind.WHOLE)))
        self.out.append(ins.Label(chosen))
        threads, started = self.hidden_name("started"), self.temporary(ListKind(Kind.TEXT))
        self.out.append(ins.MakeList(started, ()))
        self.out.append(ins.StoreName(threads, started))
        # each thread's own steps
        position, stride = self.hidden_name("position"), self.hidden_name("stride")
        saved = self.out, self.handlers, self.loops, self.in_thread, getattr(self, "position", None)
        self.out, self.handlers, self.loops, self.in_thread, self.position = [], [], [], True, position
        try:
            top, inside, next_item, end = self.label(), self.label(), self.label(), self.label()
            self.out.append(ins.Label(top))
            more = self.temporary(Kind.YES_NO)
            self.out.append(ins.Compare(more, "at most", NamedValue(position, Kind.WHOLE),
                                        NamedValue(length, Kind.WHOLE)))
            self.out.append(ins.Branch(more, inside, end))
            self.out.append(ins.Label(inside))
            item = self.temporary(item_kind)
            self.out.append(ins.ListItem(item, items, NamedValue(position, Kind.WHOLE), ""))
            self.out.append(ins.StoreName(name, self.as_kind(item, item_kind)))  # the list's own item
            outer_item, self.loop_items[name] = self.loop_items.get(name), (items, position)
            try:
                item_steps(next_item)  # (each thread changes only its own items: no two touch one)
            finally:
                self.loop_items.pop(name, None)
                if outer_item is not None:
                    self.loop_items[name] = outer_item
            self.out.append(ins.Label(next_item))
            self.out.append(ins.StoreName(position, self.calculate(
                "plus", NamedValue(position, Kind.WHOLE), NamedValue(stride, Kind.WHOLE), Kind.WHOLE)))
            self.out.append(ins.Jump(top))
            self.out.append(ins.Label(end))
            work = self.out
        finally:
            self.out, self.handlers, self.loops, self.in_thread, self.position = saved
        own = tuple(sorted({i.name for i in _every_instruction(work) if isinstance(i, ins.StoreName)}
                           | {position, stride}))
        counter = self.hidden_name("thread")
        self.out.append(ins.StoreName(counter, Constant(Kind.WHOLE, 0)))
        top, inside, end = self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        more = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(more, "less", NamedValue(counter, Kind.WHOLE), NamedValue(workers, Kind.WHOLE)))
        self.out.append(ins.Branch(more, inside, end))
        self.out.append(ins.Label(inside))
        first = self.calculate("plus", NamedValue(counter, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
        handle = self.temporary(Kind.TEXT)
        self.out.append(ins.StartWork(handle, tuple(work), own,
                                      ((position, first), (stride, NamedValue(workers, Kind.WHOLE)))))
        self.out.append(ins.ListAdd(NamedValue(threads, ListKind(Kind.TEXT)), handle))
        self.out.append(ins.StoreName(counter, self.calculate("plus", NamedValue(counter, Kind.WHOLE),
                                                              Constant(Kind.WHOLE, 1), Kind.WHOLE)))
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(end))
        # then wait for every one of them
        self.out.append(ins.StoreName(counter, Constant(Kind.WHOLE, 1)))
        top, inside, end = self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        more = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(more, "at most", NamedValue(counter, Kind.WHOLE), NamedValue(workers, Kind.WHOLE)))
        self.out.append(ins.Branch(more, inside, end))
        self.out.append(ins.Label(inside))
        thread = self.temporary(Kind.TEXT)
        self.out.append(ins.ListItem(thread, NamedValue(threads, ListKind(Kind.TEXT)), NamedValue(counter, Kind.WHOLE), ""))
        self.out.append(ins.FinishWork(thread))
        self.out.append(ins.StoreName(counter, self.calculate("plus", NamedValue(counter, Kind.WHOLE),
                                                              Constant(Kind.WHOLE, 1), Kind.WHOLE)))
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(end))

    def exact_numbers_fit(self, made, line) -> None:
        """'use exact decimals': every decimal worked out while building ('9223372036854775807 plus 0.5') must
        fit in an exact decimal; if not, say so about this line (the back end could only say it without one)."""
        from dataclasses import fields, is_dataclass
        from ..errors import AlankarError
        from ..runtime.exact import pack_constant
        def look(value):
            if isinstance(value, Constant) and value.kind is Kind.DECIMAL:
                try:
                    pack_constant(value.value)
                except OverflowError as mistake:
                    raise AlankarError(str(mistake), at=line,
                                       fix="Use fewer digits, or leave out 'use exact decimals'.") from None
            elif isinstance(value, (tuple, list)):
                for inner in value:
                    look(inner)
            elif is_dataclass(value) and not isinstance(value, type):
                for f in fields(value):
                    look(getattr(value, f.name))
        look(made)

    def write_back(self, name: str, kind) -> None:
        """A for-each name is the list's own item (the same rule for every kind of item): a new value given to it
        ('change n to 0', 'add 1 to n') goes into the list too, at the item's place."""
        found = self.loop_items.get(name)
        if found is None:
            return
        items, position = found
        item_kind = items.kind.item
        said = (self.line.text if self.line else "").replace("%", "%%")
        where = f"{self.line.where}: '{said}'. " if self.line else ""
        self.out.append(ins.ListPut(items, NamedValue(position, Kind.WHOLE),
                                    self.as_kind(NamedValue(name, _checked(kind)), item_kind),
                                    f"{where}Item %lld, which '{name}' is, is no longer in the list (it has %lld "
                                    f"items)."))
        if isinstance(item_kind, (ListKind, RecordKind, TableKind, VariantKind)):
            again = self.temporary(item_kind)  # and the name is that item again (a record kept in the list itself)
            self.out.append(ins.ListItem(again, items, NamedValue(position, Kind.WHOLE), ""))
            self.out.append(ins.StoreName(name, self.as_kind(again, _checked(kind))))

    def overflow_messages(self, line) -> tuple[str, str]:
        """The messages for an answer past the smallest, and past the largest, whole number: the program stops
        (unless it says 'use wrapping maths')."""
        fix = (" For a bigger answer, make one of the numbers huge (for example 'x as a huge number'), or write "
               "it as a decimal for an approximate one.")
        return (f"{line.where}: '{line.text}'. The answer is too small for a whole number. Whole numbers can go "
                f"down to -9223372036854775808.{fix}",
                f"{line.where}: '{line.text}'. The answer is too big for a whole number. Whole numbers can go up "
                f"to 9223372036854775807.{fix}")

    def huge_in_list(self, item: Operand, items: Operand) -> Operand:
        """Is this huge number in a list of them? Compared by value (each is kept in memory of its own)."""
        each, position, found = self.hidden_name("list"), self.hidden_name("position"), self.hidden_name("found")
        self.out.append(ins.StoreName(each, items))
        self.out.append(ins.StoreName(position, Constant(Kind.WHOLE, 1)))
        self.out.append(ins.StoreName(found, Constant(Kind.YES_NO, False)))
        length = self.temporary(Kind.WHOLE)
        self.out.append(ins.ListLength(length, NamedValue(each, items.kind)))
        top, inside, same, end = self.label(), self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        more = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(more, "at most", NamedValue(position, Kind.WHOLE), length))
        self.out.append(ins.Branch(more, inside, end))
        self.out.append(ins.Label(inside))
        candidate = self.temporary(Kind.HUGE)
        self.out.append(ins.ListItem(candidate, NamedValue(each, items.kind), NamedValue(position, Kind.WHOLE), ""))
        order = self.text_tool("huge_compare", Kind.WHOLE, candidate, item)
        equal = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(equal, "is", order, Constant(Kind.WHOLE, 0)))
        self.out.append(ins.StoreName(position, self.calculate("plus", NamedValue(position, Kind.WHOLE),
                                                               Constant(Kind.WHOLE, 1), Kind.WHOLE)))
        self.out.append(ins.Branch(equal, same, top))
        self.out.append(ins.Label(same))
        self.out.append(ins.StoreName(found, Constant(Kind.YES_NO, True)))
        self.out.append(ins.Label(end))
        return NamedValue(found, Kind.YES_NO)

    def list_total(self, items: Operand, average: bool, kind) -> Operand:
        """Every number of a list added up (or their average, a decimal: a failure for an empty list)."""
        each, total, position = self.hidden_name("list"), self.hidden_name("total"), self.hidden_name("position")
        self.out.append(ins.StoreName(each, items))
        item_kind = items.kind.item if items.kind.item is not Kind.NOTHING else Kind.WHOLE
        total_kind = Kind.DECIMAL if average and item_kind is Kind.WHOLE else item_kind
        self.out.append(ins.StoreName(total, self.as_kind(Constant(Kind.WHOLE, 0), total_kind)))
        self.out.append(ins.StoreName(position, Constant(Kind.WHOLE, 1)))
        length = self.temporary(Kind.WHOLE)
        self.out.append(ins.ListLength(length, NamedValue(each, items.kind)))
        counted = self.hidden_name("length")
        self.out.append(ins.StoreName(counted, length))
        top, inside, end = self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        more = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(more, "at most", NamedValue(position, Kind.WHOLE), NamedValue(counted, Kind.WHOLE)))
        self.out.append(ins.Branch(more, inside, end))
        self.out.append(ins.Label(inside))
        item = self.temporary(item_kind)
        self.out.append(ins.ListItem(item, NamedValue(each, items.kind), NamedValue(position, Kind.WHOLE), ""))
        if total_kind is Kind.HUGE:  # (huge numbers are added up by the runtime, not one machine step)
            added = self.text_tool("huge_plus", Kind.HUGE, NamedValue(total, total_kind), item)
        else:
            strict = self.overflow_messages(self.line) if not self.wrapping and total_kind is Kind.WHOLE and self.line else ("", "")
            added = self.calculate("plus", NamedValue(total, total_kind), self.as_kind(item, total_kind), total_kind,
                                   *strict)
        self.out.append(ins.StoreName(total, added))
        self.out.append(ins.StoreName(position, self.calculate("plus", NamedValue(position, Kind.WHOLE),
                                                               Constant(Kind.WHOLE, 1), Kind.WHOLE)))
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(end))
        if not average:
            return NamedValue(total, total_kind)
        empty, fine, wrong = self.temporary(Kind.YES_NO), self.label(), self.label()
        self.out.append(ins.Compare(empty, "is", NamedValue(counted, Kind.WHOLE), Constant(Kind.WHOLE, 0)))
        self.out.append(ins.Branch(empty, wrong, fine))
        self.out.append(ins.Label(wrong))
        self.out.append(ins.Fail(Constant(Kind.TEXT, "The list is empty, so it has no average.")))
        self.after_risky()
        self.out.append(ins.Label(fine))
        return self.calculate("divide", self.as_kind(NamedValue(total, total_kind), kind),
                              self.as_kind(NamedValue(counted, Kind.WHOLE), kind), kind)

    def machine_code(self, instructions, line) -> None:
        import re
        from ..errors import AlankarError
        if self.target not in ("windows", "linux", "bare metal"):  # (all x86-64 computers)
            raise AlankarError(
                f"These machine instructions are for x86-64 computers, so they can't be built for {self.target}.",
                at=line, why="Each kind of processor has its own instructions.",
                fix="Put them inside 'if building for windows:', so they are left out of other builds.")
        names: list[str] = []

        def operand(match) -> str:
            name = match.group(1).strip().lower()
            if name not in names:
                names.append(name)
            return "${" + str(names.index(name)) + "}"

        texts = [re.sub(r"\{([^{}]*)\}", operand, text.replace("$", "$$")) for _, text in instructions]
        # labels ('again:') are made unique, in case LLVM copies the instructions to more than one place
        for label in {m.group(1) for t in texts if (m := re.match(r"([A-Za-z_.][\w.]*):", t))}:
            texts = [re.sub(rf"(?<![\w.$]){re.escape(label)}(?![\w.])", label + "_${:uid}", t) for t in texts]
        words = {w.lower() for _, text in instructions for w in re.findall(r"[A-Za-z][A-Za-z0-9]*", text)}
        clobbers = sorted({_REGISTERS[w] for w in words if w in _REGISTERS})
        self.out.append(ins.MachineCode("\n".join(texts), tuple(names), tuple(clobbers), tuple(instructions), line))

    def counting_without_checks(self, loop, found, counter: str, last: str) -> None:
        """A counting loop whose position checks can be left out once its start and end are checked (see
        checks.py): the checks, then the loop without them; if they don't pass, the loop with them."""
        checked, done = self.label(), self.label()
        data_names = []
        for group in found.lists:
            items = self.safe_list(group.items, checked)  # (item k of b: only if k is there)
            if not group.proven:
                start_ok, length = self.temporary(Kind.YES_NO), self.temporary(Kind.WHOLE)
                after = self.label()
                self.out.append(ins.Compare(start_ok, "at least", NamedValue(counter, Kind.WHOLE), Constant(Kind.WHOLE, 1)))
                self.out.append(ins.Branch(start_ok, after, checked))
                self.out.append(ins.Label(after))
                self.out.append(ins.ListLength(length, items))
                end_ok, after = self.temporary(Kind.YES_NO), self.label()
                self.out.append(ins.Compare(end_ok, "at most", NamedValue(last, Kind.WHOLE), length))
                self.out.append(ins.Branch(end_ok, after, checked))
                self.out.append(ins.Label(after))
            data, where = self.hidden_name("items"), self.temporary(Kind.TEXT)
            self.out.append(ins.ListData(where, items))
            self.out.append(ins.StoreName(data, where))
            data_names.append((group, data))
        for group, data in data_names:
            for node in group.reads + group.writes:
                self.direct[id(node)] = data
        try:
            self.counting(loop, counter, last)
        finally:
            for group, _ in data_names:
                for node in group.reads + group.writes:
                    self.direct.pop(id(node), None)
        self.out.append(ins.Jump(done))
        self.out.append(ins.Label(checked))
        if found.needs_guard:
            self.counting(loop, counter, last)
        self.out.append(ins.Label(done))

    def safe_list(self, items, fail_to: int) -> Operand:
        """A list worked out before a loop without stopping the program: 'item k of b' jumps to fail_to if b has
        no item k (the loop with every check then says so, at the right moment)."""
        if isinstance(items, Item):
            outer = self.safe_list(items.items, fail_to)
            where, length = self.value(items.position), self.temporary(Kind.WHOLE)
            self.out.append(ins.ListLength(length, outer))
            low, high, after = self.temporary(Kind.YES_NO), self.temporary(Kind.YES_NO), self.label()
            self.out.append(ins.Compare(low, "at least", where, Constant(Kind.WHOLE, 1)))
            self.out.append(ins.Branch(low, after, fail_to))
            self.out.append(ins.Label(after))
            after = self.label()
            self.out.append(ins.Compare(high, "at most", where, length))
            self.out.append(ins.Branch(high, after, fail_to))
            self.out.append(ins.Label(after))
            inner = self.temporary(items.kind)
            self.out.append(ins.ListItem(inner, outer, where, ""))
            kept = self.hidden_name("list")
            self.out.append(ins.StoreName(kept, inner))
            return NamedValue(kept, items.kind)
        return self.value(items)

    def counting(self, loop, counter: str, last: str) -> None:
        """The counting loop itself (from the counter's value up to last)."""
        top, inside, next_round, end_label = self.label(), self.label(), self.label(), self.label()
        start = self.hidden_name("from")
        self.out.append(ins.StoreName(start, NamedValue(counter, Kind.WHOLE)))
        self.out.append(ins.Label(top))
        more = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(more, "at most", NamedValue(start, Kind.WHOLE), NamedValue(last, Kind.WHOLE)))
        self.out.append(ins.Branch(more, inside, end_label))
        self.out.append(ins.Label(inside))
        self.out.append(ins.StoreName(loop.name, NamedValue(start, Kind.WHOLE)))
        self.loop_steps(loop.body, next_round, end_label)
        self.out.append(ins.Label(next_round))
        step = self.calculate("plus", NamedValue(start, Kind.WHOLE), Constant(Kind.WHOLE, 1), Kind.WHOLE)
        self.out.append(ins.StoreName(start, step))
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(end_label))

    def whole_position(self, position: Expr, line) -> Operand:
        where = self.value(position)
        if where.kind is Kind.DECIMAL:
            said = line.text.replace("%", "%%").replace("{", "{{").replace("}", "}}")
            whole = self.temporary(Kind.WHOLE)
            self.out.append(ins.ToWhole(whole, where, f"{line.where}: '{said}'. There is no item {{}}: items are "
                                                      f"counted in whole numbers."))
            where = whole
        return where

    def c_call(self, call: CCall, kind) -> Temporary | None:
        given = tuple(self.as_kind(self.value(a), wanted)
                      for a, wanted in zip(call.arguments, call.function.param_kinds))
        target = self.temporary(kind) if kind is not None else None
        self.out.append(ins.CallC(target, call.function, given))
        if call.function.bridged:  # Python may raise an error, or give back the wrong kind of value
            self.after_risky()
        return target

    def ai_call(self, op: str, values: list, node) -> Temporary | None:
        """One of the AI pillar's operations: a call into alankar_torch.dll (see alankar/bridges/torch)."""
        from ..bridges.torch.pillar import NUMBERS, OPERATIONS, ROWS
        from ..checker.ai import decimal_numbers
        operation = OPERATIONS[op]
        given = []
        for value, wanted in zip(values, operation.takes):
            operand = self.value(value)
            given.append(operand)
            if wanted in (NUMBERS, ROWS):  # and whether its numbers are decimals or whole numbers
                given.append(Constant(Kind.WHOLE, int(decimal_numbers(operand.kind))))
        if op == "train":
            given.append(Constant(Kind.WHOLE, int(node.progress)))
        elif op == "digits":
            from ..tools.install import mnist_folder
            given += [Constant(Kind.TEXT, node.which), Constant(Kind.TEXT, str(mnist_folder()))]
        target = self.temporary(operation.gives) if operation.gives is not None else None
        self.out.append(ins.CallBridge(target, operation.symbol, tuple(given)))
        self.after_risky()  # no graphics card memory, a file that isn't there, examples of the wrong size, ...
        return target

    def start_work(self, steps) -> str:
        """Start these steps in a thread of their own; the answer is the hidden name holding the thread."""
        saved = self.out, self.handlers, self.loops, self.in_thread
        self.out, self.handlers, self.loops, self.in_thread = [], [], [], True
        try:
            self.steps(steps)
            work = self.out
        finally:
            self.out, self.handlers, self.loops, self.in_thread = saved
        handle = self.temporary(Kind.TEXT)
        self.out.append(ins.StartWork(handle, tuple(work)))
        thread = self.hidden_name("thread")
        self.out.append(ins.StoreName(thread, handle))
        return thread

    def makes_each(self, call: Call) -> bool:
        """Is this the use of a sentence that gives each of its answers in turn?"""
        return not call.dispatch and self.taught[call.instance].generator

    def start_generator(self, call: Call) -> Temporary:
        """Start a sentence that uses 'give each': the answer is its pipe (see 'pipe_next')."""
        instance = self.taught[call.instance]
        given = self.owned(self.value(call.argument)) if instance.teach.param is not None else None
        pipe = self.temporary(Kind.TEXT)
        self.out.append(ins.StartGenerator(pipe, instance.id, tuple(self.arguments(instance, given, call))))
        return pipe

    def next_answer(self, lazy: dict) -> None:
        """Make the next answer of a name's 'give each' sentence (starting it the first time) and keep it; or, if
        there are no more, say it has finished."""
        start, ask, got, done, no_more = (self.label() for _ in range(5))
        self.out.append(ins.Branch(NamedValue(lazy["started"], Kind.YES_NO), ask, start))
        self.out.append(ins.Label(start))
        pipe = self.temporary(Kind.TEXT)
        self.out.append(ins.StartGenerator(pipe, lazy["instance"].id, lazy["kept"]))
        self.out.append(ins.StoreName(lazy["pipe"], pipe))
        self.out.append(ins.StoreName(lazy["started"], Constant(Kind.YES_NO, True)))
        self.out.append(ins.Label(ask))
        more = self.text_tool("pipe_next", Kind.YES_NO, NamedValue(lazy["pipe"], Kind.TEXT))
        self.after_risky()  # the sentence may have failed
        self.out.append(ins.Branch(more, got, no_more))
        self.out.append(ins.Label(got))
        item = self.temporary(lazy["made"].kind.item)
        self.out.append(ins.PipeValue(item, NamedValue(lazy["pipe"], Kind.TEXT)))
        self.out.append(ins.ListAdd(lazy["made"], item))
        self.out.append(ins.Jump(done))
        self.out.append(ins.Label(no_more))
        self.out.append(ins.StoreName(lazy["finished"], Constant(Kind.YES_NO, True)))
        self.out.append(ins.Label(done))

    def collect(self, instance, given: Operand | None, call: Call) -> Operand:
        """Every answer of a sentence that uses 'give each', as a list."""
        return self.collect_from(instance, tuple(self.arguments(instance, given, call)))

    def collect_from(self, instance, arguments: tuple) -> Operand:
        pipe, made = self.hidden_name("pipe"), self.hidden_name("answers")
        pipe_value = self.temporary(Kind.TEXT)
        self.out.append(ins.StartGenerator(pipe_value, instance.id, arguments))
        self.out.append(ins.StoreName(pipe, pipe_value))
        kind = instance.result_kind
        empty = self.temporary(kind)
        self.out.append(ins.MakeList(empty, ()))
        self.out.append(ins.StoreName(made, empty))
        top, inside, end = self.label(), self.label(), self.label()
        self.out.append(ins.Label(top))
        more = self.text_tool("pipe_next", Kind.YES_NO, NamedValue(pipe, Kind.TEXT))
        self.after_risky()
        self.out.append(ins.Branch(more, inside, end))
        self.out.append(ins.Label(inside))
        item = self.temporary(kind.item)
        self.out.append(ins.PipeValue(item, NamedValue(pipe, Kind.TEXT)))
        self.out.append(ins.ListAdd(NamedValue(made, kind), item))
        self.out.append(ins.Jump(top))
        self.out.append(ins.Label(end))
        return NamedValue(made, kind)

    def arguments(self, instance, given: Operand | None, call: Call, places: list | None = None) -> list[Operand]:
        """What a taught sentence is given: its value, its named values, then the names it uses from around it.
        places: the real things are given (see give); None: copies (a sentence that runs alongside)."""
        teach = instance.teach
        kinds = iter(instance.kinds)
        arguments = []
        if teach.param is not None:
            kind = next(kinds)
            arguments.append(given if isinstance(given, Place) else self.as_kind(given, kind))
        named = {name: value for name, value, _ in call.named}
        for (name, default, _), kind in zip(teach.options, kinds):
            if places is not None:
                arguments.append(self.give(instance, name, named.get(name, default), kind, places))
                continue
            given = self.owned(self.value(named.get(name, default)))
            arguments.append(self.as_kind(given, kind))
        for name, kind in instance.captures:  # names of the sentence it is taught inside, as they are now
            arguments.append(self.owned(NamedValue(name, kind)))
        return arguments

    def use(self, instance, given: Operand | None, call: Call, places: list | None = None) -> Temporary | None:
        """Use one instance of a taught sentence, with its value already worked out (places: see give; None for
        a sentence given copies)."""
        if instance.generator:
            return self.collect(instance, given, call)
        arguments = self.arguments(instance, given, call, places)
        result_kind = instance.result_kind
        target = self.temporary(result_kind) if result_kind is not None else None
        self.out.append(ins.Call(target, instance.id, tuple(arguments)))
        self.after_risky()  # the sentence may have failed
        if places:
            self.put_back(places)
        return target

    def to_whole(self, number, line):
        """The whole part of a decimal, which must fit in a whole number (otherwise the program stops: converting
        it would give a meaningless number)."""
        target = self.temporary(Kind.WHOLE)
        said = line.text.replace("%", "%%")
        self.out.append(ins.WholeOf(target, number, f"{line.where}: '{said}'. %g doesn't fit in a whole number "
                                                    f"(they go from -9223372036854775808 to 9223372036854775807)."))
        return target

    def text_tool(self, tool: str, kind, *operands: Operand) -> Temporary:
        if self.pretending and tool in PRETENDABLE:
            tool += "_or_pretend"  # it may be pretend while testing
        target = self.temporary(kind)
        self.out.append(ins.TextTool(target, tool, operands))
        return target

    def test(self, condition: Expr, description: str) -> None:
        """Check a test, counting it as passed or failed; a failure inside it fails the test, not the program."""
        passed, failed, failed_itself, done = self.label(), self.label(), self.label(), self.label()
        self.handlers.append(failed_itself)
        detail = None
        if isinstance(condition, Compare) and condition.op == "is" and NothingLiteral not in (
                type(condition.left), type(condition.right)):
            actual = self.value(condition.left)  # worked out once, so a failed test can show it
            expected = self.value(condition.right)
            kept = self.hidden_name("actual")
            self.out.append(ins.StoreName(kept, actual))
            left, right = NamedValue(kept, actual.kind), expected
            if Kind.DECIMAL in (left.kind, right.kind):
                left, right = self.as_kind(left, Kind.DECIMAL), self.as_kind(right, Kind.DECIMAL)
            result = self.temporary(Kind.YES_NO)
            self.out.append(ins.Compare(result, "is", left, right))
            written = condition.line.text_at(condition.left.span)
            detail = self.calculate("join", Constant(Kind.TEXT, f"{written} is "), self.as_text(NamedValue(kept, actual.kind)), Kind.TEXT)
            shown = self.hidden_name("detail")
            self.out.append(ins.StoreName(shown, detail))
            detail = NamedValue(shown, Kind.TEXT)
        else:
            result = self.value(condition)
        self.handlers.pop()
        self.out.append(ins.Branch(result, passed, failed))
        self.out.append(ins.Label(passed))
        self.out.append(ins.TestResult(True, description))
        self.out.append(ins.Jump(done))
        self.out.append(ins.Label(failed))
        self.out.append(ins.TestResult(False, description, detail))
        self.out.append(ins.Jump(done))
        self.out.append(ins.Label(failed_itself))
        self.out.append(ins.TestResult(False, description, reason_failed=True))
        self.out.append(ins.Label(done))

    def huge_division(self, tool: str, kind, left: Expr, right: Expr, expr: Expr) -> Operand:
        divisor = self.value(right)
        line = expr.line
        if not (isinstance(divisor, Constant) and divisor.value != 0):
            nonzero, fine, wrong = self.temporary(Kind.YES_NO), self.label(), self.label()
            self.out.append(ins.Compare(nonzero, "is not", divisor, Constant(Kind.WHOLE, 0)))
            self.out.append(ins.Branch(nonzero, fine, wrong))
            self.out.append(ins.Label(wrong))
            self.out.append(ins.Stop(f"{line.where}: '{line.text}'. I can't divide by zero: "
                                     f"'{line.text_at(right.span)}' is 0 here. Make sure it isn't 0 before dividing."))
            self.out.append(ins.Label(fine))
        return self.text_tool(tool, kind, self.as_kind(self.value(left), Kind.HUGE), divisor)

    def is_option(self, value: Operand, option: RecordKind) -> Operand:
        """Is this value (of a variant) that kind of it?"""
        if isinstance(value.kind, RecordKind):  # known when the program is built
            return Constant(Kind.YES_NO, value.kind.tag == option.tag)
        tag, same = self.temporary(Kind.WHOLE), self.temporary(Kind.YES_NO)
        self.out.append(ins.RecordTag(tag, value))
        self.out.append(ins.Compare(same, "is", tag, Constant(Kind.WHOLE, option.tag)))
        return same

    def compared(self, op: str, subject: Operand, value: Expr) -> Temporary:
        """subject <op> value, for a case of 'depending on'."""
        if isinstance(value, OptionLiteral):  # when it is a circle
            return self.is_option(subject, value.kind)
        other = self.value(value)
        left, right = subject, other
        if Kind.DECIMAL in (left.kind, right.kind):
            left, right = self.as_kind(left, Kind.DECIMAL), self.as_kind(right, Kind.DECIMAL)
        target = self.temporary(Kind.YES_NO)
        self.out.append(ins.Compare(target, op, left, right))
        return target

    def owned(self, operand: Operand) -> Operand:
        """A list or record that belongs to something else (a name, a field, an item of a list) is copied
        before it is stored elsewhere, so nothing is ever shared."""
        if not isinstance(operand.kind, (ListKind, RecordKind, TableKind, VariantKind, MaybeKind)):
            return operand
        if isinstance(operand, Temporary) and not self.borrowed(operand):
            return operand  # made just now (a new list, a copy, ...): nobody else has it
        copy = self.temporary(operand.kind)
        self.out.append((ins.CopyRecord if isinstance(operand.kind, (RecordKind, VariantKind, MaybeKind))
                         else ins.CopyList)(copy, operand))
        return copy

    def borrowed(self, operand: Temporary) -> bool:
        """Was this read out of a field or a list, rather than made new?"""
        for instruction in reversed(self.out):
            if getattr(instruction, "target", None) == operand:
                return isinstance(instruction, (ins.GetField, ins.ListItem, ins.TableGet, ins.Unwrap))
        return False

    def text_or_value(self, expr: Expr) -> Operand:
        """For show and joined with: the value, or the text 'nothing' when there is none."""
        if isinstance(expr, NothingLiteral):
            return Constant(Kind.TEXT, "nothing")
        if not (isinstance(expr, NameRef) and expr.name in self.maybe):
            return self.value(expr)
        shown = self.hidden_name("shown")
        has, has_not, done = self.label(), self.label(), self.label()
        self.out.append(ins.Branch(NamedValue(has_value(expr.name), Kind.YES_NO), has, has_not))
        self.out.append(ins.Label(has))
        self.out.append(ins.StoreName(shown, self.as_text(self.value(expr))))
        self.out.append(ins.Jump(done))
        self.out.append(ins.Label(has_not))
        self.out.append(ins.StoreName(shown, Constant(Kind.TEXT, "nothing")))
        self.out.append(ins.Label(done))
        return NamedValue(shown, Kind.TEXT)

    def calculate(self, op: str, left: Operand, right: Operand, kind: Kind, stop: str = "",
                  too_big: str = "") -> Temporary:
        target = self.temporary(kind)
        self.out.append(ins.Calculate(target, op, left, right, stop, too_big))
        return target

    def as_kind(self, operand: Operand, kind: AnyKind) -> Operand:
        """The operand as this kind; only whole number -> decimal number is ever needed (for lists too)."""
        if operand.kind == kind:
            return operand
        if isinstance(kind, MaybeKind):  # kept in a field that can be nothing
            if operand.kind is Kind.NOTHING:
                return Constant(kind, None)
            if isinstance(operand.kind, MaybeKind):
                return _retyped(operand, kind)
            target = self.temporary(kind)
            self.out.append(ins.Wrap(target, self.as_kind(operand, kind.inner)))
            return target
        if _same_form(operand.kind, kind):  # a circle kept where shapes are: the same record
            return _retyped(operand, kind)
        if isinstance(kind, ChannelKind):  # a new channel: its kind comes from what is sent to it
            return _retyped(operand, kind)
        if isinstance(operand.kind, TableKind) and isinstance(kind, TableKind):
            if operand.kind.key is Kind.NOTHING and isinstance(operand, Temporary):  # an empty table
                return Temporary(operand.number, kind)
            raise TypeError(f"Translator can't turn a {operand.kind} into a {kind}")
        if isinstance(operand.kind, MatrixKind) and isinstance(kind, MatrixKind):  # whole numbers to decimals
            return self.text_tool("matrix_to_decimal", kind, operand)
        if isinstance(operand.kind, ListKind) and isinstance(kind, ListKind):
            if operand.kind.item is Kind.NOTHING and isinstance(operand, Temporary):  # an empty list
                return Temporary(operand.number, kind)
            target = self.temporary(kind)
            self.out.append(ins.ListToDecimal(target, operand))
            return target
        if kind is Kind.HUGE and operand.kind is Kind.WHOLE:
            if isinstance(operand, Constant):
                return Constant(Kind.HUGE, int(operand.value))
            return self.text_tool("huge_from_whole", Kind.HUGE, operand)
        if operand.kind is Kind.HUGE and kind is Kind.DECIMAL:  # with a decimal: rounded to a decimal
            if isinstance(operand, Constant):
                return Constant(Kind.DECIMAL, float(operand.value))
            return self.text_tool("huge_to_double", Kind.DECIMAL, operand)
        if kind is Kind.COMPLEX and operand.kind in (Kind.WHOLE, Kind.DECIMAL):  # a real number: no imaginary part
            if isinstance(operand, Constant):
                return Constant(Kind.COMPLEX, complex(operand.value))
            return self.text_tool("complex_make", Kind.COMPLEX, self.as_kind(operand, Kind.DECIMAL),
                                  Constant(Kind.DECIMAL, 0.0))
        if operand.kind is Kind.WHOLE and kind is Kind.DECIMAL:
            if isinstance(operand, Constant):
                return Constant(Kind.DECIMAL, operand.value if self.exact else float(operand.value))
            target = self.temporary(Kind.DECIMAL)
            self.out.append(ins.ToDecimal(target, operand))
            return target
        raise TypeError(f"Translator can't turn a {operand.kind} into a {kind}")

    def as_text(self, operand: Operand) -> Operand:
        if operand.kind is Kind.TEXT:
            return operand
        if isinstance(operand.kind, ChoiceKind):  # a choice is kept as its own word
            return Constant(Kind.TEXT, operand.value) if isinstance(operand, Constant) else _retyped(operand, Kind.TEXT)
        if isinstance(operand, Constant) and operand.kind in (Kind.WHOLE, Kind.HUGE, Kind.DECIMAL, Kind.YES_NO):
            return Constant(Kind.TEXT, number_as_text(operand.kind, operand.value))  # (a date: by the runtime)
        target = self.temporary(Kind.TEXT)
        self.out.append(ins.ToText(target, operand))
        return target


def _same_form(given, wanted) -> bool:
    """Is a value of kind `given` held the same way as one of `wanted`? (one kind of a variant as the variant)"""
    if isinstance(wanted, VariantKind):
        return isinstance(given, RecordKind) and given.variant == wanted.name
    if isinstance(given, ListKind) and isinstance(wanted, ListKind):
        return given.unique == wanted.unique and _same_form(given.item, wanted.item)
    return False


def _every_instruction(steps):
    """These instructions, and those inside them (the steps of a thread they start)."""
    for step in steps:
        yield step
        if isinstance(step, ins.StartWork):
            yield from _every_instruction(step.steps)


def _retyped(operand: Operand, kind) -> Operand:
    """The same value, seen as another kind with the same machine form (a choice is its word, as text;
    a date is its day number)."""
    if isinstance(operand, Constant):
        return Constant(kind, operand.value)
    if isinstance(operand, NamedValue):
        return NamedValue(operand.name, kind)
    return Temporary(operand.number, kind)


def kind_name(kind) -> str:
    """How 'the kind of' describes a kind: "whole number", "list of text", "person"."""
    return "nothing" if kind is Kind.NOTHING else str(kind)


def line_of(expr: Expr):
    return expr.line


def _checked(kind: Kind | None) -> Kind:
    if kind is None:
        raise ValueError("Translator was given a value the Checker has not checked")
    return kind


def _first_joined(value) -> str | None:
    """The name 'lines' in 'lines joined with a joined with b' (None if it doesn't start with a name)."""
    if not (isinstance(value, BinaryOp) and value.op == "join"):
        return None
    while isinstance(value, BinaryOp) and value.op == "join":
        value = value.left
    return value.name if isinstance(value, NameRef) else None
