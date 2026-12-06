/* The AI pillar's pictures on Linux, for 'ask NETWORK about the picture "seven.png"': read with stb_image and made
   side by side pixels with stb_image_resize2 (both from raylib's source, as the vision pillar's pictures are), in
   place of Windows' own imaging (WIC), which torch_bridge.cpp uses on Windows.

   It is built into a program that asks a network about a picture, and the program lends it to libalankar_torch.so
   (the program exports alk_ai_read_picture, and the library finds it there): the library turns the grey numbers
   round for dark writing on light paper and asks the network, as on Windows. */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define STB_IMAGE_IMPLEMENTATION
#define STB_IMAGE_STATIC
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#define STBI_ONLY_BMP
#define STBI_ONLY_GIF
#define STBI_NO_STDIO_WARNINGS
#include "stb_image.h"

#define STB_IMAGE_RESIZE_IMPLEMENTATION
#define STB_IMAGE_RESIZE_STATIC
#include "stb_image_resize2.h"

/* The picture as side by side grey numbers from 0 (dark) to 1 (light), in grey (side * side of them): 0, or 1
   with what went wrong in why. */
__attribute__((visibility("default"))) int alk_ai_read_picture(const char *path, int side, float *grey, char *why,
                                                               int room) {
    int width = 0, height = 0, channels = 0;
    FILE *file = fopen(path, "rb");
    if (!file) {
        snprintf(why, (size_t)room, "I can't open the picture '%s' (is it there, and a PNG, JPEG, BMP or GIF?).", path);
        return 1;
    }
    /* grey, as stb_image makes it: (77 red + 150 green + 29 blue) / 256, as Windows' grey is near enough */
    unsigned char *pixels = stbi_load_from_file(file, &width, &height, &channels, 1);
    fclose(file);
    if (!pixels) {
        snprintf(why, (size_t)room, "I can't open the picture '%s' (is it there, and a PNG, JPEG, BMP or GIF?).", path);
        return 1;
    }
    unsigned char *scaled = (unsigned char *)malloc((size_t)side * side);
    int made = scaled != NULL;
    if (made && (width != side || height != side))  /* (a box filter: each pixel the average of what it covers, as
                                                         Windows' Fant scaling makes it) */
        made = stbir_resize(pixels, width, height, 0, scaled, side, side, 0, STBIR_1CHANNEL, STBIR_TYPE_UINT8,
                            STBIR_EDGE_CLAMP, STBIR_FILTER_BOX) != NULL;
    else if (made)
        memcpy(scaled, pixels, (size_t)side * side);
    stbi_image_free(pixels);
    if (!made) {
        free(scaled);
        snprintf(why, (size_t)room, "I can't read the picture '%s'.", path);
        return 1;
    }
    for (int i = 0; i < side * side; i++) grey[i] = scaled[i] / 255.0f;
    free(scaled);
    return 0;
}
