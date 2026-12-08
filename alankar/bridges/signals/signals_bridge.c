/* The signals pillar's side of a program: sounds from the microphone, from WAV files and made up (tones, sweeps,
   noise, silence), and what can be found in them: their frequencies and their events (the moments something is
   heard). Each is one bridge call:
       int alk_sig_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Records are made with alloc, a field in each 8 bytes (text as char *, decimals as double bits), and lists as
   {length, capacity, items}.

   A sound is a record of the program's (pillar.py: SOUND), in this order:
       length (seconds), rate (samples a second), loudness (decibels), samples (a Samples, below)
   Samples are mono, as floats from -1 to 1. Loudness is the root mean square of the samples, in decibels below
   full scale (dBFS): 0 is the loudest a WAV file can hold, a tone at its loudest is -3, silence is -120.

   The microphone is read at 32,000 samples a second, mono, 16 bits (the rate the bird-sound model takes): through
   Windows' waveIn functions (winmm.dll), cleaned up for a voice, or for a raw recording through WASAPI, as it
   comes from the microphone (see the microphone's section). Once it is on, it stays on (each recording carries on
   where the last one stopped, so nothing is missed between them) until 'stop listening' or the end of the program.
   Nothing it hears is kept anywhere but in the program's own memory. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <mmsystem.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#endif  /* (on Linux, everything but the microphone: see its section) */

#include <errno.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*Alloc)(int64_t);

#define PI 3.14159265358979323846
#define QUIETEST (-120.0)            /* decibels: what silence is called */
#define MICROPHONE_RATE 32000
#define MADE_RATE 32000
#define SINE 3.0102999566398120  /* decibels: a tone's loudness is its amplitude's, less this (20 log10 sqrt 2) */              /* the rate of tones, sweeps, noise and silence */
#define LONGEST (60.0 * 60.0)        /* seconds: the longest sound made or recorded in one go */

/* --- giving answers ------------------------------------------------------------------------------------------- */

typedef struct { int64_t length, capacity; int64_t *items; } List;
typedef struct { int64_t count, rate; float *data; } Samples;

enum { S_LENGTH, S_RATE, S_LOUDNESS, S_SAMPLES, SOUND_FIELDS };

static int64_t bits(double d) {
    int64_t b;
    memcpy(&b, &d, 8);
    return b;
}

static double decimal(int64_t b) {
    double d;
    memcpy(&d, &b, 8);
    return d;
}

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

static int64_t *record(int fields, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(fields * 8);
    memset(r, 0, fields * 8);
    return r;
}

static List *list(int64_t capacity, Alloc alloc) {
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = capacity > 0 ? capacity : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    return l;
}

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[700];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text(said, alloc);
    return 1;
}

/* measurements are given to a hundredth (of a decibel, a hertz): finer than any microphone hears */
static double hundredths(double x) { return round(x * 100.0) / 100.0; }

static double decibels(double mean_square) {
    double db = 10.0 * log10(mean_square > 0 ? mean_square : 0);
    return db > QUIETEST ? db : QUIETEST;
}

static double loudness_of(const float *data, int64_t count) {
    double sum = 0;
    for (int64_t i = 0; i < count; i++) sum += (double)data[i] * data[i];
    return count ? decibels(sum / (double)count) : QUIETEST;
}

/* A sound record around these samples (which must have been made with alloc). */
static int64_t *sound(float *data, int64_t count, int64_t rate, Alloc alloc) {
    Samples *s = (Samples *)alloc(sizeof(Samples));
    s->count = count;
    s->rate = rate;
    s->data = data;
    int64_t *r = record(SOUND_FIELDS, alloc);
    r[S_LENGTH] = bits((double)count / (double)rate);
    r[S_RATE] = rate;
    r[S_LOUDNESS] = bits(hundredths(loudness_of(data, count)));
    r[S_SAMPLES] = (int64_t)(intptr_t)s;
    return r;
}

static const Samples *samples_of(int64_t value) {
    const int64_t *r = (const int64_t *)(intptr_t)value;
    return (const Samples *)(intptr_t)r[S_SAMPLES];
}

static float *new_samples(int64_t count, Alloc alloc) {
    float *data = (float *)alloc((count > 0 ? count : 1) * (int64_t)sizeof(float));
    memset(data, 0, (count > 0 ? count : 1) * sizeof(float));
    return data;
}

static int samples_for(double seconds, int64_t rate, int64_t *count, const char *what, char **problem,
                       Alloc alloc) {
    if (!(seconds > 0) || seconds > LONGEST)
        return fail(problem, alloc, "%s must be longer than 0 seconds and at most an hour, but it is %g seconds.",
                    what, seconds);
    *count = (int64_t)llround(seconds * (double)rate);
    if (*count < 1) *count = 1;
    return 0;
}

/* how sounds are written: "96,000 samples" */
__declspec(dllexport) char *alk_sig_samples_text(void *value, Alloc alloc) {
    const Samples *s = (const Samples *)value;
    char said[64], digits[32];
    int n = snprintf(digits, sizeof digits, "%lld", (long long)(s ? s->count : 0));
    int o = 0;
    for (int i = 0; i < n; i++) {
        if (i && (n - i) % 3 == 0) said[o++] = ',';
        said[o++] = digits[i];
    }
    strcpy(said + o, " samples");
    return text(said, alloc);
}

/* --- files ---------------------------------------------------------------------------------------------------- */

static FILE *open_file(const char *name, const wchar_t *how) {
#ifdef _WIN32
    wchar_t wide[MAX_PATH * 2];
    if (!MultiByteToWideChar(CP_UTF8, 0, name, -1, wide, MAX_PATH * 2)) return NULL;
    return _wfopen(wide, how);
#else  /* (Linux's file names are UTF-8 already) */
    char narrow[8];
    int i = 0;
    for (; how[i] && i < 7; i++) narrow[i] = (char)how[i];
    narrow[i] = 0;
    return fopen(name, narrow);
#endif
}

