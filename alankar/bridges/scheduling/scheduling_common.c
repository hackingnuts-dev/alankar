/* The time and scheduling pillar: what its other files share. Values given and made, text in UTF-8 and UTF-16,
   dates (days since 1 January 1970, in the Gregorian calendar, worked out as Howard Hinnant's well-known civil-date
   algorithms do), times of day, and the local clock. Also 'the third Monday of the month of d' and 'the time of day
   in "9:30pm"'. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>  /* (on Linux: the clock from clock_gettime, the local time from localtime_r) */
#endif

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "scheduling.h"

const char *const TM_WEEKDAYS[7] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};
const char *const TM_MONTHS[12] = {"January", "February", "March", "April", "May", "June", "July", "August",
                                   "September", "October", "November", "December"};

char *tm_text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

int tm_fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[2000];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = tm_text(said, alloc);
    return 1;
}

List *tm_list(int64_t capacity, Alloc alloc) {
    List *list = (List *)alloc(sizeof(List));
    list->length = 0;
    list->capacity = capacity > 4 ? capacity : 4;
    list->items = (int64_t *)alloc(list->capacity * 8);
    return list;
}

void tm_push(List *list, int64_t item, Alloc alloc) {
    if (list->length == list->capacity) {
        int64_t *bigger = (int64_t *)alloc(list->capacity * 2 * 8);
        memcpy(bigger, list->items, (size_t)list->length * 8);
        list->items = bigger;
        list->capacity *= 2;
    }
    list->items[list->length++] = item;
}

wchar_t *tm_wide(const char *utf8) {
    int n = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, NULL, 0);
    wchar_t *wide = (wchar_t *)malloc((size_t)(n > 0 ? n : 1) * sizeof(wchar_t));
    if (n <= 0 || !MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wide, n)) wide[0] = 0;
    return wide;
}

char *tm_utf8(const wchar_t *wide, int length) {
    int n = WideCharToMultiByte(CP_UTF8, 0, wide, length, NULL, 0, NULL, NULL);
    char *out = (char *)malloc((size_t)(n > 0 ? n : 0) + 1);
    if (n > 0) WideCharToMultiByte(CP_UTF8, 0, wide, length, out, n, NULL, NULL);
    out[n > 0 ? n : 0] = 0;
    return out;
}

/* --- dates ------------------------------------------------------------------------------------------------------ */

