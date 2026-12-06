/* alankar-postgres: how a program built for Linux keeps its records in PostgreSQL.

   A program for Linux is one static file, linked with musl, so it runs on any Linux; PostgreSQL's own client
   library (libpq.so.5) comes with Linux and needs glibc, which such a program can't load. So when a program is
   asked for PostgreSQL (ALANKAR_DATABASE=postgresql://...), it starts this small helper, which 'alankar build'
   puts beside it: the helper is linked with glibc (an old one, 2.28, so it runs on nearly every Linux), loads
   libpq with dlopen, and does what the program asks of libpq, over a socket on its standard input and output.
   The program (database_bridge.c) never changes: the same built program keeps its records in a file, in SQLite or
   in PostgreSQL, chosen when it runs, as on Windows. Without libpq, the helper says how to get it.

   What is asked (each number 4 bytes, little-endian; each text its length, or -1 for none, then its bytes):
       'C' address                       connect: answers the connection's status and its error message
       'Q' query                         PQexec
       'E' query count types[] values[]  PQexecParams, with the values as text
   A query is answered by: status (-1: no result), its error message, rows, columns, then each value.
   The helper stops when the program does (its socket closes). */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct pg_conn PGconn;
typedef struct pg_result PGresult;
static struct {
    PGconn *(*connectdb)(const char *);
    int (*status)(const PGconn *);
    char *(*error_message)(const PGconn *);
    PGresult *(*exec)(PGconn *, const char *);
    PGresult *(*exec_params)(PGconn *, const char *, int, const unsigned int *, const char *const *, const int *,
                             const int *, int);
    int (*result_status)(const PGresult *);
    char *(*result_error)(const PGresult *);
    int (*ntuples)(const PGresult *);
    int (*nfields)(const PGresult *);
    char *(*getvalue)(const PGresult *, int, int);
    int (*getisnull)(const PGresult *, int, int);
    void (*clear)(PGresult *);
    void (*finish)(PGconn *);
} pg;
static PGconn *db;

/* --- the socket ---------------------------------------------------------------------------------- */

static char out[1 << 16];
static size_t out_used;

static void flush_out(void) {
    size_t at = 0;
    while (at < out_used) {
        ssize_t sent = write(1, out + at, out_used - at);
        if (sent < 0 && errno == EINTR) continue;
        if (sent <= 0) exit(0);  /* (the program has gone) */
        at += (size_t)sent;
    }
    out_used = 0;
}

static void put(const void *data, size_t n) {
    const char *p = (const char *)data;
    while (n) {
        if (out_used == sizeof out) flush_out();
        size_t room = sizeof out - out_used, take = n < room ? n : room;
        memcpy(out + out_used, p, take);
        out_used += take;
        p += take;
        n -= take;
    }
}

static void put_int(int32_t v) { put(&v, 4); }

static void put_text(const char *text) {
    if (!text) { put_int(-1); return; }
    int32_t n = (int32_t)strlen(text);
    put_int(n);
    put(text, (size_t)n);
}

static int get(void *data, size_t n) {
    char *p = (char *)data;
    while (n) {
        ssize_t got = read(0, p, n);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) return 0;
        p += got;
        n -= (size_t)got;
    }
    return 1;
}

static int32_t get_int(void) {
    int32_t v;
    if (!get(&v, 4)) exit(0);
    return v;
}

static char *get_text(void) {
    int32_t n = get_int();
    if (n < 0) return NULL;
    char *text = (char *)malloc((size_t)n + 1);
    if (!text || !get(text, (size_t)n)) exit(0);
    text[n] = 0;
    return text;
}

/* --- libpq --------------------------------------------------------------------------------------- */

static char problem[1024];

static void *needed(void *library, const char *name, const char *what) {
    void *found = dlsym(library, name);
    if (!found && !problem[0]) snprintf(problem, sizeof problem, "%s is missing %s, which keeping records needs.", what, name);
    return found;
}

static int load_libpq(void) {
    const char *chosen = getenv("ALANKAR_LIBPQ");
    void *library = chosen && *chosen ? dlopen(chosen, RTLD_NOW) : NULL;
    if (!library) library = dlopen("libpq.so.5", RTLD_NOW);
    if (!library) library = dlopen("libpq.so", RTLD_NOW);
    if (!library) {
        snprintf(problem, sizeof problem,
                 "To keep records in PostgreSQL, the program needs PostgreSQL's libpq (libpq.so.5): install it (on "
                 "Ubuntu and Debian: sudo apt install libpq5), or set ALANKAR_LIBPQ to libpq.so.5's path.");
        return 0;
    }
    const char *what = "PostgreSQL's libpq.so.5";
    *(void **)&pg.connectdb = needed(library, "PQconnectdb", what);
    *(void **)&pg.status = needed(library, "PQstatus", what);
    *(void **)&pg.error_message = needed(library, "PQerrorMessage", what);
    *(void **)&pg.exec = needed(library, "PQexec", what);
    *(void **)&pg.exec_params = needed(library, "PQexecParams", what);
    *(void **)&pg.result_status = needed(library, "PQresultStatus", what);
    *(void **)&pg.result_error = needed(library, "PQresultErrorMessage", what);
    *(void **)&pg.ntuples = needed(library, "PQntuples", what);
    *(void **)&pg.nfields = needed(library, "PQnfields", what);
    *(void **)&pg.getvalue = needed(library, "PQgetvalue", what);
    *(void **)&pg.getisnull = needed(library, "PQgetisnull", what);
    *(void **)&pg.clear = needed(library, "PQclear", what);
    *(void **)&pg.finish = needed(library, "PQfinish", what);
    return !problem[0];
}

static void answer(PGresult *result) {
    if (!result) {
        put_int(-1);
        put_text(pg.error_message(db));
        put_int(0);
        put_int(0);
        return;
    }
    int rows = pg.ntuples(result), columns = pg.nfields(result);
    put_int(pg.result_status(result));
    put_text(pg.result_error(result));
    put_int(rows);
    put_int(columns);
    for (int r = 0; r < rows; r++)
        for (int c = 0; c < columns; c++) put_text(pg.getisnull(result, r, c) ? NULL : pg.getvalue(result, r, c));
    pg.clear(result);
}

int main(void) {
    signal(SIGPIPE, SIG_IGN);
    for (;;) {
        unsigned char asked;
        if (!get(&asked, 1)) break;
        if (asked == 'C') {
            char *address = get_text();
            if (!load_libpq()) {
                put_int(-2);  /* (libpq isn't there: the program stops with this) */
                put_text(problem);
            } else {
                db = pg.connectdb(address ? address : "");
                put_int(db ? pg.status(db) : -1);
                put_text(db ? pg.error_message(db) : "no memory");
            }
            free(address);
        } else if (asked == 'Q') {
            char *query = get_text();
            answer(pg.exec(db, query ? query : ""));
            free(query);
        } else if (asked == 'E') {
            char *query = get_text();
            int count = get_int();
            if (count < 0 || count > 100000) exit(1);
            unsigned int *types = (unsigned int *)calloc((size_t)count + 1, sizeof *types);
            char **values = (char **)calloc((size_t)count + 1, sizeof *values);
            for (int i = 0; i < count; i++) types[i] = (unsigned int)get_int();
            for (int i = 0; i < count; i++) values[i] = get_text();
            answer(pg.exec_params(db, query ? query : "", count, types, (const char *const *)values, NULL, NULL, 0));
            for (int i = 0; i < count; i++) free(values[i]);
            free(values);
            free(types);
            free(query);
        } else {
            break;
        }
        flush_out();
    }
    if (db) pg.finish(db);
    return 0;
}
