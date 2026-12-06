/* The speech and language pillar on Linux: reading text aloud, and the voices on this computer (on Windows:
   speech_voice.c, with SAPI).

   The speech of a text (a sound, in memory) is made by eSpeak NG, the speech synthesiser that comes with Linux
   desktops (and that speech-dispatcher uses): its program, espeak-ng, is run with the text and gives back a WAV
   file, which is made 24,000 samples a second, as Windows' voices give it. It speaks English and Hindi (and many
   other languages). 'read ... aloud' asks the desktop's speech service, speech-dispatcher (libspeechd), when it has
   a voice for the language; otherwise it reads the text with eSpeak NG and plays it through the sound server
   (speech_sound_linux.c). Either way, the program waits until it has been said.

   A voice is chosen by its language: Hindi (eSpeak NG's "hi") or English ("en-us": the United States' first, as on
   Windows). Each sentence is one bridge call: int alk_sp_...(const int64_t *values, int64_t *answer,
   char **problem, Alloc alloc). */

#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include <libspeechd.h>

#include "speech.h"

extern char **environ;

#define SPOKEN_RATE 24000

enum { HINDI = 0x39, ENGLISH = 0x09 };

static const char *HOW_TO_ADD_HINDI =
    "This computer has no Hindi voice yet, so Hindi can't be read aloud. To add one, install eSpeak NG, which speaks "
    "Hindi: in a terminal, run 'sudo apt install espeak-ng' (on Fedora, 'sudo dnf install espeak-ng'), and, so the "
    "desktop's speech service can use it too, 'sudo apt install speech-dispatcher-espeak-ng'. Then run the program "
    "again: nothing else needs changing. English can be read aloud already.";

static const char *HOW_TO_ADD_A_VOICE =
    "This computer has no %s voice. Add one by installing eSpeak NG, which speaks English and Hindi: in a "
    "terminal, run 'sudo apt install espeak-ng' (on Fedora, 'sudo dnf install espeak-ng').";

/* --- eSpeak NG ----------------------------------------------------------------------------------------------- */

/* Runs espeak-ng with these arguments and text on its standard input (a socket, so a program that stops reading
   can't stop this one), and gives back what it writes, in *out (malloc'd). 0 when it worked; 1 when espeak-ng isn't
   installed; 2 when it failed. */
static int espeak(const char *const *args, const char *text, unsigned char **out, size_t *got) {
    int in[2], from[2];
    *out = NULL, *got = 0;
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, in) != 0) return 2;
    if (pipe2(from, O_CLOEXEC) != 0) {
        close(in[0]), close(in[1]);
        return 2;
    }
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, in[1], 0);
    posix_spawn_file_actions_adddup2(&actions, from[1], 1);
    posix_spawn_file_actions_addopen(&actions, 2, "/dev/null", O_WRONLY, 0);
    pid_t child;
    int started = posix_spawnp(&child, "espeak-ng", &actions, NULL, (char *const *)args, environ);
    posix_spawn_file_actions_destroy(&actions);
    close(in[1]), close(from[1]);
    if (started != 0) {
        close(in[0]), close(from[0]);
        return started == ENOENT ? 1 : 2;
    }
    size_t length = strlen(text), sent = 0, room = 1 << 16;
    unsigned char *data = (unsigned char *)malloc(room);
    int writing = 1;
    fcntl(in[0], F_SETFL, O_NONBLOCK);
    if (length == 0) shutdown(in[0], SHUT_WR), writing = 0;
    for (;;) {
        struct pollfd waiting[2] = {{from[0], POLLIN, 0}, {in[0], POLLOUT, 0}};
        if (poll(waiting, writing ? 2 : 1, 60000) <= 0) break;
        if (writing && (waiting[1].revents & (POLLOUT | POLLERR | POLLHUP))) {
            ssize_t n = send(in[0], text + sent, length - sent, MSG_NOSIGNAL);
            if (n > 0) sent += (size_t)n;
            if (n < 0 && errno != EAGAIN) sent = length;
            if (sent >= length) shutdown(in[0], SHUT_WR), writing = 0;
        }
        if (waiting[0].revents & (POLLIN | POLLHUP | POLLERR)) {
            if (*got + 65536 > room) data = (unsigned char *)realloc(data, room *= 2);
            ssize_t n = read(from[0], data + *got, 65536);
            if (n <= 0) break;
            *got += (size_t)n;
        }
    }
    close(in[0]), close(from[0]);
    int status = 0;
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    *out = data;
    return WIFEXITED(status) && WEXITSTATUS(status) == 0 ? 0 : 2;
}

