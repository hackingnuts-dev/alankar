/* The graphics and games pillar's side of a program: every game sentence is one of these functions (alkg_...),
   called from the program through a small runtime helper (alankar/runtime/games.py), on raylib.

   The program's loop (alankar/translator/games.py) is:

       alkg_begin(stop, program's folder, escape closes the window, F11 switches full screen)   once, at the start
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
       ALANKAR_GAME_WINDOW_SCREENSHOT=f   save the whole window as the last frame showed it (black bars and all,
                                    when it was a different size from the game)
       ALANKAR_GAME_CHECK_DRAWN=1   look at a frame each second (and the last): is anything drawn on it (more
                                    than one colour)? (in the stats: "looked_at" and "drawn")
       ALANKAR_GAME_STATS=1         at the end, write how long frames took (one JSON line on stderr)
       ALANKAR_GAME_LOG=1           let raylib say what it is doing

   With the drawing check, or a screenshot of a hidden window, each frame is drawn on a picture of the window's size
   first, then that is shown in the window: a picture is read back the same everywhere, while a hidden window's own
   pixels may not be (OpenGL doesn't promise them; in a VirtualBox virtual machine they read back as nothing at
   all, every byte 0). Its edges aren't smoothed (multisampling) then. A screenshot of a shown window reads the
   window itself, as before (the game benchmarks compare that, byte for byte, with the C++ version's).
*/

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "raylib.h"
#include "rlgl.h"

#ifdef _WIN32
/* Windows' own functions used here (windows.h can't be included with raylib.h: both name a Rectangle). */
__declspec(dllimport) unsigned long __stdcall GetModuleFileNameA(void *module, char *name, unsigned long size);
#define SLASH '\\'
#else
#include <unistd.h>
/* (in raylib for Linux: alankar/bridges/games/raylib_linux.c) */
int alankar_has_desktop(void);
const char *alankar_no_desktop(void);
#define SLASH '/'
/* the program's own file, as Windows' GetModuleFileNameA gives it */
static unsigned long GetModuleFileNameA(void *module, char *name, unsigned long size) {
    (void)module;
    long length = (long)readlink("/proc/self/exe", name, size - 1);
    if (length <= 0) return 0;
    name[length] = 0;
    return (unsigned long)length;
}
#endif

/* On a laptop with two graphics cards, run on the faster one (NVIDIA's and AMD's drivers look for these). */
__declspec(dllexport) unsigned long NvOptimusEnablement = 0x00000001;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;

typedef void (*StopFunction)(const char *message);

static StopFunction program_stop;   /* the program's own stop: it shows the message and ends the program */
static char program_folder[1024];   /* where the program was when it was built */
static int escape_closes = 1, f11_toggles = 1;

static int opened, in_frame, closing;
static int audio_ready;
static int64_t frames, frame_limit;
static double step_seconds, last_time, frame_seconds = 1.0 / 60, game_seconds, frame_started;
static int uncapped, want_stats;
static const char *screenshot, *window_screenshot;
static Color background = { 0, 0, 0, 255 };
static int offscreen, check_drawn;     /* this frame is drawn on a picture first (see the top of this file) */
static int picture_wanted;             /* always (a screenshot of a hidden window, the drawing check) */
static int picture_made;               /* frame_picture is made (at the game's own size) */
static RenderTexture2D frame_picture;

/* The game's own size, as the program asked: it is always drawn at this size. While the window is that size too
   (every game, until it is resized, maximized or made full screen), it is drawn straight in the window, as it
   always was. Otherwise it is drawn on frame_picture, which is then shown in the window as big as fits, keeping
   its shape, in the middle, with black bars beside it or above and below it (and the mouse is worked back). */
static int game_width, game_height;
static int scaled;                         /* this frame is shown scaled */
static float shown_x, shown_y, shown_width, shown_height;   /* where the game is shown in the window, when scaled */
static int full_wanted = -1;               /* 'switch to full screen' (1) or 'leave full screen' (0), at the next
                                              frame's start; -1: nothing asked */
static Color cleared;                  /* the background colour this frame began with */
static int64_t looked_at, drawn;       /* the drawing check: frames looked at, and those with something drawn */

static void read_input(void);  /* (keys, the mouse and controllers: below) */
static void map_mouse(void);
static int make_picture(void);

/* The media pillar's bridge (alankar/bridges/media/media_bridge.c), when a program uses it, shows video and plays
   sound in this window: it sets these, so each frame its videos move on, and at the end they are put away before
   the window and the sound card are closed. */
void (*alkg_media_each_frame)(void);
void (*alkg_media_finish)(void);
void (*alkg_media_music_starts)(void);  /* (raylib's music is starting: the media pillar's music stops) */
static void keep_music_playing(void);
int alkg_key_pressed(int64_t key);

/* --- stopping, files ----------------------------------------------------------------------------------- */

static void stop(const char *message) {
    if (opened) {
        if (in_frame && offscreen) EndTextureMode();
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
        char *slash = strrchr(exe, SLASH);
        if (slash) {
            slash[1] = 0;
            snprintf(found, size, "%s%s", exe, name);
            if (exists(found)) return found;
        }
    }
    if (program_folder[0]) {
        snprintf(found, size, "%s%c%s", program_folder, SLASH, name);
        if (exists(found)) return found;
    }
    return NULL;
}

static char graphics_said[512];   /* what GLFW said when the window couldn't be opened (for no_opengl) */

/* raylib's warnings while the window opens ("GLFW: Failed to initialize Window", "SYSTEM: Failed to initialize
   platform" on a computer without OpenGL 3.3) are held: said if the window opens after all, and otherwise left
   out, for no_opengl says what happened in plain words. (ALANKAR_GAME_LOG shows everything as it comes.) */
static int opening;
static char held[2048];
static size_t held_length;

static void quiet_log(int level, const char *text, va_list args) {
    int everything = getenv("ALANKAR_GAME_LOG") != NULL;
    if (!strncmp(text, "GLFW: Error", 11)) {   /* (said in no_opengl's words instead, unless ALANKAR_GAME_LOG) */
        va_list copy;
        va_copy(copy, args);
        vsnprintf(graphics_said, sizeof graphics_said, text, copy);
        va_end(copy);
        if (!everything) return;
    }
    if (level < LOG_WARNING && !everything) return;
    if (opening && !everything) {
        int wrote = vsnprintf(held + held_length, sizeof held - held_length, text, args);
        if (wrote > 0) held_length += (size_t)wrote;
        if (held_length > sizeof held - 2) held_length = sizeof held - 2;   /* (room for the newline and the end) */
        held[held_length++] = '\n';
        held[held_length] = 0;
        return;
    }
    vfprintf(stderr, text, args);
    fputc('\n', stderr);
}

