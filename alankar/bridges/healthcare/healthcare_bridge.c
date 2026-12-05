/* The healthcare pillar's side of a program: heart signals (ECGs) read from the standard formats, the beats in
   them, the heart rate, and the beats that look irregular. Each is one bridge call:
       int alk_hc_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Records are made with alloc, a field in each 8 bytes (text as char *, decimals as double bits), and lists as
   {length, capacity, items}.

   This is an educational tool, not a medical device: the beats it finds and the ones it marks as irregular are
   estimates for learning and prototypes, never a diagnosis.

   Formats read:
     WFDB (PhysioNet's): NAME.hea, the header, says how NAME.dat holds the samples (formats 212, 16, 61 and 80
         are read); NAME.atr, if it is there, holds the beats someone marked (MIT annotation format)
     EDF and EDF+ (European Data Format): the first signal labelled ECG or EKG (or else the first that isn't
         annotations), in the units its header gives (microvolts and volts become millivolts)

   Finding beats (Pan and Tompkins, 1985): the signal is band-passed (5 to 15 hertz, forwards and backwards so
   nothing is delayed), differentiated, squared and averaged over 150 milliseconds; a peak of that is a beat when it
   is above a threshold that follows the signal's own beats and noise, at least 200 milliseconds after the last
   (a peak within 360 milliseconds that rises only half as steeply is a T wave, not a beat); after a gap of more than
   1.66 times the usual interval, the gap is searched again with half the threshold. Each beat's time is its R
   wave's peak in the signal itself.

   A beat looks irregular when it is
     early       it comes less than 85% of the usual interval after the one before (the usual: the median of the
                 sixteen intervals around it)
     after a long pause   more than 1.6 times the usual interval after the one before
     an unusual shape     its waveform is unlike the signal's usual beat (correlation under 0.8 with the median
                          of the beats that aren't early)
     wide        its QRS complex lasts more than 1.3 times as long as the usual beat's, and over 100 milliseconds */

#define WIN32_LEAN_AND_MEAN
#ifdef _WIN32
#include <windows.h>
#endif

#include <ctype.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "healthcare.h"

#define PI 3.14159265358979323846

/* --- giving answers ------------------------------------------------------------------------------------------- */

enum { H_LENGTH, H_RATE, H_LEADS, H_LEAD, H_SAMPLES, HEART_FIELDS };
enum { B_TIME, B_INTERVAL, B_RATE, B_WIDTH, B_IRREGULAR, B_WHY, BEAT_FIELDS };
enum { M_TIME, M_LABEL, M_MEANING, MARK_FIELDS };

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
    char said[900];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text(said, alloc);
    return 1;
}

static HcSignal *signal_of(int64_t value) {
    const int64_t *r = (const int64_t *)(intptr_t)value;
    return (HcSignal *)(intptr_t)r[H_SAMPLES];
}

/* A heart signal record around these samples (mv made with malloc: the signal keeps them for the program's life,
   as a program keeps a sound's). */
static int64_t *heart(HcSignal *s, int64_t leads, Alloc alloc) {
    int64_t *r = record(HEART_FIELDS, alloc);
    r[H_LENGTH] = bits(s->rate > 0 ? (double)s->count / s->rate : 0);
    r[H_RATE] = bits(s->rate);
    r[H_LEADS] = leads;
    r[H_LEAD] = (int64_t)(intptr_t)text(s->lead, alloc);
    r[H_SAMPLES] = (int64_t)(intptr_t)s;
    return r;
}

static HcSignal *new_signal(int64_t count, double rate) {
    HcSignal *s = (HcSignal *)calloc(1, sizeof *s);
    s->count = count;
    s->rate = rate;
    s->mv = (float *)calloc(count ? (size_t)count : 1, sizeof(float));
    if (!s->mv) {
        free(s);
        return NULL;
    }
    return s;
}

/* --- reading files ------------------------------------------------------------------------------------------ */

static unsigned char *read_all(const char *path, int64_t *size) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    _fseeki64(f, 0, SEEK_END);
    int64_t n = _ftelli64(f);
    _fseeki64(f, 0, SEEK_SET);
    unsigned char *data = (unsigned char *)malloc(n > 0 ? (size_t)n : 1);
    if (data && n > 0 && fread(data, 1, (size_t)n, f) != (size_t)n) {
        free(data);
        data = NULL;
    }
    fclose(f);
    *size = n;
    return data;
}

static const char *extension(const char *path) {
    const char *dot = strrchr(path, '.'), *slash = strrchr(path, '/'), *back = strrchr(path, '\\');
    if (back > slash) slash = back;
    return dot && (!slash || dot > slash) ? dot : "";
}

static int same_text(const char *a, const char *b) { return _stricmp(a, b) == 0; }

/* The beat annotation codes of the MIT format, by number, and what each means. */
static const char *CODES[] = {"", "N", "L", "R", "a", "V", "F", "J", "A", "S", "E", "j", "/", "Q", "~", "", "|", "",
                              "s", "T", "*", "D", "\"", "=", "p", "B", "^", "t", "+", "u", "?", "!", "[", "]", "e",
                              "n", "@", "x", "f", "(", ")", "r"};
