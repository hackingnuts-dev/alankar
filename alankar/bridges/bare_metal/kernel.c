/* Alankar OS's kernel: what a program built for bare metal stands on, in place of an operating system.

   The computer's firmware (UEFI) starts it at efi_main. The kernel takes the screen, the keyboard, the clock and a
   block of memory from the firmware, then runs the program (its main). The firmware's boot services stay as the
   kernel's drivers for the screen, keyboard and clock, the way an operating system's loader uses them; everything
   above them (the memory manager, the tasks taking turns, the shell) is Alankar OS's own.

   The kernel also has the runtime's helpers that would otherwise come from Windows and a C library: showing text,
   reading what is typed, stopping with a problem, ending. They have the same names as the runtime's own helpers
   (alankar/runtime/bare_metal.py says which), so the program's code is the same as for any other computer.

   It never writes to a disk and never changes the computer's boot settings: efi.h doesn't even name those
   services. When the program ends, it says so, waits for a key, and switches the computer off. */

#include "kernel.h"

efi_system_table *alk_os_system;
int _fltused = 0;  /* (Microsoft's compilers expect this name in any program that uses decimals) */

int main(void);  /* the program */

/* --- the screen ----------------------------------------------------------------------------------------------- */

static int current_colour = -1;

static void set_colour(int colour) {
    if (colour != current_colour) {
        alk_os_system->con_out->set_attribute(alk_os_system->con_out, (usize)colour);
        current_colour = colour;
    }
}

/* Whether the firmware's screen has this letter in its font. UEFI firmware has its standard font: the English
   alphabet and Western European letters (Latin-1), arrows, and lines and blocks for drawing boxes; not, for
   example, Hindi or Japanese, which would show as nothing at all. (Its TestString says yes to those too, so it
   can't be asked.) */
static int can_show(u32 letter) {
    return (letter >= 0x20 && letter < 0x7F) || (letter >= 0xA0 && letter <= 0xFF) ||
           (letter >= 0x2190 && letter <= 0x2193) || (letter >= 0x2500 && letter <= 0x25FF);
}

/* Show UTF-8 text in a colour. The firmware's screen takes UCS-2 text, and starts a new line with \r\n. A letter
   its font doesn't have is shown as '?'. */
void alk_os_show(const char *text, usize size, int colour) {
    char16 wide[130];
    usize used = 0, at = 0;
    set_colour(colour);
    while (at < size) {
        u32 letter = (u8)text[at++];
        if (letter >= 0xC0 && letter < 0xE0 && at < size) {
            letter = ((letter & 0x1F) << 6) | ((u8)text[at++] & 0x3F);
        } else if (letter >= 0xE0 && letter < 0xF0 && at + 1 < size) {
            letter = ((letter & 0x0F) << 12) | (((u8)text[at] & 0x3F) << 6) | ((u8)text[at + 1] & 0x3F);
            at += 2;
        } else if (letter >= 0xF0) {          /* outside what the screen can show */
            while (at < size && ((u8)text[at] & 0xC0) == 0x80) at++;
            letter = '?';
        } else if (letter >= 0x80) {
            letter = '?';
        }
        if (letter >= 0x7F && !can_show(letter)) letter = '?';
        if (letter < 0x20 && letter != '\n' && letter != '\b' && letter != '\t') continue;  /* (control codes) */
        if (letter == '\n') wide[used++] = '\r';
        wide[used++] = (char16)letter;
        if (used >= 126) {
            wide[used] = 0;
            alk_os_system->con_out->output_string(alk_os_system->con_out, wide);
            used = 0;
        }
    }
    if (used) {
        wide[used] = 0;
        alk_os_system->con_out->output_string(alk_os_system->con_out, wide);
    }
}

void alk_os_show_text(const char *text, int colour) { alk_os_show(text, strlen(text), colour); }

/* The runtime's output helpers (alankar/runtime/output.py on Windows): here, straight to the screen. */
void alk_out_write(const char *data, i64 size, int line_end) {
    alk_os_show(data, (usize)size, SHOWN);
    if (line_end & 1) {
        alk_os_show("\n", 1, SHOWN);
        alk_os_line_shown();  /* (steps running at the same time take turns) */
    }
}
void alk_out_line(const char *text) { alk_out_write(text, (i64)strlen(text), 1); }
void alk_out_text(const char *text) { alk_out_write(text, (i64)strlen(text), 0); }
void alk_out_flush(void) {}
int alk_flush_everything(void *stream) { (void)stream; return 0; }
int alk_putchar(int letter) { char one = (char)letter; alk_out_write(&one, 1, 0); return letter; }

