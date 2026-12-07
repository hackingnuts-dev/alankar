/* The time and scheduling pillar: calendars, as .ics files (iCalendar, RFC 5545: what Outlook, Google Calendar and
   Apple's Calendar all read and write).

   the appointments in the calendar "work.ics"                    each appointment once, as written (repeats say how)
   the appointments in the calendar "work.ics" from d1 to d2      every one on those days, repeats worked out
   an appointment "Dentist" on 15 March 2027 at 9:30am for 1 hour     (', at the place "Clinic"', ', with the notes
                                                                   "..."', ', every week'; no time: all day)
   save diary to "diary.ics"                                       a list of appointments, as a calendar

An appointment is a record: name, day, starts and ends (times of day, as text: "09:30"; "" for all day), last day,
place, notes, and repeats ("", or in words: "every week on Monday and Wednesday", "every month on the third Monday,
10 times").

Times are given in this computer's own time zone. A calendar's times in another zone (DTSTART;TZID=Europe/London,
or Outlook's own names, "GMT Standard Time") are moved into this one with ICU, the time-zone library that comes with
Windows; times in UTC (ending Z) likewise. A calendar written here has "floating" times, which every calendar program
shows as the same time of day wherever it is.

Repeats (RRULE): every N days, weeks, months or years; on given weekdays ('BYDAY=MO,WE'), the nth or last weekday of
a month ('3MO', '-1FR'), given days of the month ('BYMONTHDAY=15', '-1' for the last), given months; up to a number
of times (COUNT) or a day (UNTIL); with days left out (EXDATE) and days changed (an appointment with the same UID
and a RECURRENCE-ID). Cancelled ones (STATUS:CANCELLED) are left out. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#ifdef _MSC_VER
#include <icu.h>             /* (the Windows SDK's) */
#else
#include "icu_windows.h"     /* (MinGW-w64 has the library, not the header) */
#endif
#else
/* On Linux: files with the C library, local time from localtime_r, and time zones with the system's own ICU
   (libicu: a program that reads calendars is linked with it, and so with glibc). Built with ALANKAR_NO_ICU for a
   program that only makes and saves calendars, which never moves a time from one zone to another. */
#include <errno.h>
#include <time.h>
#ifndef ALANKAR_NO_ICU
#include <unicode/ucal.h>
#include <unicode/ustring.h>
#endif
#endif

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "scheduling.h"

enum { NAME, DAY, STARTS, ENDS, LAST_DAY, PLACE, NOTES, REPEATS, FIELDS };

/* --- a growing piece of text ------------------------------------------------------------------------------------ */

typedef struct {
    char *text;
    size_t length, room;
} Text;

static void put(Text *t, const char *s, size_t n) {
    if (t->length + n + 1 > t->room) {
        t->room = (t->length + n + 1) * 2 + 64;
        t->text = (char *)realloc(t->text, t->room);
    }
    memcpy(t->text + t->length, s, n);
    t->length += n;
    t->text[t->length] = 0;
}

static void puts_(Text *t, const char *s) { put(t, s, strlen(s)); }

static void putf(Text *t, const char *format, ...) {
    char buffer[1024];
    va_list args;
    va_start(args, format);
    int n = vsnprintf(buffer, sizeof buffer, format, args);
    va_end(args);
    put(t, buffer, n < 0 ? 0 : (size_t)n < sizeof buffer ? (size_t)n : sizeof buffer - 1);
}

static char *copy(const char *s) {
    size_t n = strlen(s);
    char *c = (char *)malloc(n + 1);
    memcpy(c, s, n + 1);
    return c;
}

/* --- a moment, as written in a calendar ------------------------------------------------------------------------ */

typedef struct {
    int64_t day;  /* days since 1970 */
    int second;   /* in the day; -1: a date alone (all day) */
    int utc;      /* written with Z */
} Moment;

static int parse_moment(const char *v, Moment *m) {
    int y, mo, d, h = 0, mi = 0, s = 0;
    memset(m, 0, sizeof *m);
    if (sscanf(v, "%4d%2d%2d", &y, &mo, &d) != 3 || mo < 1 || mo > 12 || d < 1 || d > 31) return 0;
    m->day = tm_days(y, mo, d);
    if (v[8] == 'T') {
        if (sscanf(v + 9, "%2d%2d%2d", &h, &mi, &s) < 2) return 0;
        m->second = h * 3600 + mi * 60 + s;
        m->utc = v[15] == 'Z';
    } else {
        m->second = -1;
    }
    return 1;
}

/* --- time zones (ICU, which comes with Windows) ----------------------------------------------------------------- */

#ifndef _WIN32
#ifdef ALANKAR_NO_ICU
typedef uint16_t UChar;  /* (never used: such a program reads no calendar) */
#endif

/* A time zone's name, as ICU knows it (an IANA name, from Outlook's own Windows names too), or 0 if unknown. */
static int known_zone(const char *tzid, UChar *zone, int room) {
#ifdef ALANKAR_NO_ICU
    (void)tzid, (void)zone, (void)room;
    return 0;
#else
    if (!tzid || !*tzid) return 0;
    const char *name = tzid[0] == '/' ? tzid + 1 : tzid;  /* (some calendars write "/Europe/London") */
    UChar given[128];
    UErrorCode status = U_ZERO_ERROR;
    int32_t length = 0;
    u_strFromUTF8(given, 128, &length, name, -1, &status);
    if (U_FAILURE(status) || length >= 128) return 0;
    UBool system = 0;
    int n = ucal_getCanonicalTimeZoneID(given, length, zone, room, &system, &status);
    if (U_FAILURE(status) || n <= 0 || !system) {
        status = U_ZERO_ERROR;
        n = ucal_getTimeZoneIDForWindowsID(given, length, NULL, zone, room, &status);
        if (U_FAILURE(status)) n = 0;
    }
    if (n > 0 && n < room) zone[n] = 0;
    return n > 0 && n < room;
#endif
}

/* UTC milliseconds -> this computer's local wall-clock moment */
static void utc_to_local(double utc_ms, Moment *m) {
    int64_t ms = (int64_t)utc_ms;
    time_t seconds = (time_t)(ms >= 0 ? ms / 1000 : -((-ms + 999) / 1000));
    struct tm local;
    localtime_r(&seconds, &local);
    m->day = tm_days(local.tm_year + 1900, local.tm_mon + 1, local.tm_mday);
    m->second = local.tm_hour * 3600 + local.tm_min * 60 + (local.tm_sec > 59 ? 59 : local.tm_sec);
    m->utc = 0;
}

