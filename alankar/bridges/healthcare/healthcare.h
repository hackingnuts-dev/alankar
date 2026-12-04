/* The healthcare pillar's shared parts: what healthcare_bridge.c (reading heart signals and scans, finding beats)
   and healthcare_view.c (their windows and pictures, with raylib) both use.

   Everything here is for learning and prototypes: it is an educational tool, not a medical device. Its beats and
   heart rates are estimates, never a diagnosis. */

#ifndef ALANKAR_HEALTHCARE_H
#define ALANKAR_HEALTHCARE_H

#include <stdint.h>

#define HC_NOTICE "Educational tool, not a medical device"

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

/* A beat found in a heart signal. */
typedef struct {
    double time;       /* seconds from the start of the signal: its R wave's peak */
    double interval;   /* seconds since the beat before (0 for the first) */
    double width;      /* milliseconds: how long its QRS complex lasts, roughly */
    double shape;      /* how like the signal's usual beat it is: 1 the same, 0 nothing alike */
    int irregular;     /* 1 if it looks irregular (early, an unusual shape, wide, or after a long pause) */
    char why[80];      /* what looked irregular, in words ("" if nothing) */
} HcBeat;

/* A beat someone marked in the recording (a WFDB annotation file, NAME.atr, beside it). */
typedef struct { double time; char label[4]; } HcMark;

/* A heart signal's samples (the record's 'samples' field): one lead, in millivolts. */
typedef struct {
    int64_t count;
    double rate;           /* samples a second */
    float *mv;
    HcMark *marks;         /* the marked beats (may be none) */
    int64_t mark_count;
    HcBeat *beats;         /* found when first asked for, then kept */
    int64_t beat_count;
    int found;
    char lead[32];         /* the lead's name ("MLII", "ECG I", ...) */
} HcSignal;

/* The beats in a heart signal (found the first time this is called). */
const HcBeat *hc_beats(HcSignal *s, int64_t *count);
/* What a mark's label means ("N" -> "normal beat"). */
const char *hc_mark_meaning(const char *label);
/* The heart rate over these beats (beats a minute, from the median interval), or 0 with fewer than two. */
double hc_rate_of(const HcBeat *beats, int64_t count);

#endif
