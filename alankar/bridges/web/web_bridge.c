/* The web pillar's side of a program that serves a website: a small HTTP/1.1 server on Windows sockets.

   The program (alankar/translator/web.py) does:

       alkw_begin(stop, program's folder, scope reset)       once, before 'serve a website'
       alkw_serve(port, folder, everyone)                    'serve a website on port 8000' (it listens from here:
                                                             on this computer only, 127.0.0.1 and ::1, unless
                                                             everyone, '... to the whole network')
       alkw_route(method, address, handler)                  for each 'when someone asks for /orders:'
       ... the program's other steps ...
       alkw_run()                                            answers requests until 'stop the website'

   Each connection has a thread of its own, which reads its requests (keeping the connection open between them),
   answers a request for one of the folder's files itself, and hands every other request to the program's thread,
   which runs the steps for its address (one request at a time, in the order they came, so the program's steps
   never run side by side) and hands the answer back. A mistake in those steps (alk_stop) comes back here
   (alkw_stopped): that request is answered with an error page, and the website goes on.

   Live connections (WebSocket), both to the website and opened by the program, are further down: see "live
   connections".

   For tests: ALANKAR_WEB_QUIET=1 doesn't say where the website is when it starts.
*/

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <winhttp.h>
#include <iphlpapi.h>   /* (types only: iphlpapi.dll is loaded only to name the program holding a port) */
#define SEP '\\'
#else  /* Linux: the same server on POSIX sockets and threads. The program's own live connections, and sending to
          pages, which WinHTTP does on Windows, go through Alankar's own HTTPS client (alankar/bridges/internet),
          built in when the program uses them (ALANKAR_INTERNET). */
#include "windows_threads.h"
#include "old_hashes.h"
#ifdef ALANKAR_INTERNET
#include "net.h"
#include <sys/random.h>
#endif
#define SEP '/'
#define SD_SEND SHUT_WR
typedef void *HINTERNET;
#define WinHttpCloseHandle(h) ((void)(h))
void alkgtk_post(int64_t number) __attribute__((weak));  /* (GTK 4's window loop: alankar/bridges/linux) */
#define PostThreadMessageW(thread, message, w, l) ((void)(thread), alkgtk_post ? alkgtk_post(w) : (void)0)
#define GetCurrentThreadId() 1  /* (a program with a window: woken through alkgtk_post) */
#define STACK_SIZE_PARAM_IS_A_RESERVATION 0
#endif

#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "winhttp.lib")
#endif

/* how long a socket waits to receive (or send) before giving up: 0, for ever */
static void socket_waits(SOCKET s, int option, DWORD milliseconds) {
#ifdef _WIN32
    setsockopt(s, SOL_SOCKET, option, (const char *)&milliseconds, sizeof milliseconds);
#else
    struct timeval t = {(time_t)(milliseconds / 1000), (suseconds_t)(milliseconds % 1000) * 1000};
    setsockopt(s, SOL_SOCKET, option, &t, sizeof t);
#endif
}

typedef void (*StopFunction)(const char *message);
typedef void (*Handler)(void);
typedef void (*ScopeReset)(void);

#define MAX_HEADER (16 * 1024)        /* a request's first line and headers */
#define MAX_BODY (16 * 1024 * 1024)   /* what can be sent with it */
#define MAX_CONNECTIONS 4096
#define IDLE_SECONDS 30               /* a connection that says nothing for this long is closed */

static StopFunction program_stop;
static ScopeReset scope_reset;
static char program_folder[1024];

/* --- stopping ---------------------------------------------------------------------------------------- */

static void stop(const char *message) {
    if (program_stop) program_stop(message);  /* (it doesn't come back) */
    fprintf(stderr, "%s\n", message);
    exit(1);
}

static void stopf(const char *form, ...) {
    char message[2048];
    va_list args;
    va_start(args, form);
    vsnprintf(message, sizeof message, form, args);
    va_end(args);
    stop(message);
}

static void *room(size_t size) {
    void *made = malloc(size ? size : 1);
    if (!made) stop("There was no memory left for the website.");
    return made;
}

/* --- growing text ------------------------------------------------------------------------------------ */

typedef struct { char *text; size_t length, capacity; } Buffer;

static void grow(Buffer *b, size_t more) {
    if (b->length + more + 1 <= b->capacity) return;
    size_t wanted = b->capacity ? b->capacity * 2 : 1024;
    while (wanted < b->length + more + 1) wanted *= 2;
    char *bigger = realloc(b->text, wanted);
    if (!bigger) stop("There was no memory left for the website's answer.");
    b->text = bigger;
    b->capacity = wanted;
}

static void add(Buffer *b, const char *text, size_t length) {
    grow(b, length);
    memcpy(b->text + b->length, text, length);
    b->length += length;
    b->text[b->length] = 0;
}

static void add_text(Buffer *b, const char *text) { add(b, text, strlen(text)); }

static void addf(Buffer *b, const char *form, ...) {
    char piece[1024];
    va_list args;
    va_start(args, form);
    int n = vsnprintf(piece, sizeof piece, form, args);
    va_end(args);
    if (n > 0) add(b, piece, (size_t)n < sizeof piece ? (size_t)n : sizeof piece - 1);
}

/* Text made safe to put in a page: it can't become part of the page's own HTML. */
static void add_safely(Buffer *b, const char *text) {
    const char *start = text;
    for (const char *c = text; *c; c++) {
        const char *instead = NULL;
        switch (*c) {
            case '&': instead = "&amp;"; break;
            case '<': instead = "&lt;"; break;
            case '>': instead = "&gt;"; break;
            case '"': instead = "&quot;"; break;
            case '\'': instead = "&#39;"; break;
        }
        if (instead) {
            add(b, start, (size_t)(c - start));
            add_text(b, instead);
            start = c + 1;
        }
    }
    add(b, start, strlen(start));
}

/* --- requests ---------------------------------------------------------------------------------------- */

typedef struct { char *name, *value; int owned; } Field;  /* owned: both are given back with the request */

typedef struct Request {
    SOCKET socket;
    char method[16];
    char *path;              /* decoded, without the query: /orders */
    char *query;             /* after the ?, still encoded ("" if none) */
    char *body;              /* what was sent with it (ends in 0) */
    size_t body_length;
    char content_type[128];
    int keep_alive, head;
    Field *fields;           /* the form's fields: from the query, and from the body (a form, or JSON) */
    size_t field_count, field_room;
    int fields_read;
    /* the answer */
    Buffer answer;           /* status line, headers and body, ready to send */
    int answered;
    Buffer page;             /* a page being filled in ('reply with the page ...') */
    HANDLE done;             /* set when the program's thread has answered it */
    int64_t live;            /* a message on a live connection (method LIVE): the connection's number */
    struct Request *next;    /* (in the queue) */
} Request;

typedef struct { char *method, *path; Handler handler; int line; } Route;

static Route *routes;
static size_t route_count;
static char static_folder[1024];
static SOCKET listening = INVALID_SOCKET;   /* (the first of these) */
static SOCKET listeners[2] = {INVALID_SOCKET, INVALID_SOCKET};
static int whole_network;
static int port_number;

static SRWLOCK queue_lock = SRWLOCK_INIT;
static CONDITION_VARIABLE queue_ready = CONDITION_VARIABLE_INIT;
static Request *queue_first, *queue_last;
static volatile LONG connections;
static volatile LONG stopping;

static Request *current;         /* the request the program's steps are answering */
static jmp_buf recover;          /* where a mistake in those steps comes back to */
static int in_steps;
static const char *current_route = "";

/* --- the program's thread ------------------------------------------------------------------------------ */

void alkw_begin(StopFunction stop_function, const char *folder, ScopeReset reset) {
    program_stop = stop_function;
    scope_reset = reset;
    snprintf(program_folder, sizeof program_folder, "%s", folder ? folder : "");
}

static const char *status_words(int64_t status) {
    switch (status) {
        case 200: return "OK"; case 201: return "Created"; case 202: return "Accepted"; case 204: return "No Content";
        case 301: return "Moved Permanently"; case 302: return "Found"; case 303: return "See Other";
        case 304: return "Not Modified"; case 307: return "Temporary Redirect"; case 308: return "Permanent Redirect";
        case 400: return "Bad Request"; case 401: return "Unauthorized"; case 403: return "Forbidden";
        case 404: return "Not Found"; case 405: return "Method Not Allowed"; case 409: return "Conflict";
        case 410: return "Gone"; case 411: return "Length Required"; case 413: return "Content Too Large";
        case 415: return "Unsupported Media Type"; case 422: return "Unprocessable Content";
        case 429: return "Too Many Requests"; case 431: return "Request Header Fields Too Large";
        case 500: return "Internal Server Error"; case 501: return "Not Implemented"; case 503: return "Service Unavailable";
    }
    return "";
}

/* The whole answer: the status line, headers, and what is sent. */
static void answer(Request *r, int64_t status, const char *type, const char *body, size_t length, const char *extra) {
    r->answer.length = 0;
    addf(&r->answer, "HTTP/1.1 %lld %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\n"
                     "X-Content-Type-Options: nosniff\r\n%sConnection: %s\r\n\r\n",
         (long long)status, status_words(status), type, length, extra ? extra : "",
         r->keep_alive ? "keep-alive" : "close");
    if (!r->head) add(&r->answer, body, length);
    r->answered = 1;
}

static void error_page(Request *r, int status, const char *what) {
    char page[1024];
    int n = snprintf(page, sizeof page, "<!doctype html><meta charset=\"utf-8\"><title>%d %s</title>"
                                        "<h1>%d %s</h1><p>%s</p>\n", status, status_words(status), status,
                     status_words(status), what);
    answer(r, status, "text/html; charset=utf-8", page, (size_t)n, NULL);
}

static int already_answered(void) {
    if (!current) stop("'reply' answers a request, and there isn't one being answered here.");
    return current->answered;
}

