/* cos and log10 as the signals bridge calls them (a Hann window, decibels), built both ways by c_two_ways.py:
   Zig's build calls Windows' ucrtbase.dll, Microsoft's its own static C runtime. */
#include <math.h>
#include <stdio.h>
#include <windows.h>

static double now(void) {
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    return (double)t.QuadPart / (double)f.QuadPart;
}

static volatile double sink;

int main(void) {
    static double window[8192];
    const double PI = 3.14159265358979323846;
    double best = 1e9;
    for (int run = 0; run < 15; run++) {
        double start = now();
        for (int r = 0; r < 200; r++)
            for (int i = 0; i < 8192; i++) window[i] = 0.5 - 0.5 * cos(2 * PI * i / 8192);
        double took = now() - start;
        if (took < best) best = took;
    }
    sink = window[100];
    printf("cos, 200 Hann windows of 8192   %8.3f ms\n", best * 1000);
    best = 1e9;
    for (int run = 0; run < 15; run++) {
        double start = now(), s = 0;
        for (int i = 1; i < 2000000; i++) s += log10(i * 1e-7);
        double took = now() - start;
        if (took < best) best = took;
        sink = s;
    }
    printf("log10, 2M                        %8.3f ms\n", best * 1000);
    return 0;
}
