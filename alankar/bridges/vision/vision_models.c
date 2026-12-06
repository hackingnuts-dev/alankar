/* The images and vision pillar's trained models, run by ONNX Runtime on the processor: finding faces (YuNet), finding
   and naming everyday things (YOLOX-S, the COCO dataset's 80 kinds) and reading text (PP-OCRv3's detector finds
   where it is, CRNN reads each piece). All four are from the OpenCV Zoo, pinned in alankar/toolchain/vision.toml, and
   kept in the folder vision-models next to the program, with their licences and a NOTICE.

   Faces are only found and counted: where each is, and how sure the model is. Nothing here, or anywhere in
   Alankar, recognises who a person is.

   Each picture is prepared as the OpenCV Zoo's own code prepares it (its demos: yunet.py, yolox.py, ppocr_det.py,
   crnn.py), and the models' answers are read the same way. Each sentence is one bridge call:
   int alk_vis_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc). */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include "windows_files.h"  /* (alankar/bridges/linux: the program's folder, wide file names, ORT_PATH) */
#endif

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <onnxruntime_c_api.h>

#ifndef _WIN32
/* (ONNX Runtime takes a model's path as UTF-8 on Linux, as wide text on Windows) */
#define CreateSession(env, path, options, session) CreateSession(env, ORT_PATH(path), options, session)
#endif

#include "vision.h"

static const OrtApi *ort;
static OrtEnv *env;
static OrtMemoryInfo *memory;
static char loaded_problem[1400];

enum { FACES, THINGS, TEXT, READING, MODELS };
static const wchar_t *FILES[MODELS] = {L"faces.onnx", L"things.onnx", L"text.onnx", L"reading.onnx"};
static OrtSession *sessions[MODELS];
static int tried[MODELS];
static ONNXTensorElementDataType reading_input, reading_output;  /* (float, or float16 for the fp16 model) */
static char characters[200];
static int character_count;

static const char *COCO[80] = {
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light",
    "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
    "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella", "handbag", "tie", "suitcase", "frisbee",
    "skis", "snowboard", "sports ball", "kite", "baseball bat", "baseball glove", "skateboard", "surfboard",
    "tennis racket", "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote", "keyboard", "cell phone",
    "microwave", "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase", "scissors", "teddy bear",
    "hair drier", "toothbrush"};

/* --- loading ---------------------------------------------------------------------------------------------------- */

static const char *ort_problem(OrtStatus *status) {
    static char said[1000];
    snprintf(said, sizeof said, "%s", ort->GetErrorMessage(status));
    ort->ReleaseStatus(status);
    return said;
}

#ifdef _WIN32
static void models_folder(wchar_t *out, size_t size) {
    wchar_t exe[MAX_PATH * 2];
    DWORD n = GetModuleFileNameW(NULL, exe, MAX_PATH * 2);
    while (n > 0 && exe[n - 1] != L'\\' && exe[n - 1] != L'/') n--;
    exe[n] = 0;
    swprintf(out, size, L"%svision-models\\", exe);
}
#else
static void models_folder(wchar_t *out, size_t size) {
    wchar_t exe[MAX_PATH * 2];
    DWORD n = GetModuleFileNameW(NULL, exe, MAX_PATH * 2);
    while (n > 0 && exe[n - 1] != L'/') n--;
    exe[n] = 0;
    swprintf(out, size, L"%svision-models/", exe);
}
#endif

static ONNXTensorElementDataType element_type(OrtSession *session, int input) {
    OrtTypeInfo *info = NULL;
    const OrtTensorTypeAndShapeInfo *tensor;
    ONNXTensorElementDataType type = ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT;
    if (!(input ? ort->SessionGetInputTypeInfo(session, 0, &info) : ort->SessionGetOutputTypeInfo(session, 0, &info)) &&
        !ort->CastTypeInfoToTensorInfo(info, &tensor))
        ort->GetTensorElementType(tensor, &type);
    if (info) ort->ReleaseTypeInfo(info);
    return type;
}

