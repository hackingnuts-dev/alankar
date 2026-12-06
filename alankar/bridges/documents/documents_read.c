/* The documents and print pillar: reading the text in PDFs, and printing them, with PDFium (Google's PDF engine, as
   built by github.com/bblanchon/pdfium-binaries; 'alankar install documents' gets it).

   Printing always asks first. The program's sentence 'print the PDF "invoice.pdf"' is two calls: the question
   (which PDF, how many pages, which printer), asked with the program's own 'ask', and then the printing, which
   happens only if the answer was yes. Pages are printed at their true size, centred on the paper (shrunk only if the
   paper is smaller), so a sheet of labels lines up with the labels. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winspool.h>
#else  /* Linux: printing through CUPS (in a program that prints), and to a file with PDFium itself */
#include <errno.h>
#include <sys/stat.h>
#ifdef ALANKAR_DOC_PRINTERS
#include <cups/cups.h>
#endif
#include "fpdf_save.h"
#endif

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "documents.h"
#include "fpdf_text.h"
#include "fpdfview.h"

static const char *text_of(int64_t value) { return (const char *)(intptr_t)value; }

static void start(void) {
    static int ready;
    if (!ready) {
        FPDF_LIBRARY_CONFIG config;
        memset(&config, 0, sizeof config);
        config.version = 2;
        FPDF_InitLibraryWithConfig(&config);
        ready = 1;
    }
}

typedef struct {
    FPDF_DOCUMENT document;
    unsigned char *data;
    int pages;
} Opened;

static int open_pdf(const char *path, Opened *o, char **problem, Alloc alloc) {
    start();
    memset(o, 0, sizeof *o);
    size_t size;
#ifdef _WIN32
    wchar_t *wide = doc_wide(path);
    DWORD attributes = GetFileAttributesW(wide);
    free(wide);
    if (attributes == INVALID_FILE_ATTRIBUTES) return doc_fail(problem, alloc, "The PDF \"%s\" isn't there.", path);
#else
    struct stat about;
    if (stat(path, &about) != 0) return doc_fail(problem, alloc, "The PDF \"%s\" isn't there.", path);
#endif
    if (doc_read_file(path, &o->data, &size)) return doc_fail(problem, alloc, "The PDF \"%s\" couldn't be read.", path);
    o->document = FPDF_LoadMemDocument64(o->data, size, NULL);
    if (!o->document) {
        unsigned long why = FPDF_GetLastError();
        free(o->data);
        return doc_fail(problem, alloc, "\"%s\" %s.", path,
                        why == FPDF_ERR_PASSWORD ? "is locked with a password, so it can't be read"
                        : why == FPDF_ERR_SECURITY ? "is protected in a way that can't be opened here"
                        : why == FPDF_ERR_FORMAT ? "isn't a PDF, or is damaged"
                                                 : "couldn't be read as a PDF");
    }
    o->pages = FPDF_GetPageCount(o->document);
    return 0;
}

static void close_pdf(Opened *o) {
    if (o->document) FPDF_CloseDocument(o->document);
    free(o->data);
}

