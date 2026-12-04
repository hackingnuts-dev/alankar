// The time and scheduling speed test, in C++: the same work as bench/scheduling.alk, done the same way. Calendars are
// read and written by Alankar's own C (alankar/bridges/scheduling), so this calls the very same C functions, with the
// same values (numbers turned into text the same way). What it measures is what the Alankar language adds around
// that work. It prints each kind's time for one, in milliseconds, then what the work made: the appointments as
// written, the appointments worked out in a year, and the sum of the days from each month's third Monday to its last
// Friday.

#include <windows.h>

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <initializer_list>

extern "C" {
#include "scheduling.h"
int alk_tm_appointment(const int64_t *, int64_t *, char **, Alloc);
int alk_tm_calendar_save(const int64_t *, int64_t *, char **, Alloc);
int alk_tm_calendar_read(const int64_t *, int64_t *, char **, Alloc);
int alk_tm_nth_weekday(const int64_t *, int64_t *, char **, Alloc);
}

static void *allocate(int64_t size) { return malloc((size_t)size); }

static int64_t T(const char *text) { return (int64_t)(intptr_t)text; }

static char *copy(const std::string &s) {
    char *out = (char *)malloc(s.size() + 1);
    memcpy(out, s.c_str(), s.size() + 1);
    return out;
}

static void call(int (*f)(const int64_t *, int64_t *, char **, Alloc), std::initializer_list<int64_t> given,
                 int64_t *answer = nullptr) {
    int64_t values[8], ignored = 0;  // (on the stack, as Alankar passes them)
    size_t i = 0;
    for (int64_t v : given) values[i++] = v;
    char *problem = nullptr;
    if (f(values, answer ? answer : &ignored, &problem, allocate)) {
        fprintf(stderr, "%s\n", problem ? problem : "failed");
        exit(1);
    }
}

static void push(List *l, int64_t item) {
    if (l->length == l->capacity) {
        l->capacity = l->capacity ? l->capacity * 2 : 8;
        l->items = (int64_t *)realloc(l->items, sizeof(int64_t) * (size_t)l->capacity);
    }
    l->items[l->length++] = item;
}

static double now_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

int main() {
    const int64_t january_2027 = 20819, january_1900 = -25567;  // (days since 1 January 1970)
    const int64_t december_2027 = january_2027 + 364;

    double start = now_ms();
    for (int r = 0; r < 20; r++) {
        List *diary = (List *)calloc(1, sizeof(List));
        for (int64_t n = 1; n <= 500; n++) {
            int64_t day = january_2027 + n * 7 % 365;
            char *name = copy("Meeting " + std::to_string(n));
            int64_t made = 0;
            if (n % 10 == 0)
                call(alk_tm_appointment, {T(name), day, 570, 1 * 60, 0, T("Room 4"), T(""),
                                          T("every week on Monday and Wednesday, 10 times")}, &made);
            else if (n % 10 == 5)
                call(alk_tm_appointment, {T(name), day, 840, 45, 0, T(""), T(""),
                                          T("every month on the third Monday")}, &made);
            else
                call(alk_tm_appointment, {T(name), day, 660, 30, 0, T(""), T("Bring the figures"), T("")}, &made);
            push(diary, made);
        }
        call(alk_tm_calendar_save, {(int64_t)(intptr_t)diary, T("bench.ics")});
    }
    printf("make %.15g\n", (now_ms() - start) / 20);

    int64_t written = 0;
    start = now_ms();
    for (int r = 0; r < 20; r++) call(alk_tm_calendar_read, {T("bench.ics"), 0, 0, 0}, &written);
    printf("read %.15g\n", (now_ms() - start) / 20);

    int64_t everything = written;
    start = now_ms();
    for (int r = 0; r < 20; r++)
        call(alk_tm_calendar_read, {T("bench.ics"), january_2027, december_2027, 1}, &everything);
    printf("expand %.15g\n", (now_ms() - start) / 20);

    int64_t total = 0;
    start = now_ms();
    for (int r = 0; r < 20; r++) {
        total = 0;
        for (int64_t k = 0; k <= 2399; k++) {
            int64_t day = january_1900 + k * 30, third = 0, last = 0;
            call(alk_tm_nth_weekday, {3, 0, day}, &third);
            call(alk_tm_nth_weekday, {-1, 4, day}, &last);
            total += last - third;
        }
    }
    printf("dates %.15g\n", (now_ms() - start) / 20);

    printf("%lld\n%lld\n%lld\n", (long long)((List *)(intptr_t)written)->length,
           (long long)((List *)(intptr_t)everything)->length, (long long)total);
    return 0;
}
