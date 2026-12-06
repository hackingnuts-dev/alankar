/* The time and scheduling pillar: steps that run at set times while the program is running, and notifications.

   After a program's other steps, alk_tm_next waits for whichever of its schedules is due first ('every 5 seconds:',
   'every day at 9am:', 'every Monday at 6pm:', 'on the third Monday of each month at 10am:', 'on the 15th of each
   month at 9am:', 'in 10 minutes:', 'on 25 December 2026 at 8am:') and says which, so its steps run; it gives 0 when
   none is left (each 'in ...' and 'on <date>' runs once).

   Times of day follow this computer's own clock: a schedule missed while the computer was asleep runs as soon as it
   wakes, once, and the clock being changed (or summer time starting) moves them with it. 'every N seconds' counts
   time as it passes instead, whatever the clock says.

   A notification ('show a notification "Time for a walk"') is shown by Windows, in the corner of the screen and in
   its list of notifications, from a small icon of the program's own; the program waits for it to be seen (or for half
   a minute at most) before it ends. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include <shellapi.h>
#else
/* On Linux: waiting is nanosleep, which keeps time to the millisecond as it is (so there is no timer to make finer);
   notifications are scheduling_notify_linux.c's (over D-Bus), linked only into a program that shows one. */
#include <time.h>
typedef unsigned DWORD;
static void Sleep(DWORD ms) {
    struct timespec wait = {(time_t)(ms / 1000), (long)(ms % 1000) * 1000000L};
    while (nanosleep(&wait, &wait) != 0) {}
}
static void timeBeginPeriod(unsigned period) { (void)period; }
#endif

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "scheduling.h"

enum { EVERY = 1, DAILY, WEEKLY, MONTHLY_NTH, MONTHLY_DAY, ONCE_IN, ONCE_ON };

typedef struct {
    int kind, alive;
    int64_t a, b, minute;  /* EVERY, ONCE_IN: a is milliseconds; WEEKLY: a is the days (bit 0 Monday); MONTHLY_NTH:
                              a is which (1 to 4, -1 last), b the weekday; MONTHLY_DAY: a is the day; ONCE_ON: a is
                              the date */
    int64_t next;          /* when it is next due: steady milliseconds (EVERY, ONCE_IN) or wall-clock ones */
} Schedule;

static Schedule *schedules;
static int count, room;

static int steady(const Schedule *s) { return s->kind == EVERY || s->kind == ONCE_IN; }

/* The first time this calendar schedule is due after the wall-clock time `after`, or -1 if never. */
static int64_t due_after(const Schedule *s, int64_t after) {
    int64_t day = after / DAY_MS - (after < 0);
    int64_t at = s->minute * MINUTE_MS;
    switch (s->kind) {
        case DAILY:
        case WEEKLY:
            for (int k = 0; k <= 8; k++) {
                int64_t d = day + k;
                if (s->kind == WEEKLY && !(s->a >> tm_weekday(d) & 1)) continue;
                if (d * DAY_MS + at > after) return d * DAY_MS + at;
            }
            return -1;
        case MONTHLY_NTH:
        case MONTHLY_DAY: {
            int y, m, d;
            tm_civil(day, &y, &m, &d);
            for (int k = 0; k < 14 * 12; k++) {  /* (the 31st: up to the next month with one) */
                int64_t found = s->kind == MONTHLY_NTH ? tm_nth_weekday(y, m, (int)s->a, (int)s->b)
                                : s->a <= tm_month_length(y, m) ? tm_days(y, m, (int)s->a) : TM_NO_DAY;
                if (found != TM_NO_DAY && found * DAY_MS + at > after) return found * DAY_MS + at;
                if (++m > 12) m = 1, y++;
            }
            return -1;
        }
        case ONCE_ON:
            return s->a * DAY_MS + at > after ? s->a * DAY_MS + at : -1;
    }
    return -1;
}

/* every 5 seconds:, every day at 9am:, ... (kind, then what it needs: see Schedule; minute: the time of day) */
__declspec(dllexport) int alk_tm_add(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer, (void)problem, (void)alloc;
    if (count == room) {
        room = room ? room * 2 : 8;
        schedules = (Schedule *)realloc(schedules, (size_t)room * sizeof(Schedule));
    }
    Schedule *s = &schedules[count++];
    memset(s, 0, sizeof *s);
    s->kind = (int)values[0], s->a = values[1], s->b = values[2], s->minute = values[3];
    s->alive = 1;
    if (steady(s)) {
        s->next = tm_now_steady() + (s->a > 0 ? s->a : 1);
    } else {
        s->next = due_after(s, tm_now_wall());
        s->alive = s->next >= 0;  /* (a date gone by: never) */
    }
    return 0;
}

