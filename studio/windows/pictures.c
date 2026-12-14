/* Alankar Studio: pictures and short videos for Ask AI and Fix with AI (included by ask_ai.c).
 *
 * Added by pasting (Ctrl+V: a picture, or files copied in File Explorer), by dropping files on the dialog, or with
 * its "Add picture or video..." button: PNG, JPEG, BMP and GIF pictures, and MP4 and GIF videos up to 30 seconds.
 * Each is shown as a small preview with a ✕ that removes it (or, from the keyboard: Tab to the previews, the arrow
 * keys, then Delete), so what will be sent is always in sight.
 *
 * A video: AI models read pictures, not video, so Studio looks at a frame every half second and keeps up to four,
 * in time order, across the whole video, each the one that changed most in its part of it (choose_frames), shown as
 * previews like any picture, each one removable. A video that shows nothing changing gives one.
 *
 * Read with Windows' own parts: the Windows Imaging Component for pictures (and GIF videos), Media Foundation for
 * MP4. Media Foundation is loaded only when a video is added: an "N" edition of Windows may not have it, and Studio
 * still starts and does everything else there (a GIF video works without it).
 *
 * Private: a picture is kept in Studio's memory while the dialog is open, and nowhere else. Only for See the cost
 * and for Send are they written, made no bigger than the model takes (picture_edge, the same as EDGES in
 * alankar/ai/pictures.py), to Studio's own temporary files, for 'alankar ask-ai' to read; they are deleted as soon
 * as it is done. Nothing is sent until Send is pressed. */

#include <math.h>
#include <wincodec.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <mferror.h>

#define PICTURES_MOST 8         /* (MOST in alankar/ai/pictures.py) */
#define PICTURE_KEPT_EDGE 1568  /* (the most any model is sent: a picture is kept no bigger) */
#define VIDEO_LONGEST 30.5      /* seconds (said as 30) */
#define VIDEO_STEP 0.5          /* a frame looked at every half second */
#define VIDEO_FRAMES 4          /* kept, at most */
#define VIDEO_MARKS 66          /* (frames looked at, at most: 30.5 s / 0.5, the first and the last) */
#define VIDEO_SAME 0.001        /* (frames are the same if less than 0.1% of the picture changed: about 5 cells) */
#define SIGNATURE_W 96          /* (fine enough to see a small sprite move: a game's sprites may be 1/40 of it) */
#define SIGNATURE_H 54
#define CHANGED 24              /* (a cell changed: by more than this, out of 255) */
#define ID_PICTURE_ADD 4105
#define ID_FIX_GAME 4106
#define ID_PICTURE_STRIP 4107

/* The previews, in points (at 100%): five to a row, under the Add button. */
#define CELL_W 112
#define CELL_H 64
#define CELL_LABEL 18
#define CELL_GAP 7
#define CELLS_IN_ROW 5
#define STRIP_TOP 36
#define CROSS 18

typedef struct {
    BYTE *pixels;          /* BGRA, the top row first, width * 4 bytes a row */
    int width, height;
    wchar_t label[200];    /* what it is, as the AI is told ("recording.mp4 at 0:04 (video frame 2 of 4)") */
    wchar_t brief[80];     /* under its preview */
    BOOL from_game;        /* "Include what the game showed" took it */
} Picture;

static Picture pictures[PICTURES_MOST];
static int picture_count;
static HWND picture_strip, picture_add;
static int picture_hover = -1, picture_focus = 0;
static wchar_t picture_problem[600];       /* why the last one couldn't be added ("" if it could) */
static void (*pictures_changed)(void);     /* the dialog's: the cost is shown again, the popup fitted again */
static BOOL testing_pictures;              /* (ALANKAR_STUDIO_TEST_PICTURES: tests may add files by message) */

static int pictures_to_send(void)
{
    return picture_count;
}

static int picture_edge(void)
{
    return !wcscmp(ai_provider, L"claude") || !wcscmp(ai_provider, L"openrouter") ? 1568 : 1024;
}

/* ---- reading pictures (the Windows Imaging Component) ---------------------------------------------------------- */

static IWICImagingFactory *wic(void)
{
    static IWICImagingFactory *factory;
    if (!factory)
        CoCreateInstance(&CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER, &IID_IWICImagingFactory,
                         (void **)&factory);
    return factory;
}

/* Its pixels, as BGRA, no bigger than LONGEST on the longer side (0: as it is); NULL if they can't be read. */
static BYTE *source_pixels(IWICBitmapSource *source, int longest, int *width, int *height)
{
    IWICBitmapSource *bgra = NULL;
    if (FAILED(WICConvertBitmapSource(&GUID_WICPixelFormat32bppBGRA, source, &bgra))) return NULL;
    UINT w = 0, h = 0;
    IWICBitmapSource_GetSize(bgra, &w, &h);
    IWICBitmapSource *use = bgra;
    IWICBitmapScaler *scaler = NULL;
    if (longest > 0 && (int)(w > h ? w : h) > longest) {
        UINT new_w = w >= h ? (UINT)longest : (UINT)max(1, MulDiv((int)w, longest, (int)h));
        UINT new_h = h > w ? (UINT)longest : (UINT)max(1, MulDiv((int)h, longest, (int)w));
        if (SUCCEEDED(IWICImagingFactory_CreateBitmapScaler(wic(), &scaler))
            && SUCCEEDED(IWICBitmapScaler_Initialize(scaler, bgra, new_w, new_h, WICBitmapInterpolationModeFant))) {
            use = (IWICBitmapSource *)scaler;
            w = new_w, h = new_h;
        }
    }
    BYTE *pixels = w && h ? malloc((size_t)w * h * 4) : NULL;
    HRESULT done = pixels ? IWICBitmapSource_CopyPixels(use, NULL, w * 4, w * h * 4, pixels) : E_OUTOFMEMORY;
    if (scaler) IWICBitmapScaler_Release(scaler);
    IWICBitmapSource_Release(bgra);
    if (FAILED(done)) {
        free(pixels);
        return NULL;
    }
    *width = (int)w, *height = (int)h;
    return pixels;
}

static IWICBitmap *pixels_source(const BYTE *pixels, int width, int height)
{
    IWICBitmap *bitmap = NULL;
    IWICImagingFactory_CreateBitmapFromMemory(wic(), (UINT)width, (UINT)height, &GUID_WICPixelFormat32bppBGRA,
                                              (UINT)width * 4, (UINT)(width * height * 4), (BYTE *)pixels, &bitmap);
    return bitmap;
}

/* The same pixels, no bigger than LONGEST (a new copy, or NULL). */
static BYTE *smaller_pixels(const BYTE *pixels, int width, int height, int longest, int *new_w, int *new_h)
{
    IWICBitmap *source = pixels_source(pixels, width, height);
    if (!source) return NULL;
    BYTE *made = source_pixels((IWICBitmapSource *)source, longest, new_w, new_h);
    IWICBitmap_Release(source);
    return made;
}

