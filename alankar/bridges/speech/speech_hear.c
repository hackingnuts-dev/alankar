/* The speech and language pillar: hearing what was said, with whisper.cpp and OpenAI's Whisper (both MIT), from a
   sound of the signals pillar (a recording from the microphone, or a WAV file). The model and whisper.cpp's DLLs are
   next to the program (whisper.bin, and whisper.dll with ggml's backends: one for each generation of processor and,
   where it was built, Vulkan's for the graphics card).

   The graphics card is used when there is a discrete one that Vulkan can drive (an integrated one is passed over:
   the processor is usually as quick, and Vulkan's first run on it is slow); otherwise the processor, and the first
   time it hears something the program says so once. ALANKAR_SPEECH_DEVICE=processor makes it use the processor.

   Each sentence is one bridge call: int alk_sp_...(const int64_t *values, int64_t *answer, char **problem,
   Alloc alloc).

   On Linux the same, with whisper.cpp's shared libraries beside the program (libwhisper.so.1, libggml.so.1,
   libggml-base.so.1 and libggml-cpu-*.so, one for each generation of processor), built for the processor only. */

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

#include "ggml-backend.h"
#include "whisper.h"
#include "speech.h"

#define WHISPER_RATE 16000

/* --- the model ------------------------------------------------------------------------------------------------- */

static struct whisper_context *context;
static int tried, on_card, told;
static char loaded_problem[1200], device_name[256], vad_path[MAX_PATH * 4];

static void quiet(enum ggml_log_level level, const char *text, void *data) { (void)level, (void)text, (void)data; }

/* Which of the graphics devices whisper.cpp counts (discrete and integrated, in ggml's order) is a discrete card:
   its number, or -1. */
static int discrete_card(void) {
    int counted = 0;
    for (size_t i = 0; i < ggml_backend_dev_count(); i++) {
        ggml_backend_dev_t dev = ggml_backend_dev_get(i);
        enum ggml_backend_dev_type type = ggml_backend_dev_type(dev);
        if (type == GGML_BACKEND_DEVICE_TYPE_GPU) {
            snprintf(device_name, sizeof device_name, "%s", ggml_backend_dev_description(dev));
            return counted;
        }
        if (type == GGML_BACKEND_DEVICE_TYPE_IGPU) counted++;
    }
    return -1;
}

static struct whisper_context *model(char **problem, Alloc alloc) {
    if (context) return context;
    if (tried) {
        sp_fail(problem, alloc, "%s", loaded_problem);
        return NULL;
    }
    tried = 1;
#ifdef _WIN32
    wchar_t folder[MAX_PATH * 2], path[MAX_PATH * 2];
    sp_exe_folder(folder, MAX_PATH * 2);
    swprintf(path, MAX_PATH * 2, L"%sspeech-models\\whisper.bin", folder);
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) {
        snprintf(loaded_problem, sizeof loaded_problem, "The speech model (speech-models\\whisper.bin) isn't next to "
                 "this program. Building the program puts it there; copy that folder, and the DLLs beside the program, with it.");
        sp_fail(problem, alloc, "%s", loaded_problem);
        return NULL;
    }
    char narrow[MAX_PATH * 4], folder8[MAX_PATH * 4];  /* (whisper.cpp opens files by their UTF-8 names) */
    WideCharToMultiByte(CP_UTF8, 0, path, -1, narrow, sizeof narrow, NULL, NULL);
    WideCharToMultiByte(CP_UTF8, 0, folder, -1, folder8, sizeof folder8, NULL, NULL);
    swprintf(path, MAX_PATH * 2, L"%sspeech-models\\vad.bin", folder);  /* (Silero VAD, where it is there) */
    if (GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES)
        WideCharToMultiByte(CP_UTF8, 0, path, -1, vad_path, sizeof vad_path, NULL, NULL);
