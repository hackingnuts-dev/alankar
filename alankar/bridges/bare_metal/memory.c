/* Alankar OS's memory manager.

   At the start the kernel takes one block of memory from the firmware (MEMORY_SIZE), and every piece a program
   uses comes from it. A piece that is given back (free) can be handed out again: pieces next to each other that
   are both free are joined into one, so memory doesn't break up into pieces too small to use.

   The block is a row of pieces, one after another. Each starts with a 16-byte header:

       size     the whole piece's size in bytes, header included (a multiple of 16); its lowest bit says the piece
                is in use, and the next bit says the piece just before it is in use
       asked    for a piece in use: the size the program asked for, with a check mark (MARK) in its top 16 bits,
                so a piece given back twice, or something that was never a piece, is caught

   A free piece holds two links in the free list, after its header, and its size again in its last 8 bytes, so the
   piece after it can find where it starts (to join with it). Free pieces are kept in lists by size (each list
   holds pieces from 2^n to 2^(n+1) bytes), so finding one big enough doesn't mean looking through them all.

   The end of the block has a header of size 0 marked as in use, so joining never goes past it.

   This file is portable C apart from where its memory comes from, so the tests also build it for Windows and
   check it against a model (tests/test_bare_metal.py). */

#ifdef ALANKAR_TESTING  /* (built for the tests on Windows or Linux: the functions get their own names) */
#define NAME(name) alk_test_##name
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else  /* (on Linux, a .so) */
#define EXPORT __attribute__((visibility("default")))
#endif
typedef unsigned char u8;
typedef unsigned long long u64;
typedef signed long long i64;
typedef u64 usize;
#define NULL ((void *)0)
static void *copy_bytes(void *to, const void *from, usize size) {
    u8 *t = to;
    const u8 *f = from;
    while (size--) *t++ = *f++;
    return to;
}
static void set_bytes(void *to, int value, usize size) {
    u8 *t = to;
    while (size--) *t++ = (u8)value;
}
EXPORT const char *alk_test_problem;  /* what would have stopped the program, instead of stopping the tests */
#define PROBLEM_STOPS(message) do { alk_test_problem = (message); return NULL; } while (0)
#define PROBLEM_STOPS_VOID(message) do { alk_test_problem = (message); return; } while (0)
#else
#include "kernel.h"
#define NAME(name) name
#define EXPORT
#define copy_bytes memcpy
#define set_bytes memset
#define PROBLEM_STOPS(message) alk_os_panic(message)
#define PROBLEM_STOPS_VOID(message) alk_os_panic(message)
#endif

#define MEMORY_SIZE (64ULL << 20)   /* 64 MB */
#define HEADER 16
#define SMALLEST 48                 /* a header, two links and the size at the end */
#define IN_USE 1ULL
#define BEFORE_IN_USE 2ULL
#define FLAGS 15ULL
#define MARK 0xA1C0ULL              /* "Alankar OS": in the top 16 bits of a piece in use's 'asked' */
#define LISTS 48

typedef struct piece {
    u64 size;
    u64 asked;
    struct piece *next, *previous;  /* (in the free list: only while the piece is free) */
} piece;

static u8 *memory_start, *memory_end;
static piece *free_pieces[LISTS];
static u64 used_bytes, used_pieces;

static u64 size_of(piece *p) { return p->size & ~FLAGS; }
static piece *after(piece *p) { return (piece *)((u8 *)p + size_of(p)); }
static void *inside(piece *p) { return (u8 *)p + HEADER; }
static piece *piece_of(void *inside) { return (piece *)((u8 *)inside - HEADER); }

static int list_for(u64 size) {
    int n = 0;
    while (size >= 2 * SMALLEST && n < LISTS - 1) { size >>= 1; n++; }
    return n;
}

static void take_out(piece *p) {
    if (p->previous) p->previous->next = p->next;
    else free_pieces[list_for(size_of(p))] = p->next;
    if (p->next) p->next->previous = p->previous;
}

