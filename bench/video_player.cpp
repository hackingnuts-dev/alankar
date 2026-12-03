// The media speed test's C++ side: the same video player as bench/video_player.alk, written the ordinary way with
// FFmpeg (libavformat, libavcodec, libswscale, libswresample) and raylib called directly, built from the same
// FFmpeg and raylib libraries the Alankar program uses.
//
// It plays the video given (video.mp4 by default) in a 1280 by 720 window, as big as fits, with its sound, until it
// ends. Each frame its clock moves on by the frame's time; the picture shown is the last one whose time has come
// (decoded as they fall due; only that one converted to RGBA and sent to the graphics card); the sound is fed to a
// raylib audio stream a little ahead of the clock.
//
// It reads the same settings as an Alankar game, so both are run the same way:
//   ALANKAR_GAME_FRAMES=n  ALANKAR_GAME_STEP=s  ALANKAR_GAME_UNCAPPED=1  ALANKAR_GAME_HIDDEN=1
//   ALANKAR_GAME_STATS=1  ALANKAR_GAME_SCREENSHOT=f

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <string>
#include <vector>

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/channel_layout.h>
#include <libswresample/swresample.h>
#include <libswscale/swscale.h>
}

#include "raylib.h"
#include "rlgl.h"

extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 0x00000001;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

static const int RATE = 48000, CHUNK = 2048;

static double setting(const char *name) {
    const char *written = getenv(name);
    return written ? atof(written) : 0;
}

[[noreturn]] static void fail(const char *what) {
    fprintf(stderr, "%s\n", what);
    exit(1);
}

// --- timing, as games_bridge.c does it ----------------------------------------------------------------------------

static long long frames, frame_limit;
static double step_seconds, last_time, frame_seconds = 1.0 / 60, frame_started, previous_end;
static bool want_stats;
static const char *screenshot;
static std::vector<double> frame_times, work_times;

static void end_frame() {
    double work = GetTime() - frame_started;
    if (screenshot && frame_limit && frames == frame_limit) {
        rlDrawRenderBatchActive();
        Image shot = LoadImageFromScreen();
        ExportImage(shot, screenshot);
        UnloadImage(shot);
    }
    EndDrawing();
    double now = GetTime();
    if (want_stats) {
        frame_times.push_back(now - previous_end);
        work_times.push_back(work);
    }
    previous_end = now;
}

static void summarise(const char *name, std::vector<double> times) {
    double total = 0;
    for (double t : times) total += t;
    std::sort(times.begin(), times.end());
    size_t count = times.size();
    fprintf(stderr, "\"%s_mean_ms\": %.4f, \"%s_p50_ms\": %.4f, \"%s_p99_ms\": %.4f, \"%s_max_ms\": %.4f", name,
            1000 * total / count, name, 1000 * times[count / 2], name, 1000 * times[(count * 99) / 100], name,
            1000 * times[count - 1]);
}

static void write_stats() {
    if (!want_stats || frame_times.size() < 2) return;
    std::vector<double> whole(frame_times.begin() + 1, frame_times.end());  // (the first includes starting up)
    std::vector<double> work(work_times.begin() + 1, work_times.end());
    double total = 0;
    for (double t : whole) total += t;
    fprintf(stderr, "ALANKAR_GAME_STATS {\"frames\": %zu, \"fps\": %.2f, ", whole.size(), whole.size() / total);
    summarise("frame", whole);
    fprintf(stderr, ", ");
    summarise("work", work);
    fprintf(stderr, "}\n");
}

// --- the video ----------------------------------------------------------------------------------------------------

