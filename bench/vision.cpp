// The images and vision speed test in C++: the same work as bench/vision.alk, with the same methods as Alankar's
// bridge (alankar/bridges/vision), written as a C++ programmer would: std::vector for pixels, ONNX Runtime's C++
// API for the models, stb_image (from raylib's source) for files. Prints each kind's milliseconds for one, then what
// the work found, which must match the Alankar version's exactly; and saves the edited picture as cpp.bmp, which
// must be the same bytes as Alankar's alankar.bmp.
//
// Built by alankar/tools/bench_vision.py: cl /O2 /EHsc /std:c++17 /MT /fp:precise, with stb's folder and ONNX
// Runtime's include folder, linked with onnxruntime.lib; run where the Alankar version was built (so onnxruntime.dll
// and the folder vision-models are next to it).

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#define STBI_NO_PIC
#define STBI_NO_PNM
#include "stb_image.h"
#define STB_IMAGE_WRITE_STATIC
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "stb_image_write.h"
#define STB_IMAGE_RESIZE_STATIC
#define STB_IMAGE_RESIZE_IMPLEMENTATION
#include "stb_image_resize2.h"

#include <onnxruntime_cxx_api.h>

using std::int64_t;

struct Picture {
    int64_t width = 0, height = 0;
    std::vector<unsigned char> rgba;
};

// --- reading and saving -------------------------------------------------------------------------------------------

static int exif_orientation(const char *path) {
    FILE *f = std::fopen(path, "rb");
    if (!f) return 1;
    std::vector<unsigned char> d(65536);
    size_t n = std::fread(d.data(), 1, d.size(), f);
    std::fclose(f);
    if (n < 4 || d[0] != 0xFF || d[1] != 0xD8) return 1;
    size_t i = 2;
    while (i + 4 <= n && d[i] == 0xFF) {
        unsigned marker = d[i + 1], length = (unsigned)(d[i + 2] << 8 | d[i + 3]);
        if (marker == 0xDA || length < 2) break;
        if (marker == 0xE1 && i + 4 + length <= n + 2 && length >= 16 && std::memcmp(&d[i + 4], "Exif\0\0", 6) == 0) {
            const unsigned char *t = &d[i + 10];
            size_t room = length - 8;
            bool big = t[0] == 'M';
            auto u16 = [big](const unsigned char *p) { return big ? (unsigned)(p[0] << 8 | p[1]) : (unsigned)(p[1] << 8 | p[0]); };
            auto u32 = [big](const unsigned char *p) {
                return big ? ((uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]) : ((uint32_t)p[3] << 24 | p[2] << 16 | p[1] << 8 | p[0]);
            };
            uint32_t ifd = u32(t + 4);
            if (ifd + 2 > room) return 1;
            unsigned entries = u16(t + ifd);
            for (unsigned e = 0; e < entries && ifd + 2 + 12 * (e + 1) <= room; e++) {
                const unsigned char *entry = t + ifd + 2 + 12 * e;
                if (u16(entry) == 0x0112) {
                    unsigned value = u16(entry + 8);
                    return value >= 1 && value <= 8 ? (int)value : 1;
                }
            }
            return 1;
        }
        i += 2 + length;
    }
    return 1;
}

static Picture oriented(const Picture &in, int o) {
    int64_t w = in.width, h = in.height;
    Picture out;
    bool swap = o >= 5;
    out.width = swap ? h : w, out.height = swap ? w : h;
    out.rgba.resize((size_t)(w * h * 4));
    for (int64_t y = 0; y < out.height; y++)
        for (int64_t x = 0; x < out.width; x++) {
            int64_t sx, sy;
            switch (o) {
                case 2: sx = w - 1 - x, sy = y; break;
                case 3: sx = w - 1 - x, sy = h - 1 - y; break;
                case 4: sx = x, sy = h - 1 - y; break;
                case 5: sx = y, sy = x; break;
                case 6: sx = y, sy = h - 1 - x; break;
                case 7: sx = w - 1 - y, sy = h - 1 - x; break;
                default: sx = w - 1 - y, sy = x; break;
            }
            std::memcpy(&out.rgba[(y * out.width + x) * 4], &in.rgba[(sy * w + sx) * 4], 4);
        }
    return out;
}

