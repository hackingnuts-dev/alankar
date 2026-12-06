/* The automation pillar on Linux: changes to files, planned, shown, agreed to, and undone. The same as
   automation_files.c is on Windows (read that first: the same plan, the same words, the same undo file), with Linux's
   own paths (UTF-8, '/', names that differ only in capitals are different files) and its Trash (the freedesktop.org
   Trash that GNOME, KDE and the other desktops share) in place of the Recycle Bin.

Nothing is ever overwritten: a file going where one is already (or will be) gets a name of its own, "photo (2).jpg",
and the plan says so; a move is made with renameat2's RENAME_NOREPLACE, a copy with O_EXCL, so a file that appears
there meanwhile isn't overwritten either. */

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#include "automation.h"

enum { CH_FOLDER = 1, CH_MOVE, CH_COPY, CH_DELETE };

typedef struct {
    int what;
    char *from, *to;   /* full paths; to is NULL for CH_DELETE and CH_FOLDER (from is the folder) */
    int renamed;       /* given a name of its own, as one was there already */
} Change;

static Change *plan;
static int planned, room, planning;
static char base[PATH_MAX];            /* the folder the program ran in when the plan began */
static char *undo_file;

/* --- paths ------------------------------------------------------------------------------------------------------ */

static char *copy_s(const char *s) {
    size_t n = strlen(s) + 1;
    char *c = (char *)malloc(n);
    memcpy(c, s, n);
    return c;
}

/* The full path, worked out from the words alone (as Windows' GetFullPathName does): from the folder the program runs
   in, with "." and ".." and doubled slashes taken out. malloc'd. */
static char *full(const char *path) {
    char cwd[PATH_MAX] = "/";
    if (path[0] != '/' && !getcwd(cwd, sizeof cwd)) strcpy(cwd, "/");
    size_t n = strlen(cwd) + strlen(path) + 3;
    char *joined = (char *)malloc(n), *out = (char *)malloc(n);
    if (path[0] == '/') snprintf(joined, n, "%s", path);
    else snprintf(joined, n, "%s/%s", cwd, path);
    size_t length = 0;
    out[0] = 0;
    char *save = NULL;
    for (char *part = strtok_r(joined, "/", &save); part; part = strtok_r(NULL, "/", &save)) {
        if (!strcmp(part, ".")) continue;
        if (!strcmp(part, "..")) {
            while (length && out[length - 1] != '/') length--;
            if (length) length--;
            out[length] = 0;
            continue;
        }
        out[length++] = '/';
        size_t k = strlen(part);
        memcpy(out + length, part, k);
        length += k;
        out[length] = 0;
    }
    if (!length) strcpy(out, "/");
    free(joined);
    return out;
}

/* A path as the person reads it: from the program's folder if it is in it. malloc'd. */
static char *shown(const char *path) {
    size_t n = strlen(base);
    if (n > 1 && !strncmp(path, base, n) && path[n] == '/') return copy_s(path + n + 1);
    return copy_s(path);
}

static int is_file(const char *p) {
    struct stat s;
    return p && !stat(p, &s) && !S_ISDIR(s.st_mode);
}

static int is_folder(const char *p) {
    struct stat s;
    return p && !stat(p, &s) && S_ISDIR(s.st_mode);
}

static int same(const char *a, const char *b) { return a && b && !strcmp(a, b); }

static const char *name_of(const char *path) {
    const char *slash = strrchr(path, '/');
    return slash ? slash + 1 : path;
}

static char *folder_of(const char *path) {
    char *f = copy_s(path), *slash = strrchr(f, '/');
    if (slash == f) f[1] = 0;   /* (a file in /: the folder is /) */
    else if (slash) *slash = 0;
    return f;
}

/* --- the plan, as it will be when carried out ------------------------------------------------------------------ */

static int planned_away(const char *path) {  /* moved or deleted by the plan */
    for (int i = 0; i < planned; i++)
        if ((plan[i].what == CH_MOVE || plan[i].what == CH_DELETE) && same(plan[i].from, path)) return 1;
    return 0;
}

static int planned_there(const char *path) {  /* a file the plan puts there */
    for (int i = 0; i < planned; i++)
        if ((plan[i].what == CH_MOVE || plan[i].what == CH_COPY) && same(plan[i].to, path)) return 1;
    return 0;
}

