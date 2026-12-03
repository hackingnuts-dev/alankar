/* Temperatures and fans: every one Windows lets an ordinary program read, and, for each it doesn't, why, in plain
   words. Nothing here needs administrator rights or installs a driver; a reading that would is listed as one that
   can't be read, saying so.

       the processor        ACPI thermal zones (Windows' "Thermal Zone Information" counters), where the firmware
                            has any; its own sensors need a kernel driver, which Alankar doesn't install
       graphics cards       NVIDIA's management library (graphics_card.c)
       drives               each disk's own sensor (IOCTL_STORAGE_QUERY_PROPERTY, StorageDeviceTemperatureProperty)
       the battery          its own sensor (IOCTL_BATTERY_QUERY_INFORMATION, BatteryTemperature), where it has one
       fans                 a graphics card's (NVIDIA's library), and the ones the firmware lists (SMBIOS cooling
                            devices), whose speed Windows isn't told

   Included in system_bridge.c (one piece), after graphics_card.c. */

static int64_t *heat_record(const char *name, double degrees, int readable, const char *why, Alloc alloc) {
    int64_t *r = record(4, alloc);
    r[0] = text_field(name, alloc);
    r[1] = bits(readable ? degrees : 0);
    r[2] = readable;
    r[3] = text_field(readable ? "" : why, alloc);
    return r;
}

static void add(List *l, int64_t *item, Alloc alloc) {
    if (l->length == l->capacity) {
        int64_t *more = (int64_t *)alloc(l->capacity * 2 * 8);
        memcpy(more, l->items, l->length * 8);
        l->items = more;
        l->capacity *= 2;
    }
    l->items[l->length++] = (int64_t)(intptr_t)item;
}

static const char *NO_PROCESSOR =
    "Windows gives no program this computer's processor temperature: its firmware lists no thermal zones for "
    "Windows to read (the list needs no administrator rights to see, and it is empty). The processor's own "
    "sensors can only be read through a kernel driver (as HWiNFO and LibreHardwareMonitor install), which needs "
    "administrator rights, and Alankar doesn't install one.";

/* the processor's (ACPI thermal zones: Kelvin in Windows' counters) */
static void processor_heat(List *found, Alloc alloc) {
    static const char *paths[] = { "\\Thermal Zone Information(*)\\High Precision Temperature" };
    DWORD count = 0;
    PDH_FMT_COUNTERVALUE_ITEM_W *items = NULL;
    if (!state.zones_tried) state.zones_tried = 1, state.zones.ready = counters_open_now(&state.zones, paths, 1);
    if (state.zones.ready) {
        PdhCollectQueryData(state.zones.query);
        items = instances(state.zones.counter[0], &count);
    }
    for (DWORD i = 0; i < count; i++) {   /* (tenths of a Kelvin) */
        char zone[200], name[260];
        utf8(items[i].szName, -1, zone, sizeof zone);
        snprintf(name, sizeof name, "thermal zone %s", zone);
        add(found, heat_record(name, items[i].FmtValue.doubleValue / 10 - 273.15, 1, "", alloc), alloc);
    }
    if (!count) add(found, heat_record("processor", 0, 0, NO_PROCESSOR, alloc), alloc);
    free(items);
}

