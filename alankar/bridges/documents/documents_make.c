/* The documents and print pillar: making PDFs. A document is a list of parts (text, headings, lists, tables, charts,
   pictures, lines and new pages, or a sheet of labels), laid out on pages when it is saved: text wrapped to the
   page's width, tables split between pages with their headings repeated, a footer and page numbers on every page.
   Written here, in C, with Windows' own fonts (documents_fonts.c) and pictures read by Windows (WIC), so making a
   PDF needs nothing installed.

   Each sentence is one bridge call: int alk_doc_...(const int64_t *values, int64_t *answer, char **problem,
   Alloc alloc). A document is held by the program as a pointer (an outside value); it lives as long as the
   program. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <wincodec.h>
#include <winspool.h>
#else  /* Linux: pictures read by gdk-pixbuf, the printers CUPS knows of (each only in a program that uses them) */
#include <errno.h>
#include <sys/stat.h>
#ifdef ALANKAR_DOC_PICTURES
#include <gdk-pixbuf/gdk-pixbuf.h>
#endif
#ifdef ALANKAR_DOC_PRINTERS
#include <cups/cups.h>
#endif
#endif

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "documents.h"


#define MM (72.0 / 25.4)
#define PROBLEM 1200

enum { PART_TEXT, PART_HEADING, PART_BULLETS, PART_TABLE, PART_CHART, PART_PICTURE, PART_PAGE, PART_LINE };
enum { LEFT, MIDDLE, RIGHT };
enum { BAR, LINE_CHART, PIE };

typedef struct {
    char *path;
    int width, height, jpeg, grey;
    double dpi;
    Bytes data, alpha;  /* (compressed, or the JPEG file itself) */
} Image;

typedef struct {
    int kind, bold, align, level;
    char *text;                  /* the text, heading, chart's title, or picture's file */
    int columns, rows, header;   /* a table's cells, row by row (the first row its headings, if header) */
    char **cells;
    int chart, count;            /* a chart's or a list's items */
    char **labels;
    double *values;
    double width;                /* a picture's width, in points (0: its own) */
    Image *image;
} Part;

typedef struct {
    double width, height;        /* the page, in points */
    char paper[40];
    int across, down;            /* a sheet of labels (0 otherwise) */
    double label_left, label_top, label_width, label_height, pitch_x, pitch_y;
    Part *parts;
    int count, capacity;
    char *footer;
} Document;

static char *copy(const char *s) {
    size_t n = strlen(s) + 1;
    char *c = (char *)malloc(n);
    memcpy(c, s, n);
    return c;
}

static Part *new_part(Document *d, int kind) {
    if (d->count == d->capacity) {
        d->capacity = d->capacity ? d->capacity * 2 : 16;
        d->parts = (Part *)realloc(d->parts, (size_t)d->capacity * sizeof(Part));
    }
    Part *p = &d->parts[d->count++];
    memset(p, 0, sizeof *p);
    p->kind = kind;
    return p;
}

static Document *document_of(int64_t value) { return (Document *)(intptr_t)value; }
static const char *text_of(int64_t value) { return (const char *)(intptr_t)value; }
static const List *list_of(int64_t value) { return (const List *)(intptr_t)value; }

/* --- papers and sheets of labels ---------------------------------------------------------------------------------- */

typedef struct { const char *name; double width, height; } Paper;  /* (millimetres) */
static const Paper PAPERS[] = {{"A4", 210, 297}, {"A5", 148, 210}, {"A3", 297, 420}, {"letter", 215.9, 279.4},
                               {"legal", 215.9, 355.6}};

static const Paper *paper_named(const char *name) {
    if (!name[0]) return &PAPERS[0];
    for (size_t i = 0; i < sizeof PAPERS / sizeof PAPERS[0]; i++)
        if (_stricmp(PAPERS[i].name, name) == 0) return &PAPERS[i];
    return NULL;
}

/* The usual sheets, laid out as their makers' templates say (left, top, label width and height, and the distance
   from one label to the next across and down, in millimetres); any other, shared out evenly. */
typedef struct { const char *paper; int across, down; double left, top, width, height, pitch_x, pitch_y; } Sheet;
static const Sheet SHEETS[] = {
    {"A4", 3, 7, 7.25, 15.15, 63.5, 38.1, 66.04, 38.1},       /* 21 to a sheet, as Avery L7160 */
    {"A4", 2, 7, 4.65, 15.15, 99.1, 38.1, 101.6, 38.1},       /* 14, as Avery L7163 */
    {"letter", 3, 10, 4.7625, 12.7, 66.675, 25.4, 69.85, 25.4},  /* 30, as Avery 5160 */
};

/* --- values made for the program ----------------------------------------------------------------------------------- */

static int answer_document(Document *d, int64_t *answer) {
    *answer = (int64_t)(intptr_t)d;
    return 0;
}

/* a new document; a new landscape document; a new document on letter paper; a new document of 100 by 150 mm */
__declspec(dllexport) int alk_doc_new(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *paper = text_of(values[0]);
    int landscape = values[1] != 0;
    int64_t width = values[2], height = values[3];
    Document *d = (Document *)calloc(1, sizeof *d);
    if (width > 0 || height > 0) {
        if (width < 20 || height < 20 || width > 5000 || height > 5000)
            return doc_fail(problem, alloc, "A page of %lld by %lld millimetres is too %s: pages are from 20 to 5000 "
                            "millimetres each way.", (long long)width, (long long)height,
                            width < 20 || height < 20 ? "small" : "big");
        d->width = (double)width * MM;
        d->height = (double)height * MM;
        snprintf(d->paper, sizeof d->paper, "%lld by %lld mm", (long long)width, (long long)height);
    } else {
        const Paper *p = paper_named(paper);
        if (!p) return doc_fail(problem, alloc, "Alankar doesn't know the paper \"%s\": it knows A4, A5, A3, letter "
                                "and legal, or give the size: 'a new document of 100 by 150 millimetres'.", paper);
        d->width = p->width * MM;
        d->height = p->height * MM;
        snprintf(d->paper, sizeof d->paper, "%s", p->name);
    }
    if (landscape && d->width < d->height) {
        double t = d->width;
        d->width = d->height, d->height = t;
        strcat(d->paper, ", landscape");
    }
    return answer_document(d, answer);
}

/* a new sheet of 3 by 7 labels (on A4 paper, unless another is named) */
__declspec(dllexport) int alk_doc_labels(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int64_t across = values[0], down = values[1];
    const Paper *p = paper_named(text_of(values[2]));
    if (!p) return doc_fail(problem, alloc, "Alankar doesn't know the paper \"%s\": it knows A4, A5, A3, letter and "
                            "legal.", text_of(values[2]));
    if (across < 1 || down < 1 || across > 10 || down > 30)
        return doc_fail(problem, alloc, "A sheet of %lld by %lld labels can't be made: from 1 to 10 across and 1 to 30 "
                        "down.", (long long)across, (long long)down);
    Document *d = (Document *)calloc(1, sizeof *d);
    d->width = p->width * MM, d->height = p->height * MM;
    d->across = (int)across, d->down = (int)down;
    snprintf(d->paper, sizeof d->paper, "%s", p->name);
    const Sheet *known = NULL;
    for (size_t i = 0; i < sizeof SHEETS / sizeof SHEETS[0]; i++)
        if (strcmp(SHEETS[i].paper, p->name) == 0 && SHEETS[i].across == across && SHEETS[i].down == down)
            known = &SHEETS[i];
    if (known) {
        d->label_left = known->left * MM, d->label_top = known->top * MM;
        d->label_width = known->width * MM, d->label_height = known->height * MM;
        d->pitch_x = known->pitch_x * MM, d->pitch_y = known->pitch_y * MM;
    } else {  /* 8 mm round the edge, 2.5 mm between labels across */
        double margin = 8 * MM, gap = 2.5 * MM;
        d->label_left = margin, d->label_top = margin;
        d->label_width = (d->width - 2 * margin - gap * (double)(across - 1)) / (double)across;
        d->label_height = (d->height - 2 * margin) / (double)down;
        d->pitch_x = d->label_width + gap, d->pitch_y = d->label_height;
    }
    return answer_document(d, answer);
}

/* (what 'show' writes for a document) */
__declspec(dllexport) char *alk_doc_document_text(void *value, Alloc alloc) {
    const Document *d = (const Document *)value;
    char said[200];
    if (d->across)
        snprintf(said, sizeof said, "a sheet of %d by %d labels (%s), with %d filled", d->across, d->down, d->paper,
                 d->count);
    else
        snprintf(said, sizeof said, "a document (%s), with %d part%s", d->paper, d->count, d->count == 1 ? "" : "s");
    return doc_text(said, alloc);
}

/* --- pictures, read by Windows (WIC) ------------------------------------------------------------------------------ */

#ifdef _WIN32
static IWICImagingFactory *imaging(void) {
    static IWICImagingFactory *factory;
    if (!factory) {
        CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
        if (FAILED(CoCreateInstance(&CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER, &IID_IWICImagingFactory,
                                    (void **)&factory)))
            factory = NULL;
    }
    return factory;
}

static int orientation_of(IWICBitmapFrameDecode *frame) {  /* (a phone's photo says which way up it is) */
    IWICMetadataQueryReader *reader = NULL;
    int orientation = 1;
    if (SUCCEEDED(IWICBitmapFrameDecode_GetMetadataQueryReader(frame, &reader))) {
        PROPVARIANT value;
        PropVariantInit(&value);
        if (SUCCEEDED(IWICMetadataQueryReader_GetMetadataByName(reader, L"/app1/ifd/{ushort=274}", &value)) &&
            value.vt == VT_UI2)
            orientation = value.uiVal;
        PropVariantClear(&value);
        IWICMetadataQueryReader_Release(reader);
    }
    return orientation >= 1 && orientation <= 8 ? orientation : 1;
}

