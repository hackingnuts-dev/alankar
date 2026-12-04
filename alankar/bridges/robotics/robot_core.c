/* The robotics pillar's core (see robot_core.h): the robot's state, and the maths done for the programmer.

     where the robot is      a Kalman filter combines the gyroscope and the wheels' encoders into one heading
                             (and the gyroscope's slowly changing error); the wheels then give how far it went
     how far it leans        a Kalman filter combines the gyroscope (smooth, but drifts) and the accelerometer
                             (doesn't drift, but shakes)
     balancing               LQR: the gains that keep a two-wheeled robot upright, worked out from its own
                             measurements (masses, sizes, motor strength) when the program starts
     driving                 a trapezoid of speed (speeding up, steady, slowing down) with the wheels and the
                             heading kept to it, so 'move forward 2 metres' ends 2 metres on and straight
     the arm                 inverse kinematics (the joint angles that put the hand at a point), then a
                             minimum-jerk path to them (smooth: no sudden start or stop)
     the line                where it is under the sensors (their middle, weighted by how dark each sees)
     the camera              the biggest patch of the colour asked for, where it is and how wide it looks */

#include "robot_core.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define DEG (M_PI / 180.0)
#define GRAVITY 9.80665

int rob_failed;
char rob_message[400];

static void problem(const char *format, ...);

/* --- the robot's description: key=value;key=value ------------------------------------------------------------ */

static char described[4096];

double rob_setting(const char *key, double otherwise) {
    size_t n = strlen(key);
    for (const char *at = described; *at;) {
        if (strncmp(at, key, n) == 0 && at[n] == '=') return atof(at + n + 1);
        const char *next = strchr(at, ';');
        if (!next) break;
        at = next + 1;
    }
    return otherwise;
}

static struct {
    int kind;
    double wheel_radius, wheel_apart, top_speed, line_speed, line_apart, encoder_steps;
    int line_count, distance, camera;
    double camera_view, distance_range;
    double arm[3], lo[3], hi[3], joint_speed;      /* arm: base height, upper arm, forearm (metres) */
    double body_mass, wheel_mass, com_height, body_height, stall_torque, free_speed;
} R;

/* --- the state --------------------------------------------------------------------------------------------- */

enum { M_NONE, M_WAIT, M_MOVE, M_TURN, M_ARM, M_FOLLOW };

static struct {
    double power[2];                 /* what each motor is told (from -1 to 1) */
    double wheel[2];                 /* the encoders' last readings */
    double heading, unwrapped, bias, wheels_error, P[3][3];  /* the heading's Kalman filter (radians) */
    double wheels_heading;           /* the heading the wheels alone give */
    double x, y, speed, travelled;   /* metres; travelled: along the way, from both wheels */
    double tilt, tilt_bias, T[2][2]; /* the lean's Kalman filter */
    double distance;                 /* metres ahead (the sensor's range if nothing) */
    double line;                     /* -1 to 1 */
    int line_seen, last_side;
    double line_before;
    int found;
    double direction, size;          /* degrees, percent */
    double joint_target[3];          /* where the arm's joints are being sent (radians) */
    int balancing;
    double gains[4];
    double x_ref, v_ref, turn_ref;   /* balancing: where (and how fast) to be, and turning */
    int64_t missed, deadlines;
    double slowest, every_next, every_wall, every_period;
    int watching[64];
    int started;
} S;

static struct {
    int kind;
    double started, duration, end;
    double distance, top, accel, from_s, from_heading, target;   /* driving and turning */
    double from[3], to[3];                                    /* the arm */
    double progress_time, progress_at;
} M;

static void problem(const char *format, ...) {
    va_list ap;
    va_start(ap, format);
    vsnprintf(rob_message, sizeof rob_message, format, ap);
    va_end(ap);
    rob_failed = 1;
}

static double clamp(double x, double lo, double hi) { return x < lo ? lo : x > hi ? hi : x; }
static double wrap(double a) {
    while (a > M_PI) a -= 2 * M_PI;
    while (a < -M_PI) a += 2 * M_PI;
    return a;
}

/* --- maths that doesn't need the robot ---------------------------------------------------------------------- */

double rob_minimum_jerk(double from, double to, double f) {
    f = clamp(f, 0, 1);
    return from + (to - from) * (f * f * f * (10 - 15 * f + 6 * f * f));
}

/* a trapezoid of speed over a distance: where (s) and how fast (v) at time t, and how long it all takes */
static double trapezoid(double distance, double top, double accel, double t, double *s, double *v) {
    double d = fabs(distance), sign = distance < 0 ? -1 : 1, ramp = top / accel, total;
    if (d < top * ramp) {  /* (never reaches its top speed) */
        ramp = sqrt(d / accel);
        top = accel * ramp;
        total = 2 * ramp;
    } else {
        total = 2 * ramp + (d - top * ramp) / top;
    }
    double at, speed;
    if (t <= 0) at = 0, speed = 0;
    else if (t < ramp) at = 0.5 * accel * t * t, speed = accel * t;
    else if (t < total - ramp) at = 0.5 * accel * ramp * ramp + top * (t - ramp), speed = top;
    else if (t < total) {
        double left = total - t;
        at = d - 0.5 * accel * left * left;
        speed = accel * left;
    } else at = d, speed = 0;
    if (s) *s = sign * at;
    if (v) *v = sign * speed;
    return total;
}

