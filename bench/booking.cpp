// The booking website of examples/booking/booking.alk, written in C++ for the web speed test ('alankar bench --web').
//
// It is the same server: the same addresses, giving byte for byte the same answers (the speed test checks), built
// the way Alankar's website is (alankar/bridges/web/web_bridge.c), so the two are compared like for like:
// - it listens on 127.0.0.1; each connection has a thread of its own, which reads its requests (keeping the
//   connection open between them) and answers a request for one of the folder's files itself;
// - every other request is handed to one program thread, which answers them one at a time, in the order they came
//   (as an Alankar website's steps run), and hands the answer back;
// - the bookings are kept as Alankar keeps them without a database named: one line each in booking.data, as JSON
//   ('booking {"code":1,"guest":"Asha","room":"Garden","night":"2026-12-24"}'), read again for each question.
//
//     booking.exe PORT FOLDER DATA_FILE
//
// Built with cl /O2 /EHsc /std:c++17 /MT, as the web bridge is built with cl /O2.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>

#include <algorithm>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>
#include <vector>

#pragma comment(lib, "ws2_32.lib")

static const size_t MAX_HEADER = 16 * 1024;
static const long long MAX_BODY = 16 * 1024 * 1024;
static const DWORD IDLE_MS = 30 * 1000;

static std::string folder, data_path;

// --- the bookings ------------------------------------------------------------------------------------------------

struct Booking {
    long long code = 0;
    std::string guest, room, night;
};

static std::string read_file(const std::string &path) {
    std::string all;
    FILE *f = fopen(path.c_str(), "rb");
    if (!f) return all;
    _fseeki64(f, 0, SEEK_END);
    long long size = _ftelli64(f);
    _fseeki64(f, 0, SEEK_SET);
    all.resize((size_t)size);
    all.resize(fread(all.data(), 1, (size_t)size, f));
    fclose(f);
    return all;
}

static void put_utf8(std::string &out, unsigned code) {
    if (code < 0x80) out += (char)code;
    else if (code < 0x800) out += (char)(0xC0 | code >> 6), out += (char)(0x80 | (code & 63));
    else if (code < 0x10000)
        out += (char)(0xE0 | code >> 12), out += (char)(0x80 | (code >> 6 & 63)), out += (char)(0x80 | (code & 63));
    else
        out += (char)(0xF0 | code >> 18), out += (char)(0x80 | (code >> 12 & 63)), out += (char)(0x80 | (code >> 6 & 63)),
            out += (char)(0x80 | (code & 63));
}

// A JSON string, at its opening quote: its text, and c moved past it.
static std::string json_string(const char *&c, const char *end) {
    std::string out;
    for (c++; c < end && *c != '"'; c++) {
        if (*c != '\\') { out += *c; continue; }
        if (++c >= end) break;
        switch (*c) {
            case 'n': out += '\n'; break;
            case 'r': out += '\r'; break;
            case 't': out += '\t'; break;
            case 'b': out += '\b'; break;
            case 'f': out += '\f'; break;
            case 'u': {
                unsigned code = 0;
                sscanf(c + 1, "%4x", &code);
                c += 4;
                if (code >= 0xD800 && code < 0xDC00 && c + 6 < end && c[1] == '\\' && c[2] == 'u') {
                    unsigned low = 0;
                    sscanf(c + 3, "%4x", &low);
                    code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                    c += 6;
                }
                put_utf8(out, code);
                break;
            }
            default: out += *c;
        }
    }
    if (c < end) c++;
    return out;
}

// Every booking kept, in the order they were made (the file read again, as Alankar's file store does).
static std::vector<Booking> every_booking() {
    std::vector<Booking> found;
    std::string all = read_file(data_path);
    const char *c = all.data(), *end = c + all.size();
    while (c < end) {
        const char *line_end = (const char *)memchr(c, '\n', (size_t)(end - c));
        if (!line_end) line_end = end;
        if (line_end - c > 8 && memcmp(c, "booking ", 8) == 0) {
            Booking b;
            const char *at = (const char *)memchr(c, '{', (size_t)(line_end - c));
            for (at = at ? at + 1 : line_end; at < line_end;) {
                while (at < line_end && (*at == ' ' || *at == ',')) at++;
                if (at >= line_end || *at != '"') break;
                std::string name = json_string(at, line_end);
                while (at < line_end && (*at == ' ' || *at == ':')) at++;
                std::string value;
                if (at < line_end && *at == '"') value = json_string(at, line_end);
                else {
                    const char *start = at;
                    while (at < line_end && *at != ',' && *at != '}') at++;
                    value.assign(start, at);
                }
                if (name == "code") b.code = _strtoi64(value.c_str(), nullptr, 10);
                else if (name == "guest") b.guest = value;
                else if (name == "room") b.room = value;
                else if (name == "night") b.night = value;
            }
            found.push_back(std::move(b));
        }
        c = line_end + 1;
    }
    return found;
}

