/* The speech and language pillar: translating between English and Hindi on this computer, with Opus-MT (Helsinki-NLP,
   Apache License 2.0) run by ONNX Runtime. Each translator is a folder next to the program (english-hindi,
   hindi-english) whose translator.toml says what kind of model it is and the numbers the bridge needs; only the kind
   "marian" is known so far, and another kind (IndicTrans2, say) would be added here without any program changing.

   A text is cut into sentences; each is split into pieces by the model's SentencePiece unigram vocabulary (the best
   split, by the pieces' scores), the encoder reads them once, and the decoder writes the translation a piece at a time,
   keeping the 4 likeliest beginnings (beam search, as the model's makers configured it) and its cache of what it has
   seen, until each ends. Each sentence is one bridge call: int alk_sp_...(values, answer, problem, alloc).

   On Linux the same, with ONNX Runtime's libonnxruntime.so.1 beside the program (only finding the translators'
   files is written for each system: see translator()). */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <stdbool.h>
#endif

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <onnxruntime_c_api.h>

#include "speech.h"

#define MAX_BEAMS 8
#define MAX_LAYERS 16

static const OrtApi *ort;
static OrtEnv *env;
static OrtMemoryInfo *memory;

/* --- the vocabulary ------------------------------------------------------------------------------------------ */

typedef struct { char *piece; float score; int32_t id; } Piece;

typedef struct {
    int ready, tried;
    char problem[1200];
    char from[8], into[8];
    int beams, start, pad, end, unknown, layers, heads, head_size, vocabulary;
    OrtSession *encoder, *decoder;
    Piece *pieces;           /* by id */
    int32_t *table;          /* a hash table of ids, by piece */
    size_t table_size;
    int longest;             /* bytes */
    char *past_names[MAX_LAYERS * 4], *present_names[MAX_LAYERS * 4];
} Translator;

static Translator translators[2];  /* english-hindi, hindi-english */

static uint64_t hash(const char *s, size_t n) {
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < n; i++) h = (h ^ (unsigned char)s[i]) * 1099511628211ULL;
    return h;
}

static int32_t find_piece(const Translator *t, const char *s, size_t n) {
    for (size_t at = hash(s, n) & (t->table_size - 1);; at = (at + 1) & (t->table_size - 1)) {
        int32_t id = t->table[at];
        if (id < 0) return -1;
        const char *p = t->pieces[id].piece;
        if (strlen(p) == n && memcmp(p, s, n) == 0) return id;
    }
}

/* One JSON string at *at (just after its opening quote), as UTF-8 (malloc'd); *at moves past its closing quote. */
static char *json_string(const char **at) {
    const char *s = *at;
    size_t room = 16, n = 0;
    char *out = (char *)malloc(room);
    while (*s && *s != '"') {
        unsigned code;
        if (n + 8 > room) out = (char *)realloc(out, room *= 2);
        if (*s != '\\') {
            out[n++] = *s++;
            continue;
        }
        s++;
        switch (*s) {
            case 'n': out[n++] = '\n'; s++; continue;
            case 't': out[n++] = '\t'; s++; continue;
            case 'r': out[n++] = '\r'; s++; continue;
            case 'b': out[n++] = '\b'; s++; continue;
            case 'f': out[n++] = '\f'; s++; continue;
            case 'u':
                code = (unsigned)strtoul((char[]){s[1], s[2], s[3], s[4], 0}, NULL, 16);
                s += 5;
                if (code >= 0xD800 && code < 0xDC00 && s[0] == '\\' && s[1] == 'u') {
                    unsigned low = (unsigned)strtoul((char[]){s[2], s[3], s[4], s[5], 0}, NULL, 16);
                    code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                    s += 6;
                }
                if (code < 0x80) out[n++] = (char)code;
                else if (code < 0x800) out[n++] = (char)(0xC0 | code >> 6), out[n++] = (char)(0x80 | (code & 63));
                else if (code < 0x10000)
                    out[n++] = (char)(0xE0 | code >> 12), out[n++] = (char)(0x80 | (code >> 6 & 63)),
                    out[n++] = (char)(0x80 | (code & 63));
                else
                    out[n++] = (char)(0xF0 | code >> 18), out[n++] = (char)(0x80 | (code >> 12 & 63)),
                    out[n++] = (char)(0x80 | (code >> 6 & 63)), out[n++] = (char)(0x80 | (code & 63));
                continue;
            default: out[n++] = *s++; continue;  /* \" \\ \/ */
        }
    }
    out[n] = 0;
    *at = *s ? s + 1 : s;
    return out;
}

