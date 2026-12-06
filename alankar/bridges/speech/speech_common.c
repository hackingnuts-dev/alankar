/* The speech and language pillar: what its bridge files share (making text, problems and sounds, finding the
   program's folder), and understanding simple commands: which of a list of commands someone said, allowing for
   small differences in how it was heard. Needs only Windows (on Linux, only the C library). */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <unistd.h>
#endif

#include <ctype.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "speech.h"

/* --- shared ---------------------------------------------------------------------------------------------------- */

char *sp_text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

int sp_fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[2000];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = sp_text(said, alloc);
    return 1;
}

int64_t sp_bits(double value) {
    int64_t b;
    memcpy(&b, &value, 8);
    return b;
}

double sp_decimal(int64_t bits) {
    double d;
    memcpy(&d, &bits, 8);
    return d;
}

const Samples *sp_samples(int64_t sound) {
    return (const Samples *)(intptr_t)((const int64_t *)(intptr_t)sound)[S_SAMPLES];
}

int64_t *sp_sound(float *data, int64_t count, int64_t rate, Alloc alloc) {  /* (as signals_bridge.c's sound()) */
    Samples *s = (Samples *)alloc(sizeof(Samples));
    s->count = count, s->rate = rate, s->data = data;
    double sum = 0;
    for (int64_t i = 0; i < count; i++) sum += (double)data[i] * data[i];
    double db = count && sum > 0 ? 10.0 * log10(sum / (double)count) : -120.0;
    int64_t *r = (int64_t *)alloc(SOUND_FIELDS * 8);
    r[S_LENGTH] = sp_bits((double)count / (double)rate);
    r[S_RATE] = rate;
    r[S_LOUDNESS] = sp_bits(round((db > -120.0 ? db : -120.0) * 100.0) / 100.0);
    r[S_SAMPLES] = (int64_t)(intptr_t)s;
    return r;
}

#ifdef _WIN32
void sp_exe_folder(wchar_t *out, size_t size) {
    DWORD n = GetModuleFileNameW(NULL, out, (DWORD)size);
    while (n > 0 && out[n - 1] != L'\\' && out[n - 1] != L'/') n--;
    out[n] = 0;
}
#else
void sp_exe_folder8(char *out, size_t size) {
    ssize_t n = readlink("/proc/self/exe", out, size - 1);
    if (n < 0) n = 0;
    while (n > 0 && out[n - 1] != '/') n--;
    out[n] = 0;
}

int sp_read_path(const char *path, char **text, size_t *length) {
    FILE *f = fopen(path, "rb");
    if (!f) return 1;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *data = n >= 0 ? (char *)malloc((size_t)n + 1) : NULL;
    if (!data || fread(data, 1, (size_t)n, f) != (size_t)n) {
        fclose(f);
        free(data);
        return 1;
    }
    fclose(f);
    data[n] = 0;
    *text = data, *length = (size_t)n;
    return 0;
}

/* ALANKAR_SPEECH_SILENT=1 (for tests): 'read ... aloud' still uses the voice, but into memory, and 'play' plays
   nothing (as on Windows: speech_voice.c) */
int sp_silent(void) {
    const char *quiet = getenv("ALANKAR_SPEECH_SILENT");
    return quiet && quiet[0] && strcmp(quiet, "0") != 0;
}
#endif

int sp_read_file(const wchar_t *path, char **text, size_t *length) {
    FILE *f = _wfopen(path, L"rb");
    if (!f) return 1;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *data = (char *)malloc((size_t)n + 1);
    if (!data || fread(data, 1, (size_t)n, f) != (size_t)n) {
        fclose(f);
        free(data);
        return 1;
    }
    fclose(f);
    data[n] = 0;
    *text = data, *length = (size_t)n;
    return 0;
}


/* --- understanding simple commands ----------------------------------------------------------------------------- */

#define MAX_WORDS 64
#define MAX_LETTERS 48

typedef struct { int count; int length[MAX_WORDS]; uint32_t letter[MAX_WORDS][MAX_LETTERS]; } Words;

/* The next character of UTF-8 text, as a code point (and how many bytes it took). */
static uint32_t next_character(const unsigned char *s, int *bytes) {
    if (s[0] < 0x80) return *bytes = 1, s[0];
    if (s[0] < 0xE0 && s[1]) return *bytes = 2, (uint32_t)(s[0] & 31) << 6 | (s[1] & 63);
    if (s[0] < 0xF0 && s[1] && s[2]) return *bytes = 3, (uint32_t)(s[0] & 15) << 12 | (uint32_t)(s[1] & 63) << 6 |
                                             (s[2] & 63);
    if (s[1] && s[2] && s[3]) return *bytes = 4, (uint32_t)(s[0] & 7) << 18 | (uint32_t)(s[1] & 63) << 12 |
                                     (uint32_t)(s[2] & 63) << 6 | (s[3] & 63);
    return *bytes = 1, 0xFFFD;
}