static void json_text(std::string &out, const std::string &text) {
    out += '"';
    for (unsigned char c : text) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char escaped[8];
                    snprintf(escaped, sizeof escaped, "\\u%04x", c);
                    out += escaped;
                } else out += (char)c;
        }
    }
    out += '"';
}

static std::string file_line(const Booking &b) {
    std::string line = "booking {\"code\":" + std::to_string(b.code) + ",\"guest\":";
    json_text(line, b.guest);
    line += ",\"room\":";
    json_text(line, b.room);
    line += ",\"night\":";
    json_text(line, b.night);
    return line + "}\n";
}

static void remember(const Booking &b) {
    std::string line = file_line(b);
    FILE *f = fopen(data_path.c_str(), "ab");
    if (!f || fwrite(line.data(), 1, line.size(), f) != line.size() || fflush(f) != 0) {
        fprintf(stderr, "I couldn't keep the record in %s.\n", data_path.c_str());
        exit(1);
    }
    fclose(f);
}

// The bookings kept from now on, in place of every booking: a new file, which then replaces the old one.
static void keep_only(const std::vector<Booking> &kept) {
    std::string all, newer = data_path + ".new";
    for (const Booking &b : kept) all += file_line(b);
    FILE *f = fopen(newer.c_str(), "wb");
    if (!f || fwrite(all.data(), 1, all.size(), f) != all.size() || fclose(f) != 0) exit(1);
    MoveFileExA(newer.c_str(), data_path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
}

static std::vector<Booking> sorted_by_night(std::vector<Booking> all) {
    std::stable_sort(all.begin(), all.end(), [](const Booking &a, const Booking &b) { return a.night < b.night; });
    return all;
}

// --- requests ----------------------------------------------------------------------------------------------------

struct Request {
    SOCKET socket = INVALID_SOCKET;
    std::string method, path, query, body, content_type;
    bool keep_alive = true, head = false;
    std::vector<std::pair<std::string, std::string>> fields;
    bool fields_read = false;
    std::string answer;
    bool answered = false;
    HANDLE done = nullptr;
};

static const char *status_words(int status) {
    switch (status) {
        case 200: return "OK"; case 303: return "See Other"; case 400: return "Bad Request";
        case 404: return "Not Found"; case 405: return "Method Not Allowed"; case 411: return "Length Required";
        case 413: return "Content Too Large"; case 431: return "Request Header Fields Too Large";
        case 500: return "Internal Server Error";
    }
    return "";
}

static void answer(Request &r, int status, const char *type, const std::string &body, const char *extra = "") {
    char head[512];
    int n = snprintf(head, sizeof head, "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\n"
                                        "X-Content-Type-Options: nosniff\r\n%sConnection: %s\r\n\r\n",
                     status, status_words(status), type, body.size(), extra, r.keep_alive ? "keep-alive" : "close");
    r.answer.assign(head, (size_t)n);
    if (!r.head) r.answer += body;
    r.answered = true;
}

static void error_page(Request &r, int status, const char *what) {
    char page[1024];
    snprintf(page, sizeof page, "<!doctype html><meta charset=\"utf-8\"><title>%d %s</title><h1>%d %s</h1><p>%s</p>\n",
             status, status_words(status), status, status_words(status), what);
    answer(r, status, "text/html; charset=utf-8", page);
}

// 'reply with ...': a page if the text starts with <, otherwise plain text
static void reply(Request &r, const std::string &text, int status = 200) {
    size_t first = text.find_first_not_of(" \t\r\n");
    answer(r, status, first != std::string::npos && text[first] == '<' ? "text/html; charset=utf-8"
                                                                        : "text/plain; charset=utf-8", text);
}

static int hex(int c) {
    return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}

static std::string decode(const std::string &text, bool plus_is_space) {
    std::string out;
    for (size_t i = 0; i < text.size(); i++) {
        if (text[i] == '%' && i + 2 < text.size() && hex(text[i + 1]) >= 0 && hex(text[i + 2]) >= 0) {
            out += (char)(hex(text[i + 1]) * 16 + hex(text[i + 2]));
            i += 2;
        } else out += plus_is_space && text[i] == '+' ? ' ' : text[i];
    }
    return out;
}

static void read_pairs(Request &r, const std::string &text) {
    size_t at = 0;
    while (at <= text.size()) {
        size_t amp = text.find('&', at);
        if (amp == std::string::npos) amp = text.size();
        std::string pair = text.substr(at, amp - at);
        if (!pair.empty()) {
            size_t eq = pair.find('=');
            r.fields.emplace_back(decode(pair.substr(0, eq), true),
                                  eq == std::string::npos ? "" : decode(pair.substr(eq + 1), true));
        }
        at = amp + 1;
    }
}

static const char *json_skip(const char *c, const char *end) {  // past one JSON value
    while (c < end && (*c == ' ' || *c == '\t' || *c == '\r' || *c == '\n')) c++;
    if (c >= end) return nullptr;
    if (*c == '"') {
        for (c++; c < end && *c != '"'; c++)
            if (*c == '\\') c++;
        return c < end ? c + 1 : nullptr;
    }
    if (*c == '{' || *c == '[') {
        int depth = 0;
        for (; c < end; c++) {
            if (*c == '"') {
                for (c++; c < end && *c != '"'; c++)
                    if (*c == '\\') c++;
            } else if (*c == '{' || *c == '[') depth++;
            else if ((*c == '}' || *c == ']') && --depth == 0) return c + 1;
        }
        return nullptr;
    }
    while (c < end && *c != ',' && *c != '}' && *c != ']') c++;
    return c;
}

static void read_json(Request &r) {
    const char *c = r.body.data(), *end = c + r.body.size();
    while (c < end && *c != '{') {
        if (*c != ' ' && *c != '\t' && *c != '\r' && *c != '\n') return;
        c++;
    }
    for (c++; c < end;) {
        while (c < end && (*c == ' ' || *c == '\t' || *c == '\r' || *c == '\n' || *c == ',')) c++;
        if (c >= end || *c != '"') return;
        const char *name_end = json_skip(c, end);
        if (!name_end) return;
        const char *at = c;
        std::string name = json_string(at, name_end);
        c = name_end;
        while (c < end && *c != ':') c++;
        const char *value_start = ++c;
        const char *value_end = json_skip(value_start, end);
        if (!value_end) return;
        while (value_start < value_end && (*value_start == ' ' || *value_start == '\t' || *value_start == '\r' ||
                                           *value_start == '\n')) value_start++;
        std::string value;
        if (value_start < value_end && *value_start == '"') value = json_string(value_start, value_end);
        else {
            value.assign(value_start, value_end);
            while (!value.empty() && strchr(" \t\r\n", value.back())) value.pop_back();
        }
        r.fields.emplace_back(name, value);
        c = value_end;
    }
}

// the form's guest ("" when it isn't there)
static std::string form(Request &r, const char *name) {
    if (!r.fields_read) {
        r.fields_read = true;
        if (!r.query.empty()) read_pairs(r, r.query);
        if (!r.body.empty()) {
            if (_strnicmp(r.content_type.c_str(), "application/json", 16) == 0) read_json(r);
            else if (_strnicmp(r.content_type.c_str(), "multipart/", 10) != 0) read_pairs(r, r.body);
        }
    }
    for (auto &field : r.fields)
        if (field.first == name) return field.second;
    return "";
}

// --- the booking website's steps (booking.alk) ---------------------------------------------------------------------

static const char *ROOMS[] = {"Garden", "Harbour", "Loft"};

static std::string trimmed(const std::string &text) {
    size_t first = text.find_first_not_of(" \t\r\n"), last = text.find_last_not_of(" \t\r\n");
    return first == std::string::npos ? "" : text.substr(first, last - first + 1);
}

static bool is_night(const std::string &text) {  // matches the pattern "####-##-##"
    static const char shape[] = "####-##-##";
    if (text.size() != 10) return false;
    for (size_t i = 0; i < 10; i++)
        if (shape[i] == '#' ? !(text[i] >= '0' && text[i] <= '9') : text[i] != shape[i]) return false;
    return true;
}

static void book(Request &r) {
    std::string guest = trimmed(form(r, "guest")), room = form(r, "room"), night = form(r, "night");
    std::string problem;
    bool known = std::find(std::begin(ROOMS), std::end(ROOMS), room) != std::end(ROOMS);
    if (guest.empty()) problem = "Please give the guest's name.";
    else if (!known) problem = "There is no room called " + room + ".";
    else if (!is_night(night)) problem = "Give the night as year-month-day, such as 2026-12-24.";
    else {
        size_t taken = 0;
        for (const Booking &b : every_booking())
            if (b.room == room && b.night == night) taken++;
        if (taken > 0) problem = "The " + room + " room is taken that night.";
    }
    if (!problem.empty()) return reply(r, problem, 400);
    long long code = 1;
    for (const Booking &b : every_booking())
        if (b.code >= code) code = b.code + 1;
    remember(Booking{code, guest, room, night});
    reply(r, "Booked: " + guest + ", the " + room + " room, " + night + " (booking " + std::to_string(code) + ").");
}

static void cancel(Request &r) {
    std::string given = form(r, "code");
    char *end = nullptr;
    double wanted = given.empty() ? 0 : strtod(given.c_str(), &end);
    if (given.empty() || *end) wanted = 0;
    std::vector<Booking> all = every_booking(), kept;
    size_t found = 0;
    for (const Booking &b : all) {
        if ((double)b.code == wanted) found++;
        else kept.push_back(b);
    }
    if (found == 0) return reply(r, "There is no booking " + given + ".", 404);
    keep_only(kept);
    char shown[64];
    snprintf(shown, sizeof shown, "%.15g", wanted);
    reply(r, std::string("Booking ") + shown + " is cancelled.");
}

static void list(Request &r) {
    std::string lines;
    for (const Booking &b : sorted_by_night(every_booking()))
        lines += std::to_string(b.code) + ": " + b.night + ", " + b.room + ", " + b.guest + "\n";
    reply(r, lines);
}

static void bookings(Request &r) {
    std::string out = "[";
    bool first = true;
    for (const Booking &b : sorted_by_night(every_booking())) {
        out += first ? "{\"code\": " : ", {\"code\": ";
        first = false;
        out += std::to_string(b.code) + ", \"guest\": ";
        json_text(out, b.guest);
        out += ", \"room\": ";
        json_text(out, b.room);
        out += ", \"night\": ";
        json_text(out, b.night);
        out += "}";
    }
    answer(r, 200, "application/json; charset=utf-8", out + "]");
}

static void add_safely(std::string &page, const std::string &text) {  // made safe to put in a page
    for (char c : text) {
        switch (c) {
            case '&': page += "&amp;"; break;
            case '<': page += "&lt;"; break;
            case '>': page += "&gt;"; break;
            case '"': page += "&quot;"; break;
            case '\'': page += "&#39;"; break;
            default: page += c;
        }
    }
}

static void all_page(Request &r) {  // all.html, filled in
    std::string page = "<!doctype html>\n<meta charset=\"utf-8\">\n<title>Every booking</title>\n<h1>Every booking (";
    page += std::to_string(every_booking().size());
    page += ")</h1>\n<table>\n<tr><th>Booking</th><th>Night</th><th>Room</th><th>Guest</th></tr>\n";
    for (const Booking &b : sorted_by_night(every_booking())) {
        page += "<tr><td>";
        add_safely(page, std::to_string(b.code));
        page += "</td><td>";
        add_safely(page, b.night);
        page += "</td><td>";
        add_safely(page, b.room);
        page += "</td><td>";
        add_safely(page, b.guest);
        page += "</td></tr>\n";
    }
    page += "</table>\n";
    answer(r, 200, "text/html; charset=utf-8", page);
}

struct Route {
    const char *method, *path;
    void (*steps)(Request &);
};
static const Route ROUTES[] = {
    {"POST", "/book", book}, {"POST", "/cancel", cancel}, {"GET", "/list", list}, {"GET", "/bookings", bookings},
    {"GET", "/all", all_page},
};

static const Route *route_for(const Request &r, bool &other) {
    other = false;
    for (const Route &route : ROUTES) {
        if (r.path != route.path) continue;
        if (r.method == route.method || (r.head && strcmp(route.method, "GET") == 0)) return &route;
        other = true;
    }
    return nullptr;
}

// --- the program's thread: one request at a time -------------------------------------------------------------------

static std::mutex queue_lock;
static std::condition_variable queue_ready;
static std::deque<Request *> queue;

static void program_thread() {
    for (;;) {
        Request *r;
        {
            std::unique_lock<std::mutex> hold(queue_lock);
            queue_ready.wait(hold, [] { return !queue.empty(); });
            r = queue.front();
            queue.pop_front();
        }
        bool other;
        const Route *route = route_for(*r, other);
        route->steps(*r);
        if (!r->answered) error_page(*r, 500, "Something went wrong while answering.");
        SetEvent(r->done);
    }
}

// --- connections ---------------------------------------------------------------------------------------------------

static bool send_all(SOCKET s, const std::string &data) {
    size_t sent = 0;
    while (sent < data.size()) {
        int n = send(s, data.data() + sent, (int)std::min<size_t>(data.size() - sent, 1 << 30), 0);
        if (n <= 0) return false;
        sent += (size_t)n;
    }
    return true;
}

static const char *type_of(const std::string &name) {
    static const char *types[][2] = {
        {".html", "text/html; charset=utf-8"}, {".css", "text/css; charset=utf-8"},
        {".js", "text/javascript; charset=utf-8"}, {".json", "application/json; charset=utf-8"},
        {".txt", "text/plain; charset=utf-8"}, {".png", "image/png"}, {".svg", "image/svg+xml"},
        {".wasm", "application/wasm"}, {".ico", "image/x-icon"},
    };
    size_t dot = name.rfind('.');
    if (dot != std::string::npos)
        for (auto &type : types)
            if (_stricmp(name.c_str() + dot, type[0]) == 0) return type[1];
    return "application/octet-stream";
}

// The folder's file a request names, or "" (also for one that tries to leave the folder).
static std::string file_in(const std::string &name_given) {
    const char *name = name_given.c_str();
    while (*name == '/' || *name == '\\') name++;
    if (!*name) name = "index.html";
    for (const char *c = name; *c; c++) {
        if (*c == '\\' || *c == ':' || (unsigned char)*c < 32) return "";
        if (c[0] == '.' && c[1] == '.' && (c == name || c[-1] == '/') && (c[2] == '/' || c[2] == 0)) return "";
    }
    std::string found = folder + "\\" + name;
    std::replace(found.begin(), found.end(), '/', '\\');
    DWORD what = GetFileAttributesA(found.c_str());
    if (what == INVALID_FILE_ATTRIBUTES) return "";
    if (what & FILE_ATTRIBUTE_DIRECTORY) {
        found += "\\index.html";
        what = GetFileAttributesA(found.c_str());
        if (what == INVALID_FILE_ATTRIBUTES || (what & FILE_ATTRIBUTE_DIRECTORY)) return "";
    }
    return found;
}

static bool header_is(const std::string &line, const char *name, std::string &value) {
    size_t length = strlen(name);
    if (line.size() <= length || _strnicmp(line.c_str(), name, length) != 0 || line[length] != ':') return false;
    size_t start = line.find_first_not_of(" \t", length + 1);
    value = start == std::string::npos ? "" : line.substr(start);
    while (!value.empty() && (value.back() == ' ' || value.back() == '\t')) value.pop_back();
    return true;
}

static DWORD WINAPI connection(void *given) {
    SOCKET s = (SOCKET)(uintptr_t)given;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&IDLE_MS, sizeof IDLE_MS);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char *)&IDLE_MS, sizeof IDLE_MS);
    BOOL yes = TRUE;
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&yes, sizeof yes);
    HANDLE done = CreateEventA(nullptr, FALSE, FALSE, nullptr);
    std::string data;
    char chunk[MAX_HEADER];
    for (;;) {
        size_t end;
        while ((end = data.find("\r\n\r\n")) == std::string::npos) {
            if (data.size() >= MAX_HEADER) {
                Request r;
                r.keep_alive = false;
                error_page(r, 431, "The request's headers are too long.");
                send_all(s, r.answer);
                goto finished;
            }
            int got = recv(s, chunk, (int)sizeof chunk, 0);
            if (got <= 0) goto finished;
            data.append(chunk, (size_t)got);
        }
        {
            Request r;
            r.socket = s;
            r.done = done;
            size_t header_length = end + 4;
            size_t line_end = data.find("\r\n");
            std::string first = data.substr(0, line_end);
            size_t method_end = first.find(' '), target_end = method_end == std::string::npos ? std::string::npos
                                                                                               : first.find(' ', method_end + 1);
            if (target_end == std::string::npos || first[method_end + 1] != '/') goto finished;
            r.method = first.substr(0, method_end);
            std::string target = first.substr(method_end + 1, target_end - method_end - 1);
            r.keep_alive = first.compare(target_end + 1, 8, "HTTP/1.0") != 0;
            r.head = r.method == "HEAD";
            size_t question = target.find('?');
            r.query = question == std::string::npos ? "" : target.substr(question + 1);
            r.path = decode(target.substr(0, std::min(question, target.find('#'))), false);
            long long length = 0;
            for (size_t at = line_end + 2; at < end;) {
                size_t next = data.find("\r\n", at);
                if (next == std::string::npos || next > end) next = end;
                std::string line = data.substr(at, next - at), value;
                if (header_is(line, "Content-Length", value)) length = _strtoi64(value.c_str(), nullptr, 10);
                else if (header_is(line, "Connection", value)) {
                    if (_stricmp(value.c_str(), "close") == 0) r.keep_alive = false;
                    else if (_stricmp(value.c_str(), "keep-alive") == 0) r.keep_alive = true;
                } else if (header_is(line, "Content-Type", value)) r.content_type = value;
                at = next + 2;
            }
            if (length < 0 || length > MAX_BODY) goto finished;
            while (data.size() < header_length + (size_t)length) {
                int got = recv(s, chunk, (int)sizeof chunk, 0);
                if (got <= 0) goto finished;
                data.append(chunk, (size_t)got);
            }
            r.body = data.substr(header_length, (size_t)length);
            data.erase(0, header_length + (size_t)length);  // (the rest: the next request, sent early)
            bool other;
            const Route *route = route_for(r, other);
            std::string found;
            if (route) {
                {
                    std::lock_guard<std::mutex> hold(queue_lock);
                    queue.push_back(&r);
                }
                queue_ready.notify_one();
                WaitForSingleObject(done, INFINITE);
            } else if (other) {
                std::string allow = "Allow: ";
                bool first_one = true;
                for (const Route &each : ROUTES)
                    if (r.path == each.path) {
                        allow += first_one ? "" : ", ";
                        allow += strcmp(each.method, "GET") == 0 ? "GET, HEAD" : each.method;
                        first_one = false;
                    }
                allow += "\r\n";
                answer(r, 405, "text/html; charset=utf-8",
                       "<!doctype html><meta charset=\"utf-8\"><title>405</title><h1>405 Method Not Allowed</h1>"
                       "<p>This address doesn't answer that kind of request.</p>\n", allow.c_str());
            } else if ((r.method == "GET" || r.head) && !(found = file_in(r.path)).empty()) {
                answer(r, 200, type_of(found), read_file(found));
            } else {
                error_page(r, 404, "There is nothing at this address.");
            }
            if (!send_all(s, r.answer) || !r.keep_alive) goto finished;
        }
    }