void rob_arm_hand(const double a[3], double hand[3]) {
    double reach = R.arm[1] * cos(a[1]) + R.arm[2] * cos(a[1] + a[2]);
    hand[0] = reach * cos(a[0]);
    hand[1] = reach * sin(a[0]);
    hand[2] = R.arm[0] + R.arm[1] * sin(a[1]) + R.arm[2] * sin(a[1] + a[2]);
}

static int within_limits(const double a[3]) {
    for (int j = 0; j < 3; j++)
        if (a[j] < R.lo[j] - 1e-9 || a[j] > R.hi[j] + 1e-9) return 0;
    return 1;
}

/* inverse kinematics: the joint angles (base, shoulder, elbow) that put the hand at x, y, z. The elbow is above
   the line from shoulder to hand where the joints allow, and below it otherwise. 0: no angles reach it. */
int rob_arm_angles(double x, double y, double z, double a[3]) {
    double reach = sqrt(x * x + y * y), up = z - R.arm[0], l1 = R.arm[1], l2 = R.arm[2];
    double base = reach > 1e-9 ? atan2(y, x) : hw_servo_angle(0);
    double c = (reach * reach + up * up - l1 * l1 - l2 * l2) / (2 * l1 * l2);
    if (c > 1 + 1e-12 || c < -1 - 1e-12) return 0;
    c = clamp(c, -1, 1);
    for (int way = 0; way < 4; way++) {
        double elbow = (way & 1 ? 1 : -1) * acos(c);
        double r = reach, b = base;
        if (way & 2) {  /* reaching back over its own top: the base turned round */
            r = -reach;
            b = wrap(base + M_PI);
        }
        double shoulder = atan2(up, r) - atan2(l2 * sin(elbow), l1 + l2 * cos(elbow));
        double tried[3] = {b, wrap(shoulder), elbow};
        if (within_limits(tried)) {
            memcpy(a, tried, sizeof tried);
            return 1;
        }
    }
    return -1;  /* (in reach, but not with the joints' limits) */
}

/* --- the camera: the biggest patch of a colour --------------------------------------------------------------- */

static void hsv(int r, int g, int b, double *h, double *s, double *v) {
    int hi = r > g ? (r > b ? r : b) : (g > b ? g : b), lo = r < g ? (r < b ? r : b) : (g < b ? g : b);
    double range = hi - lo;
    *v = hi / 255.0;
    *s = hi ? range / hi : 0;
    if (range <= 0) *h = 0;
    else if (hi == r) *h = fmod(60 * (g - b) / range + 360, 360);
    else if (hi == g) *h = 60 * (b - r) / range + 120;
    else *h = 60 * (r - g) / range + 240;
}

#define MOST_PIXELS (160 * 120)
#define MOST_PATCHES 2048
/* (on the heap, and only for a robot with a camera: a board has little room for fixed arrays) */
typedef struct { int32_t count, least, most, across; } Patch;
static uint16_t *patch_of, *joined;
static Patch *patch;

static int camera_memory(void) {
    if (!patch_of) patch_of = (uint16_t *)malloc(MOST_PIXELS * sizeof *patch_of);
    if (!joined) joined = (uint16_t *)malloc(MOST_PATCHES * sizeof *joined);
    if (!patch) patch = (Patch *)malloc(MOST_PATCHES * sizeof *patch);
    return patch_of && joined && patch;
}

static uint16_t root(uint16_t p) {
    while (joined[p] != p) p = joined[p] = joined[joined[p]];
    return p;
}

int rob_find_colour(const uint8_t *rgb, int w, int h, int64_t colour, double view, double *direction,
                    double *size) {
    double want_h, want_s, want_v;
    hsv((int)(colour >> 16) & 255, (int)(colour >> 8) & 255, (int)colour & 255, &want_h, &want_s, &want_v);
    if (w * h > MOST_PIXELS || w <= 0 || h <= 0 || !camera_memory()) return 0;
    uint16_t patches = 1;
    joined[0] = 0;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            const uint8_t *p = rgb + 3 * (y * w + x);
            double ph, ps, pv;
            hsv(p[0], p[1], p[2], &ph, &ps, &pv);
            double apart = fabs(ph - want_h);
            if (apart > 180) apart = 360 - apart;
            uint16_t here = 0;
            if (ps >= 0.4 && pv >= 0.12 && apart <= 18) {
                uint16_t left = x ? patch_of[y * w + x - 1] : 0, above = y ? patch_of[(y - 1) * w + x] : 0;
                if (left && above) {
                    uint16_t a = root(left), b = root(above);
                    here = a < b ? a : b;
                    joined[a] = joined[b] = here;
                } else if (left || above) {
                    here = root(left ? left : above);
                } else if (patches < MOST_PATCHES) {
                    here = patches;
                    joined[patches] = patches;
                    patches++;
                }
            }
            patch_of[y * w + x] = here;
        }
    for (int i = 0; i < patches; i++) patch[i].count = 0, patch[i].least = w, patch[i].most = -1, patch[i].across = 0;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            uint16_t p = patch_of[y * w + x];
            if (!p) continue;
            Patch *q = &patch[root(p)];
            q->count++;
            q->across += x;
            if (x < q->least) q->least = x;
            if (x > q->most) q->most = x;
        }
    int best = 0;
    for (int i = 1; i < patches; i++)
        if (patch[i].count > patch[best].count) best = i;
    if (!best || patch[best].count < 4) return 0;
    double middle = (double)patch[best].across / patch[best].count + 0.5;
    *direction = atan((middle - w / 2.0) / (w / 2.0) * tan(view * DEG / 2)) / DEG;
    *size = 100.0 * (patch[best].most - patch[best].least + 1) / w;
    return 1;
}

