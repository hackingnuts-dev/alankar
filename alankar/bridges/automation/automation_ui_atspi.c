/* The automation pillar on Linux: using other programs, through AT-SPI, Linux desktops' accessibility bus (the way
   screen readers such as Orca see and use them). The same sentences, rules and words as automation_ui.c on Windows
   (read that first):

   open the program "gedit" and call it editor        starts it, and waits for its window
   form is the window titled "Order form"            a window already open (its title has these words)
   type "Hello" into editor                           into its main text (or: into the box "Name" of form)
   fill in form with details                          details: a table of box names to text
   click "Save" in editor                             asks first
   press "ctrl+s" in editor                           asks first (except keys that only move about: tab, arrows...)
   the text showing in editor, the text in the box "Total" of form, the controls in form
   close the program window editor

How each is done here:
  - finding windows and controls, reading them, typing and filling in: AT-SPI alone (typing is put into the box
    itself, where its cursor is, through AT-SPI's EditableText: nothing goes to whatever else has the keyboard);
  - clicking: the control's own action through AT-SPI (a button's "click"), and closing: the window's own
    ("window.close", as its close button does);
  - keys, and clicking a control that has no action of its own (GTK 4's tick boxes): on X11, the window is brought
    to the front (_NET_ACTIVE_WINDOW) and the keys or the click are made with the X server's XTest extension, only
    once it is the window in front. libX11 and libXtst are loaded when first needed, not linked. Wayland lets no
    program press keys or click in another's window: there the program says so, and nothing is pressed.

Rules that nothing in a program can get round, as on Windows: never on websites (browsers, and web content in other
programs: Chromium's and Gecko's), never passwords (AT-SPI's password text, or a box whose name says so), every
click and every key that could change or send something asked about first, and keys only to the window asked for. */

#include <atspi/atspi.h>
#include <ctype.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "automation.h"

/* A switch (an on/off slider, GTK 4's GtkSwitch): ATSPI_ROLE_SWITCH from AT-SPI 2.56. Older AT-SPI (Ubuntu 24.04's
   2.52) has no such name and never gives the role, so its number stands in for it there. */
#define ROLE_SWITCH ((AtspiRole)130)

extern char **environ;

enum { TITLE, PROGRAM, ID, WINDOW_FIELDS };

static int clicks_agreed;  /* "all": no more questions this run */
static int started;

static void pause_ms(int ms) {
    struct timespec t = {ms / 1000, (long)(ms % 1000) * 1000000L};
    nanosleep(&t, NULL);
}

static void quiet(const gchar *domain, GLogLevelFlags level, const gchar *message, gpointer data) {
    (void)domain, (void)level, (void)message, (void)data;
}

static int ready(char **problem, Alloc alloc) {
    if (started) return 0;
    setenv("NO_AT_BRIDGE", "0", 0);
    /* (AT-SPI's own notes about other programs on the bus, such as one without a cache, aren't this program's to
       show) */
    g_log_set_handler("dbind", G_LOG_LEVEL_WARNING | G_LOG_LEVEL_MESSAGE | G_LOG_LEVEL_INFO | G_LOG_LEVEL_DEBUG,
                      quiet, NULL);
    if (atspi_init() > 1)
        return au_fail(problem, alloc, "Linux's accessibility bus (AT-SPI) couldn't be reached, so other programs "
                       "can't be found or used. It comes with the desktop (the package at-spi2-core); this program "
                       "needs to run on the desktop, where DBUS_SESSION_BUS_ADDRESS is set.");
    started = 1;
    return 0;
}

/* --- words ------------------------------------------------------------------------------------------------------ */

/* A control's name as compared: lower case (lower: 1), no '&' or '_' before a shortcut letter, no ':' '.' or spaces
   at the end or spaces at the start. malloc'd. */
static char *tidied(const char *name, int lower) {
    char *low = lower ? g_utf8_strdown(name ? name : "", -1) : g_strdup(name ? name : "");
    size_t n = 0;
    for (char *r = low; *r; r++)
        if (*r != '&') low[n++] = *r;
    while (n && (low[n - 1] == ':' || low[n - 1] == '.' || isspace((unsigned char)low[n - 1]))) n--;
    low[n] = 0;
    char *start = low;
    while (isspace((unsigned char)*start)) start++;
    char *out = strdup(start);
    g_free(low);
    return out;
}

static char *plain(const char *name) { return tidied(name, 1); }

static int secret_name(const char *name) {
    static const char *const words[] = {"password", "passcode", "passphrase", "pin", "secret", "otp",
                                        "security code", "cvv", "cvc", "one-time code", NULL};
    char *p = plain(name);
    int found = 0;
    for (int i = 0; words[i] && !found; i++) {
        size_t n = strlen(words[i]);
        for (char *at = strstr(p, words[i]); at && !found; at = strstr(at + 1, words[i]))
            found = (at == p || !isalpha((unsigned char)at[-1])) && !isalpha((unsigned char)at[n]);
    }
    free(p);
    return found;
}

/* --- AT-SPI's objects ------------------------------------------------------------------------------------------- */

static char *name_of(AtspiAccessible *a) {  /* malloc'd */
    gchar *n = atspi_accessible_get_name(a, NULL);
    char *out = strdup(n ? n : "");
    g_free(n);
    return out;
}

static AtspiRole role_of(AtspiAccessible *a) { return atspi_accessible_get_role(a, NULL); }

static int has_state(AtspiAccessible *a, AtspiStateType state) {
    AtspiStateSet *set = atspi_accessible_get_state_set(a);
    int has = set && atspi_state_set_contains(set, state);
    if (set) g_object_unref(set);
    return has;
}

static int count_of(AtspiAccessible *a) {
    GError *e = NULL;
    int n = atspi_accessible_get_child_count(a, &e);
    if (e) g_error_free(e), n = 0;
    return n < 0 ? 0 : n > 5000 ? 5000 : n;
}

static AtspiAccessible *child(AtspiAccessible *a, int i) {
    GError *e = NULL;
    AtspiAccessible *c = atspi_accessible_get_child_at_index(a, i, &e);
    if (e) g_error_free(e);
    return c;
}

static int gone(AtspiAccessible *a) {  /* (closed: the object no longer answers, or is marked defunct) */
    GError *e = NULL;
    atspi_accessible_get_role(a, &e);
    if (e) {
        g_error_free(e);
        return 1;
    }
    return has_state(a, ATSPI_STATE_DEFUNCT);
}

/* The program a process runs, as its file is named ("gedit"). */
static void program_of(unsigned pid, char *out, size_t room) {
    char link[64], path[4096];
    out[0] = 0;
    snprintf(link, sizeof link, "/proc/%u/exe", pid);
    ssize_t n = readlink(link, path, sizeof path - 1);
    if (n > 0) {
        path[n] = 0;
        char *deleted = strstr(path, " (deleted)");
        if (deleted) *deleted = 0;
        const char *slash = strrchr(path, '/');
        snprintf(out, room, "%s", slash ? slash + 1 : path);
        return;
    }
    snprintf(link, sizeof link, "/proc/%u/comm", pid);
    FILE *f = fopen(link, "r");
    if (f) {
        if (fgets(out, (int)room, f)) out[strcspn(out, "\n")] = 0;
        fclose(f);
    }
}

