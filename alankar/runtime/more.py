"""Runtime helpers for the system, number formats and other newer parts of the language.

Written with Emit (see emit.py), which gives IR variables, ifs and loops.
"""

from __future__ import annotations

from llvmlite import ir

from .emit import BOOL, Emit, F64, I32, I64, I8, PTR, VOID
from .helpers import Runtime, _helper

I16 = ir.IntType(16)  # (a WASI error number)


@_helper("alk_in_base", PTR, I64, I64)
def _in_base(rt: Runtime, fn: ir.Function) -> None:
    """A whole number written in base 2, 8 or 16 ('ff'; '-ff' for a negative number)."""
    e = Emit(rt, fn)
    number, base = fn.args
    text = e.malloc(72)
    digits = e.text("0123456789abcdef")
    negative = e.b.icmp_signed("<", number, e.c(0))
    # work with the number as unsigned and positive (minus the smallest whole number is too big otherwise)
    left = e.var(I64, e.b.select(negative, e.b.sub(e.c(0), number), number))
    at = e.var(I64, 71)
    e.store(e.c(0, I8), text, 71, I8)
    def step():
        e.add_to(at, -1)
        digit = e.b.urem(e.get(left), base)
        e.store(e.b.load(e.at(digits, digit, I8), typ=I8), text, e.get(at), I8)
        e.set(left, e.b.udiv(e.get(left), base))
    step()
    e.loop(lambda: e.b.icmp_unsigned("!=", e.get(left), e.c(0)), step)
    with e.when(negative):
        e.add_to(at, -1)
        e.store(e.c(ord("-"), I8), text, e.get(at), I8)
    e.ret(e.at(text, e.get(at), I8))


@_helper("alk_setting", PTR, PTR)
def _setting(rt: Runtime, fn: ir.Function) -> None:
    """An environment setting's text (a copy), or nothing (an empty pointer) if there is no such setting."""
    e = Emit(rt, fn)
    if rt.target == "web":
        found = e.outside("getenv", PTR, [PTR], fn.args[0])
        with e.when(e.b.icmp_unsigned("==", found, ir.Constant(PTR, None))):
            e.ret(ir.Constant(PTR, None))
        e.ret(e.outside("_strdup", PTR, [PTR], found))
        return
    found = e.outside("_wgetenv", PTR, [PTR], _wide(e, fn.args[0]))  # (getenv turned 'é' into '?')
    with e.when(e.b.icmp_unsigned("==", found, ir.Constant(PTR, None))):
        e.ret(ir.Constant(PTR, None))
    e.ret(_utf8(e, found))


def _utf8(e: Emit, wide: ir.Value) -> ir.Value:
    """Windows' UTF-16 text (ending in 0) as Alankar's UTF-8 text."""
    convert = ("WideCharToMultiByte", I32, [I32, I32, PTR, I32, PTR, I32, PTR, PTR])
    null = ir.Constant(PTR, None)
    size = e.outside(*convert, e.c(65001, I32), e.c(0, I32), wide, e.c(-1, I32), null, e.c(0, I32), null, null)
    made = e.malloc(e.b.zext(e.b.add(size, e.c(1, I32)), I64))
    e.outside(*convert, e.c(65001, I32), e.c(0, I32), wide, e.c(-1, I32), made, size, null, null)
    e.store(e.c(0, I8), made, e.b.zext(size, I64), I8)
    return made


def _wide(e: Emit, text: ir.Value) -> ir.Value:
    """Alankar's UTF-8 text as Windows' UTF-16 text (ending in 0)."""
    convert = ("MultiByteToWideChar", I32, [I32, I32, PTR, I32, PTR, I32])
    null = ir.Constant(PTR, None)
    size = e.outside(*convert, e.c(65001, I32), e.c(0, I32), text, e.c(-1, I32), null, e.c(0, I32))
    made = e.malloc(e.b.mul(e.b.zext(e.b.add(size, e.c(1, I32)), I64), e.c(2)))
    e.outside(*convert, e.c(65001, I32), e.c(0, I32), text, e.c(-1, I32), made, size)
    e.store(e.c(0, ir.IntType(16)), made, e.b.zext(size, I64), ir.IntType(16))
    return made


@_helper("alk_open_file", PTR, PTR, PTR)
def _open_file(rt: Runtime, fn: ir.Function) -> None:
    """fopen, for a file name in any language: on Windows, fopen reads the name in an old code page (so 'été.txt'
    became 'Ã©tÃ©.txt'), so the name and mode go to _wfopen as UTF-16."""
    e = Emit(rt, fn)
    path, mode = fn.args
    if rt.target == "web":
        e.ret(e.outside("fopen", PTR, [PTR, PTR], path, mode))
        return
    e.ret(e.outside("_wfopen", PTR, [PTR, PTR], _wide(e, path), _wide(e, mode)))


@_helper("alk_typed_words", PTR)
def _typed_words(rt: Runtime, fn: ir.Function) -> None:
    """The words typed after the program's name, as a list of text (Windows splits them, quotes and all). Built for
    WebAssembly, they are the WASI arguments: a page has none, and a cloud function is given its text there
    (alankar/bridges/cloud/function_runner.mjs)."""
    e = Emit(rt, fn)
    if rt.target == "web":
        count, size = e.var(I32, 0), e.var(I32, 0)
        e.outside("__wasi_args_sizes_get", I16, [PTR, PTR], count, size)  # (wasi-libc's, sizes 32 bits)
        total = e.b.zext(e.get(count), I64)
        pointers = e.malloc(e.b.add(e.b.mul(total, e.c(4)), e.c(4)))  # (pointers are 4 bytes in WebAssembly)
        letters = e.malloc(e.b.add(e.b.zext(e.get(size), I64), e.c(1)))
        e.outside("__wasi_args_get", I16, [PTR, PTR], pointers, letters)
        made = e.helper("alk_list_new", total)
        with e.counting(1, total) as at:  # (the first is the program's own name)
            word = e.load(pointers, at, PTR)
            e.helper("alk_list_push", made, e.b.ptrtoint(word, I64))
        e.ret(made)
        return
    count = e.var(I32, 0)
    line = e.outside("GetCommandLineW", PTR, [])
    words = e.outside("CommandLineToArgvW", PTR, [PTR, PTR], line, count)
    total = e.b.sext(e.get(count), I64)
    made = e.helper("alk_list_new", total)
    with e.counting(1, total) as at:
        text = _utf8(e, e.load(words, at, PTR))
        e.helper("alk_list_push", made, e.b.ptrtoint(text, I64))
    e.ret(made)


# The keys a Windows console reports with two codes (0 or 224, then this one), by their second code.
_CONSOLE_KEYS = {72: "up", 80: "down", 75: "left", 77: "right", 71: "home", 79: "end", 73: "page up",
                 81: "page down", 82: "insert", 83: "delete", 133: "f11", 134: "f12",
                 **{59 + n: f"f{n + 1}" for n in range(10)}}
# Keys that type a control letter, by that letter.
_CONTROL_KEYS = {13: "enter", 10: "enter", 8: "backspace", 127: "backspace", 9: "tab", 27: "escape"}


