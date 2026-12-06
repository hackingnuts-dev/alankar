/* The images and vision pillar's pictures: read from a file (PNG, JPEG, BMP, GIF, TGA, PSD or HDR, turned the way a
   phone's JPEG says it should be), resized, scaled, cropped, rotated, flipped, filtered, and saved (PNG, JPEG or BMP).
   Pictures are 8-bit RGBA in memory. Reading, resizing and writing are stb_image, stb_image_resize2 and
   stb_image_write (public domain or MIT, Sean Barrett and others), from raylib's source folder, compiled in here
   with every function kept private to this file, so a program that also uses raylib has no clash.

   Every bridge call allocates the pictures it makes and never frees them (the program's values aren't freed), so a
   program that reads many photos would fill the memory: the pixels of pictures read from files are put aside, the
   least recently used first, once they hold more than 1 GB, and read again from their file if they are wanted.

   Each sentence is one bridge call: int alk_vis_...(const int64_t *values, int64_t *answer, char **problem,
   Alloc alloc). */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include "windows_files.h"  /* (alankar/bridges/linux: GetFileAttributesW) */
#endif

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#define STBI_WINDOWS_UTF8
#define STBI_NO_PIC
#define STBI_NO_PNM
#include "stb_image.h"
#define STB_IMAGE_WRITE_STATIC
#define STB_IMAGE_WRITE_IMPLEMENTATION
#define STBIW_WINDOWS_UTF8
#include "stb_image_write.h"
#define STB_IMAGE_RESIZE_STATIC
#define STB_IMAGE_RESIZE_IMPLEMENTATION
#include "stb_image_resize2.h"

#include "vision.h"

#define HELD_LIMIT ((uint64_t)1 << 30)  /* bytes of pixels read from files held at once, before some are put aside */

/* --- answers ---------------------------------------------------------------------------------------------------- */

int64_t vis_bits(double value) {
    int64_t b;
    memcpy(&b, &value, 8);
    return b;
}

static double decimal(int64_t bits) {
    double d;
    memcpy(&d, &bits, 8);
    return d;
}

char *vis_text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

int vis_fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[1600];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = vis_text(said, alloc);
    return 1;
}

VisPicture *vis_picture_of(int64_t record) {
    return (VisPicture *)(intptr_t)((const int64_t *)(intptr_t)record)[P_PIXELS];
}

int64_t *vis_record(VisPicture *p, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(PICTURE_FIELDS * 8);
    r[P_WIDTH] = p->width;
    r[P_HEIGHT] = p->height;
    r[P_FILE] = (int64_t)(intptr_t)vis_text(p->file, alloc);
    r[P_PIXELS] = (int64_t)(intptr_t)p;
    return r;
}

VisPicture *vis_new(int64_t width, int64_t height) {
    VisPicture *p = (VisPicture *)calloc(1, sizeof *p);
    if (!p) return NULL;
    p->width = width, p->height = height;
    p->rgba = (unsigned char *)malloc((size_t)(width * height * 4));
    if (!p->rgba) {
        free(p);
        return NULL;
    }
    return p;
}

static int answer_picture(VisPicture *p, int64_t *answer, char **problem, Alloc alloc) {
    if (!p) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    *answer = (int64_t)(intptr_t)vis_record(p, alloc);
    return 0;
}

/* --- pictures read from files, and the memory they hold ---------------------------------------------------------- */

static VisPicture *newest, *oldest;  /* pictures read from files whose pixels are held */
static uint64_t held, clock_ticks;

static void unlink_held(VisPicture *p) {
    if (p->newer) p->newer->older = p->older;
    else if (newest == p) newest = p->older;
    if (p->older) p->older->newer = p->newer;
    else if (oldest == p) oldest = p->newer;
    p->newer = p->older = NULL;
}

static void hold(VisPicture *p) {  /* most recently used, first */
    p->older = newest, p->newer = NULL;
    if (newest) newest->newer = p;
    newest = p;
    if (!oldest) oldest = p;
}

static void make_room(VisPicture *keep) {
    while (held > HELD_LIMIT && oldest && oldest != keep) {
        VisPicture *p = oldest;
        unlink_held(p);
        held -= (uint64_t)(p->width * p->height * 4);
        free(p->rgba);
        p->rgba = NULL;
    }
}

