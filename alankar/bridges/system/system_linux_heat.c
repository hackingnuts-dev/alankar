/* Temperatures and fans on Linux: every one Linux lets an ordinary program read, and, for each it doesn't, why, in
   plain words, as heat.c does on Windows. Nothing here needs administrator rights or loads a driver.

       the processor        its sensor chip's readings (coretemp for Intel, k10temp for AMD, ... in /sys/class/hwmon),
                            and the thermal zones the firmware lists (/sys/class/thermal)
       graphics cards       NVIDIA's management library (system_linux_card.c), and other cards' own sensors (hwmon)
       drives               each disk's own sensor (NVMe drives', and SATA disks' through the drivetemp module)
       the battery          its own sensor (/sys/class/power_supply/<battery>/temp), where it has one
       other sensors        the rest of hwmon's (a Wi-Fi card's, a chipset's, ...)
       fans                 a graphics card's (NVIDIA's library), hwmon's fans and the firmware's (ACPI cooling devices)

   In WSL, Windows keeps the computer's own sensors to itself, and Linux there is given none of them (only NVIDIA's
   library, which WSL passes through): each reading that can't be had says so.

   Included in system_linux.c (one piece), after system_linux_card.c. */

static int64_t *heat_record(const char *name, double degrees, int readable, const char *why, Alloc alloc) {
    int64_t *r = record(4, alloc);
    r[0] = text_field(name, alloc);
    r[1] = bits(readable ? degrees : 0);
    r[2] = readable;
    r[3] = text_field(readable ? "" : why, alloc);
    return r;
}

static const char *NO_PROCESSOR =
    "Linux gives no program this computer's processor temperature: no driver for the processor's own sensor "
    "(coretemp for Intel, k10temp for AMD) is loaded, and the firmware lists no thermal zones (/sys/class/thermal). "
    "Loading the driver needs administrator rights (sudo modprobe coretemp), and Alankar doesn't do that.";

static const char *NO_PROCESSOR_WSL =
    "Linux in WSL isn't given the processor's temperature: Windows keeps the computer's sensors to itself, and WSL "
    "passes none of them to Linux. Read it in a program built for Windows.";

/* the chips whose sensors are the processor's, and the graphics cards' */
static int processor_chip(const char *chip) {
    static const char *names[] = { "coretemp", "k10temp", "k8temp", "zenpower", "cpu_thermal", "cpu-thermal",
                                   "soc_thermal", "via_cputemp", NULL };
    for (int i = 0; names[i]; i++)
        if (strcmp(chip, names[i]) == 0) return 1;
    return 0;
}

static int card_chip(const char *chip) {
    return strcmp(chip, "amdgpu") == 0 || strcmp(chip, "radeon") == 0 || strcmp(chip, "nouveau") == 0
        || strcmp(chip, "i915") == 0 || strcmp(chip, "xe") == 0;
}

static int drive_chip(const char *chip) { return strcmp(chip, "nvme") == 0 || strcmp(chip, "drivetemp") == 0; }

typedef struct { char path[300], chip[64]; } Chip;

/* every hwmon chip (/sys/class/hwmon/hwmon<n>), in order */
static int chips(Chip *out, int most) {
    int n = 0;
    for (int i = 0; i < 256 && n < most; i++) {
        snprintf(out[n].path, sizeof out[n].path, "/sys/class/hwmon/hwmon%d", i);
        if (!exists(out[n].path)) {
            if (i > 32) break;
            continue;
        }
        char file[340];
        snprintf(file, sizeof file, "%s/name", out[n].path);
        if (!read_text(file, out[n].chip, sizeof out[n].chip)) strcpy(out[n].chip, "sensor");
        n++;
    }
    return n;
}

/* each temperature a chip gives (temp<n>_input, in thousandths of a degree), named "<what> (<label>)" */
static int chip_temperatures(List *found, const Chip *c, const char *what, Alloc alloc) {
    int read = 0;
    for (int i = 1; i < 64; i++) {
        char file[400], label[128] = "", name[300];
        double milli;
        snprintf(file, sizeof file, "%s/temp%d_input", c->path, i);
        if (!exists(file)) continue;
        int ok = read_number(file, &milli);
        snprintf(file, sizeof file, "%s/temp%d_label", c->path, i);
        if (!read_text(file, label, sizeof label)) snprintf(label, sizeof label, "temperature %d", i);
        snprintf(name, sizeof name, "%s (%s)", what, label);
        add(found, heat_record(name, milli / 1000, ok, "Linux lists this sensor, but didn't give its reading just "
                               "now (the sensor's driver said it couldn't be read).", alloc), alloc);
        read++;
    }
    return read;
}

