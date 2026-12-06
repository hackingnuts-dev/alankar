/* The Windows functions Alankar's runtime calls, for programs built for Linux (x86-64).

   Alankar makes the same LLVM IR for Windows and for Linux: its runtime calls a small part of Windows (writing to
   the console, files, threads, locks, the time, the words after the program's name, ...). On Linux, this file is
   that part of Windows, written with the C library (musl, from Zig) and Linux itself, so a program does the same
   thing on both. It is linked into every program built for Linux; the program stays one file, needing nothing
   installed (musl is linked in too).

   What each function gives back, and the values it is given, follow Microsoft's documentation, for what the
   runtime uses (not every flag each takes). Text: Windows' "wide" functions take UTF-16; here, as there, it is
   turned into UTF-8 for the system, and back.

   Alankar's own code (MIT, like Alankar). */

#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/futex.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

typedef uint16_t wchar16;
typedef uint32_t DWORD;
typedef int32_t BOOL;

#define INVALID_HANDLE ((void *)(intptr_t)-1)
#define STACK_SIZE ((size_t)256 << 20)  /* as Windows programs get (link /STACK): for sentences that use themselves */
#define GUARD_SIZE ((size_t)64 << 10)

/* --- text: UTF-16 <-> UTF-8 ----------------------------------------------------------------------------- */

static size_t wide_length(const wchar16 *w) {
    size_t n = 0;
    while (w[n]) n++;
    return n;
}

/* UTF-8 (length bytes, or up to its 0 if length < 0) -> UTF-16; how many units (with the 0 if length < 0). */
static size_t to_wide(const char *s, long length, wchar16 *out, size_t room) {
    const unsigned char *p = (const unsigned char *)s;
    size_t end = length < 0 ? strlen(s) + 1 : (size_t)length, i = 0, n = 0;
    while (i < end) {
        uint32_t c = p[i], extra = 0;
        if (c < 0x80) extra = 0;
        else if ((c >> 5) == 6) { c &= 0x1f; extra = 1; }
        else if ((c >> 4) == 14) { c &= 0x0f; extra = 2; }
        else if ((c >> 3) == 30) { c &= 0x07; extra = 3; }
        else { c = 0xfffd; extra = 0; }
        i++;
        for (uint32_t k = 0; k < extra; k++, i++) {
            if (i >= end || (p[i] >> 6) != 2) { c = 0xfffd; break; }
            c = (c << 6) | (p[i] & 0x3f);
        }
        if (c >= 0x10000) {
            if (out && n + 1 < room) { c -= 0x10000; out[n] = 0xd800 | (c >> 10); out[n + 1] = 0xdc00 | (c & 0x3ff); }
            n += 2;
        } else {
            if (out && n < room) out[n] = (wchar16)c;
            n++;
        }
    }
    return n;
}

/* UTF-16 (length units, or up to its 0 if length < 0) -> UTF-8; how many bytes (with the 0 if length < 0). */
static size_t to_utf8(const wchar16 *w, long length, char *out, size_t room) {
    size_t end = length < 0 ? wide_length(w) + 1 : (size_t)length, n = 0;
    for (size_t i = 0; i < end; i++) {
        uint32_t c = w[i];
        if (c >= 0xd800 && c < 0xdc00 && i + 1 < end && w[i + 1] >= 0xdc00 && w[i + 1] < 0xe000)
            c = 0x10000 + ((c - 0xd800) << 10) + (w[++i] - 0xdc00);
        else if (c >= 0xd800 && c < 0xe000) c = 0xfffd;
        unsigned char b[4];
        int k;
        if (c < 0x80) { b[0] = c; k = 1; }
        else if (c < 0x800) { b[0] = 0xc0 | (c >> 6); b[1] = 0x80 | (c & 0x3f); k = 2; }
        else if (c < 0x10000) { b[0] = 0xe0 | (c >> 12); b[1] = 0x80 | ((c >> 6) & 0x3f); b[2] = 0x80 | (c & 0x3f); k = 3; }
        else { b[0] = 0xf0 | (c >> 18); b[1] = 0x80 | ((c >> 12) & 0x3f); b[2] = 0x80 | ((c >> 6) & 0x3f); b[3] = 0x80 | (c & 0x3f); k = 4; }
        for (int j = 0; j < k; j++, n++)
            if (out && n < room) out[n] = (char)b[j];
    }
    return n;
}

static char *utf8_of(const wchar16 *w) {  /* (malloc'd) */
    size_t n = to_utf8(w, -1, NULL, 0);
    char *s = malloc(n);
    to_utf8(w, -1, s, n);
    return s;
}

/* A file's or folder's name: as on Windows, a backslash is a folder separator too, so a program written on Windows
   ("work\b.csv") finds the same files on Linux. (Only names of files and folders: not commands or settings.) */
static char *path_of(const wchar16 *w) {  /* (malloc'd) */
    char *s = utf8_of(w);
    for (char *p = s; *p; p++)
        if (*p == '\\') *p = '/';
    return s;
}

static wchar16 *wide_of(const char *s) {  /* (malloc'd) */
    size_t n = to_wide(s, -1, NULL, 0);
    wchar16 *w = malloc(n * sizeof *w);
    to_wide(s, -1, w, n);
    return w;
}

int MultiByteToWideChar(unsigned page, DWORD flags, const char *s, int length, wchar16 *out, int room) {
    (void)page; (void)flags;
    size_t n = to_wide(s, length, NULL, 0);
    if (room == 0) return (int)n;
    if (n > (size_t)room) return 0;
    to_wide(s, length, out, (size_t)room);
    return (int)n;
}