/* The orientation a JPEG's Exif data gives (1 to 8; 1: as stored), from its first 64 KB. */
static int exif_orientation(const char *path) {
    wchar_t wide[1040];
    if (!MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, 1040)) return 1;
    FILE *f = _wfopen(wide, L"rb");
    if (!f) return 1;
    unsigned char d[65536];
    size_t n = fread(d, 1, sizeof d, f);
    fclose(f);
    if (n < 4 || d[0] != 0xFF || d[1] != 0xD8) return 1;
    size_t i = 2;
    while (i + 4 <= n && d[i] == 0xFF) {
        unsigned marker = d[i + 1], length = (unsigned)(d[i + 2] << 8 | d[i + 3]);
        if (marker == 0xDA || length < 2) break;  /* (the picture's data starts: no Exif before it) */
        if (marker == 0xE1 && i + 4 + length <= n + 2 && length >= 16 && memcmp(d + i + 4, "Exif\0\0", 6) == 0) {
            const unsigned char *t = d + i + 10;
            size_t room = length - 8;
            int big = t[0] == 'M';
#define U16(p) (big ? (unsigned)((p)[0] << 8 | (p)[1]) : (unsigned)((p)[1] << 8 | (p)[0]))
#define U32(p) (big ? ((uint32_t)(p)[0] << 24 | (p)[1] << 16 | (p)[2] << 8 | (p)[3]) \
                    : ((uint32_t)(p)[3] << 24 | (p)[2] << 16 | (p)[1] << 8 | (p)[0]))
            uint32_t ifd = U32(t + 4);
            if (ifd + 2 > room) return 1;
            unsigned entries = U16(t + ifd);
            for (unsigned e = 0; e < entries && ifd + 2 + 12 * (e + 1) <= room; e++) {
                const unsigned char *entry = t + ifd + 2 + 12 * e;
                if (U16(entry) == 0x0112) {
                    unsigned value = U16(entry + 8);
                    return value >= 1 && value <= 8 ? (int)value : 1;
                }
            }
#undef U16
#undef U32
            return 1;
        }
        i += 2 + length;
    }
    return 1;
}

/* Pixels turned as Exif orientation o says (2 to 8): a new array, and the new width and height. */
static unsigned char *oriented(const unsigned char *in, int64_t w, int64_t h, int o, int64_t *ow, int64_t *oh) {
    int swap = o >= 5;
    *ow = swap ? h : w, *oh = swap ? w : h;
    unsigned char *out = (unsigned char *)malloc((size_t)(w * h * 4));
    if (!out) return NULL;
    for (int64_t y = 0; y < *oh; y++)
        for (int64_t x = 0; x < *ow; x++) {
            int64_t sx, sy;  /* where each pixel of the turned picture comes from */
            switch (o) {
                case 2: sx = w - 1 - x, sy = y; break;
                case 3: sx = w - 1 - x, sy = h - 1 - y; break;
                case 4: sx = x, sy = h - 1 - y; break;
                case 5: sx = y, sy = x; break;
                case 6: sx = y, sy = h - 1 - x; break;
                case 7: sx = w - 1 - y, sy = h - 1 - x; break;
                default: sx = w - 1 - y, sy = x; break;  /* 8 */
            }
            memcpy(out + (y * *ow + x) * 4, in + (sy * w + sx) * 4, 4);
        }
    return out;
}

/* A file's pixels (turned as its Exif data says): 0, or 1 with the problem said. */
static int read_file(const char *path, unsigned char **rgba, int64_t *width, int64_t *height, char **problem,
                     Alloc alloc) {
    int w, h, channels;
    unsigned char *pixels = stbi_load(path, &w, &h, &channels, 4);
    if (!pixels) {
        wchar_t wide[1040];
        int there = MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, 1040) &&
                    GetFileAttributesW(wide) != INVALID_FILE_ATTRIBUTES;
        if (!there) return vis_fail(problem, alloc, "There is no picture file \"%s\".", path);
        return vis_fail(problem, alloc, "\"%s\" couldn't be read as a picture (%s). Pictures can be PNG, JPEG, BMP, "
                        "GIF, TGA, PSD or HDR files.", path, stbi_failure_reason());
    }
    int o = exif_orientation(path);
    if (o != 1) {
        int64_t ow, oh;
        unsigned char *turned = oriented(pixels, w, h, o, &ow, &oh);
        if (turned) {
            stbi_image_free(pixels);
            pixels = turned, w = (int)ow, h = (int)oh;
        }
    }
    unsigned char *own = (unsigned char *)malloc((size_t)w * h * 4);
    if (!own) {
        stbi_image_free(pixels);
        return vis_fail(problem, alloc, "There isn't enough memory to read \"%s\".", path);
    }
    memcpy(own, pixels, (size_t)w * h * 4);
    stbi_image_free(pixels);
    *rgba = own, *width = w, *height = h;
    return 0;
}