static int a_browser(const char *program) {
    static const char *const browsers[] = {
        "chrome", "google-chrome", "google-chrome-stable", "google-chrome-beta", "chromium", "chromium-browser",
        "msedge", "microsoft-edge", "microsoft-edge-stable", "firefox", "firefox-esr", "firefox-bin", "brave",
        "brave-browser", "opera", "iexplore", "vivaldi", "vivaldi-bin", "arc", "waterfox", "librewolf", "tor",
        "torbrowser", "safari", "yandex", "yandex-browser", "whale", "epiphany", "gnome-web", "falkon", "konqueror",
        "midori", "qutebrowser", "seamonkey", "palemoon", "floorp", "msedgewebview2", NULL};
    char low[256];
    size_t n = 0;
    for (; program[n] && n + 1 < sizeof low; n++) low[n] = (char)tolower((unsigned char)program[n]);
    low[n] = 0;
    if (n > 4 && !strcmp(low + n - 4, ".exe")) low[n - 4] = 0;
    for (int i = 0; browsers[i]; i++)
        if (!strcmp(low, browsers[i])) return 1;
    return 0;
}

/* Web content: an application drawn by a web engine (Chromium's or Gecko's), or a web page's own parts. */
static int web_toolkit(AtspiAccessible *a) {
    AtspiAccessible *app = atspi_accessible_get_application(a, NULL);
    if (!app) return 0;
    gchar *toolkit = atspi_accessible_get_toolkit_name(app, NULL);
    int web = toolkit && (!g_ascii_strcasecmp(toolkit, "Chromium") || !g_ascii_strcasecmp(toolkit, "Chrome") ||
                          !g_ascii_strcasecmp(toolkit, "Gecko") || !g_ascii_strcasecmp(toolkit, "WebKitGTK"));
    g_free(toolkit);
    g_object_unref(app);
    return web;
}

static int web_content(AtspiAccessible *a) {
    AtspiRole r = role_of(a);
    return r == ATSPI_ROLE_DOCUMENT_WEB || r == ATSPI_ROLE_LINK || web_toolkit(a);
}

/* --- windows: the ones found are kept, and a program window's id is its place among them ------------------------ */

typedef struct {
    AtspiAccessible *frame;
    unsigned pid;
} Found;

static Found found_windows[4096];
static int found_count;

static int64_t *window_record(AtspiAccessible *frame, unsigned pid, Alloc alloc) {
    int64_t id = 0;
    for (int i = 0; i < found_count && !id; i++)
        if (found_windows[i].frame == frame) id = i + 1;
    if (!id && found_count < 4096) {
        found_windows[found_count].frame = g_object_ref(frame);
        found_windows[found_count].pid = pid;
        id = ++found_count;
    }
    char program[256];
    program_of(pid, program, sizeof program);
    char *title = name_of(frame);
    int64_t *r = (int64_t *)alloc(WINDOW_FIELDS * 8);
    r[TITLE] = (int64_t)(intptr_t)au_text(title, alloc);
    r[PROGRAM] = (int64_t)(intptr_t)au_text(program, alloc);
    r[ID] = id;
    free(title);
    return r;
}

static int refuse_websites(AtspiAccessible *frame, unsigned pid, const char *what, char **problem, Alloc alloc) {
    char program[256];
    program_of(pid, program, sizeof program);
    if (a_browser(program) || web_toolkit(frame)) {
        au_fail(problem, alloc, "%s is a web browser (%s). Alankar's automation never acts on websites: a program "
                "that needs a website's data should ask for it with 'get the page'.", what, program);
        return 1;
    }
    return 0;
}

static AtspiAccessible *window_of(const int64_t *record, unsigned *pid, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return NULL;
    int64_t id = record[ID];
    if (id < 1 || id > found_count || gone(found_windows[id - 1].frame) ||
        (kill((pid_t)found_windows[id - 1].pid, 0) != 0 && errno == ESRCH)) {
        au_fail(problem, alloc, "The window \"%s\" has closed.", au_text_of(record[TITLE]));
        return NULL;
    }
    AtspiAccessible *frame = found_windows[id - 1].frame;
    if (pid) *pid = found_windows[id - 1].pid;
    if (refuse_websites(frame, found_windows[id - 1].pid, "That window", problem, alloc)) return NULL;
    return frame;
}

static int is_window_role(AtspiRole r) {
    return r == ATSPI_ROLE_FRAME || r == ATSPI_ROLE_DIALOG || r == ATSPI_ROLE_WINDOW || r == ATSPI_ROLE_ALERT;
}

/* (a window's place on the bus, to tell the windows that were there before a program was started from its own) */
static char *key_of(AtspiAccessible *a) {
    AtspiObject *o = (AtspiObject *)a;
    return g_strdup_printf("%s %s", o->app && o->app->bus_name ? o->app->bus_name : "", o->path ? o->path : "");
}

typedef struct {
    const char *words;      /* title has these (lower case) */
    unsigned pid;
    const char *program;    /* or: belongs to this program */
    char **before;          /* windows that were there already (not these) */
    int before_count;
    AtspiAccessible *found; /* (a reference) */
    unsigned found_pid;
} Search;

/* Each window shown on the desktop, in the desktop's order; the one in front (active) is looked at first. */
static void search(Search *s, int collect) {
    AtspiAccessible *desktop = atspi_get_desktop(0);
    int apps = count_of(desktop);
    unsigned me = (unsigned)getpid();
    for (int pass = 0; pass < (collect ? 1 : 2) && !s->found; pass++)  /* (the active window first, then the rest) */
        for (int i = 0; i < apps && !s->found; i++) {
            AtspiAccessible *app = child(desktop, i);
            if (!app) continue;
            unsigned pid = atspi_accessible_get_process_id(app, NULL);
            if (pid == me) {
                g_object_unref(app);
                continue;
            }
            atspi_accessible_set_cache_mask(app, ATSPI_CACHE_NONE);
            int windows = count_of(app);
            for (int k = 0; k < windows && !s->found; k++) {
                AtspiAccessible *w = child(app, k);
                if (!w) continue;
                char *title = NULL;
                int usable = is_window_role(role_of(w)) && has_state(w, ATSPI_STATE_SHOWING) &&
                             *(title = name_of(w)) && (collect || pass == 1 || has_state(w, ATSPI_STATE_ACTIVE));
                if (usable && collect) {
                    if (s->before_count < 4096) s->before[s->before_count++] = key_of(w);
                } else if (usable) {
                    char *key = key_of(w);
                    int old = 0;
                    for (int b = 0; b < s->before_count && !old; b++) old = !strcmp(s->before[b], key);
                    g_free(key);
                    int fits = 0;
                    if (!old && s->words) {
                        char *low = plain(title);
                        fits = strstr(low, s->words) != NULL;
                        free(low);
                    } else if (!old) {
                        char program[256];
                        program_of(pid, program, sizeof program);
                        fits = pid == s->pid || (s->program && !strcmp(program, s->program));
                    }
                    if (fits) s->found = g_object_ref(w), s->found_pid = pid;
                }
                free(title);
                g_object_unref(w);
            }
            g_object_unref(app);
        }
    g_object_unref(desktop);
}

