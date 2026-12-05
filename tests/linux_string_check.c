/* alankar/bridges/linux/windows_api.c's own strstr, strcspn and strlen, checked against the plainest way of doing
   the same (tests/test_linux.py builds this with it, for Linux, and runs it there). Random texts from a small
   alphabet, so parts are found often, at every alignment: the functions read eight bytes at a time. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

char *alk_strstr(const char *text, const char *part);
size_t alk_strcspn(const char *text, const char *stops);
size_t alk_strlen(const char *text);

static const char *plain_strstr(const char *text, const char *part) {
    size_t n = strlen(part);
    for (;; text++) {
        if (strncmp(text, part, n) == 0) return text;
        if (*text == 0) return NULL;
    }
}

static size_t plain_strcspn(const char *text, const char *stops) {
    size_t i = 0;
    for (; text[i] && !strchr(stops, text[i]); i++) {}
    return i;
}

static uint64_t seed = 88172645463325252ULL;
static unsigned next(unsigned below) { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return seed % below; }

int alk_program_main(void) {
    static const char letters[] = "ab\n\r,\xc3\xa9";  /* (é as its two bytes) */
    char buffer[128], part[8], stops[6];
    long checked = 0;
    for (int round = 0; round < 200000; round++) {
        int start = next(16), length = next(100);
        char *text = buffer + start;
        for (int i = 0; i < length; i++) text[i] = letters[next(sizeof letters - 1)];
        text[length] = 0;
        int part_length = next(5);
        for (int i = 0; i < part_length; i++) part[i] = letters[next(sizeof letters - 1)];
        part[part_length] = 0;
        int stop_count = next(4);
        for (int i = 0; i < stop_count; i++) stops[i] = letters[next(sizeof letters - 1)];
        stops[stop_count] = 0;
        if (alk_strstr(text, part) != plain_strstr(text, part)) {
            printf("strstr differs: [%s] in [%s]\n", part, text);
            return 1;
        }
        if (alk_strcspn(text, stops) != plain_strcspn(text, stops)) {
            printf("strcspn differs: [%s] in [%s]\n", stops, text);
            return 1;
        }
        if (alk_strlen(text) != (size_t)length) {
            printf("strlen differs: [%s]\n", text);
            return 1;
        }
        checked += 3;
    }
    printf("%ld checks\n", checked);
    return 0;
}