struct Video {
    AVFormatContext *format = nullptr;
    AVCodecContext *video = nullptr, *sound = nullptr;
    int video_stream = -1, sound_stream = -1;
    double start = 0, length = 0, video_base = 0, sound_base = 0;
    SwsContext *scale = nullptr;
    SwrContext *resample = nullptr;
    AVPacket *packet = av_packet_alloc();
    AVFrame *frame = av_frame_alloc(), *next = av_frame_alloc(), *due = av_frame_alloc();
    bool has_next = false, has_due = false, reading_done = false, video_flushed = false, video_done = false;
    double next_at = 0, shown_at = -1;
    std::deque<AVPacket *> waiting;
    std::vector<uint8_t> pixels;
    std::vector<int16_t> sound_buffer;  // two channels
    double sound_at = -1;
    double clock = 0;
};

static AVCodecContext *open_decoder(AVFormatContext *format, int stream) {
    AVStream *s = format->streams[stream];
    const AVCodec *codec = avcodec_find_decoder(s->codecpar->codec_id);
    if (!codec) return nullptr;
    AVCodecContext *made = avcodec_alloc_context3(codec);
    avcodec_parameters_to_context(made, s->codecpar);
    made->thread_count = 0;
    made->thread_type = FF_THREAD_FRAME | FF_THREAD_SLICE;
    made->pkt_timebase = s->time_base;
    if (avcodec_open2(made, codec, nullptr) < 0) return nullptr;
    return made;
}

static double seconds_of(Video &v, int64_t when, double base) {
    return when == AV_NOPTS_VALUE ? NAN : when * base - v.start;
}

static void keep_sound(Video &v, AVFrame *f) {
    double at = f ? seconds_of(v, f->best_effort_timestamp, v.sound_base) : NAN;
    int most = swr_get_out_samples(v.resample, f ? f->nb_samples : 0);
    if (most <= 0) return;
    size_t had = v.sound_buffer.size() / 2;
    v.sound_buffer.resize((had + most) * 2);
    uint8_t *into = (uint8_t *)(v.sound_buffer.data() + had * 2);
    int made = swr_convert(v.resample, &into, most, f ? (const uint8_t **)f->extended_data : nullptr,
                           f ? f->nb_samples : 0);
    v.sound_buffer.resize((had + std::max(made, 0)) * 2);
    if (had == 0 && !std::isnan(at)) v.sound_at = at;
    if (v.sound_at < 0) {  // (the encoder's first samples, before the start)
        size_t drop = std::min(v.sound_buffer.size() / 2, (size_t)std::llround(-v.sound_at * RATE));
        v.sound_buffer.erase(v.sound_buffer.begin(), v.sound_buffer.begin() + drop * 2);
        v.sound_at += (double)drop / RATE;
    }
    if (v.length > 0 && v.sound_at + (double)v.sound_buffer.size() / 2 / RATE > v.length)
        v.sound_buffer.resize((size_t)std::max(0LL, std::llround((v.length - v.sound_at) * RATE)) * 2);
}

static void decode_sound(Video &v, AVPacket *p) {
    avcodec_send_packet(v.sound, p);
    while (avcodec_receive_frame(v.sound, v.frame) == 0) {
        keep_sound(v, v.frame);
        av_frame_unref(v.frame);
    }
}

static bool read_packet(Video &v) {
    if (v.reading_done) return false;
    if (av_read_frame(v.format, v.packet) < 0) {
        v.reading_done = true;
        if (v.sound) {
            decode_sound(v, nullptr);
            keep_sound(v, nullptr);
        }
        return false;
    }
    if (v.packet->stream_index == v.sound_stream && v.sound) decode_sound(v, v.packet);
    else if (v.packet->stream_index == v.video_stream) v.waiting.push_back(av_packet_clone(v.packet));
    av_packet_unref(v.packet);
    return true;
}

static bool decode_picture(Video &v) {
    if (v.video_done) return false;
    for (;;) {
        int code = avcodec_receive_frame(v.video, v.next);
        if (code == 0) {
            v.next_at = seconds_of(v, v.next->best_effort_timestamp, v.video_base);
            if (std::isnan(v.next_at)) v.next_at = v.shown_at >= 0 ? v.shown_at + 0.001 : 0;
            v.has_next = true;
            return true;
        }
        if (code == AVERROR_EOF) {
            v.video_done = true;
            return false;
        }
        if (!v.waiting.empty()) {
            AVPacket *first = v.waiting.front();
            v.waiting.pop_front();
            avcodec_send_packet(v.video, first);
            av_packet_free(&first);
        } else if (!read_packet(v) && v.waiting.empty() && !v.video_flushed) {
            v.video_flushed = true;
            avcodec_send_packet(v.video, nullptr);
        }
    }
}

