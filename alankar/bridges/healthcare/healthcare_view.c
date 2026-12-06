/* The healthcare pillar's windows and pictures, drawn with raylib (the games pillar's).

   'show ecg in a window' plays the heart signal as a monitor does, in real time: the last ten seconds of the
   trace on ECG paper (25 millimetres a second, 10 millimetres a millivolt; the small squares are 0.04 seconds and
   0.1 millivolts), each beat marked above its R wave, a beat that looks irregular in red with what looked so, and
   the heart rate over the beats on the screen.

       Space          pause, or carry on
       Left, Right    five seconds back or on
       Escape         close the window (the program then goes on)

   'save ecg to "trace.png"' draws the same paper, for the signal's first minute at most, as a picture.

   Every window and picture says "Educational tool, not a medical device": its beats and rates are estimates for
   learning, never a diagnosis.

   For tests, the games pillar's settings: ALANKAR_GAME_HIDDEN=1 (no window is shown, and the first ten seconds are
   shown at once), ALANKAR_GAME_FRAMES=n (close after n frames) and ALANKAR_GAME_SCREENSHOT=file.png (the last
   frame). */

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "raylib.h"
#ifndef _WIN32
int alankar_has_desktop(void);  /* (in raylib for Linux: alankar/bridges/games/raylib_linux.c) */
const char *alankar_no_desktop(void);
#endif

#include "healthcare.h"

#define PX_PER_MM 4.0f
#define PX_PER_SECOND (25 * PX_PER_MM)
#define PX_PER_MV (10 * PX_PER_MM)

static double setting(const char *name) {
    const char *value = getenv(name);
    return value && *value ? atof(value) : 0;
}

static void quiet_log(int level, const char *text, va_list args) { (void)level, (void)text, (void)args; }

static char *said(const char *message, Alloc alloc) {
    size_t n = strlen(message) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, message, n);
    return made;
}

static HcSignal *signal_of(int64_t value) {
    const int64_t *r = (const int64_t *)(intptr_t)value;
    return (HcSignal *)(intptr_t)r[4];  /* (the record's samples field) */
}

static const Color PAPER = {255, 246, 244, 255}, MINOR = {250, 214, 208, 255}, MAJOR = {236, 160, 150, 255},
                   INK = {25, 25, 35, 255}, ODD = {200, 30, 30, 255}, MARK = {40, 90, 170, 255},
                   BANNER = {255, 236, 150, 255};

