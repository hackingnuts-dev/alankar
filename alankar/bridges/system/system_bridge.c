/* The system and device pillar's side of a program: readings of the computer it runs on, through Windows' own
   functions, as an ordinary program may make them (no administrator rights, no drivers). Each is one bridge call:
       int alk_sys_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Records are made with alloc, a field in each 8 bytes (text as char *, decimals as double bits, yes/no as 0 or 1),
   and lists as {length, capacity, items}.

   Usages and speeds (the processor's, the drives', the network's, each running program's) are measured since the
   previous reading of the same kind in the same thread; a thread's first reading measures over a quarter of a
   second. Sizes are in GB as Windows shows them (1024 x 1024 x 1024 bytes), speeds of drives in MB a second (1024 x
   1024 bytes), of the network in megabits a second (a million bits). */

#define WIN32_LEAN_AND_MEAN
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
#include <devguid.h>
#include <ntddstor.h>
#include <powrprof.h>

#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*Alloc)(int64_t);

#define GB (1024.0 * 1024.0 * 1024.0)
#define MB (1024.0 * 1024.0)
#define FIRST_WAIT 250   /* milliseconds: what a thread's first reading of a usage or speed measures over */

/* --- giving answers ------------------------------------------------------------------------------------------- */

typedef struct { int64_t length, capacity; int64_t *items; } List;

static int64_t bits(double d) {
    int64_t b;
    memcpy(&b, &d, 8);
    return b;
}

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

static int64_t text_field(const char *s, Alloc alloc) { return (int64_t)(intptr_t)text(s, alloc); }

/* UTF-16 (as Windows gives names) to UTF-8, into a buffer */
static void utf8(const wchar_t *w, int length, char *out, int size) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w, length, out, size - 1, NULL, NULL);
    out[n > 0 ? n : 0] = 0;
}

static int64_t *record(int fields, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(fields * 8);
    memset(r, 0, fields * 8);
    return r;
}

static List *list(int64_t capacity, Alloc alloc) {
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = capacity > 0 ? capacity : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    return l;
}

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[600];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text(said, alloc);
    return 1;
}

static void trim(char *s) {
    char *start = s;
    while (*start == ' ') start++;
    memmove(s, start, strlen(start) + 1);
    size_t n = strlen(s);
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\t')) s[--n] = 0;
}

static double seconds_now(void) {
    static LARGE_INTEGER frequency;
    LARGE_INTEGER now;
    if (!frequency.QuadPart) QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&now);
    return (double)now.QuadPart / (double)frequency.QuadPart;
}

/* --- counters (PDH): one query of a few counters, kept between readings -------------------------------------- */

typedef struct {
    PDH_HQUERY query;
    PDH_HCOUNTER counter[4];
    int ready;
} Counters;

static int counters_open(Counters *c, const char **paths, int n) {
    if (c->ready) return 1;
    if (PdhOpenQueryW(NULL, 0, &c->query) != ERROR_SUCCESS) return 0;
    for (int i = 0; i < n; i++) {
        wchar_t wide[200];
        MultiByteToWideChar(CP_UTF8, 0, paths[i], -1, wide, 200);
        if (PdhAddEnglishCounterW(c->query, wide, 0, &c->counter[i]) != ERROR_SUCCESS) {
            PdhCloseQuery(c->query);
            return 0;
        }
    }
    PdhCollectQueryData(c->query);
    Sleep(FIRST_WAIT);
    c->ready = 1;
    return 1;
}

/* a query of a few counters that are read as they are, not measured over time (temperatures) */
static int counters_open_now(Counters *c, const char **paths, int n) {
    if (PdhOpenQueryW(NULL, 0, &c->query) != ERROR_SUCCESS) return 0;
    for (int i = 0; i < n; i++) {
        wchar_t wide[200];
        MultiByteToWideChar(CP_UTF8, 0, paths[i], -1, wide, 200);
        if (PdhAddEnglishCounterW(c->query, wide, 0, &c->counter[i]) != ERROR_SUCCESS) {
            PdhCloseQuery(c->query);
            return 0;
        }
    }
    PdhCollectQueryData(c->query);
    return 1;
}

