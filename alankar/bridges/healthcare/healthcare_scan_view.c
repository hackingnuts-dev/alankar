/* The healthcare pillar's scan viewer and slice pictures, drawn with raylib (the games pillar's).

   'show scan in a window' opens a viewer:
       mouse wheel, Up, Down     the next or the last slice (Page Up and Page Down: ten at a time)
       right button, dragged     contrast: left and right make it narrower or wider, up and down darker or lighter
       1, 2, 3, 4, 0             lung, bone, soft tissue, brain contrast; 0: the scan's own
       left click, twice         measure: the distance between the two points, in millimetres (a third starts again)
       A                         the About box: where the scan comes from, its licence and how to cite it (the
                                 NOTICE.txt beside it), and that this is not a medical device
       Escape                    close the window (the program then goes on)
   Under the mouse it shows the point and its value (for CT, in Hounsfield units). Marks made with 'mark ... on
   slice ... of scan as ...' are drawn on their slice.

   'save slice 40 of scan to "slice.png"' draws one slice, with its contrast and marks, as a picture.

   Every window and picture says "Educational tool, not a medical device".

   For tests, the games pillar's settings: ALANKAR_GAME_HIDDEN=1, ALANKAR_GAME_FRAMES=n, ALANKAR_GAME_SCREENSHOT=file;
   and ALANKAR_SCAN_ABOUT=1 opens the About box at once. */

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
#include "healthcare_scan.h"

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

static const Color INK = {235, 235, 240, 255}, DIM = {150, 150, 160, 255}, MARK = {255, 200, 40, 255},
                   MEASURE = {80, 220, 255, 255}, BANNER = {255, 236, 150, 255};

/* One slice's pixels, grey, with this contrast (low is black, high is white). */
static void grey_slice(const HcScan *scan, int64_t slice, double low, double high, unsigned char *out) {
    const int16_t *v = scan->values + (slice - 1) * scan->rows * scan->columns;
    double scale = 255.0 / (high - low);
    for (int64_t i = 0; i < scan->rows * scan->columns; i++) {
        double g = (v[i] - low) * scale;
        out[i] = (unsigned char)(g < 0 ? 0 : g > 255 ? 255 : g + 0.5);
    }
}

static Texture2D slice_texture(const HcScan *scan, int64_t slice, double low, double high, unsigned char *grey) {
    grey_slice(scan, slice, low, high, grey);
    Image image = {grey, (int)scan->columns, (int)scan->rows, 1, PIXELFORMAT_UNCOMPRESSED_GRAYSCALE};
    Texture2D t = LoadTextureFromImage(image);
    SetTextureFilter(t, TEXTURE_FILTER_BILINEAR);
    return t;
}

/* Where the slice is drawn: as big as fits in w by h, keeping its shape in millimetres. */
static Rectangle placed(const HcScan *scan, float x, float y, float w, float h) {
    double mm_w = scan->columns * scan->spacing_x, mm_h = scan->rows * scan->spacing_y;
    double scale = fmin(w / mm_w, h / mm_h);
    float dw = (float)(mm_w * scale), dh = (float)(mm_h * scale);
    return (Rectangle){x + (w - dw) / 2, y + (h - dh) / 2, dw, dh};
}

static Vector2 on_screen(const HcScan *scan, Rectangle at, double px, double py) {
    return (Vector2){at.x + (float)((px - 0.5) / scan->columns * at.width),
                     at.y + (float)((py - 0.5) / scan->rows * at.height)};
}

static void draw_marks(const HcScan *scan, int64_t slice, Rectangle at) {
    for (int64_t i = 0; i < scan->mark_count; i++) {
        const HcScanMark *m = &scan->marks[i];
        if (m->slice != slice) continue;
        Vector2 p = on_screen(scan, at, m->x, m->y);
        DrawCircleLinesV(p, 7, MARK);
        DrawLineEx((Vector2){p.x - 11, p.y}, (Vector2){p.x - 4, p.y}, 2, MARK);
        DrawLineEx((Vector2){p.x + 4, p.y}, (Vector2){p.x + 11, p.y}, 2, MARK);
        DrawText(m->label, (int)p.x + 12, (int)p.y - 18, 16, MARK);
    }
}

