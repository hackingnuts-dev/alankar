/* Parts of the C runtime as Microsoft's build has them, for a Windows program (or a bridge's library) linked by Zig
   (zig_windows.py): the character classes and case functions, strchr and the case-blind comparisons, as they are in
   the C locale; and sincos (at the end).

   Why: Microsoft's build links its C runtime into each program (/MT), whose versions of these are fast. Zig's
   links Windows' shared one (ucrtbase.dll), whose versions are slower (each looks up the locale on every call:
   tolower 2.2 times, strchr 4.7 times, _stricmp 1.7 times slower), which slowed down a maps search by 10%.

   The same answers: no Alankar program changes the locale, so it is always the C locale, where these are plain
   ASCII. Each gives exactly what ucrtbase.dll gives in the C locale, the same numbers too (isalpha gives 1 for a
   capital, 2 for a small letter, as Microsoft's do): tests/test_zig_windows.py compares every character. (A library
   in the same program that does change the locale, as Python does when it starts, changes it in ucrtbase.dll only;
   Microsoft's build, with its own copy of the C runtime, wasn't affected by that either.)

   How: MinGW's headers declare these as imported from a DLL, so a call goes through the pointer __imp_tolower; each
   is defined here with that pointer beside it, and an object's definitions come before any library's, so the
   linker takes these and never looks in ucrtbase.dll's import library for them. Named alk_... in C, with the
   runtime's names given to the assembler, so the compiler doesn't take them for its own built-in strchr. */
#include <emmintrin.h>
#include <stddef.h>
#include <stdint.h>

/* Microsoft's class bits: _UPPER 0x1, _LOWER 0x2, _DIGIT 0x4, _SPACE 0x8, _PUNCT 0x10, _CONTROL 0x20, _BLANK 0x40
   (the space only: a tab is blank by isblank's own rule), _HEX 0x80 */
#define C_ 0x20
#define S_ 0x28
#define P_ 0x10
#define D_ 0x84
#define UX 0x81
#define U_ 0x01
#define LX 0x82
#define L_ 0x02

static const unsigned short classes[257] = {
    0, /* EOF (-1) */
    C_, C_, C_, C_, C_, C_, C_, C_, C_, S_, S_, S_, S_, S_, C_, C_,   /* 0x00 */
    C_, C_, C_, C_, C_, C_, C_, C_, C_, C_, C_, C_, C_, C_, C_, C_,   /* 0x10 */
    0x48, P_, P_, P_, P_, P_, P_, P_, P_, P_, P_, P_, P_, P_, P_, P_, /* 0x20: the space, then ! to / */
    D_, D_, D_, D_, D_, D_, D_, D_, D_, D_, P_, P_, P_, P_, P_, P_,   /* 0x30 */
    P_, UX, UX, UX, UX, UX, UX, U_, U_, U_, U_, U_, U_, U_, U_, U_,   /* 0x40 */
    U_, U_, U_, U_, U_, U_, U_, U_, U_, U_, U_, P_, P_, P_, P_, P_,   /* 0x50 */
    P_, LX, LX, LX, LX, LX, LX, L_, L_, L_, L_, L_, L_, L_, L_, L_,   /* 0x60 */
    L_, L_, L_, L_, L_, L_, L_, L_, L_, L_, L_, P_, P_, P_, P_, C_,   /* 0x70 */
    /* 0x80 to 0xff: nothing, in the C locale */
};

static inline int class_of(int c, int bits) {
    return (unsigned)(c + 1) < 257u ? classes[c + 1] & bits : 0;
}

