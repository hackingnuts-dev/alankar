/* The signals bridge's microphone code (alankar/bridges/signals/signals_bridge.c, compiled in whole here) against
   a fake microphone instead of a real one, for tests/test_signals.py. Nothing here touches a real microphone.

   The fake has both of the ways in the bridge uses:
     waveIn   (a recording, cleaned up for a voice) behaves as a Windows sound driver does: it fills the buffers it
              was given in the order they were added, a tenth of a second of sound at a time (in real time), marks
              each one done and sets the event it was opened with; sound that comes when no buffer is waiting is
              lost. Given a number, it hands that many buffers back together each time, as some drivers do.
     WASAPI   (a raw recording) gives packets of a hundredth of a second, in real time, at the format it was asked
              for, and sets the event it was given; it says whether the microphone can give raw sound, and keeps
              what the bridge asked for (raw or not, as what kind of sound) so it can be checked.
   What it "hears" is a 220 hertz tone with a little hiss, worked out from each sample's number, so each sample it
   gives is known.

   It records half seconds one after another, as the tuner does, working on each for a while in between (sometimes
   longer than a tenth of a second, once much longer), and checks that every recording has the sound in it, sample
   for sample, carrying on exactly where the one before stopped. It prints one line a recording, what was asked of
   the fake, and ends with "ok" or "wrong: ...".

       fake_microphone wavein 3        ten recordings through waveIn, three buffers handed back at a time
       fake_microphone raw             ten raw recordings from a microphone that gives raw sound
       fake_microphone raw-unsupported ... from one that says it can't
       fake_microphone raw-refused     ... from one that says it can, then refuses when asked
       fake_microphone switch          three recordings, three raw ones, then three more ordinary ones */

#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <mmsystem.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FAKE_RATE 32000

/* the k'th sample the microphone hears: a 220 hertz tone with a little hiss on it, the hiss worked out from k so
   that no two tenths of a second are alike (a tone alone fits 22 times into each tenth, so buffers given back in
   the wrong order would look the same) */
static int16_t fake_sample(int64_t k) {
    uint32_t hiss = (uint32_t)k * 2654435761u;
    return (int16_t)(lrint(8000.0 * sin(2.0 * 3.14159265358979323846 * 220.0 * (double)k / FAKE_RATE)) +
                     (int)((hiss >> 20) & 0x3FF) - 512);
}

/* --- the fake waveIn device ----------------------------------------------------------------------------------- */

#define QUEUE 64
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
    int opened;                                    /* times it was opened */
} fake;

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
    fake.event = (HANDLE)callback;
    fake.first = fake.count = 0;
    fake.made = 0;
    fake.running = 1;
    fake.started = 0;
    fake.opened++;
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
    return MMSYSERR_NOERROR;
}

/* --- the fake WASAPI microphone ------------------------------------------------------------------------------- */

#define PACKET (FAKE_RATE / 100)
#define PACKETS 256

static struct {
    CRITICAL_SECTION lock;
    int gives_raw, refuses_raw;                    /* what this microphone is like */
    HANDLE event, thread;
    volatile LONG running;
    int16_t packet[PACKETS][PACKET];
    int first, count;
    int64_t made, lost;
    int opened;                                    /* times a client was made */
    int asked_raw, category, asked_properties;     /* the last SetClientProperties that was taken */
    int format_right, flags_right;                 /* Initialize asked for 32,000 mono 16 bits, events, converting */
    LONG com_started, com_ended;
} wasapi;

static DWORD WINAPI fake_packets(LPVOID unused) {
    (void)unused;
    DWORD began = GetTickCount();
    int64_t steps = 0;
    while (wasapi.running) {
        steps++;
        DWORD due = began + (DWORD)(steps * 10);
        DWORD now = GetTickCount();
        if ((LONG)(due - now) > 0) Sleep(due - now);
        EnterCriticalSection(&wasapi.lock);
        if (wasapi.count == PACKETS) {
            wasapi.lost += PACKET;
        } else {
            int16_t *out = wasapi.packet[(wasapi.first + wasapi.count) % PACKETS];
            for (int j = 0; j < PACKET; j++) out[j] = fake_sample(wasapi.made + j);
            wasapi.count++;
        }
        wasapi.made += PACKET;
        HANDLE event = wasapi.event;
        LeaveCriticalSection(&wasapi.lock);
        if (event) SetEvent(event);
    }
    return 0;
}

