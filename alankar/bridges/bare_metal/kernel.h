/* What the parts of Alankar OS's kernel share. */

#ifndef ALANKAR_KERNEL_H
#define ALANKAR_KERNEL_H

#include "efi.h"

typedef __builtin_va_list va_list;
#define va_start(list, last) __builtin_va_start(list, last)
#define va_end(list) __builtin_va_end(list)
#define va_arg(list, kind) __builtin_va_arg(list, kind)
#define NULL ((void *)0)

extern efi_system_table *alk_os_system;

/* the screen (kernel.c) */
void alk_os_show(const char *text, usize size, int colour);
void alk_os_show_text(const char *text, int colour);
#define SHOWN EFI_LIGHTGRAY        /* what a program shows */
#define PROBLEM EFI_LIGHTRED       /* a problem that stops it */
#define NOTICE EFI_LIGHTCYAN       /* what Alankar OS itself says */

/* stopping and ending (kernel.c) */
_Noreturn void alk_os_finish(int code);
_Noreturn void alk_os_panic(const char *message);

/* the clock (kernel.c) */
int alk_os_ticks(i64 *into);
int alk_os_ticks_per_second(i64 *into);

/* steps at the same time, taking turns (tasks.c) */
int alk_os_taking_turns(void);
void alk_os_sleep(u32 milliseconds);
void alk_os_line_shown(void);
void alk_os_stop_taking_turns(void);

/* memory (memory.c) */
void alk_os_memory_start(void);
void *alk_alloc(i64 size);
void alk_free(void *piece);

/* the small C library (libc.c) */
void *memcpy(void *to, const void *from, usize size);
void *memset(void *to, int value, usize size);
usize strlen(const char *text);
int vsnprintf(char *into, usize room, const char *form, va_list values);
int snprintf(char *into, usize room, const char *form, ...);

#endif