/* the window titled "Order form": the first open window whose title has these words (the one in front first); waits
   up to 5 seconds for one to appear */
int alk_au_window(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    const char *words = au_text_of(values[0]);
    char *low = plain(words);
    if (!*low) return free(low), au_fail(problem, alloc, "Say which window, by words in its title.");
    Search s = {0};
    s.words = low;
    for (int tries = 0; tries < 50 && !s.found; tries++) {
        search(&s, 0);
        if (!s.found) pause_ms(100);
    }
    free(low);
    if (!s.found) return au_fail(problem, alloc, "No open window has \"%s\" in its title.", words);
    int refused = refuse_websites(s.found, s.found_pid, "That window", problem, alloc);
    if (!refused) *answer = (int64_t)(intptr_t)window_record(s.found, s.found_pid, alloc);
    g_object_unref(s.found);
    return refused;
}

/* The program to start: a path as it is; a name of a program in the folder the program runs in (as Windows looks
   there first); otherwise the name, looked for on PATH. */
static char *program_path(const char *program) {
    if (strchr(program, '/')) return strdup(program);
    if (!access(program, X_OK)) {
        struct stat st;
        if (!stat(program, &st) && S_ISREG(st.st_mode)) {
            char *here = (char *)malloc(strlen(program) + 3);
            sprintf(here, "./%s", program);
            return here;
        }
    }
    return strdup(program);
}

static pid_t started_programs[256];
static int started_count;

/* open the program "gedit" and call it editor: starts it and waits (up to 15 seconds) for its window */
int alk_au_open(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    const char *program = au_text_of(values[0]);
    const char *slash = strrchr(program, '/');
    char name[256];
    snprintf(name, sizeof name, "%s", slash ? slash + 1 : program);
    if (a_browser(name))
        return au_fail(problem, alloc, "\"%s\" is a web browser. Alankar's automation never acts on websites.",
                       program);
    Search s = {0};
    s.before = (char **)calloc(4096, sizeof(char *));
    search(&s, 1);
    char *path = program_path(program);
    char *argv[] = {path, NULL};
    /* (its windows tell AT-SPI what is in them: Qt's only when asked to) */
    setenv("QT_LINUX_ACCESSIBILITY_ALWAYS_ON", "1", 0);
    setenv("QT_ACCESSIBILITY", "1", 0);
    posix_spawn_file_actions_t files;
    posix_spawn_file_actions_init(&files);   /* (it shows nothing in this program's terminal, as on Windows) */
    posix_spawn_file_actions_addopen(&files, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&files, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&files, 2, "/dev/null", O_WRONLY, 0);
    posix_spawnattr_t settings;
    posix_spawnattr_init(&settings);
    posix_spawnattr_setflags(&settings, POSIX_SPAWN_SETSID);   /* (its own, not ended with this program) */
    pid_t pid = 0;
    int failed = posix_spawnp(&pid, path, &files, &settings, argv, environ);
    posix_spawn_file_actions_destroy(&files);
    posix_spawnattr_destroy(&settings);
    free(path);
    if (failed) {
        for (int i = 0; i < s.before_count; i++) g_free(s.before[i]);
        free(s.before);
        return au_fail(problem, alloc, "\"%s\" couldn't be started: Linux has no program by that name (give its "
                       "full path, or the name it is started by, like \"gedit\" or \"gnome-calculator\").", program);
    }
    if (started_count < 256) started_programs[started_count++] = pid;
    s.pid = (unsigned)pid;
    s.program = name;
    for (int tries = 0; tries < 150 && !s.found; tries++) {
        int status;
        if (tries > 10 && waitpid(pid, &status, WNOHANG) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 127)
            break;   /* (it couldn't be run at all) */
        search(&s, 0);
        if (!s.found) pause_ms(100);
    }
    for (int i = 0; i < s.before_count; i++) g_free(s.before[i]);
    free(s.before);
    if (!s.found) return au_fail(problem, alloc, "\"%s\" started, but no window of its own appeared (or it doesn't "
                                 "tell Linux's accessibility bus about its windows).", program);
    int refused = refuse_websites(s.found, s.found_pid, "Its window", problem, alloc);
    if (!refused) *answer = (int64_t)(intptr_t)window_record(s.found, s.found_pid, alloc);
    g_object_unref(s.found);
    return refused;
}

/* --- X11: bringing a window to the front, and keys and clicks (libX11 and libXtst, loaded when first needed) ----- */

typedef unsigned long XID;
typedef struct {
    int type;
    unsigned long serial;
    int send_event;
    void *display;
    XID window, message_type;
    int format;
    long data[5];
} ClientMessage;
typedef union { ClientMessage message; long pad[24]; } XEventSpace;

static struct {
    int tried, ready;
    void *display;
    void *(*open)(const char *);
    XID (*root)(void *);
    XID (*atom)(void *, const char *, int);
    int (*tree)(void *, XID, XID *, XID *, XID **, unsigned *);
    int (*property)(void *, XID, XID, long, long, int, XID, XID *, int *, unsigned long *, unsigned long *,
                    unsigned char **);
    int (*free_)(void *);
    int (*send)(void *, XID, int, long, XEventSpace *);
    int (*flush)(void *);
    int (*sync)(void *, int);
    int (*translate)(void *, XID, XID, int, int, int *, int *, XID *);
    unsigned char (*keycode)(void *, XID);
    int (*key)(void *, unsigned, int, unsigned long);
    int (*button)(void *, unsigned, int, unsigned long);
    int (*motion)(void *, int, int, int, unsigned long);
} x;

