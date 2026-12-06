/* Safe changes to the computer on Linux: the power mode (power-profiles-daemon's power saver, balanced and
   performance, which Linux desktops show as their power modes) and a program's priority (its nice value). Nothing
   else: never voltages, firmware or fans. The checker allows these only in a program that starts with 'allow
   hardware changes'. Linux has no power plans (they are Windows'): reading or setting one says so, and what Linux
   has instead.

   Every change is put back, as on Windows (changes.c). Before the first one, the program starts a guard: a copy of
   itself (with ALANKAR_HARDWARE_GUARD set, in a session of its own, so Ctrl+C in the terminal doesn't stop it too),
   which waits for the program to end, however it ends (finishing, stopping at a mistake, Ctrl+C, kill -9), and then
   puts back everything written in the program's note (~/.local/state/alankar/hardware/<id>-<start>.txt): the power
   mode as it was before its first change, and the priority each program had. It knows the program has ended when
   the pipe between them closes, which Linux does as the program ends, whatever ends it. 'undo the hardware
   changes' puts them back at once.

   Linux lets an ordinary program lower a priority (its own, or another of the same user's programs'), but not
   raise one, not even back to where it was: that needs administrator rights (root, or the CAP_SYS_NICE capability)
   or a 'nice' limit that allows it. So a change Alankar couldn't put back isn't made, and the program says why.

   Included in system_linux.c (one piece). */

#include <signal.h>
#include <spawn.h>
#include <sys/resource.h>
#include <sys/wait.h>

extern char **environ;

/* the power modes, by Alankar's names and power-profiles-daemon's */
static const struct { const char *name, *profile; } MODES[] = {
    { "best power efficiency", "power-saver" }, { "balanced", "balanced" }, { "best performance", "performance" } };

/* the priorities, by the names Windows gives them, and the nice value each is on Linux */
static const struct { const char *name; int nice; } PRIORITIES[] = {
    { "low", 19 }, { "below normal", 10 }, { "normal", 0 }, { "above normal", -5 }, { "high", -10 },
    { "realtime", -20 } };

/* what the program has changed, and what each was before */
#define MOST_PRIORITIES 64
static struct {
    pthread_mutex_t lock;
    int mode_changed, guarded, pipe;
    char mode[64];
    struct { int64_t id; unsigned long long created; int nice; } priority[MOST_PRIORITIES];
    int priorities;
    char note[PATH_MAX];
} changed = { PTHREAD_MUTEX_INITIALIZER, 0, 0, -1 };

static unsigned long long created_at(int64_t id) {
    int kernel;
    unsigned long long busy, created;
    return process_times(id, NULL, 0, &kernel, &busy, &created) ? created : 0;
}

/* --- running a command (power-profiles-daemon's powerprofilesctl) ------------------------------------------- */

/* run a program found on PATH, with what it says (its output and its mistakes) in said; its exit code, or -1 if
   it couldn't be started (it isn't installed) */