static Picture load(const char *path) {
    int w, h, channels;
    unsigned char *pixels = stbi_load(path, &w, &h, &channels, 4);
    if (!pixels) throw std::runtime_error(std::string("can't read ") + path);
    Picture p;
    p.width = w, p.height = h;
    p.rgba.assign(pixels, pixels + (size_t)w * h * 4);
    stbi_image_free(pixels);
    int o = exif_orientation(path);
    return o == 1 ? p : oriented(p, o);
}

static void save(const Picture &p, const std::string &path) {
    int w = (int)p.width, h = (int)p.height;
    std::vector<unsigned char> rgb((size_t)w * h * 3);
    for (int64_t i = 0; i < (int64_t)w * h; i++)
        for (int c = 0; c < 3; c++) {
            unsigned a = p.rgba[i * 4 + 3];
            rgb[i * 3 + c] = (unsigned char)((p.rgba[i * 4 + c] * a + 255 * (255 - a) + 127) / 255);
        }
    bool bmp = path.size() > 4 && path.compare(path.size() - 4, 4, ".bmp") == 0;
    int ok = bmp ? stbi_write_bmp(path.c_str(), w, h, 3, rgb.data()) : stbi_write_jpg(path.c_str(), w, h, 3, rgb.data(), 90);
    if (!ok) throw std::runtime_error("can't save " + path);
}

// --- changes -------------------------------------------------------------------------------------------------------

static void resize_into(const unsigned char *in, int64_t w, int64_t h, unsigned char *out, int64_t ow, int64_t oh) {
    stbir_resize_uint8_srgb(in, (int)w, (int)h, (int)(w * 4), out, (int)ow, (int)oh, (int)(ow * 4), STBIR_RGBA);
}

static Picture scaled(const Picture &p, double percent) {
    Picture out;
    out.width = std::max<int64_t>(1, (int64_t)std::llround(p.width * percent / 100));
    out.height = std::max<int64_t>(1, (int64_t)std::llround(p.height * percent / 100));
    out.rgba.resize((size_t)(out.width * out.height * 4));
    resize_into(p.rgba.data(), p.width, p.height, out.rgba.data(), out.width, out.height);
    return out;
}

static Picture rotated(const Picture &p, double degrees_in) {
    double degrees = std::fmod(degrees_in, 360);
    if (degrees < 0) degrees += 360;
    int64_t w = p.width, h = p.height;
    double a = degrees * 3.14159265358979323846 / 180, c = std::cos(a), s = std::sin(a);
    Picture out;
    out.width = (int64_t)std::ceil(std::fabs(w * c) + std::fabs(h * s) - 1e-6);
    out.height = (int64_t)std::ceil(std::fabs(w * s) + std::fabs(h * c) - 1e-6);
    int64_t ow = out.width, oh = out.height;
    out.rgba.resize((size_t)(ow * oh * 4));
    const unsigned char *in = p.rgba.data();
    double cx = w / 2.0, cy = h / 2.0, ocx = ow / 2.0, ocy = oh / 2.0;
    for (int64_t y = 0; y < oh; y++)
        for (int64_t x = 0; x < ow; x++) {
            double dx = x + 0.5 - ocx, dy = y + 0.5 - ocy;
            double sx = c * dx + s * dy + cx - 0.5, sy = -s * dx + c * dy + cy - 0.5;
            unsigned char *o = &out.rgba[(y * ow + x) * 4];
            if (sx < -0.5 || sy < -0.5 || sx > w - 0.5 || sy > h - 0.5) {
                o[0] = o[1] = o[2] = 255, o[3] = 0;
                continue;
            }
            int64_t x0 = (int64_t)std::floor(sx), y0 = (int64_t)std::floor(sy);
            double fx = sx - x0, fy = sy - y0;
            for (int ch = 0; ch < 4; ch++) {
                double v = 0;
                for (int j = 0; j < 2; j++)
                    for (int i = 0; i < 2; i++) {
                        int64_t px = x0 + i < 0 ? 0 : x0 + i >= w ? w - 1 : x0 + i;
                        int64_t py = y0 + j < 0 ? 0 : y0 + j >= h ? h - 1 : y0 + j;
                        v += in[(py * w + px) * 4 + ch] * (i ? fx : 1 - fx) * (j ? fy : 1 - fy);
                    }
                o[ch] = (unsigned char)(v + 0.5);
            }
        }
    return out;
}

static unsigned char clamp255(double v) { return (unsigned char)(v < 0 ? 0 : v > 255 ? 255 : v + 0.5); }

