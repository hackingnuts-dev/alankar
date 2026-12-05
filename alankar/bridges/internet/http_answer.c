/* Reading an HTTP/1.1 answer (see http_answer.h). */

#include "http_answer.h"

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

static int refuse(char *problem, size_t size, const char *form, ...) {
    va_list a;
    va_start(a, form);
    if (problem && size) vsnprintf(problem, size, form, a);
    va_end(a);
    return -1;
}

static int same_word(const char *a, size_t n, const char *word) {
    size_t w = strlen(word);
    if (n != w) return 0;
    for (size_t i = 0; i < n; i++)
        if (tolower((unsigned char)a[i]) != tolower((unsigned char)word[i])) return 0;
    return 1;
}

/* Does the value (n bytes) hold this word, as one of its comma-separated items? */
static int has_item(const char *v, size_t n, const char *word) {
    size_t i = 0;
    while (i < n) {
        while (i < n && (v[i] == ' ' || v[i] == '\t' || v[i] == ',')) i++;
        size_t start = i;
        while (i < n && v[i] != ',') i++;
        size_t end = i;
        while (end > start && (v[end - 1] == ' ' || v[end - 1] == '\t')) end--;
        if (end > start && same_word(v + start, end - start, word)) return 1;
    }
    return 0;
}

static int is_token_char(unsigned char c) {
    return c > 32 && c < 127 && !strchr("()<>@,;:\\\"/[]?={}", c);
}

int http_head(const char *data, size_t length, size_t limit, HttpHead *head, char *problem, size_t problem_size) {
    /* where the head ends: an empty line (CR LF CR LF, or a bare LF LF) */
    size_t end = 0;
    for (size_t i = 0; i < length && i < limit; i++) {
        if (data[i] != '\n') continue;
        if (i >= 1 && data[i - 1] == '\n') { end = i + 1; break; }
        if (i >= 2 && data[i - 1] == '\r' && data[i - 2] == '\n') { end = i + 1; break; }
    }
    if (!end) {
        if (length >= limit)
            return refuse(problem, problem_size, "its answer's headers are longer than %zu bytes", limit);
        if (length >= 5 && memcmp(data, "HTTP/", 5) != 0)
            return refuse(problem, problem_size, "it didn't answer in HTTP");
        return 0;
    }
    memset(head, 0, sizeof *head);
    head->content_length = -1;
    head->head_length = end;

    /* the status line: HTTP/1.x 200 reason */
    size_t at = 0;
    size_t line_end = 0;
    while (line_end < end && data[line_end] != '\n') line_end++;
    size_t line_length = line_end > 0 && data[line_end - 1] == '\r' ? line_end - 1 : line_end;
    if (line_length < 12 || memcmp(data, "HTTP/1.", 7) != 0 || (data[7] != '0' && data[7] != '1') ||
        data[8] != ' ' || !isdigit((unsigned char)data[9]) || !isdigit((unsigned char)data[10]) ||
        !isdigit((unsigned char)data[11]) || (line_length > 12 && data[12] != ' '))
        return refuse(problem, problem_size, "it didn't answer in HTTP/1.1");
    head->status = (data[9] - '0') * 100 + (data[10] - '0') * 10 + (data[11] - '0');
    if (head->status < 100 || head->status > 599)
        return refuse(problem, problem_size, "it answered with the code %d, which HTTP doesn't have", head->status);
    for (size_t i = 12; i < line_length; i++)
        if ((unsigned char)data[i] < 32 && data[i] != '\t')
            return refuse(problem, problem_size, "its answer's first line has a control character in it");
    at = line_end + 1;

    /* the headers, a line each, until the empty line */
    int transfer_encoding = 0;
    while (at < end) {
        size_t e = at;
        while (e < end && data[e] != '\n') e++;
        size_t n = e > at && data[e - 1] == '\r' ? e - 1 - at : e - at;
        const char *line = data + at;
        at = e + 1;
        if (n == 0) break;  /* (the empty line) */
        if (line[0] == ' ' || line[0] == '\t')
            return refuse(problem, problem_size, "its answer has a header folded over two lines, which HTTP/1.1 no "
                          "longer allows");
        size_t colon = 0;
        while (colon < n && line[colon] != ':') {
            if (!is_token_char((unsigned char)line[colon]))
                return refuse(problem, problem_size, "its answer has a header whose name isn't a name");
            colon++;
        }
        if (colon == n || colon == 0) return refuse(problem, problem_size, "its answer has a header with no name or no "
                                                    "colon");
        const char *v = line + colon + 1;
        size_t vn = n - colon - 1;
        while (vn && (*v == ' ' || *v == '\t')) v++, vn--;
        while (vn && (v[vn - 1] == ' ' || v[vn - 1] == '\t')) vn--;
        for (size_t i = 0; i < vn; i++)
            if (((unsigned char)v[i] < 32 && v[i] != '\t') || v[i] == 127)
                return refuse(problem, problem_size, "its answer has a header with a control character in it");
        if (same_word(line, colon, "content-length")) {
            if (vn == 0 || vn > 18)
                return refuse(problem, problem_size, "its answer's length (Content-Length) isn't a number it could be");
            int64_t value = 0;
            for (size_t i = 0; i < vn; i++) {
                if (!isdigit((unsigned char)v[i]))
                    return refuse(problem, problem_size, "its answer's length (Content-Length) isn't a number");
                value = value * 10 + (v[i] - '0');
            }
            if (head->content_length >= 0 && head->content_length != value)
                return refuse(problem, problem_size, "its answer gives two different lengths (Content-Length)");
            head->content_length = value;
        } else if (same_word(line, colon, "transfer-encoding")) {
            transfer_encoding = 1;
            /* chunked must be the last encoding: anything else here isn't something this client reads */
            size_t last = vn;
            while (last && v[last - 1] != ',') last--;
            const char *final = v + last;
            size_t fn = vn - last;
            while (fn && (*final == ' ' || *final == '\t')) final++, fn--;
            if (!same_word(final, fn, "chunked"))
                return refuse(problem, problem_size, "its answer is sent in a way (Transfer-Encoding) this client "
                              "doesn't read");
            head->chunked = 1;
        } else if (same_word(line, colon, "location")) {
            if (vn >= sizeof head->location)
                return refuse(problem, problem_size, "it sent me on to an address longer than %zu characters",
                              sizeof head->location - 1);
            memcpy(head->location, v, vn);
            head->location[vn] = 0;
        } else if (same_word(line, colon, "upgrade")) {
            head->upgrade = has_item(v, vn, "websocket");
        } else if (same_word(line, colon, "sec-websocket-accept")) {
            if (vn >= sizeof head->accept) return refuse(problem, problem_size, "its live connection's answer is "
                                                          "too long");
            memcpy(head->accept, v, vn);
            head->accept[vn] = 0;
        }
    }
    if (transfer_encoding) head->content_length = -1;  /* (chunks say the length, not Content-Length) */
    return 1;
}

