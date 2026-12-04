/* The speech and language pillar: the name of the microphone a recording is made with (Windows' default recording
   device, which the signals pillar's 'a recording of ... seconds from the microphone' records from), through
   Windows' Core Audio. Kept in a file of its own because it defines the GUIDs it uses (and INITGUID, for the property's key). Needs only Windows. */

#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <mmdeviceapi.h>
#include <functiondiscoverykeys_devpkey.h>

#include <string.h>

#include "speech.h"

/* (mmdeviceapi.h only declares these two; they are defined here) */
static const GUID ENUMERATOR = {0xBCDE0395, 0xE52F, 0x467C, {0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E}};
static const GUID ENUMERATOR_INTERFACE = {0xA95664D2, 0x9614, 0x4F35, {0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6}};

/* the name of the microphone: as Windows shows it ("Microphone Array (Realtek(R) Audio)"), or "" if there is none */
__declspec(dllexport) int alk_sp_microphone(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    char name[512] = "";
    HRESULT started = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    IMMDeviceEnumerator *devices = NULL;
    IMMDevice *device = NULL;
    IPropertyStore *properties = NULL;
    PROPVARIANT value;
    PropVariantInit(&value);
    if (SUCCEEDED(CoCreateInstance(&ENUMERATOR, NULL, CLSCTX_ALL, &ENUMERATOR_INTERFACE,
                                   (void **)&devices)) &&
        SUCCEEDED(IMMDeviceEnumerator_GetDefaultAudioEndpoint(devices, eCapture, eConsole, &device)) &&
        SUCCEEDED(IMMDevice_OpenPropertyStore(device, STGM_READ, &properties)) &&
        SUCCEEDED(IPropertyStore_GetValue(properties, &PKEY_Device_FriendlyName, &value)) && value.vt == VT_LPWSTR)
        WideCharToMultiByte(CP_UTF8, 0, value.pwszVal, -1, name, sizeof name, NULL, NULL);
    PropVariantClear(&value);
    if (properties) IPropertyStore_Release(properties);
    if (device) IMMDevice_Release(device);
    if (devices) IMMDeviceEnumerator_Release(devices);
    if (SUCCEEDED(started)) CoUninitialize();
    *answer = (int64_t)(intptr_t)sp_text(name, alloc);
    return 0;
}