/* --- balancing: the robot's own motion, and the gains that hold it up ---------------------------------------- */

/* how a two-wheeled robot moves: s = (x, speed, lean, lean speed), u = motor power (both wheels), into
   (acceleration, lean acceleration); also used by the simulator, with the robot's true measurements */
void rob_balancer_motion(const double s[4], double u, double out[2]) {
    double M = R.body_mass, m = R.wheel_mass, r = R.wheel_radius, l = R.com_height;
    double Ib = M * R.body_height * R.body_height / 12, Iw = m * r * r / 2;
    double c = cos(s[2]), sn = sin(s[2]);
    double torque = R.stall_torque * clamp(u, -1, 1) - R.stall_torque / R.free_speed * (s[1] / r - s[3]);
    double a11 = M + m + Iw / (r * r), a12 = M * l * c, a22 = Ib + M * l * l;
    double b1 = torque / r + M * l * sn * s[3] * s[3], b2 = M * GRAVITY * l * sn - torque;
    double det = a11 * a22 - a12 * a12;
    out[0] = (b1 * a22 - a12 * b2) / det;
    out[1] = (a11 * b2 - a12 * b1) / det;
}

static void multiply(int n, int m, int p, const double *a, const double *b, double *out) {
    for (int i = 0; i < n; i++)
        for (int j = 0; j < p; j++) {
            double sum = 0;
            for (int k = 0; k < m; k++) sum += a[i * m + k] * b[k * p + j];
            out[i * p + j] = sum;
        }
}

int rob_balance_gains(double K[4]) {
    /* linearised about upright and still, by small changes to rob_balancer_motion */
    double A[16] = {0}, B[4] = {0}, s0[4] = {0}, base[2], moved[2], e = 1e-6;
    rob_balancer_motion(s0, 0, base);
    A[0 * 4 + 1] = 1;
    A[2 * 4 + 3] = 1;
    for (int j = 0; j < 4; j++) {
        double s[4] = {0};
        s[j] = e;
        rob_balancer_motion(s, 0, moved);
        A[1 * 4 + j] = (moved[0] - base[0]) / e;
        A[3 * 4 + j] = (moved[1] - base[1]) / e;
    }
    rob_balancer_motion(s0, e, moved);
    B[1] = (moved[0] - base[0]) / e;
    B[3] = (moved[1] - base[1]) / e;
    /* to steps of ROB_TICK: Ad = e^(A dt), Bd = (the integral of e^(A t) over the tick) B */
    double Ad[16], sum[16], term[16], next[16], dt = ROB_TICK;
    for (int i = 0; i < 16; i++) Ad[i] = term[i] = (i % 5 == 0), sum[i] = (i % 5 == 0) * dt;
    double integral_term[16];
    memcpy(integral_term, sum, sizeof sum);
    for (int k = 1; k < 14; k++) {
        multiply(4, 4, 4, term, A, next);
        for (int i = 0; i < 16; i++) term[i] = next[i] * dt / k, Ad[i] += term[i];
        multiply(4, 4, 4, integral_term, A, next);
        for (int i = 0; i < 16; i++) integral_term[i] = next[i] * dt / (k + 1), sum[i] += integral_term[i];
    }
    double Bd[4];
    multiply(4, 4, 1, sum, B, Bd);
    /* the discrete Riccati equation, by repeating it until it settles */
    double Q[16] = {0}, Rw = 4.0;
    Q[0] = 1 / (0.3 * 0.3);      /* metres from where it should be */
    Q[5] = 1 / (0.6 * 0.6);      /* metres a second */
    Q[10] = 1 / (0.05 * 0.05);   /* radians of lean (3 degrees) */
    Q[15] = 1 / (0.5 * 0.5);     /* radians a second */
    double P[16], AtP[16], AtPA[16], PB[4], AtPB[4], BtPB, At[16];
    memcpy(P, Q, sizeof Q);
    for (int i = 0; i < 4; i++)
        for (int j = 0; j < 4; j++) At[i * 4 + j] = Ad[j * 4 + i];
    for (int round = 0; round < 20000; round++) {
        multiply(4, 4, 4, At, P, AtP);
        multiply(4, 4, 4, AtP, Ad, AtPA);
        multiply(4, 4, 1, P, Bd, PB);
        multiply(4, 4, 1, AtP, Bd, AtPB);
        BtPB = 0;
        for (int i = 0; i < 4; i++) BtPB += Bd[i] * PB[i];
        double change = 0, size = 0, scale = 1 / (Rw + BtPB);
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++) {
                double was = P[i * 4 + j];
                P[i * 4 + j] = Q[i * 4 + j] + AtPA[i * 4 + j] - AtPB[i] * AtPB[j] * scale;
                change += fabs(P[i * 4 + j] - was);
                size += fabs(P[i * 4 + j]);
            }
        for (int i = 0; i < 4; i++)  /* (kept symmetric, as it is: rounding would otherwise grow) */
            for (int j = 0; j < i; j++) P[i * 4 + j] = P[j * 4 + i] = (P[i * 4 + j] + P[j * 4 + i]) / 2;
        if (!(size < 1e30)) return 0;
        if (change <= 1e-12 * size) {
            multiply(4, 4, 1, P, Bd, PB);
            double PBd[4];
            for (int i = 0; i < 4; i++) {
                PBd[i] = 0;
                for (int k = 0; k < 4; k++) PBd[i] += Bd[k] * P[k * 4 + i];
            }
            BtPB = 0;
            for (int i = 0; i < 4; i++) BtPB += Bd[i] * PB[i];
            for (int j = 0; j < 4; j++) {
                double k = 0;
                for (int i = 0; i < 4; i++) k += PBd[i] * Ad[i * 4 + j];
                K[j] = k / (Rw + BtPB);
            }
            return 1;
        }
    }
    return 0;
}

