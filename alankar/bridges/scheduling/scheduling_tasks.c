/* The time and scheduling pillar: steps that still run after the computer restarts, with Windows' own Task
   Scheduler.

   'every day at 9am, even after a restart:' doesn't wait inside the program. When the program runs, it puts a task in
   Task Scheduler's folder \Alankar, named after the program and the schedule's number ("daily_reminder 1"), and
   says so; Task Scheduler then starts the program at those times (and as soon as it can, if the computer was off
   then), told which schedule is due ('--alankar-scheduled 1'). Run that way the program does only those steps, with
   no window, and ends. Each time the program runs normally its tasks are made again as it now says (and any it no
   longer has are removed); 'cancel this program's schedules' removes them all, and so does 'alankar schedules remove
   daily_reminder'.

   The task starts alankar-scheduled.exe (put next to the program when it is built), a few lines of C with no window
   of its own, which starts the program with no window either: so nothing flashes up on the screen. Tasks run as the
   person who set them up, only while they are signed in (a notification needs someone to see it), with no
   administrator rights. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <shellapi.h>
#ifndef _MSC_VER
#include <initguid.h>   /* (MinGW-w64: the Task Scheduler's GUIDs are defined here, from its header; Microsoft's
                           taskschd.lib, which holds them for Microsoft's compiler, isn't needed) */
#endif
#include <taskschd.h>
#else
/* On Linux: systemd's user timers instead (scheduling_timers_linux.c, included below) */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <wctype.h>

#include "scheduling.h"

#define FOLDER L"\\Alankar"
#define LAUNCHER L"alankar-scheduled.exe"

enum { EVERY = 1, DAILY, WEEKLY, MONTHLY_NTH, MONTHLY_DAY, ONCE_IN, ONCE_ON };

static const char *const ORDINALS[] = {"last", "first", "second", "third", "fourth"};

/* --- what the program is called, and where it is ---------------------------------------------------------------- */

#ifdef _WIN32
static void program_path(wchar_t *path) { GetModuleFileNameW(NULL, path, MAX_PATH); }

static void program_stem(wchar_t *stem) {  /* daily_reminder */
    wchar_t path[MAX_PATH], *base, *dot;
    program_path(path);
    base = wcsrchr(path, L'\\') ? wcsrchr(path, L'\\') + 1 : path;
    if ((dot = wcsrchr(base, L'.')) != NULL) *dot = 0;
    wcsncpy(stem, base, MAX_PATH - 1);
    stem[MAX_PATH - 1] = 0;
}

/* --- a scheduled run -------------------------------------------------------------------------------------------- */

/* Was this program started by Task Scheduler? Then: which schedule is due (from 1); otherwise 0. */
__declspec(dllexport) int alk_tm_scheduled_run(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem, (void)alloc;
    int n = 0;
    wchar_t **words = CommandLineToArgvW(GetCommandLineW(), &n);
    *answer = 0;
    for (int i = 1; words && i + 1 < n; i++)
        if (!wcscmp(words[i], L"--alankar-scheduled")) *answer = _wtoi(words[i + 1]);
    LocalFree(words);
    return 0;
}
#endif

/* --- in words ------------------------------------------------------------------------------------------------- */

static void describe(int kind, int64_t a, int64_t b, int minute, char *out, size_t size) {
    char time[16], date[48];
    tm_time_words(minute, time, sizeof time);
    switch (kind) {
        case DAILY:
            snprintf(out, size, "every day at %s", time);
            break;
        case WEEKLY: {
            char days[200] = "";
            if (a == 0x1F) strcpy(days, "weekday");
            else if (a == 0x60) strcpy(days, "Saturday and Sunday");
            else
                for (int d = 0; d < 7; d++)
                    if (a >> d & 1) {
                        if (days[0]) strcat(days, " and ");
                        strcat(days, TM_WEEKDAYS[d]);
                    }
            snprintf(out, size, "every %s at %s", days, time);
            break;
        }
        case MONTHLY_NTH:
            snprintf(out, size, "on the %s %s of each month at %s", ORDINALS[a < 0 ? 0 : a], TM_WEEKDAYS[b], time);
            break;
        case MONTHLY_DAY: {
            const char *th = a % 10 == 1 && a != 11 ? "st" : a % 10 == 2 && a != 12 ? "nd" : a % 10 == 3 && a != 13
                             ? "rd" : "th";
            snprintf(out, size, "on the %lld%s of each month at %s", (long long)a, th, time);
            break;
        }
        case ONCE_ON:
            tm_date_words(a, date, sizeof date);
            snprintf(out, size, "on %s at %s", date, time);
            break;
        case ONCE_IN: {
            int64_t at = tm_now_wall() + a;
            tm_date_words(at / DAY_MS, date, sizeof date);
            tm_time_words((int)(at % DAY_MS / MINUTE_MS), time, sizeof time);
            snprintf(out, size, "once, on %s at %s", date, time);
            break;
        }
        default:
            snprintf(out, size, "now and then");
    }
}

