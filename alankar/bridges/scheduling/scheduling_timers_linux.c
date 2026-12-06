/* The time and scheduling pillar, on Linux: steps that still run after the computer restarts, as systemd user
   timers (what Linux keeps in place of Windows Task Scheduler).

   'every day at 9am, even after a restart:' doesn't wait inside the program. When the program runs, it writes a
   timer and its service into the person's own systemd folder (~/.config/systemd/user), named after the program and
   the schedule's number, always starting "alankar-" ("alankar-daily_reminder-1.timer"), enables it and says so;
   systemd then starts the program at those times (and as soon as it can, if the computer was off then: Persistent),
   told which schedule is due ('--alankar-scheduled 1'). Run that way the program does only those steps, with no
   window, and ends. Each time the program runs normally its timers are written again as it now says (and any it no
   longer has are removed); 'cancel this program's schedules' removes them all, and so does 'alankar schedules
   remove daily_reminder'. Only timers named "alankar-..." are ever looked at, changed or removed.

   Timers run as the person who set them up, while they are signed in (systemd's user manager), with no
   administrator rights. A timer that happens once removes itself after it has run (as Windows' expired tasks are).

   Included in scheduling_tasks.c (one piece), after describe(). */

#define PREFIX "alankar-"

/* --- what the program is called, and where it is ---------------------------------------------------------------- */

static void program_path(char *path, size_t size) {
    ssize_t n = readlink("/proc/self/exe", path, size - 1);
    path[n > 0 ? n : 0] = 0;
}

static void program_stem(char *stem, size_t size) {  /* daily_reminder */
    char path[4096];
    program_path(path, sizeof path);
    const char *base = strrchr(path, '/') ? strrchr(path, '/') + 1 : path;
    snprintf(stem, size, "%s", base);
    char *dot = strrchr(stem, '.');
    if (dot && dot != stem) *dot = 0;
}

/* --- a scheduled run -------------------------------------------------------------------------------------------- */

/* Was this program started by its systemd timer? Then: which schedule is due (from 1); otherwise 0. */
__declspec(dllexport) int alk_tm_scheduled_run(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem, (void)alloc;
    *answer = 0;
    FILE *f = fopen("/proc/self/cmdline", "rb");
    if (!f) return 0;
    static char line[65536];
    size_t n = fread(line, 1, sizeof line - 1, f);
    fclose(f);
    line[n] = 0;
    const char *words[512];
    int count = 0;
    for (size_t at = 0; at < n && count < 512; at += strlen(line + at) + 1) words[count++] = line + at;
    for (int i = 1; i + 1 < count; i++)
        if (!strcmp(words[i], "--alankar-scheduled")) *answer = atoi(words[i + 1]);
    return 0;
}

/* --- systemctl --user ------------------------------------------------------------------------------------------- */

extern char **environ;

/* Runs systemctl --user with these words (up to a NULL); what it said (out and err) goes in said. Gives what it ended
   with, or -1 if it couldn't be started (no systemd here). */