/* --- the program's side ------------------------------------------------------------------------------------- */

void rob_use(const char *description) {
    snprintf(described, sizeof described, "%s", description);
    R.kind = (int)rob_setting("kind", ROB_WHEELED);
    R.wheel_radius = rob_setting("wheels_diameter", 0.066) / 2;
    R.wheel_apart = rob_setting("wheels_apart", 0.16);
    R.top_speed = rob_setting("wheels_top_speed", 0.5);
    R.encoder_steps = rob_setting("wheels_encoder_steps", 360);
    R.line_count = (int)rob_setting("line_sensors_count", 0);
    R.line_apart = rob_setting("line_sensors_apart", 0.02);
    R.line_speed = rob_setting("line_sensors_speed", 40);
    R.distance = (int)rob_setting("distance_sensor_range", 0) > 0;
    R.distance_range = rob_setting("distance_sensor_range", 4);
    R.camera = rob_setting("camera_width", 0) > 0;
    if (R.camera && !camera_memory()) problem("There isn't enough memory for the camera's pictures.");
    R.camera_view = rob_setting("camera_view", 60);
    R.arm[0] = rob_setting("arm_base_height", 0.1);
    R.arm[1] = rob_setting("arm_upper", 0.15);
    R.arm[2] = rob_setting("arm_fore", 0.15);
    R.joint_speed = rob_setting("arm_speed", 120) * DEG;
    const char *joints[3] = {"base", "shoulder", "elbow"};
    double lo[3] = {-90, 0, -150}, hi[3] = {90, 180, 150};
    for (int j = 0; j < 3; j++) {
        char key[40];
        snprintf(key, sizeof key, "arm_%s_least", joints[j]);
        R.lo[j] = rob_setting(key, lo[j]) * DEG;
        snprintf(key, sizeof key, "arm_%s_most", joints[j]);
        R.hi[j] = rob_setting(key, hi[j]) * DEG;
    }
    R.body_mass = rob_setting("balance_body_mass", 1.0);
    R.wheel_mass = rob_setting("balance_wheel_mass", 0.1);
    R.com_height = rob_setting("balance_centre_height", 0.15);
    R.body_height = rob_setting("balance_body_height", 0.3);
    R.stall_torque = rob_setting("balance_stall_torque", 0.8);
    R.free_speed = rob_setting("balance_free_speed", 25);
    if (R.kind == ROB_BALANCING) R.wheel_radius = rob_setting("wheels_diameter", 0.08) / 2;

    memset(&S, 0, sizeof S);
    memset(&M, 0, sizeof M);
    S.distance = R.distance_range;
    hw_start(description);
    /* the gyroscope's own error, measured while the robot keeps still for half a second */
    double bias = 0, tilt_bias = 0;
    int n = 0;
    if (R.kind != ROB_ARM) {
        for (double t = ROB_TICK; t <= 0.5 + 1e-9; t += ROB_TICK, n++) {
            hw_advance_to(t);
            bias += hw_gyro(2);
            tilt_bias += hw_gyro(1);
        }
    }
    S.bias = n ? bias / n : 0;
    S.tilt_bias = n ? tilt_bias / n : 0;
    S.P[1][1] = 1e-6;  /* (the gyroscope's error, just measured) */
    S.T[0][0] = S.T[1][1] = 0.01;
    S.wheel[0] = hw_wheel(0);
    S.wheel[1] = hw_wheel(1);
    if (R.kind == ROB_BALANCING) {
        double ax = hw_accel(0), az = hw_accel(2);
        S.tilt = atan2(-ax, az);
    }
    for (int j = 0; j < 3; j++) S.joint_target[j] = hw_servo_angle(j);
    if (R.kind == ROB_BALANCING && !rob_balance_gains(S.gains))
        problem("The balancing robot's measurements don't allow it to balance: no controller holds it up.");
    S.started = 1;
    hw_started();
}

/* the heading's Kalman filter. Its state: the heading; the gyroscope's error (it changes slowly with time); and how
   far the wheels' own heading has drifted from the true one (it grows as they roll: no two wheels are quite the
   same size, and they slip). The gyroscope's reading, less its error, turns the heading on; the wheels' heading
   then measures heading plus their drift. While the wheels are still, their heading can't drift, so the
   gyroscope's error is measured again: that is why the two together beat either alone. */