static OrtSession *model(int which, char **problem, Alloc alloc) {
    if (sessions[which]) return sessions[which];
    if (tried[which]) {
        vis_fail(problem, alloc, "%s", loaded_problem);
        return NULL;
    }
    tried[which] = 1;
    wchar_t folder[MAX_PATH * 2], path[MAX_PATH * 2];
    models_folder(folder, MAX_PATH * 2);
    swprintf(path, MAX_PATH * 2, L"%s%ls", folder, FILES[which]);
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) {
        snprintf(loaded_problem, sizeof loaded_problem, "The vision models aren't in the folder vision-models next "
                 "to this program. Building the program puts them there; copy that folder with the program.");
        vis_fail(problem, alloc, "%s", loaded_problem);
        return NULL;
    }
    if (!ort) {
        const OrtApiBase *base = OrtGetApiBase();
        ort = base ? base->GetApi(ORT_API_VERSION) : NULL;
        if (!ort) {
#ifdef _WIN32
            snprintf(loaded_problem, sizeof loaded_problem, "The onnxruntime.dll next to this program is older than "
                     "the one it was built with (%s). Build the program again.", base ? base->GetVersionString() : "?");
#else
            snprintf(loaded_problem, sizeof loaded_problem, "The " ORT_LIBRARY " next to this program is older "
                     "than the one it was built with (%s). Build the program again.",
                     base ? base->GetVersionString() : "?");
#endif
            vis_fail(problem, alloc, "%s", loaded_problem);
            return NULL;
        }
    }
    OrtStatus *status = NULL;
    OrtSessionOptions *options = NULL;
    if (!env) {  /* (one pool of threads for all four models: a pool each would fight over the processor's cores) */
        OrtThreadingOptions *threads = NULL;
        status = ort->CreateThreadingOptions(&threads);
        if (!status) status = ort->CreateEnvWithGlobalThreadPools(ORT_LOGGING_LEVEL_ERROR, "alankar", threads, &env);
        if (threads) ort->ReleaseThreadingOptions(threads);
    }
    if (status ||
        (!memory && (status = ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &memory))) ||
        (status = ort->CreateSessionOptions(&options)) ||
        (status = ort->DisablePerSessionThreads(options)) ||
        (status = ort->SetSessionGraphOptimizationLevel(options, ORT_ENABLE_ALL)) ||
        (status = ort->CreateSession(env, path, options, &sessions[which]))) {
        snprintf(loaded_problem, sizeof loaded_problem, "The vision model %ls couldn't be loaded: %s", FILES[which],
                 ort_problem(status));
        if (options) ort->ReleaseSessionOptions(options);
        sessions[which] = NULL;
        vis_fail(problem, alloc, "%s", loaded_problem);
        return NULL;
    }
    ort->ReleaseSessionOptions(options);
    if (which == READING) {
        reading_input = element_type(sessions[which], 1);
        reading_output = element_type(sessions[which], 0);
        wchar_t list[MAX_PATH * 2];
        swprintf(list, MAX_PATH * 2, L"%scharacters.txt", folder);
        FILE *f = _wfopen(list, L"rb");
        character_count = f ? (int)fread(characters, 1, sizeof characters - 1, f) : 0;
        if (f) fclose(f);
        if (character_count != 94) {
            snprintf(loaded_problem, sizeof loaded_problem, "The text reader's characters.txt is missing or "
                     "damaged. Build the program again.");
            vis_fail(problem, alloc, "%s", loaded_problem);
            ort->ReleaseSession(sessions[which]);
            sessions[which] = NULL;
            return NULL;
        }
    }
    return sessions[which];
}

/* One run: input (float or float16 data, as the model takes it) to its first output, as floats (n of them).
   NULL with the problem said if it fails. */
static float *run(OrtSession *session, const void *input, size_t bytes, const int64_t *shape, size_t dims,
                  ONNXTensorElementDataType in_type, const char *const *outputs, size_t output_count,
                  OrtValue **results, char **problem, Alloc alloc) {
    OrtValue *tensor = NULL;
    OrtStatus *status = ort->CreateTensorWithDataAsOrtValue(memory, (void *)input, bytes, shape, dims, in_type, &tensor);
    char *input_name = NULL;
    OrtAllocator *allocator = NULL;
    if (!status) status = ort->GetAllocatorWithDefaultOptions(&allocator);
    if (!status) status = ort->SessionGetInputName(session, 0, allocator, &input_name);
    for (size_t i = 0; i < output_count; i++) results[i] = NULL;
    if (!status) status = ort->Run(session, NULL, (const char *const *)&input_name, (const OrtValue *const *)&tensor,
                                   1, outputs, output_count, results);
    if (input_name) allocator->Free(allocator, input_name);
    if (tensor) ort->ReleaseValue(tensor);
    if (status) {
        vis_fail(problem, alloc, "The vision model couldn't look at the picture: %s", ort_problem(status));
        for (size_t i = 0; i < output_count; i++)
            if (results[i]) ort->ReleaseValue(results[i]);
        return NULL;
    }
    float *first = NULL;
    ort->GetTensorMutableData(results[0], (void **)&first);
    return first;
}

