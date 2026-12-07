/* Safe changes to the computer: the power plan, the power mode (Windows 11's "best performance" and so on) and a
   program's priority. Nothing else: never voltages, firmware or fans. The checker allows these only in a program
   that starts with 'allow hardware changes'.

   Every change is put back. Before the first one, the program starts a guard: a hidden copy of itself (with
   ALANKAR_HARDWARE_GUARD set), which waits for the program to end, however it ends (finishing, stopping at a
   mistake, Ctrl+C, closed by Task Manager), and then puts back everything written in the program's note
   (%LOCALAPPDATA%\Alankar\hardware\<id>.txt): the power plan and mode as they were before its first change, and the
   priority each program had. 'undo the hardware changes' puts them back at once.

   Included in system_bridge.c (one piece). */

#include <powrprof.h>

/* Windows 11's power modes ("overlays" on the Balanced plan) */
static const GUID MODE_EFFICIENCY = { 0x961cc777, 0x2547, 0x4f9d, { 0x81, 0x74, 0x7d, 0x86, 0x18, 0x1b, 0x8a, 0x7a } };
static const GUID MODE_BALANCED = { 0 };
static const GUID MODE_PERFORMANCE = { 0xded574b5, 0x45a0, 0x4f42, { 0x87, 0x37, 0x46, 0x34, 0x5c, 0x09, 0xc2, 0x38 } };
static const struct { const char *name; const GUID *mode; } MODES[] = {
    { "best power efficiency", &MODE_EFFICIENCY }, { "balanced", &MODE_BALANCED },
    { "best performance", &MODE_PERFORMANCE } };

static const struct { const char *name; DWORD class_; } PRIORITIES[] = {
    { "low", IDLE_PRIORITY_CLASS }, { "below normal", BELOW_NORMAL_PRIORITY_CLASS },
    { "normal", NORMAL_PRIORITY_CLASS }, { "above normal", ABOVE_NORMAL_PRIORITY_CLASS },
    { "high", HIGH_PRIORITY_CLASS }, { "realtime", REALTIME_PRIORITY_CLASS } };

typedef DWORD (WINAPI *OverlayGet)(GUID *);
typedef DWORD (WINAPI *OverlaySet)(const GUID *);

/* what the program has changed, and what each was before */
#define MOST_PRIORITIES 64
static struct {
    INIT_ONCE once;
    CRITICAL_SECTION lock;
    int plan_changed, mode_changed, guarded;
    GUID plan, mode;
    struct { DWORD id; ULONGLONG created; DWORD class_; } priority[MOST_PRIORITIES];
    int priorities;
    char note[MAX_PATH];
} changed;

static BOOL CALLBACK changes_start(PINIT_ONCE once, PVOID given, PVOID *made) {
    (void)once, (void)given, (void)made;
    InitializeCriticalSection(&changed.lock);
    return TRUE;
}

static void lock_changes(void) {
    InitOnceExecuteOnce(&changed.once, changes_start, NULL, NULL);
    EnterCriticalSection(&changed.lock);
}

static ULONGLONG created_at(HANDLE process) {
    FILETIME created, ended, kernel, user;
    if (!GetProcessTimes(process, &created, &ended, &kernel, &user)) return 0;
    return ((ULONGLONG)created.dwHighDateTime << 32) | created.dwLowDateTime;
}

static OverlayGet overlay_get(void) {
    return (OverlayGet)GetProcAddress(LoadLibraryA("powrprof.dll"), "PowerGetEffectiveOverlayScheme");
}

static OverlaySet overlay_set(void) {
    return (OverlaySet)GetProcAddress(LoadLibraryA("powrprof.dll"), "PowerSetActiveOverlayScheme");
}

static void guid_text(const GUID *g, char *out) {
    snprintf(out, 40, "%08lx-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x", g->Data1, g->Data2, g->Data3,
             g->Data4[0], g->Data4[1], g->Data4[2], g->Data4[3], g->Data4[4], g->Data4[5], g->Data4[6], g->Data4[7]);
}