// The picture due at the clock: decoded until it is known (the next one's time hasn't come); converted to RGBA.
static bool bring_picture(Video &v, bool wait) {
    double began = GetTime();
    for (;;) {
        if (!v.has_next) {
            if (!wait && GetTime() - began > 0.03) break;
            if (!decode_picture(v)) break;
        }
        if (v.next_at > v.clock && (v.has_due || v.shown_at >= 0)) break;
        av_frame_unref(v.due);
        av_frame_move_ref(v.due, v.next);
        v.has_due = true;
        v.has_next = false;
        v.shown_at = v.next_at;
    }
    if (!v.has_due) return false;
    AVFrame *f = v.due;
    v.scale = sws_getCachedContext(v.scale, f->width, f->height, (AVPixelFormat)f->format, v.video->width,
                                   v.video->height, AV_PIX_FMT_RGBA, SWS_BILINEAR, nullptr, nullptr, nullptr);
    uint8_t *into[4] = { v.pixels.data(), nullptr, nullptr, nullptr };
    int line[4] = { v.video->width * 4, 0, 0, 0 };
    sws_scale(v.scale, f->data, f->linesize, 0, f->height, into, line);
    av_frame_unref(v.due);
    v.has_due = false;
    return true;
}

int main(int argc, char **argv) {
    const char *name = argc > 1 ? argv[1] : "video.mp4";
    av_log_set_level(AV_LOG_QUIET);
    SetTraceLogLevel(LOG_WARNING);

    Video v;
    if (avformat_open_input(&v.format, name, nullptr, nullptr) < 0) fail("The video couldn't be opened.");
    if (avformat_find_stream_info(v.format, nullptr) < 0) fail("The video couldn't be read.");
    v.video_stream = av_find_best_stream(v.format, AVMEDIA_TYPE_VIDEO, -1, -1, nullptr, 0);
    v.sound_stream = av_find_best_stream(v.format, AVMEDIA_TYPE_AUDIO, -1, -1, nullptr, 0);
    if (v.video_stream < 0) fail("It has no pictures.");
    v.video = open_decoder(v.format, v.video_stream);
    if (!v.video) fail("Its pictures can't be decoded.");
    v.video_base = av_q2d(v.format->streams[v.video_stream]->time_base);
    if (v.sound_stream >= 0 && (v.sound = open_decoder(v.format, v.sound_stream))) {
        v.sound_base = av_q2d(v.format->streams[v.sound_stream]->time_base);
        AVChannelLayout stereo = AV_CHANNEL_LAYOUT_STEREO;
        swr_alloc_set_opts2(&v.resample, &stereo, AV_SAMPLE_FMT_S16, RATE, &v.sound->ch_layout, v.sound->sample_fmt,
                            v.sound->sample_rate, 0, nullptr);
        swr_init(v.resample);
    }
    v.start = v.format->start_time == AV_NOPTS_VALUE ? 0 : (double)v.format->start_time / AV_TIME_BASE;
    v.length = v.format->duration == AV_NOPTS_VALUE ? 0 : (double)v.format->duration / AV_TIME_BASE;
    v.pixels.assign((size_t)v.video->width * v.video->height * 4, 0);

    unsigned int flags = FLAG_MSAA_4X_HINT;
    if (setting("ALANKAR_GAME_HIDDEN")) flags |= FLAG_WINDOW_HIDDEN;
    SetConfigFlags(flags);
    InitWindow(1280, 720, "Video");
    SetExitKey(KEY_NULL);
    frame_limit = (long long)setting("ALANKAR_GAME_FRAMES");
    step_seconds = setting("ALANKAR_GAME_STEP");
    bool uncapped = step_seconds > 0 || setting("ALANKAR_GAME_UNCAPPED") != 0;
    want_stats = setting("ALANKAR_GAME_STATS") != 0;
    screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    SetTargetFPS(uncapped ? 0 : 60);
    last_time = previous_end = GetTime();

    bring_picture(v, true);  // (the first picture)
    Image image = { v.pixels.data(), v.video->width, v.video->height, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 };
    Texture2D texture = LoadTextureFromImage(image);
    SetTextureFilter(texture, TEXTURE_FILTER_BILINEAR);

    InitAudioDevice();
    bool audio = IsAudioDeviceReady() && v.sound;
    AudioStream stream = {};
    if (audio) {
        SetAudioStreamBufferSizeDefault(CHUNK);
        stream = LoadAudioStream(RATE, 16, 2);
        PlayAudioStream(stream);
    }
    std::vector<int16_t> chunk(CHUNK * 2);
    bool wait = step_seconds > 0, ended = false;

    while (!WindowShouldClose() && !ended && !(frame_limit && frames >= frame_limit)) {
        double now = GetTime();
        if (step_seconds > 0) frame_seconds = step_seconds;
        else if (frames > 0) frame_seconds = now - last_time;
        if (frame_seconds > 0.1) frame_seconds = 0.1;
        last_time = now;
        frames++;
        frame_started = now;

        v.clock += frame_seconds;
        bool pictures_done = v.video_done && !v.has_next;
        bool sound_done = !v.sound || (v.reading_done && v.sound_buffer.empty());
        if ((v.length > 0 && v.clock >= v.length) || (pictures_done && sound_done)) {
            if (v.length > 0 && v.clock > v.length) v.clock = v.length;
            ended = true;
            if (audio) StopAudioStream(stream);
        }
        if (bring_picture(v, wait)) UpdateTexture(texture, v.pixels.data());
        if (audio && !ended) {
            while (v.sound && !v.reading_done && (v.sound_buffer.empty() ||
                   v.sound_at + (double)v.sound_buffer.size() / 2 / RATE < v.clock + 0.5) && v.waiting.size() < 2048)
                read_packet(v);
            if (!v.sound_buffer.empty() && v.sound_at < v.clock - 0.08) {
                size_t drop = std::min(v.sound_buffer.size() / 2, (size_t)((v.clock - v.sound_at) * RATE));
                v.sound_buffer.erase(v.sound_buffer.begin(), v.sound_buffer.begin() + drop * 2);
                v.sound_at += (double)drop / RATE;
            }
            while (IsAudioStreamProcessed(stream)) {
                if (!v.sound_buffer.empty() && v.sound_at > v.clock + 0.25) break;
                size_t have = std::min(v.sound_buffer.size() / 2, (size_t)CHUNK);
                std::copy(v.sound_buffer.begin(), v.sound_buffer.begin() + have * 2, chunk.begin());
                std::fill(chunk.begin() + have * 2, chunk.end(), 0);
                v.sound_buffer.erase(v.sound_buffer.begin(), v.sound_buffer.begin() + have * 2);
                v.sound_at += (double)have / RATE;
                UpdateAudioStream(stream, chunk.data(), CHUNK);
            }
        }

        BeginDrawing();
        ClearBackground(BLACK);
        double w = v.video->width, h = v.video->height;
        double scale = std::min(GetScreenWidth() / w, GetScreenHeight() / h);
        double across = w * scale, down = h * scale;
        DrawTexturePro(texture, { 0, 0, (float)w, (float)h },
                       { (float)((GetScreenWidth() - across) / 2), (float)((GetScreenHeight() - down) / 2),
                         (float)across, (float)down }, { 0, 0 }, 0, WHITE);
        end_frame();
    }
    write_stats();
    if (audio) UnloadAudioStream(stream);
    CloseAudioDevice();
    UnloadTexture(texture);
    CloseWindow();
    return 0;
}
