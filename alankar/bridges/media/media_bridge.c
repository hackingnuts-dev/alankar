/* The media pillar's side of a program: video and sound in nearly every format, read and decoded by FFmpeg
   (libavformat, libavcodec, libswscale, libswresample), shown and played through the graphics and games pillar
   (games_bridge.c, raylib).

       clip is a video from "trailer.mp4"        alkg_video: opened, and its first picture decoded
       play clip / pause clip                    alkg_play_video, alkg_pause_video
       go forward 5 seconds in clip              alkg_seek_video
       draw clip (at x, y, w by h)               alkg_draw_video
       play the video "intro.mp4"                alkg_play_video_file: the whole video, then the program goes on
       save the frame at 2 seconds of clip to "frame.png"     alkg_save_frame
       save the sound of clip to "sound.wav"     alkg_save_sound
       play the sound "voice.m4a" / play the music "song.flac"   (formats raylib can't read)

   A video is a record of the program's (pillar.py: VIDEO_FIELDS), 8 bytes a field; the bridge keeps its position,
   playing and ended up to date. Behind it is a Player, found by the record's number.

   Time: each playing video has its own clock, which moves on by the game's frame time each frame (so with
   ALANKAR_GAME_STEP a run is the same every time, and the picture shown is the one due then: the bridge waits for
   it to be decoded). The picture shown is the last one whose time has come. Its sound is fed to a raylib audio
   stream a little ahead, kept within a fraction of a second of the clock (samples dropped if it falls behind).

   Decoding happens here, on the program's thread, a frame at a time as pictures fall due (FFmpeg's decoders use
   threads of their own). Pictures that are skipped (when frames come slower than the video's) are decoded but
   not converted to RGBA: only the one shown is.
*/

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>
#include <libavutil/channel_layout.h>
#include <libavutil/imgutils.h>
#include <libswresample/swresample.h>
#include <libswscale/swscale.h>

#include "raylib.h"

/* From games_bridge.c. */
extern void (*alkg_media_each_frame)(void);
extern void (*alkg_media_finish)(void);
extern void (*alkg_media_music_starts)(void);
void alkg_media_stop(const char *message);
const char *alkg_media_find(const char *name, char *found, size_t size);
const char *alkg_media_folder(void);
int alkg_media_window(void);
int alkg_media_in_frame(void);
int alkg_media_stepped(void);
int alkg_media_audio(void);
void alkg_media_heard(const char *what, const char *name);
void alkg_media_quiet_music(void);
double alkg_frame_time(void);
int alkg_next_frame(void);
void alkg_finish(void);
void alkg_window(const char *title, double width, double height, int resizable);
int64_t alkg_screen_width(void);
int64_t alkg_screen_height(void);
int alkg_key_pressed(int64_t key);

#define RATE 48000        /* the sound given to the sound card: 48,000 samples a second, two channels, 16 bits */
#define CHUNK 2048        /* samples a channel, each time the audio stream is given more */
#define FIT (-2.0)        /* 'draw clip' alone: as big as fits in the window, in the middle */

static void stopf(const char *form, ...) {
    char message[2048];
    va_list args;
    va_start(args, form);
    vsnprintf(message, sizeof message, form, args);
    va_end(args);
    alkg_media_stop(message);
}

/* --- a video --------------------------------------------------------------------------------------------------- */

typedef struct {
    const char *file;
    int64_t width, height;
    double length, frame_rate;
    int64_t has_sound;
    double position;
    int64_t playing, ended, number;
} VideoRecord;

typedef struct {
    AVPacket **items;
    int count, room;
} Packets;

typedef struct {
    VideoRecord *record;
    char *name;
    AVFormatContext *format;
    AVCodecContext *video, *sound;
    int video_stream, sound_stream;
    double start, length;             /* the file's first time (subtracted from every other), and its length */
    double video_base, sound_base;    /* seconds per unit of each stream's time */
    struct SwsContext *scale;
    SwrContext *resample;
    AVPacket *packet;
    AVFrame *frame, *next, *due;      /* decoding into; the next picture (not due yet); the picture due now */
    int has_next, has_due;
    double next_at;
    Packets waiting;                  /* the video's packets read (while looking for sound), not decoded yet */
    int reading_done, video_flushed, video_done, sound_flushed, sound_done;
    uint8_t *pixels;                  /* the picture shown, RGBA */
    double shown_at;
    int pixels_new;
    Texture2D texture;
    int has_texture;
    int16_t *sound_buffer;            /* decoded sound not yet given to the sound card: two channels */
    int64_t sound_count, sound_room;  /* (in samples a channel) */
    double sound_at;                  /* the time of its first sample */
    double sound_from;                /* sound before this time (after going to a time) is dropped */
    AudioStream stream;
    int has_stream, stream_playing;
    double clock;
    int playing, ended, looping;
} Player;