int WideCharToMultiByte(unsigned page, DWORD flags, const wchar16 *w, int length, char *out, int room,
                        const char *fallback, BOOL *used) {
    (void)page; (void)flags; (void)fallback;
    if (used) *used = 0;
    size_t n = to_utf8(w, length, NULL, 0);
    if (room == 0) return (int)n;
    if (n > (size_t)room) return 0;
    to_utf8(w, length, out, (size_t)room);
    return (int)n;
}

/* --- handles: files, the console, threads ----------------------------------------------------------------- */

enum { FILE_HANDLE = 1, THREAD_HANDLE = 2 };

typedef struct Thread Thread;
typedef struct {
    int kind;
    int fd;
    Thread *thread;
} Handle;

static Handle standard[3] = {{FILE_HANDLE, 0, NULL}, {FILE_HANDLE, 1, NULL}, {FILE_HANDLE, 2, NULL}};

void *GetStdHandle(DWORD which) {
    switch ((int32_t)which) {
        case -10: return &standard[0];
        case -11: return &standard[1];
        case -12: return &standard[2];
    }
    return INVALID_HANDLE;
}

DWORD GetFileType(void *handle) {
    Handle *h = handle;
    struct stat s;
    if (!h || h == INVALID_HANDLE || h->kind != FILE_HANDLE || fstat(h->fd, &s) != 0) return 0;  /* unknown */
    if (S_ISCHR(s.st_mode)) return isatty(h->fd) ? 2 : 1;  /* a terminal is a character device ("the console") */
    if (S_ISFIFO(s.st_mode) || S_ISSOCK(s.st_mode)) return 3;
    return 1;  /* a file on disk (and /dev/null, as Windows' NUL is) */
}

BOOL GetConsoleMode(void *handle, DWORD *mode) {
    Handle *h = handle;
    if (!h || h == INVALID_HANDLE || h->kind != FILE_HANDLE || !isatty(h->fd)) return 0;
    if (mode) *mode = 0;
    return 1;
}

BOOL SetConsoleCP(unsigned page) { (void)page; return 1; }        /* (Linux terminals use UTF-8 already) */
BOOL SetConsoleOutputCP(unsigned page) { (void)page; return 1; }

BOOL WriteFile(void *handle, const void *data, DWORD size, DWORD *written, void *overlapped) {
    (void)overlapped;
    Handle *h = handle;
    DWORD done = 0;
    if (!h || h == INVALID_HANDLE || h->kind != FILE_HANDLE) { if (written) *written = 0; return 0; }
    while (done < size) {
        ssize_t n = write(h->fd, (const char *)data + done, size - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        done += (DWORD)n;
    }
    if (written) *written = done;
    return done == size;
}

BOOL ReadFile(void *handle, void *data, DWORD size, DWORD *got, void *overlapped) {
    (void)overlapped;
    Handle *h = handle;
    if (!h || h == INVALID_HANDLE || h->kind != FILE_HANDLE) { if (got) *got = 0; return 0; }
    ssize_t n;
    do n = read(h->fd, data, size); while (n < 0 && errno == EINTR);
    if (got) *got = n > 0 ? (DWORD)n : 0;
    return n >= 0;
}

#define GENERIC_READ 0x80000000u
#define GENERIC_WRITE 0x40000000u
#define FILE_APPEND_DATA 0x4u

void *CreateFileW(const wchar16 *path, DWORD access, DWORD share, void *security, DWORD disposition, DWORD flags,
                  void *template_file) {
    (void)share; (void)security; (void)flags; (void)template_file;
    char *name = path_of(path);
    int writes = (access & (GENERIC_WRITE | FILE_APPEND_DATA)) != 0, reads = (access & GENERIC_READ) != 0;
    int how = writes && reads ? O_RDWR : writes ? O_WRONLY : O_RDONLY;
    if ((access & FILE_APPEND_DATA) && !(access & GENERIC_WRITE)) how |= O_APPEND;
    switch (disposition) {
        case 1: how |= O_CREAT | O_EXCL; break;   /* CREATE_NEW */
        case 2: how |= O_CREAT | O_TRUNC; break;  /* CREATE_ALWAYS */
        case 4: how |= O_CREAT; break;            /* OPEN_ALWAYS */
        case 5: how |= O_TRUNC; break;            /* TRUNCATE_EXISTING */
        default: break;                           /* OPEN_EXISTING */
    }
    int fd = open(name, how | O_CLOEXEC, 0666);
    free(name);
    if (fd < 0) return INVALID_HANDLE;
    struct stat s;
    if (fstat(fd, &s) == 0 && S_ISDIR(s.st_mode)) { close(fd); return INVALID_HANDLE; }  /* (as Windows: a folder isn't a file) */
    Handle *h = calloc(1, sizeof *h);
    h->kind = FILE_HANDLE;
    h->fd = fd;
    return h;
}

BOOL GetFileSizeEx(void *handle, int64_t *size) {
    Handle *h = handle;
    struct stat s;
    if (!h || h == INVALID_HANDLE || h->kind != FILE_HANDLE || fstat(h->fd, &s) != 0) return 0;
    *size = s.st_size;
    return 1;
}

static void forget_thread(Thread *t);

BOOL CloseHandle(void *handle) {
    Handle *h = handle;
    if (!h || h == INVALID_HANDLE) return 0;
    if (h >= &standard[0] && h <= &standard[2]) return 1;
    if (h->kind == FILE_HANDLE) close(h->fd);
    else if (h->kind == THREAD_HANDLE) forget_thread(h->thread);
    free(h);
    return 1;
}

/* --- files and folders ---------------------------------------------------------------------------------------- */

#define ATTRIBUTE_DIRECTORY 0x10u
#define ATTRIBUTE_NORMAL 0x80u

DWORD GetFileAttributesW(const wchar16 *path) {
    char *name = path_of(path);
    struct stat s;
    int found = stat(name, &s) == 0;
    free(name);
    if (!found) return 0xFFFFFFFFu;
    return S_ISDIR(s.st_mode) ? ATTRIBUTE_DIRECTORY : ATTRIBUTE_NORMAL;
}

BOOL CreateDirectoryW(const wchar16 *path, void *security) {
    (void)security;
    char *name = path_of(path);
    int made = mkdir(name, 0777) == 0;
    free(name);
    return made;
}

BOOL DeleteFileW(const wchar16 *path) {
    char *name = path_of(path);
    struct stat s;
    int deleted = lstat(name, &s) == 0 && !S_ISDIR(s.st_mode) && unlink(name) == 0;
    free(name);
    return deleted;
}

static int copy_file(const char *from, const char *to, int fail_if_there) {
    int in = open(from, O_RDONLY | O_CLOEXEC);
    if (in < 0) return 0;
    struct stat s;
    if (fstat(in, &s) != 0 || S_ISDIR(s.st_mode)) { close(in); return 0; }
    int out = open(to, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | (fail_if_there ? O_EXCL : 0), s.st_mode & 07777);
    if (out < 0) { close(in); return 0; }
    char buffer[1 << 16];
    int ok = 1;
    for (;;) {
        ssize_t n = read(in, buffer, sizeof buffer);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { ok = 0; break; }
        if (n == 0) break;
        for (ssize_t done = 0; done < n;) {
            ssize_t w = write(out, buffer + done, (size_t)(n - done));
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) { ok = 0; break; }
            done += w;
        }
        if (!ok) break;
    }
    struct timespec times[2] = {s.st_atim, s.st_mtim};  /* (a copy keeps its dates, as Windows' does) */
    futimens(out, times);
    close(in);
    if (close(out) != 0) ok = 0;
    if (!ok) unlink(to);
    return ok;
}