/* Make p a free piece of this size (its own flag for the piece before it kept), and put it in its list. */
static void make_free(piece *p, u64 size) {
    p->size = size | (p->size & BEFORE_IN_USE);
    p->asked = 0;
    *(u64 *)((u8 *)p + size - 8) = size;
    int n = list_for(size);
    p->previous = NULL;
    p->next = free_pieces[n];
    if (p->next) p->next->previous = p;
    free_pieces[n] = p;
    piece *next = after(p);
    next->size &= ~BEFORE_IN_USE;
}

/* Set the whole block up as one free piece (and the end marker). */
static void start_with(u8 *start, u64 size) {
    memory_start = start;
    memory_end = start + (size & ~15ULL) - HEADER;
    for (int n = 0; n < LISTS; n++) free_pieces[n] = NULL;
    used_bytes = used_pieces = 0;
    piece *end = (piece *)memory_end;
    end->size = 0 | IN_USE;
    end->asked = MARK << 48;
    piece *first = (piece *)memory_start;
    first->size = BEFORE_IN_USE;  /* (nothing before it to join with) */
    make_free(first, (u64)(memory_end - memory_start));
}

#ifdef ALANKAR_TESTING
EXPORT void alk_test_memory_start(void *start, u64 size) { start_with(start, size); alk_test_problem = NULL; }
#else
void alk_os_memory_start(void) {
    u64 address = 0;
    if (alk_os_system->boot_services->allocate_pages(EFI_ALLOCATE_ANY_PAGES, EFI_LOADER_DATA, MEMORY_SIZE / 4096,
                                                     &address) != EFI_SUCCESS)
        alk_os_panic("Alankar OS couldn't get 64 MB of memory from the computer's firmware.");
    start_with((u8 *)address, MEMORY_SIZE);
}
#endif

/* Use the first need bytes of free piece p (already out of its list); what is left over, if it is big enough to
   be a piece, becomes a free piece of its own. */
static void *use(piece *p, u64 need, u64 asked) {
    u64 size = size_of(p);
    if (size - need >= SMALLEST) {
        piece *rest = (piece *)((u8 *)p + need);
        rest->size = BEFORE_IN_USE;
        make_free(rest, size - need);
        size = need;
    }
    p->size = size | IN_USE | (p->size & BEFORE_IN_USE);
    p->asked = (MARK << 48) | asked;
    after(p)->size |= BEFORE_IN_USE;
    used_bytes += size;
    used_pieces++;
    return inside(p);
}

static u64 needed(i64 size) {
    u64 need = ((u64)(size < 0 ? 0 : size) + HEADER + 15) & ~15ULL;
    return need < SMALLEST ? SMALLEST : need;
}

EXPORT void *NAME(alk_alloc)(i64 size) {
    if (size < 0) size = 0;
    if ((u64)size > MEMORY_SIZE) PROBLEM_STOPS("The program has used all of its memory (64 MB), so it can't go on.");
    u64 need = needed(size);
    for (int n = list_for(need); n < LISTS; n++) {
        for (piece *p = free_pieces[n]; p; p = p->next) {
            if (size_of(p) >= need) {
                take_out(p);
                return use(p, need, (u64)size);
            }
        }
    }
    PROBLEM_STOPS("The program has used all of its memory (64 MB), so it can't go on.");
}

static int is_a_piece_in_use(piece *p) {
    return (u8 *)p >= memory_start && (u8 *)p < memory_end && ((u64)p & 15) == 0 && (p->size & IN_USE) &&
           (p->asked >> 48) == MARK;
}

EXPORT void NAME(alk_free)(void *given) {
    if (!given) return;
    piece *p = piece_of(given);
    if (!is_a_piece_in_use(p))
        PROBLEM_STOPS_VOID("Alankar OS was given back memory that wasn't in use, so it stopped the program. "
                           "(This is a mistake in Alankar, not in your program.)");
    u64 size = size_of(p);
    used_bytes -= size;
    used_pieces--;
    piece *next = after(p);
    if (!(next->size & IN_USE)) {          /* join with the free piece after it */
        take_out(next);
        size += size_of(next);
    }
    if (!(p->size & BEFORE_IN_USE)) {      /* and with the free piece before it */
        u64 before = *(u64 *)((u8 *)p - 8);
        piece *previous = (piece *)((u8 *)p - before);
        take_out(previous);
        size += before;
        p = previous;
    }
    p->size &= ~IN_USE;
    make_free(p, size);
}