static Player **players;
static int64_t player_count;

/* A time in the file, in seconds from its start (NAN: not known). Before 0 is possible: sound encoders start with
   some samples that aren't played (AAC's "priming"), and those are dropped (see sound_from). */
static double now_of(Player *p, int64_t when, double base) {
    return when == AV_NOPTS_VALUE ? NAN : when * base - p->start;
}

static void tidy(Player *p);

static void refuse(Player *p, const char *form, const char *name, int code) {
    char said[256] = "";
    if (code < 0) av_strerror(code, said, sizeof said);
    char message[1400];
    snprintf(message, sizeof message, form, name, said);
    tidy(p);
    alkg_media_stop(message);
}

static AVCodecContext *decoder(Player *p, int stream) {
    AVStream *s = p->format->streams[stream];
    const AVCodec *codec = avcodec_find_decoder(s->codecpar->codec_id);
    if (!codec) return NULL;
    AVCodecContext *made = avcodec_alloc_context3(codec);
    if (!made || avcodec_parameters_to_context(made, s->codecpar) < 0) return NULL;
    made->thread_count = 0;  /* (as many threads as is best) */
    made->thread_type = FF_THREAD_FRAME | FF_THREAD_SLICE;
    made->pkt_timebase = s->time_base;
    if (avcodec_open2(made, codec, NULL) < 0) {
        avcodec_free_context(&made);
        return NULL;
    }
    return made;
}

static Player *open_player(const char *name, int need_picture) {
    static int quiet;
    if (!quiet) {  /* (FFmpeg and raylib say nothing, unless ALANKAR_GAME_LOG asks them to) */
        quiet = 1;
        if (!getenv("ALANKAR_GAME_LOG")) {
            av_log_set_level(AV_LOG_QUIET);
            SetTraceLogLevel(LOG_WARNING);
        }
    }
    char found[1200];
    if (!alkg_media_find(name ? name : "", found, sizeof found))
        stopf("I can't find the video or sound \"%s\": it isn't in the folder the program runs in, next to the "
              "program, or in %s.", name ? name : "",
              alkg_media_folder()[0] ? alkg_media_folder() : "the folder it was built in");
    Player *p = calloc(1, sizeof *p);
    if (!p) alkg_media_stop("There was no memory left for a video.");
    p->name = _strdup(name);
    p->video_stream = p->sound_stream = -1;
    int code = avformat_open_input(&p->format, found, NULL, NULL);
    if (code < 0) refuse(p, "\"%s\" couldn't be opened as a video or sound (%s).", name, code);
    code = avformat_find_stream_info(p->format, NULL);
    if (code < 0) refuse(p, "\"%s\" couldn't be read as a video or sound (%s).", name, code);
    p->video_stream = av_find_best_stream(p->format, AVMEDIA_TYPE_VIDEO, -1, -1, NULL, 0);
    p->sound_stream = av_find_best_stream(p->format, AVMEDIA_TYPE_AUDIO, -1, -1, NULL, 0);
    if (p->video_stream >= 0 && (p->format->streams[p->video_stream]->disposition & AV_DISPOSITION_ATTACHED_PIC))
        p->video_stream = -1;  /* (a song's cover picture isn't a video) */
    if (need_picture && p->video_stream < 0) refuse(p, "\"%s\" has no pictures: it isn't a video.%s", name, 0);
    if (p->video_stream < 0 && p->sound_stream < 0) refuse(p, "\"%s\" has neither pictures nor sound.%s", name, 0);
    if (p->video_stream >= 0) {
        p->video = decoder(p, p->video_stream);
        if (!p->video) refuse(p, "\"%s\" is a video in a form FFmpeg can't decode.%s", name, 0);
        p->video_base = av_q2d(p->format->streams[p->video_stream]->time_base);
    }
    if (p->sound_stream >= 0) {
        p->sound = decoder(p, p->sound_stream);
        if (!p->sound) p->sound_stream = -1;  /* (sound it can't decode: the video plays silently) */
        else {
            p->sound_base = av_q2d(p->format->streams[p->sound_stream]->time_base);
            AVChannelLayout stereo = AV_CHANNEL_LAYOUT_STEREO;
            if (swr_alloc_set_opts2(&p->resample, &stereo, AV_SAMPLE_FMT_S16, RATE, &p->sound->ch_layout,
                                    p->sound->sample_fmt, p->sound->sample_rate, 0, NULL) < 0
                || swr_init(p->resample) < 0)
                refuse(p, "The sound of \"%s\" couldn't be made ready to play.%s", name, 0);
        }
    }
    p->start = p->format->start_time == AV_NOPTS_VALUE ? 0 : (double)p->format->start_time / AV_TIME_BASE;
    p->length = p->format->duration == AV_NOPTS_VALUE ? 0 : (double)p->format->duration / AV_TIME_BASE;
    p->packet = av_packet_alloc();
    p->frame = av_frame_alloc();
    p->next = av_frame_alloc();
    p->due = av_frame_alloc();
    p->shown_at = -1;
    p->sound_at = -1;
    if (!p->packet || !p->frame || !p->next || !p->due) alkg_media_stop("There was no memory left for a video.");
    if (p->video) {
        int64_t size = (int64_t)p->video->width * p->video->height * 4;
        if (p->video->width <= 0 || p->video->height <= 0 || size > (int64_t)1 << 31)
            refuse(p, "\"%s\" has pictures of a size that can't be shown.%s", name, 0);
        p->pixels = calloc(1, (size_t)size);
        if (!p->pixels) alkg_media_stop("There was no memory left for a video's picture.");
    }
    return p;
}