/* a page's text, as UTF-8 (malloc'd), with Windows' line endings made plain new lines */
static char *page_text(FPDF_DOCUMENT document, int k) {
    FPDF_PAGE page = FPDF_LoadPage(document, k);
    char *out = NULL;
    if (page) {
        FPDF_TEXTPAGE text = FPDFText_LoadPage(page);
        if (text) {
            int n = FPDFText_CountChars(text);
            unsigned short *buffer = (unsigned short *)malloc(((size_t)n + 1) * sizeof(unsigned short));
            int got = n > 0 ? FPDFText_GetText(text, 0, n, buffer) : 0;
            if (got > 0 && buffer[got - 1] == 0) got--;
            int kept = 0;
            for (int i = 0; i < got; i++) {
                if (buffer[i] == '\r' && i + 1 < got && buffer[i + 1] == '\n') continue;
                if (buffer[i] == 0xFFFE || buffer[i] == 2) continue;  /* (PDFium's marks for a hyphen at a line end) */
                buffer[kept++] = buffer[i] == '\r' ? '\n' : buffer[i];
            }
            while (kept && (buffer[kept - 1] == ' ' || buffer[kept - 1] == '\n')) kept--;
#ifdef _WIN32
            out = kept ? doc_utf8((const wchar_t *)buffer, kept) : NULL;
#else  /* (PDFium gives UTF-16; a wchar_t on Linux is a whole character, so its halves are joined first) */
            if (kept) {
                wchar_t *whole = (wchar_t *)malloc(((size_t)kept + 1) * sizeof(wchar_t));
                int n = 0;
                for (int i = 0; i < kept; i++) {
                    unsigned c = buffer[i];
                    if (c >= 0xD800 && c < 0xDC00 && i + 1 < kept && buffer[i + 1] >= 0xDC00 && buffer[i + 1] < 0xE000)
                        c = 0x10000 + ((c - 0xD800) << 10) + (buffer[++i] - 0xDC00u);
                    whole[n++] = (wchar_t)c;
                }
                out = doc_utf8(whole, n);
                free(whole);
            }
#endif
            free(buffer);
            FPDFText_ClosePage(text);
        }
        FPDF_ClosePage(page);
    }
    if (!out) {
        out = (char *)malloc(1);
        out[0] = 0;
    }
    return out;
}

/* the text of the PDF "report.pdf": every page's, a blank line between pages */
__declspec(dllexport) int alk_doc_pdf_text(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    Opened o;
    if (open_pdf(text_of(values[0]), &o, problem, alloc)) return 1;
    Bytes all = {0};
    for (int k = 0; k < o.pages; k++) {
        char *text = page_text(o.document, k);
        if (k) bytes_add(&all, "\n\n", 2);
        bytes_add(&all, text, strlen(text));
        free(text);
    }
    bytes_add(&all, "", 1);
    *answer = (int64_t)(intptr_t)doc_text((const char *)all.data, alloc);
    bytes_free(&all);
    close_pdf(&o);
    return 0;
}

/* the pages of the PDF "report.pdf": each page's text */
__declspec(dllexport) int alk_doc_pdf_pages(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    Opened o;
    if (open_pdf(text_of(values[0]), &o, problem, alloc)) return 1;
    List *list = doc_list(o.pages, alloc);
    for (int k = 0; k < o.pages; k++) {
        char *text = page_text(o.document, k);
        list->items[k] = (int64_t)(intptr_t)doc_text(text, alloc);
        free(text);
    }
    close_pdf(&o);
    *answer = (int64_t)(intptr_t)list;
    return 0;
}

/* --- printing ------------------------------------------------------------------------------------------------------- */

#ifdef _WIN32
static const wchar_t TO_FILE[] = L"Microsoft Print to PDF";

/* Which printer: the one named, the default (if none is named), or Windows' own Print to PDF (to a file). */
static int printer_for(const char *named, const char *file, wchar_t *name, size_t room, char **problem, Alloc alloc) {
    if (file[0]) {
        wcsncpy(name, TO_FILE, room - 1);
    } else if (named[0]) {
        wchar_t *wide = doc_wide(named);
        wcsncpy(name, wide, room - 1);
        free(wide);
    } else {
        DWORD size = (DWORD)room;
        if (!GetDefaultPrinterW(name, &size))
            return doc_fail(problem, alloc, "This computer has no default printer. Choose one in Settings (Bluetooth "
                            "& devices, then Printers & scanners), or name one: 'print the PDF \"invoice.pdf\" on the "
                            "printer \"...\"' ('the printers on this computer' lists them).");
    }
    name[room - 1] = 0;
    HANDLE printer;
    if (!OpenPrinterW(name, &printer, NULL)) {
        char *said = doc_utf8(name, -1);
        int r = doc_fail(problem, alloc, file[0] ? "Windows' own \"%s\" printer isn't on this computer, so a PDF can't "
                         "be printed to a file." : "There is no printer called \"%s\" on this computer ('the printers "
                         "on this computer' lists them).", said);
        free(said);
        return r;
    }
    ClosePrinter(printer);
    return 0;
}
#endif

static const char *file_name(const char *path) {
    const char *name = path;
    for (const char *c = path; *c; c++)
        if (*c == '\\' || *c == '/') name = c + 1;
    return name;
}

