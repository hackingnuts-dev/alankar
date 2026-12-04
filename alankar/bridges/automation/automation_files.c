/* The automation pillar: changes to files, planned, shown, agreed to, and undone.

   plan these changes:                        the file sentences inside don't change anything: each is added to the
       move the file "a.jpg" to "Pictures/"   plan. At the end the whole plan is shown, the person is asked, and only
       rename the file "b.txt" to "c.txt"     if they type yes is it carried out. What was done is written to an undo
       copy the file ... to ...               file ("changes.undo", or ', keeping the undo in "tidy.undo"').
       delete the file ...                    (to the Recycle Bin)
       make the folder ...
   undo the changes in "changes.undo"         shows what undoing would do, asks, and does it.

Nothing is ever overwritten: a file going where one is already (or will be) gets a name of its own, "photo (2).jpg",
and the plan says so. A move into a folder that isn't there makes the folder first (in the plan, shown). */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#include "automation.h"

#define LONG_PATH 2048

enum { CH_FOLDER = 1, CH_MOVE, CH_COPY, CH_DELETE };

typedef struct {
    int what;
    wchar_t *from, *to;   /* full paths; to is NULL for CH_DELETE and CH_FOLDER (from is the folder) */
    int renamed;          /* given a name of its own, as one was there already */
} Change;

static Change *plan;
static int planned, room, planning;
static wchar_t base[LONG_PATH];        /* the folder the program ran in when the plan began */
static wchar_t *undo_file;

/* --- paths ------------------------------------------------------------------------------------------------------ */

static wchar_t *full(const char *path) {
    wchar_t *wide = au_wide(path), *out = (wchar_t *)malloc(LONG_PATH * sizeof(wchar_t));
    for (wchar_t *c = wide; *c; c++)
        if (*c == L'/') *c = L'\\';
    if (!GetFullPathNameW(wide, LONG_PATH, out, NULL)) wcscpy(out, wide);
    free(wide);
    return out;
}

static wchar_t *copy_w(const wchar_t *s) {
    size_t n = wcslen(s) + 1;
    wchar_t *c = (wchar_t *)malloc(n * sizeof(wchar_t));
    memcpy(c, s, n * sizeof(wchar_t));
    return c;
}

/* A path as the person reads it: from the program's folder if it is in it, in UTF-8 (malloc'd). */
static char *shown(const wchar_t *path) {
    size_t n = wcslen(base);
    if (n && !_wcsnicmp(path, base, n) && path[n] == L'\\') return au_utf8(path + n + 1, -1);
    return au_utf8(path, -1);
}