/* --- no OpenGL 3.3: what is missing, and what to do ------------------------------------------------------- */

#ifdef _WIN32
__declspec(dllimport) void *__stdcall LoadLibraryA(const char *name);
__declspec(dllimport) void *__stdcall GetProcAddress(void *module, const char *name);

/* The OpenGL this computer's driver gives a plain window ("1.1" and "GDI Generic" for Windows' basic display
   driver, as in a virtual machine without 3D or over Remote Desktop): asked through WGL in a hidden window, as
   GLFW does. 0 if it can't be asked. */
static int opengl_offered(char *version, size_t version_size, char *renderer, size_t renderer_size) {
    typedef void *(__stdcall *CreateWindowFn)(unsigned long, const char *, const char *, unsigned long, int, int,
                                               int, int, void *, void *, void *, void *);
    typedef void *(__stdcall *HandleFn)(void *);
    typedef int (__stdcall *ReleaseFn)(void *, void *);
    typedef int (__stdcall *ChooseFn)(void *, const void *);
    typedef int (__stdcall *SetFormatFn)(void *, int, const void *);
    typedef int (__stdcall *MakeCurrentFn)(void *, void *);
    typedef const char *(__stdcall *StringFn)(unsigned int);
    void *user32 = LoadLibraryA("user32.dll"), *gdi32 = LoadLibraryA("gdi32.dll"),
         *opengl = LoadLibraryA("opengl32.dll");
    if (!user32 || !gdi32 || !opengl) return 0;
    CreateWindowFn create_window = (CreateWindowFn)GetProcAddress(user32, "CreateWindowExA");
    HandleFn get_dc = (HandleFn)GetProcAddress(user32, "GetDC"), destroy = (HandleFn)GetProcAddress(user32,
                                                                                                    "DestroyWindow");
    ReleaseFn release_dc = (ReleaseFn)GetProcAddress(user32, "ReleaseDC");
    ChooseFn choose = (ChooseFn)GetProcAddress(gdi32, "ChoosePixelFormat");
    SetFormatFn set_format = (SetFormatFn)GetProcAddress(gdi32, "SetPixelFormat");
    HandleFn create_context = (HandleFn)GetProcAddress(opengl, "wglCreateContext"),
             delete_context = (HandleFn)GetProcAddress(opengl, "wglDeleteContext");
    MakeCurrentFn make_current = (MakeCurrentFn)GetProcAddress(opengl, "wglMakeCurrent");
    StringFn gl_string = (StringFn)GetProcAddress(opengl, "glGetString");
    if (!create_window || !get_dc || !destroy || !release_dc || !choose || !set_format || !create_context
        || !delete_context || !make_current || !gl_string) return 0;
    void *window = create_window(0, "STATIC", "opengl", 0, 0, 0, 16, 16, NULL, NULL, NULL, NULL);
    if (!window) return 0;
    int found = 0;
    void *dc = get_dc(window);
    /* (PIXELFORMATDESCRIPTOR: 40 bytes; size, version 1, flags draw to window | support OpenGL | double buffer,
       RGBA, 32 colour bits, 24 depth bits) */
    unsigned char pixel[40] = {40, 0, 1, 0, 0x25, 0, 0, 0, 0, 32};
    pixel[23] = 24;
    int format = dc ? choose(dc, pixel) : 0;
    if (format && set_format(dc, format, pixel)) {
        void *context = create_context(dc);
        if (context && make_current(dc, context)) {
            const char *v = gl_string(0x1F02), *r = gl_string(0x1F01);   /* (GL_VERSION, GL_RENDERER) */
            snprintf(version, version_size, "%s", v ? v : "");
            snprintf(renderer, renderer_size, "%s", r ? r : "");
            char *space = strchr(version, ' ');   /* ("1.1.0 - Build ...": the number only) */
            if (space) *space = 0;
            found = version[0] != 0;
            make_current(NULL, NULL);
        }
        if (context) delete_context(context);
    }
    if (dc) release_dc(window, dc);
    destroy(window);
    return found;
}
#endif

/* The game window couldn't be opened: say what is missing, and what to do (WHAT: "The game window"). For a
   test, ALANKAR_GAME_TEST_OPENGL ("1.1|GDI Generic") says what the driver offers, and the window isn't tried. */
static void no_opengl(const char *what) {
    char version[64] = "", renderer[160] = "", message[1400];
    const char *test = getenv("ALANKAR_GAME_TEST_OPENGL");
    int known = 0;
    if (test) {
        const char *bar = strchr(test, '|');
        snprintf(version, sizeof version, "%.*s", bar ? (int)(bar - test) : (int)strlen(test), test);
        snprintf(renderer, sizeof renderer, "%s", bar ? bar + 1 : "");
        known = version[0] != 0;
    }
#ifdef _WIN32
    else known = opengl_offered(version, sizeof version, renderer, sizeof renderer);
#endif
    int offered = snprintf(message, sizeof message, "%s couldn't be opened: it needs OpenGL 3.3, ", what);
    if (known)
        offered += snprintf(message + offered, sizeof message - offered, "and this computer's graphics driver "
                            "offers only OpenGL %s%s%s%s. ", version, renderer[0] ? " (" : "", renderer,
                            renderer[0] ? ")" : "");
    else
        offered += snprintf(message + offered, sizeof message - offered, "and this computer's graphics driver "
                            "doesn't offer it%s%s%s. ", graphics_said[0] ? " (it said: " : "", graphics_said,
                            graphics_said[0] ? ")" : "");
#ifdef _WIN32
    snprintf(message + offered, sizeof message - offered, "What to do: install the driver for the graphics card "
             "from its maker (NVIDIA, AMD or Intel), or from Windows Update; Windows' basic display driver can't "
             "draw games. In a virtual machine, turn on its 3D acceleration; over Remote Desktop, run the program "
             "on the computer itself. 'alankar doctor' checks the graphics too.");
#else
    snprintf(message + offered, sizeof message - offered, "What to do: update the graphics driver (on Ubuntu, Mesa "
             "comes with the system's updates; for an NVIDIA card, its own driver). In a virtual machine, turn on "
             "its 3D acceleration. 'alankar doctor' checks the graphics too.");
#endif
    stop(message);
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
    if (check_drawn) fprintf(stderr, ", \"looked_at\": %lld, \"drawn\": %lld", (long long)looked_at, (long long)drawn);
    fprintf(stderr, "}\n");
}

/* --- the window and the frames --------------------------------------------------------------------------- */

static double setting(const char *name) {
    const char *written = getenv(name);
    return written ? atof(written) : 0;
}

