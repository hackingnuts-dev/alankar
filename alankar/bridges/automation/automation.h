/* What the automation pillar's C files share: how values are given and made, text in UTF-8 and UTF-16, and asking
   the person (each change to files, each click and key that could change or send something, is shown and agreed to
   first). */

#ifndef ALANKAR_AUTOMATION_H
#define ALANKAR_AUTOMATION_H

#include <stddef.h>
#include <stdint.h>
#include <wchar.h>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

char *au_text(const char *s, Alloc alloc);
int au_fail(char **problem, Alloc alloc, const char *format, ...);
List *au_list(int64_t capacity, Alloc alloc);
void au_push(List *list, int64_t item, Alloc alloc);
wchar_t *au_wide(const char *utf8);                    /* malloc'd */
char *au_utf8(const wchar_t *wide, int length);        /* malloc'd; length -1: up to the 0 */
static inline const char *au_text_of(int64_t value) { return (const char *)(intptr_t)value; }

/* Did the person agree? "yes" or "y" (any case, spaces round it); "all" also agrees, and agrees to the rest of the
   same kind of question for the rest of the run (returns 2). */
int au_agreed(const char *answer);

/* A growing piece of text (UTF-8). */
typedef struct {
    char *text;
    size_t length, room;
} AuText;
void au_put(AuText *t, const char *s);
void au_putf(AuText *t, const char *format, ...);

#endif