finished:
    CloseHandle(done);
    shutdown(s, SD_SEND);
    closesocket(s);
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "booking.exe PORT FOLDER DATA_FILE\n");
        return 2;
    }
    int port = atoi(argv[1]);
    folder = argv[2];
    data_path = argv[3];
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
    SOCKET listening = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    BOOL exclusive = TRUE;
    setsockopt(listening, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (const char *)&exclusive, sizeof exclusive);
    sockaddr_in where = {};
    where.sin_family = AF_INET;
    where.sin_port = htons((u_short)port);
    where.sin_addr.s_addr = htonl(INADDR_LOOPBACK);  // this computer only, as an Alankar website is
    if (bind(listening, (sockaddr *)&where, sizeof where) != 0 || listen(listening, SOMAXCONN) != 0) {
        fprintf(stderr, "The website can't use port %d.\n", port);
        return 1;
    }
    HANDLE program = CreateThread(nullptr, 0, [](void *) -> DWORD { program_thread(); return 0; }, nullptr, 0, nullptr);
    CloseHandle(program);
    for (;;) {
        SOCKET s = accept(listening, nullptr, nullptr);
        if (s == INVALID_SOCKET) {
            Sleep(1);
            continue;
        }
        HANDLE thread = CreateThread(nullptr, 256 * 1024, connection, (void *)(uintptr_t)s,
                                     STACK_SIZE_PARAM_IS_A_RESERVATION, nullptr);
        if (thread) CloseHandle(thread);
        else closesocket(s);
    }
}
