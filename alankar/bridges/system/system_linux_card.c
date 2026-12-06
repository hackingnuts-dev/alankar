/* The graphics card on Linux, through NVIDIA's management library (NVML: libnvidia-ml.so.1, which NVIDIA's driver
   installs; in WSL, Windows' NVIDIA driver gives Linux one in /usr/lib/wsl/lib), as graphics_card.c does on Windows.
   It is loaded when a program first reads a card, not linked, so a program that reads one still starts on a computer
   without NVIDIA's driver, and says plainly there that there is no card to read. (Loading a library needs a program
   linked with glibc: a program that reads cards, temperatures or fans is; alankar/compiler.py: linux_system_needs.)

   Included in system_linux.c (one piece), which has the helpers (record, list, text_field, bits, fail). */

#ifdef __GLIBC__
#include <dlfcn.h>
#endif

typedef struct nvmlDevice *Card;
typedef struct { unsigned gpu, memory; } NvUsage;
typedef struct { unsigned long long total, free, used; } NvMemory;

enum { NV_OK = 0, NV_NOT_SUPPORTED = 3, NV_TEMPERATURE_GPU = 0, NV_CLOCK_GRAPHICS = 0, NV_CLOCK_MEMORY = 2 };

static struct {
    pthread_once_t once;
    int ready;
    char why[400];   /* (why there is nothing to read, when there isn't) */
    int (*init)(void);
    const char *(*error_text)(int);
    int (*count)(unsigned *);
    int (*card)(unsigned, Card *);
    int (*name)(Card, char *, unsigned);
    int (*driver)(char *, unsigned);
    int (*usage)(Card, NvUsage *);
    int (*memory)(Card, NvMemory *);
    int (*temperature)(Card, int, unsigned *);
    int (*power)(Card, unsigned *);
    int (*power_limit)(Card, unsigned *);
    int (*clock)(Card, int, unsigned *);
    int (*max_clock)(Card, int, unsigned *);
    int (*fan)(Card, unsigned *);
    int (*state)(Card, int *);
    int (*held_back)(Card, unsigned long long *);
} nv = { PTHREAD_ONCE_INIT };

static void nv_load(void) {
#ifdef __GLIBC__
    /* (ALANKAR_NO_NVML: as if there were no NVIDIA driver, for Alankar's own tests) */
    void *library = getenv("ALANKAR_NO_NVML") ? NULL : dlopen("libnvidia-ml.so.1", RTLD_NOW | RTLD_LOCAL);
    if (!library && !getenv("ALANKAR_NO_NVML"))
        library = dlopen("/usr/lib/wsl/lib/libnvidia-ml.so.1", RTLD_NOW | RTLD_LOCAL);   /* (WSL's, if not known) */
    if (!library) {
        strcpy(nv.why, "There is no NVIDIA graphics card to read here: NVIDIA's management library "
                       "(libnvidia-ml.so.1, which comes with NVIDIA's driver) isn't on this computer.");
        return;
    }
#define FIND(field, name) *(void **)&nv.field = dlsym(library, name)
    FIND(init, "nvmlInit_v2");
    FIND(error_text, "nvmlErrorString");
    FIND(count, "nvmlDeviceGetCount_v2");
    FIND(card, "nvmlDeviceGetHandleByIndex_v2");
    FIND(name, "nvmlDeviceGetName");
    FIND(driver, "nvmlSystemGetDriverVersion");
    FIND(usage, "nvmlDeviceGetUtilizationRates");
    FIND(memory, "nvmlDeviceGetMemoryInfo");
    FIND(temperature, "nvmlDeviceGetTemperature");
    FIND(power, "nvmlDeviceGetPowerUsage");
    FIND(power_limit, "nvmlDeviceGetEnforcedPowerLimit");
    FIND(clock, "nvmlDeviceGetClockInfo");
    FIND(max_clock, "nvmlDeviceGetMaxClockInfo");
    FIND(fan, "nvmlDeviceGetFanSpeed");
    FIND(state, "nvmlDeviceGetPerformanceState");
    FIND(held_back, "nvmlDeviceGetCurrentClocksThrottleReasons");
#undef FIND
    if (!nv.init || !nv.count || !nv.card || !nv.name || !nv.usage || !nv.memory || !nv.temperature || !nv.clock) {
        strcpy(nv.why, "NVIDIA's management library (libnvidia-ml.so.1) here is too old to read the graphics card: "
                       "updating NVIDIA's driver brings a new one.");
        return;
    }
    int failed = nv.init();
    if (failed) {
        snprintf(nv.why, sizeof nv.why, "NVIDIA's management library couldn't start: %s (NVIDIA's driver may "
                 "need installing again).", nv.error_text ? nv.error_text(failed) : "it didn't say why");
        return;
    }
    nv.ready = 1;   /* (NVML stays started until the program ends: starting it takes a tenth of a second) */
#else
    strcpy(nv.why, "There is no NVIDIA graphics card to read here: this program was built as one file that "
                   "loads no libraries, and NVIDIA's management library is one. Please report this: Alankar should "
                   "have built it to load them.");
#endif
}

