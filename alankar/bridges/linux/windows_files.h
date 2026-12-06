/* Windows' wide-text file functions, made from POSIX's, for the bridges built for Linux that find their files the
   Windows way (the vision pillar's pictures and models, the signals pillar's sound model). Included by those bridges
   themselves, only when they aren't built for Windows, after msvc_names.h (which every bridge built for Linux has
   first, with MultiByteToWideChar, WideCharToMultiByte and _wfopen).

   On Windows a file name is wide text (UTF-16), and ONNX Runtime takes a model's path as one; on Linux file names
   are UTF-8, and so is the path ONNX Runtime takes (ORT_PATH turns one into the other). */

#ifndef ALANKAR_WINDOWS_FILES_H
#define ALANKAR_WINDOWS_FILES_H

#include <stdarg.h>
#include <stdint.h>
#include <sys/stat.h>
#include <unistd.h>
#include <wchar.h>

typedef uint32_t DWORD;
#define INVALID_FILE_ATTRIBUTES 0xFFFFFFFFu
#define ORT_LIBRARY "libonnxruntime.so.1"  /* (onnxruntime.dll on Windows: the library placed next to the program) */

/* wide text as a UTF-8 file name (kept until the next call on this thread; "" if it is too long) */
static inline const char *alankar_utf8_path(const wchar_t *wide) {
    static _Thread_local char path[MAX_PATH * 4];
    if (!WideCharToMultiByte(CP_UTF8, 0, wide, -1, path, (int)sizeof path, NULL, NULL)) path[0] = 0;
    return path;
}
#define ORT_PATH(wide) alankar_utf8_path(wide)

static inline DWORD GetFileAttributesW(const wchar_t *wide) {
    struct stat about;
    if (stat(alankar_utf8_path(wide), &about)) return INVALID_FILE_ATTRIBUTES;
    return S_ISDIR(about.st_mode) ? 0x10u /* (FILE_ATTRIBUTE_DIRECTORY) */ : 0x80u /* (FILE_ATTRIBUTE_NORMAL) */;
}

/* the program's own path, as wide text (module: always the program's); its length, or 0 */
static inline DWORD GetModuleFileNameW(void *module, wchar_t *out, DWORD size) {
    (void)module;
    char path[MAX_PATH];
    ssize_t n = readlink("/proc/self/exe", path, sizeof path - 1);
    if (n <= 0 || !size) return 0;
    path[n] = 0;
    int made = MultiByteToWideChar(CP_UTF8, 0, path, -1, out, (int)size);
    return made > 0 ? (DWORD)(made - 1) : 0;
}

/* Microsoft's swprintf, where %s in a wide format is wide text (%ls in C's own) */
static inline int alankar_swprintf(wchar_t *out, size_t size, const wchar_t *format, ...) {
    wchar_t own[512];
    size_t j = 0;
    for (size_t i = 0; format[i] && j + 3 < sizeof own / sizeof own[0]; i++) {
        own[j++] = format[i];
        if (format[i] == L'%' && format[i + 1] == L'%') own[j++] = format[++i];
        else if (format[i] == L'%' && format[i + 1] == L's') own[j++] = L'l';
    }
    own[j] = 0;
    va_list args;
    va_start(args, format);
    int made = vswprintf(out, size, own, args);
    va_end(args);
    return made;
}
#define swprintf alankar_swprintf

#endif
