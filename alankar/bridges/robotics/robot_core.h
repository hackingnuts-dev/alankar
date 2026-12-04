/* The robotics pillar's core: what a robot program does, the same on every robot it runs on. It keeps the robot's
   state, works out the maths for the programmer (where the robot is, from its wheels and gyroscope together; the
   arm's joint angles for a point its hand should reach; smooth motion; balancing; following a line; finding a
   coloured ball in the camera's picture), and talks to the robot only through the hw_ functions below. Those come
   from the simulator (robot_sim.c, on Windows) or from a board (robot_esp32.cpp), so a program behaves the same
   in the simulator and on the robot itself.

   Inside, lengths are metres, angles radians and times seconds; the rob_ functions a program calls take and give
   what the program says: centimetres, degrees, percent. Plain C99, no memory allocated after rob_use, so it
   builds for a board as it is. */

#ifndef ROBOT_CORE_H
#define ROBOT_CORE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define ROB_TICK 0.01  /* seconds: how often the core reads the sensors and runs its controllers */

/* What a robot is (from its description file, alankar/robots/NAME.toml): */
enum { ROB_WHEELED = 1, ROB_ARM = 2, ROB_BALANCING = 3 };

/* The readings 'rob_value' gives (pillar.py's READINGS lists them in this order; a test checks they match). */
enum {
    ROB_DISTANCE,       /* the distance sensor: centimetres to the nearest thing ahead (its range if nothing) */
    ROB_X, ROB_Y,       /* where the robot thinks it is: metres from where it started, forward and to the left */
    ROB_HEADING,        /* which way it thinks it faces: degrees, turning left is positive */
    ROB_TILT,           /* how far it leans forward: degrees (a balancing robot) */
    ROB_SPEED,          /* metres a second, forward */
    ROB_TRUE_X, ROB_TRUE_Y, ROB_TRUE_HEADING, ROB_TRUE_TILT,  /* the simulator's own, to compare */
    ROB_DIRECTION,      /* the ball last found: degrees to the right of straight ahead */
    ROB_SIZE,           /* and how wide it looks: percent of the picture's width */
    ROB_LINE,           /* where the line is under the robot: -100 (far left) to 100 (far right) */
    ROB_HAND_X, ROB_HAND_Y, ROB_HAND_Z,  /* where the arm's hand is: centimetres forward, left and up */
    ROB_BASE, ROB_SHOULDER, ROB_ELBOW,   /* the arm's joints: degrees */
    ROB_MISSED,         /* how many times a loop that must run every so often was late */
    ROB_TIME,           /* seconds since the program started (simulated time, in the simulator) */
    ROB_LEFT_WHEEL, ROB_RIGHT_WHEEL,     /* metres each wheel has gone */
    ROB_READINGS
};

/* A failure: the rob_ function that couldn't do what it was asked sets rob_failed and the message; the caller
   reads them and clears rob_failed. */
extern int rob_failed;
extern char rob_message[400];

/* --- the program's side ------------------------------------------------------------------------------------- */
void rob_use(const char *description);            /* key=value;... (the robot's description file) */
void rob_motor(int64_t which, double percent);    /* motor 1 (A) or 2 (B): -100 to 100 */
void rob_stop_motors(void);                       /* every motor, and whatever the robot was doing */
void rob_drive(double left_percent, double right_percent);
void rob_drive_towards(double percent);           /* steer towards the ball last found */
void rob_follow_line(void);                       /* one step of following the line */
void rob_find(int64_t rgb);                       /* look for a ball of this colour (0xRRGGBB) in the camera */
int rob_found(void);
int rob_line_seen(void);
void rob_hold_level(void);                        /* a balancing robot: keep it upright from now on */
double rob_value(int64_t which);

/* Steps that take time: start one, then call rob_still_going until it gives 0. Each call lets one tick pass
   (ROB_TICK), so a program can check what it is watching for in between. */
void rob_start_wait(double seconds);
void rob_start_move(double metres, double percent);
void rob_start_turn(double degrees_left);
void rob_start_joint(int64_t joint, double degrees);  /* joint 1 base, 2 shoulder, 3 elbow */
void rob_start_hand(double x_cm, double y_cm, double z_cm);
void rob_start_follow(double seconds);
int rob_still_going(void);
void rob_every(double milliseconds);              /* 'this must run every 10 milliseconds' */
int rob_watch(int64_t id, int64_t closer, double cm);  /* 1 the first time it becomes true (until it isn't) */
void rob_finish(void);                            /* the program's end: says what it should (missed deadlines) */

/* --- the maths, for tests and the speed test ----------------------------------------------------------------- */
int rob_arm_angles(double x, double y, double z, double angles[3]);  /* metres -> radians; 0 if out of reach */
void rob_arm_hand(const double angles[3], double hand[3]);
int rob_find_colour(const uint8_t *rgb, int width, int height, int64_t colour, double view_degrees,
                    double *direction, double *size);
double rob_minimum_jerk(double from, double to, double fraction);
double rob_setting(const char *key, double otherwise);  /* from the robot's description */
void rob_balancer_motion(const double state[4], double power, double out[2]);
double rob_core_power(int which);
int rob_core_balancing(void);
int rob_balance_gains(double gains[4]);           /* the LQR gains for the balancing robot (1 if worked out) */

/* --- the robot's side: the simulator or a board -------------------------------------------------------------- */
void hw_start(const char *description);
void hw_started(void);                   /* the robot has measured itself and is ready: the simulator lets go of it */
double hw_now(void);                     /* seconds since the program started */
void hw_advance_to(double seconds);      /* let time pass until then (the simulator works out what happens) */
double hw_wall_clock(void);              /* seconds by the computer's own clock (for deadlines) */
void hw_motor(int which, double power);  /* 0 left (A), 1 right (B): -1 to 1 */
double hw_wheel(int which);              /* metres its rim has rolled, from its encoder */
double hw_gyro(int axis);                /* radians a second around x (0), y (1, leaning forward) and z (2, up) */
double hw_accel(int axis);               /* metres a second squared, along the robot's x, y and z */
double hw_distance(void);                /* metres to the nearest thing ahead, or -1 if nothing in range */
double hw_line(int which);               /* 0 (light floor) to 1 (the dark line), from left to right */
int hw_camera(const uint8_t **rgb, int *width, int *height);  /* a picture (rows of red, green, blue); 0: none */
void hw_servo(int joint, double radians);
double hw_servo_angle(int joint);        /* where it is (simulator) or was last sent (board) */
void hw_say(const char *text);           /* a line for the person running the program */
double hw_truth(int which);              /* the simulator's own ROB_TRUE_X, ... (a board: what the core thinks) */

#ifdef __cplusplus
}
#endif

#endif