/* reply with VALUE (how: 0 text, a page if it starts with <; 1 JSON) */
void alkw_reply(const char *text, int64_t status, int64_t how) {
    if (already_answered()) return;  /* (a request is answered only once) */
    if (status < 100 || status > 999) stopf("%lld isn't a status a website can answer with: they go from 100 to 999 "
                                            "(200 is OK, 404 is not found).", (long long)status);
    const char *type = "application/json; charset=utf-8";
    if (how == 0) {
        const char *c = text;
        while (*c == ' ' || *c == '\t' || *c == '\r' || *c == '\n') c++;
        type = *c == '<' ? "text/html; charset=utf-8" : "text/plain; charset=utf-8";
    }
    answer(current, status, type, text, strlen(text), NULL);
}

/* reply by going to /rooms */
void alkw_go_to(const char *address) {
    if (already_answered()) return;
    for (const char *c = address; *c; c++)
        if (*c == '\r' || *c == '\n') stop("An address to go to can't have a new line in it.");
    Buffer extra = {0};
    addf(&extra, "Location: %s\r\n", address);
    answer(current, 303, "text/plain; charset=utf-8", "", 0, extra.text);
    free(extra.text);
}

/* The file a request names, in this folder: NULL if it isn't a file there (or tries to leave the folder). */
static char *file_in(const char *folder, const char *name, char *found, size_t size) {
    if (!*folder) return NULL;
    while (*name == '/' || *name == '\\') name++;
    if (!*name) name = "index.html";
    for (const char *c = name; *c; c++) {
        if (*c == '\\' || *c == ':' || (unsigned char)*c < 32) return NULL;
        if (c[0] == '.' && c[1] == '.' && (c == name || c[-1] == '/') && (c[2] == '/' || c[2] == 0)) return NULL;
    }
    snprintf(found, size, "%s%c%s", folder, SEP, name);
    for (char *c = found; *c; c++) if (*c == '/') *c = SEP;
    DWORD what = GetFileAttributesA(found);
    if (what == INVALID_FILE_ATTRIBUTES) return NULL;
    if (what & FILE_ATTRIBUTE_DIRECTORY) {
        size_t length = strlen(found);
        snprintf(found + length, size - length, "%cindex.html", SEP);
        what = GetFileAttributesA(found);
        if (what == INVALID_FILE_ATTRIBUTES || (what & FILE_ATTRIBUTE_DIRECTORY)) return NULL;
    }
    return found;
}

static const char *type_of(const char *name) {
    static const char *types[][2] = {
        {".html", "text/html; charset=utf-8"}, {".htm", "text/html; charset=utf-8"},
        {".css", "text/css; charset=utf-8"}, {".js", "text/javascript; charset=utf-8"},
        {".mjs", "text/javascript; charset=utf-8"}, {".json", "application/json; charset=utf-8"},
        {".txt", "text/plain; charset=utf-8"}, {".csv", "text/csv; charset=utf-8"}, {".xml", "application/xml"},
        {".png", "image/png"}, {".jpg", "image/jpeg"}, {".jpeg", "image/jpeg"}, {".gif", "image/gif"},
        {".svg", "image/svg+xml"}, {".webp", "image/webp"}, {".ico", "image/x-icon"}, {".avif", "image/avif"},
        {".wasm", "application/wasm"}, {".woff", "font/woff"}, {".woff2", "font/woff2"}, {".ttf", "font/ttf"},
        {".mp3", "audio/mpeg"}, {".wav", "audio/wav"}, {".ogg", "audio/ogg"}, {".mp4", "video/mp4"},
        {".webm", "video/webm"}, {".pdf", "application/pdf"}, {".zip", "application/zip"},
    };
    const char *dot = strrchr(name, '.');
    if (dot)
        for (size_t i = 0; i < sizeof types / sizeof types[0]; i++)
            if (_stricmp(dot, types[i][0]) == 0) return types[i][1];
    return "application/octet-stream";
}

static int send_file(Request *r, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    _fseeki64(f, 0, SEEK_END);
    long long size = _ftelli64(f);
    _fseeki64(f, 0, SEEK_SET);
    char *data = room((size_t)size);
    size_t got = fread(data, 1, (size_t)size, f);
    fclose(f);
    answer(r, 200, type_of(path), data, got, NULL);
    free(data);
    return 1;
}

/* reply with the file logo.png: next to the program's .exe, else in its folder, else in the website's folder */
void alkw_reply_file(const char *name) {
    if (already_answered()) return;
    char found[2048], exe[1024];
    const char *places[3] = {0};
    DWORD length = GetModuleFileNameA(NULL, exe, sizeof exe);
    if (length > 0 && length < sizeof exe) {
        char *slash = strrchr(exe, SEP);
        if (slash) *slash = 0;
        places[0] = exe;
    }
    places[1] = program_folder;
    places[2] = static_folder;
    for (int i = 0; i < 3; i++)
        if (places[i] && file_in(places[i], name, found, sizeof found) && send_file(current, found)) return;
    stopf("I can't find the file \"%s\" to answer with: it isn't next to the program.", name);
}

/* reply with the page rooms.html: the page's own text, and values made safe */
void alkw_page_begin(void) { if (current) current->page.length = 0; }
void alkw_page_text(const char *text) { if (current) add_text(&current->page, text); }
void alkw_page_value(const char *text) { if (current) add_safely(&current->page, text); }
void alkw_page_end(int64_t status) {
    if (already_answered()) return;
    answer(current, status, "text/html; charset=utf-8", current->page.text ? current->page.text : "",
           current->page.length, NULL);
}

void alkw_stop_website(void) { InterlockedExchange(&stopping, 1); }

/* A mistake while answering a request: answer it with an error page, say what went wrong, and go on. */
void alkw_stopped(const char *message) {
    if (!in_steps || !current) return;  /* (not while answering: the program stops as usual) */
    fflush(stdout);
    if (current->live) fprintf(stderr, "While handling a message at %s: %s\n", current->path, message);
    else fprintf(stderr, "While answering %s %s: %s\n", current->method, current->path, message);
    fflush(stderr);
    longjmp(recover, 1);
}

/* --- the form's fields --------------------------------------------------------------------------------- */

static int hex(int c) {
    return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}

/* %41 and + (in a form) back to what they stand for; the length of the result. */
static size_t decode(char *text, int plus_is_space) {
    char *out = text;
    for (char *c = text; *c; c++) {
        if (*c == '%' && hex(c[1]) >= 0 && hex(c[2]) >= 0) {
            *out++ = (char)(hex(c[1]) * 16 + hex(c[2]));
            c += 2;
        } else if (*c == '+' && plus_is_space) *out++ = ' ';
        else *out++ = *c;
    }
    *out = 0;
    return (size_t)(out - text);
}

static void add_field(Request *r, char *name, char *value, int owned) {
    if (r->field_count == r->field_room) {
        r->field_room = r->field_room ? r->field_room * 2 : 8;
        Field *bigger = realloc(r->fields, r->field_room * sizeof *bigger);
        if (!bigger) stop("There was no memory left for a form.");
        r->fields = bigger;
    }
    r->fields[r->field_count].name = name;
    r->fields[r->field_count].value = value;
    r->fields[r->field_count].owned = owned;
    r->field_count++;
}

static void read_pairs(Request *r, const char *text, size_t length) {
    char *copy = room(length + 1);
    memcpy(copy, text, length);
    copy[length] = 0;
    char *next = copy;
    while (next && *next) {
        char *pair = next;
        next = strchr(pair, '&');
        if (next) *next++ = 0;
        if (!*pair) continue;
        char *value = strchr(pair, '=');
        if (value) *value++ = 0; else value = pair + strlen(pair);
        decode(pair, 1);
        decode(value, 1);
        add_field(r, pair, value, 0);
    }
    add_field(r, NULL, copy, 1);  /* (the fields point into the copy: it is given back with the request) */
}

/* JSON: a value's end, from its start (strings, numbers, objects and lists all skipped over). */
static const char *json_skip(const char *c, const char *end) {
    while (c < end && (*c == ' ' || *c == '\t' || *c == '\r' || *c == '\n')) c++;
    if (c >= end) return NULL;
    if (*c == '"') {
        for (c++; c < end; c++) {
            if (*c == '\\') c++;
            else if (*c == '"') return c + 1;
        }
        return NULL;
    }
    if (*c == '{' || *c == '[') {
        int depth = 0;
        for (; c < end; c++) {
            if (*c == '"') { c = json_skip(c, end); if (!c) return NULL; c--; }
            else if (*c == '{' || *c == '[') depth++;
            else if ((*c == '}' || *c == ']') && --depth == 0) return c + 1;
        }
        return NULL;
    }
    while (c < end && *c != ',' && *c != '}' && *c != ']' && *c != ' ' && *c != '\r' && *c != '\n' && *c != '\t') c++;
    return c;
}

static void put_utf8(char **out, unsigned code) {
    char *o = *out;
    if (code < 0x80) *o++ = (char)code;
    else if (code < 0x800) { *o++ = (char)(0xC0 | code >> 6); *o++ = (char)(0x80 | (code & 63)); }
    else if (code < 0x10000) { *o++ = (char)(0xE0 | code >> 12); *o++ = (char)(0x80 | (code >> 6 & 63)); *o++ = (char)(0x80 | (code & 63)); }
    else { *o++ = (char)(0xF0 | code >> 18); *o++ = (char)(0x80 | (code >> 12 & 63)); *o++ = (char)(0x80 | (code >> 6 & 63)); *o++ = (char)(0x80 | (code & 63)); }
    *out = o;
}