static HRESULT STDMETHODCALLTYPE no_interface(void *self, REFIID iid, void **out) {
    (void)self; (void)iid;
    *out = NULL;
    return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE one(void *self) { (void)self; return 1; }

/* the capture client */
static HRESULT STDMETHODCALLTYPE capture_GetBuffer(IAudioCaptureClient *self, BYTE **data, UINT32 *frames,
                                                   DWORD *flags, UINT64 *position, UINT64 *counter) {
    (void)self; (void)position; (void)counter;
    EnterCriticalSection(&wasapi.lock);
    int waiting = wasapi.count;
    int16_t *first = wasapi.packet[wasapi.first];
    LeaveCriticalSection(&wasapi.lock);
    if (!waiting) { *frames = 0; return AUDCLNT_S_BUFFER_EMPTY; }
    *data = (BYTE *)first;
    *frames = PACKET;
    *flags = 0;
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE capture_ReleaseBuffer(IAudioCaptureClient *self, UINT32 frames) {
    (void)self;
    if (frames != PACKET) return AUDCLNT_E_INVALID_SIZE;
    EnterCriticalSection(&wasapi.lock);
    wasapi.first = (wasapi.first + 1) % PACKETS;
    wasapi.count--;
    LeaveCriticalSection(&wasapi.lock);
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE capture_GetNextPacketSize(IAudioCaptureClient *self, UINT32 *frames) {
    (void)self;
    EnterCriticalSection(&wasapi.lock);
    *frames = wasapi.count ? PACKET : 0;
    LeaveCriticalSection(&wasapi.lock);
    return S_OK;
}
static IAudioCaptureClientVtbl capture_table = {
    .QueryInterface = (void *)no_interface, .AddRef = (void *)one, .Release = (void *)one,
    .GetBuffer = capture_GetBuffer, .ReleaseBuffer = capture_ReleaseBuffer,
    .GetNextPacketSize = capture_GetNextPacketSize};
static IAudioCaptureClient the_capture = {&capture_table};

/* the audio client */
static HRESULT STDMETHODCALLTYPE client_Initialize(IAudioClient2 *self, AUDCLNT_SHAREMODE mode, DWORD flags,
                                                   REFERENCE_TIME duration, REFERENCE_TIME period,
                                                   const WAVEFORMATEX *format, LPCGUID session) {
    (void)self; (void)duration; (void)period; (void)session;
    wasapi.format_right = mode == AUDCLNT_SHAREMODE_SHARED && format->wFormatTag == WAVE_FORMAT_PCM &&
                          format->nSamplesPerSec == FAKE_RATE && format->nChannels == 1 &&
                          format->wBitsPerSample == 16;
    wasapi.flags_right = (flags & AUDCLNT_STREAMFLAGS_EVENTCALLBACK) && (flags & AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM);
    return wasapi.format_right && wasapi.flags_right ? S_OK : AUDCLNT_E_UNSUPPORTED_FORMAT;
}
static HRESULT STDMETHODCALLTYPE client_SetEventHandle(IAudioClient2 *self, HANDLE event) {
    (void)self;
    EnterCriticalSection(&wasapi.lock);
    wasapi.event = event;
    LeaveCriticalSection(&wasapi.lock);
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE client_GetService(IAudioClient2 *self, REFIID iid, void **out) {
    (void)self; (void)iid;
    *out = &the_capture;
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE client_Start(IAudioClient2 *self) {
    (void)self;
    wasapi.first = wasapi.count = 0;
    wasapi.made = 0;
    wasapi.running = 1;
    wasapi.thread = CreateThread(NULL, 0, fake_packets, NULL, 0, NULL);
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE client_Stop(IAudioClient2 *self) {
    (void)self;
    wasapi.running = 0;
    WaitForSingleObject(wasapi.thread, 2000);
    CloseHandle(wasapi.thread);
    EnterCriticalSection(&wasapi.lock);
    wasapi.event = NULL;
    LeaveCriticalSection(&wasapi.lock);
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE client_SetClientProperties(IAudioClient2 *self,
                                                            const AudioClientProperties *properties) {
    (void)self;
    if (properties->cbSize != sizeof *properties) return E_INVALIDARG;
    int raw = (properties->Options & AUDCLNT_STREAMOPTIONS_RAW) != 0;
    if (raw && (!wasapi.gives_raw || wasapi.refuses_raw)) return E_INVALIDARG;
    wasapi.asked_properties++;
    wasapi.asked_raw = raw;
    wasapi.category = properties->eCategory;
    return S_OK;
}
static IAudioClient2Vtbl client_table = {
    .QueryInterface = (void *)no_interface, .AddRef = (void *)one, .Release = (void *)one,
    .Initialize = client_Initialize, .SetEventHandle = client_SetEventHandle, .GetService = client_GetService,
    .Start = client_Start, .Stop = client_Stop, .SetClientProperties = client_SetClientProperties};
static IAudioClient2 the_client = {&client_table};

/* the microphone's properties */
static HRESULT STDMETHODCALLTYPE store_GetValue(IPropertyStore *self, REFPROPERTYKEY key, PROPVARIANT *value) {
    (void)self;
    static const GUID RAW_SUPPORTED_ID = {0x8943B373, 0x388C, 0x4395,
                                          {0xB5, 0x57, 0xBC, 0x6D, 0xBA, 0xFF, 0xAF, 0xDB}};
    if (IsEqualGUID(&key->fmtid, &RAW_SUPPORTED_ID) && key->pid == 2) {
        value->vt = VT_BOOL;
        value->boolVal = wasapi.gives_raw ? VARIANT_TRUE : VARIANT_FALSE;
    } else {
        value->vt = VT_EMPTY;
    }
    return S_OK;
}
static IPropertyStoreVtbl store_table = {.QueryInterface = (void *)no_interface, .AddRef = (void *)one,
                                         .Release = (void *)one, .GetValue = store_GetValue};
static IPropertyStore the_store = {&store_table};

/* the microphone */
static HRESULT STDMETHODCALLTYPE device_Activate(IMMDevice *self, REFIID iid, DWORD context, PROPVARIANT *given,
                                                 void **out) {
    (void)self; (void)iid; (void)context; (void)given;
    wasapi.opened++;
    *out = &the_client;
    return S_OK;
}
static HRESULT STDMETHODCALLTYPE device_OpenPropertyStore(IMMDevice *self, DWORD access, IPropertyStore **out) {
    (void)self; (void)access;
    *out = &the_store;
    return S_OK;
}
static IMMDeviceVtbl device_table = {.QueryInterface = (void *)no_interface, .AddRef = (void *)one,
                                     .Release = (void *)one, .Activate = device_Activate,
                                     .OpenPropertyStore = device_OpenPropertyStore};
static IMMDevice the_device = {&device_table};

/* the list of sound devices */
static HRESULT STDMETHODCALLTYPE devices_GetDefaultAudioEndpoint(IMMDeviceEnumerator *self, EDataFlow flow,
                                                                 ERole role, IMMDevice **out) {
    (void)self; (void)role;
    if (flow != eCapture) return E_NOTFOUND;
    *out = &the_device;
    return S_OK;
}
static IMMDeviceEnumeratorVtbl devices_table = {.QueryInterface = (void *)no_interface, .AddRef = (void *)one,
                                                .Release = (void *)one,
                                                .GetDefaultAudioEndpoint = devices_GetDefaultAudioEndpoint};
static IMMDeviceEnumerator the_devices = {&devices_table};

static HRESULT WINAPI fake_CoCreateInstance(REFCLSID what, LPUNKNOWN outer, DWORD context, REFIID iid,
                                            LPVOID *out) {
    (void)what; (void)outer; (void)context; (void)iid;
    *out = &the_devices;
    return S_OK;
}
static HRESULT WINAPI fake_CoInitializeEx(LPVOID reserved, DWORD how) {
    (void)reserved; (void)how;
    InterlockedIncrement(&wasapi.com_started);
    return S_OK;
}
static void WINAPI fake_CoUninitialize(void) { InterlockedIncrement(&wasapi.com_ended); }
static HRESULT WINAPI fake_PropVariantClear(PROPVARIANT *value) {
    value->vt = VT_EMPTY;
    return S_OK;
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
#define CoCreateInstance fake_CoCreateInstance
#define CoInitializeEx fake_CoInitializeEx
#define CoUninitialize fake_CoUninitialize
#define PropVariantClear fake_PropVariantClear

#include "../alankar/bridges/signals/signals_bridge.c"

/* --- recording from it, as the tuner does --------------------------------------------------------------------- */

static void *allocate(int64_t size) { return calloc(1, (size_t)size); }

static int recorded = 0;

/* some half seconds, raw or not, each checked against the fake's sound from the given sample on; gives back the
   sample after the last, or -1 if one was wrong */
static int64_t record_some(int how_many, int raw, int64_t heard) {
    /* (milliseconds of work after each recording: the tuner's pitch finding, and once a long stall) */
    static const int work[] = {0, 30, 150, 0, 250, 700, 0, 120, 40, 0};
    for (int r = 0; r < how_many; r++) {
        int64_t values[2] = {bits(0.5), bits(raw ? 1.0 : 0.0)}, answer = 0;
        char *problem = NULL;
        recorded++;
        if (alk_sig_record(values, &answer, &problem, allocate)) {
            printf("wrong: recording %d stopped: %s\n", recorded, problem);
            return -1;
        }
        const Samples *s = samples_of(answer);
        double loud = decimal(((int64_t *)(intptr_t)answer)[S_LOUDNESS]);
        int64_t first_wrong = -1;
        for (int64_t i = 0; i < s->count && first_wrong < 0; i++)
            if (fabsf(s->data[i] - fake_sample(heard + i) / 32768.0f) > 1e-6f) first_wrong = i;
        printf("recording %d%s: %lld samples, %.1f decibels%s\n", recorded, raw ? " (raw)" : "",
               (long long)s->count, loud, first_wrong < 0 ? "" : ", not the sound heard");
        if (s->count != FAKE_RATE / 2) { printf("wrong: recording %d has the wrong length\n", recorded); return -1; }
        if (first_wrong >= 0) {
            printf("wrong: recording %d differs from what the microphone heard from sample %lld (%g, not %g)\n",
                   recorded, (long long)first_wrong, s->data[first_wrong],
                   fake_sample(heard + first_wrong) / 32768.0f);
            return -1;
        }
        heard += s->count;
        Sleep(work[r % 10]);
    }
    return heard;
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);  /* (the bridge's note is written straight out: keep the lines in order) */
    InitializeCriticalSection(&fake.lock);
    InitializeCriticalSection(&wasapi.lock);
    const char *mode = argc > 1 ? argv[1] : "wavein";
    int failed = 0;
    if (!strcmp(mode, "wavein")) {
        fake.burst = argc > 2 ? atoi(argv[2]) : 1;
        failed = record_some(10, 0, 0) < 0;
    } else if (!strcmp(mode, "raw") || !strcmp(mode, "raw-unsupported") || !strcmp(mode, "raw-refused")) {
        wasapi.gives_raw = strcmp(mode, "raw-unsupported") != 0;
        wasapi.refuses_raw = !strcmp(mode, "raw-refused");
        failed = record_some(10, 1, 0) < 0;
    } else if (!strcmp(mode, "switch")) {
        wasapi.gives_raw = 1;
        failed = record_some(3, 0, 0) < 0 || record_some(3, 1, 0) < 0 || record_some(3, 0, 0) < 0;
    } else {
        printf("wrong: no mode %s\n", mode);
        return 2;
    }
    alk_sig_stop_listening(NULL, NULL, NULL, allocate);
    printf("waveIn opened: %d\n", fake.opened);
    printf("WASAPI opened: %d\n", wasapi.opened);
    if (wasapi.opened)
        printf("asked for raw: %s; as: %s; format and flags: %s; COM: %ld started, %ld ended\n",
               wasapi.asked_raw ? "yes" : "no",
               !wasapi.asked_properties ? "nothing" : wasapi.category == AudioCategory_Media ? "media" : "other",
               wasapi.format_right && wasapi.flags_right ? "right" : "wrong", wasapi.com_started, wasapi.com_ended);
    if (failed) return 1;
    if (fake.lost) {
        printf("wrong: %lld samples came with no waveIn buffer waiting\n", (long long)fake.lost);
        return 1;
    }
    if (wasapi.lost) { printf("wrong: %lld samples were never read from WASAPI\n", (long long)wasapi.lost); return 1; }
    printf("ok\n");
    return 0;
}