static const char *BEAT_LABELS = "NLRaVFJASEj/Qenf";

const char *hc_mark_meaning(const char *label) {
    static const struct { const char *label, *meaning; } M[] = {
        {"N", "normal beat"}, {"L", "left bundle branch block beat"}, {"R", "right bundle branch block beat"},
        {"a", "aberrated atrial premature beat"}, {"V", "premature ventricular contraction"},
        {"F", "fusion of ventricular and normal beat"}, {"J", "nodal (junctional) premature beat"},
        {"A", "atrial premature beat"}, {"S", "supraventricular premature beat"}, {"E", "ventricular escape beat"},
        {"j", "nodal (junctional) escape beat"}, {"/", "paced beat"}, {"Q", "unclassifiable beat"},
        {"e", "atrial escape beat"}, {"n", "supraventricular escape beat"}, {"f", "fusion of paced and normal beat"}};
    for (size_t i = 0; i < sizeof M / sizeof M[0]; i++)
        if (strcmp(M[i].label, label) == 0) return M[i].meaning;
    return "beat";
}

/* NAME.atr's beats (MIT annotation format: 16-bit words, the code in the top 6 bits, the samples since the last
   annotation in the bottom 10; SKIP (59) carries a longer gap; AUX (63) a note; 60 to 62 change numbers). */
static void read_marks(HcSignal *s, const char *path) {
    int64_t size = 0;
    unsigned char *data = read_all(path, &size);
    if (!data) return;
    int64_t capacity = 1024, at = 0;
    s->marks = (HcMark *)malloc(capacity * sizeof(HcMark));
    for (int64_t i = 0; i + 1 < size;) {
        unsigned word = data[i] | (data[i + 1] << 8);
        i += 2;
        unsigned code = word >> 10, gap = word & 0x3FF;
        if (code == 0 && gap == 0) break;
        if (code == 59) {  /* SKIP: the next four bytes, the high word first */
            if (i + 4 > size) break;
            int32_t longer = (int32_t)(((uint32_t)(data[i] | (data[i + 1] << 8)) << 16) | (data[i + 2] | (data[i + 3] << 8)));
            at += longer;
            i += 4;
            continue;
        }
        if (code == 63) {  /* AUX: a note of gap bytes, padded to a whole word */
            i += gap + (gap & 1);
            continue;
        }
        if (code >= 60) continue;
        at += gap;
        const char *label = code < sizeof CODES / sizeof CODES[0] ? CODES[code] : "";
        if (!*label || !strchr(BEAT_LABELS, label[0])) continue;
        if (s->mark_count == capacity) {
            capacity *= 2;
            s->marks = (HcMark *)realloc(s->marks, capacity * sizeof(HcMark));
        }
        HcMark *m = &s->marks[s->mark_count++];
        m->time = at / s->rate;
        snprintf(m->label, sizeof m->label, "%s", label);
    }
    free(data);
}