static Image *read_picture(const char *path, char *problem, size_t room) {
    IWICImagingFactory *factory = imaging();
    if (!factory) {
        snprintf(problem, room, "Windows can't read pictures on this computer (WIC isn't working).");
        return NULL;
    }
    wchar_t *wide = doc_wide(path);
    if (GetFileAttributesW(wide) == INVALID_FILE_ATTRIBUTES) {
        free(wide);
        snprintf(problem, room, "The picture \"%s\" isn't there.", path);
        return NULL;
    }
    IWICBitmapDecoder *decoder = NULL;
    IWICBitmapFrameDecode *frame = NULL;
    HRESULT ok = IWICImagingFactory_CreateDecoderFromFilename(factory, wide, NULL, GENERIC_READ,
                                                              WICDecodeMetadataCacheOnDemand, &decoder);
    free(wide);
    if (FAILED(ok) || FAILED(IWICBitmapDecoder_GetFrame(decoder, 0, &frame))) {
        if (decoder) IWICBitmapDecoder_Release(decoder);
        snprintf(problem, room, "\"%s\" isn't a picture Windows can read (PNG, JPEG, BMP, GIF and TIFF are).", path);
        return NULL;
    }
    Image *im = (Image *)calloc(1, sizeof *im);
    im->path = copy(path);
    GUID container, format;
    IWICBitmapDecoder_GetContainerFormat(decoder, &container);
    IWICBitmapFrameDecode_GetPixelFormat(frame, &format);
    double dx = 96, dy = 96;
    IWICBitmapFrameDecode_GetResolution(frame, &dx, &dy);
    im->dpi = dx >= 50 && dx <= 1200 ? dx : 96;
    int orientation = orientation_of(frame);
    UINT w = 0, h = 0;
    IWICBitmapFrameDecode_GetSize(frame, &w, &h);
    int jpeg = IsEqualGUID(&container, &GUID_ContainerFormatJpeg) && orientation == 1 &&
               (IsEqualGUID(&format, &GUID_WICPixelFormat24bppBGR) || IsEqualGUID(&format, &GUID_WICPixelFormat8bppGray));
    if (jpeg) {  /* a JPEG goes in as it is: smaller, and no quality lost */
        unsigned char *data;
        size_t size;
        if (doc_read_file(path, &data, &size) == 0) {
            im->jpeg = 1;
            im->grey = IsEqualGUID(&format, &GUID_WICPixelFormat8bppGray);
            im->width = (int)w, im->height = (int)h;
            bytes_add(&im->data, data, size);
            free(data);
            IWICBitmapFrameDecode_Release(frame);
            IWICBitmapDecoder_Release(decoder);
            return im;
        }
    }
    IWICBitmapSource *source = (IWICBitmapSource *)frame;
    IWICBitmapFlipRotator *turned = NULL;
    static const WICBitmapTransformOptions TURNS[9] = {
        WICBitmapTransformRotate0, WICBitmapTransformRotate0, WICBitmapTransformFlipHorizontal,
        WICBitmapTransformRotate180, WICBitmapTransformFlipVertical,
        (WICBitmapTransformOptions)(WICBitmapTransformRotate90 | WICBitmapTransformFlipHorizontal),
        WICBitmapTransformRotate90,
        (WICBitmapTransformOptions)(WICBitmapTransformRotate270 | WICBitmapTransformFlipHorizontal),
        WICBitmapTransformRotate270};
    if (orientation != 1 && SUCCEEDED(IWICImagingFactory_CreateBitmapFlipRotator(factory, &turned)) &&
        SUCCEEDED(IWICBitmapFlipRotator_Initialize(turned, source, TURNS[orientation])))
        source = (IWICBitmapSource *)turned;
    IWICFormatConverter *converter = NULL;
    unsigned char *rgba = NULL;
    if (SUCCEEDED(IWICImagingFactory_CreateFormatConverter(factory, &converter)) &&
        SUCCEEDED(IWICFormatConverter_Initialize(converter, source, &GUID_WICPixelFormat32bppRGBA,
                                                 WICBitmapDitherTypeNone, NULL, 0, WICBitmapPaletteTypeCustom)) &&
        SUCCEEDED(IWICFormatConverter_GetSize(converter, &w, &h)) && w && h && (uint64_t)w * h <= 200000000) {
        rgba = (unsigned char *)malloc((size_t)w * h * 4);
        if (rgba && FAILED(IWICFormatConverter_CopyPixels(converter, NULL, w * 4, w * h * 4, rgba))) {
            free(rgba);
            rgba = NULL;
        }
    }
    if (converter) IWICFormatConverter_Release(converter);
    if (turned) IWICBitmapFlipRotator_Release(turned);
    IWICBitmapFrameDecode_Release(frame);
    IWICBitmapDecoder_Release(decoder);
    if (!rgba) {
        free(im->path);
        free(im);
        snprintf(problem, room, "The picture \"%s\" couldn't be read (it may be damaged, or too big).", path);
        return NULL;
    }
    im->width = (int)w, im->height = (int)h;
    size_t pixels = (size_t)w * h;
    unsigned char *rgb = (unsigned char *)malloc(pixels * 3), *alpha = (unsigned char *)malloc(pixels);
    int see_through = 0;
    for (size_t i = 0; i < pixels; i++) {
        memcpy(rgb + 3 * i, rgba + 4 * i, 3);
        alpha[i] = rgba[4 * i + 3];
        see_through |= alpha[i] != 255;
    }
    doc_deflate(rgb, pixels * 3, &im->data);
    if (see_through) doc_deflate(alpha, pixels, &im->alpha);
    free(rgb);
    free(alpha);
    free(rgba);
    return im;
}
#else

/* --- pictures on Linux, read by gdk-pixbuf (which comes with GTK) -------------------------------------------------
   What WIC tells on Windows is read from the file itself here: whether a JPEG is grey or in colour, which way up a
   phone's photo is (its EXIF orientation), and the picture's resolution (a PNG's pHYs, a JPEG's JFIF density). */

static unsigned be16(const unsigned char *p) { return (unsigned)p[0] << 8 | p[1]; }

/* A JPEG's colour components (from its frame header), its EXIF orientation and its resolution, if it says. */
static void jpeg_facts(const unsigned char *d, size_t n, int *components, int *orientation, double *dpi) {
    *components = 0, *orientation = 1;
    size_t at = 2;
    while (at + 4 <= n && d[at] == 0xFF) {
        unsigned marker = d[at + 1], length = be16(d + at + 2);
        if (marker == 0xD8 || (marker >= 0xD0 && marker <= 0xD7)) { at += 2; continue; }
        if (marker == 0xDA || marker == 0xD9 || length < 2 || at + 2 + length > n) break;
        const unsigned char *seg = d + at + 4;
        size_t len = length - 2;
        if (marker == 0xE0 && len >= 12 && memcmp(seg, "JFIF\0", 5) == 0) {  /* (units: 1 dots an inch, 2 a cm) */
            unsigned density = be16(seg + 8);
            if (seg[7] == 1 && density) *dpi = density;
            else if (seg[7] == 2 && density) *dpi = density * 2.54;
        } else if (marker == 0xE1 && len >= 14 && memcmp(seg, "Exif\0\0", 6) == 0) {
            const unsigned char *t = seg + 6;
            size_t tn = len - 6;
            int little = t[0] == 'I';
#define U16(p) (little ? (unsigned)(p)[0] | (unsigned)(p)[1] << 8 : be16(p))
#define U32(p) (little ? (uint32_t)(p)[0] | (uint32_t)(p)[1] << 8 | (uint32_t)(p)[2] << 16 | (uint32_t)(p)[3] << 24 \
                       : (uint32_t)(p)[0] << 24 | (uint32_t)(p)[1] << 16 | (uint32_t)(p)[2] << 8 | (p)[3])
            uint32_t ifd = U32(t + 4);
            if (ifd + 2 <= tn) {
                unsigned count = U16(t + ifd);
                for (unsigned k = 0; k < count && ifd + 2 + 12 * (k + 1) <= tn; k++) {
                    const unsigned char *e = t + ifd + 2 + 12 * k;
                    if (U16(e) == 274) *orientation = (int)U16(e + 8);
                }
            }
#undef U16
#undef U32
        } else if ((marker >= 0xC0 && marker <= 0xCF) && marker != 0xC4 && marker != 0xC8 && marker != 0xCC &&
                   len >= 6) {
            *components = seg[5];
        }
        at += 2 + length;
    }
}

static double png_dpi(const unsigned char *d, size_t n) {
    size_t at = 8;
    while (at + 12 <= n) {
        uint32_t length = (uint32_t)d[at] << 24 | (uint32_t)d[at + 1] << 16 | (uint32_t)d[at + 2] << 8 | d[at + 3];
        if (memcmp(d + at + 4, "pHYs", 4) == 0 && length >= 9 && at + 8 + 9 <= n) {
            const unsigned char *p = d + at + 8;
            uint32_t x = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
            return p[8] == 1 ? x * 0.0254 : 96;
        }
        if (memcmp(d + at + 4, "IDAT", 4) == 0) break;
        at += 12 + (size_t)length;
    }
    return 96;
}

