/* The system and device pillar's side of a program built for Linux: the same readings as system_bridge.c gives on
   Windows, with the same meanings and units, read from what Linux shows every program in /proc and /sys (no
   administrator rights, no drivers). Each is one bridge call:
       int alk_sys_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Records are made with alloc, a field in each 8 bytes (text as char *, decimals as double bits, yes/no as 0 or 1),
   and lists as {length, capacity, items}.

       the processor       /proc/stat (usage, each thread's), /proc/cpuinfo (name, cores), cpufreq (speeds)
       memory              /proc/meminfo (MemAvailable is what Windows calls available)
       drives              each disk's file systems (/proc/self/mounts), statvfs, /sys/block, /proc/diskstats
       the battery         /sys/class/power_supply
       the network         the default route (/proc/net/route), /sys/class/net
       running programs    /proc/<id>/stat and statm
       the graphics card   NVIDIA's management library (libnvidia-ml.so.1), loaded when first read, as on Windows
       temperatures, fans  /sys/class/hwmon and /sys/class/thermal (system_linux_heat.c)
       changes             power modes (power-profiles-daemon) and priorities (nice), each put back by a guard
                           (system_linux_changes.c); Linux has no power plans, and says so

   Usages and speeds are measured since the previous reading of the same kind in the same thread; a thread's first
   reading measures over a quarter of a second, as on Windows. Sizes are in GB (1024 x 1024 x 1024 bytes), speeds
   of drives in MB a second (1024 x 1024 bytes), of the network in megabits a second (a million bits). */

#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>   /* (major, minor) */
#include <time.h>
#include <unistd.h>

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

static void add_item(List *l, int64_t item, Alloc alloc) {
    if (l->length == l->capacity) {
        int64_t *more = (int64_t *)alloc(l->capacity * 2 * 8);
        memcpy(more, l->items, l->length * 8);
        l->items = more;
        l->capacity *= 2;
    }
    l->items[l->length++] = item;
}

static void add(List *l, int64_t *item, Alloc alloc) { add_item(l, (int64_t)(intptr_t)item, alloc); }

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[900];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text(said, alloc);
    return 1;
}

static void trim(char *s) {
    char *start = s;
    while (*start == ' ' || *start == '\t') start++;
    memmove(s, start, strlen(start) + 1);
    size_t n = strlen(s);
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\t' || s[n - 1] == '\n' || s[n - 1] == '\r')) s[--n] = 0;
}

static double seconds_now(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return now.tv_sec + now.tv_nsec / 1e9;
}

static void wait_ms(int ms) {
    struct timespec t = { ms / 1000, (long)(ms % 1000) * 1000000L };
    while (nanosleep(&t, &t) == -1 && errno == EINTR) {}
}

/* a small file's text (one of /proc's or /sys's), trimmed; 0 if it can't be read */
static int read_text(const char *path, char *out, size_t size) {
    int f = open(path, O_RDONLY | O_CLOEXEC);
    if (f < 0) return 0;
    ssize_t n, got = 0;
    while (got < (ssize_t)size - 1 && (n = read(f, out + got, size - 1 - got)) > 0) got += n;
    close(f);
    if (got <= 0) return 0;
    out[got] = 0;
    trim(out);
    return 1;
}

static int read_number(const char *path, double *value) {
    char said[64];
    if (!read_text(path, said, sizeof said)) return 0;
    char *end;
    double v = strtod(said, &end);
    if (end == said) return 0;
    *value = v;
    return 1;
}

static int exists(const char *path) {
    struct stat s;
    return stat(path, &s) == 0;
}

/* a whole file of /proc (which can be larger than a page): malloc'd, the caller frees it */
static char *read_all(const char *path) {
    int f = open(path, O_RDONLY | O_CLOEXEC);
    if (f < 0) return NULL;
    size_t size = 1 << 16, got = 0;
    char *buffer = (char *)malloc(size + 1);
    ssize_t n;
    while ((n = read(f, buffer + got, size - got)) > 0) {
        got += n;
        if (got == size) buffer = (char *)realloc(buffer, (size *= 2) + 1);
    }
    close(f);
    buffer[got] = 0;
    return buffer;
}

/* Is this Linux running inside WSL (Windows' own Linux)? Some readings stay with Windows there, and say so. */
static int in_wsl(void) {
    static int known = -1;
    if (known < 0) {
        char said[512] = "";
        read_text("/proc/sys/kernel/osrelease", said, sizeof said);
        for (char *c = said; *c; c++) *c = (char)tolower((unsigned char)*c);
        known = strstr(said, "microsoft") != NULL || strstr(said, "wsl") != NULL;
    }
    return known;
}

/* --- what each thread keeps between readings ----------------------------------------------------------------- */

typedef struct { int64_t id; unsigned long long created, busy; } ProgramTime;
typedef struct { char name[40]; unsigned long long read, written; } DiskCount;

typedef struct {
    /* the processor: each thread's busy and whole time at the last reading ([0] is all of them) */
    unsigned long long *cpu_busy, *cpu_total;
    int cpu_known;
    /* drives: each disk's sectors read and written at the last reading */
    DiskCount *disks;
    int disk_count;
    double disks_at;
    /* the network: the counts at the last reading */
    double network_at;
    unsigned long long network_in, network_out;
    int network_index;
    /* running programs: each one's processor time at the last reading, sorted by id */
    ProgramTime *programs;
    int64_t program_count;
    double programs_at;
} State;

