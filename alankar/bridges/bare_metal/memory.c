/* Alankar OS's memory. At the start the kernel takes one block of memory from the firmware (MEMORY_SIZE), and
   every piece a program uses comes from that block, handed out in order. Nothing is given back automatically:
   there is no automatic memory handling on bare metal.

   Each piece starts with a 16-byte header holding its size, so a piece can be made bigger (copied to a new place
   with the old one left where it was). */

#include "kernel.h"

#define MEMORY_SIZE (32ULL << 20)   /* 32 MB */
#define HEADER 16
#define ALIGN 16

static u8 *memory_start, *memory_next, *memory_end;

void alk_os_memory_start(void) {
    u64 address = 0;
    if (alk_os_system->boot_services->allocate_pages(EFI_ALLOCATE_ANY_PAGES, EFI_LOADER_DATA, MEMORY_SIZE / 4096,
                                                     &address) != EFI_SUCCESS)
        alk_os_panic("Alankar OS couldn't get 32 MB of memory from the computer's firmware.");
    memory_start = memory_next = (u8 *)address;
    memory_end = memory_start + MEMORY_SIZE;
}

void *alk_alloc(i64 size) {
    if (size < 0) size = 0;
    u64 need = ((u64)size + HEADER + ALIGN - 1) & ~(u64)(ALIGN - 1);
    if ((u64)(memory_end - memory_next) < need)
        alk_os_panic("The program has used all of its memory (32 MB), so it can't go on.");
    u8 *piece = memory_next;
    memory_next += need;
    *(u64 *)piece = (u64)size;
    return piece + HEADER;
}

void *alk_calloc(i64 count, i64 size) {
    void *piece = alk_alloc(count * size);
    memset(piece, 0, (usize)(count * size));
    return piece;
}

void *alk_realloc(void *piece, i64 size) {
    if (!piece) return alk_alloc(size);
    u64 old = *(u64 *)((u8 *)piece - HEADER);
    void *moved = alk_alloc(size);
    memcpy(moved, piece, (usize)(old < (u64)size ? old : (u64)size));
    return moved;
}

void alk_free(void *piece) { (void)piece; }  /* (nothing is given back) */

char *alk_os_strdup(const char *text) {
    usize size = strlen(text) + 1;
    char *copy = alk_alloc((i64)size);
    memcpy(copy, text, size);
    return copy;
}