BOOL CopyFileW(const wchar16 *from, const wchar16 *to, BOOL fail_if_there) {
    char *a = path_of(from), *b = path_of(to);
    int copied = copy_file(a, b, fail_if_there);
    free(a);
    free(b);
    return copied;
}

DWORD GetFullPathNameW(const wchar16 *path, DWORD room, wchar16 *out, wchar16 **file_part) {
    char *name = path_of(path), *full;
    if (name[0] == '/') full = strdup(name);
    else {
        char here[PATH_MAX];
        if (!getcwd(here, sizeof here)) strcpy(here, ".");
        full = malloc(strlen(here) + strlen(name) + 2);
        sprintf(full, "%s/%s", here, name);
    }
    free(name);
    wchar16 *wide = wide_of(full);
    free(full);
    size_t n = wide_length(wide);
    if (file_part) *file_part = NULL;
    if (n + 1 > room) { free(wide); return (DWORD)(n + 1); }  /* (how much room it needs, with its 0) */
    memcpy(out, wide, (n + 1) * sizeof *wide);
    free(wide);
    return (DWORD)n;
}

/* SHFileOperationW, for what Alankar uses it for: a file to the Recycle Bin. On Linux that is the desktop's
   Trash (freedesktop.org's Trash specification): the file goes to ~/.local/share/Trash/files, with a note of
   where it was in ~/.local/share/Trash/info, so a file manager can put it back. */
typedef struct {
    void *window;
    unsigned operation;
    const wchar16 *from;
    const wchar16 *to;
    uint16_t flags;
    BOOL aborted;
    void *names;
    const wchar16 *title;
} FileOperation;

static int make_folders(char *path) {
    for (char *p = path + 1; *p; p++)
        if (*p == '/') { *p = 0; mkdir(path, 0700); *p = '/'; }
    return mkdir(path, 0700) == 0 || errno == EEXIST;
}

static int to_trash(const char *path) {
    const char *home = getenv("XDG_DATA_HOME");
    char trash[PATH_MAX], files[PATH_MAX], info[PATH_MAX], target[PATH_MAX], note[PATH_MAX];
    if (home && *home) snprintf(trash, sizeof trash, "%s/Trash", home);
    else if (getenv("HOME")) snprintf(trash, sizeof trash, "%s/.local/share/Trash", getenv("HOME"));
    else return 0;
    snprintf(files, sizeof files, "%s/files", trash);
    snprintf(info, sizeof info, "%s/info", trash);
    if (!make_folders(files) || !make_folders(info)) return 0;
    const char *base = strrchr(path, '/') ? strrchr(path, '/') + 1 : path;
    for (int n = 0; n < 100000; n++) {
        if (n == 0) {
            snprintf(target, sizeof target, "%s/%s", files, base);
            snprintf(note, sizeof note, "%s/%s.trashinfo", info, base);
        } else {
            snprintf(target, sizeof target, "%s/%s.%d", files, base, n);
            snprintf(note, sizeof note, "%s/%s.%d.trashinfo", info, base, n);
        }
        int fd = open(note, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);  /* (claims the name) */
        if (fd < 0) continue;
        char when[32];
        time_t now = time(NULL);
        struct tm local;
        localtime_r(&now, &local);
        strftime(when, sizeof when, "%Y-%m-%dT%H:%M:%S", &local);
        dprintf(fd, "[Trash Info]\nPath=");
        for (const unsigned char *p = (const unsigned char *)path; *p; p++)  /* (written as a URL's path is) */
            if ((*p >= 'a' && *p <= 'z') || (*p >= 'A' && *p <= 'Z') || (*p >= '0' && *p <= '9') || strchr("/-_.~", *p))
                dprintf(fd, "%c", *p);
            else dprintf(fd, "%%%02X", *p);
        dprintf(fd, "\nDeletionDate=%s\n", when);
        close(fd);
        if (rename(path, target) == 0) return 1;
        if (errno == EXDEV && copy_file(path, target, 1) && unlink(path) == 0) return 1;  /* (another disk) */
        unlink(note);
        return 0;
    }
    return 0;
}