static Image *read_picture(const char *path, char *problem, size_t room) {
    struct stat about;
    if (stat(path, &about) != 0) {
        snprintf(problem, room, "The picture \"%s\" isn't there.", path);
        return NULL;
    }
#ifndef ALANKAR_DOC_PICTURES
    snprintf(problem, room, "\"%s\" couldn't be read: this program was built without pictures.", path);
    return NULL;
#else
    unsigned char *file = NULL;
    size_t size = 0;
    if (doc_read_file(path, &file, &size) != 0) {
        snprintf(problem, room, "The picture \"%s\" couldn't be read.", path);
        return NULL;
    }
    int jpeg = size > 3 && file[0] == 0xFF && file[1] == 0xD8 && file[2] == 0xFF, components = 0, orientation = 1;
    double dpi = 96;
    if (jpeg) jpeg_facts(file, size, &components, &orientation, &dpi);
    else if (size > 8 && memcmp(file, "\x89PNG", 4) == 0) dpi = png_dpi(file, size);
    GError *error = NULL;
    GdkPixbuf *read = gdk_pixbuf_new_from_file(path, &error);
    if (!read) {
        if (error) g_error_free(error);
        free(file);
        snprintf(problem, room, "\"%s\" isn't a picture this computer can read (PNG, JPEG, BMP, GIF and TIFF are).",
                 path);
        return NULL;
    }
    Image *im = (Image *)calloc(1, sizeof *im);
    im->path = copy(path);
    im->dpi = dpi >= 50 && dpi <= 1200 ? dpi : 96;
    if (jpeg && orientation == 1 && (components == 1 || components == 3)) {  /* a JPEG goes in as it is */
        im->jpeg = 1;
        im->grey = components == 1;
        im->width = gdk_pixbuf_get_width(read), im->height = gdk_pixbuf_get_height(read);
        bytes_add(&im->data, file, size);
        free(file);
        g_object_unref(read);
        return im;
    }
    free(file);
    GdkPixbuf *turned = gdk_pixbuf_apply_embedded_orientation(read);  /* (a phone's photo, the right way up) */
    g_object_unref(read);
    int w = turned ? gdk_pixbuf_get_width(turned) : 0, h = turned ? gdk_pixbuf_get_height(turned) : 0;
    if (!turned || w <= 0 || h <= 0 || (uint64_t)w * (uint64_t)h > 200000000 ||
        gdk_pixbuf_get_bits_per_sample(turned) != 8 || gdk_pixbuf_get_n_channels(turned) < 3) {
        if (turned) g_object_unref(turned);
        free(im->path);
        free(im);
        snprintf(problem, room, "The picture \"%s\" couldn't be read (it may be damaged, or too big).", path);
        return NULL;
    }
    im->width = w, im->height = h;
    const unsigned char *pixels = gdk_pixbuf_read_pixels(turned);
    int stride = gdk_pixbuf_get_rowstride(turned), channels = gdk_pixbuf_get_n_channels(turned);
    int has_alpha = gdk_pixbuf_get_has_alpha(turned);
    size_t count = (size_t)w * h;
    unsigned char *rgb = (unsigned char *)malloc(count * 3), *alpha = (unsigned char *)malloc(count);
    int see_through = 0;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            const unsigned char *p = pixels + (size_t)y * stride + (size_t)x * channels;
            size_t i = (size_t)y * w + x;
            memcpy(rgb + 3 * i, p, 3);
            alpha[i] = has_alpha ? p[3] : 255;
            see_through |= alpha[i] != 255;
        }
    g_object_unref(turned);
    doc_deflate(rgb, count * 3, &im->data);
    if (see_through) doc_deflate(alpha, count, &im->alpha);
    free(rgb);
    free(alpha);
    return im;
#endif
}
#endif

/* --- adding parts ------------------------------------------------------------------------------------------------- */

static int for_labels(Document *d, const char *what, char **problem, Alloc alloc) {
    if (!d->across) return 0;
    return doc_fail(problem, alloc, "A sheet of labels takes text: each 'add' fills the next label (a list of text "
                    "fills one, a line for each item), so %s can't go on one.", what);
}

/* add "..." to report; add the text ... on the right to report; add the bold text ... to report */
__declspec(dllexport) int alk_doc_add_text(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer, (void)problem, (void)alloc;
    Part *p = new_part(document_of(values[0]), PART_TEXT);
    p->text = copy(text_of(values[1]));
    p->bold = values[2] != 0;
    p->align = (int)values[3];
    return 0;
}

/* add the heading "..." to report (level 1), add the subheading "..." (level 2) */
__declspec(dllexport) int alk_doc_add_heading(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    if (for_labels(d, "a heading", problem, alloc)) return 1;
    Part *p = new_part(d, PART_HEADING);
    p->text = copy(text_of(values[1]));
    p->level = values[2] == 2 ? 2 : 1;
    p->bold = 1;
    p->align = (int)values[3];
    return 0;
}

/* add names to report: a list, one item a line, each after a bullet */
__declspec(dllexport) int alk_doc_add_bullets(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    const List *items = list_of(values[1]);
    if (d->across) {  /* on a sheet of labels: one label, a line for each item (an address) */
        size_t size = 1;
        for (int64_t i = 0; i < items->length; i++) size += strlen(text_of(items->items[i])) + 1;
        Part *p = new_part(d, PART_TEXT);
        p->text = (char *)calloc(size, 1);
        for (int64_t i = 0; i < items->length; i++) {
            if (i) strcat(p->text, "\n");
            strcat(p->text, text_of(items->items[i]));
        }
        return 0;
    }
    (void)problem, (void)alloc;
    Part *p = new_part(d, PART_BULLETS);
    p->count = (int)items->length;
    p->labels = (char **)malloc(((size_t)p->count + 1) * sizeof(char *));
    for (int i = 0; i < p->count; i++) p->labels[i] = copy(text_of(items->items[i]));
    return 0;
}

/* add items to report (a list of records: a table, a column for each field), add the table of rows to report */
__declspec(dllexport) int alk_doc_add_table(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    if (for_labels(d, "a table", problem, alloc)) return 1;
    const List *headings = list_of(values[1]), *rows = list_of(values[2]);
    int columns = (int)headings->length;
    for (int64_t r = 0; r < rows->length; r++) {
        const List *row = list_of(rows->items[r]);
        if (row->length > columns) columns = (int)row->length;
    }
    if (columns == 0) return 0;  /* (an empty table: nothing to show) */
    if (columns > 40) return doc_fail(problem, alloc, "A table of %d columns is too wide for a page: 40 at most.",
                                      columns);
    Part *p = new_part(d, PART_TABLE);
    p->columns = columns;
    p->header = headings->length > 0;
    p->rows = (int)rows->length + p->header;
    p->cells = (char **)calloc((size_t)p->rows * (size_t)columns, sizeof(char *));
    for (int c = 0; c < columns; c++)
        p->cells[c] = copy(p->header && c < headings->length ? text_of(headings->items[c]) : "");
    for (int64_t r = 0; r < rows->length; r++) {
        const List *row = list_of(rows->items[r]);
        for (int c = 0; c < columns; c++)
            p->cells[(r + p->header) * columns + c] = copy(c < row->length ? text_of(row->items[c]) : "");
    }
    return 0;
}

static int number_in(const char *text, double *value) {
    char clean[128];
    size_t n = 0;
    for (const char *c = text; *c && n < sizeof clean - 1; c++)
        if (*c != ',' && *c != ' ') clean[n++] = *c;
    clean[n] = 0;
    char *end;
    *value = strtod(clean, &end);
    return n > 0 && *end == 0 && isfinite(*value);
}

/* add the bar chart of sales to report (or the line chart, the pie chart), titled "..." */
__declspec(dllexport) int alk_doc_add_chart(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    if (for_labels(d, "a chart", problem, alloc)) return 1;
    const char *kind = text_of(values[1]);
    const List *labels = list_of(values[3]), *numbers = list_of(values[4]);
    if (numbers->length == 0)
        return doc_fail(problem, alloc, "The %s chart has nothing to show: its list or table is empty.", kind);
    if (numbers->length > 500)
        return doc_fail(problem, alloc, "A chart of %lld values is too crowded to read: 500 at most.",
                        (long long)numbers->length);
    double *found = (double *)malloc((size_t)numbers->length * sizeof(double)), total = 0;
    for (int64_t i = 0; i < numbers->length; i++) {
        if (!number_in(text_of(numbers->items[i]), &found[i])) {
            free(found);
            return doc_fail(problem, alloc, "A chart shows numbers, but \"%s\" isn't one.", text_of(numbers->items[i]));
        }
        if (strcmp(kind, "pie") == 0 && found[i] < 0) {
            free(found);
            return doc_fail(problem, alloc, "A pie chart's slices can't be less than 0, but one is %s.",
                            text_of(numbers->items[i]));
        }
        total += found[i];
    }
    if (strcmp(kind, "pie") == 0 && total <= 0) {
        free(found);
        return doc_fail(problem, alloc, "A pie chart needs some numbers more than 0: these are all 0.");
    }
    Part *p = new_part(d, PART_CHART);
    p->chart = strcmp(kind, "line") == 0 ? LINE_CHART : strcmp(kind, "pie") == 0 ? PIE : BAR;
    p->text = copy(text_of(values[2]));
    p->count = (int)numbers->length;
    p->values = found;
    p->labels = (char **)malloc((size_t)p->count * sizeof(char *));
    for (int i = 0; i < p->count; i++) {
        char number[32];
        snprintf(number, sizeof number, "%d", i + 1);
        const char *named = i < labels->length ? text_of(labels->items[i]) : "";
        p->labels[i] = copy(named[0] ? named : number);
    }
    return 0;
}