int alk_printf(const char *form, ...) {
    char made[2048];
    va_list values;
    va_start(values, form);
    int length = vsnprintf(made, sizeof made, form, values);
    va_end(values);
    alk_out_write(made, length < (int)sizeof made ? length : (int)sizeof made - 1, 0);
    return length;
}

/* stdin, stdout and stderr: the keyboard, the screen, and the screen in red */
#define STREAM_IN ((void *)1)
#define STREAM_OUT ((void *)2)
#define STREAM_PROBLEMS ((void *)3)

void *alk_os_stream(int number) { return number == 0 ? STREAM_IN : number == 2 ? STREAM_PROBLEMS : STREAM_OUT; }

int fputs(const char *text, void *stream) {
    alk_os_show_text(text, stream == STREAM_PROBLEMS ? PROBLEM : SHOWN);
    return 0;
}
int fputc(int letter, void *stream) { char one = (char)letter; alk_os_show(&one, 1, stream == STREAM_PROBLEMS ? PROBLEM : SHOWN); return letter; }
int fflush(void *stream) { (void)stream; return 0; }

int fprintf(void *stream, const char *form, ...) {
    char made[2048];
    va_list values;
    va_start(values, form);
    int length = vsnprintf(made, sizeof made, form, values);
    va_end(values);
    alk_os_show(made, length < (int)sizeof made ? (usize)length : sizeof made - 1,
                stream == STREAM_PROBLEMS ? PROBLEM : SHOWN);
    return length;
}

/* --- the keyboard ---------------------------------------------------------------------------------------------- */

/* Wait for one key, and give back what it typed (0 for a key that types nothing) and its scan code. */
static efi_input_key next_key(void) {
    efi_input_key key;
    for (;;) {
        if (alk_os_taking_turns()) {  /* other steps run while no key has been pressed */
            if (alk_os_system->boot_services->check_event(alk_os_system->con_in->wait_for_key) != EFI_SUCCESS) {
                alk_os_sleep(10);
                continue;
            }
            if (alk_os_system->con_in->read_key_stroke(alk_os_system->con_in, &key) == EFI_SUCCESS) return key;
            continue;
        }
        usize which;
        alk_os_system->boot_services->wait_for_event(1, &alk_os_system->con_in->wait_for_key, &which);
        if (alk_os_system->con_in->read_key_stroke(alk_os_system->con_in, &key) == EFI_SUCCESS) return key;
    }
}

/* UEFI's scan codes, for the keys that type no letter (UEFI specification, "EFI Scan Codes"). */
static const char *const KEY_NAMES[] = {
    0, "up", "down", "right", "left", "home", "end", "insert", "delete", "page up", "page down",
    "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12", "escape",
};

static char *copy_of(const char *text) {
    usize size = strlen(text) + 1;
    char *made = alk_alloc((i64)size);
    memcpy(made, text, size);
    return made;
}

/* 'the next key pressed': the letter typed, as UTF-8 text, or the key's name. A key that is neither (Shift on
   its own, say, where the firmware reports it) is waited past. Nothing is shown. */
char *alk_next_key(void) {
    alk_os_system->con_out->enable_cursor(alk_os_system->con_out, 1);
    for (;;) {
        efi_input_key key = next_key();
        u32 letter = key.letter;
        if (letter == 0) {
            if (key.scan_code < sizeof KEY_NAMES / sizeof KEY_NAMES[0] && KEY_NAMES[key.scan_code])
                return copy_of(KEY_NAMES[key.scan_code]);
            continue;
        }
        if (letter == '\r' || letter == '\n') return copy_of("enter");
        if (letter == 8) return copy_of("backspace");
        if (letter == 9) return copy_of("tab");
        if (letter == 27) return copy_of("escape");
        if (letter < 32 || (letter >= 0xD800 && letter < 0xE000)) continue;
        char *made = alk_alloc(4);
        usize count = 0;
        if (letter < 0x80) made[count++] = (char)letter;
        else if (letter < 0x800) { made[count++] = (char)(0xC0 | (letter >> 6)); made[count++] = (char)(0x80 | (letter & 0x3F)); }
        else { made[count++] = (char)(0xE0 | (letter >> 12)); made[count++] = (char)(0x80 | ((letter >> 6) & 0x3F));
               made[count++] = (char)(0x80 | (letter & 0x3F)); }
        made[count] = 0;
        return made;
    }
}