static int guid_read(const char *s, GUID *g) {
    unsigned long a;
    unsigned b, c, d[8];
    if (sscanf(s, "%8lx-%4x-%4x-%2x%2x-%2x%2x%2x%2x%2x%2x", &a, &b, &c, &d[0], &d[1], &d[2], &d[3], &d[4], &d[5],
               &d[6], &d[7]) != 11) return 0;
    g->Data1 = a, g->Data2 = (unsigned short)b, g->Data3 = (unsigned short)c;
    for (int i = 0; i < 8; i++) g->Data4[i] = (unsigned char)d[i];
    return 1;
}

/* --- the note, and the guard that reads it ---------------------------------------------------------------- */

/* the note: what to put back, written again (whole) after every change */
static void write_note(void) {
    if (!changed.note[0]) return;
    HANDLE f = CreateFileA(changed.note, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return;
    char text[8192], guid[40];
    int n = 0;
    if (changed.plan_changed) guid_text(&changed.plan, guid), n += snprintf(text + n, sizeof text - n, "plan %s\n", guid);
    if (changed.mode_changed) guid_text(&changed.mode, guid), n += snprintf(text + n, sizeof text - n, "mode %s\n", guid);
    for (int i = 0; i < changed.priorities && n < (int)sizeof text - 80; i++)
        n += snprintf(text + n, sizeof text - n, "priority %lu %llu %lu\n", changed.priority[i].id,
                      changed.priority[i].created, changed.priority[i].class_);
    DWORD wrote;
    WriteFile(f, text, n, &wrote, NULL);
    FlushFileBuffers(f);
    CloseHandle(f);
}

/* put back everything a note says (by the guard, or by a later program for one whose guard never ran) */
static void put_back_from(const char *note) {
    HANDLE f = CreateFileA(note, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return;
    char text[8193];
    DWORD got = 0;
    ReadFile(f, text, sizeof text - 1, &got, NULL);
    CloseHandle(f);
    text[got] = 0;
    for (char *line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) {
        GUID g;
        unsigned long id, class_;
        unsigned long long created;
        if (strncmp(line, "plan ", 5) == 0 && guid_read(line + 5, &g)) PowerSetActiveScheme(NULL, &g);
        else if (strncmp(line, "mode ", 5) == 0 && guid_read(line + 5, &g) && overlay_set()) overlay_set()(&g);
        else if (sscanf(line, "priority %lu %llu %lu", &id, &created, &class_) == 3) {
            HANDLE p = OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, id);
            if (p && created_at(p) == created) SetPriorityClass(p, class_);   /* (the same program, still running) */
            if (p) CloseHandle(p);
        }
    }
    DeleteFileA(note);
}

/* Before main: in the guard (a hidden copy of the program), wait for the program to end, put back what its note
   says, and end, without running the program. */
static void guard(void) {
    char said[64], note[MAX_PATH];
    if (!GetEnvironmentVariableA("ALANKAR_HARDWARE_GUARD", said, sizeof said)) return;
    if (!GetEnvironmentVariableA("ALANKAR_HARDWARE_NOTE", note, sizeof note)) ExitProcess(0);
    HANDLE program = (HANDLE)(intptr_t)_strtoi64(said, NULL, 10);   /* (its handle, given to the guard) */
    WaitForSingleObject(program, INFINITE);
    put_back_from(note);
    ExitProcess(0);
}

#ifdef _MSC_VER
#pragma section(".CRT$XCU", read)
__declspec(allocate(".CRT$XCU")) static void (*const run_guard)(void) = guard;
#else   /* (Zig's MinGW: a constructor, run before main's own code. Without it the guard ran the program, which
           started a guard of its own, and so on.) */
__attribute__((constructor)) static void run_guard(void) { guard(); }
#endif

/* Before the first change: the note's name, any note left by a program whose guard was stopped too (put back now),
   and the guard. */