#ifndef _WIN32
#include "scheduling_timers_linux.c"
#else
/* --- the task, written as Task Scheduler's XML ------------------------------------------------------------------ */

typedef struct {
    wchar_t *text;
    size_t length, room;
} Wide;

static void add(Wide *w, const wchar_t *s) {
    size_t n = wcslen(s);
    if (w->length + n + 1 > w->room) {
        w->room = (w->length + n + 1) * 2;
        w->text = (wchar_t *)realloc(w->text, w->room * sizeof(wchar_t));
    }
    wmemcpy(w->text + w->length, s, n + 1);
    w->length += n;
}

static void addf(Wide *w, const wchar_t *format, ...) {
    wchar_t buffer[2048];
    va_list args;
    va_start(args, format);
    _vsnwprintf(buffer, 2047, format, args);
    va_end(args);
    buffer[2047] = 0;
    add(w, buffer);
}

static void add_escaped(Wide *w, const wchar_t *s) {
    for (; *s; s++) {
        wchar_t one[2] = {*s, 0};
        add(w, *s == L'&' ? L"&amp;" : *s == L'<' ? L"&lt;" : *s == L'>' ? L"&gt;" : *s == L'"' ? L"&quot;" : one);
    }
}

static void boundary(Wide *w, const wchar_t *tag, int64_t wall) {
    int y, m, d;
    tm_civil(wall / DAY_MS, &y, &m, &d);
    int64_t in_day = wall % DAY_MS;
    addf(w, L"<%ls>%04d-%02d-%02dT%02d:%02d:%02d</%ls>", tag, y, m, d, (int)(in_day / 3600000),
         (int)(in_day / 60000 % 60), (int)(in_day / 1000 % 60), tag);
}

static const wchar_t *const DAY_TAGS[7] = {L"Monday", L"Tuesday", L"Wednesday", L"Thursday", L"Friday", L"Saturday",
                                           L"Sunday"};
static const wchar_t *const MONTH_TAGS[12] = {L"January", L"February", L"March", L"April", L"May", L"June", L"July",
                                              L"August", L"September", L"October", L"November", L"December"};

static void months(Wide *w) {
    add(w, L"<Months>");
    for (int i = 0; i < 12; i++) addf(w, L"<%ls/>", MONTH_TAGS[i]);
    add(w, L"</Months>");
}

static void days_of_week(Wide *w, int64_t mask) {
    add(w, L"<DaysOfWeek>");
    for (int d = 0; d < 7; d++)
        if (mask >> d & 1) addf(w, L"<%ls/>", DAY_TAGS[d]);
    add(w, L"</DaysOfWeek>");
}