static float *data_of(OrtValue *value) {
    float *d = NULL;
    ort->GetTensorMutableData(value, (void **)&d);
    return d;
}

/* --- preparing pictures ----------------------------------------------------------------------------------------- */

/* The picture made to fit size by size (its shape kept, at the top left, the rest filled with fill), as the model
   takes it: blue, green and red planes, 0 to 255. scale: how much smaller (or bigger) it was made. */
static float *letterboxed(const unsigned char *rgba, int64_t w, int64_t h, int64_t size, float fill, double *scale) {
    double s = fmin((double)size / w, (double)size / h);
    int64_t rw = (int64_t)(w * s), rh = (int64_t)(h * s);
    if (rw < 1) rw = 1;
    if (rh < 1) rh = 1;
    unsigned char *small = (unsigned char *)malloc((size_t)(rw * rh * 4));
    float *planes = (float *)malloc((size_t)(3 * size * size) * sizeof(float));
    if (!small || !planes) {
        free(small), free(planes);
        return NULL;
    }
    vis_resize(rgba, w, h, small, rw, rh);
    for (int64_t i = 0; i < 3 * size * size; i++) planes[i] = fill;
    for (int64_t y = 0; y < rh; y++)
        for (int64_t x = 0; x < rw; x++) {
            const unsigned char *q = small + (y * rw + x) * 4;
            for (int c = 0; c < 3; c++) planes[c * size * size + y * size + x] = q[2 - c];  /* (B, G, R) */
        }
    free(small);
    *scale = s;
    return planes;
}

typedef struct { float x1, y1, x2, y2, score; int kind; } Box;

static float overlap(const Box *a, const Box *b) {
    float w = fminf(a->x2, b->x2) - fmaxf(a->x1, b->x1), h = fminf(a->y2, b->y2) - fmaxf(a->y1, b->y1);
    if (w <= 0 || h <= 0) return 0;
    float both = w * h, either = (a->x2 - a->x1) * (a->y2 - a->y1) + (b->x2 - b->x1) * (b->y2 - b->y1) - both;
    return either > 0 ? both / either : 0;
}

static int by_score(const void *a, const void *b) {
    float d = ((const Box *)b)->score - ((const Box *)a)->score;
    return d > 0 ? 1 : d < 0 ? -1 : 0;
}

static int by_place(const void *a, const void *b) {  /* left to right, then top to bottom */
    const Box *p = (const Box *)a, *q = (const Box *)b;
    if (p->x1 != q->x1) return p->x1 < q->x1 ? -1 : 1;
    return p->y1 < q->y1 ? -1 : p->y1 > q->y1;
}

/* Non-maximum suppression: the best boxes, dropping any that overlap a better one of the same kind by more than
   limit. The kept boxes are moved to the front; how many is returned. */
static int64_t best_boxes(Box *boxes, int64_t n, float limit) {
    qsort(boxes, (size_t)n, sizeof(Box), by_score);
    int64_t kept = 0;
    for (int64_t i = 0; i < n; i++) {
        int keep = 1;
        for (int64_t j = 0; j < kept && keep; j++)
            if (boxes[j].kind == boxes[i].kind && overlap(&boxes[j], &boxes[i]) > limit) keep = 0;
        if (keep) boxes[kept++] = boxes[i];
    }
    return kept;
}

/* --- faces (YuNet) ---------------------------------------------------------------------------------------------- */

#define FACE_SIZE 640
#define FACE_SURE 0.75f   /* how sure YuNet must be (0 to 1) */

