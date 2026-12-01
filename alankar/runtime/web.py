"""The runtime in a web page: programs built with 'alankar build for web' are WebAssembly using the WASI C
library (from Zig), so the helpers keep calling the same C functions (printf, malloc, strtod, ...).

What is different on the web:
  * a few functions have other names there (Microsoft's _strdup is strdup, ...)
  * a few Windows functions the helpers use have small stand-ins here, written with the C library
    (the time, random numbers, waiting, measuring how long something takes)
  * the rest of Windows (threads, the internet, folders, running other programs, ...) isn't there:
    using it is a mistake that says which part of the program needs it
"""

from __future__ import annotations

from llvmlite import ir

from ..errors import AlankarError

I8, I16, I32, I64, F64, PTR, VOID = (ir.IntType(8), ir.IntType(16), ir.IntType(32), ir.IntType(64), ir.DoubleType(),
                                     ir.PointerType(), ir.VoidType())

RENAMED = {"_strdup": "strdup", "_stricmp": "strcasecmp", "_ftelli64": "ftello", "_fseeki64": "fseeko",
           "ExitProcess": "exit"}

# Windows functions with no stand-in on the web, and what a program uses them for.
NOT_ON_THE_WEB = {
    "CreateThread": "doing things at the same time (and 'give each')",
    "InternetOpenA": "the internet (getting web pages or asking the AI)", "InternetOpenUrlA": "getting web pages",
    "InternetCrackUrlA": "asking the AI",
    "_popen": "running other programs", "system": "running other programs",
    "FindFirstFileW": "listing the files in a folder", "GetFileAttributesW": "checking whether a file exists",
    "CreateDirectoryW": "making folders", "DeleteFileW": "deleting files",
    "CommandLineToArgvW": "the words typed after the program's name", "GetCommandLineW": "the words typed after "
                                                                                       "the program's name",
    "GetActiveProcessorCount": "working on the items of a list at the same time",
}


class NotOnTheWeb(AlankarError):
    """A program uses something a web page can't do."""


def outside_function(rt, name: str, returns, params, var_arg: bool) -> ir.Function:
    """The function to call for `name` in a program built for the web."""
    if name in NOT_ON_THE_WEB:
        raise NotOnTheWeb(f"This program uses {NOT_ON_THE_WEB[name]}, which a web page can't do.",
                          why="A program built for the web runs inside a browser, which keeps it away from the rest "
                              "of the computer.",
                          fix="Put those steps inside 'if building for windows:', so they are left out of the web "
                              "build.")
    if name in _STAND_INS:
        if name not in rt.module.globals:
            fn = ir.Function(rt.module, ir.FunctionType(returns, params, var_arg=var_arg), name)
            fn.linkage = "internal"
            _STAND_INS[name](rt, fn)
        return rt.module.globals[name]
    name = RENAMED.get(name, name)
    if name in SIZES:
        return _sized(rt, name, returns, params)
    if name in rt.module.globals:
        return rt.module.globals[name]
    return ir.Function(rt.module, ir.FunctionType(returns, params, var_arg=var_arg), name)


# C functions that take or give back a size (size_t), which is 32 bits on the web and 64 on Windows:
# name -> (which of its values are sizes, does it give back a size)
SIZES = {"malloc": ((0,), False), "calloc": ((0, 1), False), "realloc": ((1,), False), "memcpy": ((2,), False),
         "memmove": ((2,), False), "memset": ((2,), False), "memcmp": ((2,), False), "strlen": ((), True),
         "strncmp": ((2,), False), "fread": ((1, 2), True), "fwrite": ((1, 2), True), "qsort": ((1, 2), False),
         "strcspn": ((), True), "strspn": ((), True), "setvbuf": ((3,), False), "snprintf": ((1,), False)}


def _sized(rt, name: str, returns, params) -> ir.Function:
    """A stand-in with the helpers' 64-bit sizes, which calls the C function with 32-bit ones."""
    wrapper = f"alk.web.{name}"
    if wrapper in rt.module.globals:
        return rt.module.globals[wrapper]
    sizes, gives_size = SIZES[name]
    real_params = [I32 if i in sizes else p for i, p in enumerate(params)]
    real = rt.module.globals.get(name) or ir.Function(
        rt.module, ir.FunctionType(I32 if gives_size else returns, real_params), name)
    fn = ir.Function(rt.module, ir.FunctionType(returns, params), wrapper)
    fn.linkage = "internal"
    b = ir.IRBuilder(fn.append_basic_block())
    given = [b.trunc(a, I32) if i in sizes else a for i, a in enumerate(fn.args)]
    answer = b.call(real, given)
    if isinstance(returns, ir.VoidType):
        b.ret_void()
    else:
        b.ret(b.zext(answer, I64) if gives_size else answer)
    return fn


