/* The documents and print pillar's fonts: Windows' own, found through GDI (Arial for English, Nirmala UI for Hindi,
   each with its bold), shaped with Uniscribe (which joins Hindi's letters as they should be: its conjuncts and the
   vowel signs around them), and embedded in a PDF as subsets, keeping only the glyphs a document uses.

   A font is embedded only if its maker allows it: its OS/2 table's fsType must allow embedding (not "restricted
   licence") and subsetting, and its outlines must be TrueType's (a 'glyf' table). Arial and Nirmala UI allow
   "editable" embedding (fsType 8). If a font doesn't, the next one that can stand in for it is used, and if none
   can, the document isn't made, and the program is told why. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <usp10.h>

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "documents.h"

#define TAG(a, b, c, d) ((DWORD)(a) | ((DWORD)(b) << 8) | ((DWORD)(c) << 16) | ((DWORD)(d) << 24))

enum { T_HEAD, T_HHEA, T_MAXP, T_HMTX, T_LOCA, T_GLYF, T_CVT, T_FPGM, T_PREP, T_OS2, TABLES };
static const char *TABLE_NAMES[TABLES] = {"head", "hhea", "maxp", "hmtx", "loca", "glyf", "cvt ", "fpgm", "prep",
                                          "OS/2"};

typedef struct {
    int tried, ok;
    char problem[600];
    wchar_t face[64];
    char pdf_name[80];
    HDC dc;
    HFONT font;
    SCRIPT_CACHE cache;
    int units, ascent, descent, glyphs, long_loca, box[4], cap, space;
    uint16_t *advance;
    unsigned char *table[TABLES];
    DWORD size[TABLES];
    wchar_t **text;
    unsigned char *nominal;  /* (a glyph whose text is the letter the font's own map gives it) */
} Font;

static Font fonts[FONTS];
static const wchar_t *CANDIDATES[FONTS][4] = {
    {L"Arial", L"Segoe UI", L"Calibri", NULL},
    {L"Arial", L"Segoe UI", L"Calibri", NULL},
    {L"Nirmala UI", L"Mangal", L"Aparajita", NULL},
    {L"Nirmala UI", L"Mangal", L"Aparajita", NULL},
};