static void forget_waiting(Player *p) {
    for (int i = 0; i < p->waiting.count; i++) av_packet_free(&p->waiting.items[i]);
    p->waiting.count = 0;
}

static void tidy(Player *p) {
    if (!p) return;
    forget_waiting(p);
    free(p->waiting.items);
    if (p->has_stream) UnloadAudioStream(p->stream);
    if (p->has_texture) UnloadTexture(p->texture);
    avcodec_free_context(&p->video);
    avcodec_free_context(&p->sound);
    avformat_close_input(&p->format);
    sws_freeContext(p->scale);
    swr_free(&p->resample);
    av_packet_free(&p->packet);
    av_frame_free(&p->frame);
    av_frame_free(&p->next);
    av_frame_free(&p->due);
    free(p->pixels);
    free(p->sound_buffer);
    free(p->name);
    free(p);
}

/* --- sound: decoded, made 48,000 stereo 16-bit samples, kept until the sound card takes them ------------------- */

/* A frame of decoded sound, or (frame NULL, at the end) what the resampler still holds. */
static void keep_sound(Player *p, AVFrame *frame) {
    double at = frame ? now_of(p, frame->best_effort_timestamp, p->sound_base) : NAN;
    int most = swr_get_out_samples(p->resample, frame ? frame->nb_samples : 0);
    if (most <= 0) return;
    if (p->sound_count + most > p->sound_room) {
        p->sound_room = (p->sound_count + most) * 2;
        p->sound_buffer = realloc(p->sound_buffer, (size_t)p->sound_room * 2 * sizeof(int16_t));
        if (!p->sound_buffer) alkg_media_stop("There was no memory left for a video's sound.");
    }
    uint8_t *into = (uint8_t *)(p->sound_buffer + p->sound_count * 2);
    int made = swr_convert(p->resample, &into, most, frame ? (const uint8_t **)frame->extended_data : NULL,
                           frame ? frame->nb_samples : 0);
    if (made <= 0) return;
    if (p->sound_count == 0) p->sound_at = !isnan(at) ? at : (p->sound_at >= 0 ? p->sound_at : 0);
    p->sound_count += made;
    /* sound after the file's end is dropped (an encoder's last frame is whole, and the file says where it ends) */
    if (p->length > 0 && p->sound_at + (double)p->sound_count / RATE > p->length) {
        int64_t keep = llround((p->length - p->sound_at) * RATE);
        p->sound_count = keep < 0 ? 0 : keep < p->sound_count ? keep : p->sound_count;
    }
    /* sound before sound_from (after going to a time) is dropped */
    if (p->sound_at < p->sound_from) {
        int64_t drop = llround((p->sound_from - p->sound_at) * RATE);
        if (drop > p->sound_count) drop = p->sound_count;
        memmove(p->sound_buffer, p->sound_buffer + drop * 2, (size_t)(p->sound_count - drop) * 2 * sizeof(int16_t));
        p->sound_count -= drop;
        p->sound_at += (double)drop / RATE;
    }
}

