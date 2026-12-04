// The sound and music speed test, in C++: the same work as bench/music.alk, done the same way. Music is made and
// heard by Alankar's own C (alankar/bridges/music), so this calls the very same C functions with the same values. What
// it measures is what the Alankar language adds around that work. It prints each kind's time for one, in milliseconds,
// then what the work made.

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <string>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

extern "C" {
int alk_mu_note(const int64_t *, int64_t *, char **, Alloc);
int alk_mu_tune(const int64_t *, int64_t *, char **, Alloc);
int alk_mu_rhythm(const int64_t *, int64_t *, char **, Alloc);
int alk_mu_fade(const int64_t *, int64_t *, char **, Alloc);
int alk_mu_pitch(const int64_t *, int64_t *, char **, Alloc);
int alk_mu_notes(const int64_t *, int64_t *, char **, Alloc);
int alk_mu_tempo(const int64_t *, int64_t *, char **, Alloc);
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

static double now_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

static std::string shown(double d) {  // (as Alankar shows a decimal: no trailing zeros)
    char text[64];
    snprintf(text, sizeof text, "%.15g", d);
    return text;
}

int main() {
    const char *names[] = {"C4", "D4", "E4", "F4", "G4", "A4", "B4", "C5"};
    std::string written;
    for (int k = 1; k <= 64; k++) written += std::string(names[(k * 5) % 8]) + " ";

    double total = 0, start = now_ms();
    for (int r = 0; r < 5; r++) {
        total = 0;
        for (int k = 1; k <= 200; k++) {
            int64_t n = call(alk_mu_note, {T(names[k % 8]), D(0.25), 0, D(120), T("piano")});
            total += field(n, 0);
        }
    }
    printf("time notes %.6f\n", (now_ms() - start) / 5);

    int64_t tune = 0;
    start = now_ms();
    for (int r = 0; r < 5; r++) {
        int64_t made = call(alk_mu_tune, {T(written.c_str()), D(120), T("flute")});
        tune = call(alk_mu_fade, {made, D(2), 1});
    }
    printf("time tune %.6f\n", (now_ms() - start) / 5);

    int64_t held = call(alk_mu_note, {T("A4"), D(2), 0, D(120), T("flute")});
    int64_t pitch = call(alk_mu_pitch, {held});
    start = now_ms();
    for (int r = 0; r < 10; r++) pitch = call(alk_mu_pitch, {held});
    printf("time pitch %.6f\n", (now_ms() - start) / 10);

    int64_t heard = call(alk_mu_notes, {tune});
    start = now_ms();
    for (int r = 0; r < 5; r++) heard = call(alk_mu_notes, {tune});
    printf("time heard %.6f\n", (now_ms() - start) / 5);

    int64_t bar = call(alk_mu_rhythm, {T("k.h.s.h.k.h.s.h."), D(100), T("drum")});
    // (bar joined with bar: the same samples twice, as the signals pillar's 'joined with' makes them)
    typedef struct { int64_t count, rate; float *data; } Samples;
    const Samples *one = (const Samples *)(intptr_t)((const int64_t *)(intptr_t)bar)[3];
    Samples two = {one->count * 2, one->rate, (float *)malloc((size_t)one->count * 2 * sizeof(float))};
    memcpy(two.data, one->data, (size_t)one->count * sizeof(float));
    memcpy(two.data + one->count, one->data, (size_t)one->count * sizeof(float));
    int64_t drums_record[4] = {D((double)two.count / two.rate), two.rate, D(0), (int64_t)(intptr_t)&two};
    int64_t drums = (int64_t)(intptr_t)drums_record;
    int64_t tempo = 0;
    start = now_ms();
    for (int r = 0; r < 10; r++) tempo = call(alk_mu_tempo, {drums});
    printf("time tempo %.6f\n", (now_ms() - start) / 10);

    printf("fact %s\n", shown(total).c_str());
    printf("fact %s %s\n", (const char *)(intptr_t)((const int64_t *)(intptr_t)pitch)[1], shown(field(pitch, 0)).c_str());
    printf("fact %lld\n", (long long)((const List *)(intptr_t)heard)->length);
    printf("fact %s\n", shown(decimal(tempo)).c_str());
    return 0;
}