EXPORT void *NAME(alk_calloc)(i64 count, i64 size) {
    void *made = NAME(alk_alloc)(count * size);
    if (made) set_bytes(made, 0, (usize)(count * size));
    return made;
}

EXPORT void *NAME(alk_realloc)(void *given, i64 size) {
    if (!given) return NAME(alk_alloc)(size);
    piece *p = piece_of(given);
    if (!is_a_piece_in_use(p))
        PROBLEM_STOPS("Alankar OS was asked to resize memory that wasn't in use, so it stopped the program. "
                      "(This is a mistake in Alankar, not in your program.)");
    if (size < 0) size = 0;
    u64 need = needed(size), have = size_of(p), asked = p->asked & ((1ULL << 48) - 1);
    if (need <= have) {                     /* it fits already */
        p->asked = (MARK << 48) | (u64)size;
        return given;
    }
    piece *next = after(p);
    if (!(next->size & IN_USE) && have + size_of(next) >= need) {  /* grow into the free piece after it */
        take_out(next);
        u64 together = have + size_of(next);
        used_bytes -= have;
        used_pieces--;
        p->size = together | (p->size & BEFORE_IN_USE);  /* (as one free piece, out of the lists, then used) */
        return use(p, need, (u64)size);
    }
    void *moved = NAME(alk_alloc)(size);
    if (!moved) return NULL;
    copy_bytes(moved, given, (usize)asked);
    NAME(alk_free)(given);
    return moved;
}

/* How much memory is free, and how much is in use, in bytes (headers included). */
EXPORT i64 NAME(alk_free_memory)(void) { return (i64)((u64)(memory_end - memory_start) - used_bytes); }
EXPORT i64 NAME(alk_used_memory)(void) { return (i64)used_bytes; }
EXPORT i64 NAME(alk_os_pieces_in_use)(void) { return (i64)used_pieces; }

/* The biggest piece that could be handed out now. */
EXPORT i64 NAME(alk_os_largest_free)(void) {
    u64 largest = 0;
    for (int n = 0; n < LISTS; n++)
        for (piece *p = free_pieces[n]; p; p = p->next)
            if (size_of(p) > largest) largest = size_of(p);
    return largest ? (i64)(largest - HEADER) : 0;
}

/* Every piece, in order, checked: their sizes add up to the block, no two free pieces are next to each other, and
   each free piece is in its list. 1 if all is well. */
EXPORT int NAME(alk_os_memory_is_sound)(void) {
    u64 free_counted = 0, used_counted = 0;
    int last_free = 0;
    piece *p = (piece *)memory_start;
    while ((u8 *)p < memory_end) {
        u64 size = size_of(p);
        if (size < SMALLEST || (size & 15) || (u8 *)p + size > memory_end) return 0;
        int in_use = (p->size & IN_USE) != 0;
        if (!last_free != ((p->size & BEFORE_IN_USE) != 0)) return 0;
        if (in_use) {
            if ((p->asked >> 48) != MARK) return 0;
            used_counted += size;
        } else {
            if (last_free || *(u64 *)((u8 *)p + size - 8) != size) return 0;
            int found = 0;
            for (piece *q = free_pieces[list_for(size)]; q; q = q->next) if (q == p) { found = 1; break; }
            if (!found) return 0;
            free_counted += size;
        }
        last_free = !in_use;
        p = after(p);
    }
    return (u8 *)p == memory_end && used_counted == used_bytes &&
           free_counted + used_counted == (u64)(memory_end - memory_start);
}

char *alk_os_strdup(const char *text) {
    usize size = 0;
    while (text[size]) size++;
    size++;
    char *copy = NAME(alk_alloc)((i64)size);
    if (copy) copy_bytes(copy, text, size);
    return copy;
}