#define CLASS(name, bits)                                                     \
    int alk_##name(int c) __asm__(#name);                                     \
    int alk_##name(int c) { return class_of(c, bits); }                       \
    int (*__imp_##name)(int) = alk_##name;

CLASS(isalpha, 0x103)
CLASS(isupper, 0x1)
CLASS(islower, 0x2)
CLASS(isdigit, 0x4)
CLASS(isxdigit, 0x80)
CLASS(isspace, 0x8)
CLASS(ispunct, 0x10)
CLASS(isalnum, 0x107)
CLASS(isprint, 0x157)
CLASS(isgraph, 0x117)
CLASS(iscntrl, 0x20)

int alk_isblank(int c) __asm__("isblank");
int alk_isblank(int c) { return c == '\t' ? 0x40 : class_of(c, 0x40); }
int (*__imp_isblank)(int) = alk_isblank;

int alk_tolower(int c) __asm__("tolower");
int alk_tolower(int c) { return c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c; }
int (*__imp_tolower)(int) = alk_tolower;

int alk_toupper(int c) __asm__("toupper");
int alk_toupper(int c) { return c >= 'a' && c <= 'z' ? c - ('a' - 'A') : c; }
int (*__imp_toupper)(int) = alk_toupper;

/* the first c in s (c may be 0: the end of s), 16 characters at a time; each 16 read is aligned, so it never
   crosses into a page beyond the end of s */
char *alk_strchr(const char *s, int c) __asm__("strchr");
char *alk_strchr(const char *s, int c) {
    const char wanted = (char)c;
    for (; (uintptr_t)s & 15; s++) {
        if (*s == wanted) return (char *)s;
        if (!*s) return NULL;
    }
    const __m128i needle = _mm_set1_epi8(wanted), zero = _mm_setzero_si128();
    for (;; s += 16) {
        const __m128i block = _mm_load_si128((const __m128i *)s);
        const unsigned found = (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(block, needle));
        const unsigned end = (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(block, zero));
        if (found | end) {
            const unsigned at = (unsigned)__builtin_ctz(found | end);
            return (found >> at) & 1 ? (char *)s + at : NULL;
        }
    }
}
char *(*__imp_strchr)(const char *, int) = alk_strchr;

static inline int folded(unsigned char c) { return c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c; }

/* as Microsoft's in the C locale: the difference between the first two characters that differ, case aside */
int alk__stricmp(const char *a, const char *b) __asm__("_stricmp");
int alk__stricmp(const char *a, const char *b) {
    int f, l;
    do {
        f = folded((unsigned char)*a++);
        l = folded((unsigned char)*b++);
    } while (f && f == l);
    return f - l;
}
int (*__imp__stricmp)(const char *, const char *) = alk__stricmp;

int alk__strnicmp(const char *a, const char *b, size_t count) __asm__("_strnicmp");
int alk__strnicmp(const char *a, const char *b, size_t count) {
    if (!count) return 0;
    int f, l;
    do {
        f = folded((unsigned char)*a++);
        l = folded((unsigned char)*b++);
    } while (--count && f && f == l);
    return f - l;
}
int (*__imp__strnicmp)(const char *, const char *, size_t) = alk__strnicmp;

/* sincos and sincosf: the compiler (clang, and LLVM for Alankar's own code) makes one call of a sin and a cos of
   the same number, for MinGW's C runtime has one; Windows' hasn't, and MinGW's gives other last digits than
   Windows' sin and cos, which Microsoft's build calls. These call Windows' (ucrtbase.dll's, through the pointers
   windows_c_functions' import library gives), so the answers are Microsoft's build's. Called through the
   pointers, the compiler doesn't see a sin and a cos to make into a sincos here. */
extern double (*__imp_sin)(double), (*__imp_cos)(double);
extern float (*__imp_sinf)(float), (*__imp_cosf)(float);

void alk_sincos(double x, double *s, double *c) __asm__("sincos");
void alk_sincos(double x, double *s, double *c) {
    *s = __imp_sin(x);
    *c = __imp_cos(x);
}

void alk_sincosf(float x, float *s, float *c) __asm__("sincosf");
void alk_sincosf(float x, float *s, float *c) {
    *s = __imp_sinf(x);
    *c = __imp_cosf(x);
}