static int start_guard(char **problem, Alloc alloc) {
    if (changed.guarded) return 1;
    char folder[MAX_PATH];
    if (!GetEnvironmentVariableA("LOCALAPPDATA", folder, sizeof folder))
        return fail(problem, alloc, "Windows didn't say where this program may keep a note of what it changes "
                                    "(LOCALAPPDATA isn't set), so it changes nothing."), 0;
    strcat(folder, "\\Alankar");
    CreateDirectoryA(folder, NULL);
    strcat(folder, "\\hardware");
    CreateDirectoryA(folder, NULL);
    char pattern[MAX_PATH];
    snprintf(pattern, sizeof pattern, "%s\\*.txt", folder);
    WIN32_FIND_DATAA found;
    HANDLE search = FindFirstFileA(pattern, &found);
    while (search != INVALID_HANDLE_VALUE) {   /* (a note whose program and guard have both ended: put it back) */
        char path[MAX_PATH], *end;
        snprintf(path, sizeof path, "%s\\%s", folder, found.cFileName);
        DWORD id = strtoul(found.cFileName, &end, 10);
        ULONGLONG created = _strtoui64(end + 1, NULL, 10);
        HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, id);
        int alive = p && created_at(p) == created;
        if (p) CloseHandle(p);
        if (!alive) put_back_from(path);
        if (!FindNextFileA(search, &found)) {
            FindClose(search);
            break;
        }
    }
    snprintf(changed.note, sizeof changed.note, "%s\\%lu-%llu.txt", folder, GetCurrentProcessId(),
             created_at(GetCurrentProcess()));
    write_note();
    /* the guard: this program again, hidden, given a handle to this one (and nothing else of it) */
    HANDLE me;
    if (!DuplicateHandle(GetCurrentProcess(), GetCurrentProcess(), GetCurrentProcess(), &me, SYNCHRONIZE, TRUE, 0))
        return fail(problem, alloc, "Windows didn't let this program start the guard that puts its changes back, "
                                    "so it changes nothing."), 0;
    char exe[MAX_PATH], said[32];
    GetModuleFileNameA(NULL, exe, sizeof exe);
    snprintf(said, sizeof said, "%lld", (long long)(intptr_t)me);
    SetEnvironmentVariableA("ALANKAR_HARDWARE_GUARD", said);
    SetEnvironmentVariableA("ALANKAR_HARDWARE_NOTE", changed.note);
    SIZE_T size = 0;
    InitializeProcThreadAttributeList(NULL, 1, 0, &size);
    LPPROC_THREAD_ATTRIBUTE_LIST attributes = (LPPROC_THREAD_ATTRIBUTE_LIST)malloc(size);
    InitializeProcThreadAttributeList(attributes, 1, 0, &size);
    UpdateProcThreadAttribute(attributes, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, &me, sizeof me, NULL, NULL);
    STARTUPINFOEXA start = { { sizeof start } };
    start.lpAttributeList = attributes;
    start.StartupInfo.dwFlags = STARTF_USESTDHANDLES;   /* (no console handles: the guard shows nothing) */
    PROCESS_INFORMATION guarding;
    BOOL ok = CreateProcessA(exe, NULL, NULL, NULL, TRUE, CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT |
                             CREATE_BREAKAWAY_FROM_JOB, NULL, NULL, &start.StartupInfo, &guarding);
    if (!ok)   /* (a job that doesn't allow breaking away: the guard ends with it, as the program does) */
        ok = CreateProcessA(exe, NULL, NULL, NULL, TRUE, CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT, NULL,
                            NULL, &start.StartupInfo, &guarding);
    SetEnvironmentVariableA("ALANKAR_HARDWARE_GUARD", NULL);
    SetEnvironmentVariableA("ALANKAR_HARDWARE_NOTE", NULL);
    DeleteProcThreadAttributeList(attributes);
    free(attributes);
    CloseHandle(me);
    if (!ok) {
        DeleteFileA(changed.note);
        return fail(problem, alloc, "Windows didn't let this program start the guard that puts its changes back "
                                    "(error %lu), so it changes nothing.", GetLastError()), 0;
    }
    CloseHandle(guarding.hThread);
    CloseHandle(guarding.hProcess);
    changed.guarded = 1;
    return 1;
}

/* --- the power plan and mode --------------------------------------------------------------------------------- */

static void plan_name(const GUID *plan, char *out, size_t size) {
    wchar_t name[256];
    DWORD bytes = sizeof name;
    out[0] = 0;
    if (PowerReadFriendlyName(NULL, plan, NULL, NULL, (UCHAR *)name, &bytes) == ERROR_SUCCESS)
        utf8(name, -1, out, (int)size);
}

/* text: the power plan in use ("Balanced") */
__declspec(dllexport) int alk_sys_power_plan(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    GUID *active;
    if (PowerGetActiveScheme(NULL, &active) != ERROR_SUCCESS)
        return fail(problem, alloc, "Windows didn't say which power plan is in use.");
    char name[256];
    plan_name(active, name, sizeof name);
    LocalFree(active);
    *answer = text_field(name, alloc);
    return 0;
}

