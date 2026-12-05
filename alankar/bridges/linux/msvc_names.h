/* The C library's functions under the names Microsoft's C library gives them, for the bridges built for Linux.

   The pillars' bridges were written for Microsoft's compiler, which names some standard functions its own way
   (_stricmp for strcasecmp, gmtime_s with its arguments the other way round). Every bridge built for Linux
   includes this first (alankar/bridges/linux: compile_bridge), so the same C works on both. */

#ifndef ALANKAR_MSVC_NAMES_H
#define ALANKAR_MSVC_NAMES_H

#ifndef _WIN32
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>

/* __declspec(dllexport) and its kind: a static Linux program has nothing to export or import. */
#define __declspec(what) ALANKAR_DECLSPEC_##what
#define ALANKAR_DECLSPEC_dllexport
#define ALANKAR_DECLSPEC_dllimport
#define ALANKAR_DECLSPEC_thread _Thread_local

#define _stricmp strcasecmp
#define _strnicmp strncasecmp
#define _strdup strdup
#define strtok_s strtok_r
#define _fseeki64 fseeko
#define _ftelli64 ftello
#define _strtoi64 strtoll
#define _strtoui64 strtoull
#define _atoi64 atoll
#define _mkgmtime timegm

/* Wide text, for the bridges that keep file names as Windows does (UTF-16 there; on Linux a wchar_t holds a whole
   character, and file names are UTF-8). */
#include <wchar.h>
#ifndef MAX_PATH
#define MAX_PATH 4096
#endif
#define CP_UTF8 65001
#define _snwprintf swprintf

static inline size_t alankar_utf8_put(unsigned long c, char *out) {
    if (c < 0x80) { out[0] = (char)c; return 1; }
    if (c < 0x800) { out[0] = (char)(0xC0 | c >> 6); out[1] = (char)(0x80 | (c & 63)); return 2; }
    if (c < 0x10000) {
        out[0] = (char)(0xE0 | c >> 12); out[1] = (char)(0x80 | (c >> 6 & 63)); out[2] = (char)(0x80 | (c & 63));
        return 3;
    }
    out[0] = (char)(0xF0 | c >> 18); out[1] = (char)(0x80 | (c >> 12 & 63));
    out[2] = (char)(0x80 | (c >> 6 & 63)); out[3] = (char)(0x80 | (c & 63));
    return 4;
}

/* Microsoft's: count characters of wide (-1: up to its 0, which is made too) as UTF-8 into out (room bytes; with
   no room, how many bytes it would take) */
static inline int WideCharToMultiByte(unsigned page, unsigned flags, const wchar_t *wide, int count, char *out,
                                      int room, const char *unused, int *unused_too) {
    (void)page; (void)flags; (void)unused; (void)unused_too;
    int made = 0;
    char four[4];
    for (int i = 0; count < 0 ? 1 : i < count; i++) {
        size_t n = alankar_utf8_put((unsigned long)wide[i], four);
        if (room) {
            if (made + (int)n > room) return 0;
            memcpy(out + made, four, n);
        }
        made += (int)n;
        if (count < 0 && !wide[i]) break;
    }
    return made;
}

/* Microsoft's: count bytes of UTF-8 (-1: up to its 0, which is made too) as wide characters into out (room of
   them; with no room, how many it would take) */
static inline int MultiByteToWideChar(unsigned page, unsigned flags, const char *utf8, int count, wchar_t *out,
                                      int room) {
    (void)page; (void)flags;
    const unsigned char *s = (const unsigned char *)utf8;
    int made = 0, i = 0;
    for (;;) {
        if (count >= 0 && i >= count) break;
        unsigned long c = s[i];
        int more = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
        c = more == 3 ? c & 7 : more == 2 ? c & 15 : more == 1 ? c & 31 : c;
        i++;
        for (int k = 0; k < more && s[i] && (count < 0 || i < count); k++) c = c << 6 | (s[i++] & 63);
        if (room) {
            if (made >= room) return 0;
            out[made] = (wchar_t)c;
        }
        made++;
        if (count < 0 && c == 0) break;
    }
    return made;
}

static inline FILE *_wfopen(const wchar_t *name, const wchar_t *how) {
    char path[MAX_PATH * 4], mode[8];
    if (!WideCharToMultiByte(CP_UTF8, 0, name, -1, path, (int)sizeof path, NULL, NULL)) return NULL;
    int i = 0;
    for (; how[i] && i < 7; i++) mode[i] = (char)how[i];
    mode[i] = 0;
    return fopen(path, mode);
}

/* Microsoft's gmtime_s takes the parts first, and gives back 0 when it worked. */
static inline int alankar_gmtime_s(struct tm *parts, const time_t *when) {
    return gmtime_r(when, parts) ? 0 : 1;
}
#define gmtime_s alankar_gmtime_s

#endif
#endif