static Picture sepia(Picture out) {
    for (int64_t i = 0; i < out.width * out.height; i++) {
        unsigned char *q = &out.rgba[i * 4];
        double r = q[0], g = q[1], b = q[2];
        q[0] = clamp255(0.393 * r + 0.769 * g + 0.189 * b);
        q[1] = clamp255(0.349 * r + 0.686 * g + 0.168 * b);
        q[2] = clamp255(0.272 * r + 0.534 * g + 0.131 * b);
    }
    return out;
}

static void box_widths(double sigma, int64_t widths[3]) {
    double ideal = std::sqrt(12 * sigma * sigma / 3 + 1);
    int64_t lower = (int64_t)std::floor(ideal);
    if (lower % 2 == 0) lower--;
    int64_t upper = lower + 2;
    double m = (12 * sigma * sigma - 3 * lower * lower - 12.0 * lower - 9) / (-4.0 * lower - 4);
    int64_t small = (int64_t)std::llround(m);
    for (int i = 0; i < 3; i++) widths[i] = i < small ? lower : upper;
}

static void box_line(const float *in, float *out, int64_t n, int64_t stride, int64_t radius) {
    double sum = 0, width = 2 * radius + 1;
    for (int64_t i = -radius - 1; i < radius; i++) sum += in[(i < 0 ? 0 : i >= n ? n - 1 : i) * stride];
    for (int64_t i = 0; i < n; i++) {
        int64_t add = i + radius, take = i - radius - 1;
        sum += in[(add >= n ? n - 1 : add) * stride] - in[(take < 0 ? 0 : take) * stride];
        out[i * stride] = (float)(sum / width);
    }
}

static void blur_in_place(Picture &p, double sigma) {
    int64_t w = p.width, h = p.height;
    std::vector<float> a((size_t)(w * h * 4)), b((size_t)(w * h * 4));
    for (size_t i = 0; i < a.size(); i++) a[i] = p.rgba[i];
    int64_t widths[3];
    box_widths(sigma, widths);
    for (int pass = 0; pass < 3; pass++) {
        int64_t radius = (widths[pass] - 1) / 2;
        for (int64_t y = 0; y < h; y++)
            for (int c = 0; c < 4; c++) box_line(&a[y * w * 4 + c], &b[y * w * 4 + c], w, 4, radius);
        for (int64_t x = 0; x < w; x++)
            for (int c = 0; c < 4; c++) box_line(&b[x * 4 + c], &a[x * 4 + c], h, w * 4, radius);
    }
    for (size_t i = 0; i < a.size(); i++) p.rgba[i] = clamp255(a[i]);
}

static Picture blurred(Picture out, double sigma) {
    blur_in_place(out, sigma);
    return out;
}

static Picture sharpened(Picture out) {
    Picture soft = blurred(out, 1.5);
    for (int64_t i = 0; i < out.width * out.height; i++)
        for (int c = 0; c < 3; c++) {
            int64_t k = i * 4 + c;
            out.rgba[k] = clamp255(out.rgba[k] + 1.0 * (out.rgba[k] - soft.rgba[k]));
        }
    return out;
}

// --- the models ----------------------------------------------------------------------------------------------------

static std::wstring folder() {
    wchar_t exe[MAX_PATH * 2];
    DWORD n = GetModuleFileNameW(nullptr, exe, MAX_PATH * 2);
    while (n > 0 && exe[n - 1] != L'\\' && exe[n - 1] != L'/') n--;
    return std::wstring(exe, n) + L"vision-models\\";
}

struct Models {
    Ort::ThreadingOptions threads;  // (one pool of threads for all four models, as the bridge has)
    Ort::Env env{threads, ORT_LOGGING_LEVEL_ERROR, "bench"};
    Ort::MemoryInfo memory = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    Ort::Session faces{nullptr}, things{nullptr}, text{nullptr}, reading{nullptr};
    bool half_in = false, half_out = false;
    std::string characters;

