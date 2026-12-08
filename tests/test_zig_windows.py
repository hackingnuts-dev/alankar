"""Building for Windows with Zig (alankar/backend/zig_windows.py): Microsoft's compiler's settings in clang's words,
the C functions taken from Windows' own ucrtbase.dll, libsodium's own build, and the speed test's C++ baseline,
which stays built by Microsoft's tools whichever builds the Alankar side."""

import os
from pathlib import Path

import pytest

from alankar.backend.zig_windows import COMMON, WINDOWS_OWN, gnu_flags, use_msvc
from alankar.errors import BuildError

HERE = Path(__file__).parent


def test_microsofts_settings_are_given_to_clang_in_its_own_words():
    assert gnu_flags(["/O2", "/MT", "/W0", "/DNAME=1", "/Ifolder", "/std:c11", "/wd4996"]) == \
        ["-O2", "-w", "-DNAME=1", "-Ifolder", "-std=c11"]


def test_a_setting_zig_has_no_words_for_is_refused_not_dropped():
    with pytest.raises(BuildError, match="/arch:AVX2"):
        gnu_flags(["/O2", "/arch:AVX2"])


def test_maths_is_compiled_as_microsofts_compiler_does():
    """sqrt, sin and the rest as maths, not as something that may set errno (the satellite passes: 0.44 s, not
    0.58 s; Microsoft's build: 0.52 s)."""
    assert "-fno-math-errno" in COMMON


def test_only_double_and_float_maths_comes_from_windows():
    """MinGW's long double has 80 bits, Windows' 64: a long double function from Windows would give wrong answers."""
    assert not [name for name in WINDOWS_OWN if name.endswith("l") and name[:-1] in WINDOWS_OWN]
    assert not [name for name in WINDOWS_OWN if name.startswith("fe")]


@pytest.mark.windows_only("it builds a Windows program with Zig and reads what it imports.")
def test_a_program_takes_the_c_functions_from_windows(tmp_path):
    """Zig's own fmod, sin and the rest are much slower than Windows' (fmod 12 times): a program built by Zig imports
    them from ucrtbase.dll, as Microsoft's build has them; and memcpy and strlen are Alankar's own
    (windows_runtime.c: Windows' are slower at small sizes), imported from nowhere."""
    if use_msvc():
        pytest.skip("ALANKAR_TOOLCHAIN=msvc: programs are built by Microsoft's tools")
    from alankar.compiler import build, read_source
    from alankar.understand.program import read_program
    exe = build(read_source(HERE / "programs" / "01_hello.alk"), tmp_path / "hello.exe").exe
    imports = list(read_program(exe).imports.values())
    from_windows = {i.name for i in imports if i.library.lower() == "ucrtbase.dll"}
    assert from_windows and from_windows <= set(WINDOWS_OWN)
    assert not {i.name for i in imports} & {"memcpy", "memmove", "memset", "memcmp", "strlen"}


@pytest.mark.windows_only("it builds a Windows program with Zig and compares it with ucrtbase.dll.")
def test_the_c_runtime_gives_what_microsofts_build_gives(tmp_path):
    """tolower, isspace, strchr, _stricmp and the rest are Alankar's own (ucrtbase.dll's are slower: a maps search
    took 10% longer), and give exactly what Windows' give in the C locale, for every character. sincos, and the
    maths, give Windows' answers to the last bit (Zig's own atan and pow moved a simulated robot in the 12th digit)."""
    if use_msvc():
        pytest.skip("ALANKAR_TOOLCHAIN=msvc: programs are built by Microsoft's tools")
    import subprocess
    from alankar.backend.zig_windows import windows_c_functions, windows_runtime_object, zig
    exe = tmp_path / "windows_runtime_check.exe"
    made = subprocess.run([*zig(), "cc", *COMMON, "-O2", str(HERE / "windows_runtime_check.c"),
                           str(windows_runtime_object()), str(windows_c_functions()), "-o", str(exe)],
                          capture_output=True, text=True, timeout=300)
    assert made.returncode == 0, made.stdout + made.stderr
    done = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
    assert done.stdout.strip() == "same", done.stdout + done.stderr


