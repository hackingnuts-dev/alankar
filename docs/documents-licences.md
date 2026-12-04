# The documents and print pillar: what it is built on, and the terms that come with it

**Read on:** 4 December 2026 (UTC), from the exact file `alankar install documents` downloads. Its size, SHA-256 value
and release are pinned in `alankar/toolchain/documents.toml`. Everything runs on this computer: nothing is sent
anywhere, and no account is needed.

| What it does | Built on | Licence | Commercial use |
|---|---|---|---|
| Making PDFs (layout, tables, charts, the PDF file itself) | Alankar's own C (`alankar/bridges/documents`) | Alankar's | Yes |
| Compressing what is in a PDF | Alankar's own deflate, written from RFC 1950 and RFC 1951 | Alankar's | Yes |
| Letters: shaping Hindi, measuring words | Windows' own GDI and Uniscribe | part of Windows | Yes |
| The fonts put in PDFs | Windows' own fonts (Arial, Nirmala UI, ...), only the letters used | each font's own embedding permission (see below) | Yes, where the font allows it |
| Pictures in PDFs | Windows Imaging Component (WIC) | part of Windows | Yes |
| Reading the text in PDFs, and printing them | PDFium 160.0.8193.0, as built by pdfium-binaries | BSD 3-clause and Apache 2.0, with the libraries below | Yes |
| Sending pages to a printer | Windows' own printing (GDI, winspool) | part of Windows | Yes |

Nothing licensed under the AGPL, the GPL, or for non-commercial or research use only is downloaded or used.

## Making PDFs: nothing to install

A program that only makes PDFs (`a new document`, `add ... to report`, `save report to "report.pdf"`) needs nothing
downloaded and ships nothing extra. The PDF is written by Alankar's own C: the pages, the fonts (TrueType, cut down to
the letters used), the pictures (a JPEG goes in as it is; anything else is compressed, with its transparency) and the
compression. Windows does the parts it already does well: GDI reads the fonts, Uniscribe shapes Hindi (joined letters,
vowel signs in the right place), and WIC reads PNG, JPEG, BMP, GIF and TIFF pictures.

## Fonts put in PDFs

A PDF that is to look the same everywhere carries its fonts inside it. Fonts belong to their makers, and each font says
in its own file (the `fsType` of its OS/2 table) whether it may be put in documents. Alankar checks that before using a
font, and:

- **uses only fonts that allow it.** A font marked "restricted" (`0x0002`) is never embedded; nor is one that may only
  be embedded whole (`0x0100`), or only as pictures of its letters (`0x0200`). Alankar tries the next font instead.
- **embeds only the letters used**, never the whole font: a subset, named with a six-letter tag (`ABCDEF+ArialMT`),
  as the PDF standard asks. An invoice in English and Hindi carries a few dozen letters from each font, not the
  fonts themselves.
- **never changes the fonts** or puts them anywhere but inside the PDF it makes.

The fonts tried, in order:

| Text | Fonts | Their permission on this computer (4 December 2026) |
|---|---|---|
| English (and other Latin text) | Arial, then Segoe UI, then Calibri (Microsoft, shipped with Windows) | Arial: `0x0008`, editable embedding, subsetting allowed |
| Hindi (Devanagari) | Nirmala UI, then Mangal, then Aparajita (Microsoft, shipped with Windows) | Nirmala UI: `0x0008`, editable embedding, subsetting allowed |

`0x0008` ("editable") is the most open permission there is after "installable": the font may be embedded in
documents, which may then be viewed, printed and edited. That is what Microsoft's fonts allow; Microsoft's own
guidance on embedding its fonts is that a document may carry them as their `fsType` says. `alankar doctor` reads the
permission of the fonts on the computer it runs on and says which ones will be used.

Every PDF also says which letters each glyph is (a `ToUnicode` table, and `ActualText` around Hindi words whose letters
are joined), so its text can be copied, searched and read aloud by screen readers.

## Reading and printing PDFs: PDFium

`alankar install documents` downloads one file, `pdfium-win-x64.tgz` (4,052,362 bytes, 3.9 MiB) of release
[chromium/8193](https://github.com/bblanchon/pdfium-binaries/releases/tag/chromium/8193), checks its size and SHA-256,
and unpacks it into `~/.alankar/pdfium/chromium-8193`, never into Alankar's own folder.

**It is a third-party build of Google's PDFium.** PDFium is Google's PDF engine (the one in Chrome), at
`pdfium.googlesource.com`; Google doesn't publish built copies of it. pdfium-binaries (Benoit Blanchon,
github.com/bblanchon/pdfium-binaries) builds PDFium's own source with PDFium's own build files, in the open, on GitHub's
machines. The build used is the one without V8 (JavaScript) and XFA (XML forms): `pdf_enable_v8 = false`,
`pdf_enable_xfa = false`, so a PDF can't run code when it is read.