int64_t tm_days(int year, int month, int day) {
    int64_t y = year - (month <= 2);
    int64_t era = (y >= 0 ? y : y - 399) / 400;
    int64_t yoe = y - era * 400;
    int64_t doy = (153 * (month + (month > 2 ? -3 : 9)) + 2) / 5 + day - 1;
    int64_t doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

void tm_civil(int64_t days, int *year, int *month, int *day) {
    int64_t z = days + 719468;
    int64_t era = (z >= 0 ? z : z - 146096) / 146097;
    int64_t doe = z - era * 146097;
    int64_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    int64_t y = yoe + era * 400;
    int64_t doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    int64_t mp = (5 * doy + 2) / 153;
    *day = (int)(doy - (153 * mp + 2) / 5 + 1);
    *month = (int)(mp < 10 ? mp + 3 : mp - 9);
    *year = (int)(y + (*month <= 2));
}

int tm_weekday(int64_t days) {
    int64_t w = (days + 3) % 7;  /* (1 January 1970 was a Thursday) */
    return (int)(w < 0 ? w + 7 : w);
}

int tm_month_length(int year, int month) {
    static const int lengths[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    int leap = (year % 4 == 0 && year % 100 != 0) || year % 400 == 0;
    return lengths[month - 1] + (month == 2 && leap);
}

int64_t tm_nth_weekday(int year, int month, int n, int weekday) {
    if (n > 0) {
        int64_t first = tm_days(year, month, 1);
        int64_t day = first + (weekday - tm_weekday(first) + 7) % 7 + 7 * (n - 1);
        return day < first + tm_month_length(year, month) ? day : TM_NO_DAY;
    }
    int64_t last = tm_days(year, month, tm_month_length(year, month));
    return last - (tm_weekday(last) - weekday + 7) % 7;
}

void tm_date_words(int64_t days, char *out, size_t size) {
    int y, m, d;
    tm_civil(days, &y, &m, &d);
    snprintf(out, size, "%d %s %d", d, TM_MONTHS[m - 1], y);
}

/* --- the clock -------------------------------------------------------------------------------------------------- */

#ifdef _WIN32
int64_t tm_now_wall(void) {
    SYSTEMTIME t;
    GetLocalTime(&t);
    return tm_days(t.wYear, t.wMonth, t.wDay) * DAY_MS + t.wHour * 3600000LL + t.wMinute * MINUTE_MS +
           t.wSecond * 1000LL + t.wMilliseconds;
}

int64_t tm_now_steady(void) {
    static LARGE_INTEGER frequency;
    LARGE_INTEGER now;
    if (!frequency.QuadPart) QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&now);
    return (int64_t)(now.QuadPart / frequency.QuadPart * 1000 + now.QuadPart % frequency.QuadPart * 1000 /
                     frequency.QuadPart);
}
#else
int64_t tm_now_wall(void) {
    struct timespec now;
    struct tm t;
    clock_gettime(CLOCK_REALTIME, &now);
    time_t seconds = now.tv_sec;
    localtime_r(&seconds, &t);
    return tm_days(t.tm_year + 1900, t.tm_mon + 1, t.tm_mday) * DAY_MS + t.tm_hour * 3600000LL +
           t.tm_min * MINUTE_MS + (t.tm_sec > 59 ? 59 : t.tm_sec) * 1000LL + now.tv_nsec / 1000000;
}

int64_t tm_now_steady(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}
#endif

static const char *skip_spaces(const char *s) {
    while (*s == ' ' || *s == '\t') s++;
    return s;
}

int tm_parse_time_of_day(const char *text) {
    char lower[64];
    size_t n = 0;
    for (const char *s = skip_spaces(text); *s && n + 1 < sizeof lower; s++) lower[n++] = (char)tolower((unsigned char)*s);
    while (n && lower[n - 1] == ' ') n--;
    lower[n] = 0;
    if (!strcmp(lower, "noon") || !strcmp(lower, "midday")) return 12 * 60;
    if (!strcmp(lower, "midnight")) return 0;
    const char *s = lower;
    if (!isdigit((unsigned char)*s)) return -1;
    int hours = 0, minutes = 0, digits = 0;
    while (isdigit((unsigned char)*s) && digits < 2) hours = hours * 10 + (*s++ - '0'), digits++;
    if (*s == ':' || *s == '.') {
        s++;
        if (!isdigit((unsigned char)s[0]) || !isdigit((unsigned char)s[1])) return -1;
        minutes = (s[0] - '0') * 10 + (s[1] - '0');
        s += 2;
    }
    s = skip_spaces(s);
    int half = 0;  /* 1 am, 2 pm */
    if (!strcmp(s, "am") || !strcmp(s, "a.m.")) half = 1;
    else if (!strcmp(s, "pm") || !strcmp(s, "p.m.")) half = 2;
    else if (!strcmp(s, "o'clock") || !strcmp(s, "oclock")) half = 0;
    else if (*s) return -1;
    if (minutes > 59) return -1;
    if (half) {
        if (hours < 1 || hours > 12) return -1;
        hours = hours % 12 + (half == 2 ? 12 : 0);
    } else if (hours > 23) {
        return -1;
    }
    return hours * 60 + minutes;
}

void tm_time_words(int minutes, char *out, size_t size) {
    snprintf(out, size, "%02d:%02d", minutes / 60, minutes % 60);
}

/* --- values for the program ------------------------------------------------------------------------------------- */

/* the time of day in "9:30pm": minutes since midnight (what 'every day at time:' is given when the time is text) */
__declspec(dllexport) int alk_tm_time_of_day(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int minutes = tm_parse_time_of_day(tm_text_of(values[0]));
    if (minutes < 0)
        return tm_fail(problem, alloc, "\"%s\" isn't a time of day. Write it like 9am, 9:30pm, 21:30 or noon.",
                       tm_text_of(values[0]));
    *answer = minutes;
    return 0;
}

/* the third Monday of the month of d (n: 1 to 5, or -1 for the last; weekday: 0 Monday) */
__declspec(dllexport) int alk_tm_nth_weekday(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int y, m, d;
    tm_civil(values[2], &y, &m, &d);
    int64_t found = tm_nth_weekday(y, m, (int)values[0], (int)values[1]);
    static const char *const nth[] = {"", "first", "second", "third", "fourth", "fifth"};
    if (values[0] < -1 || values[0] == 0 || values[0] > 5 || values[1] < 0 || values[1] > 6)
        return tm_fail(problem, alloc, "There is no such day of a month.");
    if (found == TM_NO_DAY)
        return tm_fail(problem, alloc, "%s %d has no %s %s.", TM_MONTHS[m - 1], y, nth[values[0]],
                       TM_WEEKDAYS[values[1]]);
    *answer = found;
    return 0;
}
