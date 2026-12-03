// The system speed test in C++: the same readings as bench/system.alk, 200 of each kind, timed one kind at a
// time, through the same Windows functions (performance counters, device queries, the process list) and NVIDIA's
// management library, written as a C++ programmer would: results in structs, vectors and strings. It prints each
// kind's time for one reading, in milliseconds, then what doesn't change from one moment to the next, as the Alankar
// version does, so the two can be seen to read the same computer.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _CRT_SECURE_NO_WARNINGS
#include <winsock2.h>
#include <windows.h>
#include <winioctl.h>
#include <winternl.h>
#include <ws2ipdef.h>
#include <iphlpapi.h>
#include <netioapi.h>
#include <pdh.h>
#include <pdhmsg.h>
#include <setupapi.h>
#include <batclass.h>
#include <ntddstor.h>
#include <powrprof.h>

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#pragma comment(lib, "pdh.lib")
#pragma comment(lib, "iphlpapi.lib")
#pragma comment(lib, "setupapi.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "ntdll.lib")
#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "powrprof.lib")

static const double GB = 1024.0 * 1024.0 * 1024.0, MB = 1024.0 * 1024.0;
static const GUID BATTERIES = { 0x72631e54, 0x78a4, 0x11d0, { 0xbc, 0xf7, 0x00, 0xaa, 0x00, 0xb7, 0xb3, 0x2a } };

static std::string narrow(const wchar_t *w, int length = -1) {
    char out[1024];
    int n = WideCharToMultiByte(CP_UTF8, 0, w, length, out, sizeof out - 1, nullptr, nullptr);
    out[n > 0 ? n : 0] = 0;
    return out;
}

static std::string trimmed(std::string s) {
    s.erase(0, s.find_first_not_of(' '));
    s.erase(s.find_last_not_of(" \t") + 1);
    return s;
}

// --- counters --------------------------------------------------------------------------------------------------

struct Query {
    PDH_HQUERY query = nullptr;
    std::vector<PDH_HCOUNTER> counters;
    explicit Query(std::initializer_list<const wchar_t *> paths, bool measured = true) {
        PdhOpenQueryW(nullptr, 0, &query);
        for (auto path : paths) {
            PDH_HCOUNTER c;
            if (PdhAddEnglishCounterW(query, path, 0, &c) == ERROR_SUCCESS) counters.push_back(c);
        }
        PdhCollectQueryData(query);
        if (measured) Sleep(250);
    }
    ~Query() { PdhCloseQuery(query); }
    std::vector<std::pair<std::wstring, double>> each(size_t i) {
        std::vector<std::pair<std::wstring, double>> found;
        DWORD size = 0, count = 0;
        if (i >= counters.size() ||
            PdhGetFormattedCounterArrayW(counters[i], PDH_FMT_DOUBLE, &size, &count, nullptr) != (PDH_STATUS)PDH_MORE_DATA)
            return found;
        std::vector<char> buffer(size);
        auto items = reinterpret_cast<PDH_FMT_COUNTERVALUE_ITEM_W *>(buffer.data());
        if (PdhGetFormattedCounterArrayW(counters[i], PDH_FMT_DOUBLE, &size, &count, items) == ERROR_SUCCESS)
            for (DWORD k = 0; k < count; k++) found.emplace_back(items[k].szName, items[k].FmtValue.doubleValue);
        return found;
    }
    double one(size_t i) {
        PDH_FMT_COUNTERVALUE v;
        return i < counters.size() && PdhGetFormattedCounterValue(counters[i], PDH_FMT_DOUBLE, nullptr, &v) == ERROR_SUCCESS
                   ? v.doubleValue : 0;
    }
};

// --- the readings ------------------------------------------------------------------------------------------------

struct Processor { std::string name; long long cores, threads; double usage, speed, base; std::vector<double> each; };