    Ort::Session open(const wchar_t *name) {
        Ort::SessionOptions options;
        options.DisablePerSessionThreads();
        options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
        return Ort::Session(env, (folder() + name).c_str(), options);
    }
    Models() {
        faces = open(L"faces.onnx"), things = open(L"things.onnx"), text = open(L"text.onnx"), reading = open(L"reading.onnx");
        half_in = reading.GetInputTypeInfo(0).GetTensorTypeAndShapeInfo().GetElementType() == ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16;
        half_out = reading.GetOutputTypeInfo(0).GetTensorTypeAndShapeInfo().GetElementType() == ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16;
        FILE *f = _wfopen((folder() + L"characters.txt").c_str(), L"rb");
        char list[200];
        size_t n = f ? std::fread(list, 1, sizeof list, f) : 0;
        if (f) std::fclose(f);
        characters.assign(list, n);
    }
    std::vector<Ort::Value> run(Ort::Session &session, void *data, size_t bytes, std::vector<int64_t> shape,
                                ONNXTensorElementDataType type, std::vector<const char *> outputs) {
        Ort::Value input = Ort::Value::CreateTensor(memory, data, bytes, shape.data(), shape.size(), type);
        Ort::AllocatorWithDefaultOptions allocator;
        auto name = session.GetInputNameAllocated(0, allocator);
        const char *names[] = {name.get()};
        return session.Run(Ort::RunOptions{nullptr}, names, &input, 1, outputs.data(), outputs.size());
    }
};

static std::vector<float> letterboxed(const Picture &p, int64_t size, float fill, double &scale) {
    double s = std::fmin((double)size / p.width, (double)size / p.height);
    int64_t rw = std::max<int64_t>(1, (int64_t)(p.width * s)), rh = std::max<int64_t>(1, (int64_t)(p.height * s));
    std::vector<unsigned char> small((size_t)(rw * rh * 4));
    resize_into(p.rgba.data(), p.width, p.height, small.data(), rw, rh);
    std::vector<float> planes((size_t)(3 * size * size), fill);
    for (int64_t y = 0; y < rh; y++)
        for (int64_t x = 0; x < rw; x++)
            for (int c = 0; c < 3; c++) planes[c * size * size + y * size + x] = small[(y * rw + x) * 4 + 2 - c];
    scale = s;
    return planes;
}

struct Box { float x1, y1, x2, y2, score; int kind; };