static uint32_t u32(const unsigned char *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint16_t u16(const unsigned char *p) { return (uint16_t)(p[0] | p[1] << 8); }

/* a sound from a WAV file: 8, 16, 24 or 32-bit whole numbers, or 32 or 64-bit decimals; channels are averaged */
__declspec(dllexport) int alk_sig_load(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *name = (const char *)(intptr_t)values[0];
    FILE *f = open_file(name, L"rb");
    if (!f) return fail(problem, alloc, "The sound file \"%s\" couldn't be opened: %s.", name, strerror(errno));
    unsigned char head[12];
    if (fread(head, 1, 12, f) != 12 || memcmp(head, "RIFF", 4) || memcmp(head + 8, "WAVE", 4)) {
        fclose(f);
        return fail(problem, alloc, "\"%s\" isn't a WAV file. Sounds are read from WAV files; the media pillar "
                    "makes one from any other kind ('save the sound of clip to \"sound.wav\"', after 'clip is a "
                    "video from ...').", name);
    }
    int format = 0, channels = 0, width = 0, have_format = 0;
    int64_t rate = 0;
    unsigned char chunk[8];
    while (fread(chunk, 1, 8, f) == 8) {
        uint32_t size = u32(chunk + 4);
        if (!memcmp(chunk, "fmt ", 4)) {
            unsigned char fmt[40] = {0};
            size_t got = fread(fmt, 1, size < sizeof fmt ? size : sizeof fmt, f);
            if (size > sizeof fmt) fseek(f, (long)(size - sizeof fmt), SEEK_CUR);
            if (got < 16) break;
            format = u16(fmt);
            channels = u16(fmt + 2);
            rate = u32(fmt + 4);
            width = u16(fmt + 14);
            if (format == 0xFFFE && got >= 26) format = u16(fmt + 24);  /* WAVE_FORMAT_EXTENSIBLE: its sub-format */
            have_format = 1;
        } else if (!memcmp(chunk, "data", 4)) {
            if (!have_format) break;
            if (!((format == 1 && (width == 8 || width == 16 || width == 24 || width == 32)) ||
                  (format == 3 && (width == 32 || width == 64))) || channels < 1 || rate < 1) {
                fclose(f);
                return fail(problem, alloc, "\"%s\" is a kind of WAV file that can't be read (format %d, %d bits). "
                            "Ordinary WAV files (whole numbers of 8 to 32 bits, or decimals) can.", name, format,
                            width);
            }
            int bytes = width / 8;
            int64_t frames = size / (uint32_t)(bytes * channels);
            float *data = new_samples(frames, alloc);
            if (format == 1 && width == 16 && channels == 1) {  /* (the usual kind, read in one go) */
                int16_t *raw = (int16_t *)malloc((size_t)(frames > 0 ? frames : 1) * 2);
                int64_t got = (int64_t)fread(raw, 2, (size_t)frames, f);
                for (int64_t i = 0; i < got; i++) data[i] = (float)(raw[i] / 32768.0);
                free(raw);
                fclose(f);
                *answer = (int64_t)(intptr_t)sound(data, got, rate, alloc);
                return 0;
            }
            unsigned char *buffer = (unsigned char *)malloc((size_t)bytes * channels * 4096);
            int64_t done = 0;
            while (done < frames) {
                int64_t want = frames - done < 4096 ? frames - done : 4096;
                size_t got = fread(buffer, (size_t)bytes * channels, (size_t)want, f);
                for (size_t i = 0; i < got; i++) {
                    double sum = 0;
                    for (int c = 0; c < channels; c++) {
                        const unsigned char *p = buffer + (i * channels + c) * bytes;
                        double v;
                        if (format == 3) {
                            if (bytes == 4) { float x; memcpy(&x, p, 4); v = x; }
                            else { double x; memcpy(&x, p, 8); v = x; }
                        } else if (bytes == 1) v = (p[0] - 128) / 128.0;
                        else if (bytes == 2) v = (int16_t)u16(p) / 32768.0;
                        else if (bytes == 3) v = (int32_t)((uint32_t)(p[0] << 8 | p[1] << 16 | p[2] << 24)) / 2147483648.0;
                        else v = (int32_t)u32(p) / 2147483648.0;
                        sum += v;
                    }
                    data[done + (int64_t)i] = (float)(sum / channels);
                }
                done += (int64_t)got;
                if (got < (size_t)want) break;  /* (a file cut short: what is there) */
            }
            free(buffer);
            fclose(f);
            *answer = (int64_t)(intptr_t)sound(data, done, rate, alloc);
            return 0;
        } else {
            fseek(f, (long)(size + (size & 1)), SEEK_CUR);
        }
    }
    fclose(f);
    return fail(problem, alloc, "\"%s\" has no sound in it that can be read (no format, or no data).", name);
}

/* save a sound as a WAV file: 16-bit, mono, at its own rate */
__declspec(dllexport) int alk_sig_save(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const Samples *s = samples_of(values[0]);
    const char *name = (const char *)(intptr_t)values[1];
    FILE *f = open_file(name, L"wb");
    if (!f) return fail(problem, alloc, "The sound file \"%s\" couldn't be written: %s.", name, strerror(errno));
    uint32_t bytes = (uint32_t)(s->count * 2);
    unsigned char head[44];
    memcpy(head, "RIFF", 4);
    uint32_t v = 36 + bytes; memcpy(head + 4, &v, 4);
    memcpy(head + 8, "WAVEfmt ", 8);
    v = 16; memcpy(head + 16, &v, 4);
    uint16_t h = 1; memcpy(head + 20, &h, 2);            /* whole numbers */
    h = 1; memcpy(head + 22, &h, 2);                     /* one channel */
    v = (uint32_t)s->rate; memcpy(head + 24, &v, 4);
    v = (uint32_t)s->rate * 2; memcpy(head + 28, &v, 4);
    h = 2; memcpy(head + 32, &h, 2);
    h = 16; memcpy(head + 34, &h, 2);
    memcpy(head + 36, "data", 4);
    memcpy(head + 40, &bytes, 4);
    int ok = fwrite(head, 1, 44, f) == 44;
    int16_t *buffer = (int16_t *)malloc((size_t)(s->count > 0 ? s->count : 1) * 2);  /* (written in one go) */
    for (int64_t j = 0; j < s->count; j++) {
        double x = s->data[j] * 32768.0;
        buffer[j] = (int16_t)(x >= 32767 ? 32767 : x <= -32768 ? -32768 : lrint(x));
    }
    if (ok) ok = fwrite(buffer, 2, (size_t)s->count, f) == (size_t)s->count;
    free(buffer);
    if (fclose(f) != 0) ok = 0;
    if (!ok) return fail(problem, alloc, "The sound file \"%s\" couldn't be written completely (is the disk full?).",
                         name);
    return 0;
}

/* --- sounds made up ------------------------------------------------------------------------------------------- */

static double amplitude_for(double db) { return pow(10.0, db / 20.0); }

/* a tone: its frequency (hertz), seconds, loudness (decibels; a tone's loudness is its amplitude's, less 3) */
__declspec(dllexport) int alk_sig_tone(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double hertz = decimal(values[0]), seconds = decimal(values[1]), db = decimal(values[2]);
    int64_t count;
    if (samples_for(seconds, MADE_RATE, &count, "A tone", problem, alloc)) return 1;
    if (!(hertz >= 0) || hertz > MADE_RATE / 2)
        return fail(problem, alloc, "A tone's frequency must be from 0 to %d hertz (half of %d samples a second), "
                    "but it is %g.", MADE_RATE / 2, MADE_RATE, hertz);
    double a = amplitude_for(db) * sqrt(2.0);
    float *data = new_samples(count, alloc);
    for (int64_t i = 0; i < count; i++) data[i] = (float)(a * sin(2 * PI * hertz * (double)i / MADE_RATE));
    *answer = (int64_t)(intptr_t)sound(data, count, MADE_RATE, alloc);
    return 0;
}

/* a sweep: from one frequency to another (rising or falling evenly), seconds, loudness */
__declspec(dllexport) int alk_sig_sweep(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double from = decimal(values[0]), to = decimal(values[1]), seconds = decimal(values[2]), db = decimal(values[3]);
    int64_t count;
    if (samples_for(seconds, MADE_RATE, &count, "A sweep", problem, alloc)) return 1;
    if (!(from >= 0) || !(to >= 0) || from > MADE_RATE / 2 || to > MADE_RATE / 2)
        return fail(problem, alloc, "A sweep's frequencies must be from 0 to %d hertz, but they are %g and %g.",
                    MADE_RATE / 2, from, to);
    double a = amplitude_for(db) * sqrt(2.0), phase = 0;
    float *data = new_samples(count, alloc);
    for (int64_t i = 0; i < count; i++) {
        double f = from + (to - from) * (double)i / (double)count;
        data[i] = (float)(a * sin(phase));
        phase += 2 * PI * f / MADE_RATE;
        if (phase > 2 * PI) phase -= 2 * PI;
    }
    *answer = (int64_t)(intptr_t)sound(data, count, MADE_RATE, alloc);
    return 0;
}

/* noise: white (every frequency alike), seconds, loudness; the same noise every run, so a program can be tested */
__declspec(dllexport) int alk_sig_noise(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double seconds = decimal(values[0]), db = decimal(values[1]);
    int64_t count;
    if (samples_for(seconds, MADE_RATE, &count, "Noise", problem, alloc)) return 1;
    double a = amplitude_for(db) * sqrt(3.0);  /* (even from -a to a: root mean square a / sqrt 3) */
    uint64_t x = 0x9E3779B97F4A7C15ull;
    float *data = new_samples(count, alloc);
    for (int64_t i = 0; i < count; i++) {
        x ^= x << 13; x ^= x >> 7; x ^= x << 17;
        data[i] = (float)(a * ((double)(x >> 11) / 4503599627370496.0 - 1.0));
    }
    *answer = (int64_t)(intptr_t)sound(data, count, MADE_RATE, alloc);
    return 0;
}

__declspec(dllexport) int alk_sig_silence(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int64_t count;
    if (samples_for(decimal(values[0]), MADE_RATE, &count, "A silence", problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)sound(new_samples(count, alloc), count, MADE_RATE, alloc);
    return 0;
}

/* --- changing the rate ---------------------------------------------------------------------------------------- */

/* Samples at another rate: each new sample is a windowed sinc of the ones around it (32 zero crossings, a
   Blackman window), with the cut-off below half the lower rate, so nothing above it folds back. data: malloc'd
   when alloc is NULL. */
static float *resampled(const float *in, int64_t count, int64_t from, int64_t to, int64_t *made, Alloc alloc) {
    int64_t n = (int64_t)((double)count * (double)to / (double)from + 0.5);
    float *out = alloc ? new_samples(n, alloc) : (float *)calloc((size_t)(n > 0 ? n : 1), sizeof(float));
    *made = n;
    double step = (double)from / (double)to;                 /* input samples per output sample */
    double cut = (to < from ? (double)to / (double)from : 1.0) * 0.96;  /* of the input's half rate */
    const double half = 16.0 / cut;                          /* half the window, in input samples */
    for (int64_t i = 0; i < n; i++) {
        double t = i * step, sum = 0, weight = 0;
        int64_t first = (int64_t)ceil(t - half), last = (int64_t)floor(t + half);
        if (first < 0) first = 0;
        if (last > count - 1) last = count - 1;
        for (int64_t j = first; j <= last; j++) {
            double x = (double)j - t;
            double s = x == 0 ? 1.0 : sin(PI * cut * x) / (PI * cut * x);
            double w = 0.42 + 0.5 * cos(PI * x / half) + 0.08 * cos(2 * PI * x / half);
            sum += in[j] * s * w;
            weight += s * w;
        }
        out[i] = (float)(weight != 0 ? sum / weight * 1.0 : 0);
    }
    return out;
}

/* --- putting sounds together ---------------------------------------------------------------------------------- */

/* b at a's rate (a's own samples when it already is) */
static const float *at_rate(const Samples *b, int64_t rate, int64_t *count, Alloc alloc) {
    if (b->rate == rate) {
        *count = b->count;
        return b->data;
    }
    return resampled(b->data, b->count, b->rate, rate, count, alloc);
}

/* a joined with b: one after the other, at a's rate */
__declspec(dllexport) int alk_sig_join(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const Samples *a = samples_of(values[0]), *b = samples_of(values[1]);
    int64_t nb;
    const float *bd = at_rate(b, a->rate, &nb, alloc);
    float *data = new_samples(a->count + nb, alloc);
    memcpy(data, a->data, (size_t)a->count * sizeof(float));
    memcpy(data + a->count, bd, (size_t)nb * sizeof(float));
    *answer = (int64_t)(intptr_t)sound(data, a->count + nb, a->rate, alloc);
    return 0;
}

/* a plus b: heard together (added), as long as the longer, at a's rate */
__declspec(dllexport) int alk_sig_mix(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const Samples *a = samples_of(values[0]), *b = samples_of(values[1]);
    int64_t nb;
    const float *bd = at_rate(b, a->rate, &nb, alloc);
    int64_t n = a->count > nb ? a->count : nb;
    float *data = new_samples(n, alloc);
    for (int64_t i = 0; i < n; i++) data[i] = (i < a->count ? a->data[i] : 0) + (i < nb ? bd[i] : 0);
    *answer = (int64_t)(intptr_t)sound(data, n, a->rate, alloc);
    return 0;
}

/* a times a number: every sample multiplied (2 is 6 decibels louder, 0.5 is 6 quieter) */
__declspec(dllexport) int alk_sig_scale(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Samples *a = samples_of(values[0]);
    double by = decimal(values[1]);
    if (!isfinite(by)) return fail(problem, alloc, "A sound can only be multiplied by an ordinary number.");
    float *data = new_samples(a->count, alloc);
    for (int64_t i = 0; i < a->count; i++) data[i] = (float)(a->data[i] * by);
    *answer = (int64_t)(intptr_t)sound(data, a->count, a->rate, alloc);
    return 0;
}

/* the part of a sound from one time to another (seconds from its start) */
__declspec(dllexport) int alk_sig_part(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Samples *a = samples_of(values[0]);
    double from = decimal(values[1]), to = decimal(values[2]), length = (double)a->count / (double)a->rate;
    if (!(from >= 0) || !(to > from) || from >= length + 1e-9)
        return fail(problem, alloc, "The part of a sound must start at 0 seconds or later, before its end (%.3f "
                    "seconds), and finish after it starts; this one is from %g to %g seconds.", length, from, to);
    int64_t first = (int64_t)llround(from * (double)a->rate), last = (int64_t)llround(to * (double)a->rate);
    if (last > a->count) last = a->count;
    if (first >= last) first = last - 1;
    float *data = new_samples(last - first, alloc);
    memcpy(data, a->data + first, (size_t)(last - first) * sizeof(float));
    *answer = (int64_t)(intptr_t)sound(data, last - first, a->rate, alloc);
    return 0;
}

/* --- frequencies ---------------------------------------------------------------------------------------------- */

/* A pointer kept once for all threads: the one there, or, if none is, this one (another thread may have been first:
   then this one is given back and that one used). Read and set atomically. */
static void *keep_once(void **slot, void *made) {
#ifdef _WIN32
    void *kept = InterlockedCompareExchangePointer((void *volatile *)slot, made, NULL);
#else
    void *kept = NULL;
    __atomic_compare_exchange_n(slot, &kept, made, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
#endif
    if (kept) {
        free(made);
        return kept;
    }
    return made;
}

static void *kept_already(void **slot) {
#ifdef _WIN32
    return InterlockedCompareExchangePointer((void *volatile *)slot, NULL, NULL);
#else
    return __atomic_load_n(slot, __ATOMIC_ACQUIRE);
#endif
}

/* The swaps that put n numbers in bit-reversed order (n a power of two, up to 8192), worked out once for each n
   and kept: [0] is how many pairs, then the pairs. They are the same for every transform of that size, and events
   makes many transforms. */
static int32_t *swaps_kept[14];

static const int32_t *bit_reversal_swaps(int n) {
    int which = 0;
    while ((1 << which) < n) which++;
    int32_t *kept = (int32_t *)kept_already((void **)&swaps_kept[which]);
    if (kept) return kept;
    int32_t *made = (int32_t *)malloc((1 + n) * sizeof(int32_t)), pairs = 0;
    for (int i = 1, j = 0; i < n; i++) {
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) {
            made[1 + 2 * pairs] = i;
            made[2 + 2 * pairs] = j;
            pairs++;
        }
    }
    made[0] = pairs;
    return (const int32_t *)keep_once((void **)&swaps_kept[which], made);
}

/* the fast Fourier transform, in place (n a power of two, up to 8192) */
static void fft(double *re, double *im, int n) {
    const int32_t *swaps = bit_reversal_swaps(n);
    for (int32_t p = 0; p < swaps[0]; p++) {
        int i = swaps[1 + 2 * p], j = swaps[2 + 2 * p];
        double t = re[i]; re[i] = re[j]; re[j] = t;
        t = im[i]; im[i] = im[j]; im[j] = t;
    }
    for (int len = 2; len <= n; len <<= 1) {
        double angle = -2 * PI / len, wr = cos(angle), wi = sin(angle);
        for (int i = 0; i < n; i += len) {
            double cr = 1, ci = 0;
            for (int k = 0; k < len / 2; k++) {
                int a = i + k, b = i + k + len / 2;
                double xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr;
                re[b] = re[a] - xr; im[b] = im[a] - xi;
                re[a] += xr; im[a] += xi;
                double t = cr * wr - ci * wi;
                ci = cr * wi + ci * wr;
                cr = t;
            }
        }
    }
}

/* The spectrum of some samples: the amplitude each frequency has, averaged over pieces of `size` samples (a power
   of two, half overlapping, each through a Hann window), so a tone of amplitude a gives a at its frequency.
   amplitude: size / 2 + 1 values, malloc'd. */
typedef struct { int size; double *amplitude; double hertz_each; } Spectrum;

/* The Hann window of a size (a power of two, 256 to 8192), and after it, at [size], its sum. Each size is worked out
   once and kept (six at most, 130 KB in all): events takes the spectrum of every event, and working out its window
   each time (up to 8192 cosines) took a quarter of its time. */
static double *hann_kept[14];

static const double *hann(int size) {
    int which = 0;
    while ((1 << which) < size) which++;
    double *kept = (double *)kept_already((void **)&hann_kept[which]);
    if (kept) return kept;
    double *window = (double *)malloc((size + 1) * sizeof(double)), sum = 0;
    for (int i = 0; i < size; i++) {
        window[i] = 0.5 - 0.5 * cos(2 * PI * i / size);
        sum += window[i];
    }
    window[size] = sum;
    return (const double *)keep_once((void **)&hann_kept[which], window);
}

static Spectrum spectrum(const float *data, int64_t count, int64_t rate) {
    Spectrum s;
    int size = 256;
    while (size < 8192 && size < count) size <<= 1;
    s.size = size;
    s.hertz_each = (double)rate / size;
    double *power = (double *)calloc(size / 2 + 1, sizeof(double));
    double *re = (double *)malloc(size * sizeof(double)), *im = (double *)malloc(size * sizeof(double));
    const double *window = hann(size);
    double window_sum = window[size];
    int pieces = 0;
    for (int64_t start = 0; pieces == 0 || start + size <= count; start += size / 2) {
        /* (the samples there are, then zeros: most events are shorter than their spectrum) */
        int have = count - start < size ? (int)(count - start) : size, i = 0;
        for (; i < have; i++) { re[i] = data[start + i] * window[i]; im[i] = 0; }
        for (; i < size; i++) { re[i] = 0; im[i] = 0; }
        fft(re, im, size);
        for (int k = 0; k <= size / 2; k++) power[k] += re[k] * re[k] + im[k] * im[k];
        pieces++;
    }
    for (int k = 0; k <= size / 2; k++) power[k] = 2 * sqrt(power[k] / pieces) / window_sum;
    s.amplitude = power;
    free(re); free(im);
    return s;
}

/* The top of the peak at bin k, between the bins (a parabola through three bins' decibels): its frequency and its
   strength, in decibels as loudness is (so a tone's strength is its loudness: its amplitude's decibels, less 3). */
static void peak_at(const Spectrum *s, int k, double *hertz, double *db) {
    double b = 20 * log10(s->amplitude[k] + 1e-12);
    if (k <= 0 || k >= s->size / 2) {
        *hertz = k * s->hertz_each;
        *db = b - SINE;
        return;
    }
    double a = 20 * log10(s->amplitude[k - 1] + 1e-12), c = 20 * log10(s->amplitude[k + 1] + 1e-12);
    double bend = a - 2 * b + c, p = bend != 0 ? 0.5 * (a - c) / bend : 0;
    if (p > 0.5) p = 0.5;
    if (p < -0.5) p = -0.5;
    *hertz = (k + p) * s->hertz_each;
    *db = b - 0.25 * (a - c) * p - SINE;
}

static int strongest_bin(const Spectrum *s) {
    int best = 1;
    for (int k = 1; k < s->size / 2; k++)
        if (s->amplitude[k] > s->amplitude[best]) best = k;
    return best;
}

static double strongest(const float *data, int64_t count, int64_t rate) {
    Spectrum s = spectrum(data, count, rate);
    int k = strongest_bin(&s);
    double hertz = 0, db;
    if (s.amplitude[k] > 1e-6) peak_at(&s, k, &hertz, &db);
    free(s.amplitude);
    return hertz;
}

/* the strongest frequency of a sound, in hertz (0 for silence) */
__declspec(dllexport) int alk_sig_strongest(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem; (void)alloc;
    const Samples *a = samples_of(values[0]);
    *answer = bits(hundredths(strongest(a->data, a->count, a->rate)));
    return 0;
}

#define MOST_PEAKS 10

/* the frequencies of a sound: its strongest peaks (up to 10, the strongest first, none more than 60 decibels below
   the strongest), each a record: hertz, strength (decibels) */
__declspec(dllexport) int alk_sig_frequencies(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const Samples *a = samples_of(values[0]);
    Spectrum s = spectrum(a->data, a->count, a->rate);
    int half = s.size / 2, found = 0, chosen[MOST_PEAKS];
    double top = s.amplitude[strongest_bin(&s)];
    List *l = list(MOST_PEAKS, alloc);
    while (found < MOST_PEAKS && top > 1e-6) {
        int best = -1;
        for (int k = 1; k < half; k++) {
            double v = s.amplitude[k];
            if (v < top * 0.001 || v < s.amplitude[k - 1] || v < s.amplitude[k + 1]) continue;
            int close_by = 0;
            for (int j = 0; j < found; j++) close_by |= abs(chosen[j] - k) <= 3;  /* (the same peak's sides) */
            if (!close_by && (best < 0 || v > s.amplitude[best])) best = k;
        }
        if (best < 0) break;
        chosen[found++] = best;
        double hertz, db;
        peak_at(&s, best, &hertz, &db);
        int64_t *r = record(2, alloc);
        r[0] = bits(hundredths(hertz));
        r[1] = bits(hundredths(db < QUIETEST ? QUIETEST : db));
        l->items[l->length++] = (int64_t)(intptr_t)r;
    }
    free(s.amplitude);
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

/* --- events --------------------------------------------------------------------------------------------------- */

/* The k-th smallest of n numbers (counting from 0): the one a sort would put at k, found without sorting them all
   (Hoare's selection, the middle of three as the pivot), in time about n. The numbers are reordered. A minute of
   sound has 6,000 loudnesses: sorting them one by one took most of the time events took. */
static double kth_smallest(double *x, int64_t n, int64_t k) {
    int64_t low = 0, high = n - 1;
    while (low < high) {
        int64_t middle = low + (high - low) / 2;
        double t;
        if (x[middle] < x[low]) { t = x[middle]; x[middle] = x[low]; x[low] = t; }
        if (x[high] < x[low]) { t = x[high]; x[high] = x[low]; x[low] = t; }
        if (x[high] < x[middle]) { t = x[high]; x[high] = x[middle]; x[middle] = t; }
        double pivot = x[middle];
        int64_t i = low, j = high;
        while (i <= j) {
            while (x[i] < pivot) i++;
            while (pivot < x[j]) j--;
            if (i <= j) { t = x[i]; x[i] = x[j]; x[j] = t; i++; j--; }
        }
        if (k <= j) high = j;
        else if (k >= i) low = i;
        else return x[k];   /* (between j and i: all equal to the pivot) */
    }
    return x[k];
}

/* The events in a sound: the stretches where it is clearly louder than its background. Its loudness is measured
   every 10 milliseconds; the background is the quietest tenth of those; an event is where it is 12 decibels above
   that (and at least -70 decibels), until it has been below for 50 milliseconds. Events shorter than 20
   milliseconds are left out, and so a sound that is the same all through (a steady hum, a long tone) has none:
   nothing in it stands out. Each is a record: start, end, length (seconds), loudness (decibels), frequency (the
   strongest, in hertz). */
__declspec(dllexport) int alk_sig_events(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const Samples *a = samples_of(values[0]);
    int64_t frame = a->rate / 100 > 0 ? a->rate / 100 : 1, frames = a->count / frame;
    List *l = list(8, alloc);
    *answer = (int64_t)(intptr_t)l;
    if (frames < 1) return 0;
    double *level = (double *)malloc(frames * sizeof(double)), *sorted = (double *)malloc(frames * sizeof(double));
    double loudest = QUIETEST;
    for (int64_t i = 0; i < frames; i++) {
        level[i] = loudness_of(a->data + i * frame, frame);
        sorted[i] = level[i];
        if (level[i] > loudest) loudest = level[i];
    }
    double background = kth_smallest(sorted, frames, frames / 10);
    double threshold = background + 12 > -70 ? background + 12 : -70;
    free(sorted);
    if (loudest < -70) { free(level); return 0; }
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
        if (l->length == l->capacity) {
            int64_t *more = (int64_t *)alloc(l->capacity * 2 * 8);
            memcpy(more, l->items, l->length * 8);
            l->items = more;
            l->capacity *= 2;
        }
        int64_t *r = record(5, alloc);
        r[0] = bits((double)from / a->rate);
        r[1] = bits((double)to / a->rate);
        r[2] = bits((double)(to - from) / a->rate);
        r[3] = bits(hundredths(loudness_of(a->data + from, to - from)));
        r[4] = bits(hundredths(strongest(a->data + from, to - from, a->rate)));
        l->items[l->length++] = (int64_t)(intptr_t)r;
    }
    free(level);
    return 0;
}

#ifdef _WIN32

/* --- the microphone ------------------------------------------------------------------------------------------- */

/* Two ways in, both feeding one ring of samples:
     'a recording of ...'      waveIn, with whatever cleanup Windows does to a voice (noise suppression, echo
                               cancelling, Voice Clarity): what speech needs
     'a raw recording of ...'  WASAPI, asking for the microphone's raw sound (AUDCLNT_STREAMOPTIONS_RAW) as music
                               (AudioCategory_Media), so a long steady note isn't taken for noise and faded out: what
                               the tuner and the pitch sentences need. A microphone that can't give raw sound still
                               records this way, as music, and the program is told once in a note.
   Switching from one to the other turns the microphone off and on again. */

#define PIECES 8                                    /* waveIn buffers, each a tenth of a second */
#define PIECE (MICROPHONE_RATE / 10)
#define RING (MICROPHONE_RATE * 120)                /* two minutes kept, for a program slow to ask for more */

static struct {
    HWAVEIN device;
    HANDLE ready, thread;
    WAVEHDR header[PIECES];
    int16_t buffer[PIECES][PIECE];
    float *ring;
    volatile LONG64 written;                         /* samples heard since it was turned on */
    int64_t taken;                                   /* samples handed to the program */
    volatile LONG stopping;
    int next;                                        /* the buffer the device fills next */
    int on, raw;                                     /* raw: on through WASAPI (a raw recording) */
    CRITICAL_SECTION lock;
    int lock_made;
    /* (WASAPI: opened and read on its own thread, which tells start_listening how it went) */
    HANDLE opened;
    int raw_given;                                   /* the microphone gives raw sound */
    char why[300];                                   /* what went wrong opening it, or "" */
} mic;

static void hear(const int16_t *samples, int n) {
    EnterCriticalSection(&mic.lock);
    for (int j = 0; j < n; j++) mic.ring[(mic.written + j) % RING] = samples ? samples[j] / 32768.0f : 0.0f;
    mic.written += n;
    LeaveCriticalSection(&mic.lock);
}

/* The device fills the buffers in the order they were given to it, and each is given back to it as soon as it is
   read, so they stay in turn: 0, 1, ... 7, 0, ... They are read in that turn too, not by number: a driver may hand
   back several at once (7 and 0 together, say), and reading 0 before 7 would put a tenth of a second in the wrong
   place. */
static DWORD WINAPI listening(LPVOID unused) {
    (void)unused;
    while (!mic.stopping) {
        WaitForSingleObject(mic.ready, 200);
        for (;;) {
            int i = mic.next;
            WAVEHDR *h = &mic.header[i];
            if (!(h->dwFlags & WHDR_DONE)) break;
            hear(mic.buffer[i], (int)(h->dwBytesRecorded / 2));
            h->dwFlags &= ~WHDR_DONE;
            mic.next = (i + 1) % PIECES;
            if (mic.stopping) break;
            waveInAddBuffer(mic.device, h, sizeof(WAVEHDR));
        }
    }
    return 0;
}

/* (WASAPI's names, given here so nothing else is needed to build the bridge) */
static const CLSID THE_DEVICE_ENUMERATOR = {0xBCDE0395, 0xE52F, 0x467C,
                                           {0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E}};
static const IID THE_ENUMERATOR = {0xA95664D2, 0x9614, 0x4F35, {0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6}};
static const IID THE_CLIENT = {0x726778CD, 0xF60A, 0x4EDA, {0x82, 0xDE, 0xE4, 0x76, 0x10, 0xCD, 0x78, 0xAA}};
static const IID THE_CAPTURER = {0xC8ADBD64, 0xE71E, 0x48A0, {0xA4, 0xDE, 0x18, 0x5C, 0x39, 0x5C, 0xD3, 0x17}};
/* (PKEY_Devices_AudioDevice_RawProcessingSupported) */
static const PROPERTYKEY RAW_SUPPORTED = {{0x8943B373, 0x388C, 0x4395,
                                          {0xB5, 0x57, 0xBC, 0x6D, 0xBA, 0xFF, 0xAF, 0xDB}}, 2};

static void opening_failed(const char *what, HRESULT hr) {
    snprintf(mic.why, sizeof mic.why, "%s (error 0x%08lX)", what, (unsigned long)hr);
}

/* does this microphone say it can give raw sound? */
static int gives_raw(IMMDevice *device) {
    IPropertyStore *store = NULL;
    if (FAILED(IMMDevice_OpenPropertyStore(device, STGM_READ, &store))) return 0;
    PROPVARIANT value;
    PropVariantInit(&value);
    int yes = 0;
    if (SUCCEEDED(IPropertyStore_GetValue(store, &RAW_SUPPORTED, &value)))
        yes = (value.vt == VT_BOOL && value.boolVal) || (value.vt == VT_UI4 && value.ulVal);
    PropVariantClear(&value);
    IPropertyStore_Release(store);
    return yes;
}

static DWORD WINAPI raw_listening(LPVOID unused) {
    (void)unused;
    HRESULT com = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    IMMDeviceEnumerator *devices = NULL;
    IMMDevice *device = NULL;
    IAudioClient2 *client = NULL;
    IAudioCaptureClient *capture = NULL;
    HRESULT hr = CoCreateInstance(&THE_DEVICE_ENUMERATOR, NULL, CLSCTX_ALL, &THE_ENUMERATOR, (void **)&devices);
    if (FAILED(hr)) { opening_failed("Windows' sound devices couldn't be reached", hr); goto done; }
    hr = IMMDeviceEnumerator_GetDefaultAudioEndpoint(devices, eCapture, eConsole, &device);
    if (FAILED(hr)) { opening_failed("there is no microphone to record from", hr); goto done; }
    hr = IMMDevice_Activate(device, &THE_CLIENT, CLSCTX_ALL, NULL, (void **)&client);
    if (FAILED(hr)) { opening_failed("the microphone couldn't be opened", hr); goto done; }
    AudioClientProperties properties = {sizeof properties, FALSE, AudioCategory_Media, AUDCLNT_STREAMOPTIONS_NONE};
    mic.raw_given = 0;
    if (gives_raw(device)) {
        properties.Options = AUDCLNT_STREAMOPTIONS_RAW;
        mic.raw_given = SUCCEEDED(IAudioClient2_SetClientProperties(client, &properties));
    }
    if (!mic.raw_given) {
        properties.Options = AUDCLNT_STREAMOPTIONS_NONE;
        IAudioClient2_SetClientProperties(client, &properties);  /* (as music, at least; if not, as it comes) */
    }
    WAVEFORMATEX format = {WAVE_FORMAT_PCM, 1, MICROPHONE_RATE, MICROPHONE_RATE * 2, 2, 16, 0};
    hr = IAudioClient2_Initialize(client, AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_EVENTCALLBACK |
                                  AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
                                  2000000 /* (a fifth of a second, in tenths of a microsecond) */, 0, &format, NULL);
    if (FAILED(hr)) { opening_failed("the microphone wouldn't record at 32,000 samples a second", hr); goto done; }
    hr = IAudioClient2_SetEventHandle(client, mic.ready);
    if (SUCCEEDED(hr)) hr = IAudioClient2_GetService(client, &THE_CAPTURER, (void **)&capture);
    if (SUCCEEDED(hr)) hr = IAudioClient2_Start(client);
    if (FAILED(hr)) { opening_failed("the microphone couldn't be started", hr); goto done; }
    SetEvent(mic.opened);
    while (!mic.stopping) {
        WaitForSingleObject(mic.ready, 200);
        UINT32 waiting = 0;
        while (!mic.stopping && SUCCEEDED(IAudioCaptureClient_GetNextPacketSize(capture, &waiting)) && waiting) {
            BYTE *data = NULL;
            UINT32 frames = 0;
            DWORD flags = 0;
            if (FAILED(IAudioCaptureClient_GetBuffer(capture, &data, &frames, &flags, NULL, NULL))) break;
            hear(flags & AUDCLNT_BUFFERFLAGS_SILENT ? NULL : (const int16_t *)data, (int)frames);
            IAudioCaptureClient_ReleaseBuffer(capture, frames);
        }
    }
    IAudioClient2_Stop(client);
done:
    if (capture) IAudioCaptureClient_Release(capture);
    if (client) IAudioClient2_Release(client);
    if (device) IMMDevice_Release(device);
    if (devices) IMMDeviceEnumerator_Release(devices);
    if (SUCCEEDED(com)) CoUninitialize();
    SetEvent(mic.opened);  /* (if it never opened: start_listening finds mic.why) */
    return 0;
}

static void stop_listening(void) {
    if (!mic.on) return;
    mic.stopping = 1;
    SetEvent(mic.ready);
    if (mic.raw) {
        WaitForSingleObject(mic.thread, 2000);
        CloseHandle(mic.thread);
        CloseHandle(mic.opened);
    } else {
        waveInReset(mic.device);
        WaitForSingleObject(mic.thread, 2000);
        CloseHandle(mic.thread);
        for (int i = 0; i < PIECES; i++) waveInUnprepareHeader(mic.device, &mic.header[i], sizeof(WAVEHDR));
        waveInClose(mic.device);
    }
    CloseHandle(mic.ready);
    free(mic.ring);
    mic.ring = NULL;
    mic.on = 0;
}

static const char PRIVACY[] = "If Windows is blocking it, turn on Settings > Privacy & security > Microphone > "
                              "'Microphone access' and 'Let desktop apps access your microphone'.";

static const char NOT_RAW[] = "Note: this microphone can't give its raw sound, so Windows' clean-up for voices "
                              "may still be on: a long, steady note can fade to silence.\r\n";

/* (the program's own output is written out before each bridge call, so this comes after it) */
static void tell(const char *said) {
    DWORD wrote;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), said, (DWORD)strlen(said), &wrote, NULL);
}