int SHFileOperationW(FileOperation *operation) {
    if (operation->operation != 3) return 1;  /* (FO_DELETE is all Alankar asks for) */
    int failed = 0;
    for (const wchar16 *w = operation->from; *w; w += wide_length(w) + 1) {
        char *name = path_of(w);
        if (!to_trash(name)) failed = 1;
        free(name);
    }
    operation->aborted = 0;
    return failed ? 0x7c : 0;
}

/* FindFirstFileW("folder\*"): the names in a folder, one by one. WIN32_FIND_DATAW, as Windows lays it out. */
typedef struct {
    DWORD attributes;
    DWORD created[2], accessed[2], written[2];
    DWORD size_high, size_low, reserved0, reserved1;
    wchar16 name[260];
    wchar16 short_name[14];
    DWORD file_type, creator_type;
    uint16_t finder_flags;
} FindData;

/* A folder's names come in the order Windows (NTFS) keeps them: by their UTF-16 letters, with small letters taken
   as capitals (a-z, and Latin-1's à-þ), so a program lists a folder the same way on both systems. (Linux's readdir
   gives them in no order at all.) */
typedef struct {
    char **names;
    size_t count, at;
    char *folder;
} Finding;

static unsigned capital(unsigned c) {
    if ((c >= 'a' && c <= 'z') || (c >= 0xE0 && c <= 0xFE && c != 0xF7)) return c - 32;
    return c;
}

static int windows_order(const void *a, const void *b) {
    wchar16 x[260], y[260];
    to_wide(*(char *const *)a, -1, x, 259);
    to_wide(*(char *const *)b, -1, y, 259);
    x[259] = y[259] = 0;
    for (size_t i = 0;; i++) {
        unsigned p = capital(x[i]), q = capital(y[i]);
        if (p != q) return p < q ? -1 : 1;
        if (!p) return 0;
    }
}

static int next_found(Finding *f, FindData *data) {
    while (f->at < f->count) {
        const char *name = f->names[f->at++];
        memset(data, 0, sizeof *data);
        char *path = malloc(strlen(f->folder) + strlen(name) + 2);
        sprintf(path, "%s/%s", f->folder, name);
        struct stat s;
        int folder = stat(path, &s) == 0 && S_ISDIR(s.st_mode);
        free(path);
        data->attributes = folder ? ATTRIBUTE_DIRECTORY : ATTRIBUTE_NORMAL;
        to_wide(name, -1, data->name, 259);
        data->name[259] = 0;
        return 1;
    }
    return 0;
}

void *FindFirstFileW(const wchar16 *pattern, FindData *data) {
    char *folder = path_of(pattern);
    size_t n = strlen(folder);
    if (n >= 2 && folder[n - 1] == '*' && (folder[n - 2] == '\\' || folder[n - 2] == '/')) folder[n - 2] = 0;
    if (!*folder) strcpy(folder, "/");
    DIR *dir = opendir(folder);
    if (!dir) { free(folder); return INVALID_HANDLE; }
    Finding *f = calloc(1, sizeof *f);
    f->folder = folder;
    size_t room = 0;
    struct dirent *entry;
    while ((entry = readdir(dir))) {
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        if (f->count == room) {
            room = room ? room * 2 : 32;
            f->names = realloc(f->names, room * sizeof *f->names);
        }
        f->names[f->count++] = strdup(entry->d_name);
    }
    closedir(dir);
    if (f->count > 1) qsort(f->names, f->count, sizeof *f->names, windows_order);
    if (!next_found(f, data)) {  /* (an empty folder: Windows still finds "." in it, so the folder is there) */
        memset(data, 0, sizeof *data);
        data->attributes = ATTRIBUTE_DIRECTORY;
        data->name[0] = '.';
    }
    return f;
}

BOOL FindNextFileW(void *handle, FindData *data) { return next_found(handle, data); }

BOOL FindClose(void *handle) {
    Finding *f = handle;
    for (size_t i = 0; i < f->count; i++) free(f->names[i]);
    free(f->names);
    free(f->folder);
    free(f);
    return 1;
}

/* --- the C library's Windows names ------------------------------------------------------------------------- */

FILE *__acrt_iob_func(unsigned which) { return which == 0 ? stdin : which == 1 ? stdout : stderr; }
int _stricmp(const char *a, const char *b) { return strcasecmp(a, b); }
char *_strdup(const char *s) { return strdup(s); }
int64_t _ftelli64(FILE *f) { return ftello(f); }
int _fseeki64(FILE *f, int64_t at, int whence) { return fseeko(f, at, whence); }