/* add the picture "logo.png" to report; add the picture "logo.png" 40 millimetres wide to report */
__declspec(dllexport) int alk_doc_add_picture(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    if (for_labels(d, "a picture", problem, alloc)) return 1;
    if (values[2] < 0 || values[2] > 2000)
        return doc_fail(problem, alloc, "A picture %lld millimetres wide can't go in a document.",
                        (long long)values[2]);
    char why[PROBLEM];
    Image *im = read_picture(text_of(values[1]), why, sizeof why);
    if (!im) return doc_fail(problem, alloc, "%s", why);
    Part *p = new_part(d, PART_PICTURE);
    p->text = copy(text_of(values[1]));
    p->image = im;
    p->width = (double)values[2] * MM;
    p->align = (int)values[3];
    return 0;
}

__declspec(dllexport) int alk_doc_add_page(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    (void)problem, (void)alloc;
    new_part(document_of(values[0]), PART_PAGE);  /* (on a sheet of labels: the next label starts a new sheet) */
    return 0;
}

__declspec(dllexport) int alk_doc_add_line(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    if (for_labels(d, "a line across", problem, alloc)) return 1;
    new_part(d, PART_LINE);
    return 0;
}

/* add the footer "..." to report: at the foot of every page (the last one given) */
__declspec(dllexport) int alk_doc_set_footer(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    if (for_labels(d, "a footer", problem, alloc)) return 1;
    free(d->footer);
    d->footer = copy(text_of(values[1]));
    return 0;
}

/* --- laying out ----------------------------------------------------------------------------------------------------- */

enum { OP_TEXT, OP_LINE, OP_FILL, OP_PATH, OP_IMAGE };

typedef struct {
    int type, filled, closed, count;
    double x, y, x2, y2, size, width;
    unsigned colour, stroke;
    const Shaped *word;
    const Image *image;
    double *points;
} Op;

typedef struct { Op *ops; int count, capacity; } Page;

typedef struct {
    Document *d;
    Page *pages;
    int count, capacity, current;  /* (current: the page being drawn on) */
    double y, left, right, top, bottom;
    char problem[PROBLEM];
    int failed;
} Layout;

typedef struct { const Shaped *word; double x; } Placed;
typedef struct { Placed *words; int count, capacity; double width; int hindi; } TextLine;
typedef struct { TextLine *lines; int count, capacity; double size, height, leading; } Wrapped;

static const unsigned INK = 0x1A1A1A, GREY = 0x666666, RULE = 0xBBBBBB;
static const unsigned PALETTE[10] = {0x4E79A7, 0xF28E2B, 0xE15759, 0x76B7B2, 0x59A14F,
                                     0xEDC948, 0xB07AA1, 0xFF9DA7, 0x9C755F, 0xBAB0AC};

static void new_page(Layout *L) {
    if (L->count == L->capacity) {
        L->capacity = L->capacity ? L->capacity * 2 : 8;
        L->pages = (Page *)realloc(L->pages, (size_t)L->capacity * sizeof(Page));
    }
    memset(&L->pages[L->count++], 0, sizeof(Page));
    L->current = L->count - 1;
    L->y = L->top;
}

static Op *add_op(Layout *L, int type) {
    Page *page = &L->pages[L->current];
    if (page->count == page->capacity) {
        page->capacity = page->capacity ? page->capacity * 2 : 64;
        page->ops = (Op *)realloc(page->ops, (size_t)page->capacity * sizeof(Op));
    }
    Op *op = &page->ops[page->count++];
    memset(op, 0, sizeof *op);
    op->type = type;
    return op;
}

static void room_for(Layout *L, double height) {  /* a new page if this won't fit on the rest of this one */
    if (L->y + height > L->bottom && L->y > L->top + 0.01) new_page(L);
}

static void line_op(Layout *L, double x, double y, double x2, double y2, double width, unsigned colour) {
    Op *op = add_op(L, OP_LINE);
    op->x = x, op->y = y, op->x2 = x2, op->y2 = y2, op->width = width, op->stroke = colour;
}

static void fill_op(Layout *L, double x, double y, double w, double h, unsigned colour) {
    Op *op = add_op(L, OP_FILL);
    op->x = x, op->y = y, op->x2 = w, op->y2 = h, op->colour = colour;
}

static void line_add(TextLine *line, const Shaped *word, double x) {
    if (line->count == line->capacity) {
        line->capacity = line->capacity ? line->capacity * 2 : 16;
        line->words = (Placed *)realloc(line->words, (size_t)line->capacity * sizeof(Placed));
    }
    line->words[line->count].word = word;
    line->words[line->count++].x = x;
}

static TextLine *next_line(Wrapped *w) {
    if (w->count == w->capacity) {
        w->capacity = w->capacity ? w->capacity * 2 : 8;
        w->lines = (TextLine *)realloc(w->lines, (size_t)w->capacity * sizeof(TextLine));
    }
    TextLine *line = &w->lines[w->count++];
    memset(line, 0, sizeof *line);
    return line;
}

static void free_wrapped(Wrapped *w) {
    for (int i = 0; i < w->count; i++) free(w->lines[i].words);
    free(w->lines);
    memset(w, 0, sizeof *w);
}

static double width_of(const Shaped *s, double size) {
    return (double)s->width * size / (double)doc_units(s->font);
}

/* The text in lines no wider than width (words longer than a line are broken between letters, if split). */
static int wrap_text(Layout *L, const char *text, int bold, double size, double width, int split, Wrapped *out) {
    memset(out, 0, sizeof *out);
    out->size = size;
    wchar_t *wide = doc_wide(text);
    int n = (int)wcslen(wide);
    TextLine *line = next_line(out);
    double x = 0;
    int last_font = bold ? FONT_BOLD : FONT_TEXT;
    for (int i = 0; i <= n;) {
        if (i == n) break;
        if (wide[i] == L'\n') {
            line = next_line(out);
            x = 0;
            i++;
            continue;
        }
        if (wide[i] == L' ' || wide[i] == L'\t' || wide[i] == L'\r') {
            i++;
            continue;
        }
        int j = i;
        while (j < n && wide[j] != L' ' && wide[j] != L'\n' && wide[j] != L'\t' && wide[j] != L'\r') j++;
        int font = doc_font_for(wide + i, j - i, bold);
        const Shaped *s = doc_shape(font, wide + i, j - i, L->problem, sizeof L->problem);
        if (!s) {
            free(wide);
            L->failed = 1;
            return 1;
        }
        double w = width_of(s, size);
        double space = line->count ? (double)doc_space_width(last_font) * size / (double)doc_units(last_font) : 0;
        if (line->count && x + space + w > width) {
            line = next_line(out);
            x = 0, space = 0;
        }
        if (split && w > width && !s->complex && j - i > 1) {  /* a word too long for a line: as much as fits, then more */
            int k = i + 1;
            const Shaped *piece = doc_shape(font, wide + i, 1, L->problem, sizeof L->problem);
            while (k < j) {
                const Shaped *longer = doc_shape(font, wide + i, k + 1 - i, L->problem, sizeof L->problem);
                if (!longer || width_of(longer, size) > width - x - space) break;
                piece = longer, k++;
            }
            if (!piece) {
                free(wide);
                L->failed = 1;
                return 1;
            }
            line_add(line, piece, x + space);
            line->width = x + space + width_of(piece, size);
            line->hindi |= font >= FONT_HINDI;
            line = next_line(out);
            x = 0;
            i = k;
            last_font = font;
            continue;
        }
        line_add(line, s, x + space);
        x += space + w;
        line->width = x;
        line->hindi |= font >= FONT_HINDI;
        last_font = font;
        i = j;
    }
    free(wide);
    int hindi = 0;
    for (int k = 0; k < out->count; k++) hindi |= out->lines[k].hindi;
    out->leading = size * (hindi ? 1.5 : 1.25);
    out->height = out->leading * out->count;
    return 0;
}

static int wrap(Layout *L, const char *text, int bold, double size, double width, Wrapped *out) {
    return wrap_text(L, text, bold, size, width, 1, out);
}

/* The lines drawn with their first line's top at y, in [x, x + width], aligned. */
static void draw_lines(Layout *L, const Wrapped *w, int from, int to, double x, double y, double width, int align,
                       unsigned colour) {
    for (int k = from; k < to; k++) {
        const TextLine *line = &w->lines[k];
        double shift = align == RIGHT ? width - line->width : align == MIDDLE ? (width - line->width) / 2 : 0;
        double baseline = y + (k - from) * w->leading + w->size * (line->hindi ? 1.1 : 0.95);
        for (int i = 0; i < line->count; i++) {
            Op *op = add_op(L, OP_TEXT);
            op->word = line->words[i].word;
            op->x = x + shift + line->words[i].x;
            op->y = baseline;
            op->size = w->size;
            op->colour = colour;
        }
    }
}

/* text that may run over pages: a page's worth at a time */
static int flow_text(Layout *L, const char *text, int bold, double size, int align, double x, double width,
                     unsigned colour, double after) {
    Wrapped w;
    if (wrap(L, text, bold, size, width, &w)) return 1;
    int k = 0;
    while (k < w.count) {
        room_for(L, w.leading);
        int fits = (int)((L->bottom - L->y) / w.leading);
        if (fits < 1) fits = 1;
        int to = k + fits < w.count ? k + fits : w.count;
        draw_lines(L, &w, k, to, x, L->y, width, align, colour);
        L->y += (to - k) * w.leading;
        k = to;
        if (k < w.count) new_page(L);
    }
    L->y += after;
    free_wrapped(&w);
    return 0;
}

static double text_width(Layout *L, const char *text, int bold, double size) {
    Wrapped w;
    if (wrap(L, text, bold, size, 1e9, &w)) return 0;
    double widest = 0;
    for (int k = 0; k < w.count; k++)
        if (w.lines[k].width > widest) widest = w.lines[k].width;
    free_wrapped(&w);
    return widest;
}