unsigned char *vis_pixels(VisPicture *p, char **problem, Alloc alloc) {
    if (!p->file[0]) return p->rgba;
    p->used = ++clock_ticks;
    if (p->rgba) {
        unlink_held(p);
        hold(p);
        return p->rgba;
    }
    int64_t w, h;
    if (read_file(p->file, &p->rgba, &w, &h, problem, alloc)) return NULL;
    if (w != p->width || h != p->height) {
        free(p->rgba);
        p->rgba = NULL;
        vis_fail(problem, alloc, "The picture file \"%s\" has changed since it was read.", p->file);
        return NULL;
    }
    held += (uint64_t)(w * h * 4);
    hold(p);
    make_room(p);
    return p->rgba;
}

/* a picture from "photo.jpg" */
__declspec(dllexport) int alk_vis_load(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = (const char *)(intptr_t)values[0];
    if (strlen(path) >= 1040) return vis_fail(problem, alloc, "That file name is too long.");
    VisPicture *p = (VisPicture *)calloc(1, sizeof *p);
    if (!p) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    if (read_file(path, &p->rgba, &p->width, &p->height, problem, alloc)) {
        free(p);
        return 1;
    }
    snprintf(p->file, sizeof p->file, "%s", path);
    p->used = ++clock_ticks;
    held += (uint64_t)(p->width * p->height * 4);
    hold(p);
    make_room(p);
    return answer_picture(p, answer, problem, alloc);
}

/* --- saving ---------------------------------------------------------------------------------------------------- */

static int ends_with(const char *s, const char *end) {
    size_t n = strlen(s), m = strlen(end);
    return n >= m && _stricmp(s + n - m, end) == 0;
}

/* save photo to "small.jpg" (PNG, JPEG or BMP, by the file's ending) */
__declspec(dllexport) int alk_vis_save(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    VisPicture *p = vis_picture_of(values[0]);
    const char *path = (const char *)(intptr_t)values[1];
    unsigned char *rgba = vis_pixels(p, problem, alloc);
    if (!rgba) return 1;
    int w = (int)p->width, h = (int)p->height, ok;
    if (ends_with(path, ".png")) {
        int opaque = 1;
        for (int64_t i = 3; i < p->width * p->height * 4 && opaque; i += 4) opaque = rgba[i] == 255;
        if (opaque) {  /* (no see-through pixels: three channels, a smaller file) */
            unsigned char *rgb = (unsigned char *)malloc((size_t)w * h * 3);
            if (!rgb) return vis_fail(problem, alloc, "There isn't enough memory to save that picture.");
            for (int64_t i = 0; i < (int64_t)w * h; i++) memcpy(rgb + i * 3, rgba + i * 4, 3);
            ok = stbi_write_png(path, w, h, 3, rgb, w * 3);
            free(rgb);
        } else {
            ok = stbi_write_png(path, w, h, 4, rgba, w * 4);
        }
    } else if (ends_with(path, ".jpg") || ends_with(path, ".jpeg") || ends_with(path, ".bmp")) {
        unsigned char *rgb = (unsigned char *)malloc((size_t)w * h * 3);  /* (see-through parts: on white) */
        if (!rgb) return vis_fail(problem, alloc, "There isn't enough memory to save that picture.");
        for (int64_t i = 0; i < (int64_t)w * h; i++)
            for (int c = 0; c < 3; c++) {
                unsigned a = rgba[i * 4 + 3];
                rgb[i * 3 + c] = (unsigned char)((rgba[i * 4 + c] * a + 255 * (255 - a) + 127) / 255);
            }
        ok = ends_with(path, ".bmp") ? stbi_write_bmp(path, w, h, 3, rgb) : stbi_write_jpg(path, w, h, 3, rgb, 90);
        free(rgb);
    } else {
        return vis_fail(problem, alloc, "\"%s\" doesn't end with .png, .jpg, .jpeg or .bmp, the kinds of picture "
                        "file Alankar saves.", path);
    }
    if (!ok) return vis_fail(problem, alloc, "I couldn't save the picture to \"%s\" (is its folder there?).", path);
    return 0;
}