static void heading_filter(double dt, double gyro, double wheels_turned, double rolled) {
    double (*P)[3] = S.P;
    S.unwrapped += (gyro - S.bias) * dt;
    S.wheels_heading += wheels_turned;
    /* predict: F = [[1, -dt, 0], [0, 1, 0], [0, 0, 1]] */
    double Pn[3][3];
    Pn[0][0] = P[0][0] - dt * (P[1][0] + P[0][1]) + dt * dt * P[1][1];
    Pn[0][1] = P[0][1] - dt * P[1][1];
    Pn[0][2] = P[0][2] - dt * P[1][2];
    Pn[1][0] = Pn[0][1];
    Pn[2][0] = Pn[0][2];
    Pn[1][1] = P[1][1];
    Pn[1][2] = Pn[2][1] = P[1][2];
    Pn[2][2] = P[2][2];
    Pn[0][0] += 9e-6 * dt * dt;        /* the gyroscope's noise */
    Pn[1][1] += 2.5e-7 * dt;           /* its error wanders */
    Pn[2][2] += 4e-4 * rolled;         /* the wheels' drift grows as they roll (2 centiradians a metre) */
    memcpy(P, Pn, sizeof Pn);
    /* measure: the wheels' heading = heading + their drift (H = [1, 0, 1]); they count in steps */
    double innovation = S.wheels_heading - (S.unwrapped + S.wheels_error);
    double step = 2 * M_PI * R.wheel_radius / R.encoder_steps / R.wheel_apart;
    double s = P[0][0] + P[0][2] + P[2][0] + P[2][2] + step * step / 3;
    double PH[3] = {P[0][0] + P[0][2], P[1][0] + P[1][2], P[2][0] + P[2][2]};
    double K[3] = {PH[0] / s, PH[1] / s, PH[2] / s};
    S.unwrapped += K[0] * innovation;
    S.bias += K[1] * innovation;
    S.wheels_error += K[2] * innovation;
    double HP[3] = {P[0][0] + P[2][0], P[0][1] + P[2][1], P[0][2] + P[2][2]};
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) P[i][j] -= K[i] * HP[j];
    S.heading = wrap(S.unwrapped);
}

/* the lean's Kalman filter: state (lean, gyro error); measured: the accelerometer's lean */
static void tilt_filter(double dt, double gyro, double accel_tilt) {
    double (*P)[2] = S.T;
    S.tilt += (gyro - S.tilt_bias) * dt;
    P[0][0] += dt * (dt * P[1][1] - P[0][1] - P[1][0] + 0.001);
    P[0][1] -= dt * P[1][1];
    P[1][0] -= dt * P[1][1];
    P[1][1] += 0.003 * dt;
    double s = P[0][0] + 0.03, k0 = P[0][0] / s, k1 = P[1][0] / s, innovation = accel_tilt - S.tilt;
    S.tilt += k0 * innovation;
    S.tilt_bias += k1 * innovation;
    double p00 = P[0][0], p01 = P[0][1];
    P[0][0] -= k0 * p00;
    P[0][1] -= k0 * p01;
    P[1][0] -= k1 * p00;
    P[1][1] -= k1 * p01;
}

static void line_reading(void) {
    double sum = 0, weighted = 0, darkest = 0;
    for (int i = 0; i < R.line_count; i++) {
        double d = clamp(hw_line(i), 0, 1), place = R.line_count > 1 ? 2.0 * i / (R.line_count - 1) - 1 : 0;
        sum += d;
        weighted += d * place;
        if (d > darkest) darkest = d;
    }
    S.line_seen = darkest >= 0.3;
    if (S.line_seen) {
        S.line = weighted / sum;
        S.last_side = S.line < -0.05 ? -1 : S.line > 0.05 ? 1 : S.last_side;
    }
}

static void set_wheels(double left, double right) {  /* metres a second -> motor power */
    S.power[0] = clamp(left / R.top_speed, -1, 1);
    S.power[1] = clamp(right / R.top_speed, -1, 1);
}

static void follow_step(double dt) {
    double base = R.line_speed / 100 * R.top_speed;
    if (!S.line_seen) {  /* lost: turn back towards where it was last seen */
        double spin = 0.3 * R.top_speed * (S.last_side ? S.last_side : 1);
        set_wheels(spin, -spin);
        return;
    }
    double change = dt > 0 ? (S.line - S.line_before) / dt : 0;
    S.line_before = S.line;
    double turn = (1.6 * S.line + 0.08 * change) * base;  /* (the line to the right: turn right) */
    set_wheels(base * (1 - 0.6 * fabs(S.line)) + turn, base * (1 - 0.6 * fabs(S.line)) - turn);
}

static void motion_done(void) {
    if (M.kind == M_MOVE || M.kind == M_TURN || M.kind == M_FOLLOW) {
        if (S.balancing) S.v_ref = S.turn_ref = 0;
        else S.power[0] = S.power[1] = 0;
    }
    M.kind = M_NONE;
}

static void stuck_check(double now, double progress) {
    if (fabs(progress - M.progress_at) > 0.002) {
        M.progress_at = progress;
        M.progress_time = now;
    } else if (now - M.progress_time > 1.0) {
        double gone = fabs(progress), all = fabs(M.kind == M_TURN ? M.target : M.distance);
        if (M.kind == M_TURN)
            problem("The robot is stuck: it turned %.0f of %.0f degrees, and then couldn't turn any further.",
                    gone / DEG, all / DEG);
        else
            problem("The robot is stuck: it went %.2f of %.2f metres, and then couldn't go any further.", gone, all);
        motion_done();
    }
}

