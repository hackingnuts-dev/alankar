# The robotics pillar: the milestones

Run each from Alankar's own folder, with its `.venv` activated. Built for Windows, each robot is simulated and
shown in 3D in real time (the 3D view needs `alankar install games`). Built for an ESP32, the same program drives a
real robot, wired as its file says (`alankar/robots/*.toml`, the `[esp32]` section).

| Program | What it does | In the simulator |
| --- | --- | --- |
| `stop_at_wall.alk` | 1. The rover drives forward and stops before a wall | Stops 8.8 cm from the wall, 1.32 m on |
| `follow_the_line.alk` | 2. It follows a black line round an oval track for 40 seconds | Never loses the line (0 times in 4,000) |
| `find_the_red_ball.alk` | 3. The camera rover turns until it sees the red ball, then drives up to it | Ends straight ahead of it, the ball 48% of the picture wide |
| `reach.alk` | 4. An arm moves its hand to a point you name: `alankar run examples/robots/reach.alk 15 10 5` | Within 2 millimetres of the point |
| `balance.alk` | A two-wheeled robot holds itself level, then drives a metre while balancing | Leans less than 2 degrees |

    alankar run examples/robots/stop_at_wall.alk
    alankar build for esp32 examples/robots/stop_at_wall.alk

## For a real robot

Each program compiles for an ESP32 as it is. Their sizes:

| Program | Program memory | RAM before it runs |
| --- | ---: | ---: |
| `stop_at_wall.alk` | 373 KB of 1,310 KB | 31 KB of 328 KB |
| `follow_the_line.alk` | 368 KB | 31 KB |
| `find_the_red_ball.alk` (an ESP32-CAM) | 425 KB | 41 KB, then about 110 KB more for the camera's pictures |
| `reach.alk` | 337 KB | 29 KB |

None of them has been run on a robot yet. The board's folder (for example `stop_at_wall_esp32`) holds four files
besides the sketch:
- `robot_core.c` and `robot_core.h`: the same core the simulator runs;
- `robot_esp32.cpp`: the motors, encoders, MPU-6050 gyroscope, HC-SR04 distance sensor, line sensors, camera and
  servos;
- `robot_wiring.h`: the pins, from the robot's file.

Check the wiring against the robot's file before switching it on.

The core does the maths for each program:
- where the robot is: a Kalman filter that combines the wheels with the gyroscope;
- smooth motion: speed ramps for driving, minimum-jerk paths for the arm;
- the arm's joint angles for a point (inverse kinematics);
- balancing: an LQR controller, worked out from the robot's sizes;
- following the line;
- finding a colour in the camera's picture.

Why the simulator is Alankar's own rather than MuJoCo: [docs/robotics-simulator.md](../../docs/robotics-simulator.md).
