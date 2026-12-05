/* The robotics pillar's simulator: the hw_ functions of robot_core.h, for a robot that exists only in the
   computer. It works out, a millisecond at a time, how the robot moves, and what its sensors would read:

     wheels          each motor reaches the speed it is told a little after it is told (a first-order lag), and
                     the robot moves on the arc its two wheels' speeds make, exactly; it stops against walls and
                     balls (its wheels stall), and its encoders count in steps, each wheel a little bigger or
                     smaller than it should be, as real wheels are
     gyroscope       the true turning speed, plus noise, plus an error that changes slowly
     balancing       a two-wheeled robot's motion (the equations in robot_core.c's rob_balancer_motion), worked out
                     with fourth-order Runge-Kutta; past 70 degrees it falls over
     the arm         each servo turns towards where it is sent, no faster than its top speed
     distance        three rays (straight ahead and 5 degrees either side) to the nearest wall or ball
     the line        how dark the floor is under each line sensor
     the camera      a picture worked out by following a ray for each pixel to the floor, a wall or a ball

   The world (walls, lines on the floor, balls) comes from a world file, as numbers (bridges/robotics/__init__.py
   writes them). Noise comes from a generator that starts the same every time, so a simulation always gives the
   same answers. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#endif

#include "robot_core.h"
#include "robot_sim.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define DEG (M_PI / 180.0)
#define STEP 0.001

void (*rob_sim_view)(int at_the_end);

static SimScene scene;
static char world_text[65536];

static struct {
    double v[2], rolled[2];           /* wheels: metres a second, metres */
    double motor[2];
    double lag, error[2], encoder_step;
    double gyro_noise, gyro_drift, gyro_error, turn_rate, yaw_rate;
    double distance_noise, line_noise;
    double s[4];                      /* balancing: x, speed, lean, lean speed */
    double balance_x0;
    double servo_speed, servo_lag, servo_target[3];
    double start_x, start_y, start_heading;
    uint64_t random;
    double radius;                    /* the robot's footprint */
    double next_view;
#ifdef _WIN32
    LARGE_INTEGER frequency, began;
#else
    struct timespec began;
#endif
    uint8_t picture[160 * 120 * 3];
    int started, on_stand;            /* a balancing robot is held up while it measures itself */
    double top;
} W;

const SimScene *rob_sim_scene(void) { return &scene; }

/* --- noise that is the same every run ------------------------------------------------------------------------ */

static double uniform(void) {
    W.random ^= W.random << 13;
    W.random ^= W.random >> 7;
    W.random ^= W.random << 17;
    return ((W.random >> 11) + 0.5) / 9007199254740992.0;
}

static double gaussian(void) {
    return sqrt(-2 * log(uniform())) * cos(2 * M_PI * uniform());
}

/* --- the world ----------------------------------------------------------------------------------------------- */

/* a world, as the bridge writes it: "name|seconds:60;robot:x,y,heading,tilt;wall:x1,y1,x2,y2,height;
   line:width,closed,x,y,x,y,...;ball:x,y,diameter,r,g,b;seed:1" */
void rob_sim_world(const char *text) {
    snprintf(world_text, sizeof world_text, "%s", text);
}