/* The vocabulary in tokenizer.json: "model": {"type": "Unigram", ..., "vocab": [["piece", score], ...]}. */
static int read_vocabulary(Translator *t, const char *json) {
    const char *model = strstr(json, "\"model\"");
    const char *at = model ? strstr(model, "\"vocab\"") : NULL;
    if (!at || !(at = strchr(at, '['))) return 1;
    at++;
    int capacity = 1024, n = 0;
    t->pieces = (Piece *)malloc(sizeof(Piece) * (size_t)capacity);
    t->longest = 0;
    while (*at) {
        while (*at && *at != '[' && *at != ']') at++;
        if (*at != '[') break;
        at++;
        while (*at && *at != '"') at++;
        if (!*at) break;
        at++;
        char *piece = json_string(&at);
        while (*at == ',' || *at == ' ' || *at == '\n') at++;
        float score = strtof(at, (char **)&at);
        while (*at && *at != ']') at++;
        if (*at) at++;
        if (n == capacity) t->pieces = (Piece *)realloc(t->pieces, sizeof(Piece) * (size_t)(capacity *= 2));
        t->pieces[n] = (Piece){piece, score, n};
        int length = (int)strlen(piece);
        if (length > t->longest) t->longest = length;
        n++;
    }
    if (n != t->vocabulary) return 1;
    for (t->table_size = 1; t->table_size < (size_t)n * 2; t->table_size <<= 1) {}
    t->table = (int32_t *)malloc(sizeof(int32_t) * t->table_size);
    memset(t->table, 0xFF, sizeof(int32_t) * t->table_size);
    for (int i = 0; i < n; i++) {
        const char *p = t->pieces[i].piece;
        size_t length = strlen(p);
        if (length > 2 && p[0] == '<' && p[length - 1] == '>') continue;  /* (</s>, <unk>, <pad>: never in text) */
        size_t at2 = hash(p, length) & (t->table_size - 1);
        while (t->table[at2] >= 0) at2 = (at2 + 1) & (t->table_size - 1);
        t->table[at2] = i;
    }
    return 0;
}

/* --- the translator's own file, and its models ---------------------------------------------------------------- */

static int setting(const char *toml, const char *key, char *out, size_t room) {
    size_t n = strlen(key);
    for (const char *line = toml; line && *line; line = strchr(line, '\n') ? strchr(line, '\n') + 1 : NULL) {
        if (strncmp(line, key, n) == 0 && (line[n] == ' ' || line[n] == '=')) {
            const char *v = strchr(line, '=');
            if (!v) return 1;
            v++;
            while (*v == ' ' || *v == '"') v++;
            size_t k = 0;
            while (v[k] && v[k] != '"' && v[k] != '\r' && v[k] != '\n' && k + 1 < room) out[k] = v[k], k++;
            out[k] = 0;
            return 0;
        }
    }
    return 1;
}

static const char *ort_problem(OrtStatus *status) {
    static char said[1000];
    snprintf(said, sizeof said, "%s", ort->GetErrorMessage(status));
    ort->ReleaseStatus(status);
    return said;
}