static int start_raw(void) {
    mic.opened = CreateEventW(NULL, FALSE, FALSE, NULL);
    mic.why[0] = 0;
    mic.raw_given = 0;
    mic.thread = CreateThread(NULL, 0, raw_listening, NULL, 0, NULL);
    if (WaitForSingleObject(mic.opened, 10000) != WAIT_OBJECT_0 && !mic.why[0]) {
        snprintf(mic.why, sizeof mic.why, "Windows didn't answer within 10 seconds");
        mic.stopping = 1;
        SetEvent(mic.ready);
    }
    if (mic.why[0]) {
        WaitForSingleObject(mic.thread, 2000);
        CloseHandle(mic.thread);
        CloseHandle(mic.opened);
        return 1;
    }
    if (!mic.raw_given) tell(NOT_RAW);
    return 0;
}

static int start_wave_in(char **problem, Alloc alloc) {
    if (waveInGetNumDevs() == 0) {
        return fail(problem, alloc, "This computer has no microphone that Windows can record from. %s", PRIVACY);
    }
    WAVEFORMATEX format = {WAVE_FORMAT_PCM, 1, MICROPHONE_RATE, MICROPHONE_RATE * 2, 2, 16, 0};
    MMRESULT done = waveInOpen(&mic.device, WAVE_MAPPER, &format, (DWORD_PTR)mic.ready, 0, CALLBACK_EVENT);
    if (done != MMSYSERR_NOERROR) {
        wchar_t said[200];
        char why[400] = "";
        if (waveInGetErrorTextW(done, said, 200) == MMSYSERR_NOERROR)
            WideCharToMultiByte(CP_UTF8, 0, said, -1, why, sizeof why, NULL, NULL);
        return fail(problem, alloc, "The microphone couldn't be turned on (%s). %s", why, PRIVACY);
    }
    for (int i = 0; i < PIECES; i++) {
        WAVEHDR *h = &mic.header[i];
        memset(h, 0, sizeof *h);
        h->lpData = (LPSTR)mic.buffer[i];
        h->dwBufferLength = PIECE * 2;
        waveInPrepareHeader(mic.device, h, sizeof(WAVEHDR));
        waveInAddBuffer(mic.device, h, sizeof(WAVEHDR));
    }
    mic.thread = CreateThread(NULL, 0, listening, NULL, 0, NULL);
    return 0;
}

