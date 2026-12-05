"""The runtime on bare metal: a program built with 'alankar build for bare metal' has no operating system under it,
so nothing of Windows or of a C library is there. Its program is joined only with Alankar OS's own small kernel
(alankar/bridges/bare_metal/kernel.c), which stands on the computer's firmware (UEFI).

What changes:
  * the usual helpers are switched off: Alankar's memory arena (memory handed out from blocks a C library gives it,
    one set per thread), its output buffer, its console set-up and its stack guard are left out, and the
    kernel's own functions of the same names take their place (KERNEL_HELPERS)
  * memory comes only from the kernel's memory manager, and nothing is given back automatically
  * the few C library functions the remaining helpers use (copying memory, measuring text, making text from
    numbers, the maths functions) are the kernel's own small versions (KERNEL_C)
  * a few Windows functions the helpers use have a kernel function that does the same job (RENAMED)
  * everything else needs an operating system, and using it is a mistake that says what it was for. The checker
    (alankar/checker/bare_metal.py) finds those sentences first, by their line; this is the last guard, for
    anything that reaches the build another way.
"""

from __future__ import annotations

from llvmlite import ir

from ..errors import AlankarError

TARGET = "bare metal"
TRIPLE = "x86_64-unknown-windows-msvc"  # (UEFI programs are PE files, and use Microsoft's way of calling functions)

# The runtime's own helpers that the kernel provides instead, with the same names and shapes.
KERNEL_HELPERS = {
    "alk_alloc", "alk_calloc", "alk_realloc", "alk_free",              # memory: the kernel's memory manager
    "alk_out_write", "alk_out_flush", "alk_out_line", "alk_out_text",   # output: straight to the screen
    "alk_flush_everything", "alk_putchar", "alk_printf",
    "alk_exit", "alk_stop", "alk_stop_with",                            # ending, and stopping with a problem
    "alk_read_line", "alk_next_key", "alk_free_memory", "alk_used_memory",
    "alk_thread_start", "alk_thread_begin", "alk_thread_done", "alk_thread_finish",  # steps taking turns
    "alk_restart", "alk_switch_off",                                    # the computer itself                                    # what is typed, from the keyboard
}

# The C library functions the kernel has its own versions of (alankar/bridges/bare_metal/libc.c).
KERNEL_C = {
    "memcpy", "memmove", "memset", "memcmp", "strlen", "strcmp", "strncmp", "strchr", "strrchr", "strstr",
    "strcspn", "strspn", "toupper", "tolower", "isspace", "isdigit", "isalpha",
    "vsnprintf", "snprintf", "sprintf", "fprintf", "fputs", "fputc", "fflush", "strtod", "strtoll", "atoi",
    "sqrt", "fabs", "pow", "round", "floor", "ceil", "trunc", "fmod", "exp", "log", "log10", "log2", "sin", "cos",
    "tan", "asin", "acos", "atan", "atan2", "hypot", "llabs", "fmin", "fmax", "cbrt", "sinh", "cosh", "tanh",
}

# Windows and C library functions the helpers use, and the kernel function that does the same job.
RENAMED = {
    "malloc": "alk_alloc", "calloc": "alk_calloc", "realloc": "alk_realloc", "free": "alk_free",
    "_strdup": "alk_os_strdup", "puts": "alk_out_line", "printf": "alk_printf", "putchar": "alk_putchar",
    "exit": "alk_exit", "ExitProcess": "alk_exit", "atexit": "alk_os_at_end",
    "__acrt_iob_func": "alk_os_stream",                   # stdin, stdout, stderr: the keyboard, the screen in white, in red
    "Sleep": "alk_os_wait_ms",                            # waiting: the firmware's own timer
    "GetLocalTime": "alk_os_local_time",                  # the time: the computer's clock (the firmware reads it)
    "QueryPerformanceCounter": "alk_os_ticks",            # measuring how long something takes: the processor's
    "QueryPerformanceFrequency": "alk_os_ticks_per_second",  # time-stamp counter
    "AcquireSRWLockExclusive": "alk_os_lock", "ReleaseSRWLockExclusive": "alk_os_unlock",  # (one thing runs at a time)
    "CloseHandle": "alk_os_close",
    "rand_s": "alk_os_random",                            # random numbers: the processor's own (RDRAND), or
}                                                         # its time-stamp counter, stirred

# What a program uses each Windows or C library function for, to say so when it is used on bare metal.
NEEDS_AN_OS = {
    "CreateThread": "doing things at the same time", "WaitForSingleObject": "doing things at the same time",
    "SleepConditionVariableSRW": "doing things at the same time", "WakeAllConditionVariable": "doing things at the same time",
    "GetActiveProcessorCount": "working on the items of a list at the same time",
    "InternetOpenA": "the internet", "InternetOpenUrlA": "getting web pages", "InternetReadFile": "getting web pages",
    "CreateFileW": "files", "ReadFile": "files", "GetFileSizeEx": "files", "_wfopen": "files", "fclose": "files",
    "fread": "files", "fwrite": "files", "fgets": "what is typed", "FindFirstFileW": "the files in a folder",
    "GetFileAttributesW": "checking whether a file exists", "CreateDirectoryW": "making folders",
    "DeleteFileW": "deleting files", "_wpopen": "running other programs", "_wsystem": "running other programs",
    "GetCommandLineW": "the words typed after the program's name", "_wgetenv": "the computer's settings",
    "MultiByteToWideChar": "files and other programs",
}


class NeedsAnOperatingSystem(AlankarError):
    """A program built for bare metal uses something only an operating system gives."""


def refuse(what: str, at=None) -> NeedsAnOperatingSystem:
    return NeedsAnOperatingSystem(
        f"This program uses {what}, which needs an operating system, so it can't be built for bare metal.",
        at=at,
        why="A program built for bare metal is the only thing running on the computer: there is no Windows (or any "
            "other operating system) under it to look after files, the network, other programs or threads.",
        fix="Leave that part out, or put it inside 'if building for windows:' so the bare-metal build skips it.")


def is_kernel_helper(rt, name: str) -> bool:
    return rt.target == TARGET and name in KERNEL_HELPERS


def kernel_helper(rt, name: str, signature: ir.FunctionType) -> ir.Function:
    """The kernel's own function in place of one of the runtime's helpers (declared here, linked in later)."""
    if name in rt.module.globals:
        return rt.module.globals[name]
    return ir.Function(rt.module, signature, name)


def outside_function(rt, name: str, returns, params, var_arg: bool) -> ir.Function:
    """The function to call for `name` in a program built for bare metal."""
    if name.startswith("llvm."):  # (LLVM's own: worked out by the compiler, not called)
        return rt.c_function(name, returns, params, var_arg, routed=True)
    if name in RENAMED:
        name = RENAMED[name]
        if name in KERNEL_HELPERS:
            return rt.helper(name)
        return rt.c_function(name, returns, params, var_arg, routed=True)
    if name in KERNEL_C or name.startswith("alk_os_"):
        return rt.c_function(name, returns, params, var_arg, routed=True)
    raise refuse(NEEDS_AN_OS.get(name, f"'{name}' (a function of Windows or of a C library)"))