/* the processor's: its sensor chips, and the thermal zones */
static void processor_heat(List *found, const Chip *every, int chip_count, Alloc alloc) {
    int read = 0;
    for (int i = 0; i < chip_count; i++)
        if (processor_chip(every[i].chip)) read += chip_temperatures(found, &every[i], "processor", alloc);
    for (int i = 0; i < 256; i++) {
        char path[200], type[128] = "", name[200];
        double milli;
        snprintf(path, sizeof path, "/sys/class/thermal/thermal_zone%d", i);
        if (!exists(path)) break;
        snprintf(path, sizeof path, "/sys/class/thermal/thermal_zone%d/type", i);
        if (!read_text(path, type, sizeof type)) snprintf(type, sizeof type, "%d", i);
        snprintf(name, sizeof name, "thermal zone %s", type);
        snprintf(path, sizeof path, "/sys/class/thermal/thermal_zone%d/temp", i);
        int ok = read_number(path, &milli);
        add(found, heat_record(name, milli / 1000, ok, "Linux lists this thermal zone, but its firmware didn't give "
                               "its temperature just now.", alloc), alloc);
        read++;
    }
    if (!read) add(found, heat_record("processor", 0, 0, in_wsl() ? NO_PROCESSOR_WSL : NO_PROCESSOR, alloc), alloc);
}

/* a disk's sensor: an hwmon chip of its device (NVMe drives', or SATA disks' with drivetemp) */
static int disk_sensor(const char *disk, double *degrees) {
    static const char *places[] = { "/sys/block/%s/device", "/sys/block/%s/device/hwmon", "/sys/block/%s/device/device",
                                    NULL };
    for (int p = 0; places[p]; p++) {
        char folder[300];
        snprintf(folder, sizeof folder, places[p], disk);
        DIR *d = opendir(folder);
        struct dirent *e;
        while (d && (e = readdir(d))) {
            if (strncmp(e->d_name, "hwmon", 5) != 0 || !isdigit((unsigned char)e->d_name[5])) continue;
            char file[600];
            double milli;
            snprintf(file, sizeof file, "%s/%s/temp1_input", folder, e->d_name);
            if (read_number(file, &milli)) {
                closedir(d);
                *degrees = milli / 1000;
                return 1;
            }
        }
        if (d) closedir(d);
    }
    return 0;
}

/* each disk's own sensor, named by where its file systems are mounted ("drive / and /home (Samsung SSD 990)") */
static void drive_heat(List *found, Alloc alloc) {
    Mounted *drives;
    int n = mounted(&drives);
    DIR *d = opendir("/sys/block");
    struct dirent *e;
    char disks[64][64];
    int disk_count = 0;
    while (d && (e = readdir(d)) && disk_count < 64) {
        const char *b = e->d_name;
        if (b[0] == '.' || !strncmp(b, "loop", 4) || !strncmp(b, "ram", 3) || !strncmp(b, "zram", 4)
            || !strncmp(b, "dm-", 3) || !strncmp(b, "md", 2) || !strncmp(b, "sr", 2) || !strncmp(b, "fd", 2)
            || !strncmp(b, "nbd", 3)) continue;
        snprintf(disks[disk_count++], 64, "%s", b);
    }
    if (d) closedir(d);
    qsort(disks, disk_count, 64, (int (*)(const void *, const void *))strcmp);
    for (int k = 0; k < disk_count; k++) {
        char mounts[256] = "", model[256], name[600];
        for (int i = 0; i < n; i++)
            if (strcmp(drives[i].disk, disks[k]) == 0 && strlen(mounts) + strlen(drives[i].mount) + 8 < sizeof mounts) {
                size_t at = strlen(mounts);
                snprintf(mounts + at, sizeof mounts - at, "%s%s", at ? " and " : "", drives[i].mount);
            }
        disk_model(disks[k], model, sizeof model);
        if (mounts[0]) snprintf(name, sizeof name, "drive %s%s%s%s", mounts, model[0] ? " (" : "", model,
                                model[0] ? ")" : "");
        else snprintf(name, sizeof name, "drive %s%s%s%s", disks[k], model[0] ? " (" : "", model, model[0] ? ")" : "");
        double degrees = 0;
        int read = disk_sensor(disks[k], &degrees);
        /* (a cloud or virtual machine's NVMe "sensor" gives 0 kelvin, or 0 degrees: a working drive is warmer) */
        int no_reading = read && degrees < 1;
        if (no_reading) read = 0;
        const char *why = no_reading
            ? "This drive lists a temperature sensor, but it gives no real reading (0 degrees or below): it is a "
              "cloud or virtual machine's disk, whose real drive's temperature stays with the computer it runs on."
            : in_wsl() && strstr(model, "Virtual")
            ? "This is a virtual disk WSL gives Linux (a file on one of Windows' drives): the real drive's "
              "temperature stays with Windows."
            : strncmp(disks[k], "nvme", 4) == 0
            ? "This drive doesn't give Linux its temperature (its NVMe driver lists no sensor for it)."
            : "This drive doesn't give Linux its temperature (many USB drives and older disks don't, and a SATA "
              "disk's is read through Linux's drivetemp module, which isn't loaded: sudo modprobe drivetemp).";
        add(found, heat_record(name, degrees, read, why, alloc), alloc);
    }
    free(drives);
}

