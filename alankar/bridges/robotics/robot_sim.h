/* The robotics pillar's simulator (robot_sim.c): what the 3D view (robot_view.c) draws. */

#ifndef ROBOT_SIM_H
#define ROBOT_SIM_H

#include <stdint.h>

#define SIM_WALLS 64
#define SIM_LINES 16
#define SIM_POINTS 4096
#define SIM_BALLS 32

typedef struct { double x1, y1, x2, y2, height; } SimWall;
typedef struct { int first, count, closed; double width; } SimLine;
typedef struct { double x, y, diameter; uint8_t r, g, b; } SimBall;

typedef struct {
    int kind;                                   /* ROB_WHEELED, ROB_ARM, ROB_BALANCING */
    double x, y, heading, tilt;                 /* metres, radians (the robot's true place) */
    double joints[3];                           /* the arm's, radians */
    double wheel_radius, wheel_apart, length, width, height;
    double arm[3];                              /* base height, upper arm, forearm */
    int fallen;
    int walls, lines, balls;
    SimWall wall[SIM_WALLS];
    SimLine line[SIM_LINES];
    double point[SIM_POINTS][2];
    SimBall ball[SIM_BALLS];
    double time, seconds;                       /* simulated time; how long the world lasts */
    const uint8_t *camera;                      /* the camera's last picture (or NULL) */
    int camera_width, camera_height;
    char robot[64], world[64];
} SimScene;

const SimScene *rob_sim_scene(void);
/* the 3D view's: called as simulated time passes (about 60 times a simulated second), and once at the end */
extern void (*rob_sim_view)(int at_the_end);

#endif