static double longest_word(Layout *L, const char *text, int bold, double size) {
    Wrapped w;
    if (wrap_text(L, text, bold, size, 1e-3, 0, &w)) return 0;  /* (every word on a line of its own, whole) */
    double widest = 0;
    for (int k = 0; k < w.count; k++)
        if (w.lines[k].width > widest) widest = w.lines[k].width;
    free_wrapped(&w);
    return widest;
}

/* --- tables --------------------------------------------------------------------------------------------------- */

static int looks_numeric(const char *text) {
    int digits = 0;
    for (const unsigned char *c = (const unsigned char *)text; *c; c++) {
        if (*c >= '0' && *c <= '9') digits++;
        else if (!strchr("+-.,% $()", *c) && *c < 0x80) return 0;
        else if (*c >= 0x80 && !(c[0] == 0xE2 && c[1] == 0x82) && !(c[0] == 0xC2 && c[1] == 0xA3) &&
                 !(c[0] == 0xC2 && c[1] == 0xA5) && !((c[0] & 0xC0) == 0x80))
            return 0;  /* (only currency signs: rupee, euro, pound, yen) */
    }
    return digits > 0;
}

static int lay_table(Layout *L, const Part *p) {
    const double size = 10, pad_x = 5, pad_y = 3.5, width = L->right - L->left;
    int columns = p->columns;
    Wrapped *cells = NULL;
    double *least = (double *)calloc((size_t)columns, sizeof(double));
    double *most = (double *)calloc((size_t)columns, sizeof(double));
    double *widths = (double *)calloc((size_t)columns, sizeof(double));
    int *right = (int *)calloc((size_t)columns, sizeof(int));
    for (int c = 0; c < columns; c++) {
        int numbers = 0, others = 0;
        for (int r = 0; r < p->rows; r++) {
            const char *cell = p->cells[r * columns + c];
            int bold = p->header && r == 0;
            double whole = text_width(L, cell, bold, size), word = longest_word(L, cell, bold, size);
            if (L->failed) goto done;
            if (whole + 2 * pad_x > most[c]) most[c] = whole + 2 * pad_x;
            if (word + 2 * pad_x > least[c]) least[c] = word + 2 * pad_x;
            if (!(p->header && r == 0) && cell[0]) {
                if (looks_numeric(cell)) numbers++;
                else others++;
            }
        }
        right[c] = numbers > 0 && others == 0;
    }
    double sum_least = 0, sum_most = 0;
    for (int c = 0; c < columns; c++) sum_least += least[c], sum_most += most[c];
    for (int c = 0; c < columns; c++) {
        if (sum_most <= width) widths[c] = most[c] * width / sum_most;  /* (the table across the page) */
        else if (sum_least <= width)
            widths[c] = least[c] + (most[c] - least[c]) * (width - sum_least) / (sum_most - sum_least);
        else widths[c] = least[c] * width / sum_least;
    }
    cells = (Wrapped *)calloc((size_t)columns, sizeof(Wrapped));
    for (int r = 0; r < p->rows; r++) {
        int heading = p->header && r == 0;
        double tallest = 0;
        for (int c = 0; c < columns; c++) {
            if (wrap(L, p->cells[r * columns + c], heading, size, widths[c] - 2 * pad_x, &cells[c])) goto done;
            if (cells[c].height > tallest) tallest = cells[c].height;
        }
        double height = tallest + 2 * pad_y;
        int first_on_page = 0;
        if (L->y + height > L->bottom && L->y > L->top + 0.01) {
            new_page(L);
            first_on_page = 1;
        }
        if (first_on_page && p->header && r > 0) {  /* the headings again, at the top of the new page */
            Wrapped top[64];
            int shown = columns < 64 ? columns : 64;
            double tall = 0;
            for (int c = 0; c < shown; c++) {
                wrap(L, p->cells[c], 1, size, widths[c] - 2 * pad_x, &top[c]);
                if (top[c].height > tall) tall = top[c].height;
            }
            fill_op(L, L->left, L->y, width, tall + 2 * pad_y, 0xE9EDF2);
            double x = L->left;
            for (int c = 0; c < shown; c++) {
                draw_lines(L, &top[c], 0, top[c].count, x + pad_x, L->y + pad_y, widths[c] - 2 * pad_x,
                           right[c] ? RIGHT : LEFT, INK);
                x += widths[c];
                free_wrapped(&top[c]);
            }
            L->y += tall + 2 * pad_y;
            line_op(L, L->left, L->y, L->right, L->y, 0.75, 0x888888);
        }
        if (heading) fill_op(L, L->left, L->y, width, height, 0xE9EDF2);
        double x = L->left;
        for (int c = 0; c < columns; c++) {
            draw_lines(L, &cells[c], 0, cells[c].count, x + pad_x, L->y + pad_y, widths[c] - 2 * pad_x,
                       right[c] ? RIGHT : LEFT, INK);
            x += widths[c];
            free_wrapped(&cells[c]);
        }
        L->y += height;
        line_op(L, L->left, L->y, L->right, L->y, heading ? 0.75 : 0.5, heading ? 0x888888 : 0xD5D5D5);
    }
    L->y += 10;
done:
    free(cells);
    free(least);
    free(most);
    free(widths);
    free(right);
    return L->failed;
}

/* --- charts ----------------------------------------------------------------------------------------------------- */

static double nice_step(double range, int wanted) {
    double rough = range / wanted, power = pow(10, floor(log10(rough))), f = rough / power;
    return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * power;
}

static void number_text(double v, double step, char *out, size_t room) {
    int places = step >= 1 ? 0 : (int)ceil(-log10(step) - 1e-9);
    if (places > 6) places = 6;
    if (fabs(v) < step * 1e-9) v = 0;
    snprintf(out, room, "%.*f", places, v);
}

static void value_text(double v, char *out, size_t room) {
    if (fabs(v - round(v)) < 1e-9 && fabs(v) < 1e15) snprintf(out, room, "%.0f", v);
    else snprintf(out, room, "%.2f", v);
}

/* a short piece of text at (x, baseline y), aligned around x; NULL if the font can't be used */
static double label(Layout *L, const char *text, double size, double x, double y, int align, unsigned colour,
                    int bold) {
    Wrapped w;
    if (wrap(L, text, bold, size, 1e9, &w)) return 0;
    double width = w.count ? w.lines[0].width : 0;
    double left = align == RIGHT ? x - width : align == MIDDLE ? x - width / 2 : x;
    if (w.count) {
        const TextLine *line = &w.lines[0];
        for (int i = 0; i < line->count; i++) {
            Op *op = add_op(L, OP_TEXT);
            op->word = line->words[i].word;
            op->x = left + line->words[i].x;
            op->y = y;
            op->size = size;
            op->colour = colour;
        }
    }
    free_wrapped(&w);
    return width;
}

static void path_op(Layout *L, double *points, int count, int closed, int filled, unsigned colour, unsigned stroke,
                    double width) {
    Op *op = add_op(L, OP_PATH);
    op->points = (double *)malloc((size_t)count * 2 * sizeof(double));
    memcpy(op->points, points, (size_t)count * 2 * sizeof(double));
    op->count = count, op->closed = closed, op->filled = filled;
    op->colour = colour, op->stroke = stroke, op->width = width;
}

static void dot(Layout *L, double x, double y, double r, unsigned colour) {
    double points[2 * 24];
    for (int i = 0; i < 24; i++) {
        points[2 * i] = x + r * cos(i * 3.14159265358979 / 12);
        points[2 * i + 1] = y + r * sin(i * 3.14159265358979 / 12);
    }
    path_op(L, points, 24, 1, 1, colour, 0xFFFFFF, 0.75);
}

