/* The speech and language pillar: reading text aloud with the voices that come with Windows, through SAPI (the
   Speech API, sapi.dll). Both kinds of Windows voice are looked for: the newer ones that Settings adds (Time &
   language > Speech; their registry entries are under Speech_OneCore) first, then the older desktop ones. A voice is
   chosen by its language: Hindi (Windows' language number 0x39) or English (0x09; the United States' first).

   Each sentence is one bridge call: int alk_sp_...(const int64_t *values, int64_t *answer, char **problem,
   Alloc alloc). */

#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <sapi.h>

#include <math.h>
#include <mmsystem.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "speech.h"

#define SPOKEN_RATE 24000

static const GUID WAVE_FORMAT_EX_ID = {0xC31ADBAE, 0x527F, 0x4FF5, {0xA2, 0x30, 0xF6, 0x2B, 0xB6, 0x1F, 0xF7, 0x0C}};
static const wchar_t *CATEGORIES[2] = {L"HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech_OneCore\\Voices",
                                       L"HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech\\Voices"};
enum { HINDI = 0x39, ENGLISH = 0x09 };

static const char *HOW_TO_ADD_HINDI =
    "This computer has no Hindi voice yet, so Hindi can't be read aloud. To add one: open Settings, choose 'Time & "
    "language', then 'Speech'; next to 'Manage voices' choose 'Add voices', search for Hindi, tick 'Hindi (India)' "
    "and choose 'Add'. Once it has downloaded (a minute or two), run the program again: nothing else needs "
    "changing. English can be read aloud already.";

static int com_ready(void) {
    static int ready;
    if (!ready) {
        HRESULT hr = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
        ready = SUCCEEDED(hr) || hr == RPC_E_CHANGED_MODE;  /* (already started, another way: that works too) */
    }
    return ready;
}

/* The languages a voice speaks: its Attributes' Language, Windows language numbers in hex, separated by ';'. Gives
   1 if one of them is this language (its low 10 bits); *exact is set when it is exactly that number. */
static int speaks(ISpObjectToken *token, int language, int exact_number, int *exact) {
    ISpDataKey *attributes = NULL;
    wchar_t *value = NULL;
    int found = 0;
    *exact = 0;
    if (SUCCEEDED(ISpObjectToken_OpenKey(token, L"Attributes", &attributes)) &&
        SUCCEEDED(ISpDataKey_GetStringValue(attributes, L"Language", &value)) && value) {
        for (wchar_t *at = value; *at;) {
            long number = wcstol(at, &at, 16);
            if ((number & 0x3FF) == language) {
                found = 1;
                if (number == exact_number) *exact = 1;
            }
            while (*at == L';' || *at == L' ') at++;
            if (*at && !iswxdigit(*at)) break;
        }
    }
    if (value) CoTaskMemFree(value);
    if (attributes) ISpDataKey_Release(attributes);
    return found;
}

