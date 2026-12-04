/* The sound and music pillar's C (alankar/bridges/music/pillar.py): notes, chords, tunes and rhythms made as sounds
   (the signals pillar's sound: 32,000 samples a second, one channel), sounds faded in and out, and the pitch, the
   notes and the tempo heard in a sound. Everything is worked out here, with nothing but the C library: no files, no
   microphone, no speakers (the signals pillar records and saves sounds, the speech pillar plays them).

   Notes are written as a letter, sharps (#) or flats (b), and an octave: "A4" is 440 hertz, "C4" is middle C,
   "Bb3", "F#5". Without an octave, a note is in octave 4. Every instrument is made by adding up sine waves (and, for
   the guitar, a plucked string worked out sample by sample): the same notes make the same samples on every
   computer. */

#include <ctype.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;
typedef struct { int64_t count, rate; float *data; } Samples;  /* (as the signals pillar's) */

enum { S_LENGTH, S_RATE, S_LOUDNESS, S_SAMPLES, SOUND_FIELDS };
enum { P_HERTZ, P_NOTE, P_CENTS, PITCH_FIELDS };
enum { N_NOTE, N_HERTZ, N_START, N_LENGTH, NOTE_FIELDS };

#define PI 3.14159265358979323846
#define RATE 32000
#define LONGEST (60.0 * 60.0)   /* seconds: the longest sound made in one go */
#define QUIETEST (-120.0)
#define LEVEL 0.35              /* a note's peak: about -12 decibels, as the signals pillar's tones */
#define MOST_EVENTS 100000

/* --- values ------------------------------------------------------------------------------------------------------ */

static int64_t bits(double d) { int64_t b; memcpy(&b, &d, 8); return b; }
static double decimal(int64_t b) { double d; memcpy(&d, &b, 8); return d; }
static const char *text_of(int64_t v) { return (const char *)(intptr_t)v; }

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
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

static int64_t *record(int fields, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(fields * 8);
    memset(r, 0, (size_t)fields * 8);
    return r;
}

static List *list(int64_t capacity, Alloc alloc) {
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = capacity > 0 ? capacity : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    return l;
}

static void push(List *l, int64_t item, Alloc alloc) {
    if (l->length == l->capacity) {
        int64_t *more = (int64_t *)alloc(l->capacity * 2 * 8);
        memcpy(more, l->items, (size_t)l->length * 8);
        l->items = more, l->capacity *= 2;
    }
    l->items[l->length++] = item;
}

static double hundredths(double x) { return round(x * 100.0) / 100.0; }

static double loudness_of(const float *data, int64_t count) {
    double sum = 0;
    for (int64_t i = 0; i < count; i++) sum += (double)data[i] * data[i];
    double db = count && sum > 0 ? 10.0 * log10(sum / (double)count) : QUIETEST;
    return db > QUIETEST ? db : QUIETEST;
}

static float *new_samples(int64_t count, Alloc alloc) {
    float *data = (float *)alloc((count > 0 ? count : 1) * (int64_t)sizeof(float));
    memset(data, 0, (size_t)(count > 0 ? count : 1) * sizeof(float));
    return data;
}