static int lay_chart(Layout *L, const Part *p) {
    double width = L->right - L->left, height = 200, title = p->text[0] ? 22 : 0;
    room_for(L, height + title + 8);
    double top = L->y;
    if (title) label(L, p->text, 12, L->left + width / 2, top + 13, MIDDLE, INK, 1);
    double y0 = top + title;
    int n = p->count;
    if (p->chart == PIE) {
        double total = 0;
        for (int i = 0; i < n; i++) total += p->values[i];
        double r = (height - 16) / 2, cx = L->left + r + 20, cy = y0 + height / 2, angle = -90;
        for (int i = 0; i < n; i++) {
            double sweep = p->values[i] / total * 360;
            if (sweep <= 0) continue;
            int steps = (int)ceil(sweep / 2) + 1;
            double *points = (double *)malloc((size_t)(steps + 2) * 2 * sizeof(double));
            int k = 0;
            if (sweep < 359.99) points[k++] = cx, points[k++] = cy;
            for (int s = 0; s <= steps - 1; s++) {
                double a = (angle + sweep * s / (steps - 1)) * 3.14159265358979 / 180;
                points[k++] = cx + r * cos(a), points[k++] = cy + r * sin(a);
            }
            path_op(L, points, k / 2, 1, 1, PALETTE[i % 10], 0xFFFFFF, 1);
            free(points);
            angle += sweep;
        }
        double size = 9, row = 14;
        if (n * row > height) row = height / n, size = row * 0.65;
        double ly = cy - n * row / 2, lx = cx + r + 30;
        for (int i = 0; i < n; i++) {
            fill_op(L, lx, ly + i * row + (row - size) / 2, size, size, PALETTE[i % 10]);
            char said[600], part[40];
            snprintf(part, sizeof part, "%.0f%%", p->values[i] / total * 100);
            snprintf(said, sizeof said, "%s  %s", p->labels[i], part);
            label(L, said, size, lx + size + 6, ly + i * row + (row + size) / 2 - 1, LEFT, INK, 0);
        }
        L->y = y0 + height + 12;
        return L->failed;
    }
    double low = 0, high = 0;
    for (int i = 0; i < n; i++) {
        if (p->values[i] < low) low = p->values[i];
        if (p->values[i] > high) high = p->values[i];
    }
    if (high == low) high = low + 1;
    double step = nice_step(high - low, 5);
    double from = floor(low / step) * step, to = ceil(high / step) * step;
    char text[64];
    double gutter = 0;
    for (double t = from; t <= to + step / 2; t += step) {
        number_text(t, step, text, sizeof text);
        double w = text_width(L, text, 0, 8);
        if (w > gutter) gutter = w;
    }
    double plot_left = L->left + gutter + 8, plot_right = L->right - 4, plot_top = y0 + 6,
           plot_bottom = y0 + height - 18;
    double slot = (plot_right - plot_left) / n;
#define AT(v) (plot_bottom - ((v) - from) / (to - from) * (plot_bottom - plot_top))
    for (double t = from; t <= to + step / 2; t += step) {
        double y = AT(t);
        line_op(L, plot_left, y, plot_right, y, 0.5, fabs(t) < step * 1e-9 ? 0x888888 : 0xE3E3E3);
        number_text(t, step, text, sizeof text);
        label(L, text, 8, plot_left - 5, y + 2.8, RIGHT, GREY, 0);
    }
    line_op(L, plot_left, plot_top, plot_left, plot_bottom, 0.75, 0x888888);
    double size = 8, widest = 0;
    for (int i = 0; i < n; i++) {
        double w = text_width(L, p->labels[i], 0, size);
        if (w > widest) widest = w;
    }
    while (widest * size / 8 > slot * 0.95 && size > 5.5) size -= 0.5;
    widest = widest * size / 8;
    int every = widest > slot * 0.95 ? (int)ceil(widest / (slot * 0.95)) : 1;
    for (int i = 0; i < n; i += every)
        label(L, p->labels[i], size, plot_left + slot * (i + 0.5), plot_bottom + 11, MIDDLE, GREY, 0);
    if (p->chart == BAR) {
        double zero = AT(0 < from ? from : 0 > to ? to : 0);
        for (int i = 0; i < n; i++) {
            double x = plot_left + slot * i + slot * 0.2, y = AT(p->values[i]);
            fill_op(L, x, y < zero ? y : zero, slot * 0.6, fabs(zero - y), PALETTE[0]);
            value_text(p->values[i], text, sizeof text);
            if (n <= 24 && text_width(L, text, 0, 7.5) < slot * 0.95)
                label(L, text, 7.5, x + slot * 0.3, p->values[i] >= 0 ? y - 3 : y + 9, MIDDLE, INK, 0);
        }
    } else {
        double *points = (double *)malloc((size_t)n * 2 * sizeof(double));
        for (int i = 0; i < n; i++) points[2 * i] = plot_left + slot * (i + 0.5), points[2 * i + 1] = AT(p->values[i]);
        path_op(L, points, n, 0, 0, 0, PALETTE[0], 1.75);
        if (n <= 60)
            for (int i = 0; i < n; i++) dot(L, points[2 * i], points[2 * i + 1], 2.4, PALETTE[0]);
        free(points);
    }
#undef AT
    L->y = y0 + height + 12;
    return L->failed;
}

/* --- the whole document ------------------------------------------------------------------------------------------- */

static int lay_labels(Layout *L, const Document *d) {
    int at = 0, per_sheet = d->across * d->down;
    for (int i = 0; i < d->count; i++) {
        const Part *p = &d->parts[i];
        if (p->kind == PART_PAGE) {
            if (at % per_sheet) at += per_sheet - at % per_sheet;
            continue;
        }
        if (at && at % per_sheet == 0) new_page(L);
        int cell = at % per_sheet;
        double x = d->label_left + (cell % d->across) * d->pitch_x, y = d->label_top + (cell / d->across) * d->pitch_y;
        double pad = 3 * MM, inner_w = d->label_width - 2 * pad, inner_h = d->label_height - 2 * 1.5 * MM;
        Wrapped w;
        double size = 10;
        for (;;) {
            if (wrap(L, p->text, p->bold, size, inner_w, &w)) return 1;
            if (w.height <= inner_h || size <= 6) break;
            free_wrapped(&w);
            size -= 0.5;
        }
        int lines = w.count;
        while (lines > 1 && lines * w.leading > inner_h) lines--;
        double top = y + (d->label_height - lines * w.leading) / 2;
        draw_lines(L, &w, 0, lines, x + pad, top, inner_w, p->align, INK);
        free_wrapped(&w);
        at++;
    }
    return 0;
}

static int lay_out(Layout *L, Document *d) {
    memset(L, 0, sizeof *L);
    L->d = d;
    L->left = 18 * MM, L->right = d->width - 18 * MM, L->top = 18 * MM;
    L->bottom = d->height - 20 * MM;  /* (room for the footer and page numbers) */
    if (L->right - L->left < 40) L->left = 5 * MM, L->right = d->width - 5 * MM, L->top = 5 * MM,
                                 L->bottom = d->height - 5 * MM;
    new_page(L);
    if (d->across) return lay_labels(L, d);
    for (int i = 0; i < d->count && !L->failed; i++) {
        const Part *p = &d->parts[i];
        switch (p->kind) {
        case PART_TEXT:
            flow_text(L, p->text, p->bold, 11, p->align, L->left, L->right - L->left, INK, 6);
            break;
        case PART_HEADING: {
            double size = p->level == 1 ? 20 : 14;
            if (L->y > L->top + 0.01) L->y += p->level == 1 ? 8 : 6;
            room_for(L, size * 3.5);  /* (a heading isn't left alone at the foot of a page) */
            flow_text(L, p->text, 1, size, p->align, L->left, L->right - L->left, INK, p->level == 1 ? 8 : 4);
            break;
        }
        case PART_BULLETS:
            for (int k = 0; k < p->count && !L->failed; k++) {
                room_for(L, 14);
                label(L, "\xE2\x80\xA2", 11, L->left + 4, L->y + 10.45, LEFT, INK, 0);  /* (a bullet) */
                flow_text(L, p->labels[k], 0, 11, LEFT, L->left + 16, L->right - L->left - 16, INK, 2);
            }
            L->y += 4;
            break;
        case PART_TABLE:
            lay_table(L, p);
            break;
        case PART_CHART:
            lay_chart(L, p);
            break;
        case PART_PICTURE: {
            const Image *im = p->image;
            double width = p->width > 0 ? p->width : im->width * 72.0 / im->dpi;
            double most_w = L->right - L->left, most_h = L->bottom - L->top;
            if (width > most_w) width = most_w;
            double height = width * im->height / im->width;
            if (height > most_h) height = most_h, width = height * im->width / im->height;
            room_for(L, height);
            Op *op = add_op(L, OP_IMAGE);
            op->image = im;
            op->x = p->align == RIGHT ? L->right - width : p->align == MIDDLE ? L->left + (most_w - width) / 2
                                                                               : L->left;
            op->y = L->y, op->x2 = width, op->y2 = height;
            L->y += height + 8;
            break;
        }
        case PART_PAGE:
            if (L->pages[L->count - 1].count || L->y > L->top + 0.01) new_page(L);
            break;
        case PART_LINE:
            room_for(L, 12);
            L->y += 4;
            line_op(L, L->left, L->y, L->right, L->y, 0.75, RULE);
            L->y += 8;
            break;
        }
    }
    if (L->failed) return 1;
    int pages = L->count;  /* the footer and page numbers, now that the pages are known */
    for (int k = 0; k < pages && !L->failed; k++) {
        L->current = k;
        double y = d->height - 10 * MM, width = (L->right - L->left) * (pages > 1 ? 0.75 : 1);
        if (d->footer && d->footer[0]) {
            Wrapped w;
            if (wrap(L, d->footer, 0, 8.5, width, &w)) return 1;
            int lines = w.count < 3 ? w.count : 3;
            draw_lines(L, &w, 0, lines, L->left, y - w.leading * lines + 2, width, pages > 1 ? LEFT : MIDDLE, GREY);
            free_wrapped(&w);
        }
        if (pages > 1) {
            char said[64];
            snprintf(said, sizeof said, "Page %d of %d", k + 1, pages);
            label(L, said, 8.5, L->right, y - 1, RIGHT, GREY, 0);
        }
    }
    return L->failed;
}

static void free_layout(Layout *L) {
    for (int k = 0; k < L->count; k++) {
        for (int i = 0; i < L->pages[k].count; i++) free(L->pages[k].ops[i].points);
        free(L->pages[k].ops);
    }
    free(L->pages);
}

/* --- writing the PDF ---------------------------------------------------------------------------------------------- */

typedef struct {
    Bytes out;
    size_t *offsets;
    int objects;
} Pdf;

static void begin_object(Pdf *pdf, int number) {
    pdf->offsets[number] = pdf->out.length;
    bytes_printf(&pdf->out, "%d 0 obj\n", number);
}

static void stream_object(Pdf *pdf, int number, const char *dictionary, const Bytes *data) {
    begin_object(pdf, number);
    bytes_printf(&pdf->out, "<< %s /Length %zu >>\nstream\n", dictionary, data->length);
    bytes_add(&pdf->out, data->data, data->length);
    bytes_printf(&pdf->out, "\nendstream\nendobj\n");
}