static int read_wfdb(const char *path, int64_t **made, char **problem, Alloc alloc) {
    char base[MAX_PATH], header[MAX_PATH];
    snprintf(base, sizeof base, "%s", path);
    char *dot = (char *)extension(base);
    if (*dot) *dot = 0;
    snprintf(header, sizeof header, "%s.hea", base);
    FILE *f = fopen(header, "r");
    if (!f) return fail(problem, alloc, "There is no heart signal \"%s\": its header, %s, isn't there.", path, header);
    char line[1024];
    int signals = 0;
    double rate = 250;
    int64_t samples = 0;
    char file[260] = "", lead[32] = "";
    int format = 0, fmt_seen = 0;
    double gain = 200, baseline = 0;
    int got_record = 0, lead_count = 0;
    double gains[64], baselines[64];
    int formats[64];
    char leads[64][32];
    while (fgets(line, sizeof line, f)) {
        char *p = line;
        while (*p == ' ' || *p == '\t') p++;
        if (*p == '#' || *p == '\n' || *p == '\r' || !*p) continue;
        if (!got_record) {
            char name[260];
            char fs[64] = "";
            long long n = 0;
            int got = sscanf(p, "%259s %d %63s %lld", name, &signals, fs, &n);
            if (got < 2 || signals < 1 || signals > 64) {
                fclose(f);
                return fail(problem, alloc, "%s isn't a WFDB header Alankar can read: its first line should name the "
                            "record, then say how many signals it has.", header);
            }
            if (got >= 3) rate = atof(fs);
            if (got >= 4) samples = n;
            got_record = 1;
            continue;
        }
        if (lead_count >= signals) break;
        char fname[260], fmt[32], gainword[64] = "200";
        int bits_word = 12, zero = 0, first = 0, checksum = 0, block = 0;
        char desc[256] = "";
        int got = sscanf(p, "%259s %31s %63s %d %d %d %d %d %255[^\r\n]", fname, fmt, gainword, &bits_word, &zero,
                         &first, &checksum, &block, desc);
        if (got < 2) break;
        int this_format = atoi(fmt);
        double g = atof(gainword);
        double b = zero;
        char *paren = strchr(gainword, '(');
        if (paren) b = atof(paren + 1);
        else if (got < 5) b = 0;
        char *units = strchr(gainword, '/');
        if (g == 0) g = 200;
        if (units && (same_text(units + 1, "uV") || same_text(units + 1, "microvolts"))) g *= 1000;
        else if (units && same_text(units + 1, "V")) g /= 1000;
        if (lead_count == 0) snprintf(file, sizeof file, "%s", fname);
        gains[lead_count] = g;
        baselines[lead_count] = b;
        formats[lead_count] = this_format;
        snprintf(leads[lead_count], 32, "%s", got >= 9 && desc[0] ? desc : "ECG");
        if (got < 9) snprintf(leads[lead_count], 32, "lead %d", lead_count + 1);
        lead_count++;
    }
    fclose(f);
    (void)format, (void)fmt_seen, (void)gain, (void)baseline, (void)lead;
    if (lead_count == 0) return fail(problem, alloc, "%s names no signals.", header);
    for (int i = 1; i < lead_count; i++)
        if (formats[i] != formats[0])
            return fail(problem, alloc, "%s keeps its signals in different formats; Alankar reads them when all are "
                        "the same.", header);
    format = formats[0];
    if (format != 212 && format != 16 && format != 61 && format != 80)
        return fail(problem, alloc, "%s keeps its samples in WFDB format %d; Alankar reads formats 212, 16, 61 and 80.",
                    header, format);
    /* the samples' file, beside the header */
    char data_path[MAX_PATH];
    const char *slash = strrchr(base, '/'), *back = strrchr(base, '\\');
    if (back > slash) slash = back;
    snprintf(data_path, sizeof data_path, "%.*s%s", slash ? (int)(slash - base + 1) : 0, base, file);
    int64_t size = 0;
    unsigned char *data = read_all(data_path, &size);
    if (!data) return fail(problem, alloc, "The heart signal's samples, %s, aren't there.", data_path);
    int64_t frames;
    if (format == 212) frames = size * 2 / 3 / lead_count;
    else if (format == 80) frames = size / lead_count;
    else frames = size / 2 / lead_count;
    if (samples > 0 && samples < frames) frames = samples;
    HcSignal *s = new_signal(frames, rate);
    if (!s) {
        free(data);
        return fail(problem, alloc, "There isn't enough memory for %s.", data_path);
    }
    snprintf(s->lead, sizeof s->lead, "%s", leads[0]);
    /* only the first lead is kept: walk the samples in order, keeping every lead_count-th */
    int64_t index = 0;
    double g = gains[0], b = baselines[0];
    if (format == 212) {
        for (int64_t i = 0; i + 2 < size && index < frames * lead_count; i += 3) {
            int v0 = data[i] | ((data[i + 1] & 0x0F) << 8);
            int v1 = data[i + 2] | ((data[i + 1] & 0xF0) << 4);
            if (v0 > 2047) v0 -= 4096;
            if (v1 > 2047) v1 -= 4096;
            int both[2] = {v0, v1};
            for (int k = 0; k < 2 && index < frames * lead_count; k++, index++)
                if (index % lead_count == 0) s->mv[index / lead_count] = (float)((both[k] - b) / g);
        }
    } else {
        for (int64_t f2 = 0; f2 < frames; f2++) {
            int64_t i = f2 * lead_count;
            int v;
            if (format == 80) v = (int)data[i] - 128;
            else if (format == 16) v = (int16_t)(data[2 * i] | (data[2 * i + 1] << 8));
            else v = (int16_t)((data[2 * i] << 8) | data[2 * i + 1]);
            s->mv[f2] = (float)((v - b) / g);
        }
    }
    free(data);
    char marks[MAX_PATH];
    snprintf(marks, sizeof marks, "%s.atr", base);
    read_marks(s, marks);
    *made = heart(s, lead_count, alloc);
    return 0;
}

static void field(const unsigned char *h, int at, int size, char *out) {
    memcpy(out, h + at, size);
    out[size] = 0;
    for (int i = size - 1; i >= 0 && out[i] == ' '; i--) out[i] = 0;
}

