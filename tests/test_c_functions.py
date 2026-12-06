"""Calling C functions: from the C library, and from a .obj file of your own."""

import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from llvmlite import binding as llvm

from alankar.compiler import analyse, build
from alankar.errors import AlankarError

# What a C compiler would make of:
#   long long cube(long long n) { return n * n * n; }
#   const char *greeting(void) { return "hello from C"; }
#   int is_even(long long n) { return n % 2 == 0; }
#   double half(double x) { return x / 2; }
MATHS_IR = r"""
@hello = private constant [13 x i8] c"hello from C\00"
define i64 @cube(i64 %n) { %a = mul i64 %n, %n
  %b = mul i64 %a, %n
  ret i64 %b }
define ptr @greeting() { ret ptr @hello }
define i32 @is_even(i64 %n) { %r = srem i64 %n, 2
  %z = icmp eq i64 %r, 0
  %i = zext i1 %z to i32
  ret i32 %i }
define double @half(double %x) { %h = fdiv double %x, 2.0
  ret double %h }
"""


def _object_file(folder):
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()
    triple = llvm.get_process_triple()
    module = llvm.parse_assembly(f'target triple = "{triple}"\n' + MATHS_IR)
    machine = llvm.Target.from_triple(triple).create_target_machine(reloc="default", codemodel="default")
    (folder / "maths.obj").write_bytes(machine.emit_object(module))


def _run(source, tmp_path):
    program = tmp_path / "program.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "program.exe", path=program).exe
    return subprocess.run([str(exe)], capture_output=True, timeout=30)


def test_functions_of_the_c_library(tmp_path):
    source = ("use the C function abs\nuse the C function pow from the C library\nuse the C function srand\n"
              "use the C function rand\nuse the C function strlen\nuse the C function sqrt\n"
              "show abs of minus 5\nshow pow of 2 and 10\nsrand of 42\nshow rand is at least 0\n"
              'show strlen of "hello"\nshow sqrt of 2 rounded to 3 decimal places\n')
    assert _run(source, tmp_path).stdout.decode().split() == ["5", "1024", "yes", "5", "1.414"]


def test_functions_of_your_own_from_an_obj_file(tmp_path):
    _object_file(tmp_path)
    source = ("use the C function cube from maths.obj, which takes a whole number and gives back a whole number\n"
              "use the C function greeting from maths.obj, which takes nothing and gives back text\n"
              "use the C function is_even from maths.obj, which takes a whole number and gives back yes or no\n"
              "use the C function half from maths.obj, which takes a decimal number and gives back a decimal number\n"
              "show cube of 3\nshow greeting\nshow is_even of 4\nshow is_even of 7\nshow half of 5\n")
    result = _run(source, tmp_path)
    assert result.stdout.decode().splitlines() == ["27", "hello from C", "yes", "no", "2.5"]


def _first_problem(source, tmp_path):
    program = tmp_path / "program.alk"
    program.write_text(source, encoding="utf-8")
    return str(analyse(source, program).problems[0])


def test_mistakes_with_c_functions_are_explained(tmp_path):
    assert "I don't know what the C function 'frobnicate' takes and gives back" in _first_problem(
        "use the C function frobnicate\n", tmp_path)
    assert "I can't find the file 'nowhere.obj'" in _first_problem(
        "use the C function f from nowhere.obj, which takes nothing and gives back nothing\n", tmp_path)
    assert "'colours' isn't a kind I know" in _first_problem(
        "use the C function f, which takes colours and gives back nothing\n", tmp_path)
    assert "The C function 'abs' takes a whole number here, but '\"five\"' is text." in _first_problem(
        'use the C function abs\nshow abs of "five"\n', tmp_path)
    assert "gives nothing back, so it can't be used as a value" in _first_problem(
        "use the C function srand\nshow srand of 1\n", tmp_path)


# --- Programs for Linux: .o and .a files made for Linux (ELF), read first (alankar/bridges/linux/c_objects.py) ----

ON_LINUX = sys.platform.startswith("linux")
MATHS_C = r"""
long long cube(long long n) { return n * n * n; }
const char *greeting(void) { return "hello from C"; }
int is_even(long long n) { return n % 2 == 0; }
double half(double x) { return x / 2; }
"""
USES = ("use the C function cube from {f}, which takes a whole number and gives back a whole number\n"
        "use the C function greeting from {f}, which takes nothing and gives back text\n"
        "use the C function is_even from {f}, which takes a whole number and gives back yes or no\n"
        "use the C function half from {f}, which takes a decimal number and gives back a decimal number\n"
        "show cube of 3\nshow greeting\nshow is_even of 4\nshow is_even of 7\nshow half of 5\n")


def _zig_object(folder: Path, name: str, source: str, target: str = "x86_64-linux-musl") -> Path:
    from alankar.backend.web import zig
    (folder / f"{name}.c").write_text(source, encoding="utf-8")
    made = folder / f"{name}.o"
    subprocess.run([*zig(), "cc", "-target", target, "-O2", "-c", str(folder / f"{name}.c"), "-o", str(made)],
                   check=True, capture_output=True, timeout=300)
    return made


def _for_linux(source: str, tmp_path: Path):
    program = tmp_path / "program.alk"
    program.write_text(source, encoding="utf-8")
    return build(source, tmp_path / "program", path=program, target="linux")