static void decode_sound(Player *p, AVPacket *packet) {
    if (avcodec_send_packet(p->sound, packet) < 0 && packet) return;  /* (a damaged packet: skipped) */
    while (avcodec_receive_frame(p->sound, p->frame) == 0) {
        keep_sound(p, p->frame);
        av_frame_unref(p->frame);
    }
}

/* One more packet from the file: the sound's are decoded now, the video's kept for decode_picture. 0 at the end. */
static int read_packet(Player *p) {
    if (p->reading_done) return 0;
    int code = av_read_frame(p->format, p->packet);
    if (code < 0) {
        p->reading_done = 1;
        if (p->sound && !p->sound_flushed) {
            p->sound_flushed = 1;
            decode_sound(p, NULL);
            keep_sound(p, NULL);  /* (the resampler's last few samples) */
        }
        if (!p->sound) p->sound_done = 1;
        return 0;
    }
    if (p->packet->stream_index == p->sound_stream && p->sound) {
        decode_sound(p, p->packet);
    } else if (p->packet->stream_index == p->video_stream && p->video) {
        if (p->waiting.count == p->waiting.room) {
            p->waiting.room = p->waiting.room ? p->waiting.room * 2 : 64;
            p->waiting.items = realloc(p->waiting.items, (size_t)p->waiting.room * sizeof *p->waiting.items);
            if (!p->waiting.items) alkg_media_stop("There was no memory left for a video.");
        }
        p->waiting.items[p->waiting.count++] = av_packet_clone(p->packet);
    }
    av_packet_unref(p->packet);
    return 1;
}

/* The next picture, decoded into p->next. 0 when there are no more. */
static int decode_picture(Player *p) {
    if (!p->video || p->video_done) return 0;
    for (;;) {
        int code = avcodec_receive_frame(p->video, p->next);
        if (code == 0) {
            p->next_at = now_of(p, p->next->best_effort_timestamp, p->video_base);
            if (isnan(p->next_at)) p->next_at = p->shown_at >= 0 ? p->shown_at + 0.001 : 0;
            p->has_next = 1;
            return 1;
        }
        if (code == AVERROR_EOF) {
            p->video_done = 1;
            return 0;
        }
        if (p->waiting.count > 0) {
            AVPacket *first = p->waiting.items[0];
            avcodec_send_packet(p->video, first);  /* (a damaged packet is skipped) */
            av_packet_free(&first);
            memmove(p->waiting.items, p->waiting.items + 1, (size_t)--p->waiting.count * sizeof *p->waiting.items);
        } else if (!read_packet(p)) {
            if (p->waiting.count == 0 && !p->video_flushed) {
                p->video_flushed = 1;
                avcodec_send_packet(p->video, NULL);
            }
        }
    }
}

/* The picture due at `when` (the last whose time has come) made p->due; with `wait`, decoding until it is known. */
static void bring_pictures_to(Player *p, double when, int wait) {
    if (!p->video) return;
    double began = GetTime();
    for (;;) {
        if (!p->has_next) {
            if (!wait && GetTime() - began > 0.03) break;  /* (behind: catch up over the next frames) */
            if (!decode_picture(p)) break;
        }
        if (p->next_at > when && p->has_due) break;  /* (not due yet; but the first picture is always shown) */
        if (p->next_at > when && p->shown_at >= 0) break;
        av_frame_unref(p->due);
        av_frame_move_ref(p->due, p->next);
        p->has_due = 1;
        p->has_next = 0;
        p->shown_at = p->next_at;
    }
}

