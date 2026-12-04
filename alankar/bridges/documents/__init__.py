"""The documents and print pillar's bridge: making PDFs (invoices, reports, labels) with text, tables, pictures and
charts; reading the text in PDFs; and printing them.

    documents_common.c  what the others share: text, a growing buffer, and a zlib compressor for the PDF's streams
    documents_fonts.c   Windows' own fonts (Arial, and Nirmala UI for Hindi), shaped with Uniscribe and embedded as
                        subsets, only where their makers allow it (Windows only)
    documents_make.c    a document's parts, laid out on pages, and written as a PDF; pictures are read by Windows
                        (WIC); the printers on this computer (Windows only)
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
    pass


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
