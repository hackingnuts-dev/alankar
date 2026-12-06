/* Reading JSON (alankar/bridges/json/pillar.py): 'the JSON in text' reads JSON text into a JSON value, which a
   program reads inside ('data's name', 'item 2 of data', 'for each day in data', 'the fields of data', 'the length
   of data') and turns into Alankar's own values: 'as text', 'as a number', 'as a whole number', 'as yes or no',
   'as a list of ...', 'as a table of ...'.

   JSON is read exactly as RFC 8259 says, and a mistake in it is told in words, with the line and column where it
   is and what was there. Nothing but the C library is used. */

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

enum { J_NULL, J_FALSE, J_TRUE, J_NUMBER, J_TEXT, J_LIST, J_OBJECT };

typedef struct Json Json;
struct Json {
    int type;
    double number;     /* a number's value */
    char *text;        /* text: its own text; a number: as it is written */
    int64_t count;     /* a list's items, an object's fields */
    Json **items;
    char **names;      /* an object's field names, in order */
};

#define DEEPEST 512    /* lists and objects inside each other: more is a mistake, not data */

/* --- values ------------------------------------------------------------------------------------------------------ */

static int64_t bits(double d) { int64_t b; memcpy(&b, &d, 8); return b; }
static const char *text_of(int64_t v) { return (const char *)(intptr_t)v; }
static Json *json_of(int64_t v) { return (Json *)(intptr_t)v; }

static char *copy(const char *s, size_t n, Alloc alloc) {
    char *made = (char *)alloc((int64_t)n + 1);
    memcpy(made, s, n);
    made[n] = 0;
    return made;
}

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[900];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = copy(said, strlen(said), alloc);
    return 1;
}

static List *list(int64_t capacity, Alloc alloc) {
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = capacity > 0 ? capacity : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    return l;
}

static void push(List *l, int64_t item, Alloc alloc) {
    if (l->length == l->capacity) {
        int64_t *more = (int64_t *)alloc(l->capacity * 2 * 8);
        memcpy(more, l->items, (size_t)l->length * 8);
        l->items = more, l->capacity *= 2;
    }
    l->items[l->length++] = item;
}

/* A growing piece of text. */
typedef struct { char *s; size_t n, room; Alloc alloc; } Text;

static void add(Text *t, const char *s, size_t n) {
    if (t->n + n + 1 > t->room) {
        size_t room = (t->room ? t->room * 2 : 64);
        while (room < t->n + n + 1) room *= 2;
        char *more = (char *)t->alloc((int64_t)room);
        if (t->n) memcpy(more, t->s, t->n);
        t->s = more, t->room = room;
    }
    memcpy(t->s + t->n, s, n);
    t->n += n;
    t->s[t->n] = 0;
}

static void add_s(Text *t, const char *s) { add(t, s, strlen(s)); }

/* What kind of JSON value it is, in words, for messages. */
static const char *kind_words(const Json *j) {
    switch (j->type) {
        case J_NULL: return "null (nothing)";
        case J_FALSE: case J_TRUE: return "true or false";
        case J_NUMBER: return "a number";
        case J_TEXT: return "text";
        case J_LIST: return "a list";
        default: return "an object (fields with names)";
    }
}

/* --- reading ----------------------------------------------------------------------------------------------------- */

typedef struct {
    const char *start, *at;
    Alloc alloc;
    char **problem;
    int depth;
} Reader;

/* Where the reader is, as a line and a column (counting letters, not bytes). */
static void where(const Reader *r, const char *at, int *line, int *column) {
    *line = 1, *column = 1;
    for (const char *c = r->start; c < at; c++) {
        if (*c == '\n') (*line)++, *column = 1;
        else if (((unsigned char)*c & 0xC0) != 0x80) (*column)++;
    }
}

/* What is at a place, for a message: the next few letters, or "the end". */
static void found_at(const char *at, char *out, size_t size) {
    if (!*at) { snprintf(out, size, "the end of the text"); return; }
    if (*at == '\n' || *at == '\r') { snprintf(out, size, "the end of the line"); return; }
    size_t n = 0;
    while (at[n] && at[n] != '\n' && at[n] != '\r' && n < 20) n++;
    while (n && ((unsigned char)at[n] & 0xC0) == 0x80) n--;  /* (not half a letter) */
    snprintf(out, size, "'%.*s%s'", (int)n, at, (at[n] && at[n] != '\n' && at[n] != '\r') ? "..." : "");
}

