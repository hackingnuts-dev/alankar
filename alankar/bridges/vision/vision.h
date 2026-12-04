/* What the images and vision pillar's C files share: a picture, held as 8-bit RGBA pixels, row by row from the top
   left. */

#ifndef ALANKAR_VISION_H
#define ALANKAR_VISION_H

#include <stdint.h>

typedef void *(*Alloc)(int64_t);
typedef struct {
    int64_t length, capacity;
    int64_t *items;
} List;

/* A picture record's fields, in order (pillar.py: PICTURE); a face's and a thing's (FACE, THING). */
enum { P_WIDTH, P_HEIGHT, P_FILE, P_PIXELS, PICTURE_FIELDS };
enum { F_X, F_Y, F_WIDTH, F_HEIGHT, F_CONFIDENCE, FACE_FIELDS };
enum { T_NAME, T_X, T_Y, T_WIDTH, T_HEIGHT, T_CONFIDENCE, THING_FIELDS };

typedef struct VisPicture {
    int64_t width, height;
    unsigned char *rgba;           /* NULL while a picture read from a file is put aside (see pixels_of) */
    char file[1040];               /* the file it was read from ("" if it was made) */
    struct VisPicture *newer, *older;  /* (pictures read from files whose pixels are held, most recently used first) */
    uint64_t used;
} VisPicture;

VisPicture *vis_picture_of(int64_t record);
/* Its pixels, read again from its file if they were put aside to make room; NULL (with the problem said) if the
   file can't be read any more. */
unsigned char *vis_pixels(VisPicture *picture, char **problem, Alloc alloc);
/* A new picture (its pixels uninitialised, or NULL if there isn't the memory), and the record that holds it. */
VisPicture *vis_new(int64_t width, int64_t height);
int64_t *vis_record(VisPicture *picture, Alloc alloc);
char *vis_text(const char *s, Alloc alloc);
int vis_fail(char **problem, Alloc alloc, const char *format, ...);
int64_t vis_bits(double value);

/* RGBA pixels resized (high quality, with sRGB and alpha handled), into out (ow by oh). */
void vis_resize(const unsigned char *in, int64_t w, int64_t h, unsigned char *out, int64_t ow, int64_t oh);
/* A box drawn on the pixels (x, y from 0), thickness pixels wide, in one colour. */
void vis_draw_box(VisPicture *p, int64_t x, int64_t y, int64_t w, int64_t h, int64_t thickness,
                  const unsigned char colour[3]);
/* The pixels in a box blurred (strongly enough that a face can't be made out). */
void vis_blur_box(VisPicture *p, int64_t x, int64_t y, int64_t w, int64_t h);

#endif
