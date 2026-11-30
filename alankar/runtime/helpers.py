"""Runtime: the small built-in helpers that ship inside every Alankar program.

Each helper is written directly as LLVM IR and added to a program's module
the first time the program needs it, so a program carries only the helpers
it actually uses. Helpers are 'internal', which lets LLVM inline them away
entirely when that is faster.

Helpers lean on the C runtime that comes with Windows (puts, printf) for
input and output; a later version can replace those with direct system calls
for the smallest boards.
"""

from __future__ import annotations

from typing import Callable

from llvmlite import ir

VOID = ir.VoidType()
I32 = ir.IntType(32)
I64 = ir.IntType(64)
F64 = ir.DoubleType()
PTR = ir.PointerType()  # LLVM's opaque pointer; text is a pointer to UTF-8 bytes ending in 0

UTF8_CODE_PAGE = 65001

HelperBody = Callable[["Runtime", ir.Function], None]
_HELPERS: dict[str, tuple[ir.FunctionType, HelperBody]] = {}


def _helper(name: str, returns: ir.Type, *params: ir.Type):
    def register(body: HelperBody) -> HelperBody:
        _HELPERS[name] = (ir.FunctionType(returns, params), body)
        return body
    return register


class Runtime:
    """Adds helpers, outside functions and constant text to one module, on demand."""

    def __init__(self, module: ir.Module):
        self.module = module
        self._texts: dict[str, ir.GlobalVariable] = {}

    def helper(self, name: str) -> ir.Function:
        if name in self.module.globals:
            return self.module.globals[name]
        signature, body = _HELPERS[name]
        fn = ir.Function(self.module, signature, name)
        fn.linkage = "internal"
        body(self, fn)
        return fn

    def outside_function(self, name: str, returns: ir.Type, params: list[ir.Type], var_arg=False) -> ir.Function:
        """Declare a function provided by the operating system or C runtime."""
        if name in self.module.globals:
            return self.module.globals[name]
        return ir.Function(self.module, ir.FunctionType(returns, params, var_arg=var_arg), name)

    def text(self, value: str) -> ir.GlobalVariable:
        """A constant piece of text in the program, stored once however often it is used."""
        if value not in self._texts:
            data = bytearray(value.encode("utf-8") + b"\0")
            kind = ir.ArrayType(ir.IntType(8), len(data))
            gv = ir.GlobalVariable(self.module, kind, name=self.module.get_unique_name("text"))
            gv.global_constant = True
            gv.linkage = "private"
            gv.unnamed_addr = True
            gv.initializer = ir.Constant(kind, data)
            self._texts[value] = gv
        return self._texts[value]


# --- Show ---------------------------------------------------------------------

@_helper("alk_show_text", VOID, PTR)
def _show_text(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    puts = rt.outside_function("puts", I32, [PTR])  # writes the text and a new line
    b.call(puts, [fn.args[0]])
    b.ret_void()


@_helper("alk_show_whole", VOID, I64)
def _show_whole(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    b.call(printf, [rt.text("%lld\n"), fn.args[0]])
    b.ret_void()


@_helper("alk_show_decimal", VOID, F64)
def _show_decimal(rt: Runtime, fn: ir.Function) -> None:
    b = ir.IRBuilder(fn.append_basic_block())
    printf = rt.outside_function("printf", I32, [PTR], var_arg=True)
    # Up to 15 significant digits: 0.1 plus 0.2 shows as 0.3, the way a person expects.
    b.call(printf, [rt.text("%.15g\n"), fn.args[0]])
    b.ret_void()


# --- Console set-up -----------------------------------------------------------

@_helper("alk_use_utf8_console", VOID)
def _use_utf8_console(rt: Runtime, fn: ir.Function) -> None:
    """Tell the Windows console to read our bytes as UTF-8, so text in any
    language (नमस्ते, こんにちは) shows correctly. Only added if a program has such text."""
    b = ir.IRBuilder(fn.append_basic_block())
    set_cp = rt.outside_function("SetConsoleOutputCP", I32, [I32])
    b.call(set_cp, [ir.Constant(I32, UTF8_CODE_PAGE)])
    b.ret_void()