/* Waits for the first schedule due, and gives its number (from 1, in the order they were added); 0 if none is left. */
__declspec(dllexport) int alk_tm_next(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem, (void)alloc;
    static int fine;
    if (!fine) {
        timeBeginPeriod(1);  /* (so 'every 10 milliseconds' keeps time) */
        fine = 1;
    }
    fflush(stdout);
    for (;;) {
        int64_t wall = tm_now_wall(), clock = tm_now_steady();
        int first = -1;
        int64_t soonest = 0;
        for (int i = 0; i < count; i++) {
            if (!schedules[i].alive) continue;
            int64_t wait = schedules[i].next - (steady(&schedules[i]) ? clock : wall);
            if (first < 0 || wait < soonest) first = i, soonest = wait;
        }
        if (first < 0) {
            *answer = 0;
            return 0;
        }
        if (soonest > 0) {  /* (a calendar time is looked at again every quarter second: the clock may change) */
            Sleep((DWORD)(soonest < 250 || steady(&schedules[first]) ? (soonest < 60000 ? soonest : 60000) : 250));
            continue;
        }
        Schedule *s = &schedules[first];
        switch (s->kind) {
            case EVERY:
                s->next += s->a;
                if (s->next <= clock) s->next = clock + s->a;  /* (running late: not a burst to catch up) */
                break;
            case ONCE_IN:
            case ONCE_ON:
                s->alive = 0;
                break;
            default:
                s->next = due_after(s, s->next > wall ? s->next : wall);
                s->alive = s->next >= 0;
        }
        *answer = first + 1;
        return 0;
    }
}

/* --- notifications ---------------------------------------------------------------------------------------------- */

#ifdef _WIN32

#define SHOWN_MESSAGE (WM_APP + 1)
#define LONGEST_WAIT 30000

typedef struct {
    wchar_t title[64], text[256];
} Notice;

static HANDLE showing[64];
static int shown;

static LRESULT CALLBACK notice_window(HWND window, UINT message, WPARAM w, LPARAM l) {
    if (message == SHOWN_MESSAGE) {
        UINT what = LOWORD(l);
        if (what == NIN_BALLOONTIMEOUT || what == NIN_BALLOONUSERCLICK || what == NIN_BALLOONHIDE) PostQuitMessage(0);
        return 0;
    }
    if (message == WM_TIMER) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(window, message, w, l);
}

static void copy_wide(wchar_t *to, size_t room_for, const char *utf8) {
    wchar_t *wide = tm_wide(utf8);
    wcsncpy(to, wide, room_for - 1);
    to[room_for - 1] = 0;
    free(wide);
}

static DWORD WINAPI show_notice(void *given) {
    Notice *notice = (Notice *)given;
    static LONG registered;
    HINSTANCE self = GetModuleHandleW(NULL);
    if (!InterlockedExchange(&registered, 1)) {
        WNDCLASSW kind = {0};
        kind.lpfnWndProc = notice_window;
        kind.hInstance = self;
        kind.lpszClassName = L"AlankarNotification";
        RegisterClassW(&kind);
    }
    HWND window = CreateWindowExW(0, L"AlankarNotification", L"", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, self, NULL);
    NOTIFYICONDATAW icon = {0};
    icon.cbSize = sizeof icon;
    icon.hWnd = window;
    icon.uID = (UINT)GetCurrentThreadId();
    icon.uFlags = NIF_ICON | NIF_TIP | NIF_MESSAGE;
    icon.uCallbackMessage = SHOWN_MESSAGE;
    icon.hIcon = LoadIconW(self, MAKEINTRESOURCEW(1));
    if (!icon.hIcon) icon.hIcon = LoadIconW(NULL, (LPCWSTR)IDI_INFORMATION);
    wchar_t name[MAX_PATH], *base;
    GetModuleFileNameW(NULL, name, MAX_PATH);
    base = wcsrchr(name, L'\\') ? wcsrchr(name, L'\\') + 1 : name;
    wcsncpy(icon.szTip, base, 127);
    Shell_NotifyIconW(NIM_ADD, &icon);
    icon.uVersion = NOTIFYICON_VERSION_4;
    Shell_NotifyIconW(NIM_SETVERSION, &icon);
    icon.uFlags = NIF_INFO;
    wcsncpy(icon.szInfoTitle, notice->title, 63);
    wcsncpy(icon.szInfo, notice->text, 255);
    icon.dwInfoFlags = NIIF_INFO;
    Shell_NotifyIconW(NIM_MODIFY, &icon);
    SetTimer(window, 1, LONGEST_WAIT, NULL);
    MSG message;
    while (GetMessageW(&message, NULL, 0, 0) > 0) DispatchMessageW(&message);
    Shell_NotifyIconW(NIM_DELETE, &icon);
    DestroyWindow(window);
    free(notice);
    return 0;
}

static void wait_for_notices(void) {
    for (int i = 0; i < shown; i++) {
        WaitForSingleObject(showing[i], LONGEST_WAIT + 2000);
        CloseHandle(showing[i]);
    }
    shown = 0;
}

/* show a notification "Time for a walk" (titled the program's own name, or 'titled "Reminder"') */
__declspec(dllexport) int alk_tm_notify(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const char *title = tm_text_of(values[0]), *text = tm_text_of(values[1]);
    if (!*text) return tm_fail(problem, alloc, "A notification needs something to say: it was given empty text.");
    Notice *notice = (Notice *)calloc(1, sizeof(Notice));
    if (*title) {
        copy_wide(notice->title, 64, title);
    } else {  /* (the program's name, as its file is called) */
        wchar_t name[MAX_PATH], *base, *dot;
        GetModuleFileNameW(NULL, name, MAX_PATH);
        base = wcsrchr(name, L'\\') ? wcsrchr(name, L'\\') + 1 : name;
        if ((dot = wcsrchr(base, L'.')) != NULL) *dot = 0;
        wcsncpy(notice->title, base, 63);
    }
    copy_wide(notice->text, 256, text);
    static int waiting;
    if (!waiting) {
        atexit(wait_for_notices);
        waiting = 1;
    }
    if (shown == 64) wait_for_notices();
    showing[shown++] = CreateThread(NULL, 0, show_notice, notice, 0, NULL);
    return 0;
}
#endif