/* A JSON value as text: a string's own text; anything else as it is written ("": null). */
static char *json_text(const char *start, const char *end) {
    while (start < end && (*start == ' ' || *start == '\t' || *start == '\r' || *start == '\n')) start++;
    while (end > start && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r' || end[-1] == '\n')) end--;
    char *made = room((size_t)(end - start) + 1), *o = made;
    if (end - start >= 2 && *start == '"') {
        for (const char *c = start + 1; c < end - 1; c++) {
            if (*c != '\\') { *o++ = *c; continue; }
            c++;
            switch (*c) {
                case 'n': *o++ = '\n'; break; case 't': *o++ = '\t'; break; case 'r': *o++ = '\r'; break;
                case 'b': *o++ = '\b'; break; case 'f': *o++ = '\f'; break;
                case 'u': {
                    unsigned code = 0;
                    for (int i = 1; i <= 4 && c + i < end; i++) code = code * 16 + (unsigned)(hex(c[i]) < 0 ? 0 : hex(c[i]));
                    c += 4;
                    if (code >= 0xD800 && code < 0xDC00 && c + 6 < end && c[1] == '\\' && c[2] == 'u') {
                        unsigned low = 0;
                        for (int i = 3; i <= 6; i++) low = low * 16 + (unsigned)(hex(c[i]) < 0 ? 0 : hex(c[i]));
                        code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                        c += 6;
                    }
                    put_utf8(&o, code);
                    break;
                }
                default: *o++ = *c;
            }
        }
    } else if (!(end - start == 4 && memcmp(start, "null", 4) == 0)) {
        memcpy(o, start, (size_t)(end - start));
        o += end - start;
    }
    *o = 0;
    return made;
}

static void read_json(Request *r) {
    const char *c = r->body, *end = r->body + r->body_length;
    while (c < end && *c != '{') {
        if (*c != ' ' && *c != '\t' && *c != '\r' && *c != '\n') return;  /* (only an object has fields) */
        c++;
    }
    for (c++; c < end;) {
        while (c < end && (*c == ' ' || *c == '\t' || *c == '\r' || *c == '\n' || *c == ',')) c++;
        if (c >= end || *c != '"') return;
        const char *name_end = json_skip(c, end);
        if (!name_end) return;
        char *name = json_text(c, name_end);
        c = name_end;
        while (c < end && *c != ':') c++;
        const char *value_end = json_skip(++c, end);
        if (!value_end) { free(name); return; }
        add_field(r, name, json_text(c, value_end), 1);
        c = value_end;
    }
}

static void read_fields(Request *r) {
    if (r->fields_read) return;
    r->fields_read = 1;
    if (*r->query) read_pairs(r, r->query, strlen(r->query));
    if (!r->body_length) return;
    if (_strnicmp(r->content_type, "application/json", 16) == 0) read_json(r);
    else if (_strnicmp(r->content_type, "multipart/", 10) != 0) read_pairs(r, r->body, r->body_length);
}

/* the form's guest ("" when it isn't there) */
const char *alkw_form_field(const char *name) {
    if (!current) stop("'the form' is what a request sent, and there isn't one being answered here.");
    read_fields(current);
    for (size_t i = 0; i < current->field_count; i++)
        if (current->fields[i].name && strcmp(current->fields[i].name, name) == 0)
            return current->fields[i].value;
    return "";
}

/* request's method, path, body */
const char *alkw_request_field(int64_t which) {
    if (!current) stop("'request' is the request being answered, and there isn't one here.");
    return which == 0 ? current->method : which == 1 ? current->path : current->body;
}

static void add_json_text(Buffer *b, const char *text) {
    add_text(b, "\"");
    for (const unsigned char *c = (const unsigned char *)text; *c; c++) {
        if (*c == '"' || *c == '\\') { char two[2] = {'\\', (char)*c}; add(b, two, 2); }
        else if (*c < 32) addf(b, "\\u%04x", *c);
        else add(b, (const char *)c, 1);
    }
    add_text(b, "\"");
}

/* show request: GET /orders */
char *alkw_request_text(void *request, void *(*alloc)(int64_t)) {
    char said[2048];
    snprintf(said, sizeof said, "%s %s", current ? current->method : "", current ? current->path : "");
    char *made = alloc((int64_t)strlen(said) + 1);
    strcpy(made, said);
    (void)request;
    return made;
}

/* show the form: its fields, as JSON */
char *alkw_form_text(void *form, void *(*alloc)(int64_t)) {
    Buffer b = {0};
    add_text(&b, "{");
    if (current) {
        read_fields(current);
        int first = 1;
        for (size_t i = 0; i < current->field_count; i++) {
            if (!current->fields[i].name) continue;
            if (!first) add_text(&b, ", ");
            add_json_text(&b, current->fields[i].name);
            add_text(&b, ": ");
            add_json_text(&b, current->fields[i].value);
            first = 0;
        }
    }
    add_text(&b, "}");
    char *made = alloc((int64_t)b.length + 1);
    memcpy(made, b.text, b.length + 1);
    free(b.text);
    (void)form;
    return made;
}

/* --- serving ------------------------------------------------------------------------------------------- */

void alkw_route(const char *method, const char *path, Handler handler) {
    routes = realloc(routes, (route_count + 1) * sizeof *routes);
    if (!routes) stop("There was no memory left for the website.");
    routes[route_count].method = _strdup(method);
    routes[route_count].path = _strdup(path);
    routes[route_count].handler = handler;
    route_count++;
}

static int same_path(const char *route, const char *path) {
    size_t a = strlen(route), b = strlen(path);
    if (a > 1 && route[a - 1] == '/') a--;  /* /orders/ is /orders */
    if (b > 1 && path[b - 1] == '/') b--;
    return a == b && memcmp(route, path, a) == 0;
}

/* The route for this request; *other: whether the address has steps for another method. */
static Route *route_for(Request *r, int *other) {
    *other = 0;
    const char *method = strcmp(r->method, "HEAD") == 0 ? "GET" : r->method;
    for (size_t i = 0; i < route_count; i++) {
        if (!same_path(routes[i].path, r->path)) continue;
        if ((strcmp(routes[i].method, "LIVE") == 0) != (strcmp(method, "LIVE") == 0)) continue;
        if (strcmp(routes[i].method, method) == 0) return &routes[i];
        *other = 1;
    }
    return NULL;
}

static void free_request(Request *r) {
    for (size_t i = 0; i < r->field_count; i++) {
        if (r->fields[i].owned) {
            free(r->fields[i].name);
            free(r->fields[i].value);
        }
    }
    free(r->fields);
    r->fields = NULL;
    r->field_count = r->field_room = 0;
    r->fields_read = 0;
}

static int send_all(SOCKET s, const char *data, size_t length) {
    while (length) {
        int sent = send(s, data, length > 0x40000000 ? 0x40000000 : (int)length, 0);
        if (sent <= 0) return 0;
        data += sent;
        length -= (size_t)sent;
    }
    return 1;
}

/* Find "\r\n\r\n" (or "\n\n"): the end of the headers, or NULL. */
static char *headers_end(char *start, size_t length) {
    for (size_t i = 0; i + 1 < length; i++) {
        if (start[i] == '\n' && start[i + 1] == '\n') return start + i + 2;
        if (i + 3 < length && start[i] == '\r' && start[i + 1] == '\n' && start[i + 2] == '\r' && start[i + 3] == '\n')
            return start + i + 4;
    }
    return NULL;
}

static int header_is(const char *line, const char *name, const char **value) {
    size_t n = strlen(name);
    if (_strnicmp(line, name, n) != 0 || line[n] != ':') return 0;
    const char *v = line + n + 1;
    while (*v == ' ' || *v == '\t') v++;
    *value = v;
    return 1;
}

static void quick_answer(SOCKET s, int status, const char *what) {
    Request r = {0};
    r.keep_alive = 0;
    error_page(&r, status, what);
    send_all(s, r.answer.text, r.answer.length);
    free(r.answer.text);
}

/* --- live connections (WebSocket) ---------------------------------------------------------------------------

   Both ways round, in one table, so 'send "hi" to chat' is the same whichever way a connection was made:
   - someone connecting to the website ('when a message arrives at /chat:'): the connection's thread does the
     handshake, then reads its messages; each text message is handed to the program's thread like a request,
     and its steps run there (with 'message' and 'connection');
   - the program connecting somewhere ('open a live connection to "ws://..." and call it chat'): Windows' WinHTTP,
     with a thread that receives its messages into a queue, which the program takes them from (alkw_live_next), or,
     in a program with a window, which wakes the window's loop (a WM_APP message with LIVE_EVENT).
   A connection is numbered from 1; the program holds the number. */

#define LIVE_EVENT 1048576            /* (as alankar/translator/live.py has it) */
#define MAX_MESSAGE (16 * 1024 * 1024)

typedef struct Live {
    int64_t id;
    int client;                       /* the program opened it (WinHTTP); otherwise someone connected to the website */
    SOCKET socket;                    /* (to the website) */
    HINTERNET session, link, socket_handle;  /* (the program's own) */
#if !defined(_WIN32) && defined(ALANKAR_INTERNET)
    Net *net;                         /* (the program's own, on Linux) */
    char *early;                      /* what came after the handshake's answer, before the first read */
    size_t early_length;
#endif
    char path[512];                   /* the website's address it came to (/chat) */
    SRWLOCK sending;
    volatile LONG open, uses;         /* uses: the table's, and each step using it just now */
    struct Live *next;
} Live;

static SRWLOCK live_lock = SRWLOCK_INIT;
static Live *lives;
static int64_t lives_made;
static char live_problem[1024];

static Live *live_new(int client) {
    Live *l = room(sizeof *l);
    memset(l, 0, sizeof *l);
    l->client = client;
    l->socket = INVALID_SOCKET;
    InitializeSRWLock(&l->sending);
    l->open = 1;
    l->uses = 1;
    AcquireSRWLockExclusive(&live_lock);
    l->id = ++lives_made;
    l->next = lives;
    lives = l;
    ReleaseSRWLockExclusive(&live_lock);
    return l;
}

static Live *live_get(int64_t id) {
    AcquireSRWLockShared(&live_lock);
    Live *l = lives;
    while (l && l->id != id) l = l->next;
    if (l) InterlockedIncrement(&l->uses);
    ReleaseSRWLockShared(&live_lock);
    return l;
}

static void live_put(Live *l) {
    if (InterlockedDecrement(&l->uses) == 0) {
        if (l->socket_handle) WinHttpCloseHandle(l->socket_handle);
        if (l->link) WinHttpCloseHandle(l->link);
        if (l->session) WinHttpCloseHandle(l->session);
#if !defined(_WIN32) && defined(ALANKAR_INTERNET)
        if (l->net) alk_net_close(l->net);
        free(l->early);
#endif
        free(l);
    }
}

/* Closed: out of the table (a step still using it keeps it until it is done). */
static void live_gone(Live *l) {
    AcquireSRWLockExclusive(&l->sending);  /* (so nothing is being sent to it as it goes) */
    InterlockedExchange(&l->open, 0);
    ReleaseSRWLockExclusive(&l->sending);
    AcquireSRWLockExclusive(&live_lock);
    for (Live **at = &lives; *at; at = &(*at)->next)
        if (*at == l) { *at = l->next; break; }
    ReleaseSRWLockExclusive(&live_lock);
    live_put(l);
}

/* show connection */
char *alkw_live_text(void *connection, void *(*alloc)(int64_t)) {
    char said[64];
    snprintf(said, sizeof said, "a live connection (number %lld)", (long long)(intptr_t)connection);
    char *made = alloc((int64_t)strlen(said) + 1);
    strcpy(made, said);
    return made;
}

/* -- the website's side --------------------------------------------------------------------------------------- */

static const char base64_letters[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

/* The answer to a browser's Sec-WebSocket-Key: base64(SHA-1(key + the protocol's own text)). */
static int live_accept_key(const char *key, char *out, size_t size) {
    char joined[256];
    int length = snprintf(joined, sizeof joined, "%s258EAFA5-E914-47DA-95CA-C5AB0DC85B11", key);
    if (length <= 0 || length >= (int)sizeof joined || size < 29) return 0;
    unsigned char hash[20];
#ifdef _WIN32
    if (BCryptHash(BCRYPT_SHA1_ALG_HANDLE, NULL, 0, (PUCHAR)joined, (ULONG)length, hash, 20) != 0) return 0;
#else
    OldHash sha1;
    old_hash_start(&sha1, 1);
    old_hash_add(&sha1, (const unsigned char *)joined, (size_t)length);
    old_hash_end(&sha1, hash);
#endif
    size_t o = 0;
    for (int i = 0; i < 20; i += 3) {
        unsigned v = hash[i] << 16 | (i + 1 < 20 ? hash[i + 1] << 8 : 0) | (i + 2 < 20 ? hash[i + 2] : 0);
        out[o++] = base64_letters[v >> 18 & 63];
        out[o++] = base64_letters[v >> 12 & 63];
        out[o++] = i + 1 < 20 ? base64_letters[v >> 6 & 63] : '=';
        out[o++] = i + 2 < 20 ? base64_letters[v & 63] : '=';
    }
    out[o] = 0;
    return 1;
}

static Route *live_route(const char *path) {
    for (size_t i = 0; i < route_count; i++)
        if (strcmp(routes[i].method, "LIVE") == 0 && same_path(routes[i].path, path)) return &routes[i];
    return NULL;
}

/* One frame to a browser (the website's frames aren't masked). */
static int live_frame(SOCKET s, int opcode, const char *data, size_t length) {
    unsigned char head[10];
    size_t used = 2;
    head[0] = (unsigned char)(0x80 | opcode);
    if (length < 126) head[1] = (unsigned char)length;
    else if (length < 65536) { head[1] = 126; head[2] = (unsigned char)(length >> 8); head[3] = (unsigned char)length; used = 4; }
    else {
        head[1] = 127;
        for (int i = 0; i < 8; i++) head[2 + i] = (unsigned char)((uint64_t)length >> (56 - 8 * i));
        used = 10;
    }
    return send_all(s, (const char *)head, used) && (length == 0 || send_all(s, data, length));
}

typedef struct { SOCKET s; const char *early; size_t early_length, early_at; } LiveReader;

static int live_take(LiveReader *r, void *into, size_t length) {
    char *to = into;
    while (length && r->early_at < r->early_length) {
        *to++ = r->early[r->early_at++];
        length--;
    }
    while (length) {
        int got = recv(r->s, to, (int)(length > 0x10000000 ? 0x10000000 : length), 0);
        if (got <= 0) return 0;
        to += got;
        length -= (size_t)got;
    }
    return 1;
}

/* A browser's live connection to the website, after the handshake: its messages, until it closes. */
static void live_session(SOCKET s, const char *path, const char *early, size_t early_length) {
    Live *l = live_new(0);
    l->socket = s;
    snprintf(l->path, sizeof l->path, "%s", path);
    socket_waits(s, SO_RCVTIMEO, 0);  /* (for ever) */
    LiveReader reader = {s, early, early_length, 0};
    Buffer message = {0};
    int kind = 0;
    HANDLE done = CreateEventA(NULL, FALSE, FALSE, NULL);
    for (;;) {
        unsigned char head[2], mask[4];
        if (!live_take(&reader, head, 2)) break;
        int last = head[0] & 0x80, opcode = head[0] & 0x0F;
        uint64_t length = head[1] & 0x7F;
        if (length == 126) {
            unsigned char b[2];
            if (!live_take(&reader, b, 2)) break;
            length = (uint64_t)b[0] << 8 | b[1];
        } else if (length == 127) {
            unsigned char b[8];
            if (!live_take(&reader, b, 8)) break;
            length = 0;
            for (int i = 0; i < 8; i++) length = length << 8 | b[i];
        }
        if (!(head[1] & 0x80) || !live_take(&reader, mask, 4)) break;  /* (a browser's frames are masked) */
        if (length > MAX_MESSAGE || message.length + length > MAX_MESSAGE) {
            AcquireSRWLockExclusive(&l->sending);
            live_frame(s, 8, "\x03\xF1", 2);  /* 1009: too big */
            ReleaseSRWLockExclusive(&l->sending);
            break;
        }
        char *payload = room((size_t)length + 1);
        if (!live_take(&reader, payload, (size_t)length)) { free(payload); break; }
        for (uint64_t i = 0; i < length; i++) payload[i] ^= mask[i & 3];
        if (opcode == 8) {  /* closing: say so back */
            AcquireSRWLockExclusive(&l->sending);
            live_frame(s, 8, payload, length >= 2 ? 2 : 0);
            ReleaseSRWLockExclusive(&l->sending);
            free(payload);
            break;
        }
        if (opcode == 9) {  /* ping: pong */
            AcquireSRWLockExclusive(&l->sending);
            live_frame(s, 10, payload, (size_t)length);
            ReleaseSRWLockExclusive(&l->sending);
            free(payload);
            continue;
        }
        if (opcode == 10) { free(payload); continue; }
        if (opcode == 1 || opcode == 2) { message.length = 0; kind = opcode; }
        else if (opcode != 0) { free(payload); break; }
        add(&message, payload, (size_t)length);
        free(payload);
        if (!last) continue;
        if (kind == 1 && !stopping) {  /* a text message: its steps, on the program's thread */
            Request q = {0};
            strcpy(q.method, "LIVE");
            q.path = _strdup(l->path);
            q.query = _strdup("");
            q.body = room(message.length + 1);
            memcpy(q.body, message.text, message.length);
            q.body[message.length] = 0;
            q.body_length = message.length;
            q.live = l->id;
            q.done = done;
            AcquireSRWLockExclusive(&queue_lock);
            if (!stopping) {
                if (queue_last) queue_last->next = &q; else queue_first = &q;
                queue_last = &q;
                ReleaseSRWLockExclusive(&queue_lock);
                WakeConditionVariable(&queue_ready);
                WaitForSingleObject(done, INFINITE);
            } else ReleaseSRWLockExclusive(&queue_lock);
            free(q.path);
            free(q.query);
            free(q.body);
            free_request(&q);
            free(q.answer.text);
            free(q.page.text);
        }
        message.length = 0;
    }
    free(message.text);
    CloseHandle(done);
    live_gone(l);
}

/* The handshake, for a request to an address with 'when a message arrives at ...:'. */
static int live_begin(SOCKET s, const char *key) {
    char accept_key[64];
    if (!key[0] || !live_accept_key(key, accept_key, sizeof accept_key)) {
        quick_answer(s, 400, "That isn't a live connection this website understands.");
        return 0;
    }
    char said[256];
    int length = snprintf(said, sizeof said, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                                             "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n", accept_key);
    return send_all(s, said, (size_t)length);
}

/* 'message' and 'connection', in the steps for 'when a message arrives at /chat:' */
const char *alkw_live_message(void) { return current ? current->body : ""; }
void *alkw_live_connection(void) { return (void *)(intptr_t)(current ? current->live : 0); }

/* -- the program's own (WinHTTP) ------------------------------------------------------------------------------- */

typedef struct LiveEvent { int64_t id; char *text; struct LiveEvent *next; } LiveEvent;  /* text NULL: it closed */

static SRWLOCK events_lock = SRWLOCK_INIT;
static CONDITION_VARIABLE events_ready = CONDITION_VARIABLE_INIT;
static LiveEvent *events_first, *events_last;
static volatile LONG clients_open;
static DWORD window_thread;           /* a program with a window: whose loop is woken for each message */
static char *taken_message;           /* the message being handled ('message') */

static void live_event(int64_t id, char *text) {
    LiveEvent *e = room(sizeof *e);
    e->id = id;
    e->text = text;
    e->next = NULL;
    AcquireSRWLockExclusive(&events_lock);
    if (events_last) events_last->next = e; else events_first = e;
    events_last = e;
    ReleaseSRWLockExclusive(&events_lock);
    WakeAllConditionVariable(&events_ready);
    if (window_thread) PostThreadMessageW(window_thread, 0x8000 /* WM_APP */, LIVE_EVENT, 0);
}

#ifdef _WIN32
static DWORD WINAPI live_receiving(void *given) {
    Live *l = given;
    size_t room_for = 64 * 1024, have = 0;
    char *text = room(room_for);
    for (;;) {
        if (room_for - have < 4096) {
            if (room_for >= MAX_MESSAGE) break;
            room_for *= 2;
            char *bigger = realloc(text, room_for);
            if (!bigger) break;
            text = bigger;
        }
        DWORD got = 0;
        WINHTTP_WEB_SOCKET_BUFFER_TYPE type;
        if (WinHttpWebSocketReceive(l->socket_handle, text + have, (DWORD)(room_for - have - 1), &got, &type) != 0)
            break;
        have += got;
        if (type == WINHTTP_WEB_SOCKET_CLOSE_BUFFER_TYPE) break;
        if (type == WINHTTP_WEB_SOCKET_UTF8_MESSAGE_BUFFER_TYPE) {
            char *message = room(have + 1);
            memcpy(message, text, have);
            message[have] = 0;
            live_event(l->id, message);
            have = 0;
        } else if (type == WINHTTP_WEB_SOCKET_BINARY_MESSAGE_BUFFER_TYPE) have = 0;  /* (only text is read) */
    }
    free(text);
    InterlockedDecrement(&clients_open);
    live_event(l->id, NULL);
    live_gone(l);
    live_put(l);  /* (the thread's own) */
    return 0;
}

static void *live_failed(const char *form, const char *address) {
    snprintf(live_problem, sizeof live_problem, form, address);
    return NULL;
}

/* open a live connection to "ws://localhost:8000/chat": its number, or 0 (then alkw_live_problem says why) */
void *alkw_live_open(const char *address) {
    char web[2048];
    if (_strnicmp(address, "ws://", 5) == 0) snprintf(web, sizeof web, "http://%s", address + 5);
    else if (_strnicmp(address, "wss://", 6) == 0) snprintf(web, sizeof web, "https://%s", address + 6);
    else if (_strnicmp(address, "http://", 7) == 0 || _strnicmp(address, "https://", 8) == 0)
        snprintf(web, sizeof web, "%s", address);
    else return live_failed("'%s' isn't the address of a live connection: it starts with ws:// (or wss://), as "
                            "in \"ws://localhost:8000/chat\".", address);
    wchar_t wide[2048], host[512], path[1536];
    if (!MultiByteToWideChar(CP_UTF8, 0, web, -1, wide, 2048))
        return live_failed("The address '%s' is too long.", address);
    URL_COMPONENTS parts = {0};
    parts.dwStructSize = sizeof parts;
    parts.lpszHostName = host;
    parts.dwHostNameLength = 512;
    parts.lpszUrlPath = path;
    parts.dwUrlPathLength = 1536;
    parts.dwSchemeLength = (DWORD)-1;
    parts.dwExtraInfoLength = (DWORD)-1;
    if (!WinHttpCrackUrl(wide, 0, 0, &parts)) return live_failed("'%s' isn't an address I can read.", address);
    if (parts.dwExtraInfoLength) wcsncat(path, parts.lpszExtraInfo, parts.dwExtraInfoLength);
    Live *l = live_new(1);
    l->session = WinHttpOpen(L"Alankar", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME,
                             WINHTTP_NO_PROXY_BYPASS, 0);
    l->link = l->session ? WinHttpConnect(l->session, host, parts.nPort, 0) : NULL;
    HINTERNET request = l->link ? WinHttpOpenRequest(l->link, L"GET", path[0] ? path : L"/", NULL, NULL, NULL,
                                                     parts.nScheme == INTERNET_SCHEME_HTTPS ? WINHTTP_FLAG_SECURE : 0)
                                : NULL;
    DWORD status = 0, size = sizeof status;
    int upgraded = request && WinHttpSetOption(request, WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET, NULL, 0)
                   && WinHttpSendRequest(request, WINHTTP_NO_ADDITIONAL_HEADERS, 0, NULL, 0, 0, 0)
                   && WinHttpReceiveResponse(request, NULL)
                   && WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                                          WINHTTP_HEADER_NAME_BY_INDEX, &status, &size, WINHTTP_NO_HEADER_INDEX)
                   && status == 101;
    if (upgraded) l->socket_handle = WinHttpWebSocketCompleteUpgrade(request, 0);
    if (request) WinHttpCloseHandle(request);
    if (!l->socket_handle) {
        live_gone(l);
        if (status) {
            char said[64];
            snprintf(said, sizeof said, "%lu", (unsigned long)status);
            snprintf(live_problem, sizeof live_problem, "I couldn't open a live connection to '%s': it answered "
                     "with code %s, not as a live connection.", address, said);
            return NULL;
        }
        return live_failed("I couldn't open a live connection to '%s': there was no answer.", address);
    }
    InterlockedIncrement(&clients_open);
    InterlockedIncrement(&l->uses);  /* (the receiving thread's; the table has its own until it closes) */
    int64_t id = l->id;
    HANDLE thread = CreateThread(NULL, 0, live_receiving, l, 0, NULL);
    if (!thread) stop("Windows couldn't start receiving a live connection's messages.");
    CloseHandle(thread);
    return (void *)(intptr_t)id;
}

#elif defined(ALANKAR_INTERNET)
/* One frame to the server (a client's frames are masked, with 4 random bytes each). */
static int client_frame(Net *n, int opcode, const char *data, size_t length) {
    unsigned char head[14], mask[4];
    size_t used = 2;
    if (getrandom(mask, sizeof mask, 0) != (ssize_t)sizeof mask) return 0;
    head[0] = (unsigned char)(0x80 | opcode);
    if (length < 126) head[1] = (unsigned char)(0x80 | length);
    else if (length < 65536) {
        head[1] = 0x80 | 126;
        head[2] = (unsigned char)(length >> 8);
        head[3] = (unsigned char)length;
        used = 4;
    } else {
        head[1] = 0x80 | 127;
        for (int i = 0; i < 8; i++) head[2 + i] = (unsigned char)((uint64_t)length >> (56 - 8 * i));
        used = 10;
    }
    memcpy(head + used, mask, 4);
    used += 4;
    char *masked = room(length ? length : 1);
    for (size_t i = 0; i < length; i++) masked[i] = (char)(data[i] ^ mask[i & 3]);
    int sent = alk_net_write(n, (const char *)head, used) == 0 && (length == 0 || alk_net_write(n, masked, length) == 0);
    free(masked);
    return sent;
}

typedef struct { Net *n; const char *early; size_t early_length, early_at; } NetReader;

static int net_take(NetReader *r, void *into, size_t length) {
    char *to = into;
    while (length && r->early_at < r->early_length) {
        *to++ = r->early[r->early_at++];
        length--;
    }
    while (length) {
        int64_t got = alk_net_read(r->n, to, length > 0x10000000 ? 0x10000000 : length);
        if (got <= 0) return 0;
        to += got;
        length -= (size_t)got;
    }
    return 1;
}

static DWORD WINAPI live_receiving(void *given) {
    Live *l = given;
    NetReader reader = {l->net, l->early, l->early_length, 0};
    Buffer message = {0};
    int kind = 0;
    for (;;) {
        unsigned char head[2];
        if (!net_take(&reader, head, 2)) break;
        int last = head[0] & 0x80, opcode = head[0] & 0x0F;
        uint64_t length = head[1] & 0x7F;
        if (length == 126) {
            unsigned char b[2];
            if (!net_take(&reader, b, 2)) break;
            length = (uint64_t)b[0] << 8 | b[1];
        } else if (length == 127) {
            unsigned char b[8];
            if (!net_take(&reader, b, 8)) break;
            length = 0;
            for (int i = 0; i < 8; i++) length = length << 8 | b[i];
        }
        if (head[1] & 0x80) break;  /* (a server's frames aren't masked) */
        if (length > MAX_MESSAGE || message.length + length > MAX_MESSAGE) {
            AcquireSRWLockExclusive(&l->sending);
            client_frame(l->net, 8, "\x03\xF1", 2);  /* 1009: too big */
            ReleaseSRWLockExclusive(&l->sending);
            break;
        }
        char *payload = room((size_t)length + 1);
        if (!net_take(&reader, payload, (size_t)length)) { free(payload); break; }
        if (opcode == 8) {  /* closing: say so back (unless the program closed it first, and this is the reply) */
            AcquireSRWLockExclusive(&l->sending);
            if (l->open) client_frame(l->net, 8, payload, length >= 2 ? 2 : 0);
            ReleaseSRWLockExclusive(&l->sending);
            free(payload);
            break;
        }
        if (opcode == 9) {  /* ping: pong */
            AcquireSRWLockExclusive(&l->sending);
            client_frame(l->net, 10, payload, (size_t)length);
            ReleaseSRWLockExclusive(&l->sending);
            free(payload);
            continue;
        }
        if (opcode == 10) { free(payload); continue; }
        if (opcode == 1 || opcode == 2) { message.length = 0; kind = opcode; }
        else if (opcode != 0) { free(payload); break; }
        add(&message, payload, (size_t)length);
        free(payload);
        if (!last) continue;
        if (kind == 1) {  /* (only text is read) */
            char *text = room(message.length + 1);
            memcpy(text, message.text, message.length);
            text[message.length] = 0;
            live_event(l->id, text);
        }
        message.length = 0;
    }
    free(message.text);
    InterlockedDecrement(&clients_open);
    live_event(l->id, NULL);
    live_gone(l);
    live_put(l);  /* (the thread's own) */
    return 0;
}

static void *live_failed(const char *form, const char *address) {
    snprintf(live_problem, sizeof live_problem, form, address);
    return NULL;
}

/* open a live connection to "ws://localhost:8000/chat" (or wss://): its number, or 0 (alkw_live_problem says why) */
void *alkw_live_open(const char *address) {
    char web[2048];
    if (_strnicmp(address, "ws://", 5) == 0) snprintf(web, sizeof web, "http://%s", address + 5);
    else if (_strnicmp(address, "wss://", 6) == 0) snprintf(web, sizeof web, "https://%s", address + 6);
    else if (_strnicmp(address, "http://", 7) == 0 || _strnicmp(address, "https://", 8) == 0)
        snprintf(web, sizeof web, "%s", address);
    else return live_failed("'%s' isn't the address of a live connection: it starts with ws:// (or wss://), as "
                            "in \"ws://localhost:8000/chat\".", address);
    unsigned char nonce[16];
    if (getrandom(nonce, sizeof nonce, 0) != (ssize_t)sizeof nonce)
        return live_failed("I couldn't open a live connection to '%s': this computer gave no randomness.", address);
    char key[32];
    size_t o = 0;
    for (int i = 0; i < 16; i += 3) {
        unsigned v = nonce[i] << 16 | (i + 1 < 16 ? nonce[i + 1] << 8 : 0) | (i + 2 < 16 ? nonce[i + 2] : 0);
        key[o++] = base64_letters[v >> 18 & 63];
        key[o++] = base64_letters[v >> 12 & 63];
        key[o++] = i + 1 < 16 ? base64_letters[v >> 6 & 63] : '=';
        key[o++] = i + 2 < 16 ? base64_letters[v & 63] : '=';
    }
    key[o] = 0;
    char headers[256];
    snprintf(headers, sizeof headers, "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
             "Sec-WebSocket-Version: 13\r\n", key);
    HttpHead head;
    char *early = NULL, why[1024], expected[64];
    int64_t early_length = 0;
    Net *n = alk_net_exchange(web, headers, &head, &early, &early_length, why, sizeof why);
    if (!n) {
        snprintf(live_problem, sizeof live_problem, "I couldn't open a live connection to '%.500s': %s.", address,
                 why);
        return NULL;
    }
    if (head.status != 101 || !head.upgrade || !live_accept_key(key, expected, sizeof expected) ||
        strcmp(expected, head.accept) != 0) {
        alk_net_close(n);
        free(early);
        if (head.status != 101)
            snprintf(live_problem, sizeof live_problem, "I couldn't open a live connection to '%.500s': it answered "
                     "with code %d, not as a live connection.", address, head.status);
        else
            snprintf(live_problem, sizeof live_problem, "I couldn't open a live connection to '%.500s': its answer "
                     "wasn't a proper live connection's.", address);
        return NULL;
    }
    Live *l = live_new(1);
    l->net = n;
    l->early = early;
    l->early_length = (size_t)early_length;
    InterlockedIncrement(&clients_open);
    InterlockedIncrement(&l->uses);  /* (the receiving thread's; the table has its own until it closes) */
    int64_t id = l->id;
    HANDLE thread = CreateThread(NULL, 0, live_receiving, l, 0, NULL);
    if (!thread) stop("Linux couldn't start receiving a live connection's messages.");
    CloseHandle(thread);
    return (void *)(intptr_t)id;
}
#else
static void *live_failed(const char *form, const char *address) {
    snprintf(live_problem, sizeof live_problem, form, address);
    return NULL;
}

void *alkw_live_open(const char *address) {  /* (not reached: a program that opens one is built with the client) */
    return live_failed("This program was built without its internet client, so it can't open a live connection "
                       "('%s').", address);
}
#endif

const char *alkw_live_problem(void) { return live_problem; }

/* --- sending to a page ------------------------------------------------------------------------------------- */

static char send_problem[2048];

const char *alkw_send_problem(void) { return send_problem; }
void alkw_free(void *made) { free(made); }

static char *send_failed(const char *form, const char *address, unsigned long code) {
    snprintf(send_problem, sizeof send_problem, form, address, code);
    return NULL;
}

/* 'send booking to the page at "http://localhost:8000/book"': POST the body (as JSON when json is 1, otherwise
   as plain text) and give back the answer's text (to be freed with alkw_free), or NULL when there was no answer
   or the answer was an error (then alkw_send_problem says why). */
char *alkw_send_page(const char *address, const char *body, int64_t json) {
#ifdef _WIN32
    wchar_t wide[2048], host[512], path[1536];
    if (!MultiByteToWideChar(CP_UTF8, 0, address, -1, wide, 2048))
        return send_failed("The address '%s' is too long.", address, 0);
    URL_COMPONENTS parts = {0};
    parts.dwStructSize = sizeof parts;
    parts.lpszHostName = host;
    parts.dwHostNameLength = 512;
    parts.lpszUrlPath = path;
    parts.dwUrlPathLength = 1536;
    parts.dwSchemeLength = (DWORD)-1;
    parts.dwExtraInfoLength = (DWORD)-1;
    if (!WinHttpCrackUrl(wide, 0, 0, &parts))
        return send_failed("'%s' isn't an address I can read: it starts with http:// or https://.", address, 0);
    if (parts.dwExtraInfoLength) wcsncat(path, parts.lpszExtraInfo, parts.dwExtraInfoLength);
    HINTERNET session = WinHttpOpen(L"Alankar", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME,
                                    WINHTTP_NO_PROXY_BYPASS, 0);
    HINTERNET link = session ? WinHttpConnect(session, host, parts.nPort, 0) : NULL;
    HINTERNET request = link ? WinHttpOpenRequest(link, L"POST", path[0] ? path : L"/", NULL, NULL, NULL,
                                                  parts.nScheme == INTERNET_SCHEME_HTTPS ? WINHTTP_FLAG_SECURE : 0)
                             : NULL;
    const wchar_t *type = json ? L"Content-Type: application/json; charset=utf-8\r\n"
                               : L"Content-Type: text/plain; charset=utf-8\r\n";
    DWORD length = (DWORD)strlen(body), status = 0, size = sizeof status;
    int sent = request && WinHttpSendRequest(request, type, (DWORD)-1L, (void *)body, length, length, 0)
               && WinHttpReceiveResponse(request, NULL)
               && WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                                      WINHTTP_HEADER_NAME_BY_INDEX, &status, &size, WINHTTP_NO_HEADER_INDEX);
    char *answer = NULL;
    size_t have = 0, room_for = 0;
    if (sent && status < 400) {
        for (;;) {
            DWORD ready = 0, got = 0;
            if (!WinHttpQueryDataAvailable(request, &ready) || ready == 0) break;
            if (have + ready + 1 > room_for) {
                room_for = (have + ready + 1) * 2;
                char *bigger = realloc(answer, room_for);
                if (!bigger) stop("There was no memory left for the page's answer.");
                answer = bigger;
            }
            if (!WinHttpReadData(request, answer + have, ready, &got)) break;
            have += got;
        }
        if (!answer) answer = room(1);
        answer[have] = 0;
    }
    if (request) WinHttpCloseHandle(request);
    if (link) WinHttpCloseHandle(link);
    if (session) WinHttpCloseHandle(session);
    if (!sent) return send_failed("I couldn't send to the page at '%s': there was no answer.", address, 0);
    if (status >= 400) return send_failed("The page at '%s' answered with code %lu.", address, status);
    return answer;
#elif defined(ALANKAR_INTERNET)
    int64_t status = 0;
    char *answer = NULL;
    int failed = alk_net_request("POST", address, json ? "Content-Type: application/json; charset=utf-8\r\n"
                                                       : "Content-Type: text/plain; charset=utf-8\r\n",
                                 body, &status, &answer);
    if (failed) {
        snprintf(send_problem, sizeof send_problem, "I couldn't send to the page at '%.500s': %s.", address, answer);
        free(answer);
        return NULL;
    }
    if (status >= 400) {
        free(answer);
        return send_failed("The page at '%s' answered with code %lu.", address, (unsigned long)status);
    }
    return answer;
#else
    (void)body, (void)json;
    return send_failed("This program was built without its internet client, so it can't send to the page at "
                       "'%s'.", address, 0);
#endif
}

