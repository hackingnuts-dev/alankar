/* The healthcare pillar's medical scans: a DICOM series read from a folder (or one DICOM file), its contrast, the
   value at a point, distances in millimetres, and marks on it. An educational tool, not a medical device: nothing
   here is fit to diagnose anyone, and it reads only what a learning viewer needs.

   DICOM files are read when their pixels are stored uncompressed, little endian, with the value representation
   written out (1.2.840.10008.1.2.1) or not (1.2.840.10008.1.2): which is how most scanners and samples store CT
   and MR. A compressed file (JPEG, JPEG 2000, RLE, deflated) or a big-endian one is refused with a message that
   says so. Each slice has one sample a pixel (MONOCHROME1 or 2), 8 or 16 bits. Values are turned into the scan's own
   units with its rescale slope and intercept: for CT, Hounsfield units (air -1000, water 0, bone several hundred).
   Slices are put in order by where they are along the scan's axis (Image Position (Patient) on the normal of Image
   Orientation (Patient)), or by their instance numbers. Only the series with the most slices in the folder is read.

   Each sentence is one bridge call: int alk_hc_scan_...(const int64_t *values, int64_t *answer, char **problem,
   Alloc alloc). */

#define WIN32_LEAN_AND_MEAN
#ifdef _WIN32
#include <windows.h>
#define SLASH '\\'
#else
#include <dirent.h>
#include <sys/stat.h>
#define SLASH '/'
#endif

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "healthcare.h"
#include "healthcare_scan.h"

/* --- answers ------------------------------------------------------------------------------------------------ */

int64_t hc_scan_bits(double value) {
    int64_t b;
    memcpy(&b, &value, 8);
    return b;
}

double hc_scan_decimal(int64_t bits) {
    double d;
    memcpy(&d, &bits, 8);
    return d;
}

HcScan *hc_scan_of(int64_t value) { return (HcScan *)(intptr_t)((const int64_t *)(intptr_t)value)[S_PIXELS]; }

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[1200];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text(said, alloc);
    return 1;
}

static int64_t *scan_record(HcScan *s, double low, double high, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(SCAN_FIELDS * 8);
    r[S_SLICES] = s->slices;
    r[S_ROWS] = s->rows;
    r[S_COLUMNS] = s->columns;
    r[S_WIDTH] = hc_scan_bits(round(s->columns * s->spacing_x * 100) / 100);
    r[S_HEIGHT] = hc_scan_bits(round(s->rows * s->spacing_y * 100) / 100);
    r[S_DEPTH] = hc_scan_bits(round(s->slices * s->spacing_z * 100) / 100);
    r[S_MODALITY] = (int64_t)(intptr_t)text(s->modality, alloc);
    r[S_DESCRIPTION] = (int64_t)(intptr_t)text(s->description, alloc);
    r[S_LOW] = hc_scan_bits(low);
    r[S_HIGH] = hc_scan_bits(high);
    r[S_PIXELS] = (int64_t)(intptr_t)s;
    return r;
}

/* --- reading one DICOM file --------------------------------------------------------------------------------- */

typedef struct {
    char path[520];
    int64_t columns, rows, bits, is_signed, samples, instance;
    double slope, intercept, spacing_x, spacing_y, thickness, between, position[3], orientation[6];
    double centre, width;
    int has_position, has_orientation, monochrome1, has_window;
    char modality[17], description[129], series[65], syntax[65], photometric[17];
    int64_t pixels_at, pixels_length;
} Slice;

typedef struct {
    const unsigned char *data;
    int64_t size, at;
    int explicit_vr;
} Reader;

static unsigned u16(const unsigned char *p) { return p[0] | (p[1] << 8); }
static uint32_t u32(const unsigned char *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((uint32_t)p[3] << 24); }

static int long_vr(const char vr[2]) {
    static const char *LONG[] = {"OB", "OD", "OF", "OL", "OV", "OW", "SQ", "UC", "UN", "UR", "UT", "SV", "UV"};
    for (size_t i = 0; i < sizeof LONG / sizeof LONG[0]; i++)
        if (vr[0] == LONG[i][0] && vr[1] == LONG[i][1]) return 1;
    return 0;
}

/* One element's header: its tag, its value's length (0xFFFFFFFF: undefined) and where the value starts. 0 at the
   end of the file or when it doesn't add up. */
