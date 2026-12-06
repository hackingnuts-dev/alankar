/* Alankar's database bridge: where 'remember' keeps its records once a program says 'keep what is remembered'.

   Which store is used is chosen outside the program, by ALANKAR_DATABASE, so the same program works with any:
       (not set)                  a local file beside the program: shop.exe keeps them in shop.data, one record a
                                  line ('student {"name":"Asha","marks":88}'), readable and easy to back up
       file:PATH                  that file instead
       sqlite:PATH                an SQLite database (Windows' own winsqlite3.dll: nothing to install)
       postgresql://...           a PostgreSQL server (its libpq.dll: on the PATH, from a PostgreSQL install, or
                                  in Alankar's cache); the address as PostgreSQL takes it, with user and password

   Each kind of record is a table (a student: the table "student"), with a column per field, made when first
   needed. Values never go inside a query's text: every one is bound as a parameter of its own (and names of tables
   and columns come from the program's own names, quoted), so no value can change what a query does.

   The program's steps call, on its one thread:
       alkd_begin(stop)                         (first) how to stop the program with a message
       alkd_value_whole / _decimal / _text / _yes_no / _date(v)   one value, of the record being built or compared
       alkd_insert(kind, schema)                'remember a student with ...' (the values given, in field order)
       alkd_where(field, op)                    one condition the store can check itself ('marks are more than
                                                80'), its value the one given just before; for the next select
       alkd_select(kind, schema)                'every student ...': how many rows; then alkd_whole(row, column)
                                                and the rest give their fields
       alkd_replace_begin / alkd_row / alkd_replace_end   'forget ...': the records kept from now on, in place of
                                                every record of that kind, all at once (in one transaction)
       alkd_sealing(hooks)                      (before alkd_begin, in a program whose records are kept
                                                encrypted) how to seal and open each line of the file
   Sealed (encrypted) records are kept only in a file: its first line is a header the sealing code writes (a salt,
   and a check that the password is right), and every line after it is one record, sealed on its own, so a record
   is still added by appending a line. The sealing itself (libsodium) is the security pillar's
   (bridges/security/sealed_records.c): this file only calls it.

   A schema names the fields and their kinds: "name:t,marks:w,paid:y,day:D,price:d" (text, whole number, yes or
   no, date, decimal). */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else  /* Linux: SQLite is built into the program (alankar install records); PostgreSQL is reached through
          alankar-postgres, a helper beside the program that loads libpq (see postgres_helper.c) */
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>
extern char **environ;
#endif
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void (*StopFunction)(const char *message);
static StopFunction program_stop;

static void stop(const char *message) {
    if (program_stop) program_stop(message);  /* (it doesn't come back) */
    fprintf(stderr, "%s\n", message);
    exit(1);
}

static void stopf(const char *form, ...) {
    char message[4096];
    va_list args;
    va_start(args, form);
    vsnprintf(message, sizeof message, form, args);
    va_end(args);
    stop(message);
}

static void *room(size_t size) {
    void *made = calloc(1, size ? size : 1);
    if (!made) stop("The program ran out of memory.");
    return made;
}

static char *copy_text(const char *text) {
    size_t n = strlen(text);
    char *made = room(n + 1);
    memcpy(made, text, n + 1);
    return made;
}

/* --- text that grows ------------------------------------------------------------------------------------ */

typedef struct { char *text; size_t length, size; } Grown;

static void grow(Grown *g, const char *text, size_t n) {
    if (g->length + n + 1 > g->size) {
        size_t size = g->size ? g->size : 256;
        while (g->length + n + 1 > size) size *= 2;
        char *bigger = realloc(g->text, size);
        if (!bigger) stop("The program ran out of memory.");
        g->text = bigger;
        g->size = size;
    }
    memcpy(g->text + g->length, text, n);
    g->length += n;
    g->text[g->length] = 0;
}

static void grows(Grown *g, const char *text) { grow(g, text, strlen(text)); }

static void growf(Grown *g, const char *form, ...) {
    char part[512];
    va_list args;
    va_start(args, form);
    int n = vsnprintf(part, sizeof part, form, args);
    va_end(args);
    grow(g, part, n < 0 ? 0 : (size_t)n < sizeof part ? (size_t)n : sizeof part - 1);
}

/* A name in a query, quoted ("student"; a quote in it doubled). */
static void grow_name(Grown *g, const char *name) {
    grows(g, "\"");
    for (const char *c = name; *c; c++) {
        grow(g, c, 1);
        if (*c == '"') grow(g, c, 1);
    }
    grows(g, "\"");
}

/* --- values and fields ------------------------------------------------------------------------------------ */

typedef struct { char type; int64_t whole; double decimal; char *text; } Value;  /* type: w d t y D */

#define MAX_FIELDS 64
typedef struct { int count; char names[MAX_FIELDS][128]; char types[MAX_FIELDS]; } Schema;

static Schema read_schema(const char *schema) {
    Schema s = {0};
    const char *c = schema;
    while (*c && s.count < MAX_FIELDS) {
        const char *colon = strchr(c, ':');
        if (!colon) break;
        size_t n = (size_t)(colon - c) < 127 ? (size_t)(colon - c) : 127;
        memcpy(s.names[s.count], c, n);
        s.names[s.count][n] = 0;
        s.types[s.count] = colon[1];
        s.count++;
        c = colon + 2;
        if (*c == ',') c++;
    }
    return s;
}

static Value given[MAX_FIELDS];  /* the values given (for a record, or a condition) */
static int given_count;

static void give(Value v) {
    if (given_count >= MAX_FIELDS) stop("A record kept in a database can have at most 64 fields.");
    given[given_count++] = v;
}

void alkd_value_whole(int64_t v) { Value x = {'w', v}; give(x); }
void alkd_value_decimal(double v) { Value x = {'d', 0, v}; give(x); }
void alkd_value_yes_no(int v) { Value x = {'y', v != 0}; give(x); }
void alkd_value_date(int64_t v) { Value x = {'D', v}; give(x); }
void alkd_value_text(const char *v) { Value x = {'t', 0, 0, copy_text(v ? v : "")}; give(x); }

static void forget_given(void) {
    for (int i = 0; i < given_count; i++) free(given[i].text);
    given_count = 0;
}

/* Days since 1 January 1970, and back (Howard Hinnant's civil calendar). */
static void civil(int64_t days, int64_t *y, int64_t *m, int64_t *d) {
    days += 719468;
    int64_t era = (days >= 0 ? days : days - 146096) / 146097;
    int64_t doe = days - era * 146097;
    int64_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    int64_t doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    int64_t mp = (5 * doy + 2) / 153;
    *d = doy - (153 * mp + 2) / 5 + 1;
    *m = mp < 10 ? mp + 3 : mp - 9;
    *y = yoe + era * 400 + (*m <= 2);
}