static Processor processor() {
    static Query q({ L"\\Processor Information(*)\\% Processor Utility",
                     L"\\Processor Information(_Total)\\% Processor Performance",
                     L"\\Processor Information(_Total)\\Processor Frequency" });
    PdhCollectQueryData(q.query);
    Processor p{};
    std::vector<std::pair<int, double>> cores;
    for (auto &[name, value] : q.each(0)) {
        double usage = std::clamp(value, 0.0, 100.0);
        int group, number;
        if (name == L"_Total") p.usage = usage;
        else if (name.find(L'_') == std::wstring::npos && swscanf(name.c_str(), L"%d,%d", &group, &number) == 2)
            cores.emplace_back(group * 1000 + number, usage);
    }
    std::sort(cores.begin(), cores.end());
    for (auto &core : cores) p.each.push_back(core.second);
    static double base = [] {   // (each thread's base speed, from the power manager: worked out once)
        struct Power { ULONG number, max, current, limit, idle_max, idle_now; };
        std::vector<Power> each(GetActiveProcessorCount(ALL_PROCESSOR_GROUPS));
        double sum = 0;
        if (CallNtPowerInformation(ProcessorInformation, nullptr, 0, each.data(), ULONG(each.size() * sizeof(Power))) == 0)
            for (auto &core : each) sum += core.max;
        return sum / each.size() / 1000;
    }();
    p.base = base;
    p.speed = q.one(2) / 1000 * q.one(1) / 100;
    char name[256] = "";
    DWORD size = sizeof name;
    RegGetValueA(HKEY_LOCAL_MACHINE, "HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0", "ProcessorNameString",
                 RRF_RT_REG_SZ, nullptr, name, &size);
    p.name = trimmed(name);
    DWORD bytes = 0;
    GetLogicalProcessorInformationEx(RelationProcessorCore, nullptr, &bytes);
    std::vector<char> info(bytes);
    if (GetLogicalProcessorInformationEx(RelationProcessorCore, (SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX *)info.data(), &bytes))
        for (DWORD at = 0; at < bytes; p.cores++) at += ((SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX *)(info.data() + at))->Size;
    p.threads = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    return p;
}

struct Memory { double total, used, free, usage; };

static Memory memory() {
    MEMORYSTATUSEX m = { sizeof m };
    GlobalMemoryStatusEx(&m);
    double total = m.ullTotalPhys / GB, free = m.ullAvailPhys / GB;
    return { total, total - free, free, (total - free) / total * 100 };
}

struct Drive { std::string name, label, type, model; double total, free, usage, read, write; };

static int disk_of(char letter, int &solid, std::string &model) {
    char path[32];
    snprintf(path, sizeof path, "\\\\.\\%c:", letter);
    HANDLE volume = CreateFileA(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr);
    if (volume == INVALID_HANDLE_VALUE) return -1;
    char room[1024];
    DWORD out;
    BOOL ok = DeviceIoControl(volume, IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS, nullptr, 0, room, sizeof room, &out, nullptr);
    CloseHandle(volume);
    auto extents = reinterpret_cast<VOLUME_DISK_EXTENTS *>(room);
    if (!ok || extents->NumberOfDiskExtents < 1) return -1;
    int disk = (int)extents->Extents[0].DiskNumber;
    snprintf(path, sizeof path, "\\\\.\\PhysicalDrive%d", disk);
    HANDLE h = CreateFileA(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr);
    if (h != INVALID_HANDLE_VALUE) {
        STORAGE_PROPERTY_QUERY q = { StorageDeviceSeekPenaltyProperty, PropertyStandardQuery };
        DEVICE_SEEK_PENALTY_DESCRIPTOR seek;
        if (DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &q, sizeof q, &seek, sizeof seek, &out, nullptr))
            solid = !seek.IncursSeekPenalty;
        char buffer[1024];
        STORAGE_PROPERTY_QUERY d = { StorageDeviceProperty, PropertyStandardQuery };
        if (DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &d, sizeof d, buffer, sizeof buffer, &out, nullptr)) {
            auto dd = reinterpret_cast<STORAGE_DEVICE_DESCRIPTOR *>(buffer);
            if (dd->ProductIdOffset && dd->ProductIdOffset < out) model = trimmed(buffer + dd->ProductIdOffset);
        }
        CloseHandle(h);
    }
    return disk;
}

