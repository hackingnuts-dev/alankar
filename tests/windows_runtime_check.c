/* alankar/backend/windows_runtime.c against Windows' own ucrtbase.dll, in the C locale: every character class and
   case function for -1000 to 1000, and strchr, _stricmp and _strnicmp on many strings (at every alignment, with
   characters past 127); sincos against Windows' sin and cos; and the maths the program takes (from Windows, by
   windows_c_functions' import library) against Windows', to the last bit. This program is linked as Zig links one,
   so its tolower is Alankar's; Windows' is taken by name from ucrtbase.dll. Prints "same", or the first
   difference. (tests/test_zig_windows.py) */
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <windows.h>

typedef int (*one)(int);
typedef char *(*find)(const char *, int);
typedef int (*compare)(const char *, const char *);
typedef int (*compare_n)(const char *, const char *, size_t);

static unsigned next = 12345;
static unsigned char random_character(void) {
    next = next * 1103515245u + 12345u;
    unsigned r = (next >> 16) & 0xff;
    return (unsigned char)(r < 128 ? "aAbBzZ09 -_:;\t"[r % 14] : r);   /* (mostly the ones that matter) */
}

/* a byte at a time, never Alankar's memcpy or memcmp (no_builtin: the compiler mustn't make them calls of those) */
__attribute__((no_builtin)) static void plain_copy(unsigned char *d, const unsigned char *s, size_t n) {
    for (volatile size_t i = 0; i < n; i++) d[i] = s[i];
}
__attribute__((no_builtin)) static int plain_same(const unsigned char *a, const unsigned char *b, size_t n) {
    for (volatile size_t i = 0; i < n; i++)
        if (a[i] != b[i]) return 0;
    return 1;
}

