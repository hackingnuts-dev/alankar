/* What the speech and language pillar's bridge files share: how values are given and made, and the signals pillar's
   sound record (alankar/bridges/signals/signals_bridge.c), which speech is heard from and spoken into. */

#ifndef ALANKAR_SPEECH_H
#define ALANKAR_SPEECH_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

/* A sound, as the signals pillar keeps it: its samples (-1 to 1), how many, and how many a second. */
typedef struct { int64_t count, rate; float *data; } Samples;
enum { S_LENGTH, S_RATE, S_LOUDNESS, S_SAMPLES, SOUND_FIELDS };

char *sp_text(const char *s, Alloc alloc);
int sp_fail(char **problem, Alloc alloc, const char *format, ...);
int64_t sp_bits(double value);
double sp_decimal(int64_t bits);
const Samples *sp_samples(int64_t sound);
int64_t *sp_sound(float *data, int64_t count, int64_t rate, Alloc alloc);  /* (data made with alloc) */
#ifdef _WIN32
void sp_exe_folder(wchar_t *out, size_t size);                             /* ends with a backslash */
#else
void sp_exe_folder8(char *out, size_t size);                               /* (Linux) UTF-8, ends with a / */
int sp_read_path(const char *path, char **text, size_t *length);          /* (Linux) as sp_read_file */
int sp_silent(void);                                                       /* (Linux) ALANKAR_SPEECH_SILENT=1 */
int sp_play_samples(const float *data, int64_t count, int64_t rate, char *why, size_t room);  /* (Linux) 0: played */
#endif
int sp_read_file(const wchar_t *path, char **text, size_t *length);       /* 0 when read (malloc'd, ends in 0) */

#ifdef __cplusplus
}
#endif

#endif