@_helper("alk_next_key", PTR)
def _next_key(rt: Runtime, fn: ir.Function) -> None:
    """'the next key pressed': waits for a key, and gives the letter it typed as text, or the key's name ("enter",
    "up", "f1"). Nothing is shown. In a console, each key is read as it is pressed (_getwch, which doesn't show it);
    when what is typed comes from a file or another program instead, it is the next letter there, and the end of a
    line is "enter". (Bare metal has its own, in the kernel.)"""
    e = Emit(rt, fn)
    b = e.b
    from .helpers import _flush_all, _stream
    _flush_all(rt, b)

    def give(name: str) -> None:  # a copy, as the program's own text
        made = e.malloc(len(name) + 1)
        e.outside("memcpy", PTR, [PTR, PTR, I64], made, e.text(name), e.c(len(name) + 1))
        e.ret(made)

    def control(letter: ir.Value) -> None:
        for code, name in _CONTROL_KEYS.items():
            with e.when(b.icmp_unsigned("==", letter, e.c(code, I32))):
                give(name)

    names = ir.ArrayType(PTR, 256)
    table = ir.GlobalVariable(rt.module, names, name=rt.module.get_unique_name("console_keys"))
    table.global_constant, table.linkage = True, "private"
    table.initializer = ir.Constant(names, [e.text(_CONSOLE_KEYS[n]) if n in _CONSOLE_KEYS else ir.Constant(PTR, None)
                                            for n in range(256)])

    if rt.target == "web":
        console = e.c(0, ir.IntType(1))
    else:
        mode = e.var(I32, 0)
        handle = e.outside("GetStdHandle", PTR, [I32], e.c(-10, I32))
        console = b.icmp_unsigned("!=", e.outside("GetConsoleMode", I32, [PTR, PTR], handle, mode), e.c(0, I32))

    def from_the_console() -> None:
        getwch = rt.outside_function("_getwch", I32, [])
        letter = b.and_(b.call(getwch, []), e.c(0xFFFF, I32))
        two_codes = b.or_(b.icmp_unsigned("==", letter, e.c(0, I32)), b.icmp_unsigned("==", letter, e.c(0xE0, I32)))

        def named_key() -> None:
            second = b.and_(b.call(getwch, []), e.c(0xFF, I32))
            name = e.load(table, b.zext(second, I64), PTR)
            with e.when(b.icmp_unsigned("!=", name, ir.Constant(PTR, None))):
                size = b.add(e.outside("strlen", I64, [PTR], name), e.c(1))
                made = e.malloc(size)
                e.outside("memcpy", PTR, [PTR, PTR, I64], made, name, size)
                e.ret(made)
            # (any other: waited past)

        def letter_key() -> None:
            with e.when(b.icmp_unsigned("==", letter, e.c(3, I32))):  # Ctrl+C stops the program, as it usually does
                e.outside("exit", VOID, [I32], e.c(130, I32))
                b.unreachable()
            control(letter)
            with e.when(b.icmp_unsigned(">=", letter, e.c(32, I32))):
                wide = e.malloc(8)
                e.store(b.trunc(letter, ir.IntType(16)), wide, 0, ir.IntType(16))
                e.store(e.c(0, ir.IntType(16)), wide, 1, ir.IntType(16))
                high = b.and_(b.icmp_unsigned(">=", letter, e.c(0xD800, I32)), b.icmp_unsigned("<", letter, e.c(0xDC00, I32)))
                with e.when(high):  # a letter beyond the first 65,536 comes in two halves
                    low = b.and_(b.call(getwch, []), e.c(0xFFFF, I32))
                    e.store(b.trunc(low, ir.IntType(16)), wide, 1, ir.IntType(16))
                    e.store(e.c(0, ir.IntType(16)), wide, 2, ir.IntType(16))
                e.ret(_utf8(e, wide))
            # (another control letter: waited past)

        e.choose(two_codes, named_key, letter_key)

    def from_a_stream() -> None:
        fgetc = rt.outside_function("fgetc", I32, [PTR])
        letter = b.call(fgetc, [_stream(rt, b, 0)])
        with e.when(b.icmp_signed("<", letter, e.c(0, I32))):
            e.stop(e.text("\nThe program waited for a key, but there was nothing more to read. "
                          "Run it in a terminal so you can press keys."))
        with e.when(b.icmp_unsigned("!=", letter, e.c(13, I32))):  # (a Windows line ending's \r: the \n is enter)
            control(letter)
            with e.when(b.icmp_unsigned(">=", letter, e.c(32, I32))):
                more = e.var(I32, 0)  # the bytes after the first, in UTF-8
                e.choose(b.icmp_unsigned(">=", letter, e.c(0xF0, I32)), lambda: e.set(more, e.c(3, I32)), lambda: e.choose(
                    b.icmp_unsigned(">=", letter, e.c(0xE0, I32)), lambda: e.set(more, e.c(2, I32)), lambda: e.choose(
                        b.icmp_unsigned(">=", letter, e.c(0xC0, I32)), lambda: e.set(more, e.c(1, I32)), lambda: None)))
                made = e.malloc(5)
                e.store(b.trunc(letter, I8), made, 0, I8)
                count = b.zext(e.get(more), I64)
                with e.counting(1, b.add(count, e.c(1))) as at:
                    e.store(b.trunc(b.call(fgetc, [_stream(rt, b, 0)]), I8), made, at, I8)
                e.store(e.c(0, I8), made, b.add(count, e.c(1)), I8)
                e.ret(made)

    e.loop(lambda: e.c(1, ir.IntType(1)), lambda: e.choose(console, from_the_console, from_a_stream))
    e.finish()


def _only_on_bare_metal(rt: Runtime, fn: ir.Function) -> None:
    raise AssertionError(f"{fn.name} is Alankar OS's (the kernel's memory.c): the translator refuses it elsewhere")


_helper("alk_free_memory", I64)(_only_on_bare_metal)
_helper("alk_used_memory", I64)(_only_on_bare_metal)
_helper("alk_restart", I64)(_only_on_bare_metal)
_helper("alk_switch_off", I64)(_only_on_bare_metal)