static __thread State state;

/* --- the processor ------------------------------------------------------------------------------------------- */

static int threads_now(void) {
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return n > 0 ? (int)n : 1;
}

/* the value after "key<spaces>:" on a line of /proc/cpuinfo */
static const char *cpuinfo_value(const char *line, const char *key) {
    size_t n = strlen(key);
    if (strncmp(line, key, n) != 0) return NULL;
    const char *at = line + n;
    while (*at == ' ' || *at == '\t') at++;
    if (*at != ':') return NULL;
    at++;
    while (*at == ' ') at++;
    return at;
}

/* name, physical cores and the average "cpu MHz" (/proc/cpuinfo) */
static void cpuinfo(char *name, size_t size, int64_t *cores, double *mhz) {
    char *all = read_all("/proc/cpuinfo");
    name[0] = 0;
    *cores = 0;
    *mhz = 0;
    if (!all) return;
    long long pairs[1024];
    int pair_count = 0, speeds = 0;
    long physical = 0;
    double sum = 0;
    for (char *keep_ = NULL, *line = strtok_r(all, "\n", &keep_); line; line = strtok_r(NULL, "\n", &keep_)) {
        const char *v;
        if (!name[0] && ((v = cpuinfo_value(line, "model name")) || (v = cpuinfo_value(line, "Hardware"))
                         || (v = cpuinfo_value(line, "cpu model")))) {
            snprintf(name, size, "%s", v);
        } else if ((v = cpuinfo_value(line, "physical id"))) {
            physical = strtol(v, NULL, 10);
        } else if ((v = cpuinfo_value(line, "core id"))) {
            long long pair = ((long long)physical << 32) | (strtoll(v, NULL, 10) & 0xffffffffLL);
            int known = 0;
            for (int i = 0; i < pair_count; i++) known |= pairs[i] == pair;
            if (!known && pair_count < 1024) pairs[pair_count++] = pair;
        } else if ((v = cpuinfo_value(line, "cpu MHz"))) {
            sum += strtod(v, NULL), speeds++;
        }
    }
    free(all);
    trim(name);
    *cores = pair_count;
    *mhz = speeds ? sum / speeds : 0;
}

/* each online thread's number (cpu0, cpu1, ...), as /proc/stat lists them; and their times */
typedef struct { int number; unsigned long long busy, total; } CpuTime;

static int cpu_times(CpuTime *each, int most, CpuTime *all) {
    char *stat = read_all("/proc/stat");
    int n = 0;
    if (!stat) return -1;
    for (char *keep_ = NULL, *line = strtok_r(stat, "\n", &keep_); line; line = strtok_r(NULL, "\n", &keep_)) {
        if (strncmp(line, "cpu", 3) != 0) break;
        unsigned long long t[10] = { 0 };
        int number = -1;
        const char *at = line + 3;
        if (*at != ' ') number = (int)strtol(at, (char **)&at, 10);
        sscanf(at, "%llu %llu %llu %llu %llu %llu %llu %llu", &t[0], &t[1], &t[2], &t[3], &t[4], &t[5], &t[6],
               &t[7]);
        unsigned long long total = 0;
        for (int i = 0; i < 8; i++) total += t[i];
        CpuTime c = { number, total - t[3] - t[4], total };   /* (idle and waiting for the disk are idle) */
        if (number < 0) *all = c;
        else if (n < most) each[n++] = c;
    }
    free(stat);
    return n;
}

/* the speeds of each thread from cpufreq (kHz), averaged, in MHz; 0 where Linux has no cpufreq (as in WSL) */
static double cpufreq_mhz(const char *file) {
    double sum = 0;
    int n = 0;
    for (int i = 0; i < 4096; i++) {
        char path[160];
        double khz;
        snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d", i);
        if (!exists(path)) break;
        snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpufreq/%s", i, file);
        if (read_number(path, &khz)) sum += khz, n++;
    }
    return n ? sum / n / 1000 : 0;
}

/* The processor's base speed in MHz, worked out once: each thread's base frequency (Intel's driver gives it), or
   the speed in the processor's name ("@ 3.60GHz"), or, where Linux is told neither (as in WSL), the speed the
   processor is said to run at (cpu MHz), which there is the base speed Windows was given. */
static double base_mhz(const char *name, double cpuinfo_mhz) {
    static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
    static double found;
    pthread_mutex_lock(&lock);
    if (found <= 0) {
        double base = cpufreq_mhz("base_frequency");
        const char *at = strstr(name, "@ ");
        if (base <= 0 && at && strstr(at, "GHz")) base = strtod(at + 2, NULL) * 1000;
        if (base <= 0) base = cpuinfo_mhz;
        found = base;
    }
    double base = found;
    pthread_mutex_unlock(&lock);
    return base;
}

/* record: name, cores, threads, usage (%), speed (GHz, now), base speed (GHz), core usage (list of %, one for each
   thread the processor runs at once) */