static int64_t days_from(int64_t y, int64_t m, int64_t d) {
    y -= m <= 2;
    int64_t era = (y >= 0 ? y : y - 399) / 400;
    int64_t yoe = y - era * 400;
    int64_t doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1;
    int64_t doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

static void date_text(int64_t days, char out[32]) {
    int64_t y, m, d;
    civil(days, &y, &m, &d);
    snprintf(out, 32, "%04lld-%02lld-%02lld", (long long)y, (long long)m, (long long)d);
}

static int64_t date_days(const char *text) {
    long long y = 1970, m = 1, d = 1;
    sscanf(text, "%lld-%lld-%lld", &y, &m, &d);
    return days_from(y, m, d);
}

/* A value read back as text (from the store), as the field's kind. */
static Value value_from_text(char type, const char *text) {
    Value v = {type};
    switch (type) {
        case 'w': v.whole = _strtoi64(text, NULL, 10); break;
        case 'd': v.decimal = strtod(text, NULL); break;
        case 'y': v.whole = text[0] == 't' || text[0] == 'T' || text[0] == '1'; break;
        case 'D': v.whole = date_days(text); break;
        default: v.text = copy_text(text);
    }
    return v;
}

/* The rows the last select found. Text read from the local file is kept in one block, cells (a value's whole
   is then where its text starts, plus 1, and its text NULL), so a select of many rows needs no memory of its own
   for each value. */
static Value *rows;
static int64_t row_count, row_size, column_count;
static Grown cells;

static void forget_rows(void) {
    for (int64_t i = 0; i < row_count * column_count; i++) free(rows[i].text);
    free(rows);
    rows = NULL;
    row_count = row_size = 0;
    cells.length = 0;
}

static Value *new_row(int columns) {
    if (row_count == row_size) {
        row_size = row_size ? row_size * 2 : 64;
        Value *bigger = realloc(rows, (size_t)(row_size * columns) * sizeof(Value));
        if (!bigger) stop("The program ran out of memory.");
        rows = bigger;
    }
    Value *row = rows + row_count * columns;
    memset(row, 0, columns * sizeof(Value));
    row_count++;
    return row;
}

static Value *cell(int64_t row, int64_t column) {
    if (row < 1 || row > row_count || column < 1 || column > column_count)
        stop("A record from the database was asked for that isn't there.");
    return &rows[(row - 1) * column_count + (column - 1)];
}

int64_t alkd_whole(int64_t row, int64_t column) { return cell(row, column)->whole; }
double alkd_decimal(int64_t row, int64_t column) { return cell(row, column)->decimal; }
int alkd_yes_no(int64_t row, int64_t column) { return cell(row, column)->whole != 0; }
int64_t alkd_date(int64_t row, int64_t column) { return cell(row, column)->whole; }
const char *alkd_text(int64_t row, int64_t column) {
    Value *v = cell(row, column);
    if (!v->text && v->type == 't' && v->whole > 0) return cells.text + (v->whole - 1);
    return v->text ? v->text : "";
}

/* The conditions for the next select: a field, how it compares, and its value. */
typedef struct { int field; const char *op; Value value; } Where;
static Where wheres[MAX_FIELDS];
static int where_count;
static char where_fields[MAX_FIELDS][128];

void alkd_where(const char *field, const char *op) {
    static const char *const OPS[] = {"=", "<>", ">", "<", ">=", "<="};
    const char *known = NULL;
    for (int i = 0; i < 6; i++) if (strcmp(op, OPS[i]) == 0) known = OPS[i];
    if (!known || given_count != 1 || where_count >= MAX_FIELDS) stop("A condition for the database went wrong.");
    snprintf(where_fields[where_count], 128, "%s", field);
    wheres[where_count].op = known;
    wheres[where_count].value = given[0];
    where_count++;
    given_count = 0;  /* (the value is the condition's now) */
}

static void forget_wheres(void) {
    for (int i = 0; i < where_count; i++) free(wheres[i].value.text);
    where_count = 0;
}

/* --- the stores --------------------------------------------------------------------------------------------- */

/* Sealing a file's lines (see the top). header: the file's first line, or NULL for a new file (then the sealing
   code asks for a new password and gives back the header to write first). For a file that has one, the sealing
   code may give back a new header to take its place (unlocked with the recovery key: the records' key, now under
   a new password); the records themselves stay as they are. */
typedef struct {
    void (*open_key)(const char *header, char **new_header, const char *store_name);
    char *(*seal)(const char *line, size_t n);               /* one line's text (no newline), sealed: a new text */
    char *(*unseal)(const char *sealed, size_t n, size_t *length);  /* NULL if it isn't one of this password's */
} AlkdSealing;
static const AlkdSealing *sealing;
static const char SEALED_START[] = "alankar sealed records ";

void alkd_sealing(const AlkdSealing *hooks) { sealing = hooks; }

enum { NOT_OPEN, LOCAL_FILE, SQLITE, POSTGRES };
static int store = NOT_OPEN;
static wchar_t file_path[MAX_PATH * 2];
static char store_name[1200];  /* (for messages) */

static char *to_utf8(const wchar_t *wide) {
    int n = WideCharToMultiByte(CP_UTF8, 0, wide, -1, NULL, 0, NULL, NULL);
    char *out = room(n > 0 ? n : 1);
    WideCharToMultiByte(CP_UTF8, 0, wide, -1, out, n, NULL, NULL);
    return out;
}

/* SQLite (winsqlite3.dll, part of Windows 10 and later) */
typedef struct sqlite3 sqlite3;
typedef struct sqlite3_stmt sqlite3_stmt;
static struct {
    int (*open_v2)(const char *, sqlite3 **, int, const char *);
    const char *(*errmsg)(sqlite3 *);
    int (*exec)(sqlite3 *, const char *, void *, void *, char **);
    int (*prepare_v2)(sqlite3 *, const char *, int, sqlite3_stmt **, const char **);
    int (*bind_int64)(sqlite3_stmt *, int, int64_t);
    int (*bind_double)(sqlite3_stmt *, int, double);
    int (*bind_text)(sqlite3_stmt *, int, const char *, int, void (*)(void *));
    int (*step)(sqlite3_stmt *);
    int64_t (*column_int64)(sqlite3_stmt *, int);
    double (*column_double)(sqlite3_stmt *, int);
    const unsigned char *(*column_text)(sqlite3_stmt *, int);
    int (*finalize)(sqlite3_stmt *);
    int (*busy_timeout)(sqlite3 *, int);
    sqlite3 *db;
} lite;
#define SQLITE_ROW 100
#define SQLITE_DONE 101
#define SQLITE_TRANSIENT ((void (*)(void *))-1)

/* PostgreSQL (libpq.dll) */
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
    char *(*getvalue)(const PGresult *, int, int);
    void (*clear)(PGresult *);
    PGconn *db;
} pg;
#define PGRES_COMMAND_OK 1
#define PGRES_TUPLES_OK 2