static wchar_t *task_xml(int kind, int64_t a, int64_t b, int minute, int number, const char *words) {
    Wide w = {0};
    wchar_t path[MAX_PATH], folder[MAX_PATH], launcher[MAX_PATH], here[MAX_PATH], *slash;
    program_path(path);
    wcscpy(folder, path);
    if ((slash = wcsrchr(folder, L'\\')) != NULL) slash[0] = 0;
    swprintf(launcher, MAX_PATH, L"%ls\\%ls", folder, LAUNCHER);
    GetCurrentDirectoryW(MAX_PATH, here);
    wchar_t *said = tm_wide(words), stem[MAX_PATH];
    program_stem(stem);
    int64_t today = tm_now_wall() / DAY_MS * DAY_MS;
    add(&w, L"<?xml version=\"1.0\" encoding=\"UTF-16\"?>"
            L"<Task version=\"1.2\" xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\">"
            L"<RegistrationInfo><Author>Alankar</Author><Description>");
    add_escaped(&w, said);
    add(&w, L", from the Alankar program ");
    add_escaped(&w, path);
    add(&w, L". Remove it with: alankar schedules remove ");
    add_escaped(&w, stem);
    add(&w, L"</Description></RegistrationInfo><Triggers>");
    switch (kind) {
        case ONCE_IN:
        case ONCE_ON: {
            int64_t at = kind == ONCE_IN ? tm_now_wall() + a : a * DAY_MS + minute * MINUTE_MS;
            add(&w, L"<TimeTrigger>");
            boundary(&w, L"StartBoundary", at);
            boundary(&w, L"EndBoundary", at + 7 * DAY_MS);  /* (if the computer was off: up to a week late) */
            add(&w, L"<Enabled>true</Enabled></TimeTrigger>");
            break;
        }
        default:
            add(&w, L"<CalendarTrigger>");
            boundary(&w, L"StartBoundary", today + minute * MINUTE_MS);
            add(&w, L"<Enabled>true</Enabled>");
            if (kind == DAILY) {
                add(&w, L"<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>");
            } else if (kind == WEEKLY) {
                add(&w, L"<ScheduleByWeek><WeeksInterval>1</WeeksInterval>");
                days_of_week(&w, a);
                add(&w, L"</ScheduleByWeek>");
            } else if (kind == MONTHLY_NTH) {
                add(&w, L"<ScheduleByMonthDayOfWeek><Weeks>");
                if (a < 0) add(&w, L"<Week>Last</Week>");
                else addf(&w, L"<Week>%d</Week>", (int)a);
                add(&w, L"</Weeks>");
                days_of_week(&w, 1LL << b);
                months(&w);
                add(&w, L"</ScheduleByMonthDayOfWeek>");
            } else {
                addf(&w, L"<ScheduleByMonth><DaysOfMonth><Day>%d</Day></DaysOfMonth>", (int)a);
                months(&w);
                add(&w, L"</ScheduleByMonth>");
            }
            add(&w, L"</CalendarTrigger>");
    }
    add(&w, L"</Triggers><Principals><Principal id=\"Author\"><LogonType>InteractiveToken</LogonType>"
            L"<RunLevel>LeastPrivilege</RunLevel></Principal></Principals><Settings>"
            L"<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
            L"<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
            L"<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>"
            L"<StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>"
            L"<IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>"
            L"<AllowStartOnDemand>true</AllowStartOnDemand><Enabled>true</Enabled><Hidden>false</Hidden>"
            L"<RunOnlyIfIdle>false</RunOnlyIfIdle><WakeToRun>false</WakeToRun>"
            L"<ExecutionTimeLimit>PT1H</ExecutionTimeLimit>");
    if (kind == ONCE_IN || kind == ONCE_ON) add(&w, L"<DeleteExpiredTaskAfter>PT0S</DeleteExpiredTaskAfter>");
    add(&w, L"</Settings><Actions Context=\"Author\"><Exec><Command>");
    add_escaped(&w, launcher);
    add(&w, L"</Command><Arguments>\"");
    add_escaped(&w, path);
    addf(&w, L"\" --alankar-scheduled %d</Arguments><WorkingDirectory>", number);
    add_escaped(&w, here);
    add(&w, L"</WorkingDirectory></Exec></Actions></Task>");
    free(said);
    return w.text;
}

/* --- Task Scheduler itself -------------------------------------------------------------------------------------- */

