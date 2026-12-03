/* The design and 3D pillar's window: 'show part in a window' shows a shape in 3D, to turn with the mouse, until the
   window is closed. It is linked into the program (with raylib), and asks the bridge (alankar_design.dll) for the
   shape's triangles: the same ones saved in an STL file.

       drag with the left button      turn the shape (around it, and up and over)
       the wheel                      come closer or go further away
       drag with the right button     slide the view
       R                              back to the first view
       Escape, or close the window    go on with the program

   Lengths are millimetres, with z up: the ground (z = 0) has a grid of 10 mm squares (1 mm, or 100 mm, for shapes
   much smaller or bigger), and x, y and z are drawn red, green and blue from 0, 0, 0.

   For tests, the games pillar's settings (alankar/bridges/games/games_bridge.c): ALANKAR_GAME_HIDDEN=1,
   ALANKAR_GAME_FRAMES=n, ALANKAR_GAME_SCREENSHOT=file.png (the last frame), and ALANKAR_GAME_INPUT, a script of the
   mouse: "2:mouse 400 300; 2:mouse down; 5:mouse 500 300; 6:mouse up; 7:wheel 3; 8:mouse right down". */

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "raylib.h"
#include "rlgl.h"

typedef void *(*Alloc)(int64_t);

/* From the bridge (alankar_design.dll) */
__declspec(dllimport) int alk_dsg_triangles(const int64_t *values, int64_t *answer, char **problem, Alloc alloc);
__declspec(dllimport) char *alk_dsg_text(void *value, Alloc alloc);

static char *said(const char *text, Alloc alloc) {
    size_t n = strlen(text) + 1;
    char *copy = (char *)alloc((int64_t)n);
    memcpy(copy, text, n);
    return copy;
}

static void *own_alloc(int64_t size) {
    return malloc((size_t)size);
}

static double setting(const char *name) {
    const char *value = getenv(name);
    return value ? atof(value) : 0;
}

static void quiet_log(int level, const char *text, va_list args) {
    (void)level, (void)text, (void)args;
}

/* --- the mouse: real, or from a test's script ---------------------------------------------------------------- */

static struct {
    const char *script;
    double x, y, wheel;
    int left, right;
} scripted;

static void play_script(int64_t frame) {
    const char *at = scripted.script;
    scripted.wheel = 0;
    while (at && *at) {
        while (*at == ' ' || *at == ';') at++;
        if (!*at) break;
        char event[128];
        size_t length = strcspn(at, ";");
        snprintf(event, sizeof event, "%.*s", (int)(length < sizeof event ? length : sizeof event - 1), at);
        at += length;
        long long when = 0;
        int used = 0;
        double a = 0, b = 0;
        char state[8] = "";
        if (sscanf(event, " %lld : %n", &when, &used) < 1 || when != frame) continue;
        const char *what = event + used;
        if (sscanf(what, "mouse right %7s", state) == 1)
            scripted.right = strcmp(state, "down") == 0;
        else if (sscanf(what, "mouse %lf %lf", &a, &b) == 2)
            scripted.x = a, scripted.y = b;
        else if (sscanf(what, "mouse %7s", state) == 1)
            scripted.left = strcmp(state, "down") == 0;
        else if (sscanf(what, "wheel %lf", &a) == 1)
            scripted.wheel = a;
    }
}

/* --- the view ------------------------------------------------------------------------------------------------- */

typedef struct {
    Vector3 target;     /* what it turns around */
    float distance;     /* how far the eye is from it */
    float turn, tilt;   /* radians: around z, and up from the ground */
} View;