#if !defined(_WIN32) && defined(ALANKAR_NO_SQLITE)
static void open_sqlite(const wchar_t *path) {
    (void)path;
    stop("To keep records in SQLite, a program built for Linux has SQLite built in, and it isn't here yet: run "
         "'alankar install records', then build the program again.");
}
#elif !defined(_WIN32)
int sqlite3_open_v2(const char *, sqlite3 **, int, const char *);
const char *sqlite3_errmsg(sqlite3 *);
int sqlite3_exec(sqlite3 *, const char *, void *, void *, char **);
int sqlite3_prepare_v2(sqlite3 *, const char *, int, sqlite3_stmt **, const char **);
int sqlite3_bind_int64(sqlite3_stmt *, int, long long);
int sqlite3_bind_double(sqlite3_stmt *, int, double);
int sqlite3_bind_text(sqlite3_stmt *, int, const char *, int, void (*)(void *));
int sqlite3_step(sqlite3_stmt *);
long long sqlite3_column_int64(sqlite3_stmt *, int);
double sqlite3_column_double(sqlite3_stmt *, int);
const unsigned char *sqlite3_column_text(sqlite3_stmt *, int);
int sqlite3_finalize(sqlite3_stmt *);
int sqlite3_busy_timeout(sqlite3 *, int);

static void open_sqlite(const wchar_t *path) {
    lite.open_v2 = sqlite3_open_v2;
    lite.errmsg = sqlite3_errmsg;
    lite.exec = sqlite3_exec;
    lite.prepare_v2 = sqlite3_prepare_v2;
    lite.bind_int64 = (int (*)(sqlite3_stmt *, int, int64_t))sqlite3_bind_int64;
    lite.bind_double = sqlite3_bind_double;
    lite.bind_text = sqlite3_bind_text;
    lite.step = sqlite3_step;
    lite.column_int64 = (int64_t (*)(sqlite3_stmt *, int))sqlite3_column_int64;
    lite.column_double = sqlite3_column_double;
    lite.column_text = sqlite3_column_text;
    lite.finalize = sqlite3_finalize;
    lite.busy_timeout = sqlite3_busy_timeout;
    char *utf8 = to_utf8(path);
    if (lite.open_v2(utf8, &lite.db, 0x02 | 0x04, NULL) != 0)  /* (read and write; made if it isn't there) */
        stopf("I couldn't open the SQLite database '%s': %s.", utf8, lite.db ? lite.errmsg(lite.db) : "no memory");
    lite.busy_timeout(lite.db, 5000);  /* (another program writing: wait for it, up to 5 seconds) */
    free(utf8);
}
#endif
#ifndef _WIN32
/* PostgreSQL, on Linux: libpq needs glibc, which this program (one static file, with musl) can't load, so it is
   used through alankar-postgres, a helper beside the program, over a socket (postgres_helper.c says how). These
   stand in for libpq's functions, so the code that keeps records is the same as on Windows. */
struct pg_conn { int status; char error[2048]; };
struct pg_result { int status, rows, columns; char *error; char **values; };
static struct pg_conn connection;
static int helper = -1;

static void helper_gone(void) {
    stop("alankar-postgres (beside the program), through which it keeps its records in PostgreSQL, stopped "
         "unexpectedly, so the records can't be kept.");
}

static void send_bytes(const void *data, size_t n) {
    const char *p = (const char *)data;
    while (n) {
        ssize_t sent = send(helper, p, n, MSG_NOSIGNAL);
        if (sent < 0 && errno == EINTR) continue;
        if (sent <= 0) helper_gone();
        p += sent;
        n -= (size_t)sent;
    }
}

static void receive_bytes(void *data, size_t n) {
    char *p = (char *)data;
    while (n) {
        ssize_t got = recv(helper, p, n, 0);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) helper_gone();
        p += got;
        n -= (size_t)got;
    }
}

static void send_int(int32_t v) { send_bytes(&v, 4); }
static int32_t receive_int(void) { int32_t v; receive_bytes(&v, 4); return v; }

static void send_text(const char *text) {
    if (!text) { send_int(-1); return; }
    int32_t n = (int32_t)strlen(text);
    send_int(n);
    send_bytes(text, (size_t)n);
}

static char *receive_text(void) {  /* (NULL for none) */
    int32_t n = receive_int();
    if (n < 0) return NULL;
    char *text = (char *)malloc((size_t)n + 1);
    if (!text) stop("There isn't enough memory to keep the records.");
    receive_bytes(text, (size_t)n);
    text[n] = 0;
    return text;
}

static void start_helper(void) {
    char exe[MAX_PATH], helper_path[MAX_PATH + 32];
    ssize_t got = readlink("/proc/self/exe", exe, sizeof exe - 1);
    exe[got > 0 ? got : 0] = 0;
    char *slash = strrchr(exe, '/');
    if (slash) *slash = 0;
    snprintf(helper_path, sizeof helper_path, "%s/alankar-postgres", slash ? exe : ".");
    if (access(helper_path, X_OK) != 0)
        stopf("To keep records in PostgreSQL, a program built for Linux uses alankar-postgres, which 'alankar build' "
              "puts beside it, and it isn't in %s: copy it there from the folder the program was built in. (It "
              "loads PostgreSQL's libpq, which needs Linux's own C library; the program itself is one file that runs "
              "on any Linux, so it can't.)", slash ? exe : ".");
    int ends[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, ends) != 0)
        stopf("I couldn't start alankar-postgres, to keep records in PostgreSQL (%s).", strerror(errno));
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, ends[1], 0);
    posix_spawn_file_actions_adddup2(&actions, ends[1], 1);
    char *arguments[] = {helper_path, NULL};
    pid_t child;
    int failed = posix_spawn(&child, helper_path, &actions, NULL, arguments, environ);
    posix_spawn_file_actions_destroy(&actions);
    close(ends[1]);
    if (failed) stopf("I couldn't start %s, to keep records in PostgreSQL (%s).", helper_path, strerror(failed));
    helper = ends[0];
}

static PGconn *helper_connectdb(const char *address) {
    if (helper < 0) start_helper();
    send_bytes("C", 1);
    send_text(address);
    connection.status = receive_int();
    char *said = receive_text();
    snprintf(connection.error, sizeof connection.error, "%s", said ? said : "");
    free(said);
    if (connection.status == -2) stop(connection.error);  /* (libpq isn't there: what to install) */
    return &connection;
}

static int helper_status(const PGconn *db) { return db->status; }
static char *helper_error_message(const PGconn *db) { return (char *)db->error; }

static PGresult *helper_result(void) {
    int status = receive_int();
    char *error = receive_text();
    int rows = receive_int(), columns = receive_int();
    if (status == -1) {  /* no result: the connection's error says why */
        snprintf(connection.error, sizeof connection.error, "%s", error ? error : "");
        free(error);
        return NULL;
    }
    PGresult *result = (PGresult *)calloc(1, sizeof *result);
    char **values = (char **)calloc((size_t)rows * (size_t)columns + 1, sizeof *values);
    if (!result || !values) stop("There isn't enough memory to keep the records.");
    result->status = status;
    result->error = error;
    result->rows = rows;
    result->columns = columns;
    result->values = values;
    for (int i = 0; i < rows * columns; i++) values[i] = receive_text();
    return result;
}

static PGresult *helper_exec(PGconn *db, const char *query) {
    (void)db;
    send_bytes("Q", 1);
    send_text(query);
    return helper_result();
}