void alkg_begin(StopFunction stop_function, const char *folder, int escape, int f11) {
    program_stop = stop_function;
    snprintf(program_folder, sizeof program_folder, "%s", folder ? folder : "");
    escape_closes = (int)escape;
    f11_toggles = (int)f11;
}

void alkg_window(const char *title, double width, double height, int resizable) {
    if (opened) stop("A program has one game window, and this one already has it.");
    if (!(width >= 1 && height >= 1 && width <= 16384 && height <= 16384))
        stopf("A game window can't be %g by %g: each side is from 1 to 16384.", width, height);
    unsigned int flags = FLAG_MSAA_4X_HINT;
    int hidden = setting("ALANKAR_GAME_HIDDEN") != 0;
    if (hidden) flags |= FLAG_WINDOW_HIDDEN;
    if (resizable) flags |= FLAG_WINDOW_RESIZABLE;
    game_width = (int)width;
    game_height = (int)height;
    SetTraceLogCallback(quiet_log);
    SetConfigFlags(flags);
#ifndef _WIN32
    if (!alankar_has_desktop()) stopf("The game window couldn't be opened: %s", alankar_no_desktop());
#endif
    opening = 1;
    if (getenv("ALANKAR_GAME_TEST_OPENGL")) {   /* (for a test: see no_opengl; with what raylib says there) */
        TraceLog(LOG_WARNING, "GLFW: Failed to initialize Window");
        TraceLog(LOG_WARNING, "SYSTEM: Failed to initialize platform");
        no_opengl("The game window");
    }
    InitWindow((int)width, (int)height, title);
    opening = 0;
    if (!IsWindowReady()) no_opengl("The game window");
    if (held_length) {   /* (it opened after all: what raylib warned about is said) */
        fputs(held, stderr);
        held_length = 0;
    }
    opened = 1;
    SetExitKey(KEY_NULL);  /* (Escape is read with the other keys: see alkg_next_frame) */
    if (resizable) SetWindowMinSize(game_width < 64 ? game_width : 64, game_height < 64 ? game_height : 64);
    frame_limit = (int64_t)setting("ALANKAR_GAME_FRAMES");
    step_seconds = setting("ALANKAR_GAME_STEP");
    uncapped = step_seconds > 0 || setting("ALANKAR_GAME_UNCAPPED") != 0;
    want_stats = setting("ALANKAR_GAME_STATS") != 0;
    screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    window_screenshot = getenv("ALANKAR_GAME_WINDOW_SCREENSHOT");
    check_drawn = setting("ALANKAR_GAME_CHECK_DRAWN") != 0;
    if (check_drawn || (screenshot && hidden)) {   /* (see the top of this file) */
        picture_wanted = make_picture();
        if (!picture_wanted) fprintf(stderr, "Note: the frames couldn't be drawn on a picture first, so the "
                                             "screenshot and the drawing check read the window itself.\n");
    }
    SetTargetFPS(uncapped ? 0 : 60);
    last_time = previous_end = GetTime();
}

/* frame_picture, at the game's own size (made once, when it is first needed); 0 if it can't be made. */
static int make_picture(void) {
    if (!picture_made) {
        frame_picture = LoadRenderTexture(game_width, game_height);
        picture_made = IsRenderTextureValid(frame_picture);
        if (picture_made) SetTextureFilter(frame_picture.texture, TEXTURE_FILTER_BILINEAR);
    }
    return picture_made;
}

/* Is the window a different size from the game? Then where the game is shown in it: as big as fits, keeping its
   shape, in the middle. (A minimized window, 0 by 0, keeps what it had.) */
static void place_game(void) {
    int across = GetScreenWidth(), down = GetScreenHeight();
    if (across <= 0 || down <= 0) return;
    scaled = (across != game_width || down != game_height) && make_picture();
    if (!scaled) return;
    float scale = fminf((float)across / game_width, (float)down / game_height);
    shown_width = game_width * scale;
    shown_height = game_height * scale;
    shown_x = floorf((across - shown_width) / 2);
    shown_y = floorf((down - shown_height) / 2);
}

static int full_screen_now(void) { return IsWindowState(FLAG_BORDERLESS_WINDOWED_MODE); }

/* 'switch to full screen', 'leave full screen' and F11, between frames: the window covers the whole screen,
   without a border (the screen keeps its resolution), or goes back to the size and place it had. */
static void change_full_screen(void) {
    if (full_wanted >= 0 && full_wanted != full_screen_now()) ToggleBorderlessWindowed();
    full_wanted = -1;
}

/* The frame just drawn, as a picture the right way up (from the picture it was drawn on, or the window). */
static Image this_frame(void) {
    if (!offscreen) {
        rlDrawRenderBatchActive();  /* (what was drawn is sent to the card at the frame's end) */
        return LoadImageFromScreen();
    }
    Image image = LoadImageFromTexture(frame_picture.texture);
    ImageFlipVertical(&image);  /* (a picture drawn on is stored bottom row first) */
    return image;
}

/* Is anything drawn on the frame: more than one colour on it? (One colour all over is a background, or the screen
   filled with a colour, and nothing on it.) */