static void read_world(void) {
    const char *at = world_text, *bar = strchr(at, '|');
    scene.seconds = 60;
    W.random = 0x9E3779B97F4A7C15ull;
    snprintf(scene.world, sizeof scene.world, "%.*s", bar ? (int)(bar - at) : 0, at);
    if (bar) at = bar + 1;
    double start[4] = {0, 0, 0, 0};
    while (*at) {
        const char *colon = strchr(at, ':'), *end = strchr(at, ';');
        if (!end) end = at + strlen(at);
        if (!colon || colon > end) break;
        double n[2 * SIM_POINTS + 4];
        int count = 0;
        for (const char *p = colon + 1; p < end && count < (int)(sizeof n / sizeof n[0]);) {
            char *after;
            n[count++] = strtod(p, &after);
            p = after;
            while (p < end && (*p == ',' || *p == ' ')) p++;
        }
        size_t key = (size_t)(colon - at);
        if (!strncmp(at, "seconds", key) && count) scene.seconds = n[0];
        else if (!strncmp(at, "seed", key) && count) W.random ^= (uint64_t)(n[0] * 2654435761.0);
        else if (!strncmp(at, "robot", key)) {
            for (int i = 0; i < 4 && i < count; i++) start[i] = n[i];
        } else if (!strncmp(at, "wall", key) && count >= 4 && scene.walls < SIM_WALLS) {
            SimWall w = {n[0], n[1], n[2], n[3], count > 4 ? n[4] : 0.3};
            scene.wall[scene.walls++] = w;
        } else if (!strncmp(at, "line", key) && count >= 6 && scene.lines < SIM_LINES) {
            SimLine *line = &scene.line[scene.lines];
            int points = (count - 2) / 2, first = scene.lines ? scene.line[scene.lines - 1].first +
                                                               scene.line[scene.lines - 1].count : 0;
            if (first + points <= SIM_POINTS) {
                line->first = first;
                line->count = points;
                line->width = n[0];
                line->closed = n[1] != 0;
                for (int i = 0; i < points; i++) {
                    scene.point[first + i][0] = n[2 + 2 * i];
                    scene.point[first + i][1] = n[3 + 2 * i];
                }
                scene.lines++;
            }
        } else if (!strncmp(at, "ball", key) && count >= 6 && scene.balls < SIM_BALLS) {
            SimBall b = {n[0], n[1], n[2], (uint8_t)n[3], (uint8_t)n[4], (uint8_t)n[5]};
            scene.ball[scene.balls++] = b;
        }
        at = *end ? end + 1 : end;
    }
    scene.x = W.start_x = start[0];
    scene.y = W.start_y = start[1];
    scene.heading = W.start_heading = start[2] * DEG;
    scene.tilt = start[3] * DEG;
}

/* --- geometry ------------------------------------------------------------------------------------------------ */

/* how far along a 2D ray (o + t d, d of length 1) it meets a segment; -1 if it doesn't */
static double ray_segment(double ox, double oy, double dx, double dy, double x1, double y1, double x2, double y2) {
    double ex = x2 - x1, ey = y2 - y1, denominator = dx * ey - dy * ex;
    if (fabs(denominator) < 1e-12) return -1;
    double t = ((x1 - ox) * ey - (y1 - oy) * ex) / denominator;
    double u = ((x1 - ox) * dy - (y1 - oy) * dx) / denominator;
    return t >= 0 && u >= 0 && u <= 1 ? t : -1;
}

static double ray_circle(double ox, double oy, double dx, double dy, double cx, double cy, double r) {
    double fx = ox - cx, fy = oy - cy, b = fx * dx + fy * dy, c = fx * fx + fy * fy - r * r, h = b * b - c;
    if (h < 0) return -1;
    double t = -b - sqrt(h);
    return t >= 0 ? t : (-b + sqrt(h) >= 0 ? 0 : -1);
}

static double point_segment(double px, double py, double x1, double y1, double x2, double y2) {
    double ex = x2 - x1, ey = y2 - y1, length = ex * ex + ey * ey;
    double u = length > 0 ? ((px - x1) * ex + (py - y1) * ey) / length : 0;
    u = u < 0 ? 0 : u > 1 ? 1 : u;
    double qx = x1 + u * ex - px, qy = y1 + u * ey - py;
    return sqrt(qx * qx + qy * qy);
}

/* how far a point is from the nearest line on the floor, less that line's half width (negative: on it) */
static double from_line(double x, double y) {
    double best = 1e9;
    for (int l = 0; l < scene.lines; l++) {
        const SimLine *line = &scene.line[l];
        int segments = line->closed ? line->count : line->count - 1;
        for (int i = 0; i < segments; i++) {
            const double *a = scene.point[line->first + i], *b = scene.point[line->first + (i + 1) % line->count];
            double d = point_segment(x, y, a[0], a[1], b[0], b[1]) - line->width / 2;
            if (d < best) best = d;
        }
    }
    return best;
}

static int collides(double x, double y) {
    for (int i = 0; i < scene.walls; i++) {
        const SimWall *w = &scene.wall[i];
        if (point_segment(x, y, w->x1, w->y1, w->x2, w->y2) < W.radius) return 1;
    }
    for (int i = 0; i < scene.balls; i++) {
        const SimBall *b = &scene.ball[i];
        double dx = x - b->x, dy = y - b->y;
        if (sqrt(dx * dx + dy * dy) < W.radius + b->diameter / 2) return 1;
    }
    return 0;
}