static void compressed_object(Pdf *pdf, int number, const char *dictionary, const Bytes *data) {
    Bytes packed = {0};
    doc_deflate(data->data, data->length, &packed);
    char with[600];
    snprintf(with, sizeof with, "%s%s/Filter /FlateDecode", dictionary, dictionary[0] ? " " : "");
    stream_object(pdf, number, with, &packed);
    bytes_free(&packed);
}

static void colour(Bytes *b, unsigned rgb, const char *op) {
    bytes_printf(b, "%.3f %.3f %.3f %s\n", ((rgb >> 16) & 255) / 255.0, ((rgb >> 8) & 255) / 255.0,
                 (rgb & 255) / 255.0, op);
}

static void utf16_hex(Bytes *b, const wchar_t *text, int length) {
#ifdef _WIN32
    for (int i = 0; i < length; i++) bytes_printf(b, "%04X", (unsigned)text[i]);
#else  /* (a wchar_t is a whole character on Linux: one past U+FFFF is written as UTF-16's two halves) */
    for (int i = 0; i < length; i++) {
        unsigned c = (unsigned)text[i];
        if (c > 0xFFFF) bytes_printf(b, "%04X%04X", 0xD800 + ((c - 0x10000) >> 10), 0xDC00 + ((c - 0x10000) & 0x3FF));
        else bytes_printf(b, "%04X", c);
    }
#endif
}

typedef struct { const Image *image; int number; } Placed_image;