static void opaque(BYTE *pixels, int width, int height)
{
    for (size_t i = 3; i < (size_t)width * height * 4; i += 4) pixels[i] = 255;
}

/* Kept, as a preview (PIXELS are the picture's now); FALSE, with the reason, if there are already enough. */
static BOOL add_picture(BYTE *pixels, int width, int height, const wchar_t *label, const wchar_t *brief,
                        BOOL from_game)
{
    if (picture_count >= PICTURES_MOST) {
        free(pixels);
        swprintf(picture_problem, 600, L"Studio sends at most %d pictures at a time (a video's frames count too): "
                 L"remove one (its \x2715) to add another.", PICTURES_MOST);
        return FALSE;
    }
    if (width > PICTURE_KEPT_EDGE || height > PICTURE_KEPT_EDGE) {
        int w, h;
        BYTE *smaller = smaller_pixels(pixels, width, height, PICTURE_KEPT_EDGE, &w, &h);
        if (smaller) {
            free(pixels);
            pixels = smaller, width = w, height = h;
        }
    }
    Picture *p = &pictures[picture_count++];
    p->pixels = pixels, p->width = width, p->height = height, p->from_game = from_game;
    wcscpy_s(p->label, 200, label);
    wcscpy_s(p->brief, 80, brief);
    return TRUE;
}

static void remove_picture(int index)
{
    if (index < 0 || index >= picture_count) return;
    free(pictures[index].pixels);
    memmove(&pictures[index], &pictures[index + 1], (size_t)(picture_count - index - 1) * sizeof(Picture));
    picture_count--;
    memset(&pictures[picture_count], 0, sizeof(Picture));
    if (picture_focus >= picture_count) picture_focus = max(0, picture_count - 1);
}

static void clear_pictures(void)
{
    while (picture_count) remove_picture(picture_count - 1);
    picture_strip = picture_add = NULL;
    picture_hover = -1, picture_focus = 0;
    pictures_changed = NULL;
}

/* ---- videos: a frame every half second, and the few that differ most ------------------------------------------ */

typedef BOOL (*FrameSeen)(void *state, double seconds, const BYTE *bgra, int width, int height);

typedef struct {
    int count;
    double times[VIDEO_MARKS];
    BYTE signatures[VIDEO_MARKS][SIGNATURE_W * SIGNATURE_H];
    double next;
    double last_time;
    BYTE last_signature[SIGNATURE_W * SIGNATURE_H];
    int chosen[VIDEO_FRAMES], chosen_count;      /* (the second time through: the marks kept) */
    int taken;
    const wchar_t *name;
    BOOL added_all;
} Frames;

/* A small grey picture of the frame, to tell frames apart. */
static void signature(const BYTE *bgra, int width, int height, BYTE *out)
{
    for (int sy = 0; sy < SIGNATURE_H; sy++)
        for (int sx = 0; sx < SIGNATURE_W; sx++) {
            int x0 = sx * width / SIGNATURE_W, x1 = max(x0 + 1, (sx + 1) * width / SIGNATURE_W);
            int y0 = sy * height / SIGNATURE_H, y1 = max(y0 + 1, (sy + 1) * height / SIGNATURE_H);
            unsigned long total = 0, n = 0;
            for (int y = y0; y < y1; y += 2)
                for (int x = x0; x < x1; x += 2) {
                    const BYTE *p = bgra + ((size_t)y * width + x) * 4;
                    total += (p[0] * 29u + p[1] * 150u + p[2] * 77u) >> 8;
                    n++;
                }
            out[sy * SIGNATURE_W + sx] = (BYTE)(n ? total / n : 0);
        }
}

/* How much of the picture changed between two frames (0 to 1). (Measured on a game's recording: its frames differ
 * in 0.2 to 0.7% of the picture, the sprites moving over a background that stays; an average over the whole
 * picture can't tell them apart.) */
static double difference(const BYTE *a, const BYTE *b)
{
    int changed = 0;
    for (int i = 0; i < SIGNATURE_W * SIGNATURE_H; i++) changed += abs((int)a[i] - (int)b[i]) > CHANGED;
    return (double)changed / (SIGNATURE_W * SIGNATURE_H);
}

static BOOL frame_looked_at(void *given, double seconds, const BYTE *bgra, int width, int height)
{
    Frames *f = given;
    if (seconds + 1e-6 >= f->next && f->count < VIDEO_MARKS - 1) {
        f->times[f->count] = seconds;
        signature(bgra, width, height, f->signatures[f->count++]);
        f->next += VIDEO_STEP;
    } else {
        f->last_time = seconds;
        signature(bgra, width, height, f->last_signature);
    }
    return TRUE;
}

/* Up to VIDEO_FRAMES of the frames looked at, in time order, across the whole video: the first, then from each
 * later part (a quarter of it, for four) the frame that changed most from the one kept before it. A frame much
 * like the one before it isn't kept: a video in which nothing changes gives one picture. */
static void choose_frames(Frames *f)
{
    if (f->last_time > (f->count ? f->times[f->count - 1] : -1) + VIDEO_STEP / 2 && f->count < VIDEO_MARKS) {
        f->times[f->count] = f->last_time;   /* (the very last frame, if it is well after the last looked at) */
        memcpy(f->signatures[f->count++], f->last_signature, sizeof f->last_signature);
    }
    f->chosen_count = 0;
    if (!f->count) return;
    f->chosen[f->chosen_count++] = 0;
    int parts = min(VIDEO_FRAMES, f->count);
    for (int part = 1; part < parts; part++) {
        int from = part * f->count / parts, to = (part + 1) * f->count / parts, best = -1;
        double most = VIDEO_SAME;
        const BYTE *kept = f->signatures[f->chosen[f->chosen_count - 1]];
        for (int i = max(from, 1); i < to; i++) {
            double d = difference(f->signatures[i], kept);
            if (d > most) best = i, most = d;
        }
        if (best >= 0) f->chosen[f->chosen_count++] = best;
    }
}