static float overlap(const Box &a, const Box &b) {
    float w = std::fmin(a.x2, b.x2) - std::fmax(a.x1, b.x1), h = std::fmin(a.y2, b.y2) - std::fmax(a.y1, b.y1);
    if (w <= 0 || h <= 0) return 0;
    float both = w * h, either = (a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - both;
    return either > 0 ? both / either : 0;
}

static int by_score(const void *a, const void *b) {
    float d = ((const Box *)b)->score - ((const Box *)a)->score;
    return d > 0 ? 1 : d < 0 ? -1 : 0;
}

static int by_place(const void *a, const void *b) {
    const Box *p = (const Box *)a, *q = (const Box *)b;
    if (p->x1 != q->x1) return p->x1 < q->x1 ? -1 : 1;
    return p->y1 < q->y1 ? -1 : p->y1 > q->y1;
}

static void best_boxes(std::vector<Box> &boxes, float limit) {
    // (qsort, as the bridge does: the order of boxes with equal scores is part of the answer)
    std::qsort(boxes.data(), boxes.size(), sizeof(Box), by_score);
    std::vector<Box> kept;
    for (const Box &b : boxes) {
        bool keep = true;
        for (const Box &k : kept)
            if (k.kind == b.kind && overlap(k, b) > limit) { keep = false; break; }
        if (keep) kept.push_back(b);
    }
    boxes = kept;
}

static void to_picture(std::vector<Box> &boxes, double scale, const Picture &p) {
    for (Box &b : boxes) {
        b.x1 = std::fmax(b.x1 / (float)scale, 0.0f), b.y1 = std::fmax(b.y1 / (float)scale, 0.0f);
        b.x2 = std::fmin(b.x2 / (float)scale, (float)p.width), b.y2 = std::fmin(b.y2 / (float)scale, (float)p.height);
    }
}

static std::vector<Box> find_faces(Models &m, const Picture &p) {
    double scale;
    std::vector<float> planes = letterboxed(p, 640, 0, scale);
    auto results = m.run(m.faces, planes.data(), planes.size() * sizeof(float), {1, 3, 640, 640},
                         ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT,
                         {"cls_8", "cls_16", "cls_32", "obj_8", "obj_16", "obj_32", "bbox_8", "bbox_16", "bbox_32"});
    std::vector<Box> boxes;
    const int strides[] = {8, 16, 32};
    for (int k = 0; k < 3; k++) {
        const float *cls = results[k].GetTensorData<float>(), *obj = results[3 + k].GetTensorData<float>(),
                    *bbox = results[6 + k].GetTensorData<float>();
        int s = strides[k], columns = 640 / s;
        for (int i = 0; i < columns * columns; i++) {
            float c = std::fmin(std::fmax(cls[i], 0.0f), 1.0f), o = std::fmin(std::fmax(obj[i], 0.0f), 1.0f);
            float score = std::sqrt(c * o);
            if (score < 0.75f) continue;
            float cx = (i % columns + bbox[i * 4]) * s, cy = (i / columns + bbox[i * 4 + 1]) * s;
            float w = std::exp(bbox[i * 4 + 2]) * s, h = std::exp(bbox[i * 4 + 3]) * s;
            boxes.push_back({cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, score, 0});
        }
    }
    best_boxes(boxes, 0.3f);
    to_picture(boxes, scale, p);
    std::qsort(boxes.data(), boxes.size(), sizeof(Box), by_place);
    return boxes;
}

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

static std::vector<Box> find_things(Models &m, const Picture &p) {
    double scale;
    std::vector<float> planes = letterboxed(p, 640, 114, scale);
    auto results = m.run(m.things, planes.data(), planes.size() * sizeof(float), {1, 3, 640, 640},
                         ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, {"output"});
    const float *rows = results[0].GetTensorData<float>();
    std::vector<Box> boxes;
    const int strides[] = {8, 16, 32};
    int64_t row = 0;
    for (int k = 0; k < 3; k++) {
        int s = strides[k], columns = 640 / s;
        for (int i = 0; i < columns * columns; i++, row++) {
            const float *d = rows + row * 85;
            int best = 0;
            for (int c = 1; c < 80; c++)
                if (d[5 + c] > d[5 + best]) best = c;
            float score = d[4] * d[5 + best];
            if (score < 0.45f) continue;
            float cx = (d[0] + i % columns) * s, cy = (d[1] + i / columns) * s;
            float w = std::exp(d[2]) * s, h = std::exp(d[3]) * s;
            boxes.push_back({cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, score, best});
        }
    }
    best_boxes(boxes, 0.5f);
    to_picture(boxes, scale, p);
    std::qsort(boxes.data(), boxes.size(), sizeof(Box), by_score);
    return boxes;
}

struct Area { int64_t x1, y1, x2, y2; };

static int by_reading_order(const void *a, const void *b) {
    const Area *p = (const Area *)a, *q = (const Area *)b;
    int64_t pc = (p->y1 + p->y2) / 2, qc = (q->y1 + q->y2) / 2, ph = p->y2 - p->y1;
    if (std::llabs(pc - qc) > ph / 2) return pc < qc ? -1 : 1;
    return p->x1 < q->x1 ? -1 : p->x1 > q->x1;
}

static std::vector<Area> find_text(Models &m, const Picture &p) {
    double s = std::fmin(1.0, 960.0 / std::max(p.width, p.height));
    int64_t rw = std::max<int64_t>(32, (int64_t)std::llround(p.width * s / 32) * 32);
    int64_t rh = std::max<int64_t>(32, (int64_t)std::llround(p.height * s / 32) * 32);
    std::vector<unsigned char> small((size_t)(rw * rh * 4));
    resize_into(p.rgba.data(), p.width, p.height, small.data(), rw, rh);
    const float MEAN[3] = {0.485f, 0.456f, 0.406f}, STD[3] = {0.229f, 0.224f, 0.225f};
    std::vector<float> planes((size_t)(3 * rw * rh));
    for (int64_t i = 0; i < rw * rh; i++)
        for (int c = 0; c < 3; c++) planes[c * rw * rh + i] = (small[i * 4 + 2 - c] / 255.0f - MEAN[c]) / STD[c];
    auto results = m.run(m.text, planes.data(), planes.size() * sizeof(float), {1, 3, rh, rw},
                         ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, {"4"});
    const float *map = results[0].GetTensorData<float>();
    std::vector<int32_t> patch((size_t)(rw * rh));
    std::vector<int64_t> queue((size_t)(rw * rh));
    std::vector<Area> areas;
    int32_t next = 0;
    for (int64_t start = 0; start < rw * rh; start++) {
        if (patch[start] || map[start] <= 0.3f) continue;
        patch[start] = ++next;
        int64_t head = 0, tail = 0, x1 = rw, y1 = rh, x2 = -1, y2 = -1, count = 0;
        double sum = 0;
        queue[tail++] = start;
        while (head < tail) {
            int64_t at = queue[head++], x = at % rw, y = at / rw;
            count++, sum += map[at];
            x1 = std::min(x1, x), x2 = std::max(x2, x), y1 = std::min(y1, y), y2 = std::max(y2, y);
            for (int dy = -1; dy <= 1; dy++)
                for (int dx = -1; dx <= 1; dx++) {
                    int64_t nx = x + dx, ny = y + dy;
                    if (nx < 0 || ny < 0 || nx >= rw || ny >= rh) continue;
                    int64_t k = ny * rw + nx;
                    if (!patch[k] && map[k] > 0.3f) patch[k] = next, queue[tail++] = k;
                }
        }
        int64_t w = x2 - x1 + 1, h = y2 - y1 + 1;
        if (w < 3 || h < 3 || sum / count < 0.5f) continue;
        double grow = (double)w * h * 1.5f / (2.0 * (w + h));
        double gx1 = x1 - grow, gy1 = y1 - grow, gx2 = x2 + 1 + grow, gy2 = y2 + 1 + grow;
        Area a = {(int64_t)std::floor(gx1 * p.width / rw), (int64_t)std::floor(gy1 * p.height / rh),
                  (int64_t)std::ceil(gx2 * p.width / rw), (int64_t)std::ceil(gy2 * p.height / rh)};
        a.x1 = std::max<int64_t>(a.x1, 0), a.y1 = std::max<int64_t>(a.y1, 0);
        a.x2 = std::min(a.x2, p.width), a.y2 = std::min(a.y2, p.height);
        areas.push_back(a);
    }
    std::qsort(areas.data(), areas.size(), sizeof(Area), by_reading_order);
    return areas;
}

static uint16_t to_half(float f) {
    uint32_t x;
    std::memcpy(&x, &f, 4);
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
    std::memcpy(&f, &x, 4);
    return f;
}

static std::string read_piece(Models &m, const Picture &p, Area a) {
    int64_t w = a.x2 - a.x1, h = a.y2 - a.y1;
    std::vector<unsigned char> crop((size_t)(w * h * 4)), squeezed(100 * 32 * 4);
    for (int64_t y = 0; y < h; y++)
        std::memcpy(&crop[y * w * 4], &p.rgba[((a.y1 + y) * p.width + a.x1) * 4], (size_t)(w * 4));
    resize_into(crop.data(), w, h, squeezed.data(), 100, 32);
    std::vector<float> planes(3 * 3200);
    std::vector<uint16_t> halves(3 * 3200);
    for (int i = 0; i < 3200; i++)
        for (int c = 0; c < 3; c++) {
            planes[c * 3200 + i] = (squeezed[i * 4 + 2 - c] - 127.5f) / 127.5f;
            halves[c * 3200 + i] = to_half(planes[c * 3200 + i]);
        }
    auto results = m.half_in
        ? m.run(m.reading, halves.data(), halves.size() * 2, {1, 3, 32, 100}, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16, {"out"})
        : m.run(m.reading, planes.data(), planes.size() * 4, {1, 3, 32, 100}, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, {"out"});
    auto dims = results[0].GetTensorTypeAndShapeInfo().GetShape();
    int64_t steps = dims[0], classes = dims[2];
    const void *scores = results[0].GetTensorRawData();
    std::string out;
    int64_t last = -1;
    for (int64_t t = 0; t < steps; t++) {
        int64_t best = 0;
        float best_score = -1e30f;
        for (int64_t c = 0; c < classes; c++) {
            float v = m.half_out ? from_half(((const uint16_t *)scores)[t * classes + c]) : ((const float *)scores)[t * classes + c];
            if (v > best_score) best_score = v, best = c;
        }
        if (best != last && best > 0 && best <= (int64_t)m.characters.size()) out += m.characters[(size_t)best - 1];
        last = best;
    }
    return out;
}

static std::vector<Area> split_words(const Picture &p, Area a) {
    int64_t w = a.x2 - a.x1, h = a.y2 - a.y1;
    if (w <= h * 3) return {a};
    auto brightness = [&](int64_t x, int64_t y) {
        const unsigned char *q = &p.rgba[((a.y1 + y) * p.width + a.x1 + x) * 4];
        return 0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2];
    };
    int64_t histogram[256] = {0};
    for (int64_t y = 0; y < h; y++)
        for (int64_t x = 0; x < w; x++) histogram[(int)brightness(x, y)]++;
    int64_t most = 0;
    for (int i = 1; i < 256; i++)
        if (histogram[i] > histogram[most]) most = i;
    double background = (double)most;
    std::vector<double> ink((size_t)w);
    for (int64_t x = 0; x < w; x++)
        for (int64_t y = 0; y < h; y++)
            if (std::fabs(brightness(x, y) - background) > 40) ink[x] += 1;
    std::vector<Area> words;
    int64_t gap = h / 3 > 2 ? h / 3 : 2, start = -1, blank = 0;
    for (int64_t x = 0; x <= w; x++) {
        bool empty = x == w || ink[x] < 1;
        if (!empty) {
            if (start < 0) start = x;
            blank = 0;
        } else if (start >= 0 && (++blank >= gap || x == w)) {
            int64_t end = x - blank + 1;
            if (words.size() < 64) words.push_back({a.x1 + (start > 2 ? start - 2 : 0), a.y1, a.x1 + (end + 2 < w ? end + 2 : w), a.y2});
            start = -1, blank = 0;
        }
    }
    if (words.empty()) return {a};
    return words;
}