/* list of text: every power plan on this computer */
__declspec(dllexport) int alk_sys_power_plans(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    List *found = list(4, alloc);
    for (ULONG i = 0;; i++) {
        GUID plan;
        DWORD size = sizeof plan;
        if (PowerEnumerate(NULL, NULL, NULL, ACCESS_SCHEME, i, (UCHAR *)&plan, &size) != ERROR_SUCCESS) break;
        char name[256];
        plan_name(&plan, name, sizeof name);
        if (found->length == found->capacity) {
            int64_t *more = (int64_t *)alloc(found->capacity * 2 * 8);
            memcpy(more, found->items, found->length * 8);
            found->items = more, found->capacity *= 2;
        }
        found->items[found->length++] = text_field(name, alloc);
    }
    *answer = (int64_t)(intptr_t)found;
    return 0;
}

/* set the power plan to a plan named (any capitals) */
__declspec(dllexport) int alk_sys_set_power_plan(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const char *wanted = (const char *)(intptr_t)values[0];
    char names[1024] = "";
    for (ULONG i = 0;; i++) {
        GUID plan;
        DWORD size = sizeof plan;
        if (PowerEnumerate(NULL, NULL, NULL, ACCESS_SCHEME, i, (UCHAR *)&plan, &size) != ERROR_SUCCESS) break;
        char name[256];
        plan_name(&plan, name, sizeof name);
        if (_stricmp(name, wanted) == 0) {
            lock_changes();
            int ok = start_guard(problem, alloc);
            GUID *active = NULL;
            if (ok && !changed.plan_changed && PowerGetActiveScheme(NULL, &active) == ERROR_SUCCESS) {
                changed.plan = *active, changed.plan_changed = 1;
                LocalFree(active);
                write_note();
            }
            DWORD failed = ok ? PowerSetActiveScheme(NULL, &plan) : 0;
            LeaveCriticalSection(&changed.lock);
            if (!ok) return 1;
            if (failed) return fail(problem, alloc, "Windows didn't change the power plan to \"%s\" (error %lu).", name,
                                    failed);
            return 0;
        }
        size_t n = strlen(names);
        snprintf(names + n, sizeof names - n, "%s\"%s\"", n ? ", " : "", name);
    }
    return fail(problem, alloc, "There is no power plan called \"%s\" on this computer. Its plans are: %s.", wanted,
                names);
}

/* text: Windows 11's power mode ("best power efficiency", "balanced", "best performance") */
__declspec(dllexport) int alk_sys_power_mode(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    OverlayGet get = overlay_get();
    GUID mode;
    if (!get || get(&mode) != ERROR_SUCCESS)
        return fail(problem, alloc, "This version of Windows has no power modes (they came with Windows 10's 2017 "
                                    "updates); use 'the computer's power plan'.");
    for (int i = 0; i < 3; i++)
        if (IsEqualGUID(&mode, MODES[i].mode)) {
            *answer = text_field(MODES[i].name, alloc);
            return 0;
        }
    *answer = text_field("other", alloc);   /* (one the computer's maker added) */
    return 0;
}

/* set the power mode to one of the three */
__declspec(dllexport) int alk_sys_set_power_mode(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const char *wanted = (const char *)(intptr_t)values[0];
    OverlayGet get = overlay_get();
    OverlaySet set = overlay_set();
    if (!get || !set)
        return fail(problem, alloc, "This version of Windows has no power modes (they came with Windows 10's 2017 "
                                    "updates); use 'set the power plan to'.");
    for (int i = 0; i < 3; i++) {
        if (_stricmp(wanted, MODES[i].name) != 0) continue;
        lock_changes();
        int ok = start_guard(problem, alloc);
        GUID before;
        if (ok && !changed.mode_changed && get(&before) == ERROR_SUCCESS) {
            changed.mode = before, changed.mode_changed = 1;
            write_note();
        }
        DWORD failed = ok ? set(MODES[i].mode) : 0;
        LeaveCriticalSection(&changed.lock);
        if (!ok) return 1;
        if (failed) return fail(problem, alloc, "Windows didn't change the power mode to %s (error %lu): power modes "
                                "work with the Balanced power plan.", MODES[i].name, failed);
        return 0;
    }
    return fail(problem, alloc, "There is no power mode called \"%s\": they are best power efficiency, balanced and "
                                "best performance.", wanted);
}