static int element(Reader *r, unsigned *group, unsigned *number, uint32_t *length, char vr[3]) {
    if (r->at + 8 > r->size) return 0;
    const unsigned char *p = r->data + r->at;
    *group = u16(p), *number = u16(p + 2);
    vr[0] = vr[1] = vr[2] = 0;
    if (*group == 0xFFFE) {  /* (an item, or the end of one or of a sequence: never with a VR) */
        *length = u32(p + 4);
        r->at += 8;
        return 1;
    }
    if (r->explicit_vr || *group == 0x0002) {
        vr[0] = (char)p[4], vr[1] = (char)p[5];
        if (long_vr(vr)) {
            if (r->at + 12 > r->size) return 0;
            *length = u32(p + 8);
            r->at += 12;
        } else {
            *length = u16(p + 6);
            r->at += 8;
        }
    } else {
        *length = u32(p + 4);
        r->at += 8;
    }
    return 1;
}

/* Past a value of undefined length: a sequence's items, to its end (FFFE,E0DD). */
static int skip_undefined(Reader *r, int depth) {
    if (depth > 16) return 0;
    unsigned group, number;
    uint32_t length;
    char vr[3];
    while (element(r, &group, &number, &length, vr)) {
        if (group == 0xFFFE && number == 0xE0DD) return 1;          /* the sequence's end */
        if (group == 0xFFFE && number == 0xE00D) return 1;          /* an item's end */
        if (group == 0xFFFE && number == 0xE000) {                  /* an item */
            if (length == 0xFFFFFFFF) {
                if (!skip_undefined(r, depth + 1)) return 0;
            } else {
                r->at += length;
            }
            continue;
        }
        if (length == 0xFFFFFFFF) {
            if (!skip_undefined(r, depth + 1)) return 0;
        } else {
            r->at += length;
        }
        if (r->at > r->size) return 0;
    }
    return 0;
}

static void value_text(const unsigned char *p, uint32_t length, char *out, size_t size) {
    size_t n = length < size - 1 ? length : size - 1;
    memcpy(out, p, n);
    out[n] = 0;
    while (n && (out[n - 1] == ' ' || out[n - 1] == 0)) out[--n] = 0;
    for (size_t i = 0; i < n; i++)
        if ((unsigned char)out[i] < 32) out[i] = ' ';
}

/* Decimal strings, separated by backslashes: up to 'most' of them. */
static int decimals(const unsigned char *p, uint32_t length, double *out, int most) {
    char t[256];
    value_text(p, length, t, sizeof t);
    int n = 0;
    for (char *c = t; *c && n < most;) {
        out[n++] = atof(c);
        char *next = strchr(c, '\\');
        if (!next) break;
        c = next + 1;
    }
    return n;
}

static const char *IMPLICIT = "1.2.840.10008.1.2", *EXPLICIT = "1.2.840.10008.1.2.1";