static int systemctl(char *said, size_t size, ...) {
    const char *words[16] = {"systemctl", "--user"};
    int n = 2;
    va_list args;
    va_start(args, size);
    for (const char *w; n < 15 && (w = va_arg(args, const char *)) != NULL;) words[n++] = w;
    va_end(args);
    words[n] = NULL;
    int pipe_ends[2];
    if (pipe(pipe_ends) != 0) return -1;
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_addopen(&actions, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_adddup2(&actions, pipe_ends[1], 1);
    posix_spawn_file_actions_adddup2(&actions, pipe_ends[1], 2);
    posix_spawn_file_actions_addclose(&actions, pipe_ends[0]);
    posix_spawn_file_actions_addclose(&actions, pipe_ends[1]);
    pid_t child;
    int failed = posix_spawnp(&child, "systemctl", &actions, NULL, (char *const *)words, environ);
    posix_spawn_file_actions_destroy(&actions);
    close(pipe_ends[1]);
    size_t got = 0;
    char buffer[512];
    ssize_t r;
    while ((r = read(pipe_ends[0], buffer, sizeof buffer)) > 0 || (r < 0 && errno == EINTR))
        for (ssize_t i = 0; i < r; i++)
            if (got + 1 < size) said[got++] = buffer[i];
    close(pipe_ends[0]);
    if (size) said[got] = 0;
    while (got && (said[got - 1] == '\n' || said[got - 1] == ' ')) said[--got] = 0;
    if (failed) return -1;
    int status = 0;
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 127;
}

/* Is systemd's user manager here to keep timers? If not, says why (and what to do) in problem. */
static int systemd_ready(const char *words, char **problem, Alloc alloc) {
    char said[600];
    int ended = systemctl(said, sizeof said, "is-system-running", NULL);
    char *first = strchr(said, '\n');
    if (first) *first = 0;
    if (ended < 0 || ended == 127)
        return tm_fail(problem, alloc, "This computer has no systemd (systemctl isn't here), which Linux keeps "
                       "schedules in, so '%s, even after a restart' couldn't be kept. Leave out ', even after a "
                       "restart' to run the schedule while the program runs.", words), 0;
    if (!strcmp(said, "running") || !strcmp(said, "degraded") || !strcmp(said, "starting") ||
        !strcmp(said, "initializing"))
        return 1;
    return tm_fail(problem, alloc, "systemd isn't running for this user here (systemctl --user said \"%s\"), so "
                   "'%s, even after a restart' couldn't be kept: Linux keeps such schedules as systemd user timers. "
                   "On WSL, turn systemd on ([boot] systemd=true in /etc/wsl.conf) and start WSL again; elsewhere, "
                   "run the program in a desktop session.", said[0] ? said : "nothing", words), 0;
}

/* --- the folder, and the timers' names --------------------------------------------------------------------------- */

static void unit_folder(char *folder, size_t size, int make) {
    const char *config = getenv("XDG_CONFIG_HOME"), *home = getenv("HOME");
    if (config && *config == '/') snprintf(folder, size, "%s/systemd/user", config);
    else snprintf(folder, size, "%s/.config/systemd/user", home && *home ? home : ".");
    if (make) {  /* (mkdir -p) */
        for (char *at = folder + 1; *at; at++)
            if (*at == '/') {
                *at = 0;
                mkdir(folder, 0755);
                *at = '/';
            }
        mkdir(folder, 0755);
    }
}

/* The program's name as part of a unit's name: letters, digits, _ . : - as they are; anything else as \xNN (as
   systemd-escape writes it). */
static void escaped_stem(char *out, size_t size) {
    char stem[1024];
    program_stem(stem, sizeof stem);
    size_t n = 0;
    for (const unsigned char *c = (const unsigned char *)stem; *c && n + 5 < size; c++) {
        if (isalnum(*c) || *c == '_' || *c == '.' || *c == ':' || *c == '-') out[n++] = (char)*c;
        else n += (size_t)snprintf(out + n, size - n, "\\x%02x", *c);
    }
    out[n] = 0;
}

/* This program's timers: "alankar-daily_reminder-1", "alankar-daily_reminder-2", ...; for each, its number. */
static int our_timers(int *numbers, char names[][300], int most) {
    char folder[4096], stem[900], start[1000];
    unit_folder(folder, sizeof folder, 0);
    escaped_stem(stem, sizeof stem);
    snprintf(start, sizeof start, PREFIX "%s-", stem);
    size_t start_length = strlen(start);
    DIR *dir = opendir(folder);
    if (!dir) return 0;
    int found = 0;
    for (struct dirent *e; (e = readdir(dir)) != NULL && found < most;) {
        size_t n = strlen(e->d_name);
        if (n <= start_length + 6 || strncmp(e->d_name, start, start_length) || strcmp(e->d_name + n - 6, ".timer"))
            continue;
        const char *rest = e->d_name + start_length;
        size_t digits = n - 6 - start_length;
        int all = digits > 0 && digits < 9;
        for (size_t i = 0; i < digits; i++) all &= isdigit((unsigned char)rest[i]) != 0;
        if (!all) continue;
        numbers[found] = atoi(rest);
        snprintf(names[found], 300, "%.*s", (int)(n - 6), e->d_name);
        found++;
    }
    closedir(dir);
    return found;
}

/* Stops and disables a timer, and removes its two files. */
static void remove_timer(const char *name) {
    char said[600], folder[4096], path[4400], timer[320];
    snprintf(timer, sizeof timer, "%s.timer", name);
    systemctl(said, sizeof said, "disable", "--now", timer, NULL);
    unit_folder(folder, sizeof folder, 0);
    snprintf(path, sizeof path, "%s/%s.timer", folder, name);
    unlink(path);
    snprintf(path, sizeof path, "%s/%s.service", folder, name);
    unlink(path);
}

/* --- the timer and its service, as systemd's unit files ---------------------------------------------------------- */

typedef struct {
    char *text;
    size_t length, room;
} Unit;

static void add(Unit *u, const char *s) {
    size_t n = strlen(s);
    if (u->length + n + 1 > u->room) {
        u->room = (u->length + n + 1) * 2;
        u->text = (char *)realloc(u->text, u->room);
    }
    memcpy(u->text + u->length, s, n + 1);
    u->length += n;
}

static void addf(Unit *u, const char *format, ...) {
    char buffer[2048];
    va_list args;
    va_start(args, format);
    vsnprintf(buffer, sizeof buffer, format, args);
    va_end(args);
    add(u, buffer);
}

/* text in a unit file, where systemd reads % as its own (a line's end can't be in it) */
static void add_plain(Unit *u, const char *s) {
    for (; *s; s++) {
        char one[2] = {*s == '\n' || *s == '\r' ? ' ' : *s, 0};
        add(u, *s == '%' ? "%%" : one);
    }
}

/* one word of a command line in a unit file: in quotes, with \, ", % and $ kept as they are */
static void add_word(Unit *u, const char *s) {
    add(u, "\"");
    for (; *s; s++) {
        char one[2] = {*s, 0};
        add(u, *s == '\\' ? "\\\\" : *s == '"' ? "\\\"" : *s == '%' ? "%%" : *s == '$' ? "$$" : one);
    }
    add(u, "\"");
}

static const char *const DAY_NAMES[7] = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};