/* The paper and the trace from 'from' to 'to' seconds, in a box at x, y, w by h pixels. */
static void draw_paper(const HcSignal *s, const HcBeat *beats, int64_t count, double from, double to, float x,
                       float y, float w, float h) {
    DrawRectangle((int)x, (int)y, (int)w, (int)h, PAPER);
    double first_mm = floor(from * 25);
    for (double mm = first_mm; (mm / 25.0 - from) * PX_PER_SECOND <= w; mm += 1) {
        float px = x + (float)((mm / 25.0 - from) * PX_PER_SECOND);
        if (px < x) continue;
        DrawLineV((Vector2){px, y}, (Vector2){px, y + h}, fmod(mm, 5) == 0 ? MAJOR : MINOR);
    }
    float middle = y + h / 2;
    for (int k = 0; k * PX_PER_MM <= h / 2; k++) {
        Color c = k % 5 == 0 ? MAJOR : MINOR;
        DrawLineV((Vector2){x, middle - k * PX_PER_MM}, (Vector2){x + w, middle - k * PX_PER_MM}, c);
        DrawLineV((Vector2){x, middle + k * PX_PER_MM}, (Vector2){x + w, middle + k * PX_PER_MM}, c);
    }
    /* a 1 millivolt calibration pulse at the left, as on paper */
    DrawLineEx((Vector2){x + 4, middle}, (Vector2){x + 4, middle - PX_PER_MV}, 2, INK);
    DrawLineEx((Vector2){x + 4, middle - PX_PER_MV}, (Vector2){x + 4 + 0.2f * PX_PER_SECOND, middle - PX_PER_MV}, 2, INK);
    DrawLineEx((Vector2){x + 4 + 0.2f * PX_PER_SECOND, middle - PX_PER_MV}, (Vector2){x + 4 + 0.2f * PX_PER_SECOND, middle},
               2, INK);
    if (to <= from) return;
    /* the trace: for each column of pixels, the lowest and highest sample in it (so nothing is lost) */
    int64_t first = (int64_t)(from * s->rate), last = (int64_t)(to * s->rate);
    if (first < 0) first = 0;
    if (last > s->count) last = s->count;
    double per_px = s->rate / PX_PER_SECOND;
    float before_y = 0;
    int have_before = 0;
    for (int col = 0; col < (int)w; col++) {
        int64_t a = first + (int64_t)(col * per_px), b = first + (int64_t)((col + 1) * per_px);
        if (a >= last) break;
        if (b > last) b = last;
        if (b <= a) b = a + 1;
        float lo = 1e9f, hi = -1e9f;
        for (int64_t i = a; i < b; i++) {
            if (s->mv[i] < lo) lo = s->mv[i];
            if (s->mv[i] > hi) hi = s->mv[i];
        }
        float top = middle - hi * PX_PER_MV, bottom = middle - lo * PX_PER_MV;
        if (top < y) top = y;
        if (bottom > y + h) bottom = y + h;
        float px = x + col;
        if (have_before) DrawLineEx((Vector2){px - 1, before_y}, (Vector2){px, (top + bottom) / 2}, 1.6f, INK);
        DrawLineEx((Vector2){px, top}, (Vector2){px, bottom + 1}, 1.6f, INK);
        before_y = (top + bottom) / 2, have_before = 1;
    }
    float ends[2] = {-1e9f, -1e9f};  /* where the last label on each of two rows ends (so none overlap) */
    for (int64_t i = 0; i < count; i++) {
        if (beats[i].time < from || beats[i].time > to) continue;
        float px = x + (float)((beats[i].time - from) * PX_PER_SECOND);
        if (beats[i].irregular) {
            DrawTriangle((Vector2){px, y + 26}, (Vector2){px + 7, y + 14}, (Vector2){px - 7, y + 14}, ODD);
            int wide = MeasureText(beats[i].why, 14);
            float left = px - wide / 2.0f;
            if (left < x) left = x;
            for (int row = 0; row < 2; row++)
                if (left > ends[row] + 6) {
                    DrawText(beats[i].why, (int)left, (int)y + 30 + row * 16, 14, ODD);
                    ends[row] = left + wide;
                    break;
                }
        } else {
            DrawCircleV((Vector2){px, y + 20}, 4, MARK);
        }
    }
}

static double rate_between(const HcBeat *beats, int64_t count, double from, double to) {
    int64_t a = 0;
    while (a < count && beats[a].time < from) a++;
    int64_t b = a;
    while (b < count && beats[b].time <= to) b++;
    return hc_rate_of(beats + a, b - a);
}

static void draw_banner(int width, int y) {
    DrawRectangle(0, y, width, 26, BANNER);
    const char *notice = HC_NOTICE ": its beats and heart rate are estimates for learning, never a diagnosis.";
    DrawText(notice, 12, y + 6, 16, (Color){90, 60, 0, 255});
}