static char *mode_of(const wchar16 *wide_mode) {  /* "rb", "w, ccs=UTF-8", "rt" -> what fopen takes */
    char *mode = utf8_of(wide_mode), *out = mode;
    for (char *p = mode; *p && *p != ','; p++)
        if (*p != 't' && *p != ' ') *out++ = *p;
    *out = 0;
    return mode;
}

FILE *_wfopen(const wchar16 *path, const wchar16 *wide_mode) {
    char *name = path_of(path), *mode = mode_of(wide_mode);
    FILE *f = fopen(name, mode);
    if (f) {  /* (as on Windows: a folder can't be opened as a file) */
        struct stat s;
        if (fstat(fileno(f), &s) == 0 && S_ISDIR(s.st_mode)) { fclose(f); f = NULL; errno = EISDIR; }
    }
    free(name);
    free(mode);
    return f;
}

FILE *_wpopen(const wchar16 *command, const wchar16 *wide_mode) {
    char *line = utf8_of(command), *mode = mode_of(wide_mode);
    char *read_or_write = strchr(mode, 'w') ? "w" : "r";  /* (popen takes no 'b': there is no text mode) */
    fflush(NULL);
    FILE *f = popen(line, read_or_write);
    free(line);
    free(mode);
    return f;
}

static int exit_code(int status) {  /* what Windows gives back: the program's own exit code */
    if (status == -1) return -1;
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    if (WIFSIGNALED(status)) return 128 + WTERMSIG(status);  /* (as a shell says it) */
    return status;
}

int _pclose(FILE *f) { return exit_code(pclose(f)); }

int _wsystem(const wchar16 *command) {
    char *line = utf8_of(command);
    fflush(NULL);
    int status = system(line);
    free(line);
    if (status != -1 && WIFEXITED(status) && WEXITSTATUS(status) == 127) return 127;  /* (no such program) */
    return exit_code(status);
}

wchar16 *_wgetenv(const wchar16 *name) {
    char *key = utf8_of(name);
    const char *value = getenv(key);
    free(key);
    return value ? wide_of(value) : NULL;  /* (kept: the program reads it as long as it likes) */
}

/* _getwch: one key, as it is pressed, not shown. Windows gives the arrow and function keys as two calls: 0xE0
   (or 0) and then the key's scan code; a terminal sends them as escape sequences, turned into the same here. */
static int pending_key = -1;

static int read_byte(int wait_ms) {
    unsigned char c;
    if (wait_ms >= 0) {
        fd_set set;
        FD_ZERO(&set);
        FD_SET(0, &set);
        struct timeval t = {0, wait_ms * 1000};
        if (select(1, &set, NULL, NULL, &t) <= 0) return -1;
    }
    return read(0, &c, 1) == 1 ? c : -1;
}

int _getwch(void) {
    if (pending_key >= 0) { int k = pending_key; pending_key = -1; return k; }
    struct termios before, raw;
    int terminal = tcgetattr(0, &before) == 0;
    if (terminal) {
        raw = before;
        raw.c_lflag &= ~(ICANON | ECHO);
        raw.c_cc[VMIN] = 1;
        raw.c_cc[VTIME] = 0;
        tcsetattr(0, TCSANOW, &raw);
    }
    int c = read_byte(-1), key = c;
    if (c == 27) {  /* escape: a key's sequence, or the Escape key itself */
        int next = read_byte(30);
        if (next == '[' || next == 'O') {
            int code = read_byte(30), scan = 0;
            if (code >= '0' && code <= '9') {  /* ESC [ 3 ~ and the like */
                int number = code - '0', d;
                while ((d = read_byte(30)) >= '0' && d <= '9') number = number * 10 + d - '0';
                static const int tilde[] = {0, 71, 82, 83, 79, 73, 81, 71, 79};  /* home insert delete end pgup pgdn */
                if (number >= 1 && number <= 8) scan = tilde[number];
                else if (number >= 11 && number <= 15) scan = 59 + number - 11;   /* F1-F5 */
                else if (number >= 17 && number <= 21) scan = 64 + number - 17;   /* F6-F10 */
                else if (number == 23 || number == 24) scan = number == 23 ? 133 : 134;  /* F11 F12 */
            } else switch (code) {
                case 'A': scan = 72; break; case 'B': scan = 80; break;  /* up, down */
                case 'C': scan = 77; break; case 'D': scan = 75; break;  /* right, left */
                case 'H': scan = 71; break; case 'F': scan = 79; break;  /* home, end */
                case 'P': scan = 59; break; case 'Q': scan = 60; break;  /* F1, F2 */
                case 'R': scan = 61; break; case 'S': scan = 62; break;  /* F3, F4 */
            }
            if (scan) { key = (scan >= 59 && scan <= 68) ? 0 : 0xE0; pending_key = scan; }
        }
    } else if (c == 127) key = 8;     /* backspace, as Windows gives it */
    else if (c == '\n') key = '\r';   /* enter, as Windows gives it */
    else if (c >= 0xC0) {             /* a letter beyond ASCII: its UTF-8, as one character */
        int extra = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : 1;
        uint32_t code = c & (0x3F >> extra);
        for (int i = 0; i < extra; i++) code = (code << 6) | (read_byte(-1) & 0x3F);
        key = code > 0xFFFF ? 0xFFFD : (int)code;
    }
    if (terminal) tcsetattr(0, TCSANOW, &before);
    return key;
}