/* --- the camera ---------------------------------------------------------------------------------------------- */

static void render(void) {
    int w = scene.camera_width, h = scene.camera_height;
    double forward = rob_setting("camera_forward", 0.1), up = rob_setting("camera_up", 0.1);
    double pitch = rob_setting("camera_tilt", -10) * DEG, view = rob_setting("camera_view", 60) * DEG;
    double c = cos(scene.heading), s = sin(scene.heading);
    double o[3] = {scene.x + forward * c, scene.y + forward * s, up};
    double f[3] = {c * cos(pitch), s * cos(pitch), sin(pitch)}, r[3] = {s, -c, 0};
    double u[3] = {r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]};
    double spread = tan(view / 2), light[3] = {0.3, 0.2, 0.93};
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++) {
            double px = ((i + 0.5) - w / 2.0) / (w / 2.0) * spread, py = (h / 2.0 - (j + 0.5)) / (w / 2.0) * spread;
            double d[3] = {f[0] + px * r[0] + py * u[0], f[1] + px * r[1] + py * u[1], f[2] + px * r[2] + py * u[2]};
            double length = sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
            for (int k = 0; k < 3; k++) d[k] /= length;
            double flat = sqrt(d[0] * d[0] + d[1] * d[1]), best = 1e9;
            double colour[3] = {190, 205, 220};  /* (the sky) */
            if (d[2] < 0) {  /* the floor */
                double t = -o[2] / d[2], x = o[0] + t * d[0], y = o[1] + t * d[1];
                best = t;
                if (from_line(x, y) < 0) colour[0] = colour[1] = colour[2] = 25;
                else {
                    int square = ((int)floor(x * 2) + (int)floor(y * 2)) & 1;
                    colour[0] = colour[1] = colour[2] = square ? 226 : 212;
                }
            }
            if (flat > 1e-9) {
                double dx = d[0] / flat, dy = d[1] / flat;
                for (int k = 0; k < scene.walls; k++) {
                    const SimWall *wl = &scene.wall[k];
                    double along = ray_segment(o[0], o[1], dx, dy, wl->x1, wl->y1, wl->x2, wl->y2);
                    if (along < 0) continue;
                    double t = along / flat, z = o[2] + t * d[2];
                    if (z >= 0 && z <= wl->height && t < best) {
                        best = t;
                        double nx = -(wl->y2 - wl->y1), ny = wl->x2 - wl->x1, nl = sqrt(nx * nx + ny * ny);
                        double shade = 0.55 + 0.45 * fabs((nx * light[0] + ny * light[1]) / nl);
                        colour[0] = 190 * shade, colour[1] = 160 * shade, colour[2] = 120 * shade;
                    }
                }
            }
            for (int k = 0; k < scene.balls; k++) {
                const SimBall *b = &scene.ball[k];
                double radius = b->diameter / 2, cen[3] = {b->x, b->y, radius};
                double fx = o[0] - cen[0], fy = o[1] - cen[1], fz = o[2] - cen[2];
                double bb = fx * d[0] + fy * d[1] + fz * d[2], cc = fx * fx + fy * fy + fz * fz - radius * radius;
                double disc = bb * bb - cc;
                if (disc < 0) continue;
                double t = -bb - sqrt(disc);
                if (t <= 0 || t >= best) continue;
                best = t;
                double n[3] = {(o[0] + t * d[0] - cen[0]) / radius, (o[1] + t * d[1] - cen[1]) / radius,
                               (o[2] + t * d[2] - cen[2]) / radius};
                double lit = n[0] * light[0] + n[1] * light[1] + n[2] * light[2];
                double shade = 0.35 + 0.65 * (lit > 0 ? lit : 0);
                colour[0] = b->r * shade, colour[1] = b->g * shade, colour[2] = b->b * shade;
            }
            uint8_t *p = W.picture + 3 * (j * w + i);
            for (int k = 0; k < 3; k++) p[k] = (uint8_t)(colour[k] > 255 ? 255 : colour[k]);
        }
    scene.camera = W.picture;
}