/* every instance of a counter: names and values (the caller frees them) */
static PDH_FMT_COUNTERVALUE_ITEM_W *instances(PDH_HCOUNTER counter, DWORD *count) {
    DWORD size = 0;
    *count = 0;
    if (PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, &size, count, NULL) != (PDH_STATUS)PDH_MORE_DATA)
        return NULL;
    PDH_FMT_COUNTERVALUE_ITEM_W *items = (PDH_FMT_COUNTERVALUE_ITEM_W *)malloc(size);
    if (PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, &size, count, items) != ERROR_SUCCESS) {
        free(items);
        *count = 0;
        return NULL;
    }
    return items;
}

static double single(PDH_HCOUNTER counter) {
    PDH_FMT_COUNTERVALUE value;
    if (PdhGetFormattedCounterValue(counter, PDH_FMT_DOUBLE, NULL, &value) != ERROR_SUCCESS) return 0;
    return value.doubleValue;
}

/* --- what each thread keeps between readings ----------------------------------------------------------------- */

typedef struct { uintptr_t id; int64_t created, busy; } ProgramTime;

typedef struct {
    Counters processor, disks;
    /* the thermal zones' counters (opened once: opening them takes several milliseconds) */
    Counters zones;
    int zones_tried;
    /* the network: the counts at the last reading */
    double network_at;
    uint64_t network_in, network_out;
    ULONG network_index;
    /* running programs: each one's processor time at the last reading, sorted by id */
    ProgramTime *programs;
    int64_t program_count;
    double programs_at;
} State;

static __declspec(thread) State state;

/* --- the processor ------------------------------------------------------------------------------------------- */

static void processor_name(char *out, DWORD size) {
    out[0] = 0;
    if (RegGetValueA(HKEY_LOCAL_MACHINE, "HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0", "ProcessorNameString",
                     RRF_RT_REG_SZ, NULL, out, &size) != ERROR_SUCCESS)
        strcpy(out, "a processor");
    trim(out);
}

static int64_t physical_cores(void) {
    DWORD size = 0;
    GetLogicalProcessorInformationEx(RelationProcessorCore, NULL, &size);
    char *buffer = (char *)malloc(size);
    int64_t cores = 0;
    if (GetLogicalProcessorInformationEx(RelationProcessorCore, (SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX *)buffer, &size)) {
        for (DWORD at = 0; at < size;) {
            SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX *info = (SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX *)(buffer + at);
            cores++;
            at += info->Size;
        }
    }
    free(buffer);
    return cores;
}

typedef struct { int group, number; double usage; } Core;

static int by_core(const void *a, const void *b) {
    const Core *x = (const Core *)a, *y = (const Core *)b;
    return x->group != y->group ? x->group - y->group : x->number - y->number;
}

/* The processor's base speed in MHz: the average of each thread's, as Windows' power manager gives them (it is
   the same on battery as plugged in, where the "Processor Frequency" counter isn't). Worked out once. */
typedef struct { ULONG number, max_mhz, current_mhz, limit_mhz, max_idle_state, current_idle_state; } PowerOfCore;

static double base_mhz(void) {
    static volatile LONG done;
    static double found;
    if (!done) {
        DWORD threads = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
        PowerOfCore *each = (PowerOfCore *)calloc(threads ? threads : 1, sizeof(PowerOfCore));
        double sum = 0;
        if (each && CallNtPowerInformation(ProcessorInformation, NULL, 0, each, threads * sizeof(PowerOfCore)) == 0)
            for (DWORD i = 0; i < threads; i++) sum += each[i].max_mhz;
        free(each);
        found = threads ? sum / threads : 0;
        done = 1;
    }
    return found;
}

/* record: name, cores, threads, usage (%), speed (GHz, now), base speed (GHz), core usage (list of %, one for each
   thread the processor runs at once). As Task Manager shows them: the speeds are the average of the cores' (on a
   processor with fast and efficient cores, such as 2.7 and 2.1 GHz, the base speed is between them). */