/* A moment as the calendar wrote it (in its own zone, or UTC, or floating) -> this computer's local time. */
static Moment to_local(Moment m, const char *tzid) {
    if (m.second < 0) return m;
    if (m.utc) {
        utc_to_local((double)(m.day * 86400LL + m.second) * 1000.0, &m);
        return m;
    }
#ifdef ALANKAR_NO_ICU
    (void)tzid;
    return m;
#else
    UChar zone[128];
    if (!known_zone(tzid, zone, 128)) return m;  /* (floating, or a zone not known: as written) */
    UErrorCode status = U_ZERO_ERROR;
    UCalendar *c = ucal_open(zone, -1, "en", UCAL_GREGORIAN, &status);
    if (U_FAILURE(status)) return m;
    int y, mo, d;
    tm_civil(m.day, &y, &mo, &d);
    ucal_clear(c);
    ucal_setDateTime(c, y, mo - 1, d, m.second / 3600, m.second / 60 % 60, m.second % 60, &status);
    double utc = ucal_getMillis(c, &status);
    ucal_close(c);
    if (U_FAILURE(status)) return m;
    utc_to_local(utc, &m);
    return m;
#endif
}
#else
/* A time zone's name, as ICU knows it (an IANA name, from Outlook's own Windows names too), or 0 if unknown. */
static int known_zone(const char *tzid, UChar *zone, int room) {
    if (!tzid || !*tzid) return 0;
    const char *name = tzid[0] == '/' ? tzid + 1 : tzid;  /* (some calendars write "/Europe/London") */
    wchar_t *wide = tm_wide(name);
    UErrorCode status = U_ZERO_ERROR;
    UBool system = 0;
    int n = ucal_getCanonicalTimeZoneID((const UChar *)wide, -1, zone, room, &system, &status);
    if (U_FAILURE(status) || n <= 0 || !system) {
        status = U_ZERO_ERROR;
        n = ucal_getTimeZoneIDForWindowsID((const UChar *)wide, -1, NULL, zone, room, &status);
        if (U_FAILURE(status)) n = 0;
    }
    free(wide);
    if (n > 0 && n < room) zone[n] = 0;
    return n > 0 && n < room;
}

/* UTC milliseconds -> this computer's local wall-clock moment */
static void utc_to_local(double utc_ms, Moment *m) {
    int64_t ms = (int64_t)utc_ms;
    ULARGE_INTEGER t;
    t.QuadPart = (ULONGLONG)(ms + 11644473600000LL) * 10000ULL;
    FILETIME f = {t.LowPart, t.HighPart};
    SYSTEMTIME u, local;
    FileTimeToSystemTime(&f, &u);
    SystemTimeToTzSpecificLocalTime(NULL, &u, &local);
    m->day = tm_days(local.wYear, local.wMonth, local.wDay);
    m->second = local.wHour * 3600 + local.wMinute * 60 + local.wSecond;
    m->utc = 0;
}

/* A moment as the calendar wrote it (in its own zone, or UTC, or floating) -> this computer's local time. */
static Moment to_local(Moment m, const char *tzid) {
    if (m.second < 0) return m;
    if (m.utc) {
        utc_to_local((double)(m.day * 86400LL + m.second) * 1000.0, &m);
        return m;
    }
    UChar zone[128];
    if (!known_zone(tzid, zone, 128)) return m;  /* (floating, or a zone not known: as written) */
    UErrorCode status = U_ZERO_ERROR;
    UCalendar *c = ucal_open(zone, -1, "en", UCAL_GREGORIAN, &status);
    if (U_FAILURE(status)) return m;
    int y, mo, d;
    tm_civil(m.day, &y, &mo, &d);
    ucal_clear(c);
    ucal_setDateTime(c, y, mo - 1, d, m.second / 3600, m.second / 60 % 60, m.second % 60, &status);
    double utc = ucal_getMillis(c, &status);
    ucal_close(c);
    if (U_FAILURE(status)) return m;
    utc_to_local(utc, &m);
    return m;
}
#endif

/* --- repeats (RRULE) -------------------------------------------------------------------------------------------- */

enum { NONE, DAILY, WEEKLY, MONTHLY, YEARLY };

typedef struct {
    int freq, interval, count;
    Moment until;
    int has_until;
    int byday_n[32], byday_w[32], bydays;   /* n: 0 any, 1..5, -1..-5 */
    int bymonthday[32], bymonthdays;
    int bymonth;                            /* bit m-1 */
    int other;                              /* parts not worked out here */
} Rule;

static int weekday_of(const char *s) {
    static const char *const codes[7] = {"MO", "TU", "WE", "TH", "FR", "SA", "SU"};
    for (int i = 0; i < 7; i++)
        if (!strncmp(s, codes[i], 2)) return i;
    return -1;
}