/* The picture due, as RGBA pixels (only the pictures shown are converted). */
static void show_due(Player *p) {
    if (!p->has_due) return;
    AVFrame *f = p->due;
    p->scale = sws_getCachedContext(p->scale, f->width, f->height, f->format, p->video->width, p->video->height,
                                    AV_PIX_FMT_RGBA, SWS_BILINEAR, NULL, NULL, NULL);
    if (!p->scale) alkg_media_stop("A video's picture couldn't be converted to be shown.");
    uint8_t *into[4] = { p->pixels, NULL, NULL, NULL };
    int line[4] = { (int)p->video->width * 4, 0, 0, 0 };
    sws_scale(p->scale, (const uint8_t *const *)f->data, f->linesize, 0, f->height, into, line);
    av_frame_unref(p->due);
    p->has_due = 0;
    p->pixels_new = 1;
}

/* Sound enough to play up to `when` decoded (or the file read to its end). */
static void bring_sound_to(Player *p, double when) {
    if (!p->sound) return;
    while (!p->reading_done && (p->sound_count == 0 || p->sound_at + (double)p->sound_count / RATE < when)
           && p->waiting.count < 2048)
        read_packet(p);
}

static void take_sound(Player *p, int64_t count) {
    if (count > p->sound_count) count = p->sound_count;
    memmove(p->sound_buffer, p->sound_buffer + count * 2, (size_t)(p->sound_count - count) * 2 * sizeof(int16_t));
    p->sound_count -= count;
    p->sound_at += (double)count / RATE;
}

/* The sound card is given what it needs: sound from the clock on, a little ahead. */
static void feed_sound(Player *p) {
    if (!p->sound || !p->playing) return;
    bring_sound_to(p, p->clock + 0.5);
    if (p->sound_count && p->sound_at < p->clock - 0.08)  /* (behind the picture: catch up) */
        take_sound(p, (int64_t)((p->clock - p->sound_at) * RATE));
    if (!p->has_stream) {
        if (!alkg_media_audio()) return;
        SetAudioStreamBufferSizeDefault(CHUNK);
        p->stream = LoadAudioStream(RATE, 16, 2);
        p->has_stream = 1;
    }
    if (!p->stream_playing) {
        PlayAudioStream(p->stream);
        p->stream_playing = 1;
    }
    int16_t chunk[CHUNK * 2];
    while (IsAudioStreamProcessed(p->stream)) {
        if (p->sound_count && p->sound_at > p->clock + 0.25) break;  /* (far ahead: wait) */
        int64_t have = p->sound_count < CHUNK ? p->sound_count : CHUNK;
        memcpy(chunk, p->sound_buffer, (size_t)have * 2 * sizeof(int16_t));
        memset(chunk + have * 2, 0, (size_t)(CHUNK - have) * 2 * sizeof(int16_t));
        take_sound(p, have);
        UpdateAudioStream(p->stream, chunk, CHUNK);
    }
}

static void tell(Player *p) {
    VideoRecord *r = p->record;
    if (!r) return;
    r->position = p->clock;
    r->playing = p->playing;
    r->ended = p->ended;
}

static void go_to(Player *p, double when) {
    if (when < 0) when = 0;
    if (p->length > 0 && when > p->length) when = p->length;
    int64_t target = (int64_t)((when + p->start) * AV_TIME_BASE);
    av_seek_frame(p->format, -1, target, AVSEEK_FLAG_BACKWARD);
    if (p->video) avcodec_flush_buffers(p->video);
    if (p->sound) avcodec_flush_buffers(p->sound);
    if (p->resample) swr_init(p->resample);
    forget_waiting(p);
    av_frame_unref(p->next);
    av_frame_unref(p->due);
    p->has_next = p->has_due = 0;
    p->shown_at = -1;
    p->reading_done = p->video_flushed = p->video_done = p->sound_flushed = 0;
    p->sound_done = !p->sound;
    p->sound_count = 0;
    p->sound_at = -1;
    p->sound_from = when;
    p->clock = when;
    p->ended = 0;
    if (p->video) {
        /* decoded from the key picture before it: the last picture whose time has come is shown (only it is
           converted) */
        bring_pictures_to(p, when, 1);
        show_due(p);
    }
    tell(p);
}