static PGresult *helper_exec_params(PGconn *db, const char *query, int count, const unsigned int *types,
                                    const char *const *values, const int *lengths, const int *formats, int format) {
    (void)db; (void)lengths; (void)formats; (void)format;  /* (always text, as database_bridge.c gives them) */
    send_bytes("E", 1);
    send_text(query);
    send_int(count);
    for (int i = 0; i < count; i++) send_int(types ? (int32_t)types[i] : 0);
    for (int i = 0; i < count; i++) send_text(values[i]);
    return helper_result();
}

static int helper_result_status(const PGresult *result) { return result->status; }
static char *helper_result_error(const PGresult *result) { return result->error ? result->error : (char *)""; }
static int helper_ntuples(const PGresult *result) { return result->rows; }

static char *helper_getvalue(const PGresult *result, int row, int column) {
    if (row < 0 || row >= result->rows || column < 0 || column >= result->columns) return (char *)"";
    char *value = result->values[row * result->columns + column];
    return value ? value : (char *)"";  /* (libpq gives "" for a value that is NULL) */
}

static void helper_clear(PGresult *result) {
    if (!result) return;
    for (int i = 0; i < result->rows * result->columns; i++) free(result->values[i]);
    free(result->values);
    free(result->error);
    free(result);
}

static void open_postgres(const char *address) {
    pg.connectdb = helper_connectdb;
    pg.status = helper_status;
    pg.error_message = helper_error_message;
    pg.exec = helper_exec;
    pg.exec_params = helper_exec_params;
    pg.result_status = helper_result_status;
    pg.result_error = helper_result_error;
    pg.ntuples = helper_ntuples;
    pg.getvalue = helper_getvalue;
    pg.clear = helper_clear;
    pg.db = pg.connectdb(address);
    if (!pg.db || pg.status(pg.db) != 0) {
        char said[1024];
        snprintf(said, sizeof said, "%s", pg.db ? pg.error_message(pg.db) : "no memory");
        for (size_t n = strlen(said); n && (said[n - 1] == '\n' || said[n - 1] == '\r'); n--) said[n - 1] = 0;
        stopf("I couldn't connect to the PostgreSQL database (ALANKAR_DATABASE): %s", said);
    }
    PGresult *quiet = pg.exec(pg.db, "SET client_min_messages TO warning");  /* ('already exists' notices) */
    pg.clear(quiet);
}
#else
static FARPROC needed(HMODULE library, const char *name, const char *what) {
    FARPROC found = GetProcAddress(library, name);
    if (!found) stopf("%s is missing %s, which keeping records needs.", what, name);
    return found;
}

static void open_sqlite(const wchar_t *path) {
    HMODULE library = LoadLibraryW(L"winsqlite3.dll");
    if (!library) stop("SQLite isn't on this computer (winsqlite3.dll, part of Windows 10 and later).");
    const char *what = "SQLite (winsqlite3.dll)";
    *(FARPROC *)&lite.open_v2 = needed(library, "sqlite3_open_v2", what);
    *(FARPROC *)&lite.errmsg = needed(library, "sqlite3_errmsg", what);
    *(FARPROC *)&lite.exec = needed(library, "sqlite3_exec", what);
    *(FARPROC *)&lite.prepare_v2 = needed(library, "sqlite3_prepare_v2", what);
    *(FARPROC *)&lite.bind_int64 = needed(library, "sqlite3_bind_int64", what);
    *(FARPROC *)&lite.bind_double = needed(library, "sqlite3_bind_double", what);
    *(FARPROC *)&lite.bind_text = needed(library, "sqlite3_bind_text", what);
    *(FARPROC *)&lite.step = needed(library, "sqlite3_step", what);
    *(FARPROC *)&lite.column_int64 = needed(library, "sqlite3_column_int64", what);
    *(FARPROC *)&lite.column_double = needed(library, "sqlite3_column_double", what);
    *(FARPROC *)&lite.column_text = needed(library, "sqlite3_column_text", what);
    *(FARPROC *)&lite.finalize = needed(library, "sqlite3_finalize", what);
    *(FARPROC *)&lite.busy_timeout = needed(library, "sqlite3_busy_timeout", what);
    char *utf8 = to_utf8(path);
    if (lite.open_v2(utf8, &lite.db, 0x02 | 0x04, NULL) != 0)  /* (read and write; made if it isn't there) */
        stopf("I couldn't open the SQLite database '%s': %s.", utf8, lite.db ? lite.errmsg(lite.db) : "no memory");
    lite.busy_timeout(lite.db, 5000);  /* (another program writing: wait for it, up to 5 seconds) */
    free(utf8);
}

