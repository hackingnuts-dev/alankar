"""What a program built for bare metal may use, and why the rest needs an operating system.

On bare metal the program is the only thing running on the computer: Alankar OS's small kernel
(alankar/bridges/bare_metal) gives it the screen, the keyboard, the clock and its memory, and nothing more. So the
core of the language works (maths, text, lists, records, tables, decisions, loops, taught sentences, waiting,
dates and times, machine instructions), and every sentence that needs an operating system is refused before
anything is built, by its line, saying why in plain English.

This is an allowlist: a kind of sentence or value is refused unless it is named in ALLOWED, so a sentence added to
the language later is refused on bare metal until someone has made sure it works there.
"""

from __future__ import annotations

from ..errors import AlankarError
from ..reader import tree

# The parts of the language that need nothing but the processor, the memory and the kernel.
ALLOWED = {
    # values
    "TextLiteral", "NumberLiteral", "NameRef", "BinaryOp", "Negate", "YesNoLiteral", "NothingLiteral", "BuildingFor",
    "ListLiteral", "Length", "Item", "RecordLiteral", "FieldRef", "ChoiceLiteral", "TextChange", "Replace",
    "DecimalPlaces", "Split", "NumberIn", "RandomWhole", "RandomItem", "Call", "OrIfNothing", "OptionLiteral",
    "SentenceRef", "Take", "AsHuge", "Imaginary", "ComplexPart", "InBase", "KindOf", "FieldsOf", "Compare", "Every",
    "CopyOf", "DateLiteral", "DateNow", "DatePart", "Days", "DaysBetween", "MathsFunction", "Round", "CountEach",
    "BuildList", "ListTotal", "Sort", "Position", "Slice", "SetLiteral", "TableLiteral", "Lookup", "KeysOf",
    "WholePart", "Choose", "Logic", "Not", "Matches", "AsJson", "NextKey", "FreeMemory", "Together", "Power",
    # sentences
    "Show", "Set", "Ask", "If", "Otherwise", "Repeat", "While", "Stop", "Skip", "AddToEnd", "ForEach", "Variant",
    "Choices", "Depending", "When", "Try", "FailWith", "MakeSure", "Wait", "ForRange", "TestThat", "Remove",
    "SetEntry", "UseMode", "StopProgram", "MachineCode", "Freeze", "Unpack", "Teach", "GiveBack", "CallSentence",
    "ChangeItem", "Measure", "KeepPrivate",
}

FILES = ("files and folders",
         "Files are looked after by an operating system: it is what knows where each one is kept on a disk. On bare "
         "metal there is none, and Alankar OS never reads or writes a disk.")
NETWORK = ("the internet",
           "Reaching the internet needs a driver for the network card and the internet's own rules (TCP/IP), which "
           "an operating system provides. Alankar OS has neither.")
PICTURES = ("windows and pictures",
            "Windows, buttons and pictures are drawn by an operating system's graphics system. Alankar OS shows "
            "text on the screen, and nothing else.")
PROGRAMS = ("other programs",
            "Starting another program is an operating system's job: it loads the program from a disk and keeps it "
            "apart from the others. On bare metal this program is the only one there is.")
THREADS = ("doing things at the same time",
           "Alankar OS's steps take turns only with 'do these at the same time:', switching at a wait or a shown "
           "line. Channels, 'meanwhile', 'give each' and lists shared out among the processor's cores need threads "
           "that an operating system switches between at any moment.")
OUTSIDE_WORDS = ("what the program was started with",
                 "On bare metal nothing starts the program with words after its name or settings around it: the "
                 "computer's firmware starts it, with nothing at all.")
LIBRARIES = ("another language's code",
             "C functions come from a C library, and Python from Python itself; both are built to run on an "
             "operating system, and neither is there on bare metal.")
BOARDS = ("a board's pins",
          "Pins belong to boards such as an Arduino: build the program for arduino instead.")
PILLAR = ("{what}",
          "It uses libraries built for Windows (and the drivers Windows has for the computer's devices), which "
          "aren't there on bare metal.")
AI = ("the AI", "The AI is reached over the internet, which needs an operating system on bare metal.")
DEBUGGER = ("the debugger", "The debugger watches a program from outside, through Windows.")