static BOOL frame_kept(void *given, double seconds, const BYTE *bgra, int width, int height)
{
    Frames *f = given;
    for (int c = 0; c < f->chosen_count; c++) {
        if (fabs(f->times[f->chosen[c]] - seconds) > 1e-6) continue;
        f->times[f->chosen[c]] = -1000;   /* (taken: a frame with the same time again isn't) */
        int w, h;
        BYTE *copy = malloc((size_t)width * height * 4);
        if (!copy) return FALSE;
        memcpy(copy, bgra, (size_t)width * height * 4);
        BYTE *kept = width > PICTURE_KEPT_EDGE || height > PICTURE_KEPT_EDGE
                         ? smaller_pixels(copy, width, height, PICTURE_KEPT_EDGE, &w, &h) : NULL;
        if (kept) {
            free(copy);
            copy = kept, width = w, height = h;
        }
        int at = (int)seconds;
        wchar_t label[200], brief[80];
        swprintf(label, 200, L"%ls at %d:%02d (video frame %d of %d)", f->name, at / 60, at % 60, c + 1,
                 f->chosen_count);
        /* (under the preview: the time first, then the name without its ending, so a long name loses its end,
           not the time) */
        const wchar_t *dot = wcsrchr(f->name, L'.');
        int stem = (int)(dot ? dot - f->name : (ptrdiff_t)wcslen(f->name));
        swprintf(brief, 80, L"%d:%02d  %.*ls", at / 60, at % 60, stem, f->name);
        if (!add_picture(copy, width, height, label, brief, FALSE)) {
            f->added_all = FALSE;
            return FALSE;
        }
        f->taken++;
    }
    return f->taken < f->chosen_count;
}

/* GIF: each frame drawn over the ones before, as a browser shows it (its place, and what is cleared after it). */
static BOOL gif_number(IWICMetadataQueryReader *reader, const wchar_t *name, UINT *value)
{
    PROPVARIANT v;
    PropVariantInit(&v);
    BOOL found = reader && SUCCEEDED(IWICMetadataQueryReader_GetMetadataByName(reader, name, &v));
    if (found) *value = v.vt == VT_UI1 ? v.bVal : v.vt == VT_UI2 ? v.uiVal : v.vt == VT_UI4 ? v.ulVal : 0;
    PropVariantClear(&v);
    return found;
}

static BOOL walk_gif(IWICBitmapDecoder *decoder, UINT frames, FrameSeen seen, void *state, double *length)
{
    IWICMetadataQueryReader *whole = NULL;
    IWICBitmapDecoder_GetMetadataQueryReader(decoder, &whole);
    UINT width = 0, height = 0;
    gif_number(whole, L"/logscrdesc/Width", &width);
    gif_number(whole, L"/logscrdesc/Height", &height);
    if (whole) IWICMetadataQueryReader_Release(whole);
    if (!width || !height) return FALSE;
    BYTE *canvas = malloc((size_t)width * height * 4), *before = malloc((size_t)width * height * 4);
    if (!canvas || !before) {
        free(canvas);
        free(before);
        return FALSE;
    }
    memset(canvas, 0, (size_t)width * height * 4);
    opaque(canvas, (int)width, (int)height);
    double t = 0;
    BOOL going = TRUE;
    for (UINT i = 0; i < frames && going; i++) {
        IWICBitmapFrameDecode *frame = NULL;
        if (FAILED(IWICBitmapDecoder_GetFrame(decoder, i, &frame))) break;
        IWICMetadataQueryReader *reader = NULL;
        IWICBitmapFrameDecode_GetMetadataQueryReader(frame, &reader);
        UINT left = 0, top = 0, delay = 0, disposal = 0;
        gif_number(reader, L"/imgdesc/Left", &left);
        gif_number(reader, L"/imgdesc/Top", &top);
        gif_number(reader, L"/grctlext/Delay", &delay);
        gif_number(reader, L"/grctlext/Disposal", &disposal);
        if (reader) IWICMetadataQueryReader_Release(reader);
        int fw, fh;
        BYTE *drawn = source_pixels((IWICBitmapSource *)frame, 0, &fw, &fh);
        IWICBitmapFrameDecode_Release(frame);
        if (disposal == 3) memcpy(before, canvas, (size_t)width * height * 4);
        if (drawn) {
            for (int y = 0; y < fh && top + (UINT)y < height; y++)
                for (int x = 0; x < fw && left + (UINT)x < width; x++) {
                    const BYTE *from = drawn + ((size_t)y * fw + x) * 4;
                    if (!from[3]) continue;   /* (see-through: what was there stays) */
                    BYTE *to = canvas + ((size_t)(top + y) * width + left + x) * 4;
                    to[0] = from[0], to[1] = from[1], to[2] = from[2], to[3] = 255;
                }
            free(drawn);
        }
        going = seen(state, t, canvas, (int)width, (int)height);
        t += (delay <= 1 ? 10 : delay) / 100.0;   /* (hundredths of a second; 0 or 1 is shown as 0.1 s by browsers) */
        if (disposal == 2) {
            for (int y = 0; y < fh && top + (UINT)y < height; y++)
                memset(canvas + ((size_t)(top + y) * width + left) * 4, 0,
                       (size_t)min((UINT)fw, width - left) * 4);
            opaque(canvas, (int)width, (int)height);
        } else if (disposal == 3) {
            memcpy(canvas, before, (size_t)width * height * 4);
        }
    }
    free(canvas);
    free(before);
    *length = t;
    return TRUE;
}

static double gif_length(IWICBitmapDecoder *decoder, UINT frames)
{
    double t = 0;
    for (UINT i = 0; i < frames; i++) {
        IWICBitmapFrameDecode *frame = NULL;
        if (FAILED(IWICBitmapDecoder_GetFrame(decoder, i, &frame))) break;
        IWICMetadataQueryReader *reader = NULL;
        IWICBitmapFrameDecode_GetMetadataQueryReader(frame, &reader);
        UINT delay = 0;
        gif_number(reader, L"/grctlext/Delay", &delay);
        if (reader) IWICMetadataQueryReader_Release(reader);
        IWICBitmapFrameDecode_Release(frame);
        t += (delay <= 1 ? 10 : delay) / 100.0;
    }
    return t;
}

/* MP4: Media Foundation, loaded only now (see the top of this file). */
typedef HRESULT (WINAPI *MfStartup)(ULONG, DWORD);
typedef HRESULT (WINAPI *MfShutdown)(void);
typedef HRESULT (WINAPI *MfCreateAttributes)(IMFAttributes **, UINT32);
typedef HRESULT (WINAPI *MfCreateMediaType)(IMFMediaType **);
typedef HRESULT (WINAPI *MfCreateSourceReaderFromURL)(LPCWSTR, IMFAttributes *, IMFSourceReader **);

static struct {
    BOOL tried, found;
    MfStartup startup;
    MfShutdown shutdown;
    MfCreateAttributes create_attributes;
    MfCreateMediaType create_media_type;
    MfCreateSourceReaderFromURL create_reader;
} mf;