static int finished(Player *p) {
    if (p->length > 0 && p->clock >= p->length) return 1;
    int pictures_done = !p->video || (p->video_done && !p->has_next);
    int sound_done = !p->sound || (p->reading_done && p->sound_count == 0);
    return pictures_done && sound_done;
}

/* Each frame (games_bridge.c calls it): every playing video's clock moves on, and its picture and sound with it. */
static void each_frame(void) {
    double seconds = alkg_frame_time();
    int wait = alkg_media_stepped();
    for (int64_t i = 0; i < player_count; i++) {
        Player *p = players[i];
        if (!p || !p->playing) continue;
        p->clock += seconds;
        if (finished(p)) {
            if (p->looping) {
                go_to(p, 0);
                p->playing = 1;
            } else {
                if (p->length > 0 && p->clock > p->length) p->clock = p->length;
                p->playing = 0;
                p->ended = 1;
                if (p->stream_playing) {
                    StopAudioStream(p->stream);
                    p->stream_playing = 0;
                }
            }
        }
        if (p->video) {
            bring_pictures_to(p, p->clock, wait);
            show_due(p);
        }
        feed_sound(p);
        tell(p);
    }
}

static void put_away(void) {
    for (int64_t i = 0; i < player_count; i++) {
        tidy(players[i]);
        players[i] = NULL;
    }
    player_count = 0;
}

static Player *remember(Player *p) {
    static int64_t room;
    if (player_count == room) {
        room = room ? room * 2 : 8;
        players = realloc(players, (size_t)room * sizeof *players);
        if (!players) alkg_media_stop("There was no memory left for a video.");
    }
    players[player_count++] = p;
    alkg_media_each_frame = each_frame;
    alkg_media_finish = put_away;
    return p;
}

static Player *player_of(VideoRecord *r, const char *doing) {
    if (!r || r->number < 1 || r->number > player_count || !players[r->number - 1])
        stopf("'%s' needs a video made with 'a video from', such as 'clip is a video from \"trailer.mp4\"'.", doing);
    Player *p = players[r->number - 1];
    p->record = r;  /* (a copy of the record is the same video) */
    return p;
}

/* --- the sentences ------------------------------------------------------------------------------------------- */

VideoRecord *alkg_video(const char *name) {
    Player *p = remember(open_player(name, 1));
    VideoRecord *r = calloc(1, sizeof *r);
    if (!r) alkg_media_stop("There was no memory left for a video.");
    r->file = p->name;
    r->width = p->video->width;
    r->height = p->video->height;
    r->length = p->length;
    AVRational rate = p->format->streams[p->video_stream]->avg_frame_rate;
    if (rate.num <= 0 || rate.den <= 0) rate = p->format->streams[p->video_stream]->r_frame_rate;
    r->frame_rate = rate.num > 0 && rate.den > 0 ? av_q2d(rate) : 0;
    r->has_sound = p->sound != NULL;
    r->number = player_count;
    p->record = r;
    bring_pictures_to(p, 0, 1);  /* (its first picture, ready to be drawn before it plays) */
    show_due(p);
    tell(p);
    return r;
}

void alkg_play_video(VideoRecord *r) {
    Player *p = player_of(r, "play");
    if (p->ended) go_to(p, 0);  /* (played again from the start) */
    p->playing = 1;
    if (p->has_stream && !p->stream_playing) {
        PlayAudioStream(p->stream);
        p->stream_playing = 1;
    }
    alkg_media_heard("video", p->name);
    tell(p);
}

void alkg_pause_video(VideoRecord *r) {
    Player *p = player_of(r, "pause");
    p->playing = 0;
    if (p->stream_playing) {
        PauseAudioStream(p->stream);
        p->stream_playing = 0;
    }
    tell(p);
}

void alkg_seek_video(VideoRecord *r, double seconds, int64_t how) {
    Player *p = player_of(r, "go to");
    if (!isfinite(seconds)) stopf("A video can't go to %g seconds.", seconds);
    int playing = p->playing;
    double when = how == 0 ? seconds : p->clock + (how > 0 ? seconds : -seconds);
    if (p->stream_playing) {
        StopAudioStream(p->stream);  /* (the sound waiting to be played is thrown away) */
        p->stream_playing = 0;
    }
    go_to(p, when);
    p->playing = playing;
    tell(p);
}

