/* The documents and print pillar: what its other files share. Values given and made, text in UTF-8 and UTF-16, a
   growing buffer of bytes, and a zlib compressor (RFC 1950 and 1951, with deflate's fixed Huffman codes and a
   hash-chain search for repeats), which is how a PDF's streams are kept small. Written here, so making a PDF needs
   nothing installed. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "documents.h"

char *doc_text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

int doc_fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[2000];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = doc_text(said, alloc);
    return 1;
}

List *doc_list(int64_t count, Alloc alloc) {
    List *list = (List *)alloc(sizeof(List));
    list->length = count;
    list->capacity = count > 4 ? count : 4;
    list->items = (int64_t *)alloc(list->capacity * 8);
    return list;
}

wchar_t *doc_wide(const char *utf8) {
    int n = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, NULL, 0);
    wchar_t *wide = (wchar_t *)malloc((size_t)(n > 0 ? n : 1) * sizeof(wchar_t));
    if (n <= 0 || !MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wide, n)) wide[0] = 0;
    return wide;
}

char *doc_utf8(const wchar_t *wide, int length) {
    int n = WideCharToMultiByte(CP_UTF8, 0, wide, length, NULL, 0, NULL, NULL);
    char *out = (char *)malloc((size_t)n + 1);
    if (n > 0) WideCharToMultiByte(CP_UTF8, 0, wide, length, out, n, NULL, NULL);
    out[n > 0 ? n : 0] = 0;
    if (length < 0 && n > 0) out[n - 1] = 0;
    return out;
}

#ifndef _WIN32
int doc_read_file(const char *path, unsigned char **data, size_t *size) {  /* (Linux: the file's name is UTF-8) */
    FILE *file = fopen(path, "rb");
    if (!file) return 1;
    long length = -1;
    if (fseek(file, 0, SEEK_END) == 0) length = ftell(file);
    if (length < 0 || length > 0x7fffffff || fseek(file, 0, SEEK_SET) != 0) {
        fclose(file);
        return 1;
    }
    *size = (size_t)length;
    *data = (unsigned char *)malloc(*size + 1);
    size_t got = *data ? fread(*data, 1, *size, file) : 0;
    fclose(file);
    if (!*data || got != *size) {
        free(*data);
        return 1;
    }
    (*data)[*size] = 0;
    return 0;
}
#else
int doc_read_file(const char *path, unsigned char **data, size_t *size) {
    wchar_t *wide = doc_wide(path);
    HANDLE file = CreateFileW(wide, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    free(wide);
    if (file == INVALID_HANDLE_VALUE) return 1;
    LARGE_INTEGER length;
    if (!GetFileSizeEx(file, &length) || length.QuadPart > 0x7fffffff) {
        CloseHandle(file);
        return 1;
    }
    *size = (size_t)length.QuadPart;
    *data = (unsigned char *)malloc(*size + 1);
    DWORD got = 0;
    BOOL ok = ReadFile(file, *data, (DWORD)*size, &got, NULL);
    CloseHandle(file);
    if (!ok || got != *size) {
        free(*data);
        return 1;
    }
    (*data)[*size] = 0;
    return 0;
}
#endif

/* --- bytes ------------------------------------------------------------------------------------------------------ */

void bytes_add(Bytes *b, const void *data, size_t n) {
    if (b->length + n > b->capacity) {
        size_t capacity = b->capacity ? b->capacity : 4096;
        while (b->length + n > capacity) capacity *= 2;
        b->data = (unsigned char *)realloc(b->data, capacity);
        b->capacity = capacity;
    }
    memcpy(b->data + b->length, data, n);
    b->length += n;
}

void bytes_printf(Bytes *b, const char *format, ...) {
    char small[512];
    va_list args;
    va_start(args, format);
    int n = vsnprintf(small, sizeof small, format, args);
    va_end(args);
    if (n < (int)sizeof small) {
        bytes_add(b, small, (size_t)n);
        return;
    }
    char *big = (char *)malloc((size_t)n + 1);
    va_start(args, format);
    vsnprintf(big, (size_t)n + 1, format, args);
    va_end(args);
    bytes_add(b, big, (size_t)n);
    free(big);
}

void bytes_free(Bytes *b) {
    free(b->data);
    b->data = NULL;
    b->length = b->capacity = 0;
}

/* --- zlib ------------------------------------------------------------------------------------------------------- */

typedef struct {
    Bytes *out;
    uint32_t bits;
    int count;
} BitWriter;

static void put_bits(BitWriter *w, uint32_t value, int n) {  /* (least significant bit first) */
    w->bits |= value << w->count;
    w->count += n;
    while (w->count >= 8) {
        unsigned char byte = (unsigned char)w->bits;
        bytes_add(w->out, &byte, 1);
        w->bits >>= 8;
        w->count -= 8;
    }
}

static void put_code(BitWriter *w, uint32_t code, int n) {  /* (a Huffman code: most significant bit first) */
    uint32_t reversed = 0;
    for (int i = 0; i < n; i++) reversed |= ((code >> i) & 1) << (n - 1 - i);
    put_bits(w, reversed, n);
}

static void put_symbol(BitWriter *w, int symbol) {  /* deflate's fixed codes for literals and lengths */
    if (symbol < 144) put_code(w, 0x30 + symbol, 8);
    else if (symbol < 256) put_code(w, 0x190 + symbol - 144, 9);
    else if (symbol < 280) put_code(w, symbol - 256, 7);
    else put_code(w, 0xC0 + symbol - 280, 8);
}

static const int LENGTH_BASE[] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99,
                                  115, 131, 163, 195, 227, 258};
