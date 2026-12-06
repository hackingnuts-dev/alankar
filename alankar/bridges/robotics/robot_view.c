/* The robotics pillar's 3D view: 'show the simulation' opens a window that shows the simulated robot and its world
   as the program drives it, in real time (a simulated second takes a second), with what its camera sees in the
   corner. It is linked into the program (with raylib, the games pillar's), and draws what the simulator says
   (robot_sim.h's SimScene) about 60 times a simulated second.

       drag with the left button      turn the view around the robot
       the wheel                      come closer or go further away
       Escape, or close the window    stop the program

   When the program ends the window stays, showing where the robot ended up, until it is closed.

   For tests, the games pillar's settings: ALANKAR_GAME_HIDDEN=1 (the window isn't shown, and the simulation runs as
   fast as it can), ALANKAR_GAME_FRAMES=n (close after n frames at the end) and ALANKAR_GAME_SCREENSHOT=file.png
   (the last frame). Lengths are metres, with z up. */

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
#include "rlgl.h"

#include "robot_core.h"
#include "robot_sim.h"

typedef void *(*Alloc)(int64_t);

static struct {
    int open, hidden;
    float turn, tilt, distance;
    double wall_start, sim_start;
    Texture2D picture;
    int has_picture;
    double before_x, before_y;
    int dragging;
} V;

static double setting(const char *name) {
    const char *value = getenv(name);
    return value && *value ? atof(value) : 0;
}

static void quiet_log(int level, const char *text, va_list args) {
    (void)level, (void)text, (void)args;
}

static Color rgb(int r, int g, int b) { return (Color){(unsigned char)r, (unsigned char)g, (unsigned char)b, 255}; }

/* a box of this size, its middle at x, y, z, turned around z by heading (radians) */
static void box(double x, double y, double z, double heading, double sx, double sy, double sz, Color c) {
    rlPushMatrix();
    rlTranslatef((float)x, (float)y, (float)z);
    rlRotatef((float)(heading * RAD2DEG), 0, 0, 1);
    DrawCubeV((Vector3){0, 0, 0}, (Vector3){(float)sx, (float)sy, (float)sz}, c);
    DrawCubeWiresV((Vector3){0, 0, 0}, (Vector3){(float)sx, (float)sy, (float)sz}, Fade(BLACK, 0.25f));
    rlPopMatrix();
}