#ifdef _WIN32
/* the question 'print the PDF ...' asks first: which PDF, how many pages, and where */
__declspec(dllexport) int alk_doc_print_question(const int64_t *values, int64_t *answer, char **problem,
                                                 Alloc alloc) {
    const char *path = text_of(values[0]), *named = text_of(values[1]), *file = text_of(values[2]);
    Opened o;
    if (open_pdf(path, &o, problem, alloc)) return 1;
    int pages = o.pages;
    close_pdf(&o);
    wchar_t name[512];
    if (printer_for(named, file, name, 512, problem, alloc)) return 1;
    char *printer = doc_utf8(name, -1), said[2000];
    if (file[0])
        snprintf(said, sizeof said, "Print \"%s\" (%d page%s) to the file \"%s\", with %s? Type yes to print it, or "
                 "anything else not to:", file_name(path), pages, pages == 1 ? "" : "s", file, printer);
    else
        snprintf(said, sizeof said, "Print \"%s\" (%d page%s) on the printer \"%s\"? Type yes to print it, or "
                 "anything else not to:", file_name(path), pages, pages == 1 ? "" : "s", printer);
    free(printer);
    *answer = (int64_t)(intptr_t)doc_text(said, alloc);
    return 0;
}
#endif

static int said_yes(const char *answer) {
    char word[8];
    size_t n = 0;
    while (*answer == ' ') answer++;
    while (*answer && n < sizeof word - 1) word[n++] = (char)tolower((unsigned char)*answer++);
    while (n && (word[n - 1] == ' ' || word[n - 1] == '.' || word[n - 1] == '!')) n--;
    word[n] = 0;
    return strcmp(word, "yes") == 0 || strcmp(word, "y") == 0;
}

#ifdef _WIN32
/* printing, only if the answer to the question was yes: what happened, to show */
__declspec(dllexport) int alk_doc_print(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = text_of(values[0]), *named = text_of(values[1]), *file = text_of(values[2]);
    if (!said_yes(text_of(values[3]))) {
        *answer = (int64_t)(intptr_t)doc_text("Not printed.", alloc);
        return 0;
    }
    Opened o;
    if (open_pdf(path, &o, problem, alloc)) return 1;
    wchar_t name[512], output[MAX_PATH * 2] = L"";
    if (printer_for(named, file, name, 512, problem, alloc)) {
        close_pdf(&o);
        return 1;
    }
    if (file[0]) {
        wchar_t *wide = doc_wide(file);
        GetFullPathNameW(wide, MAX_PATH * 2, output, NULL);  /* (Print to PDF writes only where it is told, exactly) */
        free(wide);
    }
    HANDLE printer;
    DEVMODEW *mode = NULL;
    if (OpenPrinterW(name, &printer, NULL)) {  /* (turned round for a page wider than it is tall) */
        LONG size = DocumentPropertiesW(NULL, printer, name, NULL, NULL, 0);
        if (size > 0 && (mode = (DEVMODEW *)calloc(1, (size_t)size)) != NULL &&
            DocumentPropertiesW(NULL, printer, name, mode, NULL, DM_OUT_BUFFER) == IDOK && o.pages > 0) {
            double w = 0, h = 0;
            FPDF_GetPageSizeByIndex(o.document, 0, &w, &h);
            mode->dmOrientation = (short)(w > h ? DMORIENT_LANDSCAPE : DMORIENT_PORTRAIT);
            mode->dmFields |= DM_ORIENTATION;
            DocumentPropertiesW(NULL, printer, name, mode, mode, DM_IN_BUFFER | DM_OUT_BUFFER);
        }
        ClosePrinter(printer);
    }
    HDC dc = CreateDCW(L"WINSPOOL", name, NULL, mode);
    free(mode);
    char *printer_name = doc_utf8(name, -1);
    if (!dc) {
        int r = doc_fail(problem, alloc, "The printer \"%s\" couldn't be used.", printer_name);
        free(printer_name);
        close_pdf(&o);
        return r;
    }
    wchar_t *title = doc_wide(file_name(path));
    DOCINFOW info;
    memset(&info, 0, sizeof info);
    info.cbSize = sizeof info;
    info.lpszDocName = title;
    info.lpszOutput = output[0] ? output : NULL;
    int failed = StartDocW(dc, &info) <= 0;
    int across = GetDeviceCaps(dc, PHYSICALWIDTH), down = GetDeviceCaps(dc, PHYSICALHEIGHT);
    int left = GetDeviceCaps(dc, PHYSICALOFFSETX), top = GetDeviceCaps(dc, PHYSICALOFFSETY);
    double dots_x = GetDeviceCaps(dc, LOGPIXELSX) / 72.0, dots_y = GetDeviceCaps(dc, LOGPIXELSY) / 72.0;
    for (int k = 0; k < o.pages && !failed; k++) {
        FPDF_PAGE page = FPDF_LoadPage(o.document, k);
        if (!page || StartPage(dc) <= 0) {
            failed = 1;
            break;
        }
        double w = FPDF_GetPageWidthF(page) * dots_x, h = FPDF_GetPageHeightF(page) * dots_y;
        double shrink = 1;
        if (w > across) shrink = across / w;
        if (h * shrink > down) shrink = down / h;
        w *= shrink, h *= shrink;
        FPDF_RenderPage(dc, page, (int)((across - w) / 2) - left, (int)((down - h) / 2) - top, (int)w, (int)h, 0,
                        FPDF_ANNOT | FPDF_PRINTING);
        FPDF_ClosePage(page);
        if (EndPage(dc) <= 0) failed = 1;
    }
    if (failed) AbortDoc(dc);
    else if (EndDoc(dc) <= 0) failed = 1;
    DeleteDC(dc);
    free(title);
    int pages = o.pages;
    close_pdf(&o);
    if (failed) {
        int r = doc_fail(problem, alloc, "\"%s\" couldn't be printed on \"%s\" (is the printer switched on, "
                         "connected and not out of paper?).", path, printer_name);
        free(printer_name);
        return r;
    }
    char said[1600];
    if (file[0])
        snprintf(said, sizeof said, "Printed \"%s\" (%d page%s) to the file \"%s\".", file_name(path), pages,
                 pages == 1 ? "" : "s", file);
    else
        snprintf(said, sizeof said, "Sent \"%s\" (%d page%s) to the printer \"%s\".", file_name(path), pages,
                 pages == 1 ? "" : "s", printer_name);
    free(printer_name);
    *answer = (int64_t)(intptr_t)doc_text(said, alloc);
    return 0;
}
#endif

