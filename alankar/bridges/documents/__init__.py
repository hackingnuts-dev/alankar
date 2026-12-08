"""The documents and print pillar's bridge: making PDFs (invoices, reports, labels) with text, tables, pictures and
charts; reading the text in PDFs; and printing them.

    documents_common.c  what the others share: text, a growing buffer, and a zlib compressor for the PDF's streams
    documents_fonts.c   Windows' own fonts (Arial, and Nirmala UI for Hindi), shaped with Uniscribe and embedded as
                        subsets, only where their makers allow it (Windows only)
    documents_fonts_linux.c  the same on Linux: fontconfig finds the fonts, FreeType reads them, HarfBuzz shapes
    documents_make.c    a document's parts, laid out on pages, and written as a PDF; pictures are read by Windows
                        (WIC; on Linux, gdk-pixbuf); the printers on this computer (on Linux, CUPS')
    documents_read.c    reading a PDF's text, and printing it, with PDFium ('alankar install documents' gets it;
                        pinned in alankar/toolchain/documents.toml)

Making a PDF needs nothing installed. A program that reads or prints PDFs is linked with PDFium's import library,
and pdfium.dll is put next to it when it is built, with the folder pdfium-licences (PDFium's licence and those of
everything built into it, and the FreeType Project's credit).
"""

from __future__ import annotations

from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
COMMON = HERE / "documents_common.c"
FONTS = HERE / "documents_fonts.c"
MAKE = HERE / "documents_make.c"
READ = HERE / "documents_read.c"
HEADER = HERE / "documents.h"
FLAGS = ["/O2", "/MT", "/W3", "/D_CRT_SECURE_NO_WARNINGS", "/GS-", "/fp:precise"]
SYSTEM_LIBRARIES = ["gdi32.lib", "usp10.lib", "ole32.lib", "oleaut32.lib", "windowscodecs.lib", "winspool.lib"]
LICENCE_FOLDER = "pdfium-licences"


class PdfiumMissing(BuildError):
    pillar = "documents"   # (what 'alankar install' gets it with: offered when a program needs it)


def _compile(source: Path, include: list[Path] = (), extra: str = "") -> Path:
    from ..build import compile_once
    return compile_once(source, [*FLAGS, f"/I{HERE}", *(f"/I{folder}" for folder in include)],
                        fingerprint_extra=HEADER.read_text(encoding="utf-8") + extra)


def common_object() -> Path:
    return _compile(COMMON)


def fonts_object() -> Path:
    return _compile(FONTS)


def make_object() -> Path:
    return _compile(MAKE)


def _installed() -> Path:
    from ...tools.install import pdfium_folder, pdfium_installed
    if not pdfium_installed():
        raise PdfiumMissing("This program reads or prints PDFs, with PDFium, which isn't installed yet. Run 'alankar "
                            "install documents' (about 4 MB; it says how big and asks first). Making PDFs needs "
                            "nothing installed.")
    return pdfium_folder()


def read_object() -> Path:
    """documents_read.obj, built (once) against PDFium's headers: what 'alankar install documents' checks at its
    end."""
    include = _installed() / "include"
    return _compile(READ, [include], (include / "fpdfview.h").read_text(encoding="utf-8", errors="replace"))


bridge_object = read_object


def link_inputs(reads: bool = False) -> list:
    """What a program that uses the pillar is linked with."""
    found = [common_object(), fonts_object(), make_object(), *SYSTEM_LIBRARIES]
    if reads:
        found += [read_object(), _installed() / "lib" / "pdfium.dll.lib"]
    return found


def place_files(exe: Path) -> list[Path]:
    """Next to a program that reads or prints PDFs: pdfium.dll, and the folder pdfium-licences with every licence
    that goes with it (and NOTICE.txt, which names them and gives the FreeType Project's credit)."""
    from ..signals import _place
    pdfium = _installed()
    placed = [_place(pdfium / "bin" / "pdfium.dll", exe.parent / "pdfium.dll")]
    folder = exe.parent / LICENCE_FOLDER
    folder.mkdir(exist_ok=True)
    for licence in sorted((pdfium / "licenses").iterdir()):
        placed.append(_place(licence, folder / licence.name))
    placed.append(_place(pdfium / "LICENSE", folder / "pdfium-binaries-LICENSE.txt"))
    placed.append(_place(pdfium / "NOTICE.txt", folder / "NOTICE.txt"))
    return placed


