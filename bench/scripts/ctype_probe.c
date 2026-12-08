/* What Windows' ucrtbase.dll gives for each character class and case function, in the C locale, for -1..255. */
#include <stdio.h>
#include <windows.h>

typedef int (*one)(int);
static const char *names[] = {"isalpha", "isupper", "islower", "isdigit", "isxdigit", "isspace", "ispunct",
                              "isalnum", "isprint", "isgraph", "iscntrl", "isblank", "tolower", "toupper"};

int main(void) {
    HMODULE ucrt = LoadLibraryA("ucrtbase.dll");
    for (int n = 0; n < (int)(sizeof names / sizeof *names); n++) {
        one f = (one)GetProcAddress(ucrt, names[n]);
        printf("%s", names[n]);
        for (int c = -1; c < 256; c++) printf(" %d", f(c));
        printf("\n");
    }
    return 0;
}