static int start_listening(int raw, char **problem, Alloc alloc) {
    if (mic.on && mic.raw == raw) return 0;
    stop_listening();  /* (on the other way: off first) */
    if (!mic.lock_made) {
        InitializeCriticalSection(&mic.lock);
        mic.lock_made = 1;
        atexit(stop_listening);
    }
    mic.ready = CreateEventW(NULL, FALSE, FALSE, NULL);
    mic.ring = (float *)calloc(RING, sizeof(float));
    mic.written = 0;
    mic.taken = 0;
    mic.stopping = 0;
    mic.next = 0;
    mic.why[0] = 0;
    if (raw ? start_raw() : start_wave_in(problem, alloc)) {
        CloseHandle(mic.ready);
        free(mic.ring);
        mic.ring = NULL;
        if (raw) return fail(problem, alloc, "The microphone couldn't be turned on: %s. %s", mic.why, PRIVACY);
        return 1;
    }
    mic.raw = raw;
    mic.on = 1;
    if (!raw && waveInStart(mic.device) != MMSYSERR_NOERROR) {
        stop_listening();
        return fail(problem, alloc, "The microphone couldn't be started. %s", PRIVACY);
    }
    return 0;
}

/* a recording of some seconds from the microphone: the next that many seconds it hears (from when it is turned on,
   or from the end of the last recording); values: seconds, and 1 for a raw recording (0 for one cleaned up for a
   voice) */
