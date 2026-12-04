// The robotics speed test in C++: the same work as robotics.alk, on the same robot core and simulator
// (alankar/bridges/robotics: robotics_bridge.c, built with the same flags), called directly, as a C++ programmer
// using the core as a library would. The speed test writes robot.txt and world.txt first: the robot's and the
// world's descriptions, as the Alankar program has them built in.
//
//   camera  find the red ball in the camera's picture, 200 times
//   line    follow the line for 10 simulated seconds, 3 times
//   drive   a square of half-metre sides, twice, watching for something closer than 5 centimetres every tick
//
// It prints each kind's time for one, in milliseconds, then where the work left the robot.

#include <chrono>
#include <cstdio>
#include <fstream>
#include <functional>
#include <sstream>
#include <stdexcept>
#include <string>

extern "C" {
#include "robot_core.h"
void rob_sim_world(const char *text);
}

namespace {

std::string read_file(const char *name) {
    std::ifstream in(name, std::ios::binary);
    if (!in) throw std::runtime_error(std::string("can't read ") + name);
    std::stringstream all;
    all << in.rdbuf();
    return all.str();
}

void check() {
    if (rob_failed) {
        rob_failed = 0;
        throw std::runtime_error(rob_message);
    }
}

double milliseconds(const std::function<void()> &work) {
    auto start = std::chrono::steady_clock::now();
    work();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
}

class Rover {
  public:
    Rover(const std::string &robot, const std::string &world) {
        rob_sim_world(world.c_str());
        check();
        rob_use(robot.c_str());
        check();
    }

    // what the program watches for: checked every tick while a step takes time
    std::function<void()> watching;

    void find(int64_t colour) { rob_find(colour); check(); }
    bool found() const { return rob_found() != 0; }
    double reading(int which) const { return rob_value(which); }

    void follow_for(double seconds) { rob_start_follow(seconds); check(); until_done(); }
    void move(double metres) { rob_start_move(metres, 50); check(); until_done(); }
    void turn(double degrees) { rob_start_turn(degrees); check(); until_done(); }

  private:
    void until_done() {
        for (;;) {
            bool going = rob_still_going() != 0;
            check();
            if (!going) return;
            if (watching) watching();
        }
    }
};

}  // namespace

int main() {
    try {
        Rover rover(read_file("robot.txt"), read_file("world.txt"));
        const int64_t red = 0xE62937;  // (the colour "red", as Alankar has it)

        double camera = milliseconds([&] {
            for (int i = 0; i < 200; i++) rover.find(red);
        });
        std::printf("camera %.17g\n", camera / 200);
        bool found = rover.found();
        double direction = rover.reading(ROB_DIRECTION);

        double line = milliseconds([&] {
            for (int i = 0; i < 3; i++) rover.follow_for(10);
        });
        std::printf("line %.17g\n", line / 3);
        double lap_x = rover.reading(ROB_TRUE_X), lap_y = rover.reading(ROB_TRUE_Y);

        int bumps = 0;
        auto closer = [&] {
            if (rob_watch(0, 1, 5)) bumps++;
            check();
        };
        closer();  // (checked where it is written, too)
        rover.watching = closer;
        double drive = milliseconds([&] {
            for (int round = 0; round < 2; round++)
                for (int side = 0; side < 4; side++) {
                    rover.move(0.5);
                    rover.turn(90);
                }
        });
        std::printf("drive %.17g\n", drive / 2);

        std::printf("%s\n%.15g\n%.15g\n%.15g\n%.15g\n%.15g\n%.15g\n%d\n", found ? "yes" : "no", direction, lap_x,
                    lap_y, rover.reading(ROB_TRUE_X), rover.reading(ROB_TRUE_Y), rover.reading(ROB_TRUE_HEADING),
                    bumps);
    } catch (const std::exception &problem) {
        std::fprintf(stderr, "%s\n", problem.what());
        return 1;
    }
    return 0;
}
