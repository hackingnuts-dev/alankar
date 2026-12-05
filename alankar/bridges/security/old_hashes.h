/* MD5 (RFC 1321) and SHA-1 (FIPS 180-4), for the security bridge built for Linux: only to check old files against
   old fingerprints, as Windows' own cryptography (BCrypt) does for the bridge built for Windows. Neither is safe for
   anything new, and libsodium has neither. Written from the two standards; tests/test_security.py checks them
   against their test vectors. */

#ifndef ALANKAR_OLD_HASHES_H
#define ALANKAR_OLD_HASHES_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    uint32_t h[5];
    uint64_t length;            /* bytes so far */
    unsigned char block[64];
    size_t used;
    int sha1;                   /* 1: SHA-1, 0: MD5 */
} OldHash;

static uint32_t old_rotl(uint32_t x, int n) { return x << n | x >> (32 - n); }

static void md5_block(uint32_t *h, const unsigned char *p) {
    static const uint32_t K[64] = {
        0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501,
        0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821,
        0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa, 0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8,
        0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed, 0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a,
        0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70,
        0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665,
        0xf4292244, 0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1,
        0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb, 0xeb86d391};
    static const int S[16] = {7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21};
    uint32_t m[16];
    for (int i = 0; i < 16; i++)
        m[i] = (uint32_t)p[4 * i] | (uint32_t)p[4 * i + 1] << 8 | (uint32_t)p[4 * i + 2] << 16 |
               (uint32_t)p[4 * i + 3] << 24;
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3];
    for (int i = 0; i < 64; i++) {
        uint32_t f;
        int g;
        if (i < 16) f = (b & c) | (~b & d), g = i;
        else if (i < 32) f = (d & b) | (~d & c), g = (5 * i + 1) % 16;
        else if (i < 48) f = b ^ c ^ d, g = (3 * i + 5) % 16;
        else f = c ^ (b | ~d), g = (7 * i) % 16;
        uint32_t t = d;
        d = c;
        c = b;
        b = b + old_rotl(a + f + K[i] + m[g], S[(i / 16) * 4 + i % 4]);
        a = t;
    }
    h[0] += a, h[1] += b, h[2] += c, h[3] += d;
}

static void sha1_block(uint32_t *h, const unsigned char *p) {
    uint32_t w[80];
    for (int i = 0; i < 16; i++)
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 |
               (uint32_t)p[4 * i + 3];
    for (int i = 16; i < 80; i++) w[i] = old_rotl(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
    for (int i = 0; i < 80; i++) {
        uint32_t f, k;
        if (i < 20) f = (b & c) | (~b & d), k = 0x5a827999;
        else if (i < 40) f = b ^ c ^ d, k = 0x6ed9eba1;
        else if (i < 60) f = (b & c) | (b & d) | (c & d), k = 0x8f1bbcdc;
        else f = b ^ c ^ d, k = 0xca62c1d6;
        uint32_t t = old_rotl(a, 5) + f + e + k + w[i];
        e = d;
        d = c;
        c = old_rotl(b, 30);
        b = a;
        a = t;
    }
    h[0] += a, h[1] += b, h[2] += c, h[3] += d, h[4] += e;
}

static void old_hash_start(OldHash *o, int sha1) {
    static const uint32_t start[5] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0};
    memset(o, 0, sizeof *o);
    memcpy(o->h, start, sizeof start);
    o->sha1 = sha1;
}

static void old_hash_add(OldHash *o, const unsigned char *data, size_t n) {
    o->length += n;
    while (n) {
        size_t take = 64 - o->used < n ? 64 - o->used : n;
        memcpy(o->block + o->used, data, take);
        o->used += take, data += take, n -= take;
        if (o->used == 64) {
            if (o->sha1) sha1_block(o->h, o->block);
            else md5_block(o->h, o->block);
            o->used = 0;
        }
    }
}

/* the digest: 20 bytes for SHA-1, 16 for MD5 */
static void old_hash_end(OldHash *o, unsigned char *digest) {
    uint64_t bits = o->length * 8;
    unsigned char pad[72] = {0x80};
    size_t n = (o->used < 56 ? 56 : 120) - o->used;
    for (int i = 0; i < 8; i++) pad[n + i] = (unsigned char)(o->sha1 ? bits >> (56 - 8 * i) : bits >> (8 * i));
    old_hash_add(o, pad, n + 8);
    for (int i = 0; i < (o->sha1 ? 5 : 4); i++)
        for (int k = 0; k < 4; k++)
            digest[4 * i + k] = (unsigned char)(o->sha1 ? o->h[i] >> (24 - 8 * k) : o->h[i] >> (8 * k));
}

#endif