/* --- the hw_ functions --------------------------------------------------------------------------------------- */

static void finish(void) {
    rob_finish();
    fflush(stdout);
    if (rob_sim_view) rob_sim_view(1);
}

void hw_start(const char *description) {
    read_world();
    scene.kind = (int)rob_setting("kind", ROB_WHEELED);
    const char *name = strstr(description, "name=");
    snprintf(scene.robot, sizeof scene.robot, "%.*s", name ? (int)strcspn(name + 5, ";") : 5, name ? name + 5 : "Robot");
    scene.wheel_radius = rob_setting("wheels_diameter", scene.kind == ROB_BALANCING ? 0.08 : 0.066) / 2;
    scene.wheel_apart = rob_setting("wheels_apart", 0.16);
    scene.length = rob_setting("body_length", 0.2);
    scene.width = rob_setting("body_width", 0.18);
    scene.height = rob_setting("body_height", 0.08);
    scene.arm[0] = rob_setting("arm_base_height", 0.1);
    scene.arm[1] = rob_setting("arm_upper", 0.15);
    scene.arm[2] = rob_setting("arm_fore", 0.15);
    scene.camera_width = rob_setting("camera_width", 0) > 0 ? 160 : 0;
    scene.camera_height = scene.camera_width ? 120 : 0;
    W.radius = 0.5 * (scene.length > scene.width ? scene.length : scene.width);
    W.lag = rob_setting("simulator_motor_lag", 0.08);
    W.error[0] = rob_setting("simulator_left_wheel_error", 0.001);
    W.error[1] = rob_setting("simulator_right_wheel_error", -0.001);
    W.encoder_step = 2 * M_PI * scene.wheel_radius / rob_setting("wheels_encoder_steps", 360);
    W.gyro_noise = rob_setting("simulator_gyro_noise", 0.003);
    W.gyro_drift = rob_setting("simulator_gyro_drift", 0.0002);
    W.gyro_error = rob_setting("simulator_gyro_error", 0.02);
    W.distance_noise = rob_setting("simulator_distance_noise", 0.003);
    W.line_noise = rob_setting("simulator_line_noise", 0.02);
    W.servo_speed = rob_setting("simulator_servo_speed", 300) * DEG;
    W.servo_lag = rob_setting("simulator_servo_lag", 0.03);
    double rest[3] = {rob_setting("arm_base_rest", 0), rob_setting("arm_shoulder_rest", 90),
                      rob_setting("arm_elbow_rest", -90)};
    for (int j = 0; j < 3; j++) scene.joints[j] = W.servo_target[j] = rest[j] * DEG;
    W.s[2] = scene.tilt;
    W.on_stand = 1;
    W.top = rob_setting("wheels_top_speed", scene.kind == ROB_BALANCING ? 0.3 : 0.5);
#ifdef _WIN32
    QueryPerformanceFrequency(&W.frequency);
    QueryPerformanceCounter(&W.began);
#else
    clock_gettime(CLOCK_MONOTONIC, &W.began);
#endif
    if (!W.started) atexit(finish);
    W.started = 1;
}

void hw_started(void) { W.on_stand = 0; }

double hw_now(void) { return scene.time; }

double hw_wall_clock(void) {
#ifdef _WIN32
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    return (double)(now.QuadPart - W.began.QuadPart) / (double)W.frequency.QuadPart;
#else
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (double)(now.tv_sec - W.began.tv_sec) + (double)(now.tv_nsec - W.began.tv_nsec) / 1e9;
#endif
}

static void wheeled_step(double dt) {
    double top = W.top;
    for (int i = 0; i < 2; i++) W.v[i] += (W.motor[i] * top - W.v[i]) * (dt / (W.lag + dt));
    double v = (W.v[0] + W.v[1]) / 2, w = (W.v[1] - W.v[0]) / scene.wheel_apart, h = scene.heading;
    double nx, ny, nh = h + w * dt;
    if (fabs(w) < 1e-9) nx = scene.x + v * dt * cos(h), ny = scene.y + v * dt * sin(h);
    else {  /* (exactly along the arc) */
        double radius = v / w;
        nx = scene.x + radius * (sin(nh) - sin(h));
        ny = scene.y - radius * (cos(nh) - cos(h));
    }
    if (collides(nx, ny) && !collides(scene.x, scene.y)) {  /* against something: the wheels stall */
        W.v[0] = W.v[1] = 0;
        W.yaw_rate = 0;
        return;
    }
    scene.x = nx, scene.y = ny, scene.heading = nh;
    W.yaw_rate = w;
    for (int i = 0; i < 2; i++) W.rolled[i] += W.v[i] * dt * (1 + W.error[i]);
}

