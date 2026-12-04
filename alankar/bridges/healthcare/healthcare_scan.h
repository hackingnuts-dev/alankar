/* What the healthcare pillar's scan files share: a medical scan (a DICOM series) read into memory, its contrast and
   its marks. An educational tool, not a medical device. */

#ifndef ALANKAR_HEALTHCARE_SCAN_H
#define ALANKAR_HEALTHCARE_SCAN_H

#include <stdint.h>

/* A scan record's fields, in order (see pillar.py: SCAN). Decimals are kept as their bits. */
enum { S_SLICES, S_ROWS, S_COLUMNS, S_WIDTH, S_HEIGHT, S_DEPTH, S_MODALITY, S_DESCRIPTION, S_LOW, S_HIGH, S_PIXELS,
       SCAN_FIELDS };
enum { SM_SLICE, SM_X, SM_Y, SM_LABEL, SCAN_MARK_FIELDS };

typedef struct {
    int64_t slice;          /* from 1 */
    double x, y;            /* pixels, from 1 at the top left */
    char label[160];
} HcScanMark;

typedef struct {
    int64_t columns, rows, slices;
    int16_t *values;        /* slices * rows * columns, in Hounsfield units for CT (or the scanner's own units) */
    double spacing_x, spacing_y, spacing_z;   /* millimetres between pixels across, down, and between slices */
    double low, high;       /* the contrast it was saved with (or one that suits it) */
    char modality[17], description[129], folder[520];
    HcScanMark *marks;      /* (shared by every contrast of the same scan) */
    int64_t mark_count, mark_capacity;
} HcScan;

HcScan *hc_scan_of(int64_t value);     /* the scan inside a scan record */
double hc_scan_decimal(int64_t bits);  /* a decimal field's value */
int64_t hc_scan_bits(double value);

/* The text a scan's folder's NOTICE.txt (or the one above it) gives, for an About box; "" if there is none. */
const char *hc_scan_notice(const HcScan *scan);

#endif