/* The faces in a picture, in its own pixels (x, y from 0), left to right: how many (or -1 with the problem said). */
static int64_t find_faces(VisPicture *p, Box **found, char **problem, Alloc alloc) {
    OrtSession *session = model(FACES, problem, alloc);
    unsigned char *rgba = session ? vis_pixels(p, problem, alloc) : NULL;
    if (!rgba) return -1;
    double scale;
    float *planes = letterboxed(rgba, p->width, p->height, FACE_SIZE, 0, &scale);
    if (!planes) return vis_fail(problem, alloc, "There isn't enough memory to look at that picture."), -1;
    static const char *names[] = {"cls_8", "cls_16", "cls_32", "obj_8", "obj_16", "obj_32", "bbox_8", "bbox_16",
                                  "bbox_32"};
    OrtValue *results[9];
    int64_t shape[] = {1, 3, FACE_SIZE, FACE_SIZE};
    float *first = run(session, planes, (size_t)(3 * FACE_SIZE * FACE_SIZE) * sizeof(float), shape, 4,
                       ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, names, 9, results, problem, alloc);
    free(planes);
    if (!first) return -1;
    int64_t capacity = 64, n = 0;
    Box *boxes = (Box *)malloc((size_t)capacity * sizeof(Box));
    static const int strides[] = {8, 16, 32};
    for (int k = 0; k < 3; k++) {
        const float *cls = data_of(results[k]), *obj = data_of(results[3 + k]), *bbox = data_of(results[6 + k]);
        int s = strides[k], columns = FACE_SIZE / s, cells = columns * columns;
        for (int i = 0; i < cells; i++) {
            float c = fminf(fmaxf(cls[i], 0), 1), o = fminf(fmaxf(obj[i], 0), 1), score = sqrtf(c * o);
            if (score < FACE_SURE) continue;
            float cx = (i % columns + bbox[i * 4]) * s, cy = (i / columns + bbox[i * 4 + 1]) * s;
            float w = expf(bbox[i * 4 + 2]) * s, h = expf(bbox[i * 4 + 3]) * s;
            if (n == capacity) boxes = (Box *)realloc(boxes, (size_t)(capacity *= 2) * sizeof(Box));
            boxes[n++] = (Box){cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, score, 0};
        }
    }
    for (int i = 0; i < 9; i++) ort->ReleaseValue(results[i]);
    n = best_boxes(boxes, n, 0.3f);
    for (int64_t i = 0; i < n; i++) {
        Box *b = &boxes[i];
        b->x1 = fmaxf(b->x1 / (float)scale, 0), b->y1 = fmaxf(b->y1 / (float)scale, 0);
        b->x2 = fminf(b->x2 / (float)scale, (float)p->width), b->y2 = fminf(b->y2 / (float)scale, (float)p->height);
    }
    qsort(boxes, (size_t)n, sizeof(Box), by_place);
    *found = boxes;
    return n;
}

static int64_t *place_record(int64_t fields, int64_t at, const Box *b, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(fields * 8);
    r[at] = (int64_t)lroundf(b->x1) + 1;  /* (pixels from 1, 1 at the top left) */
    r[at + 1] = (int64_t)lroundf(b->y1) + 1;
    r[at + 2] = (int64_t)lroundf(b->x2 - b->x1);
    r[at + 3] = (int64_t)lroundf(b->y2 - b->y1);
    r[at + 4] = vis_bits(round(b->score * 1000) / 1000);
    return r;
}

static List *new_list(int64_t n, Alloc alloc) {
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = n ? n : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    return l;
}