#ifndef _WIN32
/* --- printing on Linux --------------------------------------------------------------------------------------------
   On a printer: through CUPS, which takes the PDF as it is (its own filters make it ready for the printer; pages
   keep their true size unless the paper is smaller: print-scaling auto). To a file: there is no printer that writes
   where it is told on every Linux, so the file is written by PDFium itself, a copy of the PDF's pages, as they are:
   "Alankar's own Print to PDF". */

static const char TO_FILE[] = "Alankar's own Print to PDF";

/* Which printer: the one named, the default (if none is named), or the file. */
static int printer_for(const char *named, const char *file, char *name, size_t room, char **problem, Alloc alloc) {
    if (file[0]) {
        snprintf(name, room, "%s", TO_FILE);
        return 0;
    }
#ifdef ALANKAR_DOC_PRINTERS
    cups_dest_t *found = cupsGetNamedDest(CUPS_HTTP_DEFAULT, named[0] ? named : NULL, NULL);
    if (found) {
        snprintf(name, room, "%s%s%s", found->name, found->instance ? "/" : "", found->instance ? found->instance : "");
        cupsFreeDests(1, found);
        return 0;
    }
#endif
    if (!named[0])
        return doc_fail(problem, alloc, "This computer has no default printer. Choose one in the desktop's printer "
                        "settings (or with 'lpoptions -d' and the printer's name), or name one: 'print the PDF "
                        "\"invoice.pdf\" on the printer \"...\"' ('the printers on this computer' lists them).");
    return doc_fail(problem, alloc, "There is no printer called \"%s\" on this computer ('the printers on this "
                    "computer' lists them).", named);
}