typedef struct { char name[128], language[32], file[64]; } Voice;

static Voice *voices;
static int voice_count, voices_read, espeak_missing;

/* eSpeak NG's voices (espeak-ng --voices), read once: each line is its priority, language, age and gender, name,
   file and other languages. The voices that need MBROLA (their files are mb/...) are left out: they speak only when
   MBROLA and its own voices are installed too. */
static void read_voices(void) {
    if (voices_read) return;
    voices_read = 1;
    const char *args[] = {"espeak-ng", "--voices", NULL};
    unsigned char *out;
    size_t got;
    int done = espeak(args, "", &out, &got);
    if (done == 1) espeak_missing = 1;
    if (done != 0) {
        free(out);
        return;
    }
    out = (unsigned char *)realloc(out, got + 1);
    out[got] = 0;
    int room = 64;
    voices = (Voice *)calloc((size_t)room, sizeof(Voice));
    char *line = (char *)out;
    for (char *next; line && *line; line = next) {
        next = strchr(line, '\n');
        if (next) *next++ = 0;
        char priority[16], language[32], gender[16], name[128], file[64];
        if (sscanf(line, "%15s %31s %15s %127s %63s", priority, language, gender, name, file) != 5) continue;
        if (strcmp(priority, "Pty") == 0 || strncmp(file, "mb/", 3) == 0) continue;
        if (voice_count == room) voices = (Voice *)realloc(voices, sizeof(Voice) * (size_t)(room *= 2));
        Voice *v = &voices[voice_count++];
        for (char *c = name; *c; c++)
            if (*c == '_') *c = ' ';
        snprintf(v->name, sizeof v->name, "%s", name);
        snprintf(v->language, sizeof v->language, "%s", language);
        snprintf(v->file, sizeof v->file, "%s", file);
    }
    free(out);
}

/* Does eSpeak NG have a voice for this language ("hi", "en")? */
static int has_voice(const char *code) {
    read_voices();
    size_t n = strlen(code);
    for (int i = 0; i < voice_count; i++)
        if (strncmp(voices[i].language, code, n) == 0 && (!voices[i].language[n] || voices[i].language[n] == '-'))
            return 1;
    return 0;
}

/* Does the text have Devanagari in it (so it is Hindi, unless the program said otherwise)? */
static int devanagari(const char *text) {
    for (const unsigned char *s = (const unsigned char *)text; *s; s++)
        if (s[0] == 0xE0 && (s[1] == 0xA4 || s[1] == 0xA5)) return 1;
    return 0;
}

/* The language a program named ("" when it didn't: Hindi if the text is in Devanagari, otherwise English). */
static int language_of(const char *text, const char *named, char **problem, Alloc alloc, int *language) {
    if (!named[0]) *language = devanagari(text) ? HINDI : ENGLISH;
    else if (_stricmp(named, "Hindi") == 0) *language = HINDI;
    else if (_stricmp(named, "English") == 0) *language = ENGLISH;
    else return sp_fail(problem, alloc, "Text is read aloud in English or Hindi, not \"%s\".", named);
    return 0;
}

/* Is there a voice for the language? A problem if not (saying how to add one). */
static int voice_ready(int language, char **problem, Alloc alloc) {
    if (has_voice(language == HINDI ? "hi" : "en")) return 0;
    if (language == HINDI && !espeak_missing) return sp_fail(problem, alloc, "%s", HOW_TO_ADD_HINDI);
    return sp_fail(problem, alloc, HOW_TO_ADD_A_VOICE, language == HINDI ? "Hindi" : "English");
}

