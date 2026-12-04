/* What the documents and print pillar's C files share: how values are given and made, the zlib compressor PDFs
   use, and the fonts (Windows' own, through GDI and Uniscribe: shaped, measured, and embedded as subsets). */

#ifndef ALANKAR_DOCUMENTS_H
#define ALANKAR_DOCUMENTS_H

#include <stddef.h>
#include <stdint.h>
#include <wchar.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

char *doc_text(const char *s, Alloc alloc);
int doc_fail(char **problem, Alloc alloc, const char *format, ...);
List *doc_list(int64_t count, Alloc alloc);                       /* (its items set by the caller) */
wchar_t *doc_wide(const char *utf8);                               /* malloc'd */
char *doc_utf8(const wchar_t *wide, int length);                   /* malloc'd; length -1: up to the 0 */
int doc_read_file(const char *path, unsigned char **data, size_t *size);  /* 0 when read (malloc'd) */

/* --- a growing buffer of bytes ----------------------------------------------------------------------------------- */
typedef struct { unsigned char *data; size_t length, capacity; } Bytes;
void bytes_add(Bytes *b, const void *data, size_t n);
void bytes_printf(Bytes *b, const char *format, ...);
void bytes_free(Bytes *b);

/* data compressed in zlib's format (RFC 1950 around RFC 1951's deflate), as a PDF's FlateDecode reads it */
void doc_deflate(const unsigned char *data, size_t size, Bytes *out);

/* --- fonts -------------------------------------------------------------------------------------------------------- */
enum { FONT_TEXT, FONT_BOLD, FONT_HINDI, FONT_HINDI_BOLD, FONTS };

/* A word shaped in one font: its glyphs, where each goes (in the font's units), and its width. complex: its glyphs
   aren't one for each character (Hindi's joined letters), so its text is given to readers with ActualText. */
typedef struct Shaped {
    int font, count, width, complex, offsets;
    uint16_t *glyphs;
    int *advances, *dx, *dy;
    wchar_t *text;
    int length;
    struct Shaped *next;  /* (in its hash bucket) */
} Shaped;

/* the font for a word: Hindi's if it has any Devanagari in it */
int doc_font_for(const wchar_t *word, int length, int bold);
/* The word shaped (kept, so a word is shaped once); NULL with the problem said if the font can't be used. */
const Shaped *doc_shape(int font, const wchar_t *word, int length, char *problem, size_t room);
int doc_units(int font);           /* units in the font's em */
int doc_ascent(int font);          /* (in its units) */
int doc_descent(int font);         /* (positive) */
int doc_glyph_count(int font);
int doc_space_width(int font);     /* (a space, in its units) */
int doc_advance(int font, int glyph);
const char *doc_font_name(int font);  /* as it is named in a PDF: Arial, Arial-Bold, NirmalaUI, ... */
const wchar_t *doc_glyph_text(int font, int glyph);  /* what a glyph stands for, for ToUnicode (or NULL) */
/* The font, keeping only the glyphs marked in used (and those they are built from), as a TrueType file. */
int doc_subset(int font, const unsigned char *used, Bytes *out, char *problem, size_t room);
void doc_font_box(int font, int box[4], int *cap_height);

#ifdef __cplusplus
}
#endif

#endif
