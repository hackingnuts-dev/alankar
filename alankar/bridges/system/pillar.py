"""The system and device pillar's kinds of value and operations, and the bridge function each becomes.

    the computer's processor      name, cores, threads, usage, speed, base speed, core usage (a list)
    the computer's memory         total, used, free, usage
    the computer's drives         a list: name, label, type, model, total, free, usage, read speed, write speed
    the computer's battery        present, plugged in, charging, charge, power, minutes left, capacity, ...
    the computer's network        connected, name, type, link speed, download, upload, received, sent
    the running programs          a list, the largest first: name, id, memory, processor
    the graphics card             name, driver, usage, memory activity, temperature, memory total, memory used,
                                  memory free, power, power limit, clock speed, memory clock, highest clock,
                                  performance state, limited by (the first NVIDIA card; 'the graphics cards': each)
    the computer's temperatures   a list: name, degrees, readable, why (why it can't be read, in plain words)
    the computer's fans           a list: name, speed (% of its highest), readable, why
    the computer's power plan, the computer's power plans, the computer's power mode, the priority of this program

and, in a program that starts with 'allow hardware changes', the safe changes, each put back when the program ends:

    set the power plan to "Balanced"            set the power mode to best performance
    set the priority of this program to high    set the priority of p to low (a running program, or its id)
    undo the hardware changes

Sizes are GB (as Windows shows them), speeds GHz, MB a second (drives) and megabits a second (the network), usages
percentages; a graphics card's clocks are MHz, its power watts, its temperature degrees Celsius (through
NVIDIA's management library, which NVIDIA's driver installs). Each is one call into the bridge (system_bridge.c, built into the program), with the shape of a bridge
call, as the science pillar's are, so the checker, the translator and the back end each need one rule for all of
them. Every reading is one an ordinary program may make: no administrator rights, no drivers.
"""

from __future__ import annotations

from dataclasses import dataclass

from ...kinds import Kind, ListKind, RecordKind

PROCESSOR = RecordKind("processor", (("name", Kind.TEXT), ("cores", Kind.WHOLE), ("threads", Kind.WHOLE),
                                     ("usage", Kind.DECIMAL), ("speed", Kind.DECIMAL), ("base speed", Kind.DECIMAL),
                                     ("core usage", ListKind(Kind.DECIMAL))))
MEMORY = RecordKind("memory", (("total", Kind.DECIMAL), ("used", Kind.DECIMAL), ("free", Kind.DECIMAL),
                               ("usage", Kind.DECIMAL)))
DRIVE = RecordKind("drive", (("name", Kind.TEXT), ("label", Kind.TEXT), ("type", Kind.TEXT), ("model", Kind.TEXT),
                             ("total", Kind.DECIMAL), ("free", Kind.DECIMAL), ("usage", Kind.DECIMAL),
                             ("read speed", Kind.DECIMAL), ("write speed", Kind.DECIMAL)))
BATTERY = RecordKind("battery", (("present", Kind.YES_NO), ("plugged in", Kind.YES_NO), ("charging", Kind.YES_NO),
                                 ("charge", Kind.DECIMAL), ("power", Kind.DECIMAL), ("minutes left", Kind.WHOLE),
                                 ("capacity", Kind.DECIMAL), ("full capacity", Kind.DECIMAL),
                                 ("design capacity", Kind.DECIMAL), ("health", Kind.DECIMAL)))
NETWORK = RecordKind("network", (("connected", Kind.YES_NO), ("name", Kind.TEXT), ("type", Kind.TEXT),
                                 ("link speed", Kind.DECIMAL), ("download", Kind.DECIMAL), ("upload", Kind.DECIMAL),
                                 ("received", Kind.DECIMAL), ("sent", Kind.DECIMAL)))
PROGRAM = RecordKind("running program", (("name", Kind.TEXT), ("id", Kind.WHOLE), ("memory", Kind.DECIMAL),
                                         ("processor", Kind.DECIMAL)))
GRAPHICS_CARD = RecordKind("graphics card", (
    ("name", Kind.TEXT), ("driver", Kind.TEXT), ("usage", Kind.DECIMAL), ("memory activity", Kind.DECIMAL),
    ("temperature", Kind.DECIMAL), ("memory total", Kind.DECIMAL), ("memory used", Kind.DECIMAL),
    ("memory free", Kind.DECIMAL), ("power", Kind.DECIMAL), ("power limit", Kind.DECIMAL),
    ("clock speed", Kind.DECIMAL), ("memory clock", Kind.DECIMAL), ("highest clock", Kind.DECIMAL),
    ("performance state", Kind.WHOLE), ("limited by", Kind.TEXT)))