static void draw_banner(int width) {
    DrawRectangle(0, 0, width, 26, BANNER);
    DrawText(HC_NOTICE ": for learning, never for diagnosis.", 12, 6, 16, (Color){90, 60, 0, 255});
}

static void draw_about(const HcScan *scan, int width, int height) {
    DrawRectangle(0, 0, width, height, (Color){0, 0, 0, 200});
    int w = width - 120, h = height - 120, x = 60, y = 60;
    DrawRectangle(x, y, w, h, (Color){250, 250, 252, 255});
    DrawRectangleLines(x, y, w, h, DIM);
    DrawText("About this scan", x + 20, y + 16, 24, (Color){20, 20, 30, 255});
    const char *notice = hc_scan_notice(scan);
    if (!*notice) notice = "There is no NOTICE.txt beside this scan, so where it comes from, its licence and how to\n"
                           "cite it aren't known here. Use only scans you may use, and never a patient's without\n"
                           "their consent.\n";
    /* line by line (raylib's DrawText doesn't wrap) */
    int line_y = y + 56;
    const char *c = notice;
    char line[400];
    while (*c && line_y < y + h - 60) {
        const char *end = strchr(c, '\n');
        size_t n = end ? (size_t)(end - c) : strlen(c);
        if (n >= sizeof line) n = sizeof line - 1;
        memcpy(line, c, n);
        line[n] = 0;
        if (n && line[n - 1] == '\r') line[n - 1] = 0;
        DrawText(line, x + 20, line_y, 16, (Color){30, 30, 40, 255});
        line_y += 20;
        c = end ? end + 1 : c + n;
    }
    DrawText("Shown by Alankar. " HC_NOTICE ". Press A or Escape to close this.", x + 20, y + h - 32, 16,
             (Color){120, 60, 0, 255});
}