static int run_command(char *const argv[], char *said, size_t size) {
    int out[2];
    said[0] = 0;
    if (pipe2(out, O_CLOEXEC) != 0) return -1;
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_addopen(&actions, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_adddup2(&actions, out[1], 1);
    posix_spawn_file_actions_adddup2(&actions, out[1], 2);
    pid_t pid;
    int failed = posix_spawnp(&pid, argv[0], &actions, NULL, argv, environ);
    posix_spawn_file_actions_destroy(&actions);
    close(out[1]);
    if (failed) {
        close(out[0]);
        return -1;
    }
    size_t got = 0;
    ssize_t n;
    while ((n = read(out[0], said + got, size - 1 - got)) > 0 || (n < 0 && errno == EINTR))
        if (n > 0 && (got += n) >= size - 1) break;
    said[got] = 0;
    close(out[0]);
    int status = 0;
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    trim(said);
    if (WIFEXITED(status) && WEXITSTATUS(status) == 127) return -1;   /* (the shell's "not found", if one ran it) */
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}

/* power-profiles-daemon's profile now ("balanced"), or 0 if there is none to read */
static int profile_now(char *profile, size_t size) {
    char *argv[] = { "powerprofilesctl", "get", NULL };
    return run_command(argv, profile, size) == 0 && profile[0];
}

static int set_profile(const char *profile, char *said, size_t size) {
    char *argv[] = { "powerprofilesctl", "set", (char *)profile, NULL };
    return run_command(argv, said, size) == 0;
}

static const char *NO_MODES =
    "This computer has no power modes for Linux to read: power-profiles-daemon (which Linux desktops' power modes "
    "come from) isn't installed or isn't running. GNOME and KDE come with it; elsewhere: sudo apt install "
    "power-profiles-daemon.";

static const char *NO_MODES_WSL =
    "Linux in WSL has no power modes: Windows keeps the computer's power settings to itself. Change the power mode "
    "in a program built for Windows (or in Windows' Settings).";

/* --- priorities (nice values; Linux keeps one for each thread of a program) --------------------------------- */

/* Is this program in Linux's own user namespace? (Root in another, as 'unshare -r' or a container makes, can't
   raise a priority: its rights there aren't Linux's own.) */
static int linux_own_users(void) {
    char map[256];
    unsigned long inside, outside, count;
    if (!read_text("/proc/self/uid_map", map, sizeof map)) return 1;
    return sscanf(map, "%lu %lu %lu", &inside, &outside, &count) == 3 && inside == 0 && outside == 0
           && count == 4294967295UL;
}

/* may this program give a program (or itself) this nice value, if it is lower (a higher priority) than it has? */
static int may_raise_to(int nice_) {
    if (geteuid() == 0 && linux_own_users()) return 1;
    char status[4096];
    if (read_text("/proc/self/status", status, sizeof status)) {
        const char *at = strstr(status, "CapEff:");
        if (at && (strtoull(at + 7, NULL, 16) >> 23) & 1 && linux_own_users()) return 1;   /* (CAP_SYS_NICE) */
    }
    struct rlimit limit;
    if (getrlimit(RLIMIT_NICE, &limit) != 0) return 0;
    return limit.rlim_cur == RLIM_INFINITY || 20 - nice_ <= (long long)limit.rlim_cur;
}

/* set the nice value of each of a program's threads: 0, or why not (errno) */
static int set_nice(int64_t id, int nice_) {
    char folder[64];
    snprintf(folder, sizeof folder, "/proc/%lld/task", (long long)id);
    DIR *d = opendir(folder);
    if (!d) return setpriority(PRIO_PROCESS, (id_t)id, nice_) == 0 ? 0 : errno;
    int failed = 0;
    struct dirent *e;
    while ((e = readdir(d)))
        if (isdigit((unsigned char)e->d_name[0]) && setpriority(PRIO_PROCESS, (id_t)atoll(e->d_name), nice_) != 0
            && errno != ESRCH && !failed) failed = errno;
    closedir(d);
    return failed;
}

/* --- the note, and the guard that reads it ---------------------------------------------------------------- */

/* the note: what to put back, written again (whole) after every change */
static void write_note(void) {
    if (!changed.note[0]) return;
    char text_[8192];
    int n = 0;
    if (changed.mode_changed) n += snprintf(text_ + n, sizeof text_ - n, "mode %s\n", changed.mode);
    for (int i = 0; i < changed.priorities && n < (int)sizeof text_ - 80; i++)
        n += snprintf(text_ + n, sizeof text_ - n, "priority %lld %llu %d\n", (long long)changed.priority[i].id,
                      changed.priority[i].created, changed.priority[i].nice);
    int f = open(changed.note, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (f < 0) return;
    for (int wrote = 0, k; wrote < n && (k = (int)write(f, text_ + wrote, n - wrote)) > 0;) wrote += k;
    fsync(f);
    close(f);
}

/* put back everything a note says (by the guard, or by a later program for one whose guard never ran) */
static void put_back_from(const char *note) {
    char text_[8193];
    int f = open(note, O_RDONLY | O_CLOEXEC);
    if (f < 0) return;
    ssize_t got = read(f, text_, sizeof text_ - 1);
    close(f);
    text_[got > 0 ? got : 0] = 0;
    char *keep;
    for (char *line = strtok_r(text_, "\n", &keep); line; line = strtok_r(NULL, "\n", &keep)) {
        long long id;
        unsigned long long created;
        int nice_;
        char said[512];
        if (strncmp(line, "mode ", 5) == 0) set_profile(line + 5, said, sizeof said);
        else if (sscanf(line, "priority %lld %llu %d", &id, &created, &nice_) == 3 && created_at(id) == created)
            set_nice(id, nice_);   /* (the same program, still running) */
    }
    unlink(note);
}

/* Before main: in the guard (a copy of the program), wait for the program to end, put back what its note says,
   and end, without running the program. */
__attribute__((constructor)) static void guard(void) {
    const char *said = getenv("ALANKAR_HARDWARE_GUARD");
    if (!said) return;
    const char *note = getenv("ALANKAR_HARDWARE_NOTE");
    if (!note) _exit(0);
    setsid();   /* (its own session: Ctrl+C and a closed terminal stop the program, not the guard) */
    static const int calm[] = { SIGINT, SIGHUP, SIGQUIT, SIGTSTP, SIGTTIN, SIGTTOU, SIGPIPE };
    for (size_t i = 0; i < sizeof calm / sizeof calm[0]; i++) signal(calm[i], SIG_IGN);
    int pipe_ = atoi(said);
    char unused[64];
    ssize_t n;
    while ((n = read(pipe_, unused, sizeof unused)) > 0 || (n < 0 && errno == EINTR)) {}   /* (until it ends) */
    put_back_from(note);
    _exit(0);
}

/* the folder for notes: $XDG_STATE_HOME/alankar/hardware, or ~/.local/state/alankar/hardware */
static int notes_folder(char *folder, size_t size) {
    const char *state_home = getenv("XDG_STATE_HOME"), *home = getenv("HOME");
    if (state_home && state_home[0] == '/') snprintf(folder, size, "%s", state_home);
    else if (home && home[0]) snprintf(folder, size, "%s/.local/state", home);
    else return 0;
    char *slash = folder + 1;
    while ((slash = strchr(slash, '/'))) {   /* (each folder on the way) */
        *slash = 0;
        mkdir(folder, 0700);
        *slash++ = '/';
    }
    mkdir(folder, 0700);
    size_t n = strlen(folder);
    snprintf(folder + n, size - n, "/alankar");
    mkdir(folder, 0700);
    n = strlen(folder);
    snprintf(folder + n, size - n, "/hardware");
    mkdir(folder, 0700);
    return exists(folder);
}

/* Before the first change: the note's name, any note left by a program whose guard was stopped too (put back now),
   and the guard. */
static int start_guard(char **problem, Alloc alloc) {
    if (changed.guarded) return 1;
    char folder[PATH_MAX - 64];
    if (!notes_folder(folder, sizeof folder))
        return fail(problem, alloc, "Linux didn't give this program a folder to keep a note of what it changes in "
                                    "(HOME isn't set, or ~/.local/state can't be made), so it changes nothing."), 0;
    DIR *d = opendir(folder);
    struct dirent *e;
    while (d && (e = readdir(d))) {   /* (a note whose program and guard have both ended: put it back) */
        char *end;
        long long id = strtoll(e->d_name, &end, 10);
        if (end == e->d_name || *end != '-' || !strstr(end, ".txt")) continue;
        unsigned long long created = strtoull(end + 1, NULL, 10);
        if (created_at(id) == created) continue;   /* (still running) */
        char path[PATH_MAX];
        snprintf(path, sizeof path, "%s/%s", folder, e->d_name);
        put_back_from(path);
    }
    if (d) closedir(d);
    snprintf(changed.note, sizeof changed.note, "%s/%lld-%llu.txt", folder, (long long)getpid(),
             created_at(getpid()));
    write_note();
    /* the guard: this program again, given the reading end of a pipe whose other end only this program holds */
    int ends[2];
    char exe[PATH_MAX];
    ssize_t length = readlink("/proc/self/exe", exe, sizeof exe - 1);
    if (length <= 0 || pipe2(ends, O_CLOEXEC) != 0) {
        unlink(changed.note);
        return fail(problem, alloc, "Linux didn't let this program start the guard that puts its changes back, so "
                                    "it changes nothing."), 0;
    }
    exe[length] = 0;
    int reading = fcntl(ends[0], F_DUPFD_CLOEXEC, 10);   /* (not 3 itself: the guard is given it as 3) */
    close(ends[0]);
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_addopen(&actions, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&actions, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&actions, 2, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_adddup2(&actions, reading, 3);
    posix_spawnattr_t settings;
    posix_spawnattr_init(&settings);
    sigset_t none, every;
    sigemptyset(&none);
    sigfillset(&every);
    posix_spawnattr_setsigmask(&settings, &none);
    posix_spawnattr_setsigdefault(&settings, &every);
    short flags = POSIX_SPAWN_SETSIGMASK | POSIX_SPAWN_SETSIGDEF;
#ifdef POSIX_SPAWN_SETSID
    flags |= POSIX_SPAWN_SETSID;   /* (at once, so a Ctrl+C a moment after can't reach it) */
#endif
    posix_spawnattr_setflags(&settings, flags);
    int count = 0;
    while (environ && environ[count]) count++;
    char **env = (char **)calloc(count + 3, sizeof(char *));
    char note_setting[PATH_MAX + 32];
    snprintf(note_setting, sizeof note_setting, "ALANKAR_HARDWARE_NOTE=%s", changed.note);
    int k = 0;
    for (int i = 0; i < count; i++)
        if (strncmp(environ[i], "ALANKAR_HARDWARE_", 17) != 0) env[k++] = environ[i];
    env[k++] = "ALANKAR_HARDWARE_GUARD=3";
    env[k++] = note_setting;
    env[k] = NULL;
    char *argv[] = { exe, NULL };
    pid_t pid;
    int failed = posix_spawn(&pid, exe, &actions, &settings, argv, env);
    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&settings);
    free(env);
    close(reading);
    if (failed) {
        close(ends[1]);
        unlink(changed.note);
        return fail(problem, alloc, "Linux didn't let this program start the guard that puts its changes back (%s), "
                                    "so it changes nothing.", strerror(failed)), 0;
    }
    changed.pipe = ends[1];   /* (kept open until the program ends: then the guard puts everything back) */
    changed.guarded = 1;
    return 1;
}

/* --- the power plan: Windows' alone ------------------------------------------------------------------------- */

static const char *NO_PLANS =
    "Linux has no power plans: they are Windows'. Linux has power modes instead (power saver, balanced and "
    "performance, from power-profiles-daemon): use 'the computer's power mode'.";

__declspec(dllexport) int alk_sys_power_plan(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)answer;
    return fail(problem, alloc, "%s", NO_PLANS);
}

__declspec(dllexport) int alk_sys_power_plans(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)answer;
    return fail(problem, alloc, "%s", NO_PLANS);
}

