/* The documents and print pillar's fonts on Linux: the same as documents_fonts.c does with Windows' own fonts, with
   Linux's: fontconfig finds them (Arial or Nirmala UI if they are there; otherwise Liberation Sans, DejaVu Sans,
   Noto Sans and their kind for English, and Noto Sans Devanagari, Lohit Devanagari and their kind for Hindi, or any
   font that says it has Hindi's letters), FreeType reads their tables, and HarfBuzz shapes words (Hindi's joined
   letters: its conjuncts and the vowel signs around them, as Uniscribe does on Windows). They are embedded in a PDF
   as subsets, keeping only the glyphs a document uses (made as documents_fonts.c makes them).

   Which fonts there are differs from one computer to the next, so the letters' shapes and widths (and so where lines
   break) can differ from Windows'; what the PDF is made of doesn't. A font is embedded only if its maker allows it
   (its OS/2 table's fsType), its outlines are TrueType's (a 'glyf' table), and it is not a variable font (whose
   'glyf' holds only its default weight). If none can be used, the document isn't made, and the program is told why.

   Linked only into programs for Linux that make documents: fontconfig, FreeType and HarfBuzz come with Linux. */

#include <fontconfig/fontconfig.h>
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_TRUETYPE_TABLES_H
#include <hb.h>
#include <hb-ot.h>

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <wchar.h>

#include "documents.h"

enum { T_HEAD, T_HHEA, T_MAXP, T_HMTX, T_LOCA, T_GLYF, T_CVT, T_FPGM, T_PREP, T_OS2, TABLES };
static const char *TABLE_NAMES[TABLES] = {"head", "hhea", "maxp", "hmtx", "loca", "glyf", "cvt ", "fpgm", "prep",
                                          "OS/2"};

typedef struct {
    int tried, ok;
    char problem[1200];
    char pdf_name[80];
    FT_Face face;
    hb_font_t *shaper;
    int units, ascent, descent, glyphs, long_loca, box[4], cap, space;
    uint16_t *advance;
    unsigned char *table[TABLES];
    unsigned long size[TABLES];
    wchar_t **text;
    unsigned char *nominal;  /* (a glyph whose text is the letter the font's own map gives it) */
} Font;

static Font fonts[FONTS];
static FT_Library library;
/* (NULL ends each: then any font fontconfig knows that has the letters, the nearest weight first) */
static const char *CANDIDATES[FONTS][8] = {
    {"Arial", "Liberation Sans", "DejaVu Sans", "Noto Sans", "FreeSans", "Ubuntu Sans", NULL},
    {"Arial", "Liberation Sans", "DejaVu Sans", "Noto Sans", "FreeSans", "Ubuntu Sans", NULL},
    {"Nirmala UI", "Noto Sans Devanagari", "Lohit Devanagari", "Mukta", "Gargi", "FreeSans", NULL},
    {"Nirmala UI", "Noto Sans Devanagari", "Lohit Devanagari", "Mukta", "Gargi", "FreeSans", NULL},
};