static Json *wrong(Reader *r, const char *at, const char *what) {
    int line, column;
    char found[64];
    where(r, at, &line, &column);
    found_at(at, found, sizeof found);
    fail(r->problem, r->alloc, "This isn't JSON: on line %d, at letter %d, %s, but there is %s.", line, column, what,
         found);
    return NULL;
}

static void skip_space(Reader *r) {
    while (*r->at == ' ' || *r->at == '\t' || *r->at == '\n' || *r->at == '\r') r->at++;
}

static Json *made(int type, Alloc alloc) {
    Json *j = (Json *)alloc(sizeof(Json));
    memset(j, 0, sizeof(Json));
    j->type = type;
    return j;
}

static int hex4(const char *s, unsigned *value) {
    *value = 0;
    for (int i = 0; i < 4; i++) {
        char c = s[i];
        int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
        if (d < 0) return 0;
        *value = *value * 16 + (unsigned)d;
    }
    return 1;
}

static void add_utf8(Text *t, unsigned code) {
    char b[4];
    size_t n;
    if (code < 0x80) b[0] = (char)code, n = 1;
    else if (code < 0x800) b[0] = (char)(0xC0 | code >> 6), b[1] = (char)(0x80 | (code & 0x3F)), n = 2;
    else if (code < 0x10000) b[0] = (char)(0xE0 | code >> 12), b[1] = (char)(0x80 | ((code >> 6) & 0x3F)),
                             b[2] = (char)(0x80 | (code & 0x3F)), n = 3;
    else b[0] = (char)(0xF0 | code >> 18), b[1] = (char)(0x80 | ((code >> 12) & 0x3F)),
         b[2] = (char)(0x80 | ((code >> 6) & 0x3F)), b[3] = (char)(0x80 | (code & 0x3F)), n = 4;
    add(t, b, n);
}

/* Text in double quotes, with its escapes worked out; r->at is on the opening quote. */
static char *read_text(Reader *r) {
    const char *opening = r->at++;
    Text t = {0, 0, 0, r->alloc};
    add(&t, "", 0);
    for (;;) {
        const char *c = r->at;
        if (!*c) {
            wrong(r, opening, "text starts with this \" and never ends (its closing \" is missing)");
            return NULL;
        }
        if (*c == '"') { r->at++; return t.s; }
        if ((unsigned char)*c < 0x20) {
            wrong(r, c, *c == '\n' ? "text in double quotes can't go onto a new line (write \\n for a new line inside "
                                     "it), or its closing \" is missing" : "text can't hold a control character");
            return NULL;
        }
        if (*c != '\\') {
            const char *run = c;
            while (*c && *c != '"' && *c != '\\' && (unsigned char)*c >= 0x20) c++;
            add(&t, run, (size_t)(c - run));
            r->at = c;
            continue;
        }
        char e = c[1];
        const char *simple = "\"\\/bfnrt", *meaning = "\"\\/\b\f\n\r\t";
        const char *k = e ? strchr(simple, e) : NULL;
        if (k) { add(&t, meaning + (k - simple), 1); r->at = c + 2; continue; }
        if (e != 'u') {
            wrong(r, c, "a \\ in text starts one of \\\" \\\\ \\/ \\b \\f \\n \\r \\t or \\u and 4 hexadecimal digits");
            return NULL;
        }
        unsigned code;
        if (!hex4(c + 2, &code)) { wrong(r, c, "\\u is followed by 4 hexadecimal digits (0 to 9, a to f)"); return NULL; }
        r->at = c + 6;
        if (code >= 0xD800 && code <= 0xDBFF) {  /* the first half of a letter outside the first 65,536 */
            unsigned low;
            if (r->at[0] == '\\' && r->at[1] == 'u' && hex4(r->at + 2, &low) && low >= 0xDC00 && low <= 0xDFFF) {
                code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                r->at += 6;
            } else {
                code = 0xFFFD;  /* half a letter on its own: the replacement letter, as JSON readers do */
            }
        } else if (code >= 0xDC00 && code <= 0xDFFF) {
            code = 0xFFFD;
        }
        add_utf8(&t, code);
    }
}

