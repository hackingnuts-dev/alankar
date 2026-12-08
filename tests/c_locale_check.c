/* alankar/backend/c_locale.c against Windows' own ucrtbase.dll, in the C locale: every character class and case
   function for -1000 to 1000, and strchr, _stricmp and _strnicmp on many strings (at every alignment, with
   characters past 127). This program is linked by Zig with c_locale's object, so its tolower is Alankar's; Windows'
   is taken by name from ucrtbase.dll. Prints "same", or the first difference. (tests/test_zig_windows.py) */
#include <ctype.h>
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
    printf("same\n");
    return 0;
}