/* What the person types, shown as they type it, up to Enter (the runtime's 'ask'). Backspace takes back a letter. */
char *alk_read_line(const char *prompt) {
    usize room = 256, used = 0;
    char *line = alk_alloc((i64)room);
    alk_os_show_text(prompt, SHOWN);
    alk_os_system->con_out->enable_cursor(alk_os_system->con_out, 1);
    for (;;) {
        efi_input_key key = next_key();
        u32 letter = key.letter;
        if (letter == '\r' || letter == '\n') break;
        if (letter == 8) {                                       /* Backspace: take back the last letter typed */
            if (used) {
                do used--; while (used && ((u8)line[used] & 0xC0) == 0x80);
                alk_os_show("\b \b", 3, SHOWN);
            }
            continue;
        }
        if (letter < 32) continue;                               /* a key that types nothing */
        char bytes[3];
        usize count = 0;
        if (letter < 0x80) bytes[count++] = (char)letter;
        else if (letter < 0x800) { bytes[count++] = (char)(0xC0 | (letter >> 6)); bytes[count++] = (char)(0x80 | (letter & 0x3F)); }
        else { bytes[count++] = (char)(0xE0 | (letter >> 12)); bytes[count++] = (char)(0x80 | ((letter >> 6) & 0x3F));
               bytes[count++] = (char)(0x80 | (letter & 0x3F)); }
        if (used + count + 1 > room) {
            char *bigger = alk_alloc((i64)(room * 2));
            memcpy(bigger, line, used);
            room *= 2;
            line = bigger;
        }
        memcpy(line + used, bytes, count);
        used += count;
        alk_os_show(bytes, count, SHOWN);
    }
    alk_os_show("\n", 1, SHOWN);
    line[used] = 0;
    return line;
}

/* --- the clock --------------------------------------------------------------------------------------------- */

void alk_os_wait_ms(u32 milliseconds) {
    if (alk_os_taking_turns()) alk_os_sleep(milliseconds);  /* (the other steps run meanwhile) */
    else alk_os_system->boot_services->stall((usize)milliseconds * 1000);
}

typedef struct { u16 year, month, day_of_week, day, hour, minute, second, milliseconds; } windows_time;

/* The date and time, from the computer's clock (as Windows' GetLocalTime gives them). */
void alk_os_local_time(windows_time *into) {
    efi_time now;
    memset(&now, 0, sizeof now);
    if (alk_os_system->runtime_services->get_time(&now, NULL) != EFI_SUCCESS) {
        now.year = 2000; now.month = 1; now.day = 1;
    }
    into->year = now.year; into->month = now.month; into->day = now.day;
    into->hour = now.hour; into->minute = now.minute; into->second = now.second;
    into->milliseconds = (u16)(now.nanosecond / 1000000);
    /* the day of the week (0 is Sunday), by Sakamoto's method */
    static const int shift[] = {0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4};
    int year = now.year - (now.month < 3);
    into->day_of_week = (u16)((year + year / 4 - year / 100 + year / 400 + shift[(now.month + 11) % 12] + now.day) % 7);
}

static inline u64 time_stamp(void) {
    u32 low, high;
    __asm__ volatile("rdtsc" : "=a"(low), "=d"(high));
    return ((u64)high << 32) | low;
}

static u64 stamps_per_second;

/* Measuring how long something takes: the processor's time-stamp counter, measured against the firmware's timer. */
int alk_os_ticks_per_second(i64 *into) {
    if (!stamps_per_second) {
        u64 start = time_stamp();
        alk_os_system->boot_services->stall(20000);
        stamps_per_second = (time_stamp() - start) * 50;
        if (!stamps_per_second) stamps_per_second = 1;
    }
    *into = (i64)stamps_per_second;
    return 1;
}
int alk_os_ticks(i64 *into) { *into = (i64)time_stamp(); return 1; }

/* --- random numbers ---------------------------------------------------------------------------------------- */

static u64 stirred;

/* A random 32-bit number (as Windows' rand_s gives it): the processor's own random numbers (RDRAND) where it has
   them, otherwise its time-stamp counter, stirred (xorshift). */