/* when it happens, as systemd writes it (OnCalendar=), in this computer's own time zone */
static void on_calendar(Unit *u, int kind, int64_t a, int64_t b, int minute) {
    int hour = minute / 60, minutes = minute % 60;
    switch (kind) {
        case ONCE_IN:
        case ONCE_ON: {
            int64_t at = kind == ONCE_IN ? tm_now_wall() + a : a * DAY_MS + minute * MINUTE_MS;
            int y, m, d;
            tm_civil(at / DAY_MS - (at < 0), &y, &m, &d);
            int64_t in_day = at - (at / DAY_MS - (at < 0)) * DAY_MS;
            addf(u, "%04d-%02d-%02d %02d:%02d:%02d", y, m, d, (int)(in_day / 3600000), (int)(in_day / 60000 % 60),
                 (int)(in_day / 1000 % 60));
            return;
        }
        case WEEKLY: {
            int first = 1;
            for (int d = 0; d < 7; d++)
                if (a >> d & 1) addf(u, "%s%s", first ? "" : ",", DAY_NAMES[d]), first = 0;
            addf(u, " *-*-* %02d:%02d:00", hour, minutes);
            return;
        }
        case MONTHLY_NTH:  /* (the third Monday: the Monday from the 15th to the 21st; the last: in the last 7 days) */
            if (a < 0) addf(u, "%s *-*~07/1 %02d:%02d:00", DAY_NAMES[b], hour, minutes);
            else addf(u, "%s *-*-%02d..%02d %02d:%02d:00", DAY_NAMES[b], (int)(a - 1) * 7 + 1, (int)a * 7, hour, minutes);
            return;
        case MONTHLY_DAY:
            addf(u, "*-*-%02d %02d:%02d:00", (int)a, hour, minutes);
            return;
        default:  /* DAILY */
            addf(u, "*-*-* %02d:%02d:00", hour, minutes);
    }
}