#ifdef _WIN32
static Translator *translator(int which, char **problem, Alloc alloc) {
    Translator *t = &translators[which];
    if (t->ready) return t;
    if (t->tried) {
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    t->tried = 1;
    static const wchar_t *FOLDERS[2] = {L"english-hindi", L"hindi-english"};
    wchar_t folder[MAX_PATH * 2], path[MAX_PATH * 2];
    sp_exe_folder(folder, MAX_PATH * 2);
    swprintf(path, MAX_PATH * 2, L"%sspeech-models\\%ls\\translator.toml", folder, FOLDERS[which]);
    char *toml, *json;
    size_t length;
    if (sp_read_file(path, &toml, &length)) {
        snprintf(t->problem, sizeof t->problem, "The translator (the folder speech-models\\%ls) isn't next to "
                 "this program. Building the program puts it there; copy that folder with the program.", FOLDERS[which]);
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    char kind[32], v[32];
    int bad = setting(toml, "kind", kind, sizeof kind) || strcmp(kind, "marian") != 0;
    int *numbers[] = {&t->beams, &t->start, &t->pad, &t->end, &t->unknown, &t->layers, &t->heads, &t->head_size,
                      &t->vocabulary};
    const char *keys[] = {"beams", "start", "pad", "end", "unknown", "layers", "heads", "head_size", "vocabulary"};
    for (int i = 0; i < 9 && !bad; i++) {
        bad = setting(toml, keys[i], v, sizeof v);
        *numbers[i] = atoi(v);
    }
    bad = bad || setting(toml, "from", t->from, sizeof t->from) || setting(toml, "into", t->into, sizeof t->into) ||
          t->layers > MAX_LAYERS || t->beams < 1 || t->beams > MAX_BEAMS;
    free(toml);
    if (bad) {
        snprintf(t->problem, sizeof t->problem, "The translator's file %ls\\translator.toml names a kind of model "
                 "this program doesn't know, or is damaged. Build the program again.", FOLDERS[which]);
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    swprintf(path, MAX_PATH * 2, L"%sspeech-models\\%ls\\tokenizer.json", folder, FOLDERS[which]);
    if (sp_read_file(path, &json, &length) || read_vocabulary(t, json)) {
        if (json) free(json);
        snprintf(t->problem, sizeof t->problem, "The translator's vocabulary (%ls\\tokenizer.json) is missing or "
                 "damaged. Build the program again.", FOLDERS[which]);
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    free(json);
    if (!ort) {
        const OrtApiBase *base = OrtGetApiBase();
        ort = base ? base->GetApi(ORT_API_VERSION) : NULL;
        if (!ort) {
            snprintf(t->problem, sizeof t->problem, "The onnxruntime.dll next to this program is older than the one "
                     "it was built with. Build the program again.");
            sp_fail(problem, alloc, "%s", t->problem);
            return NULL;
        }
    }
    OrtStatus *status = NULL;
    OrtSessionOptions *options = NULL;
    if (!env) {  /* (one pool of threads for both translators) */
        OrtThreadingOptions *threads = NULL;
        status = ort->CreateThreadingOptions(&threads);
        if (!status) status = ort->CreateEnvWithGlobalThreadPools(ORT_LOGGING_LEVEL_ERROR, "alankar-speech", threads,
                                                                  &env);
        if (threads) ort->ReleaseThreadingOptions(threads);
    }
    if (!status && !memory) status = ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &memory);
    if (!status) status = ort->CreateSessionOptions(&options);
    if (!status) status = ort->DisablePerSessionThreads(options);
    if (!status) status = ort->SetSessionGraphOptimizationLevel(options, ORT_ENABLE_ALL);
    if (!status) {
        swprintf(path, MAX_PATH * 2, L"%sspeech-models\\%ls\\encoder.onnx", folder, FOLDERS[which]);
        status = ort->CreateSession(env, path, options, &t->encoder);
    }
    if (!status) {
        swprintf(path, MAX_PATH * 2, L"%sspeech-models\\%ls\\decoder.onnx", folder, FOLDERS[which]);
        status = ort->CreateSession(env, path, options, &t->decoder);
    }
    if (options) ort->ReleaseSessionOptions(options);
    if (status) {
        snprintf(t->problem, sizeof t->problem, "The translator %ls couldn't be loaded: %s", FOLDERS[which],
                 ort_problem(status));
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    static const char *parts[4] = {"decoder.key", "decoder.value", "encoder.key", "encoder.value"};
    for (int layer = 0; layer < t->layers; layer++)
        for (int k = 0; k < 4; k++) {
            char name[64];
            snprintf(name, sizeof name, "past_key_values.%d.%s", layer, parts[k]);
            t->past_names[layer * 4 + k] = _strdup(name);
            snprintf(name, sizeof name, "present.%d.%s", layer, parts[k]);
            t->present_names[layer * 4 + k] = _strdup(name);
        }
    t->ready = 1;
    return t;
}
#else
/* (Linux: the same, with the files' names in UTF-8, as Linux and ONNX Runtime take them there) */
static Translator *translator(int which, char **problem, Alloc alloc) {
    Translator *t = &translators[which];
    if (t->ready) return t;
    if (t->tried) {
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    t->tried = 1;
    static const char *FOLDERS[2] = {"english-hindi", "hindi-english"};
    char folder[MAX_PATH], path[MAX_PATH + 128];
    sp_exe_folder8(folder, sizeof folder);
    snprintf(path, sizeof path, "%sspeech-models/%s/translator.toml", folder, FOLDERS[which]);
    char *toml, *json = NULL;
    size_t length;
    if (sp_read_path(path, &toml, &length)) {
        snprintf(t->problem, sizeof t->problem, "The translator (the folder speech-models/%s) isn't next to "
                 "this program. Building the program puts it there; copy that folder with the program.", FOLDERS[which]);
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    char kind[32], v[32];
    int bad = setting(toml, "kind", kind, sizeof kind) || strcmp(kind, "marian") != 0;
    int *numbers[] = {&t->beams, &t->start, &t->pad, &t->end, &t->unknown, &t->layers, &t->heads, &t->head_size,
                      &t->vocabulary};
    const char *keys[] = {"beams", "start", "pad", "end", "unknown", "layers", "heads", "head_size", "vocabulary"};
    for (int i = 0; i < 9 && !bad; i++) {
        bad = setting(toml, keys[i], v, sizeof v);
        *numbers[i] = atoi(v);
    }
    bad = bad || setting(toml, "from", t->from, sizeof t->from) || setting(toml, "into", t->into, sizeof t->into) ||
          t->layers > MAX_LAYERS || t->beams < 1 || t->beams > MAX_BEAMS;
    free(toml);
    if (bad) {
        snprintf(t->problem, sizeof t->problem, "The translator's file %s/translator.toml names a kind of model "
                 "this program doesn't know, or is damaged. Build the program again.", FOLDERS[which]);
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    snprintf(path, sizeof path, "%sspeech-models/%s/tokenizer.json", folder, FOLDERS[which]);
    if (sp_read_path(path, &json, &length) || read_vocabulary(t, json)) {
        if (json) free(json);
        snprintf(t->problem, sizeof t->problem, "The translator's vocabulary (%s/tokenizer.json) is missing or "
                 "damaged. Build the program again.", FOLDERS[which]);
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    free(json);
    if (!ort) {
        const OrtApiBase *base = OrtGetApiBase();
        ort = base ? base->GetApi(ORT_API_VERSION) : NULL;
        if (!ort) {
            snprintf(t->problem, sizeof t->problem, "The libonnxruntime.so.1 next to this program is older than the "
                     "one it was built with. Build the program again.");
            sp_fail(problem, alloc, "%s", t->problem);
            return NULL;
        }
    }
    OrtStatus *status = NULL;
    OrtSessionOptions *options = NULL;
    if (!env) {  /* (one pool of threads for both translators) */
        OrtThreadingOptions *threads = NULL;
        status = ort->CreateThreadingOptions(&threads);
        if (!status) status = ort->CreateEnvWithGlobalThreadPools(ORT_LOGGING_LEVEL_ERROR, "alankar-speech", threads,
                                                                  &env);
        if (threads) ort->ReleaseThreadingOptions(threads);
    }
    if (!status && !memory) status = ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &memory);
    if (!status) status = ort->CreateSessionOptions(&options);
    if (!status) status = ort->DisablePerSessionThreads(options);
    if (!status) status = ort->SetSessionGraphOptimizationLevel(options, ORT_ENABLE_ALL);
    if (!status) {
        snprintf(path, sizeof path, "%sspeech-models/%s/encoder.onnx", folder, FOLDERS[which]);
        status = ort->CreateSession(env, path, options, &t->encoder);
    }
    if (!status) {
        snprintf(path, sizeof path, "%sspeech-models/%s/decoder.onnx", folder, FOLDERS[which]);
        status = ort->CreateSession(env, path, options, &t->decoder);
    }
    if (options) ort->ReleaseSessionOptions(options);
    if (status) {
        snprintf(t->problem, sizeof t->problem, "The translator %s couldn't be loaded: %s", FOLDERS[which],
                 ort_problem(status));
        sp_fail(problem, alloc, "%s", t->problem);
        return NULL;
    }
    static const char *parts[4] = {"decoder.key", "decoder.value", "encoder.key", "encoder.value"};
    for (int layer = 0; layer < t->layers; layer++)
        for (int k = 0; k < 4; k++) {
            char name[64];
            snprintf(name, sizeof name, "past_key_values.%d.%s", layer, parts[k]);
            t->past_names[layer * 4 + k] = _strdup(name);
            snprintf(name, sizeof name, "present.%d.%s", layer, parts[k]);
            t->present_names[layer * 4 + k] = _strdup(name);
        }
    t->ready = 1;
    return t;
}
#endif

/* --- pieces ------------------------------------------------------------------------------------------------------ */

static int utf8_length(unsigned char c) { return c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4; }

/* The pieces of one word (with the word-start mark, U+2581, before it): the split whose pieces' scores add up to
   the most. A character no piece has is the unknown piece. Adds the ids to ids. */
static void split_word(const Translator *t, const char *word, size_t n, int32_t *ids, int *count, int room) {
    char *w = (char *)malloc(n + 4);
    memcpy(w, "\xE2\x96\x81", 3);
    memcpy(w + 3, word, n);
    n += 3;
    double *best = (double *)malloc(sizeof(double) * (n + 1));
    int *from = (int *)malloc(sizeof(int) * (n + 1)), *piece = (int *)malloc(sizeof(int) * (n + 1));
    for (size_t i = 0; i <= n; i++) best[i] = -INFINITY, from[i] = -1, piece[i] = -1;
    best[0] = 0;
    for (size_t start = 0; start < n; start += 0) {
        if (best[start] > -INFINITY) {
            int any = 0;
            for (size_t end = start + (size_t)utf8_length((unsigned char)w[start]); end <= n && (int)(end - start) <=
                 t->longest; end += (size_t)utf8_length((unsigned char)w[end < n ? end : n - 1])) {
                int32_t id = find_piece(t, w + start, end - start);
                if (id >= 0) {
                    any = 1;
                    double score = best[start] + t->pieces[id].score;
                    if (score > best[end]) best[end] = score, from[end] = (int)start, piece[end] = id;
                }
                if (end == n) break;
            }
            size_t next = start + (size_t)utf8_length((unsigned char)w[start]);
            if (!any || best[next] == -INFINITY) {  /* (a character no piece starts with: unknown) */
                double score = best[start] - 100;
                if (score > best[next]) best[next] = score, from[next] = (int)start, piece[next] = t->unknown;
            }
        }
        start += (size_t)utf8_length((unsigned char)w[start]);
    }
    int found[1024], k = 0;
    for (int end = (int)n; end > 0 && k < 1024; end = from[end]) found[k++] = piece[end];
    while (k > 0 && *count < room) ids[(*count)++] = found[--k];
    free(w), free(best), free(from), free(piece);
}

static int split_text(const Translator *t, const char *text, int32_t *ids, int room) {
    int count = 0;
    const char *s = text;
    while (*s) {
        while (*s == ' ' || *s == '\t' || *s == '\n' || *s == '\r') s++;
        const char *e = s;
        while (*e && *e != ' ' && *e != '\t' && *e != '\n' && *e != '\r') e++;
        if (e > s) split_word(t, s, (size_t)(e - s), ids, &count, room - 1);
        s = e;
    }
    ids[count++] = t->end;
    return count;
}

/* --- running the models ---------------------------------------------------------------------------------------- */

static OrtValue *tensor(void *data, size_t bytes, const int64_t *shape, size_t dims, ONNXTensorElementDataType type) {
    OrtValue *v = NULL;
    OrtStatus *s = ort->CreateTensorWithDataAsOrtValue(memory, data, bytes, shape, dims, type, &v);
    if (s) ort->ReleaseStatus(s);
    return v;
}

static float *data_of(OrtValue *v) {
    float *d = NULL;
    ort->GetTensorMutableData(v, (void **)&d);
    return d;
}

typedef struct {  /* one run of the decoder for one beginning: its logits and the cache it made, shared by its children */
    OrtValue *outputs[1 + MAX_LAYERS * 4];
    int refs;
} Run;

typedef struct { double score; int32_t *tokens; int length; Run *run; int ended; } Beam;

static void release_run(Run *r, int layers) {
    if (!r || --r->refs > 0) return;
    for (int i = 0; i < 1 + layers * 4; i++)
        if (r->outputs[i]) ort->ReleaseValue(r->outputs[i]);
    free(r);
}

/* One sentence translated; the translation is added to out (with a space before it, if out has something). */
static int translate_sentence(Translator *t, const char *sentence, char **out, size_t *used, size_t *room,
                              char **problem, Alloc alloc) {
    int32_t pieces32[512];
    int n = split_text(t, sentence, pieces32, 512);
    if (n <= 1) return 0;
    int64_t ids[512], mask[512];
    for (int i = 0; i < n; i++) ids[i] = pieces32[i], mask[i] = 1;
    int64_t shape[2] = {1, n};
    OrtValue *input = tensor(ids, sizeof(int64_t) * (size_t)n, shape, 2, ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64);
    OrtValue *attention = tensor(mask, sizeof(int64_t) * (size_t)n, shape, 2, ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64);
    const char *encoder_in[2] = {"input_ids", "attention_mask"}, *encoder_out[1] = {"last_hidden_state"};
    const OrtValue *encoder_values[2] = {input, attention};
    OrtValue *hidden = NULL;
    OrtStatus *status = ort->Run(t->encoder, NULL, encoder_in, encoder_values, 2, encoder_out, 1, &hidden);
    ort->ReleaseValue(input);
    if (status) {
        ort->ReleaseValue(attention);
        return sp_fail(problem, alloc, "The translator couldn't read the text: %s", ort_problem(status));
    }
    int layers = t->layers, inputs = 4 + layers * 4, outputs_n = 1 + layers * 4;
    const char **in_names = (const char **)malloc(sizeof(char *) * (size_t)inputs);
    const char **out_names = (const char **)malloc(sizeof(char *) * (size_t)outputs_n);
    in_names[0] = "input_ids", in_names[1] = "encoder_attention_mask", in_names[2] = "encoder_hidden_states";
    in_names[3] = "use_cache_branch";
    out_names[0] = "logits";
    for (int i = 0; i < layers * 4; i++) in_names[4 + i] = t->past_names[i], out_names[1 + i] = t->present_names[i];
    float nothing[1] = {0};
    int64_t empty_shape[4] = {1, t->heads, 0, t->head_size};
    OrtValue *empty = tensor(nothing, 0, empty_shape, 4, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT);
    OrtValue **encoder_cache = (OrtValue **)calloc((size_t)layers * 2, sizeof(OrtValue *));  /* (from the first run) */
    int limit = n * 3 + 10 < 512 ? n * 3 + 10 : 512;
    Beam beams[MAX_BEAMS], next[MAX_BEAMS * MAX_BEAMS], finished[MAX_BEAMS];
    int live = 1, done = 0;
    beams[0] = (Beam){0, (int32_t *)malloc(sizeof(int32_t) * (size_t)(limit + 2)), 1, NULL, 0};
    beams[0].tokens[0] = t->start;
    int failed = 0;
    float *logp = (float *)malloc(sizeof(float) * (size_t)t->vocabulary);
    for (int step = 0; step < limit && live > 0 && done < t->beams && !failed; step++) {
        int candidates = 0;
        for (int b = 0; b < live && !failed; b++) {
            Beam *beam = &beams[b];
            int64_t last = beam->tokens[beam->length - 1], one[2] = {1, 1};
            bool cached = step > 0;
            int64_t scalar_shape[1] = {1};
            OrtValue *token = tensor(&last, sizeof last, one, 2, ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64);
            OrtValue *branch = tensor(&cached, sizeof cached, scalar_shape, 1, ONNX_TENSOR_ELEMENT_DATA_TYPE_BOOL);
            const OrtValue **values = (const OrtValue **)malloc(sizeof(OrtValue *) * (size_t)inputs);
            values[0] = token, values[1] = attention, values[2] = hidden, values[3] = branch;
            for (int layer = 0; layer < layers; layer++)
                for (int k = 0; k < 4; k++) {
                    const OrtValue *v = empty;
                    if (step > 0) v = k < 2 ? beam->run->outputs[1 + layer * 4 + k] : encoder_cache[layer * 2 + k - 2];
                    values[4 + layer * 4 + k] = v;
                }
            Run *run = (Run *)calloc(1, sizeof(Run));
            status = ort->Run(t->decoder, NULL, in_names, values, (size_t)inputs, out_names, (size_t)outputs_n,
                              run->outputs);
            free(values);
            ort->ReleaseValue(token), ort->ReleaseValue(branch);
            if (status) {
                sp_fail(problem, alloc, "The translator couldn't write the translation: %s", ort_problem(status));
                free(run);
                failed = 1;
                break;
            }
            if (step == 0 && b == 0)  /* (what the decoder makes of the encoder's output, the same at every step) */
                for (int layer = 0; layer < layers; layer++)
                    for (int k = 0; k < 2; k++) {
                        encoder_cache[layer * 2 + k] = run->outputs[1 + layer * 4 + 2 + k];
                        run->outputs[1 + layer * 4 + 2 + k] = NULL;
                    }
            else
                for (int layer = 0; layer < layers; layer++)
                    for (int k = 2; k < 4; k++) {  /* (only passed through: drop them) */
                        ort->ReleaseValue(run->outputs[1 + layer * 4 + k]);
                        run->outputs[1 + layer * 4 + k] = NULL;
                    }
            const float *logits = data_of(run->outputs[0]);
            double most = -INFINITY, sum = 0;
            for (int v = 0; v < t->vocabulary; v++)
                if (v != t->pad && logits[v] > most) most = logits[v];
            for (int v = 0; v < t->vocabulary; v++)
                if (v != t->pad) sum += exp(logits[v] - most);
            double norm = most + log(sum);
            for (int v = 0; v < t->vocabulary; v++) logp[v] = v == t->pad ? -INFINITY : (float)(logits[v] - norm);
            /* this beginning's beams best next pieces */
            int picked[MAX_BEAMS];
            for (int k = 0; k < t->beams; k++) {
                int best = -1;
                for (int v = 0; v < t->vocabulary; v++) {
                    int taken = 0;
                    for (int j = 0; j < k; j++) taken |= picked[j] == v;
                    if (!taken && (best < 0 || logp[v] > logp[best])) best = v;
                }
                picked[k] = best;
                Beam *c = &next[candidates++];
                c->score = beam->score + logp[best];
                c->length = beam->length + 1;
                c->tokens = (int32_t *)malloc(sizeof(int32_t) * (size_t)(limit + 2));
                memcpy(c->tokens, beam->tokens, sizeof(int32_t) * (size_t)beam->length);
                c->tokens[beam->length] = best;
                c->run = run;
                c->ended = best == t->end;
                run->refs++;
            }
        }
        for (int b = 0; b < live; b++) {
            release_run(beams[b].run, layers);
            free(beams[b].tokens);
        }
        if (failed) {
            for (int c = 0; c < candidates; c++) release_run(next[c].run, layers), free(next[c].tokens);
            break;
        }
        /* the best of the candidates carry on; one that has ended is put aside, scored by its length */
        for (int i = 1; i < candidates; i++)
            for (int j = i; j > 0 && next[j].score > next[j - 1].score; j--) {
                Beam swap = next[j];
                next[j] = next[j - 1], next[j - 1] = swap;
            }
        live = 0;
        for (int c = 0; c < candidates; c++) {
            Beam *x = &next[c];
            if (x->ended && done < t->beams && live < t->beams) {
                x->score /= (x->length - 1);
                release_run(x->run, layers);
                x->run = NULL;
                finished[done++] = *x;
            } else if (!x->ended && live < t->beams) {
                beams[live++] = *x;
            } else {
                release_run(x->run, layers);
                free(x->tokens);
            }
        }
    }
    free(logp);
    if (!failed) {
        const Beam *best = NULL;
        for (int i = 0; i < done; i++)
            if (!best || finished[i].score > best->score) best = &finished[i];
        if (!best && live > 0) best = &beams[0];
        if (best) {
            size_t start = *used;
            for (int i = 1; i < best->length; i++) {
                int32_t id = best->tokens[i];
                if (id == t->end || id == t->pad || id == t->unknown) continue;
                const char *p = t->pieces[id].piece;
                size_t m = strlen(p);
                if (*used + m + 4 > *room) *out = (char *)realloc(*out, *room = (*room + m) * 2);
                if (strncmp(p, "\xE2\x96\x81", 3) == 0) {
                    if (*used > 0) (*out)[(*used)++] = ' ';
                    p += 3, m -= 3;
                }
                memcpy(*out + *used, p, m);
                *used += m;
            }
            (*out)[*used] = 0;
            (void)start;
        }
    }
    for (int i = 0; i < live; i++) release_run(beams[i].run, layers), free(beams[i].tokens);
    for (int i = 0; i < done; i++) free(finished[i].tokens);
    for (int i = 0; i < layers * 2; i++)
        if (encoder_cache[i]) ort->ReleaseValue(encoder_cache[i]);
    free(encoder_cache);
    free(in_names), free(out_names);
    ort->ReleaseValue(empty), ort->ReleaseValue(attention), ort->ReleaseValue(hidden);
    return failed;
}

/* Where a sentence ends: after . ? ! or the Devanagari full stop (U+0964, ।), and at a line's end. */
static size_t sentence_end(const char *s) {
    for (size_t i = 0; s[i]; i++) {
        if (s[i] == '\n') return i + 1;
        if ((s[i] == '.' || s[i] == '?' || s[i] == '!') && (s[i + 1] == ' ' || s[i + 1] == 0 || s[i + 1] == '\n'))
            return i + 1;
        if ((unsigned char)s[i] == 0xE0 && (unsigned char)s[i + 1] == 0xA5 && (unsigned char)s[i + 2] == 0xA4)
            return i + 3;
    }
    return strlen(s);
}

/* text translated into Hindi (or English): the language it is in is the other one */
__declspec(dllexport) int alk_sp_translate(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *text = (const char *)(intptr_t)values[0], *into = (const char *)(intptr_t)values[1];
    int which = _stricmp(into, "Hindi") == 0 ? 0 : _stricmp(into, "English") == 0 ? 1 : -1;
    if (which < 0)
        return sp_fail(problem, alloc, "Text is translated into English or Hindi on this computer, not \"%s\". "
                       "'translated into ... by the AI' can do other languages.", into);
    Translator *t = translator(which, problem, alloc);
    if (!t) return 1;
    size_t room = strlen(text) * 3 + 64, used = 0;
    char *out = (char *)malloc(room);
    out[0] = 0;
    char *piece = (char *)malloc(strlen(text) + 1);
    for (const char *s = text; *s;) {
        size_t n = sentence_end(s);
        memcpy(piece, s, n);
        piece[n] = 0;
        if (translate_sentence(t, piece, &out, &used, &room, problem, alloc)) {
            free(out), free(piece);
            return 1;
        }
        s += n;
    }
    free(piece);
    *answer = (int64_t)(intptr_t)sp_text(out, alloc);
    free(out);
    return 0;
}
