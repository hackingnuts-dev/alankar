"""Runtime: the graphics and games pillar (alankar/bridges/games). Each operation is a small helper, alk_game_<tool>,
that calls the bridge's C function alkg_<tool> in games_bridge.c: the helpers are made from the pillar's table
(alankar/bridges/games/pillar.py: OPERATIONS), so a new operation needs no code here.

A yes or no is one bit in the program and an int in C; anything else is passed as it is (a decimal as a C double,
a whole number as a 64-bit integer, text, records and lists as pointers). An operation that gives nothing back
gives 'yes' to the program, so it can be called like any other helper.
"""

from __future__ import annotations

from llvmlite import ir

from ..kinds import Kind
from .emit import BOOL
from .helpers import F64, I32, I64, PTR, VOID, Runtime, _helper


def machine(kind) -> ir.Type:
    """How a value of this kind is given to (or by) the bridge."""
    from ..bridges.games import pillar
    if kind == pillar.NUMBER or kind is Kind.DECIMAL:
        return F64
    if kind in (Kind.WHOLE, pillar.COLOUR, pillar.KEY):
        return I64
    if kind is Kind.YES_NO:
        return BOOL
    return PTR  # text, a sprite (a record), a list of sprites


def params_of(op) -> list[ir.Type]:
    """The helper's parameters: one for each value written, and for 'a sprite or a list of them', a second one
    saying which (1: a list)."""
    from ..bridges.games import pillar
    made = []
    for kind in op.takes:
        made.append(machine(kind))
        if kind == pillar.SPRITES:
            made.append(I64)
    return made


def _calling(symbol: str, returns: ir.Type, params: list[ir.Type], gives_nothing: bool, first=None):
    """A helper that calls the bridge's `symbol` with its own arguments (after `first`'s, if it has any)."""
    def body(rt: Runtime, fn: ir.Function) -> None:
        b = ir.IRBuilder(fn.append_basic_block())
        extra = first(rt, b) if first else []
        c_returns = VOID if gives_nothing else (I32 if returns == BOOL else returns)
        c_params = [PTR] * len(extra) + [I32 if p == BOOL else p for p in params]
        function = rt.c_function(symbol, c_returns, c_params)
        answer = b.call(function, extra + [b.zext(a, I32) if a.type == BOOL else a for a in fn.args])
        if gives_nothing:
            b.ret(ir.Constant(BOOL, 1))
        elif returns == BOOL:
            b.ret(b.icmp_signed("!=", answer, ir.Constant(I32, 0)))
        else:
            b.ret(answer)
    return body


def _register() -> None:
    from ..bridges.games.pillar import OPERATIONS
    for op in OPERATIONS.values():
        params = params_of(op)
        returns = machine(op.gives) if op.gives is not None else BOOL
        _helper(f"alk_game_{op.tool}", returns, *params)(
            _calling(f"alkg_{op.tool}", returns, params, op.gives is None))
    # the steps the translator adds itself: the program's own stop goes to the bridge, so a game's mistakes end
    # the program as any other does (its output so far shown, and a box when there is no console)
    _helper("alk_game_begin", BOOL, PTR, BOOL, BOOL)(_calling(
        "alkg_begin", BOOL, [PTR, BOOL, BOOL], True, first=lambda rt, b: [b.bitcast(rt.helper("alk_stop"), PTR)]))
    _helper("alk_game_next_frame", BOOL)(_calling("alkg_next_frame", BOOL, [], False))
    _helper("alk_game_finish", BOOL)(_calling("alkg_finish", BOOL, [], True))


_register()
