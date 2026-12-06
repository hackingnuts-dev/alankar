/* The signals pillar's sound identification: what is heard in a sound, named by a trained model run through ONNX
   Runtime. The model is BirdNET+ V3.0 by The BirdNET Team (Apache License 2.0; "Powered by BirdNET"), kept with its
   licence in the folder sound-model next to the program (put there when it is built):

       sound-model/model.onnx      BirdNET+_V3.0_Global_12K_FP16_pruned.onnx
       sound-model/labels.txt      one line for each of its 11,725 scores: scientific name, name, group (tab between)
       sound-model/MODEL_LICENSE.txt, ACCEPTABLE_USE.txt, NOTICE.txt, and ONNX Runtime's LICENSE and notices

   A sound is cut into pieces of 3 seconds (the last filled out with silence), each at 32,000 samples a second, and
   all are given to the model at once. Pieces quieter than -70 decibels are left out (the model was never meant
   for near-silence, and names a bird in perfect silence). Every score of at least the confidence asked for
   becomes a record: name, scientific name, group, confidence (a percentage), start, end (seconds). They are in
   order of time, and the most likely first within each piece. The model is loaded once, the first time. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include "windows_files.h"  /* (alankar/bridges/linux: the program's folder, wide file names, ORT_PATH) */
#endif

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <onnxruntime_c_api.h>

#ifndef _WIN32
/* (ONNX Runtime takes a model's path as UTF-8 on Linux, as wide text on Windows) */
#define CreateSession(env, path, options, session) CreateSession(env, ORT_PATH(path), options, session)
#endif

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

/* from signals_bridge.c */
float *alk_sig_at_rate(int64_t value, int64_t rate, int64_t *count);

#define RATE 32000
#define PIECE (RATE * 3)
#define QUIET (-70.0)

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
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

/* --- the model, loaded once ------------------------------------------------------------------------------------ */

typedef struct { char *scientific, *name, *group; int bird; } Label;

static const OrtApi *ort;
static OrtEnv *env;
static OrtSession *session;
static OrtMemoryInfo *memory;
static Label *labels;
static int label_count;
static char loaded_problem[700];
static int tried;

#ifdef _WIN32
static void folder_of_program(wchar_t *out, size_t size) {
    GetModuleFileNameW(NULL, out, (DWORD)size);
    wchar_t *slash = wcsrchr(out, L'\\');
    if (slash) slash[1] = 0;
    wcscat_s(out, size, L"sound-model\\");
}
#else
static void folder_of_program(wchar_t *out, size_t size) {
    if (!GetModuleFileNameW(NULL, out, (DWORD)size)) out[0] = 0;
    wchar_t *slash = wcsrchr(out, L'/');
    if (slash) slash[1] = 0;
    wcsncat(out, L"sound-model/", size - wcslen(out) - 1);
}
#endif

static const char *ort_problem(OrtStatus *status) {
    static char said[500];
    snprintf(said, sizeof said, "%s", ort->GetErrorMessage(status));
    ort->ReleaseStatus(status);
    return said;
}

/* "Aves" (the labels' taxon group) in plain words */
static const char *group_words(const char *taxon) {
    static const char *names[][2] = {{"Aves", "bird"}, {"Insecta", "insect"}, {"Amphibia", "amphibian"},
                                     {"Mammalia", "mammal"}, {"Actinopterygii", "fish"}, {"Reptilia", "reptile"},
                                     {"Arachnida", "arachnid"}};
    for (size_t i = 0; i < sizeof names / sizeof names[0]; i++)
        if (!strcmp(taxon, names[i][0])) return names[i][1];
    return "other sound";  /* (Anthropogenic, Geophony, Music: a siren, fire, music) */
}

static int read_labels(const wchar_t *folder) {
    wchar_t path[MAX_PATH * 2];
    swprintf(path, MAX_PATH * 2, L"%slabels.txt", folder);
    FILE *f = _wfopen(path, L"rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *all = (char *)malloc((size_t)size + 1);
    size_t got = fread(all, 1, (size_t)size, f);
    fclose(f);
    all[got] = 0;
    int lines = 0;
    for (size_t i = 0; i < got; i++) lines += all[i] == '\n';
    labels = (Label *)calloc((size_t)lines + 1, sizeof(Label));
    char *line = all;
    while (*line) {
        char *end = strchr(line, '\n');
        if (end) *end = 0;
        if (end && end > line && end[-1] == '\r') end[-1] = 0;
        char *a = strchr(line, '\t'), *b = a ? strchr(a + 1, '\t') : NULL;
        if (a && b) {
            *a = 0;
            *b = 0;
            Label *l = &labels[label_count++];
            l->scientific = line;
            l->name = a + 1;
            l->group = (char *)group_words(b + 1);
            l->bird = !strcmp(b + 1, "Aves");
        }
        if (!end) break;
        line = end + 1;
    }
    return label_count > 0;
}

static int load(void) {
    if (tried) return session != NULL;
    tried = 1;
    wchar_t folder[MAX_PATH * 2], model[MAX_PATH * 2];
    folder_of_program(folder, MAX_PATH * 2);
    swprintf(model, MAX_PATH * 2, L"%smodel.onnx", folder);
    if (GetFileAttributesW(model) == INVALID_FILE_ATTRIBUTES || !read_labels(folder)) {
        snprintf(loaded_problem, sizeof loaded_problem, "The sound model isn't in the folder sound-model next to "
                 "this program. Building the program puts it there; copy that folder with the program.");
        return 0;
    }
    const OrtApiBase *base = OrtGetApiBase();
    ort = base ? base->GetApi(ORT_API_VERSION) : NULL;
    if (!ort) {
#ifdef _WIN32
        snprintf(loaded_problem, sizeof loaded_problem, "The onnxruntime.dll next to this program is older than "
                 "the one it was built with (%s). Build the program again.", base ? base->GetVersionString() : "?");
#else
        snprintf(loaded_problem, sizeof loaded_problem, "The " ORT_LIBRARY " next to this program is older than "
                 "the one it was built with (%s). Build the program again.", base ? base->GetVersionString() : "?");
#endif
        return 0;
    }
    OrtStatus *status;
    OrtSessionOptions *options = NULL;
    if ((status = ort->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "alankar", &env)) ||
        (status = ort->CreateSessionOptions(&options)) ||
        (status = ort->SetSessionGraphOptimizationLevel(options, ORT_ENABLE_ALL)) ||
        (status = ort->CreateSession(env, model, options, &session)) ||
        (status = ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &memory))) {
        snprintf(loaded_problem, sizeof loaded_problem, "The sound model couldn't be loaded: %s", ort_problem(status));
        if (options) ort->ReleaseSessionOptions(options);
        session = NULL;
        return 0;
    }
    ort->ReleaseSessionOptions(options);
    return 1;
}