static int write_file(const char *path, const Unit *u) {
    char made[4500];
    snprintf(made, sizeof made, "%s.new", path);
    FILE *f = fopen(made, "wb");
    if (!f) return 0;
    int ok = fwrite(u->text, 1, u->length, f) == u->length;
    ok &= fclose(f) == 0;
    if (ok) ok = rename(made, path) == 0;
    if (!ok) unlink(made);
    return ok;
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
    if (!systemd_ready(words, problem, alloc)) return 1;
    char folder[4096], stem[1024], name[1000], path[4096], here[4096], unit_path[4500];
    unit_folder(folder, sizeof folder, 1);
    program_stem(stem, sizeof stem);
    escaped_stem(name, sizeof name - 20);
    snprintf(name + strlen(name), 20, "-%d", number);
    memmove(name + strlen(PREFIX), name, strlen(name) + 1);
    memcpy(name, PREFIX, strlen(PREFIX));
    program_path(path, sizeof path);
    if (!getcwd(here, sizeof here)) snprintf(here, sizeof here, "%s", "/");
    Unit timer = {0}, service = {0};
    /* the timer: when */
    add(&timer, "# Made by an Alankar program (', even after a restart'). 'alankar schedules' lists it; "
                "'alankar schedules remove ");
    add_plain(&timer, stem);
    add(&timer, "' removes it.\n[Unit]\nDescription=");
    add_plain(&timer, words);
    add(&timer, ", from the Alankar program ");
    add_plain(&timer, path);
    add(&timer, "\nX-Alankar-When=");
    add_plain(&timer, words);
    add(&timer, "\nX-Alankar-Program=");
    add_plain(&timer, path);
    add(&timer, "\n\n[Timer]\nOnCalendar=");
    on_calendar(&timer, kind, values[2], values[3], minute);
    add(&timer, "\nPersistent=true\nAccuracySec=1s\n\n[Install]\nWantedBy=timers.target\n");
    /* the service: what it starts (the program, told which schedule; with no window, in the folder it ran in) */
    add(&service, "# Made by an Alankar program, with ");
    add_plain(&service, name);
    add(&service, ".timer\n[Unit]\nDescription=");
    add_plain(&service, words);
    add(&service, ", from the Alankar program ");
    add_plain(&service, path);
    add(&service, "\n\n[Service]\nType=oneshot\nWorkingDirectory=");
    add_plain(&service, here);
    add(&service, "\nExecStart=");
    add_word(&service, path);
    addf(&service, " --alankar-scheduled %d\nTimeoutStartSec=1h\n", number);
    if (kind == ONCE_IN || kind == ONCE_ON) {  /* (once it has run, it is removed, timer and all) */
        add(&service, "ExecStopPost=/bin/sh -c 'systemctl --user disable --now \"$$0.timer\"; "
                      "rm -f -- \"$$1/$$0.timer\" \"$$1/$$0.service\"' ");
        add_word(&service, name);
        add(&service, " ");
        add_word(&service, folder);
        add(&service, "\n");
    }
    snprintf(unit_path, sizeof unit_path, "%s/%s.service", folder, name);
    int written = write_file(unit_path, &service);
    snprintf(unit_path, sizeof unit_path, "%s/%s.timer", folder, name);
    written = written && write_file(unit_path, &timer);
    free(timer.text), free(service.text);
    if (!written)
        return tm_fail(problem, alloc, "The schedule '%s' couldn't be written into systemd's folder %s (%s), so it "
                       "couldn't be kept after a restart.", words, folder, strerror(errno));
    char said[1200], timer_name[1100];
    snprintf(timer_name, sizeof timer_name, "%s.timer", name);
    int ended = systemctl(said, sizeof said, "daemon-reload", NULL);
    if (ended == 0) ended = systemctl(said, sizeof said, "enable", timer_name, NULL);
    if (ended == 0) ended = systemctl(said, sizeof said, "restart", timer_name, NULL);
    if (ended != 0) {
        remove_timer(name);
        return tm_fail(problem, alloc, "systemd didn't accept the schedule '%s': %s", words,
                       said[0] ? said : "it didn't say why");
    }
    words[0] = (char)toupper((unsigned char)words[0]);
    snprintf(said, sizeof said, "%s, even after a restart: kept as the systemd user timer \"%s\" ('alankar "
             "schedules' lists it; 'alankar schedules remove %s' removes it).", words, timer_name, stem);
    *answer = (int64_t)(intptr_t)tm_text(said, alloc);
    return 0;
}

/* After keeping a program's schedules: its timers numbered beyond them (ones it no longer has) are removed. */
__declspec(dllexport) int alk_tm_keep_done(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer, (void)problem, (void)alloc;
    int numbers[256], removed = 0;
    static char names[256][300];
    int n = our_timers(numbers, names, 256);
    for (int i = 0; i < n; i++)
        if (numbers[i] > values[0] || numbers[i] < 1) remove_timer(names[i]), removed++;
    char said[600];
    if (removed) systemctl(said, sizeof said, "daemon-reload", NULL);
    return 0;
}

/* cancel this program's schedules: what was done, in words */
__declspec(dllexport) int alk_tm_cancel(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    int numbers[256];
    static char names[256][300];
    int n = our_timers(numbers, names, 256);
    for (int i = 0; i < n; i++) remove_timer(names[i]);
    char said[1200], stem[1024];
    if (n) systemctl(said, sizeof said, "daemon-reload", NULL);
    program_stem(stem, sizeof stem);
    if (n)
        snprintf(said, sizeof said, "Removed %d schedule%s of %s from systemd's user timers.", n, n == 1 ? "" : "s",
                 stem);
    else
        snprintf(said, sizeof said, "%s had no schedules in systemd's user timers.", stem);
    *answer = (int64_t)(intptr_t)tm_text(said, alloc);
    return 0;
}