static Json *read_value(Reader *r);

static Json *read_number(Reader *r) {
    const char *s = r->at, *c = s;
    if (*c == '-') c++;
    if (*c == '0') {
        c++;
        if (*c >= '0' && *c <= '9') return wrong(r, s, "a number in JSON doesn't start with 0 unless it is 0 (or 0.5)");
    } else if (*c >= '1' && *c <= '9') {
        while (*c >= '0' && *c <= '9') c++;
    } else {
        return wrong(r, s, "a - is followed by a number");
    }
    if (*c == '.') {
        c++;
        if (!(*c >= '0' && *c <= '9')) return wrong(r, s, "a number's . is followed by digits (write 5.0 or 5, not 5.)");
        while (*c >= '0' && *c <= '9') c++;
    }
    if (*c == 'e' || *c == 'E') {
        c++;
        if (*c == '+' || *c == '-') c++;
        if (!(*c >= '0' && *c <= '9')) return wrong(r, s, "a number's e is followed by its power of ten");
        while (*c >= '0' && *c <= '9') c++;
    }
    Json *j = made(J_NUMBER, r->alloc);
    j->text = copy(s, (size_t)(c - s), r->alloc);
    j->number = strtod(j->text, NULL);
    if (!isfinite(j->number)) return wrong(r, s, "a number is too big to hold (the largest is about 1.8e308)");
    r->at = c;
    return j;
}

static int word_at(const char *c, const char *word) {
    size_t n = strlen(word);
    if (strncmp(c, word, n) != 0) return 0;
    char after = c[n];
    return !((after >= 'a' && after <= 'z') || (after >= 'A' && after <= 'Z') || (after >= '0' && after <= '9') ||
             after == '_');
}

typedef struct { Json **items; char **names; int64_t count, room; } Parts;

static void add_part(Parts *p, char *name, Json *item, Alloc alloc) {
    if (p->count == p->room) {
        int64_t room = p->room ? p->room * 2 : 4;
        Json **items = (Json **)alloc(room * (int64_t)sizeof(Json *));
        char **names = (char **)alloc(room * (int64_t)sizeof(char *));
        if (p->count) {
            memcpy(items, p->items, (size_t)p->count * sizeof(Json *));
            memcpy(names, p->names, (size_t)p->count * sizeof(char *));
        }
        p->items = items, p->names = names, p->room = room;
    }
    p->names[p->count] = name;
    p->items[p->count++] = item;
}

static Json *read_list(Reader *r) {
    const char *opening = r->at++;
    Json *j = made(J_LIST, r->alloc);
    Parts p = {0};
    skip_space(r);
    if (*r->at == ']') { r->at++; return j; }
    for (;;) {
        Json *item = read_value(r);
        if (!item) return NULL;
        add_part(&p, NULL, item, r->alloc);
        skip_space(r);
        if (*r->at == ',') {
            r->at++;
            skip_space(r);
            if (*r->at == ']') return wrong(r, r->at, "a comma in a list is followed by another item (there is a "
                                                      "comma after the last one, which JSON doesn't allow)");
            continue;
        }
        if (*r->at == ']') { r->at++; break; }
        if (!*r->at) {
            int line, column;
            where(r, opening, &line, &column);
            char said[160];
            snprintf(said, sizeof said, "the list that starts with the [ on line %d, at letter %d, never ends (its ] is "
                     "missing)", line, column);
            return wrong(r, r->at, said);
        }
        return wrong(r, r->at, "an item of a list is followed by a comma, or by ] at the end of the list");
    }
    j->items = p.items, j->count = p.count;
    return j;
}

