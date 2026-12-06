/* The speech and language pillar on Linux: playing a sound through the speakers, and the name of the microphone
   (on Windows: speech_voice.c's PlaySound, and speech_devices.c).

   Both go through the sound server's client library (libpulse), which PulseAudio, PipeWire (pipewire-pulse) and
   WSLg all answer: the sound plays on the default output (or PULSE_SINK's), and the microphone is the default input
   (or PULSE_SOURCE's), the one the signals pillar records from. Each sentence is one bridge call:
   int alk_sp_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc). */

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <pulse/error.h>
#include <pulse/pulseaudio.h>
#include <pulse/simple.h>

#include "speech.h"

static const char *program_name(void) {
    const char *name = program_invocation_short_name;
    return name && name[0] ? name : "Alankar";
}

/* Plays the samples (mono, -1 to 1, rate a second) and waits until they have been played: 0, or 1 with what went
   wrong in why. */
int sp_play_samples(const float *data, int64_t count, int64_t rate, char *why, size_t room) {
    pa_sample_spec format = {PA_SAMPLE_FLOAT32LE, (uint32_t)rate, 1};
    int error = 0;
    pa_simple *speakers = pa_simple_new(NULL, program_name(), PA_STREAM_PLAYBACK, NULL, "playing a sound", &format,
                                        NULL, NULL, &error);
    if (!speakers) {
        snprintf(why, room, "%s", pa_strerror(error));
        return 1;
    }
    for (int64_t at = 0; at < count;) {
        int64_t n = count - at < rate ? count - at : rate;  /* (a second at a time) */
        if (pa_simple_write(speakers, data + at, (size_t)n * sizeof(float), &error) < 0) {
            snprintf(why, room, "%s", pa_strerror(error));
            pa_simple_free(speakers);
            return 1;
        }
        at += n;
    }
    if (pa_simple_drain(speakers, &error) < 0) {
        snprintf(why, room, "%s", pa_strerror(error));
        pa_simple_free(speakers);
        return 1;
    }
    pa_simple_free(speakers);
    return 0;
}

/* play clip: a sound (a recording, say) through the speakers; the program waits until it has been played */
__declspec(dllexport) int alk_sp_play(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const Samples *s = sp_samples(values[0]);
    if (sp_silent()) return 0;
    if (s->count <= 0) return 0;
    char why[300];
    if (sp_play_samples(s->data, s->count, s->rate, why, sizeof why))
        return sp_fail(problem, alloc, "Linux's sound server (PipeWire or PulseAudio) couldn't play that sound (%s): "
                       "is there a speaker or headphones, and is the sound server running?", why);
    return 0;
}

/* --- the name of the microphone ------------------------------------------------------------------------------ */

typedef struct {
    int step;                /* 0 connecting, 1 asking which input is the default, 2 asking its name, 3 done */
    char source[256];        /* the input's own name */
    char name[512];          /* its name as the desktop shows it */
} Asking;

static void got_source(pa_context *server, const pa_source_info *info, int last, void *data) {
    (void)server;
    Asking *a = (Asking *)data;
    if (info && !last && info->monitor_of_sink == PA_INVALID_INDEX)  /* (an output's monitor isn't a microphone) */
        snprintf(a->name, sizeof a->name, "%s", info->description ? info->description : info->name);
    if (last || !info) a->step = 3;
}

static void got_server(pa_context *server, const pa_server_info *info, void *data) {
    Asking *a = (Asking *)data;
    if (!a->source[0] && info && info->default_source_name)
        snprintf(a->source, sizeof a->source, "%s", info->default_source_name);
    if (!a->source[0]) {
        a->step = 3;
        return;
    }
    a->step = 2;
    pa_operation *asked = pa_context_get_source_info_by_name(server, a->source, got_source, a);
    if (asked) pa_operation_unref(asked);
    else a->step = 3;
}

static void connected(pa_context *server, void *data) {
    Asking *a = (Asking *)data;
    pa_context_state_t state = pa_context_get_state(server);
    if (state == PA_CONTEXT_READY && a->step == 0) {
        a->step = 1;
        pa_operation *asked = pa_context_get_server_info(server, got_server, a);
        if (asked) pa_operation_unref(asked);
        else a->step = 3;
    } else if (state == PA_CONTEXT_FAILED || state == PA_CONTEXT_TERMINATED) {
        a->step = 3;
    }
}

/* the name of the microphone: the input recordings are made from, as the desktop shows it ("Built-in Audio Analog
   Stereo"), or "" if there is none (or no sound server) */
__declspec(dllexport) int alk_sp_microphone(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    Asking a = {0};
    const char *chosen = getenv("PULSE_SOURCE");
    if (chosen && chosen[0]) snprintf(a.source, sizeof a.source, "%s", chosen);
    pa_mainloop *loop = pa_mainloop_new();
    pa_context *server = loop ? pa_context_new(pa_mainloop_get_api(loop), program_name()) : NULL;
    if (server) {
        pa_context_set_state_callback(server, connected, &a);
        if (pa_context_connect(server, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) >= 0) {
            struct timespec start, now;
            clock_gettime(CLOCK_MONOTONIC, &start);
            while (a.step < 3) {
                clock_gettime(CLOCK_MONOTONIC, &now);
                if (now.tv_sec - start.tv_sec > 5) break;  /* (a sound server that doesn't answer: no microphone) */
                if (pa_mainloop_prepare(loop, 100000) < 0 || pa_mainloop_poll(loop) < 0 ||
                    pa_mainloop_dispatch(loop) < 0)
                    break;
            }
            pa_context_disconnect(server);
        }
        pa_context_unref(server);
    }
    if (loop) pa_mainloop_free(loop);
    *answer = (int64_t)(intptr_t)sp_text(a.name, alloc);
    return 0;
}
