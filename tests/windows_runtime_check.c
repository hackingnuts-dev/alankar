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

int main(void) {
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
    find their_strchr = (find)GetProcAddress(ucrt, "strchr");
    compare their_stricmp = (compare)GetProcAddress(ucrt, "_stricmp");
    compare_n their_strnicmp = (compare_n)GetProcAddress(ucrt, "_strnicmp");
    if (their_strchr == strchr || their_stricmp == _stricmp || their_strnicmp == _strnicmp) {
        printf("strchr, _stricmp or _strnicmp is Windows' own, not Alankar's\n");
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
        if (strchr(s, c) != their_strchr(s, c)) { printf("strchr(\"%s\", %d)\n", s, c); return 1; }
        if (_stricmp(s, t) != their_stricmp(s, t)) { printf("_stricmp(\"%s\", \"%s\")\n", s, t); return 1; }
        size_t count = (size_t)(random_character() % 80);
        if (_strnicmp(s, t, count) != their_strnicmp(s, t, count)) {
            printf("_strnicmp(\"%s\", \"%s\", %zu)\n", s, t, count);
            return 1;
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