/* the question 'print the PDF ...' asks first: which PDF, how many pages, and where */
__declspec(dllexport) int alk_doc_print_question(const int64_t *values, int64_t *answer, char **problem,
                                                 Alloc alloc) {
    const char *path = text_of(values[0]), *named = text_of(values[1]), *file = text_of(values[2]);
    Opened o;
    if (open_pdf(path, &o, problem, alloc)) return 1;
    int pages = o.pages;
    close_pdf(&o);
    char printer[600], said[2000];
    if (printer_for(named, file, printer, sizeof printer, problem, alloc)) return 1;
    if (file[0])
        snprintf(said, sizeof said, "Print \"%s\" (%d page%s) to the file \"%s\", with %s? Type yes to print it, or "
                 "anything else not to:", file_name(path), pages, pages == 1 ? "" : "s", file, printer);
    else
        snprintf(said, sizeof said, "Print \"%s\" (%d page%s) on the printer \"%s\"? Type yes to print it, or "
                 "anything else not to:", file_name(path), pages, pages == 1 ? "" : "s", printer);
    *answer = (int64_t)(intptr_t)doc_text(said, alloc);
    return 0;
}

typedef struct { FPDF_FILEWRITE write; FILE *file; int failed; } Writer;

static int write_block(FPDF_FILEWRITE *self, const void *data, unsigned long size) {
    Writer *w = (Writer *)self;
    if (fwrite(data, 1, size, w->file) != size) w->failed = 1;
    return !w->failed;
}

/* printing, only if the answer to the question was yes: what happened, to show */
__declspec(dllexport) int alk_doc_print(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = text_of(values[0]), *named = text_of(values[1]), *file = text_of(values[2]);
    if (!said_yes(text_of(values[3]))) {
        *answer = (int64_t)(intptr_t)doc_text("Not printed.", alloc);
        return 0;
    }
    Opened o;
    if (open_pdf(path, &o, problem, alloc)) return 1;
    char printer[600];
    if (printer_for(named, file, printer, sizeof printer, problem, alloc)) {
        close_pdf(&o);
        return 1;
    }
    int pages = o.pages;
    char said[1600];
    if (file[0]) {
        Writer w = {{1, write_block}, fopen(file, "wb"), 0};
        if (!w.file) {
            int why = errno;
            close_pdf(&o);
            return doc_fail(problem, alloc, "\"%s\" couldn't be printed to the file \"%s\": %s.", path, file,
                            why == ENOENT || why == ENOTDIR ? "its folder isn't there"
                            : why == EACCES || why == EPERM || why == EROFS
                                ? "this program isn't allowed to write there"
                                : "Linux wouldn't write the file");
        }
        int saved = FPDF_SaveAsCopy(o.document, &w.write, FPDF_NO_INCREMENTAL);
        int closed = fclose(w.file) == 0;
        close_pdf(&o);
        if (!saved || w.failed || !closed) {
            remove(file);
            return doc_fail(problem, alloc, "\"%s\" couldn't be printed to the file \"%s\" (the disk may be full).",
                            path, file);
        }
        snprintf(said, sizeof said, "Printed \"%s\" (%d page%s) to the file \"%s\".", file_name(path), pages,
                 pages == 1 ? "" : "s", file);
        *answer = (int64_t)(intptr_t)doc_text(said, alloc);
        return 0;
    }
    close_pdf(&o);
    int job = 0;
#ifdef ALANKAR_DOC_PRINTERS
    cups_option_t *options = NULL;
    int count = cupsAddOption("print-scaling", "auto", 0, &options);
    char destination[600];
    snprintf(destination, sizeof destination, "%s", printer);
    char *instance = strchr(destination, '/');
    if (instance) *instance = 0;  /* (CUPS is given the printer; its instance's settings are its own) */
    job = cupsPrintFile2(CUPS_HTTP_DEFAULT, destination, path, file_name(path), count, options);
    cupsFreeOptions(count, options);
#endif
    if (job <= 0)
        return doc_fail(problem, alloc, "\"%s\" couldn't be printed on \"%s\" (is the printer switched on, connected "
                        "and not out of paper?).", path, printer);
    snprintf(said, sizeof said, "Sent \"%s\" (%d page%s) to the printer \"%s\".", file_name(path), pages,
             pages == 1 ? "" : "s", printer);
    *answer = (int64_t)(intptr_t)doc_text(said, alloc);
    return 0;
}
#endif