static unsigned u16(const unsigned char *p) { return (unsigned)p[0] << 8 | p[1]; }
static int s16(const unsigned char *p) { return (int16_t)u16(p); }
static uint32_t u32(const unsigned char *p) {
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

static void free_tables(Font *f) {
    for (int t = 0; t < TABLES; t++) {
        free(f->table[t]);
        f->table[t] = NULL;
        f->size[t] = 0;
    }
}

static int read_table(Font *f, int t) {
    const char *n = TABLE_NAMES[t];
    DWORD tag = TAG(n[0], n[1], n[2], n[3]);
    DWORD size = GetFontData(f->dc, tag, 0, NULL, 0);
    if (size == GDI_ERROR || size == 0) return 0;
    f->table[t] = (unsigned char *)malloc(size);
    if (GetFontData(f->dc, tag, 0, f->table[t], size) != size) {
        free(f->table[t]);
        f->table[t] = NULL;
        return 0;
    }
    f->size[t] = size;
    return 1;
}

static HFONT make_font(const wchar_t *face, int bold, int height) {
    LOGFONTW lf;
    memset(&lf, 0, sizeof lf);
    lf.lfHeight = -height;
    lf.lfWeight = bold ? FW_BOLD : FW_NORMAL;
    lf.lfCharSet = DEFAULT_CHARSET;
    lf.lfOutPrecision = OUT_TT_ONLY_PRECIS;
    lf.lfQuality = ANTIALIASED_QUALITY;
    wcsncpy(lf.lfFaceName, face, LF_FACESIZE - 1);
    return CreateFontIndirectW(&lf);
}

/* Can this face, as GDI gives it, be embedded? 0 if so; otherwise why not, in problem. */
static int try_face(Font *f, const wchar_t *face, int bold, char *why, size_t room) {
    char name[128];
    WideCharToMultiByte(CP_UTF8, 0, face, -1, name, sizeof name, NULL, NULL);
    HFONT font = make_font(face, bold, 2048);
    if (!font) {
        snprintf(why, room, "%s isn't on this computer", name);
        return 1;
    }
    HGDIOBJ old = SelectObject(f->dc, font);
    wchar_t got[LF_FACESIZE];
    GetTextFaceW(f->dc, LF_FACESIZE, got);
    if (_wcsicmp(got, face) != 0) {
        SelectObject(f->dc, old);
        DeleteObject(font);
        snprintf(why, room, "%s isn't on this computer", name);
        return 1;
    }
    f->font = font;
    free_tables(f);
    if (!read_table(f, T_HEAD) || f->size[T_HEAD] < 54) {
        snprintf(why, room, "%s can't be read", name);
        return 1;
    }
    int units = (int)u16(f->table[T_HEAD] + 18);
    if (units != 2048) {  /* (made again at one em's height, so Uniscribe measures in the font's own units) */
        SelectObject(f->dc, old);
        DeleteObject(font);
        font = make_font(face, bold, units);
        SelectObject(f->dc, font);
        f->font = font;
    }
    for (int t = T_HHEA; t < TABLES; t++) read_table(f, t);
    if (!f->table[T_GLYF] || !f->table[T_LOCA]) {
        snprintf(why, room, "%s has PostScript outlines, which Alankar doesn't embed", name);
        return 1;
    }
    if (!f->table[T_OS2] || f->size[T_OS2] < 10 || !f->table[T_HHEA] || !f->table[T_MAXP] || !f->table[T_HMTX]) {
        snprintf(why, room, "%s is missing a table every font should have", name);
        return 1;
    }
    unsigned fs_type = u16(f->table[T_OS2] + 8);
    if ((fs_type & 0x000F) == 0x0002) {
        snprintf(why, room, "%s's maker doesn't allow it to be embedded in documents (its licence is restricted)",
                 name);
        return 1;
    }
    if (fs_type & 0x0100) {
        snprintf(why, room, "%s's maker allows it to be embedded only whole, and Alankar embeds only the letters a "
                 "document uses", name);
        return 1;
    }
    if (fs_type & 0x0200) {
        snprintf(why, room, "%s's maker allows only pictures of its letters to be embedded", name);
        return 1;
    }
    f->units = units;
    f->long_loca = s16(f->table[T_HEAD] + 50) == 1;
    for (int k = 0; k < 4; k++) f->box[k] = s16(f->table[T_HEAD] + 36 + 2 * k);
    f->ascent = s16(f->table[T_HHEA] + 4);
    f->descent = -s16(f->table[T_HHEA] + 6);
    f->cap = u16(f->table[T_OS2]) >= 2 && f->size[T_OS2] >= 90 ? s16(f->table[T_OS2] + 88) : f->ascent;
    f->glyphs = (int)u16(f->table[T_MAXP] + 4);
    unsigned metrics = u16(f->table[T_HHEA] + 34);
    if (metrics == 0 || f->size[T_HMTX] < metrics * 4) {
        snprintf(why, room, "%s's widths can't be read", name);
        return 1;
    }
    f->advance = (uint16_t *)calloc((size_t)f->glyphs, sizeof(uint16_t));
    for (int g = 0; g < f->glyphs; g++)
        f->advance[g] = (uint16_t)u16(f->table[T_HMTX] + 4 * ((unsigned)g < metrics ? (unsigned)g : metrics - 1));
    f->text = (wchar_t **)calloc((size_t)f->glyphs, sizeof(wchar_t *));
    f->nominal = (unsigned char *)calloc((size_t)f->glyphs, 1);
    WORD space = 0;
    GetGlyphIndicesW(f->dc, L" ", 1, &space, 0);
    f->space = space < f->glyphs ? f->advance[space] : units / 4;
    wcsncpy(f->face, face, 63);
    int at = 0;
    for (const wchar_t *c = face; *c && at < 60; c++)
        if (*c != L' ') f->pdf_name[at++] = (char)*c;
    f->pdf_name[at] = 0;
    if (bold) strcat(f->pdf_name, "-Bold");
    return 0;
}

static Font *font_of(int which, char *problem, size_t room) {
    Font *f = &fonts[which];
    if (!f->tried) {
        f->tried = 1;
        f->dc = CreateCompatibleDC(NULL);
        char reasons[600] = "";
        int bold = which == FONT_BOLD || which == FONT_HINDI_BOLD;
        for (int k = 0; CANDIDATES[which][k] && !f->ok; k++) {
            char why[300];
            if (try_face(f, CANDIDATES[which][k], bold, why, sizeof why) == 0) {
                f->ok = 1;
            } else {
                size_t used = strlen(reasons);
                snprintf(reasons + used, sizeof reasons - used, "%s%s", used ? "; " : "", why);
            }
        }
        if (!f->ok)
            snprintf(f->problem, sizeof f->problem, "There is no font on this computer that can be used for %s text "
                     "in a PDF (%s).", which >= FONT_HINDI ? "Hindi" : "English", reasons);
    }
    if (!f->ok) {
        snprintf(problem, room, "%s", f->problem);
        return NULL;
    }
    return f;
}

int doc_font_for(const wchar_t *word, int length, int bold) {
    for (int i = 0; i < length; i++)
        if ((word[i] >= 0x0900 && word[i] <= 0x097F) || (word[i] >= 0xA8E0 && word[i] <= 0xA8FF) ||
            (word[i] >= 0x1CD0 && word[i] <= 0x1CFF))
            return bold ? FONT_HINDI_BOLD : FONT_HINDI;
    return bold ? FONT_BOLD : FONT_TEXT;
}

int doc_units(int font) { return fonts[font].units; }
int doc_ascent(int font) { return fonts[font].ascent; }
int doc_descent(int font) { return fonts[font].descent; }
int doc_glyph_count(int font) { return fonts[font].glyphs; }
int doc_advance(int font, int glyph) {
    return glyph >= 0 && glyph < fonts[font].glyphs ? fonts[font].advance[glyph] : 0;
}
int doc_space_width(int font) { return fonts[font].space; }
const char *doc_font_name(int font) { return fonts[font].pdf_name; }
const wchar_t *doc_glyph_text(int font, int glyph) {
    return glyph >= 0 && glyph < fonts[font].glyphs ? fonts[font].text[glyph] : NULL;
}
void doc_font_box(int font, int box[4], int *cap_height) {
    memcpy(box, fonts[font].box, sizeof fonts[font].box);
    *cap_height = fonts[font].cap;
}

/* --- shaping ---------------------------------------------------------------------------------------------------- */

enum { BUCKETS = 4096 };
static Shaped *kept[BUCKETS];

static unsigned hash_word(int font, const wchar_t *word, int length) {
    unsigned h = 2166136261u ^ (unsigned)font;
    for (int i = 0; i < length; i++) h = (h ^ word[i]) * 16777619u;
    return h % BUCKETS;
}

static void say_glyph(Font *f, int glyph, const wchar_t *text, int length, int nominal) {
    if (glyph < 0 || glyph >= f->glyphs || length <= 0 || f->nominal[glyph] || (f->text[glyph] && !nominal)) return;
    free(f->text[glyph]);
    f->nominal[glyph] = (unsigned char)nominal;
    wchar_t *copy = (wchar_t *)malloc(((size_t)length + 1) * sizeof(wchar_t));
    memcpy(copy, text, (size_t)length * sizeof(wchar_t));
    copy[length] = 0;
    f->text[glyph] = copy;
}

const Shaped *doc_shape(int font, const wchar_t *word, int length, char *problem, size_t room) {
    Font *f = font_of(font, problem, room);
    if (!f) return NULL;
    unsigned h = hash_word(font, word, length);
    for (Shaped *s = kept[h]; s; s = s->next)
        if (s->length == length && wmemcmp(s->text, word, (size_t)length) == 0) return s;
    Shaped *s = (Shaped *)calloc(1, sizeof *s);
    s->font = font;
    s->length = length;
    s->text = (wchar_t *)malloc(((size_t)length + 1) * sizeof(wchar_t));
    wmemcpy(s->text, word, (size_t)length);
    s->text[length] = 0;
    int capacity = length * 2 + 16;
    s->glyphs = (uint16_t *)malloc((size_t)capacity * sizeof(uint16_t));
    s->advances = (int *)malloc((size_t)capacity * sizeof(int));
    s->dx = (int *)calloc((size_t)capacity, sizeof(int));
    s->dy = (int *)calloc((size_t)capacity, sizeof(int));
    SCRIPT_ITEM items[130];
    int count = 0;
    if (length == 0 || FAILED(ScriptItemize(word, length, 128, NULL, NULL, items, &count))) {
        items[0].iCharPos = 0;
        memset(&items[0].a, 0, sizeof items[0].a);
        items[1].iCharPos = length;
        count = length ? 1 : 0;
    }
    WORD *glyphs = (WORD *)malloc((size_t)capacity * sizeof(WORD));
    WORD *clusters = (WORD *)malloc(((size_t)length + 1) * sizeof(WORD));
    SCRIPT_VISATTR *attributes = (SCRIPT_VISATTR *)malloc((size_t)capacity * sizeof(SCRIPT_VISATTR));
    int *advances = (int *)malloc((size_t)capacity * sizeof(int));
    GOFFSET *offsets = (GOFFSET *)malloc((size_t)capacity * sizeof(GOFFSET));
    for (int k = 0; k < count; k++) {
        int start = items[k].iCharPos, n = items[k + 1].iCharPos - start, made = 0;
        SCRIPT_ANALYSIS analysis = items[k].a;
        analysis.fRTL = 0;
        HRESULT shaped = ScriptShape(f->dc, &f->cache, word + start, n, capacity - s->count, &analysis, glyphs,
                                     clusters, attributes, &made);
        if (shaped == USP_E_SCRIPT_NOT_IN_FONT) {  /* (letters the font hasn't: shown as its empty box) */
            analysis.eScript = SCRIPT_UNDEFINED;
            shaped = ScriptShape(f->dc, &f->cache, word + start, n, capacity - s->count, &analysis, glyphs, clusters,
                                 attributes, &made);
        }
        if (FAILED(shaped)) continue;
        ABC abc;
        if (FAILED(ScriptPlace(f->dc, &f->cache, glyphs, made, attributes, &analysis, advances, offsets, &abc)))
            continue;
        for (int g = 0; g < made; g++) {
            s->glyphs[s->count + g] = glyphs[g];
            s->advances[s->count + g] = advances[g];
            s->dx[s->count + g] = offsets[g].du;
            s->dy[s->count + g] = offsets[g].dv;
            s->width += advances[g];
            if (offsets[g].du || offsets[g].dv || advances[g] != doc_advance(font, glyphs[g])) s->offsets = 1;
        }
        /* What each glyph stands for, for copying and searching: first the letter the font's own map gives it; then,
           in a joined group, a glyph that is no letter's own (a conjunct) stands for the group's other letters. */
        WORD *own = (WORD *)malloc(((size_t)n + 1) * sizeof(WORD));
        if (GetGlyphIndicesW(f->dc, word + start, n, own, GGI_MARK_NONEXISTING_GLYPHS) == GDI_ERROR)
            for (int c = 0; c < n; c++) own[c] = 0xFFFF;
        for (int c = 0; c < n; c++)
            if (own[c] != 0xFFFF) say_glyph(f, own[c], word + start + c, 1, 1);
        for (int c = 0; c < n;) {
            int c1 = c + 1;
            while (c1 < n && clusters[c1] == clusters[c]) c1++;
            int g0 = clusters[c], g1 = c1 < n ? clusters[c1] : made;
            if (c1 - c != 1 || g1 - g0 != 1) {
                s->complex = 1;
                wchar_t rest[64];
                int kept = 0;
                for (int k = c; k < c1 && kept < 63; k++) {
                    int shown = 0;
                    for (int g = g0; g < g1; g++) shown |= own[k] != 0xFFFF && glyphs[g] == own[k];
                    if (!shown) rest[kept++] = word[start + k];
                }
                for (int g = g0; g < g1 && kept; g++) {
                    int a_letter = 0;
                    for (int k = c; k < c1; k++) a_letter |= glyphs[g] == own[k];
                    if (!a_letter) {
                        say_glyph(f, glyphs[g], rest, kept, 0);
                        break;
                    }
                }
            }
            c = c1;
        }
        free(own);
        s->count += made;
    }
    free(glyphs);
    free(clusters);
    free(attributes);
    free(advances);
    free(offsets);
    s->next = kept[h];
    kept[h] = s;
    return s;
}

/* --- subsets ------------------------------------------------------------------------------------------------------ */

static void put16(Bytes *b, unsigned v) {
    unsigned char p[2] = {(unsigned char)(v >> 8), (unsigned char)v};
    bytes_add(b, p, 2);
}
static void put32(Bytes *b, uint32_t v) {
    unsigned char p[4] = {(unsigned char)(v >> 24), (unsigned char)(v >> 16), (unsigned char)(v >> 8),
                          (unsigned char)v};
    bytes_add(b, p, 4);
}
static void set32(unsigned char *p, uint32_t v) {
    p[0] = (unsigned char)(v >> 24), p[1] = (unsigned char)(v >> 16), p[2] = (unsigned char)(v >> 8);
    p[3] = (unsigned char)v;
}

static uint32_t check_sum(const unsigned char *p, size_t n) {
    uint32_t sum = 0;
    for (size_t i = 0; i < n; i += 4) {
        unsigned char word[4] = {0, 0, 0, 0};
        memcpy(word, p + i, n - i < 4 ? n - i : 4);
        sum += u32(word);
    }
    return sum;
}

static uint32_t glyph_at(const Font *f, int g) {
    const unsigned char *loca = f->table[T_LOCA];
    return f->long_loca ? u32(loca + 4 * g) : 2 * u16(loca + 2 * g);
}

int doc_subset(int font, const unsigned char *used, Bytes *out, char *problem, size_t room) {
    Font *f = font_of(font, problem, room);
    if (!f) return 1;
    int n = f->glyphs;
    if (f->size[T_LOCA] < (DWORD)((n + 1) * (f->long_loca ? 4 : 2))) {
        snprintf(problem, room, "The font %s can't be read.", f->pdf_name);
        return 1;
    }
    unsigned char *keep = (unsigned char *)calloc((size_t)n, 1);
    int *todo = (int *)malloc((size_t)n * sizeof(int));
    int waiting = 0;
    for (int g = 0; g < n; g++)
        if (g == 0 || used[g]) keep[g] = 1, todo[waiting++] = g;
    while (waiting) {  /* a glyph built from others keeps them too */
        int g = todo[--waiting];
        uint32_t from = glyph_at(f, g), to = glyph_at(f, g + 1);
        if (to <= from || to > f->size[T_GLYF] || to - from < 10) continue;
        const unsigned char *p = f->table[T_GLYF] + from;
        if (s16(p) >= 0) continue;
        const unsigned char *at = p + 10, *end = f->table[T_GLYF] + to;
        for (;;) {
            if (at + 4 > end) break;
            unsigned flags = u16(at), part = u16(at + 2);
            if ((int)part < n && !keep[part]) keep[part] = 1, todo[waiting++] = (int)part;
            at += 4 + ((flags & 1) ? 4 : 2);
            if (flags & 0x08) at += 2;
            else if (flags & 0x40) at += 4;
            else if (flags & 0x80) at += 8;
            if (!(flags & 0x20)) break;
        }
    }
    free(todo);
    Bytes glyf = {0}, loca = {0};
    for (int g = 0; g < n; g++) {
        put32(&loca, (uint32_t)glyf.length);
        uint32_t from = glyph_at(f, g), to = glyph_at(f, g + 1);
        if (keep[g] && to > from && to <= f->size[T_GLYF]) {
            bytes_add(&glyf, f->table[T_GLYF] + from, to - from);
            static const unsigned char zero[4] = {0, 0, 0, 0};
            if (glyf.length % 4) bytes_add(&glyf, zero, 4 - glyf.length % 4);
        }
    }
    put32(&loca, (uint32_t)glyf.length);
    free(keep);
    unsigned char *head = (unsigned char *)malloc(f->size[T_HEAD]);
    memcpy(head, f->table[T_HEAD], f->size[T_HEAD]);
    set32(head + 8, 0);
    head[50] = 0, head[51] = 1;  /* (long offsets in loca) */
    struct { const char *tag; const unsigned char *data; size_t size; } tables[9];
    int count = 0;
#define TABLE(t, d, s) if (d) { tables[count].tag = t; tables[count].data = d; tables[count].size = s; count++; }
    TABLE("cvt ", f->table[T_CVT], f->size[T_CVT])
    TABLE("fpgm", f->table[T_FPGM], f->size[T_FPGM])
    TABLE("glyf", glyf.data ? glyf.data : (const unsigned char *)"", glyf.length)
    TABLE("head", head, f->size[T_HEAD])
    TABLE("hhea", f->table[T_HHEA], f->size[T_HHEA])
    TABLE("hmtx", f->table[T_HMTX], f->size[T_HMTX])
    TABLE("loca", loca.data, loca.length)
    TABLE("maxp", f->table[T_MAXP], f->size[T_MAXP])
    TABLE("prep", f->table[T_PREP], f->size[T_PREP])
#undef TABLE
    int power = 1, log2 = 0;
    while (power * 2 <= count) power *= 2, log2++;
    size_t start = out->length;
    put32(out, 0x00010000);
    put16(out, (unsigned)count);
    put16(out, (unsigned)power * 16);
    put16(out, (unsigned)log2);
    put16(out, (unsigned)(count * 16 - power * 16));
    size_t offset = 12 + 16 * (size_t)count;
    for (int t = 0; t < count; t++) {
        bytes_add(out, tables[t].tag, 4);
        put32(out, check_sum(tables[t].data, tables[t].size));
        put32(out, (uint32_t)offset);
        put32(out, (uint32_t)tables[t].size);
        offset += (tables[t].size + 3) & ~(size_t)3;
    }
    size_t head_at = 0;
    for (int t = 0; t < count; t++) {
        if (strcmp(tables[t].tag, "head") == 0) head_at = out->length;
        bytes_add(out, tables[t].data, tables[t].size);
        static const unsigned char zero[4] = {0, 0, 0, 0};
        if (tables[t].size % 4) bytes_add(out, zero, 4 - tables[t].size % 4);
    }
    set32(out->data + head_at + 8, 0xB1B0AFBAu - check_sum(out->data + start, out->length - start));
    free(head);
    bytes_free(&glyf);
    bytes_free(&loca);
    return 0;
}