static unsigned u16(const unsigned char *p) { return (unsigned)p[0] << 8 | p[1]; }
static int s16(const unsigned char *p) { return (int16_t)u16(p); }
static uint32_t u32(const unsigned char *p) {
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

static void forget(Font *f) {
    for (int t = 0; t < TABLES; t++) {
        free(f->table[t]);
        f->table[t] = NULL;
        f->size[t] = 0;
    }
    if (f->face) FT_Done_Face(f->face);
    f->face = NULL;
    if (f->shaper) hb_font_destroy(f->shaper);
    f->shaper = NULL;
}

static int read_table(Font *f, int t) {
    const char *n = TABLE_NAMES[t];
    FT_ULong tag = FT_MAKE_TAG(n[0], n[1], n[2], n[3]), size = 0;
    if (FT_Load_Sfnt_Table(f->face, tag, 0, NULL, &size) || size == 0) return 0;
    f->table[t] = (unsigned char *)malloc(size);
    if (FT_Load_Sfnt_Table(f->face, tag, 0, f->table[t], &size)) {
        free(f->table[t]);
        f->table[t] = NULL;
        return 0;
    }
    f->size[t] = size;
    return 1;
}

/* Can this face (a file, and which font in it) be embedded? 0 if so; otherwise why not, in why. */
static int try_face(Font *f, const char *file, int index, const char *family, int bold, int hindi, char *why,
                    size_t room) {
    forget(f);
    if (FT_New_Face(library, file, index, &f->face)) {
        f->face = NULL;
        snprintf(why, room, "%s can't be read", family);
        return 1;
    }
    if (FT_HAS_MULTIPLE_MASTERS(f->face)) {
        snprintf(why, room, "%s is a variable font, which Alankar doesn't embed", family);
        return 1;
    }
    if (hindi && FT_Get_Char_Index(f->face, 0x0915) == 0) {  /* (KA) */
        snprintf(why, room, "%s has no Hindi letters", family);
        return 1;
    }
    if (!read_table(f, T_HEAD) || f->size[T_HEAD] < 54) {
        snprintf(why, room, "%s can't be read", family);
        return 1;
    }
    int units = (int)u16(f->table[T_HEAD] + 18);
    for (int t = T_HHEA; t < TABLES; t++) read_table(f, t);
    if (!f->table[T_GLYF] || !f->table[T_LOCA]) {
        snprintf(why, room, "%s has PostScript outlines, which Alankar doesn't embed", family);
        return 1;
    }
    if (!f->table[T_OS2] || f->size[T_OS2] < 10 || !f->table[T_HHEA] || !f->table[T_MAXP] || !f->table[T_HMTX] ||
        units < 16) {
        snprintf(why, room, "%s is missing a table every font should have", family);
        return 1;
    }
    unsigned fs_type = u16(f->table[T_OS2] + 8);
    if ((fs_type & 0x000F) == 0x0002) {
        snprintf(why, room, "%s's maker doesn't allow it to be embedded in documents (its licence is restricted)",
                 family);
        return 1;
    }
    if (fs_type & 0x0100) {
        snprintf(why, room, "%s's maker allows it to be embedded only whole, and Alankar embeds only the letters a "
                 "document uses", family);
        return 1;
    }
    if (fs_type & 0x0200) {
        snprintf(why, room, "%s's maker allows only pictures of its letters to be embedded", family);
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
        snprintf(why, room, "%s's widths can't be read", family);
        return 1;
    }
    hb_blob_t *blob = hb_blob_create_from_file_or_fail(file);
    if (!blob) {
        snprintf(why, room, "%s can't be read", family);
        return 1;
    }
    hb_face_t *face = hb_face_create(blob, (unsigned)index);
    hb_blob_destroy(blob);
    f->shaper = hb_font_create(face);  /* (OpenType's own functions: widths in the font's units, not hinted) */
    hb_face_destroy(face);
    hb_font_set_scale(f->shaper, units, units);
    free(f->advance);
    f->advance = (uint16_t *)calloc((size_t)f->glyphs, sizeof(uint16_t));
    for (int g = 0; g < f->glyphs; g++)
        f->advance[g] = (uint16_t)u16(f->table[T_HMTX] + 4 * ((unsigned)g < metrics ? (unsigned)g : metrics - 1));
    f->text = (wchar_t **)calloc((size_t)f->glyphs, sizeof(wchar_t *));
    f->nominal = (unsigned char *)calloc((size_t)f->glyphs, 1);
    unsigned space = FT_Get_Char_Index(f->face, ' ');
    f->space = space && (int)space < f->glyphs ? f->advance[space] : units / 4;
    int at = 0;
    for (const char *c = family; *c && at < 60; c++)
        if (*c != ' ' && *c != '(' && *c != ')' && *c != '/' && *c != '[' && *c != ']' && *c != '<' && *c != '>' &&
            *c != '{' && *c != '}' && *c != '%' && (unsigned char)*c > 32 && (unsigned char)*c < 127)
            f->pdf_name[at++] = *c;
    f->pdf_name[at] = 0;
    if (bold) strcat(f->pdf_name, "-Bold");
    return 0;
}

/* Every face fontconfig knows of in this family (or, with no family, any that has Hindi's or English's letters),
   upright, the one nearest the weight wanted first; the first that can be used is. 0 if one was. */
static int try_family(Font *f, const char *family, int bold, int hindi, char *reasons, size_t room) {
    FcPattern *wanted = FcPatternCreate();
    if (family) FcPatternAddString(wanted, FC_FAMILY, (const FcChar8 *)family);
    else {
        FcLangSet *letters = FcLangSetCreate();
        FcLangSetAdd(letters, (const FcChar8 *)(hindi ? "hi" : "en"));
        FcPatternAddLangSet(wanted, FC_LANG, letters);
        FcLangSetDestroy(letters);
    }
    FcPatternAddBool(wanted, FC_OUTLINE, FcTrue);
    FcObjectSet *asked = FcObjectSetBuild(FC_FILE, FC_INDEX, FC_FAMILY, FC_WEIGHT, FC_SLANT, (char *)NULL);
    FcFontSet *found = FcFontList(NULL, wanted, asked);
    FcObjectSetDestroy(asked);
    FcPatternDestroy(wanted);
    int target = bold ? FC_WEIGHT_BOLD : FC_WEIGHT_REGULAR, done = 0, tried = 0;
    char why[600] = "";
    /* nearest weight first: two passes, the weight wanted (within a step), then for any family named, none other
       (a bold that isn't there isn't made up); with no family, any weight */
    for (int pass = 0; pass < 2 && !done && found; pass++) {
        for (int i = 0; i < found->nfont && !done; i++) {
            FcPattern *p = found->fonts[i];
            FcChar8 *file = NULL, *name = NULL;
            int index = 0, weight = FC_WEIGHT_REGULAR, slant = FC_SLANT_ROMAN;
            if (FcPatternGetString(p, FC_FILE, 0, &file) != FcResultMatch) continue;
            FcPatternGetInteger(p, FC_INDEX, 0, &index);
            FcPatternGetInteger(p, FC_WEIGHT, 0, &weight);
            FcPatternGetInteger(p, FC_SLANT, 0, &slant);
            if (FcPatternGetString(p, FC_FAMILY, 0, &name) != FcResultMatch) name = (FcChar8 *)"a font";
            if (slant != FC_SLANT_ROMAN) continue;
            int near = bold ? weight >= FC_WEIGHT_DEMIBOLD && weight <= FC_WEIGHT_EXTRABOLD
                            : weight >= FC_WEIGHT_BOOK && weight <= FC_WEIGHT_MEDIUM;
            if (pass == 0 ? !near : (family != NULL || near)) continue;
            (void)target;
            tried = 1;
            if (index > 0xFFFF) continue;  /* (one of a variable font's named weights) */
            if (try_face(f, (const char *)file, index, (const char *)name, bold, hindi, why, sizeof why) == 0) {
                done = 1;
                break;
            }
        }
    }
    if (found) FcFontSetDestroy(found);
    if (done) return 0;
    if (family) {
        size_t used = strlen(reasons);
        if (!tried) snprintf(reasons + used, room - used, "%s%s isn't on this computer%s", used ? "; " : "", family,
                             bold ? " (in bold)" : "");
        else snprintf(reasons + used, room - used, "%s%s", used ? "; " : "", why);
    }
    return 1;
}

static Font *font_of(int which, char *problem, size_t room) {
    Font *f = &fonts[which];
    if (!f->tried) {
        f->tried = 1;
        if (!library && FT_Init_FreeType(&library)) library = NULL;
        int bold = which == FONT_BOLD || which == FONT_HINDI_BOLD, hindi = which >= FONT_HINDI;
        char reasons[900] = "";
        if (!library || !FcInit()) {
            snprintf(f->problem, sizeof f->problem, "The fonts on this computer can't be read (fontconfig or FreeType "
                     "isn't working).");
        } else {
            for (int k = 0; CANDIDATES[which][k] && !f->ok; k++)
                if (try_family(f, CANDIDATES[which][k], bold, hindi, reasons, sizeof reasons) == 0) f->ok = 1;
            if (!f->ok && try_family(f, NULL, bold, hindi, reasons, sizeof reasons) == 0) f->ok = 1;
            if (!f->ok)
                snprintf(f->problem, sizeof f->problem, "There is no font on this computer that can be used for %s "
                         "text in a PDF (%s).%s", hindi ? "Hindi" : "English", reasons,
                         hindi ? " Install one that has Hindi's letters, such as Noto Sans Devanagari: sudo apt "
                                 "install fonts-noto-core" : " Install one, such as DejaVu Sans: sudo apt install "
                                                             "fonts-dejavu-core");
        }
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
    for (int i = 0; i < length; i++) h = (h ^ (unsigned)word[i]) * 16777619u;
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

static int devanagari(wchar_t c) {
    return (c >= 0x0900 && c <= 0x097F) || (c >= 0xA8E0 && c <= 0xA8FF) || (c >= 0x1CD0 && c <= 0x1CFF);
}

static int neutral(wchar_t c) {  /* (punctuation, digits and joiners go with the letters round them) */
    return c < 0x80 ? !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) : c == 0x200C || c == 0x200D;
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
    int *clusters = (int *)malloc(((size_t)length + 1) * sizeof(int));
    unsigned *own = (unsigned *)malloc(((size_t)length + 1) * sizeof(unsigned));
    /* the word in runs of one script (as Uniscribe itemizes it), each shaped by HarfBuzz */
    for (int start = 0; start < length;) {
        int script = -1, end = start;
        for (; end < length; end++) {
            if (neutral(word[end])) continue;
            int d = devanagari(word[end]);
            if (script < 0) script = d;
            else if (d != script) break;
        }
        int n = end - start;
        hb_buffer_t *buffer = hb_buffer_create();
        hb_buffer_add_utf32(buffer, (const uint32_t *)(word + start), n, 0, n);
        hb_buffer_set_direction(buffer, HB_DIRECTION_LTR);
        if (script == 1) {
            hb_buffer_set_script(buffer, HB_SCRIPT_DEVANAGARI);
            hb_buffer_set_language(buffer, hb_language_from_string("hi", -1));
        } else {
            hb_buffer_guess_segment_properties(buffer);
            hb_buffer_set_direction(buffer, HB_DIRECTION_LTR);
        }
        hb_shape(f->shaper, buffer, NULL, 0);
        unsigned made = 0;
        hb_glyph_info_t *info = hb_buffer_get_glyph_infos(buffer, &made);
        hb_glyph_position_t *place = hb_buffer_get_glyph_positions(buffer, NULL);
        if (s->count + (int)made > capacity) {
            capacity = s->count + (int)made + 16;
            s->glyphs = (uint16_t *)realloc(s->glyphs, (size_t)capacity * sizeof(uint16_t));
            s->advances = (int *)realloc(s->advances, (size_t)capacity * sizeof(int));
            s->dx = (int *)realloc(s->dx, (size_t)capacity * sizeof(int));
            s->dy = (int *)realloc(s->dy, (size_t)capacity * sizeof(int));
        }
        for (unsigned g = 0; g < made; g++) {
            int at = s->count + (int)g;
            s->glyphs[at] = (uint16_t)info[g].codepoint;
            s->advances[at] = place[g].x_advance;
            s->dx[at] = place[g].x_offset;
            s->dy[at] = place[g].y_offset;
            s->width += place[g].x_advance;
            if (place[g].x_offset || place[g].y_offset ||
                place[g].x_advance != doc_advance(font, (int)info[g].codepoint))
                s->offsets = 1;
        }
        /* each letter's first glyph (Uniscribe's clusters): the glyphs of the group of letters it is in */
        for (int c = 0; c < n; c++) clusters[c] = -1;
        for (int g = (int)made - 1; g >= 0; g--)
            if ((int)info[g].cluster < n) clusters[info[g].cluster] = g;
        for (int c = 0, last = 0; c < n; c++) {
            if (clusters[c] < 0) clusters[c] = last;
            last = clusters[c];
        }
        /* What each glyph stands for, for copying and searching: first the letter the font's own map gives it; then,
           in a joined group, a glyph that is no letter's own (a conjunct) stands for the group's other letters. */
        for (int c = 0; c < n; c++) {
            unsigned g = FT_Get_Char_Index(f->face, (FT_ULong)word[start + c]);
            own[c] = g ? g : 0xFFFF;
            if (g) say_glyph(f, (int)g, word + start + c, 1, 1);
        }
        for (int c = 0; c < n;) {
            int c1 = c + 1;
            while (c1 < n && clusters[c1] == clusters[c]) c1++;
            int g0 = clusters[c], g1 = c1 < n ? clusters[c1] : (int)made;
            if (c1 - c != 1 || g1 - g0 != 1) {
                s->complex = 1;
                wchar_t rest[64];
                int kept_letters = 0;
                for (int k = c; k < c1 && kept_letters < 63; k++) {
                    int shown = 0;
                    for (int g = g0; g < g1; g++) shown |= own[k] != 0xFFFF && info[g].codepoint == own[k];
                    if (!shown) rest[kept_letters++] = word[start + k];
                }
                for (int g = g0; g < g1 && kept_letters; g++) {
                    int a_letter = 0;
                    for (int k = c; k < c1; k++) a_letter |= info[g].codepoint == own[k];
                    if (!a_letter) {
                        say_glyph(f, (int)info[g].codepoint, rest, kept_letters, 0);
                        break;
                    }
                }
            }
            c = c1;
        }
        s->count += (int)made;
        hb_buffer_destroy(buffer);
        start = end;
    }
    free(clusters);
    free(own);
    s->next = kept[h];
    kept[h] = s;
    return s;
}

/* --- subsets (the same as documents_fonts.c's) -------------------------------------------------------------------- */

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
    if (f->size[T_LOCA] < (unsigned long)((n + 1) * (f->long_loca ? 4 : 2))) {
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