static int64_t *sound(float *data, int64_t count, int64_t rate, Alloc alloc) {
    Samples *s = (Samples *)alloc(sizeof(Samples));
    s->count = count, s->rate = rate, s->data = data;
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

/* --- notes and chords, as names ---------------------------------------------------------------------------------- */

static const char *const NAMES[12] = {"C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"};

static double hertz_of(double midi) { return 440.0 * pow(2.0, (midi - 69.0) / 12.0); }

static void name_of(int midi, char *out, size_t room) { snprintf(out, room, "%s%d", NAMES[midi % 12], midi / 12 - 1); }

/* A note's letter and sharps or flats at s: its place in the octave (C is 0; may be below 0 or above 11), and where
   it ends; -100 if there is no note there. */
static int letter_at(const char *s, const char **end) {
    static const int places[7] = {9, 11, 0, 2, 4, 5, 7};  /* A B C D E F G */
    char c = (char)toupper((unsigned char)*s);
    if (c < 'A' || c > 'G') return -100;
    int place = places[c - 'A'];
    s++;
    for (;; s++) {
        if (*s == '#') place++;
        else if (*s == 'b') place--;
        else if (!strncmp(s, "\xE2\x99\xAF", 3)) place++, s += 2;  /* (♯) */
        else if (!strncmp(s, "\xE2\x99\xAD", 3)) place--, s += 2;  /* (♭) */
        else break;
    }
    *end = s;
    return place;
}

/* A whole note's name ("A4", "Bb3", "c#"): its MIDI number (A4 is 69), or -1 if it isn't one. */
static int note_named(const char *s, int usual_octave) {
    while (*s == ' ') s++;
    const char *end;
    int place = letter_at(s, &end);
    if (place == -100) return -1;
    int octave = usual_octave;
    if (*end == '-' || isdigit((unsigned char)*end)) {
        char *after;
        long o = strtol(end, &after, 10);
        if (after == end || o < -1 || o > 9) return -1;
        octave = (int)o, end = after;
    }
    while (*end == ' ') end++;
    if (*end) return -1;
    int midi = 12 * (octave + 1) + place;
    return midi >= 0 && midi <= 127 ? midi : -1;
}

typedef struct { const char *names; int steps[6]; int count; } Quality;

/* (a chord's kind, by any of its names, with the spaces taken out and small letters: the notes it has, as semitones
   above its root) */
static const Quality QUALITIES[] = {
    {"|maj|major|", {0, 4, 7}, 3},
    {"|m|min|minor|", {0, 3, 7}, 3},
    {"|7|dom7|dominant7|seventh|", {0, 4, 7, 10}, 4},
    {"|maj7|major7|majorseventh|", {0, 4, 7, 11}, 4},
    {"|m7|min7|minor7|minorseventh|", {0, 3, 7, 10}, 4},
    {"|dim|diminished|", {0, 3, 6}, 3},
    {"|dim7|diminished7|", {0, 3, 6, 9}, 4},
    {"|aug|augmented|+|", {0, 4, 8}, 3},
    {"|sus2|", {0, 2, 7}, 3},
    {"|sus|sus4|", {0, 5, 7}, 3},
    {"|6|major6|", {0, 4, 7, 9}, 4},
    {"|m6|minor6|", {0, 3, 7, 9}, 4},
    {"|9|", {0, 4, 7, 10, 14}, 5},
    {"|5|power|", {0, 7}, 2},
    {NULL, {0}, 0}};

static const char *const CHORD_HELP = "A chord is a note and a kind, like \"C\" or \"C major\", \"Am\" or \"A minor\", "
                                      "\"G7\", \"Fmaj7\", \"Dm7\", \"Bdim\", \"Eaug\", \"Dsus4\" or \"C5\".";

/* A chord's notes ("C major", "Am7", "F#dim"), as MIDI numbers, around middle C (roots from C to F# in octave 4,
   from G to B in octave 3). The number of notes, or 0 if it isn't a chord. */
static int chord_named(const char *s, int *notes) {
    while (*s == ' ') s++;
    const char *end;
    int place = letter_at(s, &end);
    if (place == -100) return 0;
    char kind[64] = "|";
    size_t n = 1;
    for (const char *c = end; *c && n < sizeof kind - 2; c++)
        if (*c != ' ' && *c != '-') kind[n++] = (char)tolower((unsigned char)*c);
    kind[n++] = '|', kind[n] = 0;
    const Quality *q = NULL;
    if (!strcmp(kind, "||")) q = &QUALITIES[0];
    for (int i = 0; !q && QUALITIES[i].names; i++)
        if (strstr(QUALITIES[i].names, kind)) q = &QUALITIES[i];
    if (!q) return 0;
    int in_octave = ((place % 12) + 12) % 12;  /* (Cb is B, B# is C) */
    int root = 12 * 5 + in_octave - (in_octave >= 7 ? 12 : 0);
    for (int i = 0; i < q->count; i++) notes[i] = root + q->steps[i];
    return q->count;
}

/* --- instruments ------------------------------------------------------------------------------------------------- */

enum { PIANO, ORGAN, FLUTE, GUITAR, BELL, PLAIN, INSTRUMENTS };
static const char *const INSTRUMENT_NAMES[INSTRUMENTS] = {"piano", "organ", "flute", "guitar", "bell", "plain"};
static const double TAILS[INSTRUMENTS] = {0.35, 0.06, 0.08, 0.35, 0.8, 0.03};  /* seconds a note rings after it */

static int instrument_named(const char *name) {
    for (int i = 0; i < INSTRUMENTS; i++)
        if (!strcmp(name, INSTRUMENT_NAMES[i])) return i;
    return -1;
}

static uint32_t next_random(uint32_t *seed) {
    *seed = *seed * 1664525u + 1013904223u;
    return *seed;
}

static double noise(uint32_t *seed) { return (double)(next_random(seed) >> 8) / 8388608.0 - 1.0; }

/* One note added into out, from sample at: held for held samples, then let go, ringing for up to ring more (cut at
   the end of out). */
static void play_note(int instrument, double hz, double level, float *out, int64_t out_count, int64_t at, int64_t held,
                      int64_t ring, uint32_t seed) {
    int64_t last = at + held + ring;
    if (last > out_count) last = out_count;
    double heldsec = (double)held / RATE;
    if (instrument == GUITAR) {  /* a plucked string: noise going round a delay, a little smoother each time */
        int size = (int)lround(RATE / hz);
        if (size < 2) size = 2;
        float *string = (float *)calloc((size_t)size, sizeof(float));
        for (int i = 0; i < size; i++) string[i] = (float)noise(&seed);
        double previous = 0;
        for (int i = 0; i < size; i++) {  /* (a softer pluck) */
            double smooth = 0.5 * (string[i] + previous);
            previous = string[i], string[i] = (float)smooth;
        }
        int place = 0;
        for (int64_t i = at; i < last; i++) {
            double t = (double)(i - at) / RATE;
            int following = (place + 1) % size;
            float sample = string[place];
            string[place] = (float)(0.4985 * (string[place] + string[following]));
            place = following;
            double env = t > heldsec ? exp(-(t - heldsec) * 18.0) : 1.0;
            out[i] += (float)(level * 1.1 * sample * env);
        }
        free(string);
        return;
    }
    static const double piano[] = {1.0, 0.45, 0.28, 0.16, 0.1, 0.07, 0.05, 0.035};
    static const double organ_k[] = {1, 2, 3, 4, 6, 8}, organ_a[] = {1.0, 0.6, 0.4, 0.25, 0.15, 0.1};
    static const double bell_r[] = {1.0, 2.0, 2.76, 5.40, 8.93}, bell_a[] = {1.0, 0.55, 0.5, 0.28, 0.18},
                        bell_d[] = {0.9, 1.4, 2.0, 3.0, 4.2};
    double phase = 0;
    for (int64_t i = at; i < last; i++) {
        double t = (double)(i - at) / RATE, v = 0, env;
        double after = t > heldsec ? t - heldsec : 0;
        switch (instrument) {
            case PIANO: {
                double total = 0;
                for (int k = 1; k <= 8; k++) {
                    double f = k * hz * sqrt(1.0 + 0.0004 * k * k);
                    if (f >= RATE / 2) break;
                    v += piano[k - 1] * exp(-t * (0.9 + 0.55 * k + hz / 900.0)) * sin(2 * PI * f * t);
                    total += piano[k - 1];
                }
                v /= total * 0.55;
                env = (t < 0.004 ? t / 0.004 : 1.0) * (after > 0 ? exp(-after * 14.0) : 1.0);
                break;
            }
            case ORGAN: {
                double total = 0;
                for (int k = 0; k < 6; k++) {
                    if (organ_k[k] * hz >= RATE / 2) break;
                    v += organ_a[k] * sin(2 * PI * organ_k[k] * hz * t);
                    total += organ_a[k];
                }
                v /= total * 0.6;
                env = (t < 0.012 ? t / 0.012 : 1.0) * (after > 0 ? fmax(0.0, 1.0 - after / 0.05) : 1.0);
                break;
            }
            case FLUTE: {
                double vibrato = t > 0.15 ? 0.004 * sin(2 * PI * 5.0 * t) * fmin(1.0, (t - 0.15) / 0.2) : 0;
                phase += 2 * PI * hz * (1.0 + vibrato) / RATE;
                v = sin(phase) + 0.25 * sin(2 * phase) + 0.1 * sin(3 * phase) + 0.04 * noise(&seed);
                v /= 1.15;
                env = (t < 0.06 ? t / 0.06 : 1.0) * (after > 0 ? fmax(0.0, 1.0 - after / 0.07) : 1.0);
                break;
            }
            case BELL: {
                double total = 0;
                for (int k = 0; k < 5; k++) {
                    if (bell_r[k] * hz >= RATE / 2) break;
                    v += bell_a[k] * exp(-t * bell_d[k]) * sin(2 * PI * bell_r[k] * hz * t);
                    total += bell_a[k];
                }
                v /= total * 0.6;
                env = (t < 0.002 ? t / 0.002 : 1.0) * (after > 0 ? exp(-after * 5.0) : 1.0);
                break;
            }
            default:
                v = sin(2 * PI * hz * t);
                env = (t < 0.01 ? t / 0.01 : 1.0) * (after > 0 ? fmax(0.0, 1.0 - after / 0.02) : 1.0);
        }
        out[i] += (float)(level * v * env);
    }
}

/* So a sound never goes past full scale: made quieter as a whole if it would. */
static void kept_in(float *data, int64_t count) {
    float peak = 0;
    for (int64_t i = 0; i < count; i++) peak = fmaxf(peak, fabsf(data[i]));
    if (peak > 0.98f)
        for (int64_t i = 0; i < count; i++) data[i] *= 0.98f / peak;
}

/* The last few milliseconds faded, so a sound cut short doesn't click. */
static void soft_end(float *data, int64_t count) {
    int64_t n = RATE / 200;  /* 5 ms */
    if (n > count) n = count;
    for (int64_t i = 0; i < n; i++) data[count - 1 - i] *= (float)i / (float)n;
}

static int length_in_samples(double length, int64_t in_beats, double tempo, int64_t *count, const char *what,
                             char **problem, Alloc alloc) {
    if (in_beats && (!(tempo >= 20) || tempo > 400))
        return fail(problem, alloc, "A tempo is from 20 to 400 beats a minute, but it is %g.", tempo);
    double seconds = in_beats ? length * 60.0 / tempo : length;
    if (!(seconds > 0) || seconds > LONGEST)
        return fail(problem, alloc, "%s lasts more than 0 and at most an hour, but this would be %g seconds.", what,
                    seconds);
    *count = (int64_t)llround(seconds * RATE);
    if (*count < 1) *count = 1;
    return 0;
}

static int instrument_given(int64_t value, int *instrument, char **problem, Alloc alloc) {
    *instrument = instrument_named(text_of(value));
    if (*instrument < 0)
        return fail(problem, alloc, "\"%s\" isn't an instrument here: the instruments are the piano, organ, flute, "
                    "guitar, bell and plain (a pure tone).", text_of(value));
    return 0;
}

/* Some notes held together for count samples, as one sound. */
static int64_t *notes_sound(const int *notes, int n, int instrument, int64_t count, Alloc alloc) {
    float *data = new_samples(count, alloc);
    int64_t release = (int64_t)(TAILS[instrument] * RATE);
    if (release > count / 4) release = count / 4;
    if (instrument == PIANO || instrument == GUITAR || instrument == BELL) release = count / 6;
    double level = LEVEL / sqrt((double)n);
    for (int i = 0; i < n; i++)
        play_note(instrument, hertz_of(notes[i]), level, data, count, 0, count - release, release, 1u + (uint32_t)i);
    kept_in(data, count);
    soft_end(data, count);
    return sound(data, count, RATE, alloc);
}

/* a note "A4" for 2 beats (values: name, length, in beats (1) or seconds (0), tempo, instrument) */
__declspec(dllexport) int alk_mu_note(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *name = text_of(values[0]);
    int midi = note_named(name, 4), instrument;
    if (midi < 0)
        return fail(problem, alloc, "\"%s\" isn't a note: a note is a letter from A to G, then # (sharp) or b (flat) "
                    "if it has one, then its octave: \"A4\", \"C#5\", \"Bb3\".", name);
    if (instrument_given(values[4], &instrument, problem, alloc)) return 1;
    int64_t count;
    if (length_in_samples(decimal(values[1]), values[2], decimal(values[3]), &count, "A note", problem, alloc))
        return 1;
    *answer = (int64_t)(intptr_t)notes_sound(&midi, 1, instrument, count, alloc);
    return 0;
}

/* a chord "C major" for 2 beats (as a note) */
__declspec(dllexport) int alk_mu_chord(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int notes[6], instrument;
    int n = chord_named(text_of(values[0]), notes);
    if (!n) return fail(problem, alloc, "\"%s\" isn't a chord. %s", text_of(values[0]), CHORD_HELP);
    if (instrument_given(values[4], &instrument, problem, alloc)) return 1;
    int64_t count;
    if (length_in_samples(decimal(values[1]), values[2], decimal(values[3]), &count, "A chord", problem, alloc))
        return 1;
    *answer = (int64_t)(intptr_t)notes_sound(notes, n, instrument, count, alloc);
    return 0;
}

/* --- tunes ------------------------------------------------------------------------------------------------------- */

typedef struct { int notes[6]; int count; double beats; } Step;  /* count 0: a rest */

/* A step's length after ':' ("2", "0.5", "1/2", "3/2"): beats, or a number at most 0 if it isn't one. */
static double beats_written(const char *s, const char *end) {
    char copy[32];
    size_t n = (size_t)(end - s);
    if (!n || n >= sizeof copy) return 0;
    memcpy(copy, s, n), copy[n] = 0;
    char *after;
    double top = strtod(copy, &after);
    if (*after == '/') {
        char *bottom_end;
        double bottom = strtod(after + 1, &bottom_end);
        if (*bottom_end || !(bottom > 0)) return 0;
        return top / bottom;
    }
    return *after ? 0 : top;
}

static const char *const TUNE_HELP = "A tune is notes with spaces between: \"C4 D4 E4\". After a note, ':' and a "
                                     "number of beats makes it longer or shorter (\"E4:2\", \"G4:0.5\", \"A4:1/2\"; "
                                     "the usual is 1); '-' is a rest (\"-:2\"); notes in square brackets are played "
                                     "together (\"[C4 E4 G4]:2\"), as is a chord's name (\"[A minor]\"); | marks a bar "
                                     "and changes nothing.";

/* The steps of a tune, written as TUNE_HELP says; how many (or -1, with the problem). */
static int64_t tune_steps(const char *tune, Step **steps, char **problem, Alloc alloc) {
    int64_t n = 0, room = 64;
    *steps = (Step *)malloc((size_t)room * sizeof(Step));
    const char *s = tune;
    for (;;) {
        while (*s == ' ' || *s == ',' || *s == '|' || *s == '\t' || *s == '\n' || *s == '\r') s++;
        if (!*s) break;
        const char *start = s, *base_end;
        Step step = {{0}, 0, 1.0};
        char piece[128];
        if (*s == '[') {
            const char *close = strchr(s, ']');
            if (!close) {
                fail(problem, alloc, "The tune has a '[' without a ']' after it. %s", TUNE_HELP);
                goto wrong;
            }
            size_t length = (size_t)(close - s - 1);
            if (length >= sizeof piece) length = sizeof piece - 1;
            memcpy(piece, s + 1, length), piece[length] = 0;
            base_end = close + 1;
            /* notes, each a note; or a chord's name */
            char copy[128];
            strcpy(copy, piece);
            int all_notes = 1;
            char *save = NULL;
            for (char *part = strtok_s(copy, " ", &save); part; part = strtok_s(NULL, " ", &save)) {
                int midi = note_named(part, 4);
                if (midi < 0 || step.count == 6) { all_notes = 0; break; }
                step.notes[step.count++] = midi;
            }
            if (!all_notes || !step.count) {
                step.count = chord_named(piece, step.notes);
                if (!step.count) {
                    fail(problem, alloc, "\"[%s]\" in the tune is neither notes nor a chord. %s", piece, CHORD_HELP);
                    goto wrong;
                }
            }
        } else {
            base_end = s;
            while (*base_end && *base_end != ' ' && *base_end != ':' && *base_end != ',' && *base_end != '|' &&
                   *base_end != '\t' && *base_end != '\n' && *base_end != '\r')
                base_end++;
            size_t length = (size_t)(base_end - s);
            if (length >= sizeof piece) length = sizeof piece - 1;
            memcpy(piece, s, length), piece[length] = 0;
            if (strcmp(piece, "-") && _stricmp(piece, "rest")) {
                int midi = note_named(piece, 4);
                if (midi < 0) {
                    fail(problem, alloc, "\"%s\" in the tune isn't a note. %s", piece, TUNE_HELP);
                    goto wrong;
                }
                step.notes[0] = midi, step.count = 1;
            }
        }
        s = base_end;
        if (*s == ':') {
            const char *length_end = ++s;
            while (*length_end && *length_end != ' ' && *length_end != ',' && *length_end != '|' &&
                   *length_end != '\t' && *length_end != '\n' && *length_end != '\r')
                length_end++;
            step.beats = beats_written(s, length_end);
            if (!(step.beats > 0) || step.beats > 64) {
                int shown = (int)(length_end - start);
                fail(problem, alloc, "\"%.*s\" in the tune doesn't say how many beats: write a number from 0 to 64 "
                     "after ':', like \"E4:2\" or \"E4:0.5\".", shown, start);
                goto wrong;
            }
            s = length_end;
        }
        if (n == MOST_EVENTS) {
            fail(problem, alloc, "The tune has more than %d notes and rests: make it in parts, and join them.",
                 MOST_EVENTS);
            goto wrong;
        }
        if (n == room) *steps = (Step *)realloc(*steps, (size_t)(room *= 2) * sizeof(Step));
        (*steps)[n++] = step;
    }
    if (!n) {
        fail(problem, alloc, "The tune is empty. %s", TUNE_HELP);
        goto wrong;
    }
    return n;
wrong:
    free(*steps);
    *steps = NULL;
    return -1;
}

/* a tune "C4 D4 E4:2" (values: the tune, tempo, instrument). Its length is all its beats; each note rings on a
   little into the next. */
__declspec(dllexport) int alk_mu_tune(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int instrument;
    if (instrument_given(values[2], &instrument, problem, alloc)) return 1;
    double tempo = decimal(values[1]);
    Step *steps;
    int64_t n = tune_steps(text_of(values[0]), &steps, problem, alloc);
    if (n < 0) return 1;
    double beats = 0;
    for (int64_t i = 0; i < n; i++) beats += steps[i].beats;
    int64_t count;
    if (length_in_samples(beats, 1, tempo, &count, "A tune", problem, alloc)) return free(steps), 1;
    float *data = new_samples(count, alloc);
    double at_beat = 0;
    int64_t ring = (int64_t)(TAILS[instrument] * RATE);
    for (int64_t i = 0; i < n; i++) {
        int64_t at = (int64_t)llround(at_beat * 60.0 / tempo * RATE);
        at_beat += steps[i].beats;
        int64_t until = (int64_t)llround(at_beat * 60.0 / tempo * RATE);
        int64_t held = until - at - (instrument == ORGAN || instrument == FLUTE || instrument == PLAIN ? ring : 0);
        if (held < 1) held = 1;
        double level = LEVEL / sqrt((double)(steps[i].count ? steps[i].count : 1));
        for (int k = 0; k < steps[i].count; k++)
            play_note(instrument, hertz_of(steps[i].notes[k]), level, data, count, at, held, ring,
                      (uint32_t)(i * 7 + k + 1));
    }
    free(steps);
    kept_in(data, count);
    soft_end(data, count);
    *answer = (int64_t)(intptr_t)sound(data, count, RATE, alloc);
    return 0;
}

/* --- rhythms ----------------------------------------------------------------------------------------------------- */

enum { KICK, SNARE, HIHAT, CLAP, DRUMS };
static const char *const DRUM_NAMES[] = {"drum", "kick", "snare", "hihat", "hat", "clap", NULL};
static const int DRUM_OF[] = {KICK, KICK, SNARE, HIHAT, HIHAT, CLAP};

static void hit(int drum, double level, float *out, int64_t count, int64_t at, uint32_t seed) {
    static const double lengths[DRUMS] = {0.45, 0.2, 0.07, 0.25};
    int64_t last = at + (int64_t)(lengths[drum] * RATE);
    if (last > count) last = count;
    double phase = 0, previous = 0;
    for (int64_t i = at; i < last; i++) {
        double t = (double)(i - at) / RATE, v;
        double white = noise(&seed), high = white - previous;
        previous = white;
        switch (drum) {
            case KICK:
                phase += 2 * PI * (48.0 + 110.0 * exp(-t * 28.0)) / RATE;
                v = 1.3 * sin(phase) * exp(-t * 7.5) * (t < 0.002 ? t / 0.002 : 1.0);
                break;
            case SNARE:
                v = 0.55 * high * exp(-t * 22.0) + 0.6 * sin(2 * PI * 185.0 * t) * exp(-t * 30.0);
                break;
            case HIHAT:
                v = 0.45 * high * exp(-t * 70.0);
                break;
            default: {  /* a clap: three quick bursts, then the room */
                double burst = fmod(t, 0.011) < 0.004 && t < 0.033 ? 1.0 : 0.0;
                v = 0.6 * high * (t < 0.033 ? burst : exp(-(t - 0.033) * 18.0));
            }
        }
        out[i] += (float)(level * v);
    }
}

/* a rhythm "k.h.s.h." (values: the pattern, tempo, the drum 'x' plays). Each letter or dot is half a beat: k a kick
   drum, s a snare, h a hi-hat, c a clap, x the drum named; a capital is played harder; . or - is a rest; spaces and |
   change nothing. */
__declspec(dllexport) int alk_mu_rhythm(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *pattern = text_of(values[0]), *drum_name = text_of(values[2]);
    double tempo = decimal(values[1]);
    int drum = -1;
    for (int i = 0; DRUM_NAMES[i]; i++)
        if (!strcmp(drum_name, DRUM_NAMES[i])) drum = DRUM_OF[i];
    if (drum < 0)
        return fail(problem, alloc, "\"%s\" isn't a drum here: the drums are the drum (a kick drum), snare, hihat "
                    "and clap.", drum_name);
    int64_t steps = 0;
    for (const char *c = pattern; *c; c++) {
        char low = (char)tolower((unsigned char)*c);
        if (strchr("kshcx.-", low)) steps++;
        else if (*c != ' ' && *c != '|')
            return fail(problem, alloc, "'%c' isn't part of a rhythm. Each letter or dot is half a beat: k a kick "
                        "drum, s a snare, h a hi-hat, c a clap, x the drum named (\"on the snare\"); a capital is "
                        "played harder; . or - is a rest: \"k.h.s.h.\".", *c);
    }
    if (!steps) return fail(problem, alloc, "The rhythm is empty: write it like \"k.h.s.h.\".");
    int64_t count;
    if (length_in_samples(steps / 2.0, 1, tempo, &count, "A rhythm", problem, alloc)) return 1;
    float *data = new_samples(count, alloc);
    int64_t step = 0;
    for (const char *c = pattern; *c; c++) {
        char low = (char)tolower((unsigned char)*c);
        if (!strchr("kshcx.-", low)) continue;
        int64_t at = (int64_t)llround(step * 0.5 * 60.0 / tempo * RATE);
        step++;
        int which = low == 'k' ? KICK : low == 's' ? SNARE : low == 'h' ? HIHAT : low == 'c' ? CLAP : low == 'x' ? drum
                                                                                                        : -1;
        if (which >= 0) hit(which, isupper((unsigned char)*c) ? 0.5 : 0.36, data, count, at, (uint32_t)(step * 31 + 7));
    }
    kept_in(data, count);
    soft_end(data, count);
    *answer = (int64_t)(intptr_t)sound(data, count, RATE, alloc);
    return 0;
}

/* --- fading ------------------------------------------------------------------------------------------------------ */

/* clip faded in over 1 second (values: the sound, seconds, out (1) or in (0)) */
__declspec(dllexport) int alk_mu_fade(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const Samples *s = samples_of(values[0]);
    double seconds = decimal(values[1]);
    int out = values[2] != 0;
    if (!(seconds > 0))
        return fail(problem, alloc, "A sound is faded over more than 0 seconds, but this is %g.", seconds);
    int64_t n = (int64_t)llround(seconds * (double)s->rate);
    if (n > s->count) n = s->count;
    float *data = new_samples(s->count, alloc);
    memcpy(data, s->data, (size_t)s->count * sizeof(float));
    for (int64_t i = 0; i < n; i++) {
        double gain = n > 1 ? (double)i / (double)(n - 1) : 1.0;  /* (0 at the very start of a fade in) */
        gain = gain * gain * (3.0 - 2.0 * gain);                  /* (eased, so it doesn't start or end with a jump) */
        if (out) data[s->count - 1 - i] *= (float)gain;
        else data[i] *= (float)gain;
    }
    *answer = (int64_t)(intptr_t)sound(data, s->count, s->rate, alloc);
    return 0;
}

/* --- hearing pitch and tempo ------------------------------------------------------------------------------------- */

#define WINDOW 1024     /* samples at 32,000 a second: 32 ms looked at, at each step */
#define HOP 512         /* 16 ms from one look to the next */
#define LOWEST 55.0     /* hertz: A1 */
#define HIGHEST 1600.0  /* hertz: about G6 */

/* The pitch of the sound at (YIN: how unlike itself the sound is a little later, at each delay), in hertz, or 0 if
   there is no clear pitch there. The sound is resampled to 32,000 a second first if it isn't. */
static double pitch_at(const float *x, int64_t at, int rate) {
    int shortest = (int)(rate / HIGHEST), longest = (int)(rate / LOWEST), window = WINDOW * rate / RATE;
    double *d = (double *)malloc((size_t)(longest + 2) * sizeof(double));
    double energy = 0;
    for (int j = 0; j < window; j++) energy += (double)x[at + j] * x[at + j];
    if (energy / window < 1e-6) return free(d), 0;  /* (quieter than -60 decibels: nothing to hear) */
    d[0] = 1;
    double running = 0;
    for (int tau = 1; tau <= longest + 1; tau++) {
        double sum = 0;
        for (int j = 0; j < window; j++) {
            double diff = (double)x[at + j] - x[at + j + tau];
            sum += diff * diff;
        }
        running += sum;
        d[tau] = running > 0 ? sum * tau / running : 1;
    }
    int best = -1, lowest = shortest;
    for (int tau = shortest; tau <= longest; tau++) {
        if (d[tau] < d[lowest]) lowest = tau;
        if (d[tau] < 0.15) {
            while (tau + 1 <= longest && d[tau + 1] < d[tau]) tau++;
            best = tau;
            break;
        }
    }
    /* (a voice through a laptop's microphone, cleaned of noise by Windows, is rarely that clean: the deepest dip
       will do if it is deep enough) */
    if (best < 0 && d[lowest] < 0.3 && lowest > shortest && lowest < longest) best = lowest;
    double hz = 0;
    if (best > 0) {
        double a = d[best - 1], b = d[best], c = d[best + 1], shift = 0;
        double bend = a - 2 * b + c;
        if (bend > 0) shift = 0.5 * (a - c) / bend;
        hz = rate / (best + shift);
    }
    free(d);
    return hz;
}

/* The pitch at each step of the sound (0 where there is none), and how many steps. */
static double *pitches(const Samples *s, int64_t *steps) {
    int window = WINDOW * (int)s->rate / RATE, hop = HOP * (int)s->rate / RATE, longest = (int)(s->rate / LOWEST) + 2;
    int64_t usable = s->count - window - longest;
    *steps = usable > 0 ? usable / hop + 1 : 0;
    double *found = (double *)malloc((size_t)(*steps > 0 ? *steps : 1) * sizeof(double));
    for (int64_t i = 0; i < *steps; i++) found[i] = pitch_at(s->data, i * hop, (int)s->rate);
    return found;
}

static int by_size(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return x < y ? -1 : x > y;
}

static void name_and_cents(double hz, char *name, size_t room, double *cents) {
    double midi = 69.0 + 12.0 * log2(hz / 440.0);
    int nearest = (int)lround(midi);
    if (nearest < 0) nearest = 0;
    if (nearest > 127) nearest = 127;
    name_of(nearest, name, room);
    *cents = hundredths((midi - nearest) * 100.0);
}

/* the pitch of clip: the pitch heard most of the time it is heard (fewer than a third of the sound's steps with a
   clear pitch, or fewer than three: none, 0 hertz and the note "") */
__declspec(dllexport) int alk_mu_pitch(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const Samples *s = samples_of(values[0]);
    int64_t steps, heard = 0;
    double *found = pitches(s, &steps);
    for (int64_t i = 0; i < steps; i++)
        if (found[i] > 0) found[heard++] = log2(found[i]);
    int64_t *r = record(PITCH_FIELDS, alloc);
    char name[16] = "";
    double hz = 0, cents = 0;
    if (heard >= 3 && heard * 3 >= steps) {
        qsort(found, (size_t)heard, sizeof(double), by_size);
        hz = pow(2.0, heard % 2 ? found[heard / 2] : 0.5 * (found[heard / 2 - 1] + found[heard / 2]));
        name_and_cents(hz, name, sizeof name, &cents);
    }
    free(found);
    r[P_HERTZ] = bits(hundredths(hz));
    r[P_NOTE] = (int64_t)(intptr_t)text(name, alloc);
    r[P_CENTS] = bits(cents);
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

/* the notes in clip: each note heard (a run of steps with the same nearest note, 64 ms or longer; a step or two of
   something else inside one doesn't end it), with its name, hertz, start and length (seconds) */
__declspec(dllexport) int alk_mu_notes(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const Samples *s = samples_of(values[0]);
    int64_t steps;
    double *found = pitches(s, &steps), seconds_each = (double)(HOP * (int)s->rate / RATE) / (double)s->rate;
    int *nearest = (int *)malloc((size_t)(steps > 0 ? steps : 1) * sizeof(int));
    for (int64_t i = 0; i < steps; i++)
        nearest[i] = found[i] > 0 ? (int)lround(69.0 + 12.0 * log2(found[i] / 440.0)) : -1;
    for (int64_t i = 1; i + 1 < steps; i++)  /* (a lone step unlike both sides takes theirs, if they agree) */
        if (nearest[i] != nearest[i - 1] && nearest[i - 1] == nearest[i + 1]) nearest[i] = nearest[i - 1];
    for (int64_t i = 1; i + 2 < steps; i++)  /* (and two) */
        if (nearest[i] != nearest[i - 1] && nearest[i + 1] != nearest[i - 1] && nearest[i - 1] == nearest[i + 2])
            nearest[i] = nearest[i + 1] = nearest[i - 1];
    List *notes = list(8, alloc);
    double *run = (double *)malloc((size_t)(steps > 0 ? steps : 1) * sizeof(double));
    for (int64_t i = 0; i < steps;) {
        int64_t j = i;
        while (j < steps && nearest[j] == nearest[i]) j++;
        if (nearest[i] >= 0 && j - i >= 4) {
            int64_t m = 0;
            for (int64_t k = i; k < j; k++)
                if (found[k] > 0) run[m++] = found[k];
            qsort(run, (size_t)m, sizeof(double), by_size);
            char name[16];
            name_of(nearest[i] < 0 ? 0 : nearest[i] > 127 ? 127 : nearest[i], name, sizeof name);
            int64_t *r = record(NOTE_FIELDS, alloc);
            r[N_NOTE] = (int64_t)(intptr_t)text(name, alloc);
            r[N_HERTZ] = bits(hundredths(m ? run[m / 2] : hertz_of(nearest[i])));
            r[N_START] = bits(hundredths((double)i * seconds_each));
            r[N_LENGTH] = bits(hundredths((double)(j - i) * seconds_each));
            push(notes, (int64_t)(intptr_t)r, alloc);
        }
        i = j;
    }
    free(run), free(nearest), free(found);
    *answer = (int64_t)(intptr_t)notes;
    return 0;
}

/* the tempo of clip: beats a minute, from how often the sound gets suddenly louder (its onsets), between 40 and 240,
   the likeliest near 120 when two are as good; 0 if there is no steady beat (or less than 2 seconds of sound) */
__declspec(dllexport) int alk_mu_tempo(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem, (void)alloc;
    const Samples *s = samples_of(values[0]);
    const int per_second = 200;  /* the onsets are looked for every 5 ms */
    int64_t hop = s->rate / per_second, frames = hop ? s->count / hop : 0;
    if (frames < 2 * per_second) return *answer = bits(0), 0;
    double *level = (double *)malloc((size_t)frames * sizeof(double)), *rise = (double *)calloc((size_t)frames, 8);
    for (int64_t f = 0; f < frames; f++) {
        double e = 0;
        for (int64_t j = 0; j < hop; j++) e += (double)s->data[f * hop + j] * s->data[f * hop + j];
        level[f] = log(1e-9 + e / (double)hop);
    }
    double mean = 0;
    for (int64_t f = 1; f < frames; f++) {
        double up = level[f] - level[f - 1];
        rise[f] = up > 0 ? up : 0;
        mean += rise[f];
    }
    mean /= (double)frames;
    for (int64_t f = 0; f < frames; f++) rise[f] -= mean;
    int shortest = 60 * per_second / 240, longest = 60 * per_second / 40;
    double *match = (double *)calloc((size_t)longest + 2, sizeof(double)), zero = 0;
    for (int64_t f = 0; f < frames; f++) zero += rise[f] * rise[f];
    for (int lag = shortest - 1; lag <= longest + 1; lag++) {
        double sum = 0;
        for (int64_t f = 0; f + lag < frames; f++) sum += rise[f] * rise[f + lag];
        match[lag] = sum / (double)(frames - lag);
    }
    int best = 0;
    double best_score = 0;
    for (int lag = shortest; lag <= longest; lag++) {
        double bpm = 60.0 * per_second / lag, octaves = log2(bpm / 120.0);
        double score = match[lag] * exp(-0.5 * octaves * octaves);
        if (match[lag] > match[lag - 1] && match[lag] >= match[lag + 1] && score > best_score)
            best_score = score, best = lag;
    }
    double bpm = 0;
    if (best && zero > 0 && match[best] / (zero / (double)frames) > 0.1) {
        double a = match[best - 1], b = match[best], c = match[best + 1], shift = 0, bend = a - 2 * b + c;
        if (bend < 0) shift = 0.5 * (a - c) / bend;
        bpm = 60.0 * per_second / (best + shift);
    }
    free(level), free(rise), free(match);
    *answer = bits(round(bpm * 10.0) / 10.0);
    return 0;
}

/* --- notes and hertz --------------------------------------------------------------------------------------------- */

/* the note of 440 hertz: the nearest note's name */
__declspec(dllexport) int alk_mu_note_of(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double hz = decimal(values[0]);
    if (!(hz >= 8.0) || hz > 12600.0)
        return fail(problem, alloc, "Notes go from about 8 to 12,600 hertz (C-1 to G9), but this is %g.", hz);
    char name[16];
    double cents;
    name_and_cents(hz, name, sizeof name, &cents);
    *answer = (int64_t)(intptr_t)text(name, alloc);
    return 0;
}

/* the frequency of the note "A4": in hertz */
__declspec(dllexport) int alk_mu_frequency_of(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int midi = note_named(text_of(values[0]), 4);
    if (midi < 0)
        return fail(problem, alloc, "\"%s\" isn't a note: a note is a letter from A to G, then # (sharp) or b (flat) "
                    "if it has one, then its octave: \"A4\", \"C#5\", \"Bb3\".", text_of(values[0]));
    *answer = bits(hundredths(hertz_of(midi)));
    return 0;
}