static HMODULE find_libpq(void) {
    wchar_t path[MAX_PATH * 2];
    DWORD n = GetEnvironmentVariableW(L"ALANKAR_LIBPQ", path, MAX_PATH * 2);
    if (n > 0 && n < MAX_PATH * 2) {
        HMODULE found = LoadLibraryExW(path, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
        if (found) return found;
    }
    HMODULE found = LoadLibraryW(L"libpq.dll");  /* (on the PATH) */
    if (found) return found;
    n = GetEnvironmentVariableW(L"USERPROFILE", path, MAX_PATH);
    if (n > 0 && n < MAX_PATH) {
        wcscat(path, L"\\.alankar\\cache\\postgresql\\pgsql\\bin\\libpq.dll");
        found = LoadLibraryExW(path, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
        if (found) return found;
    }
    WIN32_FIND_DATAW each;  /* a PostgreSQL install: C:\Program Files\PostgreSQL\<version>\bin */
    HANDLE search = FindFirstFileW(L"C:\\Program Files\\PostgreSQL\\*", &each);
    if (search != INVALID_HANDLE_VALUE) {
        do {
            if (each.cFileName[0] == L'.') continue;
            swprintf(path, MAX_PATH * 2, L"C:\\Program Files\\PostgreSQL\\%ls\\bin\\libpq.dll", each.cFileName);
            found = LoadLibraryExW(path, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
        } while (!found && FindNextFileW(search, &each));
        FindClose(search);
    }
    return found;
}

static void open_postgres(const char *address) {
    HMODULE library = find_libpq();
    if (!library)
        stop("To keep records in PostgreSQL, the program needs PostgreSQL's libpq.dll: install PostgreSQL (or its "
             "command line tools), put its bin folder on the PATH, or set ALANKAR_LIBPQ to libpq.dll's path.");
    const char *what = "PostgreSQL's libpq.dll";
    *(FARPROC *)&pg.connectdb = needed(library, "PQconnectdb", what);
    *(FARPROC *)&pg.status = needed(library, "PQstatus", what);
    *(FARPROC *)&pg.error_message = needed(library, "PQerrorMessage", what);
    *(FARPROC *)&pg.exec = needed(library, "PQexec", what);
    *(FARPROC *)&pg.exec_params = needed(library, "PQexecParams", what);
    *(FARPROC *)&pg.result_status = needed(library, "PQresultStatus", what);
    *(FARPROC *)&pg.result_error = needed(library, "PQresultErrorMessage", what);
    *(FARPROC *)&pg.ntuples = needed(library, "PQntuples", what);
    *(FARPROC *)&pg.getvalue = needed(library, "PQgetvalue", what);
    *(FARPROC *)&pg.clear = needed(library, "PQclear", what);
    pg.db = pg.connectdb(address);
    if (!pg.db || pg.status(pg.db) != 0) {
        char said[1024];
        snprintf(said, sizeof said, "%s", pg.db ? pg.error_message(pg.db) : "no memory");
        for (size_t n = strlen(said); n && (said[n - 1] == '\n' || said[n - 1] == '\r'); n--) said[n - 1] = 0;
        stopf("I couldn't connect to the PostgreSQL database (ALANKAR_DATABASE): %s", said);
    }
    PGresult *quiet = pg.exec(pg.db, "SET client_min_messages TO warning");  /* ('already exists' notices) */
    pg.clear(quiet);
}
#endif

/* Open the store ALANKAR_DATABASE names (the first time records are kept or asked for). */
static void open_store(void) {
    if (store != NOT_OPEN) return;
    wchar_t chosen[2048];
#ifdef _WIN32
    DWORD n = GetEnvironmentVariableW(L"ALANKAR_DATABASE", chosen, 2048);
#else
    const char *setting = getenv("ALANKAR_DATABASE");
    int n = setting && *setting ? MultiByteToWideChar(CP_UTF8, 0, setting, -1, chosen, 2048) - 1 : 0;
    if (n < 0) n = 2048;  /* (too long) */
#endif
    if (n == 0 || n >= 2048) {  /* beside the program: shop.exe keeps its records in shop.data (shop: shop.data) */
#ifdef _WIN32
        GetModuleFileNameW(NULL, file_path, MAX_PATH * 2);
        wchar_t *dot = wcsrchr(file_path, L'.'), *slash = wcsrchr(file_path, L'\\');
#else
        char exe[MAX_PATH];
        ssize_t got = readlink("/proc/self/exe", exe, sizeof exe - 1);
        exe[got > 0 ? got : 0] = 0;
        MultiByteToWideChar(CP_UTF8, 0, exe, -1, file_path, MAX_PATH * 2);
        wchar_t *dot = wcsrchr(file_path, L'.'), *slash = wcsrchr(file_path, L'/');
#endif
        if (dot && (!slash || dot > slash)) *dot = 0;
        wcscat(file_path, L".data");
        store = LOCAL_FILE;
    } else if (wcsncmp(chosen, L"file:", 5) == 0) {
        wcsncpy(file_path, chosen + 5, MAX_PATH * 2 - 1);
        store = LOCAL_FILE;
    } else if (wcsncmp(chosen, L"sqlite:", 7) == 0) {
        open_sqlite(chosen + 7);
        store = SQLITE;
    } else if (wcsncmp(chosen, L"postgresql://", 13) == 0 || wcsncmp(chosen, L"postgres://", 11) == 0) {
        char *address = to_utf8(chosen);
        open_postgres(address);
        free(address);
        store = POSTGRES;
    } else {
        char *shown = to_utf8(chosen);
        stopf("ALANKAR_DATABASE is '%s', which isn't a database I know. Use file:PATH (a local file), sqlite:PATH "
              "(an SQLite database) or postgresql://user:password@host/name (PostgreSQL), or leave it out to keep "
              "records in a file beside the program.", shown);
    }
    if (store == LOCAL_FILE) {
        char *shown = to_utf8(file_path);
        snprintf(store_name, sizeof store_name, "the file %s", shown);
        free(shown);
    } else if (sealing) {
        stop("This program keeps its records encrypted, and encrypted records are kept in a file: leave "
             "ALANKAR_DATABASE out (or give file:PATH), not an SQLite or PostgreSQL database.");
    }
}

/* --- SQL (SQLite and PostgreSQL) ---------------------------------------------------------------------------- */

static void sql_fail(const char *doing, const char *said) {
    char clean[1024];
    snprintf(clean, sizeof clean, "%s", said ? said : "");
    for (size_t n = strlen(clean); n && (clean[n - 1] == '\n' || clean[n - 1] == '\r'); n--) clean[n - 1] = 0;
    stopf("The database couldn't %s: %s", doing, clean);
}

/* A query with its values bound, one parameter each ($1, $2, ... for PostgreSQL; ? for SQLite). Rows found are
   read into `rows` as the schema's kinds, if `schema` is given. */
static void run(const char *query, const Value *values, int count, const Schema *schema, const char *doing) {
    if (store == SQLITE) {
        sqlite3_stmt *statement = NULL;
        if (lite.prepare_v2(lite.db, query, -1, &statement, NULL) != 0) sql_fail(doing, lite.errmsg(lite.db));
        for (int i = 0; i < count; i++) {
            const Value *v = &values[i];
            char date[32];
            switch (v->type) {
                case 'd': lite.bind_double(statement, i + 1, v->decimal); break;
                case 't': lite.bind_text(statement, i + 1, v->text, -1, SQLITE_TRANSIENT); break;
                case 'D': date_text(v->whole, date); lite.bind_text(statement, i + 1, date, -1, SQLITE_TRANSIENT); break;
                default: lite.bind_int64(statement, i + 1, v->whole);
            }
        }
        int stepped;
        while ((stepped = lite.step(statement)) == SQLITE_ROW) {
            if (!schema) continue;
            Value *row = new_row(schema->count);
            for (int c = 0; c < schema->count; c++) {
                switch (schema->types[c]) {
                    case 'd': row[c].type = 'd'; row[c].decimal = lite.column_double(statement, c); break;
                    case 't': case 'D': {
                        const unsigned char *text = lite.column_text(statement, c);
                        row[c] = value_from_text(schema->types[c], text ? (const char *)text : "");
                        break;
                    }
                    default: row[c].type = schema->types[c]; row[c].whole = lite.column_int64(statement, c);
                }
            }
        }
        if (stepped != SQLITE_DONE) {
            char said[1024];
            snprintf(said, sizeof said, "%s", lite.errmsg(lite.db));
            lite.finalize(statement);
            sql_fail(doing, said);
        }
        lite.finalize(statement);
        return;
    }
    /* PostgreSQL: each value as text, with its type given (bigint, double precision, text, boolean, date) */
    unsigned int types[MAX_FIELDS * 4];
    const char *texts[MAX_FIELDS * 4];
    char *made[MAX_FIELDS * 4];
    for (int i = 0; i < count; i++) {
        const Value *v = &values[i];
        made[i] = room(64);
        switch (v->type) {
            case 'w': types[i] = 20; snprintf(made[i], 64, "%lld", (long long)v->whole); break;
            case 'd': types[i] = 701; snprintf(made[i], 64, "%.17g", v->decimal); break;
            case 'y': types[i] = 16; snprintf(made[i], 64, "%s", v->whole ? "true" : "false"); break;
            case 'D': types[i] = 1082; date_text(v->whole, made[i]); break;
            default: types[i] = 25;
        }
        texts[i] = v->type == 't' ? v->text : made[i];
    }
    PGresult *result = pg.exec_params(pg.db, query, count, types, texts, NULL, NULL, 0);
    for (int i = 0; i < count; i++) free(made[i]);
    int status = result ? pg.result_status(result) : -1;
    if (status != PGRES_COMMAND_OK && status != PGRES_TUPLES_OK) {
        char said[1024];
        snprintf(said, sizeof said, "%s", result ? pg.result_error(result) : pg.error_message(pg.db));
        if (result) pg.clear(result);
        sql_fail(doing, said);
    }
    if (schema && status == PGRES_TUPLES_OK) {
        int found = pg.ntuples(result);
        for (int r = 0; r < found; r++) {
            Value *row = new_row(schema->count);
            for (int c = 0; c < schema->count; c++) row[c] = value_from_text(schema->types[c], pg.getvalue(result, r, c));
        }
    }
    pg.clear(result);
}

static void sql_plain(const char *query, const char *doing) { run(query, NULL, 0, NULL, doing); }

/* Make the kind's table, if it isn't there yet (once for each kind, while the program runs). */
static char made_tables[256][128];
static int made_count;

static void make_table(const char *kind, const Schema *schema) {
    for (int i = 0; i < made_count; i++) if (strcmp(made_tables[i], kind) == 0) return;
    Grown q = {0};
    grows(&q, "CREATE TABLE IF NOT EXISTS ");
    grow_name(&q, kind);
    grows(&q, store == POSTGRES ? " (\"alankar_order\" BIGSERIAL PRIMARY KEY"
                                : " (\"alankar_order\" INTEGER PRIMARY KEY");
    for (int c = 0; c < schema->count; c++) {
        grows(&q, ", ");
        grow_name(&q, schema->names[c]);
        switch (schema->types[c]) {
            case 'w': grows(&q, " BIGINT NOT NULL"); break;
            case 'd': grows(&q, store == POSTGRES ? " DOUBLE PRECISION NOT NULL" : " REAL NOT NULL"); break;
            case 'y': grows(&q, store == POSTGRES ? " BOOLEAN NOT NULL" : " INTEGER NOT NULL"); break;
            case 'D': grows(&q, store == POSTGRES ? " DATE NOT NULL" : " TEXT NOT NULL"); break;
            default: grows(&q, " TEXT NOT NULL");
        }
    }
    grows(&q, ")");
    char doing[256];
    snprintf(doing, sizeof doing, "make a table for %s records", kind);
    sql_plain(q.text, doing);
    free(q.text);
    if (made_count < 256) snprintf(made_tables[made_count++], 128, "%s", kind);
}

/* INSERT INTO "student" ("name", "marks") VALUES ($1, $2) */
static void sql_insert(const char *kind, const Schema *schema, const Value *values) {
    Grown q = {0};
    grows(&q, "INSERT INTO ");
    grow_name(&q, kind);
    grows(&q, " (");
    for (int c = 0; c < schema->count; c++) {
        if (c) grows(&q, ", ");
        grow_name(&q, schema->names[c]);
    }
    grows(&q, ") VALUES (");
    for (int c = 0; c < schema->count; c++) {
        if (c) grows(&q, ", ");
        if (store == POSTGRES) growf(&q, "$%d", c + 1); else grows(&q, "?");
    }
    grows(&q, ")");
    char doing[256];
    snprintf(doing, sizeof doing, "keep a %s", kind);
    run(q.text, values, schema->count, NULL, doing);
    free(q.text);
}

/* --- the local file ----------------------------------------------------------------------------------------- */

static FILE *open_file(const wchar_t *path, const wchar_t *mode) { return _wfopen(path, mode); }

static char *read_raw_file(size_t *length) {
    FILE *f = open_file(file_path, L"rb");
    *length = 0;
    if (!f) return NULL;  /* (nothing kept yet) */
    Grown all = {0};
    char part[65536];
    size_t n;
    while ((n = fread(part, 1, sizeof part, f)) > 0) grow(&all, part, n);
    fclose(f);
    *length = all.length;
    return all.text;
}

static int key_open;  /* (the password has been given, and the key made) */

/* text (length n) into the file, all at once: a new file that then takes the old one's place */
static int write_whole_file(const char *text, size_t n) {
    wchar_t fresh[MAX_PATH * 2 + 8];
    swprintf(fresh, MAX_PATH * 2 + 8, L"%ls.new", file_path);
    FILE *f = open_file(fresh, L"wb");
    if (!f) return 0;
    int written = fwrite(text, 1, n, f) == n;
    if (fclose(f) != 0 || !written) return 0;
#ifdef _WIN32
    return MoveFileExW(fresh, file_path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0;
#else
    char *from = to_utf8(fresh), *to = to_utf8(file_path);
    int done = rename(from, to) == 0;
    free(from);
    free(to);
    return done;
#endif
}

/* A sealed file (raw, whole, as kept): its key opened from the password (or the recovery key: then its header is
   written again, under the new password). */
static void open_existing_key(const char *raw, size_t length) {
    if (key_open) return;
    const char *end = memchr(raw, '\n', length);
    size_t header_length = end ? (size_t)(end - raw) : length;
    char *header = (char *)malloc(header_length + 1);
    if (!header) stop("The program ran out of memory.");
    memcpy(header, raw, header_length);
    header[header_length] = 0;
    if (header_length && header[header_length - 1] == '\r') header[header_length - 1] = 0;
    char *replaced = NULL;
    sealing->open_key(header, &replaced, store_name);
    key_open = 1;
    free(header);
    if (replaced) {
        Grown again = {0};
        grows(&again, replaced);
        grow(&again, "\n", 1);
        if (end) grow(&again, end + 1, length - header_length - 1);
        if (!write_whole_file(again.text, again.length))
            stopf("I couldn't keep the new password for the records in %s.", store_name);
        free(again.text), free(replaced);
    }
}

/* A sealed file's lines, opened: the records as plain lines. NULL (and length 0) if nothing is kept yet. */
static char *read_whole_file(size_t *length) {
    char *raw = read_raw_file(length);
    if (!sealing || !raw || *length == 0) return raw;
    if (strncmp(raw, SEALED_START, sizeof SEALED_START - 1) != 0) {
        free(raw);
        stopf("The records in %s aren't encrypted, but this program keeps its records encrypted. Keep them in "
              "another file (ALANKAR_DATABASE=file:PATH), or move this one away.", store_name);
    }
    open_existing_key(raw, *length);
    char *end = strchr(raw, '\n');
    if (end) *end = 0;
    Grown plain = {0};
    grow(&plain, "", 0);
    for (char *line = end ? end + 1 : raw + *length; *line;) {
        char *next = strchr(line, '\n');
        size_t n = next ? (size_t)(next - line) : strlen(line);
        if (n && line[n - 1] == '\r') n--;
        if (n) {
            size_t opened_length;
            char *opened = sealing->unseal(line, n, &opened_length);
            if (!opened) {
                free(raw);
                stopf("A record in %s couldn't be opened: it has been changed, or was sealed with another "
                      "password.", store_name);
            }
            grow(&plain, opened, opened_length);
            grow(&plain, "\n", 1);
            free(opened);
        }
        line = next ? next + 1 : line + n;
    }
    free(raw);
    *length = plain.length;
    return plain.text;
}

/* Plain lines, as the file keeps them: sealed one by one if the records are encrypted. header: for a new file,
   the header to write first (or NULL). */
static void sealed_lines(Grown *out, const char *text, size_t length) {
    for (size_t at = 0; at < length;) {
        const char *line = text + at, *next = memchr(line, '\n', length - at);
        size_t n = next ? (size_t)(next - line) : length - at;
        if (n) {
            char *sealed = sealing->seal(line, n);
            grows(out, sealed);
            grow(out, "\n", 1);
            free(sealed);
        }
        at += n + 1;
    }
}

/* For a sealed file: its header line, making the key first (a new password, for a new file). */
static void sealed_header(Grown *out, int file_is_new) {
    if (file_is_new) {
        char *header = NULL;
        sealing->open_key(NULL, &header, store_name);
        key_open = 1;
        grows(out, header);
        grow(out, "\n", 1);
        free(header);
        return;
    }
    size_t length;
    char *raw = read_raw_file(&length);
    if (!raw || strncmp(raw, SEALED_START, sizeof SEALED_START - 1) != 0) {
        free(raw);
        stopf("The records in %s aren't encrypted, but this program keeps its records encrypted.", store_name);
    }
    if (!key_open) {  /* (its header may be written again: read it after) */
        open_existing_key(raw, length);
        free(raw);
        raw = read_raw_file(&length);
    }
    char *end = strchr(raw, '\n');
    if (end) *end = 0;
    grows(out, raw);
    grow(out, "\n", 1);
    free(raw);
}

static void json_text(Grown *g, const char *text) {
    grows(g, "\"");
    for (const unsigned char *c = (const unsigned char *)text; *c; c++) {
        switch (*c) {
            case '"': grows(g, "\\\""); break;
            case '\\': grows(g, "\\\\"); break;
            case '\n': grows(g, "\\n"); break;
            case '\r': grows(g, "\\r"); break;
            case '\t': grows(g, "\\t"); break;
            default:
                if (*c < 0x20) growf(g, "\\u%04x", *c); else grow(g, (const char *)c, 1);
        }
    }
    grows(g, "\"");
}

/* One line of the file: student {"name":"Asha","marks":88} */
static void file_line(Grown *g, const char *kind, const Schema *schema, const Value *values) {
    grows(g, kind);
    grows(g, " {");
    for (int c = 0; c < schema->count; c++) {
        if (c) grows(g, ",");
        json_text(g, schema->names[c]);
        grows(g, ":");
        const Value *v = &values[c];
        char date[32];
        switch (v->type) {
            case 'w': growf(g, "%lld", (long long)v->whole); break;
            case 'd': growf(g, "%.17g", v->decimal); break;
            case 'y': grows(g, v->whole ? "true" : "false"); break;
            case 'D': date_text(v->whole, date); json_text(g, date); break;
            default: json_text(g, v->text ? v->text : "");
        }
    }
    grows(g, "}\n");
}

static void file_append(const Grown *plain) {
    Grown written = {0};
    const Grown *lines = plain;
    if (sealing) {
        size_t had;
        char *raw = read_raw_file(&had);
        int is_new = !raw || had == 0;
        free(raw);
        if (is_new) sealed_header(&written, 1);
        else if (!key_open) {
            Grown ignored = {0};
            sealed_header(&ignored, 0);  /* (checks the file is sealed, and opens the key) */
            free(ignored.text);
        }
        sealed_lines(&written, plain->text, plain->length);
        lines = &written;
    }
    FILE *f = open_file(file_path, L"ab");
    if (!f || fwrite(lines->text, 1, lines->length, f) != lines->length || fflush(f) != 0) {
        if (f) fclose(f);
        stopf("I couldn't keep the record in %s.", store_name);
    }
    fclose(f);
    free(written.text);
}

/* A JSON string (at the quote), as UTF-8 text. Most have no escapes: they are copied as they are. */
static char *json_string(const char **at) {
    const char *start = *at + 1, *c = start;
    while (*c && *c != '"' && *c != '\\') c++;
    if (*c != '\\') {
        size_t n = (size_t)(c - start);
        char *made = malloc(n + 1);
        if (!made) stop("The program ran out of memory.");
        memcpy(made, start, n);
        made[n] = 0;
        *at = *c ? c + 1 : c;
        return made;
    }
    c = start;
    Grown out = {0};
    grow(&out, "", 0);
    while (*c && *c != '"') {
        if (*c != '\\') { grow(&out, c++, 1); continue; }
        c++;
        char one = 0;
        switch (*c) {
            case 'n': one = '\n'; break; case 'r': one = '\r'; break; case 't': one = '\t'; break;
            case 'b': one = '\b'; break; case 'f': one = '\f'; break;
            case 'u': {
                unsigned code = 0;
                sscanf(c + 1, "%4x", &code);
                c += 4;
                if (code >= 0xD800 && code < 0xDC00 && c[1] == '\\' && c[2] == 'u') {
                    unsigned low = 0;
                    sscanf(c + 3, "%4x", &low);
                    code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                    c += 6;
                }
                char utf8[4];
                int n;
                if (code < 0x80) utf8[0] = (char)code, n = 1;
                else if (code < 0x800) utf8[0] = (char)(0xC0 | code >> 6), utf8[1] = (char)(0x80 | (code & 63)), n = 2;
                else if (code < 0x10000)
                    utf8[0] = (char)(0xE0 | code >> 12), utf8[1] = (char)(0x80 | (code >> 6 & 63)),
                    utf8[2] = (char)(0x80 | (code & 63)), n = 3;
                else
                    utf8[0] = (char)(0xF0 | code >> 18), utf8[1] = (char)(0x80 | (code >> 12 & 63)),
                    utf8[2] = (char)(0x80 | (code >> 6 & 63)), utf8[3] = (char)(0x80 | (code & 63)), n = 4;
                grow(&out, utf8, n);
                c++;
                continue;
            }
            default: one = *c;
        }
        grow(&out, &one, 1);
        c++;
    }
    *at = *c ? c + 1 : c;
    return out.text;
}

/* A line's record, as the schema's fields (a field the line doesn't have is 0, no or empty). */
static void file_row(const char *object, const Schema *schema) {
    Value *row = new_row(schema->count);
    for (int c = 0; c < schema->count; c++) row[c].type = schema->types[c];  /* (text: "", see alkd_text) */
    const char *c = strchr(object, '{');
    if (!c) return;
    c++;
    for (;;) {
        while (*c == ' ' || *c == ',') c++;
        if (*c != '"') return;
        int field = -1;
        const char *name_end = c + 1;
        while (*name_end && *name_end != '"' && *name_end != '\\') name_end++;
        if (*name_end == '"') {  /* (a name without escapes: compared where it is) */
            size_t n = (size_t)(name_end - c - 1);
            for (int f = 0; f < schema->count; f++)
                if (strncmp(schema->names[f], c + 1, n) == 0 && schema->names[f][n] == 0) field = f;
            c = name_end + 1;
        } else {
            char *name = json_string(&c);
            for (int f = 0; f < schema->count; f++) if (strcmp(schema->names[f], name) == 0) field = f;
            free(name);
        }
        while (*c == ' ' || *c == ':') c++;
        if (*c == '"' && field >= 0 && schema->types[field] == 't') {  /* (text without escapes: straight to cells) */
            const char *end = c + 1;
            while (*end && *end != '"' && *end != '\\') end++;
            if (*end == '"') {
                free(row[field].text);
                row[field] = (Value){'t'};
                row[field].whole = (int64_t)cells.length + 1;
                grow(&cells, c + 1, (size_t)(end - c - 1));
                cells.length++;  /* (past the 0 grow ends it with) */
                c = end + 1;
                continue;
            }
        }
        char *text = NULL, small[64];
        if (*c == '"') {
            text = json_string(&c);
        } else {
            const char *start = c;
            while (*c && *c != ',' && *c != '}') c++;
            size_t n = (size_t)(c - start);
            text = n < sizeof small ? small : room(n + 1);
            memcpy(text, start, n);
            text[n] = 0;
        }
        if (field >= 0) {
            free(row[field].text);
            if (schema->types[field] == 't') {  /* (kept in cells: see forget_rows) */
                row[field] = (Value){'t'};
                row[field].whole = (int64_t)cells.length + 1;
                grow(&cells, text, strlen(text) + 1);
            } else {
                row[field] = value_from_text(schema->types[field], text);
            }
        }
        if (text != small) free(text);
    }
}

/* --- what the program calls --------------------------------------------------------------------------------- */

void alkd_begin(StopFunction stop_function) { program_stop = stop_function; }

static Schema checked_schema(const char *kind, const char *schema_text, int values) {
    open_store();
    Schema schema = read_schema(schema_text);
    if (values >= 0 && values != schema.count) {
        forget_given();
        stopf("A %s to keep needs %d values, not %d.", kind, schema.count, values);
    }
    if (store == SQLITE || store == POSTGRES) make_table(kind, &schema);
    return schema;
}

void alkd_insert(const char *kind, const char *schema_text) {
    Schema schema = checked_schema(kind, schema_text, given_count);
    if (store == LOCAL_FILE) {
        Grown line = {0};
        file_line(&line, kind, &schema, given);
        file_append(&line);
        free(line.text);
    } else {
        sql_insert(kind, &schema, given);
    }
    forget_given();
}

int64_t alkd_select(const char *kind, const char *schema_text) {
    Schema schema = checked_schema(kind, schema_text, -1);
    forget_rows();
    column_count = schema.count;
    if (store == LOCAL_FILE) {  /* (every line of this kind: the program checks the conditions itself) */
        size_t length;
        char *all = read_whole_file(&length);
        size_t kind_length = strlen(kind);
        for (char *line = all; line && *line;) {
            char *end = strchr(line, '\n');
            if (end) *end = 0;
            if (strncmp(line, kind, kind_length) == 0 && line[kind_length] == ' ') file_row(line + kind_length, &schema);
            line = end ? end + 1 : line + strlen(line);
        }
        free(all);
    } else {  /* SELECT "name", "marks" FROM "student" WHERE "marks" > $1 ORDER BY "alankar_order" */
        Grown q = {0};
        grows(&q, "SELECT ");
        for (int c = 0; c < schema.count; c++) {
            if (c) grows(&q, ", ");
            grow_name(&q, schema.names[c]);
        }
        grows(&q, " FROM ");
        grow_name(&q, kind);
        Value values[MAX_FIELDS];
        for (int w = 0; w < where_count; w++) {
            int field = -1;
            for (int f = 0; f < schema.count; f++) if (strcmp(schema.names[f], where_fields[w]) == 0) field = f;
            if (field < 0) stop("A condition for the database names a field the records don't have.");
            grows(&q, w ? " AND " : " WHERE ");
            grow_name(&q, schema.names[field]);
            growf(&q, " %s ", wheres[w].op);
            if (store == POSTGRES) growf(&q, "$%d", w + 1); else grows(&q, "?");
            values[w] = wheres[w].value;
            if (schema.types[field] == 'd' && values[w].type == 'w')  /* (a whole number, compared with decimals) */
                values[w].type = 'd', values[w].decimal = (double)values[w].whole;
        }
        grows(&q, " ORDER BY \"alankar_order\"");
        char doing[256];
        snprintf(doing, sizeof doing, "find the %s records", kind);
        run(q.text, values, where_count, &schema, doing);
        free(q.text);
    }
    forget_wheres();
    return row_count;
}

/* forget ...: the records of a kind kept from now on, in place of all of them. */
static Grown replacing;
static Schema replacing_schema;
static char replacing_kind[128];
static int replacing_rows;

void alkd_replace_begin(const char *kind, const char *schema_text) {
    replacing_schema = checked_schema(kind, schema_text, -1);
    snprintf(replacing_kind, sizeof replacing_kind, "%s", kind);
    replacing.length = 0;
    replacing_rows = 0;
    char doing[256];
    snprintf(doing, sizeof doing, "forget %s records", kind);
    if (store != LOCAL_FILE) {
        sql_plain("BEGIN", doing);
        Grown q = {0};
        grows(&q, "DELETE FROM ");
        grow_name(&q, kind);
        sql_plain(q.text, doing);
        free(q.text);
    }
}

void alkd_row(void) {
    if (given_count != replacing_schema.count) {
        forget_given();
        stop("A record to keep has the wrong number of values.");
    }
    if (store == LOCAL_FILE) file_line(&replacing, replacing_kind, &replacing_schema, given);
    else sql_insert(replacing_kind, &replacing_schema, given);
    replacing_rows++;
    forget_given();
}

void alkd_replace_end(void) {
    char doing[256];
    snprintf(doing, sizeof doing, "forget %s records", replacing_kind);
    if (store != LOCAL_FILE) {
        sql_plain("COMMIT", doing);
        return;
    }
    /* the other kinds' lines as they are, then this kind's: into a new file, which then takes the old one's place */
    size_t length;
    char *all = read_whole_file(&length);
    Grown out = {0};
    grow(&out, "", 0);
    size_t kind_length = strlen(replacing_kind);
    for (char *line = all; line && *line;) {
        char *end = strchr(line, '\n');
        size_t n = end ? (size_t)(end - line) + 1 : strlen(line);
        if (!(strncmp(line, replacing_kind, kind_length) == 0 && line[kind_length] == ' ')) grow(&out, line, n);
        line += n;
    }
    free(all);
    if (replacing.length) grow(&out, replacing.text, replacing.length);
    if (sealing) {  /* the same lines, sealed again, under the file's header */
        size_t had;
        char *raw = read_raw_file(&had);
        int is_new = !raw || had == 0;
        free(raw);
        Grown sealed = {0};
        sealed_header(&sealed, is_new);
        sealed_lines(&sealed, out.text, out.length);
        free(out.text);
        out = sealed;
    }
    if (!write_whole_file(out.text, out.length))
#ifdef _WIN32
        stopf("I couldn't forget the %s records in %s (Windows said %lu).", replacing_kind, store_name,
              GetLastError());
#else
        stopf("I couldn't forget the %s records in %s (%s).", replacing_kind, store_name, strerror(errno));
#endif
    free(out.text);
}