static Camera3D camera_of(View v) {
    Camera3D c = {0};
    c.target = v.target;
    c.position = (Vector3){v.target.x + v.distance * cosf(v.tilt) * cosf(v.turn),
                           v.target.y + v.distance * cosf(v.tilt) * sinf(v.turn),
                           v.target.z + v.distance * sinf(v.tilt)};
    c.up = (Vector3){0, 0, 1};
    c.fovy = 40;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

static float grid_step(float size) {
    return size > 400 ? 100.0f : size > 15 ? 10.0f : 1.0f;
}

/* values: the shape, the name it was shown by (for the window's title). The window stays until it is closed. */
__declspec(dllexport) int alk_dsg_view(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (IsWindowReady()) {
        *problem = said("A shape is shown in its own window, but this program's game window is open.", alloc);
        return 1;
    }
    /* (what the bridge makes for the window is made with the window's own malloc, which its free matches: the
       program's alloc may be another C runtime's) */
    int64_t block = 0;
    char *why = NULL;
    if (alk_dsg_triangles(values, &block, &why, own_alloc)) {
        *problem = said(why ? why : "This shape couldn't be shown.", alloc);
        free(why);
        return 1;
    }
    const char *bytes = (const char *)(intptr_t)block;
    int64_t n = 0;
    memcpy(&n, bytes, 8);
    const float *t = (const float *)(bytes + 8);   /* each triangle: normal, then three corners */
    if (n <= 0 || n > 20000000) {
        free((void *)bytes);
        *problem = said(n <= 0 ? "This shape has nothing to show." : "This shape has too many triangles to show.",
                        alloc);
        return 1;
    }

    /* Its size, and the mesh to draw: each corner with its triangle's normal, and a colour lit from above left */
    float lo[3] = {1e30f, 1e30f, 1e30f}, hi[3] = {-1e30f, -1e30f, -1e30f};
    Mesh mesh = {0};
    mesh.vertexCount = (int)(n * 3);
    mesh.triangleCount = (int)n;
    mesh.vertices = (float *)MemAlloc((unsigned)(n * 9 * sizeof(float)));
    mesh.normals = (float *)MemAlloc((unsigned)(n * 9 * sizeof(float)));
    mesh.colors = (unsigned char *)MemAlloc((unsigned)(n * 12));
    const float light[3] = {-0.42f, -0.56f, 0.71f}, fill[3] = {0.6f, 0.5f, 0.3f};
    for (int64_t i = 0; i < n; i++) {
        const float *f = t + i * 12;
        float lit = f[0] * light[0] + f[1] * light[1] + f[2] * light[2];
        float back = f[0] * fill[0] + f[1] * fill[1] + f[2] * fill[2];
        float shade = 0.35f + 0.55f * (lit > 0 ? lit : 0) + 0.15f * (back > 0 ? back : 0);
        if (shade > 1) shade = 1;
        unsigned char r = (unsigned char)(90 * shade + 20), g = (unsigned char)(150 * shade + 25),
                      b = (unsigned char)(215 * shade + 30);
        for (int k = 0; k < 3; k++) {
            for (int a = 0; a < 3; a++) {
                float p = f[3 + k * 3 + a];
                mesh.vertices[i * 9 + k * 3 + a] = p;
                mesh.normals[i * 9 + k * 3 + a] = f[a];
                if (p < lo[a]) lo[a] = p;
                if (p > hi[a]) hi[a] = p;
            }
            unsigned char *c = mesh.colors + (i * 3 + k) * 4;
            c[0] = r, c[1] = g, c[2] = b, c[3] = 255;
        }
    }
    free((void *)bytes);
    char *about = alk_dsg_text((void *)(intptr_t)values[0], own_alloc);
    const char *name = (const char *)(intptr_t)values[1];

    unsigned int flags = FLAG_MSAA_4X_HINT | FLAG_WINDOW_RESIZABLE;
    if (setting("ALANKAR_GAME_HIDDEN")) flags |= FLAG_WINDOW_HIDDEN;
    SetTraceLogCallback(quiet_log);
    SetConfigFlags(flags);
    char title[300];
    snprintf(title, sizeof title, "%s (Alankar)", name && *name ? name : "A shape");
    InitWindow(960, 640, title);
    if (!IsWindowReady()) {
        free(about);
        *problem = said("The window couldn't be opened: this computer's graphics card needs OpenGL 3.3.", alloc);
        return 1;
    }
    SetExitKey(KEY_ESCAPE);
    SetTargetFPS(60);
    UploadMesh(&mesh, false);
    Model model = LoadModelFromMesh(mesh);

    float size = fmaxf(hi[0] - lo[0], fmaxf(hi[1] - lo[1], hi[2] - lo[2]));
    if (!(size > 0)) size = 1;
    View first = {{(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2}, size * 2.2f, -1.0f, 0.55f};
    View view = first;
    float step = grid_step(size);
    int lines = (int)ceilf(size * 1.5f / step) + 1;

    int64_t limit = (int64_t)setting("ALANKAR_GAME_FRAMES"), frames = 0;
    const char *screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    scripted.script = getenv("ALANKAR_GAME_INPUT");
    double before_x = 0, before_y = 0;
    int first_frame = 1;
    while (!WindowShouldClose()) {
        frames++;
        double x, y, wheel;
        int left, right;
        if (scripted.script) {
            play_script(frames);
            x = scripted.x, y = scripted.y, wheel = scripted.wheel, left = scripted.left, right = scripted.right;
        } else {
            Vector2 at = GetMousePosition();
            x = at.x, y = at.y, wheel = GetMouseWheelMove();
            left = IsMouseButtonDown(MOUSE_BUTTON_LEFT), right = IsMouseButtonDown(MOUSE_BUTTON_RIGHT);
        }
        double dx = first_frame ? 0 : x - before_x, dy = first_frame ? 0 : y - before_y;
        before_x = x, before_y = y, first_frame = 0;
        if (left) {
            view.turn -= (float)dx * 0.01f;
            view.tilt += (float)dy * 0.01f;
            if (view.tilt > 1.55f) view.tilt = 1.55f;
            if (view.tilt < -1.55f) view.tilt = -1.55f;
        } else if (right) {  /* slide the view: the target goes with the mouse, across and up the screen */
            Camera3D c = camera_of(view);
            float fx = c.target.x - c.position.x, fy = c.target.y - c.position.y, fz = c.target.z - c.position.z;
            float fl = sqrtf(fx * fx + fy * fy + fz * fz);
            fx /= fl, fy /= fl, fz /= fl;
            float rx = fy, ry = -fx, rl = sqrtf(rx * rx + ry * ry);   /* right: forward times z */
            if (rl > 0) rx /= rl, ry /= rl;
            float ux = -fz * ry, uy = fz * rx, uz = fx * ry - fy * rx;  /* up: right times forward */
            float per_pixel = view.distance * 2 * tanf(20 * DEG2RAD) / (float)GetScreenHeight();
            float across = -(float)dx * per_pixel, upward = (float)dy * per_pixel;
            view.target.x += rx * across + ux * upward;
            view.target.y += ry * across + uy * upward;
            view.target.z += uz * upward;
        }
        if (wheel != 0) view.distance *= powf(0.88f, (float)wheel);
        if (view.distance < size * 0.05f) view.distance = size * 0.05f;
        if (view.distance > size * 50) view.distance = size * 50;
        if (IsKeyPressed(KEY_R)) view = first;

        BeginDrawing();
        ClearBackground((Color){236, 239, 243, 255});
        BeginMode3D(camera_of(view));
        float reach = lines * step;
        for (int i = -lines; i <= lines; i++) {  /* the ground, around the shape's middle */
            float gx = roundf(first.target.x / step) * step + i * step, gy = roundf(first.target.y / step) * step + i * step;
            Color c = (i % 10 == 0) ? (Color){170, 176, 186, 255} : (Color){205, 210, 217, 255};
            DrawLine3D((Vector3){gx, first.target.y - reach, 0}, (Vector3){gx, first.target.y + reach, 0}, c);
            DrawLine3D((Vector3){first.target.x - reach, gy, 0}, (Vector3){first.target.x + reach, gy, 0}, c);
        }
        DrawModel(model, (Vector3){0, 0, 0}, 1.0f, WHITE);
        float axis = step * 2;
        DrawLine3D((Vector3){0, 0, 0}, (Vector3){axis, 0, 0}, (Color){210, 50, 50, 255});
        DrawLine3D((Vector3){0, 0, 0}, (Vector3){0, axis, 0}, (Color){40, 160, 60, 255});
        DrawLine3D((Vector3){0, 0, 0}, (Vector3){0, 0, axis}, (Color){50, 90, 220, 255});
        EndMode3D();
        DrawText(about ? about : "", 14, 12, 20, (Color){40, 44, 52, 255});
        char grid[80];
        snprintf(grid, sizeof grid, "grid: %g mm squares", step);
        DrawText(grid, 14, 38, 16, (Color){95, 100, 110, 255});
        DrawText("drag to turn   wheel to zoom   right-drag to slide   R to reset   Esc to close", 14,
                 GetScreenHeight() - 26, 16, (Color){95, 100, 110, 255});
        if (screenshot && limit && frames == limit) {
            rlDrawRenderBatchActive();
            Image shot = LoadImageFromScreen();
            ExportImage(shot, screenshot);
            UnloadImage(shot);
        }
        EndDrawing();
        if (limit && frames >= limit) break;
    }
    UnloadModel(model);
    CloseWindow();
    free(about);
    return 0;
}