/* --- priorities ---------------------------------------------------------------------------------------------- */

static HANDLE open_program(int64_t id, DWORD access, char **problem, Alloc alloc) {
    if (id == 0) return GetCurrentProcess();   /* (this program) */
    HANDLE p = OpenProcess(access, FALSE, (DWORD)id);
    if (p) return p;
    if (GetLastError() == ERROR_ACCESS_DENIED)
        fail(problem, alloc, "Windows didn't let this program change program %lld: it runs as an administrator (or "
                             "is part of Windows), and this program doesn't.", (long long)id);
    else fail(problem, alloc, "There is no running program with id %lld.", (long long)id);
    return NULL;
}

/* text: a program's priority ("normal"); 0 is this program */
__declspec(dllexport) int alk_sys_priority(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    HANDLE p = open_program(values[0], PROCESS_QUERY_LIMITED_INFORMATION, problem, alloc);
    if (!p) return 1;
    DWORD class_ = GetPriorityClass(p);
    if (values[0]) CloseHandle(p);
    for (int i = 0; i < 6; i++)
        if (PRIORITIES[i].class_ == class_) {
            *answer = text_field(PRIORITIES[i].name, alloc);
            return 0;
        }
    return fail(problem, alloc, "Windows didn't say program %lld's priority.", (long long)values[0]);
}

/* set a program's priority (0 is this program) to low, below normal, normal, above normal or high */
__declspec(dllexport) int alk_sys_set_priority(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const char *wanted = (const char *)(intptr_t)values[1];
    int level = -1;
    for (int i = 0; i < 6; i++)
        if (_stricmp(wanted, PRIORITIES[i].name) == 0) level = i;
    if (level < 0)
        return fail(problem, alloc, "There is no priority called \"%s\": they are low, below normal, normal, above "
                                    "normal and high.", wanted);
    if (PRIORITIES[level].class_ == REALTIME_PRIORITY_CLASS)
        return fail(problem, alloc, "Alankar doesn't give a program realtime priority: one that is busy then can "
                                    "keep the mouse, the keyboard and the disk waiting. Use high.");
    HANDLE p = open_program(values[0], PROCESS_SET_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, problem, alloc);
    if (!p) return 1;
    lock_changes();
    int ok = start_guard(problem, alloc);
    DWORD id = values[0] ? (DWORD)values[0] : GetCurrentProcessId();
    ULONGLONG created = created_at(p);
    int known = 0;
    for (int i = 0; i < changed.priorities; i++)
        if (changed.priority[i].id == id && changed.priority[i].created == created) known = 1;
    if (ok && !known && changed.priorities < MOST_PRIORITIES) {
        changed.priority[changed.priorities].id = id;
        changed.priority[changed.priorities].created = created;
        changed.priority[changed.priorities].class_ = GetPriorityClass(p);
        changed.priorities++;
        write_note();
    } else if (ok && !known) {
        ok = 0;
        fail(problem, alloc, "This program has changed the priority of %d programs, the most it keeps track of to "
                             "put back; it changes no more.", MOST_PRIORITIES);
    }
    BOOL set = ok && SetPriorityClass(p, PRIORITIES[level].class_);
    DWORD error = GetLastError();
    LeaveCriticalSection(&changed.lock);
    if (values[0]) CloseHandle(p);
    if (!ok) return 1;
    if (!set) return fail(problem, alloc, "Windows didn't change program %lld's priority (error %lu).",
                          (long long)values[0], error);
    return 0;
}

/* --- putting back ---------------------------------------------------------------------------------------------- */

/* undo the hardware changes: put back everything this program changed, now */
__declspec(dllexport) int alk_sys_undo_changes(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)answer, (void)problem, (void)alloc;
    lock_changes();
    if (changed.note[0]) put_back_from(changed.note);   /* (and the note goes: the guard then has nothing to do) */
    changed.plan_changed = changed.mode_changed = changed.priorities = 0;
    if (changed.note[0]) write_note();   /* (an empty note: changes after this are put back by the guard too) */
    LeaveCriticalSection(&changed.lock);
    return 0;
}
