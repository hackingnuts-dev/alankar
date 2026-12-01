// Benchmark: simulate the Sun and the four giant planets for five million steps (the classic n-body test;
// the same steps, in the same order, as simulate_planets.alk).
#include <cmath>
#include <cstdio>

struct Body { double x, y, z, vx, vy, vz, mass; };

static const double PI = 3.141592653589793;
static const double SOLAR_MASS = 4 * PI * PI;
static const double DAYS_PER_YEAR = 365.24;
static const int COUNT = 5;

static double energy(const Body *bodies) {
    double e = 0.0;
    for (int i = 0; i < COUNT; i++) {
        const Body &a = bodies[i];
        e = e + 0.5 * a.mass * (a.vx * a.vx + a.vy * a.vy + a.vz * a.vz);
        for (int j = i + 1; j < COUNT; j++) {
            const Body &b = bodies[j];
            double dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
            e = e - a.mass * b.mass / std::sqrt(dx * dx + dy * dy + dz * dz);
        }
    }
    return e;
}

int main() {
    Body bodies[COUNT] = {
        {0, 0, 0, 0, 0, 0, SOLAR_MASS},
        {4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
         1.66007664274403694e-03 * DAYS_PER_YEAR, 7.69901118419740425e-03 * DAYS_PER_YEAR,
         -6.90460016972063023e-05 * DAYS_PER_YEAR, 9.54791938424326609e-04 * SOLAR_MASS},
        {8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
         -2.76742510726862411e-03 * DAYS_PER_YEAR, 4.99852801234917238e-03 * DAYS_PER_YEAR,
         2.30417297573763929e-05 * DAYS_PER_YEAR, 2.85885980666130812e-04 * SOLAR_MASS},
        {1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
         2.96460137564761618e-03 * DAYS_PER_YEAR, 2.37847173959480950e-03 * DAYS_PER_YEAR,
         -2.96589568540237556e-05 * DAYS_PER_YEAR, 4.36624404335156298e-05 * SOLAR_MASS},
        {1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
         2.68067772490389322e-03 * DAYS_PER_YEAR, 1.62824170038242295e-03 * DAYS_PER_YEAR,
         -9.51592254519715870e-05 * DAYS_PER_YEAR, 5.15138902046611451e-05 * SOLAR_MASS},
    };
    // the sun moves so the system's momentum is zero
    double px = 0, py = 0, pz = 0;
    for (int i = 1; i < COUNT; i++) {
        px = (i == 1 ? 0 : px) + bodies[i].vx * bodies[i].mass;
        py = (i == 1 ? 0 : py) + bodies[i].vy * bodies[i].mass;
        pz = (i == 1 ? 0 : pz) + bodies[i].vz * bodies[i].mass;
    }
    bodies[0].vx = 0.0 - px / SOLAR_MASS;
    bodies[0].vy = 0.0 - py / SOLAR_MASS;
    bodies[0].vz = 0.0 - pz / SOLAR_MASS;

    std::printf("%.9f\n", energy(bodies));
    const double step = 0.01;
    for (int n = 0; n < 5000000; n++) {
        for (int i = 0; i < COUNT; i++) {
            Body &a = bodies[i];
            for (int j = i + 1; j < COUNT; j++) {
                Body &b = bodies[j];
                double dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
                double squared = dx * dx + dy * dy + dz * dz;
                double pull = step / (squared * std::sqrt(squared));
                a.vx = a.vx - dx * b.mass * pull;
                b.vx = b.vx + dx * a.mass * pull;
                a.vy = a.vy - dy * b.mass * pull;
                b.vy = b.vy + dy * a.mass * pull;
                a.vz = a.vz - dz * b.mass * pull;
                b.vz = b.vz + dz * a.mass * pull;
            }
        }
        for (int i = 0; i < COUNT; i++) {
            Body &a = bodies[i];
            a.x = a.x + step * a.vx;
            a.y = a.y + step * a.vy;
            a.z = a.z + step * a.vz;
        }
    }
    std::printf("%.9f\n", energy(bodies));
}
