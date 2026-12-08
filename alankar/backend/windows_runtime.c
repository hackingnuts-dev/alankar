/* Parts of the C runtime as Microsoft's build has them, for a Windows program (or a bridge's library) linked by Zig
   (zig_windows.py): the character classes and case functions, strchr, memchr, strpbrk and the case-blind
   comparisons, as they are in the C locale; and sincos (at the end).

   Why: Microsoft's build links its C runtime into each program (/MT), whose versions of these are fast. Zig's
   links Windows' shared one (ucrtbase.dll), whose versions are slower (the character ones look up the locale on
   every call: tolower 2.2 times, strchr 4.7 times, _stricmp 1.7 times, memchr on a short line 1.6 times slower),
   which slowed down a maps search by 10%. (Not strrchr or strcmp: Alankar's were no faster than Windows'.)

   The same answers: no Alankar program changes the locale, so it is always the C locale, where these are plain
   ASCII. Each gives exactly what ucrtbase.dll gives in the C locale, the same numbers too (isalpha gives 1 for a
   capital, 2 for a small letter, as Microsoft's do): tests/test_zig_windows.py compares every character. (A library
   in the same program that does change the locale, as Python does when it starts, changes it in ucrtbase.dll only;
   Microsoft's build, with its own copy of the C runtime, wasn't affected by that either.)

   How: MinGW's headers declare these as imported from a DLL, so a call goes through the pointer __imp_tolower; each
   is defined here with that pointer beside it, and an object's definitions come before any library's, so the
   linker takes these and never looks in ucrtbase.dll's import library for them. Named alk_... in C, with the
   runtime's names given to the assembler, so the compiler doesn't take them for its own built-in strchr. */
#include <immintrin.h>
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

/* --- copying, filling, comparing and measuring memory ---------------------------------------------------------

   Microsoft's build has these from its own runtime (vcruntime), quick for the small sizes text work is made of;
   ucrtbase.dll's are slower there, and reached through one more jump (memcpy of 1 to 64 bytes 1.4 times, memcmp of
   3 to 8 bytes 1.6 times, strlen of a word 1.3 times slower), which slowed down processing text by 6% and a website
   by 2 to 5%. Small sizes are done in a few loads and stores that may overlap; large ones by the processor's own
   string instructions (rep movsb, rep stosb). no_builtin: the compiler mustn't make a loop here into a call to
   memcpy, which would be this. */

typedef __m128i V;
#define LOAD(p) _mm_loadu_si128((const V *)(p))
#define STORE(p, v) _mm_storeu_si128((V *)(p), (v))