def stream(rt, b: ir.IRBuilder, number: int) -> ir.Value:
    """stdin, stdout or stderr: in the WASI C library, each is a variable holding the FILE."""
    name = ("stdin", "stdout", "stderr")[number]
    if name in rt.module.globals:
        variable = rt.module.globals[name]
    else:
        variable = ir.GlobalVariable(rt.module, PTR, name=name)
        variable.linkage = "external"
    return b.load(variable, typ=PTR)


def _c(rt, name, returns, params):
    return outside_function(rt, name, returns, params, False)


def _rand_s(rt, fn):
    """rand_s(&n): a random 32-bit number, from the browser's own random numbers (through arc4random)."""
    b = ir.IRBuilder(fn.append_basic_block())
    b.store(b.call(_c(rt, "arc4random", I32, []), []), fn.args[0])
    b.ret(ir.Constant(I32, 0))


def _sleep(rt, fn):
    b = ir.IRBuilder(fn.append_basic_block())
    b.call(_c(rt, "usleep", I32, [I32]), [b.mul(fn.args[0], ir.Constant(I32, 1000))])
    b.ret_void()


_TIMESPEC = ir.LiteralStructType([I64, I32])  # time_t seconds, long nanoseconds (32 bits here)


def _counter(rt, fn):
    """QueryPerformanceCounter: the time in nanoseconds (see _frequency)."""
    b = ir.IRBuilder(fn.append_basic_block())
    now = b.alloca(_TIMESPEC)
    b.call(_c(rt, "timespec_get", I32, [PTR, I32]), [now, ir.Constant(I32, 1)])
    seconds = b.load(b.gep(now, [ir.Constant(I32, 0), ir.Constant(I32, 0)], source_etype=_TIMESPEC), typ=I64)
    nanos = b.load(b.gep(now, [ir.Constant(I32, 0), ir.Constant(I32, 1)], source_etype=_TIMESPEC), typ=I32)
    b.store(b.add(b.mul(seconds, ir.Constant(I64, 1_000_000_000)), b.sext(nanos, I64)), fn.args[0])
    b.ret(ir.Constant(I32, 1))


def _frequency(rt, fn):
    b = ir.IRBuilder(fn.append_basic_block())
    b.store(ir.Constant(I64, 1_000_000_000), fn.args[0])
    b.ret(ir.Constant(I32, 1))


_TM = ir.ArrayType(I32, 11)  # struct tm: sec, min, hour, mday, mon, year, wday, yday, isdst, gmtoff, zone


def _local_time(rt, fn):
    """GetLocalTime(&SYSTEMTIME): the date and time now (a browser gives the time in UTC)."""
    b = ir.IRBuilder(fn.append_basic_block())
    seconds = b.alloca(I64)
    b.store(b.call(_c(rt, "time", I64, [PTR]), [ir.Constant(PTR, None)]), seconds)
    parts = b.alloca(_TM)
    b.call(_c(rt, "gmtime_r", PTR, [PTR, PTR]), [seconds, parts])
    tm = lambda i: b.load(b.gep(parts, [ir.Constant(I32, 0), ir.Constant(I32, i)], source_etype=_TM), typ=I32)
    year, month = b.add(tm(5), ir.Constant(I32, 1900)), b.add(tm(4), ir.Constant(I32, 1))
    systemtime = ir.ArrayType(I16, 8)
    for i, value in enumerate((year, month, tm(6), tm(3), tm(2), tm(1), tm(0), ir.Constant(I32, 0))):
        b.store(b.trunc(value, I16), b.gep(fn.args[0], [ir.Constant(I32, 0), ir.Constant(I32, i)],
                                           source_etype=systemtime))
    b.ret_void()


def _nothing(rt, fn):
    """A lock: a page runs one thing at a time, so there is nothing to wait for."""
    ir.IRBuilder(fn.append_basic_block()).ret_void()


_STAND_INS = {"AcquireSRWLockExclusive": _nothing, "ReleaseSRWLockExclusive": _nothing, "rand_s": _rand_s, "Sleep": _sleep, "QueryPerformanceCounter": _counter,
              "QueryPerformanceFrequency": _frequency, "GetLocalTime": _local_time}