__declspec(dllexport) int alk_sys_set_power_plan(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    return fail(problem, alloc, "There is no power plan called \"%s\" to change to: Linux has no power plans (they "
                                "are Windows'). Linux has power modes instead (power saver, balanced and performance, "
                                "from power-profiles-daemon): use 'set the power mode to'.",
                (const char *)(intptr_t)values[0]);
}

/* --- the power mode ------------------------------------------------------------------------------------------ */

/* text: the power mode ("best power efficiency", "balanced", "best performance") */
__declspec(dllexport) int alk_sys_power_mode(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    char profile[256];
    if (!profile_now(profile, sizeof profile)) return fail(problem, alloc, "%s", in_wsl() ? NO_MODES_WSL : NO_MODES);
    for (int i = 0; i < 3; i++)
        if (strcmp(profile, MODES[i].profile) == 0) {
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
    for (int i = 0; i < 3; i++) {
        if (_stricmp(wanted, MODES[i].name) != 0) continue;
        char before[256], said[512];
        if (!profile_now(before, sizeof before)) return fail(problem, alloc, "%s", in_wsl() ? NO_MODES_WSL : NO_MODES);
        pthread_mutex_lock(&changed.lock);
        int ok = start_guard(problem, alloc);
        if (ok && !changed.mode_changed) {
            snprintf(changed.mode, sizeof changed.mode, "%s", before);
            changed.mode_changed = 1;
            write_note();
        }
        int set = ok && set_profile(MODES[i].profile, said, sizeof said);
        pthread_mutex_unlock(&changed.lock);
        if (!ok) return 1;
        if (!set) return fail(problem, alloc, "Linux didn't change the power mode to %s: power-profiles-daemon said "
                              "\"%s\" (not every computer has all three).", MODES[i].name,
                              said[0] ? said : "nothing");
        return 0;
    }
    return fail(problem, alloc, "There is no power mode called \"%s\": they are best power efficiency, balanced and "
                                "best performance.", wanted);
}

/* --- priorities ---------------------------------------------------------------------------------------------- */

static void program_words(int64_t id, char *out, size_t size) {
    if (id == 0) snprintf(out, size, "this program");
    else snprintf(out, size, "program %lld", (long long)id);
}

/* a program's nice value now (0 is this program), or a mistake */
static int nice_of(int64_t id, int *nice_, char **problem, Alloc alloc) {
    errno = 0;
    int found = getpriority(PRIO_PROCESS, (id_t)(id ? id : getpid()));
    if (found == -1 && errno) {
        if (errno == ESRCH) fail(problem, alloc, "There is no running program with id %lld.", (long long)id);
        else fail(problem, alloc, "Linux didn't say program %lld's priority (%s).", (long long)id, strerror(errno));
        return 0;
    }
    *nice_ = found;
    return 1;
}

/* text: a program's priority ("normal"); 0 is this program */
__declspec(dllexport) int alk_sys_priority(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int nice_;
    if (!nice_of(values[0], &nice_, problem, alloc)) return 1;
    int policy = sched_getscheduler((pid_t)(values[0] ? values[0] : getpid()));
    const char *name = policy == SCHED_FIFO || policy == SCHED_RR ? "realtime"
                     : nice_ >= 15 ? "low" : nice_ >= 5 ? "below normal" : nice_ >= -2 ? "normal"
                     : nice_ >= -7 ? "above normal" : "high";
    *answer = text_field(name, alloc);
    return 0;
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
    if (level == 5)
        return fail(problem, alloc, "Alankar doesn't give a program realtime priority: one that is busy then can "
                                    "keep the mouse, the keyboard and the disk waiting. Use high.");
    int64_t id = values[0] ? values[0] : getpid();
    char who[64];
    program_words(values[0], who, sizeof who);
    int before;
    if (!nice_of(values[0], &before, problem, alloc)) return 1;
    int target = PRIORITIES[level].nice;
    if (target < before && !may_raise_to(target))
        return fail(problem, alloc, "Linux didn't let this program give %s a higher priority: that needs "
                                    "administrator rights (root, or the CAP_SYS_NICE capability), or a 'nice' limit "
                                    "that allows it (in /etc/security/limits.conf).", who);
    if (target > before && !may_raise_to(before))
        return fail(problem, alloc, "Linux lets a program lower a priority, but not raise it again without "
                                    "administrator rights (root, or the CAP_SYS_NICE capability), so this program "
                                    "couldn't put %s's priority back when it ends, as it promises: it changes "
                                    "nothing.", who);
    pthread_mutex_lock(&changed.lock);
    int ok = start_guard(problem, alloc);
    unsigned long long created = created_at(id);
    int known = 0;
    for (int i = 0; i < changed.priorities; i++)
        if (changed.priority[i].id == id && changed.priority[i].created == created) known = 1;
    if (ok && !known && changed.priorities < MOST_PRIORITIES) {
        changed.priority[changed.priorities].id = id;
        changed.priority[changed.priorities].created = created;
        changed.priority[changed.priorities].nice = before;
        changed.priorities++;
        write_note();
    } else if (ok && !known) {
        ok = 0;
        fail(problem, alloc, "This program has changed the priority of %d programs, the most it keeps track of to "
                             "put back; it changes no more.", MOST_PRIORITIES);
    }
    int failed = ok ? set_nice(id, target) : 0;
    if (ok && failed && !known) {   /* (nothing was changed: nothing to put back) */
        changed.priorities--;
        write_note();
    }
    pthread_mutex_unlock(&changed.lock);
    if (!ok) return 1;
    if (failed == EPERM || failed == EACCES)
        return fail(problem, alloc, "Linux didn't let this program change %s: it belongs to another user (or to the "
                                    "system), and this program doesn't run as an administrator.", who);
    if (failed == ESRCH) return fail(problem, alloc, "There is no running program with id %lld.", (long long)values[0]);
    if (failed) return fail(problem, alloc, "Linux didn't change %s's priority (%s).", who, strerror(failed));
    return 0;
}

/* --- putting back ---------------------------------------------------------------------------------------------- */

/* undo the hardware changes: put back everything this program changed, now */
__declspec(dllexport) int alk_sys_undo_changes(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)answer, (void)problem, (void)alloc;
    pthread_mutex_lock(&changed.lock);
    if (changed.note[0]) put_back_from(changed.note);   /* (and the note goes: the guard then has nothing to do) */
    changed.mode_changed = changed.priorities = 0;
    if (changed.note[0]) write_note();   /* (an empty note: changes after this are put back by the guard too) */
    pthread_mutex_unlock(&changed.lock);
    return 0;
}