__declspec(dllexport) int alk_sig_record(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double seconds = decimal(values[0]);
    int raw = decimal(values[1]) != 0;
    int64_t count;
    if (samples_for(seconds, MICROPHONE_RATE, &count, "A recording", problem, alloc)) return 1;
    if (count > RING) return fail(problem, alloc, "A recording can be at most %d seconds; record several and join "
                                  "them ('a joined with b').", RING / MICROPHONE_RATE);
    if (start_listening(raw, problem, alloc)) return 1;
    DWORD began = GetTickCount();
    DWORD allowed = (DWORD)(seconds * 1000) + 5000;
    for (;;) {
        EnterCriticalSection(&mic.lock);
        int64_t heard = mic.written;
        LeaveCriticalSection(&mic.lock);
        if (heard - mic.taken >= count) break;
        if (GetTickCount() - began > allowed) {
            stop_listening();
            return fail(problem, alloc, "The microphone stopped giving sound (it was unplugged, or another program "
                        "took it). %s", PRIVACY);
        }
        Sleep(10);
    }
    float *data = new_samples(count, alloc);
    EnterCriticalSection(&mic.lock);
    if (mic.written - mic.taken > RING) mic.taken = mic.written - RING;  /* (too slow: the oldest is gone) */
    for (int64_t i = 0; i < count; i++) data[i] = mic.ring[(mic.taken + i) % RING];
    mic.taken += count;
    LeaveCriticalSection(&mic.lock);
    int silent = 1;
    for (int64_t i = 0; i < count && silent; i++) silent = data[i] == 0;
    if (silent && count >= MICROPHONE_RATE / 2)
        return fail(problem, alloc, "The microphone gave only silence (every sample 0): it is muted, or Windows is "
                    "not letting this program hear it. %s", PRIVACY);
    *answer = (int64_t)(intptr_t)sound(data, count, MICROPHONE_RATE, alloc);
    return 0;
}