static int read_edf(const char *path, int64_t **made, char **problem, Alloc alloc) {
    int64_t size = 0;
    unsigned char *data = read_all(path, &size);
    if (!data) return fail(problem, alloc, "There is no heart signal \"%s\".", path);
    char word[96];
    if (size < 256) {
        free(data);
        return fail(problem, alloc, "%s is too short to be an EDF file.", path);
    }
    field(data, 184, 8, word);
    int header_bytes = atoi(word);
    field(data, 236, 8, word);
    long long records = atoll(word);
    field(data, 244, 8, word);
    double duration = atof(word);
    field(data, 252, 4, word);
    int ns = atoi(word);
    if (ns < 1 || ns > 512 || header_bytes != 256 + ns * 256 || size < header_bytes || duration <= 0) {
        free(data);
        return fail(problem, alloc, "%s isn't an EDF file Alankar can read (its header doesn't add up).", path);
    }
    const unsigned char *h = data + 256;
    int chosen = -1;
    int64_t per_record = 0;
    int counts[512];
    for (int i = 0; i < ns; i++) {
        field(h + 216 * ns, i * 8, 8, word);
        counts[i] = atoi(word);
        per_record += counts[i];
    }
    for (int pass = 0; pass < 2 && chosen < 0; pass++)
        for (int i = 0; i < ns && chosen < 0; i++) {
            char label[17];
            field(h, i * 16, 16, label);
            for (char *c = label; *c; c++) *c = (char)toupper((unsigned char)*c);
            if (strstr(label, "ANNOTATIONS")) continue;
            if (pass == 1 || strstr(label, "ECG") || strstr(label, "EKG")) chosen = i;
        }
    if (chosen < 0) {
        free(data);
        return fail(problem, alloc, "%s holds no signal but annotations.", path);
    }
    if (records < 0) records = (size - header_bytes) / (per_record * 2);
    char label[17], units[9];
    field(h, chosen * 16, 16, label);
    field(h + 96 * ns, chosen * 8, 8, units);
    field(h + 104 * ns, chosen * 8, 8, word);
    double pmin = atof(word);
    field(h + 112 * ns, chosen * 8, 8, word);
    double pmax = atof(word);
    field(h + 120 * ns, chosen * 8, 8, word);
    double dmin = atof(word);
    field(h + 128 * ns, chosen * 8, 8, word);
    double dmax = atof(word);
    double scale = dmax != dmin ? (pmax - pmin) / (dmax - dmin) : 1;
    double to_mv = 1;
    if (same_text(units, "uV")) to_mv = 0.001;
    else if (same_text(units, "V")) to_mv = 1000;
    int64_t offset_in_record = 0;
    for (int i = 0; i < chosen; i++) offset_in_record += counts[i];
    int64_t n = counts[chosen];
    if ((int64_t)header_bytes + records * per_record * 2 > size) records = (size - header_bytes) / (per_record * 2);
    HcSignal *s = new_signal(records * n, n / duration);
    if (!s) {
        free(data);
        return fail(problem, alloc, "There isn't enough memory for %s.", path);
    }
    snprintf(s->lead, sizeof s->lead, "%s", label);
    for (int64_t r = 0; r < records; r++) {
        const unsigned char *at = data + header_bytes + (r * per_record + offset_in_record) * 2;
        for (int64_t i = 0; i < n; i++) {
            int16_t v = (int16_t)(at[2 * i] | (at[2 * i + 1] << 8));
            s->mv[r * n + i] = (float)(((v - dmin) * scale + pmin) * to_mv);
        }
    }
    free(data);
    int leads = 0;
    for (int i = 0; i < ns; i++) {
        char l[17];
        field(h, i * 16, 16, l);
        if (!strstr(l, "Annotations")) leads++;
    }
    *made = heart(s, leads, alloc);
    return 0;
}

__declspec(dllexport) int alk_hc_load(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = (const char *)(intptr_t)values[0];
    const char *ext = extension(path);
    int64_t *made = NULL;
    int failed;
    if (same_text(ext, ".edf")) failed = read_edf(path, &made, problem, alloc);
    else if (!*ext || same_text(ext, ".hea") || same_text(ext, ".dat") || same_text(ext, ".atr"))
        failed = read_wfdb(path, &made, problem, alloc);
    else
        return fail(problem, alloc, "Alankar reads heart signals from WFDB records (NAME.hea with NAME.dat) and EDF "
                    "files (.edf), not \"%s\".", path);
    if (failed) return 1;
    *answer = (int64_t)(intptr_t)made;
    return 0;
}

/* --- made-up heart signals, for tests and learning --------------------------------------------------------------- */

typedef struct { double at, height, width; } Wave;  /* seconds after the beat's start, millivolts, seconds */

static uint64_t chance_state = 88172645463325252ULL;
static double chance(void) {  /* xorshift64*: the same every run */
    chance_state ^= chance_state >> 12;
    chance_state ^= chance_state << 25;
    chance_state ^= chance_state >> 27;
    return (double)((chance_state * 2685821657736338717ULL) >> 11) / 9007199254740992.0;
}

/* A heart signal made of P, Q, R, S and T waves (each a bell curve), at a steady rate; with every, every so many
   beats is an early, wide, unusually shaped one (as a premature ventricular contraction looks), followed by a
   longer pause. A little noise and a slow wander of the baseline make it like a recording. */