/* the battery's own sensor (tenths of a degree), where it has one */
static void battery_heat(List *found, Alloc alloc) {
    char battery[256];
    int plugged;
    if (!first_battery(battery, sizeof battery, &plugged)) return;
    double tenths = 0;
    int read = supply(battery, "temp", &tenths);
    add(found, heat_record("battery", tenths / 10, read, in_wsl()
                           ? "The battery WSL shows Linux is Windows' reading of it, which has no temperature: read "
                             "it in a program built for Windows."
                           : "The battery doesn't give Linux its temperature (many laptop batteries keep it to the "
                             "laptop's own controller).", alloc), alloc);
}

/* list of records: name, degrees (Celsius; 0 where it can't be read), readable (yes/no), why (plain words, where
   it can't be read; "" where it can) */
__declspec(dllexport) int alk_sys_temperatures(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    List *found = list(8, alloc);
    Chip every[64];
    int chip_count = chips(every, 64);
    processor_heat(found, every, chip_count, alloc);
    nv_start();
    unsigned cards = 0;
    if (nv.ready) nv.count(&cards);
    for (unsigned i = 0; i < cards; i++) {
        Card card;
        unsigned degrees = 0;
        char name[96] = "", said[160];
        if (nv.card(i, &card) != NV_OK) continue;
        nv.name(card, name, sizeof name);
        snprintf(said, sizeof said, "graphics card (%s)", name);
        int read = nv.temperature(card, NV_TEMPERATURE_GPU, &degrees) == NV_OK;
        add(found, heat_record(said, degrees, read, "NVIDIA's management library didn't give this card's "
                               "temperature.", alloc), alloc);
    }
    for (int i = 0; i < chip_count; i++) {
        char what[100];
        snprintf(what, sizeof what, "graphics card %s", every[i].chip);
        if (card_chip(every[i].chip)) chip_temperatures(found, &every[i], what, alloc);
    }
    drive_heat(found, alloc);
    battery_heat(found, alloc);
    for (int i = 0; i < chip_count; i++)   /* (the rest: a Wi-Fi card's, a chipset's, the firmware's own, ...) */
        if (!processor_chip(every[i].chip) && !card_chip(every[i].chip) && !drive_chip(every[i].chip))
            chip_temperatures(found, &every[i], every[i].chip, alloc);
    *answer = (int64_t)(intptr_t)found;
    return 0;
}

/* --- fans ---------------------------------------------------------------------------------------------------- */

static int64_t *fan_record(const char *name, double speed, int readable, const char *why, Alloc alloc) {
    int64_t *r = record(4, alloc);
    r[0] = text_field(name, alloc);
    r[1] = bits(readable ? (speed < 0 ? 0 : speed > 100 ? 100 : speed) : 0);
    r[2] = readable;
    r[3] = text_field(readable ? "" : why, alloc);
    return r;
}

