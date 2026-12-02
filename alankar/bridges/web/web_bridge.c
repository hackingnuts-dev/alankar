/* The web pillar's side of a program that serves a website: a small HTTP/1.1 server on Windows sockets.

   The program (alankar/translator/web.py) does:

       alkw_begin(stop, program's folder, scope reset)       once, before 'serve a website'
       alkw_serve(port, folder)                              'serve a website on port 8000' (it listens from here)
       alkw_route(method, address, handler)                  for each 'when someone asks for /orders:'
       ... the program's other steps ...
       alkw_run()                                            answers requests until 'stop the website'

   Each connection has a thread of its own, which reads its requests (keeping the connection open between them),
   answers a request for one of the folder's files itself, and hands every other request to the program's thread,
   which runs the steps for its address (one request at a time, in the order they came, so the program's steps
   never run side by side) and hands the answer back. A mistake in those steps (alk_stop) comes back here
   (alkw_stopped): that request is answered with an error page, and the website goes on.

   For tests: ALANKAR_WEB_QUIET=1 doesn't say where the website is when it starts.
*/

#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>

#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#pragma comment(lib, "ws2_32.lib")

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
    struct Request *next;    /* (in the queue) */
} Request;

typedef struct { char *method, *path; Handler handler; int line; } Route;

static Route *routes;
static size_t route_count;
static char static_folder[1024];
static SOCKET listening = INVALID_SOCKET;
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
    snprintf(found, size, "%s\\%s", folder, name);
    for (char *c = found; *c; c++) if (*c == '/') *c = '\\';
    DWORD what = GetFileAttributesA(found);
    if (what == INVALID_FILE_ATTRIBUTES) return NULL;
    if (what & FILE_ATTRIBUTE_DIRECTORY) {
        size_t length = strlen(found);
        snprintf(found + length, size - length, "\\index.html");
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
        char *slash = strrchr(exe, '\\');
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
    fprintf(stderr, "While answering %s %s: %s\n", current->method, current->path, message);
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

static DWORD WINAPI connection(void *given) {
    SOCKET s = (SOCKET)(uintptr_t)given;
    DWORD idle = IDLE_SECONDS * 1000;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&idle, sizeof idle);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char *)&idle, sizeof idle);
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
        int chunked = 0, expect = 0;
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
        /* answer it */
        r.answered = 0;
        int other;
        Route *route = route_for(&r, &other);
        char found[2048];
        if (route) {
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

static DWORD WINAPI accepting(void *unused) {
    (void)unused;
    for (;;) {
        SOCKET s = accept(listening, NULL, NULL);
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

/* serve a website on port 8000 [from the folder site]: listen from now on */
void alkw_serve(int64_t port, const char *folder) {
    if (listening != INVALID_SOCKET) stop("This program already serves a website: it serves one, on one port.");
    if (port < 1 || port > 65535) stopf("A website can't be on port %lld: ports go from 1 to 65535 (8000 is usual "
                                        "while trying one out).", (long long)port);
    static_folder[0] = 0;
    if (folder && *folder) {
        if (folder[0] == '\\' || folder[0] == '/' || (folder[0] && folder[1] == ':'))
            snprintf(static_folder, sizeof static_folder, "%s", folder);
        else if (program_folder[0] && GetFileAttributesA(folder) == INVALID_FILE_ATTRIBUTES)
            snprintf(static_folder, sizeof static_folder, "%s\\%s", program_folder, folder);
        else
            snprintf(static_folder, sizeof static_folder, "%s", folder);
        DWORD what = GetFileAttributesA(static_folder);
        if (what == INVALID_FILE_ATTRIBUTES || !(what & FILE_ATTRIBUTE_DIRECTORY))
            stopf("The website's folder \"%s\" isn't there: make it next to the program, or check its name.", folder);
    }
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) stop("Windows couldn't start its networking for the website.");
    listening = socket(AF_INET6, SOCK_STREAM, IPPROTO_TCP);
    int dual = 0;
    if (listening != INVALID_SOCKET) {  /* both IPv6 and IPv4 (localhost may be either) */
        setsockopt(listening, IPPROTO_IPV6, IPV6_V6ONLY, (const char *)&dual, sizeof dual);
        BOOL exclusive = TRUE;
        setsockopt(listening, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (const char *)&exclusive, sizeof exclusive);
        struct sockaddr_in6 where = {0};
        where.sin6_family = AF_INET6;
        where.sin6_port = htons((u_short)port);
        where.sin6_addr = in6addr_any;
        if (bind(listening, (struct sockaddr *)&where, sizeof where) != 0) {
            int why = WSAGetLastError();
            closesocket(listening);
            listening = INVALID_SOCKET;
            if (why == WSAEADDRINUSE || why == WSAEACCES)
                stopf("The website can't use port %lld: another program is using it. Stop that program, or choose "
                      "another port ('serve a website on port 8080').", (long long)port);
            stopf("The website can't use port %lld (Windows said %d).", (long long)port, why);
        }
    }
    if (listening == INVALID_SOCKET || listen(listening, SOMAXCONN) != 0)
        stopf("The website can't listen on port %lld.", (long long)port);
    port_number = (int)port;
    HANDLE thread = CreateThread(NULL, 0, accepting, NULL, 0, NULL);
    if (!thread) stop("Windows couldn't start the website.");
    CloseHandle(thread);
}

/* After the program's other steps: answer requests, one at a time, until 'stop the website'. */
void alkw_run(void) {
    if (listening == INVALID_SOCKET) return;
    if (!getenv("ALANKAR_WEB_QUIET")) {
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
        if (setjmp(recover) == 0) {
            in_steps = 1;
            route->handler();
            in_steps = 0;
            if (!r->answered) {
                fprintf(stderr, "The steps for %s %s finished without a reply: each way through them should end "
                                "with 'reply ...'.\n", r->method, r->path);
                fflush(stderr);
                error_page(r, 500, "Something went wrong while answering.");
            }
        } else {
            in_steps = 0;
            if (scope_reset) scope_reset();
            error_page(r, 500, "Something went wrong while answering.");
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
    closesocket(listening);
}