static Json *read_object(Reader *r) {
    const char *opening = r->at++;
    Json *j = made(J_OBJECT, r->alloc);
    Parts p = {0};
    skip_space(r);
    if (*r->at == '}') { r->at++; return j; }
    for (;;) {
        if (*r->at == '\'') return wrong(r, r->at, "a field's name is in double quotes, not single quotes");
        if (*r->at != '"') {
            if (!*r->at) {
                int line, column;
                where(r, opening, &line, &column);
                char said[170];
                snprintf(said, sizeof said, "the object that starts with the { on line %d, at letter %d, never ends "
                         "(its } is missing)", line, column);
                return wrong(r, r->at, said);
            }
            return wrong(r, r->at, "an object's fields start with their name in double quotes, like \"name\"");
        }
        char *name = read_text(r);
        if (!name) return NULL;
        skip_space(r);
        if (*r->at != ':') {
            char said[200];
            snprintf(said, sizeof said, "the field name \"%.60s\" is followed by a colon (:) and its value", name);
            return wrong(r, r->at, said);
        }
        r->at++;
        Json *value = read_value(r);
        if (!value) return NULL;
        add_part(&p, name, value, r->alloc);
        skip_space(r);
        if (*r->at == ',') {
            r->at++;
            skip_space(r);
            if (*r->at == '}') return wrong(r, r->at, "a comma in an object is followed by another field (there is "
                                                      "a comma after the last one, which JSON doesn't allow)");
            continue;
        }
        if (*r->at == '}') { r->at++; break; }
        if (!*r->at) {
            int line, column;
            where(r, opening, &line, &column);
            char said[170];
            snprintf(said, sizeof said, "the object that starts with the { on line %d, at letter %d, never ends (its "
                     "} is missing)", line, column);
            return wrong(r, r->at, said);
        }
        return wrong(r, r->at, "a field of an object is followed by a comma, or by } at the end of the object");
    }
    j->items = p.items, j->names = p.names, j->count = p.count;
    return j;
}

static Json *read_value(Reader *r) {
    skip_space(r);
    const char *c = r->at;
    if (*c == '{' || *c == '[') {
        if (++r->depth > DEEPEST) return wrong(r, c, "lists and objects are inside each other at most 512 deep");
        Json *j = *c == '{' ? read_object(r) : read_list(r);
        r->depth--;
        return j;
    }
    if (*c == '"') {
        char *s = read_text(r);
        if (!s) return NULL;
        Json *j = made(J_TEXT, r->alloc);
        j->text = s;
        return j;
    }
    if (*c == '-' || (*c >= '0' && *c <= '9')) return read_number(r);
    if (word_at(c, "true")) { r->at += 4; return made(J_TRUE, r->alloc); }
    if (word_at(c, "false")) { r->at += 5; return made(J_FALSE, r->alloc); }
    if (word_at(c, "null")) { r->at += 4; return made(J_NULL, r->alloc); }
    if (*c == '\'') return wrong(r, c, "text in JSON is in double quotes, not single quotes");
    if (word_at(c, "True") || word_at(c, "False") || word_at(c, "None") || word_at(c, "NULL") || word_at(c, "yes") ||
        word_at(c, "no"))
        return wrong(r, c, "JSON writes true, false and null in small letters, and nothing else in their place");
    if (word_at(c, "NaN") || word_at(c, "Infinity"))
        return wrong(r, c, "JSON has no NaN or Infinity: only ordinary numbers");
    if (!*c) return wrong(r, c, "a value comes next (text in double quotes, a number, true, false, null, a list in [ ] "
                                "or an object in { })");
    return wrong(r, c, "a value comes here: text in double quotes, a number, true, false, null, a list in [ ] or an "
                       "object in { }");
}

/* the JSON in text */
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

EXPORT int alk_js_read(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *s = text_of(values[0]);
    Reader r = {s, s, alloc, problem, 0};
    if (!strncmp(s, "\xEF\xBB\xBF", 3)) r.at += 3;  /* (a byte order mark, as some files start with) */
    skip_space(&r);
    if (!*r.at) return fail(problem, alloc, "This isn't JSON: the text is empty%s.", *s ? " (it is only spaces)" : "");
    Json *j = read_value(&r);
    if (!j) return 1;
    skip_space(&r);
    if (*r.at) {
        wrong(&r, r.at, "the JSON value has ended (a JSON text is one value: put several in a list, [ ... ])");
        return 1;
    }
    *answer = (int64_t)(intptr_t)j;
    return 0;
}

/* --- writing (showing a JSON value) ------------------------------------------------------------------------------ */

