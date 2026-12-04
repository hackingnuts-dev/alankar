// The maps and location speed test, in C++: the same work as bench/maps.alk, done the same way. Places, distances,
// routes, GPX files and pictures of maps are Alankar's own C (alankar/bridges/maps), so this calls the very same C
// functions with the same values. What it measures is what the Alankar language adds around that work. It prints
// each kind's time for one, in milliseconds, then what the work found. It needs the map data next to it (map-data).

#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <string>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

extern "C" {
int alk_map_find(const int64_t *, int64_t *, char **, Alloc);
int alk_map_distance(const int64_t *, int64_t *, char **, Alloc);
int alk_map_route(const int64_t *, int64_t *, char **, Alloc);
int alk_map_save_route(const int64_t *, int64_t *, char **, Alloc);
int alk_map_read_route(const int64_t *, int64_t *, char **, Alloc);
}

static void *allocate(int64_t size) { return malloc((size_t)size); }
static int64_t T(const char *text) { return (int64_t)(intptr_t)text; }
static int64_t D(double d) { int64_t b; memcpy(&b, &d, 8); return b; }
static double decimal(int64_t b) { double d; memcpy(&d, &b, 8); return d; }

static int64_t call(int (*f)(const int64_t *, int64_t *, char **, Alloc), std::initializer_list<int64_t> given) {
    int64_t values[8], answer = 0;  // (on the stack, as Alankar passes them)
    size_t i = 0;
    for (int64_t v : given) values[i++] = v;
    char *problem = nullptr;
    if (f(values, &answer, &problem, allocate)) {
        fprintf(stderr, "%s\n", problem ? problem : "failed");
        exit(1);
    }
    return answer;
}

static double field(int64_t record, int i) { return decimal(((const int64_t *)(intptr_t)record)[i]); }
static int64_t pointer(int64_t record, int i) { return ((const int64_t *)(intptr_t)record)[i]; }

static double now_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

static double rounded(double d, int places) {  // (as Alankar rounds: half away from zero)
    double scale = std::pow(10.0, places);
    return std::round(d * scale) / scale;
}

static std::string shown(double d) {  // (as Alankar shows a decimal: no trailing zeros)
    char text[64];
    snprintf(text, sizeof text, "%.15g", d);
    return text;
}

int main() {
    const char *names[] = {"Delhi", "Mumbai", "Paris", "Berlin", "Madrid", "Warsaw", "Rome", "Vienna", "Chicago",
                           "Houston"};

    double total = 0, start = now_ms();
    for (int r = 0; r < 20; r++)
        for (const char *name : names) {
            int64_t p = call(alk_map_find, {T(name)});
            total += field(p, 0);
        }
    printf("time find %.6f\n", (now_ms() - start) / 20);

    int64_t places[10];
    for (int i = 0; i < 10; i++) places[i] = call(alk_map_find, {T(names[i])});
    double far = 0;
    start = now_ms();
    for (int r = 0; r < 1000; r++) {
        far = 0;
        for (int64_t a : places)
            for (int64_t b : places) far += decimal(call(alk_map_distance, {a, b, D(0)}));
    }
    printf("time distance %.6f\n", now_ms() - start);

    int64_t trip = call(alk_map_route, {places[0], places[1]});
    double driven = 0;
    start = now_ms();
    for (int r = 0; r < 3; r++) {
        driven = 0;
        for (int k = 1; k <= 5; k++) {
            trip = call(alk_map_route, {places[k * 2 - 2], places[k * 2 - 1]});
            driven += field(trip, 2);
        }
    }
    printf("time route %.6f\n", (now_ms() - start) / 3);

    int64_t long_route = call(alk_map_route, {places[2], places[3]}), back = long_route;
    start = now_ms();
    for (int r = 0; r < 20; r++) {
        call(alk_map_save_route, {long_route, T("bench.gpx")});
        back = call(alk_map_read_route, {T("bench.gpx")});
    }
    printf("time gpx %.6f\n", (now_ms() - start) / 20);

    start = now_ms();
    for (int r = 0; r < 3; r++) call(alk_map_save_route, {long_route, T("bench.png")});
    printf("time picture %.6f\n", (now_ms() - start) / 3);

    printf("fact %s\n", shown(rounded(total, 4)).c_str());
    printf("fact %s\n", shown(rounded(far / 90, 3)).c_str());
    printf("fact %lld\n", (long long)std::llround(driven));
    printf("fact %lld %s\n", (long long)((const List *)(intptr_t)pointer(back, 4))->length,
           shown(rounded(field(back, 2), 3)).c_str());
    return 0;
}