/* The program's next message ('when a message arrives from chat:'): the number of its connection, or 0 when
   every connection it opened has closed. wait 0: only if one is waiting already (a window's loop). */
int64_t alkw_live_next(int64_t wait) {
    AcquireSRWLockExclusive(&events_lock);
    for (;;) {
        LiveEvent *e = events_first;
        if (e) {
            events_first = e->next;
            if (!events_first) events_last = NULL;
            ReleaseSRWLockExclusive(&events_lock);
            int64_t id = e->id;
            char *text = e->text;
            free(e);
            if (!text) {  /* (closed) */
                AcquireSRWLockExclusive(&events_lock);
                continue;
            }
            free(taken_message);
            taken_message = text;
            return id;
        }
        if (!wait || clients_open <= 0) break;
        SleepConditionVariableSRW(&events_ready, &events_lock, INFINITE, 0);
    }
    ReleaseSRWLockExclusive(&events_lock);
    return 0;
}

const char *alkw_live_taken(void) { return taken_message ? taken_message : ""; }

/* A program with a window: its loop is woken for each message. */
void alkw_live_windowed(void) { window_thread = GetCurrentThreadId(); }

/* -- both -------------------------------------------------------------------------------------------------- */

/* send "hi" to chat: nothing happens if it has closed */
void alkw_live_send(void *connection, const char *text) {
    Live *l = live_get((int64_t)(intptr_t)connection);
    if (!l) return;
    AcquireSRWLockExclusive(&l->sending);
    if (l->open) {
        if (l->client)
#ifdef _WIN32
            WinHttpWebSocketSend(l->socket_handle, WINHTTP_WEB_SOCKET_UTF8_MESSAGE_BUFFER_TYPE, (void *)text,
                                 (DWORD)strlen(text));
#elif defined(ALANKAR_INTERNET)
            client_frame(l->net, 1, text, strlen(text));
#else
            ;
#endif
        else
            live_frame(l->socket, 1, text, strlen(text));
    }
    ReleaseSRWLockExclusive(&l->sending);
    live_put(l);
}