static int parse_rule(const char *text, Rule *r) {
    memset(r, 0, sizeof *r);
    r->interval = 1;
    char *c = copy(text), *save = NULL;
    for (char *part = strtok_s(c, ";", &save); part; part = strtok_s(NULL, ";", &save)) {
        char *eq = strchr(part, '=');
        if (!eq) continue;
        *eq = 0;
        const char *key = part, *v = eq + 1;
        if (!strcmp(key, "FREQ")) {
            r->freq = !strcmp(v, "DAILY") ? DAILY : !strcmp(v, "WEEKLY") ? WEEKLY : !strcmp(v, "MONTHLY") ? MONTHLY
                      : !strcmp(v, "YEARLY") ? YEARLY : NONE;
        } else if (!strcmp(key, "INTERVAL")) {
            r->interval = atoi(v) > 0 ? atoi(v) : 1;
        } else if (!strcmp(key, "COUNT")) {
            r->count = atoi(v);
        } else if (!strcmp(key, "UNTIL")) {
            r->has_until = parse_moment(v, &r->until);
        } else if (!strcmp(key, "BYDAY")) {
            char *each = copy(v), *s2 = NULL;
            for (char *one = strtok_s(each, ",", &s2); one && r->bydays < 32; one = strtok_s(NULL, ",", &s2)) {
                int n = 0, sign = 1;
                const char *p = one;
                if (*p == '+' || *p == '-') sign = *p++ == '-' ? -1 : 1;
                while (isdigit((unsigned char)*p)) n = n * 10 + (*p++ - '0');
                int w = weekday_of(p);
                if (w < 0) continue;
                r->byday_n[r->bydays] = sign * n, r->byday_w[r->bydays++] = w;
            }
            free(each);
        } else if (!strcmp(key, "BYMONTHDAY")) {
            char *each = copy(v), *s2 = NULL;
            for (char *one = strtok_s(each, ",", &s2); one && r->bymonthdays < 32; one = strtok_s(NULL, ",", &s2))
                r->bymonthday[r->bymonthdays++] = atoi(one);
            free(each);
        } else if (!strcmp(key, "BYMONTH")) {
            char *each = copy(v), *s2 = NULL;
            for (char *one = strtok_s(each, ",", &s2); one; one = strtok_s(NULL, ",", &s2))
                if (atoi(one) >= 1 && atoi(one) <= 12) r->bymonth |= 1 << (atoi(one) - 1);
            free(each);
        } else if (strcmp(key, "WKST")) {
            r->other = 1;  /* BYSETPOS, BYWEEKNO, BYYEARDAY, BYHOUR, ...: not worked out */
        }
    }
    free(c);
    return r->freq != NONE;
}

static const char *const ORDINAL_WORDS[] = {"", "first", "second", "third", "fourth", "fifth"};

static void ordinal_suffix(int n, char *out, size_t size) {
    const char *th = n % 10 == 1 && n % 100 != 11 ? "st" : n % 10 == 2 && n % 100 != 12 ? "nd"
                     : n % 10 == 3 && n % 100 != 13 ? "rd" : "th";
    snprintf(out, size, "%d%s", n, th);
}

/* A rule in words: "every week on Monday and Wednesday", "every month on the third Monday, 10 times". */
static void describe_rule(const Rule *r, const char *raw, Text *out) {
    static const char *const units[] = {"", "day", "week", "month", "year"};
    int plain = !r->other && !r->bymonth;
    if (r->freq == WEEKLY && r->interval == 1 && r->bydays == 5 && plain) {
        int mask = 0, any_n = 0;
        for (int i = 0; i < 5; i++) mask |= 1 << r->byday_w[i], any_n |= r->byday_n[i];
        if (mask == 0x1F && !any_n) {
            puts_(out, "every weekday");
            goto ending;
        }
    }
    if (r->interval == 1) putf(out, "every %s", units[r->freq]);
    else putf(out, "every %d %ss", r->interval, units[r->freq]);
    if (r->bydays && (r->freq == WEEKLY || r->freq == DAILY) ) {
        puts_(out, " on ");
        for (int i = 0; i < r->bydays; i++) {
            if (i) puts_(out, i == r->bydays - 1 ? " and " : ", ");
            puts_(out, TM_WEEKDAYS[r->byday_w[i]]);
        }
        plain &= 1;
        for (int i = 0; i < r->bydays; i++) plain &= r->byday_n[i] == 0;
    } else if (r->bydays == 1 && r->freq == MONTHLY && r->byday_n[0]) {
        int n = r->byday_n[0];
        putf(out, " on the %s %s", n == -1 ? "last" : n > 0 && n <= 5 ? ORDINAL_WORDS[n] : "nth",
             TM_WEEKDAYS[r->byday_w[0]]);
        plain &= n == -1 || (n > 0 && n <= 5);
    } else if (r->bymonthdays == 1 && r->freq == MONTHLY && !r->bydays) {
        char day[16];
        if (r->bymonthday[0] == -1) puts_(out, " on the last day");
        else {
            ordinal_suffix(r->bymonthday[0], day, sizeof day);
            putf(out, " on the %s", day);
        }
    } else if (r->bydays || r->bymonthdays) {
        plain = 0;
    }
ending:
    if (r->count) putf(out, ", %d times", r->count);
    else if (r->has_until) {
        char date[48];
        tm_date_words(r->until.day, date, sizeof date);
        putf(out, ", until %s", date);
    }
    if (!plain) putf(out, " (as the calendar says: %s)", raw);
}

/* Does this day fit the rule's BY parts (for the frequency's own unit)? */
static int month_fits(const Rule *r, int month) { return !r->bymonth || (r->bymonth >> (month - 1) & 1); }

static int monthday_fits(const Rule *r, int64_t day) {
    if (!r->bymonthdays) return 1;
    int y, m, d;
    tm_civil(day, &y, &m, &d);
    int length = tm_month_length(y, m);
    for (int i = 0; i < r->bymonthdays; i++) {
        int want = r->bymonthday[i] < 0 ? length + 1 + r->bymonthday[i] : r->bymonthday[i];
        if (want == d) return 1;
    }
    return 0;
}

static int weekday_fits(const Rule *r, int64_t day) {
    if (!r->bydays) return 1;
    for (int i = 0; i < r->bydays; i++)
        if (r->byday_w[i] == tm_weekday(day)) return 1;
    return 0;
}

/* The days of one month that a MONTHLY (or YEARLY, within a month) rule picks, in order. */
static int month_days(const Rule *r, int y, int m, int start_day_of_month, int64_t *out) {
    int n = 0, length = tm_month_length(y, m);
    int64_t first = tm_days(y, m, 1);
    if (r->bydays) {
        for (int d = 0; d < length; d++) {
            int64_t day = first + d;
            int fits = 0;
            for (int i = 0; i < r->bydays && !fits; i++) {
                if (r->byday_w[i] != tm_weekday(day)) continue;
                if (!r->byday_n[i]) fits = 1;
                else if (r->byday_n[i] > 0) fits = d / 7 + 1 == r->byday_n[i];
                else fits = (length - 1 - d) / 7 + 1 == -r->byday_n[i];
            }
            if (fits && monthday_fits(r, day)) out[n++] = day;
        }
    } else if (r->bymonthdays) {
        for (int d = 0; d < length; d++)
            if (monthday_fits(r, first + d)) out[n++] = first + d;
    } else if (start_day_of_month <= length) {
        out[n++] = first + start_day_of_month - 1;
    }
    return n;
}