static void draw_world(const SimScene *s) {
    DrawCubeV((Vector3){0, 0, -0.005f}, (Vector3){40, 40, 0.01f}, rgb(222, 222, 218));
    for (int i = -20; i <= 20; i++) {  /* half-metre squares, as the camera sees them */
        DrawLine3D((Vector3){(float)i * 0.5f, -10, 0.001f}, (Vector3){(float)i * 0.5f, 10, 0.001f}, rgb(200, 200, 196));
        DrawLine3D((Vector3){-10, (float)i * 0.5f, 0.001f}, (Vector3){10, (float)i * 0.5f, 0.001f}, rgb(200, 200, 196));
    }
    for (int l = 0; l < s->lines; l++) {
        const SimLine *line = &s->line[l];
        int segments = line->closed ? line->count : line->count - 1;
        for (int i = 0; i < segments; i++) {
            const double *a = s->point[line->first + i], *b = s->point[line->first + (i + 1) % line->count];
            double dx = b[0] - a[0], dy = b[1] - a[1], length = sqrt(dx * dx + dy * dy);
            box((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.001, atan2(dy, dx), length + line->width * 0.5,
                line->width, 0.002, rgb(25, 25, 25));
        }
    }
    for (int i = 0; i < s->walls; i++) {
        const SimWall *w = &s->wall[i];
        double dx = w->x2 - w->x1, dy = w->y2 - w->y1;
        box((w->x1 + w->x2) / 2, (w->y1 + w->y2) / 2, w->height / 2, atan2(dy, dx), sqrt(dx * dx + dy * dy), 0.04,
            w->height, rgb(190, 160, 120));
    }
    for (int i = 0; i < s->balls; i++) {
        const SimBall *b = &s->ball[i];
        DrawSphere((Vector3){(float)b->x, (float)b->y, (float)(b->diameter / 2)}, (float)(b->diameter / 2),
                   rgb(b->r, b->g, b->b));
    }
}

static Vector3 at(double x, double y, double z) { return (Vector3){(float)x, (float)y, (float)z}; }

static void draw_robot(const SimScene *s) {
    double c = cos(s->heading), sn = sin(s->heading), r = s->wheel_radius;
    if (s->kind == ROB_ARM) {
        double a0 = s->joints[0], a1 = s->joints[1], a2 = s->joints[2];
        double elbow_r = s->arm[1] * cos(a1), hand_r = elbow_r + s->arm[2] * cos(a1 + a2);
        Vector3 base = at(s->x, s->y, 0), shoulder = at(s->x, s->y, s->arm[0]);
        Vector3 elbow = at(s->x + elbow_r * cos(a0), s->y + elbow_r * sin(a0), s->arm[0] + s->arm[1] * sin(a1));
        Vector3 hand = at(s->x + hand_r * cos(a0), s->y + hand_r * sin(a0),
                          s->arm[0] + s->arm[1] * sin(a1) + s->arm[2] * sin(a1 + a2));
        DrawCylinderEx(base, shoulder, 0.05f, 0.04f, 24, rgb(70, 80, 95));
        DrawCylinderEx(shoulder, elbow, 0.018f, 0.016f, 16, rgb(240, 160, 40));
        DrawCylinderEx(elbow, hand, 0.015f, 0.012f, 16, rgb(240, 160, 40));
        DrawSphere(shoulder, 0.025f, rgb(50, 55, 65));
        DrawSphere(elbow, 0.022f, rgb(50, 55, 65));
        DrawSphere(hand, 0.02f, rgb(220, 60, 60));
        return;
    }
    rlPushMatrix();
    rlTranslatef((float)s->x, (float)s->y, (float)r);
    rlRotatef((float)(s->heading * RAD2DEG), 0, 0, 1);
    if (s->kind == ROB_BALANCING) rlRotatef((float)(s->tilt * RAD2DEG), 0, 1, 0);  /* (leaning forward: about y) */
    double lift = s->kind == ROB_BALANCING ? s->height / 2 : s->height / 2 + 0.005;
    DrawCubeV((Vector3){0, 0, (float)lift}, (Vector3){(float)s->length, (float)s->width, (float)s->height},
              rgb(60, 120, 200));
    DrawCubeWiresV((Vector3){0, 0, (float)lift}, (Vector3){(float)s->length, (float)s->width, (float)s->height},
                   Fade(BLACK, 0.3f));
    if (s->kind == ROB_WHEELED) {
        DrawCubeV((Vector3){(float)(s->length / 2 + 0.005), 0, (float)(lift)}, (Vector3){0.01f, 0.06f, 0.025f},
                  rgb(40, 40, 40));  /* the distance sensor and camera */
        DrawSphere((Vector3){(float)(-s->length / 2 + 0.03), 0, (float)(-r + 0.012)}, 0.012f, rgb(120, 120, 120));
    }
    rlPopMatrix();
    for (int side = -1; side <= 1; side += 2) {
        double wx = s->x - sn * side * s->wheel_apart / 2, wy = s->y + c * side * s->wheel_apart / 2;
        Vector3 inner = at(wx + sn * side * 0.0, wy - c * side * 0.0, r), outer = at(wx - sn * side * 0.02,
                                                                                     wy + c * side * 0.02, r);
        DrawCylinderEx(inner, outer, (float)r, (float)r, 24, rgb(30, 30, 30));
    }
}

static Camera3D camera_now(const SimScene *s) {
    double cx = s->x, cy = s->y, cz = s->kind == ROB_ARM ? 0.15 : 0.05;
    Camera3D cam = {0};
    cam.target = at(cx, cy, cz);
    cam.position = at(cx + V.distance * cos(V.tilt) * cos(V.turn), cy + V.distance * cos(V.tilt) * sin(V.turn),
                      cz + V.distance * sin(V.tilt));
    cam.up = (Vector3){0, 0, 1};
    cam.fovy = 40;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

static void frame(const SimScene *s) {
    if (!V.hidden) {
        Vector2 mouse = GetMousePosition();
        if (IsMouseButtonDown(MOUSE_BUTTON_LEFT)) {
            if (V.dragging) {
                V.turn -= (float)(mouse.x - V.before_x) * 0.01f;
                V.tilt += (float)(mouse.y - V.before_y) * 0.01f;
                if (V.tilt > 1.5f) V.tilt = 1.5f;
                if (V.tilt < 0.05f) V.tilt = 0.05f;
            }
            V.dragging = 1;
        } else V.dragging = 0;
        V.before_x = mouse.x, V.before_y = mouse.y;
        float wheel = GetMouseWheelMove();
        if (wheel != 0) V.distance *= powf(0.88f, wheel);
        if (V.distance < 0.2f) V.distance = 0.2f;
        if (V.distance > 20) V.distance = 20;
    }
    BeginDrawing();
    ClearBackground(rgb(190, 205, 220));
    BeginMode3D(camera_now(s));
    draw_world(s);
    draw_robot(s);
    EndMode3D();
    if (s->camera) {
        if (!V.has_picture) {
            Image image = {(void *)s->camera, s->camera_width, s->camera_height, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8};
            V.picture = LoadTextureFromImage(image);
            V.has_picture = 1;
        } else {
            UpdateTexture(V.picture, s->camera);
        }
        int w = GetScreenWidth(), scale = 2;
        DrawRectangle(w - s->camera_width * scale - 18, 10, s->camera_width * scale + 8, s->camera_height * scale + 30,
                      Fade(WHITE, 0.85f));
        DrawTextureEx(V.picture, (Vector2){(float)(w - s->camera_width * scale - 14), 14}, 0, (float)scale, WHITE);
        DrawText("what its camera saw last", w - s->camera_width * scale - 12, s->camera_height * scale + 18, 14,
                 rgb(60, 60, 60));
    }
    char about[300];
    snprintf(about, sizeof about, "%s%s%s   %.1f simulated seconds%s", s->robot, s->world[0] ? " in the world " : "",
             s->world, s->time, s->fallen ? "   (it has fallen over)" : "");
    DrawText(about, 14, 12, 20, rgb(30, 34, 42));
    DrawText("drag to turn the view   wheel to zoom   Esc to stop", 14, GetScreenHeight() - 26, 16,
             rgb(80, 85, 95));
    EndDrawing();
}

static void view(int at_the_end) {
    const SimScene *s = rob_sim_scene();
    if (!V.open) return;
    if (!at_the_end) {
        if (WindowShouldClose()) {
            CloseWindow();
            V.open = 0;
            fputs("The simulation's window was closed, so the program stopped.\n", stdout);
            fflush(stdout);
            rob_sim_view = NULL;
            exit(0);
        }
        if (!V.hidden) {  /* real time: a simulated second takes a second */
            double ahead = (s->time - V.sim_start) - (GetTime() - V.wall_start);
            if (ahead > 0) WaitTime(ahead);
        }
        frame(s);
        return;
    }
    int64_t limit = (int64_t)setting("ALANKAR_GAME_FRAMES"), frames = 0;
    const char *screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    while (!WindowShouldClose()) {
        frame(s);
        if (++frames >= (limit > 0 ? limit : (V.hidden ? 1 : INT64_MAX))) break;
    }
    if (screenshot && *screenshot) TakeScreenshot(screenshot);
    CloseWindow();
    V.open = 0;
}

__declspec(dllexport) int alk_rob_show(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)answer;
    if (V.open) return 0;
    const SimScene *s = rob_sim_scene();
    V.hidden = setting("ALANKAR_GAME_HIDDEN") != 0;
    unsigned int flags = FLAG_MSAA_4X_HINT | FLAG_WINDOW_RESIZABLE | (V.hidden ? FLAG_WINDOW_HIDDEN : 0);
    SetTraceLogCallback(quiet_log);
    SetConfigFlags(flags);
    char title[200];
    snprintf(title, sizeof title, "%s (Alankar's robot simulator)", s->robot[0] ? s->robot : "A robot");
#ifndef _WIN32
    if (!alankar_has_desktop()) {
        char lacking[400];
        snprintf(lacking, sizeof lacking, "The simulation's window couldn't be opened: %s", alankar_no_desktop());
        size_t n = strlen(lacking) + 1;
        *problem = (char *)alloc((int64_t)n);
        memcpy(*problem, lacking, n);
        return 1;
    }
#endif
    InitWindow(1024, 640, title);
    if (!IsWindowReady()) {
        const char *message = "The simulation's window couldn't be opened: this computer's graphics card needs OpenGL 3.3.";
        size_t n = strlen(message) + 1;
        *problem = (char *)alloc((int64_t)n);
        memcpy(*problem, message, n);
        return 1;
    }
    SetExitKey(KEY_ESCAPE);
    V.open = 1;
    V.turn = (float)(s->heading + 3.14159265 + 0.6);
    V.tilt = 0.6f;
    V.distance = s->kind == ROB_ARM ? 1.0f : 2.2f;
    V.wall_start = GetTime();
    V.sim_start = s->time;
    rob_sim_view = view;
    frame(s);
    return 0;
}