/* send "hi" to everyone at /chat */
void alkw_live_send_all(const char *path, const char *text) {
    AcquireSRWLockShared(&live_lock);
    size_t count = 0;
    for (Live *l = lives; l; l = l->next) count++;
    Live **all = room((count ? count : 1) * sizeof *all);
    size_t found = 0;
    for (Live *l = lives; l; l = l->next)
        if (!l->client && same_path(l->path, path)) {
            InterlockedIncrement(&l->uses);
            all[found++] = l;
        }
    ReleaseSRWLockShared(&live_lock);
    size_t length = strlen(text);
    for (size_t i = 0; i < found; i++) {
        AcquireSRWLockExclusive(&all[i]->sending);
        if (all[i]->open) live_frame(all[i]->socket, 1, text, length);
        ReleaseSRWLockExclusive(&all[i]->sending);
        live_put(all[i]);
    }
    free(all);
}

/* close chat */
void alkw_live_close(void *connection) {
    Live *l = live_get((int64_t)(intptr_t)connection);
    if (!l) return;
    AcquireSRWLockExclusive(&l->sending);
    if (InterlockedExchange(&l->open, 0)) {
        if (l->client) {
#ifdef _WIN32
            WinHttpWebSocketShutdown(l->socket_handle, WINHTTP_WEB_SOCKET_SUCCESS_CLOSE_STATUS, NULL, 0);
#elif defined(ALANKAR_INTERNET)
            client_frame(l->net, 8, "\x03\xE8", 2);  /* 1000: done (the server's reply ends the receiving) */
#endif
        } else {
            live_frame(l->socket, 8, "\x03\xE8", 2);  /* 1000: done */
            shutdown(l->socket, SD_SEND);
        }
    }
    ReleaseSRWLockExclusive(&l->sending);
    live_put(l);
}