static void update(double dt) {
    double now = hw_now();
    /* where it is */
    if (R.kind != ROB_ARM) {
        double left = hw_wheel(0), right = hw_wheel(1), dl = left - S.wheel[0], dr = right - S.wheel[1];
        S.wheel[0] = left;
        S.wheel[1] = right;
        if (R.kind == ROB_BALANCING) {
            double ax = hw_accel(0), az = hw_accel(2);
            double before = S.tilt;
            tilt_filter(dt, hw_gyro(1), atan2(-ax, az));
            dl += R.wheel_radius * (S.tilt - before);  /* (the encoders count the wheels against the body) */
            dr += R.wheel_radius * (S.tilt - before);
        }
        heading_filter(dt, hw_gyro(2), (dr - dl) / R.wheel_apart, fabs(dl) + fabs(dr));
        double along = (dl + dr) / 2;
        S.x += along * cos(S.heading);
        S.y += along * sin(S.heading);
        S.travelled += along;
        S.speed = 0.7 * S.speed + 0.3 * along / dt;
        if (R.distance) {
            double d = hw_distance();
            S.distance = d < 0 || d > R.distance_range ? R.distance_range : d;
        }
        if (R.line_count) line_reading();
    }
    /* what it is doing */
    double t = now - M.started;
    switch (M.kind) {
    case M_WAIT:
        if (now >= M.end - 1e-9) M.kind = M_NONE;
        break;
    case M_MOVE: {
        double s, v, gone = (S.balancing ? (S.wheel[0] + S.wheel[1]) / 2 + R.wheel_radius * S.tilt : S.travelled)
                            - M.from_s;
        trapezoid(M.distance, M.top, M.accel, t, &s, &v);
        if (S.balancing) {
            S.x_ref = M.from_s + s;
            S.v_ref = v;
            S.turn_ref = 2.0 * wrap(M.from_heading - S.heading);
        } else {
            double forward = v + 3.0 * (s - gone), turn = 3.0 * wrap(M.from_heading - S.heading);
            set_wheels(forward - turn * R.wheel_apart / 2, forward + turn * R.wheel_apart / 2);
        }
        if (t >= M.duration && fabs(M.distance - gone) < 0.005) motion_done();
        else if (t > M.duration) stuck_check(now, gone);
        break;
    }
    case M_TURN: {
        double s, v, gone = wrap(S.heading - M.from_heading);
        if (fabs(M.target) > M_PI) gone = S.heading - M.from_heading;  /* (more than half a turn) */
        trapezoid(M.target, M.top, M.accel, t, &s, &v);
        double turn = v + 4.0 * wrap(s - gone);
        if (S.balancing) S.turn_ref = turn;
        else set_wheels(-turn * R.wheel_apart / 2, turn * R.wheel_apart / 2);
        if (t >= M.duration && fabs(wrap(M.target - gone)) < 0.3 * DEG) motion_done();
        else if (t > M.duration) stuck_check(now, gone);
        break;
    }
    case M_FOLLOW:
        follow_step(dt);
        if (now >= M.end - 1e-9) motion_done();
        break;
    case M_ARM: {
        double f = M.duration > 0 ? t / M.duration : 1;
        int there = 1;
        for (int j = 0; j < 3; j++) {
            S.joint_target[j] = rob_minimum_jerk(M.from[j], M.to[j], f);
            if (fabs(hw_servo_angle(j) - M.to[j]) > 0.1 * DEG) there = 0;
        }
        if (f >= 1 && (there || t > M.duration + 1.0)) M.kind = M_NONE;
        break;
    }
    }
    /* balancing */
    if (S.balancing) {
        S.x_ref += S.v_ref * dt * (M.kind != M_MOVE);
        double wheel = (S.wheel[0] + S.wheel[1]) / 2 + R.wheel_radius * S.tilt;  /* (the wheels' place on the ground) */
        static double wheel_before, place_speed;
        place_speed = 0.6 * place_speed + 0.4 * (wheel - wheel_before) / dt;
        wheel_before = wheel;
        double state[4] = {wheel - S.x_ref, place_speed - S.v_ref, S.tilt, hw_gyro(1) - S.tilt_bias};
        double u = 0;
        for (int i = 0; i < 4; i++) u -= S.gains[i] * state[i];
        double turn = clamp(S.turn_ref * R.wheel_apart / 2 / R.top_speed, -0.3, 0.3);
        S.power[0] = clamp(u - turn, -1, 1);
        S.power[1] = clamp(u + turn, -1, 1);
    }
    if (R.kind != ROB_ARM) {
        hw_motor(0, S.power[0]);
        hw_motor(1, S.power[1]);
    } else {
        for (int j = 0; j < 3; j++) hw_servo(j, S.joint_target[j]);
    }
}

static void advance_to(double until) {
    while (hw_now() < until - 1e-9) {
        double now = hw_now(), step = until - now < ROB_TICK ? until - now : ROB_TICK;
        hw_advance_to(now + step);
        update(step);
    }
}

static int ready(const char *what) {
    if (!S.started) {
        problem("%s needs a robot: start the program with 'use the robot \"rover\"' (or another robot).", what);
        return 0;
    }
    return 1;
}

void rob_motor(int64_t which, double percent) {
    if (!ready("A motor")) return;
    if (which < 1 || which > 2 || R.kind == ROB_ARM) {
        problem("This robot has no motor %c: its motors are A (the left wheel) and B (the right).",
                which >= 1 && which <= 26 ? (char)('A' + which - 1) : '?');
        return;
    }
    if (M.kind == M_MOVE || M.kind == M_TURN || M.kind == M_FOLLOW) M.kind = M_NONE;
    if (S.balancing) {
        S.v_ref = percent / 100 * R.top_speed;
        return;
    }
    S.power[which - 1] = clamp(percent / 100, -1, 1);
}