/* whether the processor (and Windows) can do AVX2, asked once */
static int avx2_known = -1;
static int avx2(void) {
    if (avx2_known < 0) {
        unsigned a, b, c, d, low, high;
        int yes = 0;
        __asm__("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(1), "c"(0));
        if ((c & (1u << 27)) && (c & (1u << 28))) {   /* (OSXSAVE and AVX) */
            __asm__("xgetbv" : "=a"(low), "=d"(high) : "c"(0));
            if ((low & 6) == 6) {   /* (Windows keeps the 32-byte registers) */
                __asm__("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(7), "c"(0));
                yes = (b >> 5) & 1;
            }
        }
        avx2_known = yes;
    }
    return avx2_known;
}

/* More than 64 bytes, front to back: 2048 or more by the processor's own (byte by byte as far as overlapping goes,
   whatever it does inside); fewer 64 at a time in 32-byte registers, or 32 at a time in 16-byte ones on a
   processor without AVX2, the last ones read first. Called through copy_more, set once to the one for this
   processor: so memcpy ends in a jump to it, and saves no registers for the small copies. */
static inline void *large(void *d, const void *s, size_t n) {
    /* (rdi and rsi are the caller's to keep, on Windows: kept in r10 and r11 here, so the function needn't) */
    __asm__ volatile("movq %%rdi, %%r10\n\tmovq %%rsi, %%r11\n\tmovq %%rax, %%rdi\n\tmovq %%rdx, %%rsi\n\t"
                     "rep movsb\n\tmovq %%r10, %%rdi\n\tmovq %%r11, %%rsi"
                     : "+c"(n) : "a"(d), "d"(s) : "r10", "r11", "memory");
    return d;
}

__attribute__((no_builtin)) static void *copy_more_sse2(void *d, const void *from, size_t n) {
    if (n >= 2048) return large(d, from, n);
    unsigned char *to = (unsigned char *)d;
    const unsigned char *s = (const unsigned char *)from;
    const V c = LOAD(s + n - 32), e = LOAD(s + n - 16);
    unsigned char *end = to + n - 32;
    for (; to < end; to += 32, s += 32) {
        const V a = LOAD(s), b = LOAD(s + 16);
        STORE(to, a), STORE(to + 16, b);
    }
    STORE(end, c), STORE(end + 16, e);
    return d;
}

__attribute__((no_builtin, target("avx2"))) static void *copy_more_avx2(void *d, const void *from, size_t n) {
    unsigned char *to = (unsigned char *)d;
    const unsigned char *s = (const unsigned char *)from;
#define Y_LOAD(p) _mm256_loadu_si256((const __m256i *)(p))
#define Y_STORE(p, v) _mm256_storeu_si256((__m256i *)(p), (v))
    if (n <= 128) {   /* (all read before anything is written) */
        const __m256i a = Y_LOAD(s), b = Y_LOAD(s + 32), c = Y_LOAD(s + n - 64), e = Y_LOAD(s + n - 32);
        Y_STORE(to, a), Y_STORE(to + 32, b), Y_STORE(to + n - 64, c), Y_STORE(to + n - 32, e);
        return d;
    }
    if (n >= 2048) return large(d, from, n);
    const __m256i c = _mm256_loadu_si256((const __m256i *)(s + n - 64)),
                  e = _mm256_loadu_si256((const __m256i *)(s + n - 32));
    unsigned char *end = to + n - 64;
    for (; to < end; to += 64, s += 64) {
        const __m256i a = _mm256_loadu_si256((const __m256i *)s), b = _mm256_loadu_si256((const __m256i *)(s + 32));
        _mm256_storeu_si256((__m256i *)to, a);
        _mm256_storeu_si256((__m256i *)(to + 32), b);
    }
    _mm256_storeu_si256((__m256i *)end, c);
    _mm256_storeu_si256((__m256i *)(end + 32), e);
    return d;
}

static void *copy_more_first(void *d, const void *s, size_t n);
static void *(*volatile copy_more)(void *, const void *, size_t) = copy_more_first;
static void *copy_more_first(void *d, const void *s, size_t n) {
    copy_more = avx2() ? copy_more_avx2 : copy_more_sse2;
    return copy_more(d, s, n);
}

/* n bytes from s to d, front to back (so d may be before s, overlapping); the last 32 (or 64) read before anything
   is written. Gives back d. */
__attribute__((no_builtin, always_inline)) static inline void *copy_forward(void *dd, const void *ss, size_t n) {
    unsigned char *d = (unsigned char *)dd;
    const unsigned char *s = (const unsigned char *)ss;
    if (n <= 16) {
        if (n >= 8) {
            uint64_t a, b;
            __builtin_memcpy(&a, s, 8);
            __builtin_memcpy(&b, s + n - 8, 8);
            __builtin_memcpy(d, &a, 8);
            __builtin_memcpy(d + n - 8, &b, 8);
        } else if (n >= 4) {
            uint32_t a, b;
            __builtin_memcpy(&a, s, 4);
            __builtin_memcpy(&b, s + n - 4, 4);
            __builtin_memcpy(d, &a, 4);
            __builtin_memcpy(d + n - 4, &b, 4);
        } else if (n) {
            const unsigned char a = s[0], b = s[n / 2], c = s[n - 1];
            d[0] = a, d[n / 2] = b, d[n - 1] = c;
        }
        return dd;
    }
    if (n <= 32) {
        const V a = LOAD(s), b = LOAD(s + n - 16);
        STORE(d, a), STORE(d + n - 16, b);
        return dd;
    }
    if (n <= 64) {
        const V a = LOAD(s), b = LOAD(s + 16), c = LOAD(s + n - 32), e = LOAD(s + n - 16);
        STORE(d, a), STORE(d + 16, b), STORE(d + n - 32, c), STORE(d + n - 16, e);
        return dd;
    }
    return copy_more(dd, ss, n);
}

void *alk_memcpy(void *d, const void *s, size_t n) __asm__("memcpy");
__attribute__((no_builtin)) void *alk_memcpy(void *d, const void *s, size_t n) {
    return copy_forward(d, s, n);
}
void *(*__imp_memcpy)(void *, const void *, size_t) = alk_memcpy;

/* as memcpy, and d may be after s, overlapping: then back to front (64 bytes or fewer are all read first) */
void *alk_memmove(void *d, const void *s, size_t n) __asm__("memmove");
__attribute__((no_builtin)) void *alk_memmove(void *d, const void *s, size_t n) {
    unsigned char *to = (unsigned char *)d;
    const unsigned char *from = (const unsigned char *)s;
    if (n <= 64 || (uintptr_t)to - (uintptr_t)from >= n) {
        copy_forward(to, from, n);
        return d;
    }
    const V a = LOAD(from), b = LOAD(from + 16);
    for (size_t left = n; left > 32; left -= 32) {
        const V c = LOAD(from + left - 32), e = LOAD(from + left - 16);
        STORE(to + left - 32, c), STORE(to + left - 16, e);
    }
    STORE(to, a), STORE(to + 16, b);
    return d;
}
void *(*__imp_memmove)(void *, const void *, size_t) = alk_memmove;

static inline void fill_large(unsigned char *p, int c, size_t n) {   /* (rdi kept as large keeps it) */
    __asm__ volatile("movq %%rdi, %%r10\n\tmovq %%rdx, %%rdi\n\trep stosb\n\tmovq %%r10, %%rdi"
                     : "+c"(n) : "a"(c), "d"(p) : "r10", "memory");
}

void *alk_memset(void *d, int c, size_t n) __asm__("memset");
__attribute__((no_builtin)) void *alk_memset(void *d, int c, size_t n) {
    unsigned char *p = (unsigned char *)d;
    const uint64_t eight = 0x0101010101010101ull * (unsigned char)c;
    if (n <= 16) {
        if (n >= 8) {
            __builtin_memcpy(p, &eight, 8);
            __builtin_memcpy(p + n - 8, &eight, 8);
        } else if (n >= 4) {
            __builtin_memcpy(p, &eight, 4);
            __builtin_memcpy(p + n - 4, &eight, 4);
        } else if (n) {
            p[0] = p[n / 2] = p[n - 1] = (unsigned char)c;
        }
        return d;
    }
    if (n >= 2048) {
        fill_large(p, c, n);
        return d;
    }
    const V v = _mm_set1_epi8((char)c);
    if (n <= 32) {
        STORE(p, v), STORE(p + n - 16, v);
        return d;
    }
    unsigned char *end = p + n - 32;
    for (; p < end; p += 32) STORE(p, v), STORE(p + 16, v);
    STORE(end, v), STORE(end + 16, v);
    return d;
}
void *(*__imp_memset)(void *, int, size_t) = alk_memset;

/* as Windows' memcmp: -1, 0 or 1, by the first byte that differs (8 at a time, read as big-endian numbers, so the
   first differing byte decides) */
int alk_memcmp(const void *a, const void *b, size_t n) __asm__("memcmp");
__attribute__((no_builtin)) int alk_memcmp(const void *a, const void *b, size_t n) {
    const unsigned char *x = (const unsigned char *)a, *y = (const unsigned char *)b;
    if (!n) return 0;
    if (x[0] != y[0]) return x[0] < y[0] ? -1 : 1;   /* (most often where two different keys differ) */
    if (n >= 8) {
        for (size_t at = 0;; at += 8) {
            if (at > n - 8) at = n - 8;   /* (the last 8, overlapping ones already found the same) */
            uint64_t u, v;
            __builtin_memcpy(&u, x + at, 8);
            __builtin_memcpy(&v, y + at, 8);
            if (u != v) return __builtin_bswap64(u) < __builtin_bswap64(v) ? -1 : 1;
            if (at == n - 8) return 0;
        }
    }
    if (n >= 4) {
        uint32_t u, v;
        __builtin_memcpy(&u, x, 4);
        __builtin_memcpy(&v, y, 4);
        if (u == v) {
            __builtin_memcpy(&u, x + n - 4, 4);
            __builtin_memcpy(&v, y + n - 4, 4);
            if (u == v) return 0;
        }
        return __builtin_bswap32(u) < __builtin_bswap32(v) ? -1 : 1;
    }
    for (size_t i = 0; i < n; i++)
        if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
}
int (*__imp_memcmp)(const void *, const void *, size_t) = alk_memcmp;

/* the length of s, 16 characters at a time, aligned as strchr's */
size_t alk_strlen(const char *s) __asm__("strlen");
__attribute__((no_builtin)) size_t alk_strlen(const char *s) {
    const unsigned skip = (unsigned)((uintptr_t)s & 15);
    const char *block = s - skip;
    const V zero = _mm_setzero_si128();
    unsigned end = (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(_mm_load_si128((const V *)block), zero)) >> skip;
    if (end) return __builtin_ctz(end);
    for (block += 16;; block += 16) {
        end = (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(_mm_load_si128((const V *)block), zero));
        if (end) return (size_t)(block - s) + __builtin_ctz(end);
    }
}
size_t (*__imp_strlen)(const char *) = alk_strlen;

/* the first c in the n bytes at s, 16 at a time (the first 16 read from the aligned place at or before s, so no read
   crosses into another page) */
void *alk_memchr(const void *s, int c, size_t n) __asm__("memchr");
void *alk_memchr(const void *s, int c, size_t n) {
    if (!n) return NULL;
    const unsigned char *p = (const unsigned char *)s;
    const unsigned skip = (unsigned)((uintptr_t)p & 15);
    const unsigned char *block = p - skip;
    const __m128i needle = _mm_set1_epi8((char)c);
    unsigned found = (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(_mm_load_si128((const __m128i *)block), needle))
                     >> skip;
    if (found) {
        const unsigned at = (unsigned)__builtin_ctz(found);
        return at < n ? (void *)(p + at) : NULL;
    }
    if (n <= 16 - skip) return NULL;
    n -= 16 - skip;
    for (block += 16; n >= 16; block += 16, n -= 16) {
        found = (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(_mm_load_si128((const __m128i *)block), needle));
        if (found) return (void *)(block + __builtin_ctz(found));
    }
    if (!n) return NULL;
    found = (unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(_mm_load_si128((const __m128i *)block), needle))
            & ((1u << n) - 1);
    return found ? (void *)(block + __builtin_ctz(found)) : NULL;
}
void *(*__imp_memchr)(const void *, int, size_t) = alk_memchr;

/* the first character of s that is in accept */
char *alk_strpbrk(const char *s, const char *accept) __asm__("strpbrk");
char *alk_strpbrk(const char *s, const char *accept) {
    uint64_t in[4] = {0, 0, 0, 0};
    for (const unsigned char *a = (const unsigned char *)accept; *a; a++) in[*a >> 6] |= 1ull << (*a & 63);
    for (const unsigned char *p = (const unsigned char *)s; *p; p++)
        if (in[*p >> 6] >> (*p & 63) & 1) return (char *)p;
    return NULL;
}
char *(*__imp_strpbrk)(const char *, const char *) = alk_strpbrk;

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