/* list of records: name, speed (% of its highest; 0 where it can't be read), readable (yes/no), why */
__declspec(dllexport) int alk_sys_fans(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    List *found = list(8, alloc);
    nv_start();
    unsigned cards = 0;
    if (nv.ready) nv.count(&cards);
    for (unsigned i = 0; i < cards; i++) {
        Card card;
        unsigned percent = 0;
        char name[96] = "", said[160];
        if (nv.card(i, &card) != NV_OK) continue;
        nv.name(card, name, sizeof name);
        snprintf(said, sizeof said, "graphics card fan (%s)", name);
        int result = nv.fan ? nv.fan(card, &percent) : NV_NOT_SUPPORTED;
        add(found, fan_record(said, percent, result == NV_OK, "NVIDIA's management library says this card's fan speed "
                              "can't be read (on a laptop, the laptop runs the fans, not the graphics card).", alloc),
            alloc);
    }
    /* hwmon's fans: a speed as a % of the highest where Linux gives both (or the fan's power, 0 to 255) */
    int64_t cards_fans = found->length;
    Chip every[64];
    int chip_count = chips(every, 64);
    for (int c = 0; c < chip_count; c++)
        for (int i = 1; i < 32; i++) {
            char file[400], label[128] = "", name[300], said[400];
            double rpm = 0, highest = 0, power = 0;
            snprintf(file, sizeof file, "%s/fan%d_input", every[c].path, i);
            if (!exists(file)) continue;
            int ok = read_number(file, &rpm);
            snprintf(file, sizeof file, "%s/fan%d_label", every[c].path, i);
            if (!read_text(file, label, sizeof label)) snprintf(label, sizeof label, "fan %d", i);
            snprintf(name, sizeof name, "%s (%s)", every[c].chip, label);
            snprintf(file, sizeof file, "%s/fan%d_max", every[c].path, i);
            if (ok && read_number(file, &highest) && highest > 0) {
                add(found, fan_record(name, rpm / highest * 100, 1, "", alloc), alloc);
                continue;
            }
            snprintf(file, sizeof file, "%s/pwm%d", every[c].path, i);
            if (ok && read_number(file, &power)) {
                add(found, fan_record(name, power / 255 * 100, 1, "", alloc), alloc);
                continue;
            }
            snprintf(said, sizeof said, ok ? "Linux reads this fan as turning %.0f times a minute, but isn't told its "
                     "highest speed, so it can't be given as a %% of it." : "Linux lists this fan, but its driver "
                     "didn't give its speed just now.", rpm);
            add(found, fan_record(name, 0, 0, said, alloc), alloc);
        }
    /* the fans the firmware lists (ACPI cooling devices of the kind "Fan"): how hard each is set to run */
    for (int i = 0; i < 1024; i++) {
        char path[200], type[64] = "", name[100];
        double now = 0, most = 0;
        snprintf(path, sizeof path, "/sys/class/thermal/cooling_device%d", i);
        if (!exists(path)) break;
        snprintf(path, sizeof path, "/sys/class/thermal/cooling_device%d/type", i);
        read_text(path, type, sizeof type);
        if (strcasecmp(type, "Fan") != 0 && strcasecmp(type, "acpi_fan") != 0) continue;
        snprintf(path, sizeof path, "/sys/class/thermal/cooling_device%d/cur_state", i);
        int ok = read_number(path, &now);
        snprintf(path, sizeof path, "/sys/class/thermal/cooling_device%d/max_state", i);
        ok = ok && read_number(path, &most) && most > 0;
        snprintf(name, sizeof name, "fan %d", i);
        add(found, fan_record(name, ok ? now / most * 100 : 0, ok, "Linux knows this fan is there (the computer's "
                              "firmware lists it) but isn't told how fast it turns: on most laptops only the "
                              "laptop's embedded controller knows that.", alloc), alloc);
    }
    if (found->length == cards_fans && in_wsl())   /* (none but a graphics card's) */
        add(found, fan_record("fans", 0, 0, "Linux in WSL isn't given the computer's fans: Windows keeps them to "
                              "itself, and WSL passes none of them to Linux. Read them in a program built for "
                              "Windows.", alloc), alloc);
    *answer = (int64_t)(intptr_t)found;
    return 0;
}