__declspec(dllexport) int alk_hc_made_up(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double bpm = decimal(values[0]), seconds = decimal(values[1]);
    int64_t every = values[2];
    if (!(bpm >= 20 && bpm <= 250)) return fail(problem, alloc, "A heart rate of %g beats a minute can't be made up: "
                                                "give 20 to 250.", bpm);
    if (!(seconds > 0 && seconds <= 24 * 3600)) return fail(problem, alloc, "A made-up heart signal lasts more than "
                                                           "0 seconds and at most a day, not %g.", seconds);
    if (every < 0 || every == 1) return fail(problem, alloc, "An early beat every %lld beats can't be made: give 2 or "
                                             "more.", (long long)every);
    const double rate = 360;
    int64_t count = (int64_t)(seconds * rate);
    HcSignal *s = new_signal(count, rate);
    if (!s) return fail(problem, alloc, "There isn't enough memory for that heart signal.");
    snprintf(s->lead, sizeof s->lead, "made up");
    chance_state = 88172645463325252ULL;
    static const Wave normal[] = {{-0.20, 0.15, 0.025}, {-0.035, -0.10, 0.010}, {0, 1.20, 0.012},
                                  {0.035, -0.25, 0.012}, {0.26, 0.30, 0.045}};
    static const Wave early[] = {{-0.02, -0.25, 0.025}, {0.025, 1.40, 0.030}, {0.09, -0.40, 0.030},
                                 {0.30, -0.45, 0.060}};
    double period = 60.0 / bpm, t = 0.4;
    int64_t beat = 0;
    while (t < seconds + 1) {
        beat++;
        int is_early = every > 0 && beat % every == 0;
        double at = is_early ? t - 0.35 * period : t;  /* an early beat comes 65% of the way through the interval */
        const Wave *w = is_early ? early : normal;
        int waves = is_early ? 4 : 5;
        for (int k = 0; k < waves; k++) {
            double centre = at + w[k].at, spread = w[k].width;
            int64_t from = (int64_t)((centre - 5 * spread) * rate), to = (int64_t)((centre + 5 * spread) * rate);
            if (from < 0) from = 0;
            if (to > count) to = count;
            for (int64_t i = from; i < to; i++) {
                double x = (i / rate - centre) / spread;
                s->mv[i] += (float)(w[k].height * exp(-0.5 * x * x));
            }
        }
        t += period;  /* (after an early beat, the next comes on time: the pause after it is longer) */
    }
    for (int64_t i = 0; i < count; i++) {
        double time = i / rate;
        s->mv[i] += (float)(0.08 * sin(2 * PI * 0.25 * time) + 0.015 * (chance() * 2 - 1));
    }
    *answer = (int64_t)(intptr_t)heart(s, 1, alloc);
    return 0;
}

/* --- finding beats -------------------------------------------------------------------------------------------- */

typedef struct { double b0, b1, b2, a1, a2; } Biquad;

static Biquad butterworth(double cutoff, double rate, int high) {
    double w = tan(PI * cutoff / rate), q = sqrt(2.0), n = 1 / (1 + q * w + w * w);
    Biquad f;
    if (high) {
        f.b0 = n, f.b1 = -2 * n, f.b2 = n;
    } else {
        f.b0 = w * w * n, f.b1 = 2 * f.b0, f.b2 = f.b0;
    }
    f.a1 = 2 * (w * w - 1) * n;
    f.a2 = (1 - q * w + w * w) * n;
    return f;
}

static void run_filter(Biquad f, double *x, int64_t n, int backwards) {
    double x1 = 0, x2 = 0, y1 = 0, y2 = 0;
    int64_t first = backwards ? n - 1 : 0;
    x1 = x2 = x[first], y1 = y2 = (f.b0 + f.b1 + f.b2) / (1 + f.a1 + f.a2) * x[first];  /* (start settled) */
    for (int64_t k = 0; k < n; k++) {
        int64_t i = backwards ? n - 1 - k : k;
        double y = f.b0 * x[i] + f.b1 * x1 + f.b2 * x2 - f.a1 * y1 - f.a2 * y2;
        x2 = x1, x1 = x[i], y2 = y1, y1 = y;
        x[i] = y;
    }
}

static void zero_phase(Biquad f, double *x, int64_t n) {
    run_filter(f, x, n, 0);
    run_filter(f, x, n, 1);
}