static void write_text(Text *t, const char *s) {
    add(t, "\"", 1);
    for (const unsigned char *c = (const unsigned char *)s; *c; c++) {
        char e[8];
        switch (*c) {
            case '"': add(t, "\\\"", 2); break;
            case '\\': add(t, "\\\\", 2); break;
            case '\n': add(t, "\\n", 2); break;
            case '\r': add(t, "\\r", 2); break;
            case '\t': add(t, "\\t", 2); break;
            default:
                if (*c < 0x20) { snprintf(e, sizeof e, "\\u%04x", *c); add_s(t, e); }
                else add(t, (const char *)c, 1);
        }
    }
    add(t, "\"", 1);
}

/* A JSON value written as JSON, the way 'as JSON' writes Alankar's: {"name": "Asha", "marks": [88, 92]}. */
static void write_json(Text *t, const Json *j) {
    switch (j->type) {
        case J_NULL: add_s(t, "null"); break;
        case J_FALSE: add_s(t, "false"); break;
        case J_TRUE: add_s(t, "true"); break;
        case J_NUMBER: add_s(t, j->text); break;
        case J_TEXT: write_text(t, j->text); break;
        case J_LIST:
            add_s(t, "[");
            for (int64_t i = 0; i < j->count; i++) {
                if (i) add_s(t, ", ");
                write_json(t, j->items[i]);
            }
            add_s(t, "]");
            break;
        default:
            add_s(t, "{");
            for (int64_t i = 0; i < j->count; i++) {
                if (i) add_s(t, ", ");
                write_text(t, j->names[i]);
                add_s(t, ": ");
                write_json(t, j->items[i]);
            }
            add_s(t, "}");
    }
}

/* 'show data': text is shown as its own text (as 'show' shows text), anything else as JSON. */
EXPORT char *alk_js_text(void *value, Alloc alloc) {
    const Json *j = (const Json *)value;
    if (j->type == J_TEXT) return copy(j->text, strlen(j->text), alloc);
    Text t = {0, 0, 0, alloc};
    add(&t, "", 0);
    write_json(&t, j);
    return t.s;
}

/* --- reading inside ---------------------------------------------------------------------------------------------- */

static void names_of(const Json *j, char *out, size_t size) {
    out[0] = 0;
    size_t n = 0;
    for (int64_t i = 0; i < j->count && n + 4 < size; i++) {
        int wrote = snprintf(out + n, size - n, "%s%s", i ? ", " : "", j->names[i]);
        if (wrote < 0 || (size_t)wrote >= size - n) { snprintf(out + (n > size - 5 ? size - 5 : n), 5, "..."); break; }
        n += (size_t)wrote;
    }
}

/* data's name */
EXPORT int alk_js_field(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Json *j = json_of(values[0]);
    const char *name = text_of(values[1]);
    if (j->type != J_OBJECT)
        return fail(problem, alloc, "The JSON value has no field \"%s\": it is %s, not an object.", name, kind_words(j));
    for (int64_t i = 0; i < j->count; i++)
        if (!strcmp(j->names[i], name)) { *answer = (int64_t)(intptr_t)j->items[i]; return 0; }
    char names[400];
    names_of(j, names, sizeof names);
    if (!j->count) return fail(problem, alloc, "The JSON object has no field \"%s\": it is empty ({}).", name);
    return fail(problem, alloc, "The JSON object has no field \"%s\". Its fields are: %s.", name, names);
}

/* item 2 of data */
EXPORT int alk_js_item(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Json *j = json_of(values[0]);
    int64_t at = values[1];
    if (j->type != J_LIST)
        return fail(problem, alloc, "The JSON value has no item %lld: it is %s, not a list.", (long long)at,
                    kind_words(j));
    if (at < 1 || at > j->count)
        return fail(problem, alloc, "The JSON list has %lld item%s, so there is no item %lld.", (long long)j->count,
                    j->count == 1 ? "" : "s", (long long)at);
    *answer = (int64_t)(intptr_t)j->items[at - 1];
    return 0;
}