/* A voice that speaks this language (the one with exactly preferred's number first), or NULL. */
static ISpObjectToken *voice_for(int language, int preferred) {
    ISpObjectToken *best = NULL;
    for (int c = 0; c < 2 && !best; c++) {
        ISpObjectTokenCategory *category = NULL;
        IEnumSpObjectTokens *tokens = NULL;
        if (FAILED(CoCreateInstance(&CLSID_SpObjectTokenCategory, NULL, CLSCTX_ALL, &IID_ISpObjectTokenCategory,
                                    (void **)&category)))
            continue;
        if (SUCCEEDED(ISpObjectTokenCategory_SetId(category, CATEGORIES[c], FALSE)) &&
            SUCCEEDED(ISpObjectTokenCategory_EnumTokens(category, NULL, NULL, &tokens))) {
            ISpObjectToken *token;
            ULONG got;
            while (IEnumSpObjectTokens_Next(tokens, 1, &token, &got) == S_OK && got == 1) {
                int exact;
                if (speaks(token, language, preferred, &exact) && (!best || exact)) {
                    if (best) ISpObjectToken_Release(best);
                    best = token;
                    if (exact) break;
                } else {
                    ISpObjectToken_Release(token);
                }
            }
            IEnumSpObjectTokens_Release(tokens);
        }
        ISpObjectTokenCategory_Release(category);
    }
    return best;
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

static wchar_t *wide(const char *text) {
    int n = MultiByteToWideChar(CP_UTF8, 0, text, -1, NULL, 0);
    wchar_t *w = (wchar_t *)malloc(sizeof(wchar_t) * (size_t)(n > 0 ? n : 1));
    if (n > 0) MultiByteToWideChar(CP_UTF8, 0, text, -1, w, n);
    else w[0] = 0;
    return w;
}

/* A voice ready to read this text: in *voice (to release), or a problem (no voice for the language). */
static int ready_voice(const char *text, const char *named, ISpVoice **voice, char **problem, Alloc alloc) {
    int language;
    if (language_of(text, named, problem, alloc, &language)) return 1;
    if (!com_ready()) return sp_fail(problem, alloc, "Windows' speech service couldn't be started.");
    ISpObjectToken *token = voice_for(language, language == HINDI ? 0x439 : 0x409);
    if (!token)
        return language == HINDI ? sp_fail(problem, alloc, "%s", HOW_TO_ADD_HINDI)
                                 : sp_fail(problem, alloc, "This computer has no English voice. Add one in Settings: "
                                           "'Time & language', 'Speech', 'Add voices'.");
    HRESULT hr = CoCreateInstance(&CLSID_SpVoice, NULL, CLSCTX_ALL, &IID_ISpVoice, (void **)voice);
    if (SUCCEEDED(hr)) hr = ISpVoice_SetVoice(*voice, token);
    ISpObjectToken_Release(token);
    if (FAILED(hr)) {
        if (*voice) ISpVoice_Release(*voice);
        return sp_fail(problem, alloc, "Windows' voice couldn't be started (error %08lX).", (unsigned long)hr);
    }
    return 0;
}

/* ALANKAR_SPEECH_SILENT=1 (for tests): 'read ... aloud' still uses the voice, but into memory, and 'play' plays nothing. */
static int silent(void) {
    const char *quiet = getenv("ALANKAR_SPEECH_SILENT");
    return quiet && quiet[0] && strcmp(quiet, "0") != 0;
}

__declspec(dllexport) int alk_sp_speech(const int64_t *values, int64_t *answer, char **problem, Alloc alloc);

/* speak text (in Hindi or English): read aloud through the speakers, and wait until it has been said */
__declspec(dllexport) int alk_sp_speak(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *text = (const char *)(intptr_t)values[0], *named = (const char *)(intptr_t)values[1];
    int64_t made;
    (void)answer;
    if (silent()) return alk_sp_speech(values, &made, problem, alloc);
    ISpVoice *voice = NULL;
    if (ready_voice(text, named, &voice, problem, alloc)) return 1;
    wchar_t *w = wide(text);
    HRESULT hr = ISpVoice_Speak(voice, w, SPF_DEFAULT | SPF_IS_NOT_XML, NULL);
    free(w);
    ISpVoice_Release(voice);
    if (FAILED(hr)) return sp_fail(problem, alloc, "Windows couldn't read that aloud (error %08lX).", (unsigned long)hr);
    return 0;
}

/* the speech of text (in Hindi or English): a sound, 24,000 samples a second, as the signals pillar's sounds are */
__declspec(dllexport) int alk_sp_speech(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *text = (const char *)(intptr_t)values[0], *named = (const char *)(intptr_t)values[1];
    ISpVoice *voice = NULL;
    if (ready_voice(text, named, &voice, problem, alloc)) return 1;
    IStream *memory = NULL;
    ISpStream *stream = NULL;
    WAVEFORMATEX format = {WAVE_FORMAT_PCM, 1, SPOKEN_RATE, SPOKEN_RATE * 2, 2, 16, 0};
    HRESULT hr = CreateStreamOnHGlobal(NULL, TRUE, &memory);
    if (SUCCEEDED(hr)) hr = CoCreateInstance(&CLSID_SpStream, NULL, CLSCTX_ALL, &IID_ISpStream, (void **)&stream);
    if (SUCCEEDED(hr)) hr = ISpStream_SetBaseStream(stream, memory, &WAVE_FORMAT_EX_ID, &format);
    if (SUCCEEDED(hr)) hr = ISpVoice_SetOutput(voice, (IUnknown *)stream, TRUE);
    wchar_t *w = wide(text);
    if (SUCCEEDED(hr)) hr = ISpVoice_Speak(voice, w, SPF_DEFAULT | SPF_IS_NOT_XML, NULL);
    free(w);
    ISpVoice_Release(voice);
    int64_t count = 0;
    float *samples = NULL;
    if (SUCCEEDED(hr)) {
        HGLOBAL global = NULL;
        LARGE_INTEGER zero = {0};
        ULARGE_INTEGER end;
        hr = IStream_Seek(memory, zero, STREAM_SEEK_CUR, &end);
        if (SUCCEEDED(hr)) hr = GetHGlobalFromStream(memory, &global);
        if (SUCCEEDED(hr)) {
            count = (int64_t)(end.QuadPart / 2);
            samples = (float *)alloc((count > 0 ? count : 1) * (int64_t)sizeof(float));
            const int16_t *pcm = (const int16_t *)GlobalLock(global);
            for (int64_t i = 0; i < count; i++) samples[i] = pcm[i] / 32768.0f;
            GlobalUnlock(global);
        }
    }
    if (stream) ISpStream_Release(stream);
    if (memory) IStream_Release(memory);
    if (FAILED(hr)) return sp_fail(problem, alloc, "Windows couldn't read that aloud (error %08lX).", (unsigned long)hr);
    *answer = (int64_t)(intptr_t)sp_sound(samples, count, SPOKEN_RATE, alloc);
    return 0;
}

/* the voices on this computer: each voice's name and language, as Windows describes it ("Microsoft Zira - English
   (United States)") */
__declspec(dllexport) int alk_sp_voices(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    if (!com_ready()) return sp_fail(problem, alloc, "Windows' speech service couldn't be started.");
    List *list = (List *)alloc(sizeof(List));
    list->length = 0, list->capacity = 16;
    list->items = (int64_t *)alloc(list->capacity * 8);
    for (int c = 0; c < 2; c++) {
        ISpObjectTokenCategory *category = NULL;
        IEnumSpObjectTokens *tokens = NULL;
        if (FAILED(CoCreateInstance(&CLSID_SpObjectTokenCategory, NULL, CLSCTX_ALL, &IID_ISpObjectTokenCategory,
                                    (void **)&category)))
            continue;
        if (SUCCEEDED(ISpObjectTokenCategory_SetId(category, CATEGORIES[c], FALSE)) &&
            SUCCEEDED(ISpObjectTokenCategory_EnumTokens(category, NULL, NULL, &tokens))) {
            ISpObjectToken *token;
            ULONG got;
            while (IEnumSpObjectTokens_Next(tokens, 1, &token, &got) == S_OK && got == 1) {
                wchar_t *name = NULL;
                if (SUCCEEDED(ISpObjectToken_GetStringValue(token, NULL, &name)) && name) {
                    char narrow[512];
                    WideCharToMultiByte(CP_UTF8, 0, name, -1, narrow, sizeof narrow, NULL, NULL);
                    int seen = 0;  /* (a voice can be in both lists) */
                    for (int64_t i = 0; i < list->length; i++)
                        seen |= strcmp((const char *)(intptr_t)list->items[i], narrow) == 0;
                    if (!seen) {
                        if (list->length == list->capacity) {
                            int64_t *more = (int64_t *)alloc(list->capacity * 2 * 8);
                            memcpy(more, list->items, (size_t)list->length * 8);
                            list->items = more, list->capacity *= 2;
                        }
                        list->items[list->length++] = (int64_t)(intptr_t)sp_text(narrow, alloc);
                    }
                    CoTaskMemFree(name);
                }
                ISpObjectToken_Release(token);
            }
            IEnumSpObjectTokens_Release(tokens);
        }
        ISpObjectTokenCategory_Release(category);
    }
    *answer = (int64_t)(intptr_t)list;
    return 0;
}

/* (for alankar doctor: is there a Hindi voice?) */
__declspec(dllexport) int alk_sp_has_hindi_voice(void) {
    if (!com_ready()) return 0;
    ISpObjectToken *token = voice_for(HINDI, 0x439);
    if (token) ISpObjectToken_Release(token);
    return token != NULL;
}

/* play clip: a sound (a recording, say) through the speakers; the program waits until it has been played */
__declspec(dllexport) int alk_sp_play(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const Samples *s = sp_samples(values[0]);
    if (silent()) return 0;
    int64_t bytes = s->count * 2;
    if (bytes > 0x7FFFFFF0LL - 44) return sp_fail(problem, alloc, "That sound is too long to play in one go.");
    unsigned char *wav = (unsigned char *)malloc((size_t)(44 + bytes));
    if (!wav) return sp_fail(problem, alloc, "There isn't enough memory to play that sound.");
    uint32_t rate = (uint32_t)s->rate, size = (uint32_t)bytes;
    uint32_t header[11] = {0x46464952, 36 + size, 0x45564157, 0x20746D66, 16, 1 | (1 << 16), rate, rate * 2,
                           2 | (16 << 16), 0x61746164, size};
    memcpy(wav, header, 44);
    int16_t *pcm = (int16_t *)(wav + 44);
    for (int64_t i = 0; i < s->count; i++) {
        float x = s->data[i] * 32767.0f;
        pcm[i] = (int16_t)(x > 32767.0f ? 32767 : x < -32768.0f ? -32768 : (int)lrintf(x));
    }
    BOOL played = PlaySoundW((LPCWSTR)wav, NULL, SND_MEMORY | SND_SYNC | SND_NODEFAULT);
    free(wav);
    if (!played) return sp_fail(problem, alloc, "Windows couldn't play that sound: is there a speaker or headphones?");
    return 0;
}