/* The facts of one file (0: it isn't a DICOM file; -1: it is, but can't be read, with why). */
static int read_slice(const unsigned char *data, int64_t size, Slice *s, char *why, size_t why_size) {
    memset(s, 0, sizeof *s);
    s->slope = 1, s->samples = 1, s->bits = 16;
    Reader r = {data, size, 0, 1};
    if (size >= 132 && memcmp(data + 128, "DICM", 4) == 0) r.at = 132;
    else return 0;
    unsigned group, number;
    uint32_t length;
    char vr[3];
    int meta_done = 0;
    while (element(&r, &group, &number, &length, vr)) {
        if (!meta_done && group != 0x0002) {
            meta_done = 1;
            if (strcmp(s->syntax, EXPLICIT) == 0) r.explicit_vr = 1;
            else if (strcmp(s->syntax, IMPLICIT) == 0 || !s->syntax[0]) r.explicit_vr = 0;
            else {
                const char *kind = strncmp(s->syntax, "1.2.840.10008.1.2.4.", 20) == 0 ? "compressed (JPEG or JPEG 2000)"
                                   : strcmp(s->syntax, "1.2.840.10008.1.2.5") == 0      ? "compressed (RLE)"
                                   : strcmp(s->syntax, "1.2.840.10008.1.2.1.99") == 0   ? "compressed (deflated)"
                                   : strcmp(s->syntax, "1.2.840.10008.1.2.2") == 0      ? "big endian"
                                                                                       : "in a form Alankar doesn't know";
                snprintf(why, why_size, "its pixels are stored %s (transfer syntax %s); Alankar reads uncompressed, "
                         "little-endian DICOM", kind, s->syntax);
                return -1;
            }
            if (!r.explicit_vr) {  /* (the header element was read as explicit: read it again) */
                r.at -= (vr[0] && long_vr(vr)) ? 12 : 8;
                if (!element(&r, &group, &number, &length, vr)) break;
            }
        }
        if (length == 0xFFFFFFFF) {
            if (group == 0x7FE0 && number == 0x0010) {
                snprintf(why, why_size, "its pixels are stored compressed (encapsulated); Alankar reads uncompressed "
                         "DICOM");
                return -1;
            }
            if (!skip_undefined(&r, 0)) break;
            continue;
        }
        if (r.at + length > size) break;
        const unsigned char *v = data + r.at;
        uint32_t tag = (group << 16) | number;
        switch (tag) {
            case 0x00020010: value_text(v, length, s->syntax, sizeof s->syntax); break;
            case 0x00080060: value_text(v, length, s->modality, sizeof s->modality); break;
            case 0x0008103E: value_text(v, length, s->description, sizeof s->description); break;
            case 0x00180050: decimals(v, length, &s->thickness, 1); break;
            case 0x00180088: decimals(v, length, &s->between, 1); break;
            case 0x0020000E: value_text(v, length, s->series, sizeof s->series); break;
            case 0x00200013: { double d = 0; decimals(v, length, &d, 1); s->instance = (int64_t)d; } break;
            case 0x00200032: s->has_position = decimals(v, length, s->position, 3) == 3; break;
            case 0x00200037: s->has_orientation = decimals(v, length, s->orientation, 6) == 6; break;
            case 0x00280002: if (length >= 2) s->samples = u16(v); break;
            case 0x00280004: value_text(v, length, s->photometric, sizeof s->photometric); break;
            case 0x00280010: if (length >= 2) s->rows = u16(v); break;
            case 0x00280011: if (length >= 2) s->columns = u16(v); break;
            case 0x00280030: {
                double spacing[2] = {0, 0};
                if (decimals(v, length, spacing, 2) == 2) s->spacing_y = spacing[0], s->spacing_x = spacing[1];
            } break;
            case 0x00280100: if (length >= 2) s->bits = u16(v); break;
            case 0x00280103: if (length >= 2) s->is_signed = u16(v); break;
            case 0x00281050: s->has_window = decimals(v, length, &s->centre, 1); break;
            case 0x00281051: decimals(v, length, &s->width, 1); break;
            case 0x00281052: decimals(v, length, &s->intercept, 1); break;
            case 0x00281053: decimals(v, length, &s->slope, 1); if (s->slope == 0) s->slope = 1; break;
            case 0x7FE00010: s->pixels_at = r.at, s->pixels_length = length; break;
        }
        r.at += length;
        if (tag == 0x7FE00010) break;
    }
    if (!s->pixels_at) {
        snprintf(why, why_size, "it has no pixels (it may be a report or a list of other files)");
        return -1;
    }
    if (s->samples != 1 || (strcmp(s->photometric, "MONOCHROME1") != 0 && strcmp(s->photometric, "MONOCHROME2") != 0
                            && s->photometric[0])) {
        snprintf(why, why_size, "it is a colour picture (%s); Alankar reads greyscale scans", s->photometric);
        return -1;
    }
    s->monochrome1 = strcmp(s->photometric, "MONOCHROME1") == 0;
    if (s->bits != 8 && s->bits != 16) {
        snprintf(why, why_size, "its pixels have %lld bits each; Alankar reads 8 and 16", (long long)s->bits);
        return -1;
    }
    if (s->rows < 1 || s->columns < 1 || s->pixels_length < s->rows * s->columns * (s->bits / 8)) {
        snprintf(why, why_size, "its pixels don't add up (%lld by %lld)", (long long)s->columns, (long long)s->rows);
        return -1;
    }
    if (s->spacing_x <= 0 || s->spacing_y <= 0) s->spacing_x = s->spacing_y = 1;
    return 1;
}