/* --- appointments as read ------------------------------------------------------------------------------------- */

typedef struct {
    char *summary, *location, *description, *uid, *rrule, *tzid, *status;
    Moment start, end, recurrence;
    int has_end, has_recurrence;
    int64_t duration;      /* seconds; -1: none written */
    Moment exdates[64];
    int exdate_count;
} Event;

static void free_event(Event *e) {
    free(e->summary), free(e->location), free(e->description), free(e->uid), free(e->rrule), free(e->tzid);
    free(e->status);
}

static char *unescape(const char *v) {
    char *out = (char *)malloc(strlen(v) + 1), *o = out;
    for (const char *s = v; *s; s++) {
        if (*s == '\\' && s[1]) {
            s++;
            *o++ = *s == 'n' || *s == 'N' ? '\n' : *s;
        } else {
            *o++ = *s;
        }
    }
    *o = 0;
    return out;
}

static int64_t parse_duration(const char *v) {
    int sign = 1;
    if (*v == '-') sign = -1, v++;
    else if (*v == '+') v++;
    if (*v++ != 'P') return -1;
    int64_t total = 0, n = 0;
    int in_time = 0;
    for (; *v; v++) {
        if (*v == 'T') in_time = 1;
        else if (isdigit((unsigned char)*v)) n = n * 10 + (*v - '0');
        else {
            int64_t unit = *v == 'W' ? 604800 : *v == 'D' ? 86400 : *v == 'H' ? 3600 : *v == 'M' && in_time ? 60
                           : *v == 'S' ? 1 : 0;
            total += n * unit, n = 0;
        }
    }
    return sign * total;
}

/* The parameter TZID=... of a property, if it has one. */
static char *tzid_of(const char *params) {
    const char *at = strstr(params, "TZID=");
    if (!at) return NULL;
    at += 5;
    const char *end;
    if (*at == '"') {
        at++;
        end = strchr(at, '"');
    } else {
        end = at + strcspn(at, ";:");
    }
    if (!end) end = at + strlen(at);
    char *z = (char *)malloc((size_t)(end - at) + 1);
    memcpy(z, at, (size_t)(end - at));
    z[end - at] = 0;
    return z;
}

/* A calendar's lines, unfolded (a line starting with a space or tab goes on the one before). */
static char **unfold(char *data, int *count) {
    int room = 256, n = 0;
    char **lines = (char **)malloc(room * sizeof(char *));
    char *s = data;
    if ((unsigned char)s[0] == 0xEF && (unsigned char)s[1] == 0xBB && (unsigned char)s[2] == 0xBF) s += 3;
    char *out = s;
    char *line_start = out;
    while (*s) {
        if (*s == '\r' || *s == '\n') {
            char *next = s + (*s == '\r' && s[1] == '\n' ? 2 : 1);
            if (*next == ' ' || *next == '\t') {
                s = next + 1;  /* (folded: carry on the same line) */
                continue;
            }
            *out++ = 0;
            if (n == room) lines = (char **)realloc(lines, (room *= 2) * sizeof(char *));
            lines[n++] = line_start;
            line_start = out;
            s = next;
            continue;
        }
        *out++ = *s++;
    }
    *out = 0;
    if (*line_start) {
        if (n == room) lines = (char **)realloc(lines, (room *= 2) * sizeof(char *));
        lines[n++] = line_start;
    }
    *count = n;
    return lines;
}