def _dynamic(exe: Path) -> bool:
    data = exe.read_bytes()
    phoff, = struct.unpack_from("<Q", data, 0x20)
    size, count = struct.unpack_from("<HH", data, 0x36)
    return any(struct.unpack_from("<I", data, phoff + i * size)[0] == 3 for i in range(count))  # (PT_INTERP)


@pytest.mark.skipif(not ON_LINUX, reason="(runs programs for Linux)")
def test_on_linux_functions_from_a_o_file_and_a_a_file_made_by_zig(tmp_path):
    _zig_object(tmp_path, "maths", MATHS_C)
    built = _for_linux(USES.format(f="maths.o"), tmp_path)
    assert not _dynamic(built.exe)  # (one static file, with musl, as every program for Linux)
    shown = subprocess.run([str(built.exe)], capture_output=True, text=True, timeout=30).stdout.splitlines()
    assert shown == ["27", "hello from C", "yes", "no", "2.5"]
    # a .a of two: only what is used is taken from it, as the linker does
    _zig_object(tmp_path, "extra", "double twice(double x) { return 2 * x; }\n")
    from alankar.backend.web import zig
    subprocess.run([*zig(), "ar", "rcs", str(tmp_path / "shapes.a"), str(tmp_path / "maths.o"),
                    str(tmp_path / "extra.o")], check=True, capture_output=True, timeout=120)
    source = (USES.format(f="shapes.a") + "use the C function twice from shapes.a, which takes a decimal number "
              "and gives back a decimal number\nshow twice of 2.25\n")
    exe = _for_linux(source, tmp_path).exe
    shown = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30).stdout.splitlines()
    assert shown == ["27", "hello from C", "yes", "no", "2.5", "4.5"]


@pytest.mark.skipif(not ON_LINUX, reason="(glibc is on Linux)")
def test_on_linux_a_file_that_needs_glibc_makes_a_glibc_program_and_says_so(tmp_path):
    _zig_object(tmp_path, "which", "#include <gnu/libc-version.h>\n"
                "const char *which_libc(void) { return gnu_get_libc_version(); }\n", target="x86_64-linux-gnu")
    source = "use the C function which_libc from which.o, which takes nothing and gives back text\nshow which_libc\n"
    built = _for_linux(source, tmp_path)
    assert _dynamic(built.exe)
    [note] = [w for w in built.warnings if getattr(w, "note", False) and "glibc" in w.what]
    assert "uses gnu_get_libc_version, which only Linux's own C library (glibc) has" in note.what and note.line == 1
    shown = subprocess.run([str(built.exe)], capture_output=True, text=True, timeout=30).stdout.strip()
    assert shown == os.confstr("CS_GNU_LIBC_VERSION").split()[1]


def _refused(source: str, tmp_path: Path) -> AlankarError:
    with pytest.raises(AlankarError) as refused:
        _for_linux(source, tmp_path)
    return refused.value


def test_for_linux_a_file_made_for_windows_or_without_the_function_is_explained(tmp_path):
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()
    triple = "x86_64-pc-windows-msvc"
    module = llvm.parse_assembly(f'target triple = "{triple}"\n' + MATHS_IR)
    machine = llvm.Target.from_triple(triple).create_target_machine(reloc="default", codemodel="default")
    (tmp_path / "maths.obj").write_bytes(machine.emit_object(module))
    mistake = _refused(USES.format(f="maths.obj"), tmp_path)
    assert "'maths.obj' can't be built into a program for Linux: it was made for Windows" in mistake.what
    assert mistake.line == 1 and "x86_64-linux-musl" in mistake.fix
    _zig_object(tmp_path, "maths", MATHS_C)
    mistake = _refused("use the C function cubed from maths.o, which takes a whole number and gives back a whole "
                       "number\nshow cubed of 2\n", tmp_path)
    assert "'maths.o' has no function 'cubed'" in mistake.what
    assert "The functions it has are: cube, greeting, half, is_even." in mistake.why
    (tmp_path / "notes.o").write_text("not an object file", encoding="utf-8")
    mistake = _refused("use the C function f from notes.o, which takes nothing and gives back nothing\nf\n", tmp_path)
    assert "it isn't an object file I can read" in mistake.what


@pytest.mark.skipif(ON_LINUX, reason="(about building for Linux from Windows)")
def test_from_windows_a_file_that_needs_glibc_is_explained(tmp_path):
    _zig_object(tmp_path, "which", "#include <gnu/libc-version.h>\n"
                "const char *which_libc(void) { return gnu_get_libc_version(); }\n", target="x86_64-linux-gnu")
    mistake = _refused("use the C function which_libc from which.o, which takes nothing and gives back text\n"
                       "show which_libc\n", tmp_path)
    assert "uses gnu_get_libc_version, which the C library programs for Linux are built with" in mistake.what
    assert "Build this program on Linux (or in WSL)" in mistake.fix


@pytest.mark.skipif(not ON_LINUX, reason="(glibc is on Linux)")
def test_on_linux_something_a_file_calls_that_is_nowhere_is_explained(tmp_path):
    _zig_object(tmp_path, "lonely", "double elsewhere(double);\ndouble near(double x) { return elsewhere(x); }\n")
    mistake = _refused("use the C function near from lonely.o, which takes a decimal number and gives back a "
                       "decimal number\nshow near of 1\n", tmp_path)
    assert "'lonely.o' uses elsewhere, which isn't in it" in mistake.what and mistake.line == 1