/* the length of data: a list's items, an object's fields, text's letters */
EXPORT int alk_js_length(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Json *j = json_of(values[0]);
    if (j->type == J_LIST || j->type == J_OBJECT) { *answer = j->count; return 0; }
    if (j->type == J_TEXT) {
        int64_t n = 0;
        for (const char *c = j->text; *c; c++) n += (((unsigned char)*c & 0xC0) != 0x80);
        *answer = n;
        return 0;
    }
    return fail(problem, alloc, "The JSON value has no length: it is %s, not a list, an object or text.",
                kind_words(j));
}

/* the fields of data: an object's names, in order */
EXPORT int alk_js_fields(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Json *j = json_of(values[0]);
    if (j->type != J_OBJECT)
        return fail(problem, alloc, "The JSON value has no fields: it is %s, not an object.", kind_words(j));
    List *l = list(j->count, alloc);
    for (int64_t i = 0; i < j->count; i++) push(l, (int64_t)(intptr_t)copy(j->names[i], strlen(j->names[i]), alloc), alloc);
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

/* for each day in data: a list's items */
EXPORT int alk_js_items(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Json *j = json_of(values[0]);
    if (j->type == J_OBJECT)
        return fail(problem, alloc, "'for each' goes through a JSON list, and this is an object. To go through its "
                    "fields, use 'for each name in the fields of ...'.");
    if (j->type != J_LIST)
        return fail(problem, alloc, "'for each' goes through a JSON list, and this is %s.", kind_words(j));
    List *l = list(j->count, alloc);
    for (int64_t i = 0; i < j->count; i++) push(l, (int64_t)(intptr_t)j->items[i], alloc);
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

/* --- turning into Alankar's values -------------------------------------------------------------------------------- */

/* 'how' says what to make: t text, d decimal number, w whole number, b yes or no, j a JSON value, then L (a list
   of) or T (a table, from text, of) before any of them: "Ld" is a list of decimal numbers, "TLw" a table of lists
   of whole numbers. 'path' says where in the JSON the value is, for messages: "item 3 of the list". */

static const char *what_words(const char *how) {
    switch (*how) {
        case 't': return "text";
        case 'd': return "a number";
        case 'w': return "a whole number";
        case 'b': return "yes or no (true or false)";
        case 'j': return "a JSON value";
        case 'L': return "a list";
        default: return "a table (an object)";
    }
}

static void shown(const Json *j, char *out, size_t size) {
    if (j->type == J_TEXT) snprintf(out, size, "\"%.60s%s\"", j->text, strlen(j->text) > 60 ? "..." : "");
    else if (j->type == J_NUMBER) snprintf(out, size, "%.60s", j->text);
    else if (j->type == J_TRUE || j->type == J_FALSE) snprintf(out, size, "%s", j->type == J_TRUE ? "true" : "false");
    else if (j->type == J_NULL) snprintf(out, size, "null");
    else snprintf(out, size, "%s", j->type == J_LIST ? "a list" : "an object");
}

/* Where a value is, starting a sentence: "The JSON value", "Item 2 of the list", "The field "age"". */
static void place_of(const char *path, char *out, size_t size) {
    snprintf(out, size, "%s", *path ? path : "The JSON value");
    if (out[0] >= 'a' && out[0] <= 'z') out[0] = (char)(out[0] - 'a' + 'A');
}

static int not_that(const Json *j, const char *how, const char *path, char **problem, Alloc alloc,
                    const char *more) {
    static const char *const short_kinds[] = {"nothing", "yes or no", "yes or no", "a number", "text"};
    char value[96], place[300];
    shown(j, value, sizeof value);
    place_of(path, place, sizeof place);
    if (j->type == J_LIST || j->type == J_OBJECT)
        return fail(problem, alloc, "%s is %s, not %s.%s", place, value, what_words(how), more);
    return fail(problem, alloc, "%s is %s (%s), not %s.%s", place, value, short_kinds[j->type], what_words(how),
                more);
}

static int make(const Json *j, const char *how, const char *path, int64_t *answer, char **problem, Alloc alloc) {
    switch (*how) {
        case 'j':
            *answer = (int64_t)(intptr_t)j;
            return 0;
        case 't':
            if (j->type == J_TEXT || j->type == J_NUMBER) {
                *answer = (int64_t)(intptr_t)copy(j->text, strlen(j->text), alloc);
                return 0;
            }
            if (j->type == J_TRUE || j->type == J_FALSE) {
                const char *s = j->type == J_TRUE ? "true" : "false";
                *answer = (int64_t)(intptr_t)copy(s, strlen(s), alloc);
                return 0;
            }
            return not_that(j, how, path, problem, alloc, j->type == J_NULL ? " Check for it first: 'if ... is null'."
                                                                         : "");
        case 'd': case 'w': {
            double d;
            if (j->type == J_NUMBER) {
                d = j->number;
            } else if (j->type == J_TEXT) {  /* "41.5": some services send numbers as text */
                char *end;
                const char *s = j->text;
                while (*s == ' ') s++;
                d = strtod(s, &end);
                while (*end == ' ') end++;
                if (end == s || *end || !isfinite(d))
                    return not_that(j, how, path, problem, alloc, "");
            } else {
                return not_that(j, how, path, problem, alloc, j->type == J_NULL ? " Check for it first: 'if ... is "
                                                                              "null'." : "");
            }
            if (*how == 'd') { *answer = bits(d); return 0; }
            if (d != floor(d) || d < -9223372036854775808.0 || d >= 9223372036854775808.0) {
                char value[96], place[300];
                shown(j, value, sizeof value);
                place_of(path, place, sizeof place);
                return fail(problem, alloc, "%s is %s, which isn't a whole number%s.", place, value,
                            d != floor(d) ? " (use 'as a number' for one with decimals)" : " that fits (they go up to "
                            "9223372036854775807)");
            }
            *answer = (int64_t)d;
            return 0;
        }
        case 'b':
            if (j->type == J_TRUE || j->type == J_FALSE) { *answer = j->type == J_TRUE; return 0; }
            return not_that(j, how, path, problem, alloc, "");
        case 'L': {
            if (j->type != J_LIST) return not_that(j, how, path, problem, alloc, "");
            List *l = list(j->count, alloc);
            for (int64_t i = 0; i < j->count; i++) {
                char inner[300];
                snprintf(inner, sizeof inner, "item %lld of %s", (long long)(i + 1), *path ? path : "the list");
                int64_t item;
                if (make(j->items[i], how + 1, inner, &item, problem, alloc)) return 1;
                push(l, item, alloc);
            }
            *answer = (int64_t)(intptr_t)l;
            return 0;
        }
        default: {  /* 'T': a table from each field's name to its value */
            if (j->type != J_OBJECT) return not_that(j, how, path, problem, alloc, "");
            int64_t *table = (int64_t *)alloc(16);
            List *keys = list(j->count, alloc), *found = list(j->count, alloc);
            for (int64_t i = 0; i < j->count; i++) {
                char inner[300];
                snprintf(inner, sizeof inner, "the field \"%.60s\"%s%s", j->names[i], *path ? " of " : "", path);
                int64_t value;
                if (make(j->items[i], how + 1, inner, &value, problem, alloc)) return 1;
                int64_t at = -1;  /* (a name given twice: JSON readers keep the last one) */
                for (int64_t k = 0; k < keys->length; k++)
                    if (!strcmp(text_of(keys->items[k]), j->names[i])) { at = k; break; }
                if (at >= 0) { found->items[at] = value; continue; }
                push(keys, (int64_t)(intptr_t)copy(j->names[i], strlen(j->names[i]), alloc), alloc);
                push(found, value, alloc);
            }
            table[0] = (int64_t)(intptr_t)keys, table[1] = (int64_t)(intptr_t)found;
            *answer = (int64_t)(intptr_t)table;
            return 0;
        }
    }
}

/* data as a list of numbers (and the others): values[1] is 'how' */
EXPORT int alk_js_as(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    return make(json_of(values[0]), text_of(values[1]), "", answer, problem, alloc);
}

/* data is null */
EXPORT int alk_js_is_null(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem, (void)alloc;
    *answer = json_of(values[0])->type == J_NULL;
    return 0;
}

/* the kind of JSON value: "text", "number", "true or false", "null", "list" or "object" */
EXPORT int alk_js_kind(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    static const char *const names[] = {"null", "true or false", "true or false", "number", "text", "list", "object"};
    const char *s = names[json_of(values[0])->type];
    *answer = (int64_t)(intptr_t)copy(s, strlen(s), alloc);
    return 0;
}
