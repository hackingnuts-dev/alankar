/* The automation pillar: what its other files share. Values given and made, text in UTF-8 and UTF-16, growing
   text, and reading the person's answer to a question. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif  /* (on Linux, msvc_names.h, which every bridge built for Linux includes first, has the two conversions below) */

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "automation.h"

char *au_text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

int au_fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[4000];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = au_text(said, alloc);
    return 1;
}

List *au_list(int64_t capacity, Alloc alloc) {
    List *list = (List *)alloc(sizeof(List));
    list->length = 0;
    list->capacity = capacity > 4 ? capacity : 4;
    list->items = (int64_t *)alloc(list->capacity * 8);
    return list;
}

void au_push(List *list, int64_t item, Alloc alloc) {
    if (list->length == list->capacity) {
        int64_t *bigger = (int64_t *)alloc(list->capacity * 2 * 8);
        memcpy(bigger, list->items, (size_t)list->length * 8);
        list->items = bigger;
        list->capacity *= 2;
    }
    list->items[list->length++] = item;
}

wchar_t *au_wide(const char *utf8) {
    int n = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, NULL, 0);
    wchar_t *wide = (wchar_t *)malloc((size_t)(n > 0 ? n : 1) * sizeof(wchar_t));
    if (n <= 0 || !MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wide, n)) wide[0] = 0;
    return wide;
}

char *au_utf8(const wchar_t *wide, int length) {
    int n = WideCharToMultiByte(CP_UTF8, 0, wide, length, NULL, 0, NULL, NULL);
    char *out = (char *)malloc((size_t)n + 1);
    WideCharToMultiByte(CP_UTF8, 0, wide, length, out, n, NULL, NULL);
    out[n] = 0;
    return out;
}

int au_agreed(const char *answer) {
    char word[16];
    size_t n = 0;
    while (*answer && isspace((unsigned char)*answer)) answer++;
    while (*answer && n + 1 < sizeof word) word[n++] = (char)tolower((unsigned char)*answer++);
    while (n && isspace((unsigned char)word[n - 1])) n--;
    word[n] = 0;
    if (!strcmp(word, "yes") || !strcmp(word, "y")) return 1;
    if (!strcmp(word, "all")) return 2;
    return 0;
}

void au_put(AuText *t, const char *s) {
    size_t n = strlen(s);
    if (t->length + n + 1 > t->room) {
        t->room = (t->length + n + 1) * 2 + 256;
        t->text = (char *)realloc(t->text, t->room);
    }
    memcpy(t->text + t->length, s, n + 1);
    t->length += n;
}

void au_putf(AuText *t, const char *format, ...) {
    char buffer[4096];
    va_list args;
    va_start(args, format);
    vsnprintf(buffer, sizeof buffer, format, args);
    va_end(args);
    au_put(t, buffer);
}
