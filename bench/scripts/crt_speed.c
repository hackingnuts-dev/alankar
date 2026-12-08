/* What Alankar's own code calls most in text work, with small sizes: built by Zig (ucrtbase.dll) and by cl /MT.
   Called through pointers, so neither compiler can put the work inline. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

static double now(void) {
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    return (double)t.QuadPart / (double)f.QuadPart;
}

static volatile size_t sink;

#define TIME(name, ...)                                                      \
    do {                                                                     \
        double best = 1e9;                                                   \
        for (int run = 0; run < 7; run++) {                                  \
            double start = now();                                            \
            __VA_ARGS__;                                                     \
            double took = now() - start;                                     \
            if (took < best) best = took;                                    \
        }                                                                    \
        printf("%-30s %9.3f ms\n", name, best * 1000);                       \
    } while (0)

int main(void) {
    void *(*volatile copy)(void *, const void *, size_t) = memcpy;
    size_t (*volatile length)(const char *) = strlen;
    int (*volatile compare)(const void *, const void *, size_t) = memcmp;
    void *(*volatile get)(size_t) = malloc;
    void (*volatile give)(void *) = free;
#ifdef _MSC_VER
#define ALIGNED __declspec(align(64))
#else
#define ALIGNED __attribute__((aligned(64)))
#endif
    ALIGNED static char from[256] = "the quick brown fox jumps over the lazy dog alankar speed";
    ALIGNED static char to[256];
    printf("from %% 64 = %d, to %% 64 = %d\n", (int)((size_t)from & 63), (int)((size_t)to & 63));
    TIME("memcpy 1-16 x 20M", { for (int i = 0; i < 20000000; i++) copy(to, from + (i & 7), 1 + (i & 15)); sink = to[3]; });
    TIME("memcpy 17-64 x 20M", { for (int i = 0; i < 20000000; i++) copy(to, from + (i & 7), 17 + (i & 47)); sink = to[3]; });
    TIME("memcpy 200 x 10M", { for (int i = 0; i < 10000000; i++) copy(to, from, 200); sink = to[3]; });
    TIME("strlen 3-9 x 20M", { size_t n = 0; for (int i = 0; i < 20000000; i++) n += length(from + 40 + (i & 7)); sink = n; });
    TIME("strlen 50 x 20M", { size_t n = 0; for (int i = 0; i < 20000000; i++) n += length(from + (i & 7)); sink = n; });
    TIME("memcmp 3-8 x 20M", { size_t n = 0; for (int i = 0; i < 20000000; i++) n += compare(from + (i & 3), from + 4, 3 + (i & 5)) == 0; sink = n; });
    void *(*volatile fill)(void *, int, size_t) = memset;
    static double big[8192 * 2];
    TIME("memset 64 KB x 20k", { for (int i = 0; i < 20000; i++) fill(big, 0, 65536); sink = (size_t)big[5]; });
    TIME("memset 32 KB x 40k", { for (int i = 0; i < 40000; i++) fill(big, 0, 32768); sink = (size_t)big[5]; });
    TIME("memset 4 KB x 300k", { for (int i = 0; i < 300000; i++) fill(big, 0, 4096); sink = (size_t)big[5]; });
    TIME("memcpy 64 KB x 20k", { for (int i = 0; i < 20000; i++) copy(big + 8192, big, 65536); sink = (size_t)big[5]; });
    TIME("malloc 8-40+free x 10M", { for (int i = 0; i < 10000000; i++) { char *p = get(8 + (i & 31)); p[0] = 1; give(p); } });
    TIME("malloc many small", { static char *p[100000]; for (int r = 0; r < 10; r++) { for (int i = 0; i < 100000; i++) p[i] = get(16 + (i & 15)); for (int i = 0; i < 100000; i++) give(p[i]); } });
    return 0;
}