/* stop listening: the microphone is turned off (the next recording turns it on again) */
__declspec(dllexport) int alk_sig_stop_listening(const int64_t *values, int64_t *answer, char **problem,
                                                 Alloc alloc) {
    (void)values; (void)answer; (void)problem; (void)alloc;
    stop_listening();
    return 0;
}

#elif defined(ALANKAR_PULSE)

/* --- the microphone, on Linux ---------------------------------------------------------------------------------- */

/* Through the sound server's client library (libpulse-simple), which PulseAudio, PipeWire (pipewire-pulse) and
   WSLg all answer: the default input (or PULSE_SOURCE's), read a tenth of a second at a time on a thread of its own
   into the same ring of samples as on Windows. Linux's sound servers don't clean a recording up for a voice unless
   the person has set that up, so 'a recording' and 'a raw recording' are the same here: the sound as it comes.
   (This part is built only into a program that records, which is linked with libpulse: alankar/bridges/signals.) */

#include <pthread.h>
#include <time.h>
#include <unistd.h>
#include <pulse/error.h>
#include <pulse/simple.h>

#define PIECE (MICROPHONE_RATE / 10)
#define RING (MICROPHONE_RATE * 120)                /* two minutes kept, for a program slow to ask for more */

static struct {
    pa_simple *device;
    pthread_t thread;
    pthread_mutex_t lock;
    float *ring;
    int64_t written;                                 /* samples heard since it was turned on */
    int64_t taken;                                   /* samples handed to the program */
    volatile int stopping, failed;
    int on, exits_made;
} mic = {.lock = PTHREAD_MUTEX_INITIALIZER};