#else
    char folder8[MAX_PATH], narrow[MAX_PATH + 64], vad[MAX_PATH + 64];
    sp_exe_folder8(folder8, sizeof folder8);
    snprintf(narrow, sizeof narrow, "%sspeech-models/whisper.bin", folder8);
    if (access(narrow, R_OK) != 0) {
        snprintf(loaded_problem, sizeof loaded_problem, "The speech model (speech-models/whisper.bin) isn't next to "
                 "this program. Building the program puts it there; copy that folder, and the libraries (.so files) "
                 "beside the program, with it.");
        sp_fail(problem, alloc, "%s", loaded_problem);
        return NULL;
    }
    snprintf(vad, sizeof vad, "%sspeech-models/vad.bin", folder8);  /* (Silero VAD, where it is there) */
    if (access(vad, R_OK) == 0) snprintf(vad_path, sizeof vad_path, "%s", vad);
#endif
    whisper_log_set(quiet, NULL);
    ggml_log_set(quiet, NULL);
    ggml_backend_load_all_from_path(folder8);
    struct whisper_context_params params = whisper_context_default_params();
    const char *device = getenv("ALANKAR_SPEECH_DEVICE");
    int card = device && _stricmp(device, "processor") == 0 ? -1 : discrete_card();
    params.use_gpu = card >= 0;
    params.gpu_device = card >= 0 ? card : 0;
    params.flash_attn = card >= 0;
    context = whisper_init_from_file_with_params(narrow, params);
    if (!context) {
        snprintf(loaded_problem, sizeof loaded_problem, "The speech model (whisper.bin) couldn't be loaded: it may be "
                 "damaged, or there isn't enough memory. Build the program again.");
        sp_fail(problem, alloc, "%s", loaded_problem);
        return NULL;
    }
    on_card = card >= 0;
    return context;
}

/* The sound as Whisper hears it: 16,000 samples a second (each the average over its span of the original, so
   nothing above 8,000 hertz folds back in). */
static float *at_whisper_rate(const Samples *s, int64_t *count) {
    if (s->rate == WHISPER_RATE) {
        float *same = (float *)malloc((size_t)(s->count > 0 ? s->count : 1) * sizeof(float));
        if (same) memcpy(same, s->data, (size_t)s->count * sizeof(float));
        *count = s->count;
        return same;
    }
    double step = (double)s->rate / WHISPER_RATE;
    int64_t n = (int64_t)floor(s->count / step);
    float *out = (float *)malloc((size_t)(n > 0 ? n : 1) * sizeof(float));
    if (!out) return NULL;
    for (int64_t i = 0; i < n; i++) {
        double from = i * step, to = from + step, sum = 0, weight = 0;
        if (step <= 1) {  /* (a slower rate: between its two nearest samples) */
            int64_t k = (int64_t)from;
            double f = from - k;
            out[i] = (float)(s->data[k] * (1 - f) + (k + 1 < s->count ? s->data[k + 1] : s->data[k]) * f);
            continue;
        }
        for (int64_t k = (int64_t)from; k < (int64_t)ceil(to) && k < s->count; k++) {
            double lo = k > from ? k : from, hi = k + 1 < to ? k + 1 : to;
            sum += s->data[k] * (hi - lo), weight += hi - lo;
        }
        out[i] = (float)(weight > 0 ? sum / weight : 0);
    }
    *count = n;
    return out;
}

#define QUIET (-50.0)       /* decibels: a recording whose loudest tenth of a second is quieter than this is silence */
#define NOT_SPEECH 0.6f     /* a piece Whisper thinks is more likely not speech than this is left out */

/* How loud the loudest tenth of a second is, in decibels (0 is the loudest a sound can be). */
static double loudest_tenth(const float *pcm, int64_t count) {
    int64_t step = WHISPER_RATE / 10;
    double most = 0;
    for (int64_t at = 0; at < count; at += step / 2) {
        double sum = 0;
        int64_t n = at + step <= count ? step : count - at;
        for (int64_t i = 0; i < n; i++) sum += (double)pcm[at + i] * pcm[at + i];
        if (n > 0 && sum / n > most) most = sum / n;
    }
    return most > 0 ? 10.0 * log10(most) : -120.0;
}

static const char *LANGUAGE_NAMES[][2] = {{"en", "English"}, {"hi", "Hindi"}};