static const int LENGTH_EXTRA[] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5,
                                   0};
static const int DISTANCE_BASE[] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769,
                                    1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
static const int DISTANCE_EXTRA[] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11,
                                     12, 12, 13, 13};

static void put_match(BitWriter *w, int length, int distance) {
    int code = 28;
    while (LENGTH_BASE[code] > length) code--;
    put_symbol(w, 257 + code);
    put_bits(w, (uint32_t)(length - LENGTH_BASE[code]), LENGTH_EXTRA[code]);
    code = 29;
    while (DISTANCE_BASE[code] > distance) code--;
    put_code(w, (uint32_t)code, 5);
    put_bits(w, (uint32_t)(distance - DISTANCE_BASE[code]), DISTANCE_EXTRA[code]);
}

enum { WINDOW = 32768, HASH_BITS = 15, LONGEST = 258, TRIES = 96 };

static unsigned hash3(const unsigned char *p) {
    return ((unsigned)p[0] << 10 ^ (unsigned)p[1] << 5 ^ p[2]) & ((1u << HASH_BITS) - 1);
}

void doc_deflate(const unsigned char *data, size_t size, Bytes *out) {
    static const unsigned char header[2] = {0x78, 0x9C};
    bytes_add(out, header, 2);
    BitWriter w = {out, 0, 0};
    put_bits(&w, 1, 1);  /* the last block */
    put_bits(&w, 1, 2);  /* fixed Huffman codes */
    int32_t *head = (int32_t *)malloc(sizeof(int32_t) << HASH_BITS);
    int32_t *previous = (int32_t *)malloc(sizeof(int32_t) * WINDOW);
    memset(head, 0xff, sizeof(int32_t) << HASH_BITS);
    size_t i = 0;
    while (i < size) {
        int best = 0, distance = 0;
        if (i + 3 <= size) {
            unsigned h = hash3(data + i);
            int32_t candidate = head[h];
            size_t most = size - i < LONGEST ? size - i : LONGEST;
            for (int tries = 0; candidate >= 0 && i - (size_t)candidate <= WINDOW && tries < TRIES; tries++) {
                const unsigned char *a = data + candidate, *b = data + i;
                if (a[best] == b[best]) {
                    size_t n = 0;
                    while (n < most && a[n] == b[n]) n++;
                    if ((int)n > best) {
                        best = (int)n;
                        distance = (int)(i - (size_t)candidate);
                        if (n == most) break;
                    }
                }
                int32_t next = previous[candidate % WINDOW];
                if (next >= candidate) break;
                candidate = next;
            }
        }
        size_t step = best >= 3 ? (size_t)best : 1;
        if (best >= 3) put_match(&w, best, distance);
        else put_symbol(&w, data[i]);
        for (size_t k = 0; k < step; k++, i++) {
            if (i + 3 <= size) {
                unsigned h = hash3(data + i);
                previous[i % WINDOW] = head[h];
                head[h] = (int32_t)i;
            }
        }
    }
    put_symbol(&w, 256);  /* the end of the block */
    if (w.count) put_bits(&w, 0, 8 - w.count);
    free(head);
    free(previous);
    uint32_t a = 1, b = 0;  /* Adler-32 */
    for (size_t k = 0; k < size; k++) {
        a = (a + data[k]) % 65521;
        b = (b + a) % 65521;
    }
    uint32_t adler = (b << 16) | a;
    unsigned char tail[4] = {(unsigned char)(adler >> 24), (unsigned char)(adler >> 16), (unsigned char)(adler >> 8),
                             (unsigned char)adler};
    bytes_add(out, tail, 4);
}