/* --- the words after the program's name -------------------------------------------------------------------- */

static wchar16 empty_line[1];

wchar16 *GetCommandLineW(void) { return empty_line; }

/* CommandLineToArgvW: the program's name and the words after it, as the shell gave them (no splitting again). */
wchar16 **CommandLineToArgvW(const wchar16 *line, int *count) {
    (void)line;
    int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    char *all = NULL;
    size_t size = 0, room = 0;
    if (fd >= 0) {
        for (;;) {
            if (room - size < 4096) all = realloc(all, room = room * 2 + 4096);
            ssize_t n = read(fd, all + size, room - size);
            if (n <= 0) break;
            size += (size_t)n;
        }
        close(fd);
    }
    int n = 0;
    for (size_t i = 0; i < size; i++) n += all[i] == 0;
    wchar16 **words = calloc((size_t)n + 1, sizeof *words);
    size_t at = 0;
    for (int i = 0; i < n; i++) {
        words[i] = wide_of(all + at);
        at += strlen(all + at) + 1;
    }
    free(all);
    *count = n;
    return words;
}

/* --- time ------------------------------------------------------------------------------------------------- */

BOOL QueryPerformanceCounter(int64_t *ticks) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    *ticks = (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
    return 1;
}

BOOL QueryPerformanceFrequency(int64_t *per_second) { *per_second = 1000000000; return 1; }

void GetLocalTime(uint16_t *parts) {  /* SYSTEMTIME: year, month, weekday, day, hour, minute, second, ms */
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    struct tm local;
    localtime_r(&t.tv_sec, &local);
    parts[0] = (uint16_t)(local.tm_year + 1900);
    parts[1] = (uint16_t)(local.tm_mon + 1);
    parts[2] = (uint16_t)local.tm_wday;
    parts[3] = (uint16_t)local.tm_mday;
    parts[4] = (uint16_t)local.tm_hour;
    parts[5] = (uint16_t)local.tm_min;
    parts[6] = (uint16_t)local.tm_sec;
    parts[7] = (uint16_t)(t.tv_nsec / 1000000);
}

void Sleep(DWORD ms) {
    struct timespec t = {ms / 1000, (long)(ms % 1000) * 1000000};
    while (nanosleep(&t, &t) != 0 && errno == EINTR) {}
}

int rand_s(unsigned *number) {
    unsigned n;
    while (getrandom(&n, sizeof n, 0) != sizeof n) {}
    *number = n;
    return 0;
}

DWORD GetActiveProcessorCount(uint16_t group) {
    (void)group;
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return n > 0 ? (DWORD)n : 1;
}

/* --- memory -------------------------------------------------------------------------------------------------------
   The runtime hands memory out in order from 1 MB blocks and never gives it back while the program runs
   (runtime/output.py). Linux makes a block's pages one at a time, the first time each is touched: 256 page faults
   for every block, which was most of the time a program that makes many small texts took. MAP_POPULATE makes
   them all in one call. */

void *alk_arena_block(size_t size) {
    void *block = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_POPULATE, -1, 0);
    return block == MAP_FAILED ? NULL : block;
}

/* --- finding text in text --------------------------------------------------------------------------------------
   Zig 0.17's C library (lib/c/string.zig, which replaced musl's) measures the whole text before strstr, strchr or
   strcspn look in it, so finding something near the start of a long text costs as much as reading all of it.
   Splitting 100,000 lines took 8 seconds. These stop where the answer is, as musl's and Windows' do: the runtime
   uses them on Linux (runtime/linux.py's RENAMED). alk_strlen, eight bytes at a time, is for them. */

typedef uint64_t __attribute__((__may_alias__)) word_t;
#define ONES ((uint64_t)0x0101010101010101ULL)
#define HIGHS ((uint64_t)0x8080808080808080ULL)
#define HAS_ZERO(w) (((w) - ONES) & ~(w) & HIGHS)

/* The first c in s, or the 0 at its end; eight bytes at a time once s is lined up (an aligned 8-byte read never
   crosses into another page, so it can't read memory that isn't there). */
static const char *char_or_end(const char *s, unsigned char c) {
    for (; (uintptr_t)s % 8; s++)
        if (*s == 0 || (unsigned char)*s == c) return s;
    uint64_t all_c = ONES * c;
    const word_t *w = (const word_t *)s;
    while (!HAS_ZERO(*w) && !HAS_ZERO(*w ^ all_c)) w++;
    for (s = (const char *)w; *s != 0 && (unsigned char)*s != c; s++) {}
    return s;
}

size_t alk_strlen(const char *text) {  /* (Zig's goes a byte at a time: 13 ns for 40 letters, against glibc's 2) */
    const char *at = text;
    for (; (uintptr_t)at % 8; at++)
        if (*at == 0) return (size_t)(at - text);
    const word_t *w = (const word_t *)at;
    while (!HAS_ZERO(*w)) w++;
    for (at = (const char *)w; *at != 0; at++) {}
    return (size_t)(at - text);
}

char *alk_strstr(const char *text, const char *part) {
    if (part[0] == 0) return (char *)text;
    size_t length = alk_strlen(part);
    for (;;) {
        text = char_or_end(text, (unsigned char)part[0]);
        if (*text == 0) return NULL;
        if (strncmp(text, part, length) == 0) return (char *)text;
        text++;
    }
}