static DWORD WINAPI connection(void *given) {
    SOCKET s = (SOCKET)(uintptr_t)given;
    socket_waits(s, SO_RCVTIMEO, IDLE_SECONDS * 1000);
    socket_waits(s, SO_SNDTIMEO, IDLE_SECONDS * 1000);
    BOOL yes = TRUE;
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&yes, sizeof yes);
    Request r = {0};
    r.socket = s;
    r.done = CreateEventA(NULL, FALSE, FALSE, NULL);
    char *data = room(MAX_HEADER + 1);
    size_t have = 0;
    for (;;) {
        /* the first line and the headers */
        char *end;
        while (!(end = headers_end(data, have))) {
            if (have >= MAX_HEADER) { quick_answer(s, 431, "The request's headers are too long."); goto finished; }
            int got = recv(s, data + have, (int)(MAX_HEADER - have), 0);
            if (got <= 0) goto finished;
            have += (size_t)got;
        }
        size_t header_length = (size_t)(end - data);
        char saved = *end;
        *end = 0;
        /* the first line: METHOD /path?query HTTP/1.1 */
        char *line_end = strpbrk(data, "\r\n");
        char *method_end = memchr(data, ' ', (size_t)(line_end - data));
        char *target = method_end ? method_end + 1 : NULL;
        char *target_end = target ? memchr(target, ' ', (size_t)(line_end - target)) : NULL;
        if (!method_end || !target_end || method_end - data >= (int)sizeof r.method || *target != '/') {
            quick_answer(s, 400, "That isn't a request this website understands.");
            goto finished;
        }
        memcpy(r.method, data, (size_t)(method_end - data));
        r.method[method_end - data] = 0;
        int http10 = strncmp(target_end + 1, "HTTP/1.0", 8) == 0;
        r.keep_alive = !http10;
        r.head = strcmp(r.method, "HEAD") == 0;
        size_t target_length = (size_t)(target_end - target);
        char *path = room(target_length + 1);
        memcpy(path, target, target_length);
        path[target_length] = 0;
        char *question = strchr(path, '?');
        if (question) *question = 0;
        char *hash = strchr(path, '#');
        if (hash) *hash = 0;
        r.query = question ? _strdup(question + 1) : _strdup("");
        size_t decoded = decode(path, 0);
        r.path = path;
        /* the headers that matter here */
        long long length = 0;
        int chunked = 0, expect = 0, upgrade = 0;
        char live_key[128] = "";
        r.content_type[0] = 0;
        for (char *h = line_end; h && *h;) {
            while (*h == '\r' || *h == '\n') h++;
            if (!*h) break;
            char *next = strpbrk(h, "\r\n");
            if (next) *next = 0;
            const char *value;
            if (header_is(h, "Content-Length", &value)) length = _strtoi64(value, NULL, 10);
            else if (header_is(h, "Transfer-Encoding", &value)) chunked = _stricmp(value, "identity") != 0;
            else if (header_is(h, "Connection", &value)) {
                if (_stricmp(value, "close") == 0) r.keep_alive = 0;
                else if (_stricmp(value, "keep-alive") == 0) r.keep_alive = 1;
            } else if (header_is(h, "Content-Type", &value)) snprintf(r.content_type, sizeof r.content_type, "%s", value);
            else if (header_is(h, "Expect", &value)) expect = _stricmp(value, "100-continue") == 0;
            else if (header_is(h, "Upgrade", &value)) upgrade = _stricmp(value, "websocket") == 0;
            else if (header_is(h, "Sec-WebSocket-Key", &value)) snprintf(live_key, sizeof live_key, "%s", value);
            h = next ? next + 1 : NULL;
        }
        *end = saved;
        if (decoded != strlen(path)) {  /* (a 0 byte in the address) */
            quick_answer(s, 400, "That address can't be read.");
            goto finished;
        }
        if (chunked) { quick_answer(s, 411, "Send the request's length (Content-Length) with it."); goto finished; }
        if (length < 0 || length > MAX_BODY) { quick_answer(s, 413, "What was sent is too big."); goto finished; }
        /* what was sent with it */
        size_t extra = have - header_length;
        r.body_length = (size_t)length;
        r.body = room(r.body_length + 1);
        size_t taken = extra < r.body_length ? extra : r.body_length;
        memcpy(r.body, data + header_length, taken);
        if (taken < r.body_length && expect) send_all(s, "HTTP/1.1 100 Continue\r\n\r\n", 25);
        while (taken < r.body_length) {
            int got = recv(s, r.body + taken, (int)(r.body_length - taken > 0x40000000 ? 0x40000000 : r.body_length - taken), 0);
            if (got <= 0) goto finished;
            taken += (size_t)got;
        }
        r.body[r.body_length] = 0;
        /* the rest (the next request, sent early) stays */
        size_t used = header_length + (extra < r.body_length ? extra : r.body_length);
        memmove(data, data + used, have - used);
        have -= used;
        /* a live connection: from here on, its messages */
        if (upgrade && strcmp(r.method, "GET") == 0 && live_route(r.path)) {
            if (live_begin(s, live_key)) live_session(s, r.path, data, have);
            goto finished;
        }
        /* answer it */
        r.answered = 0;
        int other;
        Route *route = route_for(&r, &other);
        char found[2048];
        if (!route && live_route(r.path)) {
            r.keep_alive = 0;
            error_page(&r, 426, "This address is for live connections ('open a live connection to ...').");
        } else if (route) {
            AcquireSRWLockExclusive(&queue_lock);
            if (stopping) {
                ReleaseSRWLockExclusive(&queue_lock);
                r.keep_alive = 0;
                error_page(&r, 503, "The website is stopping.");
            } else {
                r.next = NULL;
                if (queue_last) queue_last->next = &r; else queue_first = &r;
                queue_last = &r;
                ReleaseSRWLockExclusive(&queue_lock);
                WakeConditionVariable(&queue_ready);
                WaitForSingleObject(r.done, INFINITE);
            }
        } else if (other) {
            Buffer allow = {0};
            add_text(&allow, "Allow: ");
            for (size_t i = 0, first = 1; i < route_count; i++)
                if (same_path(routes[i].path, r.path)) {
                    add_text(&allow, first ? "" : ", ");
                    add_text(&allow, strcmp(routes[i].method, "GET") == 0 ? "GET, HEAD" : routes[i].method);
                    first = 0;
                }
            add_text(&allow, "\r\n");
            r.answer.length = 0;
            const char *page = "<!doctype html><meta charset=\"utf-8\"><title>405</title><h1>405 Method Not Allowed</h1>"
                               "<p>This address doesn't answer that kind of request.</p>\n";
            answer(&r, 405, "text/html; charset=utf-8", page, strlen(page), allow.text);
            free(allow.text);
        } else if ((strcmp(r.method, "GET") == 0 || r.head) && file_in(static_folder, r.path, found, sizeof found)
                   && send_file(&r, found)) {
        } else {
            error_page(&r, 404, "There is nothing at this address.");
        }
        int keep = r.keep_alive;
        int sent = send_all(s, r.answer.text, r.answer.length);
        free(r.path);
        free(r.query);
        free(r.body);
        r.path = r.query = r.body = NULL;
        free_request(&r);
        if (r.answer.capacity > 1 << 20) { free(r.answer.text); r.answer = (Buffer){0}; }
        if (r.page.capacity > 1 << 20) { free(r.page.text); r.page = (Buffer){0}; }
        if (!sent || !keep) break;
    }