static int x11(void) {
    if (x.tried) return x.ready;
    x.tried = 1;
    if (!getenv("DISPLAY")) return 0;
    void *lib = dlopen("libX11.so.6", RTLD_NOW | RTLD_LOCAL), *test = dlopen("libXtst.so.6", RTLD_NOW | RTLD_LOCAL);
    if (!lib || !test) return 0;
#define FIND(field, from, name) *(void **)&x.field = dlsym(from, name)
    FIND(open, lib, "XOpenDisplay");
    FIND(root, lib, "XDefaultRootWindow");
    FIND(atom, lib, "XInternAtom");
    FIND(tree, lib, "XQueryTree");
    FIND(property, lib, "XGetWindowProperty");
    FIND(free_, lib, "XFree");
    FIND(send, lib, "XSendEvent");
    FIND(flush, lib, "XFlush");
    FIND(sync, lib, "XSync");
    FIND(translate, lib, "XTranslateCoordinates");
    FIND(keycode, lib, "XKeysymToKeycode");
    FIND(key, test, "XTestFakeKeyEvent");
    FIND(button, test, "XTestFakeButtonEvent");
    FIND(motion, test, "XTestFakeMotionEvent");
#undef FIND
    if (!x.open || !x.root || !x.atom || !x.tree || !x.property || !x.free_ || !x.send || !x.flush || !x.sync ||
        !x.translate || !x.keycode || !x.key || !x.button || !x.motion)
        return 0;
    x.display = x.open(NULL);
    x.ready = x.display != NULL;
    return x.ready;
}

/* a window's property: its numbers (up to room), or its text; how many there are */
static long cardinals(XID w, const char *name, long *out, long room) {
    XID type;
    int format;
    unsigned long count = 0, after;
    unsigned char *data = NULL;
    if (x.property(x.display, w, x.atom(x.display, name, 0), 0, 64, 0, 0 /* AnyPropertyType */, &type, &format,
                   &count, &after, &data) != 0 || !data)
        return 0;
    long n = 0;
    if (format == 32)
        for (; n < (long)count && n < room; n++) out[n] = ((long *)data)[n];
    x.free_(data);
    return format == 32 ? n : (long)count;
}

static int text_property(XID w, const char *name, char *out, size_t room) {
    XID type;
    int format;
    unsigned long count = 0, after;
    unsigned char *data = NULL;
    out[0] = 0;
    if (x.property(x.display, w, x.atom(x.display, name, 0), 0, 1024, 0, 0, &type, &format, &count, &after,
                   &data) != 0 || !data)
        return 0;
    snprintf(out, room, "%.*s", (int)count, (char *)data);
    x.free_(data);
    return 1;
}

/* The X11 window the desktop manages for this process with this title (0: there is none: a Wayland window). */
static XID x_window_of(unsigned pid, const char *title) {
    if (!x11()) return 0;
    XID queue[8192], first = 0;
    int n = 0;
    queue[n++] = x.root(x.display);
    while (n) {
        XID w = queue[--n];
        long got[4];
        if (cardinals(w, "_NET_WM_PID", got, 1) == 1 && (unsigned)got[0] == pid && cardinals(w, "WM_STATE", got, 2)) {
            char name[1024];
            if (!text_property(w, "_NET_WM_NAME", name, sizeof name)) text_property(w, "WM_NAME", name, sizeof name);
            if (!strcmp(name, title)) return w;
            if (!first) first = w;
            continue;
        }
        XID root, parent, *kids = NULL;
        unsigned count = 0;
        if (x.tree(x.display, w, &root, &parent, &kids, &count) && kids) {
            for (unsigned i = 0; i < count && n < 8192; i++) queue[n++] = kids[i];
            x.free_(kids);
        }
    }
    return first;
}

static XID active_window(void) {
    long got[1];
    return cardinals(x.root(x.display), "_NET_ACTIVE_WINDOW", got, 1) == 1 ? (XID)got[0] : 0;
}

/* Bring it to the front (as a taskbar does: _NET_ACTIVE_WINDOW), and wait until it is: asked again every half
   second, for up to three seconds (a busy desktop's window manager can take its time, or miss the first asking),
   then a moment more, so the keyboard and the pointer have followed it there. */
static void x_ask_to_front(XID w) {
    XEventSpace e;
    memset(&e, 0, sizeof e);
    e.message.type = 33;   /* ClientMessage */
    e.message.send_event = 1;
    e.message.display = x.display;
    e.message.window = w;
    e.message.message_type = x.atom(x.display, "_NET_ACTIVE_WINDOW", 0);
    e.message.format = 32;
    e.message.data[0] = 2;   /* (asked by a tool working for the person, as a taskbar asks) */
    x.send(x.display, x.root(x.display), 0, (1L << 20) | (1L << 19), &e);
    x.flush(x.display);
}

static int x_to_front(XID w) {
    if (active_window() == w) return 1;
    for (int tries = 0; tries < 60; tries++) {
        if (tries % 10 == 0) x_ask_to_front(w);
        pause_ms(50);
        if (active_window() == w) {
            pause_ms(100);
            return 1;
        }
    }
    return 0;
}

static const char *WAYLAND =
    "\"%s\" is a Wayland window. Wayland lets no program press keys or click in another program's window (only use "
    "its controls' own actions, through the accessibility bus), so nothing was %s. Started on X11 it can be: for a "
    "GTK program, with GDK_BACKEND=x11 set; for a Qt one, QT_QPA_PLATFORM=xcb.";

/* The window, on X11 and in front, for keys or a click; 0 (and the problem said) if it can't be. */
static XID front_for_input(AtspiAccessible *frame, unsigned pid, const char *done_words, char **problem,
                           Alloc alloc) {
    char *title = name_of(frame);
    XID w = x_window_of(pid, title);
    if (!w) au_fail(problem, alloc, WAYLAND, title, done_words);
    else if (!x_to_front(w)) {
        au_fail(problem, alloc, "\"%s\" couldn't be brought to the front, so nothing was %s (keys only go to the "
                "window asked for).", title, done_words);
        w = 0;
    }
    free(title);
    return w;
}

/* --- the controls in a window ---------------------------------------------------------------------------------- */

enum { BOXES = 1, CLICKABLE = 2, READABLE = 4 };

static int is_box(AtspiRole r) {
    return r == ATSPI_ROLE_TEXT || r == ATSPI_ROLE_ENTRY || r == ATSPI_ROLE_PASSWORD_TEXT ||
           r == ATSPI_ROLE_SPIN_BUTTON || r == ATSPI_ROLE_DOCUMENT_TEXT || r == ATSPI_ROLE_COMBO_BOX ||
           r == ATSPI_ROLE_EDITBAR || r == ATSPI_ROLE_TERMINAL;
}

static int is_document(AtspiRole r) { return r == ATSPI_ROLE_DOCUMENT_TEXT || r == ATSPI_ROLE_DOCUMENT_FRAME; }

static int kind_fits(AtspiRole r, int wanted) {
    if ((wanted & BOXES) && (is_box(r) || is_document(r))) return 1;
    if ((wanted & CLICKABLE) && (r == ATSPI_ROLE_PUSH_BUTTON || r == ATSPI_ROLE_TOGGLE_BUTTON ||
                                 r == ATSPI_ROLE_MENU_ITEM || r == ATSPI_ROLE_CHECK_MENU_ITEM ||
                                 r == ATSPI_ROLE_RADIO_MENU_ITEM || r == ATSPI_ROLE_CHECK_BOX ||
                                 r == ATSPI_ROLE_RADIO_BUTTON || r == ATSPI_ROLE_LIST_ITEM || r == ATSPI_ROLE_PAGE_TAB ||
                                 r == ATSPI_ROLE_TREE_ITEM || r == ATSPI_ROLE_LINK || r == ROLE_SWITCH ||
                                 r == ATSPI_ROLE_MENU))
        return 1;
    if ((wanted & READABLE) && (r == ATSPI_ROLE_LABEL || r == ATSPI_ROLE_STATIC || r == ATSPI_ROLE_CAPTION))
        return 1;
    return 0;
}