static int is_file(const wchar_t *p) {
    DWORD a = GetFileAttributesW(p);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static int is_folder(const wchar_t *p) {
    DWORD a = GetFileAttributesW(p);
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
}

static int same(const wchar_t *a, const wchar_t *b) { return a && b && !_wcsicmp(a, b); }

static const wchar_t *name_of(const wchar_t *path) {
    const wchar_t *slash = wcsrchr(path, L'\\');
    return slash ? slash + 1 : path;
}

static wchar_t *folder_of(const wchar_t *path) {
    wchar_t *f = copy_w(path), *slash = wcsrchr(f, L'\\');
    if (slash) *slash = 0;
    return f;
}

/* --- the plan, as it will be when carried out ------------------------------------------------------------------ */

static int planned_away(const wchar_t *path) {  /* moved or deleted by the plan */
    for (int i = 0; i < planned; i++)
        if ((plan[i].what == CH_MOVE || plan[i].what == CH_DELETE) && same(plan[i].from, path)) return 1;
    return 0;
}

static int planned_there(const wchar_t *path) {  /* a file the plan puts there */
    for (int i = 0; i < planned; i++)
        if ((plan[i].what == CH_MOVE || plan[i].what == CH_COPY) && same(plan[i].to, path)) return 1;
    return 0;
}

static int folder_will_be(const wchar_t *path) {
    if (is_folder(path)) return 1;
    for (int i = 0; i < planned; i++)
        if (plan[i].what == CH_FOLDER && same(plan[i].from, path)) return 1;
    return 0;
}

static int taken(const wchar_t *path) {
    return ((is_file(path) || is_folder(path)) && !planned_away(path)) || planned_there(path) || folder_will_be(path);
}

static void add(int what, wchar_t *from, wchar_t *to, int renamed) {
    if (planned == room) {
        room = room ? room * 2 : 64;
        plan = (Change *)realloc(plan, (size_t)room * sizeof(Change));
    }
    plan[planned].what = what, plan[planned].from = from, plan[planned].to = to, plan[planned].renamed = renamed;
    planned++;
}

static void add_folder(const wchar_t *path) {  /* (and the folders it is in, if they aren't there either) */
    if (folder_will_be(path) || wcslen(path) <= 3) return;
    wchar_t *parent = folder_of(path);
    if (wcscmp(parent, path)) add_folder(parent);
    free(parent);
    add(CH_FOLDER, copy_w(path), NULL, 0);
}

/* A name of its own for a file going where one is (or will be): "photo (2).jpg". malloc'd. */
static wchar_t *free_name(const wchar_t *path, int *renamed) {
    *renamed = 0;
    if (!taken(path)) return copy_w(path);
    const wchar_t *name = name_of(path), *dot = wcsrchr(name, L'.');
    size_t stem = dot && dot != name ? (size_t)(dot - path) : wcslen(path);
    wchar_t *out = (wchar_t *)malloc((wcslen(path) + 16) * sizeof(wchar_t));
    for (int n = 2;; n++) {
        swprintf(out, wcslen(path) + 16, L"%.*s (%d)%s", (int)stem, path, n, dot && dot != name ? dot : L"");
        if (!taken(out)) break;
    }
    *renamed = 1;
    return out;
}

static int need_planning(char **problem, Alloc alloc) {
    if (!planning)
        return au_fail(problem, alloc, "Files are moved, renamed, copied and deleted only inside 'plan these "
                       "changes:', so the person sees every change and agrees first.");
    return 0;
}

static int need_file(const wchar_t *path, const char *what, char **problem, Alloc alloc) {
    char *said = shown(path);
    int failed = 0;
    if (planned_away(path))
        failed = au_fail(problem, alloc, "\"%s\" is already being moved or deleted in this plan, so it can't be %s "
                         "as well.", said, what);
    else if (is_folder(path))
        failed = au_fail(problem, alloc, "\"%s\" is a folder: only files are %s here.", said, what);
    else if (!is_file(path))
        failed = au_fail(problem, alloc, "There is no file \"%s\" to be %s.", said, what);
    free(said);
    return failed;
}

/* --- planning ---------------------------------------------------------------------------------------------------- */

static void forget_plan(void) {
    for (int i = 0; i < planned; i++) free(plan[i].from), free(plan[i].to);
    planned = 0;
}

/* plan these changes (, keeping the undo in F): */
__declspec(dllexport) int alk_au_plan_begin(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (planning) return au_fail(problem, alloc, "A plan of changes can't be made inside another.");
    forget_plan();
    GetCurrentDirectoryW(LONG_PATH, base);
    free(undo_file);
    undo_file = full(*au_text_of(values[0]) ? au_text_of(values[0]) : "changes.undo");
    planning = 1;
    return 0;
}

static int plan_move_to(int what, wchar_t *from, wchar_t *to, char **problem, Alloc alloc) {
    if (same(from, to)) {
        free(from), free(to);
        return 0;  /* (already there: nothing to do) */
    }
    wchar_t *folder = folder_of(to);
    add_folder(folder);
    free(folder);
    int renamed;
    wchar_t *where = free_name(to, &renamed);
    free(to);
    add(what, from, where, renamed);
    (void)problem, (void)alloc;
    return 0;
}

/* Where a file moved or copied to target goes: into it, keeping its name, if target ends with / or \ or is (or will
   be) a folder; otherwise target itself. */
static wchar_t *destination(const wchar_t *from, const char *target) {
    size_t n = strlen(target);
    wchar_t *to = full(target);
    if (!(n && (target[n - 1] == '/' || target[n - 1] == '\\')) && !folder_will_be(to)) return to;
    size_t length = wcslen(to);
    while (length > 3 && to[length - 1] == L'\\') to[--length] = 0;  /* (one \ between; C:\ keeps its own) */
    wchar_t *into = (wchar_t *)malloc((length + wcslen(name_of(from)) + 2) * sizeof(wchar_t));
    wcscpy(into, to);
    if (length && into[length - 1] != L'\\') wcscat(into, L"\\");
    wcscat(into, name_of(from));
    free(to);
    return into;
}

/* move the file F to G (G a folder, ending with / or one that is or will be there: into it, keeping its name) */
__declspec(dllexport) int alk_au_plan_move(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    wchar_t *from = full(au_text_of(values[0]));
    if (need_file(from, "moved", problem, alloc)) return free(from), 1;
    return plan_move_to(CH_MOVE, from, destination(from, au_text_of(values[1])), problem, alloc);
}

/* rename the file F to "new name" (in the same folder) */
__declspec(dllexport) int alk_au_plan_rename(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    const char *name = au_text_of(values[1]);
    if (!*name || strpbrk(name, "\\/:*?\"<>|") || !strcmp(name, ".") || !strcmp(name, ".."))
        return au_fail(problem, alloc, "\"%s\" can't be a file's name: a name has none of \\ / : * ? \" < > | in it. "
                       "To put it in another folder, move it instead.", name);
    wchar_t *from = full(au_text_of(values[0]));
    if (need_file(from, "renamed", problem, alloc)) return free(from), 1;
    wchar_t *folder = folder_of(from), *wide = au_wide(name);
    wchar_t *to = (wchar_t *)malloc((wcslen(folder) + wcslen(wide) + 2) * sizeof(wchar_t));
    swprintf(to, wcslen(folder) + wcslen(wide) + 2, L"%s\\%s", folder, wide);
    free(folder), free(wide);
    return plan_move_to(CH_MOVE, from, to, problem, alloc);
}

/* copy the file F to G, inside a plan */
__declspec(dllexport) int alk_au_plan_copy(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    wchar_t *from = full(au_text_of(values[0]));
    if (need_file(from, "copied", problem, alloc)) return free(from), 1;
    return plan_move_to(CH_COPY, from, destination(from, au_text_of(values[1])), problem, alloc);
}

/* delete the file F, inside a plan: to the Recycle Bin */
__declspec(dllexport) int alk_au_plan_delete(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    wchar_t *file = full(au_text_of(values[0]));
    if (need_file(file, "deleted", problem, alloc)) return free(file), 1;
    add(CH_DELETE, file, NULL, 0);
    return 0;
}

/* make the folder F, inside a plan */
__declspec(dllexport) int alk_au_plan_folder(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    wchar_t *folder = full(au_text_of(values[0]));
    if (is_file(folder) && !planned_away(folder)) {
        char *said = shown(folder);
        au_fail(problem, alloc, "\"%s\" is a file, so a folder can't be made with that name.", said);
        free(said), free(folder);
        return 1;
    }
    add_folder(folder);
    free(folder);
    return 0;
}

/* --- showing the plan, and carrying it out ------------------------------------------------------------------ */

static void describe(AuText *t, const Change *c, int number) {
    char *from = shown(c->from), *to = c->to ? shown(c->to) : NULL;
    au_putf(t, "  %3d. ", number);
    switch (c->what) {
        case CH_FOLDER:
            au_putf(t, "Make the folder \"%s\"", from);
            break;
        case CH_MOVE: {
            wchar_t *a = folder_of(c->from), *b = folder_of(c->to);
            if (same(a, b)) au_putf(t, "Rename \"%s\" to \"%S\"", from, name_of(c->to));
            else au_putf(t, "Move \"%s\" to \"%s\"", from, to);
            free(a), free(b);
            break;
        }
        case CH_COPY:
            au_putf(t, "Copy \"%s\" to \"%s\"", from, to);
            break;
        case CH_DELETE:
            au_putf(t, "Delete \"%s\" (to the Recycle Bin)", from);
            break;
    }
    if (c->renamed) au_put(t, " (a file with that name is there already, so it gets a name of its own)");
    au_put(t, "\n");
    free(from), free(to);
}

__declspec(dllexport) int alk_au_plan_preview(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    AuText t = {0};
    char *where = au_utf8(base, -1);
    if (!planned) au_putf(&t, "There is nothing to change in %s.", where);
    else {
        au_putf(&t, "%d change%s would be made, in %s:\n", planned, planned == 1 ? "" : "s", where);
        for (int i = 0; i < planned; i++) describe(&t, &plan[i], i + 1);
        char *undo = shown(undo_file);
        au_putf(&t, "Nothing has been changed yet. If they are made, what was done is kept in \"%s\", so they can "
                "be undone.", undo);
        free(undo);
    }
    free(where);
    *answer = (int64_t)(intptr_t)au_text(t.text, alloc);
    free(t.text);
    return 0;
}

__declspec(dllexport) int alk_au_plan_count(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem, (void)alloc;
    *answer = planned;
    return 0;
}

static void journal_line(AuText *t, const char *what, const wchar_t *a, const wchar_t *b) {
    char *x = au_utf8(a, -1), *y = b ? au_utf8(b, -1) : NULL;
    au_putf(t, "%s\t%s%s%s\n", what, x, y ? "\t" : "", y ? y : "");
    free(x), free(y);
}

static int write_journal(const AuText *journal) {
    HANDLE file = CreateFileW(undo_file, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return 0;
    DWORD wrote = 0;
    WriteFile(file, journal->text, (DWORD)journal->length, &wrote, NULL);
    CloseHandle(file);
    return wrote == journal->length;
}

static int to_recycle_bin(const wchar_t *path) {
    size_t n = wcslen(path);
    wchar_t *two = (wchar_t *)calloc(n + 2, sizeof(wchar_t));  /* (ends with two zeros) */
    memcpy(two, path, n * sizeof(wchar_t));
    SHFILEOPSTRUCTW op = {0};
    op.wFunc = FO_DELETE;
    op.pFrom = two;
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI;
    int ok = SHFileOperationW(&op) == 0 && !op.fAnyOperationsAborted;
    free(two);
    return ok;
}

static const char *why(DWORD error) {
    switch (error) {
        case ERROR_ACCESS_DENIED: return "Windows refused (it may be read-only, or in a protected folder)";
        case ERROR_SHARING_VIOLATION: return "it is open in another program";
        case ERROR_FILE_EXISTS:
        case ERROR_ALREADY_EXISTS: return "a file with that name appeared there meanwhile";
        case ERROR_FILE_NOT_FOUND:
        case ERROR_PATH_NOT_FOUND: return "it isn't there any more";
        case ERROR_DISK_FULL: return "the disk is full";
        default: return "Windows couldn't do it";
    }
}

/* Carried out only if the answer was yes: each change in turn, never overwriting. */
__declspec(dllexport) int alk_au_plan_carry_out(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    planning = 0;
    if (!planned || !au_agreed(au_text_of(values[0]))) {
        int had = planned;
        forget_plan();
        *answer = (int64_t)(intptr_t)au_text(had ? "Nothing was changed." : "", alloc);
        return 0;
    }
    AuText journal = {0};
    char *where = au_utf8(base, -1);
    SYSTEMTIME now;
    GetLocalTime(&now);
    au_putf(&journal, "Alankar undo: changes made on %04d-%02d-%02d at %02d:%02d, in %s\n", now.wYear, now.wMonth,
            now.wDay, now.wHour, now.wMinute, where);
    free(where);
    int done = 0;
    DWORD error = 0;
    for (; done < planned; done++) {
        Change *c = &plan[done];
        BOOL ok = TRUE;
        switch (c->what) {
            case CH_FOLDER:
                if (!is_folder(c->from)) ok = CreateDirectoryW(c->from, NULL);
                if (ok) journal_line(&journal, "made folder", c->from, NULL);
                break;
            case CH_MOVE:
                ok = MoveFileExW(c->from, c->to, 0);  /* (no MOVEFILE_REPLACE_EXISTING: never overwrites) */
                if (ok) journal_line(&journal, "moved", c->from, c->to);
                break;
            case CH_COPY:
                ok = CopyFileW(c->from, c->to, TRUE);  /* (fails if there is one there) */
                if (ok) journal_line(&journal, "copied", c->from, c->to);
                break;
            case CH_DELETE:
                ok = to_recycle_bin(c->from);
                if (ok) journal_line(&journal, "deleted", c->from, NULL);
                else SetLastError(ERROR_ACCESS_DENIED);
                break;
        }
        if (!ok) {
            error = GetLastError();
            break;
        }
    }
    int kept = done ? write_journal(&journal) : 1;
    char *undo = shown(undo_file);
    int failed = 0;
    if (done < planned) {
        AuText line = {0};
        describe(&line, &plan[done], done + 1);
        char *step = line.text;
        while (*step == ' ') step++;
        size_t n = strlen(step);
        if (n && step[n - 1] == '\n') step[n - 1] = 0;
        failed = au_fail(problem, alloc, "Change %s couldn't be made: %s. %d of the %d changes were made before it%s.",
                         step, why(error), done, planned,
                         !done ? "" : kept ? "; 'undo the changes in' the undo file puts them back" :
                         "; the undo file couldn't be written");
        free(line.text);
    } else if (!kept) {
        failed = au_fail(problem, alloc, "The %d changes were made, but the undo file \"%s\" couldn't be written.",
                         planned, undo);
    } else {
        char said[2048];
        snprintf(said, sizeof said, "Made %d change%s. To put everything back: undo the changes in \"%s\".", planned,
                 planned == 1 ? "" : "s", undo);
        *answer = (int64_t)(intptr_t)au_text(said, alloc);
    }
    free(undo);
    free(journal.text);
    forget_plan();
    return failed;
}

/* --- undoing ------------------------------------------------------------------------------------------------- */

typedef struct {
    int what;          /* as Change: CH_MOVE (back), CH_COPY (the copy deleted), CH_FOLDER (removed if empty), CH_DELETE */
    wchar_t *a, *b;
    int possible;
} Undo;

static Undo *undos;
static int undo_count;
static wchar_t *undoing_file;

static void forget_undo(void) {
    for (int i = 0; i < undo_count; i++) free(undos[i].a), free(undos[i].b);
    free(undos);
    undos = NULL, undo_count = 0;
}

static int read_undo(const char *path, char **problem, Alloc alloc) {
    forget_undo();
    free(undoing_file);
    undoing_file = full(path);
    HANDLE file = CreateFileW(undoing_file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (file == INVALID_HANDLE_VALUE)
        return au_fail(problem, alloc, "There is no undo file \"%s\": nothing was changed, or it was undone already.",
                       path);
    LARGE_INTEGER size;
    GetFileSizeEx(file, &size);
    char *data = (char *)malloc((size_t)size.QuadPart + 1);
    DWORD got = 0;
    ReadFile(file, data, (DWORD)size.QuadPart, &got, NULL);
    CloseHandle(file);
    data[got] = 0;
    if (strncmp(data, "Alankar undo:", 13)) {
        free(data);
        return au_fail(problem, alloc, "\"%s\" isn't an undo file that 'plan these changes:' made.", path);
    }
    int lines = 0;
    for (char *c = data; *c; c++) lines += *c == '\n';
    undos = (Undo *)calloc((size_t)lines + 1, sizeof(Undo));
    char *save = NULL;
    strtok_s(data, "\n", &save);  /* (the first line says when) */
    for (char *line = strtok_s(NULL, "\n", &save); line; line = strtok_s(NULL, "\n", &save)) {
        char *tab = strchr(line, '\t');
        if (!tab) continue;
        *tab = 0;
        char *first = tab + 1, *second = strchr(first, '\t');
        if (second) *second++ = 0;
        Undo u = {0};
        u.what = !strcmp(line, "moved") ? CH_MOVE : !strcmp(line, "copied") ? CH_COPY : !strcmp(line, "made folder")
                 ? CH_FOLDER : !strcmp(line, "deleted") ? CH_DELETE : 0;
        if (!u.what || ((u.what == CH_MOVE || u.what == CH_COPY) && !second)) continue;
        u.a = au_wide(first);
        u.b = second ? au_wide(second) : NULL;
        undos[undo_count++] = u;
    }
    free(data);
    return 0;
}

/* What undoing would do, last change first. */
__declspec(dllexport) int alk_au_undo_preview(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (read_undo(au_text_of(values[0]), problem, alloc)) return 1;
    GetCurrentDirectoryW(LONG_PATH, base);
    AuText t = {0}, notes = {0};
    int possible = 0;
    for (int i = undo_count - 1; i >= 0; i--) {
        Undo *u = &undos[i];
        char *a = shown(u->a), *b = u->b ? shown(u->b) : NULL;
        switch (u->what) {
            case CH_MOVE:
                u->possible = is_file(u->b) && !is_file(u->a) && !is_folder(u->a);
                if (u->possible) au_putf(&t, "  %3d. Move \"%s\" back to \"%s\"\n", ++possible, b, a);
                else au_putf(&notes, "  \"%s\" can't go back to \"%s\": %s.\n", b, a,
                             !is_file(u->b) ? "it isn't there any more" : "a file is there now");
                break;
            case CH_COPY:
                u->possible = is_file(u->b);
                if (u->possible) au_putf(&t, "  %3d. Delete the copy \"%s\" (to the Recycle Bin)\n", ++possible, b);
                break;
            case CH_FOLDER:
                u->possible = is_folder(u->a);
                if (u->possible) au_putf(&t, "  %3d. Remove the folder \"%s\", if it is empty by then\n", ++possible,
                                         a);
                break;
            case CH_DELETE:
                au_putf(&notes, "  \"%s\" was put in the Recycle Bin: restore it from there if it's wanted.\n", a);
                break;
        }
        free(a), free(b);
    }
    char *file = shown(undoing_file);
    if (possible) {
        AuText all = {0};
        au_putf(&all, "Undoing the changes in \"%s\" would make %d change%s:\n%s", file, possible,
                possible == 1 ? "" : "s", t.text);
        if (notes.text) au_putf(&all, "%s", notes.text);
        au_putf(&all, "Then \"%s\" is deleted. Nothing has been changed yet.", file);
        *answer = (int64_t)(intptr_t)au_text(all.text, alloc);
        free(all.text);
    } else {
        AuText all = {0};
        au_putf(&all, "There is nothing in \"%s\" left to undo.\n%s", file, notes.text ? notes.text : "");
        *answer = (int64_t)(intptr_t)au_text(all.text, alloc);
        free(all.text);
    }
    free(file), free(t.text), free(notes.text);
    return 0;
}

__declspec(dllexport) int alk_au_undo_count(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem, (void)alloc;
    int n = 0;
    for (int i = 0; i < undo_count; i++) n += undos[i].possible;
    *answer = n;
    return 0;
}

__declspec(dllexport) int alk_au_undo_carry_out(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int n = 0;
    for (int i = 0; i < undo_count; i++) n += undos[i].possible;
    if (!n || !au_agreed(au_text_of(values[0]))) {
        forget_undo();
        *answer = (int64_t)(intptr_t)au_text(n ? "Nothing was changed." : "", alloc);
        return 0;
    }
    int done = 0, kept_folders = 0;
    for (int i = undo_count - 1; i >= 0; i--) {
        Undo *u = &undos[i];
        if (!u->possible) continue;
        BOOL ok = TRUE;
        switch (u->what) {
            case CH_MOVE: ok = MoveFileExW(u->b, u->a, 0); break;
            case CH_COPY: ok = to_recycle_bin(u->b); break;
            case CH_FOLDER:
                if (!RemoveDirectoryW(u->a)) kept_folders++;  /* (not empty: left as it is) */
                break;
        }
        if (!ok) {
            char *b = shown(u->b);
            au_fail(problem, alloc, "\"%s\" couldn't be put back: %s. %d change%s had been undone before it; the "
                    "undo file is kept, so 'undo the changes in' it again tries the rest.", b,
                    why(GetLastError()), done, done == 1 ? "" : "s");
            free(b);
            forget_undo();
            return 1;
        }
        done++;
    }
    DeleteFileW(undoing_file);
    char said[512];
    snprintf(said, sizeof said, "Undid %d change%s.%s", done, done == 1 ? "" : "s",
             kept_folders ? " Folders with other files in them were left." : "");
    *answer = (int64_t)(intptr_t)au_text(said, alloc);
    forget_undo();
    return 0;
}