A program that reads or prints PDFs gets `pdfium.dll` next to it, and a folder `pdfium-licences` holding every licence
below, pdfium-binaries' own (`pdfium-binaries-LICENSE.txt`), and `NOTICE.txt`, which says what each is for and gives
FreeType's credit.

| Part of pdfium.dll | Licence | File in `pdfium-licences` |
|---|---|---|
| PDFium 160.0.8193.0 (Copyright 2014 The PDFium Authors) | BSD 3-clause, and Apache License 2.0 | `pdfium.txt` |
| pdfium-binaries' build scripts (Copyright 2014-2025 Benoit Blanchon) | MIT | `pdfium-binaries-LICENSE.txt` |
| FreeType 2.15.0 | The FreeType Project licence (FTL), which asks for a credit (below) | `freetype.txt` |
| libjpeg-turbo | IJG licence, and BSD 3-clause | `libjpeg_turbo.md`, `libjpeg_turbo.ijg` |
| libpng | the libpng licence (permissive) | `libpng.txt` |
| zlib | the zlib licence | `zlib.txt` |
| OpenJPEG | BSD 2-clause | `libopenjpeg.txt` |
| Little CMS | MIT | `lcms.txt` |
| Anti-Grain Geometry 2.3 | its own (permissive) | `agg23.txt` |
| Abseil | Apache License 2.0 | `abseil.txt` |
| Highway | Apache License 2.0 (or BSD 3-clause) | `highway.txt` |
| LLVM's libc | Apache License 2.0 with LLVM's exception | `llvm-libc.txt` |
| ICU | Unicode licence v3 | `icu.txt` |
| HarfBuzz | the "old MIT" licence | `harfbuzz.txt` |
| simdutf | MIT (or Apache 2.0) | `simdutf.txt` |
| fast_float | MIT (or Apache 2.0, or Boost) | `fast_float.txt` |
| dragonbox | Apache 2.0 with LLVM's exception, or Boost | `dragonbox-Apache2-LLVM.txt`, `dragonbox-Boost.txt` |

All of them allow any program to use them, including programs that are sold, as long as their notices go with it,
which the `pdfium-licences` folder does.

**FreeType's credit**, which its licence asks to be given in the documentation of any program that uses it (and which
`NOTICE.txt` gives with every program):

> Portions of this software are copyright © 2026 The FreeType Project (www.freetype.org). All rights reserved.

**The Independent JPEG Group's credit**, which libjpeg-turbo's IJG licence asks for:

> This software is based in part on the work of the Independent JPEG Group.

FreeType's version was read from PDFium's `DEPS` file at this branch (FreeType revision
`2b01fa2d6723bf12490822268c9627697ed89643`, whose `freetype.h` says 2.15.0).

## Printing

Printing never happens on its own. `print the PDF "invoice.pdf"` always asks first, saying which PDF, how many pages
and which printer, and prints only if the answer typed is `yes` (or `y`); anything else prints nothing, and a program run with nothing
to type the answer in stops there, without printing. Pages
are printed at their true size, centred, and made smaller only if the printer's paper is smaller than the page.

`print the PDF "a.pdf" to the file "copy.pdf"` prints with Windows' own Microsoft Print to PDF into a new PDF file, so
nothing goes to paper. Alankar's own tests print only that way.

## Sheets of labels

`a new sheet of 3 by 7 labels` lays labels out as the usual sheets do:

| Sheet | Paper | Labels | Each label | Like |
|---|---|---|---|---|
| 3 by 7 | A4 | 21 | 63.5 by 38.1 mm | Avery L7160 |
| 2 by 7 | A4 | 14 | 99.1 by 38.1 mm | Avery L7163 |
| 3 by 10 | letter | 30 | 66.7 by 25.4 mm | Avery 5160 |
| any other | any | across times down | the page shared out evenly, 8 mm round the edge | |

The sizes are the sheets' published measurements; Avery is named only to say which sheets they fit.

## What it doesn't do (yet)

- Right-to-left writing (Arabic, Urdu, Hebrew) isn't laid out right to left.
- PDFs are made, read and printed, but not changed: no filling in forms, no passwords, no links.
- Reading gives the text a PDF holds. A scanned page is a picture, with no text in it: the images and vision pillar's
  `the text in` reads writing in pictures.