size_t alk_strcspn(const char *text, const char *stops) {
    if (stops[0] == 0) return alk_strlen(text);
    if (stops[1] == 0) return (size_t)(char_or_end(text, (unsigned char)stops[0]) - text);
    unsigned char stop[256] = {1};  /* (the 0 at the end stops it too) */
    for (; *stops; stops++) stop[(unsigned char)*stops] = 1;
    const char *at = text;
    while (!stop[(unsigned char)*at]) at++;
    return (size_t)(at - text);
}

/* --- locks and waiting: Windows' slim locks and condition variables, on Linux's futexes ------------------------ */

static long futex(atomic_int *at, int op, int value, const struct timespec *timeout) {
    return syscall(SYS_futex, at, op | FUTEX_PRIVATE_FLAG, value, timeout, NULL, 0);
}

/* A lock is one pointer-sized value, 0 when made (SRWLOCK_INIT): here its first 4 bytes are 0 (free), 1 (held)
   or 2 (held, and someone waits). (Ulrich Drepper's "Futexes are tricky", mutex 3.) */
void AcquireSRWLockExclusive(void *lock) {
    atomic_int *state = lock;
    int c = 0;
    if (atomic_compare_exchange_strong(state, &c, 1)) return;
    if (c != 2) c = atomic_exchange(state, 2);
    while (c != 0) {
        futex(state, FUTEX_WAIT, 2, NULL);
        c = atomic_exchange(state, 2);
    }
}

void ReleaseSRWLockExclusive(void *lock) {
    atomic_int *state = lock;
    if (atomic_fetch_sub(state, 1) != 1) {
        atomic_store(state, 0);
        futex(state, FUTEX_WAKE, 1, NULL);
    }
}

/* A condition variable: a count of the times it was woken. Waiting: let the lock go, and sleep while the count is
   what it was. */
BOOL SleepConditionVariableSRW(void *condition, void *lock, DWORD ms, DWORD flags) {
    (void)flags;
    atomic_int *count = condition;
    int seen = atomic_load(count);
    ReleaseSRWLockExclusive(lock);
    long waited;
    if (ms == 0xFFFFFFFFu) waited = futex(count, FUTEX_WAIT, seen, NULL);
    else {
        struct timespec t = {ms / 1000, (long)(ms % 1000) * 1000000};
        waited = futex(count, FUTEX_WAIT, seen, &t);
    }
    int timed_out = waited != 0 && errno == ETIMEDOUT;
    AcquireSRWLockExclusive(lock);
    return !timed_out;
}

void WakeAllConditionVariable(void *condition) {
    atomic_fetch_add((atomic_int *)condition, 1);
    futex(condition, FUTEX_WAKE, INT_MAX, NULL);
}

/* --- threads ---------------------------------------------------------------------------------------------- */

struct Thread {
    pthread_t id;
    DWORD (*start)(void *);
    void *argument;
    atomic_int finished;  /* 0 running, 1 finished */
    char *stack;
    size_t stack_size;
};

static _Thread_local char *stack_low, *stack_high;  /* this thread's stack, to tell going too deep from other crashes */

static int (*crash_handler)(void *);
static void on_crash(int signal, siginfo_t *info, void *context);

static void watch_stack(void) {  /* each thread has its own small stack for the crash handler to run on */
    stack_t alternate = {.ss_sp = malloc(1 << 16), .ss_size = 1 << 16, .ss_flags = 0};
    sigaltstack(&alternate, NULL);
}

static void forget_thread(Thread *t) {  /* its handle is closed */
    if (atomic_load(&t->finished)) {
        pthread_join(t->id, NULL);
        munmap(t->stack, t->stack_size);
        free(t);
    } else pthread_detach(t->id);  /* (still running: it carries on; its stack is kept until the program ends) */
}

static void *thread_start(void *argument) {
    Thread *t = argument;
    stack_low = t->stack + GUARD_SIZE;
    stack_high = t->stack + t->stack_size;
    watch_stack();
    t->start(t->argument);
    atomic_store(&t->finished, 1);
    futex(&t->finished, FUTEX_WAKE, INT_MAX, NULL);
    return NULL;
}

static Thread *start_thread(DWORD (*start)(void *), void *argument, size_t size) {
    Thread *t = calloc(1, sizeof *t);
    t->start = start;
    t->argument = argument;
    t->stack_size = (size ? (size + 0xFFFF) & ~(size_t)0xFFFF : STACK_SIZE) + GUARD_SIZE;
    /* (only what is used is taken, as on Windows: the rest is reserved, not committed) */
    t->stack = mmap(NULL, t->stack_size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE | MAP_STACK,
                    -1, 0);
    if (t->stack == MAP_FAILED) { free(t); return NULL; }
    mprotect(t->stack, GUARD_SIZE, PROT_NONE);
    pthread_attr_t attributes;
    pthread_attr_init(&attributes);
    pthread_attr_setstack(&attributes, t->stack, t->stack_size);
    int failed = pthread_create(&t->id, &attributes, thread_start, t);
    pthread_attr_destroy(&attributes);
    if (failed) { munmap(t->stack, t->stack_size); free(t); return NULL; }
    return t;
}

void *CreateThread(void *security, size_t stack, DWORD (*start)(void *), void *argument, DWORD flags, DWORD *id) {
    (void)security; (void)flags;
    Thread *t = start_thread(start, argument, stack);
    if (!t) return NULL;
    Handle *h = calloc(1, sizeof *h);
    h->kind = THREAD_HANDLE;
    h->thread = t;
    if (id) *id = (DWORD)(uintptr_t)t;
    return h;
}