static void balancing_step(double dt) {
    if (scene.fallen || W.on_stand) return;
    double u = (W.motor[0] + W.motor[1]) / 2, k[4][4], s[4];
    for (int stage = 0; stage < 4; stage++) {
        static const double at[4] = {0, 0.5, 0.5, 1};
        for (int i = 0; i < 4; i++) s[i] = W.s[i] + (stage ? at[stage] * dt * k[stage - 1][i] : 0);
        double a[2];
        rob_balancer_motion(s, u, a);
        k[stage][0] = s[1], k[stage][1] = a[0], k[stage][2] = s[3], k[stage][3] = a[1];
    }
    double before = W.s[0];
    for (int i = 0; i < 4; i++) W.s[i] += dt / 6 * (k[0][i] + 2 * k[1][i] + 2 * k[2][i] + k[3][i]);
    /* turning: each wheel's share of the difference, reached after the motors' lag */
    double top = W.top;
    double turn_speed = (W.motor[1] - W.motor[0]) / 2 * top * 2 / scene.wheel_apart;
    W.yaw_rate += (turn_speed - W.yaw_rate) * (dt / (W.lag + dt));
    scene.heading += W.yaw_rate * dt;
    double along = W.s[0] - before;
    scene.x += along * cos(scene.heading);
    scene.y += along * sin(scene.heading);
    for (int i = 0; i < 2; i++)
        W.rolled[i] = W.s[0] + (i ? 1 : -1) * scene.wheel_apart / 2 * (scene.heading - W.start_heading);
    scene.tilt = W.s[2];
    if (fabs(W.s[2]) > 70 * DEG) {
        scene.fallen = 1;
        scene.tilt = W.s[2] > 0 ? M_PI / 2 : -M_PI / 2;
        W.s[1] = W.s[3] = 0;
        W.yaw_rate = 0;
    }
}

static void arm_step(double dt) {
    for (int j = 0; j < 3; j++) {
        double want = (W.servo_target[j] - scene.joints[j]) * (dt / (W.servo_lag + dt)), most = W.servo_speed * dt;
        scene.joints[j] += want > most ? most : want < -most ? -most : want;
    }
}

static void end_of_time(void) {
    char said[300];
    snprintf(said, sizeof said, "The simulation stopped after %g simulated seconds: that is how long the world "
             "\"%s\" lasts (its 'seconds').", scene.seconds, scene.world[0] ? scene.world : "empty");
    hw_say(said);
    exit(0);
}

void hw_advance_to(double until) {
    while (scene.time < until - 1e-12) {
        double dt = until - scene.time < STEP ? until - scene.time : STEP;
        if (scene.kind == ROB_ARM) arm_step(dt);
        else if (scene.kind == ROB_BALANCING) balancing_step(dt);
        else wheeled_step(dt);
        W.gyro_error += W.gyro_drift * sqrt(dt) * gaussian();
        scene.time += dt;
        if (scene.time > scene.seconds + 1e-9) end_of_time();
        if (rob_sim_view && scene.time >= W.next_view) {
            W.next_view = scene.time + 1.0 / 60;
            rob_sim_view(0);
        }
    }
}

void hw_motor(int which, double power) { W.motor[which & 1] = power < -1 ? -1 : power > 1 ? 1 : power; }

double hw_wheel(int which) {
    double rolled = W.rolled[which & 1];
    if (scene.kind == ROB_BALANCING) rolled -= scene.wheel_radius * W.s[2];  /* (counted against the body) */
    return floor(rolled / W.encoder_step) * W.encoder_step;
}

double hw_gyro(int axis) {
    double rate = axis == 2 ? W.yaw_rate : axis == 1 ? W.s[3] : 0;
    return rate + W.gyro_error * (axis == 2 ? 1 : 0.5) + W.gyro_noise * gaussian();
}