static int write_pdf(Layout *L, const char *path, char *problem, size_t room) {
    Document *d = L->d;
    unsigned char *used[FONTS] = {0};
    const Image **images = NULL;
    int image_count = 0;
    Bytes *contents = (Bytes *)calloc((size_t)L->count, sizeof(Bytes));
    for (int k = 0; k < L->count; k++) {
        Bytes *b = &contents[k];
        const Page *page = &L->pages[k];
        for (int i = 0; i < page->count; i++) {
            const Op *op = &page->ops[i];
            double H = d->height;
            switch (op->type) {
            case OP_TEXT: {
                const Shaped *s = op->word;
                int f = s->font;
                if (!used[f]) used[f] = (unsigned char *)calloc((size_t)doc_glyph_count(f), 1);
                for (int g = 0; g < s->count; g++)
                    if (s->glyphs[g] < doc_glyph_count(f)) used[f][s->glyphs[g]] = 1;
                double scale = op->size / doc_units(f);
                bytes_printf(b, "BT\n/F%d %.2f Tf\n", f, op->size);
                colour(b, op->colour, "rg");
                if (s->complex) {  /* (what the joined letters say, for copying and searching) */
                    bytes_printf(b, "/Span << /ActualText <FEFF");
                    utf16_hex(b, s->text, s->length);
                    bytes_printf(b, "> >> BDC\n");
                }
                if (!s->offsets) {
                    bytes_printf(b, "1 0 0 1 %.2f %.2f Tm <", op->x, H - op->y);
                    for (int g = 0; g < s->count; g++) bytes_printf(b, "%04X", s->glyphs[g]);
                    bytes_printf(b, "> Tj\n");
                } else {
                    double pen = 0;
                    for (int g = 0; g < s->count; g++) {
                        bytes_printf(b, "1 0 0 1 %.2f %.2f Tm <%04X> Tj\n", op->x + (pen + s->dx[g]) * scale,
                                     H - op->y + s->dy[g] * scale, s->glyphs[g]);
                        pen += s->advances[g];
                    }
                }
                if (s->complex) bytes_printf(b, "EMC\n");
                bytes_printf(b, "ET\n");
                break;
            }
            case OP_LINE:
                colour(b, op->stroke, "RG");
                bytes_printf(b, "%.2f w %.2f %.2f m %.2f %.2f l S\n", op->width, op->x, H - op->y, op->x2, H - op->y2);
                break;
            case OP_FILL:
                colour(b, op->colour, "rg");
                bytes_printf(b, "%.2f %.2f %.2f %.2f re f\n", op->x, H - op->y - op->y2, op->x2, op->y2);
                break;
            case OP_PATH:
                if (op->filled) colour(b, op->colour, "rg");
                if (op->width > 0) colour(b, op->stroke, "RG");
                bytes_printf(b, "%.2f w 1 J 1 j\n", op->width);
                for (int p = 0; p < op->count; p++)
                    bytes_printf(b, "%.2f %.2f %s\n", op->points[2 * p], H - op->points[2 * p + 1], p ? "l" : "m");
                bytes_printf(b, "%s%s\n", op->closed ? "h " : "",
                             op->filled ? (op->width > 0 ? "B" : "f") : "S");
                break;
            case OP_IMAGE: {
                int n = 0;
                while (n < image_count && images[n] != op->image) n++;
                if (n == image_count) {
                    images = (const Image **)realloc((void *)images, (size_t)(image_count + 1) * sizeof(Image *));
                    images[image_count++] = op->image;
                }
                bytes_printf(b, "q %.2f 0 0 %.2f %.2f %.2f cm /Im%d Do Q\n", op->x2, op->y2, op->x,
                             H - op->y - op->y2, n);
                break;
            }
            }
        }
    }
    /* object numbers: 1 the catalogue, 2 the pages, 3 the information, 4 the resources; then each page and its
       content, then five for each font (Type0, CIDFont, descriptor, the font itself, ToUnicode), then each picture
       (and its see-through mask) */
    int next = 5;
    int first_page = next;
    next += 2 * L->count;
    int font_at[FONTS];
    for (int f = 0; f < FONTS; f++) font_at[f] = used[f] ? (next += 5) - 5 : 0;
    int *image_at = (int *)calloc((size_t)image_count + 1, sizeof(int));
    for (int n = 0; n < image_count; n++) {
        image_at[n] = next;
        next += images[n]->alpha.length ? 2 : 1;
    }
    Pdf pdf = {{0}, (size_t *)calloc((size_t)next, sizeof(size_t)), next};
    bytes_printf(&pdf.out, "%%PDF-1.7\n%%\xE2\xE3\xCF\xD3\n");
    begin_object(&pdf, 1);
    bytes_printf(&pdf.out, "<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
    begin_object(&pdf, 2);
    bytes_printf(&pdf.out, "<< /Type /Pages /Count %d /Kids [", L->count);
    for (int k = 0; k < L->count; k++) bytes_printf(&pdf.out, " %d 0 R", first_page + 2 * k);
    bytes_printf(&pdf.out, " ] >>\nendobj\n");
    begin_object(&pdf, 3);
    time_t now = time(NULL);
    struct tm when;
    gmtime_s(&when, &now);
    bytes_printf(&pdf.out, "<< /Producer (Alankar) /CreationDate (D:%04d%02d%02d%02d%02d%02dZ) >>\nendobj\n",
                 when.tm_year + 1900, when.tm_mon + 1, when.tm_mday, when.tm_hour, when.tm_min, when.tm_sec);
    begin_object(&pdf, 4);
    bytes_printf(&pdf.out, "<< /Font <<");
    for (int f = 0; f < FONTS; f++)
        if (used[f]) bytes_printf(&pdf.out, " /F%d %d 0 R", f, font_at[f]);
    bytes_printf(&pdf.out, " >> /XObject <<");
    for (int n = 0; n < image_count; n++) bytes_printf(&pdf.out, " /Im%d %d 0 R", n, image_at[n]);
    bytes_printf(&pdf.out, " >> >>\nendobj\n");
    for (int k = 0; k < L->count; k++) {
        begin_object(&pdf, first_page + 2 * k);
        bytes_printf(&pdf.out, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources 4 0 R "
                     "/Contents %d 0 R >>\nendobj\n", d->width, d->height, first_page + 2 * k + 1);
        compressed_object(&pdf, first_page + 2 * k + 1, "", &contents[k]);
    }
    int failed = 0;
    for (int f = 0; f < FONTS && !failed; f++) {
        if (!used[f]) continue;
        int n = font_at[f];
        unsigned h = 2166136261u;  /* (the subset's six letters, from which glyphs it keeps) */
        for (int g = 0; g < doc_glyph_count(f); g++)
            if (used[f][g]) h = (h ^ (unsigned)g) * 16777619u;
        char tag[7];
        for (int i = 0; i < 6; i++, h /= 26) tag[i] = (char)('A' + h % 26);
        tag[6] = 0;
        double scale = 1000.0 / doc_units(f);
        begin_object(&pdf, n);
        bytes_printf(&pdf.out, "<< /Type /Font /Subtype /Type0 /BaseFont /%s+%s /Encoding /Identity-H "
                     "/DescendantFonts [%d 0 R] /ToUnicode %d 0 R >>\nendobj\n", tag, doc_font_name(f), n + 1, n + 4);
        begin_object(&pdf, n + 1);
        bytes_printf(&pdf.out, "<< /Type /Font /Subtype /CIDFontType2 /BaseFont /%s+%s /CIDSystemInfo << /Registry "
                     "(Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor %d 0 R /CIDToGIDMap /Identity "
                     "/DW 0 /W [", tag, doc_font_name(f), n + 2);
        for (int g = 0; g < doc_glyph_count(f); g++)
            if (used[f][g]) bytes_printf(&pdf.out, " %d [%.0f]", g, doc_advance(f, g) * scale);
        bytes_printf(&pdf.out, " ] >>\nendobj\n");
        int box[4], cap;
        doc_font_box(f, box, &cap);
        begin_object(&pdf, n + 2);
        bytes_printf(&pdf.out, "<< /Type /FontDescriptor /FontName /%s+%s /Flags 32 /FontBBox [%.0f %.0f %.0f %.0f] "
                     "/ItalicAngle 0 /Ascent %.0f /Descent %.0f /CapHeight %.0f /StemV %d /FontFile2 %d 0 R >>\n"
                     "endobj\n", tag, doc_font_name(f), box[0] * scale, box[1] * scale, box[2] * scale,
                     box[3] * scale, doc_ascent(f) * scale, -doc_descent(f) * scale, cap * scale,
                     f == FONT_BOLD || f == FONT_HINDI_BOLD ? 140 : 80, n + 3);
        Bytes font = {0};
        if (doc_subset(f, used[f], &font, problem, room)) {
            failed = 1;
            break;
        }
        char dictionary[64];
        snprintf(dictionary, sizeof dictionary, "/Length1 %zu", font.length);
        compressed_object(&pdf, n + 3, dictionary, &font);
        bytes_free(&font);
        Bytes map = {0};
        bytes_printf(&map, "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CIDSystemInfo << "
                     "/Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n/CMapName /Adobe-Identity-UCS def\n"
                     "/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n");
        int pending = 0;
        Bytes block = {0};
        for (int g = 0; g <= doc_glyph_count(f); g++) {
            const wchar_t *said = g < doc_glyph_count(f) && used[f][g] ? doc_glyph_text(f, g) : NULL;
            if (said) {
                bytes_printf(&block, "<%04X> <", g);
                utf16_hex(&block, said, (int)wcslen(said));
                bytes_printf(&block, ">\n");
                pending++;
            }
            if (pending == 100 || (g == doc_glyph_count(f) && pending)) {
                bytes_printf(&map, "%d beginbfchar\n", pending);
                bytes_add(&map, block.data, block.length);
                bytes_printf(&map, "endbfchar\n");
                block.length = 0;
                pending = 0;
            }
        }
        bytes_free(&block);
        bytes_printf(&map, "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n");
        compressed_object(&pdf, n + 4, "", &map);
        bytes_free(&map);
    }
    for (int i = 0; i < image_count && !failed; i++) {
        const Image *im = images[i];
        char dictionary[400];
        if (im->alpha.length) {
            snprintf(dictionary, sizeof dictionary, "/Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace "
                     "/DeviceGray /BitsPerComponent 8 /Filter /FlateDecode", im->width, im->height);
            stream_object(&pdf, image_at[i] + 1, dictionary, &im->alpha);
        }
        char mask[40] = "";
        if (im->alpha.length) snprintf(mask, sizeof mask, " /SMask %d 0 R", image_at[i] + 1);
        snprintf(dictionary, sizeof dictionary, "/Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s "
                 "/BitsPerComponent 8 /Filter %s%s", im->width, im->height, im->grey ? "/DeviceGray" : "/DeviceRGB",
                 im->jpeg ? "/DCTDecode" : "/FlateDecode", mask);
        stream_object(&pdf, image_at[i], dictionary, &im->data);
    }
    if (!failed) {
        size_t xref = pdf.out.length;
        bytes_printf(&pdf.out, "xref\n0 %d\n0000000000 65535 f \n", next);
        for (int n = 1; n < next; n++) bytes_printf(&pdf.out, "%010zu 00000 n \n", pdf.offsets[n]);
        bytes_printf(&pdf.out, "trailer\n<< /Size %d /Root 1 0 R /Info 3 0 R >>\nstartxref\n%zu\n%%%%EOF\n", next,
                     xref);
#ifndef _WIN32
        FILE *file = fopen(path, "wb");
        if (!file) {
            int why = errno;
            snprintf(problem, room, "The PDF couldn't be saved as \"%s\": %s.", path,
                     why == ENOENT || why == ENOTDIR ? "its folder isn't there (make it first: 'make the folder ...')"
                     : why == EACCES || why == EPERM || why == EROFS ? "this program isn't allowed to write there"
                     : why == EISDIR ? "there is a folder of that name"
                                     : "Linux wouldn't write the file");
            failed = 1;
        } else {
            size_t wrote = fwrite(pdf.out.data, 1, pdf.out.length, file);
            if (fclose(file) != 0 || wrote != pdf.out.length) {
                snprintf(problem, room, "The PDF couldn't be saved as \"%s\": the disk may be full.", path);
                failed = 1;
            }
        }
    }
#else
        wchar_t *wide = doc_wide(path);
        HANDLE file = CreateFileW(wide, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        free(wide);
        if (file == INVALID_HANDLE_VALUE) {
            DWORD why = GetLastError();
            snprintf(problem, room, "The PDF couldn't be saved as \"%s\": %s.", path,
                     why == ERROR_PATH_NOT_FOUND ? "its folder isn't there (make it first: 'make the folder ...')"
                     : why == ERROR_SHARING_VIOLATION || why == ERROR_LOCK_VIOLATION
                         ? "the file is open in another program (close it there, then try again)"
                     : why == ERROR_ACCESS_DENIED ? "this program isn't allowed to write there"
                                                  : "Windows wouldn't write the file");
            failed = 1;
        } else {
            DWORD wrote = 0;
            if (!WriteFile(file, pdf.out.data, (DWORD)pdf.out.length, &wrote, NULL) || wrote != pdf.out.length) {
                snprintf(problem, room, "The PDF couldn't be saved as \"%s\": the disk may be full.", path);
                failed = 1;
            }
            CloseHandle(file);
        }
    }
#endif
    for (int k = 0; k < L->count; k++) bytes_free(&contents[k]);
    free(contents);
    for (int f = 0; f < FONTS; f++) free(used[f]);
    free((void *)images);
    free(image_at);
    free(pdf.offsets);
    bytes_free(&pdf.out);
    return failed;
}

static int ends_with(const char *s, const char *end) {
    size_t n = strlen(s), m = strlen(end);
    return n >= m && _stricmp(s + n - m, end) == 0;
}

/* save report to "report.pdf" */
__declspec(dllexport) int alk_doc_save(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Document *d = document_of(values[0]);
    const char *path = text_of(values[1]);
    if (!ends_with(path, ".pdf"))
        return doc_fail(problem, alloc, "A document is saved as a PDF, so its file's name ends with .pdf, but \"%s\" "
                        "doesn't.", path);
    Layout L;
    if (lay_out(&L, d)) {
        int r = doc_fail(problem, alloc, "%s", L.problem);
        free_layout(&L);
        return r;
    }
    char why[PROBLEM] = "";
    int failed = write_pdf(&L, path, why, sizeof why);
    free_layout(&L);
    if (failed) return doc_fail(problem, alloc, "%s", why);
    return 0;
}

/* --- printers ------------------------------------------------------------------------------------------------------ */

#ifndef _WIN32
/* On Linux: the printers CUPS knows of (none, and no default, if CUPS isn't running), in a program built with them.
   A printer's instance (CUPS' saved settings for it) is named as lp names it: printer/instance. */
__declspec(dllexport) int alk_doc_printers(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
#ifdef ALANKAR_DOC_PRINTERS
    cups_dest_t *dests = NULL;
    int count = cupsGetDests2(CUPS_HTTP_DEFAULT, &dests);
    List *list = doc_list(count > 0 ? count : 0, alloc);
    for (int i = 0; i < count; i++) {
        char name[600];
        snprintf(name, sizeof name, "%s%s%s", dests[i].name, dests[i].instance ? "/" : "",
                 dests[i].instance ? dests[i].instance : "");
        list->items[i] = (int64_t)(intptr_t)doc_text(name, alloc);
    }
    cupsFreeDests(count, dests);
#else
    List *list = doc_list(0, alloc);
#endif
    *answer = (int64_t)(intptr_t)list;
    return 0;
}

__declspec(dllexport) int alk_doc_default_printer(const int64_t *values, int64_t *answer, char **problem,
                                                  Alloc alloc) {
    (void)values, (void)problem;
    char name[600] = "";
#ifdef ALANKAR_DOC_PRINTERS
    cups_dest_t *found = cupsGetNamedDest(CUPS_HTTP_DEFAULT, NULL, NULL);
    if (found) {
        snprintf(name, sizeof name, "%s%s%s", found->name, found->instance ? "/" : "",
                 found->instance ? found->instance : "");
        cupsFreeDests(1, found);
    }
#endif
    *answer = (int64_t)(intptr_t)doc_text(name, alloc);
    return 0;
}
#else
/* the printers on this computer: each one's name, as Windows shows it */
__declspec(dllexport) int alk_doc_printers(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    DWORD needed = 0, count = 0;
    EnumPrintersW(PRINTER_ENUM_LOCAL | PRINTER_ENUM_CONNECTIONS, NULL, 4, NULL, 0, &needed, &count);
    PRINTER_INFO_4W *info = needed ? (PRINTER_INFO_4W *)malloc(needed) : NULL;
    if (!info || !EnumPrintersW(PRINTER_ENUM_LOCAL | PRINTER_ENUM_CONNECTIONS, NULL, 4, (LPBYTE)info, needed,
                                &needed, &count))
        count = 0;
    List *list = doc_list((int64_t)count, alloc);
    for (DWORD i = 0; i < count; i++) {
        char *name = doc_utf8(info[i].pPrinterName, -1);
        list->items[i] = (int64_t)(intptr_t)doc_text(name, alloc);
        free(name);
    }
    free(info);
    *answer = (int64_t)(intptr_t)list;
    return 0;
}

/* the default printer ("" if there is none) */
__declspec(dllexport) int alk_doc_default_printer(const int64_t *values, int64_t *answer, char **problem,
                                                  Alloc alloc) {
    (void)values, (void)problem;
    wchar_t name[512];
    DWORD size = 512;
    char *said = GetDefaultPrinterW(name, &size) ? doc_utf8(name, -1) : NULL;
    *answer = (int64_t)(intptr_t)doc_text(said ? said : "", alloc);
    free(said);
    return 0;
}
#endif