def test_libsodium_for_windows_asks_the_processor_about_avx():
    """Without HAVE_AVX_ASM in runtime.c, libsodium never uses AVX2: encrypting took 19% and storing a password
    36% longer. Only there: elsewhere it would ask for assembly files Windows' build doesn't have."""
    from alankar.tools.install import SODIUM_WINDOWS_DEFINES, SODIUM_WINDOWS_FILE_DEFINES, _sodium_windows_stamp
    assert SODIUM_WINDOWS_FILE_DEFINES == {"runtime.c": ["HAVE_AVX_ASM=1"]}
    assert "HAVE_AVX_ASM=1" not in SODIUM_WINDOWS_DEFINES and "HAVE_AMD64_ASM=1" not in SODIUM_WINDOWS_DEFINES
    assert " windows-" in _sodium_windows_stamp()   # (a libsodium built before the change is built again)


def test_with_microsofts_tools_chosen_no_object_is_made_for_zigs_link(monkeypatch):
    from alankar.bridges.build import microsofts_object
    from alankar.bridges.signals import BRIDGE, FLAGS
    monkeypatch.setenv("ALANKAR_TOOLCHAIN", "msvc")
    assert microsofts_object(BRIDGE, FLAGS) is None


def test_without_a_prebuilt_object_or_microsofts_compiler_zig_builds_the_bridge(monkeypatch, tmp_path):
    import alankar.backend.msvc_linker as msvc_linker
    import alankar.bridges.build as build
    from alankar.bridges.signals import BRIDGE, FLAGS
    monkeypatch.delenv("ALANKAR_TOOLCHAIN", raising=False)
    monkeypatch.setattr(build, "PREBUILT", tmp_path)

    def not_installed():
        raise BuildError("no Microsoft compiler")
    monkeypatch.setattr(msvc_linker, "msvc_environment", not_installed)
    assert build.microsofts_object(BRIDGE, FLAGS) is None


@pytest.mark.windows_only("it compiles the signals bridge with Microsoft's compiler.")
def test_the_signals_bridge_by_microsoft_joins_zigs_link_cleanly(monkeypatch):
    """Zig's clang makes signals' 'the events in' 7 to 10% slower, so its bridge is Microsoft's compiler's, joined
    in by Zig's linker. It must ask for no library MinGW-w64 lacks (uuid.lib), name no Microsoft C runtime (/Zl),
    and keep its printf options apart from MinGW-w64's (or %s in wide text changes meaning on one side)."""
    from alankar.backend.msvc_linker import msvc_environment
    from alankar.bridges.build import microsofts_object
    from alankar.bridges.signals import BRIDGE, FLAGS, bridge_object
    try:
        msvc_environment()
    except BuildError:
        pytest.skip("Microsoft's compiler isn't installed here (a release ships the object prebuilt)")
    monkeypatch.delenv("ALANKAR_TOOLCHAIN", raising=False)
    made = microsofts_object(BRIDGE, FLAGS)
    assert made is not None and bridge_object() == made
    data = made.read_bytes()
    assert b"uuid" not in data.lower()
    assert b"/DEFAULTLIB" not in data.upper()
    assert b"__local_stdio_printf_options" not in data and b"alk_ms_printf_options" in data


@pytest.mark.parametrize("before", [None, "zig"])
def test_the_speed_tests_cpp_is_built_with_microsofts_objects(monkeypatch, before):
    from alankar.tools.bench import microsofts_objects
    if before is None:
        monkeypatch.delenv("ALANKAR_TOOLCHAIN", raising=False)
    else:
        monkeypatch.setenv("ALANKAR_TOOLCHAIN", before)
    seen = []
    microsofts_objects(lambda: seen.append(os.environ.get("ALANKAR_TOOLCHAIN")))()
    assert seen == ["msvc"]
    assert os.environ.get("ALANKAR_TOOLCHAIN") == before
