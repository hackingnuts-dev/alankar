// The documents and print speed test, in C++: the same work as bench/documents.alk, done the same way. The PDF
// writer is Alankar's own C (alankar/bridges/documents), so this calls the very same C functions, with the same
// values (numbers turned into text the same way), and reads text with the same PDFium, the same way. What it measures
// is what the Alankar language adds around that work. It prints each kind's time for one, in milliseconds, then what
// the work made: the report's pages, the labels' pages, and how many characters of text each has.

#include <windows.h>

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "documents.h"
#include "fpdf_text.h"
#include "fpdfview.h"

extern "C" {
int alk_doc_new(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_labels(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_add_text(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_add_heading(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_add_bullets(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_add_table(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_add_chart(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_add_picture(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_set_footer(const int64_t *, int64_t *, char **, Alloc);
int alk_doc_save(const int64_t *, int64_t *, char **, Alloc);
}

static void *allocate(int64_t size) { return malloc((size_t)size); }

static int64_t T(const char *text) { return (int64_t)(intptr_t)text; }

static char *copy(const std::string &s) {
    char *out = (char *)malloc(s.size() + 1);
    memcpy(out, s.c_str(), s.size() + 1);
    return out;
}

static List *list(const std::vector<int64_t> &items) {
    List *l = (List *)malloc(sizeof(List));
    l->length = l->capacity = (int64_t)items.size();
    l->items = (int64_t *)malloc(sizeof(int64_t) * (items.size() + 1));
    for (size_t i = 0; i < items.size(); i++) l->items[i] = items[i];
    return l;
}

static void call(int (*f)(const int64_t *, int64_t *, char **, Alloc), std::vector<int64_t> values,
                 int64_t *answer = nullptr) {
    int64_t ignored = 0;
    char *problem = nullptr;
    if (f(values.data(), answer ? answer : &ignored, &problem, allocate)) {
        fprintf(stderr, "%s\n", problem ? problem : "failed");
        exit(1);
    }
}

struct Entry {
    std::string item, quantity, price;
};

static std::vector<Entry> entries;
static std::vector<std::pair<std::string, long long>> sales = {
    {"Jan", 120}, {"Feb", 340}, {"Mar", 90}, {"Apr", 210}, {"May", 280}, {"Jun", 160}};

static void make_report() {
    int64_t report;
    call(alk_doc_new, {T(""), 0, 0, 0}, &report);
    call(alk_doc_add_heading, {report, T("Quarterly report"), 1, 0});
    call(alk_doc_add_text,
         {report, T(u8"Sales went well this quarter. बिक्री इस तिमाही अच्छी रही, धन्यवाद।"), 0, 0});
    call(alk_doc_add_picture, {report, T("logo.png"), 40, 2});
    std::vector<int64_t> names, numbers;
    for (auto &[name, number] : sales) {  // (the language's own table, turned into text as 'joined with' does)
        names.push_back(T(copy(name)));
        numbers.push_back(T(copy(std::to_string(number))));
    }
    call(alk_doc_add_chart, {report, T("bar"), T("Sales by month"), (int64_t)list(names), (int64_t)list(numbers)});
    std::vector<int64_t> rows;
    for (auto &e : entries)
        rows.push_back((int64_t)list({T(copy(e.item)), T(copy(e.quantity)), T(copy(e.price))}));
    call(alk_doc_add_table, {report, (int64_t)list({T("Item"), T("Quantity"), T("Price")}), (int64_t)list(rows)});
    call(alk_doc_set_footer, {report, T("Made by the speed test")});
    call(alk_doc_save, {report, T("report.pdf")});
}

static void make_labels() {
    int64_t labels;
    call(alk_doc_labels, {3, 7, T("")}, &labels);
    for (long long n = 1; n <= 63; n++) {
        std::string k = std::to_string(n);
        call(alk_doc_add_bullets, {labels, (int64_t)list({T(copy("Customer " + k)), T(copy(k + " Park Road")),
                                                          T(copy("Pune 4110" + k))})});
    }
    call(alk_doc_save, {labels, T("labels.pdf")});
}

// Reading, as alk_doc_pdf_text does: each page's text from PDFium, Windows' line endings made plain new lines,
// PDFium's line-end hyphen marks left out, the end trimmed, and a blank line between pages.
static std::string page_text(FPDF_DOCUMENT document, int k) {
    std::string out;
    FPDF_PAGE page = FPDF_LoadPage(document, k);
    if (!page) return out;
    FPDF_TEXTPAGE text = FPDFText_LoadPage(page);
    if (text) {
        int n = FPDFText_CountChars(text);
        std::vector<unsigned short> buffer((size_t)n + 1);
        int got = n > 0 ? FPDFText_GetText(text, 0, n, buffer.data()) : 0;
        if (got > 0 && buffer[got - 1] == 0) got--;
        int kept = 0;
        for (int i = 0; i < got; i++) {
            if (buffer[i] == '\r' && i + 1 < got && buffer[i + 1] == '\n') continue;
            if (buffer[i] == 0xFFFE || buffer[i] == 2) continue;
            buffer[kept++] = buffer[i] == '\r' ? '\n' : buffer[i];
        }
        while (kept && (buffer[kept - 1] == ' ' || buffer[kept - 1] == '\n')) kept--;
        if (kept) {
            int size = WideCharToMultiByte(CP_UTF8, 0, (const wchar_t *)buffer.data(), kept, nullptr, 0, nullptr,
                                           nullptr);
            out.resize((size_t)size);
            WideCharToMultiByte(CP_UTF8, 0, (const wchar_t *)buffer.data(), kept, out.data(), size, nullptr, nullptr);
        }
        FPDFText_ClosePage(text);
    }
    FPDF_ClosePage(page);
    return out;
}

static std::vector<unsigned char> read_file(const char *path) {
    std::vector<unsigned char> data;
    FILE *f = fopen(path, "rb");
    if (!f) return data;
    fseek(f, 0, SEEK_END);
    data.resize((size_t)ftell(f));
    fseek(f, 0, SEEK_SET);
    fread(data.data(), 1, data.size(), f);
    fclose(f);
    return data;
}

static std::vector<std::string> pages_of(const char *path) {
    std::vector<unsigned char> data = read_file(path);
    FPDF_DOCUMENT document = FPDF_LoadMemDocument64(data.data(), data.size(), nullptr);
    if (!document) {
        fprintf(stderr, "%s couldn't be read\n", path);
        exit(1);
    }
    std::vector<std::string> pages;
    for (int k = 0, n = FPDF_GetPageCount(document); k < n; k++) pages.push_back(page_text(document, k));
    FPDF_CloseDocument(document);
    return pages;
}

static std::string text_of(const char *path) {
    std::string all;
    std::vector<std::string> pages = pages_of(path);
    for (size_t k = 0; k < pages.size(); k++) {
        if (k) all += "\n\n";
        all += pages[k];
    }
    return all;
}

static size_t characters(const std::string &s) {  // (as Alankar counts them: each Unicode character once)
    size_t n = 0;
    for (unsigned char c : s) n += (c & 0xC0) != 0x80;
    return n;
}

static char price_text[32];

int main() {
    FPDF_LIBRARY_CONFIG config;
    memset(&config, 0, sizeof config);
    config.version = 2;
    FPDF_InitLibraryWithConfig(&config);
    for (long long n = 1; n <= 200; n++) {
        double price = (double)(n % 9) + 0.5;
        snprintf(price_text, sizeof price_text, "%.2f", price);
        entries.push_back({"Item number " + std::to_string(n), std::to_string(n % 13), price_text});
    }
    using clock = std::chrono::steady_clock;
    auto ms = [](clock::duration d) { return std::chrono::duration<double, std::milli>(d).count(); };

    auto start = clock::now();
    for (int i = 0; i < 20; i++) make_report();
    printf("report %.6f\n", ms(clock::now() - start) / 20);
    start = clock::now();
    for (int i = 0; i < 20; i++) make_labels();
    printf("labels %.6f\n", ms(clock::now() - start) / 20);
    std::string text;
    start = clock::now();
    for (int i = 0; i < 20; i++) text = text_of("report.pdf");
    printf("read %.6f\n", ms(clock::now() - start) / 20);

    printf("%zu\n%zu\n%zu\n%zu\n", pages_of("report.pdf").size(), pages_of("labels.pdf").size(), characters(text),
           characters(text_of("labels.pdf")));
    return 0;
}