static const char *code_of(const char *language) {
    for (size_t i = 0; i < sizeof LANGUAGE_NAMES / sizeof *LANGUAGE_NAMES; i++)
        if (_stricmp(language, LANGUAGE_NAMES[i][1]) == 0 || _stricmp(language, LANGUAGE_NAMES[i][0]) == 0)
            return LANGUAGE_NAMES[i][0];
    return NULL;
}

/* Is there Arabic script in the text (UTF-8 lead bytes 0xD8 to 0xDB: U+0600 to U+06FF, as Urdu is written)? */
static int arabic_script(const char *text) {
    for (const unsigned char *c = (const unsigned char *)text; *c; c++)
        if (*c >= 0xD8 && *c <= 0xDB) return 1;
    return 0;
}

/* Which language Whisper thinks the sound is in, out of all it knows (its number), with each one's probability. */
static int detect(struct whisper_context *ctx, const float *pcm, int64_t count, float *probabilities) {
    if (count > WHISPER_RATE * 30) count = WHISPER_RATE * 30;  /* (the first 30 seconds are enough) */
    if (count < WHISPER_RATE / 10 || whisper_pcm_to_mel(ctx, pcm, (int)count, 4) != 0) return -1;
    return whisper_lang_auto_detect(ctx, 0, 4, probabilities);
}

/* "en" or "hi", whichever the sound is more likely to be: spoken Urdu sounds almost the same as Hindi, so its
   probability counts as Hindi's. */
static const char *english_or_hindi(struct whisper_context *ctx, const float *pcm, int64_t count) {
    float probabilities[128] = {0};
    if (detect(ctx, pcm, count, probabilities) < 0) return "en";
    float hindi = probabilities[whisper_lang_id("hi")] + probabilities[whisper_lang_id("ur")];
    return hindi > probabilities[whisper_lang_id("en")] ? "hi" : "en";
}

/* What was said, heard in this language ("en" or "hi"): malloc'd text, or NULL if Whisper failed. */
static char *transcribe(struct whisper_context *ctx, const float *pcm, int64_t count, const char *code) {
    struct whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_BEAM_SEARCH);
    params.beam_search.beam_size = 5;
    params.language = code;
    params.translate = false;
    params.print_progress = params.print_realtime = params.print_timestamps = params.print_special = false;
    params.no_context = true;
    params.suppress_nst = true;
    if (vad_path[0]) {  /* only the parts where someone is speaking are heard */
        params.vad = true;
        params.vad_model_path = vad_path;
    }
#ifdef _WIN32
    SYSTEM_INFO info;
    GetSystemInfo(&info);
    params.n_threads = on_card ? 4 : (int)(info.dwNumberOfProcessors > 1 ? info.dwNumberOfProcessors / 2 : 1);
#else
    long processors = sysconf(_SC_NPROCESSORS_ONLN);
    params.n_threads = on_card ? 4 : (int)(processors > 1 ? processors / 2 : 1);
#endif
    if (whisper_full(ctx, params, pcm, (int)count) != 0) return NULL;
    size_t used = 0, capacity = 256;
    char *out = (char *)malloc(capacity);
    out[0] = 0;
    for (int i = 0; i < whisper_full_n_segments(ctx); i++) {
        if (whisper_full_get_segment_no_speech_prob(ctx, i) > NOT_SPEECH) continue;
        const char *piece = whisper_full_get_segment_text(ctx, i);
        while (*piece == ' ') piece++;
        size_t n = strlen(piece);
        if (!n) continue;
        if (used + n + 2 > capacity) {
            while (used + n + 2 > capacity) capacity *= 2;
            out = (char *)realloc(out, capacity);
        }
        if (used) out[used++] = ' ';
        memcpy(out + used, piece, n + 1);
        used += n;
    }
    while (used && out[used - 1] == ' ') out[--used] = 0;
    return out;
}

/* Hears the sound in a language ("auto": English or Hindi, whichever it sounds more like). The words go in *words (malloc'd), and the
   language heard, as its English name ("English", "Hindi", ...), in language. */