static std::vector<Drive> drives() {
    static Query q({ L"\\PhysicalDisk(*)\\Disk Read Bytes/sec", L"\\PhysicalDisk(*)\\Disk Write Bytes/sec" });
    PdhCollectQueryData(q.query);
    auto reads = q.each(0), writes = q.each(1);
    std::vector<Drive> found;
    UINT before = SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
    DWORD letters = GetLogicalDrives();
    for (int i = 0; i < 26; i++) {
        if (!(letters & (1u << i))) continue;
        char root[4] = { char('A' + i), ':', '\\', 0 };
        UINT type = GetDriveTypeA(root);
        if (type == DRIVE_REMOTE || type == DRIVE_NO_ROOT_DIR || type == DRIVE_UNKNOWN) continue;
        ULARGE_INTEGER free, total;
        if (!GetDiskFreeSpaceExA(root, nullptr, &total, &free)) continue;
        char label[MAX_PATH + 1] = "";
        GetVolumeInformationA(root, label, sizeof label, nullptr, nullptr, nullptr, nullptr, 0);
        int solid = -1;
        std::string model;
        int disk = (type == DRIVE_FIXED || type == DRIVE_REMOVABLE) ? disk_of(root[0], solid, model) : -1;
        Drive d{ std::string(root, 2), label, type == DRIVE_CDROM ? "CD or DVD" : type == DRIVE_RAMDISK ? "RAM disk"
                 : type == DRIVE_REMOVABLE ? "removable" : solid == 1 ? "SSD" : solid == 0 ? "hard disk" : "drive",
                 model, total.QuadPart / GB, free.QuadPart / GB, 0, 0, 0 };
        d.usage = (d.total - d.free) / d.total * 100;
        for (auto &[name, value] : reads) if (disk >= 0 && iswdigit(name[0]) && _wtoi(name.c_str()) == disk) d.read = value / MB;
        for (auto &[name, value] : writes) if (disk >= 0 && iswdigit(name[0]) && _wtoi(name.c_str()) == disk) d.write = value / MB;
        found.push_back(d);
    }
    SetErrorMode(before);
    return found;
}

struct Battery { bool present, plugged, charging; double charge, power; long long minutes; double now, full, design, health; };