/* --- size and shape -------------------------------------------------------------------------------------------- */

void vis_resize(const unsigned char *in, int64_t w, int64_t h, unsigned char *out, int64_t ow, int64_t oh) {
    stbir_resize_uint8_srgb(in, (int)w, (int)h, (int)(w * 4), out, (int)ow, (int)oh, (int)(ow * 4), STBIR_RGBA);
}

static int resized(VisPicture *p, int64_t ow, int64_t oh, int64_t *answer, char **problem, Alloc alloc) {
    if (ow < 1 || oh < 1 || ow > 30000 || oh > 30000)
        return vis_fail(problem, alloc, "A picture is 1 to 30000 pixels each way, not %lld by %lld.", (long long)ow,
                        (long long)oh);
    unsigned char *in = vis_pixels(p, problem, alloc);
    if (!in) return 1;
    VisPicture *out = vis_new(ow, oh);
    if (!out) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    vis_resize(in, p->width, p->height, out->rgba, ow, oh);
    return answer_picture(out, answer, problem, alloc);
}

/* photo resized to 640 by 480 */
__declspec(dllexport) int alk_vis_resize(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    return resized(vis_picture_of(values[0]), values[1], values[2], answer, problem, alloc);
}

/* photo scaled to 50 percent */
__declspec(dllexport) int alk_vis_scale(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    double percent = decimal(values[1]);
    if (!(percent > 0 && percent <= 1000))
        return vis_fail(problem, alloc, "A picture is scaled to more than 0 and at most 1000 percent, not %g.",
                        percent);
    int64_t ow = (int64_t)llround(p->width * percent / 100), oh = (int64_t)llround(p->height * percent / 100);
    return resized(p, ow < 1 ? 1 : ow, oh < 1 ? 1 : oh, answer, problem, alloc);
}

/* photo cropped from 10, 20 to 200, 150 (pixels from 1, 1 at the top left; both corners kept) */
__declspec(dllexport) int alk_vis_crop(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    int64_t x1 = values[1], y1 = values[2], x2 = values[3], y2 = values[4];
    if (x1 < 1 || y1 < 1 || x2 > p->width || y2 > p->height)
        return vis_fail(problem, alloc, "The picture is %lld pixels across and %lld down (from 1, 1 at the top "
                        "left), so it can't be cropped from %lld, %lld to %lld, %lld.", (long long)p->width,
                        (long long)p->height, (long long)x1, (long long)y1, (long long)x2, (long long)y2);
    if (x2 < x1 || y2 < y1)
        return vis_fail(problem, alloc, "A picture is cropped from its top left corner to its bottom right: %lld, "
                        "%lld is above or left of %lld, %lld.", (long long)x2, (long long)y2, (long long)x1,
                        (long long)y1);
    unsigned char *in = vis_pixels(p, problem, alloc);
    if (!in) return 1;
    VisPicture *out = vis_new(x2 - x1 + 1, y2 - y1 + 1);
    if (!out) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    for (int64_t y = 0; y < out->height; y++)
        memcpy(out->rgba + y * out->width * 4, in + ((y1 - 1 + y) * p->width + (x1 - 1)) * 4,
               (size_t)(out->width * 4));
    return answer_picture(out, answer, problem, alloc);
}

/* photo rotated 90 degrees clockwise (any angle; minus turns it anticlockwise). A quarter turn is exact; any other
   angle makes a picture big enough to hold the whole turned one, see-through (and white) around it. */
