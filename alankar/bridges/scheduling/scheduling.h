/* What the time and scheduling pillar's C files share: how values are given and made, dates (days since 1 January
   1970, as Alankar keeps them), times of day (minutes since midnight), and the local clock. */

#ifndef ALANKAR_SCHEDULING_H
#define ALANKAR_SCHEDULING_H

#include <stddef.h>
#include <stdint.h>
#include <wchar.h>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

#define DAY_MS 86400000LL
#define MINUTE_MS 60000LL

char *tm_text(const char *s, Alloc alloc);
int tm_fail(char **problem, Alloc alloc, const char *format, ...);
List *tm_list(int64_t capacity, Alloc alloc);             /* empty; tm_push adds to it */
void tm_push(List *list, int64_t item, Alloc alloc);
wchar_t *tm_wide(const char *utf8);                       /* malloc'd */
char *tm_utf8(const wchar_t *wide, int length);           /* malloc'd; length -1: up to the 0 */
static inline const char *tm_text_of(int64_t value) { return (const char *)(intptr_t)value; }

/* --- dates ------------------------------------------------------------------------------------------------------- */
int64_t tm_days(int year, int month, int day);            /* days since 1 January 1970 */
void tm_civil(int64_t days, int *year, int *month, int *day);
int tm_weekday(int64_t days);                              /* 0 Monday ... 6 Sunday */
int tm_month_length(int year, int month);
/* the nth (1 to 5, or -1 for the last) weekday (0 Monday) of a month, or TM_NO_DAY if there isn't one (not -1: that
   is 31 December 1969, and every day before 1970 is below 0) */
#define TM_NO_DAY INT64_MIN
int64_t tm_nth_weekday(int year, int month, int n, int weekday);
void tm_date_words(int64_t days, char *out, size_t size); /* 15 March 2027 */

/* --- the clock --------------------------------------------------------------------------------------------------- */
int64_t tm_now_wall(void);       /* this computer's local time, as milliseconds since 1 January 1970 (wall clock) */
int64_t tm_now_steady(void);     /* milliseconds that keep counting evenly, whatever the clock says */
/* a time of day, written as people do (9am, 9:30pm, 21:05, noon, midnight): minutes since midnight, or -1 */
int tm_parse_time_of_day(const char *text);
void tm_time_words(int minutes, char *out, size_t size);  /* 09:30 */

extern const char *const TM_WEEKDAYS[7];                  /* Monday ... Sunday */
extern const char *const TM_MONTHS[12];                   /* January ... December */

#endif