@_helper("alk_bytes_of", PTR, PTR)
def _bytes_of(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    length = e.outside("strlen", I64, [PTR], fn.args[0])
    made = e.helper("alk_list_new", length)
    with e.counting(0, length) as at:
        e.helper("alk_list_push", made, e.b.zext(e.load(fn.args[0], at, I8), I64))
    e.ret(made)


@_helper("alk_text_from_bytes", PTR, PTR, PTR)
def _text_from_bytes(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    items, message = fn.args
    length = e.helper("alk_list_length", items)
    made = e.malloc(e.b.add(length, e.c(1)))
    with e.counting(0, length) as at:
        byte = e.helper("alk_list_get", items, e.b.add(at, e.c(1)), e.text(""))
        with e.when(e.b.icmp_unsigned(">", byte, e.c(255))):  # (a negative number is a huge unsigned one)
            e.helper("alk_stop_with", message, e.b.sitofp(byte, F64))
            e.b.unreachable()
        with e.when(e.b.icmp_signed("==", byte, e.c(0))):  # text ends at a 0 byte, so it can't hold one inside
            e.stop(e.text("Text can't hold the byte 0: text ends where a 0 byte is, so everything after it would "
                          "be lost. Keep data with 0 bytes in it as a list of numbers instead."))
        e.store(e.b.trunc(byte, I8), made, at, I8)
    e.store(e.c(0, I8), made, length, I8)
    e.ret(made)


@_helper("alk_clock", F64)
def _clock(rt: Runtime, fn: ir.Function) -> None:
    """Seconds since some moment, to the nearest microsecond or better (for measuring how long things take)."""
    e = Emit(rt, fn)
    ticks, per_second = e.var(I64, 0), e.var(I64, 1)
    e.outside("QueryPerformanceCounter", I32, [PTR], ticks)
    e.outside("QueryPerformanceFrequency", I32, [PTR], per_second)
    e.ret(e.b.fdiv(e.b.sitofp(e.get(ticks), F64), e.b.sitofp(e.get(per_second), F64)))


FIND_DATA_SIZE = 592     # Windows' WIN32_FIND_DATAW
FIND_NAME_AT = 44        # where its file name (UTF-16) starts
DIRECTORY = 0x10         # the attribute that marks a folder
NO_ATTRIBUTES = 0xFFFFFFFF


@_helper("alk_folder_files", PTR, PTR)
def _folder_files(rt: Runtime, fn: ir.Function) -> None:
    """The names of the files (not folders) in a folder, as a list of text. No such folder: fail."""
    e = Emit(rt, fn)
    folder = fn.args[0]
    made = e.helper("alk_list_new", e.c(8))
    found = e.malloc(FIND_DATA_SIZE)
    pattern = _wide(e, e.helper("alk_join", folder, e.text("\\*")))
    handle = e.outside("FindFirstFileW", PTR, [PTR, PTR], pattern, found)
    invalid = e.b.inttoptr(e.c(-1), PTR)
    with e.when(e.b.icmp_unsigned("==", handle, invalid)):
        e.fail(e.format("There is no folder '%s'.", folder))
        e.ret(made)
    more = e.var(I32, 1)
    def each():
        attributes = e.load(found, 0, I32)
        with e.when(e.b.icmp_unsigned("==", e.b.and_(attributes, e.c(DIRECTORY, I32)), e.c(0, I32))):
            name = _utf8(e, e.b.gep(found, [e.c(FIND_NAME_AT)], source_etype=I8))
            e.helper("alk_list_push", made, e.b.ptrtoint(name, I64))
        e.set(more, e.outside("FindNextFileW", I32, [PTR, PTR], handle, found))
    e.loop(lambda: e.b.icmp_signed("!=", e.get(more), e.c(0, I32)), each)
    e.outside("FindClose", I32, [PTR], handle)
    e.ret(made)


@_helper("alk_path_exists", BOOL, PTR, I64)
def _path_exists(rt: Runtime, fn: ir.Function) -> None:
    """Is there a file (folder: 0) or a folder (folder: 1) with this name?"""
    e = Emit(rt, fn)
    path, folder = fn.args
    attributes = e.outside("GetFileAttributesW", I32, [PTR], _wide(e, path))
    there = e.b.icmp_unsigned("!=", attributes, e.c(NO_ATTRIBUTES, I32))
    is_folder = e.b.icmp_unsigned("!=", e.b.and_(attributes, e.c(DIRECTORY, I32)), e.c(0, I32))
    e.ret(e.b.and_(there, e.b.icmp_unsigned("==", is_folder, e.b.trunc(folder, BOOL))))


@_helper("alk_make_folder", BOOL, PTR)
def _make_folder(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    path = fn.args[0]
    with e.when(e.helper("alk_path_exists", path, e.c(1))):
        e.ret(e.c(1, BOOL))  # there already
    made = e.outside("CreateDirectoryW", I32, [PTR, PTR], _wide(e, path), ir.Constant(PTR, None))
    with e.when(e.b.icmp_signed("==", made, e.c(0, I32))):
        e.fail(e.format("I couldn't make the folder '%s'.", path))
        e.ret(e.c(0, BOOL))
    e.ret(e.c(1, BOOL))


def _full_path_list(e: Emit, path: ir.Value) -> ir.Value:
    """The file's full path, in UTF-16, ending in two 0s (a list of one path, as the shell takes them)."""
    wide = _wide(e, path)
    null = ir.Constant(PTR, None)
    full = ("GetFullPathNameW", I32, [PTR, I32, PTR, PTR])
    size = e.outside(*full, wide, e.c(0, I32), null, null)  # (with its 0)
    made = e.malloc(e.b.mul(e.b.zext(e.b.add(size, e.c(2, I32)), I64), e.c(2)))
    length = e.outside(*full, wide, e.b.add(size, e.c(1, I32)), made, null)
    e.store(e.c(0, ir.IntType(16)), made, e.b.zext(length, I64), ir.IntType(16))
    e.store(e.c(0, ir.IntType(16)), made, e.b.add(e.b.zext(length, I64), e.c(1)), ir.IntType(16))
    return made


@_helper("alk_delete_file", BOOL, PTR)
def _delete_file(rt: Runtime, fn: ir.Function) -> None:
    """delete the file: to the Recycle Bin, so it can be restored from there."""
    e = Emit(rt, fn)
    path = fn.args[0]
    with e.when(e.b.icmp_unsigned("==", e.helper("alk_path_exists", path, e.c(0)), e.c(0, BOOL))):
        e.fail(e.format("I couldn't delete the file '%s': it doesn't exist (or it is a folder).", path))
        e.ret(e.c(0, BOOL))
    operation = e.malloc(56)  # SHFILEOPSTRUCTW, as Windows lays it out on 64-bit computers
    e.outside("memset", PTR, [PTR, I32, I64], operation, e.c(0, I32), e.c(56))
    e.store(e.c(3, I32), e.at(operation, 8, ir.IntType(8)), 0, I32)  # FO_DELETE
    e.store(_full_path_list(e, path), e.at(operation, 16, ir.IntType(8)), 0, PTR)
    # FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO (the Recycle Bin) | FOF_NOERRORUI
    e.store(e.c(0x454, ir.IntType(16)), e.at(operation, 32, ir.IntType(8)), 0, ir.IntType(16))
    failed = e.outside("SHFileOperationW", I32, [PTR], operation)
    aborted = e.load(e.at(operation, 36, ir.IntType(8)), 0, I32)
    still = e.helper("alk_path_exists", path, e.c(0))
    with e.when(e.b.or_(e.b.or_(e.b.icmp_signed("!=", failed, e.c(0, I32)),
                                e.b.icmp_signed("!=", aborted, e.c(0, I32))),
                        e.b.icmp_unsigned("!=", still, e.c(0, BOOL)))):
        e.fail(e.format("I couldn't put the file '%s' in the Recycle Bin: it may be open in another program.",
                        path))
        e.ret(e.c(0, BOOL))
    e.ret(e.c(1, BOOL))


@_helper("alk_delete_file_permanently", BOOL, PTR)
def _delete_file_permanently(rt: Runtime, fn: ir.Function) -> None:
    """delete the file ... permanently: gone for good, not to the Recycle Bin."""
    e = Emit(rt, fn)
    path = fn.args[0]
    deleted = e.outside("DeleteFileW", I32, [PTR], _wide(e, path))
    with e.when(e.b.icmp_signed("==", deleted, e.c(0, I32))):
        e.fail(e.format("I couldn't delete the file '%s': it doesn't exist, or can't be deleted.", path))
        e.ret(e.c(0, BOOL))
    e.ret(e.c(1, BOOL))


def _copy(replacing: bool):
    def body(rt: Runtime, fn: ir.Function) -> None:
        e = Emit(rt, fn)
        source, target = fn.args
        if not replacing:
            with e.when(e.helper("alk_path_exists", target, e.c(0))):
                e.fail(e.format("I didn't copy the file '%s' to '%s': there is a file there already, and a copy "
                                "never replaces one unless the program says so ('copy the file ... to ..., "
                                "replacing it').", source, target, size=4200))
                e.ret(e.c(0, BOOL))
        copied = e.outside("CopyFileW", I32, [PTR, PTR, I32], _wide(e, source), _wide(e, target),
                           e.c(0 if replacing else 1, I32))
        with e.when(e.b.icmp_signed("==", copied, e.c(0, I32))):
            e.fail(e.format("I couldn't copy the file '%s' to '%s': it doesn't exist, or the folder for the copy "
                            "doesn't.", source, target, size=4200))
            e.ret(e.c(0, BOOL))
        e.ret(e.c(1, BOOL))
    return body


# a copy of a file (its contents, dates and attributes); never in place of one already there, unless 'replacing it'
_helper("alk_copy_file", BOOL, PTR, PTR)(_copy(False))
_helper("alk_copy_file_replacing", BOOL, PTR, PTR)(_copy(True))


def _ends(starts: bool):
    def body(rt: Runtime, fn: ir.Function) -> None:
        e = Emit(rt, fn)
        text, part = fn.args
        length = e.outside("strlen", I64, [PTR], text)
        size = e.outside("strlen", I64, [PTR], part)
        with e.when(e.b.icmp_unsigned(">", size, length)):
            e.ret(e.c(0, BOOL))
        where = text if starts else e.at(text, e.b.sub(length, size), I8)
        same = e.outside("strncmp", I32, [PTR, PTR, I64], where, part, size)
        e.ret(e.b.icmp_signed("==", same, e.c(0, I32)))
    return body


_helper("alk_ends_with", BOOL, PTR, PTR)(_ends(False))
_helper("alk_starts_with", BOOL, PTR, PTR)(_ends(True))


@_helper("alk_run_program", PTR, PTR, I64)
def _run_program(rt: Runtime, fn: ir.Function) -> None:
    """Run a command as a terminal would. capture 1: what it shows comes back as text (line endings made \\n,
    the last one dropped); 0: it shows it itself. Can't start, or a code other than 0: fail."""
    e = Emit(rt, fn)
    command, capture = fn.args
    e.outside("fflush", I32, [PTR], ir.Constant(PTR, None))  # what this program showed comes first
    printed = e.var(PTR, e.text(""))
    code = e.var(I32, 0)

    def captured():
        pipe = (e.outside("_popen", PTR, [PTR, PTR], command, e.text("rb")) if rt.target == "web" else
                e.outside("_wpopen", PTR, [PTR, PTR], _wide(e, command), _wide(e, e.text("rb"))))
        with e.when(e.b.icmp_unsigned("==", pipe, ir.Constant(PTR, None))):
            e.fail(e.format("I couldn't run the program '%s'.", command, size=4200))
            e.ret(e.text(""))
        room, used = e.var(I64, 4096), e.var(I64, 0)
        text = e.var(PTR, e.malloc(4096))
        got = e.var(I64, 1)
        def read():
            with e.when(e.b.icmp_unsigned("<", e.b.sub(e.get(room), e.get(used)), e.c(1025))):
                e.set(room, e.b.mul(e.get(room), e.c(2)))
                e.set(text, e.outside("realloc", PTR, [PTR, I64], e.get(text), e.get(room)))
            e.set(got, e.outside("fread", I64, [PTR, I64, I64, PTR], e.at(e.get(text), e.get(used), I8), e.c(1),
                                 e.c(1024), pipe))
            e.add_to(used, e.get(got))
        e.loop(lambda: e.b.icmp_signed(">", e.get(got), e.c(0)), read)
        e.set(code, e.outside("_pclose", I32, [PTR], pipe))
        # \\r\\n becomes \\n, and the last line ending goes
        kept = e.var(I64, 0)
        memory = e.get(text)
        with e.counting(0, e.get(used)) as at:
            byte = e.load(memory, at, I8)
            with e.when(e.b.icmp_unsigned("!=", byte, e.c(13, I8))):
                e.store(byte, memory, e.get(kept), I8)
                e.add_to(kept)
        def drop_last():
            e.add_to(kept, -1)
        e.loop(lambda: e.b.and_(e.b.icmp_signed(">", e.get(kept), e.c(0)), e.b.icmp_unsigned(
            "==", e.load(memory, e.b.sub(e.get(kept), e.c(1)), I8), e.c(10, I8))), drop_last)
        e.store(e.c(0, I8), memory, e.get(kept), I8)
        e.set(printed, memory)

    def shown():
        e.set(code, e.outside("system", I32, [PTR], command) if rt.target == "web" else
              e.outside("_wsystem", I32, [PTR], _wide(e, command)))
        with e.when(e.b.icmp_signed("==", e.get(code), e.c(-1, I32))):
            e.fail(e.format("I couldn't run the program '%s'.", command, size=4200))
            e.ret(e.text(""))

    e.choose(e.b.icmp_signed("!=", capture, e.c(0)), captured, shown)
    with e.when(e.b.icmp_signed("!=", e.get(code), e.c(0, I32))):
        e.fail(e.format("The program '%s' finished with code %d.", command, e.get(code), size=4200))
    e.ret(e.get(printed))


def _record_file(rt: Runtime) -> ir.GlobalVariable:
    return rt.global_value("alk.record", PTR)  # the file the record is kept in (none: nothing is recorded)


@_helper("alk_log_to", BOOL, PTR)
def _log_to(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.b.store(e.outside("_strdup", PTR, [PTR], fn.args[0]), _record_file(rt))
    e.helper("alk_log", e.text("The program started."))
    e.ret(e.c(1, BOOL))


@_helper("alk_log", BOOL, PTR)
def _log(rt: Runtime, fn: ir.Function) -> None:
    """Add a line to the record, after the date and time: 2026-11-30 14:05:03  The order was sent."""
    from .helpers import _local_time
    e = Emit(rt, fn)
    path = e.b.load(_record_file(rt), typ=PTR)
    with e.when(e.b.icmp_unsigned("==", path, ir.Constant(PTR, None))):
        e.ret(e.c(0, BOOL))
    handle = e.helper("alk_open_file", path, e.text("ab"))
    with e.when(e.b.icmp_unsigned("==", handle, ir.Constant(PTR, None))):
        e.ret(e.c(0, BOOL))  # the record can't be written: the program carries on without it
    year, month, _, day, hour, minute, second, _ = (e.b.trunc(p, I32) for p in _local_time(rt, e.b))
    e.outside("fprintf", I32, [PTR, PTR], handle, e.text("%04d-%02d-%02d %02d:%02d:%02d  %s\n"), year, month,
              day, hour, minute, second, fn.args[0], var_arg=True)
    e.outside("fclose", I32, [PTR], handle)
    e.ret(e.c(1, BOOL))


INTERNET_FLAGS = 0x80000000 | 0x04000000      # always ask the server (RELOAD), and keep no copy (NO_CACHE_WRITE)
HTTP_STATUS_CODE = 19 | 0x20000000            # HTTP_QUERY_STATUS_CODE, as a number


@_helper("alk_get_page", PTR, PTR)
def _get_page(rt: Runtime, fn: ir.Function) -> None:
    """The text at a web address (http or https), using Windows' WinINet. No answer, or an error answer: fail."""
    if rt.target == "web":
        from .page import get_page_in_a_page
        return get_page_in_a_page(rt, fn)
    e = Emit(rt, fn)
    address = fn.args[0]
    null = ir.Constant(PTR, None)
    if rt.target == "linux":  # Alankar's own HTTPS client (alankar/bridges/internet)
        code, page = e.var(I64, 0), e.var(PTR, null)
        request = rt.c_function("alk_net_request", I32, [PTR, PTR, PTR, PTR, PTR, PTR])
        failed = e.b.call(request, [e.text("GET"), address, null, null, code, page])
        with e.when(e.b.icmp_signed("!=", failed, e.c(0, I32))):
            e.fail(e.format("I couldn't get the page at '%s': %s.", address, e.get(page), size=5300))
            e.ret(e.text(""))
        with e.when(e.b.icmp_signed(">=", e.get(code), e.c(400))):
            e.fail(e.format("The page at '%s' answered with code %d.", address, e.b.trunc(e.get(code), I32),
                            size=4200))
            e.ret(e.text(""))
        e.ret(e.get(page))
        return
    session = e.outside("InternetOpenA", PTR, [PTR, I32, PTR, PTR, I32], e.text("Alankar"), e.c(0, I32), null, null,
                        e.c(0, I32))
    with e.when(e.b.icmp_unsigned("==", session, null)):
        e.fail(e.text("I couldn't connect to the internet."))
        e.ret(e.text(""))
    page = e.outside("InternetOpenUrlA", PTR, [PTR, PTR, PTR, I32, I32, I64], session, address, null, e.c(0, I32),
                     e.c(INTERNET_FLAGS, I32), e.c(0))
    with e.when(e.b.icmp_unsigned("==", page, null)):
        e.outside("InternetCloseHandle", I32, [PTR], session)
        e.fail(e.format("I couldn't get the page at '%s': there was no answer.", address, size=4200))
        e.ret(e.text(""))
    status, size = e.var(I32, 0), e.var(I32, 4)
    asked = e.outside("HttpQueryInfoA", I32, [PTR, I32, PTR, PTR, PTR], page, e.c(HTTP_STATUS_CODE, I32), status,
                      size, null)
    refused = e.b.and_(e.b.icmp_signed("!=", asked, e.c(0, I32)), e.b.icmp_signed(">=", e.get(status), e.c(400, I32)))
    with e.when(refused):
        e.outside("InternetCloseHandle", I32, [PTR], page)
        e.outside("InternetCloseHandle", I32, [PTR], session)
        e.fail(e.format("The page at '%s' answered with code %d.", address, e.get(status), size=4200))
        e.ret(e.text(""))
    room, used, got = e.var(I64, 8192), e.var(I64, 0), e.var(I32, 1)
    text = e.var(PTR, e.malloc(8192))
    worked = e.var(I32, 1)
    def read():
        with e.when(e.b.icmp_unsigned("<", e.b.sub(e.get(room), e.get(used)), e.c(4097))):
            e.set(room, e.b.mul(e.get(room), e.c(2)))
            e.set(text, e.outside("realloc", PTR, [PTR, I64], e.get(text), e.get(room)))
        e.set(worked, e.outside("InternetReadFile", I32, [PTR, PTR, I32, PTR], page,
                                e.at(e.get(text), e.get(used), I8), e.c(4096, I32), got))
        e.add_to(used, e.b.zext(e.get(got), I64))
    e.loop(lambda: e.b.and_(e.b.icmp_signed("!=", e.get(worked), e.c(0, I32)),
                            e.b.icmp_signed(">", e.get(got), e.c(0, I32))), read)
    e.outside("InternetCloseHandle", I32, [PTR], page)
    e.outside("InternetCloseHandle", I32, [PTR], session)
    e.store(e.c(0, I8), e.get(text), e.get(used), I8)
    e.ret(e.get(text))


def _walk(e: Emit, table, text, start, stop_at_end: bool):
    """Walk the pattern's table over text[start:], one byte at a time. Gives back (the state, where it stopped,
    the end of the longest part that fits: -1 if none)."""
    state, at, longest = e.var(I32, 0), e.var(I64, start), e.var(I64, -1)
    accepting = table[1]
    with e.when(e.b.icmp_unsigned("!=", e.load(accepting, 0, I8), e.c(0, I8))):
        e.set(longest, start)
    def step():
        byte = e.b.zext(e.load(text, e.get(at), I8), I64)
        following = e.load(table[0], e.b.add(e.b.mul(e.b.sext(e.get(state), I64), e.c(256)), byte), I32)
        e.set(state, following)
        e.add_to(at)
        with e.when(e.b.icmp_signed(">=", following, e.c(0, I32))):
            with e.when(e.b.icmp_unsigned("!=", e.load(accepting, e.b.sext(following, I64), I8), e.c(0, I8))):
                e.set(longest, e.get(at))
    e.loop(lambda: e.b.and_(e.b.icmp_signed(">=", e.get(state), e.c(0, I32)),
                            e.b.icmp_unsigned("!=", e.load(text, e.get(at), I8), e.c(0, I8))), step)
    return state, at, longest


@_helper("alk_pattern_matches", BOOL, PTR, PTR, PTR)
def _pattern_matches(rt: Runtime, fn: ir.Function) -> None:
    """Does the whole text fit the pattern?"""
    e = Emit(rt, fn)
    text, table, accepting = fn.args
    state, at, longest = _walk(e, (table, accepting), text, e.c(0), True)
    whole = e.outside("strlen", I64, [PTR], text)
    e.ret(e.b.icmp_signed("==", e.get(longest), whole))


@_helper("alk_pattern_find_all", PTR, PTR, PTR, PTR)
def _pattern_find_all(rt: Runtime, fn: ir.Function) -> None:
    """Every part of the text that fits the pattern, longest first from the left, not overlapping (empty parts
    are left out)."""
    e = Emit(rt, fn)
    text, table, accepting = fn.args
    found = e.helper("alk_list_new", e.c(4))
    length = e.outside("strlen", I64, [PTR], text)
    start = e.var(I64, 0)
    def each():
        _, _, longest = _walk(e, (table, accepting), text, e.get(start), False)
        end = e.get(longest)
        def take():
            size = e.b.sub(end, e.get(start))
            part = e.malloc(e.b.add(size, e.c(1)))
            e.outside("memcpy", PTR, [PTR, PTR, I64], part, e.at(text, e.get(start), I8), size)
            e.store(e.c(0, I8), part, size, I8)
            e.helper("alk_list_push", found, e.b.ptrtoint(part, I64))
            e.set(start, end)
        e.choose(e.b.icmp_signed(">", end, e.get(start)), take, lambda: e.add_to(start))
    e.loop(lambda: e.b.icmp_signed("<", e.get(start), length), each)
    e.ret(found)


# --- Complex numbers: where two decimals are kept, the real part then the imaginary part ----------------

def _parts(e: Emit, number: ir.Value) -> tuple[ir.Value, ir.Value]:
    return e.load(number, 0, F64), e.load(number, 1, F64)


def _new_complex(e: Emit, real: ir.Value, imaginary: ir.Value) -> ir.Value:
    made = e.malloc(16)
    e.store(real, made, 0, F64)
    e.store(imaginary, made, 1, F64)
    return made


@_helper("alk_complex_make", PTR, F64, F64)
def _complex_make(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(_new_complex(e, *fn.args))


def _complex_maths(op: str):
    def body(rt: Runtime, fn: ir.Function) -> None:
        e = Emit(rt, fn)
        (a, b), (c, d) = _parts(e, fn.args[0]), _parts(e, fn.args[1])
        f = e.b
        if op == "plus":
            e.ret(_new_complex(e, f.fadd(a, c), f.fadd(b, d)))
        elif op == "minus":
            e.ret(_new_complex(e, f.fsub(a, c), f.fsub(b, d)))
        elif op == "times":
            e.ret(_new_complex(e, f.fsub(f.fmul(a, c), f.fmul(b, d)), f.fadd(f.fmul(a, d), f.fmul(b, c))))
        else:  # (a + bi) / (c + di) = ((ac + bd) + (bc - ad)i) / (c² + d²)
            size = f.fadd(f.fmul(c, c), f.fmul(d, d))
            e.ret(_new_complex(e, f.fdiv(f.fadd(f.fmul(a, c), f.fmul(b, d)), size),
                               f.fdiv(f.fsub(f.fmul(b, c), f.fmul(a, d)), size)))
    return body


for _op in ("plus", "minus", "times", "divide"):
    _helper(f"alk_complex_{_op}", PTR, PTR, PTR)(_complex_maths(_op))


def _hypot(e: Emit, a: ir.Value, b: ir.Value) -> ir.Value:
    """The square root of a² + b², without overflowing in between: Alankar's own (alk_hypot), so the answer is the
    same on every computer (Windows' C library and musl, on Linux, each round some of them differently). On bare
    metal, the kernel's (it has no fused multiply-add)."""
    if e.rt.target == "bare metal":
        return e.outside("hypot", F64, [F64, F64], a, b)
    return e.helper("alk_hypot", a, b)


@_helper("alk_hypot", F64, F64, F64)
def _alk_hypot(rt: Runtime, fn: ir.Function) -> None:
    """Correctly rounded, except sometimes when the answer is below 2.2e-308 (subnormal): x² + y² as two doubles
    (each square and its rounding error, from a fused multiply-add), its square root, then one Newton step worked
    out with those errors. The numbers are scaled by 2^600 first when they are that big or small, so no square
    overflows or loses its digits."""
    e = Emit(rt, fn)
    b = e.b
    intrinsic = lambda name, count: rt.c_function(f"llvm.{name}.f64", F64, [F64] * count)
    fabs, sqrt, fma = intrinsic("fabs", 1), intrinsic("sqrt", 1), intrinsic("fma", 3)
    c = lambda v: ir.Constant(F64, v)
    x0, y0 = b.call(fabs, [fn.args[0]]), b.call(fabs, [fn.args[1]])
    infinite = c(float("inf"))
    with e.when(b.or_(b.fcmp_ordered("==", x0, infinite), b.fcmp_ordered("==", y0, infinite))):
        e.ret(infinite)  # (infinity, even with "not a number")
    with e.when(b.fcmp_unordered("uno", x0, y0)):
        e.ret(b.fadd(x0, y0))  # not a number
    bigger = b.fcmp_ordered(">=", x0, y0)
    x, y = b.select(bigger, x0, y0), b.select(bigger, y0, x0)
    with e.when(b.or_(b.fcmp_ordered("==", y, c(0.0)), b.fcmp_ordered(">", x, b.fmul(y, c(2.0 ** 60))))):
        e.ret(b.fadd(x, y))  # y is too small to change x
    huge, tiny = b.fcmp_ordered(">", x, c(2.0 ** 500)), b.fcmp_ordered("<", x, c(2.0 ** -500))
    scale = b.select(huge, c(2.0 ** -600), b.select(tiny, c(2.0 ** 600), c(1.0)))
    back = b.select(huge, c(2.0 ** 600), b.select(tiny, c(2.0 ** -600), c(1.0)))
    x, y = b.fmul(x, scale), b.fmul(y, scale)
    x2, y2 = b.fmul(x, x), b.fmul(y, y)
    x2_error, y2_error = b.call(fma, [x, x, b.fneg(x2)]), b.call(fma, [y, y, b.fneg(y2)])
    s = b.fadd(x2, y2)
    s_error = b.fadd(b.fadd(b.fadd(b.fsub(x2, s), y2), x2_error), y2_error)
    h = b.call(sqrt, [s])
    hh = b.fmul(h, h)
    hh_error = b.call(fma, [h, h, b.fneg(hh)])
    left = b.fadd(b.fsub(b.fsub(s, hh), hh_error), s_error)  # x² + y² - h², exactly enough
    h = b.fadd(h, b.fdiv(left, b.fmul(c(2.0), h)))
    e.ret(b.fmul(h, back))


@_helper("alk_complex_abs", F64, PTR)
def _complex_abs(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(_hypot(e, *_parts(e, fn.args[0])))


@_helper("alk_complex_sqrt", PTR, PTR)
def _complex_sqrt(rt: Runtime, fn: ir.Function) -> None:
    """The principal square root: sqrt((r + a) / 2) + sqrt((r - a) / 2) i, with the sign of b."""
    e = Emit(rt, fn)
    a, b = _parts(e, fn.args[0])
    r = _hypot(e, a, b)
    half = ir.Constant(F64, 0.5)
    sqrt = lambda x: e.outside("sqrt", F64, [F64], x)
    real = sqrt(e.b.fmul(e.b.fadd(r, a), half))
    imaginary = sqrt(e.b.fmul(e.b.fsub(r, a), half))
    negative = e.b.fcmp_ordered("<", b, ir.Constant(F64, 0))
    e.ret(_new_complex(e, real, e.b.select(negative, e.b.fneg(imaginary), imaginary)))


@_helper("alk_complex_equal", BOOL, PTR, PTR)
def _complex_equal(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    (a, b), (c, d) = _parts(e, fn.args[0]), _parts(e, fn.args[1])
    e.ret(e.b.and_(e.b.fcmp_ordered("==", a, c), e.b.fcmp_ordered("==", b, d)))


@_helper("alk_complex_part", F64, PTR, I64)
def _complex_part(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(e.load(fn.args[0], fn.args[1], F64))


@_helper("alk_complex_text", PTR, PTR)
def _complex_text(rt: Runtime, fn: ir.Function) -> None:
    """3 + 4i, 3 - i, 2i, -i, i, 3 (decimals written as 'show' writes them)."""
    e = Emit(rt, fn)
    real, imaginary = _parts(e, fn.args[0])
    zero, one = ir.Constant(F64, 0), ir.Constant(F64, 1)
    size = e.outside("fabs", F64, [F64], imaginary)
    with e.when(e.b.fcmp_ordered("==", imaginary, zero)):
        e.ret(e.format("%.15g", real, size=40))
    with e.when(e.b.fcmp_ordered("==", real, zero)):
        with e.when(e.b.fcmp_ordered("==", imaginary, one)):
            e.ret(e.text("i"))
        with e.when(e.b.fcmp_ordered("==", imaginary, ir.Constant(F64, -1))):
            e.ret(e.text("-i"))
        e.ret(e.format("%.15gi", imaginary, size=40))
    sign = e.b.select(e.b.fcmp_ordered("<", imaginary, zero), e.text(" - "), e.text(" + "))
    with e.when(e.b.fcmp_ordered("==", size, one)):
        e.ret(e.format("%.15g%si", real, sign, size=60))
    e.ret(e.format("%.15g%s%.15gi", real, sign, size, size=80))


@_helper("alk_show_complex", VOID, PTR)
def _show_complex(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.helper("alk_show_text", e.helper("alk_complex_text", fn.args[0]))
    e.ret()


# --- Matrices: a list of rows, each a list of 8-byte numbers (whole, or decimal when `decimal` is 1) --------

def _rows(e: Emit, matrix: ir.Value) -> ir.Value:
    return e.helper("alk_list_length", matrix)


def _row(e: Emit, matrix: ir.Value, at: ir.Value) -> ir.Value:
    return e.b.inttoptr(e.helper("alk_list_get", matrix, e.b.add(at, e.c(1)), e.text("")), PTR)


def _number_at(e: Emit, row: ir.Value, at: ir.Value) -> ir.Value:
    return e.helper("alk_list_get", row, e.b.add(at, e.c(1)), e.text(""))


def _maths(e: Emit, op: str, left: ir.Value, right: ir.Value, decimal: ir.Value) -> ir.Value:
    """left op right, for two numbers kept in 8 bytes (whole, or decimal when `decimal` is 1; 2: whole numbers
    that stop the program past the largest or smallest whole number, as they do unless it uses wrapping maths)."""
    from .exact import _where
    as_decimal = lambda bits: e.b.bitcast(bits, F64)
    checked = {"plus": e.b.sadd_with_overflow, "minus": e.b.ssub_with_overflow,
               "times": e.b.smul_with_overflow}[op](left, right)
    overflowed = e.b.and_(e.b.icmp_signed("==", decimal, e.c(2)), e.b.extract_value(checked, 1))
    with e.when(overflowed):
        e.stop(_where(e, "The answer is too big (or too small) for a whole number. Whole numbers go from "
                         "-9223372036854775808 to 9223372036854775807. Write the matrix with decimals (for "
                         "example 2.0) for an approximate answer."))
    whole = e.b.extract_value(checked, 0)
    fractional = {"plus": e.b.fadd, "minus": e.b.fsub, "times": e.b.fmul}[op](as_decimal(left), as_decimal(right))
    return e.b.select(e.b.icmp_signed("==", decimal, e.c(1)), e.b.bitcast(fractional, I64), whole)


@_helper("alk_matrix_times", PTR, PTR, PTR, I64, PTR)
def _matrix_times(rt: Runtime, fn: ir.Function) -> None:
    """The product of two matrices: row i of a by column j of b. The sizes must fit: stop with the message."""
    e = Emit(rt, fn)
    a, b, decimal, message = fn.args
    rows, inner = _rows(e, a), _rows(e, b)
    columns = e.var(I64, 0)
    with e.when(e.b.icmp_signed(">", inner, e.c(0))):
        e.set(columns, e.helper("alk_list_length", _row(e, b, e.c(0))))
    with e.counting(0, rows) as i:
        width = e.helper("alk_list_length", _row(e, a, i))
        with e.when(e.b.icmp_signed("!=", width, inner)):
            e.outside("fflush", I32, [PTR], ir.Constant(PTR, None))
            stderr = e.outside("__acrt_iob_func", PTR, [I32], e.c(2, I32))
            e.outside("fprintf", I32, [PTR, PTR], stderr, message, width, inner, var_arg=True)
            e.outside("fprintf", I32, [PTR, PTR], stderr, e.text("\n"), var_arg=True)
            e.outside("exit", VOID, [I32], e.c(1, I32))
            e.b.unreachable()
    product = e.helper("alk_list_new", rows)
    with e.counting(0, rows) as i:
        row = e.helper("alk_list_new", e.get(columns))
        with e.counting(0, e.get(columns)) as j:
            total = e.var(I64, 0)  # 0, whole or decimal, has the same 8 bytes
            with e.counting(0, inner) as k:
                term = _maths(e, "times", _number_at(e, _row(e, a, i), k), _number_at(e, _row(e, b, k), j), decimal)
                e.set(total, _maths(e, "plus", e.get(total), term, decimal))
            e.helper("alk_list_push", row, e.get(total))
        e.helper("alk_list_push", product, e.b.ptrtoint(row, I64))
    e.ret(product)


def _matrix_each(op: str):
    """a plus b, a minus b: number by number. The sizes must be the same: stop with the message."""
    def body(rt: Runtime, fn: ir.Function) -> None:
        e = Emit(rt, fn)
        a, b, decimal, message = fn.args
        rows = _rows(e, a)
        with e.when(e.b.icmp_signed("!=", rows, _rows(e, b))):
            e.stop(message)
        made = e.helper("alk_list_new", rows)
        with e.counting(0, rows) as i:
            left, right = _row(e, a, i), _row(e, b, i)
            width = e.helper("alk_list_length", left)
            with e.when(e.b.icmp_signed("!=", width, e.helper("alk_list_length", right))):
                e.stop(message)
            row = e.helper("alk_list_new", width)
            with e.counting(0, width) as j:
                e.helper("alk_list_push", row, _maths(e, op, _number_at(e, left, j), _number_at(e, right, j), decimal))
            e.helper("alk_list_push", made, e.b.ptrtoint(row, I64))
        e.ret(made)
    return body


_helper("alk_matrix_plus", PTR, PTR, PTR, I64, PTR)(_matrix_each("plus"))
_helper("alk_matrix_minus", PTR, PTR, PTR, I64, PTR)(_matrix_each("minus"))


@_helper("alk_matrix_scale", PTR, PTR, I64, I64)
def _matrix_scale(rt: Runtime, fn: ir.Function) -> None:
    """Every number in the matrix times a number (given as its 8 bytes)."""
    e = Emit(rt, fn)
    a, by, decimal = fn.args
    rows = _rows(e, a)
    made = e.helper("alk_list_new", rows)
    with e.counting(0, rows) as i:
        source = _row(e, a, i)
        width = e.helper("alk_list_length", source)
        row = e.helper("alk_list_new", width)
        with e.counting(0, width) as j:
            e.helper("alk_list_push", row, _maths(e, "times", _number_at(e, source, j), by, decimal))
        e.helper("alk_list_push", made, e.b.ptrtoint(row, I64))
    e.ret(made)


@_helper("alk_decimal_bits", I64, F64)
def _decimal_bits(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    e.ret(e.b.bitcast(fn.args[0], I64))


@_helper("alk_matrix_to_decimal", PTR, PTR)
def _matrix_to_decimal(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    rows = _rows(e, fn.args[0])
    made = e.helper("alk_list_new", rows)
    with e.counting(0, rows) as i:
        e.helper("alk_list_push", made, e.b.ptrtoint(e.helper("alk_list_to_decimal", _row(e, fn.args[0], i)), I64))
    e.ret(made)


@_helper("alk_matrix_text", PTR, PTR, I64)
def _matrix_text(rt: Runtime, fn: ir.Function) -> None:
    """One row per line: '1, 2' then '3, 4'."""
    e = Emit(rt, fn)
    matrix, decimal = fn.args
    text = e.var(PTR, e.text(""))
    rows = _rows(e, matrix)
    with e.counting(0, rows) as i:
        with e.when(e.b.icmp_signed(">", i, e.c(0))):
            e.set(text, e.helper("alk_join", e.get(text), e.text("\n")))
        row = _row(e, matrix, i)
        with e.counting(0, e.helper("alk_list_length", row)) as j:
            with e.when(e.b.icmp_signed(">", j, e.c(0))):
                e.set(text, e.helper("alk_join", e.get(text), e.text(", ")))
            bits = _number_at(e, row, j)
            written = e.var(PTR)
            e.choose(e.b.icmp_signed("!=", decimal, e.c(0)),
                     lambda: e.set(written, e.helper("alk_decimal_to_text", e.b.bitcast(bits, F64))),
                     lambda: e.set(written, e.helper("alk_whole_to_text", bits)))
            e.set(text, e.helper("alk_join", e.get(text), e.get(written)))
    e.ret(e.get(text))


@_helper("alk_text_slice", PTR, PTR, I64, I64, PTR, I64)
def _text_slice(rt: Runtime, fn: ir.Function) -> None:
    """Letters first to last of a text (counting from 1, a letter being one character in any language, as
    'the length of' counts them), as new text. 'items 3 to 2' is empty. Outside the text: stop, with the message
    (a printf form for first, last and how many letters there are)."""
    e = Emit(rt, fn)
    text, first, last, message, one = fn.args  # one: a single letter ('item 2 of t'), told as one
    size = e.outside("strlen", I64, [PTR], text)
    starts_letter = lambda at: e.b.icmp_unsigned(  # a byte that isn't 10xxxxxx starts a character
        "!=", e.b.and_(e.load(text, at, I8), e.c(0xC0, I8)), e.c(0x80, I8))
    count = e.var(I64, 0)
    with e.counting(0, size) as at:
        with e.when(starts_letter(at)):
            e.add_to(count)
    with e.when(e.b.icmp_signed(">", first, last)):
        e.ret(e.text(""))
    outside = e.b.or_(e.b.icmp_signed("<", first, e.c(1)), e.b.icmp_signed(">", last, e.get(count)))
    with e.when(outside):
        e.choose(e.b.icmp_signed("!=", one, e.c(0)), lambda: e.stop(_filled(e, message, first, e.get(count))),
                 lambda: e.stop(_filled(e, message, first, last, e.get(count))))
    start, end, seen = e.var(I64, size), e.var(I64, size), e.var(I64, 0)
    with e.counting(0, size) as at:
        with e.when(starts_letter(at)):
            e.add_to(seen)
            with e.when(e.b.icmp_signed("==", e.get(seen), first)):
                e.set(start, at)
            with e.when(e.b.icmp_signed("==", e.get(seen), e.b.add(last, e.c(1)))):
                e.set(end, at)
    length = e.b.sub(e.get(end), e.get(start))
    made = e.malloc(e.b.add(length, e.c(1)))
    e.outside("memcpy", PTR, [PTR, PTR, I64], made, e.at(text, e.get(start), I8), length)
    e.store(e.c(0, I8), made, length, I8)
    e.ret(made)


def _filled(e: Emit, form: ir.Value, *values: ir.Value) -> ir.Value:
    made = e.malloc(e.c(1024))
    e.outside("snprintf", I32, [PTR, I64, PTR], made, e.c(1024), form, *values, var_arg=True)
    return made


@_helper("alk_trig_degrees", F64, F64, I64)
def _trig_degrees(rt: Runtime, fn: ir.Function) -> None:
    """sine (which 0), cosine (1) or tangent (2) of an angle in degrees. The angle is first brought within one
    turn exactly (1000000 degrees is 280 degrees; multiplying by pi first lost digits), and at the multiples of
    90 degrees the answers are exact: the sine of 180 degrees is 0, not 1.22e-16."""
    e = Emit(rt, fn)
    degrees, which = fn.args
    turned = e.b.frem(degrees, ir.Constant(F64, 360.0))
    radians = e.b.fmul(turned, ir.Constant(F64, 3.141592653589793 / 180))
    sin = e.outside("sin", F64, [F64], radians)
    cos = e.outside("cos", F64, [F64], radians)
    on_quarter = e.b.fcmp_ordered("==", e.b.frem(turned, ir.Constant(F64, 90.0)), ir.Constant(F64, 0.0))
    exact = lambda value: e.b.select(on_quarter, e.outside("round", F64, [F64], value), value)
    sin, cos = exact(sin), exact(cos)
    answer = e.b.select(e.b.icmp_signed("==", which, e.c(0)), sin,
                        e.b.select(e.b.icmp_signed("==", which, e.c(1)), cos, e.b.fdiv(sin, cos)))
    e.ret(e.b.fadd(answer, ir.Constant(F64, 0.0)))  # (minus zero is zero)


# --- building text a piece at a time --------------------------------------------------------------------------------
# A list written as text or JSON is built a piece at a time. Joining each piece to all that went before copies it
# again each time (so a list of n items takes time n squared); a builder keeps room to spare instead, and doubles
# it when it runs out. It is three words: where the text is, how long it is, and how much room it has.

@_helper("alk_build_new", PTR)
def _build_new(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    builder, text = e.malloc(24), e.malloc(256)
    e.store(e.c(0, I8), text, 0, I8)
    e.b.store(text, builder)
    e.store(0, builder, 1)
    e.store(256, builder, 2)
    e.ret(builder)


@_helper("alk_build_add", BOOL, PTR, PTR)
def _build_add(rt: Runtime, fn: ir.Function) -> None:
    e = Emit(rt, fn)
    builder, piece = fn.args
    adding = e.outside("strlen", I64, [PTR], piece)
    length, room = e.load(builder, 1), e.load(builder, 2)
    needed = e.b.add(e.b.add(length, adding), e.c(1))
    with e.when(e.b.icmp_unsigned(">", needed, room)):
        doubled = e.b.mul(room, e.c(2))
        bigger = e.b.select(e.b.icmp_unsigned(">", needed, doubled), needed, doubled)
        moved = e.malloc(bigger)
        e.outside("memcpy", PTR, [PTR, PTR, I64], moved, e.b.load(builder, typ=PTR), length)
        e.b.store(moved, builder)
        e.store(bigger, builder, 2)
    text = e.b.load(builder, typ=PTR)
    e.outside("memcpy", PTR, [PTR, PTR, I64], e.b.gep(text, [length], source_etype=I8), piece,
              e.b.add(adding, e.c(1)))
    e.store(e.b.add(length, adding), builder, 1)
    e.ret(e.c(1, BOOL))


@_helper("alk_build_text", PTR, PTR)
def _build_text(rt: Runtime, fn: ir.Function) -> None:
    """The text built (the builder isn't used after)."""
    b = ir.IRBuilder(fn.append_basic_block())
    b.ret(b.load(fn.args[0], typ=PTR))


@_helper("alk_build_from", PTR, PTR)
def _build_from(rt: Runtime, fn: ir.Function) -> None:
    """A builder that starts with a copy of this text (which may be shared: it is never changed)."""
    e = Emit(rt, fn)
    length = e.outside("strlen", I64, [PTR], fn.args[0])
    doubled = e.b.add(e.b.mul(length, e.c(2)), e.c(1))
    room = e.b.select(e.b.icmp_unsigned(">", doubled, e.c(256)), doubled, e.c(256))
    builder, text = e.malloc(24), e.malloc(room)
    e.outside("memcpy", PTR, [PTR, PTR, I64], text, fn.args[0], e.b.add(length, e.c(1)))
    e.b.store(text, builder)
    e.store(length, builder, 1)
    e.store(room, builder, 2)
    e.ret(builder)