/* Is it part of a word: a letter or digit of any script (Devanagari's vowel signs and virama included), or an
   apostrophe inside a word? Punctuation, the Devanagari full stops (। ॥) and spaces aren't. */
static int in_word(uint32_t c) {
    if (c < 0x80) return isalnum((int)c) || c == '\'';
    if (c == 0x0964 || c == 0x0965) return 0;
    if (c >= 0x2000 && c <= 0x206F) return 0;  /* (general punctuation: dashes, quotation marks, ...) */
    if (c == 0x00A0 || c == 0x3000 || c == 0x00BF || c == 0x00A1) return 0;
    return 1;
}

static void words_of(const char *text, Words *w) {
    w->count = 0;
    const unsigned char *s = (const unsigned char *)text;
    int length = 0;
    while (1) {
        int bytes = 1;
        uint32_t c = *s ? next_character(s, &bytes) : 0;
        if (c && in_word(c) && !(c == '\'' && length == 0)) {
            if (c < 0x80) c = (uint32_t)tolower((int)c);
            if (length < MAX_LETTERS && w->count < MAX_WORDS) w->letter[w->count][length] = c;
            length++;
        } else if (length) {
            while (length > 0 && w->letter[w->count][(length < MAX_LETTERS ? length : MAX_LETTERS) - 1] == '\'')
                length--;  /* (a closing quote isn't part of the word) */
            if (w->count < MAX_WORDS && length) w->length[w->count++] = length < MAX_LETTERS ? length : MAX_LETTERS;
            length = 0;
        }
        if (!c) break;
        s += bytes;
    }
}

/* How alike two words are, from 0 to 1: 1 less their edit distance (letters added, removed or changed) over the
   longer one's length. */
static double alike(const uint32_t *a, int n, const uint32_t *b, int m) {
    int before[MAX_LETTERS + 1], now[MAX_LETTERS + 1];
    for (int j = 0; j <= m; j++) before[j] = j;
    for (int i = 1; i <= n; i++) {
        now[0] = i;
        for (int j = 1; j <= m; j++) {
            int change = before[j - 1] + (a[i - 1] != b[j - 1]);
            int add = now[j - 1] + 1, remove = before[j] + 1;
            now[j] = change < add ? (change < remove ? change : remove) : (add < remove ? add : remove);
        }
        memcpy(before, now, sizeof(int) * (size_t)(m + 1));
    }
    int longer = n > m ? n : m;
    return longer ? 1.0 - (double)before[m] / longer : 1.0;
}

/* How well what was heard matches a command, from 0 to 1: each of the command's words is looked for, in order, in
   what was heard (a close spelling counts for less than the same word), each counting for as many letters as it has
   (so a missing "the" matters less than a missing "music"); words heard that aren't in the command ("please",
   "now", the start of a sentence) cost a little. */
double sp_command_score(const char *heard, const char *command) {
    static Words h, c;
    words_of(heard, &h);
    words_of(command, &c);
    if (!c.count || !h.count) return 0;
    double total = 0, letters = 0;
    int from = 0, used = 0;
    for (int i = 0; i < c.count; i++) {
        double best = 0;
        int at = -1;
        for (int j = from; j < h.count; j++) {
            double score = alike(c.letter[i], c.length[i], h.letter[j], h.length[j]);
            if (score > best) best = score, at = j;
        }
        if (best < 0.6) best = 0;
        else from = at + 1, used++;
        total += best * c.length[i];
        letters += c.length[i];
    }
    double score = total / letters;
    int extra = h.count - used;
    return score * (1.0 - 0.05 * (extra < 6 ? extra : 6));
}

/* the command in heard out of commands: whichever command was said, or "" if none was (closely enough) */
__declspec(dllexport) int alk_sp_command(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const char *heard = (const char *)(intptr_t)values[0];
    const List *commands = (const List *)(intptr_t)values[1];
    const char *found = "";
    double best = 0.7;
    for (int64_t i = 0; i < commands->length; i++) {
        const char *command = (const char *)(intptr_t)commands->items[i];
        double score = sp_command_score(heard, command);
        if (score > best + 1e-9) best = score, found = command;
    }
    *answer = (int64_t)(intptr_t)sp_text(found, alloc);
    return 0;
}
