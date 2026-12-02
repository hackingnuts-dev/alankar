/* The graphics and games pillar's side of a program: every game sentence is one of these functions (alkg_...),
   called from the program through a small runtime helper (alankar/runtime/games.py), on raylib.

   The program's loop (alankar/translator/games.py) is:

       alkg_begin(stop, program's folder, escape closes the window)      once, at the start
       ... the program's steps (create a game window ..., sprites, ...)
       while alkg_next_frame():          ends the frame before (if any), then starts the next one
           the steps for keys, the mouse and controllers that were pressed
           the steps under 'every frame:'
       alkg_finish()

   For tests and benchmarks, a few settings in the environment (never needed to play):
       ALANKAR_GAME_FRAMES=n        stop after n frames, as if the window were closed
       ALANKAR_GAME_HIDDEN=1        don't show the window (it is still drawn, and can be read back)
       ALANKAR_GAME_STEP=s          each frame takes exactly s seconds of game time (and frames aren't held to
                                    60 a second), so a run is the same every time
       ALANKAR_GAME_UNCAPPED=1      frames aren't held to 60 a second (to measure how long one really takes)
       ALANKAR_GAME_SCREENSHOT=f    save the last frame as a PNG picture
       ALANKAR_GAME_STATS=1         at the end, write how long frames took (one JSON line on stderr)
       ALANKAR_GAME_LOG=1           let raylib say what it is doing
*/

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "raylib.h"

/* Windows' own functions used here (windows.h can't be included with raylib.h: both name a Rectangle). */
__declspec(dllimport) unsigned long __stdcall GetModuleFileNameA(void *module, char *name, unsigned long size);

/* On a laptop with two graphics cards, run on the faster one (NVIDIA's and AMD's drivers look for these). */
__declspec(dllexport) unsigned long NvOptimusEnablement = 0x00000001;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;

typedef void (*StopFunction)(const char *message);

static StopFunction program_stop;   /* the program's own stop: it shows the message and ends the program */
static char program_folder[1024];   /* where the program was when it was built */
static int escape_closes = 1;

static int opened, in_frame, closing;
static int64_t frames, frame_limit;
static double step_seconds, last_time, frame_seconds = 1.0 / 60, game_seconds, frame_started;
static int uncapped, want_stats;
static const char *screenshot;
static Color background = { 0, 0, 0, 255 };

/* --- stopping, files ----------------------------------------------------------------------------------- */

static void stop(const char *message) {
    if (opened) {
        if (in_frame) EndDrawing();
        CloseWindow();
        opened = 0;
    }
    if (program_stop) program_stop(message);  /* (it doesn't come back) */
    fprintf(stderr, "%s\n", message);
    exit(1);
}

static void stopf(const char *form, ...) {
    char message[2048];
    va_list args;
    va_start(args, form);
    vsnprintf(message, sizeof message, form, args);
    va_end(args);
    stop(message);
}

static int exists(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    fclose(f);
    return 1;
}

/* A file the program names: as written (from the folder it runs in), else next to the program's .exe, else in
   the folder the program was built from. NULL if it is in none of them. */
static const char *find_file(const char *name, char *found, size_t size) {
    if (exists(name)) {
        snprintf(found, size, "%s", name);
        return found;
    }
    if (name[0] == '/' || name[0] == '\\' || (name[0] && name[1] == ':')) return NULL;
    char exe[1024];
    unsigned long length = GetModuleFileNameA(NULL, exe, sizeof exe);
    if (length > 0 && length < sizeof exe) {
        char *slash = strrchr(exe, '\\');
        if (slash) {
            slash[1] = 0;
            snprintf(found, size, "%s%s", exe, name);
            if (exists(found)) return found;
        }
    }
    if (program_folder[0]) {
        snprintf(found, size, "%s\\%s", program_folder, name);
        if (exists(found)) return found;
    }
    return NULL;
}

static void quiet_log(int level, const char *text, va_list args) {
    if (level < LOG_WARNING && !getenv("ALANKAR_GAME_LOG")) return;
    vfprintf(stderr, text, args);
    fputc('\n', stderr);
}

/* --- how long frames take (ALANKAR_GAME_STATS) ------------------------------------------------------------ */

static double *frame_times, *work_times;
static int64_t timed, timed_room;
static double previous_end;

static void time_frame(double work, double whole) {
    if (!want_stats) return;
    if (timed == timed_room) {
        timed_room = timed_room ? timed_room * 2 : 4096;
        frame_times = realloc(frame_times, (size_t)timed_room * sizeof *frame_times);
        work_times = realloc(work_times, (size_t)timed_room * sizeof *work_times);
        if (!frame_times || !work_times) stop("There was no memory left for timing the frames.");
    }
    frame_times[timed] = whole;
    work_times[timed] = work;
    timed++;
}