static int read_events(const char *path, Event **found, char **problem, Alloc alloc) {
#ifndef _WIN32
    FILE *file = fopen(path, "rb");
    if (!file) {
        tm_fail(problem, alloc, "The calendar \"%s\" isn't there.", path);
        return -1;
    }
    fseeko(file, 0, SEEK_END);
    long long size = ftello(file);
    fseeko(file, 0, SEEK_SET);
    char *data = (char *)malloc((size_t)(size > 0 ? size : 0) + 1);
    size_t got = size > 0 ? fread(data, 1, (size_t)size, file) : 0;
    fclose(file);
    data[got] = 0;
#else
    wchar_t *wide = tm_wide(path);
    HANDLE file = CreateFileW(wide, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    free(wide);
    if (file == INVALID_HANDLE_VALUE) {
        tm_fail(problem, alloc, "The calendar \"%s\" isn't there.", path);
        return -1;
    }
    LARGE_INTEGER size;
    GetFileSizeEx(file, &size);
    char *data = (char *)malloc((size_t)size.QuadPart + 1);
    DWORD got = 0;
    ReadFile(file, data, (DWORD)size.QuadPart, &got, NULL);
    CloseHandle(file);
    data[got] = 0;
#endif
    int n_lines;
    char **lines = unfold(data, &n_lines);
    int room = 64, n = 0, inside = 0, calendar = 0;
    Event *events = (Event *)calloc(room, sizeof(Event));
    Event e;
    for (int i = 0; i < n_lines; i++) {
        char *line = lines[i];
        /* name;params:value (a colon inside "quotes" in the params doesn't end them) */
        char *colon = NULL;
        int quoted = 0;
        for (char *c = line; *c; c++) {
            if (*c == '"') quoted = !quoted;
            else if (*c == ':' && !quoted) {
                colon = c;
                break;
            }
        }
        if (!colon) continue;
        *colon = 0;
        char *value = colon + 1, *params = strchr(line, ';');
        if (params) *params++ = 0;
        else params = "";
        for (char *c = line; *c; c++) *c = (char)toupper((unsigned char)*c);
        if (!strcmp(line, "BEGIN") && !strcmp(value, "VCALENDAR")) calendar = 1;
        if (!strcmp(line, "BEGIN") && !strcmp(value, "VEVENT")) {
            memset(&e, 0, sizeof e);
            e.duration = -1;
            inside = 1;
        } else if (!strcmp(line, "END") && !strcmp(value, "VEVENT") && inside) {
            inside = 0;
            if (n == room) events = (Event *)realloc(events, (room *= 2) * sizeof(Event));
            events[n++] = e;
        } else if (inside) {
            if (!strcmp(line, "SUMMARY")) free(e.summary), e.summary = unescape(value);
            else if (!strcmp(line, "LOCATION")) free(e.location), e.location = unescape(value);
            else if (!strcmp(line, "DESCRIPTION")) free(e.description), e.description = unescape(value);
            else if (!strcmp(line, "UID")) free(e.uid), e.uid = copy(value);
            else if (!strcmp(line, "STATUS")) free(e.status), e.status = copy(value);
            else if (!strcmp(line, "RRULE")) free(e.rrule), e.rrule = copy(value);
            else if (!strcmp(line, "DURATION")) e.duration = parse_duration(value);
            else if (!strcmp(line, "DTSTART")) {
                parse_moment(value, &e.start);
                free(e.tzid);
                e.tzid = tzid_of(params);
            } else if (!strcmp(line, "DTEND")) {
                e.has_end = parse_moment(value, &e.end);
            } else if (!strcmp(line, "RECURRENCE-ID")) {
                e.has_recurrence = parse_moment(value, &e.recurrence);
            } else if (!strcmp(line, "EXDATE")) {
                char *each = value, *save = NULL;
                for (char *one = strtok_s(each, ",", &save); one && e.exdate_count < 64; one = strtok_s(NULL, ",", &save))
                    if (parse_moment(one, &e.exdates[e.exdate_count])) e.exdate_count++;
            }
        }
    }
    free(lines);
    free(data);
    if (!calendar) {
        for (int i = 0; i < n; i++) free_event(&events[i]);
        free(events);
        tm_fail(problem, alloc, "\"%s\" isn't a calendar (an .ics file starts with BEGIN:VCALENDAR).", path);
        return -1;
    }
    *found = events;
    return n;
}

/* --- appointments for the program -------------------------------------------------------------------------------- */

static int64_t text_value(const char *s, Alloc alloc) { return (int64_t)(intptr_t)tm_text(s ? s : "", alloc); }

static int64_t *appointment(const Event *e, Moment start_local, const char *repeats, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(FIELDS * 8);
    char time[16];
    r[NAME] = text_value(e->summary, alloc);
    r[DAY] = start_local.day;
    r[PLACE] = text_value(e->location, alloc);
    r[NOTES] = text_value(e->description, alloc);
    r[REPEATS] = text_value(repeats, alloc);
    if (start_local.second < 0) {  /* all day: DTEND is the day after the last */
        int64_t days = e->has_end && e->end.second < 0 ? e->end.day - e->start.day
                       : e->duration > 0 ? (e->duration + 86399) / 86400 : 1;
        r[STARTS] = text_value("", alloc), r[ENDS] = text_value("", alloc);
        r[LAST_DAY] = start_local.day + (days > 1 ? days - 1 : 0);
        return r;
    }
    tm_time_words(start_local.second / 60, time, sizeof time);
    r[STARTS] = text_value(time, alloc);
    int64_t length = -1;
    if (e->has_end && e->end.second >= 0) {
        Moment s = to_local(e->start, e->tzid), f = to_local(e->end, e->end.utc ? NULL : e->tzid);
        length = (f.day - s.day) * 86400 + f.second - s.second;
    } else if (e->duration >= 0) {
        length = e->duration;
    }
    if (length < 0) {
        r[ENDS] = text_value("", alloc), r[LAST_DAY] = start_local.day;
    } else {
        int64_t end = start_local.day * 86400 + start_local.second + length;
        tm_time_words((int)(end % 86400 / 60), time, sizeof time);
        r[ENDS] = text_value(time, alloc);
        r[LAST_DAY] = end / 86400 - (end % 86400 == 0 && length > 0 ? 1 : 0);
        if (end % 86400 == 0 && length > 0) r[ENDS] = text_value("24:00", alloc);
    }
    return r;
}

static int same_moment(Moment a, Moment b) { return a.day == b.day && (a.second < 0 || b.second < 0 || a.second == b.second); }

static int earlier(const int64_t *a, const int64_t *b) {
    if (a[DAY] != b[DAY]) return a[DAY] < b[DAY];
    return strcmp(tm_text_of(a[STARTS]), tm_text_of(b[STARTS])) < 0;
}

static void sort_appointments(List *l) {  /* (insertion sort: kept in order as they were, when equal) */
    for (int64_t i = 1; i < l->length; i++) {
        int64_t item = l->items[i], j = i - 1;
        while (j >= 0 && earlier((int64_t *)(intptr_t)item, (int64_t *)(intptr_t)l->items[j])) {
            l->items[j + 1] = l->items[j];
            j--;
        }
        l->items[j + 1] = item;
    }
}

/* Every time a repeating appointment happens, from its start, until from_day..to_day is past (in its own zone's days). */
static void expand(const Event *e, const Rule *r, const Event *events, int n_events, int64_t from_day, int64_t to_day,
                   const char *repeats, List *out, Alloc alloc) {
    int y0, m0, d0;
    tm_civil(e->start.day, &y0, &m0, &d0);
    int64_t done = 0, steps = 0, candidates[64];
    int64_t last_wanted = to_day + 2;
    Moment until_local = r->has_until ? to_local(r->until, r->until.utc ? NULL : e->tzid) : r->until;
    for (int64_t k = 0; steps < 200000; k++) {
        int found = 0;
        int64_t period_start;
        if (r->freq == DAILY) {
            int64_t day = e->start.day + k * r->interval;
            period_start = day;
            int yy, mm, dd;
            tm_civil(day, &yy, &mm, &dd);
            if (month_fits(r, mm) && weekday_fits(r, day) && monthday_fits(r, day)) candidates[found++] = day;
        } else if (r->freq == WEEKLY) {
            int64_t monday = e->start.day - tm_weekday(e->start.day) + 7 * k * r->interval;
            period_start = monday;
            for (int w = 0; w < 7; w++) {
                int64_t day = monday + w;
                int yy, mm, dd;
                tm_civil(day, &yy, &mm, &dd);
                int fits = r->bydays ? weekday_fits(r, day) : w == tm_weekday(e->start.day);
                if (fits && month_fits(r, mm)) candidates[found++] = day;
            }
        } else if (r->freq == MONTHLY) {
            int months = m0 - 1 + (int)(k * r->interval);
            int yy = y0 + months / 12, mm = months % 12 + 1;
            period_start = tm_days(yy, mm, 1);
            if (month_fits(r, mm)) found = month_days(r, yy, mm, d0, candidates);
        } else {  /* YEARLY */
            int yy = y0 + (int)(k * r->interval);
            period_start = tm_days(yy, 1, 1);
            for (int mm = 1; mm <= 12 && found < 32; mm++) {
                if (r->bymonth ? !(r->bymonth >> (mm - 1) & 1) : mm != m0) continue;
                int64_t days[32];
                int got = month_days(r, yy, mm, d0, days);
                for (int i = 0; i < got && found < 64; i++) candidates[found++] = days[i];
            }
        }
        if (period_start > last_wanted && period_start > e->start.day) break;
        for (int i = 0; i < found; i++) {
            steps++;
            if (candidates[i] < e->start.day) continue;
            Moment written = {candidates[i], e->start.second, e->start.utc};
            if (r->has_until && (written.day > r->until.day + 1)) return;
            Moment local = to_local(written, e->tzid);
            if (r->has_until && (local.day > until_local.day ||
                                 (local.day == until_local.day && until_local.second >= 0 && local.second >= 0 &&
                                  local.second > until_local.second)))
                return;
            if (r->count && done >= r->count) return;
            done++;
            int left_out = 0;
            for (int x = 0; x < e->exdate_count && !left_out; x++)
                left_out = same_moment(to_local(e->exdates[x], e->exdates[x].utc ? NULL : e->tzid), local);
            for (int o = 0; o < n_events && !left_out; o++)  /* (changed: the changed one is listed instead) */
                left_out = events[o].has_recurrence && events[o].uid && e->uid && !strcmp(events[o].uid, e->uid) &&
                           same_moment(to_local(events[o].recurrence, events[o].recurrence.utc ? NULL : e->tzid), local);
            if (left_out) continue;
            int64_t *made = appointment(e, local, repeats, alloc);
            if (made[DAY] <= to_day && made[LAST_DAY] >= from_day) tm_push(out, (int64_t)(intptr_t)made, alloc);
        }
    }
}

/* the appointments in the calendar F (ranged 0), or ... from d1 to d2 (ranged 1) */
__declspec(dllexport) int alk_tm_calendar_read(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = tm_text_of(values[0]);
    int64_t from_day = values[1], to_day = values[2];
    int ranged = (int)values[3];
    if (ranged && to_day < from_day) {
        char a[48], b[48];
        tm_date_words(from_day, a, sizeof a), tm_date_words(to_day, b, sizeof b);
        return tm_fail(problem, alloc, "%s is before %s: give the earlier day first.", b, a);
    }
    Event *events = NULL;
    int n = read_events(path, &events, problem, alloc);
    if (n < 0) return 1;
    List *out = tm_list(n, alloc);
    for (int i = 0; i < n; i++) {
        Event *e = &events[i];
        if (e->status && !strcmp(e->status, "CANCELLED")) continue;
        if (!e->start.day && !e->start.second && !e->start.utc) continue;  /* (no DTSTART) */
        Rule rule;
        int repeats = e->rrule && !e->has_recurrence && parse_rule(e->rrule, &rule);
        Text words = {0};
        if (repeats) describe_rule(&rule, e->rrule, &words);
        if (!ranged) {
            if (e->has_recurrence) continue;  /* (a change to one time a repeating one happens) */
            tm_push(out, (int64_t)(intptr_t)appointment(e, to_local(e->start, e->tzid), words.text, alloc), alloc);
        } else if (repeats) {
            expand(e, &rule, events, n, from_day, to_day, words.text, out, alloc);
        } else {
            int64_t *made = appointment(e, to_local(e->start, e->tzid), "", alloc);
            if (made[DAY] <= to_day && made[LAST_DAY] >= from_day) tm_push(out, (int64_t)(intptr_t)made, alloc);
        }
        free(words.text);
    }
    for (int i = 0; i < n; i++) free_event(&events[i]);
    free(events);
    sort_appointments(out);
    *answer = (int64_t)(intptr_t)out;
    return 0;
}

/* --- repeats in words, back to a rule ---------------------------------------------------------------------------- */

static int word_is(const char **s, const char *word) {
    size_t n = strlen(word);
    if (_strnicmp(*s, word, n) || isalpha((unsigned char)(*s)[n])) return 0;
    *s += n;
    while (**s == ' ') (*s)++;
    return 1;
}

static int weekday_word(const char **s) {
    for (int i = 0; i < 7; i++)
        if (word_is(s, TM_WEEKDAYS[i])) return i;
    return -1;
}

static int month_word(const char **s) {
    for (int i = 0; i < 12; i++)
        if (word_is(s, TM_MONTHS[i])) return i + 1;
    return -1;
}

/* "every 2 weeks on Monday and Wednesday, 10 times" -> FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE;COUNT=10. 0 if it isn't
   one of the ways repeats are written. */
static int rule_from_words(const char *words, Text *rule) {
    static const char *const codes[7] = {"MO", "TU", "WE", "TH", "FR", "SA", "SU"};
    const char *says = strstr(words, "(as the calendar says: ");
    if (says) {  /* (read from a calendar: kept as it was written) */
        const char *start = says + strlen("(as the calendar says: "), *end = strrchr(start, ')');
        if (!end) return 0;
        put(rule, start, (size_t)(end - start));
        return 1;
    }
    const char *s = words;
    while (*s == ' ') s++;
    if (!word_is(&s, "every")) return 0;
    if (word_is(&s, "weekday")) {
        puts_(rule, "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR");
    } else {
        int interval = 1;
        if (isdigit((unsigned char)*s)) {
            interval = atoi(s);
            while (isdigit((unsigned char)*s)) s++;
            while (*s == ' ') s++;
        }
        const char *freq = word_is(&s, "days") || word_is(&s, "day") ? "DAILY"
                           : word_is(&s, "weeks") || word_is(&s, "week") ? "WEEKLY"
                           : word_is(&s, "months") || word_is(&s, "month") ? "MONTHLY"
                           : word_is(&s, "years") || word_is(&s, "year") ? "YEARLY" : NULL;
        if (!freq || interval < 1) return 0;
        putf(rule, "FREQ=%s", freq);
        if (interval > 1) putf(rule, ";INTERVAL=%d", interval);
        if (word_is(&s, "on")) {
            if (word_is(&s, "the")) {
                static const char *const nths[] = {"first", "second", "third", "fourth", "fifth"};
                int n = 0;
                for (int i = 0; i < 5 && !n; i++)
                    if (word_is(&s, nths[i])) n = i + 1;
                if (!n && word_is(&s, "last")) n = -1;
                if (n) {
                    int w;
                    if (word_is(&s, "day")) {
                        if (n != -1) return 0;
                        puts_(rule, ";BYMONTHDAY=-1");
                    } else if ((w = weekday_word(&s)) >= 0) {
                        putf(rule, ";BYDAY=%d%s", n, codes[w]);
                    } else {
                        return 0;
                    }
                } else if (isdigit((unsigned char)*s)) {
                    int day = atoi(s);
                    while (isalnum((unsigned char)*s)) s++;
                    while (*s == ' ') s++;
                    if (day < 1 || day > 31) return 0;
                    putf(rule, ";BYMONTHDAY=%d", day);
                } else {
                    return 0;
                }
            } else {
                puts_(rule, ";BYDAY=");
                int any = 0;
                for (;;) {
                    int w = weekday_word(&s);
                    if (w < 0) return 0;
                    putf(rule, "%s%s", any ? "," : "", codes[w]);
                    any = 1;
                    if (*s == ',') {  /* (another day; but ", 3 times" and ", until ..." end the days) */
                        const char *next = s + 1;
                        while (*next == ' ') next++;
                        if (!isdigit((unsigned char)*next) && _strnicmp(next, "until", 5)) {
                            s = next;
                            word_is(&s, "and");
                            continue;
                        }
                    }
                    if (word_is(&s, "and")) continue;
                    break;
                }
            }
        }
    }
    while (*s == ' ') s++;
    if (*s == ',') {
        s++;
        while (*s == ' ') s++;
        if (isdigit((unsigned char)*s)) {
            int times = atoi(s);
            while (isdigit((unsigned char)*s)) s++;
            while (*s == ' ') s++;
            if (!word_is(&s, "times") && !word_is(&s, "time")) return 0;
            putf(rule, ";COUNT=%d", times);
        } else if (word_is(&s, "until")) {
            int day = atoi(s);
            while (isdigit((unsigned char)*s)) s++;
            while (*s == ' ') s++;
            int month = month_word(&s);
            int year = atoi(s);
            while (isdigit((unsigned char)*s)) s++;
            if (month < 0 || day < 1 || year < 1) return 0;
            putf(rule, ";UNTIL=%04d%02d%02d", year, month, day);
        } else {
            return 0;
        }
    }
    while (*s == ' ' || *s == '.') s++;
    return *s == 0;
}

/* --- making appointments, and saving a calendar -------------------------------------------------------------- */

/* an appointment "Dentist" on d at 9:30am for 1 hour: name, day, minute (-1: all day), minutes long, days long,
   place, notes, repeats */
__declspec(dllexport) int alk_tm_appointment(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(FIELDS * 8);
    int64_t day = values[1], minute = values[2], minutes = values[3], days = values[4];
    const char *repeats = tm_text_of(values[7]);
    char time[16];
    if (*repeats) {
        Text rule = {0};
        int ok = rule_from_words(repeats, &rule);
        free(rule.text);
        if (!ok)
            return tm_fail(problem, alloc, "\"%s\" isn't a way an appointment repeats here. Write it like \"every "
                           "week\", \"every 2 weeks\", \"every weekday\", \"every week on Monday and Thursday\", "
                           "\"every month on the third Monday\", \"every month on the 15th\" or \"every year\" (and "
                           "\", 10 times\" or \", until 1 June 2027\").", repeats);
    }
    if (minutes < 0 || days < 0) return tm_fail(problem, alloc, "An appointment can't last less than no time.");
    r[NAME] = values[0];
    r[DAY] = day;
    r[PLACE] = values[5], r[NOTES] = values[6], r[REPEATS] = values[7];
    if (minute < 0) {
        r[STARTS] = r[ENDS] = text_value("", alloc);
        r[LAST_DAY] = day + (days > 1 ? days - 1 : 0);
    } else {
        tm_time_words((int)minute, time, sizeof time);
        r[STARTS] = text_value(time, alloc);
        int64_t end = minute + minutes + days * 1440;
        if (minutes || days) {
            tm_time_words((int)(end % 1440), time, sizeof time);
            r[ENDS] = text_value(time, alloc);
            r[LAST_DAY] = day + end / 1440 - (end % 1440 == 0 ? 1 : 0);
            if (end % 1440 == 0) r[ENDS] = text_value("24:00", alloc);
        } else {
            r[ENDS] = text_value("", alloc);
            r[LAST_DAY] = day;
        }
    }
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

static void escaped(Text *t, const char *s) {
    for (; *s; s++) {
        if (*s == '\\' || *s == ';' || *s == ',') {
            char two[2] = {'\\', *s};
            put(t, two, 2);
        } else if (*s == '\n') {
            puts_(t, "\\n");
        } else if (*s != '\r') {
            put(t, s, 1);
        }
    }
}

/* One line of a calendar, folded at 75 bytes (never inside a UTF-8 letter), ending CRLF. */
static void line_out(Text *out, const Text *line) {
    size_t at = 0, width = 75;
    while (line->length - at > width) {
        size_t cut = at + width;
        while (cut > at && ((unsigned char)line->text[cut] & 0xC0) == 0x80) cut--;
        put(out, line->text + at, cut - at);
        puts_(out, "\r\n ");
        at = cut;
        width = 74;  /* (the space counts) */
    }
    put(out, line->text + at, line->length - at);
    puts_(out, "\r\n");
}

static void property(Text *out, const char *name, const char *value, int escape) {
    Text line = {0};
    puts_(&line, name);
    puts_(&line, ":");
    if (escape) escaped(&line, value);
    else puts_(&line, value);
    line_out(out, &line);
    free(line.text);
}

static uint64_t fnv(uint64_t h, const char *s) {
    for (; *s; s++) h = (h ^ (unsigned char)*s) * 1099511628211ULL;
    return h;
}

/* save diary to "diary.ics": a list of appointments, as a calendar */
__declspec(dllexport) int alk_tm_calendar_save(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const List *list = (const List *)(intptr_t)values[0];
    const char *path = tm_text_of(values[1]);
    Text out = {0};
    char stamp[32], when[48], field[64];
#ifdef _WIN32
    SYSTEMTIME now;
    GetSystemTime(&now);
    snprintf(stamp, sizeof stamp, "%04d%02d%02dT%02d%02d%02dZ", now.wYear, now.wMonth, now.wDay, now.wHour,
             now.wMinute, now.wSecond);
#else
    time_t seconds = time(NULL);
    struct tm now;
    gmtime_r(&seconds, &now);
    snprintf(stamp, sizeof stamp, "%04d%02d%02dT%02d%02d%02dZ", now.tm_year + 1900, now.tm_mon + 1, now.tm_mday,
             now.tm_hour, now.tm_min, now.tm_sec > 59 ? 59 : now.tm_sec);
#endif
    puts_(&out, "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Alankar//Alankar calendar//EN\r\nCALSCALE:GREGORIAN\r\n");
    for (int64_t i = 0; i < list->length; i++) {
        const int64_t *r = (const int64_t *)(intptr_t)list->items[i];
        const char *starts = tm_text_of(r[STARTS]), *ends = tm_text_of(r[ENDS]), *repeats = tm_text_of(r[REPEATS]);
        int y, m, d;
        int start_minute = *starts ? tm_parse_time_of_day(starts) : -1;
        int end_minute = *ends ? (!strcmp(ends, "24:00") ? 1440 : tm_parse_time_of_day(ends)) : -1;
        char day_words[48];
        tm_date_words(r[DAY], day_words, sizeof day_words);
        if (*starts && start_minute < 0) {
            free(out.text);
            return tm_fail(problem, alloc, "The appointment \"%s\" on %s starts at \"%s\", which isn't a time of day "
                           "(write it like \"09:30\").", tm_text_of(r[NAME]), day_words, starts);
        }
        if (*ends && end_minute < 0) {
            free(out.text);
            return tm_fail(problem, alloc, "The appointment \"%s\" on %s ends at \"%s\", which isn't a time of day "
                           "(write it like \"10:30\").", tm_text_of(r[NAME]), day_words, ends);
        }
        if (r[LAST_DAY] < r[DAY]) {
            free(out.text);
            return tm_fail(problem, alloc, "The appointment \"%s\" ends on a day before it starts.", tm_text_of(r[NAME]));
        }
        puts_(&out, "BEGIN:VEVENT\r\n");
        uint64_t h = fnv(fnv(fnv(1469598103934665603ULL, tm_text_of(r[NAME])), starts), day_words);
        snprintf(field, sizeof field, "%016llx-%lld@alankar", (unsigned long long)h, (long long)i);
        property(&out, "UID", field, 0);
        property(&out, "DTSTAMP", stamp, 0);
        if (start_minute < 0) {
            tm_civil(r[DAY], &y, &m, &d);
            snprintf(when, sizeof when, "%04d%02d%02d", y, m, d);
            property(&out, "DTSTART;VALUE=DATE", when, 0);
            tm_civil(r[LAST_DAY] + 1, &y, &m, &d);
            snprintf(when, sizeof when, "%04d%02d%02d", y, m, d);
            property(&out, "DTEND;VALUE=DATE", when, 0);
        } else {
            tm_civil(r[DAY], &y, &m, &d);
            snprintf(when, sizeof when, "%04d%02d%02dT%02d%02d00", y, m, d, start_minute / 60, start_minute % 60);
            property(&out, "DTSTART", when, 0);
            if (end_minute >= 0) {
                int64_t end_day = r[LAST_DAY] + end_minute / 1440;
                tm_civil(end_day, &y, &m, &d);
                snprintf(when, sizeof when, "%04d%02d%02dT%02d%02d00", y, m, d, end_minute % 1440 / 60,
                         end_minute % 60);
                property(&out, "DTEND", when, 0);
            }
        }
        property(&out, "SUMMARY", tm_text_of(r[NAME]), 1);
        if (*tm_text_of(r[PLACE])) property(&out, "LOCATION", tm_text_of(r[PLACE]), 1);
        if (*tm_text_of(r[NOTES])) property(&out, "DESCRIPTION", tm_text_of(r[NOTES]), 1);
        if (*repeats) {
            Text rule = {0};
            if (!rule_from_words(repeats, &rule)) {
                free(rule.text), free(out.text);
                return tm_fail(problem, alloc, "The appointment \"%s\" repeats \"%s\", which isn't a way repeats are "
                               "written here (\"every week\", \"every month on the third Monday\", ...).",
                               tm_text_of(r[NAME]), repeats);
            }
            property(&out, "RRULE", rule.text, 0);
            free(rule.text);
        }
        puts_(&out, "END:VEVENT\r\n");
    }
    puts_(&out, "END:VCALENDAR\r\n");
#ifndef _WIN32
    FILE *file = fopen(path, "wb");
    if (!file) {
        int why = errno;
        free(out.text);
        return tm_fail(problem, alloc, "The calendar \"%s\" couldn't be saved%s.", path,
                       why == ENOENT || why == ENOTDIR ? ": its folder isn't there"
                       : why == EACCES || why == EPERM || why == EROFS ? ": that place can't be written to"
                       : why == EISDIR ? ": a folder has that name" : "");
    }
    size_t wrote = fwrite(out.text, 1, out.length, file);
    int closed = fclose(file);
    free(out.text);
    if (wrote != out.length || closed != 0)
        return tm_fail(problem, alloc, "The calendar \"%s\" couldn't be saved whole: the disk may be full.", path);
    return 0;
#else
    wchar_t *wide = tm_wide(path);
    HANDLE file = CreateFileW(wide, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    free(wide);
    if (file == INVALID_HANDLE_VALUE) {
        DWORD why = GetLastError();
        free(out.text);
        return tm_fail(problem, alloc, "The calendar \"%s\" couldn't be saved%s.", path,
                       why == ERROR_PATH_NOT_FOUND ? ": its folder isn't there"
                       : why == ERROR_SHARING_VIOLATION ? ": it is open in another program"
                       : why == ERROR_ACCESS_DENIED ? ": that place can't be written to" : "");
    }
    DWORD wrote = 0;
    WriteFile(file, out.text, (DWORD)out.length, &wrote, NULL);
    CloseHandle(file);
    free(out.text);
    return 0;
#endif
}