static unsigned char *read_all(const char *path, int64_t *size) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    _fseeki64(f, 0, SEEK_END);
    int64_t n = _ftelli64(f);
    _fseeki64(f, 0, SEEK_SET);
    unsigned char *data = (unsigned char *)malloc(n > 0 ? (size_t)n : 1);
    if (data && n > 0 && fread(data, 1, (size_t)n, f) != (size_t)n) {
        free(data);
        data = NULL;
    }
    fclose(f);
    *size = n;
    return data;
}

/* --- reading a series ---------------------------------------------------------------------------------------- */

typedef struct {
    Slice *items;
    int64_t count, capacity;
    char first_problem[700];
    int64_t files;
} Found;

/* what is at path: -1 nothing, 0 a file (its size in *size), 1 a folder */
static int what_is_at(const char *path, int64_t *size) {
#ifdef _WIN32
    WIN32_FILE_ATTRIBUTE_DATA about;
    if (!GetFileAttributesExA(path, GetFileExInfoStandard, &about)) return -1;
    if (size) *size = (int64_t)about.nFileSizeHigh << 32 | about.nFileSizeLow;
    return (about.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
#else
    struct stat about;
    if (stat(path, &about)) return -1;
    if (size) *size = (int64_t)about.st_size;
    return S_ISDIR(about.st_mode) != 0;
#endif
}

/* each name in a folder, in turn ("" when there are no more) */
typedef struct {
#ifdef _WIN32
    HANDLE h;
    WIN32_FIND_DATAA entry;
    int first;
#else
    DIR *d;
#endif
} Names;

static int names_open(Names *n, const char *folder) {
#ifdef _WIN32
    char pattern[600];
    snprintf(pattern, sizeof pattern, "%s\\*", folder);
    n->h = FindFirstFileA(pattern, &n->entry);
    n->first = 1;
    return n->h != INVALID_HANDLE_VALUE;
#else
    n->d = opendir(folder);
    return n->d != NULL;
#endif
}

static const char *names_next(Names *n) {
#ifdef _WIN32
    if (!n->first && !FindNextFileA(n->h, &n->entry)) return "";
    n->first = 0;
    return n->entry.cFileName;
#else
    struct dirent *e = readdir(n->d);
    return e ? e->d_name : "";
#endif
}

static void names_close(Names *n) {
#ifdef _WIN32
    FindClose(n->h);
#else
    closedir(n->d);
#endif
}

static void look_in(const char *folder, Found *found, int depth) {
    Names names;
    if (!names_open(&names, folder)) return;
    for (const char *name; (name = names_next(&names))[0];) {
        if (name[0] == '.') continue;
        char path[600];
        snprintf(path, sizeof path, "%s%c%s", folder, SLASH, name);
        int64_t bytes = 0;
        int kind = what_is_at(path, &bytes);
        if (kind == 1) {
            if (depth < 3) look_in(path, found, depth + 1);
            continue;
        }
        if (kind < 0 || bytes < 132) continue;
        /* the header only, at first: the pixels are read later, for the series chosen */
        FILE *f = fopen(path, "rb");
        if (!f) continue;
        unsigned char head[132];
        size_t got = fread(head, 1, 132, f);
        fclose(f);
        if (got < 132 || memcmp(head + 128, "DICM", 4) != 0) continue;
        found->files++;
        int64_t size;
        unsigned char *data = read_all(path, &size);
        if (!data) continue;
        Slice s;
        char why[600] = "";
        int ok = read_slice(data, size, &s, why, sizeof why);
        free(data);
        if (ok < 0) {
            if (!found->first_problem[0]) snprintf(found->first_problem, sizeof found->first_problem, "%s: %s", path, why);
            continue;
        }
        if (ok == 0) continue;
        snprintf(s.path, sizeof s.path, "%s", path);
        if (found->count == found->capacity) {
            found->capacity = found->capacity ? found->capacity * 2 : 64;
            found->items = (Slice *)realloc(found->items, (size_t)found->capacity * sizeof(Slice));
        }
        found->items[found->count++] = s;
    }
    names_close(&names);
}

static double where_along(const Slice *s) {
    if (!s->has_position) return (double)s->instance;
    if (!s->has_orientation) return s->position[2];
    const double *o = s->orientation;
    double normal[3] = {o[1] * o[5] - o[2] * o[4], o[2] * o[3] - o[0] * o[5], o[0] * o[4] - o[1] * o[3]};
    return normal[0] * s->position[0] + normal[1] * s->position[1] + normal[2] * s->position[2];
}

static int by_place(const void *a, const void *b) {
    const Slice *x = (const Slice *)a, *y = (const Slice *)b;
    double p = where_along(x), q = where_along(y);
    if (p != q) return p < q ? -1 : 1;
    return (x->instance > y->instance) - (x->instance < y->instance);
}

static int by_value(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

/* Contrast that suits a scan: the one it was saved with, or for CT soft tissue, or else all its values. */
static void usual_contrast(HcScan *scan, const Slice *first) {
    if (first && first->has_window && first->width > 1) {
        scan->low = first->centre - first->width / 2, scan->high = first->centre + first->width / 2;
        return;
    }
    if (strcmp(scan->modality, "CT") == 0) {
        scan->low = -160, scan->high = 240;
        return;
    }
    int64_t n = scan->slices * scan->rows * scan->columns;
    int16_t lo = 32767, hi = -32768;
    for (int64_t i = 0; i < n; i++) {
        if (scan->values[i] < lo) lo = scan->values[i];
        if (scan->values[i] > hi) hi = scan->values[i];
    }
    scan->low = lo, scan->high = hi > lo ? hi : lo + 1;
}

static void folder_of(const char *path, char *out, size_t size, int is_folder) {
    snprintf(out, size, "%s", path);
    if (is_folder) return;
    char *slash = strrchr(out, '\\'), *other = strrchr(out, '/');
    if (other > slash) slash = other;
    if (slash) *slash = 0;
    else snprintf(out, size, ".");
}

int hc_load_scan(const char *path, HcScan **made, char **problem, Alloc alloc) {
    char clean[520];
    snprintf(clean, sizeof clean, "%s", path);
    for (char *c = clean; *c; c++)
        if (*c == '/' || *c == '\\') *c = SLASH;
    size_t n = strlen(clean);
    while (n > (SLASH == '/' ? 1 : 3) && clean[n - 1] == SLASH) clean[--n] = 0;
    int kind = what_is_at(clean, NULL);
    if (kind < 0)
        return fail(problem, alloc, "There is no scan \"%s\": no such file or folder.", path);
    Found found = {0};
    int is_folder = kind == 1;
    if (is_folder) {
        look_in(clean, &found, 0);
    } else {
        int64_t size;
        unsigned char *data = read_all(clean, &size);
        Slice s;
        char why[600] = "";
        int ok = data ? read_slice(data, size, &s, why, sizeof why) : 0;
        free(data);
        if (ok == 0) return fail(problem, alloc, "\"%s\" isn't a DICOM file (it doesn't start as one: DICM at byte 128).",
                                 path);
        if (ok < 0) return fail(problem, alloc, "The scan \"%s\" can't be read: %s.", path, why);
        snprintf(s.path, sizeof s.path, "%s", clean);
        found.items = (Slice *)malloc(sizeof(Slice));
        found.items[0] = s;
        found.count = found.capacity = 1;
    }
    if (found.count == 0) {
        int failed = found.first_problem[0]
                         ? fail(problem, alloc, "The scan in \"%s\" can't be read: %s.", path, found.first_problem)
                         : fail(problem, alloc, "There is no DICOM file in \"%s\" (or the folders in it).", path);
        free(found.items);
        return failed;
    }
    /* the series with the most slices */
    int64_t best = 0, best_count = 0;
    for (int64_t i = 0; i < found.count; i++) {
        int64_t same = 0;
        for (int64_t j = 0; j < found.count; j++) same += strcmp(found.items[i].series, found.items[j].series) == 0;
        if (same > best_count) best = i, best_count = same;
    }
    char series[65];
    snprintf(series, sizeof series, "%s", found.items[best].series);
    int64_t kept = 0;
    for (int64_t i = 0; i < found.count; i++)
        if (strcmp(found.items[i].series, series) == 0) found.items[kept++] = found.items[i];
    qsort(found.items, (size_t)kept, sizeof(Slice), by_place);
    const Slice *first = &found.items[0];
    for (int64_t i = 1; i < kept; i++)
        if (found.items[i].rows != first->rows || found.items[i].columns != first->columns) {
            int failed = fail(problem, alloc, "The scan in \"%s\" has slices of different sizes (%lld by %lld, and "
                              "%lld by %lld); Alankar reads a series whose slices are all the same size.", path,
                              (long long)first->columns, (long long)first->rows, (long long)found.items[i].columns,
                              (long long)found.items[i].rows);
            free(found.items);
            return failed;
        }
    HcScan *scan = (HcScan *)calloc(1, sizeof *scan);
    scan->columns = first->columns, scan->rows = first->rows, scan->slices = kept;
    scan->spacing_x = first->spacing_x, scan->spacing_y = first->spacing_y;
    snprintf(scan->modality, sizeof scan->modality, "%s", first->modality);
    snprintf(scan->description, sizeof scan->description, "%s", first->description);
    folder_of(clean, scan->folder, sizeof scan->folder, is_folder);
    /* between slices: the median of the steps between their places, or what the files say */
    double z = 0;
    if (kept > 1) {
        double *steps = (double *)malloc((size_t)(kept - 1) * sizeof(double));
        for (int64_t i = 1; i < kept; i++) steps[i - 1] = fabs(where_along(&found.items[i]) - where_along(&found.items[i - 1]));
        qsort(steps, (size_t)(kept - 1), sizeof(double), by_value);
        z = steps[(kept - 1) / 2];
        free(steps);
        if (!first->has_position) z = 0;
    }
    scan->spacing_z = z > 0 ? z : first->between > 0 ? first->between : first->thickness > 0 ? first->thickness : 1;
    int64_t plane = scan->rows * scan->columns;
    scan->values = (int16_t *)malloc((size_t)(plane * kept) * sizeof(int16_t));
    if (!scan->values) {
        free(scan), free(found.items);
        return fail(problem, alloc, "There isn't enough memory for the scan in \"%s\" (%lld slices of %lld by %lld).",
                    path, (long long)kept, (long long)first->columns, (long long)first->rows);
    }
    for (int64_t k = 0; k < kept; k++) {
        const Slice *s = &found.items[k];
        int64_t size;
        unsigned char *data = read_all(s->path, &size);
        if (!data || s->pixels_at + plane * (s->bits / 8) > size) {
            free(data), free(scan->values), free(scan), free(found.items);
            return fail(problem, alloc, "The scan's file %s couldn't be read again.", s->path);
        }
        const unsigned char *p = data + s->pixels_at;
        int16_t *out = scan->values + k * plane;
        for (int64_t i = 0; i < plane; i++) {
            double raw;
            /* (each branch made a double on its own: in 'signed ? a : b' an unsigned b would make a negative a huge) */
            if (s->bits == 8) raw = s->is_signed ? (double)(int8_t)p[i] : (double)p[i];
            else raw = s->is_signed ? (double)(int16_t)u16(p + 2 * i) : (double)u16(p + 2 * i);
            if (s->monochrome1) raw = (s->bits == 8 ? 255 : 65535) - raw;
            double v = round(raw * s->slope + s->intercept);
            out[i] = (int16_t)(v < -32768 ? -32768 : v > 32767 ? 32767 : v);
        }
        free(data);
    }
    usual_contrast(scan, first);
    free(found.items);
    *made = scan;
    return 0;
}

int64_t *hc_scan_answer(HcScan *scan, Alloc alloc) { return scan_record(scan, scan->low, scan->high, alloc); }

/* a scan from "folder" */
__declspec(dllexport) int alk_hc_scan_load(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    HcScan *scan;
    if (hc_load_scan((const char *)(intptr_t)values[0], &scan, problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)scan_record(scan, scan->low, scan->high, alloc);
    return 0;
}

/* --- a made up scan: a test object, for learning without data ---------------------------------------------- */

/* A CT scan of a made up test object (a phantom), 256 by 256 pixels of 1 millimetre, slices 2.5 millimetres apart:
   a cylinder of water (0 HU), 200 millimetres across, in air (-1000), with four rods through it (bone 700, lung
   -800, fat -100, muscle 40) and a bead of 1,000 halfway along. A little noise makes it like a real scan. */
__declspec(dllexport) int alk_hc_scan_made_up(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int64_t slices = values[0];
    if (slices < 1 || slices > 1000)
        return fail(problem, alloc, "A made up scan has 1 to 1000 slices, not %lld.", (long long)slices);
    HcScan *scan = (HcScan *)calloc(1, sizeof *scan);
    scan->columns = scan->rows = 256, scan->slices = slices;
    scan->spacing_x = scan->spacing_y = 1, scan->spacing_z = 2.5;
    snprintf(scan->modality, sizeof scan->modality, "CT");
    snprintf(scan->description, sizeof scan->description, "made up test object");
    snprintf(scan->folder, sizeof scan->folder, ".");
    scan->values = (int16_t *)malloc((size_t)(256 * 256 * slices) * sizeof(int16_t));
    if (!scan->values) {
        free(scan);
        return fail(problem, alloc, "There isn't enough memory for that scan.");
    }
    static const struct { double x, y, r; int16_t value; } RODS[] = {
        {128 - 50, 128, 15, 700}, {128 + 50, 128, 15, -800}, {128, 128 - 50, 15, -100}, {128, 128 + 50, 15, 40}};
    uint64_t state = 88172645463325252ULL;
    for (int64_t k = 0; k < slices; k++)
        for (int y = 0; y < 256; y++)
            for (int x = 0; x < 256; x++) {
                double dx = x + 0.5 - 128, dy = y + 0.5 - 128, v = -1000;
                if (dx * dx + dy * dy <= 100 * 100) {
                    v = 0;
                    for (int r = 0; r < 4; r++) {
                        double ex = x + 0.5 - RODS[r].x, ey = y + 0.5 - RODS[r].y;
                        if (ex * ex + ey * ey <= RODS[r].r * RODS[r].r) v = RODS[r].value;
                    }
                    double bz = (k - (slices - 1) / 2.0) * 2.5;
                    if (dx * dx + dy * dy + bz * bz <= 4 * 4) v = 1000;
                }
                state ^= state >> 12, state ^= state << 25, state ^= state >> 27;
                double noise = (double)((state * 2685821657736338717ULL) >> 11) / 9007199254740992.0;
                scan->values[(k * 256 + y) * 256 + x] = (int16_t)round(v + (noise * 2 - 1) * 10);
            }
    scan->low = -160, scan->high = 240;
    *answer = (int64_t)(intptr_t)scan_record(scan, scan->low, scan->high, alloc);
    return 0;
}

/* --- contrast, values, distances and marks --------------------------------------------------------------------- */

/* scan with lung contrast (and bone, soft tissue, brain): the usual windows, as a level and a width */
__declspec(dllexport) int alk_hc_scan_contrast(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    HcScan *scan = hc_scan_of(values[0]);
    const char *name = (const char *)(intptr_t)values[1];
    static const struct { const char *name; double level, width; } PRESETS[] = {
        {"lung", -600, 1500}, {"bone", 400, 1800}, {"soft tissue", 40, 400}, {"brain", 40, 80}};
    for (size_t i = 0; i < sizeof PRESETS / sizeof PRESETS[0]; i++)
        if (strcmp(name, PRESETS[i].name) == 0) {
            *answer = (int64_t)(intptr_t)scan_record(scan, PRESETS[i].level - PRESETS[i].width / 2,
                                                     PRESETS[i].level + PRESETS[i].width / 2, alloc);
            return 0;
        }
    return fail(problem, alloc, "There is no %s contrast: there are lung, bone, soft tissue and brain.", name);
}

/* scan with contrast from minus 160 to 240 */
__declspec(dllexport) int alk_hc_scan_range(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    HcScan *scan = hc_scan_of(values[0]);
    double low = hc_scan_decimal(values[1]), high = hc_scan_decimal(values[2]);
    if (!(high > low))
        return fail(problem, alloc, "Contrast goes from a lower value to a higher one, not from %g to %g.", low, high);
    *answer = (int64_t)(intptr_t)scan_record(scan, low, high, alloc);
    return 0;
}

static int inside(HcScan *scan, double x, double y, int64_t slice, char **problem, Alloc alloc) {
    if (slice < 1 || slice > scan->slices)
        return fail(problem, alloc, "The scan has slices 1 to %lld, so there is no slice %lld.", (long long)scan->slices,
                    (long long)slice);
    if (!(x >= 1 && x <= scan->columns && y >= 1 && y <= scan->rows))
        return fail(problem, alloc, "The point %g, %g isn't on the scan, which is %lld pixels across and %lld down "
                    "(from 1, 1 at the top left).", x, y, (long long)scan->columns, (long long)scan->rows);
    return 0;
}

/* the value at 128, 128 on slice 20 of scan */
__declspec(dllexport) int alk_hc_scan_value(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    HcScan *scan = hc_scan_of(values[0]);
    double x = hc_scan_decimal(values[1]), y = hc_scan_decimal(values[2]);
    int64_t slice = values[3];
    if (inside(scan, x, y, slice, problem, alloc)) return 1;
    int64_t column = (int64_t)floor(x) - 1, row = (int64_t)floor(y) - 1;
    if (column >= scan->columns) column = scan->columns - 1;
    if (row >= scan->rows) row = scan->rows - 1;
    *answer = hc_scan_bits(scan->values[((slice - 1) * scan->rows + row) * scan->columns + column]);
    return 0;
}

/* the distance from 10, 20 to 110, 20 on scan: millimetres */
__declspec(dllexport) int alk_hc_scan_distance(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    HcScan *scan = hc_scan_of(values[0]);
    double x1 = hc_scan_decimal(values[1]), y1 = hc_scan_decimal(values[2]);
    double x2 = hc_scan_decimal(values[3]), y2 = hc_scan_decimal(values[4]);
    if (inside(scan, x1, y1, 1, problem, alloc) || inside(scan, x2, y2, 1, problem, alloc)) return 1;
    double dx = (x2 - x1) * scan->spacing_x, dy = (y2 - y1) * scan->spacing_y;
    *answer = hc_scan_bits(round(sqrt(dx * dx + dy * dy) * 100) / 100);
    return 0;
}

/* mark 120, 200 on slice 40 of scan as "a bead" */
__declspec(dllexport) int alk_hc_scan_mark(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    HcScan *scan = hc_scan_of(values[0]);
    double x = hc_scan_decimal(values[1]), y = hc_scan_decimal(values[2]);
    int64_t slice = values[3];
    const char *label = (const char *)(intptr_t)values[4];
    if (inside(scan, x, y, slice, problem, alloc)) return 1;
    if (scan->mark_count == scan->mark_capacity) {
        scan->mark_capacity = scan->mark_capacity ? scan->mark_capacity * 2 : 16;
        scan->marks = (HcScanMark *)realloc(scan->marks, (size_t)scan->mark_capacity * sizeof(HcScanMark));
    }
    HcScanMark *m = &scan->marks[scan->mark_count++];
    m->slice = slice, m->x = x, m->y = y;
    snprintf(m->label, sizeof m->label, "%s", label ? label : "");
    return 0;
}

/* the marks on scan */
__declspec(dllexport) int alk_hc_scan_marks(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    HcScan *scan = hc_scan_of(values[0]);
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = scan->mark_count ? scan->mark_count : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    for (int64_t i = 0; i < scan->mark_count; i++) {
        int64_t *r = (int64_t *)alloc(SCAN_MARK_FIELDS * 8);
        r[SM_SLICE] = scan->marks[i].slice;
        r[SM_X] = hc_scan_bits(scan->marks[i].x);
        r[SM_Y] = hc_scan_bits(scan->marks[i].y);
        r[SM_LABEL] = (int64_t)(intptr_t)text(scan->marks[i].label, alloc);
        l->items[l->length++] = (int64_t)(intptr_t)r;
    }
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

/* how a scan's pixels are shown */
__declspec(dllexport) char *alk_hc_scan_pixels_text(void *value, Alloc alloc) {
    const HcScan *s = (const HcScan *)value;
    char said[200];
    snprintf(said, sizeof said, "%lld slices of %lld by %lld pixels", (long long)s->slices, (long long)s->columns,
             (long long)s->rows);
    return text(said, alloc);
}

/* --- the About box's text -------------------------------------------------------------------------------------- */

const char *hc_scan_notice(const HcScan *scan) {
    static char notice[8192];
    char path[600], folder[520];
    snprintf(folder, sizeof folder, "%s", scan->folder);
    for (int up = 0; up < 3; up++) {
        snprintf(path, sizeof path, "%s\\NOTICE.txt", folder);
        FILE *f = fopen(path, "rb");
        if (f) {
            size_t n = fread(notice, 1, sizeof notice - 1, f);
            fclose(f);
            notice[n] = 0;
            return notice;
        }
        char *slash = strrchr(folder, '\\');
        if (!slash) break;
        *slash = 0;
    }
    return "";
}