static const char *kind_words(AtspiRole r) {
    switch (r) {
        case ATSPI_ROLE_PUSH_BUTTON: case ATSPI_ROLE_TOGGLE_BUTTON: return "button";  /* (ATSPI_ROLE_BUTTON is the same) */
        case ATSPI_ROLE_MENU_ITEM: case ATSPI_ROLE_CHECK_MENU_ITEM: case ATSPI_ROLE_RADIO_MENU_ITEM:
        case ATSPI_ROLE_MENU: return "menu item";
        case ATSPI_ROLE_CHECK_BOX: case ROLE_SWITCH: return "tick box";
        case ATSPI_ROLE_RADIO_BUTTON: return "choice";
        case ATSPI_ROLE_LIST_ITEM: return "list item";
        case ATSPI_ROLE_PAGE_TAB: return "tab";
        case ATSPI_ROLE_TREE_ITEM: return "tree item";
        case ATSPI_ROLE_LINK: return "link";
        case ATSPI_ROLE_TEXT: case ATSPI_ROLE_ENTRY: case ATSPI_ROLE_PASSWORD_TEXT: case ATSPI_ROLE_SPIN_BUTTON:
        case ATSPI_ROLE_EDITBAR: case ATSPI_ROLE_TERMINAL: return "box";
        case ATSPI_ROLE_DOCUMENT_TEXT: case ATSPI_ROLE_DOCUMENT_FRAME: return "document";
        case ATSPI_ROLE_COMBO_BOX: return "drop-down box";
        case ATSPI_ROLE_LABEL: case ATSPI_ROLE_STATIC: case ATSPI_ROLE_CAPTION: return "text";
        default: return NULL;
    }
}

typedef struct {
    AtspiAccessible **items;
    int count, room;
} Controls;

/* Every control in the window, in its order (not what is inside a control: a button's own label). References. */
static void collect(AtspiAccessible *a, Controls *c, int depth) {
    if (depth > 60 || c->count > 20000) return;
    int n = count_of(a);
    for (int i = 0; i < n; i++) {
        AtspiAccessible *k = child(a, i);
        if (!k) continue;
        AtspiRole r = role_of(k);
        if (kind_words(r)) {
            if (c->count == c->room) {
                c->room = c->room ? c->room * 2 : 64;
                c->items = (AtspiAccessible **)realloc(c->items, (size_t)c->room * sizeof *c->items);
            }
            c->items[c->count++] = k;
            if (r != ATSPI_ROLE_MENU && r != ATSPI_ROLE_COMBO_BOX) continue;   /* (a menu's items are its own) */
            collect(k, c, depth + 1);
            continue;
        }
        collect(k, c, depth + 1);
        g_object_unref(k);
    }
}

static void release(Controls *c) {
    for (int i = 0; i < c->count; i++) g_object_unref(c->items[i]);
    free(c->items);
}

/* The first control of these kinds named this (name NULL: the first of these kinds, documents before boxes), in the
   window; waits up to patience tenths of a second for it to appear. A reference: unref it. */
static AtspiAccessible *find_control(AtspiAccessible *frame, const char *name, int wanted, AtspiRole *role_found,
                                     int patience) {
    char *want = name ? plain(name) : NULL;
    AtspiAccessible *best = NULL;
    for (int tries = 0; tries < patience && !best; tries++) {
        Controls c = {0};
        collect(frame, &c, 0);
        for (int pass = 0; pass < 2 && !best; pass++)
            for (int i = 0; i < c.count && !best; i++) {
                AtspiRole r = role_of(c.items[i]);
                int fits = kind_fits(r, wanted);
                if (fits && name) {
                    if (pass) break;
                    char *have_raw = name_of(c.items[i]), *have = plain(have_raw);
                    fits = !strcmp(have, want);
                    free(have_raw), free(have);
                } else if (fits && !name) {  /* (the main text: a document, or else the first box) */
                    fits = pass == 0 ? is_document(r) || (is_box(r) && r != ATSPI_ROLE_COMBO_BOX)
                                     : kind_fits(r, BOXES);
                }
                if (fits) {
                    best = g_object_ref(c.items[i]);
                    if (role_found) *role_found = r;
                }
            }
        release(&c);
        if (!best && tries + 1 < patience) pause_ms(100);
    }
    free(want);
    return best;
}

static int not_found(AtspiAccessible *frame, const char *name, const char *what, char **problem, Alloc alloc) {
    char *t = name_of(frame);
    if (name) au_fail(problem, alloc, "\"%s\" has no %s called \"%s\" (\"the controls in\" the window lists what it "
                      "has).", t, what, name);
    else au_fail(problem, alloc, "\"%s\" has no box to type into.", t);
    free(t);
    return 1;
}

/* The box is checked before anything is typed: never a password box, never web content. */
static int refuse_box(AtspiAccessible *box, const char *name, char **problem, Alloc alloc) {
    char *said = name_of(box);
    int secret = role_of(box) == ATSPI_ROLE_PASSWORD_TEXT || secret_name(said);
    int refused = 0;
    if (secret)
        refused = au_fail(problem, alloc, "\"%s\" is for a password or other secret. Alankar's automation never types "
                          "passwords: the person types those themselves.", name ? name : said);
    else if (web_content(box))
        refused = au_fail(problem, alloc, "\"%s\" is part of a web page. Alankar's automation never acts on "
                          "websites.", name ? name : said);
    free(said);
    return refused;
}

static int read_only(AtspiAccessible *box) {
    return has_state(box, ATSPI_STATE_READ_ONLY) || !has_state(box, ATSPI_STATE_EDITABLE);
}

/* type "Hello" into editor (box "": its main text) or into the box "Name" of form: put in the box, where its cursor
   is, as typing it there would */