/* the faces in photo: where each face is (x, y, width, height) and how sure the model is (confidence, 0 to 1) */
__declspec(dllexport) int alk_vis_faces(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    Box *boxes = NULL;
    int64_t n = find_faces(vis_picture_of(values[0]), &boxes, problem, alloc);
    if (n < 0) return 1;
    List *l = new_list(n, alloc);
    for (int64_t i = 0; i < n; i++) {
        int64_t *r = place_record(FACE_FIELDS, F_X, &boxes[i], alloc);
        l->items[l->length++] = (int64_t)(intptr_t)r;
    }
    free(boxes);
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

/* photo with the faces blurred: a copy in which no face can be made out */
__declspec(dllexport) int alk_vis_faces_blurred(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    Box *boxes = NULL;
    int64_t n = find_faces(p, &boxes, problem, alloc);
    if (n < 0) return 1;
    unsigned char *rgba = vis_pixels(p, problem, alloc);
    VisPicture *out = rgba ? vis_new(p->width, p->height) : NULL;
    if (!out) {
        free(boxes);
        return rgba ? vis_fail(problem, alloc, "There isn't enough memory for that picture.") : 1;
    }
    memcpy(out->rgba, rgba, (size_t)(p->width * p->height * 4));
    for (int64_t i = 0; i < n; i++) {  /* (a little more than the face itself, so its edges don't show) */
        float w = boxes[i].x2 - boxes[i].x1, h = boxes[i].y2 - boxes[i].y1;
        vis_blur_box(out, (int64_t)(boxes[i].x1 - w * 0.15f), (int64_t)(boxes[i].y1 - h * 0.15f),
                     (int64_t)(w * 1.3f), (int64_t)(h * 1.3f));
    }
    free(boxes);
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* --- things (YOLOX-S) ------------------------------------------------------------------------------------------- */

#define THING_SIZE 640
#define THING_SURE 0.45f

static int64_t find_things(VisPicture *p, Box **found, char **problem, Alloc alloc) {
    OrtSession *session = model(THINGS, problem, alloc);
    unsigned char *rgba = session ? vis_pixels(p, problem, alloc) : NULL;
    if (!rgba) return -1;
    double scale;
    float *planes = letterboxed(rgba, p->width, p->height, THING_SIZE, 114, &scale);
    if (!planes) return vis_fail(problem, alloc, "There isn't enough memory to look at that picture."), -1;
    static const char *names[] = {"output"};
    OrtValue *results[1];
    int64_t shape[] = {1, 3, THING_SIZE, THING_SIZE};
    float *rows = run(session, planes, (size_t)(3 * THING_SIZE * THING_SIZE) * sizeof(float), shape, 4,
                      ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, names, 1, results, problem, alloc);
    free(planes);
    if (!rows) return -1;
    int64_t capacity = 64, n = 0, row = 0;
    Box *boxes = (Box *)malloc((size_t)capacity * sizeof(Box));
    static const int strides[] = {8, 16, 32};
    for (int k = 0; k < 3; k++) {
        int s = strides[k], columns = THING_SIZE / s;
        for (int i = 0; i < columns * columns; i++, row++) {
            const float *d = rows + row * 85;
            int best = 0;
            for (int c = 1; c < 80; c++)
                if (d[5 + c] > d[5 + best]) best = c;
            float score = d[4] * d[5 + best];
            if (score < THING_SURE) continue;
            float cx = (d[0] + i % columns) * s, cy = (d[1] + i / columns) * s;
            float w = expf(d[2]) * s, h = expf(d[3]) * s;
            if (n == capacity) boxes = (Box *)realloc(boxes, (size_t)(capacity *= 2) * sizeof(Box));
            boxes[n++] = (Box){cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, score, best};
        }
    }
    ort->ReleaseValue(results[0]);
    n = best_boxes(boxes, n, 0.5f);
    for (int64_t i = 0; i < n; i++) {
        Box *b = &boxes[i];
        b->x1 = fmaxf(b->x1 / (float)scale, 0), b->y1 = fmaxf(b->y1 / (float)scale, 0);
        b->x2 = fminf(b->x2 / (float)scale, (float)p->width), b->y2 = fminf(b->y2 / (float)scale, (float)p->height);
    }
    qsort(boxes, (size_t)n, sizeof(Box), by_score);  /* (the surest first) */
    *found = boxes;
    return n;
}

/* the things in photo: each one's name (person, dog, car, cup, ...), where it is and how sure the model is */
__declspec(dllexport) int alk_vis_things(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    Box *boxes = NULL;
    int64_t n = find_things(vis_picture_of(values[0]), &boxes, problem, alloc);
    if (n < 0) return 1;
    List *l = new_list(n, alloc);
    for (int64_t i = 0; i < n; i++) {
        int64_t *r = place_record(THING_FIELDS, T_X, &boxes[i], alloc);
        r[T_NAME] = (int64_t)(intptr_t)vis_text(COCO[boxes[i].kind], alloc);
        l->items[l->length++] = (int64_t)(intptr_t)r;
    }
    free(boxes);
    *answer = (int64_t)(intptr_t)l;
    return 0;
}

/* photo with boxes around the faces (green) or the things (orange) */
__declspec(dllexport) int alk_vis_boxes(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    int faces = strcmp((const char *)(intptr_t)values[1], "faces") == 0;
    Box *boxes = NULL;
    int64_t n = faces ? find_faces(p, &boxes, problem, alloc) : find_things(p, &boxes, problem, alloc);
    if (n < 0) return 1;
    unsigned char *rgba = vis_pixels(p, problem, alloc);
    VisPicture *out = rgba ? vis_new(p->width, p->height) : NULL;
    if (!out) {
        free(boxes);
        return rgba ? vis_fail(problem, alloc, "There isn't enough memory for that picture.") : 1;
    }
    memcpy(out->rgba, rgba, (size_t)(p->width * p->height * 4));
    static const unsigned char GREEN[3] = {40, 200, 80}, ORANGE[3] = {255, 140, 0};
    int64_t thickness = (p->width > p->height ? p->width : p->height) / 300 + 2;
    for (int64_t i = 0; i < n; i++)
        vis_draw_box(out, (int64_t)boxes[i].x1, (int64_t)boxes[i].y1, (int64_t)(boxes[i].x2 - boxes[i].x1),
                     (int64_t)(boxes[i].y2 - boxes[i].y1), thickness, faces ? GREEN : ORANGE);
    free(boxes);
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* --- text (PP-OCRv3's detector, then CRNN) ---------------------------------------------------------------------- */

#define TEXT_SIDE 960      /* the longest side the detector looks at (PaddleOCR's own limit) */
#define TEXT_INK 0.3f      /* how sure, at a pixel, that it is text */
#define TEXT_SURE 0.5f     /* how sure, on average over a piece of text */
#define TEXT_GROW 1.5f     /* how far a piece of text's outline is grown back out (PaddleOCR's unclip ratio) */

typedef struct { int64_t x1, y1, x2, y2; } Area;

static int by_reading_order(const void *a, const void *b) {
    const Area *p = (const Area *)a, *q = (const Area *)b;
    int64_t pc = (p->y1 + p->y2) / 2, qc = (q->y1 + q->y2) / 2, ph = p->y2 - p->y1;
    if (llabs(pc - qc) > ph / 2) return pc < qc ? -1 : 1;  /* (another line) */
    return p->x1 < q->x1 ? -1 : p->x1 > q->x1;
}

/* The pieces of text the detector finds, in the picture's own pixels. */
static int64_t find_text(VisPicture *p, const unsigned char *rgba, Area **found, char **problem, Alloc alloc) {
    OrtSession *session = model(TEXT, problem, alloc);
    if (!session) return -1;
    double s = fmin(1.0, (double)TEXT_SIDE / (p->width > p->height ? p->width : p->height));
    int64_t rw = (int64_t)llround(p->width * s / 32) * 32, rh = (int64_t)llround(p->height * s / 32) * 32;
    if (rw < 32) rw = 32;
    if (rh < 32) rh = 32;
    unsigned char *small = (unsigned char *)malloc((size_t)(rw * rh * 4));
    float *planes = (float *)malloc((size_t)(3 * rw * rh) * sizeof(float));
    if (!small || !planes) {
        free(small), free(planes);
        return vis_fail(problem, alloc, "There isn't enough memory to look at that picture."), -1;
    }
    vis_resize(rgba, p->width, p->height, small, rw, rh);
    static const float MEAN[3] = {0.485f, 0.456f, 0.406f}, STD[3] = {0.229f, 0.224f, 0.225f};
    for (int64_t i = 0; i < rw * rh; i++)
        for (int c = 0; c < 3; c++)  /* (blue, green, red planes, each with its own mean, as PaddleOCR does) */
            planes[c * rw * rh + i] = (small[i * 4 + 2 - c] / 255.0f - MEAN[c]) / STD[c];
    free(small);
    static const char *names[1] = {"4"};
    OrtValue *results[1];
    int64_t shape[] = {1, 3, rh, rw};
    float *map = run(session, planes, (size_t)(3 * rw * rh) * sizeof(float), shape, 4,
                     ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, names, 1, results, problem, alloc);
    free(planes);
    if (!map) return -1;
    /* each patch of pixels that are probably text (8 ways connected): its box, if it is text on average */
    int32_t *patch = (int32_t *)calloc((size_t)(rw * rh), sizeof(int32_t));
    int64_t *queue = (int64_t *)malloc((size_t)(rw * rh) * sizeof(int64_t));
    int64_t capacity = 32, n = 0;
    Area *areas = (Area *)malloc((size_t)capacity * sizeof(Area));
    if (!patch || !queue || !areas) {
        free(patch), free(queue), free(areas);
        ort->ReleaseValue(results[0]);
        return vis_fail(problem, alloc, "There isn't enough memory to look at that picture."), -1;
    }
    int32_t next = 0;
    for (int64_t start = 0; start < rw * rh; start++) {
        if (patch[start] || map[start] <= TEXT_INK) continue;
        patch[start] = ++next;
        int64_t head = 0, tail = 0, x1 = rw, y1 = rh, x2 = -1, y2 = -1, count = 0;
        double sum = 0;
        queue[tail++] = start;
        while (head < tail) {
            int64_t at = queue[head++], x = at % rw, y = at / rw;
            count++, sum += map[at];
            if (x < x1) x1 = x;
            if (x > x2) x2 = x;
            if (y < y1) y1 = y;
            if (y > y2) y2 = y;
            for (int dy = -1; dy <= 1; dy++)
                for (int dx = -1; dx <= 1; dx++) {
                    int64_t nx = x + dx, ny = y + dy;
                    if (nx < 0 || ny < 0 || nx >= rw || ny >= rh) continue;
                    int64_t k = ny * rw + nx;
                    if (!patch[k] && map[k] > TEXT_INK) patch[k] = next, queue[tail++] = k;
                }
        }
        int64_t w = x2 - x1 + 1, h = y2 - y1 + 1;
        if (w < 3 || h < 3 || sum / count < TEXT_SURE) continue;
        double grow = (double)w * h * TEXT_GROW / (2.0 * (w + h));  /* (the outline grown back out) */
        double gx1 = x1 - grow, gy1 = y1 - grow, gx2 = x2 + 1 + grow, gy2 = y2 + 1 + grow;
        Area a = {(int64_t)floor(gx1 * p->width / rw), (int64_t)floor(gy1 * p->height / rh),
                  (int64_t)ceil(gx2 * p->width / rw), (int64_t)ceil(gy2 * p->height / rh)};
        if (a.x1 < 0) a.x1 = 0;
        if (a.y1 < 0) a.y1 = 0;
        if (a.x2 > p->width) a.x2 = p->width;
        if (a.y2 > p->height) a.y2 = p->height;
        if (n == capacity) areas = (Area *)realloc(areas, (size_t)(capacity *= 2) * sizeof(Area));
        areas[n++] = a;
    }
    free(patch), free(queue);
    ort->ReleaseValue(results[0]);
    qsort(areas, (size_t)n, sizeof(Area), by_reading_order);
    *found = areas;
    return n;
}

static uint16_t to_half(float f) {
    uint32_t x;
    memcpy(&x, &f, 4);
    uint32_t sign = (x >> 16) & 0x8000, exponent = (x >> 23) & 0xFF, mantissa = x & 0x7FFFFF;
    if (exponent == 0xFF) return (uint16_t)(sign | 0x7C00 | (mantissa ? 0x200 : 0));
    int e = (int)exponent - 127 + 15;
    if (e >= 31) return (uint16_t)(sign | 0x7C00);
    if (e <= 0) {
        if (e < -10) return (uint16_t)sign;
        mantissa |= 0x800000;
        uint32_t shifted = mantissa >> (14 - e);
        if ((mantissa >> (13 - e)) & 1) shifted++;
        return (uint16_t)(sign | shifted);
    }
    uint16_t h = (uint16_t)(sign | (e << 10) | (mantissa >> 13));
    if ((mantissa & 0x1FFF) > 0x1000 || ((mantissa & 0x1FFF) == 0x1000 && (h & 1))) h++;
    return h;
}

static float from_half(uint16_t h) {
    uint32_t sign = (uint32_t)(h & 0x8000) << 16, exponent = (h >> 10) & 0x1F, mantissa = h & 0x3FF, x;
    if (exponent == 0) {
        if (!mantissa) x = sign;
        else {
            int e = -1;
            do e++, mantissa <<= 1; while (!(mantissa & 0x400));
            x = sign | ((uint32_t)(127 - 15 - e) << 23) | ((mantissa & 0x3FF) << 13);
        }
    } else if (exponent == 31) {
        x = sign | 0x7F800000 | (mantissa << 13);
    } else {
        x = sign | ((exponent - 15 + 127) << 23) | (mantissa << 13);
    }
    float f;
    memcpy(&f, &x, 4);
    return f;
}

/* One piece of text read (CRNN): the area of the picture squeezed to 100 by 32, blue, green and red from -1 to 1;
   the best character at each of its steps, repeats and blanks dropped. Adds what it reads to out. */
static int read_piece(const unsigned char *rgba, int64_t full_width, Area a, char *out, size_t room, char **problem,
                      Alloc alloc) {
    OrtSession *session = model(READING, problem, alloc);
    if (!session) return 1;
    int64_t w = a.x2 - a.x1, h = a.y2 - a.y1;
    unsigned char *crop = (unsigned char *)malloc((size_t)(w * h * 4)), squeezed[100 * 32 * 4];
    if (!crop) return vis_fail(problem, alloc, "There isn't enough memory to read that picture.");
    for (int64_t y = 0; y < h; y++) memcpy(crop + y * w * 4, rgba + ((a.y1 + y) * full_width + a.x1) * 4, (size_t)(w * 4));
    vis_resize(crop, w, h, squeezed, 100, 32);
    free(crop);
    float planes[3 * 32 * 100];
    uint16_t halves[3 * 32 * 100];
    for (int i = 0; i < 32 * 100; i++)
        for (int c = 0; c < 3; c++) {
            planes[c * 3200 + i] = (squeezed[i * 4 + 2 - c] - 127.5f) / 127.5f;
            halves[c * 3200 + i] = to_half(planes[c * 3200 + i]);
        }
    int half = reading_input == ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16;
    static const char *names[1] = {"out"};
    OrtValue *results[1];
    int64_t shape[] = {1, 3, 32, 100};
    void *scores = run(session, half ? (void *)halves : (void *)planes, half ? sizeof halves : sizeof planes, shape, 4,
                       half ? ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16 : ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, names, 1,
                       results, problem, alloc);
    if (!scores) return 1;
    OrtTensorTypeAndShapeInfo *info;
    int64_t dims[3] = {0, 0, 0};
    ort->GetTensorTypeAndShape(results[0], &info);
    ort->GetDimensions(info, dims, 3);
    ort->ReleaseTensorTypeAndShapeInfo(info);
    int64_t steps = dims[0], classes = dims[2];
    int out_half = reading_output == ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16;
    size_t used = strlen(out);
    int64_t last = -1;
    for (int64_t t = 0; t < steps; t++) {
        int64_t best = 0;
        float best_score = -1e30f;
        for (int64_t c = 0; c < classes; c++) {
            float v = out_half ? from_half(((const uint16_t *)scores)[t * classes + c]) : ((const float *)scores)[t * classes + c];
            if (v > best_score) best_score = v, best = c;
        }
        if (best != last && best > 0 && best <= character_count && used + 1 < room) out[used++] = characters[best - 1];
        last = best;
    }
    out[used] = 0;
    ort->ReleaseValue(results[0]);
    return 0;
}

/* Where one area holds several words: its columns of plain background (as wide as a third of its height) split it,
   so each word is read on its own (the reader takes about 25 characters at most, and reads words best). */
static int64_t split_words(const unsigned char *rgba, int64_t full_width, Area a, Area *words, int64_t room) {
    int64_t w = a.x2 - a.x1, h = a.y2 - a.y1;
    if (w <= h * 3 || room < 2) {
        words[0] = a;
        return 1;
    }
    /* each column: how far its pixels stray from the area's typical (background) brightness */
    double *ink = (double *)calloc((size_t)w, sizeof(double));
    if (!ink) {
        words[0] = a;
        return 1;
    }
    int64_t histogram[256] = {0};
    for (int64_t y = 0; y < h; y++)
        for (int64_t x = 0; x < w; x++) {
            const unsigned char *q = rgba + ((a.y1 + y) * full_width + a.x1 + x) * 4;
            histogram[(int)(0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2])]++;
        }
    int64_t most = 0;
    for (int i = 1; i < 256; i++)
        if (histogram[i] > histogram[most]) most = i;
    double background = (double)most;  /* (the commonest brightness: the background, usually) */
    for (int64_t x = 0; x < w; x++)
        for (int64_t y = 0; y < h; y++) {
            const unsigned char *q = rgba + ((a.y1 + y) * full_width + a.x1 + x) * 4;
            double d = fabs(0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2] - background);
            if (d > 40) ink[x] += 1;
        }
    int64_t n = 0, gap = h / 3 > 2 ? h / 3 : 2, start = -1, blank = 0;
    for (int64_t x = 0; x <= w; x++) {
        int empty = x == w || ink[x] < 1;
        if (!empty) {
            if (start < 0) start = x;
            blank = 0;
        } else if (start >= 0 && (++blank >= gap || x == w)) {
            int64_t end = x - blank + 1;
            if (n < room) words[n++] = (Area){a.x1 + (start > 2 ? start - 2 : 0), a.y1,
                                              a.x1 + (end + 2 < w ? end + 2 : w), a.y2};
            start = -1, blank = 0;
        }
    }
    free(ink);
    if (n == 0) {
        words[0] = a;
        return 1;
    }
    return n;
}

/* the text in photo: what it says, line by line (words on a line separated by spaces) */
__declspec(dllexport) int alk_vis_text(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    unsigned char *rgba = vis_pixels(p, problem, alloc);
    if (!rgba) return 1;
    Area *areas = NULL;
    int64_t n = find_text(p, rgba, &areas, problem, alloc);
    if (n < 0) return 1;
    size_t room = 64 + (size_t)n * 64 * 8;
    char *said = (char *)calloc(room, 1);
    int64_t line_centre = -1, line_height = 0;
    for (int64_t i = 0; i < n; i++) {
        int64_t centre = (areas[i].y1 + areas[i].y2) / 2;
        if (said[0]) {
            int same_line = line_centre >= 0 && llabs(centre - line_centre) <= line_height / 2;
            strcat(said, same_line ? " " : "\n");
        }
        line_centre = centre, line_height = areas[i].y2 - areas[i].y1;
        Area words[64];
        int64_t count = split_words(rgba, p->width, areas[i], words, 64);
        for (int64_t k = 0; k < count; k++) {
            if (k) strcat(said, " ");
            if (read_piece(rgba, p->width, words[k], said, room, problem, alloc)) {
                free(areas), free(said);
                return 1;
            }
        }
    }
    free(areas);
    *answer = (int64_t)(intptr_t)vis_text(said, alloc);
    free(said);
    return 0;
}