# --- Linux ------------------------------------------------------------------------------------------------------------
#
# The same C, built for Linux by Zig (for glibc: the libraries it uses come with Linux): documents_fonts_linux.c in
# place of documents_fonts.c (fontconfig finds the fonts, FreeType reads them and HarfBuzz shapes words); pictures
# read by gdk-pixbuf, and printers through CUPS, each built in only when the program uses them; and PDFium for Linux,
# libpdfium.so, put next to a program that reads or prints PDFs, with every licence that goes with it.

FONTS_LINUX = HERE / "documents_fonts_linux.c"
LINUX_FONTS = ["fontconfig", "freetype2", "harfbuzz"]
LINUX_PICTURES = ["gdk-pixbuf-2.0"]
CUPS_HEADER = Path("/usr/include/cups/cups.h")
LINUX_LIBRARY = "libpdfium.so"


def _ops(sentences) -> set:
    from .pillar import documents_nodes
    return {getattr(node, "op", None) for node in documents_nodes(sentences)}


def adds_pictures(sentences) -> bool:
    return "picture" in _ops(sentences)


def prints(sentences) -> bool:
    """Does the program print, or ask which printers there are (so it needs CUPS on Linux)?"""
    return bool(_ops(sentences) & {"print", "print question", "printers", "default printer"})


def linux_system_modules(sentences) -> list[str]:
    """Linux's own libraries (pkg-config's names) a program that uses the pillar needs."""
    return [*LINUX_FONTS, *(LINUX_PICTURES if adds_pictures(sentences) else ())]


# Every program that makes PDFs on Linux has the pillar's whole C: pictures and printing too. Linux's libraries are
# loaded only when first used (alankar/bridges/linux/lazy.py), so one that never prints never loads CUPS; and one
# build of each file serves every program, so a release has them all prebuilt (no -dev packages, no pkg-config).
LINUX_MODULES = [*LINUX_FONTS, *LINUX_PICTURES, "cups"]
LINUX_FLAGS = [f"-I{HERE}", "-DALANKAR_DOC_PICTURES", "-DALANKAR_DOC_PRINTERS",
               "-idirafter", "/usr/include"]  # (fontconfig's and CUPS' headers, in /usr/include: after Zig's glibc's)
LINUX_WHAT = "PDFs (fonts, pictures and printers)"


def linux_inputs(sentences) -> list:
    """The pillar's C, built for Linux (glibc) by Zig."""
    from ..linux import compile_bridge
    from .pillar import reads
    found = [compile_bridge(COMMON, flags=[f"-I{HERE}"], parts=[HEADER]), *linux_system_objects()]
    if reads(sentences):
        found.append(linux_read_object())
    return found


def linux_system_objects() -> list[Path]:
    """The pillar's C that is built against Linux's own libraries' headers (prebuilt in a release)."""
    from ..linux import compile_bridge
    return [compile_bridge(source, flags=LINUX_FLAGS, parts=[HEADER], modules=LINUX_MODULES, what=LINUX_WHAT)
            for source in (FONTS_LINUX, MAKE)]


def linux_read_object() -> Path:
    """documents_read.c built for Linux against PDFium's headers: what 'alankar install documents' checks at its end
    on Linux."""
    from ..linux import compile_bridge
    include = _installed() / "include"
    return compile_bridge(READ, flags=[*LINUX_FLAGS, f"-I{include}"],
                          parts=[HEADER, include / "fpdfview.h", include / "fpdf_text.h", include / "fpdf_save.h"],
                          modules=LINUX_MODULES, what=LINUX_WHAT)


def linux_libraries(sentences) -> list[str]:
    """The linker's settings for PDFium (which comes with 'alankar install documents', not with Linux). CUPS, for a
    program that prints, is loaded when first used, like Linux's other libraries."""
    from .pillar import reads
    return [f"-L{_installed() / 'lib'}", "-lpdfium"] if reads(sentences) else []


def place_linux_files(exe: Path) -> list[Path]:
    """Next to a program for Linux that reads or prints PDFs: libpdfium.so, and the folder pdfium-licences (as on
    Windows: every licence in PDFium's archive, its LICENSE, and NOTICE.txt with the FreeType Project's credit)."""
    from ..signals import _place
    pdfium = _installed()
    placed = [_place(pdfium / "lib" / LINUX_LIBRARY, exe.parent / LINUX_LIBRARY)]
    folder = exe.parent / LICENCE_FOLDER
    folder.mkdir(exist_ok=True)
    for licence in sorted((pdfium / "licenses").iterdir()):
        placed.append(_place(licence, folder / licence.name))
    placed.append(_place(pdfium / "LICENSE", folder / "pdfium-binaries-LICENSE.txt"))
    placed.append(_place(pdfium / "NOTICE.txt", folder / "NOTICE.txt"))
    return placed