static int by_value(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static double median(double *x, int64_t n) {  /* (sorts x) */
    if (n <= 0) return 0;
    qsort(x, (size_t)n, sizeof(double), by_value);
    return n % 2 ? x[n / 2] : (x[n / 2 - 1] + x[n / 2]) / 2;
}

double hc_rate_of(const HcBeat *beats, int64_t count) {
    if (count < 2) return 0;
    double *gaps = (double *)malloc((size_t)(count - 1) * sizeof(double));
    for (int64_t i = 1; i < count; i++) gaps[i - 1] = beats[i].time - beats[i - 1].time;
    double m = median(gaps, count - 1);
    free(gaps);
    return m > 0 ? 60.0 / m : 0;
}

static void find_beats(HcSignal *s) {
    int64_t n = s->count;
    double fs = s->rate;
    s->found = 1;
    s->beat_count = 0;
    if (n < fs) return;  /* (less than a second: nothing to find) */
    double *band = (double *)malloc(n * sizeof(double)), *flat = (double *)malloc(n * sizeof(double));
    double *energy = (double *)malloc(n * sizeof(double));
    for (int64_t i = 0; i < n; i++) band[i] = flat[i] = s->mv[i];
    zero_phase(butterworth(5, fs, 1), band, n);
    zero_phase(butterworth(15, fs, 0), band, n);
    zero_phase(butterworth(0.5, fs, 1), flat, n);  /* the signal without its wandering baseline */
    /* the slope, squared, averaged over 150 milliseconds (centred, so it isn't delayed) */
    double *slope = (double *)malloc(n * sizeof(double));
    for (int64_t i = 0; i < n; i++) {
        double d = (i + 1 < n ? band[i + 1] : band[i]) - (i > 0 ? band[i - 1] : band[i]);
        slope[i] = d * d;
    }
    int64_t half = (int64_t)(0.075 * fs);
    double sum = 0;
    for (int64_t i = 0; i < n + half; i++) {
        if (i < n) sum += slope[i];
        if (i - 2 * half - 1 >= 0) sum -= slope[i - 2 * half - 1];
        if (i - half >= 0) energy[i - half] = sum / (2 * half + 1);
    }
    /* candidate peaks: the highest point of the energy in each stretch of 200 milliseconds around it */
    int64_t refractory = (int64_t)(0.2 * fs), capacity = n / refractory + 16, peaks = 0;
    int64_t *peak = (int64_t *)malloc(capacity * sizeof(int64_t));
    for (int64_t i = 1; i + 1 < n; i++) {
        if (energy[i] <= energy[i - 1] || energy[i] < energy[i + 1]) continue;
        if (peaks && i - peak[peaks - 1] < refractory) {
            if (energy[i] > energy[peak[peaks - 1]]) peak[peaks - 1] = i;
            continue;
        }
        if (peaks < capacity) peak[peaks++] = i;
    }
    /* thresholds, learned from the first two seconds and then from the beats and noise found */
    double top = 0, mean = 0;
    int64_t learn = (int64_t)(2 * fs) < n ? (int64_t)(2 * fs) : n;
    for (int64_t i = 0; i < learn; i++) {
        if (energy[i] > top) top = energy[i];
        mean += energy[i];
    }
    double spk = 0.25 * top, npk = 0.5 * mean / learn;
    int64_t *qrs = (int64_t *)malloc((peaks + 1) * sizeof(int64_t)), found = 0;
    double *slopes = (double *)malloc((peaks + 1) * sizeof(double));
    double rr[8] = {0};
    int rr_count = 0;
    int64_t searched_to = -1;
    for (int64_t k = 0; k < peaks; k++) {
        int64_t i = peak[k];
        double thr = npk + 0.25 * (spk - npk);
        double steepest = 0;
        for (int64_t j = i - half > 0 ? i - half : 0; j < i + half && j < n; j++)
            if (slope[j] > steepest) steepest = slope[j];
        int beat = energy[i] > thr;
        if (beat && found && i - qrs[found - 1] < (int64_t)(0.36 * fs) && steepest < 0.5 * slopes[found - 1])
            beat = 0;  /* a T wave */
        if (beat) {
            /* first, a gap long enough that a beat was missed in it: look again with half the threshold */
            if (found && rr_count) {
                double usual = 0;
                for (int r = 0; r < rr_count; r++) usual += rr[r];
                usual /= rr_count;
                if (i - qrs[found - 1] > 1.66 * usual * fs) {
                    int64_t best = -1;
                    for (int64_t m = 0; m < k; m++) {
                        int64_t c = peak[m];
                        if (c <= qrs[found - 1] + refractory || c >= i - refractory || c <= searched_to) continue;
                        if (energy[c] > thr / 2 && (best < 0 || energy[c] > energy[best])) best = c;
                    }
                    if (best >= 0) {
                        slopes[found] = steepest;
                        qrs[found++] = best;
                        spk = 0.25 * energy[best] + 0.75 * spk;
                    }
                }
            }
            if (found) {  /* the last eight intervals, the newest first */
                memmove(rr + 1, rr, 7 * sizeof(double));
                rr[0] = (i - qrs[found - 1]) / fs;
                if (rr_count < 8) rr_count++;
            }
            slopes[found] = steepest;
            qrs[found++] = i;
            spk = 0.125 * energy[i] + 0.875 * spk;
            searched_to = i;
        } else {
            npk = 0.125 * energy[i] + 0.875 * npk;
        }
    }
    /* each beat's time: its R wave's peak, the largest swing of the signal near the energy's peak */
    s->beats = (HcBeat *)calloc(found ? (size_t)found : 1, sizeof(HcBeat));
    int64_t reach_r = (int64_t)(0.1 * fs), w = (int64_t)(0.08 * fs), last_off = -1;
    for (int64_t b = 0; b < found; b++) {
        int64_t c = qrs[b], best = c;
        for (int64_t j = c - reach_r; j <= c + reach_r; j++)
            if (j >= 0 && j < n && fabs(band[j]) > fabs(band[best])) best = j;
        int64_t r = best;
        for (int64_t j = best - w / 2; j <= best + w / 2; j++)
            if (j >= 0 && j < n && fabs(flat[j]) > fabs(flat[r])) r = j;
        /* how long the QRS lasts: where the band-passed signal falls below a fifth of its peak, either side */
        double edge = 0.2 * fabs(band[best]);
        int64_t on = best, off = best, reach = (int64_t)(0.15 * fs);
        while (on > 0 && best - on < reach && fabs(band[on]) > edge) on--;
        while (off + 1 < n && off - best < reach && fabs(band[off]) > edge) off++;
        int64_t quiet = (int64_t)(0.02 * fs);  /* (a dip between the Q, R and S waves isn't the end) */
        for (int again = 1; again;) {
            again = 0;
            for (int64_t j = on - 1; j >= on - quiet && j > 0 && best - j < reach; j--)
                if (fabs(band[j]) > edge) { on = j, again = 1; break; }
            for (int64_t j = off + 1; j <= off + quiet && j < n && j - best < reach; j++)
                if (fabs(band[j]) > edge) { off = j, again = 1; break; }
            while (again && on > 0 && best - on < reach && fabs(band[on]) > edge) on--;
            while (again && off + 1 < n && off - best < reach && fabs(band[off]) > edge) off++;
        }
        /* one found within 240 milliseconds of the last (or, after a wide beat, within its width and 100 more), or
           inside the last one's QRS complex, is the same beat (a wide beat's deep S wave can look like another):
           the larger swing is kept */
        if (s->beat_count) {
            int64_t before_r = (int64_t)(s->beats[s->beat_count - 1].time * fs + 0.5);
            double apart = fmax(0.24, s->beats[s->beat_count - 1].width / 1000 + 0.1);
            if (r - before_r < (int64_t)(apart * fs) || on <= last_off) {
                if (fabs(flat[r]) <= fabs(flat[before_r])) continue;
                s->beat_count--;
            }
        }
        last_off = off;
        HcBeat *beat = &s->beats[s->beat_count++];
        memset(beat, 0, sizeof *beat);
        beat->time = r / fs;
        beat->width = (off - on) * 1000.0 / fs;
    }
    free(qrs), free(slopes), free(peak), free(slope), free(energy), free(band);
    int64_t count = s->beat_count;
    for (int64_t b = 1; b < count; b++) s->beats[b].interval = s->beats[b].time - s->beats[b - 1].time;
    /* which look irregular: early, after a long pause, an unusual shape, wide */
    double *usual = (double *)calloc(count ? (size_t)count : 1, sizeof(double)), around[17];
    for (int64_t b = 1; b < count; b++) {
        int m = 0;
        for (int64_t j = b - 8; j <= b + 8; j++)
            if (j >= 1 && j < count) around[m++] = s->beats[j].interval;
        usual[b] = median(around, m);
    }
    int *early = (int *)calloc(count ? (size_t)count : 1, sizeof(int));
    for (int64_t b = 1; b < count; b++) early[b] = s->beats[b].interval < 0.85 * usual[b];
    /* the usual beat: the median, sample by sample, of the beats that aren't early (from 250 ms before to 400 ms
       after the R wave); then each beat is compared with it */
    int64_t before = (int64_t)(0.25 * fs), after = (int64_t)(0.4 * fs), span = before + after;
    int64_t *chosen = (int64_t *)malloc((count + 1) * sizeof(int64_t)), picked = 0;
    for (int64_t b = 0; b < count; b++) {
        int64_t r = (int64_t)(s->beats[b].time * fs + 0.5);
        if (!early[b] && r - before >= 0 && r + after < n) chosen[picked++] = b;
    }
    double *shape = (double *)calloc((size_t)span, sizeof(double));
    double *column = (double *)malloc((picked + 1) * sizeof(double));
    int64_t stride = picked > 400 ? picked / 400 : 1;  /* (a few hundred beats make a steady median) */
    for (int64_t j = 0; j < span; j++) {
        int64_t m = 0;
        for (int64_t c = 0; c < picked; c += stride) {
            int64_t r = (int64_t)(s->beats[chosen[c]].time * fs + 0.5);
            column[m++] = flat[r - before + j];
        }
        shape[j] = median(column, m);
    }
    double shape_mean = 0, shape_size = 0;
    for (int64_t j = 0; j < span; j++) shape_mean += shape[j];
    shape_mean /= span ? span : 1;
    for (int64_t j = 0; j < span; j++) shape_size += (shape[j] - shape_mean) * (shape[j] - shape_mean);
    double *widths = (double *)malloc((picked + 1) * sizeof(double));
    for (int64_t c = 0; c < picked; c++) widths[c] = s->beats[chosen[c]].width;
    double usual_width = median(widths, picked);
    for (int64_t b = 0; b < count; b++) {
        HcBeat *beat = &s->beats[b];
        int64_t r = (int64_t)(beat->time * fs + 0.5);
        beat->shape = 1;
        if (picked >= 3 && r - before >= 0 && r + after < n && shape_size > 0) {
            double mean = 0, size = 0, both = 0;
            for (int64_t j = 0; j < span; j++) mean += flat[r - before + j];
            mean /= span;
            for (int64_t j = 0; j < span; j++) {
                double x = flat[r - before + j] - mean, y = shape[j] - shape_mean;
                size += x * x, both += x * y;
            }
            beat->shape = size > 0 ? both / sqrt(size * shape_size) : 0;
        }
        char why[80] = "";
        int pause = b >= 1 && beat->interval > 1.6 * usual[b];
        int odd = beat->shape < 0.8;
        int wide = picked >= 3 && beat->width > 1.3 * usual_width && beat->width > 100;
        const char *parts[4];
        int k = 0;
        if (early[b]) parts[k++] = "early";
        if (pause) parts[k++] = "after a long pause";
        if (odd) parts[k++] = "an unusual shape";
        if (wide) parts[k++] = "wide";
        for (int p = 0; p < k; p++)
            snprintf(why + strlen(why), sizeof why - strlen(why), "%s%s", p == 0 ? "" : p == k - 1 ? " and " : ", ",
                     parts[p]);
        beat->irregular = k > 0;
        snprintf(beat->why, sizeof beat->why, "%s", why);
    }
    free(usual), free(early), free(chosen), free(shape), free(column), free(widths), free(flat);
}

const HcBeat *hc_beats(HcSignal *s, int64_t *count) {
    if (!s->found) find_beats(s);
    *count = s->beat_count;
    return s->beats;
}

static int64_t *beat_record(const HcBeat *b, Alloc alloc) {
    int64_t *r = record(BEAT_FIELDS, alloc);
    r[B_TIME] = bits(round(b->time * 1000) / 1000);
    r[B_INTERVAL] = bits(round(b->interval * 1000) / 1000);
    r[B_RATE] = bits(b->interval > 0 ? round(600.0 / b->interval) / 10 : 0);
    r[B_WIDTH] = bits(round(b->width));
    r[B_IRREGULAR] = b->irregular;
    r[B_WHY] = (int64_t)(intptr_t)text(b->why, alloc);
    return r;
}

static int beat_list(const int64_t *values, int64_t *answer, Alloc alloc, int only_irregular) {
    int64_t count;
    const HcBeat *beats = hc_beats(signal_of(values[0]), &count);
    List *l = list(count, alloc);
    for (int64_t i = 0; i < count; i++)
        if (!only_irregular || beats[i].irregular) l->items[l->length++] = (int64_t)(intptr_t)beat_record(&beats[i], alloc);
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

__declspec(dllexport) int alk_hc_beats(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    return beat_list(values, answer, alloc, 0);
}

__declspec(dllexport) int alk_hc_irregular(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    return beat_list(values, answer, alloc, 1);
}

__declspec(dllexport) int alk_hc_rate(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    int64_t count;
    const HcBeat *beats = hc_beats(signal_of(values[0]), &count);
    if (count < 2) return fail(problem, alloc, "The heart rate can't be measured: fewer than two beats were found in "
                               "the heart signal.");
    *answer = bits(round(hc_rate_of(beats, count) * 10) / 10);
    return 0;
}

__declspec(dllexport) int alk_hc_marked(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    HcSignal *s = signal_of(values[0]);
    List *l = list(s->mark_count, alloc);
    for (int64_t i = 0; i < s->mark_count; i++) {
        int64_t *r = record(MARK_FIELDS, alloc);
        r[M_TIME] = bits(round(s->marks[i].time * 1000) / 1000);
        r[M_LABEL] = (int64_t)(intptr_t)text(s->marks[i].label, alloc);
        r[M_MEANING] = (int64_t)(intptr_t)text(hc_mark_meaning(s->marks[i].label), alloc);
        l->items[l->length++] = (int64_t)(intptr_t)r;
    }
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

/* the part of ecg from 10 to 20 seconds */
__declspec(dllexport) int alk_hc_part(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const int64_t *whole_record = (const int64_t *)(intptr_t)values[0];
    HcSignal *whole = signal_of(values[0]);
    double from = decimal(values[1]), to = decimal(values[2]), length = whole->count / whole->rate;
    if (!(from >= 0 && to > from && to <= length + 1e-9))
        return fail(problem, alloc, "The part from %g to %g seconds isn't inside the heart signal, which lasts %g "
                    "seconds.", from, to, round(length * 1000) / 1000);
    int64_t first = (int64_t)(from * whole->rate + 0.5), last = (int64_t)(to * whole->rate + 0.5);
    if (last > whole->count) last = whole->count;
    HcSignal *s = new_signal(last - first, whole->rate);
    if (!s) return fail(problem, alloc, "There isn't enough memory for that part.");
    memcpy(s->mv, whole->mv + first, (size_t)(last - first) * sizeof(float));
    snprintf(s->lead, sizeof s->lead, "%s", whole->lead);
    s->marks = (HcMark *)malloc((whole->mark_count + 1) * sizeof(HcMark));
    for (int64_t i = 0; i < whole->mark_count; i++)
        if (whole->marks[i].time >= from && whole->marks[i].time < to) {
            s->marks[s->mark_count] = whole->marks[i];
            s->marks[s->mark_count++].time -= first / whole->rate;
        }
    *answer = (int64_t)(intptr_t)heart(s, whole_record[H_LEADS], alloc);
    return 0;
}

/* 'show ecg': the samples field is written as what it holds */
__declspec(dllexport) char *alk_hc_samples_text(void *value, Alloc alloc) {
    const HcSignal *s = (const HcSignal *)value;
    char said[160];
    snprintf(said, sizeof said, "%lld samples of %s (millivolts)", (long long)s->count, s->lead);
    return text(said, alloc);
}
