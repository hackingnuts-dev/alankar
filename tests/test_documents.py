"""The documents and print pillar: making PDFs (text, Hindi, tables, charts, pictures, labels), reading their text
(PDFium) and printing them. Every PDF here is made by the tests themselves, in each test's own folder, and nothing
needs the internet. Nothing is ever printed on paper: printing is tested only 'to the file', with Windows' own
Microsoft Print to PDF (on Linux, Alankar's own, with PDFium), and with the answer to the program's question typed
in.

On Linux the fonts are the computer's own (fontconfig's): the tests check what doesn't depend on which they are. If
there is no font with Hindi's letters installed, but Windows' Nirmala UI is there (WSL), the programs are run with a
fontconfig file that adds it (nothing is installed); with neither, the tests with Hindi are skipped."""

import os
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

ROOT = Path(__file__).resolve().parent.parent
HINDI = "नमस्ते दोस्तों, क्षमा कीजिए"
LINUX = sys.platform.startswith("linux")
PDFIUM = "libpdfium.so" if LINUX else "pdfium.dll"
PRINT_TO_PDF = "Alankar's own Print to PDF" if LINUX else "Microsoft Print to PDF"
WINDOWS_FONTS = Path("/mnt/c/Windows/Fonts")


@pytest.fixture(autouse=True)
def hindi_font(tmp_path_factory, monkeypatch):
    """On Linux with no font for Hindi: Windows' Nirmala UI, if it is there (WSL), through a fontconfig file of the
    tests' own."""
    if not LINUX or not shutil.which("fc-list"):
        return
    if subprocess.run(["fc-list", ":lang=hi:outline=true"], capture_output=True, text=True).stdout.strip():
        return
    nirmala = WINDOWS_FONTS / "Nirmala.ttc"
    if not nirmala.exists():
        return
    folder = tmp_path_factory.mktemp("fonts")
    (folder / "Nirmala.ttc").symlink_to(nirmala)
    config = folder / "fonts.conf"
    config.write_text('<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n<fontconfig>\n'
                      '  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>\n'
                      f'  <dir>{folder}</dir>\n  <cachedir>{folder / "cache"}</cachedir>\n</fontconfig>\n',
                      encoding="utf-8")
    monkeypatch.setenv("FONTCONFIG_FILE", str(config))


def needs_hindi():
    if LINUX and shutil.which("fc-list") and not subprocess.run(
            ["fc-list", ":lang=hi:outline=true"], capture_output=True, text=True).stdout.strip():
        pytest.skip("There is no font with Hindi's letters on this computer (sudo apt install fonts-noto-core)")


def needs_pdfium():
    from alankar.tools.install import pdfium_installed
    if not pdfium_installed():
        pytest.skip("PDFium isn't installed (alankar install documents)")


def needs_print_to_pdf():
    if LINUX:
        return  # (Alankar's own, with PDFium)
    from alankar.tools.doctor import windows_printers
    if "Microsoft Print to PDF" not in windows_printers()[0]:
        pytest.skip("Windows' Microsoft Print to PDF isn't turned on")


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, name="program", ok=True, typed=None) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=600, cwd=tmp_path,
                          input=(typed or "").encode("utf-8"))
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


def pdf_parts(path: Path) -> tuple[bytes, list[bytes]]:
    """A PDF's bytes and its streams, each inflated, after checking that every object is where the cross-reference
    table says and that every stream is exactly as long as it says (a zlib stream that inflates whole)."""
    data = path.read_bytes()
    assert data.startswith(b"%PDF-1.") and data.rstrip().endswith(b"%%EOF")
    start = int(re.search(rb"startxref\s+(\d+)", data[-200:]).group(1))
    table = re.match(rb"xref\s+0 (\d+)\s+", data[start:])
    count, at = int(table.group(1)), start + table.end()
    for i in range(1, count):
        offset = int(data[at + 20 * i: at + 20 * i + 10])
        assert data[offset:].startswith(b"%d 0 obj" % i), f"object {i} isn't where the table says"
    streams = []
    for found in re.finditer(rb"<<(.*?)/Length (\d+) >>\nstream\n", data, re.S):
        length = int(found.group(2))
        body = data[found.end(): found.end() + length]
        assert data[found.end() + length:].startswith(b"\nendstream")
        streams.append(zlib.decompress(body) if b"/FlateDecode" in found.group(1) else body)
    return data, streams