__declspec(dllexport) int alk_vis_rotate(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    double degrees = fmod(decimal(values[1]), 360);
    if (degrees < 0) degrees += 360;
    unsigned char *in = vis_pixels(p, problem, alloc);
    if (!in) return 1;
    int64_t w = p->width, h = p->height;
    if (fabs(degrees - round(degrees / 90) * 90) < 1e-9) {
        int quarter = (int)llround(degrees / 90) % 4;
        if (quarter == 0) {
            VisPicture *out = vis_new(w, h);
            if (out) memcpy(out->rgba, in, (size_t)(w * h * 4));
            return answer_picture(out, answer, problem, alloc);
        }
        int64_t ow, oh;  /* (Exif's orientations: 6 is a quarter turn clockwise, 3 a half, 8 three quarters) */
        unsigned char *turned = oriented(in, w, h, quarter == 1 ? 6 : quarter == 2 ? 3 : 8, &ow, &oh);
        if (!turned) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
        VisPicture *out = (VisPicture *)calloc(1, sizeof *out);
        if (!out) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
        out->width = ow, out->height = oh, out->rgba = turned;
        return answer_picture(out, answer, problem, alloc);
    }
    double a = degrees * 3.14159265358979323846 / 180, c = cos(a), s = sin(a);
    int64_t ow = (int64_t)ceil(fabs(w * c) + fabs(h * s) - 1e-6), oh = (int64_t)ceil(fabs(w * s) + fabs(h * c) - 1e-6);
    VisPicture *out = vis_new(ow, oh);
    if (!out) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    double cx = w / 2.0, cy = h / 2.0, ocx = ow / 2.0, ocy = oh / 2.0;
    for (int64_t y = 0; y < oh; y++)
        for (int64_t x = 0; x < ow; x++) {
            /* (clockwise on the screen, where y goes down: the source point is the destination turned back) */
            double dx = x + 0.5 - ocx, dy = y + 0.5 - ocy;
            double sx = c * dx + s * dy + cx - 0.5, sy = -s * dx + c * dy + cy - 0.5;
            unsigned char *o = out->rgba + (y * ow + x) * 4;
            if (sx < -0.5 || sy < -0.5 || sx > w - 0.5 || sy > h - 0.5) {
                o[0] = o[1] = o[2] = 255, o[3] = 0;
                continue;
            }
            int64_t x0 = (int64_t)floor(sx), y0 = (int64_t)floor(sy);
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
    return answer_picture(out, answer, problem, alloc);
}

/* photo flipped (left to right), and photo flipped upside down */
static int flipped(const int64_t *values, int64_t *answer, char **problem, Alloc alloc, int upside_down) {
    VisPicture *p = vis_picture_of(values[0]);
    unsigned char *in = vis_pixels(p, problem, alloc);
    if (!in) return 1;
    int64_t ow, oh;
    unsigned char *turned = oriented(in, p->width, p->height, upside_down ? 4 : 2, &ow, &oh);
    VisPicture *out = turned ? (VisPicture *)calloc(1, sizeof *out) : NULL;
    if (!out) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    out->width = ow, out->height = oh, out->rgba = turned;
    return answer_picture(out, answer, problem, alloc);
}

__declspec(dllexport) int alk_vis_flip(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    return flipped(values, answer, problem, alloc, 0);
}

__declspec(dllexport) int alk_vis_flip_upside_down(const int64_t *values, int64_t *answer, char **problem,
                                                   Alloc alloc) {
    return flipped(values, answer, problem, alloc, 1);
}

/* --- filters --------------------------------------------------------------------------------------------------- */

static VisPicture *copy_of(VisPicture *p, char **problem, Alloc alloc) {
    unsigned char *in = vis_pixels(p, problem, alloc);
    if (!in) return NULL;
    VisPicture *out = vis_new(p->width, p->height);
    if (!out) {
        vis_fail(problem, alloc, "There isn't enough memory for that picture.");
        return NULL;
    }
    memcpy(out->rgba, in, (size_t)(p->width * p->height * 4));
    return out;
}

static unsigned char clamp255(double v) { return (unsigned char)(v < 0 ? 0 : v > 255 ? 255 : v + 0.5); }

/* photo in grey */
__declspec(dllexport) int alk_vis_grey(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *out = copy_of(vis_picture_of(values[0]), problem, alloc);
    if (!out) return 1;
    for (int64_t i = 0; i < out->width * out->height; i++) {
        unsigned char *q = out->rgba + i * 4;
        q[0] = q[1] = q[2] = clamp255(0.299 * q[0] + 0.587 * q[1] + 0.114 * q[2]);
    }
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* photo in sepia */
__declspec(dllexport) int alk_vis_sepia(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *out = copy_of(vis_picture_of(values[0]), problem, alloc);
    if (!out) return 1;
    for (int64_t i = 0; i < out->width * out->height; i++) {
        unsigned char *q = out->rgba + i * 4;
        double r = q[0], g = q[1], b = q[2];
        q[0] = clamp255(0.393 * r + 0.769 * g + 0.189 * b);
        q[1] = clamp255(0.349 * r + 0.686 * g + 0.168 * b);
        q[2] = clamp255(0.272 * r + 0.534 * g + 0.131 * b);
    }
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* photo brightened by 20 percent (and darkened: a negative percent) */
__declspec(dllexport) int alk_vis_brighten(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double percent = decimal(values[1]);
    if (!(percent >= -100 && percent <= 1000))
        return vis_fail(problem, alloc, "A picture is brightened by up to 1000 percent, or darkened by up to 100, "
                        "not %g.", fabs(percent));
    VisPicture *out = copy_of(vis_picture_of(values[0]), problem, alloc);
    if (!out) return 1;
    double times = 1 + percent / 100;
    for (int64_t i = 0; i < out->width * out->height; i++)
        for (int c = 0; c < 3; c++) out->rgba[i * 4 + c] = clamp255(out->rgba[i * 4 + c] * times);
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* Three box blurs one after another, each way: close to a Gaussian blur of the given sigma, in time that doesn't
   grow with it. Box widths from Kovesi's "Fast Almost-Gaussian Filtering" (2010). */
static void box_widths(double sigma, int64_t widths[3]) {
    double ideal = sqrt(12 * sigma * sigma / 3 + 1);
    int64_t lower = (int64_t)floor(ideal);
    if (lower % 2 == 0) lower--;
    int64_t upper = lower + 2;
    double m = (12 * sigma * sigma - 3 * lower * lower - 12.0 * lower - 9) / (-4.0 * lower - 4);
    int64_t small = (int64_t)llround(m);
    for (int i = 0; i < 3; i++) widths[i] = i < small ? lower : upper;
}

/* One box blur along rows (step 4: across) or columns, of one line of n values (stride apart) into out. */
static void box_line(const float *in, float *out, int64_t n, int64_t stride, int64_t radius) {
    double sum = 0, width = 2 * radius + 1;
    for (int64_t i = -radius - 1; i < radius; i++) sum += in[(i < 0 ? 0 : i >= n ? n - 1 : i) * stride];
    for (int64_t i = 0; i < n; i++) {
        int64_t add = i + radius, take = i - radius - 1;
        sum += in[(add >= n ? n - 1 : add) * stride] - in[(take < 0 ? 0 : take) * stride];
        out[i * stride] = (float)(sum / width);
    }
}

/* Blurs a box of the pixels (x, y from 0) in place, with a sigma of so many pixels. */
static void blur_area(unsigned char *rgba, int64_t full_width, int64_t x0, int64_t y0, int64_t w, int64_t h,
                      double sigma) {
    if (w < 1 || h < 1 || sigma <= 0) return;
    float *a = (float *)malloc((size_t)(w * h * 4) * sizeof(float)), *b = (float *)malloc((size_t)(w * h * 4) * sizeof(float));
    if (!a || !b) {
        free(a), free(b);
        return;
    }
    for (int64_t y = 0; y < h; y++)
        for (int64_t x = 0; x < w * 4; x++) a[y * w * 4 + x] = rgba[((y0 + y) * full_width + x0) * 4 + x];
    int64_t widths[3];
    box_widths(sigma, widths);
    for (int pass = 0; pass < 3; pass++) {
        int64_t radius = (widths[pass] - 1) / 2;
        for (int64_t y = 0; y < h; y++)
            for (int c = 0; c < 4; c++) box_line(a + y * w * 4 + c, b + y * w * 4 + c, w, 4, radius);
        for (int64_t x = 0; x < w; x++)
            for (int c = 0; c < 4; c++) box_line(b + x * 4 + c, a + x * 4 + c, h, w * 4, radius);
    }
    for (int64_t y = 0; y < h; y++)
        for (int64_t x = 0; x < w * 4; x++) rgba[((y0 + y) * full_width + x0) * 4 + x] = clamp255(a[y * w * 4 + x]);
    free(a), free(b);
}

void vis_blur_box(VisPicture *p, int64_t x, int64_t y, int64_t w, int64_t h) {
    if (x < 0) w += x, x = 0;
    if (y < 0) h += y, y = 0;
    if (x + w > p->width) w = p->width - x;
    if (y + h > p->height) h = p->height - y;
    double sigma = (w < h ? w : h) / 6.0;
    blur_area(p->rgba, p->width, x, y, w, h, sigma < 4 ? 4 : sigma);
}

/* photo blurred by 5 (pixels: how far the blur reaches, its sigma) */
__declspec(dllexport) int alk_vis_blur(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double sigma = decimal(values[1]);
    if (!(sigma > 0 && sigma <= 500))
        return vis_fail(problem, alloc, "A picture is blurred by more than 0 and at most 500 pixels, not %g.", sigma);
    VisPicture *out = copy_of(vis_picture_of(values[0]), problem, alloc);
    if (!out) return 1;
    blur_area(out->rgba, out->width, 0, 0, out->width, out->height, sigma);
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* photo sharpened: the difference from a blurred copy (sigma 1.5) added again (an unsharp mask) */
__declspec(dllexport) int alk_vis_sharpen(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    VisPicture *out = copy_of(p, problem, alloc);
    if (!out) return 1;
    unsigned char *blurred = (unsigned char *)malloc((size_t)(p->width * p->height * 4));
    if (!blurred) return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    memcpy(blurred, out->rgba, (size_t)(p->width * p->height * 4));
    blur_area(blurred, p->width, 0, 0, p->width, p->height, 1.5);
    for (int64_t i = 0; i < p->width * p->height; i++)
        for (int c = 0; c < 3; c++) {
            int64_t k = i * 4 + c;
            out->rgba[k] = clamp255(out->rgba[k] + 1.0 * (out->rgba[k] - blurred[k]));
        }
    free(blurred);
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* the edges in photo: how sharply the brightness changes at each pixel (Sobel), white on black */
__declspec(dllexport) int alk_vis_edges(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    VisPicture *p = vis_picture_of(values[0]);
    unsigned char *in = vis_pixels(p, problem, alloc);
    if (!in) return 1;
    int64_t w = p->width, h = p->height;
    float *grey = (float *)malloc((size_t)(w * h) * sizeof(float));
    VisPicture *out = vis_new(w, h);
    if (!grey || !out) {
        free(grey);
        return vis_fail(problem, alloc, "There isn't enough memory for that picture.");
    }
    for (int64_t i = 0; i < w * h; i++) grey[i] = (float)(0.299 * in[i * 4] + 0.587 * in[i * 4 + 1] + 0.114 * in[i * 4 + 2]);
    for (int64_t y = 0; y < h; y++)
        for (int64_t x = 0; x < w; x++) {
#define G(dx, dy) grey[(y + (dy) < 0 ? 0 : y + (dy) >= h ? h - 1 : y + (dy)) * w + \
                       (x + (dx) < 0 ? 0 : x + (dx) >= w ? w - 1 : x + (dx))]
            double gx = G(1, -1) + 2 * G(1, 0) + G(1, 1) - G(-1, -1) - 2 * G(-1, 0) - G(-1, 1);
            double gy = G(-1, 1) + 2 * G(0, 1) + G(1, 1) - G(-1, -1) - 2 * G(0, -1) - G(1, -1);
#undef G
            unsigned char *q = out->rgba + (y * w + x) * 4;
            q[0] = q[1] = q[2] = clamp255(sqrt(gx * gx + gy * gy) / 4);
            q[3] = 255;
        }
    free(grey);
    *answer = (int64_t)(intptr_t)vis_record(out, alloc);
    return 0;
}

/* --- drawing boxes, for the models' answers -------------------------------------------------------------------- */

void vis_draw_box(VisPicture *p, int64_t x, int64_t y, int64_t w, int64_t h, int64_t thickness,
                  const unsigned char colour[3]) {
    for (int64_t yy = y - thickness / 2; yy < y + h + (thickness + 1) / 2; yy++)
        for (int64_t xx = x - thickness / 2; xx < x + w + (thickness + 1) / 2; xx++) {
            if (xx < 0 || yy < 0 || xx >= p->width || yy >= p->height) continue;
            int edge = xx < x + (thickness + 1) / 2 || xx >= x + w - thickness / 2 ||
                       yy < y + (thickness + 1) / 2 || yy >= y + h - thickness / 2;
            if (!edge) continue;
            unsigned char *q = p->rgba + (yy * p->width + xx) * 4;
            q[0] = colour[0], q[1] = colour[1], q[2] = colour[2], q[3] = 255;
        }
}

/* how a picture's pixels are shown */
__declspec(dllexport) char *alk_vis_pixels_text(void *value, Alloc alloc) {
    const VisPicture *p = (const VisPicture *)value;
    char said[1200];
    if (p->file[0])
        snprintf(said, sizeof said, "a picture of %lld by %lld pixels, from %s", (long long)p->width,
                 (long long)p->height, p->file);
    else
        snprintf(said, sizeof said, "a picture of %lld by %lld pixels", (long long)p->width, (long long)p->height);
    return vis_text(said, alloc);
}