__declspec(dllexport) int alk_sys_processor(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    int threads = threads_now(), most = threads + 64;
    CpuTime *now = (CpuTime *)calloc(most, sizeof(CpuTime)), all = { -1, 0, 0 };
    int n = cpu_times(now, most, &all);
    if (n < 0) {
        free(now);
        return fail(problem, alloc, "Linux didn't give the processor's usage: /proc/stat can't be read here.");
    }
    if (!state.cpu_known || state.cpu_known != n + 1) {   /* (a first reading, or threads turned on or off) */
        free(state.cpu_busy), free(state.cpu_total);
        state.cpu_busy = (unsigned long long *)calloc(n + 1, sizeof(unsigned long long));
        state.cpu_total = (unsigned long long *)calloc(n + 1, sizeof(unsigned long long));
        state.cpu_busy[0] = all.busy, state.cpu_total[0] = all.total;
        for (int i = 0; i < n; i++) state.cpu_busy[i + 1] = now[i].busy, state.cpu_total[i + 1] = now[i].total;
        state.cpu_known = n + 1;
        wait_ms(FIRST_WAIT);
        n = cpu_times(now, most, &all);
        if (n + 1 != state.cpu_known) n = state.cpu_known - 1 < n ? state.cpu_known - 1 : n;
    }
    List *each = list(n, alloc);
    double total = 0;
    for (int i = -1; i < n; i++) {
        CpuTime c = i < 0 ? all : now[i];
        unsigned long long busy = c.busy - state.cpu_busy[i + 1], whole = c.total - state.cpu_total[i + 1];
        double usage = whole ? (double)busy / (double)whole * 100 : 0;
        usage = usage < 0 ? 0 : usage > 100 ? 100 : usage;
        if (i < 0) total = usage;
        else each->items[each->length++] = bits(usage);
        state.cpu_busy[i + 1] = c.busy, state.cpu_total[i + 1] = c.total;
    }
    free(now);
    char name[256];
    int64_t cores;
    double mhz;
    cpuinfo(name, sizeof name, &cores, &mhz);
    if (!name[0]) strcpy(name, "a processor");
    if (cores <= 0 || cores > threads) cores = threads;
    double speed = cpufreq_mhz("scaling_cur_freq");
    if (speed <= 0) speed = mhz;
    double base = base_mhz(name, mhz);
    int64_t *r = record(7, alloc);
    r[0] = text_field(name, alloc);
    r[1] = cores;
    r[2] = threads;
    r[3] = bits(total);
    r[4] = bits(speed / 1000);
    r[5] = bits(base / 1000);
    r[6] = (int64_t)(intptr_t)each;
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

/* --- memory ---------------------------------------------------------------------------------------------------- */

static int meminfo(const char *key, double *kb) {
    static __thread char buffer[8192];
    if (!read_text("/proc/meminfo", buffer, sizeof buffer)) return 0;
    size_t n = strlen(key);
    for (char *at = buffer; at && *at; at = strchr(at, '\n') ? strchr(at, '\n') + 1 : NULL)
        if (strncmp(at, key, n) == 0 && at[n] == ':') {
            *kb = strtod(at + n + 1, NULL);
            return 1;
        }
    return 0;
}

/* record: total, used, free (GB), usage (%); free is what Linux could give programs now (MemAvailable: free, and
   the cache it would let go), as Windows' available memory is */
__declspec(dllexport) int alk_sys_memory(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    double total_kb, free_kb, buffers = 0, cached = 0;
    if (!meminfo("MemTotal", &total_kb)) return fail(problem, alloc, "Linux didn't say how much memory there is "
                                                                     "(/proc/meminfo can't be read here).");
    if (!meminfo("MemAvailable", &free_kb)) {   /* (Linux before 3.14) */
        meminfo("MemFree", &free_kb), meminfo("Buffers", &buffers), meminfo("Cached", &cached);
        free_kb += buffers + cached;
    }
    int64_t *r = record(4, alloc);
    double total = total_kb * 1024 / GB, free_now = free_kb * 1024 / GB;
    r[0] = bits(total);
    r[1] = bits(total - free_now);
    r[2] = bits(free_now);
    r[3] = bits(total > 0 ? (total - free_now) / total * 100 : 0);
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

/* --- drives ---------------------------------------------------------------------------------------------------- */

/* a field of /proc/self/mounts, with its escapes (\040 for a space) undone */
static void unescape(char *s) {
    char *out = s;
    for (char *at = s; *at; at++) {
        if (at[0] == '\\' && at[1] >= '0' && at[1] <= '7' && at[2] && at[3]) {
            *out++ = (char)((at[1] - '0') * 64 + (at[2] - '0') * 8 + (at[3] - '0'));
            at += 3;
        } else *out++ = *at;
    }
    *out = 0;
}

/* the disk a block device is on ("sda" for "sda1", "nvme0n1" for "nvme0n1p2"; a mapped one's first part's) */
static void disk_of(const char *device, char *disk, size_t size) {
    char path[300], real[PATH_MAX];
    snprintf(disk, size, "%s", device);
    if (strncmp(device, "dm-", 3) == 0 || strncmp(device, "md", 2) == 0) {   /* (LVM, encryption, RAID: its first) */
        snprintf(path, sizeof path, "/sys/class/block/%s/slaves", device);
        DIR *d = opendir(path);
        struct dirent *e;
        while (d && (e = readdir(d)))
            if (e->d_name[0] != '.') {
                snprintf(disk, size, "%s", e->d_name);
                break;
            }
        if (d) closedir(d);
    }
    snprintf(path, sizeof path, "/sys/class/block/%s/partition", disk);
    if (exists(path)) {
        snprintf(path, sizeof path, "/sys/class/block/%s", disk);
        if (realpath(path, real)) {
            char *slash = strrchr(real, '/');
            if (slash) {
                *slash = 0;
                slash = strrchr(real, '/');
                if (slash) snprintf(disk, size, "%s", slash + 1);
            }
        }
    }
}

/* the label a file system was given (/dev/disk/by-label, where \x20 is a space), or "" */
static void label_of(const char *device_path, char *label, size_t size) {
    label[0] = 0;
    DIR *d = opendir("/dev/disk/by-label");
    struct dirent *e;
    while (d && (e = readdir(d))) {
        if (e->d_name[0] == '.') continue;
        char path[600], real[PATH_MAX];
        snprintf(path, sizeof path, "/dev/disk/by-label/%s", e->d_name);
        if (!realpath(path, real) || strcmp(real, device_path) != 0) continue;
        char *out = label;
        for (const char *at = e->d_name; *at && out < label + size - 1; at++) {
            unsigned c;
            if (at[0] == '\\' && at[1] == 'x' && sscanf(at + 2, "%2x", &c) == 1) *out++ = (char)c, at += 3;
            else *out++ = *at;
        }
        *out = 0;
        break;
    }
    if (d) closedir(d);
}

static void disk_model(const char *disk, char *model, size_t size) {
    char path[300];
    model[0] = 0;
    snprintf(path, sizeof path, "/sys/block/%s/device/model", disk);
    if (!read_text(path, model, size)) {
        snprintf(path, sizeof path, "/sys/block/%s/device/name", disk);   /* (an SD card's) */
        read_text(path, model, size);
    }
}

/* every disk's sectors (512 bytes each, whatever the disk's own) read and written so far: /proc/diskstats */
static int disk_counts(DiskCount *out, int most) {
    char *all = read_all("/proc/diskstats");
    int n = 0;
    if (!all) return 0;
    for (char *keep_ = NULL, *line = strtok_r(all, "\n", &keep_); line && n < most; line = strtok_r(NULL, "\n", &keep_)) {
        unsigned major, minor;
        unsigned long long f[8];
        char name[40];
        if (sscanf(line, " %u %u %39s %llu %llu %llu %llu %llu %llu %llu", &major, &minor, name, &f[0], &f[1], &f[2],
                   &f[3], &f[4], &f[5], &f[6]) < 10) continue;
        snprintf(out[n].name, sizeof out[n].name, "%s", name);
        out[n].read = f[2], out[n].written = f[6];
        n++;
    }
    free(all);
    return n;
}

typedef struct { char device[64], disk[64], mount[PATH_MAX], path[PATH_MAX]; } Mounted;

/* the file systems on this computer's own disks (not network ones: a disconnected one can keep a program
   waiting, nor the ones Linux makes up in memory), each disk's partition once, where it was first mounted */
/* "/dev/NAME" of the device a mounted folder is on, from its device number: for a source /proc/self/mounts names
   with no file in /dev (Azure's and some others' "/dev/root" for "/") */
static int device_of_folder(const char *where, char *real, size_t size) {
    struct stat st;
    char link[64], target[PATH_MAX];
    if (stat(where, &st) != 0) return 0;
    snprintf(link, sizeof link, "/sys/dev/block/%u:%u", major(st.st_dev), minor(st.st_dev));
    ssize_t n = readlink(link, target, sizeof target - 1);
    if (n <= 0) return 0;
    target[n] = 0;
    snprintf(real, size, "/dev/%s", strrchr(target, '/') ? strrchr(target, '/') + 1 : target);
    return 1;
}

static int mounted(Mounted **found) {
    char *all = read_all("/proc/self/mounts");
    int n = 0, room = 16;
    *found = (Mounted *)calloc(room, sizeof(Mounted));
    if (!all) return 0;
    for (char *keep_ = NULL, *line = strtok_r(all, "\n", &keep_); line; line = strtok_r(NULL, "\n", &keep_)) {
        char source[PATH_MAX], where[PATH_MAX], type[64];
        if (sscanf(line, "%4095s %4095s %63s", source, where, type) != 3) continue;
        unescape(source), unescape(where);
        if (strncmp(source, "/dev/", 5) != 0 || strcmp(type, "squashfs") == 0) continue;
        char real[PATH_MAX];
        /* (a source that is no block device Linux lists, such as Azure's /dev/root, a device file of its own with no
           entry in /sys/class/block: the device is found from the folder's device number instead) */
        char listed[PATH_MAX + 32];
        int is_listed = realpath(source, real) != NULL;
        if (is_listed) {
            snprintf(listed, sizeof listed, "/sys/class/block/%s", strrchr(real, '/') + 1);
            is_listed = exists(listed);
        }
        if (!is_listed && !device_of_folder(where, real, sizeof real)) continue;
        const char *device = strrchr(real, '/') + 1;
        if (strncmp(device, "loop", 4) == 0) continue;   /* (a file mounted as a disk: snaps, pictures of disks) */
        int known = 0;
        for (int i = 0; i < n; i++) known |= strcmp((*found)[i].device, device) == 0;
        if (known) continue;
        if (n == room) *found = (Mounted *)realloc(*found, (room *= 2) * sizeof(Mounted));
        Mounted *m = &(*found)[n++];
        memset(m, 0, sizeof *m);
        snprintf(m->device, sizeof m->device, "%s", device);
        disk_of(device, m->disk, sizeof m->disk);
        snprintf(m->mount, sizeof m->mount, "%s", where);
        snprintf(m->path, sizeof m->path, "%s", real);
    }
    free(all);
    return n;
}

static const char *disk_kind(const char *disk) {
    char path[300];
    double removable = 0, rotational = -1;
    if (strncmp(disk, "sr", 2) == 0) return "CD or DVD";
    if (strncmp(disk, "zram", 4) == 0 || strncmp(disk, "ram", 3) == 0 || strncmp(disk, "pmem", 4) == 0)
        return "RAM disk";
    snprintf(path, sizeof path, "/sys/block/%s/removable", disk);
    read_number(path, &removable);
    if (removable > 0) return "removable";
    snprintf(path, sizeof path, "/sys/block/%s/queue/rotational", disk);
    if (!read_number(path, &rotational)) return "drive";
    return rotational == 0 ? "SSD" : "hard disk";
}

/* list of records: name (where it is mounted: "/", "/home"), label, type (SSD, hard disk, removable, CD or DVD,
   RAM disk), model, total, free (GB, as statvfs gives a program that isn't an administrator), usage (%), read
   speed, write speed (MB a second, of the disk it is on) */
__declspec(dllexport) int alk_sys_drives(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    DiskCount counts[256];
    int count = disk_counts(counts, 256);
    double at = seconds_now();
    if (!state.disks_at) {   /* (a first reading: something to measure from) */
        state.disks = (DiskCount *)malloc(256 * sizeof(DiskCount));
        memcpy(state.disks, counts, count * sizeof(DiskCount));
        state.disk_count = count, state.disks_at = at;
        wait_ms(FIRST_WAIT);
        count = disk_counts(counts, 256);
        at = seconds_now();
    }
    double took = at - state.disks_at;
    Mounted *drives;
    int n = mounted(&drives);
    List *found = list(n, alloc);
    for (int i = 0; i < n; i++) {
        struct statvfs space;
        if (statvfs(drives[i].mount, &space) != 0) continue;   /* (not ready, or not this program's to see) */
        char label[256], model[256];
        label_of(drives[i].path, label, sizeof label);
        disk_model(drives[i].disk, model, sizeof model);
        double read = 0, write = 0;
        for (int k = 0; k < count; k++) {
            if (strcmp(counts[k].name, drives[i].disk) != 0) continue;
            for (int j = 0; j < state.disk_count; j++)
                if (strcmp(state.disks[j].name, counts[k].name) == 0 && took > 0) {
                    read = (double)(counts[k].read - state.disks[j].read) * 512 / took;
                    write = (double)(counts[k].written - state.disks[j].written) * 512 / took;
                }
        }
        double total = (double)space.f_blocks * space.f_frsize / GB, free_now = (double)space.f_bavail * space.f_frsize / GB;
        int64_t *r = record(9, alloc);
        r[0] = text_field(drives[i].mount, alloc);
        r[1] = text_field(label, alloc);
        r[2] = text_field(disk_kind(drives[i].disk), alloc);
        r[3] = text_field(model, alloc);
        r[4] = bits(total);
        r[5] = bits(free_now);
        r[6] = bits(total > 0 ? (total - free_now) / total * 100 : 0);
        r[7] = bits(read < 0 ? 0 : read / MB);
        r[8] = bits(write < 0 ? 0 : write / MB);
        add(found, r, alloc);
    }
    free(drives);
    memcpy(state.disks, counts, count * sizeof(DiskCount));
    state.disk_count = count, state.disks_at = at;
    *answer = (int64_t)(intptr_t)found;
    return 0;
}

/* --- the battery and power ------------------------------------------------------------------------------------ */

static int supply(const char *name, const char *file, double *value) {
    char path[400];
    snprintf(path, sizeof path, "/sys/class/power_supply/%s/%s", name, file);
    return read_number(path, value);
}

static int supply_text(const char *name, const char *file, char *out, size_t size) {
    char path[400];
    snprintf(path, sizeof path, "/sys/class/power_supply/%s/%s", name, file);
    return read_text(path, out, size);
}

/* the computer's first battery (not a mouse's or a keyboard's: their scope is "Device"), and whether anything
   plugged in (the mains, USB) is giving power */
static int first_battery(char *battery, size_t size, int *plugged) {
    DIR *d = opendir("/sys/class/power_supply");
    struct dirent *e;
    int found = 0, mains = 0;
    *plugged = 0;
    while (d && (e = readdir(d))) {
        if (e->d_name[0] == '.') continue;
        char type[64] = "", scope[64] = "";
        double online = 0, present = 1;
        supply_text(e->d_name, "type", type, sizeof type);
        supply_text(e->d_name, "scope", scope, sizeof scope);
        if (strcmp(type, "Battery") == 0) {
            supply(e->d_name, "present", &present);
            if (strcmp(scope, "Device") != 0 && present > 0 && (!found || strcmp(e->d_name, battery) < 0))
                snprintf(battery, size, "%s", e->d_name), found = 1;
        } else if (strcmp(type, "Mains") == 0 || strncmp(type, "USB", 3) == 0) {
            mains = 1;
            if (supply(e->d_name, "online", &online) && online > 0) *plugged = 1;
        }
    }
    if (d) closedir(d);
    if (!mains && !found) *plugged = 1;   /* (a computer with neither: it runs from the mains) */
    return found;
}

/* record: present, plugged in, charging (yes/no), charge (%), power (watts: more than 0 charging, less than 0
   running the computer), minutes left (on the battery; 0 while plugged in or not known), capacity, full capacity,
   design capacity (watt-hours), health (full capacity as a % of what it was made with) */
__declspec(dllexport) int alk_sys_battery(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    char battery[256] = "", status[64] = "";
    int plugged;
    int present = first_battery(battery, sizeof battery, &plugged);
    double now = 0, full = 0, design = 0, watts = 0, percent = -1, volts = 0, amps = 0, seconds = 0;
    if (present) {
        supply_text(battery, "status", status, sizeof status);
        if (!supply(battery, "energy_now", &now)) {   /* (µWh; or charges in µAh, at the voltage it was made for) */
            double charge_now = 0, charge_full = 0, charge_design = 0, made_for = 0;
            supply(battery, "charge_now", &charge_now);
            supply(battery, "charge_full", &charge_full);
            supply(battery, "charge_full_design", &charge_design);
            if (!supply(battery, "voltage_min_design", &made_for)) supply(battery, "voltage_now", &made_for);
            now = charge_now * made_for / 1e6, full = charge_full * made_for / 1e6, design = charge_design * made_for / 1e6;
        } else {
            supply(battery, "energy_full", &full);
            supply(battery, "energy_full_design", &design);
        }
        now /= 1e6, full /= 1e6, design /= 1e6;   /* (watt-hours) */
        if (supply(battery, "power_now", &watts)) watts = fabs(watts) / 1e6;
        else if (supply(battery, "current_now", &amps) && supply(battery, "voltage_now", &volts))
            watts = fabs(amps) * volts / 1e12;
        if (!supply(battery, "capacity", &percent)) percent = full > 0 ? now / full * 100 : 0;
        if (strcmp(status, "Charging") == 0) {
            plugged = 1;
        } else if (strcmp(status, "Discharging") == 0) {
            watts = -watts;
        } else {
            watts = 0;   /* (full, or plugged in and not charging) */
        }
        if (!supply(battery, "time_to_empty_now", &seconds) && watts < 0) seconds = now / -watts * 3600;
    }
    int64_t *r = record(10, alloc);
    r[0] = present;
    r[1] = plugged;
    r[2] = present && strcmp(status, "Charging") == 0;
    r[3] = bits(present ? (percent < 0 ? 0 : percent > 100 ? 100 : percent) : 0);
    r[4] = bits(present ? watts : 0);
    r[5] = present && !plugged && watts < 0 ? (int64_t)(seconds / 60) : 0;
    r[6] = bits(now);
    r[7] = bits(full);
    r[8] = bits(design);
    r[9] = bits(design > 0 ? full / design * 100 : 0);
    *answer = (int64_t)(intptr_t)r;
    return 0;
}

/* --- the network ----------------------------------------------------------------------------------------------- */

/* the interface Linux would send to the internet through: the default route with the lowest metric (IPv4, then
   IPv6); nothing is sent */
static int default_interface(char *name, size_t size) {
    char *routes = read_all("/proc/net/route");
    long best = -1;
    name[0] = 0;
    if (routes) {
        for (char *keep_ = NULL, *line = strtok_r(routes, "\n", &keep_); line; line = strtok_r(NULL, "\n", &keep_)) {
            char iface[64];
            unsigned long destination, gateway, flags, mask;
            long refs, use, metric;
            if (sscanf(line, "%63s %lx %lx %lx %ld %ld %ld %lx", iface, &destination, &gateway, &flags, &refs, &use,
                       &metric, &mask) != 8) continue;
            if (destination == 0 && mask == 0 && (flags & 1) && (best < 0 || metric < best))
                best = metric, snprintf(name, size, "%s", iface);
        }
        free(routes);
    }
    if (name[0]) return 1;
    routes = read_all("/proc/net/ipv6_route");
    if (routes) {
        for (char *keep_ = NULL, *line = strtok_r(routes, "\n", &keep_); line; line = strtok_r(NULL, "\n", &keep_)) {
            char destination[40], source[40], next[40], iface[64];
            unsigned prefix, source_prefix;
            unsigned long metric, refs, use, flags;
            if (sscanf(line, "%32s %x %32s %x %32s %lx %lx %lx %lx %63s", destination, &prefix, source,
                       &source_prefix, next, &metric, &refs, &use, &flags, iface) != 10) continue;
            if (prefix == 0 && strcmp(iface, "lo") != 0 && (flags & 1) && (best < 0 || (long)metric < best))
                best = (long)metric, snprintf(name, size, "%s", iface);
        }
        free(routes);
    }
    return name[0] != 0;
}

static int net(const char *iface, const char *file, double *value) {
    char path[300];
    snprintf(path, sizeof path, "/sys/class/net/%s/%s", iface, file);
    return read_number(path, value);
}

/* record: connected (yes/no), name (the interface's: "eth0", "wlp2s0"), type (Wi-Fi, Ethernet, mobile, other),
   link speed, download, upload (megabits a second; download and upload since the last reading), received, sent
   (GB, since it connected) */
__declspec(dllexport) int alk_sys_network(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    int64_t *r = record(8, alloc);
    r[1] = text_field("", alloc);
    r[2] = text_field("", alloc);
    *answer = (int64_t)(intptr_t)r;
    char iface[64], path[300], up[32] = "";
    if (!default_interface(iface, sizeof iface)) return 0;
    snprintf(path, sizeof path, "/sys/class/net/%s/operstate", iface);
    read_text(path, up, sizeof up);
    double carrier = 0, index = 0, in = 0, out = 0, speed = 0, type = 0;
    net(iface, "carrier", &carrier);
    if (strcmp(up, "up") != 0 && !(strcmp(up, "unknown") == 0 && carrier > 0)) return 0;
    net(iface, "ifindex", &index);
    net(iface, "statistics/rx_bytes", &in);
    net(iface, "statistics/tx_bytes", &out);
    double at = seconds_now();
    if (state.network_index != (int)index || state.network_at == 0) {   /* (a first reading, or another one now) */
        state.network_index = (int)index, state.network_in = (unsigned long long)in;
        state.network_out = (unsigned long long)out, state.network_at = at;
        wait_ms(FIRST_WAIT);
        net(iface, "statistics/rx_bytes", &in);
        net(iface, "statistics/tx_bytes", &out);
        at = seconds_now();
    }
    double took = at - state.network_at;
    char uevent[1024] = "";
    snprintf(path, sizeof path, "/sys/class/net/%s/uevent", iface);
    read_text(path, uevent, sizeof uevent);
    net(iface, "type", &type);
    snprintf(path, sizeof path, "/sys/class/net/%s/wireless", iface);
    int wifi = exists(path) || strstr(uevent, "DEVTYPE=wlan") != NULL;
    snprintf(path, sizeof path, "/sys/class/net/%s/phy80211", iface);
    wifi |= exists(path);
    const char *kind = wifi ? "Wi-Fi" : strstr(uevent, "DEVTYPE=wwan") ? "mobile"
                     : type == 1 && !strstr(uevent, "DEVTYPE=") ? "Ethernet" : "other";   /* (1: ARPHRD_ETHER) */
    if (!net(iface, "speed", &speed) || speed < 0) speed = 0;   /* (Wi-Fi's isn't in /sys: 0, not known) */
    r[0] = 1;
    r[1] = text_field(iface, alloc);
    r[2] = text_field(kind, alloc);
    r[3] = bits(speed);
    r[4] = bits(took > 0 ? (in - (double)state.network_in) * 8 / 1e6 / took : 0);
    r[5] = bits(took > 0 ? (out - (double)state.network_out) * 8 / 1e6 / took : 0);
    r[6] = bits(in / GB);
    r[7] = bits(out / GB);
    state.network_in = (unsigned long long)in, state.network_out = (unsigned long long)out, state.network_at = at;
    return 0;
}

/* --- running programs ------------------------------------------------------------------------------------------ */

typedef struct { int64_t id; unsigned long long created, busy; double memory, processor; char name[256]; } Running;

/* one process's /proc/<id>/stat: its name, whether it is one of the kernel's own threads, its processor time and
   when it started (clock ticks since the computer started) */
static int process_times(int64_t id, char *name, size_t size, int *kernel, unsigned long long *busy,
                         unsigned long long *created) {
    char path[64], said[1024];
    snprintf(path, sizeof path, "/proc/%lld/stat", (long long)id);
    if (!read_text(path, said, sizeof said)) return 0;
    char *open_ = strchr(said, '('), *close_ = strrchr(said, ')');
    if (!open_ || !close_) return 0;
    if (name) snprintf(name, size, "%.*s", (int)(close_ - open_ - 1), open_ + 1);
    char state_;
    int ppid, group, session, tty, foreground;
    unsigned flags;
    unsigned long minor, cminor, major, cmajor, user, system;
    long cuser, csystem, priority, nice_, threads, alarm;
    unsigned long long start;
    if (sscanf(close_ + 2, "%c %d %d %d %d %d %u %lu %lu %lu %lu %lu %lu %ld %ld %ld %ld %ld %ld %llu", &state_, &ppid,
               &group, &session, &tty, &foreground, &flags, &minor, &cminor, &major, &cmajor, &user, &system, &cuser,
               &csystem, &priority, &nice_, &threads, &alarm, &start) != 20) return 0;
    *kernel = (flags & 0x00200000) != 0;   /* (PF_KTHREAD) */
    *busy = (unsigned long long)user + system;
    *created = start;
    return 1;
}

static int by_memory(const void *a, const void *b) {
    const Running *x = (const Running *)a, *y = (const Running *)b;
    return x->memory < y->memory ? 1 : x->memory > y->memory ? -1 : x->id < y->id ? -1 : x->id > y->id;
}

static int by_id(const void *a, const void *b) {
    int64_t x = ((const ProgramTime *)a)->id, y = ((const ProgramTime *)b)->id;
    return x < y ? -1 : x > y;
}

/* every process id now */
static int64_t *process_ids(int64_t *count) {
    DIR *d = opendir("/proc");
    int64_t n = 0, room = 512;
    int64_t *ids = (int64_t *)malloc(room * sizeof(int64_t));
    struct dirent *e;
    while (d && (e = readdir(d))) {
        if (!isdigit((unsigned char)e->d_name[0])) continue;
        if (n == room) ids = (int64_t *)realloc(ids, (room *= 2) * sizeof(int64_t));
        ids[n++] = strtoll(e->d_name, NULL, 10);
    }
    if (d) closedir(d);
    *count = n;
    return ids;
}

/* the program's file name (as Linux started it: /proc/<id>/exe), or the name Linux keeps for it (15 letters at
   most) where this program may not look (another user's) */
static void program_name(int64_t id, char *name, size_t size) {
    char path[64], target[PATH_MAX];
    snprintf(path, sizeof path, "/proc/%lld/exe", (long long)id);
    ssize_t n = readlink(path, target, sizeof target - 1);
    if (n <= 0) return;
    target[n] = 0;
    char *deleted = strstr(target, " (deleted)");
    if (deleted && deleted[10] == 0) *deleted = 0;
    const char *slash = strrchr(target, '/');
    snprintf(name, size, "%s", slash ? slash + 1 : target);
}

/* list of records, the largest first: name, id, memory (MB: its own memory, not shared with other programs, as
   Windows' private working set; RssAnon), processor (% of the whole processor, since the last reading). Not the
   kernel's own threads (they are Linux at work, not programs, as Windows' System Idle Process is left out). */
__declspec(dllexport) int alk_sys_programs(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    if (!state.programs_at) {   /* (a first reading: something to measure processor time from) */
        int64_t n;
        int64_t *ids = process_ids(&n);
        state.programs = (ProgramTime *)malloc((n ? n : 1) * sizeof(ProgramTime));
        state.program_count = 0;
        for (int64_t i = 0; i < n; i++) {
            ProgramTime *t = &state.programs[state.program_count];
            int kernel;
            if (process_times(ids[i], NULL, 0, &kernel, &t->busy, &t->created)) t->id = ids[i], state.program_count++;
        }
        free(ids);
        qsort(state.programs, state.program_count, sizeof(ProgramTime), by_id);
        state.programs_at = seconds_now();
        wait_ms(FIRST_WAIT);
    }
    int64_t n;
    int64_t *ids = process_ids(&n);
    if (!n) {
        free(ids);
        return fail(problem, alloc, "Linux didn't list the running programs (/proc can't be read here).");
    }
    double at = seconds_now(), took = at - state.programs_at, threads = threads_now();
    double ticks = (double)sysconf(_SC_CLK_TCK), page = (double)sysconf(_SC_PAGESIZE);
    Running *running = (Running *)malloc(n * sizeof(Running));
    ProgramTime *now = (ProgramTime *)malloc(n * sizeof(ProgramTime));
    int64_t count = 0, kept = 0;
    for (int64_t i = 0; i < n; i++) {
        Running *p = &running[count];
        int kernel;
        if (!process_times(ids[i], p->name, sizeof p->name, &kernel, &p->busy, &p->created)) continue;   /* (ended) */
        p->id = ids[i];
        ProgramTime t = { p->id, p->created, p->busy };
        now[kept++] = t;
        if (kernel) continue;
        char path[64], said[256];
        unsigned long long size = 0, resident = 0, shared = 0;
        snprintf(path, sizeof path, "/proc/%lld/statm", (long long)p->id);
        if (read_text(path, said, sizeof said)) sscanf(said, "%llu %llu %llu", &size, &resident, &shared);
        p->memory = resident > shared ? (double)(resident - shared) * page / MB : 0;
        ProgramTime *before = (ProgramTime *)bsearch(&t, state.programs, state.program_count, sizeof(ProgramTime),
                                                     by_id);
        double busy = before && before->created == t.created ? (double)(t.busy - before->busy) : 0;
        p->processor = took > 0 ? busy / ticks / took / threads * 100 : 0;
        if (p->processor < 0) p->processor = 0;
        if (p->processor > 100) p->processor = 100;
        program_name(p->id, p->name, sizeof p->name);
        count++;
    }
    free(ids);
    qsort(running, count, sizeof(Running), by_memory);
    List *found = list(count, alloc);
    for (int64_t i = 0; i < count; i++) {
        int64_t *r = record(4, alloc);
        r[0] = text_field(running[i].name, alloc);
        r[1] = running[i].id;
        r[2] = bits(running[i].memory);
        r[3] = bits(running[i].processor);
        found->items[found->length++] = (int64_t)(intptr_t)r;
    }
    free(running);
    free(state.programs);
    qsort(now, kept, sizeof(ProgramTime), by_id);
    state.programs = now, state.program_count = kept, state.programs_at = at;
    *answer = (int64_t)(intptr_t)found;
    return 0;
}

/* --- the graphics card (NVIDIA's management library) ----------------------------------------------------------- */

#include "system_linux_card.c"

/* --- temperatures and fans ------------------------------------------------------------------------------------- */

#include "system_linux_heat.c"

/* --- safe changes: the power mode and a program's priority, always put back ------------------------------------ */

#include "system_linux_changes.c"