static const char HOW_LINUX_HEARS[] = "Linux's sound server (PipeWire or PulseAudio) must be running, with a "
                                      "microphone chosen for input and not muted, in the desktop's sound settings.";

static void *listening(void *unused) {
    (void)unused;
    int16_t piece[PIECE];
    while (!mic.stopping) {
        int error = 0;
        if (pa_simple_read(mic.device, piece, sizeof piece, &error) < 0) {
            mic.failed = 1;
            break;
        }
        pthread_mutex_lock(&mic.lock);
        for (int j = 0; j < PIECE; j++) mic.ring[(mic.written + j) % RING] = piece[j] / 32768.0f;
        mic.written += PIECE;
        pthread_mutex_unlock(&mic.lock);
    }
    return NULL;
}

static void stop_listening(void) {
    if (!mic.on) return;
    mic.stopping = 1;
    pthread_join(mic.thread, NULL);
    pa_simple_free(mic.device);
    mic.device = NULL;
    free(mic.ring);
    mic.ring = NULL;
    mic.on = 0;
}

static int start_listening(char **problem, Alloc alloc) {
    if (mic.on) return 0;
    if (!mic.exits_made) {
        mic.exits_made = 1;
        atexit(stop_listening);
    }
    pa_sample_spec format = {PA_SAMPLE_S16LE, MICROPHONE_RATE, 1};
    pa_buffer_attr sizes = {(uint32_t)-1, (uint32_t)-1, (uint32_t)-1, (uint32_t)-1, PIECE * 2};
    const char *name = program_invocation_short_name;
    int error = 0;
    mic.device = pa_simple_new(NULL, name && name[0] ? name : "Alankar", PA_STREAM_RECORD, NULL, "recording",
                               &format, NULL, &sizes, &error);
    if (!mic.device)
        return fail(problem, alloc, "The microphone couldn't be turned on (%s). %s", pa_strerror(error),
                    HOW_LINUX_HEARS);
    mic.ring = (float *)calloc(RING, sizeof(float));
    mic.written = 0;
    mic.taken = 0;
    mic.stopping = 0;
    mic.failed = 0;
    if (pthread_create(&mic.thread, NULL, listening, NULL) != 0) {
        pa_simple_free(mic.device);
        free(mic.ring);
        mic.device = NULL, mic.ring = NULL;
        return fail(problem, alloc, "The microphone couldn't be started.");
    }
    mic.on = 1;
    return 0;
}