DWORD WaitForSingleObject(void *handle, DWORD ms) {
    Handle *h = handle;
    if (!h || h == INVALID_HANDLE || h->kind != THREAD_HANDLE) return 0xFFFFFFFFu;  /* WAIT_FAILED */
    Thread *t = h->thread;
    struct timespec until;
    clock_gettime(CLOCK_MONOTONIC, &until);
    until.tv_sec += ms / 1000;
    until.tv_nsec += (long)(ms % 1000) * 1000000;
    if (until.tv_nsec >= 1000000000) { until.tv_sec++; until.tv_nsec -= 1000000000; }
    while (!atomic_load(&t->finished)) {
        if (ms == 0xFFFFFFFFu) { futex(&t->finished, FUTEX_WAIT, 0, NULL); continue; }
        struct timespec now, left;
        clock_gettime(CLOCK_MONOTONIC, &now);
        left.tv_sec = until.tv_sec - now.tv_sec;
        left.tv_nsec = until.tv_nsec - now.tv_nsec;
        if (left.tv_nsec < 0) { left.tv_sec--; left.tv_nsec += 1000000000; }
        if (left.tv_sec < 0) return 0x102;  /* WAIT_TIMEOUT */
        futex(&t->finished, FUTEX_WAIT, 0, &left);
    }
    return 0;  /* WAIT_OBJECT_0 */
}

/* --- going too deep ------------------------------------------------------------------------------------------ */

/* Windows tells a program it went too deep (EXCEPTION_STACK_OVERFLOW) through the handler it gave
   AddVectoredExceptionHandler; Linux sends SIGSEGV. A crash that is this thread's stack running out goes to
   that handler (which shows Alankar's message and stops the program); any other crash is left as it was. */
typedef struct { DWORD code, flags; void *record, *address; DWORD count; uintptr_t information[15]; } ExceptionRecord;
typedef struct { ExceptionRecord *record; void *context; } ExceptionPointers;

static void on_crash(int signal, siginfo_t *info, void *context) {
    (void)context;
    char *at = info->si_addr;
    if (crash_handler && stack_low && at < stack_low + (1 << 16) && at >= stack_low - GUARD_SIZE - (1 << 20)) {
        ExceptionRecord record = {.code = 0xC00000FDu};
        ExceptionPointers pointers = {&record, NULL};
        crash_handler(&pointers);
    }
    struct sigaction usual = {.sa_handler = SIG_DFL};
    sigaction(signal, &usual, NULL);  /* (not ours: crash as it would have) */
}

void *AddVectoredExceptionHandler(DWORD first, int (*handler)(void *)) {
    (void)first;
    crash_handler = handler;
    struct sigaction watch = {.sa_sigaction = on_crash, .sa_flags = SA_SIGINFO | SA_ONSTACK};
    sigemptyset(&watch.sa_mask);
    sigaction(SIGSEGV, &watch, NULL);
    sigaction(SIGBUS, &watch, NULL);
    return (void *)handler;
}

BOOL SetThreadStackGuarantee(DWORD *size) { (void)size; return 1; }  /* (the handler has a stack of its own) */

/* --- the program's start and end ------------------------------------------------------------------------------- */

/* Linux keeps an exit code's lowest 8 bits (0 to 255), so 256 would look like success. A code it can't hold
   (more than 255, or below 0) ends the program with 255 instead: still a failure. */
static int linux_code(unsigned code) { return code > 255 ? 255 : (int)code; }

void ExitProcess(unsigned code) { _exit(linux_code(code)); }  /* (what it showed was written out first: alk_exit) */

int alk_program_main(void);  /* the program (Alankar's main) */

static DWORD run_program(void *code) {
    *(int *)code = alk_program_main();
    return 0;
}

/* The program runs on a thread with a 256 MB stack, as on Windows (Linux gives the first thread 8 MB). */
int main(void) {
    static int code;
    Thread *t = start_thread(run_program, &code, 0);
    if (!t) return run_program(&code), code;
    while (!atomic_load(&t->finished)) futex(&t->finished, FUTEX_WAIT, 0, NULL);
    forget_thread(t);
    return linux_code((unsigned)code);  /* (exit: what was registered with atexit runs, as on Windows) */
}

/* --- what 'alankar outline' reads (outline_names.h) ----------------------------------------------------------- */

#include "outline_names.h"
#ifndef ALANKAR_VERSION
#define ALANKAR_VERSION "?"
#endif
ALANKAR_NAME_AS(about, "about", "Made with Alankar " ALANKAR_VERSION)
ALANKAR_NAME_AS(main, "main", alk_program_main)
ALANKAR_NAME(WriteFile)
ALANKAR_NAME(ReadFile)
ALANKAR_NAME(SetConsoleOutputCP)
ALANKAR_NAME(SetConsoleCP)
ALANKAR_NAME(CreateFileW)
ALANKAR_NAME(DeleteFileW)
ALANKAR_NAME(CreateDirectoryW)
ALANKAR_NAME(FindFirstFileW)
ALANKAR_NAME(Sleep)
ALANKAR_NAME(GetLocalTime)
ALANKAR_NAME(CreateThread)
ALANKAR_NAME(ExitProcess)
ALANKAR_NAME(_wpopen)
ALANKAR_NAME(fgets)
ALANKAR_NAME(_getwch)
ALANKAR_NAME(_wfopen)
ALANKAR_NAME(_wsystem)