/* show scan in a window */
__declspec(dllexport) int alk_hc_view_scan(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const int64_t *record = (const int64_t *)(intptr_t)values[0];
    HcScan *scan = hc_scan_of(values[0]);
    const char *name = (const char *)(intptr_t)values[1];
    double own_low = hc_scan_decimal(record[S_LOW]), own_high = hc_scan_decimal(record[S_HIGH]);
    double low = own_low, high = own_high;
    int hidden = setting("ALANKAR_GAME_HIDDEN") != 0, about = setting("ALANKAR_SCAN_ABOUT") != 0;
    SetTraceLogCallback(quiet_log);
    SetConfigFlags(FLAG_MSAA_4X_HINT | (hidden ? FLAG_WINDOW_HIDDEN : 0));
    char title[300];
    snprintf(title, sizeof title, "%s: a scan (Alankar) - " HC_NOTICE, name && *name ? name : "scan");
    const int width = 1100, height = 760, panel = 300;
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
    SetExitKey(0);
    SetTargetFPS(60);
    unsigned char *grey = (unsigned char *)malloc((size_t)(scan->rows * scan->columns));
    int64_t slice = (scan->slices + 1) / 2, shown_slice = -1;
    double shown_low = 0, shown_high = 0;
    Texture2D texture = {0};
    Vector2 points[2];
    int point_count = 0;
    Vector2 drag_from = {0};
    double drag_low = 0, drag_high = 0;
    int64_t limit = (int64_t)setting("ALANKAR_GAME_FRAMES"), frames = 0;
    const char *screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_ESCAPE)) {
            if (about) about = 0;
            else break;
        }
        if (IsKeyPressed(KEY_A)) about = !about;
        float wheel = GetMouseWheelMove();
        if (wheel > 0 || IsKeyPressed(KEY_UP)) slice--;
        if (wheel < 0 || IsKeyPressed(KEY_DOWN)) slice++;
        if (IsKeyPressed(KEY_PAGE_UP)) slice -= 10;
        if (IsKeyPressed(KEY_PAGE_DOWN)) slice += 10;
        if (slice < 1) slice = 1;
        if (slice > scan->slices) slice = scan->slices;
        static const double PRESETS[5][2] = {{-1350, 150}, {-500, 1300}, {-160, 240}, {0, 80}};
        for (int k = 0; k < 4; k++)
            if (IsKeyPressed(KEY_ONE + k)) low = PRESETS[k][0], high = PRESETS[k][1];
        if (IsKeyPressed(KEY_ZERO)) low = own_low, high = own_high;
        Vector2 mouse = GetMousePosition();
        if (IsMouseButtonPressed(MOUSE_BUTTON_RIGHT)) drag_from = mouse, drag_low = low, drag_high = high;
        if (IsMouseButtonDown(MOUSE_BUTTON_RIGHT)) {
            double level = (drag_low + drag_high) / 2 - (mouse.y - drag_from.y) * 2;
            double wide = fmax(2, (drag_high - drag_low) + (mouse.x - drag_from.x) * 4);
            low = level - wide / 2, high = level + wide / 2;
        }
        Rectangle at = placed(scan, 10, 36, (float)(width - panel - 20), (float)(height - 46));
        int over = CheckCollisionPointRec(mouse, at);
        double px = (mouse.x - at.x) / at.width * scan->columns + 0.5;
        double py = (mouse.y - at.y) / at.height * scan->rows + 0.5;
        if (!about && over && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
            if (point_count == 2) point_count = 0;
            points[point_count++] = (Vector2){(float)px, (float)py};
        }
        if (slice != shown_slice || low != shown_low || high != shown_high) {
            if (texture.id) UnloadTexture(texture);
            texture = slice_texture(scan, slice, low, high, grey);
            shown_slice = slice, shown_low = low, shown_high = high;
        }
        BeginDrawing();
        ClearBackground((Color){12, 12, 16, 255});
        DrawTexturePro(texture, (Rectangle){0, 0, (float)scan->columns, (float)scan->rows}, at, (Vector2){0, 0}, 0,
                       WHITE);
        draw_marks(scan, slice, at);
        if (point_count >= 1) DrawCircleV(on_screen(scan, at, points[0].x, points[0].y), 4, MEASURE);
        char text[300];
        if (point_count == 2) {
            Vector2 a = on_screen(scan, at, points[0].x, points[0].y), b = on_screen(scan, at, points[1].x, points[1].y);
            DrawLineEx(a, b, 2, MEASURE);
            DrawCircleV(b, 4, MEASURE);
            double dx = (points[1].x - points[0].x) * scan->spacing_x, dy = (points[1].y - points[0].y) * scan->spacing_y;
            snprintf(text, sizeof text, "%.1f mm", sqrt(dx * dx + dy * dy));
            DrawText(text, (int)((a.x + b.x) / 2) + 8, (int)((a.y + b.y) / 2) - 8, 20, MEASURE);
        }
        /* the panel */
        int x = width - panel + 10, y = 40;
        DrawText(name && *name ? name : "scan", x, y, 24, INK);
        y += 34;
        snprintf(text, sizeof text, "%s  %s", scan->modality, scan->description);
        DrawText(text, x, y, 16, DIM);
        y += 28;
        snprintf(text, sizeof text, "Slice %lld of %lld", (long long)slice, (long long)scan->slices);
        DrawText(text, x, y, 20, INK);
        y += 28;
        snprintf(text, sizeof text, "Contrast %.0f to %.0f", low, high);
        DrawText(text, x, y, 18, INK);
        y += 26;
        snprintf(text, sizeof text, "%lld x %lld pixels of %.2f x %.2f mm", (long long)scan->columns,
                 (long long)scan->rows, scan->spacing_x, scan->spacing_y);
        DrawText(text, x, y, 14, DIM);
        y += 20;
        snprintf(text, sizeof text, "slices %.2f mm apart", scan->spacing_z);
        DrawText(text, x, y, 14, DIM);
        y += 34;
        if (over) {
            int64_t column = (int64_t)floor(px), row = (int64_t)floor(py);
            if (column >= 1 && column <= scan->columns && row >= 1 && row <= scan->rows) {
                int v = scan->values[((slice - 1) * scan->rows + row - 1) * scan->columns + column - 1];
                snprintf(text, sizeof text, "At %lld, %lld: %d%s", (long long)column, (long long)row, v,
                         strcmp(scan->modality, "CT") == 0 ? " HU" : "");
                DrawText(text, x, y, 18, INK);
            }
        }
        y += 40;
        static const char *HELP[] = {"Wheel, Up, Down: slices", "Right drag: contrast",
                                     "1 lung  2 bone  3 soft tissue", "4 brain  0 the scan's own",
                                     "Click twice: measure", "A: about this scan", "Esc: close"};
        for (size_t k = 0; k < sizeof HELP / sizeof HELP[0]; k++, y += 22) DrawText(HELP[k], x, y, 16, DIM);
        draw_banner(width);
        if (about) draw_about(scan, width, height);
        EndDrawing();
        frames++;
        if ((limit > 0 && frames >= limit) || (hidden && limit <= 0 && frames >= 2)) break;
    }
    if (screenshot && *screenshot) TakeScreenshot(screenshot);
    if (texture.id) UnloadTexture(texture);
    free(grey);
    CloseWindow();
    return 0;
}