static int64_t milliseconds(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

/* a recording of some seconds from the microphone: the next that many seconds it hears (from when it is turned on,
   or from the end of the last recording); values: seconds, and 1 for a raw recording (on Linux, the same) */
__declspec(dllexport) int alk_sig_record(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double seconds = decimal(values[0]);
    int64_t count;
    if (samples_for(seconds, MICROPHONE_RATE, &count, "A recording", problem, alloc)) return 1;
    if (count > RING) return fail(problem, alloc, "A recording can be at most %d seconds; record several and join "
                                  "them ('a joined with b').", RING / MICROPHONE_RATE);
    if (start_listening(problem, alloc)) return 1;
    int64_t began = milliseconds(), allowed = (int64_t)(seconds * 1000) + 5000;
    for (;;) {
        pthread_mutex_lock(&mic.lock);
        int64_t heard = mic.written;
        pthread_mutex_unlock(&mic.lock);
        if (heard - mic.taken >= count) break;
        if (mic.failed || milliseconds() - began > allowed) {
            stop_listening();
            return fail(problem, alloc, "The microphone stopped giving sound (it was unplugged, or the sound server "
                        "stopped). %s", HOW_LINUX_HEARS);
        }
        usleep(10000);
    }
    float *data = new_samples(count, alloc);
    pthread_mutex_lock(&mic.lock);
    if (mic.written - mic.taken > RING) mic.taken = mic.written - RING;  /* (too slow: the oldest is gone) */
    for (int64_t i = 0; i < count; i++) data[i] = mic.ring[(mic.taken + i) % RING];
    mic.taken += count;
    pthread_mutex_unlock(&mic.lock);
    int silent = 1;
    for (int64_t i = 0; i < count && silent; i++) silent = data[i] == 0;
    if (silent && count >= MICROPHONE_RATE / 2)
        return fail(problem, alloc, "The microphone gave only silence (every sample 0): it is muted, or turned all "
                    "the way down. %s", HOW_LINUX_HEARS);
    *answer = (int64_t)(intptr_t)sound(data, count, MICROPHONE_RATE, alloc);
    return 0;
}

/* stop listening: the microphone is turned off (the next recording turns it on again) */
__declspec(dllexport) int alk_sig_stop_listening(const int64_t *values, int64_t *answer, char **problem,
                                                 Alloc alloc) {
    (void)values; (void)answer; (void)problem; (void)alloc;
    stop_listening();
    return 0;
}

#else

/* (Linux, in a program that doesn't record: these are only here to be linked. A program that records is built with
   the part above, and libpulse.) */
__declspec(dllexport) int alk_sig_record(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values; (void)answer;
    return fail(problem, alloc, "This program was built without the microphone: build it again.");
}

__declspec(dllexport) int alk_sig_stop_listening(const int64_t *values, int64_t *answer, char **problem,
                                                 Alloc alloc) {
    (void)values; (void)answer; (void)problem; (void)alloc;
    return 0;
}

#endif

/* --- for the classifier (signals_classify.c) ------------------------------------------------------------------ */

/* the samples of a sound at another rate, malloc'd (the sound's own, copied, when it is already at that rate) */
__declspec(dllexport) float *alk_sig_at_rate(int64_t value, int64_t rate, int64_t *count) {
    const Samples *s = samples_of(value);
    if (s->rate == rate) {
        float *copy = (float *)malloc((size_t)(s->count > 0 ? s->count : 1) * sizeof(float));
        memcpy(copy, s->data, (size_t)s->count * sizeof(float));
        *count = s->count;
        return copy;
    }
    return resampled(s->data, s->count, s->rate, rate, count, NULL);
}