finished:
    free(r.path);
    free(r.query);
    free(r.body);
    free_request(&r);
    free(r.answer.text);
    free(r.page.text);
    free(data);
    CloseHandle(r.done);
    shutdown(s, SD_SEND);
    closesocket(s);
    InterlockedDecrement(&connections);
    return 0;
}

static DWORD WINAPI accepting(void *given) {
    SOCKET on = (SOCKET)(uintptr_t)given;
    for (;;) {
        SOCKET s = accept(on, NULL, NULL);
        if (s == INVALID_SOCKET) {
            if (stopping) return 0;
            Sleep(1);
            continue;
        }
        if (InterlockedIncrement(&connections) > MAX_CONNECTIONS) {
            InterlockedDecrement(&connections);
            quick_answer(s, 503, "The website is too busy just now: try again in a moment.");
            closesocket(s);
            continue;
        }
        HANDLE thread = CreateThread(NULL, 256 * 1024, connection, (void *)(uintptr_t)s,
                                     STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
        if (!thread) {
            InterlockedDecrement(&connections);
            closesocket(s);
        } else CloseHandle(thread);
    }
}

/* Which program listens on a port, if Windows can tell: "server.exe (process 1234)"; "" if not (and on
   Linux). iphlpapi.dll is loaded only here, so a website's program needs nothing more to start. */
static void port_holder(int64_t port, char *said, size_t room) {
    said[0] = 0;
#ifdef _WIN32
    typedef DWORD(WINAPI * Table)(PVOID, PDWORD, BOOL, ULONG, TCP_TABLE_CLASS, ULONG);
    HMODULE ip = LoadLibraryW(L"iphlpapi.dll");
    Table table = ip ? (Table)(void *)GetProcAddress(ip, "GetExtendedTcpTable") : NULL;
    DWORD pid = 0;
    for (int six = 0; table && six < 2 && !pid; six++) {
        ULONG family = six ? AF_INET6 : AF_INET;
        DWORD size = 0;
        table(NULL, &size, FALSE, family, TCP_TABLE_OWNER_PID_LISTENER, 0);
        void *rows = size ? malloc(size) : NULL;
        if (rows && table(rows, &size, FALSE, family, TCP_TABLE_OWNER_PID_LISTENER, 0) == NO_ERROR) {
            if (six) {
                MIB_TCP6TABLE_OWNER_PID *t = rows;
                for (DWORD i = 0; i < t->dwNumEntries && !pid; i++)
                    if (ntohs((u_short)t->table[i].dwLocalPort) == port) pid = t->table[i].dwOwningPid;
            } else {
                MIB_TCPTABLE_OWNER_PID *t = rows;
                for (DWORD i = 0; i < t->dwNumEntries && !pid; i++)
                    if (ntohs((u_short)t->table[i].dwLocalPort) == port) pid = t->table[i].dwOwningPid;
            }
        }
        free(rows);
    }
    if (ip) FreeLibrary(ip);
    if (!pid) return;
    if (pid == 4) {   /* (Windows' own web server, http.sys, for IIS and other services) */
        snprintf(said, room, "Windows itself (process 4, for a web service)");
        return;
    }
    wchar_t path[MAX_PATH];
    DWORD length = MAX_PATH;
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (process && QueryFullProcessImageNameW(process, 0, path, &length)) {
        const wchar_t *name = wcsrchr(path, L'\\');
        char utf8[MAX_PATH * 3];
        WideCharToMultiByte(CP_UTF8, 0, name ? name + 1 : path, -1, utf8, sizeof utf8, NULL, NULL);
        snprintf(said, room, "%s (process %lu)", utf8, (unsigned long)pid);
    } else {   /* (another user's, or an administrator's: its name is hidden from this program) */
        snprintf(said, room, "process %lu", (unsigned long)pid);
    }
    if (process) CloseHandle(process);
#else
    (void)port;
    (void)room;
#endif
}

static SOCKET listen_on(int family, const void *address, int64_t port, int both, int required);

/* A port after this one that is free now, on the same address, to suggest: 0 if none of the next 200 is. */
static int64_t free_port_after(int family, const void *address, int64_t port, int both) {
    for (int64_t next = port + 1; next <= 65535 && next <= port + 200; next++) {
        SOCKET s = listen_on(family, address, next, both, 0);
        if (s != INVALID_SOCKET) {
            closesocket(s);
            return next;
        }
    }
    return 0;
}

/* One listening socket, on an address of this computer (or, for the whole network, every address). */
static SOCKET listen_on(int family, const void *address, int64_t port, int both, int required) {
    SOCKET s = socket(family, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) {
        if (required) stopf("The website can't listen on port %lld.", (long long)port);
        return INVALID_SOCKET;
    }
    if (family == AF_INET6) {  /* (both: IPv6 and IPv4, for the whole network; otherwise just ::1) */
        int v6only = !both;
        setsockopt(s, IPPROTO_IPV6, IPV6_V6ONLY, (const char *)&v6only, sizeof v6only);
    }
#ifdef _WIN32
    BOOL exclusive = TRUE;
    setsockopt(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (const char *)&exclusive, sizeof exclusive);
#else  /* (a port another program listens on is still refused; one just let go of, waiting out TIME_WAIT, isn't) */
    int reuse = 1;
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof reuse);
#endif
    int bound;
    if (family == AF_INET6) {
        struct sockaddr_in6 where = {0};
        where.sin6_family = AF_INET6;
        where.sin6_port = htons((u_short)port);
        where.sin6_addr = *(const struct in6_addr *)address;
        bound = bind(s, (struct sockaddr *)&where, sizeof where);
    } else {
        struct sockaddr_in where = {0};
        where.sin_family = AF_INET;
        where.sin_port = htons((u_short)port);
        where.sin_addr = *(const struct in_addr *)address;
        bound = bind(s, (struct sockaddr *)&where, sizeof where);
    }
    if (bound != 0 || listen(s, SOMAXCONN) != 0) {
        int why = WSAGetLastError();
        closesocket(s);
        if (!required) return INVALID_SOCKET;  /* (::1, on a computer without IPv6: 127.0.0.1 is enough) */
        if (why == WSAEADDRINUSE || why == WSAEACCES) {
            char holder[400], other[600], suggestion[200];
            port_holder(port, holder, sizeof holder);
            if (holder[0]) snprintf(other, sizeof other, "another program, %s, is already using it", holder);
            else snprintf(other, sizeof other, "another program is already using it");
            int64_t free_one = free_port_after(family, address, port, both);
            if (free_one) snprintf(suggestion, sizeof suggestion, "'serve a website on port %lld' (port %lld is free "
                                   "now)", (long long)free_one, (long long)free_one);
            else snprintf(suggestion, sizeof suggestion, "'serve a website on port 8080', say");
            stopf("The website can't use port %lld: %s. Close that program, or choose another port: %s.",
                  (long long)port, other, suggestion);
        }
        stopf("The website can't use port %lld (the system said %d).", (long long)port, why);
    }
    return s;
}