/* --- identifying ---------------------------------------------------------------------------------------------- */

typedef struct { int piece, label; float score; } Found;

static int by_time_then_score(const void *a, const void *b) {
    const Found *x = (const Found *)a, *y = (const Found *)b;
    if (x->piece != y->piece) return x->piece - y->piece;
    return (x->score < y->score) - (x->score > y->score);
}

static double loudness(const float *data, int64_t count) {
    double sum = 0;
    for (int64_t i = 0; i < count; i++) sum += (double)data[i] * data[i];
    return count ? 10.0 * log10(sum / (double)count + 1e-30) : -300;
}

/* What is heard in a sound: values are the sound, the least confidence (a percentage), and 1 for birds only, 0 for
   every sound the model knows. */
__declspec(dllexport) int alk_sig_identify(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double least = decimal(values[1]) / 100.0;
    int birds_only = values[2] != 0;
    if (!(least >= 0) || least > 1)
        return fail(problem, alloc, "The confidence asked for must be a percentage from 0 to 100, but it is %g.",
                    least * 100);
    if (!load()) return fail(problem, alloc, "%s", loaded_problem);
    int64_t count;
    float *samples = alk_sig_at_rate(values[0], RATE, &count);
    int64_t pieces = (count + PIECE - 1) / PIECE;
    float *batch = (float *)calloc((size_t)(pieces > 0 ? pieces : 1) * PIECE, sizeof(float));
    int *kept = (int *)malloc(sizeof(int) * (size_t)(pieces > 0 ? pieces : 1));
    int64_t used = 0;
    for (int64_t p = 0; p < pieces; p++) {
        int64_t from = p * PIECE, n = count - from < PIECE ? count - from : PIECE;
        if (loudness(samples + from, n) < QUIET) continue;
        memcpy(batch + used * PIECE, samples + from, (size_t)n * sizeof(float));
        kept[used++] = (int)p;
    }
    free(samples);
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = 8;
    l->items = (int64_t *)alloc(8 * 8);
    *answer = (int64_t)(intptr_t)l;
    if (!used) {
        free(batch);
        free(kept);
        return 0;
    }
    int64_t shape[2] = {used, PIECE};
    OrtValue *input = NULL, *output = NULL;
    OrtStatus *status = ort->CreateTensorWithDataAsOrtValue(memory, batch, (size_t)(used * PIECE) * sizeof(float),
                                                            shape, 2, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &input);
    const char *in_names[] = {"input"}, *out_names[] = {"predictions"};
    if (!status) status = ort->Run(session, NULL, in_names, (const OrtValue *const *)&input, 1, out_names, 1, &output);
    float *scores = NULL;
    if (!status) status = ort->GetTensorMutableData(output, (void **)&scores);
    if (status) {
        const char *why = ort_problem(status);
        if (input) ort->ReleaseValue(input);
        if (output) ort->ReleaseValue(output);
        free(batch);
        free(kept);
        return fail(problem, alloc, "The sound model couldn't work on this sound: %s", why);
    }
    int64_t found_room = 64, found = 0;
    Found *all = (Found *)malloc(sizeof(Found) * found_room);
    for (int64_t p = 0; p < used; p++)
        for (int k = 0; k < label_count; k++) {
            float s = scores[p * label_count + k];
            if (!(s >= least) || s <= 0 || (birds_only && !labels[k].bird)) continue;
            if (found == found_room) all = (Found *)realloc(all, sizeof(Found) * (found_room *= 2));
            all[found++] = (Found){kept[p], k, s};
        }
    ort->ReleaseValue(input);
    ort->ReleaseValue(output);
    free(batch);
    free(kept);
    qsort(all, (size_t)found, sizeof(Found), by_time_then_score);
    l->capacity = found > 0 ? found : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    double length = (double)count / RATE;
    for (int64_t i = 0; i < found; i++) {
        const Label *label = &labels[all[i].label];
        int64_t *r = (int64_t *)alloc(6 * 8);
        double start = all[i].piece * 3.0, end = start + 3.0 < length ? start + 3.0 : length;
        r[0] = (int64_t)(intptr_t)text(label->name, alloc);
        r[1] = (int64_t)(intptr_t)text(label->scientific, alloc);
        r[2] = (int64_t)(intptr_t)text(label->group, alloc);
        r[3] = bits(round(all[i].score * 1000.0) / 10.0);
        r[4] = bits(start);
        r[5] = bits(round(end * 1000.0) / 1000.0);
        l->items[l->length++] = (int64_t)(intptr_t)r;
    }
    free(all);
    return 0;
}