static int folder_will_be(const char *path) {
    if (is_folder(path)) return 1;
    for (int i = 0; i < planned; i++)
        if (plan[i].what == CH_FOLDER && same(plan[i].from, path)) return 1;
    return 0;
}

static int taken(const char *path) {
    return ((is_file(path) || is_folder(path)) && !planned_away(path)) || planned_there(path) || folder_will_be(path);
}

static void add(int what, char *from, char *to, int renamed) {
    if (planned == room) {
        room = room ? room * 2 : 64;
        plan = (Change *)realloc(plan, (size_t)room * sizeof(Change));
    }
    plan[planned].what = what, plan[planned].from = from, plan[planned].to = to, plan[planned].renamed = renamed;
    planned++;
}

static void add_folder(const char *path) {  /* (and the folders it is in, if they aren't there either) */
    if (folder_will_be(path) || strlen(path) <= 1) return;
    char *parent = folder_of(path);
    if (strcmp(parent, path)) add_folder(parent);
    free(parent);
    add(CH_FOLDER, copy_s(path), NULL, 0);
}

/* A name of its own for a file going where one is (or will be): "photo (2).jpg". malloc'd. */
static char *free_name(const char *path, int *renamed) {
    *renamed = 0;
    if (!taken(path)) return copy_s(path);
    const char *name = name_of(path), *dot = strrchr(name, '.');
    size_t stem = dot && dot != name ? (size_t)(dot - path) : strlen(path);
    size_t n = strlen(path) + 16;
    char *out = (char *)malloc(n);
    for (int k = 2;; k++) {
        snprintf(out, n, "%.*s (%d)%s", (int)stem, path, k, dot && dot != name ? dot : "");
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

static int need_file(const char *path, const char *what, char **problem, Alloc alloc) {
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
int alk_au_plan_begin(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (planning) return au_fail(problem, alloc, "A plan of changes can't be made inside another.");
    forget_plan();
    if (!getcwd(base, sizeof base)) strcpy(base, "/");
    free(undo_file);
    undo_file = full(*au_text_of(values[0]) ? au_text_of(values[0]) : "changes.undo");
    planning = 1;
    return 0;
}

static int plan_move_to(int what, char *from, char *to) {
    if (same(from, to)) {
        free(from), free(to);
        return 0;  /* (already there: nothing to do) */
    }
    char *folder = folder_of(to);
    add_folder(folder);
    free(folder);
    int renamed;
    char *where = free_name(to, &renamed);
    free(to);
    add(what, from, where, renamed);
    return 0;
}

/* Where a file moved or copied to target goes: into it, keeping its name, if target ends with / or is (or will be)
   a folder; otherwise target itself. */
static char *destination(const char *from, const char *target) {
    size_t n = strlen(target);
    char *to = full(target);
    if (!(n && target[n - 1] == '/') && !folder_will_be(to)) return to;
    size_t length = strlen(to);
    char *into = (char *)malloc(length + strlen(name_of(from)) + 2);
    strcpy(into, to);
    if (length && into[length - 1] != '/') strcat(into, "/");
    strcat(into, name_of(from));
    free(to);
    return into;
}

/* move the file F to G (G a folder, ending with / or one that is or will be there: into it, keeping its name) */
int alk_au_plan_move(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    char *from = full(au_text_of(values[0]));
    if (need_file(from, "moved", problem, alloc)) return free(from), 1;
    return plan_move_to(CH_MOVE, from, destination(from, au_text_of(values[1])));
}

/* rename the file F to "new name" (in the same folder) */
int alk_au_plan_rename(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    const char *name = au_text_of(values[1]);
    if (!*name || strchr(name, '/') || !strcmp(name, ".") || !strcmp(name, ".."))
        return au_fail(problem, alloc, "\"%s\" can't be a file's name: a name has no / in it, and isn't . or .. on "
                       "its own. To put it in another folder, move it instead.", name);
    char *from = full(au_text_of(values[0]));
    if (need_file(from, "renamed", problem, alloc)) return free(from), 1;
    char *folder = folder_of(from);
    size_t n = strlen(folder) + strlen(name) + 2;
    char *to = (char *)malloc(n);
    snprintf(to, n, "%s%s%s", folder, strcmp(folder, "/") ? "/" : "", name);
    free(folder);
    return plan_move_to(CH_MOVE, from, to);
}

/* copy the file F to G, inside a plan */
int alk_au_plan_copy(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    char *from = full(au_text_of(values[0]));
    if (need_file(from, "copied", problem, alloc)) return free(from), 1;
    return plan_move_to(CH_COPY, from, destination(from, au_text_of(values[1])));
}

/* delete the file F, inside a plan: to the Trash */
int alk_au_plan_delete(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    char *file = full(au_text_of(values[0]));
    if (need_file(file, "deleted", problem, alloc)) return free(file), 1;
    add(CH_DELETE, file, NULL, 0);
    return 0;
}

/* make the folder F, inside a plan */
int alk_au_plan_folder(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (need_planning(problem, alloc)) return 1;
    char *folder = full(au_text_of(values[0]));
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
            char *a = folder_of(c->from), *b = folder_of(c->to);
            if (same(a, b)) au_putf(t, "Rename \"%s\" to \"%s\"", from, name_of(c->to));
            else au_putf(t, "Move \"%s\" to \"%s\"", from, to);
            free(a), free(b);
            break;
        }
        case CH_COPY:
            au_putf(t, "Copy \"%s\" to \"%s\"", from, to);
            break;
        case CH_DELETE:
            au_putf(t, "Delete \"%s\" (to the Trash)", from);
            break;
    }
    if (c->renamed) au_put(t, " (a file with that name is there already, so it gets a name of its own)");
    au_put(t, "\n");
    free(from), free(to);
}

int alk_au_plan_preview(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    AuText t = {0};
    if (!planned) au_putf(&t, "There is nothing to change in %s.", base);
    else {
        au_putf(&t, "%d change%s would be made, in %s:\n", planned, planned == 1 ? "" : "s", base);
        for (int i = 0; i < planned; i++) describe(&t, &plan[i], i + 1);
        char *undo = shown(undo_file);
        au_putf(&t, "Nothing has been changed yet. If they are made, what was done is kept in \"%s\", so they can "
                "be undone.", undo);
        free(undo);
    }
    *answer = (int64_t)(intptr_t)au_text(t.text, alloc);
    free(t.text);
    return 0;
}

int alk_au_plan_count(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem, (void)alloc;
    *answer = planned;
    return 0;
}

static void journal_line(AuText *t, const char *what, const char *a, const char *b) {
    au_putf(t, "%s\t%s%s%s\n", what, a, b ? "\t" : "", b ? b : "");
}

static int write_journal(const AuText *journal) {
    FILE *f = fopen(undo_file, "wb");
    if (!f) return 0;
    size_t wrote = fwrite(journal->text, 1, journal->length, f);
    return (fclose(f) == 0) & (wrote == journal->length);
}

/* --- moving and copying, never overwriting ---------------------------------------------------------------------- */

/* A copy of a file's bytes, its permissions and its times, at to, which must not be there yet (O_EXCL). */
static int copy_file(const char *from, const char *to) {
    int in = open(from, O_RDONLY | O_CLOEXEC);
    if (in < 0) return 0;
    struct stat s;
    fstat(in, &s);
    int out = open(to, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, s.st_mode & 07777);
    if (out < 0) {
        int error = errno;
        close(in);
        errno = error;
        return 0;
    }
    char buffer[1 << 16];
    ssize_t got;
    int ok = 1;
    while ((got = read(in, buffer, sizeof buffer)) > 0)
        for (ssize_t done = 0; done < got;) {
            ssize_t put = write(out, buffer + done, (size_t)(got - done));
            if (put < 0) {
                if (errno == EINTR) continue;
                ok = 0;
                break;
            }
            done += put;
        }
    if (got < 0) ok = 0;
    int error = errno;
    struct timespec times[2] = {s.st_atim, s.st_mtim};
    futimens(out, times);   /* (as Windows' CopyFile keeps when it was written) */
    if (close(out) != 0) ok = 0, error = errno;
    close(in);
    if (!ok) unlink(to), errno = error;
    return ok;
}

/* rename, but never over a file that is there: RENAME_NOREPLACE where the file system has it; where it hasn't
   (some network and Windows drives), a look first; across file systems, a copy, then the first one removed. */
static int move_file(const char *from, const char *to) {
#ifdef SYS_renameat2
    if (syscall(SYS_renameat2, AT_FDCWD, from, AT_FDCWD, to, 1u /* RENAME_NOREPLACE */) == 0) return 1;
    if (errno != EINVAL && errno != ENOSYS && errno != EXDEV) return 0;
    if (errno == EXDEV) goto across;
#endif
    if (!access(to, F_OK) || errno != ENOENT) {
        errno = EEXIST;
        return 0;
    }
    if (rename(from, to) == 0) return 1;
    if (errno != EXDEV) return 0;
#ifdef SYS_renameat2
across:
#endif
    if (!copy_file(from, to)) return 0;
    if (unlink(from) != 0) {
        int error = errno;
        unlink(to);
        errno = error;
        return 0;
    }
    return 1;
}

/* --- the Trash (freedesktop.org's Trash specification, as the desktops' file managers keep it) -------------------- */

static int folders_for(const char *path) {  /* make path and the folders it is in */
    char *p = copy_s(path);
    for (char *at = p + 1; *at; at++)
        if (*at == '/') {
            *at = 0;
            mkdir(p, 0700);
            *at = '/';
        }
    int ok = !mkdir(p, 0700) || errno == EEXIST;
    free(p);
    return ok;
}

/* path, as the .trashinfo file writes it: %-escaped, but for letters, digits and -_.~/ */
static void escaped(const char *path, AuText *t) {
    for (const unsigned char *c = (const unsigned char *)path; *c; c++) {
        char one[4];
        if ((*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || (*c >= '0' && *c <= '9') || strchr("-_.~/", *c))
            one[0] = (char)*c, one[1] = 0;
        else snprintf(one, sizeof one, "%%%02X", *c);
        au_put(t, one);
    }
}

/* Put a file in a Trash folder (with files/ and info/ in it): a name of its own there, its .trashinfo written first
   (made with O_EXCL: that is what claims the name), then the file moved in. */
static int into_trash(const char *trash, const char *path, const char *written_path) {
    char files[PATH_MAX], info[PATH_MAX];
    snprintf(files, sizeof files, "%s/files", trash);
    snprintf(info, sizeof info, "%s/info", trash);
    if (!folders_for(files) || !folders_for(info)) return 0;
    const char *name = name_of(path), *dot = strrchr(name, '.');
    int stem = dot && dot != name ? (int)(dot - name) : (int)strlen(name);
    for (int n = 1; n < 10000; n++) {
        char called[NAME_MAX + 16], info_file[PATH_MAX], there[PATH_MAX];
        if (n == 1) snprintf(called, sizeof called, "%s", name);
        else snprintf(called, sizeof called, "%.*s.%d%s", stem, name, n, dot && dot != name ? dot : "");
        snprintf(info_file, sizeof info_file, "%s/%s.trashinfo", info, called);
        int f = open(info_file, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
        if (f < 0) {
            if (errno == EEXIST) continue;
            return 0;
        }
        AuText t = {0};
        char when[32];
        time_t now = time(NULL);
        struct tm local;
        localtime_r(&now, &local);
        strftime(when, sizeof when, "%Y-%m-%dT%H:%M:%S", &local);
        au_put(&t, "[Trash Info]\nPath=");
        escaped(written_path, &t);
        au_putf(&t, "\nDeletionDate=%s\n", when);
        int ok = write(f, t.text, t.length) == (ssize_t)t.length;
        close(f);
        free(t.text);
        snprintf(there, sizeof there, "%s/%s", files, called);
        if (ok && syscall(SYS_renameat2, AT_FDCWD, path, AT_FDCWD, there, 1u /* RENAME_NOREPLACE */) != 0) {
            if (errno == EINVAL || errno == ENOSYS) {   /* (a file system without RENAME_NOREPLACE) */
                if (access(there, F_OK) == 0) errno = EEXIST, ok = 0;
                else ok = rename(path, there) == 0;
            } else ok = 0;
        }
        if (!ok) {
            int error = errno;
            unlink(info_file);
            errno = error;
            if (error == EEXIST) continue;
            return 0;
        }
        return 1;
    }
    errno = EEXIST;
    return 0;
}

/* The person's own Trash ($XDG_DATA_HOME/Trash) for a file on the same drive as their home folder; for one on another
   drive, that drive's own .Trash-<uid> folder at its top, as the specification says. */
static int to_trash(const char *path) {
    char home_trash[PATH_MAX];
    const char *data = getenv("XDG_DATA_HOME"), *home = getenv("HOME");
    if (data && *data == '/') snprintf(home_trash, sizeof home_trash, "%s/Trash", data);
    else if (home && *home) snprintf(home_trash, sizeof home_trash, "%s/.local/share/Trash", home);
    else {
        errno = ENOENT;
        return 0;
    }
    struct stat file, there;
    if (stat(path, &file) != 0) return 0;
    char *home_data = folder_of(home_trash);
    folders_for(home_data);
    int same_drive = stat(home_data, &there) == 0 && there.st_dev == file.st_dev;
    free(home_data);
    if (same_drive) return into_trash(home_trash, path, path);
    /* the top of the file's drive: the last folder up from it that is on the same drive */
    char *top = folder_of(path);
    for (;;) {
        char *up = folder_of(top);
        struct stat s;
        if (!strcmp(up, top) || stat(up, &s) != 0 || s.st_dev != file.st_dev) {
            free(up);
            break;
        }
        free(top);
        top = up;
    }
    char trash[PATH_MAX];
    snprintf(trash, sizeof trash, "%s%s.Trash-%u", top, strcmp(top, "/") ? "/" : "", (unsigned)getuid());
    size_t n = strlen(top);
    const char *written = strcmp(top, "/") && !strncmp(path, top, n) && path[n] == '/' ? path + n + 1 : path;
    int ok = into_trash(trash, path, written);
    free(top);
    if (!ok && errno != EEXIST) errno = EXDEV;
    return ok;
}

static const char *why(int error) {
    switch (error) {
        case EACCES:
        case EPERM:
        case EROFS: return "Linux refused (it may be read-only, or in a folder this program may not change)";
        case EBUSY:
        case ETXTBSY: return "it is in use by another program";
        case EEXIST:
        case ENOTEMPTY: return "a file with that name appeared there meanwhile";
        case ENOENT:
        case ENOTDIR: return "it isn't there any more";
        case ENOSPC:
        case EDQUOT: return "the disk is full";
        case EXDEV: return "it is on a drive that has no Trash this program can use";
        default: return "Linux couldn't do it";
    }
}

/* Carried out only if the answer was yes: each change in turn, never overwriting. */
int alk_au_plan_carry_out(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    planning = 0;
    if (!planned || !au_agreed(au_text_of(values[0]))) {
        int had = planned;
        forget_plan();
        *answer = (int64_t)(intptr_t)au_text(had ? "Nothing was changed." : "", alloc);
        return 0;
    }
    AuText journal = {0};
    time_t now = time(NULL);
    struct tm local;
    localtime_r(&now, &local);
    au_putf(&journal, "Alankar undo: changes made on %04d-%02d-%02d at %02d:%02d, in %s\n", local.tm_year + 1900,
            local.tm_mon + 1, local.tm_mday, local.tm_hour, local.tm_min, base);
    int done = 0, error = 0;
    for (; done < planned; done++) {
        Change *c = &plan[done];
        int ok = 1;
        switch (c->what) {
            case CH_FOLDER:
                if (!is_folder(c->from)) ok = mkdir(c->from, 0777) == 0;
                if (ok) journal_line(&journal, "made folder", c->from, NULL);
                break;
            case CH_MOVE:
                ok = move_file(c->from, c->to);
                if (ok) journal_line(&journal, "moved", c->from, c->to);
                break;
            case CH_COPY:
                ok = copy_file(c->from, c->to);
                if (ok) journal_line(&journal, "copied", c->from, c->to);
                break;
            case CH_DELETE:
                ok = to_trash(c->from);
                if (ok) journal_line(&journal, "deleted", c->from, NULL);
                break;
        }
        if (!ok) {
            error = errno;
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
        char said[PATH_MAX + 200];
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
    int what;          /* as Change: CH_MOVE (back), CH_COPY (the copy to the Trash), CH_FOLDER (removed if empty),
                          CH_DELETE */
    char *a, *b;
    int possible;
} Undo;

static Undo *undos;
static int undo_count;
static char *undoing_file;

static void forget_undo(void) {
    for (int i = 0; i < undo_count; i++) free(undos[i].a), free(undos[i].b);
    free(undos);
    undos = NULL, undo_count = 0;
}

static int read_undo(const char *path, char **problem, Alloc alloc) {
    forget_undo();
    free(undoing_file);
    undoing_file = full(path);
    FILE *f = fopen(undoing_file, "rb");
    if (!f)
        return au_fail(problem, alloc, "There is no undo file \"%s\": nothing was changed, or it was undone already.",
                       path);
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *data = (char *)malloc((size_t)(size > 0 ? size : 0) + 1);
    size_t got = size > 0 ? fread(data, 1, (size_t)size, f) : 0;
    fclose(f);
    data[got] = 0;
    if (strncmp(data, "Alankar undo:", 13)) {
        free(data);
        return au_fail(problem, alloc, "\"%s\" isn't an undo file that 'plan these changes:' made.", path);
    }
    int lines = 0;
    for (char *c = data; *c; c++) lines += *c == '\n';
    undos = (Undo *)calloc((size_t)lines + 1, sizeof(Undo));
    char *save = NULL;
    strtok_r(data, "\n", &save);  /* (the first line says when) */
    for (char *line = strtok_r(NULL, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        size_t n = strlen(line);
        if (n && line[n - 1] == '\r') line[n - 1] = 0;
        char *tab = strchr(line, '\t');
        if (!tab) continue;
        *tab = 0;
        char *first = tab + 1, *second = strchr(first, '\t');
        if (second) *second++ = 0;
        Undo u = {0};
        u.what = !strcmp(line, "moved") ? CH_MOVE : !strcmp(line, "copied") ? CH_COPY : !strcmp(line, "made folder")
                 ? CH_FOLDER : !strcmp(line, "deleted") ? CH_DELETE : 0;
        if (!u.what || ((u.what == CH_MOVE || u.what == CH_COPY) && !second)) continue;
        u.a = copy_s(first);
        u.b = second ? copy_s(second) : NULL;
        undos[undo_count++] = u;
    }
    free(data);
    return 0;
}

/* What undoing would do, last change first. */
int alk_au_undo_preview(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (read_undo(au_text_of(values[0]), problem, alloc)) return 1;
    if (!getcwd(base, sizeof base)) strcpy(base, "/");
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
                if (u->possible) au_putf(&t, "  %3d. Delete the copy \"%s\" (to the Trash)\n", ++possible, b);
                break;
            case CH_FOLDER:
                u->possible = is_folder(u->a);
                if (u->possible) au_putf(&t, "  %3d. Remove the folder \"%s\", if it is empty by then\n", ++possible,
                                         a);
                break;
            case CH_DELETE:
                au_putf(&notes, "  \"%s\" was put in the Trash: restore it from there if it's wanted.\n", a);
                break;
        }
        free(a), free(b);
    }
    char *file = shown(undoing_file);
    AuText all = {0};
    if (possible) {
        au_putf(&all, "Undoing the changes in \"%s\" would make %d change%s:\n", file, possible,
                possible == 1 ? "" : "s");
        au_put(&all, t.text);
        if (notes.text) au_put(&all, notes.text);
        au_putf(&all, "Then \"%s\" is deleted. Nothing has been changed yet.", file);
    } else {
        au_putf(&all, "There is nothing in \"%s\" left to undo.\n", file);
        if (notes.text) au_put(&all, notes.text);
    }
    *answer = (int64_t)(intptr_t)au_text(all.text, alloc);
    free(all.text);
    free(file), free(t.text), free(notes.text);
    return 0;
}

int alk_au_undo_count(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem, (void)alloc;
    int n = 0;
    for (int i = 0; i < undo_count; i++) n += undos[i].possible;
    *answer = n;
    return 0;
}

int alk_au_undo_carry_out(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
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
        int ok = 1;
        switch (u->what) {
            case CH_MOVE: ok = move_file(u->b, u->a); break;
            case CH_COPY: ok = to_trash(u->b); break;
            case CH_FOLDER:
                if (rmdir(u->a) != 0) kept_folders++;  /* (not empty: left as it is) */
                break;
        }
        if (!ok) {
            char *b = shown(u->b);
            au_fail(problem, alloc, "\"%s\" couldn't be put back: %s. %d change%s had been undone before it; the "
                    "undo file is kept, so 'undo the changes in' it again tries the rest.", b,
                    why(errno), done, done == 1 ? "" : "s");
            free(b);
            forget_undo();
            return 1;
        }
        done++;
    }
    unlink(undoing_file);
    char said[512];
    snprintf(said, sizeof said, "Undid %d change%s.%s", done, done == 1 ? "" : "s",
             kept_folders ? " Folders with other files in them were left." : "");
    *answer = (int64_t)(intptr_t)au_text(said, alloc);
    forget_undo();
    return 0;
}