int alk_au_type(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], NULL, problem, alloc);
    if (!frame) return 1;
    const char *name = *au_text_of(values[1]) ? au_text_of(values[1]) : NULL, *text = au_text_of(values[2]);
    AtspiRole role = 0;
    AtspiAccessible *box = find_control(frame, name, BOXES, &role, 50);
    if (!box) return not_found(frame, name, "box", problem, alloc);
    int failed = refuse_box(box, name, problem, alloc);
    int lines = is_document(role) || has_state(box, ATSPI_STATE_MULTI_LINE);
    if (!failed && !lines && strpbrk(text, "\r\n"))
        failed = au_fail(problem, alloc, "\"%s\" holds one line, and the text has a line break in it: in a box of "
                         "one line, that would press Enter, which can send a form. Type each line separately.",
                         name ? name : "That box");
    AtspiEditableText *editable = failed ? NULL : atspi_accessible_get_editable_text_iface(box);
    if (!failed && (!editable || read_only(box)))
        failed = au_fail(problem, alloc, "%s%s%s can't be typed into (it is read-only).", name ? "\"" : "",
                         name ? name : "The window's main box", name ? "\"" : "");
    if (!failed) {
        char *clean = strdup(text), *w = clean;   /* (lines end \n, as on Linux) */
        for (const char *r = text; *r; r++)
            if (*r != '\r') *w++ = *r;
        *w = 0;
        AtspiText *t = atspi_accessible_get_text_iface(box);
        int at = t ? atspi_text_get_caret_offset(t, NULL) : 0;
        if (at < 0 && t) at = atspi_text_get_character_count(t, NULL);
        GError *e = NULL;
        gboolean ok = atspi_editable_text_insert_text(editable, at < 0 ? 0 : at, clean, (gint)strlen(clean), &e);
        if (!ok || e)
            failed = au_fail(problem, alloc, "%s%s%s couldn't be typed into%s%s.", name ? "\"" : "",
                             name ? name : "The window's main box", name ? "\"" : "", e ? ": " : "",
                             e ? e->message : "");
        else if (t)
            atspi_text_set_caret_offset(t, (at < 0 ? 0 : at) + (gint)g_utf8_strlen(clean, -1), NULL);
        if (e) g_error_free(e);
        if (t) g_object_unref(t);
        free(clean);
    }
    if (editable) g_object_unref(editable);
    g_object_unref(box);
    return failed;
}

/* fill in form with details: each box named in the first list is given the text in the second (what was in it is
   replaced). Nothing is sent: a form is sent by clicking its button, which asks first. */
int alk_au_fill(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], NULL, problem, alloc);
    if (!frame) return 1;
    const List *names = (const List *)(intptr_t)values[1], *texts = (const List *)(intptr_t)values[2];
    for (int64_t i = 0; i < names->length; i++) {  /* (every box is checked before any is filled) */
        const char *name = au_text_of(names->items[i]);
        AtspiAccessible *box = find_control(frame, name, BOXES, NULL, 50);
        if (!box) return not_found(frame, name, "box", problem, alloc);
        int refused = refuse_box(box, name, problem, alloc);
        g_object_unref(box);
        if (refused) return 1;
        if (strpbrk(au_text_of(texts->items[i]), "\r\n"))
            return au_fail(problem, alloc, "The text for \"%s\" has a line break in it: a form's box holds one line.",
                           name);
    }
    for (int64_t i = 0; i < names->length; i++) {
        const char *name = au_text_of(names->items[i]);
        AtspiAccessible *box = find_control(frame, name, BOXES, NULL, 50);
        if (!box) return not_found(frame, name, "box", problem, alloc);
        AtspiEditableText *editable = atspi_accessible_get_editable_text_iface(box);
        int failed = 0;
        if (editable && !read_only(box)) {
            GError *e = NULL;
            if (!atspi_editable_text_set_text_contents(editable, au_text_of(texts->items[i]), &e) || e)
                failed = au_fail(problem, alloc, "\"%s\" couldn't be filled in.", name);
            if (e) g_error_free(e);
        } else {
            failed = au_fail(problem, alloc, "\"%s\" can't be written in (it is read-only).", name);
        }
        if (editable) g_object_unref(editable);
        g_object_unref(box);
        if (failed) return 1;
    }
    return 0;
}

/* --- clicking and keys: asked about first ---------------------------------------------------------------------- */

/* The question asked before click "Save" in editor; "" if the person already said all. */
int alk_au_click_question(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], NULL, problem, alloc);
    if (!frame) return 1;
    /* (found first, so a button that isn't there, or a link, fails before the person is asked anything) */
    const char *name = au_text_of(values[1]);
    AtspiAccessible *e = find_control(frame, name, CLICKABLE, NULL, 50);
    if (!e) return not_found(frame, name, "button or menu item", problem, alloc);
    int web = web_content(e);
    g_object_unref(e);
    if (web) return au_fail(problem, alloc, "\"%s\" is a link or part of a web page. Alankar's automation never acts "
                            "on websites.", name);
    char *title = name_of(frame), said[1024];
    if (clicks_agreed) said[0] = 0;
    else snprintf(said, sizeof said, "Click \"%s\" in \"%s\"? Type yes to click it, no not to, or all to click and "
                  "press keys without asking again this time:", name, title);
    free(title);
    *answer = (int64_t)(intptr_t)au_text(said, alloc);
    return 0;
}

static int said_no(const char *answer, const char *what, char **problem, Alloc alloc) {
    int agreed = au_agreed(answer);
    if (agreed == 2) clicks_agreed = 1;
    if (!agreed) return au_fail(problem, alloc, "Not done: the person said no to %s.", what);
    return 0;
}

/* A control's own action that clicks it: "click", "press", "activate", "toggle" (or its only one). -1: none. */
static int click_action(AtspiAction *action) {
    int n = action ? atspi_action_get_n_actions(action, NULL) : 0;
    static const char *const wanted[] = {"click", "press", "activate", "toggle", "select", "open", NULL};
    for (int k = 0; wanted[k]; k++)
        for (int i = 0; i < n; i++) {
            gchar *called = atspi_action_get_action_name(action, i, NULL);
            int fits = called && !g_ascii_strcasecmp(called, wanted[k]);
            g_free(called);
            if (fits) return i;
        }
    return n == 1 ? 0 : -1;
}

/* A click with the mouse, in the middle of the control (X11, with the window in front). */
static int x_click(AtspiAccessible *frame, unsigned pid, AtspiAccessible *control, char **problem, Alloc alloc) {
    AtspiComponent *c = atspi_accessible_get_component_iface(control);
    AtspiRect *at = c ? atspi_component_get_extents(c, ATSPI_COORD_TYPE_WINDOW, NULL) : NULL;
    if (c) g_object_unref(c);
    if (!at || at->width <= 0 || at->height <= 0) {
        if (at) g_free(at);
        return au_fail(problem, alloc, "That control doesn't say where it is, so it couldn't be clicked.");
    }
    XID w = front_for_input(frame, pid, "clicked", problem, alloc);
    if (!w) return g_free(at), 1;
    long frame_extents[4] = {0, 0, 0, 0};   /* (GTK's shadow round a window it draws its own title bar on) */
    cardinals(w, "_GTK_FRAME_EXTENTS", frame_extents, 4);
    int left = 0, top = 0;
    XID unused;
    x.translate(x.display, w, x.root(x.display), 0, 0, &left, &top, &unused);
    int cx = left + (int)frame_extents[0] + at->x + at->width / 2, cy = top + (int)frame_extents[2] + at->y +
             at->height / 2;
    g_free(at);
    x.motion(x.display, -1, cx, cy, 0);
    x.flush(x.display);
    pause_ms(150);   /* (the pointer is over it before the button goes down) */
    if (active_window() != w) {
        x.flush(x.display);
        return au_fail(problem, alloc, "The window stopped being the one in front, so nothing was clicked.");
    }
    x.button(x.display, 1, 1, 0);
    x.flush(x.display);
    pause_ms(60);
    x.button(x.display, 1, 0, 0);
    x.sync(x.display, 0);
    return 0;
}