/* --- chunks ------------------------------------------------------------------------------------------------- */

enum { SIZE, EXTENSION, SIZE_LF, DATA, DATA_CR, DATA_LF, TRAILER, TRAILER_LF, DONE };

#define MAX_LINE 4096                /* a chunk's size line, with its extensions */
#define MAX_TRAILERS (64 * 1024)     /* every trailer line after the last chunk, together */

static int hex_value(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

int http_chunks_done(const Chunks *c) { return c->state == DONE; }

int64_t http_chunks(Chunks *c, const char *in, size_t n, char *out, char *problem, size_t problem_size) {
    size_t made = 0;
    for (size_t i = 0; i < n && c->state != DONE;) {
        char ch = in[i];
        switch (c->state) {
        case SIZE: {
            int v = hex_value(ch);
            if (v >= 0) {
                if (++c->digits > 15)
                    return refuse(problem, problem_size, "its answer has a chunk too big to be real");
                c->left = c->left * 16 + (uint64_t)v;
                c->line++;
                i++;
            } else if (c->digits == 0) {
                return refuse(problem, problem_size, "its answer's chunks are broken (a chunk's size isn't "
                              "hexadecimal)");
            } else if (ch == ';' || ch == ' ' || ch == '\t') {
                c->state = EXTENSION;
            } else if (ch == '\r') {
                c->state = SIZE_LF;
                i++;
            } else if (ch == '\n') {
                c->state = SIZE_LF;  /* (a bare LF: taken as CR LF) */
            } else {
                return refuse(problem, problem_size, "its answer's chunks are broken (a chunk's size isn't "
                              "hexadecimal)");
            }
            break;
        }
        case EXTENSION:  /* ';name=value' after the size: skipped */
            if (ch == '\r') {
                c->state = SIZE_LF;
                i++;
            } else if (ch == '\n') {
                c->state = SIZE_LF;  /* (which takes the LF) */
            } else {
                if (((unsigned char)ch < 32 && ch != '\t') || ch == 127)
                    return refuse(problem, problem_size, "its answer's chunks are broken (a control character)");
                if (++c->line > MAX_LINE)
                    return refuse(problem, problem_size, "its answer's chunks are broken (a chunk's line is too "
                                  "long)");
                i++;
            }
            break;
        case SIZE_LF:
            if (ch != '\n') return refuse(problem, problem_size, "its answer's chunks are broken (a size line doesn't "
                                          "end properly)");
            i++;
            c->line = 0;
            c->digits = 0;
            c->state = c->left == 0 ? TRAILER : DATA;
            break;
        case DATA: {
            size_t take = n - i;
            if ((uint64_t)take > c->left) take = (size_t)c->left;
            memcpy(out + made, in + i, take);
            made += take;
            i += take;
            c->left -= take;
            if (c->left == 0) c->state = DATA_CR;
            break;
        }
        case DATA_CR:
            if (ch == '\r') { c->state = DATA_LF; i++; }
            else if (ch == '\n') c->state = DATA_LF;
            else return refuse(problem, problem_size, "its answer's chunks are broken (a chunk is longer than it "
                               "says)");
            break;
        case DATA_LF:
            if (ch != '\n') return refuse(problem, problem_size, "its answer's chunks are broken (a chunk is longer "
                                          "than it says)");
            i++;
            c->state = SIZE;
            break;
        case TRAILER:  /* the lines after the last chunk, until an empty one */
            if (++c->trailers > MAX_TRAILERS)
                return refuse(problem, problem_size, "its answer's trailing headers are too long");
            if (ch == '\r') { i++; break; }
            if (ch == '\n') {
                i++;
                if (c->line == 0) c->state = DONE;
                c->line = 0;
                break;
            }
            if ((unsigned char)ch < 32 && ch != '\t')
                return refuse(problem, problem_size, "its answer's trailing headers have a control character in "
                              "them");
            c->line++;
            i++;
            break;
        default:
            return refuse(problem, problem_size, "its answer's chunks are broken");
        }
    }
    return (int64_t)made;
}