static void draw_player(Player *p, double x, double y, double width, double height) {
    if (!p->video) return;
    if (!p->has_texture) {
        Image image = { p->pixels, (int)p->video->width, (int)p->video->height, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 };
        p->texture = LoadTextureFromImage(image);
        SetTextureFilter(p->texture, TEXTURE_FILTER_BILINEAR);
        p->has_texture = 1;
        p->pixels_new = 0;
    } else if (p->pixels_new) {
        UpdateTexture(p->texture, p->pixels);
        p->pixels_new = 0;
    }
    double w = (double)p->video->width, h = (double)p->video->height;
    if (width == FIT) {  /* as big as fits in the window, in the middle */
        double across = (double)alkg_screen_width(), down = (double)alkg_screen_height();  /* (the game's size) */
        double scale = fmin(across / w, down / h);
        width = w * scale;
        height = h * scale;
        x = (across - width) / 2;
        y = (down - height) / 2;
    } else {
        if (width < 0) width = w;
        if (height < 0) height = h;
    }
    DrawTexturePro(p->texture, (Rectangle){ 0, 0, (float)w, (float)h },
                   (Rectangle){ (float)x, (float)y, (float)width, (float)height }, (Vector2){ 0, 0 }, 0, WHITE);
}

void alkg_draw_video(VideoRecord *r, double x, double y, double width, double height) {
    if (!alkg_media_in_frame()) alkg_media_stop("'draw' draws in the game window, in a frame: write it under "
                                                "'every frame:'.");
    draw_player(player_of(r, "draw"), x, y, width, height);
}

/* 'play the video "intro.mp4"': the whole video, in the game window (or a window of its own, closed after), and
   then the program goes on. Space pauses it, the left and right arrows go back and forward 5 seconds; Escape (or
   closing the window) ends it. */
void alkg_play_video_file(const char *name) {
    if (alkg_media_in_frame())
        alkg_media_stop("'play the video' plays the whole video before going on, so it can't be in a frame: to show "
                        "a video in a game, make it with 'a video from' and draw it under 'every frame:'.");
    Player *p = remember(open_player(name, 1));
    int own = !alkg_media_window();
    if (own) {
        double w = p->video->width, h = p->video->height, scale = fmin(1.0, fmin(1280 / w, 720 / h));
        alkg_window(name, fmax(1, floor(w * scale)), fmax(1, floor(h * scale)), 0);
    }
    alkg_media_heard("video", p->name);
    bring_pictures_to(p, 0, 1);
    show_due(p);
    p->playing = 1;
    while (alkg_next_frame()) {
        if (alkg_key_pressed(KEY_SPACE)) {
            p->playing = !p->playing;
            if (!p->playing && p->stream_playing) {
                PauseAudioStream(p->stream);
                p->stream_playing = 0;
            }
        }
        if (alkg_key_pressed(KEY_RIGHT) || alkg_key_pressed(KEY_LEFT)) {
            int playing = p->playing;
            if (p->stream_playing) {
                StopAudioStream(p->stream);
                p->stream_playing = 0;
            }
            go_to(p, p->clock + (alkg_key_pressed(KEY_RIGHT) ? 5 : -5));
            p->playing = playing;
        }
        if (alkg_key_pressed(KEY_ESCAPE) || p->ended) break;
        draw_player(p, 0, 0, FIT, FIT);
    }
    for (int64_t i = 0; i < player_count; i++)
        if (players[i] == p) players[i] = NULL;  /* (its number isn't given to the program: no one else uses it) */
    tidy(p);
    if (own) alkg_finish();
}

/* 'save the frame at 2 seconds of clip to "frame.png"': the picture shown at that time, as a PNG (or BMP, TGA,
   JPG: by the name). The video carries on from where it was. */
void alkg_save_frame(VideoRecord *r, double seconds, const char *file) {
    Player *p = player_of(r, "save the frame");
    double was = p->clock;
    int playing = p->playing;
    go_to(p, seconds);
    Image image = { p->pixels, (int)p->video->width, (int)p->video->height, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 };
    if (!ExportImage(image, file)) stopf("The frame couldn't be saved to \"%s\": the name must end in .png, .bmp, "
                                         ".tga or .jpg, in a folder that can be written to.", file);
    go_to(p, was);
    p->playing = playing;
    tell(p);
}

