# Which simulator robot programs run in: MuJoCo, or our own

Robot programs built for Windows run in a simulator, because there is no robot hardware here. There were two
choices:
- **MuJoCo**, the physics engine DeepMind maintains;
- **a simple simulator of our own**, in C, drawn in 3D with raylib (the games pillar's library).

We picked **our own**. This is how they compare, and why.

| | MuJoCo | Our own (alankar/bridges/robotics/robot_sim.c) |
| --- | --- | --- |
| **Licence** | Apache-2.0 (since 2022) | Alankar's own; raylib is zlib |
| **Download** | about 22 MB (the Windows release zip), plus a model file (MJCF) per robot | nothing: about 500 lines of C, built once with the program's bridge |
| **Accuracy** | Full rigid-body dynamics: contacts, friction, joints with mass, motors with torque limits | What the robot program needs, modelled directly (below) |
| **Speed** | Very fast for small models (many thousands of steps a second) | 10 simulated seconds of line following in about 2.5 ms: about 4,000 times faster than real time, with 1 ms physics steps |
| **3D view** | Its own viewer (`simulate`), or render it ourselves | raylib, drawn by robot_view.c: the robot, its world and what its camera sees, in real time |
| **Camera** | Renders with OpenGL, so it needs a window or an offscreen context | Ray-cast in C, so it works with no window at all (tests, the speed test) |
| **Same every run** | Yes, if its settings are fixed | Yes: every world is seeded |

## What our simulator models

- **Wheels.** Each motor follows its power with a lag (0.08 seconds on the rover, set in its file). Each wheel turns about 0.1% more or less than
  it should, as a real wheel's size differs. The robot moves along exact arcs.
- **Sensors.** The encoders count in steps. The gyroscope drifts slowly, as a cheap one does, and is noisy. The
  distance sensor casts three rays across its cone. The line sensors read the floor under them, with noise.
- **The camera.** It sees by ray-casting the walls, balls and floor into a 160 by 120 picture, with shading.
- **A balancing robot.** It is an inverted pendulum on wheels, integrated with RK4. It falls over past 70 degrees,
  and is held on a stand until the program has measured its sensors.
- **An arm.** Its servos turn towards where they were sent, at a limited speed.

It doesn't model collisions. A robot that drives into a wall stops, and the core says it is stuck. Nor does it
model wheels slipping, or objects being pushed or picked up.

## Why our own

1. **The same core runs on the real robot.** The maths a program relies on lives in robot_core.c and talks to the
   robot only through a dozen hw_ functions:
   - where the robot is (a Kalman filter of wheels and gyroscope);
   - smooth motion;
   - the arm's joint angles;
   - balancing (LQR);
   - line following;
   - finding a colour.

   The simulator provides those functions on Windows, and robot_esp32.cpp provides them on a board. So
   `alankar run` and `alankar build for esp32` run the same code. With MuJoCo, the simulated robot and the real one
   would be driven by different code.
2. **Nothing to download or install.** Every robot program works on a fresh install, and the tests run anywhere
   Alankar does.
3. **Tests that check the answers.** Because the camera is ray-cast, the simulator runs with no window. Its "true"
   position lets the tests compare where the robot really is with where the core thinks it is. Seeding makes every
   run the same.
4. **The accuracy that matters here.** The milestones are driving and stopping before a wall, following a line,
   finding a ball and reaching a point. They depend on sensor noise, drift and motor lag, which are modelled, and
   not on contact physics. If Alankar later needs grasping, pushing or legged robots, MuJoCo is the right tool. It
   would then provide the same hw_ functions, and programs would not change.