/* The text spoken by eSpeak NG: samples (malloc'd) at SPOKEN_RATE, or a problem. */
static int spoken(const char *text, int language, float **samples, int64_t *count, char **problem, Alloc alloc) {
    const char *args[] = {"espeak-ng", "-v", language == HINDI ? "hi" : "en-us", "-b", "1", "--stdout", NULL};
    unsigned char *wav;
    size_t got;
    int done = espeak(args, text, &wav, &got);
    if (done == 1) {
        free(wav);
        return sp_fail(problem, alloc, HOW_TO_ADD_A_VOICE, language == HINDI ? "Hindi" : "English");
    }
    /* (a WAV file: RIFF, WAVE, a "fmt " part with the rate and bits, and the samples in its "data" part, which goes
       on to the end: eSpeak NG writes it as it speaks, so the sizes in it may not be filled in) */
    size_t at = 12, data = 0, bytes = 0;
    uint32_t rate = 0;
    int bits = 0, channels = 0;
    if (done == 0 && got >= 12 && memcmp(wav, "RIFF", 4) == 0 && memcmp(wav + 8, "WAVE", 4) == 0) {
        while (at + 8 <= got) {
            uint32_t size = wav[at + 4] | wav[at + 5] << 8 | wav[at + 6] << 16 | (uint32_t)wav[at + 7] << 24;
            if (memcmp(wav + at, "fmt ", 4) == 0 && at + 24 <= got) {
                channels = wav[at + 10] | wav[at + 11] << 8;
                rate = wav[at + 12] | wav[at + 13] << 8 | wav[at + 14] << 16 | (uint32_t)wav[at + 15] << 24;
                bits = wav[at + 22] | wav[at + 23] << 8;
            } else if (memcmp(wav + at, "data", 4) == 0) {
                data = at + 8;
                bytes = got - data;
                if (size < bytes) bytes = size;
                break;
            }
            at += 8 + (size_t)size + (size & 1);
        }
    }
    if (!data || bits != 16 || channels != 1 || rate == 0) {
        free(wav);
        return sp_fail(problem, alloc, "eSpeak NG couldn't read that aloud.");
    }
    int64_t n = (int64_t)(bytes / 2);
    const unsigned char *pcm = wav + data;
    int64_t made = rate == SPOKEN_RATE ? n : (int64_t)floor((double)n * SPOKEN_RATE / rate);
    float *out = (float *)alloc((made > 0 ? made : 1) * (int64_t)sizeof(float));
    for (int64_t i = 0; i < made; i++) {  /* (between its two nearest samples: speech has nothing up there to fold) */
        double from = rate == SPOKEN_RATE ? (double)i : (double)i * rate / SPOKEN_RATE;
        int64_t k = (int64_t)from;
        double f = from - (double)k;
        int16_t a = (int16_t)(pcm[k * 2] | pcm[k * 2 + 1] << 8);
        int16_t b = k + 1 < n ? (int16_t)(pcm[k * 2 + 2] | pcm[k * 2 + 3] << 8) : a;
        out[i] = (float)((a * (1 - f) + b * f) / 32768.0);
    }
    free(wav);
    *samples = out, *count = made;
    return 0;
}

/* --- the desktop's speech service (speech-dispatcher) ------------------------------------------------------------ */

static pthread_mutex_t said_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t said_now = PTHREAD_COND_INITIALIZER;
static int said_done;

static void said(size_t message, size_t client, SPDNotificationType state) {
    (void)message, (void)client, (void)state;
    pthread_mutex_lock(&said_lock);
    said_done = 1;
    pthread_cond_broadcast(&said_now);
    pthread_mutex_unlock(&said_lock);
}

/* Reads the text aloud through speech-dispatcher, and waits until it has been said: 0 when it was; 1 when the
   service isn't there, has no voices (only its stand-in, "dummy") or none for the language, so eSpeak NG is used. */