static int hear(int64_t sound, const char *wanted, char **words, char *language, size_t room, char **problem,
                Alloc alloc) {
    struct whisper_context *ctx = model(problem, alloc);
    if (!ctx) return 1;
    if (!told && !on_card) {
        told = 1;
        const char *device = getenv("ALANKAR_SPEECH_DEVICE");
        if (!(device && _stricmp(device, "processor") == 0))
#ifdef _WIN32
            fprintf(stderr, "(Speech is being heard on the processor: this computer has no graphics card that "
                    "Vulkan can use for it, or this program was built without it. It works, more slowly.)\n");
#else
            fprintf(stderr, "(Speech is being heard on the processor: on Linux, Alankar builds whisper.cpp for the "
                    "processor only, for now. It works, more slowly.)\n");
#endif
    }
    int64_t count;
    float *pcm = at_whisper_rate(sp_samples(sound), &count);
    if (!pcm) return sp_fail(problem, alloc, "There isn't enough memory to hear that sound.");
    if (count < WHISPER_RATE / 10 || loudest_tenth(pcm, count) < QUIET) {  /* (too short, or too quiet: Whisper
                                                                              would make up words, "Thank you.") */
        free(pcm);
        *words = (char *)calloc(1, 1);
        snprintf(language, room, "%s", "");
        return 0;
    }
    const char *code = wanted;
    if (strcmp(wanted, "auto") == 0) code = english_or_hindi(ctx, pcm, count);
    const char *first = getenv("ALANKAR_SPEECH_TEST_FIRST_LANGUAGE");  /* (tests only: as if Whisper chose this) */
    if (first && first[0] && strcmp(wanted, "auto") == 0) code = first;
    char *out = transcribe(ctx, pcm, count, code);
    if (out && strcmp(code, "hi") != 0 && arabic_script(out)) {
        /* (Whisper wrote Urdu, which sounds almost the same as Hindi: only English and Hindi are allowed, so it is
           heard again as Hindi, in Devanagari) */
        free(out);
        code = "hi";
        out = transcribe(ctx, pcm, count, code);
    }
    free(pcm);
    if (!out) return sp_fail(problem, alloc, "The speech model couldn't hear that sound.");
    snprintf(language, room, "%s", strcmp(code, "hi") == 0 ? "Hindi" : "English");
    *words = out;
    return 0;
}

/* the words in clip: what was said (in English or Hindi, whichever it sounds like); the Hindi words in clip */
__declspec(dllexport) int alk_sp_words(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *language = (const char *)(intptr_t)values[1];
    const char *code = language[0] ? code_of(language) : "auto";
    if (!code) return sp_fail(problem, alloc, "Speech is heard in English or Hindi, not \"%s\".", language);
    char *words, heard[64];
    if (hear(values[0], code, &words, heard, sizeof heard, problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)sp_text(words, alloc);
    free(words);
    return 0;
}

/* the language of clip: the language it sounds like it is spoken in ("English", "Hindi", ...) */
__declspec(dllexport) int alk_sp_language(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    struct whisper_context *ctx = model(problem, alloc);
    if (!ctx) return 1;
    int64_t count;
    float *pcm = at_whisper_rate(sp_samples(values[0]), &count);
    if (!pcm) return sp_fail(problem, alloc, "There isn't enough memory to hear that sound.");
    float probabilities[128] = {0};
    int found = detect(ctx, pcm, count, probabilities);
    if (found == whisper_lang_id("ur")) found = whisper_lang_id("hi");  /* (spoken Urdu and Hindi sound alike) */
    free(pcm);
    char name[64] = "";
    if (found >= 0) {
        snprintf(name, sizeof name, "%s", whisper_lang_str_full(found));
        name[0] = (char)toupper((unsigned char)name[0]);
    }
    *answer = (int64_t)(intptr_t)sp_text(name, alloc);
    return 0;
}

/* (for alankar doctor and the speed test: where speech is heard) */
__declspec(dllexport) const char *alk_sp_device(void) {
    char *problem = NULL;
    if (!context && !tried) model(&problem, (Alloc)malloc);
    return context ? (on_card ? device_name : "the processor") : "nothing (the model couldn't be loaded)";
}
