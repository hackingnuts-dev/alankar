/* The signals bridge's microphone code (alankar/bridges/signals/signals_bridge.c, compiled in whole here) against
   a fake waveIn device instead of a real microphone, for tests/test_signals.py. Nothing here touches a real
   microphone.

   The fake device behaves as a Windows sound driver does: it fills the buffers it was given in the order they were
   added, a tenth of a second of sound at a time (in real time), marks each one done and sets the event it was
   opened with; sound that comes when no buffer is waiting is lost. Given a number, it hands that many buffers
   back together each time, as some drivers do. What it "hears" is a 220 hertz tone with a little hiss,
   worked out from each sample's number, so each sample it gives is known.

   It records several half seconds one after another, as the tuner does, working on each for a while in between
   (sometimes longer than a tenth of a second, once much longer), and checks that every recording has the tone in
   it, sample for sample, carrying on exactly where the one before stopped. It prints one line a recording and
   ends with "ok" or "wrong: ...". */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

/* --- the fake device ------------------------------------------------------------------------------------------ */

#define QUEUE 64
#define FAKE_RATE 32000
#define FAKE_STEP (FAKE_RATE / 10)

static struct {
    CRITICAL_SECTION lock;
    HANDLE event, thread;
    WAVEHDR *queue[QUEUE];
    int first, count;
    volatile LONG running, started;
    int64_t made;                                  /* samples the device has "heard" */
    int64_t lost;                                  /* of them, how many came with no buffer waiting */
    int burst;                                     /* buffers handed back together (some drivers give several) */
} fake;

/* the k'th sample the device hears: a 220 hertz tone with a little hiss on it, the hiss worked out from k so that
   no two tenths of a second are alike (a tone alone fits 22 times into each tenth, so buffers given back in the
   wrong order would look the same) */
static int16_t fake_sample(int64_t k) {
    uint32_t hiss = (uint32_t)k * 2654435761u;
    return (int16_t)(lrint(8000.0 * sin(2.0 * 3.14159265358979323846 * 220.0 * (double)k / FAKE_RATE)) +
                     (int)((hiss >> 20) & 0x3FF) - 512);
}

static DWORD WINAPI fake_device(LPVOID unused) {
    (void)unused;
    DWORD began = GetTickCount();
    int64_t steps = 0;
    while (fake.running) {
        steps++;
        DWORD due = began + (DWORD)(steps * 100);
        DWORD now = GetTickCount();
        if ((LONG)(due - now) > 0) Sleep(due - now);
        if (!fake.running) break;
        if (!fake.started) continue;
        EnterCriticalSection(&fake.lock);
        if (fake.burst > 1 && steps % fake.burst) {      /* (heard, but kept until the burst is handed back) */
            LeaveCriticalSection(&fake.lock);
            continue;
        }
        for (int b = 0; b < (fake.burst > 1 ? fake.burst : 1); b++) {
            if (fake.count == 0) {
                fake.made += FAKE_STEP;
                fake.lost += FAKE_STEP;
            } else {
                WAVEHDR *h = fake.queue[fake.first];
                fake.first = (fake.first + 1) % QUEUE;
                fake.count--;
                int16_t *out = (int16_t *)h->lpData;
                int n = (int)(h->dwBufferLength / 2);
                for (int j = 0; j < n; j++) out[j] = fake_sample(fake.made + j);
                fake.made += n;
                h->dwBytesRecorded = (DWORD)n * 2;
                h->dwFlags = (h->dwFlags & ~WHDR_INQUEUE) | WHDR_DONE;
            }
        }
        LeaveCriticalSection(&fake.lock);
        SetEvent(fake.event);
    }
    return 0;
}

static UINT WINAPI fake_waveInGetNumDevs(void) { return 1; }

static MMRESULT WINAPI fake_waveInOpen(LPHWAVEIN device, UINT id, LPCWAVEFORMATEX format, DWORD_PTR callback,
                                       DWORD_PTR instance, DWORD flags) {
    (void)id; (void)instance;
    if (format->nSamplesPerSec != FAKE_RATE || format->nChannels != 1 || format->wBitsPerSample != 16 ||
        (flags & CALLBACK_TYPEMASK) != CALLBACK_EVENT)
        return WAVERR_BADFORMAT;
    InitializeCriticalSection(&fake.lock);
    fake.event = (HANDLE)callback;
    fake.first = fake.count = 0;
    fake.running = 1;
    fake.started = 0;
    fake.thread = CreateThread(NULL, 0, fake_device, NULL, 0, NULL);
    *device = (HWAVEIN)(intptr_t)1;
    return MMSYSERR_NOERROR;
}

static MMRESULT WINAPI fake_waveInGetErrorTextW(MMRESULT error, LPWSTR said, UINT room) {
    (void)error;
    if (room) said[0] = 0;
    return MMSYSERR_NOERROR;
}

static MMRESULT WINAPI fake_waveInPrepareHeader(HWAVEIN device, LPWAVEHDR h, UINT size) {
    (void)device; (void)size;
    h->dwFlags |= WHDR_PREPARED;
    return MMSYSERR_NOERROR;
}