/* each physical disk's own sensor */
static void drive_heat(List *found, Alloc alloc) {
    for (int disk = 0; disk < 32; disk++) {
        char path[32];
        snprintf(path, sizeof path, "\\\\.\\PhysicalDrive%d", disk);
        HANDLE h = CreateFileA(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
        if (h == INVALID_HANDLE_VALUE) continue;
        char name[400], model[256] = "", letters[64] = "", buffer[1024];
        DWORD out;
        STORAGE_PROPERTY_QUERY d = { StorageDeviceProperty, PropertyStandardQuery };
        if (DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &d, sizeof d, buffer, sizeof buffer, &out, NULL)) {
            STORAGE_DEVICE_DESCRIPTOR *dd = (STORAGE_DEVICE_DESCRIPTOR *)buffer;
            if (dd->ProductIdOffset && dd->ProductIdOffset < out) snprintf(model, sizeof model, "%s", buffer + dd->ProductIdOffset);
            trim(model);
        }
        DWORD drives = GetLogicalDrives();   /* (the letters on this disk: "C:", "C: and D:") */
        for (int i = 0; i < 26; i++) {
            int solid;
            char unused[8];
            if ((drives & (1u << i)) && GetDriveTypeA((char[]){ (char)('A' + i), ':', '\\', 0 }) == DRIVE_FIXED
                && disk_of((char)('A' + i), &solid, unused, sizeof unused) == disk) {
                size_t n = strlen(letters);
                snprintf(letters + n, sizeof letters - n, "%s%c:", n ? " and " : "", 'A' + i);
            }
        }
        snprintf(name, sizeof name, "drive %s%s%s%s", letters[0] ? letters : "", letters[0] && model[0] ? " (" : "",
                 model, letters[0] && model[0] ? ")" : "");
        if (!letters[0] && !model[0]) snprintf(name, sizeof name, "drive %d", disk);
        STORAGE_PROPERTY_QUERY t = { StorageDeviceTemperatureProperty, PropertyStandardQuery };
        int read = DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &t, sizeof t, buffer, sizeof buffer, &out, NULL)
                   && ((STORAGE_TEMPERATURE_DATA_DESCRIPTOR *)buffer)->InfoCount > 0;
        double degrees = read ? ((STORAGE_TEMPERATURE_DATA_DESCRIPTOR *)buffer)->TemperatureInfo[0].Temperature : 0;
        add(found, heat_record(name, degrees, read, "This drive doesn't give Windows its temperature (many USB "
                                                    "drives and older disks don't).", alloc), alloc);
        CloseHandle(h);
    }
}

/* the battery's own sensor, where it has one. (A battery without one takes milliseconds to say so, every time:
   once it has said so, it isn't asked again.) */
static volatile LONG battery_has_no_sensor;