static void nv_start(void) { pthread_once(&nv.once, nv_load); }

static int nv_ready(char **problem, Alloc alloc) {
    nv_start();
    return nv.ready ? 1 : (fail(problem, alloc, "%s", nv.why), 0);
}

/* What is holding the card back, in plain English (NVML's clock reasons, the most telling first). */
static const char *held_back(Card card) {
    unsigned long long reasons = 0;
    if (!nv.held_back || nv.held_back(card, &reasons) != NV_OK) return "not known";
    if (reasons & 0x40ULL) return "temperature";                    /* hardware thermal slowdown */
    if (reasons & 0x20ULL) return "temperature";                    /* the driver's thermal slowdown */
    if (reasons & 0x80ULL) return "power supply";                   /* hardware power brake: the computer's */
    if (reasons & 0x08ULL) return "temperature or power supply";    /* a hardware slowdown NVML doesn't name */
    if (reasons & 0x04ULL) return "power limit";                    /* the driver's power cap */
    if (reasons & 0x102ULL) return "clock setting";                 /* an application's or the display's */
    if (reasons & 0x10ULL) return "sync boost";                     /* kept in step with another card */
    if (reasons & 0x01ULL) return "nothing to do";                  /* idle */
    if (reasons) return "a reason NVIDIA doesn't name";             /* (a bit its documentation doesn't list) */
    return "nothing";
}

/* one card's record, as graphics_card.c gives it on Windows */
static int64_t *card_record(Card card, Alloc alloc) {
    int64_t *r = record(15, alloc);
    char name[96] = "", driver[96] = "";
    nv.name(card, name, sizeof name);
    if (nv.driver) nv.driver(driver, sizeof driver);
    NvUsage usage = { 0 };
    nv.usage(card, &usage);
    NvMemory memory = { 0 };
    nv.memory(card, &memory);
    unsigned temperature = 0, milliwatts = 0, limit = 0, clock = 0, memory_clock = 0, highest = 0;
    int state = -1;
    nv.temperature(card, NV_TEMPERATURE_GPU, &temperature);
    if (nv.power) nv.power(card, &milliwatts);
    if (nv.power_limit) nv.power_limit(card, &limit);
    nv.clock(card, NV_CLOCK_GRAPHICS, &clock);
    nv.clock(card, NV_CLOCK_MEMORY, &memory_clock);
    if (nv.max_clock) nv.max_clock(card, NV_CLOCK_GRAPHICS, &highest);
    if (nv.state) nv.state(card, &state);
    r[0] = text_field(name, alloc);
    r[1] = text_field(driver, alloc);
    r[2] = bits(usage.gpu);
    r[3] = bits(usage.memory);
    r[4] = bits(temperature);
    r[5] = bits(memory.total / GB);
    r[6] = bits(memory.used / GB);
    r[7] = bits(memory.free / GB);
    r[8] = bits(milliwatts / 1000.0);
    r[9] = bits(limit / 1000.0);
    r[10] = bits(clock);
    r[11] = bits(memory_clock);
    r[12] = bits(highest);
    r[13] = state < 0 ? 0 : state;
    r[14] = text_field(held_back(card), alloc);
    return r;
}

/* the first NVIDIA graphics card's record */
__declspec(dllexport) int alk_sys_graphics_card(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    if (!nv_ready(problem, alloc)) return 1;
    unsigned count = 0;
    Card card;
    if (nv.count(&count) != NV_OK || count == 0 || nv.card(0, &card) != NV_OK)
        return fail(problem, alloc, "There is no NVIDIA graphics card to read here: NVIDIA's driver is installed, "
                                    "but it found no card (or it has been turned off).");
    *answer = (int64_t)(intptr_t)card_record(card, alloc);
    return 0;
}

/* every NVIDIA graphics card's record (an empty list where there are none) */
__declspec(dllexport) int alk_sys_graphics_cards(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    nv_start();
    unsigned count = 0;
    if (nv.ready) nv.count(&count);
    List *found = list(count, alloc);
    for (unsigned i = 0; i < count; i++) {
        Card card;
        if (nv.card(i, &card) == NV_OK) found->items[found->length++] = (int64_t)(intptr_t)card_record(card, alloc);
    }
    *answer = (int64_t)(intptr_t)found;
    return 0;
}