static int ticked(AtspiAccessible *e) {
    AtspiStateSet *states = atspi_accessible_get_state_set(e);
    int yes = states && atspi_state_set_contains(states, ATSPI_STATE_CHECKED);
    if (states) g_object_unref(states);
    return yes;
}

/* After a tick box (or switch) was clicked with the mouse: did it change? A click made with XTest can be lost while
   the computer is busy (the pointer not yet over the box when the button goes down), so it waits up to 2 seconds
   for the tick to change, and clicks again if it didn't, at most twice; if it never changes, it says so. (Only a
   box that hasn't changed is clicked again, so a slow one is never ticked twice.) */
static int tick_took(AtspiAccessible *frame, unsigned pid, AtspiAccessible *e, int was, const char *name,
                     char **problem, Alloc alloc) {
    AtspiRole role = atspi_accessible_get_role(e, NULL);
    if (role != ATSPI_ROLE_CHECK_BOX && role != ROLE_SWITCH) return 0;
    for (int attempt = 0; attempt < 3; attempt++) {
        for (int waited = 0; waited < 2000 && ticked(e) == was; waited += 50) pause_ms(50);
        if (ticked(e) != was) return 0;
        if (attempt < 2 && x_click(frame, pid, e, problem, alloc)) return 1;
    }
    return au_fail(problem, alloc, "\"%s\" was clicked, but it didn't change.", name);
}

int alk_au_click(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    unsigned pid = 0;
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], &pid, problem, alloc);
    if (!frame) return 1;
    const char *name = au_text_of(values[1]);
    char what[512];
    snprintf(what, sizeof what, "clicking \"%s\"", name);
    if (!clicks_agreed && said_no(au_text_of(values[2]), what, problem, alloc)) return 1;
    AtspiAccessible *e = find_control(frame, name, CLICKABLE, NULL, 50);
    if (!e) return not_found(frame, name, "button or menu item", problem, alloc);
    int failed = 0;
    if (web_content(e)) {
        failed = au_fail(problem, alloc, "\"%s\" is a link or part of a web page. Alankar's automation never acts on "
                         "websites.", name);
    } else {
        AtspiAction *action = atspi_accessible_get_action_iface(e);
        int which = click_action(action);
        if (which >= 0) {
            GError *error = NULL;
            if (!atspi_action_do_action(action, which, &error) || error)
                failed = au_fail(problem, alloc, "\"%s\" couldn't be clicked.", name);
            if (error) g_error_free(error);
        } else {
            int was = ticked(e);
            failed = x_click(frame, pid, e, problem, alloc);   /* (a control with no action of its own) */
            failed = failed || tick_took(frame, pid, e, was, name, problem, alloc);
        }
        if (action) g_object_unref(action);
        pause_ms(which >= 0 ? 350 : 100);  /* (what it does starts: GTK shows a button pressed for a quarter of a
                                              second before it does what it is for) */
        for (int round = 0; round < 2; round++) count_of(frame);   /* (and the program has handled it: it answers
                                                                       the bus only between the things it does) */
    }
    g_object_unref(e);
    return failed;
}

typedef struct {
    unsigned long keys[8];   /* X11 keysyms */
    int count;
    int moves_only;  /* only keys that move about (tab, arrows, ...): not asked about */
} Keys;

static int parse_keys(const char *written, Keys *k, char *problem, size_t room) {
    static const struct { const char *name; unsigned long key; int moves; } named[] = {
        {"ctrl", 0xffe3, 0}, {"control", 0xffe3, 0}, {"alt", 0xffe9, 0}, {"shift", 0xffe1, 1},
        {"enter", 0xff0d, 0}, {"return", 0xff0d, 0}, {"tab", 0xff09, 1}, {"escape", 0xff1b, 1},
        {"esc", 0xff1b, 1}, {"space", 0x20, 0}, {"backspace", 0xff08, 0}, {"delete", 0xffff, 0},
        {"del", 0xffff, 0}, {"up", 0xff52, 1}, {"down", 0xff54, 1}, {"left", 0xff51, 1}, {"right", 0xff53, 1},
        {"home", 0xff50, 1}, {"end", 0xff57, 1}, {"page up", 0xff55, 1}, {"pageup", 0xff55, 1},
        {"page down", 0xff56, 1}, {"pagedown", 0xff56, 1}, {NULL, 0, 0}};
    char copy[128], *save = NULL;
    snprintf(copy, sizeof copy, "%s", written);
    for (char *c = copy; *c; c++) *c = (char)tolower((unsigned char)*c);
    k->count = 0, k->moves_only = 1;
    for (char *part = strtok_r(copy, "+", &save); part; part = strtok_r(NULL, "+", &save)) {
        while (*part == ' ') part++;
        size_t n = strlen(part);
        while (n && part[n - 1] == ' ') part[--n] = 0;
        unsigned long key = 0;
        int moves = 0;
        if (!strcmp(part, "win") || !strcmp(part, "windows") || !strcmp(part, "super") || !strcmp(part, "meta")) {
            snprintf(problem, room, "The Windows key (Super) acts on the desktop itself, not on the window: it isn't "
                     "pressed here.");
            return 0;
        }
        for (int i = 0; named[i].name && !key; i++)
            if (!strcmp(part, named[i].name)) key = named[i].key, moves = named[i].moves;
        if (!key && part[0] == 'f' && atoi(part + 1) >= 1 && atoi(part + 1) <= 12)
            key = 0xffbe + (unsigned long)(atoi(part + 1) - 1);
        if (!key && n == 1 && isalnum((unsigned char)part[0])) key = (unsigned char)part[0];
        if (!key || k->count == 8) {
            snprintf(problem, room, "\"%s\" isn't a key here. Write keys like \"ctrl+s\", \"alt+f\", \"enter\", \"tab\", "
                     "\"shift+tab\", \"f5\" or \"page down\".", part);
            return 0;
        }
        k->keys[k->count++] = key;
        k->moves_only &= moves;
    }
    if (!k->count) {
        snprintf(problem, room, "Say which keys, like \"ctrl+s\".");
        return 0;
    }
    return 1;
}

/* The question asked before press "ctrl+s" in editor; "" if there is none to ask (keys that only move about, or the
   person already said all). */