static int through_the_speech_service(const char *text, int language) {
    char *error = NULL;
    const char *name = program_invocation_short_name;
    SPDConnection *service = spd_open2("alankar", name && name[0] ? name : "program", NULL, SPD_MODE_THREADED,
                                       NULL, 1, &error);
    free(error);
    if (!service) return 1;
    char **modules = spd_list_modules(service);
    int real = 0;
    for (int i = 0; modules && modules[i]; i++) real |= strcmp(modules[i], "dummy") != 0;
    if (modules) free_spd_modules(modules);
    const char *code = language == HINDI ? "hi" : "en";
    SPDVoice **found = real ? spd_list_synthesis_voices2(service, code, NULL) : NULL;
    int any = found && found[0];
    if (found) free_spd_voices(found);
    if (!any || spd_set_language(service, code) != 0) {
        spd_close(service);
        return 1;
    }
    service->callback_end = service->callback_cancel = said;
    spd_set_notification_on(service, SPD_END);
    spd_set_notification_on(service, SPD_CANCEL);
    pthread_mutex_lock(&said_lock);
    said_done = 0;
    pthread_mutex_unlock(&said_lock);
    if (spd_say(service, SPD_TEXT, text) < 0) {
        spd_close(service);
        return 1;
    }
    struct timespec until;
    clock_gettime(CLOCK_REALTIME, &until);
    until.tv_sec += 30 + (time_t)(strlen(text) / 5);  /* (far longer than it can take to say) */
    pthread_mutex_lock(&said_lock);
    while (!said_done && pthread_cond_timedwait(&said_now, &said_lock, &until) == 0) {}
    pthread_mutex_unlock(&said_lock);
    spd_close(service);
    return 0;
}

/* --- the bridge ---------------------------------------------------------------------------------------------- */

__declspec(dllexport) int alk_sp_speech(const int64_t *values, int64_t *answer, char **problem, Alloc alloc);

/* speak text (in Hindi or English): read aloud through the speakers, and wait until it has been said */
__declspec(dllexport) int alk_sp_speak(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *text = (const char *)(intptr_t)values[0], *named = (const char *)(intptr_t)values[1];
    int64_t made;
    (void)answer;
    if (sp_silent()) return alk_sp_speech(values, &made, problem, alloc);
    int language;
    if (language_of(text, named, problem, alloc, &language)) return 1;
    if (through_the_speech_service(text, language) == 0) return 0;
    if (voice_ready(language, problem, alloc)) return 1;
    float *samples;
    int64_t count;
    if (spoken(text, language, &samples, &count, problem, alloc)) return 1;
    char why[300];
    if (sp_play_samples(samples, count, SPOKEN_RATE, why, sizeof why))
        return sp_fail(problem, alloc, "That couldn't be read aloud: the sound server couldn't play it (%s). Is "
                       "there a speaker or headphones?", why);
    return 0;
}

/* the speech of text (in Hindi or English): a sound, 24,000 samples a second, as the signals pillar's sounds are */
__declspec(dllexport) int alk_sp_speech(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *text = (const char *)(intptr_t)values[0], *named = (const char *)(intptr_t)values[1];
    int language;
    if (language_of(text, named, problem, alloc, &language) || voice_ready(language, problem, alloc)) return 1;
    float *samples;
    int64_t count;
    if (spoken(text, language, &samples, &count, problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)sp_sound(samples, count, SPOKEN_RATE, alloc);
    return 0;
}

/* the voices on this computer: each of eSpeak NG's voices, its name and its language ("eSpeak NG English (America)
   - en-us") */
__declspec(dllexport) int alk_sp_voices(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    read_voices();
    List *list = (List *)alloc(sizeof(List));
    list->length = 0, list->capacity = voice_count > 0 ? voice_count : 1;
    list->items = (int64_t *)alloc(list->capacity * 8);
    for (int i = 0; i < voice_count; i++) {
        char line[256];
        snprintf(line, sizeof line, "eSpeak NG %s - %s", voices[i].name, voices[i].language);
        list->items[list->length++] = (int64_t)(intptr_t)sp_text(line, alloc);
    }
    *answer = (int64_t)(intptr_t)list;
    return 0;
}

/* (for alankar doctor: is there a Hindi voice?) */
__declspec(dllexport) int alk_sp_has_hindi_voice(void) {
    return has_voice("hi");
}