static ITaskService *connect(char **problem, Alloc alloc, int *failed) {
    HRESULT started = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    (void)started;  /* (already started, perhaps another way: that is fine) */
    ITaskService *service = NULL;
    HRESULT h = CoCreateInstance(&CLSID_TaskScheduler, NULL, CLSCTX_INPROC_SERVER, &IID_ITaskService,
                                 (void **)&service);
    VARIANT none;
    VariantInit(&none);
    if (SUCCEEDED(h)) h = ITaskService_Connect(service, none, none, none, none);
    if (FAILED(h)) {
        if (service) ITaskService_Release(service);
        *failed = tm_fail(problem, alloc, "Windows Task Scheduler couldn't be reached (error 0x%08lX), so the "
                          "schedule couldn't be kept after a restart.", (unsigned long)h);
        return NULL;
    }
    return service;
}

static ITaskFolder *our_folder(ITaskService *service, int make) {
    ITaskFolder *folder = NULL, *root = NULL;
    BSTR name = SysAllocString(FOLDER);
    if (FAILED(ITaskService_GetFolder(service, name, &folder)) && make) {
        BSTR top = SysAllocString(L"\\");
        if (SUCCEEDED(ITaskService_GetFolder(service, top, &root))) {
            VARIANT none;
            VariantInit(&none);
            ITaskFolder_CreateFolder(root, name, none, &folder);
            ITaskFolder_Release(root);
        }
        SysFreeString(top);
    }
    SysFreeString(name);
    return folder;
}

/* This program's tasks: "daily_reminder 1", "daily_reminder 2", ...; for each, its number. */
static int our_tasks(ITaskFolder *folder, int *numbers, wchar_t names[][MAX_PATH], int most) {
    wchar_t stem[MAX_PATH];
    program_stem(stem);
    size_t stem_length = wcslen(stem);
    IRegisteredTaskCollection *tasks = NULL;
    int found = 0;
    if (FAILED(ITaskFolder_GetTasks(folder, TASK_ENUM_HIDDEN, &tasks))) return 0;
    LONG n = 0;
    IRegisteredTaskCollection_get_Count(tasks, &n);
    for (LONG i = 1; i <= n && found < most; i++) {
        VARIANT at;
        VariantInit(&at);
        at.vt = VT_I4, at.lVal = i;
        IRegisteredTask *task = NULL;
        if (FAILED(IRegisteredTaskCollection_get_Item(tasks, at, &task))) continue;
        BSTR name = NULL;
        IRegisteredTask_get_Name(task, &name);
        if (name && !_wcsnicmp(name, stem, stem_length) && name[stem_length] == L' ') {
            const wchar_t *rest = name + stem_length + 1;
            int digits = *rest != 0;
            for (const wchar_t *c = rest; *c; c++) digits &= iswdigit(*c) != 0;
            if (digits) {
                numbers[found] = _wtoi(rest);
                wcsncpy(names[found], name, MAX_PATH - 1);
                names[found][MAX_PATH - 1] = 0;
                found++;
            }
        }
        SysFreeString(name);
        IRegisteredTask_Release(task);
    }
    IRegisteredTaskCollection_Release(tasks);
    return found;
}