/* serve a website on port 8000 [from the folder site] [to the whole network]: listen from now on. Without 'to the
   whole network', only on this computer's own addresses (127.0.0.1 and ::1): nothing else can reach it, and
   Windows' firewall has nothing to ask about. */
void alkw_serve(int64_t port, const char *folder, int64_t everyone) {
    if (listening != INVALID_SOCKET) stop("This program already serves a website: it serves one, on one port.");
    if (port < 1 || port > 65535) stopf("A website can't be on port %lld: ports go from 1 to 65535 (8000 is usual "
                                        "while trying one out).", (long long)port);
    static_folder[0] = 0;
    if (folder && *folder) {
        if (folder[0] == '\\' || folder[0] == '/' || (folder[0] && folder[1] == ':'))
            snprintf(static_folder, sizeof static_folder, "%s", folder);
        else if (program_folder[0] && GetFileAttributesA(folder) == INVALID_FILE_ATTRIBUTES)
            snprintf(static_folder, sizeof static_folder, "%s%c%s", program_folder, SEP, folder);
        else
            snprintf(static_folder, sizeof static_folder, "%s", folder);
        DWORD what = GetFileAttributesA(static_folder);
        if (what == INVALID_FILE_ATTRIBUTES || !(what & FILE_ATTRIBUTE_DIRECTORY))
            stopf("The website's folder \"%s\" isn't there: make it next to the program, or check its name.", folder);
    }
#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) stop("Windows couldn't start its networking for the website.");
#else
    signal(SIGPIPE, SIG_IGN);  /* (a browser that goes away mid-answer is a failed send, not the program's end) */
#endif
    whole_network = everyone != 0;
    if (whole_network) {
        listeners[0] = listen_on(AF_INET6, &in6addr_any, port, 1, 1);  /* every address, IPv6 and IPv4 */
    } else {
        struct in_addr loopback;
        loopback.s_addr = htonl(INADDR_LOOPBACK);
        listeners[0] = listen_on(AF_INET, &loopback, port, 0, 1);       /* 127.0.0.1 */
        listeners[1] = listen_on(AF_INET6, &in6addr_loopback, port, 0, 0);  /* ::1 (localhost may be either) */
    }
    listening = listeners[0];
    port_number = (int)port;
    for (int i = 0; i < 2; i++) {
        if (listeners[i] == INVALID_SOCKET) continue;
        HANDLE thread = CreateThread(NULL, 0, accepting, (void *)(uintptr_t)listeners[i], 0, NULL);
        if (!thread) stop("Windows couldn't start the website.");
        CloseHandle(thread);
    }
}

/* After the program's other steps: answer requests, one at a time, until 'stop the website'. */
void alkw_run(void) {
    if (listening == INVALID_SOCKET) return;
    if (!getenv("ALANKAR_WEB_QUIET")) {
        if (whole_network)
            printf("The website is at http://localhost:%d, and other computers on the network can reach it at this "
                   "computer's address (press Ctrl+C to stop it).\n", port_number);
        else
            printf("The website is at http://localhost:%d (press Ctrl+C to stop it).\n", port_number);
        fflush(stdout);
    }
    for (;;) {
        AcquireSRWLockExclusive(&queue_lock);
        while (!queue_first && !stopping) SleepConditionVariableSRW(&queue_ready, &queue_lock, 500, 0);
        Request *r = queue_first;
        if (r) {
            queue_first = r->next;
            if (!queue_first) queue_last = NULL;
        }
        ReleaseSRWLockExclusive(&queue_lock);
        if (!r) break;  /* (stopping, and nothing waiting) */
        int other;
        Route *route = route_for(r, &other);
        current = r;
        current_route = route->path;
        int live = r->live != 0;
        if (setjmp(recover) == 0) {
            in_steps = 1;
            route->handler();
            in_steps = 0;
            if (!r->answered && !live) {
                fprintf(stderr, "The steps for %s %s finished without a reply: each way through them should end "
                                "with 'reply ...'.\n", r->method, r->path);
                fflush(stderr);
                error_page(r, 500, "Something went wrong while answering.");
            }
        } else {
            in_steps = 0;
            if (scope_reset) scope_reset();
            if (!live) error_page(r, 500, "Something went wrong while answering.");
        }
        current = NULL;
        SetEvent(r->done);
        if (stopping) {
            /* answer whatever else is waiting, then stop listening */
            AcquireSRWLockExclusive(&queue_lock);
            for (Request *w = queue_first; w; w = queue_first) {
                queue_first = w->next;
                w->keep_alive = 0;
                error_page(w, 503, "The website is stopping.");
                SetEvent(w->done);
            }
            queue_last = NULL;
            ReleaseSRWLockExclusive(&queue_lock);
            break;
        }
    }
    for (int i = 0; i < 2; i++)
        if (listeners[i] != INVALID_SOCKET) closesocket(listeners[i]);
}
