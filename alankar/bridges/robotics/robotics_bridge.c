/* The robotics pillar's bridge, for a program built for Windows: the core (robot_core.c) on the simulator
   (robot_sim.c), each of the core's functions as one bridge call:
       int alk_rob_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Numbers come as decimals (double bits) or whole numbers, text as char *; yes or no goes back as 0 or 1. A
   board's program calls the core's functions directly instead (robot_esp32.cpp is its hardware). */

#define _CRT_SECURE_NO_WARNINGS
#include "robot_core.c"
#include "robot_sim.c"

typedef void *(*Alloc)(int64_t);

static double D(int64_t b) {
    double d;
    memcpy(&d, &b, 8);
    return d;
}

static int64_t bits(double d) {
    int64_t b;
    memcpy(&b, &d, 8);
    return b;
}

static int done(char **problem, Alloc alloc) {
    if (!rob_failed) return 0;
    rob_failed = 0;
    size_t n = strlen(rob_message) + 1;
    *problem = (char *)alloc((int64_t)n);
    memcpy(*problem, rob_message, n);
    return 1;
}

#define EXPORT __declspec(dllexport) int
#define ARGS const int64_t *v, int64_t *answer, char **problem, Alloc alloc

EXPORT alk_rob_world(ARGS) { (void)answer; rob_sim_world((const char *)(intptr_t)v[0]); return done(problem, alloc); }
EXPORT alk_rob_use(ARGS) { (void)answer; rob_use((const char *)(intptr_t)v[0]); return done(problem, alloc); }
EXPORT alk_rob_motor(ARGS) { (void)answer; rob_motor(v[0], D(v[1])); return done(problem, alloc); }
EXPORT alk_rob_stop_motors(ARGS) { (void)v; (void)answer; rob_stop_motors(); return done(problem, alloc); }
EXPORT alk_rob_drive(ARGS) { (void)answer; rob_drive(D(v[0]), D(v[1])); return done(problem, alloc); }
EXPORT alk_rob_drive_towards(ARGS) { (void)answer; rob_drive_towards(D(v[0])); return done(problem, alloc); }
EXPORT alk_rob_follow_line(ARGS) { (void)v; (void)answer; rob_follow_line(); return done(problem, alloc); }
EXPORT alk_rob_find(ARGS) { (void)answer; rob_find(v[0]); return done(problem, alloc); }
EXPORT alk_rob_found(ARGS) { (void)v; *answer = rob_found(); return done(problem, alloc); }
EXPORT alk_rob_line_seen(ARGS) { (void)v; *answer = rob_line_seen(); return done(problem, alloc); }
EXPORT alk_rob_hold_level(ARGS) { (void)v; (void)answer; rob_hold_level(); return done(problem, alloc); }
EXPORT alk_rob_value(ARGS) { *answer = bits(rob_value(v[0])); return done(problem, alloc); }
EXPORT alk_rob_start_wait(ARGS) { (void)answer; rob_start_wait(D(v[0])); return done(problem, alloc); }
EXPORT alk_rob_start_move(ARGS) { (void)answer; rob_start_move(D(v[0]), D(v[1])); return done(problem, alloc); }
EXPORT alk_rob_start_turn(ARGS) { (void)answer; rob_start_turn(D(v[0])); return done(problem, alloc); }
EXPORT alk_rob_start_joint(ARGS) { (void)answer; rob_start_joint(v[0], D(v[1])); return done(problem, alloc); }
EXPORT alk_rob_start_hand(ARGS) {
    (void)answer;
    rob_start_hand(D(v[0]), D(v[1]), D(v[2]));
    return done(problem, alloc);
}
EXPORT alk_rob_start_follow(ARGS) { (void)answer; rob_start_follow(D(v[0])); return done(problem, alloc); }
EXPORT alk_rob_still_going(ARGS) { (void)v; *answer = rob_still_going(); return done(problem, alloc); }
EXPORT alk_rob_every(ARGS) { (void)answer; rob_every(D(v[0])); return done(problem, alloc); }
EXPORT alk_rob_watch(ARGS) { *answer = rob_watch(v[0], v[1], D(v[2])); return done(problem, alloc); }