/* save slice 40 of scan to "slice.png" */
__declspec(dllexport) int alk_hc_save_slice(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const int64_t *record = (const int64_t *)(intptr_t)values[0];
    HcScan *scan = hc_scan_of(values[0]);
    int64_t slice = values[1];
    const char *path = (const char *)(intptr_t)values[2];
    if (slice < 1 || slice > scan->slices) {
        char message[200];
        snprintf(message, sizeof message, "The scan has slices 1 to %lld, so there is no slice %lld.",
                 (long long)scan->slices, (long long)slice);
        *problem = said(message, alloc);
        return 1;
    }
    double low = hc_scan_decimal(record[S_LOW]), high = hc_scan_decimal(record[S_HIGH]);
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
    unsigned char *grey = (unsigned char *)malloc((size_t)(scan->rows * scan->columns));
    Texture2D texture = slice_texture(scan, slice, low, high, grey);
    /* at least 512 pixels across (keeping the slice's shape in millimetres), with room for the notice and caption */
    double mm_w = scan->columns * scan->spacing_x, mm_h = scan->rows * scan->spacing_y;
    double scale = fmax(512.0 / mm_w, scan->columns / mm_w);
    int w = (int)(mm_w * scale + 0.5), h = (int)(mm_h * scale + 0.5), width = w < 700 ? 700 : w, height = h + 60;
    RenderTexture2D canvas = LoadRenderTexture(width, height);
    BeginTextureMode(canvas);
    ClearBackground((Color){12, 12, 16, 255});
    Rectangle at = {(float)(width - w) / 2, 26, (float)w, (float)h};
    DrawTexturePro(texture, (Rectangle){0, 0, (float)scan->columns, (float)scan->rows}, at, (Vector2){0, 0}, 0, WHITE);
    draw_marks(scan, slice, at);
    draw_banner(width);
    char caption[300];
    snprintf(caption, sizeof caption, "Slice %lld of %lld   contrast %.0f to %.0f   %s %s", (long long)slice,
             (long long)scan->slices, low, high, scan->modality, scan->description);
    DrawText(caption, 12, height - 28, 16, INK);
    EndTextureMode();
    Image picture = LoadImageFromTexture(canvas.texture);
    ImageFlipVertical(&picture);
    int saved = ExportImage(picture, path);
    UnloadImage(picture);
    UnloadRenderTexture(canvas);
    UnloadTexture(texture);
    free(grey);
    CloseWindow();
    if (!saved) {
        char message[600];
        snprintf(message, sizeof message, "The picture couldn't be saved to \"%s\".", path);
        *problem = said(message, alloc);
        return 1;
    }
    return 0;
}