__declspec(dllexport) int alk_sys_processor(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    static const char *paths[] = { "\\Processor Information(*)\\% Processor Utility",
                                   "\\Processor Information(_Total)\\% Processor Performance",
                                   "\\Processor Information(_Total)\\Processor Frequency" };
    if (!counters_open(&state.processor, paths, 3))
        return fail(problem, alloc, "Windows didn't give the processor's usage: its performance counters are off.");
    PdhCollectQueryData(state.processor.query);
    DWORD count;
    PDH_FMT_COUNTERVALUE_ITEM_W *items = instances(state.processor.counter[0], &count);
    Core *cores = (Core *)malloc((count ? count : 1) * sizeof(Core));
    int n = 0;
    double total = 0;
    for (DWORD i = 0; i < count; i++) {
        double usage = items[i].FmtValue.doubleValue;
        usage = usage < 0 ? 0 : usage > 100 ? 100 : usage;   /* (it counts boosting above the base speed past 100) */
        if (wcscmp(items[i].szName, L"_Total") == 0) {
            total = usage;
            continue;
        }
        int group, number;
        if (wcschr(items[i].szName, L'_') || swscanf(items[i].szName, L"%d,%d", &group, &number) != 2) continue;
        cores[n].group = group, cores[n].number = number, cores[n].usage = usage;
        n++;
    }
    free(items);
    qsort(cores, n, sizeof(Core), by_core);
    /* the speed now, as Task Manager works it out: the "Processor Frequency" counter (lower on battery) times
       "% Processor Performance" */
    double performance = single(state.processor.counter[1]), frequency = single(state.processor.counter[2]);
    double base = base_mhz();
    if (base <= 0) base = frequency;
    List *each = list(n, alloc);
    for (int i = 0; i < n; i++) each->items[each->length++] = bits(cores[i].usage);
    free(cores);
    char name[256];
    processor_name(name, sizeof name);
    int64_t *r = record(7, alloc);
    r[0] = text_field(name, alloc);
    r[1] = physical_cores();
    r[2] = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    r[3] = bits(total);
    r[4] = bits(frequency * performance / 100 / 1000);
    r[5] = bits(base / 1000);
    r[6] = (int64_t)(intptr_t)each;
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

/* --- memory ---------------------------------------------------------------------------------------------------- */

/* record: total, used, free (GB), usage (%) */
__declspec(dllexport) int alk_sys_memory(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    MEMORYSTATUSEX m = { sizeof m };
    if (!GlobalMemoryStatusEx(&m)) return fail(problem, alloc, "Windows didn't say how much memory there is.");
    int64_t *r = record(4, alloc);
    double total = m.ullTotalPhys / GB, free_now = m.ullAvailPhys / GB;
    r[0] = bits(total);
    r[1] = bits(total - free_now);
    r[2] = bits(free_now);
    r[3] = bits(total > 0 ? (total - free_now) / total * 100 : 0);
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

/* --- drives ---------------------------------------------------------------------------------------------------- */

/* the physical disk a drive letter is on (or -1), and whether it is solid state, and its model */
static int disk_of(char letter, int *solid, char *model, size_t size) {
    char path[32];
    snprintf(path, sizeof path, "\\\\.\\%c:", letter);
    HANDLE volume = CreateFileA(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    if (volume == INVALID_HANDLE_VALUE) return -1;
    union { VOLUME_DISK_EXTENTS extents; char room[1024]; } got;   /* (room for a volume over several disks) */
    DWORD out;
    BOOL ok = DeviceIoControl(volume, IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS, NULL, 0, &got, sizeof got, &out, NULL);
    CloseHandle(volume);
    if (!ok || got.extents.NumberOfDiskExtents < 1) return -1;
    int disk = (int)got.extents.Extents[0].DiskNumber;
    snprintf(path, sizeof path, "\\\\.\\PhysicalDrive%d", disk);
    HANDLE h = CreateFileA(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    *solid = -1;
    model[0] = 0;
    if (h != INVALID_HANDLE_VALUE) {
        STORAGE_PROPERTY_QUERY q = { StorageDeviceSeekPenaltyProperty, PropertyStandardQuery };
        DEVICE_SEEK_PENALTY_DESCRIPTOR seek;
        if (DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &q, sizeof q, &seek, sizeof seek, &out, NULL))
            *solid = !seek.IncursSeekPenalty;
        char buffer[1024];
        STORAGE_PROPERTY_QUERY d = { StorageDeviceProperty, PropertyStandardQuery };
        if (DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &d, sizeof d, buffer, sizeof buffer, &out, NULL)) {
            STORAGE_DEVICE_DESCRIPTOR *dd = (STORAGE_DEVICE_DESCRIPTOR *)buffer;
            if (dd->ProductIdOffset && dd->ProductIdOffset < out) {
                snprintf(model, size, "%s", buffer + dd->ProductIdOffset);
                trim(model);
            }
        }
        CloseHandle(h);
    }
    return disk;
}

/* list of records: name ("C:"), label, type (SSD, hard disk, removable, CD or DVD, RAM disk), model, total, free
   (GB), usage (%), read speed, write speed (MB a second). Drives on this computer that are ready (not network
   drives: a disconnected one can keep a program waiting). */
__declspec(dllexport) int alk_sys_drives(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    static const char *paths[] = { "\\PhysicalDisk(*)\\Disk Read Bytes/sec", "\\PhysicalDisk(*)\\Disk Write Bytes/sec" };
    int counted = counters_open(&state.disks, paths, 2);
    DWORD reads = 0, writes = 0;
    PDH_FMT_COUNTERVALUE_ITEM_W *read_items = NULL, *write_items = NULL;
    if (counted) {
        PdhCollectQueryData(state.disks.query);
        read_items = instances(state.disks.counter[0], &reads);
        write_items = instances(state.disks.counter[1], &writes);
    }
    UINT before = SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
    DWORD letters = GetLogicalDrives();
    List *found = list(26, alloc);
    for (int i = 0; i < 26; i++) {
        if (!(letters & (1u << i))) continue;
        char root[4] = { (char)('A' + i), ':', '\\', 0 };
        UINT type = GetDriveTypeA(root);
        if (type == DRIVE_REMOTE || type == DRIVE_NO_ROOT_DIR || type == DRIVE_UNKNOWN) continue;
        ULARGE_INTEGER free_bytes, total_bytes;
        if (!GetDiskFreeSpaceExA(root, NULL, &total_bytes, &free_bytes)) continue;   /* (not ready: an empty card) */
        char label[MAX_PATH + 1] = "";
        GetVolumeInformationA(root, label, sizeof label, NULL, NULL, NULL, NULL, 0);
        int solid = -1;
        char model[256] = "";
        int disk = (type == DRIVE_FIXED || type == DRIVE_REMOVABLE) ? disk_of(root[0], &solid, model, sizeof model) : -1;
        const char *kind = type == DRIVE_CDROM ? "CD or DVD" : type == DRIVE_RAMDISK ? "RAM disk"
                         : type == DRIVE_REMOVABLE ? "removable" : solid == 1 ? "SSD" : solid == 0 ? "hard disk" : "drive";
        double read = 0, write = 0;
        for (DWORD k = 0; disk >= 0 && k < reads; k++)
            if (_wtoi(read_items[k].szName) == disk && iswdigit(read_items[k].szName[0])) read = read_items[k].FmtValue.doubleValue;
        for (DWORD k = 0; disk >= 0 && k < writes; k++)
            if (_wtoi(write_items[k].szName) == disk && iswdigit(write_items[k].szName[0])) write = write_items[k].FmtValue.doubleValue;
        int64_t *r = record(9, alloc);
        char name[3] = { root[0], ':', 0 };
        double total = total_bytes.QuadPart / GB, free_now = free_bytes.QuadPart / GB;
        r[0] = text_field(name, alloc);
        r[1] = text_field(label, alloc);
        r[2] = text_field(kind, alloc);
        r[3] = text_field(model, alloc);
        r[4] = bits(total);
        r[5] = bits(free_now);
        r[6] = bits(total > 0 ? (total - free_now) / total * 100 : 0);
        r[7] = bits(read / MB);
        r[8] = bits(write / MB);
        found->items[found->length++] = (int64_t)(intptr_t)r;
    }
    SetErrorMode(before);
    free(read_items);
    free(write_items);
    *answer = (int64_t)(intptr_t)found;
    return 0;
}

/* --- the battery and power ------------------------------------------------------------------------------------ */

static const GUID BATTERY_DEVICES = { 0x72631e54, 0x78a4, 0x11d0, { 0xbc, 0xf7, 0x00, 0xaa, 0x00, 0xb7, 0xb3, 0x2a } };

/* the first battery's capacities (mWh) and rate (mW; less than 0 while it runs the computer); 0 if there is none */
static int battery_details(ULONG *now, ULONG *full, ULONG *design, LONG *rate) {
    HDEVINFO devices = SetupDiGetClassDevsA(&BATTERY_DEVICES, NULL, NULL, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (devices == INVALID_HANDLE_VALUE) return 0;
    SP_DEVICE_INTERFACE_DATA device = { sizeof device };
    int found = 0;
    if (SetupDiEnumDeviceInterfaces(devices, NULL, &BATTERY_DEVICES, 0, &device)) {
        DWORD need = 0;
        SetupDiGetDeviceInterfaceDetailA(devices, &device, NULL, 0, &need, NULL);
        SP_DEVICE_INTERFACE_DETAIL_DATA_A *detail = (SP_DEVICE_INTERFACE_DETAIL_DATA_A *)malloc(need);
        detail->cbSize = sizeof *detail;
        if (SetupDiGetDeviceInterfaceDetailA(devices, &device, detail, need, NULL, NULL)) {
            HANDLE h = CreateFileA(detail->DevicePath, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                   NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
            if (h != INVALID_HANDLE_VALUE) {
                BATTERY_QUERY_INFORMATION query = { 0 };
                DWORD wait = 0, out;
                if (DeviceIoControl(h, IOCTL_BATTERY_QUERY_TAG, &wait, sizeof wait, &query.BatteryTag,
                                    sizeof query.BatteryTag, &out, NULL) && query.BatteryTag) {
                    BATTERY_INFORMATION info;
                    query.InformationLevel = BatteryInformation;
                    if (DeviceIoControl(h, IOCTL_BATTERY_QUERY_INFORMATION, &query, sizeof query, &info, sizeof info,
                                        &out, NULL)) {
                        *full = info.FullChargedCapacity, *design = info.DesignedCapacity;
                        BATTERY_WAIT_STATUS status_wanted = { 0 };
                        status_wanted.BatteryTag = query.BatteryTag;
                        BATTERY_STATUS status;
                        if (DeviceIoControl(h, IOCTL_BATTERY_QUERY_STATUS, &status_wanted, sizeof status_wanted,
                                            &status, sizeof status, &out, NULL)) {
                            *now = status.Capacity == BATTERY_UNKNOWN_CAPACITY ? 0 : status.Capacity;
                            *rate = status.Rate == (LONG)BATTERY_UNKNOWN_RATE ? 0 : status.Rate;
                            found = 1;
                        }
                    }
                }
                CloseHandle(h);
            }
        }
        free(detail);
    }
    SetupDiDestroyDeviceInfoList(devices);
    return found;
}

/* record: present, plugged in, charging (yes/no), charge (%), power (watts: more than 0 charging, less than 0
   running the computer), minutes left (on the battery, as Windows works it out; 0 while plugged in or not known),
   capacity, full capacity, design capacity (watt-hours), health (full capacity as a % of what it was made with) */
__declspec(dllexport) int alk_sys_battery(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    SYSTEM_POWER_STATUS power;
    if (!GetSystemPowerStatus(&power)) return fail(problem, alloc, "Windows didn't say how the computer is powered.");
    ULONG now = 0, full = 0, design = 0;
    LONG rate = 0;
    int present = power.BatteryFlag != 128 && power.BatteryFlag != 255 && battery_details(&now, &full, &design, &rate);
    int64_t *r = record(10, alloc);
    r[0] = present;
    r[1] = power.ACLineStatus == 1;
    r[2] = present && ((power.BatteryFlag & 8) != 0 || rate > 0);
    r[3] = bits(present && power.BatteryLifePercent <= 100 ? power.BatteryLifePercent : 0);
    r[4] = bits(rate / 1000.0);
    r[5] = present && power.ACLineStatus != 1 && power.BatteryLifeTime != (DWORD)-1 ? power.BatteryLifeTime / 60 : 0;
    r[6] = bits(now / 1000.0);
    r[7] = bits(full / 1000.0);
    r[8] = bits(design / 1000.0);
    r[9] = bits(design ? (double)full / design * 100 : 0);
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

/* --- the network ----------------------------------------------------------------------------------------------- */

/* record: connected (yes/no), name (the adapter's), type (Wi-Fi, Ethernet, mobile, other), link speed, download,
   upload (megabits a second; download and upload since the last reading), received, sent (GB, since it connected).
   It is the adapter Windows would send to the internet through (worked out from its routes: nothing is sent). */
__declspec(dllexport) int alk_sys_network(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    int64_t *r = record(8, alloc);
    r[1] = text_field("", alloc);
    r[2] = text_field("", alloc);
    *answer = (int64_t)(intptr_t)r;
    DWORD index = 0;
    IPAddr somewhere = htonl(0x01010101);   /* (1.1.1.1: only Windows' routes are looked at) */
    if (GetBestInterface(somewhere, &index) != NO_ERROR) return 0;
    MIB_IF_ROW2 row;
    memset(&row, 0, sizeof row);
    row.InterfaceIndex = index;
    if (GetIfEntry2(&row) != NO_ERROR || row.OperStatus != IfOperStatusUp) return 0;
    double at = seconds_now();
    if (state.network_index != index || state.network_at == 0) {   /* (a first reading, or another adapter now) */
        state.network_index = index, state.network_in = row.InOctets, state.network_out = row.OutOctets;
        state.network_at = at;
        Sleep(FIRST_WAIT);
        GetIfEntry2(&row);
        at = seconds_now();
    }
    double took = at - state.network_at;
    char name[512];
    utf8(row.Description, -1, name, sizeof name);
    r[0] = 1;
    r[1] = text_field(name, alloc);
    r[2] = text_field(row.Type == IF_TYPE_IEEE80211 ? "Wi-Fi" : row.Type == IF_TYPE_ETHERNET_CSMACD ? "Ethernet"
                      : row.Type == IF_TYPE_WWANPP || row.Type == IF_TYPE_WWANPP2 ? "mobile" : "other", alloc);
    r[3] = bits(row.ReceiveLinkSpeed / 1e6);
    r[4] = bits(took > 0 ? (double)(row.InOctets - state.network_in) * 8 / 1e6 / took : 0);
    r[5] = bits(took > 0 ? (double)(row.OutOctets - state.network_out) * 8 / 1e6 / took : 0);
    r[6] = bits(row.InOctets / GB);
    r[7] = bits(row.OutOctets / GB);
    state.network_in = row.InOctets, state.network_out = row.OutOctets, state.network_at = at;
    return 0;
}

/* --- running programs ------------------------------------------------------------------------------------------ */

/* The start of what Windows gives for each process (SYSTEM_PROCESS_INFORMATION, as winternl.h leaves it hidden). */
typedef struct {
    ULONG NextEntryOffset, NumberOfThreads;
    LARGE_INTEGER WorkingSetPrivateSize;
    ULONG HardFaultCount, NumberOfThreadsHighWatermark;
    ULONGLONG CycleTime;
    LARGE_INTEGER CreateTime, UserTime, KernelTime;
    UNICODE_STRING ImageName;
    LONG BasePriority;
    HANDLE UniqueProcessId, InheritedFromUniqueProcessId;
} Process;

static char *processes(void) {
    ULONG size = 1 << 20;
    for (;;) {
        char *buffer = (char *)malloc(size);
        ULONG need = 0;
        NTSTATUS status = NtQuerySystemInformation(SystemProcessInformation, buffer, size, &need);
        if (status >= 0) return buffer;
        free(buffer);
        if (status != (NTSTATUS)0xC0000004L) return NULL;   /* (not STATUS_INFO_LENGTH_MISMATCH) */
        size = need + (1 << 16);
    }
}

typedef struct { const Process *p; double memory, processor; } Running;

static int by_memory(const void *a, const void *b) {
    const Running *x = (const Running *)a, *y = (const Running *)b;
    return x->memory < y->memory ? 1 : x->memory > y->memory ? -1 : 0;
}

static int by_id(const void *a, const void *b) {
    uintptr_t x = ((const ProgramTime *)a)->id, y = ((const ProgramTime *)b)->id;
    return x < y ? -1 : x > y;
}

/* list of records, the largest first: name, id, memory (MB: its private working set, as Task Manager's Memory
   column shows), processor (% of the whole processor, since the last reading) */
__declspec(dllexport) int alk_sys_programs(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    if (!state.programs_at) {   /* (a first reading: something to measure processor time from) */
        char *first = processes();
        if (first) {
            int64_t n = 0;
            for (const char *at = first;; at += ((const Process *)at)->NextEntryOffset) {
                n++;
                if (!((const Process *)at)->NextEntryOffset) break;
            }
            state.programs = (ProgramTime *)malloc(n * sizeof(ProgramTime));
            state.program_count = 0;
            for (const char *at = first;; at += ((const Process *)at)->NextEntryOffset) {
                const Process *p = (const Process *)at;
                ProgramTime *t = &state.programs[state.program_count++];
                t->id = (uintptr_t)p->UniqueProcessId, t->created = p->CreateTime.QuadPart;
                t->busy = p->UserTime.QuadPart + p->KernelTime.QuadPart;
                if (!p->NextEntryOffset) break;
            }
            qsort(state.programs, state.program_count, sizeof(ProgramTime), by_id);
            free(first);
        }
        state.programs_at = seconds_now();
        Sleep(FIRST_WAIT);
    }
    char *buffer = processes();
    if (!buffer) return fail(problem, alloc, "Windows didn't list the running programs.");
    double at = seconds_now(), took = at - state.programs_at;
    double threads = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    int64_t n = 0;
    for (const char *p = buffer;; p += ((const Process *)p)->NextEntryOffset) {
        n++;
        if (!((const Process *)p)->NextEntryOffset) break;
    }
    Running *running = (Running *)malloc(n * sizeof(Running));
    ProgramTime *now = (ProgramTime *)malloc(n * sizeof(ProgramTime));
    int64_t count = 0, kept = 0;
    for (const char *p = buffer;; p += ((const Process *)p)->NextEntryOffset) {
        const Process *process = (const Process *)p;
        ProgramTime t = { (uintptr_t)process->UniqueProcessId, process->CreateTime.QuadPart,
                          process->UserTime.QuadPart + process->KernelTime.QuadPart };
        now[kept++] = t;
        if (t.id != 0) {   /* (not the System Idle Process: the processor's idle time, not a program) */
            ProgramTime *before = (ProgramTime *)bsearch(&t, state.programs, state.program_count, sizeof(ProgramTime),
                                                         by_id);
            double busy = before && before->created == t.created ? (double)(t.busy - before->busy) : 0;
            running[count].p = process;
            running[count].memory = process->WorkingSetPrivateSize.QuadPart / MB;
            running[count].processor = took > 0 ? busy / 1e7 / took / threads * 100 : 0;   /* (100 ns units) */
            if (running[count].processor < 0) running[count].processor = 0;
            count++;
        }
        if (!process->NextEntryOffset) break;
    }
    qsort(running, count, sizeof(Running), by_memory);
    List *found = list(count, alloc);
    for (int64_t i = 0; i < count; i++) {
        const Process *p = running[i].p;
        char name[600];
        if (p->ImageName.Length) utf8(p->ImageName.Buffer, p->ImageName.Length / 2, name, sizeof name);
        else strcpy(name, "System");
        int64_t *r = record(4, alloc);
        r[0] = text_field(name, alloc);
        r[1] = (int64_t)(uintptr_t)p->UniqueProcessId;
        r[2] = bits(running[i].memory);
        r[3] = bits(running[i].processor);
        found->items[found->length++] = (int64_t)(intptr_t)r;
    }
    free(running);
    free(buffer);
    free(state.programs);
    qsort(now, kept, sizeof(ProgramTime), by_id);
    state.programs = now, state.program_count = kept, state.programs_at = at;
    *answer = (int64_t)(intptr_t)found;
    return 0;
}

/* --- the graphics card (NVIDIA's management library) ----------------------------------------------------------- */

#include "graphics_card.c"

/* --- temperatures and fans ------------------------------------------------------------------------------------- */

#include "heat.c"

/* --- safe changes: the power plan, the power mode and a program's priority, always put back -------------------- */

#include "changes.c"
