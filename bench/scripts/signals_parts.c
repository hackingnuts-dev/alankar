/* signals' "events", taken apart: the real signals bridge (included whole) built both ways by c_two_ways.py, and
   each part of events timed on data.wav (written beside it first by bench_signals.data_file: see
   signals_parts.py). */
#include "../../alankar/bridges/signals/signals_bridge.c"

static double now(void) {
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    return (double)t.QuadPart / (double)f.QuadPart;
}

/* (never given back: a speed test; SHIFT moves what it gives off malloc's 16-byte alignment, as an allocator with a
   header of its own may) */
#ifndef SHIFT
#define SHIFT 0
#endif
static void *take(int64_t n) { return (char *)malloc((size_t)n + 64) + SHIFT; }
static volatile double sink;

#define BEST(name, runs, ...)                                                    \
    do {                                                                         \
        double best = 1e9;                                                       \
        for (int run = 0; run < runs; run++) {                                   \
            double start = now();                                                \
            __VA_ARGS__;                                                         \
            double took = now() - start;                                         \
            if (took < best) best = took;                                        \
        }                                                                        \
        printf("%-34s %9.3f ms\n", name, best * 1000);                           \
    } while (0)

int main(void) {
    int64_t name = (int64_t)(intptr_t)"data.wav", clip = 0, heard = 0;
    char *problem = 0;
    if (alk_sig_load(&name, &clip, &problem, take)) { printf("%s\n", problem); return 1; }
    const Samples *a = samples_of(clip);
    int64_t frame = a->rate / 100, frames = a->count / frame;
    BEST("events, whole", 30, alk_sig_events(&clip, &heard, &problem, take));
    List *l = (List *)(intptr_t)heard;
    printf("(%lld events, %lld frames)\n", (long long)l->length, (long long)frames);
    BEST("loudness of every 10 ms", 30, {
        double s = 0;
        for (int64_t i = 0; i < frames; i++) s += loudness_of(a->data + i * frame, frame);
        sink = s;
    });
    static double copy[100000];
    BEST("the quietest tenth", 30, {
        for (int64_t i = 0; i < frames; i++) copy[i] = -40 - (double)((i * 7919) % 1000) / 10;
        sink = kth_smallest(copy, frames, frames / 10);
    });
    BEST("each event's loudness and frequency", 30, {
        double s = 0;
        for (int64_t e = 0; e < l->length; e++) {
            const int64_t *r = (const int64_t *)(intptr_t)l->items[e];
            double from_s, to_s;
            memcpy(&from_s, &r[0], 8);
            memcpy(&to_s, &r[1], 8);
            int64_t from = (int64_t)(from_s * a->rate + 0.5), to = (int64_t)(to_s * a->rate + 0.5);
            s += loudness_of(a->data + from, to - from) + strongest(a->data + from, to - from, a->rate);
        }
        sink = s;
    });
    /* events' own steps, as alk_sig_events does them, each timed (the best of 30 for each step) */
    double step[6] = {1e9, 1e9, 1e9, 1e9, 1e9, 1e9};
    for (int run = 0; run < 30; run++) {
        double t0 = now();
        double *level = (double *)malloc(frames * sizeof(double)), *sorted = (double *)malloc(frames * sizeof(double));
        double t1 = now();
        for (int64_t i = 0; i < frames; i++) { level[i] = loudness_of(a->data + i * frame, frame); sorted[i] = level[i]; }
        double t2 = now();
        double background = kth_smallest(sorted, frames, frames / 10);
        double threshold = background + 12 > -70 ? background + 12 : -70;
        free(sorted);
        double t3 = now(), in_loudness = 0, in_strongest = 0;
        int64_t found = 0;
        for (int64_t i = 0; i < frames;) {
            if (level[i] < threshold) { i++; continue; }
            int64_t first = i, last = i, quiet = 0;
            for (i++; i < frames && quiet < 5; i++) {
                if (level[i] >= threshold) { last = i; quiet = 0; }
                else quiet++;
            }
            i = last + 1;
            if (last - first + 1 < 2) continue;
            int64_t from = first * frame, to = (last + 1) * frame;
            double u0 = now();
            sink = loudness_of(a->data + from, to - from);
            double u1 = now();
            sink = strongest(a->data + from, to - from, a->rate);
            in_strongest += now() - u1;
            in_loudness += u1 - u0;
            found++;
        }
        double t4 = now();
        free(level);
        double t5 = now();
        double took[6] = {t1 - t0, t2 - t1, t3 - t2, in_loudness, in_strongest, t5 - t4};
        for (int s = 0; s < 6; s++) if (took[s] < step[s]) step[s] = took[s];
    }
    const char *names[6] = {"step: two mallocs", "step: every frame's loudness", "step: the quietest tenth",
                            "step: each event's loudness", "step: each event's strongest", "step: free"};
    for (int s = 0; s < 6; s++) printf("%-34s %9.3f ms\n", names[s], step[s] * 1000);
    static double re[8192], im[8192];
    for (int n = 256; n <= 8192; n <<= 1) {
        char label[64];
        snprintf(label, sizeof label, "fft of %d, %d times", n, 819200 / n);
        BEST(label, 30, {
            for (int r = 0; r < 819200 / n; r++) {
                for (int i = 0; i < n; i++) { re[i] = a->data[i]; im[i] = 0; }
                fft(re, im, n);
            }
            sink = re[5];
        });
    }
    {   /* (the spread of the events' lengths, which says which sizes their spectra take) */
        int sizes[14] = {0};
        for (int64_t e = 0; e < l->length; e++) {
            const int64_t *r = (const int64_t *)(intptr_t)l->items[e];
            double length;
            memcpy(&length, &r[2], 8);
            int64_t count = (int64_t)(length * a->rate + 0.5);
            int size = 256, which = 8;
            while (size < 8192 && size < count) { size <<= 1; which++; }
            sizes[which]++;
        }
        for (int w = 8; w < 14; w++) printf("events with spectra of %d: %d\n", 1 << w, sizes[w]);
    }
    return 0;
}
