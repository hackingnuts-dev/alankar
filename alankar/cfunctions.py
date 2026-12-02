"""Calling functions written in C: 'use the C function abs'.

A C function's kinds are never written for the functions of the C library: they are known here. For a
function of your own (in a .obj or .lib file next to the program), the sentence says them in words:

    use the C function cube from maths.obj, which takes a whole number and gives back a whole number
    use the C function mix from colours.lib, which takes two decimal numbers and gives back a decimal number
    use the C function beep from sounds.obj, which takes nothing and gives back nothing

The C types used for a function described in words: a whole number is a `long long`, a decimal number a
`double`, text a `const char *` (UTF-8, ending in 0), and yes or no an `int` (0 is no).
"""

from __future__ import annotations

from dataclasses import dataclass

from .kinds import Kind, ListKind, OutsideKind

# C types: "int" (32 bits), "long long" (64), "double", "text" (char *), "void"
C_KINDS = {"int": Kind.WHOLE, "long long": Kind.WHOLE, "double": Kind.DECIMAL, "text": Kind.TEXT,
           "bool": Kind.YES_NO, "void": None}
# Only a Python function (alankar/bridges/python.py) takes or gives these: a list of one of the kinds
# above ("list:double"), or a Python value of its own ("python").
PYTHON_ONLY = ("python", "list:")


def kind_of_type(c_type: str):
    if c_type == "python":
        from .bridges.python import PYTHON_VALUE
        return PYTHON_VALUE
    if c_type.startswith("list:"):
        return ListKind(C_KINDS[c_type[5:]])
    return C_KINDS[c_type]


@dataclass(frozen=True)
class CFunction:
    name: str
    params: tuple[str, ...]  # C types
    returns: str             # C type
    library: str = ""        # "" for the C library; otherwise the .obj or .lib file, as written
    python: str = ""         # a Python function: the library it is in ('statistics', 'os.path')
    method: bool = False     # a Python method: called on the first value it is given
    python_name: str = ""    # its name in Python, when the program calls it something else ('as letters')

    @property
    def outside_name(self) -> str:
        """The name it has in Python."""
        return self.python_name or self.name

    @property
    def param_kinds(self) -> tuple:
        return tuple(kind_of_type(p) for p in self.params)

    @property
    def result_kind(self):
        return kind_of_type(self.returns)

    @property
    def bridged(self) -> bool:
        """Is it Python's, not C's? (it runs at Python speed, through the Python bridge)"""
        return bool(self.python) or self.method


_D, _I, _T = "double", "int", "text"
C_LIBRARY = {name: CFunction(name, params, returns) for name, params, returns in [
    ("abs", ("long long",), "long long"), ("labs", ("long long",), "long long"),  # (both call llabs)
    ("llabs", ("long long",), "long long"),
    ("sqrt", (_D,), _D), ("cbrt", (_D,), _D), ("pow", (_D, _D), _D), ("exp", (_D,), _D), ("log", (_D,), _D),
    ("log10", (_D,), _D), ("log2", (_D,), _D), ("floor", (_D,), _D), ("ceil", (_D,), _D), ("round", (_D,), _D),
    ("trunc", (_D,), _D), ("fabs", (_D,), _D), ("fmod", (_D, _D), _D), ("hypot", (_D, _D), _D),
    ("sin", (_D,), _D), ("cos", (_D,), _D), ("tan", (_D,), _D), ("asin", (_D,), _D), ("acos", (_D,), _D),
    ("atan", (_D,), _D), ("atan2", (_D, _D), _D), ("fmin", (_D, _D), _D), ("fmax", (_D, _D), _D),
    ("rand", (), _I), ("srand", (_I,), "void"), ("toupper", (_I,), _I), ("tolower", (_I,), _I),
    ("isdigit", (_I,), _I), ("isalpha", (_I,), _I), ("isspace", (_I,), _I), ("putchar", (_I,), _I),
    ("getchar", (), _I), ("strlen", (_T,), "long long"), ("atoi", (_T,), _I), ("atof", (_T,), _D),
    ("puts", (_T,), _I), ("system", (_T,), _I), ("clock", (), _I),
]}

_KIND_WORDS = {("whole", "number"): "long long", ("whole", "numbers"): "long long",
               ("decimal", "number"): "double", ("decimal", "numbers"): "double",
               ("text",): "text", ("texts",): "text", ("yes", "or", "no"): "bool"}
_COUNTS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


class SignatureError(ValueError):
    """The words describing a C function's kinds can't be read."""


def read_signature(words: list[str], python: bool = False) -> tuple[tuple[str, ...], str]:
    """'takes a whole number and a decimal number and gives back text' -> (('long long', 'double'), 'text').
    python: for a Python function, which can also take and give lists and Python values."""
    if not words or words[0] != "takes" or "gives" not in words:
        raise SignatureError("say what it takes and what it gives back")
    at = words.index("gives")
    takes, gives = words[1:at], words[at + 1:]
    if takes and takes[-1] == "and":
        takes = takes[:-1]
    if gives[:1] != ["back"]:
        raise SignatureError("write 'gives back'")
    returns = "void" if gives[1:] == ["nothing"] else _one_kind(gives[1:], python)
    params: list[str] = []
    if takes != ["nothing"]:
        for part in " ".join(takes).split(" and "):
            piece = part.split()
            count = _COUNTS.get(piece[0], None) if piece else None
            if count is not None:
                piece = piece[1:]
            params += [_one_kind(piece, python)] * (count or 1)
    return tuple(params), returns


def _one_kind(words: list[str], python: bool = False) -> str:
    words = [w for w in words if w not in ("a", "an")]
    if words[:1] in (["list"], ["lists"]) and words[1:2] == ["of"]:
        if not python:
            raise SignatureError("a C function can't take or give back a list (a Python function can)")
        inner = _KIND_WORDS.get(tuple(words[2:])) or _KIND_WORDS.get(tuple(words[2:]) + ("number",))
        if inner is None or inner == "bool":
            raise SignatureError(f"'{' '.join(words)}' isn't a kind of list I know; use a list of whole numbers, "
                                 f"a list of decimal numbers or a list of text")
        return "list:" + inner
    if words in (["python", "value"], ["python", "values"]):
        if not python:
            raise SignatureError("only a Python function can take or give back a Python value")
        return "python"
    kind = _KIND_WORDS.get(tuple(words))
    if kind is None:
        extra = ", a list of whole numbers (or decimal numbers, or text), or a Python value" if python else ""
        raise SignatureError(f"'{' '.join(words)}' isn't a kind I know; use a whole number, a decimal number, "
                             f"text, or yes or no{extra}")
    return kind