static int by_size(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static void summarise(const char *name, double *times, int64_t count) {
    double total = 0;
    for (int64_t i = 0; i < count; i++) total += times[i];
    qsort(times, (size_t)count, sizeof *times, by_size);
    fprintf(stderr, "\"%s_mean_ms\": %.4f, \"%s_p50_ms\": %.4f, \"%s_p99_ms\": %.4f, \"%s_max_ms\": %.4f", name,
            1000 * total / count, name, 1000 * times[count / 2], name, 1000 * times[(count * 99) / 100], name,
            1000 * times[count - 1]);
}

static void write_stats(void) {
    if (!want_stats || timed < 2) return;
    int64_t count = timed - 1;  /* (the first frame includes starting up) */
    double total = 0;
    for (int64_t i = 1; i < timed; i++) total += frame_times[i];
    fprintf(stderr, "ALANKAR_GAME_STATS {\"frames\": %lld, \"fps\": %.2f, ", (long long)count, count / total);
    summarise("frame", frame_times + 1, count);
    fprintf(stderr, ", ");
    summarise("work", work_times + 1, count);
    fprintf(stderr, "}\n");
}

/* --- the window and the frames --------------------------------------------------------------------------- */

static double setting(const char *name) {
    const char *written = getenv(name);
    return written ? atof(written) : 0;
}

void alkg_begin(StopFunction stop_function, const char *folder, int64_t escape) {
    program_stop = stop_function;
    snprintf(program_folder, sizeof program_folder, "%s", folder ? folder : "");
    escape_closes = (int)escape;
}

void alkg_window(const char *title, double width, double height) {
    if (opened) stop("A program has one game window, and this one already has it.");
    if (!(width >= 1 && height >= 1 && width <= 16384 && height <= 16384))
        stopf("A game window can't be %g by %g: each side is from 1 to 16384.", width, height);
    unsigned int flags = FLAG_MSAA_4X_HINT;
    if (setting("ALANKAR_GAME_HIDDEN")) flags |= FLAG_WINDOW_HIDDEN;
    SetTraceLogCallback(quiet_log);
    SetConfigFlags(flags);
    InitWindow((int)width, (int)height, title);
    if (!IsWindowReady()) stop("The game window couldn't be opened: this computer's graphics card needs OpenGL 3.3.");
    opened = 1;
    if (!escape_closes) SetExitKey(KEY_NULL);
    frame_limit = (int64_t)setting("ALANKAR_GAME_FRAMES");
    step_seconds = setting("ALANKAR_GAME_STEP");
    uncapped = step_seconds > 0 || setting("ALANKAR_GAME_UNCAPPED") != 0;
    want_stats = setting("ALANKAR_GAME_STATS") != 0;
    screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    SetTargetFPS(uncapped ? 0 : 60);
    last_time = previous_end = GetTime();
}

static void end_frame(void) {
    double work = GetTime() - frame_started;
    if (screenshot && frame_limit && frames == frame_limit) {
        Image shot = LoadImageFromScreen();
        ExportImage(shot, screenshot);
        UnloadImage(shot);
    }
    EndDrawing();
    in_frame = 0;
    double now = GetTime();
    time_frame(work, now - previous_end);
    previous_end = now;
}

int alkg_next_frame(void) {
    if (!opened) stop("'every frame:' needs a game window: create one first, for example 'create a game window "
                      "showing \"My Game\", 800 by 450'.");
    if (in_frame) end_frame();
    if (closing || WindowShouldClose() || (frame_limit && frames >= frame_limit)) return 0;
    double now = GetTime();
    if (step_seconds > 0) frame_seconds = step_seconds;
    else if (frames > 0) frame_seconds = now - last_time;
    if (frame_seconds > 0.1) frame_seconds = 0.1;  /* (after the window was dragged, say: not one giant step) */
    last_time = now;
    game_seconds += frame_seconds;
    frames++;
    frame_started = now;
    BeginDrawing();
    ClearBackground(background);
    in_frame = 1;
    return 1;
}

void alkg_finish(void) {
    if (!opened) return;
    if (in_frame) end_frame();
    write_stats();
    CloseWindow();
    opened = 0;
}

void alkg_close(void) { closing = 1; }

double alkg_frame_time(void) { return frames ? frame_seconds : 0; }
double alkg_game_time(void) { return game_seconds; }
int64_t alkg_fps(void) { return opened ? (step_seconds > 0 ? (int64_t)llround(1 / step_seconds) : GetFPS()) : 0; }
int64_t alkg_screen_width(void) { return opened ? GetScreenWidth() : 0; }
int64_t alkg_screen_height(void) { return opened ? GetScreenHeight() : 0; }