/* show ecg in a window */
__declspec(dllexport) int alk_hc_view_heart(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    HcSignal *s = signal_of(values[0]);
    const char *name = (const char *)(intptr_t)values[1];
    int64_t count;
    const HcBeat *beats = hc_beats(s, &count);
    double length = s->count / s->rate, shown = 10;
    int hidden = setting("ALANKAR_GAME_HIDDEN") != 0;
    SetTraceLogCallback(quiet_log);
    SetConfigFlags(FLAG_MSAA_4X_HINT | (hidden ? FLAG_WINDOW_HIDDEN : 0));
    char title[300];
    snprintf(title, sizeof title, "%s: a heart signal (Alankar) - " HC_NOTICE, name && *name ? name : "ECG");
    int width = (int)(shown * PX_PER_SECOND) + 40, height = 520;
#ifndef _WIN32
    if (!alankar_has_desktop()) {
        char lacking[400];
        snprintf(lacking, sizeof lacking, "The window couldn't be opened: %s", alankar_no_desktop());
        *problem = said(lacking, alloc);
        return 1;
    }
#endif
    InitWindow(width, height, title);
    if (!IsWindowReady()) {
        *problem = said("The window couldn't be opened: this computer's graphics card needs OpenGL 3.3.", alloc);
        return 1;
    }
    SetExitKey(KEY_ESCAPE);
    SetTargetFPS(60);
    double now = hidden ? (length < shown ? length : shown) : 0, last = GetTime();
    int paused = 0;
    int64_t limit = (int64_t)setting("ALANKAR_GAME_FRAMES"), frames = 0;
    const char *screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    while (!WindowShouldClose()) {
        double clock = GetTime();
        if (!paused && !hidden) now += clock - last;
        last = clock;
        if (IsKeyPressed(KEY_SPACE)) paused = !paused;
        if (IsKeyPressed(KEY_RIGHT)) now += 5;
        if (IsKeyPressed(KEY_LEFT)) now -= 5;
        if (now > length) now = length;
        if (now < 0) now = 0;
        double from = now > shown ? now - shown : 0, to = from + shown;
        BeginDrawing();
        ClearBackground(RAYWHITE);
        draw_banner(width, 0);
        char top[300];
        double rate = rate_between(beats, count, from, now);
        if (rate > 0) snprintf(top, sizeof top, "%s   lead %s   %.0f beats a minute", name, s->lead, rate);
        else snprintf(top, sizeof top, "%s   lead %s   (counting beats...)", name, s->lead);
        DrawText(top, 20, 38, 22, INK);
        char at[80];
        snprintf(at, sizeof at, "%d:%02d of %d:%02d%s", (int)now / 60, (int)now % 60, (int)length / 60,
                 (int)length % 60, paused ? "   paused" : "");
        DrawText(at, width - MeasureText(at, 20) - 20, 40, 20, (Color){90, 90, 100, 255});
        draw_paper(s, beats, count, from, now, 20, 72, (float)(width - 40), 380);
        DrawText("25 mm/s, 10 mm/mV.  Blue dot: a beat.  Red: one that looks irregular.", 20, 462, 16,
                 (Color){90, 90, 100, 255});
        DrawText("Space: pause   Left/Right: 5 seconds   Esc: close", 20, 488, 16, (Color){90, 90, 100, 255});
        EndDrawing();
        frames++;
        if ((limit > 0 && frames >= limit) || (hidden && limit <= 0 && frames >= 2)) break;
    }
    if (screenshot && *screenshot) TakeScreenshot(screenshot);
    CloseWindow();
    return 0;
}

/* save ecg to "trace.png" */
__declspec(dllexport) int alk_hc_save_heart(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    HcSignal *s = signal_of(values[0]);
    const char *path = (const char *)(intptr_t)values[1];
    int64_t count;
    const HcBeat *beats = hc_beats(s, &count);
    double length = s->count / s->rate, seconds = length < 60 ? length : 60;
    int width = (int)(seconds * PX_PER_SECOND) + 40, height = 470;
    SetTraceLogCallback(quiet_log);
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
#ifndef _WIN32
    if (!alankar_has_desktop()) {
        char lacking[400];
        snprintf(lacking, sizeof lacking, "The picture couldn't be drawn: %s", alankar_no_desktop());
        *problem = said(lacking, alloc);
        return 1;
    }
#endif
    InitWindow(320, 200, "Alankar");
    if (!IsWindowReady()) {
        *problem = said("The picture couldn't be drawn: this computer's graphics card needs OpenGL 3.3.", alloc);
        return 1;
    }
    RenderTexture2D canvas = LoadRenderTexture(width, height);
    BeginTextureMode(canvas);
    ClearBackground(RAYWHITE);
    draw_banner(width, 0);
    char top[300];
    snprintf(top, sizeof top, "Lead %s   %.1f seconds   %.0f beats a minute", s->lead, seconds,
             rate_between(beats, count, 0, seconds));
    DrawText(top, 20, 38, 22, INK);
    draw_paper(s, beats, count, 0, seconds, 20, 72, (float)(width - 40), 360);
    DrawText("25 mm/s, 10 mm/mV.  Blue dot: a beat.  Red: one that looks irregular.", 20, 442, 16,
             (Color){90, 90, 100, 255});
    EndTextureMode();
    Image picture = LoadImageFromTexture(canvas.texture);
    ImageFlipVertical(&picture);
    int saved = ExportImage(picture, path);
    UnloadImage(picture);
    UnloadRenderTexture(canvas);
    CloseWindow();
    if (!saved) {
        char message[600];
        snprintf(message, sizeof message, "The picture couldn't be saved to \"%s\".", path);
        *problem = said(message, alloc);
        return 1;
    }
    return 0;
}
