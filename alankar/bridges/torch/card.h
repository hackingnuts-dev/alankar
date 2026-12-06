// The graphics card's name and abilities, asked of NVIDIA's driver (nvcuda.dll) directly. LibTorch can tell
// whether there is a card, but its function for the card's name needs CUDA's own headers, which come with the
// CUDA toolkit, not with LibTorch; the driver's functions are stable and always there with an NVIDIA card.
// (On Linux the driver is libcuda.so.1; with LibTorch for Linux built for the processor only, as it is for now,
// there is never a card to ask, and this gives back "".)
#pragma once
#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#endif
#include <string>

struct Card {
    std::string name;      // "NVIDIA GeForce RTX 5090 Laptop GPU" ("" if it can't be asked)
    int major = 0, minor = 0;
    double memory_gb = 0;
};

#ifndef _WIN32
typedef void *HMODULE;
#define LoadLibraryW(name) dlopen("libcuda.so.1", RTLD_NOW | RTLD_LOCAL)
#define GetProcAddress(library, name) dlsym(library, name)
#endif

inline Card ask_the_card(int which = 0) {
    Card card;
    HMODULE driver = LoadLibraryW(L"nvcuda.dll");
    if (!driver) return card;
    typedef int (*Init)(unsigned);
    typedef int (*Get)(int *, int);
    typedef int (*Name)(char *, int, int);
    typedef int (*Attribute)(int *, int, int);
    typedef int (*Memory)(size_t *, int);
    auto init = (Init)GetProcAddress(driver, "cuInit");
    auto get = (Get)GetProcAddress(driver, "cuDeviceGet");
    auto name = (Name)GetProcAddress(driver, "cuDeviceGetName");
    auto attribute = (Attribute)GetProcAddress(driver, "cuDeviceGetAttribute");
    auto memory = (Memory)GetProcAddress(driver, "cuDeviceTotalMem_v2");
    int device = 0;
    if (!init || !get || init(0) != 0 || get(&device, which) != 0) return card;
    char written[256] = "";
    if (name && name(written, sizeof written, device) == 0) card.name = written;
    if (attribute) {
        attribute(&card.major, 75, device);  // CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MAJOR
        attribute(&card.minor, 76, device);  // ..._MINOR
    }
    size_t bytes = 0;
    if (memory && memory(&bytes, device) == 0) card.memory_gb = bytes / 1e9;
    return card;
}