static BOOL media_foundation(void)
{
    if (mf.tried) return mf.found;
    mf.tried = TRUE;
    HMODULE plat = LoadLibraryExW(L"mfplat.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    HMODULE readwrite = LoadLibraryExW(L"mfreadwrite.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!plat || !readwrite) return FALSE;
    mf.startup = (MfStartup)(void *)GetProcAddress(plat, "MFStartup");
    mf.shutdown = (MfShutdown)(void *)GetProcAddress(plat, "MFShutdown");
    mf.create_attributes = (MfCreateAttributes)(void *)GetProcAddress(plat, "MFCreateAttributes");
    mf.create_media_type = (MfCreateMediaType)(void *)GetProcAddress(plat, "MFCreateMediaType");
    mf.create_reader = (MfCreateSourceReaderFromURL)(void *)GetProcAddress(readwrite, "MFCreateSourceReaderFromURL");
    mf.found = mf.startup && mf.shutdown && mf.create_attributes && mf.create_media_type && mf.create_reader;
    return mf.found;
}

/* The shown part of each frame (a video's frames may be a little bigger than what is shown). */
typedef struct {
    UINT32 coded_w, coded_h;
    LONG stride;
    int x, y, w, h;
} VideoShape;

static void video_shape(IMFSourceReader *reader, VideoShape *shape)
{
    IMFMediaType *type = NULL;
    memset(shape, 0, sizeof *shape);
    if (FAILED(IMFSourceReader_GetCurrentMediaType(reader, (DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM, &type))) return;
    UINT64 size = 0;
    IMFMediaType_GetUINT64(type, &MF_MT_FRAME_SIZE, &size);
    shape->coded_w = (UINT32)(size >> 32), shape->coded_h = (UINT32)size;
    UINT32 stride = 0;
    shape->stride = SUCCEEDED(IMFMediaType_GetUINT32(type, &MF_MT_DEFAULT_STRIDE, &stride)) ? (LONG)(INT32)stride
                                                                                            : (LONG)shape->coded_w * 4;
    shape->x = shape->y = 0, shape->w = (int)shape->coded_w, shape->h = (int)shape->coded_h;
    MFVideoArea area;
    if (SUCCEEDED(IMFMediaType_GetBlob(type, &MF_MT_MINIMUM_DISPLAY_APERTURE, (UINT8 *)&area, sizeof area, NULL))
        && area.Area.cx > 0 && area.Area.cy > 0 && area.OffsetX.value >= 0 && area.OffsetY.value >= 0
        && area.OffsetX.value + area.Area.cx <= (LONG)shape->coded_w
        && area.OffsetY.value + area.Area.cy <= (LONG)shape->coded_h) {
        shape->x = area.OffsetX.value, shape->y = area.OffsetY.value;
        shape->w = (int)area.Area.cx, shape->h = (int)area.Area.cy;
    }
    IMFMediaType_Release(type);
}

/* Each frame of the MP4 at PATH, in turn, to SEEN; *length: how long it is. FALSE, with why, if it can't be read. */
static BOOL walk_mp4(const wchar_t *path, FrameSeen seen, void *state, double *length, BOOL length_only,
                     wchar_t *why, size_t why_size)
{
    if (!media_foundation() || FAILED(mf.startup(MF_VERSION, MFSTARTUP_LITE))) {
        swprintf(why, why_size, L"This Windows has no Media Foundation (an \"N\" edition, without its Media Feature "
                 L"Pack), so Studio can't read MP4 videos here. Add a GIF of it, or screenshots, instead.");
        return FALSE;
    }
    IMFAttributes *settings = NULL;
    IMFSourceReader *reader = NULL;
    BOOL ok = FALSE;
    mf.create_attributes(&settings, 1);
    if (settings) IMFAttributes_SetUINT32(settings, &MF_SOURCE_READER_ENABLE_VIDEO_PROCESSING, TRUE);
    if (FAILED(mf.create_reader(path, settings, &reader))) {
        swprintf(why, why_size, L"%ls couldn't be read as a video.", file_name(path));
        goto done;
    }
    PROPVARIANT v;
    PropVariantInit(&v);
    *length = 0;
    if (SUCCEEDED(IMFSourceReader_GetPresentationAttribute(reader, (DWORD)MF_SOURCE_READER_MEDIASOURCE,
                                                           &MF_PD_DURATION, &v)))
        *length = (double)v.uhVal.QuadPart / 1e7;
    PropVariantClear(&v);
    if (length_only) {
        ok = TRUE;
        goto done;
    }
    IMFSourceReader_SetStreamSelection(reader, (DWORD)MF_SOURCE_READER_ALL_STREAMS, FALSE);
    IMFSourceReader_SetStreamSelection(reader, (DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM, TRUE);
    IMFMediaType *wanted = NULL;
    mf.create_media_type(&wanted);
    if (wanted) {
        IMFMediaType_SetGUID(wanted, &MF_MT_MAJOR_TYPE, &MFMediaType_Video);
        IMFMediaType_SetGUID(wanted, &MF_MT_SUBTYPE, &MFVideoFormat_RGB32);
    }
    HRESULT set = wanted ? IMFSourceReader_SetCurrentMediaType(reader, (DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM,
                                                               NULL, wanted) : E_FAIL;
    if (wanted) IMFMediaType_Release(wanted);
    if (FAILED(set)) {
        swprintf(why, why_size, L"%ls has no video in it that Windows can read.", file_name(path));
        goto done;
    }
    VideoShape shape;
    video_shape(reader, &shape);
    BYTE *frame = NULL;
    size_t frame_size = 0;
    BOOL going = TRUE;
    ok = TRUE;
    while (going) {
        DWORD stream = 0, flags = 0;
        LONGLONG time = 0;
        IMFSample *sample = NULL;
        if (FAILED(IMFSourceReader_ReadSample(reader, (DWORD)MF_SOURCE_READER_FIRST_VIDEO_STREAM, 0, &stream, &flags,
                                              &time, &sample)) || (flags & MF_SOURCE_READERF_ERROR)) {
            if (sample) IMFSample_Release(sample);
            break;
        }
        if (flags & MF_SOURCE_READERF_CURRENTMEDIATYPECHANGED) video_shape(reader, &shape);
        if (flags & MF_SOURCE_READERF_ENDOFSTREAM) {
            if (sample) IMFSample_Release(sample);
            break;
        }
        if (!sample) continue;
        IMFMediaBuffer *buffer = NULL;
        if (SUCCEEDED(IMFSample_ConvertToContiguousBuffer(sample, &buffer)) && shape.w > 0 && shape.h > 0) {
            size_t needed = (size_t)shape.w * shape.h * 4;
            if (needed > frame_size) {
                free(frame);
                frame = malloc(needed);
                frame_size = frame ? needed : 0;
            }
            IMF2DBuffer *two = NULL;
            BYTE *scan = NULL, *data = NULL;
            LONG pitch = shape.stride;
            DWORD got = 0;
            BOOL locked_2d = SUCCEEDED(IMFMediaBuffer_QueryInterface(buffer, &IID_IMF2DBuffer, (void **)&two))
                             && SUCCEEDED(IMF2DBuffer_Lock2D(two, &scan, &pitch));
            if (!locked_2d && SUCCEEDED(IMFMediaBuffer_Lock(buffer, &data, NULL, &got)))
                scan = pitch < 0 ? data + (size_t)(shape.coded_h - 1) * (size_t)(-pitch) : data;
            if (scan && frame) {
                for (int y = 0; y < shape.h; y++)
                    memcpy(frame + (size_t)y * shape.w * 4, scan + (LONG_PTR)(shape.y + y) * pitch + shape.x * 4,
                           (size_t)shape.w * 4);
                opaque(frame, shape.w, shape.h);
                going = seen(state, (double)time / 1e7, frame, shape.w, shape.h);
            }
            if (locked_2d) IMF2DBuffer_Unlock2D(two);
            else if (data) IMFMediaBuffer_Unlock(buffer);
            if (two) IMF2DBuffer_Release(two);
        }
        if (buffer) IMFMediaBuffer_Release(buffer);
        IMFSample_Release(sample);
    }
    free(frame);
done:
    if (reader) IMFSourceReader_Release(reader);
    if (settings) IMFAttributes_Release(settings);
    mf.shutdown();
    return ok;
}

static BOOL too_long(const wchar_t *path, double length)
{
    if (length <= VIDEO_LONGEST) return FALSE;
    swprintf(picture_problem, 600, L"%ls is %d seconds long: Studio takes videos up to 30 seconds. Cut it to the "
             L"part that shows the problem, or add screenshots of it.", file_name(path), (int)(length + 0.5));
    return TRUE;
}

/* A video's key frames, as pictures (looked at once to choose them, then again to keep them). */
static BOOL add_video(const wchar_t *path, IWICBitmapDecoder *gif, UINT gif_frames)
{
    Frames *f = calloc(1, sizeof(Frames));
    if (!f) return FALSE;
    f->name = file_name(path);
    double length = 0;
    BOOL ok;
    if (gif) {
        ok = !too_long(path, gif_length(gif, gif_frames)) && walk_gif(gif, gif_frames, frame_looked_at, f, &length);
    } else {
        ok = walk_mp4(path, NULL, NULL, &length, TRUE, picture_problem, 600) && !too_long(path, length)
             && walk_mp4(path, frame_looked_at, f, &length, FALSE, picture_problem, 600);
    }
    if (ok) {
        choose_frames(f);
        if (!f->chosen_count) {
            swprintf(picture_problem, 600, L"No frames could be read from %ls.", f->name);
            ok = FALSE;
        } else if (picture_count + f->chosen_count > PICTURES_MOST) {
            swprintf(picture_problem, 600, L"%ls gives %d pictures, and only %d more fit (Studio sends at most %d "
                     L"at a time): remove some first (the \x2715 on each).", f->name, f->chosen_count,
                     PICTURES_MOST - picture_count, PICTURES_MOST);
            ok = FALSE;
        } else {
            f->added_all = TRUE;
            ok = gif ? walk_gif(gif, gif_frames, frame_kept, f, &length)
                     : walk_mp4(path, frame_kept, f, &length, FALSE, picture_problem, 600);
            ok = ok && f->added_all && f->taken == f->chosen_count;
            if (!ok && !picture_problem[0])
                swprintf(picture_problem, 600, L"Not all of %ls's frames could be read.", f->name);
        }
    }
    free(f);
    return ok;
}

static const wchar_t *extension_of(const wchar_t *path)
{
    const wchar_t *dot = wcsrchr(path, L'.'), *slash = wcsrchr(path, L'\\');
    return dot && (!slash || dot > slash) ? dot : L"";
}

/* A picture or video file, added (see the top of this file); FALSE, with the reason in picture_problem, if not. */
static BOOL add_picture_file(const wchar_t *path, const wchar_t *label, const wchar_t *brief, BOOL from_game)
{
    const wchar_t *ext = extension_of(path);
    if (!_wcsicmp(ext, L".mp4") || !_wcsicmp(ext, L".m4v")) return add_video(path, NULL, 0);
    if (_wcsicmp(ext, L".png") && _wcsicmp(ext, L".jpg") && _wcsicmp(ext, L".jpeg") && _wcsicmp(ext, L".bmp")
        && _wcsicmp(ext, L".gif")) {
        swprintf(picture_problem, 600, L"%ls isn't a picture or a video Studio can add: PNG, JPEG, BMP or GIF "
                 L"pictures, and MP4 or GIF videos (up to 30 seconds).", file_name(path));
        return FALSE;
    }
    IWICBitmapDecoder *decoder = NULL;
    if (!wic() || FAILED(IWICImagingFactory_CreateDecoderFromFilename(wic(), path, NULL, GENERIC_READ,
                                                                      WICDecodeMetadataCacheOnDemand, &decoder))) {
        swprintf(picture_problem, 600, L"%ls couldn't be read as a picture.", file_name(path));
        return FALSE;
    }
    UINT frames = 0;
    IWICBitmapDecoder_GetFrameCount(decoder, &frames);
    BOOL ok = FALSE;
    if (frames > 1 && !_wcsicmp(ext, L".gif")) {
        ok = add_video(path, decoder, frames);
    } else {
        IWICBitmapFrameDecode *frame = NULL;
        int w, h;
        BYTE *pixels = SUCCEEDED(IWICBitmapDecoder_GetFrame(decoder, 0, &frame))
                           ? source_pixels((IWICBitmapSource *)frame, PICTURE_KEPT_EDGE, &w, &h) : NULL;
        if (frame) IWICBitmapFrameDecode_Release(frame);
        if (!pixels) swprintf(picture_problem, 600, L"%ls couldn't be read as a picture.", file_name(path));
        else ok = add_picture(pixels, w, h, label ? label : file_name(path), brief ? brief : file_name(path),
                              from_game);
    }
    IWICBitmapDecoder_Release(decoder);
    return ok;
}

/* A picture from the clipboard (a screenshot: Print Screen, Snipping Tool). */
static BOOL add_bitmap(HBITMAP bitmap)
{
    BITMAP about;
    if (!bitmap || !GetObjectW(bitmap, sizeof about, &about) || about.bmWidth <= 0 || about.bmHeight <= 0) {
        swprintf(picture_problem, 600, L"The picture on the clipboard couldn't be read.");
        return FALSE;
    }
    int w = about.bmWidth, h = about.bmHeight;
    BYTE *pixels = malloc((size_t)w * h * 4);
    BITMAPINFO info = {0};
    info.bmiHeader.biSize = sizeof info.bmiHeader;
    info.bmiHeader.biWidth = w, info.bmiHeader.biHeight = -h;   /* (the top row first) */
    info.bmiHeader.biPlanes = 1, info.bmiHeader.biBitCount = 32, info.bmiHeader.biCompression = BI_RGB;
    HDC dc = GetDC(NULL);
    int rows = pixels ? GetDIBits(dc, bitmap, 0, (UINT)h, pixels, &info, DIB_RGB_COLORS) : 0;
    ReleaseDC(NULL, dc);
    if (rows != h) {
        free(pixels);
        swprintf(picture_problem, 600, L"The picture on the clipboard couldn't be read.");
        return FALSE;
    }
    opaque(pixels, w, h);
    int pasted = 1;
    for (int i = 0; i < picture_count; i++)
        if (!wcsncmp(pictures[i].brief, L"Pasted picture", 14)) pasted++;
    wchar_t label[200], brief[80];
    swprintf(label, 200, L"pasted picture %d", pasted);
    swprintf(brief, 80, L"Pasted picture %d", pasted);
    return add_picture(pixels, w, h, label, brief, FALSE);
}

/* Files dropped, or copied in File Explorer and pasted. */
static BOOL add_dropped(HDROP drop)
{
    UINT n = DragQueryFileW(drop, 0xFFFFFFFF, NULL, 0);
    BOOL any = FALSE;
    for (UINT i = 0; i < n; i++) {
        wchar_t path[MAX_PATH];
        if (DragQueryFileW(drop, i, path, MAX_PATH) && add_picture_file(path, NULL, NULL, FALSE)) any = TRUE;
    }
    return any;
}

static void pictures_were_changed(void)
{
    if (picture_strip) {
        wchar_t shown[PICTURES_MOST * 210] = L"";   /* (its text: the pictures, for tests and screen readers) */
        for (int i = 0; i < picture_count; i++) {
            if (i) wcscat_s(shown, PICTURES_MOST * 210, L" | ");
            wcscat_s(shown, PICTURES_MOST * 210, pictures[i].label);
        }
        SetWindowTextW(picture_strip, shown);
        InvalidateRect(picture_strip, NULL, TRUE);
    }
    if (pictures_changed) pictures_changed();
}

/* Ctrl+V: a picture, or files, on the clipboard are added (TRUE); text is left to the text box (FALSE). */
static BOOL paste_pictures(HWND owner)
{
    BOOL files = IsClipboardFormatAvailable(CF_HDROP);
    BOOL image = IsClipboardFormatAvailable(CF_BITMAP) || IsClipboardFormatAvailable(CF_DIB);
    if (IsClipboardFormatAvailable(CF_UNICODETEXT) && !files) return FALSE;
    if ((!files && !image) || !OpenClipboard(owner)) return FALSE;
    picture_problem[0] = 0;
    if (files) add_dropped((HDROP)GetClipboardData(CF_HDROP));
    else add_bitmap((HBITMAP)GetClipboardData(CF_BITMAP));
    CloseClipboard();
    pictures_were_changed();
    return TRUE;
}

/* ---- written for 'alankar ask-ai' (See the cost, Send), then deleted --------------------------------------------- */

static BOOL save_png(const Picture *p, int edge, const wchar_t *path)
{
    int w = p->width, h = p->height;
    BYTE *smaller = w > edge || h > edge ? smaller_pixels(p->pixels, w, h, edge, &w, &h) : NULL;
    const BYTE *pixels = smaller ? smaller : p->pixels;
    BOOL see_through = FALSE;
    for (size_t i = 3; i < (size_t)w * h * 4 && !see_through; i += 4) see_through = pixels[i] != 255;
    IWICBitmap *source = pixels_source(pixels, w, h);
    IWICStream *stream = NULL;
    IWICBitmapEncoder *encoder = NULL;
    IWICBitmapFrameEncode *frame = NULL;
    IPropertyBag2 *options = NULL;
    WICPixelFormatGUID format = see_through ? GUID_WICPixelFormat32bppBGRA : GUID_WICPixelFormat24bppBGR;
    BOOL ok = source && SUCCEEDED(IWICImagingFactory_CreateStream(wic(), &stream))
              && SUCCEEDED(IWICStream_InitializeFromFilename(stream, path, GENERIC_WRITE))
              && SUCCEEDED(IWICImagingFactory_CreateEncoder(wic(), &GUID_ContainerFormatPng, NULL, &encoder))
              && SUCCEEDED(IWICBitmapEncoder_Initialize(encoder, (IStream *)stream, WICBitmapEncoderNoCache))
              && SUCCEEDED(IWICBitmapEncoder_CreateNewFrame(encoder, &frame, &options))
              && SUCCEEDED(IWICBitmapFrameEncode_Initialize(frame, options))
              && SUCCEEDED(IWICBitmapFrameEncode_SetSize(frame, (UINT)w, (UINT)h))
              && SUCCEEDED(IWICBitmapFrameEncode_SetPixelFormat(frame, &format))
              && SUCCEEDED(IWICBitmapFrameEncode_WriteSource(frame, (IWICBitmapSource *)source, NULL))
              && SUCCEEDED(IWICBitmapFrameEncode_Commit(frame)) && SUCCEEDED(IWICBitmapEncoder_Commit(encoder));
    if (options) IPropertyBag2_Release(options);
    if (frame) IWICBitmapFrameEncode_Release(frame);
    if (encoder) IWICBitmapEncoder_Release(encoder);
    if (stream) IWICStream_Release(stream);
    if (source) IWICBitmap_Release(source);
    free(smaller);
    if (!ok) DeleteFileW(path);
    return ok;
}

/* The pictures' files: LIST's name with "-1.png", "-2.png" ... in place of ".txt". */
static void picture_file_path(const wchar_t *list, int index, wchar_t *path)
{
    wcscpy_s(path, MAX_PATH, list);
    wchar_t *dot = wcsrchr(path, L'.');
    if (dot) *dot = 0;
    size_t n = wcslen(path);
    swprintf(path + n, MAX_PATH - n, L"-%d.png", index + 1);
}

/* Deletes what write_pictures wrote. */
static void delete_written_pictures(const wchar_t *list)
{
    if (!list[0]) return;
    for (int i = 0; i < PICTURES_MOST; i++) {
        wchar_t path[MAX_PATH];
        picture_file_path(list, i, path);
        DeleteFileW(path);
    }
    DeleteFileW(list);
}

/* Each picture, no bigger than the chosen model takes, and LIST naming them; FALSE if one couldn't be written. */
static BOOL write_pictures(const wchar_t *list)
{
    delete_written_pictures(list);
    size_t size = (size_t)picture_count * (MAX_PATH + 210) + 1;
    wchar_t *text = calloc(size, sizeof(wchar_t));
    BOOL ok = text != NULL;
    for (int i = 0; i < picture_count && ok; i++) {
        wchar_t path[MAX_PATH];
        picture_file_path(list, i, path);
        ok = save_png(&pictures[i], picture_edge(), path);
        size_t at = wcslen(text);
        swprintf(text + at, size - at, L"%ls\t%ls\n", path, pictures[i].label);
    }
    ok = ok && write_utf8_file(list, text);
    free(text);
    if (!ok) delete_written_pictures(list);
    return ok;
}

/* ---- the previews ---------------------------------------------------------------------------------------------- */

static int strip_height(void)   /* (points) */
{
    int rows = (picture_count + CELLS_IN_ROW - 1) / CELLS_IN_ROW;
    return 30 + (rows ? 6 + rows * (CELL_H + CELL_LABEL + 6) : 0);
}

static RECT cell_rect(int index)
{
    int x = (index % CELLS_IN_ROW) * (CELL_W + CELL_GAP), y = STRIP_TOP + (index / CELLS_IN_ROW) * (CELL_H +
                                                                                                    CELL_LABEL + 6);
    RECT r = {scale(x), scale(y), scale(x + CELL_W), scale(y + CELL_H)};
    return r;
}

static RECT cross_rect(int index)
{
    RECT cell = cell_rect(index);
    RECT r = {cell.right - scale(CROSS + 3), cell.top + scale(3), cell.right - scale(3), cell.top + scale(CROSS + 3)};
    return r;
}

static int cross_at(int x, int y)
{
    POINT p = {x, y};
    for (int i = 0; i < picture_count; i++) {
        RECT r = cross_rect(i);
        if (PtInRect(&r, p)) return i;
    }
    return -1;
}

static void paint_pictures(HWND hwnd, HDC dc)
{
    RECT all;
    GetClientRect(hwnd, &all);
    FillRect(dc, &all, GetSysColorBrush(COLOR_WINDOW));
    HGDIOBJ was_font = SelectObject(dc, ui_font);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, COLOUR_NOTE);
    RECT hint = {scale(186), 0, all.right, scale(28)};
    DrawTextW(dc, picture_count ? L"Sent with your request, only when you press Send."
                                : L"Or paste (Ctrl+V) or drop screenshots and short videos here.",
              -1, &hint, DT_SINGLELINE | DT_VCENTER | DT_END_ELLIPSIS);
    SetStretchBltMode(dc, HALFTONE);
    SetBrushOrgEx(dc, 0, 0, NULL);
    for (int i = 0; i < picture_count; i++) {
        const Picture *p = &pictures[i];
        RECT cell = cell_rect(i);
        HBRUSH back = CreateSolidBrush(RGB(0x1F, 0x23, 0x28));
        FillRect(dc, &cell, back);
        DeleteObject(back);
        int cw = cell.right - cell.left, ch = cell.bottom - cell.top;
        int w = cw, h = MulDiv(p->height, cw, p->width);   /* (the whole picture, as big as it fits) */
        if (h > ch) h = ch, w = MulDiv(p->width, ch, p->height);
        BITMAPINFO info = {0};
        info.bmiHeader.biSize = sizeof info.bmiHeader;
        info.bmiHeader.biWidth = p->width, info.bmiHeader.biHeight = -p->height;
        info.bmiHeader.biPlanes = 1, info.bmiHeader.biBitCount = 32, info.bmiHeader.biCompression = BI_RGB;
        StretchDIBits(dc, cell.left + (cw - w) / 2, cell.top + (ch - h) / 2, w, h, 0, 0, p->width, p->height,
                      p->pixels, &info, DIB_RGB_COLORS, SRCCOPY);
        HPEN edge = CreatePen(PS_SOLID, 1, GetFocus() == hwnd && i == picture_focus ? COLOUR_STUDIO
                                                                                     : RGB(0x9C, 0xA3, 0xAF));
        HGDIOBJ was_pen = SelectObject(dc, edge), was_brush = SelectObject(dc, GetStockObject(NULL_BRUSH));
        Rectangle(dc, cell.left - 1, cell.top - 1, cell.right + 1, cell.bottom + 1);
        if (GetFocus() == hwnd && i == picture_focus)
            Rectangle(dc, cell.left - 2, cell.top - 2, cell.right + 2, cell.bottom + 2);
        SelectObject(dc, was_pen);
        DeleteObject(edge);
        /* the ✕: a round white button, red under the mouse */
        RECT x = cross_rect(i);
        HBRUSH round = CreateSolidBrush(i == picture_hover ? COLOUR_MISTAKE : RGB(0xFF, 0xFF, 0xFF));
        HPEN ring = CreatePen(PS_SOLID, 1, i == picture_hover ? COLOUR_MISTAKE : RGB(0x6B, 0x72, 0x80));
        SelectObject(dc, round);
        was_pen = SelectObject(dc, ring);
        Ellipse(dc, x.left, x.top, x.right, x.bottom);
        HPEN line = CreatePen(PS_SOLID, max(1, scale(2)), i == picture_hover ? RGB(0xFF, 0xFF, 0xFF) : COLOUR_TEXT);
        SelectObject(dc, line);
        int in = scale(6);
        MoveToEx(dc, x.left + in, x.top + in, NULL);
        LineTo(dc, x.right - in, x.bottom - in);
        MoveToEx(dc, x.right - in - 1, x.top + in, NULL);
        LineTo(dc, x.left + in - 1, x.bottom - in);
        SelectObject(dc, was_pen);
        SelectObject(dc, was_brush);
        DeleteObject(line);
        DeleteObject(ring);
        DeleteObject(round);
        RECT under = {cell.left, cell.bottom + scale(2), cell.right, cell.bottom + scale(CELL_LABEL + 2)};
        SetTextColor(dc, COLOUR_TEXT);
        DrawTextW(dc, p->brief, -1, &under, DT_SINGLELINE | DT_CENTER | DT_END_ELLIPSIS | DT_NOPREFIX);
    }
    SelectObject(dc, was_font);
}

static void removed_by_person(int index);   /* (the dialog's: unticks "Include what the game showed" with it) */

static LRESULT CALLBACK picture_strip_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    switch (message) {
    case WM_PAINT: {
        PAINTSTRUCT paint;
        HDC dc = BeginPaint(hwnd, &paint);
        paint_pictures(hwnd, dc);
        EndPaint(hwnd, &paint);
        return 0;
    }
    case WM_ERASEBKGND:
        return 1;
    case WM_COMMAND:   /* (the Add button: to the dialog) */
        return SendMessageW(GetParent(hwnd), message, w, l);
    case WM_MOUSEMOVE: {
        int now = cross_at((short)LOWORD(l), (short)HIWORD(l));
        if (now != picture_hover) {
            picture_hover = now;
            InvalidateRect(hwnd, NULL, FALSE);
        }
        if (!testing_pictures) {   /* (a test's mouse isn't really there: Windows would say it left at once) */
            TRACKMOUSEEVENT track = {sizeof track, TME_LEAVE, hwnd, 0};
            TrackMouseEvent(&track);
        }
        return 0;
    }
    case WM_MOUSELEAVE:
        picture_hover = -1;
        InvalidateRect(hwnd, NULL, FALSE);
        return 0;
    case WM_SETCURSOR:
        if (picture_hover >= 0) {
            SetCursor(LoadCursorW(NULL, IDC_HAND));
            return TRUE;
        }
        break;
    case WM_LBUTTONUP: {
        int at = cross_at((short)LOWORD(l), (short)HIWORD(l));
        if (at >= 0) {
            picture_hover = -1;
            removed_by_person(at);
        }
        return 0;
    }
    case WM_SETFOCUS:
    case WM_KILLFOCUS:
        InvalidateRect(hwnd, NULL, FALSE);
        return 0;
    case WM_GETDLGCODE:
        return picture_count ? DLGC_WANTARROWS : 0;
    case WM_KEYDOWN:
        if ((w == VK_LEFT || w == VK_RIGHT) && picture_count) {
            picture_focus = max(0, min(picture_count - 1, picture_focus + (w == VK_LEFT ? -1 : 1)));
            InvalidateRect(hwnd, NULL, FALSE);
            return 0;
        }
        if ((w == VK_DELETE || w == VK_BACK) && picture_count) {
            removed_by_person(picture_focus);
            return 0;
        }
        if (w == 'V' && GetKeyState(VK_CONTROL) < 0) {
            paste_pictures(GetParent(hwnd));
            return 0;
        }
        break;
    }
    return DefWindowProcW(hwnd, message, w, l);
}

/* The Add button and the previews, as one row of the dialog (its height: strip_height). */
static HWND make_picture_strip(HWND popup, int y)
{
    static BOOL registered;
    if (!registered) {
        WNDCLASSW kind = {0};
        kind.lpfnWndProc = picture_strip_messages;
        kind.hInstance = instance;
        kind.lpszClassName = L"AlankarStudioPictures";
        kind.hCursor = LoadCursorW(NULL, IDC_ARROW);
        RegisterClassW(&kind);
        registered = TRUE;
    }
    clear_pictures();
    picture_problem[0] = 0;
    testing_pictures = GetEnvironmentVariableW(L"ALANKAR_STUDIO_TEST_PICTURES", NULL, 0) > 0;
    picture_strip = CreateWindowExW(WS_EX_CONTROLPARENT, L"AlankarStudioPictures", L"",
                                    WS_CHILD | WS_VISIBLE | WS_TABSTOP, scale(16), scale(y), scale(588),
                                    scale(strip_height()), popup, (HMENU)(INT_PTR)ID_PICTURE_STRIP, instance, NULL);
    picture_add = popup_control(picture_strip, L"BUTTON", L"Add picture or video...", WS_TABSTOP, 0, 0, 176, 28,
                                ID_PICTURE_ADD);
    SetWindowPos(picture_add, HWND_TOP, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE);
    DragAcceptFiles(popup, TRUE);
    return picture_strip;
}

/* The Add button: the files chosen, added. */
static void choose_picture_files(HWND owner)
{
    size_t size = 32 * MAX_PATH;
    wchar_t *names = calloc(size, sizeof(wchar_t));
    OPENFILENAMEW open = {0};
    open.lStructSize = sizeof open;
    open.hwndOwner = owner;
    open.lpstrFilter = L"Pictures and videos (PNG, JPEG, BMP, GIF, MP4)\0*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.mp4;*.m4v\0"
                       L"All files\0*.*\0";
    open.lpstrFile = names;
    open.nMaxFile = (DWORD)size;
    open.lpstrTitle = L"Add pictures or a video";
    open.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_ALLOWMULTISELECT | OFN_EXPLORER | OFN_HIDEREADONLY;
    if (names && GetOpenFileNameW(&open)) {
        picture_problem[0] = 0;
        const wchar_t *folder = names, *one = names + wcslen(names) + 1;
        if (!*one) {
            add_picture_file(names, NULL, NULL, FALSE);
        } else {
            for (; *one; one += wcslen(one) + 1) {   /* (several: the folder, then each name) */
                wchar_t path[MAX_PATH];
                swprintf(path, MAX_PATH, L"%ls\\%ls", folder, one);
                if (!add_picture_file(path, NULL, NULL, FALSE)) break;
            }
        }
        pictures_were_changed();
    }
    free(names);
}

/* (--test-ask and --test-fix: ALANKAR_STUDIO_TEST_ADD names a UTF-8 file of files to add, one a line, as if they
   were dropped) */
static void add_test_pictures(void)
{
    wchar_t list[MAX_PATH];
    if (!GetEnvironmentVariableW(L"ALANKAR_STUDIO_TEST_ADD", list, MAX_PATH)) return;
    wchar_t *text = read_utf8_file(list);
    if (!text) return;
    picture_problem[0] = 0;
    for (wchar_t *line = text; *line;) {
        wchar_t *end = line + wcscspn(line, L"\r\n");
        wchar_t was = *end;
        *end = 0;
        if (*line) add_picture_file(line, NULL, NULL, FALSE);
        line = was ? end + 1 : end;
    }
    free(text);
    pictures_were_changed();
}

/* The dialog's messages for pictures (a drop, a test's file): TRUE if it was one. */
static BOOL picture_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l, LRESULT *result)
{
    if (!picture_strip || GetParent(picture_strip) != hwnd) return FALSE;   /* (a popup without pictures) */
    if (message == WM_DROPFILES) {
        picture_problem[0] = 0;
        add_dropped((HDROP)w);
        DragFinish((HDROP)w);
        pictures_were_changed();
        *result = 0;
        return TRUE;
    }
    if (message == WM_COMMAND && LOWORD(w) == ID_PICTURE_ADD) {
        choose_picture_files(hwnd);
        *result = 0;
        return TRUE;
    }
    /* (tests: 1, a file, as if dropped; 2, a picture file, as if its picture were pasted. Only when
       ALANKAR_STUDIO_TEST_PICTURES is set: a dropped file can't be posted from another program) */
    if (message == WM_COPYDATA && testing_pictures) {
        const COPYDATASTRUCT *data = (const COPYDATASTRUCT *)l;
        wchar_t path[MAX_PATH] = L"";
        if (data->cbData < sizeof path) memcpy(path, data->lpData, data->cbData);
        picture_problem[0] = 0;
        BOOL added = FALSE;
        if (data->dwData == 1) {
            added = add_picture_file(path, NULL, NULL, FALSE);
        } else if (data->dwData == 2) {   /* (the clipboard's picture, read as add_bitmap reads it) */
            HBITMAP bitmap = (HBITMAP)LoadImageW(NULL, path, IMAGE_BITMAP, 0, 0, LR_LOADFROMFILE | LR_CREATEDIBSECTION);
            added = add_bitmap(bitmap);
            if (bitmap) DeleteObject(bitmap);
        }
        pictures_were_changed();
        *result = added;
        return TRUE;
    }
    return FALSE;
}