static HANDLE open_battery() {
    HDEVINFO devices = SetupDiGetClassDevsA(&BATTERIES, nullptr, nullptr, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    HANDLE h = INVALID_HANDLE_VALUE;
    SP_DEVICE_INTERFACE_DATA device = { sizeof device };
    if (devices != INVALID_HANDLE_VALUE && SetupDiEnumDeviceInterfaces(devices, nullptr, &BATTERIES, 0, &device)) {
        DWORD need = 0;
        SetupDiGetDeviceInterfaceDetailA(devices, &device, nullptr, 0, &need, nullptr);
        std::vector<char> room(need);
        auto detail = reinterpret_cast<SP_DEVICE_INTERFACE_DETAIL_DATA_A *>(room.data());
        detail->cbSize = sizeof *detail;
        if (SetupDiGetDeviceInterfaceDetailA(devices, &device, detail, need, nullptr, nullptr))
            h = CreateFileA(detail->DevicePath, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    }
    if (devices != INVALID_HANDLE_VALUE) SetupDiDestroyDeviceInfoList(devices);
    return h;
}

static Battery battery() {
    SYSTEM_POWER_STATUS power;
    GetSystemPowerStatus(&power);
    Battery b{};
    b.plugged = power.ACLineStatus == 1;
    HANDLE h = power.BatteryFlag == 128 || power.BatteryFlag == 255 ? INVALID_HANDLE_VALUE : open_battery();
    if (h != INVALID_HANDLE_VALUE) {
        BATTERY_QUERY_INFORMATION query = {};
        DWORD wait = 0, out;
        if (DeviceIoControl(h, IOCTL_BATTERY_QUERY_TAG, &wait, sizeof wait, &query.BatteryTag, sizeof query.BatteryTag,
                            &out, nullptr) && query.BatteryTag) {
            BATTERY_INFORMATION info;
            query.InformationLevel = BatteryInformation;
            BATTERY_WAIT_STATUS wanted = {};
            wanted.BatteryTag = query.BatteryTag;
            BATTERY_STATUS status;
            if (DeviceIoControl(h, IOCTL_BATTERY_QUERY_INFORMATION, &query, sizeof query, &info, sizeof info, &out, nullptr)
                && DeviceIoControl(h, IOCTL_BATTERY_QUERY_STATUS, &wanted, sizeof wanted, &status, sizeof status, &out, nullptr)) {
                b.present = true;
                b.full = info.FullChargedCapacity / 1000.0, b.design = info.DesignedCapacity / 1000.0;
                b.now = status.Capacity / 1000.0, b.power = (LONG)status.Rate / 1000.0;
                b.health = b.full / b.design * 100;
            }
        }
        CloseHandle(h);
    }
    b.charge = b.present ? power.BatteryLifePercent : 0;
    b.charging = b.present && ((power.BatteryFlag & 8) || b.power > 0);
    b.minutes = b.present && !b.plugged && power.BatteryLifeTime != (DWORD)-1 ? power.BatteryLifeTime / 60 : 0;
    return b;
}

struct Network { bool connected; std::string name, type; double link, down, up, received, sent; };

static Network network() {
    static double at = 0;
    static ULONG64 in = 0, out = 0;
    static ULONG index = 0;
    Network n{};
    DWORD best = 0;
    if (GetBestInterface(htonl(0x01010101), &best) != NO_ERROR) return n;
    MIB_IF_ROW2 row = {};
    row.InterfaceIndex = best;
    if (GetIfEntry2(&row) != NO_ERROR || row.OperStatus != IfOperStatusUp) return n;
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    double now = double(t.QuadPart) / f.QuadPart;
    if (index != best || at == 0) {
        index = best, in = row.InOctets, out = row.OutOctets, at = now;
        Sleep(250);
        GetIfEntry2(&row);
        QueryPerformanceCounter(&t);
        now = double(t.QuadPart) / f.QuadPart;
    }
    double took = now - at;
    n = { true, narrow(row.Description), row.Type == IF_TYPE_IEEE80211 ? "Wi-Fi" : row.Type == IF_TYPE_ETHERNET_CSMACD
          ? "Ethernet" : "other", row.ReceiveLinkSpeed / 1e6, (row.InOctets - in) * 8 / 1e6 / took,
          (row.OutOctets - out) * 8 / 1e6 / took, row.InOctets / GB, row.OutOctets / GB };
    in = row.InOctets, out = row.OutOctets, at = now;
    return n;
}

struct Program { std::string name; long long id; double memory, processor; };

struct ProcessHead {   // (the start of SYSTEM_PROCESS_INFORMATION)
    ULONG next, threads;
    LARGE_INTEGER private_set;
    ULONG hard_faults, threads_most;
    ULONGLONG cycles;
    LARGE_INTEGER created, user, kernel;
    UNICODE_STRING name;
    LONG priority;
    HANDLE id, parent;
};

static std::vector<Program> programs() {
    static std::vector<std::pair<ULONG_PTR, std::pair<LONGLONG, LONGLONG>>> before;   // id -> (created, busy)
    static double at = 0;
    auto snapshot = [] {
        std::vector<char> room(1 << 20);
        ULONG need = 0;
        while (NtQuerySystemInformation(SystemProcessInformation, room.data(), (ULONG)room.size(), &need) < 0)
            room.resize(need + (1 << 16));
        return room;
    };
    auto now_seconds = [] {
        LARGE_INTEGER f, t;
        QueryPerformanceFrequency(&f), QueryPerformanceCounter(&t);
        return double(t.QuadPart) / f.QuadPart;
    };
    if (at == 0) {
        auto room = snapshot();
        for (char *p = room.data();; p += ((ProcessHead *)p)->next) {
            auto h = (ProcessHead *)p;
            before.push_back({ (ULONG_PTR)h->id, { h->created.QuadPart, h->user.QuadPart + h->kernel.QuadPart } });
            if (!h->next) break;
        }
        std::sort(before.begin(), before.end());
        at = now_seconds();
        Sleep(250);
    }
    auto room = snapshot();
    double now = now_seconds(), took = now - at, threads = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    std::vector<Program> found;
    std::vector<std::pair<ULONG_PTR, std::pair<LONGLONG, LONGLONG>>> after;
    for (char *p = room.data();; p += ((ProcessHead *)p)->next) {
        auto h = (ProcessHead *)p;
        LONGLONG busy = h->user.QuadPart + h->kernel.QuadPart;
        after.push_back({ (ULONG_PTR)h->id, { h->created.QuadPart, busy } });
        if (h->id) {
            auto was = std::lower_bound(before.begin(), before.end(), std::make_pair((ULONG_PTR)h->id,
                                        std::make_pair(LLONG_MIN, LLONG_MIN)));
            double used = was != before.end() && was->first == (ULONG_PTR)h->id && was->second.first == h->created.QuadPart
                          ? double(busy - was->second.second) : 0;
            found.push_back({ h->name.Length ? narrow(h->name.Buffer, h->name.Length / 2) : "System",
                              (long long)(ULONG_PTR)h->id, h->private_set.QuadPart / MB,
                              std::max(0.0, used / 1e7 / took / threads * 100) });
        }
        if (!h->next) break;
    }
    std::sort(found.begin(), found.end(), [](auto &a, auto &b) { return a.memory > b.memory; });
    std::sort(after.begin(), after.end());
    before = std::move(after), at = now;
    return found;
}

// --- NVIDIA's management library --------------------------------------------------------------------------------

typedef struct nvmlDevice *Card;
struct Nv {
    bool ready = false;
    int (*count)(unsigned *), (*card)(unsigned, Card *), (*name)(Card, char *, unsigned), (*driver)(char *, unsigned);
    int (*usage)(Card, unsigned *), (*memory)(Card, unsigned long long *), (*temperature)(Card, int, unsigned *);
    int (*power)(Card, unsigned *), (*limit)(Card, unsigned *), (*clock)(Card, int, unsigned *);
    int (*highest)(Card, int, unsigned *), (*state)(Card, int *), (*reasons)(Card, unsigned long long *);
    Nv() {
        HMODULE l = LoadLibraryExA("nvml.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
        if (!l) return;
        auto init = (int (*)(void))GetProcAddress(l, "nvmlInit_v2");
        *(FARPROC *)&count = GetProcAddress(l, "nvmlDeviceGetCount_v2");
        *(FARPROC *)&card = GetProcAddress(l, "nvmlDeviceGetHandleByIndex_v2");
        *(FARPROC *)&name = GetProcAddress(l, "nvmlDeviceGetName");
        *(FARPROC *)&driver = GetProcAddress(l, "nvmlSystemGetDriverVersion");
        *(FARPROC *)&usage = GetProcAddress(l, "nvmlDeviceGetUtilizationRates");
        *(FARPROC *)&memory = GetProcAddress(l, "nvmlDeviceGetMemoryInfo");
        *(FARPROC *)&temperature = GetProcAddress(l, "nvmlDeviceGetTemperature");
        *(FARPROC *)&power = GetProcAddress(l, "nvmlDeviceGetPowerUsage");
        *(FARPROC *)&limit = GetProcAddress(l, "nvmlDeviceGetEnforcedPowerLimit");
        *(FARPROC *)&clock = GetProcAddress(l, "nvmlDeviceGetClockInfo");
        *(FARPROC *)&highest = GetProcAddress(l, "nvmlDeviceGetMaxClockInfo");
        *(FARPROC *)&state = GetProcAddress(l, "nvmlDeviceGetPerformanceState");
        *(FARPROC *)&reasons = GetProcAddress(l, "nvmlDeviceGetCurrentClocksThrottleReasons");
        ready = init && init() == 0;
    }
};

struct GraphicsCard { std::string name, driver, limited; double usage, activity, temperature, total, used, free, power,
                      limit, clock, memory_clock, highest; long long state; };

static std::vector<GraphicsCard> graphics_cards() {
    static Nv nv;
    std::vector<GraphicsCard> found;
    unsigned count = 0;
    if (!nv.ready || nv.count(&count)) return found;
    for (unsigned i = 0; i < count; i++) {
        Card c;
        if (nv.card(i, &c)) continue;
        char name[96] = "", driver[96] = "";
        unsigned use[2] = {}, t = 0, mw = 0, lim = 0, clock = 0, mclock = 0, top = 0;
        unsigned long long mem[3] = {}, why = 0;
        int state = 0;
        nv.name(c, name, sizeof name), nv.driver(driver, sizeof driver), nv.usage(c, use), nv.memory(c, mem);
        nv.temperature(c, 0, &t), nv.power(c, &mw), nv.limit(c, &lim), nv.clock(c, 0, &clock), nv.clock(c, 2, &mclock);
        nv.highest(c, 0, &top), nv.state(c, &state), nv.reasons(c, &why);
        const char *limited = why & 0x60 ? "temperature" : why & 0x80 ? "power supply" : why & 0x08
                              ? "temperature or power supply" : why & 0x04 ? "power limit" : why & 0x102 ? "clock setting"
                              : why & 0x10 ? "sync boost" : why & 0x01 ? "nothing to do" : why ? "a reason NVIDIA doesn't name"
                              : "nothing";
        found.push_back({ name, driver, limited, double(use[0]), double(use[1]), double(t), mem[0] / GB, mem[2] / GB,
                          mem[1] / GB, mw / 1000.0, lim / 1000.0, double(clock), double(mclock), double(top), state });
    }
    return found;
}

// --- temperatures -----------------------------------------------------------------------------------------------

struct Temperature { std::string name; double degrees; bool readable; std::string why; };

static std::vector<Temperature> temperatures() {
    std::vector<Temperature> found;
    {
        static Query zones({ L"\\Thermal Zone Information(*)\\High Precision Temperature" }, false);  // (once)
        PdhCollectQueryData(zones.query);
        auto each = zones.each(0);
        for (auto &[name, value] : each) found.push_back({ "thermal zone " + narrow(name.c_str()), value / 10 - 273.15, true, "" });
        if (each.empty()) found.push_back({ "processor", 0, false, "Windows gives no program this computer's processor temperature." });
    }
    for (auto &card : graphics_cards()) found.push_back({ "graphics card (" + card.name + ")", card.temperature, true, "" });
    for (int disk = 0; disk < 32; disk++) {
        char path[32];
        snprintf(path, sizeof path, "\\\\.\\PhysicalDrive%d", disk);
        HANDLE h = CreateFileA(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr);
        if (h == INVALID_HANDLE_VALUE) continue;
        char buffer[1024];
        DWORD out;
        STORAGE_PROPERTY_QUERY t = { StorageDeviceTemperatureProperty, PropertyStandardQuery };
        bool read = DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &t, sizeof t, buffer, sizeof buffer, &out, nullptr)
                    && ((STORAGE_TEMPERATURE_DATA_DESCRIPTOR *)buffer)->InfoCount > 0;
        std::string model;
        STORAGE_PROPERTY_QUERY d = { StorageDeviceProperty, PropertyStandardQuery };
        char described[1024];
        if (DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &d, sizeof d, described, sizeof described, &out, nullptr)) {
            auto dd = reinterpret_cast<STORAGE_DEVICE_DESCRIPTOR *>(described);
            if (dd->ProductIdOffset && dd->ProductIdOffset < out) model = trimmed(described + dd->ProductIdOffset);
        }
        std::string letters;   // (the letters on this disk)
        DWORD drives = GetLogicalDrives();
        for (int i = 0; i < 26; i++) {
            char root[4] = { char('A' + i), ':', '\\', 0 };
            int solid;
            std::string unused;
            if ((drives & (1u << i)) && GetDriveTypeA(root) == DRIVE_FIXED && disk_of(root[0], solid, unused) == disk)
                letters += (letters.empty() ? "" : " and ") + std::string(root, 2);
        }
        found.push_back({ "drive " + letters + " (" + model + ")",
                          read ? ((STORAGE_TEMPERATURE_DATA_DESCRIPTOR *)buffer)->TemperatureInfo[0].Temperature : 0.0,
                          read, read ? "" : "This drive doesn't give Windows its temperature." });
        CloseHandle(h);
    }
    static bool no_sensor = false;   // (a battery without one takes milliseconds to say so: ask once)
    HANDLE h = no_sensor ? INVALID_HANDLE_VALUE : open_battery();
    if (no_sensor) found.push_back({ "battery", 0, false, "The battery doesn't give it." });
    if (h != INVALID_HANDLE_VALUE) {
        BATTERY_QUERY_INFORMATION query = {};
        DWORD wait = 0, out;
        ULONG tenths = 0;
        bool read = false;
        if (DeviceIoControl(h, IOCTL_BATTERY_QUERY_TAG, &wait, sizeof wait, &query.BatteryTag, sizeof query.BatteryTag,
                            &out, nullptr) && query.BatteryTag) {
            query.InformationLevel = BatteryTemperature;
            read = DeviceIoControl(h, IOCTL_BATTERY_QUERY_INFORMATION, &query, sizeof query, &tenths, sizeof tenths,
                                   &out, nullptr) && tenths > 0;
            if (!read && GetLastError() == ERROR_INVALID_FUNCTION) no_sensor = true;
        }
        found.push_back({ "battery", read ? tenths / 10.0 - 273.15 : 0, read, read ? "" : "The battery doesn't give it." });
        CloseHandle(h);
    }
    return found;
}

template <typename Read> static double each(Read read) {   // milliseconds for one reading, over 200
    LARGE_INTEGER f, a, b;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&a);
    for (int round = 0; round < 200; round++) read();
    QueryPerformanceCounter(&b);
    return double(b.QuadPart - a.QuadPart) / f.QuadPart * 1000 / 200;
}

int main() {
    // (the first reading of each kind waits a quarter of a second to have something to measure: not timed)
    Processor p = processor();
    Memory m = memory();
    std::vector<Drive> d = drives();
    Battery b = battery();
    Network n = network();
    std::vector<GraphicsCard> cards = graphics_cards();
    std::vector<Program> r = programs();
    std::vector<Temperature> t = temperatures();
    printf("processor %.15g\n", each([&] { p = processor(); }));
    printf("memory %.15g\n", each([&] { m = memory(); }));
    printf("drives %.15g\n", each([&] { d = drives(); }));
    printf("battery %.15g\n", each([&] { b = battery(); }));
    printf("network %.15g\n", each([&] { n = network(); }));
    printf("graphics_card %.15g\n", each([&] { cards = graphics_cards(); }));
    printf("running_programs %.15g\n", each([&] { r = programs(); }));
    printf("temperatures %.15g\n", each([&] { t = temperatures(); }));
    printf("%lld\n%.15g\n%zu\n%zu\n%zu\n", p.threads, m.total, d.size(), cards.size(), t.size());
    return 0;
}
