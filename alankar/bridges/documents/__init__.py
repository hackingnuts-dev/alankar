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
    """Linux's own libraries (pkg-config's names) a program that uses the pillar needs. (CUPS, for printing, is
    found by _cups: Ubuntu's cups.pc asks for GnuTLS's and Avahi's .pc files, which libcups2-dev doesn't bring.)"""
    return [*LINUX_FONTS, *(LINUX_PICTURES if adds_pictures(sentences) else ())]


def _cups() -> tuple[list[str], list[str]]:
    """The compiler's and the linker's settings for CUPS: pkg-config's if it can give them, otherwise its header and
    library where Linux keeps them."""
    import subprocess
    from ..linux import SYSTEM_LIBRARY_FOLDERS, system_flags
    if subprocess.run(["pkg-config", "--exists", "cups"], capture_output=True).returncode == 0:
        return system_flags(["cups"], "printing (CUPS)")
    if CUPS_HEADER.exists() and any(Path(folder, "libcups.so").exists() for folder in SYSTEM_LIBRARY_FOLDERS):
        return [], ["-lcups"]
    raise BuildError("This program prints (or lists the printers), through CUPS, and building it needs CUPS' "
                     "header and library, which this computer doesn't have yet. Install them with: sudo apt install "
                     "libcups2-dev")


def linux_inputs(sentences) -> list:
    """The pillar's C, built for Linux (glibc) by Zig, with only what the program uses."""
    from ..linux import compile_bridge, system_flags
    from .pillar import reads
    pictures, printing = adds_pictures(sentences), prints(sentences)
    cflags, _ = system_flags(linux_system_modules(sentences), "PDFs (fonts, pictures and printers)")
    flags = [f"-I{HERE}", *cflags, *(["-DALANKAR_DOC_PICTURES"] if pictures else []),
             *(["-DALANKAR_DOC_PRINTERS", *_cups()[0]] if printing else []),
             "-idirafter", "/usr/include"]  # (fontconfig's and CUPS' headers, in /usr/include: after Zig's glibc's)
    found = [compile_bridge(COMMON, flags=[f"-I{HERE}"], parts=[HEADER]),
             compile_bridge(FONTS_LINUX, flags=flags, parts=[HEADER]),
             compile_bridge(MAKE, flags=flags, parts=[HEADER])]
    if reads(sentences):
        found.append(linux_read_object(flags))
    return found


def linux_read_object(flags: list | tuple = ()) -> Path:
    """documents_read.c built for Linux against PDFium's headers: what 'alankar install documents' checks at its end
    on Linux."""
    from ..linux import compile_bridge
    include = _installed() / "include"
    return compile_bridge(READ, flags=[*(flags or [f"-I{HERE}"]), f"-I{include}"],
                          parts=[HEADER, include / "fpdfview.h", include / "fpdf_text.h", include / "fpdf_save.h"])


def linux_libraries(sentences) -> list[str]:
    """The linker's settings for PDFium (which comes with 'alankar install documents', not with Linux), and for CUPS
    in a program that prints."""
    from .pillar import reads
    found = [f"-L{_installed() / 'lib'}", "-lpdfium"] if reads(sentences) else []
    return found + (_cups()[1] if prints(sentences) else [])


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