def png(path: Path, width: int, height: int) -> None:
    """A small PNG of stripes, made here."""
    rows = b"".join(b"\0" + b"".join(bytes((x * 255 // width, y * 255 // height, 128)) for x in range(width))
                    for y in range(height))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
                     chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


REPORT = f'''use exact decimals
report is a new document
add the heading "Sales report" to report
add "This month went well. {HINDI}" to report
entries is an empty list
add a sale with name "Tea" and quantity 3 and price 2.50 to the end of entries
add a sale with name "Cake" and quantity 1 and price 4.25 to the end of entries
add entries to report
add the table of entries, with the headings "What", "How many", "Each" to report
sales is a table of "Jan" to 120, "Feb" to 340, "Mar" to 90
add the bar chart of sales, titled "Sales by month" to report
add the pie chart of sales to report
add the line chart of a list of 1, 4, 9, 16 to report
add a list of "Asha", "Ravi" to report
add a line across to report
add the bold text "Total: 13.75" on the right to report
add the picture "stripes.png" 50 millimetres wide in the middle to report
add a new page to report
add the subheading "The end" in the middle to report
add the footer "Made with Alankar" to report
save report to "report.pdf"
show report
'''


# --- what the checker says ----------------------------------------------------------------------------------------

def test_parts_are_only_written_in_add():
    said = problem('x is the heading "Hi"\n')
    assert "is part of a document, so it is written in 'add ... to'" in said
    assert "add the heading \"Hi\" to report" in said


def test_a_document_is_saved_as_a_pdf():
    said = problem('r is a new document\nsave r to "r.txt"\n')
    assert "doesn't end with .pdf" in said


def test_a_chart_draws_numbers():
    said = problem('r is a new document\nadd the bar chart of a list of "a", "b" to r\n')
    assert "A chart draws a table of names to numbers, a list of numbers, or a list of records" in said


def test_a_record_on_its_own_isnt_added():
    said = problem('r is a new document\nadd a point with x 1 and y 2 to r\n')
    assert "I can't add" in said and "a point" in said


def test_millimetres_are_whole_numbers():
    said = problem('r is a new document\nadd the picture "x.png" 4.5 millimetres wide to r\n')
    assert "needs a whole number" in said


def test_reading_a_pdf_needs_its_name():
    said = problem("show the text of the PDF 3\n")
    assert "'the text of the PDF' needs text here" in said


def test_ordinary_add_is_unchanged():
    """'add' still adds to numbers, lists and sets; only a document makes it this pillar's."""
    analysis = analyse("total is 1\nadd 2 to total\nnames is a list of \"a\"\nadd \"b\" to the end of names\n")
    assert not analysis.problems


# --- making PDFs (nothing to install) -----------------------------------------------------------------------------

def test_a_report_is_made_and_saved(tmp_path):
    needs_hindi()
    png(tmp_path / "stripes.png", 64, 40)
    assert run(REPORT, tmp_path) == ["a document (A4), with 13 parts"]
    assert not (tmp_path / PDFIUM).exists()  # (making PDFs needs nothing installed)
    data, streams = pdf_parts(tmp_path / "report.pdf")
    assert len(re.findall(rb"/Type /Page\b(?!s)", data)) == 3
    assert b"/Subtype /Image" in data and b"/Subtype /Type0" in data and b"/Encoding /Identity-H" in data
    unicode_maps = [s for s in streams if b"begincmap" in s]
    assert unicode_maps, "each font says which letters its glyphs are (so text can be copied and searched)"
    assert any(b"/ActualText" in s for s in streams), "Hindi words with joined letters carry their own text"


def test_only_the_letters_used_are_embedded(tmp_path):
    needs_hindi()
    source = f'r is a new document\nadd "Hi {HINDI}" to r\nsave r to "small.pdf"\n'
    run(source, tmp_path)
    data, _ = pdf_parts(tmp_path / "small.pdf")
    names = re.findall(rb"/BaseFont /([A-Z]{6})\+([A-Za-z-]+)", data)
    assert len(names) >= 2, "each embedded font is a subset, named with a tag"
    sizes = [int(m) for m in re.findall(rb"/Length1 (\d+)", data)]
    assert sizes and all(size < 120_000 for size in sizes), sizes  # (Nirmala UI whole is several hundred KB)
    assert (tmp_path / "small.pdf").stat().st_size < 150_000


def test_a_sheet_of_labels(tmp_path):
    source = ('labels is a new sheet of 3 by 7 labels\n'
              'add a list of "Asha Rao", "12 Park Road", "Pune 411001" to labels\n'
              'for each k in a list of 1, 2, 3:\n    add "Flat " joined with k to labels\n'
              'save labels to "labels.pdf"\nshow labels\n')
    assert run(source, tmp_path) == ["a sheet of 3 by 7 labels (A4), with 4 filled"]
    pdf_parts(tmp_path / "labels.pdf")


def test_papers_and_sizes(tmp_path):
    source = ('a is a new landscape document on A5 paper\nadd "A5" to a\nsave a to "a5.pdf"\nshow a\n'
              'b is a new document of 100 by 150 millimetres\nadd "small" to b\nsave b to "b.pdf"\n'
              'c is a new document on letter paper\nadd "letter" to c\nsave c to "c.pdf"\n')
    assert run(source, tmp_path)[0] == "a document (A5, landscape), with 1 part"
    for name, box in (("a5.pdf", (595.3, 419.5)), ("b.pdf", (283.5, 425.2)), ("c.pdf", (612, 792))):
        data, _ = pdf_parts(tmp_path / name)
        found = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)
        assert found, name
        assert abs(float(found.group(1)) - box[0]) < 1 and abs(float(found.group(2)) - box[1]) < 1, name


def test_a_picture_that_isnt_there_is_a_failure(tmp_path):
    source = ('r is a new document\ntry to add the picture "missing.png" to r; if that fails:\n'
              '    show "no picture"\nsave r to "r.pdf"\n')
    assert run(source, tmp_path) == ["no picture"]


def test_saving_where_there_is_no_folder_is_a_failure(tmp_path):
    source = ('r is a new document\nadd "x" to r\ntry to save r to "nowhere/r.pdf"; if that fails:\n'
              '    show "not saved"\n')
    assert run(source, tmp_path) == ["not saved"]


# --- reading PDFs (PDFium) ----------------------------------------------------------------------------------------

def test_the_text_comes_back(tmp_path):
    needs_pdfium()
    needs_hindi()
    png(tmp_path / "stripes.png", 64, 40)
    source = REPORT + ('text is the text of the PDF "report.pdf"\nshow the length of the pages of the PDF "report.pdf"\n'
                       'show text\n')
    said = run(source, tmp_path)
    assert (tmp_path / PDFIUM).exists() and (tmp_path / "pdfium-licences" / "freetype.txt").exists()
    assert (tmp_path / "pdfium-licences" / "NOTICE.txt").exists()
    assert said[1] == "3"
    text = "\n".join(said[2:])
    for words in ("Sales report", HINDI, "Tea 3 2.50", "What How many Each", "Sales by month", "Feb 62%",
                  "• Asha", "Total: 13.75", "Made with Alankar Page 1 of 3", "The end", "Page 3 of 3"):
        assert words in text, words


def test_a_pdf_that_isnt_there(tmp_path):
    needs_pdfium()
    source = 'try to show the text of the PDF "missing.pdf"; if that fails:\n    show "no PDF"\n'
    assert run(source, tmp_path) == ["no PDF"]


def test_a_file_that_isnt_a_pdf(tmp_path):
    needs_pdfium()
    (tmp_path / "notes.pdf").write_text("just words", encoding="utf-8")
    said = "\n".join(run('show the text of the PDF "notes.pdf"\n', tmp_path, ok=False))
    assert "isn't a PDF" in said or "damaged" in said, said


# --- printing (only ever to a file) --------------------------------------------------------------------------------

PRINTING = ('r is a new document\nadd the heading "Printed" to r\nadd "One page." to r\nsave r to "r.pdf"\n'
            'print the PDF "r.pdf" to the file "printed.pdf"\n')


def test_printing_asks_first_and_no_means_no(tmp_path):
    needs_pdfium()
    needs_print_to_pdf()
    said = run(PRINTING, tmp_path, typed="no\n")
    assert said[0].startswith(f'Print "r.pdf" (1 page) to the file "printed.pdf", with {PRINT_TO_PDF}? '
                              'Type yes to print it')
    assert said[0].endswith("Not printed.")
    assert not (tmp_path / "printed.pdf").exists()


def test_printing_to_a_file(tmp_path):
    needs_pdfium()
    needs_print_to_pdf()
    said = run(PRINTING + 'show the text of the PDF "printed.pdf" is not nothing\n', tmp_path, typed="yes\n")
    assert said[0].endswith('Printed "r.pdf" (1 page) to the file "printed.pdf".')
    assert (tmp_path / "printed.pdf").exists() and (tmp_path / "printed.pdf").stat().st_size > 1000


def test_printing_on_a_printer_that_isnt_there(tmp_path):
    needs_pdfium()
    source = ('r is a new document\nadd "x" to r\nsave r to "r.pdf"\n'
              'print the PDF "r.pdf" on the printer "No such printer here"\n')
    said = "\n".join(run(source, tmp_path, ok=False, typed="yes\n"))
    assert "No such printer here" in said and "Printed" not in said, said


def test_the_printers_are_listed(tmp_path):
    from alankar.tools.doctor import linux_printers, windows_printers
    names, default = linux_printers() if LINUX else windows_printers()
    said = run("show the printers on this computer\nshow the default printer\n", tmp_path)
    for name in names:
        assert name in said[0]
    assert said[1] == default


# --- the milestone: an invoice maker written in Alankar -----------------------------------------------------------

def test_the_invoice_maker(tmp_path):
    needs_pdfium()
    needs_hindi()
    shutil.copy(ROOT / "examples" / "invoice_maker" / "invoice_maker.alk", tmp_path)
    source = (tmp_path / "invoice_maker.alk").read_text(encoding="utf-8")
    typed = ("Sharma Traders\nAsha Rao\n12 Park Road, Pune 411001\n18\n"
             "Masala tea, 250 g\n3\n120.50\nचाय का कप\n6\n45\nGift box\n1\n0.10\n\nno\n")
    from alankar.tools.doctor import linux_printers
    no_printer = LINUX and not linux_printers()[1]  # (on Linux without CUPS running, such as WSL: no default printer)
    said = run(source, tmp_path, name="invoice_maker", typed=typed, ok=not no_printer)
    assert "Saved invoices/invoice-1.pdf." in said
    if no_printer:
        assert "This computer has no default printer" in said[-1]  # (so it couldn't ask)
    else:
        assert said[-1].endswith("Not printed.")  # (it asked, and the answer was no)
    check = ('text is the text of the PDF "invoices/invoice-1.pdf"\nshow text\n')
    text = "\n".join(run(check, tmp_path, name="check"))
    for words in ("Sharma Traders", "Invoice 1", "Asha Rao", "चाय का कप 6 45.00 270.00", "Gift box 1 0.10 0.10",
                  "Subtotal: 631.60", "Tax at 18%: 113.69", "Total due: 745.29"):
        assert words in text, words
    exe = tmp_path / "invoice_maker.exe"
    again = subprocess.run([str(exe)], capture_output=True, timeout=600, cwd=tmp_path,
                           input="Sharma Traders\nRavi\nMumbai\n0\nPen\n2\n10\n\nno\n".encode("utf-8"))
    assert "Saved invoices/invoice-2.pdf." in again.stdout.decode("utf-8")


def test_printing_on_the_default_printer_asks_first(tmp_path):
    """With no default printer, the program says so; with one, it asks, and the answer here is no (nothing is ever
    printed on paper)."""
    needs_pdfium()
    source = 'r is a new document\nadd "x" to r\nsave r to "r.pdf"\nprint the PDF "r.pdf"\n'
    program = tmp_path / "default.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "default.exe", path=program).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=600, cwd=tmp_path, input=b"no\n")
    said = (done.stdout + done.stderr).decode("utf-8", "replace")
    assert "This computer has no default printer" in said or said.rstrip().endswith("Not printed."), said
    assert "Sent" not in said