int alk_au_press_question(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], NULL, problem, alloc);
    if (!frame) return 1;
    Keys k;
    char wrong[256], said[1024];
    if (!parse_keys(au_text_of(values[1]), &k, wrong, sizeof wrong)) return au_fail(problem, alloc, "%s", wrong);
    char *title = name_of(frame);
    if (clicks_agreed || k.moves_only) said[0] = 0;
    else snprintf(said, sizeof said, "Press %s in \"%s\"? Type yes to press it, no not to, or all to click and press "
                  "keys without asking again this time:", au_text_of(values[1]), title);
    free(title);
    *answer = (int64_t)(intptr_t)au_text(said, alloc);
    return 0;
}

int alk_au_press(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    unsigned pid = 0;
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], &pid, problem, alloc);
    if (!frame) return 1;
    Keys k;
    char wrong[256], what[256];
    if (!parse_keys(au_text_of(values[1]), &k, wrong, sizeof wrong)) return au_fail(problem, alloc, "%s", wrong);
    snprintf(what, sizeof what, "pressing %s", au_text_of(values[1]));
    if (!clicks_agreed && !k.moves_only && said_no(au_text_of(values[2]), what, problem, alloc)) return 1;
    XID w = front_for_input(frame, pid, "pressed", problem, alloc);
    if (!w) return 1;
    unsigned codes[8];
    for (int i = 0; i < k.count; i++) {
        codes[i] = x.keycode(x.display, k.keys[i]);
        if (!codes[i]) return au_fail(problem, alloc, "\"%s\" has a key this keyboard layout doesn't have.",
                                      au_text_of(values[1]));
    }
    for (int i = 0; i < k.count; i++) x.key(x.display, codes[i], 1, 0);
    for (int i = k.count - 1; i >= 0; i--) x.key(x.display, codes[i], 0, 0);
    x.sync(x.display, 0);
    pause_ms(100);
    return 0;
}

/* --- closing ---------------------------------------------------------------------------------------------------- */

/* close the program window editor (as its close button does: it may ask to save) */
int alk_au_close(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    unsigned pid = 0;
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], &pid, problem, alloc);
    if (!frame) return 1;
    AtspiAction *action = atspi_accessible_get_action_iface(frame);
    int n = action ? atspi_action_get_n_actions(action, NULL) : 0, which = -1;
    for (int i = 0; i < n && which < 0; i++) {
        gchar *called = atspi_action_get_action_name(action, i, NULL);
        if (called && (!strcmp(called, "window.close") || !g_ascii_strcasecmp(called, "close"))) which = i;
        g_free(called);
    }
    int closing = 0;
    if (which >= 0) closing = atspi_action_do_action(action, which, NULL);
    if (action) g_object_unref(action);
    if (!closing) {   /* (no action of its own: on X11, as the desktop asks, WM_DELETE_WINDOW) */
        char *title = name_of(frame);
        XID w = x_window_of(pid, title);
        if (!w) {
            au_fail(problem, alloc, "\"%s\" has no way to be closed by another program on this desktop (its window "
                    "has no close action on the accessibility bus, and it isn't an X11 window).", title);
            free(title);
            return 1;
        }
        free(title);
        XEventSpace e;
        memset(&e, 0, sizeof e);
        e.message.type = 33;
        e.message.display = x.display;
        e.message.window = w;
        e.message.message_type = x.atom(x.display, "WM_PROTOCOLS", 0);
        e.message.format = 32;
        e.message.data[0] = (long)x.atom(x.display, "WM_DELETE_WINDOW", 0);
        x.send(x.display, w, 0, 0, &e);
        x.flush(x.display);
    }
    for (int i = 0; i < 30 && !gone(frame) && !(kill((pid_t)pid, 0) != 0 && errno == ESRCH); i++) {
        for (int k = 0; k < started_count; k++)   /* (a program it started, that has ended: put away) */
            if (started_programs[k] == (pid_t)pid) waitpid(started_programs[k], NULL, WNOHANG);
        pause_ms(100);
    }
    for (int k = 0; k < started_count; k++) waitpid(started_programs[k], NULL, WNOHANG);
    return 0;
}

/* --- reading -------------------------------------------------------------------------------------------------- */

static char *text_of(AtspiAccessible *e) {  /* malloc'd */
    AtspiText *t = atspi_accessible_get_text_iface(e);
    gchar *got = NULL;
    if (t) {
        /* (to its length, not -1: GTK 4.14's (Ubuntu 24.04's) text boxes give nothing for -1) */
        gint length = atspi_text_get_character_count(t, NULL);
        got = atspi_text_get_text(t, 0, length > 0 ? length : 0, NULL);
        g_object_unref(t);
    }
    char *out = got ? strdup(got) : name_of(e);
    g_free(got);
    char *w = out;
    for (char *r = out; *r; r++) {   /* (lines end \n, as in the program's own text) */
        if (*r == '\r') {
            if (r[1] != '\n') *w++ = '\n';
            continue;
        }
        *w++ = *r;
    }
    *w = 0;
    return out;
}

/* the text showing in editor (box ""), or the text in the box "Total" of form */
int alk_au_read(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], NULL, problem, alloc);
    if (!frame) return 1;
    const char *name = *au_text_of(values[1]) ? au_text_of(values[1]) : NULL;
    AtspiAccessible *e = NULL;  /* (a box before a label with the same words: "Total:" then its box) */
    for (int tries = 0; tries < 25 && !e; tries++) {
        e = find_control(frame, name, BOXES, NULL, 1);
        if (!e && name) e = find_control(frame, name, READABLE, NULL, 1);
        if (!e) pause_ms(100);
    }
    if (!e) return not_found(frame, name, "box or text", problem, alloc);
    if (role_of(e) == ATSPI_ROLE_PASSWORD_TEXT) {
        g_object_unref(e);
        return au_fail(problem, alloc, "\"%s\" holds a password, which isn't read.", name ? name : "That box");
    }
    char *text = text_of(e);
    g_object_unref(e);
    *answer = (int64_t)(intptr_t)au_text(text, alloc);
    free(text);
    return 0;
}

/* the controls in form: what can be used, in words ("button \"Save\"", "box \"Name\"") */
int alk_au_controls(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    AtspiAccessible *frame = window_of((const int64_t *)(intptr_t)values[0], NULL, problem, alloc);
    if (!frame) return 1;
    List *out = au_list(16, alloc);
    Controls c = {0};
    collect(frame, &c, 0);
    for (int i = 0; i < c.count; i++) {
        AtspiRole r = role_of(c.items[i]);
        const char *kind = kind_words(r);
        if (!kind || !strcmp(kind, "text") || !has_state(c.items[i], ATSPI_STATE_SHOWING)) continue;
        char *raw = name_of(c.items[i]), *clean = tidied(raw, 0);
        if (*clean) {
            char line[600];
            snprintf(line, sizeof line, "%s \"%s\"", kind, clean);
            au_push(out, (int64_t)(intptr_t)au_text(line, alloc), alloc);
        }
        free(raw), free(clean);
    }
    release(&c);
    *answer = (int64_t)(intptr_t)out;
    return 0;
}