void rob_stop_motors(void) {
    if (!ready("Stopping the motors")) return;
    if (M.kind == M_MOVE || M.kind == M_TURN || M.kind == M_FOLLOW) M.kind = M_NONE;
    if (S.balancing) {
        S.v_ref = S.turn_ref = 0;
        S.x_ref = (S.wheel[0] + S.wheel[1]) / 2 + R.wheel_radius * S.tilt;
    } else {
        S.power[0] = S.power[1] = 0;
    }
    if (R.kind != ROB_ARM) {
        hw_motor(0, S.power[0]);
        hw_motor(1, S.power[1]);
    }
}

void rob_drive(double left, double right) {
    if (!ready("Driving")) return;
    if (M.kind == M_MOVE || M.kind == M_TURN || M.kind == M_FOLLOW) M.kind = M_NONE;
    if (S.balancing) {
        S.v_ref = (left + right) / 200 * R.top_speed;
        S.turn_ref = (right - left) / 100 * R.top_speed / R.wheel_apart;
        return;
    }
    S.power[0] = clamp(left / 100, -1, 1);
    S.power[1] = clamp(right / 100, -1, 1);
}

void rob_drive_towards(double percent) {
    if (!ready("Driving towards a ball")) return;
    if (!S.found) {  /* (nothing found: keep still rather than drive off) */
        rob_drive(0, 0);
        return;
    }
    double steer = clamp(S.direction / 30, -1, 1) * fabs(percent);  /* (to the right: the left wheel faster) */
    double forward = percent * (1 - 0.5 * fabs(clamp(S.direction / 30, -1, 1)));
    rob_drive(forward + steer * 0.5, forward - steer * 0.5);
}

void rob_follow_line(void) {
    if (!ready("Following the line")) return;
    if (!R.line_count) {
        problem("This robot has no line sensors, so it can't follow a line.");
        return;
    }
    static double before = -1;
    double now = hw_now(), dt = before < 0 || now - before > 0.5 ? ROB_TICK : now - before;
    before = now;
    follow_step(dt);
}

void rob_find(int64_t colour) {
    if (!ready("The camera")) return;
    const uint8_t *picture;
    int w, h;
    S.found = 0;
    if (!R.camera) {
        problem("This robot has no camera.");
        return;
    }
    if (!hw_camera(&picture, &w, &h)) {
        problem("The camera didn't give a picture.");
        return;
    }
    S.found = rob_find_colour(picture, w, h, colour, R.camera_view, &S.direction, &S.size);
    if (!S.found) S.direction = S.size = 0;
}

int rob_found(void) { return S.found; }
int rob_line_seen(void) { return S.line_seen; }

void rob_hold_level(void) {
    if (!ready("Holding the robot level")) return;
    if (R.kind != ROB_BALANCING) {
        problem("Only a balancing robot (on two wheels, one each side) can be held level; this one stands up on "
                "its own.");
        return;
    }
    S.balancing = 1;
    S.x_ref = (S.wheel[0] + S.wheel[1]) / 2 + R.wheel_radius * S.tilt;
    S.v_ref = S.turn_ref = 0;
}

double rob_value(int64_t which) {
    double hand[3], angles[3];
    switch (which) {
    case ROB_DISTANCE: return S.distance * 100;
    case ROB_X: return S.x;
    case ROB_Y: return S.y;
    case ROB_HEADING: return S.heading / DEG;
    case ROB_TILT: return S.tilt / DEG;
    case ROB_SPEED: return S.speed;
    case ROB_TRUE_X: case ROB_TRUE_Y: case ROB_TRUE_HEADING: case ROB_TRUE_TILT: return hw_truth((int)which);
    case ROB_DIRECTION: return S.direction;
    case ROB_SIZE: return S.size;
    case ROB_LINE: return S.line * 100;
    case ROB_HAND_X: case ROB_HAND_Y: case ROB_HAND_Z:
        for (int j = 0; j < 3; j++) angles[j] = hw_servo_angle(j);
        rob_arm_hand(angles, hand);
        return hand[which - ROB_HAND_X] * 100;
    case ROB_BASE: case ROB_SHOULDER: case ROB_ELBOW: return hw_servo_angle((int)(which - ROB_BASE)) / DEG;
    case ROB_MISSED: return (double)S.missed;
    case ROB_TIME: return hw_now();
    case ROB_LEFT_WHEEL: return S.wheel[0];
    case ROB_RIGHT_WHEEL: return S.wheel[1];
    }
    return 0;
}

void rob_start_wait(double seconds) {
    M.kind = M_WAIT;
    M.started = hw_now();
    M.end = M.started + (seconds > 0 ? seconds : 0);
}

void rob_start_move(double metres, double percent) {
    if (!ready("Moving")) return;
    if (R.kind == ROB_ARM) {
        problem("An arm can't move along the floor; 'move the hand to ...' moves its hand.");
        return;
    }
    percent = fabs(percent);
    if (percent <= 0) {
        problem("The robot can't move at 0 percent speed.");
        return;
    }
    M.kind = M_MOVE;
    M.started = M.progress_time = hw_now();
    M.distance = metres;
    M.top = clamp(percent / 100, 0.05, 1) * R.top_speed;
    M.accel = R.top_speed * (S.balancing ? 0.8 : 2.0);
    M.from_s = S.balancing ? (S.wheel[0] + S.wheel[1]) / 2 + R.wheel_radius * S.tilt : S.travelled;
    M.from_heading = S.heading;
    M.progress_at = 0;
    M.duration = trapezoid(metres, M.top, M.accel, 1e9, NULL, NULL);
}