static void battery_heat(List *found, Alloc alloc) {
    static const char *NO_SENSOR = "The battery doesn't give Windows its temperature (many laptop batteries keep it "
                                   "to the laptop's own controller).";
    if (battery_has_no_sensor) {
        SYSTEM_POWER_STATUS power;
        if (GetSystemPowerStatus(&power) && power.BatteryFlag != 128 && power.BatteryFlag != 255)
            add(found, heat_record("battery", 0, 0, NO_SENSOR, alloc), alloc);
        return;
    }
    HDEVINFO devices = SetupDiGetClassDevsA(&BATTERY_DEVICES, NULL, NULL, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (devices == INVALID_HANDLE_VALUE) return;
    SP_DEVICE_INTERFACE_DATA device = { sizeof device };
    if (SetupDiEnumDeviceInterfaces(devices, NULL, &BATTERY_DEVICES, 0, &device)) {
        DWORD need = 0;
        SetupDiGetDeviceInterfaceDetailA(devices, &device, NULL, 0, &need, NULL);
        SP_DEVICE_INTERFACE_DETAIL_DATA_A *detail = (SP_DEVICE_INTERFACE_DETAIL_DATA_A *)malloc(need);
        detail->cbSize = sizeof *detail;
        HANDLE h = INVALID_HANDLE_VALUE;
        if (SetupDiGetDeviceInterfaceDetailA(devices, &device, detail, need, NULL, NULL))
            h = CreateFileA(detail->DevicePath, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
        free(detail);
        if (h != INVALID_HANDLE_VALUE) {
            BATTERY_QUERY_INFORMATION query = { 0 };
            DWORD wait = 0, out;
            ULONG tenths = 0;   /* (tenths of a Kelvin) */
            int read = 0;
            if (DeviceIoControl(h, IOCTL_BATTERY_QUERY_TAG, &wait, sizeof wait, &query.BatteryTag,
                                sizeof query.BatteryTag, &out, NULL) && query.BatteryTag) {
                query.InformationLevel = BatteryTemperature;
                read = DeviceIoControl(h, IOCTL_BATTERY_QUERY_INFORMATION, &query, sizeof query, &tenths,
                                       sizeof tenths, &out, NULL) && tenths > 0;
                if (!read && GetLastError() == ERROR_INVALID_FUNCTION) battery_has_no_sensor = 1;
            }
            add(found, heat_record("battery", tenths / 10.0 - 273.15, read, NO_SENSOR, alloc), alloc);
            CloseHandle(h);
        }
    }
    SetupDiDestroyDeviceInfoList(devices);
}

/* list of records: name, degrees (Celsius; 0 where it can't be read), readable (yes/no), why (plain words, where
   it can't be read; "" where it can) */
__declspec(dllexport) int alk_sys_temperatures(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    List *found = list(8, alloc);
    processor_heat(found, alloc);
    InitOnceExecuteOnce(&nv.once, nv_load, NULL, NULL);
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
    drive_heat(found, alloc);
    battery_heat(found, alloc);
    *answer = (int64_t)(intptr_t)found;
    return 0;
}

/* --- fans ---------------------------------------------------------------------------------------------------- */

static const char *NO_FAN_SPEED =
    "Windows knows this fan is there (the computer's firmware lists it) but isn't told how fast it turns: on most "
    "laptops only the maker's own software reads that, from the laptop's embedded controller, through a driver of "
    "its own.";

/* the cooling devices the firmware lists (SMBIOS structures of type 27): each one's kind and nominal speed */
static void firmware_fans(List *found, Alloc alloc) {
    DWORD size = GetSystemFirmwareTable('RSMB', 0, NULL, 0);
    if (!size) return;
    unsigned char *table = (unsigned char *)malloc(size);
    if (GetSystemFirmwareTable('RSMB', 0, table, size) != size) {
        free(table);
        return;
    }
    DWORD length = *(DWORD *)(table + 4);
    unsigned char *at = table + 8, *end = table + 8 + length;
    int number = 0;
    while (at + 4 <= end && at[0] != 127) {
        unsigned char type = at[0], formatted = at[1];
        unsigned char *strings = at + formatted;
        if (type == 27 && formatted >= 0x0E) {
            static const char *kinds[] = { "", "cooling device", "cooling device", "fan", "blower", "chip fan",
                                           "case fan", "power supply fan", "heat pipe", "cooling unit" };
            int kind = at[6] & 0x1F;   /* (its nominal speed, at 0x0C, is what it was made for, not how fast it turns) */
            char name[64];
            snprintf(name, sizeof name, "%s %d", kind > 0 && kind < 10 ? kinds[kind] : "cooling device", ++number);
            int64_t *r = record(4, alloc);
            r[0] = text_field(name, alloc);
            r[1] = bits(0);
            r[2] = 0;
            r[3] = text_field(NO_FAN_SPEED, alloc);
            add(found, r, alloc);
        }
        unsigned char *next = strings;   /* (the strings after it end with two zeros) */
        while (next + 1 < end && (next[0] || next[1])) next++;
        at = next + 2;
    }
    free(table);
}

/* list of records: name, speed (% of its highest; 0 where it can't be read), readable (yes/no), why */
__declspec(dllexport) int alk_sys_fans(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values, (void)problem;
    List *found = list(8, alloc);
    InitOnceExecuteOnce(&nv.once, nv_load, NULL, NULL);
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
        int64_t *r = record(4, alloc);
        r[0] = text_field(said, alloc);
        r[1] = bits(result == NV_OK ? percent : 0);
        r[2] = result == NV_OK;
        r[3] = text_field(result == NV_OK ? "" : "NVIDIA's management library says this card's fan speed can't be "
                          "read (on a laptop, the laptop runs the fans, not the graphics card).", alloc);
        add(found, r, alloc);
    }
    firmware_fans(found, alloc);
    *answer = (int64_t)(intptr_t)found;
    return 0;
}
