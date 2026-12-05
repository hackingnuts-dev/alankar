"""'alankar build for bare metal': a program with no operating system under it, as a UEFI program for x86-64.

    alankar build for bare metal hello.alk     makes hello.efi: the firmware of a PC (or of a virtual machine)
                                               starts it directly, with nothing else running
    alankar run for bare metal hello.alk       builds it, then opens it in a virtual machine (QEMU, in a window)

The program's code is the same LLVM IR as for Windows, made for the x86-64 UEFI computer (which calls functions
the way Windows does, and keeps programs in PE files). What is different:

  * the checker refuses every sentence that needs an operating system (files, the internet, windows, other
    programs, threads, ...) and says why, by its line (alankar/checker/bare_metal.py)
  * the usual helpers are switched off (alankar/runtime/bare_metal.py): no memory arena, output buffer, console
    set-up or stack guard; the kernel's own take their place
  * the program is joined only with Alankar OS's small kernel (alankar/bridges/bare_metal), by Zig's lld-link

Nothing here ever runs the program on this computer's own hardware, or writes to a real disk or boot setting:
'alankar run for bare metal' only ever starts it inside QEMU (alankar/tools/qemu.py).
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class BareMetalBuild:
    efi: Path
    llvm_ir: str
    warnings: list = field(default_factory=list)


def build_for_bare_metal(source: str, path: Path, efi: Path | None = None, optimise: int = 2) -> BareMetalBuild:
    from ..bridges.bare_metal import link
    from ..checker.bare_metal import check_for_bare_metal
    from ..checker.reachable import unreachable_steps
    from ..compiler import check_source
    from ..runtime.bare_metal import TARGET, TRIPLE
    from ..translator import translate
    from .llvm_backend import build_module, check_machine_code, compile_to_object
    program = check_source(source, path)
    check_for_bare_metal(program)
    instructions = translate(program, target=TARGET)
    check_machine_code(instructions)
    module = build_module(instructions, triple=TRIPLE)
    object_code, optimised_ir = compile_to_object(module, optimise)
    efi = Path(efi or path.with_suffix(".efi")).resolve()
    efi.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="alankar-os-") as work:
        obj = Path(work) / (efi.stem + ".obj")
        obj.write_bytes(object_code)
        link(obj, efi)
    return BareMetalBuild(efi, optimised_ir, unreachable_steps(program.sentences))