static int something_drawn(Image *image) {
    ImageFormat(image, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
    const unsigned char *p = image->data, *first = image->data;
    int64_t count = (int64_t)image->width * image->height;
    for (int64_t i = 0; i < count; i++, p += 4)
        if (abs(p[0] - first[0]) > 2 || abs(p[1] - first[1]) > 2 || abs(p[2] - first[2]) > 2) return 1;
    return 0;
}

static void end_frame(void) {
    double work = GetTime() - frame_started;
    int last = frame_limit && frames == frame_limit;
    if (offscreen) EndTextureMode();
    if (check_drawn && (frames % 60 == 1 || last)) {   /* (the first frame, one each second, and the last) */
        Image image = this_frame();
        looked_at++;
        drawn += something_drawn(&image);
        UnloadImage(image);
    }
    if (screenshot && last) {
        Image shot = this_frame();
        ExportImage(shot, screenshot);
        UnloadImage(shot);
    }
    if (offscreen) {   /* (and the frame is shown in the window, as without a picture) */
        Rectangle whole = { 0, 0, (float)frame_picture.texture.width, -(float)frame_picture.texture.height };
        if (scaled) {   /* as big as fits, with black bars */
            ClearBackground(BLACK);
            DrawTexturePro(frame_picture.texture, whole, (Rectangle){ shown_x, shown_y, shown_width, shown_height },
                           (Vector2){ 0, 0 }, 0, WHITE);
        } else {
            ClearBackground(cleared);
            DrawTextureRec(frame_picture.texture, whole, (Vector2){ 0, 0 }, WHITE);
        }
    }
    if (window_screenshot && last) {   /* (the whole window, as shown: for tests of a resized window) */
        rlDrawRenderBatchActive();
        Image shot = LoadImageFromScreen();
        ExportImage(shot, window_screenshot);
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
    read_input();
    keep_music_playing();
    if (escape_closes && alkg_key_pressed(KEY_ESCAPE)) return 0;  /* (a game that uses it decides) */
    if (f11_toggles && alkg_key_pressed(KEY_F11)) full_wanted = !full_screen_now();  /* (likewise) */
    change_full_screen();
    place_game();
    map_mouse();
    double now = GetTime();
    if (step_seconds > 0) frame_seconds = step_seconds;
    else if (frames > 0) frame_seconds = now - last_time;
    if (frame_seconds > 0.1) frame_seconds = 0.1;  /* (after the window was dragged, say: not one giant step) */
    last_time = now;
    game_seconds += frame_seconds;
    frames++;
    frame_started = now;
    if (alkg_media_each_frame) alkg_media_each_frame();
    offscreen = picture_wanted || scaled;
    BeginDrawing();
    if (offscreen) BeginTextureMode(frame_picture);
    cleared = background;
    ClearBackground(background);
    in_frame = 1;
    return 1;
}

void alkg_finish(void) {
    if (!opened) return;
    if (in_frame) end_frame();
    write_stats();
    if (alkg_media_finish) alkg_media_finish();
    if (audio_ready) CloseAudioDevice();
    if (picture_made) UnloadRenderTexture(frame_picture);
    picture_made = 0;
    CloseWindow();
    opened = 0;
}

void alkg_close(void) { closing = 1; }

/* 'switch to full screen' (yes) and 'leave full screen' (no): done when this frame is finished. */
void alkg_full_screen(int on) {
    if (!opened) stop("'switch to full screen' needs the game window: create it first.");
    full_wanted = on != 0;
}

double alkg_frame_time(void) { return frames ? frame_seconds : 0; }
double alkg_game_time(void) { return game_seconds; }
int64_t alkg_fps(void) { return opened ? (step_seconds > 0 ? (int64_t)llround(1 / step_seconds) : GetFPS()) : 0; }
/* (the game's own size, whatever size its window is) */
int64_t alkg_screen_width(void) { return opened ? game_width : 0; }
int64_t alkg_screen_height(void) { return opened ? game_height : 0; }

/* --- drawing ------------------------------------------------------------------------------------------------ */

/* A colour from the program: 0xRRGGBBAA. */
static Color unpack(int64_t rgba) {
    Color c = { (unsigned char)(rgba >> 24), (unsigned char)(rgba >> 16), (unsigned char)(rgba >> 8),
                (unsigned char)rgba };
    return c;
}

/* The colours that can be named, as alankar/bridges/games/pillar.py's COLOURS (a test checks they match). */
static const struct { const char *name; unsigned char r, g, b; } named[] = {
    {"white", 255, 255, 255}, {"black", 0, 0, 0}, {"red", 230, 41, 55}, {"maroon", 190, 33, 55},
    {"orange", 255, 161, 0}, {"gold", 255, 203, 0}, {"yellow", 253, 249, 0}, {"green", 0, 228, 48},
    {"lime", 0, 158, 47}, {"dark green", 0, 117, 44}, {"sky blue", 102, 191, 255}, {"light blue", 173, 216, 230},
    {"blue", 0, 121, 241}, {"dark blue", 0, 82, 172}, {"navy", 0, 0, 128}, {"purple", 200, 122, 255},
    {"violet", 135, 60, 190}, {"dark purple", 112, 31, 126}, {"pink", 255, 109, 194}, {"magenta", 255, 0, 255},
    {"cyan", 0, 255, 255}, {"beige", 211, 176, 131}, {"brown", 127, 106, 79}, {"dark brown", 76, 63, 47},
    {"grey", 130, 130, 130}, {"gray", 130, 130, 130}, {"light grey", 200, 200, 200},
    {"light gray", 200, 200, 200}, {"dark grey", 80, 80, 80}, {"dark gray", 80, 80, 80},
};

static int hex_digit(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

/* A colour given as text: a name ("sky blue", any capitals), or "#RRGGBB" or "#RRGGBBAA". */
int64_t alkg_colour(const char *text) {
    if (!text) text = "";
    if (text[0] == '#') {
        size_t length = strlen(text + 1);
        if (length == 6 || length == 8) {
            int64_t value = 0;
            int good = 1;
            for (size_t i = 1; i <= length; i++) {
                int digit = hex_digit(text[i]);
                if (digit < 0) good = 0;
                value = value * 16 + (digit < 0 ? 0 : digit);
            }
            if (good) return length == 6 ? (value << 8) | 0xFF : value;
        }
    }
    for (size_t i = 0; i < sizeof named / sizeof named[0]; i++) {
        const char *a = named[i].name, *b = text;
        while (*a && *b && (*a == *b || (*b >= 'A' && *b <= 'Z' && *b + 32 == *a))) a++, b++;
        if (!*a && !*b) return ((int64_t)named[i].r << 24) | (named[i].g << 16) | (named[i].b << 8) | 0xFF;
    }
    stopf("\"%s\" isn't a colour. A colour is one of the colour words (white, black, red, sky blue, ...), or "
          "\"#RRGGBB\": red, green and blue in hexadecimal, for example \"#FF8800\".", text);
    return 0;
}

/* 'the colour 255, 136, 0': as text, "#FF8800". */
const char *alkg_rgb(double red, double green, double blue) {
    double parts[3] = { red, green, blue };
    for (int i = 0; i < 3; i++)
        if (!(parts[i] >= 0 && parts[i] <= 255))
            stopf("A colour is made from three numbers from 0 to 255 (how much red, green and blue), but one of "
                  "them is %g.", parts[i]);
    char *made = malloc(8);
    if (!made) stop("There was no memory left for a colour.");
    snprintf(made, 8, "#%02X%02X%02X", (int)lround(red), (int)lround(green), (int)lround(blue));
    return made;
}

static void drawing(const char *what) {
    if (!opened) stopf("'%s' draws in the game window, so the program needs one first: for example 'create a game "
                       "window showing \"My Game\", 800 by 450'.", what);
    if (!in_frame) stopf("'%s' draws in a frame of the game, so it goes under 'every frame:' (or in a sentence "
                         "taught to the program that is used there).", what);
}

void alkg_fill(int64_t colour) {
    drawing("fill the screen");
    ClearBackground(unpack(colour));
}

void alkg_rectangle(double width, double height, int64_t colour, double x, double y) {
    drawing("draw a rectangle");
    DrawRectangleRec((Rectangle){ (float)x, (float)y, (float)width, (float)height }, unpack(colour));
}

void alkg_circle(double radius, int64_t colour, double x, double y) {
    drawing("draw a circle");
    DrawCircleV((Vector2){ (float)x, (float)y }, (float)radius, unpack(colour));
}

void alkg_line(double x1, double y1, double x2, double y2, int64_t colour) {
    drawing("draw a line");
    DrawLineEx((Vector2){ (float)x1, (float)y1 }, (Vector2){ (float)x2, (float)y2 }, 2, unpack(colour));
}

/* Text: Segoe UI (Windows' own), made once at a large size and scaled down smoothly; raylib's small pixel font
   when it isn't there. */
static Font font;
static int font_ready, font_is_ttf;

static Font text_font(void) {
    if (!font_ready) {
        font_ready = 1;
        font = GetFontDefault();
#ifdef _WIN32
        const char *windows = getenv("WINDIR");
        char path[1024];
        snprintf(path, sizeof path, "%s\\Fonts\\segoeui.ttf", windows ? windows : "C:\\Windows");
#else   /* (on Linux: DejaVu Sans, where Debian and Ubuntu, Fedora or Arch keep it) */
        static const char *const places[] = {"/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                                             "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
                                             "/usr/share/fonts/dejavu/DejaVuSans.ttf",
                                             "/usr/share/fonts/TTF/DejaVuSans.ttf"};
        const char *path = places[0];
        for (size_t i = 0; i < sizeof places / sizeof *places; i++)
            if (exists(places[i])) { path = places[i]; break; }
#endif
        if (exists(path)) {
            Font loaded = LoadFontEx(path, 96, NULL, 0);
            if (loaded.texture.id != 0 && loaded.glyphCount > 0) {
                GenTextureMipmaps(&loaded.texture);
                SetTextureFilter(loaded.texture, TEXTURE_FILTER_TRILINEAR);
                font = loaded;
                font_is_ttf = 1;
            }
        }
    }
    return font;
}

void alkg_text(const char *text, int64_t colour, double x, double y, double size) {
    drawing("draw text");
    if (!(size > 0 && size <= 1000)) stopf("Text can't be %g pixels high: give a size from 1 to 1000.", size);
    Font f = text_font();
    DrawTextEx(f, text ? text : "", (Vector2){ (float)x, (float)y }, (float)size,
               font_is_ttf ? 0 : (float)size / 10, unpack(colour));
}

/* Pictures: each file is loaded once, the first time it is drawn, and kept on the graphics card. */
typedef struct { char *name; Texture2D texture; } Picture;
static Picture *pictures;
static int64_t picture_count, picture_room;

static void missing_file(const char *what, const char *name);

static Texture2D picture(const char *name) {
    if (!name) name = "";
    for (int64_t i = 0; i < picture_count; i++)
        if (strcmp(pictures[i].name, name) == 0) return pictures[i].texture;
    char found[1200];
    Texture2D texture;
    if (!find_file(name, found, sizeof found)) {
        /* (a missing picture doesn't stop the game: it is said once, and drawn as a magenta and black check, the
           usual sign of a missing picture, until the file is there) */
        missing_file("picture", name);
        Image check = GenImageChecked(32, 32, 8, 8, MAGENTA, BLACK);
        texture = LoadTextureFromImage(check);
        UnloadImage(check);
    } else {
        texture = LoadTexture(found);
        if (texture.id == 0)
            stopf("\"%s\" couldn't be read as a picture: a game's pictures are PNG, JPEG, BMP or GIF files.", name);
    }
    SetTextureFilter(texture, TEXTURE_FILTER_BILINEAR);
    if (picture_count == picture_room) {
        picture_room = picture_room ? picture_room * 2 : 16;
        pictures = realloc(pictures, (size_t)picture_room * sizeof *pictures);
        if (!pictures) stop("There was no memory left for pictures.");
    }
    pictures[picture_count].name = _strdup(name);
    pictures[picture_count].texture = texture;
    picture_count++;
    return texture;
}

void alkg_picture(const char *name, double x, double y, double width, double height) {
    drawing("draw the picture");
    Texture2D texture = picture(name);
    if (width < 0) width = texture.width;     /* (not given: as big as the picture is) */
    if (height < 0) height = texture.height;
    DrawTexturePro(texture, (Rectangle){ 0, 0, (float)texture.width, (float)texture.height },
                   (Rectangle){ (float)x, (float)y, (float)width, (float)height }, (Vector2){ 0, 0 }, 0, WHITE);
}

/* --- sprites ------------------------------------------------------------------------------------------------ */

/* A sprite is a record of the program's: 8 bytes a field, in the order of pillar.py's SPRITE_FIELDS. */
typedef struct {
    double x, y, width, height, x_speed, y_speed;
    const char *picture;      /* "" for a coloured box */
    const char *colour;
    int64_t pictures, frame;  /* how many pictures the file has side by side; which is shown, from 1 */
    double clock;             /* how long that one has been shown */
    int64_t hidden, standing, flipped;
} Sprite;

/* A list of the program's: its items are 8 bytes each (here, each a sprite). */
typedef struct { int64_t length, capacity; Sprite **items; } List;

static Sprite *new_sprite(void) {
    Sprite *made = calloc(1, sizeof *made);
    if (!made) stop("There was no memory left for a sprite.");
    made->picture = "";
    made->colour = "white";
    made->pictures = made->frame = 1;
    return made;
}

Sprite *alkg_sprite_picture(const char *name, int64_t count, double x, double y) {
    if (!opened) stop("A sprite with a picture needs the game window first: create it before the sprite.");
    if (count < 1 || count > 4096)
        stopf("A sprite's file can't have %lld pictures: give a number from 1 to 4096.", (long long)count);
    Texture2D texture = picture(name);
    Sprite *made = new_sprite();
    made->picture = name;
    made->pictures = count;
    made->width = (double)texture.width / (double)count;
    made->height = texture.height;
    made->x = x;
    made->y = y;
    return made;
}

Sprite *alkg_sprite_box(double width, double height, const char *colour, double x, double y) {
    if (!(width >= 0 && height >= 0)) stopf("A sprite can't be %g by %g: its sides can't be less than 0.", width, height);
    alkg_colour(colour);  /* (stops now, not when it is drawn, if it isn't a colour) */
    Sprite *made = new_sprite();
    made->colour = colour;
    made->width = width;
    made->height = height;
    made->x = x;
    made->y = y;
    return made;
}

/* Each sprite of a sprite, or of a list of them. */
#define EACH_SPRITE(given, is_list, s) \
    for (int64_t each_ = 0, count_ = (is_list) ? ((List *)(given))->length : 1; each_ < count_; each_++) \
        for (Sprite *s = (is_list) ? ((List *)(given))->items[each_] : (Sprite *)(given), *once_ = s; once_; once_ = NULL)

static void draw_one(Sprite *s) {
    if (s->hidden) return;
    if (!s->picture || !s->picture[0]) {
        DrawRectangleRec((Rectangle){ (float)s->x, (float)s->y, (float)s->width, (float)s->height },
                         unpack(alkg_colour(s->colour)));
        return;
    }
    Texture2D texture = picture(s->picture);
    int64_t count = s->pictures < 1 ? 1 : s->pictures;
    float across = (float)texture.width / (float)count;
    int64_t frame = s->frame < 1 ? 1 : s->frame > count ? count : s->frame;
    Rectangle part = { across * (float)(frame - 1), 0, s->flipped ? -across : across, (float)texture.height };
    DrawTexturePro(texture, part, (Rectangle){ (float)s->x, (float)s->y, (float)s->width, (float)s->height },
                   (Vector2){ 0, 0 }, 0, WHITE);
}

void alkg_draw_sprite(void *given, int64_t is_list) {
    drawing("draw");
    EACH_SPRITE(given, is_list, s) draw_one(s);
}

void alkg_animate(void *given, int64_t is_list, double rate) {
    if (!(rate >= 0 && rate <= 1000)) stopf("A sprite can't be animated at %g pictures a second: give a number from 0 "
                                            "to 1000.", rate);
    double seconds = alkg_frame_time();
    EACH_SPRITE(given, is_list, s) {
        if (s->pictures <= 1 || rate == 0) continue;
        s->clock += seconds;
        while (s->clock >= 1 / rate) {
            s->clock -= 1 / rate;
            s->frame = s->frame >= s->pictures ? 1 : s->frame + 1;
        }
    }
}

void alkg_hide(void *given, int64_t is_list) {
    EACH_SPRITE(given, is_list, s) s->hidden = 1;
}

void alkg_face(void *given, int64_t is_list, int left) {
    EACH_SPRITE(given, is_list, s) s->flipped = left != 0;
}

/* --- keys, the mouse and controllers ---------------------------------------------------------------------- */

/* What is down this frame and was down the frame before, read once a frame (in alkg_next_frame): from raylib, or,
   when ALANKAR_GAME_INPUT is set, from its script (and nothing real), so a test presses keys at given frames:
       "3:key 32 down; 5:key 32 up; 4:mouse 100 50; 4:mouse down; 6:button 7 down; 6:stick 0 -1"
   (frame: what happens; keys and buttons by raylib's numbers, sticks by axis, from -1 to 1; "mouse x y" is in the
   game's pixels). And "window mouse x y" (the mouse in the window's pixels, worked back as a real mouse is) and
   "resize w h" (the window made that size, as if it were dragged). */
#define KEYS 400
#define BUTTONS 18
#define AXES 6
static unsigned char key_now[KEYS], key_before[KEYS], button_now[BUTTONS], button_before[BUTTONS];
static unsigned char script_keys[KEYS], script_buttons[BUTTONS], script_mouse_down;
static int mouse_now, mouse_before, mouse_held, mouse_held_before, mouse_on_bar;
static double mouse_x, mouse_y, axis[AXES], script_axis[AXES], script_mouse_x, script_mouse_y;
static double window_x, window_y;    /* where the mouse is in the window (before map_mouse works it back) */
static int script_in_window;         /* the script gave the mouse in the window ("window mouse x y") */
static const char *input_script;
static int scripted = -1;

static void play_script(int64_t frame) {
    const char *at = input_script;
    while (at && *at) {
        while (*at == ' ' || *at == ';') at++;
        if (!*at) break;
        char event[128];
        size_t length = strcspn(at, ";");
        snprintf(event, sizeof event, "%.*s", (int)(length < sizeof event ? length : sizeof event - 1), at);
        at += length;
        long long when = 0;
        int code = 0, used = 0;
        double a = 0, b = 0;
        char state[8] = "";
        if (sscanf(event, " %lld : %n", &when, &used) < 1 || when != frame) continue;
        const char *what = event + used;
        if (sscanf(what, "key %d %7s", &code, state) == 2 && code >= 0 && code < KEYS)
            script_keys[code] = strcmp(state, "down") == 0;
        else if (sscanf(what, "button %d %7s", &code, state) == 2 && code >= 0 && code < BUTTONS)
            script_buttons[code] = strcmp(state, "down") == 0;
        else if (sscanf(what, "stick %d %lf", &code, &a) == 2 && code >= 0 && code < AXES)
            script_axis[code] = a;
        else if (sscanf(what, "mouse %lf %lf", &a, &b) == 2)
            script_mouse_x = a, script_mouse_y = b, script_in_window = 0;
        else if (sscanf(what, "window mouse %lf %lf", &a, &b) == 2)
            script_mouse_x = a, script_mouse_y = b, script_in_window = 1;
        else if (sscanf(what, "resize %lf %lf", &a, &b) == 2 && a >= 1 && b >= 1)
            SetWindowSize((int)a, (int)b);   /* (as if the window were dragged to this size) */
        else if (sscanf(what, "mouse %7s", state) == 1)
            script_mouse_down = strcmp(state, "down") == 0;
        else
            stopf("ALANKAR_GAME_INPUT: I can't read \"%s\".", event);
    }
}

static void read_input(void) {
    if (scripted < 0) {
        input_script = getenv("ALANKAR_GAME_INPUT");
        scripted = input_script != NULL;
    }
    memcpy(key_before, key_now, sizeof key_now);
    memcpy(button_before, button_now, sizeof button_now);
    mouse_before = mouse_now;
    mouse_held_before = mouse_held;
    if (scripted) {
        play_script(frames + 1);  /* (the frame about to start) */
        memcpy(key_now, script_keys, sizeof key_now);
        memcpy(button_now, script_buttons, sizeof button_now);
        memcpy(axis, script_axis, sizeof axis);
        mouse_held = script_mouse_down;
        window_x = script_mouse_x;
        window_y = script_mouse_y;
        return;
    }
    for (int k = 32; k < KEYS; k++) key_now[k] = IsKeyDown(k);
    int pad = IsGamepadAvailable(0);
    for (int b = 1; b < BUTTONS; b++) button_now[b] = pad && IsGamepadButtonDown(0, b);
    for (int x = 0; x < AXES; x++) axis[x] = pad ? GetGamepadAxisMovement(0, x) : 0;
    mouse_held = IsMouseButtonDown(MOUSE_BUTTON_LEFT);
    Vector2 where = GetMousePosition();
    window_x = where.x;
    window_y = where.y;
}

/* The mouse in the game's own pixels: where it is in the window, worked back when the game is shown scaled (so
   'the mouse x' is the same place in the game whatever size the window is). A press that starts on a black bar,
   outside the game, isn't a click in it (nor is the button down, until it is let go). */
static void map_mouse(void) {
    int given_in_game = scripted && !script_in_window;   /* (a test's "mouse x y": already in the game's pixels) */
    if (!scaled || given_in_game) {
        mouse_x = window_x;
        mouse_y = window_y;
        mouse_on_bar = 0;
    } else {
        mouse_x = (window_x - shown_x) * game_width / shown_width;
        mouse_y = (window_y - shown_y) * game_height / shown_height;
        int outside = mouse_x < 0 || mouse_y < 0 || mouse_x >= game_width || mouse_y >= game_height;
        if (mouse_held && !mouse_held_before && outside) mouse_on_bar = 1;
    }
    if (!mouse_held) mouse_on_bar = 0;
    mouse_now = mouse_held && !mouse_on_bar;
}

/* Shift, Control and Alt are either one: the left one's number stands for both. */
static int key_is(const unsigned char *state, int64_t key) {
    if (key < 0 || key >= KEYS) return 0;
    if (key >= KEY_LEFT_SHIFT && key <= KEY_LEFT_ALT) return state[key] || state[key + 4];
    return state[key];
}

int alkg_key_down(int64_t key) { return key_is(key_now, key); }
int alkg_key_up(int64_t key) { return !key_is(key_now, key); }
int alkg_key_pressed(int64_t key) { return key_is(key_now, key) && !key_is(key_before, key); }
int alkg_key_released(int64_t key) { return !key_is(key_now, key) && key_is(key_before, key); }

int alkg_mouse_down(void) { return mouse_now; }
int alkg_mouse_clicked(void) { return mouse_now && !mouse_before; }
int64_t alkg_mouse_x(void) { return (int64_t)floor(mouse_x); }
int64_t alkg_mouse_y(void) { return (int64_t)floor(mouse_y); }

int alkg_button_down(int64_t button) { return button > 0 && button < BUTTONS && button_now[button]; }
int alkg_button_pressed(int64_t button) {
    return button > 0 && button < BUTTONS && button_now[button] && !button_before[button];
}
double alkg_stick(int64_t which) {
    if (which < 0 || which >= AXES) return 0;
    double v = axis[which];
    return fabs(v) < 0.1 ? 0 : v;   /* (a stick at rest is rarely exactly 0) */
}

/* --- collisions ------------------------------------------------------------------------------------------------- */

/* Two sprites touch when they overlap (sharing only an edge isn't touching); a hidden sprite touches nothing. */
static int overlap(const Sprite *a, const Sprite *b) {
    if (a->hidden || b->hidden || a == b) return 0;
    return a->x < b->x + b->width && b->x < a->x + a->width && a->y < b->y + b->height && b->y < a->y + a->height;
}

int alkg_touches(void *a, int64_t a_list, void *b, int64_t b_list) {
    EACH_SPRITE(a, a_list, one)
        EACH_SPRITE(b, b_list, other)
            if (overlap(one, other)) return 1;
    return 0;
}

int alkg_mouse_over(void *given, int64_t is_list) {
    EACH_SPRITE(given, is_list, s)
        if (!s->hidden && mouse_x >= s->x && mouse_x < s->x + s->width && mouse_y >= s->y && mouse_y < s->y + s->height)
            return 1;
    return 0;
}

/* --- sound effects and music ------------------------------------------------------------------------------------ */

/* The sound card is opened the first time something is played; a computer with none plays nothing (and says so
   once). With ALANKAR_GAME_SOUNDS=1, what is played is also written on stderr, for tests. */
static int audio_tried, sound_log = -1;

static void audio(void) {
    if (audio_tried) return;
    audio_tried = 1;
    InitAudioDevice();
    audio_ready = IsAudioDeviceReady();
    if (!audio_ready) fprintf(stderr, "This computer has no sound output that works, so the game is silent.\n");
}

static void heard(const char *what, const char *name) {
    if (sound_log < 0) sound_log = getenv("ALANKAR_GAME_SOUNDS") != NULL;
    if (sound_log) fprintf(stderr, "ALANKAR_GAME_SOUND %s %s\n", what, name);
}

/* A file the program names isn't there: say so once (on stderr, so the game's own output is unchanged), and the
   game carries on without it. With ALANKAR_GAME_SOUNDS=1 it is also logged, for tests. */
static char **missing_names;
static int64_t missing_count;

static void missing_file(const char *what, const char *name) {
    for (int64_t i = 0; i < missing_count; i++)
        if (strcmp(missing_names[i], name) == 0) return;
    char **more = realloc(missing_names, (size_t)(missing_count + 1) * sizeof *missing_names);
    if (more) {
        missing_names = more;
        missing_names[missing_count++] = _strdup(name);
    }
    /* (Studio shows its "Create the missing pictures and sounds" button for "isn't in your game's folder") */
    fprintf(stderr, "Warning: %s isn't in your game's folder; Alankar can make one for you. To make one: in Alankar "
            "Studio, press \"Create the missing pictures and sounds\"; in a terminal, alankar assets make \"%s\". "
            "Until then, the game carries on without this %s. (Looked for in %s.)\n", name, name, what,
            program_folder[0] ? program_folder : "the folder the game runs in");
    fflush(stderr);
    heard("missing", name);
}

/* The sound or music file, or NULL when it isn't there (said once; the game plays nothing for it). */
static const char *sound_file(const char *name, char *found, size_t size, const char *what) {
    if (!find_file(name ? name : "", found, size)) {
        missing_file(what, name ? name : "");
        return NULL;
    }
    return found;
}

typedef struct { char *name; Sound sound; } Effect;
static Effect *effects;
static int64_t effect_count, effect_room;

void alkg_sound(const char *name) {
    if (!opened) stop("'play the sound' needs the game window first.");
    char found[1200];
    if (!sound_file(name, found, sizeof found, "sound")) return;
    heard("sound", name);
    audio();
    Sound *sound = NULL;
    for (int64_t i = 0; i < effect_count; i++)
        if (strcmp(effects[i].name, name) == 0) sound = &effects[i].sound;
    if (!sound) {
        Sound loaded = { 0 };
        if (audio_ready) {
            loaded = LoadSound(found);
            if (loaded.frameCount == 0)
                stopf("\"%s\" couldn't be read as a sound: a game's sounds are WAV, OGG or MP3 files.", name);
        }
        if (effect_count == effect_room) {
            effect_room = effect_room ? effect_room * 2 : 16;
            effects = realloc(effects, (size_t)effect_room * sizeof *effects);
            if (!effects) stop("There was no memory left for sounds.");
        }
        effects[effect_count].name = _strdup(name);
        effects[effect_count].sound = loaded;
        sound = &effects[effect_count++].sound;
    }
    if (audio_ready) PlaySound(*sound);  /* (from the start, even if it is still playing) */
}

static Music music;
static int music_on;
static char music_name[1024];

void alkg_music(const char *name) {
    if (!opened) stop("'play the music' needs the game window first.");
    char found[1200];
    if (!sound_file(name, found, sizeof found, "music")) return;
    heard("music", name);
    audio();
    if (music_on && strcmp(music_name, name) == 0) return;  /* (already playing: it carries on) */
    if (alkg_media_music_starts) alkg_media_music_starts();
    if (music_on) {
        StopMusicStream(music);
        UnloadMusicStream(music);
        music_on = 0;
    }
    snprintf(music_name, sizeof music_name, "%s", name);
    if (!audio_ready) return;
    music = LoadMusicStream(found);
    if (music.frameCount == 0)
        stopf("\"%s\" couldn't be read as music: a game's music is an OGG, MP3, WAV, XM or MOD file.", name);
    music.looping = true;
    PlayMusicStream(music);
    music_on = 1;
}

/* raylib's music stops (the media pillar's music is starting), without a word. */
void alkg_media_quiet_music(void) {
    if (music_on) {
        StopMusicStream(music);
        UnloadMusicStream(music);
    }
    music_on = 0;
    music_name[0] = 0;
}

void alkg_stop_music(void) {
    heard("stop", "music");
    if (alkg_media_music_starts) alkg_media_music_starts();
    if (music_on) {
        StopMusicStream(music);
        UnloadMusicStream(music);
    }
    music_on = 0;
    music_name[0] = 0;
}

void alkg_volume(double percent) {
    if (!(percent >= 0 && percent <= 100)) stopf("The volume can't be %g percent: give a number from 0 to 100.", percent);
    char said[32];
    snprintf(said, sizeof said, "%g", percent);
    heard("volume", said);
    audio();
    if (audio_ready) SetMasterVolume((float)(percent / 100));
}

/* Each frame: music is streamed a little at a time. */
static void keep_music_playing(void) {
    if (music_on) UpdateMusicStream(music);
}

/* --- simple physics ------------------------------------------------------------------------------------------------ */

/* Speeds are in pixels a second, so each step uses the time since the last frame. 'move' also starts the sprite's
   frame not standing on anything: 'keep ... out of' and 'keep ... on the screen' say when it is. */
void alkg_move(void *given, int64_t is_list) {
    double seconds = alkg_frame_time();
    EACH_SPRITE(given, is_list, s) {
        s->x += s->x_speed * seconds;
        s->y += s->y_speed * seconds;
        s->standing = 0;
    }
}

void alkg_gravity(void *given, int64_t is_list, double strength) {
    double seconds = alkg_frame_time();
    EACH_SPRITE(given, is_list, s)
        s->y_speed += strength * seconds;  /* (standing too: so 'keep ... out of' finds it resting there each frame) */
}

/* How far a overlaps b on each side, and which way is shortest out: 0 left, 1 right, 2 up, 3 down (-1: apart). */
static int way_out(const Sprite *a, const Sprite *b, double *distance) {
    if (!overlap(a, b)) return -1;
    double out[4] = {
        a->x + a->width - b->x,    /* a moved left, out of b's left side */
        b->x + b->width - a->x,    /* right */
        a->y + a->height - b->y,   /* up, onto b */
        b->y + b->height - a->y,   /* down, under b */
    };
    int best = 0;
    for (int i = 1; i < 4; i++)
        if (out[i] < out[best]) best = i;
    *distance = out[best];
    return best;
}

static void push_out(Sprite *a, int way, double distance, int bounce) {
    switch (way) {
    case 0: a->x -= distance; if (a->x_speed > 0) a->x_speed = bounce ? -a->x_speed : 0; break;
    case 1: a->x += distance; if (a->x_speed < 0) a->x_speed = bounce ? -a->x_speed : 0; break;
    case 2:
        a->y -= distance;
        if (a->y_speed > 0) a->y_speed = bounce ? -a->y_speed : 0;
        if (!bounce) a->standing = 1;
        break;
    case 3: a->y += distance; if (a->y_speed < 0) a->y_speed = bounce ? -a->y_speed : 0; break;
    }
}

static void keep_apart(void *a, int64_t a_list, void *b, int64_t b_list, int bounce) {
    EACH_SPRITE(a, a_list, one)
        EACH_SPRITE(b, b_list, other) {
            double distance;
            int way = way_out(one, other, &distance);
            if (way >= 0) push_out(one, way, distance, bounce);
        }
}

void alkg_keep_out(void *a, int64_t a_list, void *b, int64_t b_list) { keep_apart(a, a_list, b, b_list, 0); }
void alkg_bounce_off(void *a, int64_t a_list, void *b, int64_t b_list) { keep_apart(a, a_list, b, b_list, 1); }

static void keep_inside(void *given, int64_t is_list, int bounce) {
    double width = alkg_screen_width(), height = alkg_screen_height();
    EACH_SPRITE(given, is_list, s) {
        if (s->hidden) continue;
        if (s->x < 0) { s->x = 0; if (s->x_speed < 0) s->x_speed = bounce ? -s->x_speed : 0; }
        if (s->x + s->width > width) {
            s->x = width - s->width;
            if (s->x_speed > 0) s->x_speed = bounce ? -s->x_speed : 0;
        }
        if (s->y < 0) { s->y = 0; if (s->y_speed < 0) s->y_speed = bounce ? -s->y_speed : 0; }
        if (s->y + s->height >= height) {
            s->y = height - s->height;
            if (s->y_speed > 0) s->y_speed = bounce ? -s->y_speed : 0;
            if (!bounce) s->standing = 1;
        }
    }
}

void alkg_keep_on_screen(void *given, int64_t is_list) { keep_inside(given, is_list, 0); }
void alkg_bounce_edges(void *given, int64_t is_list) { keep_inside(given, is_list, 1); }


/* --- for the media pillar's bridge ------------------------------------------------------------------------- */

void alkg_media_stop(const char *message) { stop(message); }
const char *alkg_media_find(const char *name, char *found, size_t size) { return find_file(name, found, size); }
const char *alkg_media_folder(void) { return program_folder; }
int alkg_media_window(void) { return opened; }
int alkg_media_in_frame(void) { return in_frame; }
int alkg_media_stepped(void) { return step_seconds > 0; }
int alkg_media_audio(void) { audio(); return audio_ready; }
void alkg_media_heard(const char *what, const char *name) { heard(what, name); }