static MMRESULT WINAPI fake_waveInUnprepareHeader(HWAVEIN device, LPWAVEHDR h, UINT size) {
    (void)device; (void)size;
    if (h->dwFlags & WHDR_INQUEUE) return WAVERR_STILLPLAYING;
    h->dwFlags &= ~WHDR_PREPARED;
    return MMSYSERR_NOERROR;
}

static MMRESULT WINAPI fake_waveInAddBuffer(HWAVEIN device, LPWAVEHDR h, UINT size) {
    (void)device; (void)size;
    if (!(h->dwFlags & WHDR_PREPARED)) return WAVERR_UNPREPARED;
    EnterCriticalSection(&fake.lock);
    if ((h->dwFlags & WHDR_INQUEUE) || fake.count == QUEUE) {
        LeaveCriticalSection(&fake.lock);
        return WAVERR_STILLPLAYING;
    }
    h->dwFlags = (h->dwFlags & ~WHDR_DONE) | WHDR_INQUEUE;
    h->dwBytesRecorded = 0;
    fake.queue[(fake.first + fake.count) % QUEUE] = h;
    fake.count++;
    LeaveCriticalSection(&fake.lock);
    return MMSYSERR_NOERROR;
}

static MMRESULT WINAPI fake_waveInStart(HWAVEIN device) {
    (void)device;
    fake.started = 1;
    return MMSYSERR_NOERROR;
}

static MMRESULT WINAPI fake_waveInReset(HWAVEIN device) {
    (void)device;
    EnterCriticalSection(&fake.lock);
    fake.started = 0;
    while (fake.count) {
        WAVEHDR *h = fake.queue[fake.first];
        fake.first = (fake.first + 1) % QUEUE;
        fake.count--;
        h->dwFlags = (h->dwFlags & ~WHDR_INQUEUE) | WHDR_DONE;
    }
    LeaveCriticalSection(&fake.lock);
    SetEvent(fake.event);
    return MMSYSERR_NOERROR;
}

static MMRESULT WINAPI fake_waveInClose(HWAVEIN device) {
    (void)device;
    fake.running = 0;
    WaitForSingleObject(fake.thread, 2000);
    CloseHandle(fake.thread);
    DeleteCriticalSection(&fake.lock);
    return MMSYSERR_NOERROR;
}

#define waveInGetNumDevs fake_waveInGetNumDevs
#define waveInOpen fake_waveInOpen
#define waveInGetErrorTextW fake_waveInGetErrorTextW
#define waveInPrepareHeader fake_waveInPrepareHeader
#define waveInUnprepareHeader fake_waveInUnprepareHeader
#define waveInAddBuffer fake_waveInAddBuffer
#define waveInStart fake_waveInStart
#define waveInReset fake_waveInReset
#define waveInClose fake_waveInClose

#include "../alankar/bridges/signals/signals_bridge.c"

/* --- recording from it, as the tuner does --------------------------------------------------------------------- */

static void *allocate(int64_t size) { return calloc(1, (size_t)size); }

int main(int argc, char **argv) {
    fake.burst = argc > 1 ? atoi(argv[1]) : 1;
    enum { RECORDINGS = 10 };
    /* (milliseconds of work after each recording: the tuner's pitch finding, and once a long stall) */
    static const int work[RECORDINGS] = {0, 30, 150, 0, 250, 700, 0, 120, 40, 0};
    int64_t heard = 0;                              /* samples handed back so far */
    for (int r = 0; r < RECORDINGS; r++) {
        int64_t seconds = bits(0.5), answer = 0;
        char *problem = NULL;
        if (alk_sig_record(&seconds, &answer, &problem, allocate)) {
            printf("wrong: recording %d stopped: %s\n", r + 1, problem);
            return 1;
        }
        const Samples *s = samples_of(answer);
        double loud = decimal(((int64_t *)(intptr_t)answer)[S_LOUDNESS]);
        int64_t first_wrong = -1;
        for (int64_t i = 0; i < s->count && first_wrong < 0; i++)
            if (fabsf(s->data[i] - fake_sample(heard + i) / 32768.0f) > 1e-6f) first_wrong = i;
        printf("recording %d: %lld samples, %.1f decibels%s\n", r + 1, (long long)s->count, loud,
               first_wrong < 0 ? "" : ", not the tone heard");
        if (s->count != FAKE_RATE / 2) { printf("wrong: recording %d has the wrong length\n", r + 1); return 1; }
        if (first_wrong >= 0) {
            printf("wrong: recording %d differs from what the device heard from sample %lld (%g, not %g)\n", r + 1,
                   (long long)first_wrong, s->data[first_wrong], fake_sample(heard + first_wrong) / 32768.0f);
            return 1;
        }
        heard += s->count;
        Sleep(work[r]);
    }
    alk_sig_stop_listening(NULL, NULL, NULL, allocate);
    if (fake.lost) { printf("wrong: %lld samples came with no buffer waiting\n", (long long)fake.lost); return 1; }
    printf("ok\n");
    return 0;
}