static std::string read_text(Models &m, const Picture &p) {
    std::vector<Area> areas = find_text(m, p);
    std::string said;
    int64_t line_centre = -1, line_height = 0;
    for (const Area &area : areas) {
        int64_t centre = (area.y1 + area.y2) / 2;
        if (!said.empty()) said += line_centre >= 0 && std::llabs(centre - line_centre) <= line_height / 2 ? " " : "\n";
        line_centre = centre, line_height = area.y2 - area.y1;
        std::vector<Area> words = split_words(p, area);
        for (size_t k = 0; k < words.size(); k++) {
            if (k) said += " ";
            said += read_piece(m, p, words[k]);
        }
    }
    return said;
}

// --- the test ------------------------------------------------------------------------------------------------------

template <typename Work>
static double each(int times, Work work) {
    auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < times; i++) work();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count() / times;
}

static Picture edited(const Picture &photo) {
    return sharpened(blurred(sepia(rotated(scaled(photo, 50), 30)), 3));
}

static double confidence(float score) { return std::round(score * 1000) / 1000; }

int main() {
    try {
        Picture crew = load("crew.jpg"), dogs = load("astronaut_and_dogs.jpg"), sign = load("sign.png");
        Models m;
        find_faces(m, crew), find_things(m, dogs), read_text(m, sign);  // (each model's first run sets it up)
        double t_load = each(20, [&] { crew = load("crew.jpg"); });
        Picture done = edited(crew);
        double t_edit = each(10, [&] { done = edited(crew); });
        double t_save = each(10, [&] { save(done, "edited_cpp.jpg"); });
        std::vector<Box> faces = find_faces(m, crew);
        double t_faces = each(5, [&] { faces = find_faces(m, crew); });
        std::vector<Box> things = find_things(m, dogs);
        double t_things = each(5, [&] { things = find_things(m, dogs); });
        std::string text = read_text(m, sign);
        double t_text = each(5, [&] { text = read_text(m, sign); });
        save(done, "cpp.bmp");

        std::printf("load %.6f\nedit %.6f\nsave %.6f\nfaces %.6f\nthings %.6f\ntext %.6f\n", t_load, t_edit, t_save,
                    t_faces, t_things, t_text);
        std::printf("%lld\n%lld\n%lld\n%lld\n", (long long)crew.width, (long long)crew.height, (long long)done.width,
                    (long long)done.height);
        std::printf("%zu\n", faces.size());
        const Box &f = faces.at(0);
        std::printf("%ld\n%ld\n%ld\n%ld\n%g\n", std::lround(f.x1) + 1, std::lround(f.y1) + 1, std::lround(f.x2 - f.x1),
                    std::lround(f.y2 - f.y1), confidence(f.score));
        std::printf("%zu\n", things.size());
        const Box &t = things.at(0);
        std::printf("%s\n%ld\n%g\n", COCO[t.kind], std::lround(t.x1) + 1, confidence(t.score));
        std::printf("%s\n", text.c_str());
        return 0;
    } catch (const std::exception &problem) {
        std::fprintf(stderr, "%s\n", problem.what());
        return 1;
    }
}