TEMPERATURE = RecordKind("temperature", (("name", Kind.TEXT), ("degrees", Kind.DECIMAL), ("readable", Kind.YES_NO),
                                         ("why", Kind.TEXT)))
FAN = RecordKind("fan", (("name", Kind.TEXT), ("speed", Kind.DECIMAL), ("readable", Kind.YES_NO), ("why", Kind.TEXT)))
RECORDS = (PROCESSOR, MEMORY, DRIVE, BATTERY, NETWORK, PROGRAM, GRAPHICS_CARD, TEMPERATURE, FAN)


PROGRAM_OR_ID = "a running program or its id"  # takes: a running program (its id is given), or a whole number


@dataclass(frozen=True)
class Operation:
    symbol: str          # the bridge's function
    takes: tuple         # what each value must be
    gives: object        # the kind of its answer (None: it gives nothing back)
    words: str           # how it is written, for messages


OPERATIONS = {
    "processor": Operation("alk_sys_processor", (), PROCESSOR, "the computer's processor"),
    "memory": Operation("alk_sys_memory", (), MEMORY, "the computer's memory"),
    "drives": Operation("alk_sys_drives", (), ListKind(DRIVE), "the computer's drives"),
    "battery": Operation("alk_sys_battery", (), BATTERY, "the computer's battery"),
    "network": Operation("alk_sys_network", (), NETWORK, "the computer's network"),
    "programs": Operation("alk_sys_programs", (), ListKind(PROGRAM), "the running programs"),
    "graphics card": Operation("alk_sys_graphics_card", (), GRAPHICS_CARD, "the graphics card"),
    "graphics cards": Operation("alk_sys_graphics_cards", (), ListKind(GRAPHICS_CARD), "the graphics cards"),
    "temperatures": Operation("alk_sys_temperatures", (), ListKind(TEMPERATURE), "the computer's temperatures"),
    "fans": Operation("alk_sys_fans", (), ListKind(FAN), "the computer's fans"),
    "power plan": Operation("alk_sys_power_plan", (), Kind.TEXT, "the computer's power plan"),
    "power plans": Operation("alk_sys_power_plans", (), ListKind(Kind.TEXT), "the computer's power plans"),
    "power mode": Operation("alk_sys_power_mode", (), Kind.TEXT, "the computer's power mode"),
    "priority": Operation("alk_sys_priority", (PROGRAM_OR_ID,), Kind.TEXT, "the priority of"),
    # (the changes)
    "set power plan": Operation("alk_sys_set_power_plan", (Kind.TEXT,), None, "set the power plan to"),
    "set power mode": Operation("alk_sys_set_power_mode", (Kind.TEXT,), None, "set the power mode to"),
    "set priority": Operation("alk_sys_set_priority", (PROGRAM_OR_ID, Kind.TEXT), None, "set the priority of"),
    "undo changes": Operation("alk_sys_undo_changes", (), None, "undo the hardware changes"),
}

# 'the computer's ...': the words after it, and the operation they read
READINGS = {("processor",): "processor", ("memory",): "memory", ("drives",): "drives", ("battery",): "battery",
            ("network",): "network", ("graphics", "cards"): "graphics cards", ("graphics", "card"): "graphics card",
            ("temperatures",): "temperatures", ("fans",): "fans", ("power", "plans"): "power plans",
            ("power", "plan"): "power plan", ("power", "mode"): "power mode"}
# and the readings written without 'the computer's': 'the running programs', 'the graphics card'
OWN_READINGS = {("running", "programs"): "programs", ("graphics", "cards"): "graphics cards",
                ("graphics", "card"): "graphics card"}


def first_system_line(sentences):
    """The first line that uses the pillar (in taught sentences too), or None."""
    from ...checker.checker import _every_node
    from ...reader.tree import SystemStep, SystemValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, (SystemValue, SystemStep)):  # (not 'allow hardware changes' on its own: it reads nothing)
            return node.line
    for sentence in sentences:
        if isinstance(sentence, Teach) and (line := first_system_line(sentence.body)) is not None:
            return line
    return None


def uses_system(sentences) -> bool:
    return first_system_line(sentences) is not None


LOADS_NVML = ("graphics card", "graphics cards", "temperatures", "fans")  # (each reads NVIDIA's cards, if any)


def loads_nvml(sentences) -> bool:
    """Does the program read graphics cards (or temperatures and fans, which include theirs)? On Linux it then loads
    NVIDIA's management library as it reads them, so it is linked with glibc (alankar/bridges/linux)."""
    from ...checker.checker import _every_node
    from ...reader.tree import SystemValue, Teach
    for node in _every_node(sentences):
        if isinstance(node, SystemValue) and node.op in LOADS_NVML:
            return True
    return any(isinstance(sentence, Teach) and loads_nvml(sentence.body) for sentence in sentences)