int alk_os_random(u32 *into) {
    u32 features_c, unused;
    __asm__ volatile("cpuid" : "=c"(features_c), "=a"(unused) : "a"(1), "c"(0) : "ebx", "edx");
    if (features_c & (1u << 30)) {
        for (int tries = 0; tries < 10; tries++) {
            u32 made;
            u8 good;
            __asm__ volatile("rdrand %0; setc %1" : "=r"(made), "=qm"(good));
            if (good) { *into = made; return 0; }
        }
    }
    if (!stirred) stirred = time_stamp() | 1;
    stirred ^= stirred << 13;
    stirred ^= stirred >> 7;
    stirred ^= stirred << 17;
    *into = (u32)(stirred >> 16) ^ (u32)time_stamp();
    return 0;
}

/* (one thing runs at a time, so there is nothing to lock) */
void alk_os_lock(void *lock) { (void)lock; }
void alk_os_unlock(void *lock) { (void)lock; }
int alk_os_close(void *handle) { (void)handle; return 1; }

/* --- ending ------------------------------------------------------------------------------------------------- */

static void (*at_end[8])(void);
static int at_end_count;

int alk_os_at_end(void (*step)(void)) {
    if (at_end_count < 8) at_end[at_end_count++] = step;
    return 0;
}

/* The program has ended (code 0) or stopped with a problem: say so, wait for a key, and switch the computer off. */
/* 'restart the computer' and 'switch the computer off': straight away, once the program's steps for its end have
   run (what is still to be shown, shown). */
static _Noreturn void reset(efi_reset_type how, const char *saying) {
    alk_os_stop_taking_turns();
    while (at_end_count) at_end[--at_end_count]();
    alk_os_show_text(saying, NOTICE);
    alk_os_system->boot_services->stall(300000);  /* (long enough to read it) */
    alk_os_system->runtime_services->reset_system(how, EFI_SUCCESS, 0, NULL);
    for (;;) __asm__ volatile("hlt");
}

i64 alk_restart(void) { reset(EFI_RESET_COLD, "\nAlankar OS is restarting the computer.\n"); }
i64 alk_switch_off(void) { reset(EFI_RESET_SHUTDOWN, "\nAlankar OS is switching the computer off.\n"); }

_Noreturn void alk_os_finish(int code) {
    alk_os_stop_taking_turns();  /* (whatever else was running at the same time stops here) */
    while (at_end_count) at_end[--at_end_count]();
    alk_os_show_text(code == 0 ? "\nAlankar OS has finished." : "\nAlankar OS stopped because of the problem above.",
                     NOTICE);
    alk_os_show_text(" Press any key to switch the computer off.\n", NOTICE);
    next_key();
    alk_os_system->runtime_services->reset_system(EFI_RESET_SHUTDOWN, EFI_SUCCESS, 0, NULL);
    for (;;) __asm__ volatile("hlt");
}

_Noreturn void alk_exit(int code) { alk_os_finish(code); }

_Noreturn void alk_os_panic(const char *message) {
    alk_os_show_text(message, PROBLEM);
    alk_os_show_text("\n", PROBLEM);
    alk_os_finish(1);
}

_Noreturn void alk_stop(const char *message) { alk_os_panic(message); }

_Noreturn void alk_stop_with(const char *form, double value) {
    char made[1024];
    snprintf(made, sizeof made, form, value);
    alk_os_panic(made);
}

/* --- starting ----------------------------------------------------------------------------------------------- */

efi_status efi_main(efi_handle image, efi_system_table *system) {
    (void)image;
    alk_os_system = system;
    system->boot_services->set_watchdog_timer(0, 0, 0, NULL);  /* (the firmware would restart the computer after
                                                                   5 minutes otherwise, thinking it was stuck) */
    /* the screen's largest text mode (the firmware starts with 80 by 25 letters, in the middle of the screen) */
    usize best = 0, most = 0;
    for (i32 mode = 0; mode < system->con_out->mode->max_mode; mode++) {
        usize columns, rows;
        if (system->con_out->query_mode(system->con_out, (usize)mode, &columns, &rows) == EFI_SUCCESS &&
            columns * rows > most) {
            most = columns * rows;
            best = (usize)mode;
        }
    }
    if (most) system->con_out->set_mode(system->con_out, best);
    system->con_out->clear_screen(system->con_out);
    alk_os_memory_start();
    alk_os_finish(main());
}

/* Big pieces of the stack are touched a page at a time, in order, as Windows expects (the compiler calls this for
   them). The firmware's stack has no guard pages, so there is nothing to do but keep the registers as they were. */
__attribute__((naked)) void __chkstk(void) { __asm__ volatile("ret"); }