void rob_start_turn(double degrees) {
    if (!ready("Turning")) return;
    if (R.kind == ROB_ARM) {
        problem("An arm can't turn on the floor; 'move the arm to 90 degrees' turns its base.");
        return;
    }
    M.kind = M_TURN;
    M.started = M.progress_time = hw_now();
    M.target = degrees * DEG;
    M.top = 0.4 * R.top_speed / (R.wheel_apart / 2);
    M.accel = 4 * M.top;
    M.from_heading = S.heading;
    M.progress_at = 0;
    M.duration = trapezoid(M.target, M.top, M.accel, 1e9, NULL, NULL);
}

static void start_arm(const double to[3]) {
    double longest = 0;
    for (int j = 0; j < 3; j++) {
        M.from[j] = hw_servo_angle(j);
        M.to[j] = to[j];
        double need = 1.875 * fabs(to[j] - M.from[j]) / R.joint_speed;  /* (minimum jerk peaks at 1.875 times) */
        if (need > longest) longest = need;
    }
    M.kind = M_ARM;
    M.started = hw_now();
    M.duration = longest < 0.2 ? 0.2 : longest;
}

static int an_arm(void) {
    if (!ready("Moving the arm")) return 0;
    if (R.kind != ROB_ARM) {
        problem("This robot has no arm.");
        return 0;
    }
    return 1;
}

void rob_start_joint(int64_t joint, double degrees) {
    if (!an_arm()) return;
    const char *names[3] = {"base", "shoulder", "elbow"};
    if (joint < 1 || joint > 3) {
        problem("The arm has three joints: its base, shoulder and elbow.");
        return;
    }
    int j = (int)joint - 1;
    double a = degrees * DEG;
    if (a < R.lo[j] - 1e-9 || a > R.hi[j] + 1e-9) {
        problem("The arm's %s turns from %.0f to %.0f degrees, so it can't go to %g degrees.", names[j],
                R.lo[j] / DEG, R.hi[j] / DEG, degrees);
        return;
    }
    double to[3];
    for (int k = 0; k < 3; k++) to[k] = S.joint_target[k];
    to[j] = a;
    start_arm(to);
}

void rob_start_hand(double x, double y, double z) {
    if (!an_arm()) return;
    double to[3];
    int found = rob_arm_angles(x / 100, y / 100, z / 100, to);
    if (found == 0) {
        double l1 = R.arm[1], l2 = R.arm[2];
        problem("The hand can't reach %g, %g, %g centimetres: it reaches from %.1f to %.1f centimetres from the "
                "shoulder, which is %.1f centimetres up.", x, y, z, fabs(l1 - l2) * 100, (l1 + l2) * 100,
                R.arm[0] * 100);
        return;
    }
    if (found < 0) {
        problem("The hand can't reach %g, %g, %g centimetres: it is near enough, but the joints can't turn that "
                "far.", x, y, z);
        return;
    }
    start_arm(to);
}

void rob_start_follow(double seconds) {
    if (!ready("Following the line")) return;
    if (!R.line_count) {
        problem("This robot has no line sensors, so it can't follow a line.");
        return;
    }
    M.kind = M_FOLLOW;
    M.started = hw_now();
    M.end = M.started + seconds;
}

int rob_still_going(void) {
    if (M.kind == M_NONE || rob_failed) return 0;
    if (M.kind == M_WAIT && hw_now() >= M.end - 1e-9) {
        M.kind = M_NONE;
        return 0;
    }
    double now = hw_now(), until = now + ROB_TICK;
    if (M.kind == M_WAIT && until > M.end) until = M.end;
    advance_to(until);
    return 1;
}

void rob_every(double ms) {
    double period = ms / 1000, wall = hw_wall_clock();
    if (period <= 0) {
        problem("A loop can't run every %g milliseconds.", ms);
        return;
    }
    if (S.every_period != period || S.deadlines == 0) {
        S.every_period = period;
        S.every_next = hw_now() + period;
    } else {
        double took = wall - S.every_wall;
        S.every_next += period;
        if (took > period || hw_now() > S.every_next + 1e-9) {
            S.missed++;
            if (took > S.slowest) S.slowest = took;
            if (hw_now() > S.every_next) S.every_next = hw_now();
        }
    }
    S.deadlines++;
    advance_to(S.every_next);
    S.every_wall = hw_wall_clock();
}

int rob_watch(int64_t id, int64_t closer, double cm) {
    if (id < 0 || id >= 64) return 0;
    /* true once when it becomes true; again only after it has clearly stopped being true (2 centimetres or 5% past
       the line, whichever is more), so a reading that wobbles around the line doesn't make it happen again */
    double d = S.distance * 100, margin = fmax(2, cm * 0.05);
    if (!S.watching[id]) {
        int now = closer ? d < cm : d > cm;
        S.watching[id] = now;
        return now;
    }
    if (closer ? d > cm + margin : d < cm - margin) S.watching[id] = 0;
    return 0;
}

void rob_finish(void) {
    if (S.missed) {
        char said[200];
        snprintf(said, sizeof said, "A loop that must run every %g milliseconds was late %lld of %lld times (the "
                 "slowest time round took %.1f milliseconds).", S.every_period * 1000, (long long)S.missed,
                 (long long)S.deadlines, S.slowest * 1000);
        hw_say(said);
    }
}

/* for the simulator and the view: what the core is doing */
double rob_core_power(int which) { return S.power[which]; }
int rob_core_balancing(void) { return S.balancing; }
