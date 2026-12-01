"""Calling C functions: from the C library, and from a .obj file of your own."""

import subprocess

from llvmlite import binding as llvm

from alankar.compiler import analyse, build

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