REASONS = {
    "FolderFiles": FILES, "PathExists": FILES, "Bytes": FILES, "WriteFile": FILES, "ReadFile": FILES,
    "Remember": FILES, "Forget": FILES, "KeepRemembered": FILES, "KeepRecord": FILES, "RecordLine": FILES,
    "FileAction": FILES, "FileMove": FILES, "Use": ("other program files",
                                                     "The sentences of another file are read while the program is "
                                                     "built, and that file's own sentences may need an operating "
                                                     "system. On bare metal, keep the whole program in one file."),
    "GetPage": NETWORK, "ServeWebsite": NETWORK, "WebEvent": NETWORK, "TemplateLoop": NETWORK,
    "TemplateChoice": NETWORK, "Reply": NETWORK, "PagePart": NETWORK, "OpenLive": NETWORK, "SendEveryone": NETWORK,
    "LiveEvent": NETWORK, "StopWebsite": NETWORK, "CloudValue": ("the cloud", NETWORK[1]),
    "CloudStep": ("the cloud", NETWORK[1]),
    "CreateWindow": PICTURES, "AddControl": PICTURES, "WhenEvent": PICTURES, "WindowAction": PICTURES,
    "GameValue": ("games", PICTURES[1]), "GameStep": ("games", PICTURES[1]), "GameEvent": ("games", PICTURES[1]),
    "ColourWords": ("colours", PICTURES[1]), "MatrixLiteral": ("matrices", PILLAR[1]),
    "RunProgram": PROGRAMS,
    "Together": THREADS, "Meanwhile": THREADS, "GiveEach": THREADS, "ChannelLiteral": THREADS,
    "NextMessage": THREADS, "Send": THREADS,
    "TypedWords": OUTSIDE_WORDS, "Setting": OUTSIDE_WORDS,
    "UseC": LIBRARIES, "CCall": LIBRARIES, "CCallSentence": LIBRARIES,
    "PinIsOn": BOARDS, "PinReading": BOARDS, "BoardPin": BOARDS, "BoardAction": BOARDS, "BoardEvent": BOARDS,
    "TurnPin": BOARDS,
    "AskAI": AI, "AiValue": AI, "AiStep": AI, "Pretend": ("pretend answers",
                                                          "Pretending is for testing programs that use the AI, the "
                                                          "internet or files, which need an operating system."),
    "PauseHere": DEBUGGER, "ShowMe": DEBUGGER,
}
PILLARS = {
    "ScienceValue": "science (algebra, calculus and astronomy)", "UseSymbols": "science (algebra, calculus and astronomy)",
    "DesignValue": "design and 3D", "DesignStep": "design and 3D",
    "SystemValue": "readings of the computer", "SystemStep": "the computer's settings",
    "AllowHardware": "the computer's settings",
    "SecurityValue": "encryption", "SecurityStep": "encryption", "SignalValue": "sounds", "SignalStep": "sounds",
    "MusicValue": "music", "JsonValue": "reading JSON", "MapValue": "maps", "HealthValue": "heart signals and scans", "HealthStep": "heart signals",
    "VisionValue": "pictures", "SpeechValue": "speech", "SpeechStep": "speech", "AutoValue": "automation",
    "AutoStep": "automation", "Plan": "planned file changes", "TimeValue": "schedules and calendars",
    "TimeStep": "schedules and calendars", "Schedule": "schedules", "DocumentValue": "documents",
    "DocumentStep": "documents", "RobotValue": "robots", "RobotStep": "robots",
}


def _what(node) -> str:
    """The words of the sentence (or value) as written, for the mistake."""
    span = getattr(node, "span", None)
    line = getattr(node, "line", None)
    if span and line is not None and hasattr(line, "text_at"):
        try:
            return line.text_at(span)
        except Exception:
            pass
    return line.text.strip() if line is not None and hasattr(line, "text") else ""


def refusal(node) -> AlankarError:
    name = type(node).__name__
    if isinstance(node, tree.ForEach) and node.together:
        name = "Together"
    if name in PILLARS:
        what, why = PILLAR[0].format(what=PILLARS[name]), PILLAR[1]
    else:
        what, why = REASONS.get(name, ("something only an operating system gives",
                                       "On bare metal the program has only the screen, the keyboard, the clock and "
                                       "its memory, which Alankar OS's kernel gives it."))
    said = _what(node)
    line = getattr(node, "line", None)
    whole = not said or line is None or said == line.text.strip()  # (the whole sentence: the line already says it)
    span = None if whole else getattr(node, "span", None)
    return AlankarError(
        f"{'This sentence' if whole else chr(39) + said + chr(39)} uses {what}, which needs an operating system, so it can't be "
        f"built for bare metal.",
        at=line, why=why,
        fix="Leave it out of the bare-metal program, or put it inside 'if building for windows:' so the bare-metal "
            "build skips it.",
        span=span)


def _is_node(value) -> bool:
    return type(value).__module__ == tree.__name__ and hasattr(value, "__dataclass_fields__")


def _nodes(node, target: str = "bare metal"):
    """Every sentence and value, in taught sentences too, but not in the steps of 'if building for X:' where X
    isn't the target (those are left out of its build), or in 'test that' (only 'alankar test' runs those, on
    Windows and Linux)."""
    if isinstance(node, (list, tuple)):
        for item in node:
            yield from _nodes(item, target)
        return
    if isinstance(node, dict):
        for item in node.values():
            yield from _nodes(item, target)
        return
    if not _is_node(node):
        return
    if isinstance(node, tree.If) and _building_for_something_else(node.condition, target):
        yield from _nodes(node.otherwise, target)
        return
    if (isinstance(node, tree.If) and isinstance(node.condition, tree.Not)
            and _building_for_something_else(node.condition.operand, target)):
        yield from _nodes(node.body, target)
        return
    yield node
    if isinstance(node, tree.TestThat) and target == "bare metal":
        return
    for field in node.__dataclass_fields__:
        if field != "line":
            yield from _nodes(getattr(node, field, None), target)


def _building_for_something_else(condition, target: str = "bare metal") -> bool:
    return isinstance(condition, tree.BuildingFor) and condition.target != target


def needs_an_operating_system(node) -> bool:
    if isinstance(node, tree.Program):
        return False
    if isinstance(node, tree.ForEach) and node.together:  # (', at the same time': shared out among the cores)
        return True
    return type(node).__name__ not in ALLOWED


def check_for_bare_metal(program) -> None:
    """Refuse, by its line, the first sentence or value that needs an operating system."""
    for node in _nodes(program.sentences):
        if needs_an_operating_system(node):
            raise refusal(node)


def bare_metal_problems(program) -> list[AlankarError]:
    """Every sentence and value that needs an operating system (for editors and 'alankar check')."""
    found, lines = [], set()
    for node in _nodes(program.sentences):
        if needs_an_operating_system(node):
            key = (getattr(node.line, "number", None), getattr(node, "span", None))
            if key not in lines:
                lines.add(key)
                found.append(refusal(node))
    return found