double hw_accel(int axis) {
    if (scene.kind != ROB_BALANCING) return axis == 2 ? 9.80665 : 0;
    /* the accelerometer, at the centre of the body: what it feels (its acceleration, less gravity's), along the
       body's own forward (x) and up (z) */
    double a[2], d = rob_setting("balance_centre_height", 0.15), th = W.s[2], c = cos(th), s = sin(th);
    rob_balancer_motion(W.s, (W.motor[0] + W.motor[1]) / 2, a);
    if (scene.fallen) a[0] = a[1] = 0;
    double fx = a[0] + d * (a[1] * c - W.s[3] * W.s[3] * s), fz = d * (-a[1] * s - W.s[3] * W.s[3] * c) + 9.80665;
    double along = axis == 0 ? fx * c - fz * s : axis == 2 ? fx * s + fz * c : 0;
    return along + 0.05 * gaussian();
}

double hw_distance(void) {
    double forward = rob_setting("distance_sensor_forward", 0.1), height = rob_setting("distance_sensor_height", 0.05);
    double range = rob_setting("distance_sensor_range", 4), best = -1;
    double ox = scene.x + forward * cos(scene.heading), oy = scene.y + forward * sin(scene.heading);
    for (int ray = -1; ray <= 1; ray++) {
        double a = scene.heading + ray * 5 * DEG, dx = cos(a), dy = sin(a);
        for (int i = 0; i < scene.walls; i++) {
            const SimWall *w = &scene.wall[i];
            if (w->height < height) continue;
            double t = ray_segment(ox, oy, dx, dy, w->x1, w->y1, w->x2, w->y2);
            if (t >= 0 && (best < 0 || t < best)) best = t;
        }
        for (int i = 0; i < scene.balls; i++) {
            const SimBall *b = &scene.ball[i];
            double r = b->diameter / 2, up = height - r;
            if (fabs(up) >= r) continue;
            double t = ray_circle(ox, oy, dx, dy, b->x, b->y, sqrt(r * r - up * up));
            if (t >= 0 && (best < 0 || t < best)) best = t;
        }
    }
    if (best < 0 || best > range) return -1;
    best += W.distance_noise * gaussian();
    return best < 0.02 ? 0.02 : best;
}

double hw_line(int which) {
    int count = (int)rob_setting("line_sensors_count", 3);
    double forward = rob_setting("line_sensors_forward", 0.08), apart = rob_setting("line_sensors_apart", 0.02);
    double left = ((count - 1) / 2.0 - which) * apart;  /* (sensor 0 is the leftmost) */
    double c = cos(scene.heading), s = sin(scene.heading);
    double x = scene.x + forward * c - left * s, y = scene.y + forward * s + left * c;
    double edge = from_line(x, y), dark = edge < -0.003 ? 1 : edge > 0.003 ? 0 : (0.003 - edge) / 0.006;
    double reading = 0.05 + 0.9 * dark + W.line_noise * gaussian();
    return reading < 0 ? 0 : reading > 1 ? 1 : reading;
}

int hw_camera(const uint8_t **rgb, int *width, int *height) {
    if (!scene.camera_width) return 0;
    render();
    *rgb = W.picture;
    *width = scene.camera_width;
    *height = scene.camera_height;
    return 1;
}

void hw_servo(int joint, double radians) { W.servo_target[joint % 3] = radians; }
double hw_servo_angle(int joint) { return scene.joints[joint % 3]; }

void hw_say(const char *text) {
    fputs(text, stdout);
    fputs("\n", stdout);
    fflush(stdout);
}

double hw_truth(int which) {
    double dx = scene.x - W.start_x, dy = scene.y - W.start_y, c = cos(W.start_heading), s = sin(W.start_heading);
    switch (which) {
    case ROB_TRUE_X: return dx * c + dy * s;
    case ROB_TRUE_Y: return -dx * s + dy * c;
    case ROB_TRUE_HEADING: {
        double h = scene.heading - W.start_heading;
        while (h > M_PI) h -= 2 * M_PI;
        while (h < -M_PI) h += 2 * M_PI;
        return h / DEG;
    }
    case ROB_TRUE_TILT: return scene.tilt / DEG;
    }
    return 0;
}