/* 'save the sound of clip to "sound.wav"': all of its sound, from the start, as a WAV file: 48,000 samples a
   second, two channels, 16 bits. */
void alkg_save_sound(VideoRecord *r, const char *file) {
    Player *p = player_of(r, "save the sound of");
    if (!p->sound) stopf("\"%s\" has no sound to save.", p->name);
    double was = p->clock;
    int playing = p->playing;
    go_to(p, 0);
    int16_t *all = NULL;
    int64_t count = 0, room = 0;
    for (;;) {
        bring_sound_to(p, p->sound_at + (double)p->sound_count / RATE + 1);
        forget_waiting(p);  /* (only the sound is wanted) */
        if (count + p->sound_count > room) {
            room = (count + p->sound_count) * 2 + RATE;
            all = realloc(all, (size_t)room * 2 * sizeof(int16_t));
            if (!all) alkg_media_stop("There was no memory left for the sound.");
        }
        memcpy(all + count * 2, p->sound_buffer, (size_t)p->sound_count * 2 * sizeof(int16_t));
        count += p->sound_count;
        take_sound(p, p->sound_count);
        if (p->reading_done) break;
    }
    Wave wave = { (unsigned int)count, RATE, 16, 2, all };
    int saved = ExportWave(wave, file);
    free(all);
    if (!saved) stopf("The sound couldn't be saved to \"%s\": the name must end in .wav, in a folder that can be "
                      "written to.", file);
    go_to(p, was);
    p->playing = playing;
    tell(p);
}

/* --- sound in formats raylib can't read (M4A, AAC, Opus, WMA, ...): decoded by FFmpeg ----------------------------- */

typedef struct { char *name; Sound sound; } Effect;
static Effect *effects;
static int64_t effect_count, effect_room;

void alkg_media_sound(const char *name) {
    if (!alkg_media_window()) alkg_media_stop("'play the sound' needs the game window first.");
    alkg_media_heard("sound", name);
    int ready = alkg_media_audio();
    for (int64_t i = 0; i < effect_count; i++)
        if (strcmp(effects[i].name, name) == 0) {
            if (ready) PlaySound(effects[i].sound);
            return;
        }
    Player *p = open_player(name, 0);
    if (!p->sound) {
        tidy(p);
        stopf("\"%s\" has no sound that can be played.", name);
    }
    while (read_packet(p)) forget_waiting(p);
    Wave wave = { (unsigned int)p->sound_count, RATE, 16, 2, p->sound_buffer };
    Sound sound = { 0 };
    if (ready) sound = LoadSoundFromWave(wave);
    tidy(p);
    if (effect_count == effect_room) {
        effect_room = effect_room ? effect_room * 2 : 16;
        effects = realloc(effects, (size_t)effect_room * sizeof *effects);
        if (!effects) alkg_media_stop("There was no memory left for sounds.");
    }
    effects[effect_count].name = _strdup(name);
    effects[effect_count++].sound = sound;
    if (ready) PlaySound(sound);
}

static Player *music;

static void music_stops(void) {
    if (!music) return;
    for (int64_t i = 0; i < player_count; i++)
        if (players[i] == music) players[i] = NULL;
    tidy(music);
    music = NULL;
}

/* Music in any format, over and over, until 'stop the music' or other music. */
void alkg_media_music(const char *name) {
    if (!alkg_media_window()) alkg_media_stop("'play the music' needs the game window first.");
    alkg_media_heard("music", name);
    if (music && strcmp(music->name, name) == 0) return;  /* (already playing: it carries on) */
    alkg_media_quiet_music();
    music_stops();
    music = remember(open_player(name, 0));
    if (!music->sound) {
        music_stops();
        stopf("\"%s\" has no sound that can be played.", name);
    }
    if (music->video) avcodec_free_context(&music->video);  /* (only its sound is wanted) */
    music->video_done = 1;
    music->looping = 1;
    music->playing = 1;
    alkg_media_music_starts = music_stops;
}