__attribute__((no_builtin)) int main(void) {   /* (its loops stay loops: see plain_copy) */
    HMODULE ucrt = LoadLibraryA("ucrtbase.dll");
    struct { const char *name; one ours; } classes[] = {
        {"isalpha", isalpha}, {"isupper", isupper}, {"islower", islower}, {"isdigit", isdigit},
        {"isxdigit", isxdigit}, {"isspace", isspace}, {"ispunct", ispunct}, {"isalnum", isalnum},
        {"isprint", isprint}, {"isgraph", isgraph}, {"iscntrl", iscntrl}, {"isblank", isblank},
        {"tolower", tolower}, {"toupper", toupper}};
    for (size_t n = 0; n < sizeof classes / sizeof *classes; n++) {
        one theirs = (one)GetProcAddress(ucrt, classes[n].name);
        if (classes[n].ours == theirs) { printf("%s is Windows' own, not Alankar's\n", classes[n].name); return 1; }
        for (int c = -1000; c <= 1000; c++)
            if (classes[n].ours(c) != theirs(c)) {
                printf("%s(%d): %d, Windows' %d\n", classes[n].name, c, classes[n].ours(c), theirs(c));
                return 1;
            }
    }
    /* (Alankar's taken through pointers too, so the compiler can't work any of them out itself) */
    find volatile our_strchr = strchr;
    compare volatile our_stricmp = _stricmp;
    compare_n volatile our_strnicmp = _strnicmp;
    void *(*volatile our_memchr)(const void *, int, size_t) = memchr;
    char *(*volatile our_strpbrk)(const char *, const char *) = strpbrk;
    find their_strchr = (find)GetProcAddress(ucrt, "strchr");
    compare their_stricmp = (compare)GetProcAddress(ucrt, "_stricmp");
    compare_n their_strnicmp = (compare_n)GetProcAddress(ucrt, "_strnicmp");
    void *(*their_memchr)(const void *, int, size_t) = (void *(*)(const void *, int, size_t))GetProcAddress(ucrt,
                                                                                                         "memchr");
    char *(*their_strpbrk)(const char *, const char *) = (char *(*)(const char *, const char *))GetProcAddress(
        ucrt, "strpbrk");
    if (their_strchr == our_strchr || their_stricmp == our_stricmp ||
        their_strnicmp == our_strnicmp || their_memchr == our_memchr ||
        their_strpbrk == our_strpbrk) {
        printf("one of the string functions is Windows' own, not Alankar's\n");
        return 1;
    }
    static char a[200], b[200];
    for (int round = 0; round < 200000; round++) {
        int start = round % 16, length = (int)(random_character() % 70);
        for (int i = 0; i < length; i++) a[start + i] = (char)random_character();
        a[start + length] = 0;
        memcpy(b, a, sizeof a);
        if (round & 1) b[start + random_character() % (length + 1)] = (char)random_character();
        const char *s = a + start, *t = b + start;
        int c = round % 3 == 0 ? 0 : (round % 3 == 1 ? (signed char)random_character() : random_character());
        if (our_strchr(s, c) != their_strchr(s, c)) { printf("strchr(\"%s\", %d)\n", s, c); return 1; }
        if (our_stricmp(s, t) != their_stricmp(s, t)) { printf("_stricmp(\"%s\", \"%s\")\n", s, t); return 1; }
        size_t count = (size_t)(random_character() % 80);
        if (our_strnicmp(s, t, count) != their_strnicmp(s, t, count)) {
            printf("_strnicmp(\"%s\", \"%s\", %zu)\n", s, t, count);
            return 1;
        }
        /* (memchr past the end of s too: it doesn't stop at a 0) */
        if (our_memchr(s, c, count) != their_memchr(s, c, count)) {
            printf("memchr(\"%s\", %d, %zu)\n", s, c, count);
            return 1;
        }
        char accept[4] = {(char)random_character(), (char)random_character(), (char)(round % 5 ? c : 0), 0};
        if (our_strpbrk(s, accept) != their_strpbrk(s, accept)) {
            printf("strpbrk(\"%s\", \"%s\")\n", s, accept);
            return 1;
        }
    }
    /* memcpy, memmove, memset, memcmp and strlen: every size to 300 (and a few large ones), every alignment, moves
       overlapping both ways, against a byte at a time (and memcmp and strlen against Windows') */
    void *(*volatile our_memcpy)(void *, const void *, size_t) = memcpy;
    void *(*volatile our_memmove)(void *, const void *, size_t) = memmove;
    void *(*volatile our_memset)(void *, int, size_t) = memset;
    int (*volatile our_memcmp)(const void *, const void *, size_t) = memcmp;
    size_t (*volatile our_strlen)(const char *) = strlen;
    int (*their_memcmp)(const void *, const void *, size_t) =
        (int (*)(const void *, const void *, size_t))GetProcAddress(ucrt, "memcmp");
    size_t (*their_strlen)(const char *) = (size_t (*)(const char *))GetProcAddress(ucrt, "strlen");
    if (our_memcpy == (void *)GetProcAddress(ucrt, "memcpy") || our_memcmp == their_memcmp ||
        our_strlen == their_strlen) {
        printf("memcpy, memcmp or strlen is Windows' own, not Alankar's\n");
        return 1;
    }
    static unsigned char m[12000], want[12000], other[12000];
    static const size_t large[] = {2047, 2048, 2049, 4096, 5000};
    for (size_t k = 0; k < 301 + sizeof large / sizeof *large; k++) {
        const size_t n = k < 301 ? k : large[k - 301], span = n < 301 ? 800 : sizeof m;   /* (the bytes looked at) */
        for (size_t from = 0; from < 16; from += k < 301 ? 1 : 5)
            for (size_t to = 0; to < 16; to += k < 301 ? 1 : 7) {
                for (size_t i = 0; i < span; i++) m[i] = (unsigned char)(i * 7 + 3);
                plain_copy(want, m, span);   /* (the expected: a byte at a time) */
                for (size_t i = 0; i < n; i++) want[span / 2 + to + i] = m[from + i];
                our_memcpy(m + span / 2 + to, m + from, n);
                if (!plain_same(m, want, span)) { printf("memcpy of %zu (%zu, %zu)\n", n, from, to); return 1; }
                /* overlapping: forward (to before from) and back (to after from) */
                for (int way = 0; way < 2; way++) {
                    const size_t s = 100 + (way ? from : from + 40), d = 100 + (way ? to + 40 : to);
                    for (size_t i = 0; i < span; i++) m[i] = (unsigned char)(i * 13 + 1);
                    plain_copy(want, m, span);
                    unsigned char *copy = other;
                    for (size_t i = 0; i < n; i++) copy[i] = m[s + i];
                    for (size_t i = 0; i < n; i++) want[d + i] = copy[i];
                    our_memmove(m + d, m + s, n);
                    if (!plain_same(m, want, span)) {
                        printf("memmove of %zu (%zu to %zu)\n", n, s, d);
                        return 1;
                    }
                }
                for (size_t i = 0; i < span; i++) m[i] = 0x5a;
                plain_copy(want, m, span);
                for (size_t i = 0; i < n; i++) want[to + i] = 0xc3;
                our_memset(m + to, 0x1c3, n);   /* (only the low byte counts) */
                if (!plain_same(m, want, span)) { printf("memset of %zu at %zu\n", n, to); return 1; }
                /* memcmp: the same, then one byte made bigger or smaller, at the start, middle and end */
                for (size_t i = 0; i < n; i++) m[from + i] = other[to + i] = (unsigned char)(i * 31 + n);
                if (our_memcmp(m + from, other + to, n) != their_memcmp(m + from, other + to, n)) {
                    printf("memcmp of %zu, the same\n", n);
                    return 1;
                }
                for (size_t at = 0; n && at < n; at += n / 3 + 1)
                    for (int up = 0; up < 2; up++) {
                        const unsigned char keep = other[to + at];
                        other[to + at] = (unsigned char)(keep + (up ? 1 : 255));
                        if (our_memcmp(m + from, other + to, n) != their_memcmp(m + from, other + to, n)) {
                            printf("memcmp of %zu, differing at %zu\n", n, at);
                            return 1;
                        }
                        other[to + at] = keep;
                    }
                if (n < 301) {
                    for (size_t i = 0; i < n; i++) m[from + i] = (unsigned char)(1 + (i % 250));
                    m[from + n] = 0;
                    if (our_strlen((char *)m + from) != their_strlen((char *)m + from)) {
                        printf("strlen of %zu at %zu\n", n, from);
                        return 1;
                    }
                }
            }
    }
    typedef double (*maths)(double);
    typedef double (*maths2)(double, double);
    maths their_sin = (maths)GetProcAddress(ucrt, "sin"), their_cos = (maths)GetProcAddress(ucrt, "cos");
    struct { const char *name; maths ours; } ones[] = {
        {"atan", atan}, {"asin", asin}, {"acos", acos}, {"tanh", tanh}, {"cbrt", cbrt}, {"expm1", expm1},
        {"log1p", log1p}, {"erf", erf}, {"sin", sin}, {"exp", exp}};
    struct { const char *name; maths2 ours; } twos[] = {{"atan2", atan2}, {"pow", pow}, {"hypot", hypot}};
    for (int i = 0; i < 100000; i++) {
        volatile double vx = (i - 50000) * 0.000731 + i * 1e-9, vy = 0.37 + (i % 977) * 0.0113;
        double x = vx, y = vy, s, c;
        sincos(x, &s, &c);   /* (Alankar's: windows_runtime.c) */
        if (s != their_sin(x) || c != their_cos(x)) { printf("sincos(%.17g)\n", x); return 1; }
        double small = x / 40;   /* (asin, acos: -1 to 1) */
        for (size_t n = 0; n < sizeof ones / sizeof *ones; n++) {
            double at = n == 1 || n == 2 ? small : x;
            maths theirs = (maths)GetProcAddress(ucrt, ones[n].name);
            double a = ones[n].ours(at), b = theirs(at);
            if (memcmp(&a, &b, sizeof a)) { printf("%s(%.17g): %.17g, Windows' %.17g\n", ones[n].name, at, a, b); return 1; }
        }
        for (size_t n = 0; n < sizeof twos / sizeof *twos; n++) {
            maths2 theirs = (maths2)GetProcAddress(ucrt, twos[n].name);
            double a = twos[n].ours(y, x), b = theirs(y, x);
            if (memcmp(&a, &b, sizeof a)) { printf("%s(%.17g, %.17g)\n", twos[n].name, y, x); return 1; }
        }
    }
    printf("same\n");
    return 0;
}