/* every day at 9am, even after a restart: (number, kind, a, b, minute) -> what was done, in words */
__declspec(dllexport) int alk_tm_keep(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int number = (int)values[0], kind = (int)values[1], minute = (int)values[4];
    char words[300];
    describe(kind, values[2], values[3], minute, words, sizeof words);
    if (kind == ONCE_ON && values[2] * DAY_MS + minute * MINUTE_MS <= tm_now_wall()) {
        char said[400];
        snprintf(said, sizeof said, "Not scheduled: %s has already gone by.", words);
        *answer = (int64_t)(intptr_t)tm_text(said, alloc);
        return 0;
    }
    wchar_t path[MAX_PATH], launcher[MAX_PATH], *slash;
    program_path(path);
    if ((slash = wcsrchr(path, L'\\')) != NULL) slash[0] = 0;
    swprintf(launcher, MAX_PATH, L"%ls\\%ls", path, LAUNCHER);
    if (GetFileAttributesW(launcher) == INVALID_FILE_ATTRIBUTES)
        return tm_fail(problem, alloc, "alankar-scheduled.exe isn't next to this program, so Task Scheduler couldn't "
                       "start it. Build the program again: 'alankar build' puts it there.");
    int failed = 0;
    ITaskService *service = connect(problem, alloc, &failed);
    if (!service) return failed;
    ITaskFolder *folder = our_folder(service, 1);
    if (!folder) {
        ITaskService_Release(service);
        return tm_fail(problem, alloc, "Task Scheduler's folder \\Alankar couldn't be made, so the schedule couldn't "
                       "be kept after a restart.");
    }
    wchar_t stem[MAX_PATH], task_name[MAX_PATH + 16];
    program_stem(stem);
    swprintf(task_name, MAX_PATH + 16, L"%ls %d", stem, number);
    wchar_t *xml = task_xml(kind, values[2], values[3], minute, number, words);
    BSTR name = SysAllocString(task_name), text = SysAllocString(xml);
    VARIANT none;
    VariantInit(&none);
    IRegisteredTask *task = NULL;
    HRESULT h = ITaskFolder_RegisterTask(folder, name, text, TASK_CREATE_OR_UPDATE, none, none,
                                        TASK_LOGON_INTERACTIVE_TOKEN, none, &task);
    if (task) IRegisteredTask_Release(task);
    SysFreeString(name), SysFreeString(text);
    free(xml);
    ITaskFolder_Release(folder);
    ITaskService_Release(service);
    if (FAILED(h))
        return tm_fail(problem, alloc, "Windows Task Scheduler didn't accept the schedule '%s' (error 0x%08lX).", words,
                       (unsigned long)h);
    char said[900], *named = tm_utf8(task_name, -1), *stem8 = tm_utf8(stem, -1);
    words[0] = (char)toupper((unsigned char)words[0]);
    snprintf(said, sizeof said, "%s, even after a restart: kept in Windows Task Scheduler as \"Alankar\\%s\" "
             "('alankar schedules' lists it; 'alankar schedules remove %s' removes it).", words, named, stem8);
    free(named), free(stem8);
    *answer = (int64_t)(intptr_t)tm_text(said, alloc);
    return 0;
}

/* After keeping a program's schedules: its tasks numbered beyond them (ones it no longer has) are removed. */
__declspec(dllexport) int alk_tm_keep_done(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    int failed = 0;
    ITaskService *service = connect(problem, alloc, &failed);
    if (!service) return failed;
    ITaskFolder *folder = our_folder(service, 0);
    if (folder) {
        int numbers[256];
        static wchar_t names[256][MAX_PATH];
        int n = our_tasks(folder, numbers, names, 256);
        for (int i = 0; i < n; i++)
            if (numbers[i] > values[0] || numbers[i] < 1) {
                BSTR name = SysAllocString(names[i]);
                ITaskFolder_DeleteTask(folder, name, 0);
                SysFreeString(name);
            }
        ITaskFolder_Release(folder);
    }
    ITaskService_Release(service);
    return 0;
}

/* cancel this program's schedules: what was done, in words */
__declspec(dllexport) int alk_tm_cancel(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    int failed = 0, removed = 0;
    ITaskService *service = connect(problem, alloc, &failed);
    if (!service) return failed;
    ITaskFolder *folder = our_folder(service, 0);
    if (folder) {
        int numbers[256];
        static wchar_t names[256][MAX_PATH];
        int n = our_tasks(folder, numbers, names, 256);
        for (int i = 0; i < n; i++) {
            BSTR name = SysAllocString(names[i]);
            removed += SUCCEEDED(ITaskFolder_DeleteTask(folder, name, 0));
            SysFreeString(name);
        }
        ITaskFolder_Release(folder);
    }
    ITaskService_Release(service);
    wchar_t stem[MAX_PATH];
    program_stem(stem);
    char said[600], *stem8 = tm_utf8(stem, -1);
    if (removed)
        snprintf(said, sizeof said, "Removed %d schedule%s of %s from Windows Task Scheduler.", removed,
                 removed == 1 ? "" : "s", stem8);
    else
        snprintf(said, sizeof said, "%s had no schedules in Windows Task Scheduler.", stem8);
    free(stem8);
    *answer = (int64_t)(intptr_t)tm_text(said, alloc);
    return 0;
}
#endif
