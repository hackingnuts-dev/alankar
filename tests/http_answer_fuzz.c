/* Fuzzing the HTTP answer reader (alankar/bridges/internet/http_answer.c): tests/test_https.py builds this with Zig
   (with undefined-behaviour checks that stop the program) and runs it.

       http_answer_fuzz ROUNDS SEED

   Each round takes one of the seed answers below, changes it at random (bytes flipped, put in, taken out, repeated,
   pieces of other seeds spliced in, numbers made huge), and gives it to both readers:
     - http_head, with the answer at the very end of its memory, just before a page that can't be read, so reading
       one byte too far stops the program; and over every length up to the whole, as an answer arriving in pieces;
     - http_chunks, whole and then in random pieces: both must agree (the same bytes out, or both refuse), and the
       bytes out are never more than the bytes in, nor written past the space given (checked with a guard after it).
   Also: well-made chunked bodies of random data, in random pieces, must decode to exactly that data.
   It prints "ok ROUNDS" (and how many heads and chunked bodies were read) at the end; anything wrong prints what and stops with 1. */

#include "http_answer.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <sys/mman.h>
#include <unistd.h>
#endif

static uint64_t state;

static uint64_t next(void) {  /* xorshift64*: the same rounds for the same seed */
    state ^= state >> 12;
    state ^= state << 25;
    state ^= state >> 27;
    return state * 2685821657736338717ULL;
}

static size_t below(size_t n) { return n ? (size_t)(next() % n) : 0; }

static void wrong(const char *what, const unsigned char *data, size_t n) {
    printf("WRONG: %s (%zu bytes):", what, n);
    for (size_t i = 0; i < n && i < 400; i++) printf(" %02x", data[i]);
    printf("\n");
    exit(1);
}

/* memory with a page that can't be read right after it: data is put at its very end */
static unsigned char *guarded;
static size_t guarded_size, page;

static void guard_begin(size_t most) {
#ifdef _WIN32
    SYSTEM_INFO info;
    GetSystemInfo(&info);
    page = info.dwPageSize;
#else
    page = (size_t)sysconf(_SC_PAGESIZE);
#endif
    guarded_size = (most + page - 1) / page * page;
#ifdef _WIN32
    guarded = VirtualAlloc(NULL, guarded_size + page, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    DWORD old;
    VirtualProtect(guarded + guarded_size, page, PAGE_NOACCESS, &old);
#else
    guarded = mmap(NULL, guarded_size + page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    mprotect(guarded + guarded_size, page, PROT_NONE);
#endif
}

static const unsigned char *at_the_end(const unsigned char *data, size_t n) {
    unsigned char *place = guarded + guarded_size - n;
    memcpy(place, data, n);
    return place;
}

static const char *SEEDS[] = {
    "HTTP/1.1 200 OK\r\nContent-Length: 5\r\nContent-Type: text/plain\r\n\r\nhello",
    "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n6;name=value\r\n world\r\n0\r\nX-Trailer: 1\r\n\r\n",
    "HTTP/1.0 301 Moved Permanently\r\nLocation: https://example.com/new?a=1\r\nContent-Length: 0\r\n\r\n",
    "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    "Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=\r\n\r\n",
    "HTTP/1.1 404 Not Found\nContent-Length: 3\n\nno!",
    "HTTP/1.1 200 OK\r\nTransfer-Encoding: gzip, chunked\r\nContent-Length: 10\r\n\r\nA\r\n0123456789\r\n0\r\n\r\n",
    "HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nContent-Length: 0\r\nServer: x\r\n\r\n",
    "HTTP/1.1 999 What\r\n\r\n",
};
#define SEED_COUNT (sizeof SEEDS / sizeof SEEDS[0])

static const char *INTERESTING[] = {"\r\n", "\n", ":", " ", ";", "0", "ffffffffffffffff", "99999999999999999999",
                                    "-1", "Content-Length: ", "Transfer-Encoding: chunked\r\n", "\r\n\r\n", "\0",
                                    "\x7f", "HTTP/1.1 ", "\t"};
#define INTERESTING_COUNT (sizeof INTERESTING / sizeof INTERESTING[0])

static size_t mutate(unsigned char *buffer, size_t n, size_t room) {
    int times = 1 + (int)below(6);
    for (int t = 0; t < times; t++) {
        switch (below(7)) {
        case 0:  /* flip a byte */
            if (n) buffer[below(n)] = (unsigned char)next();
            break;
        case 1:  /* take some out */
            if (n) {
                size_t at = below(n), k = 1 + below(n - at < 16 ? n - at : 16);
                memmove(buffer + at, buffer + at + k, n - at - k);
                n -= k;
            }
            break;
        case 2: {  /* put something interesting in */
            const char *s = INTERESTING[below(INTERESTING_COUNT)];
            size_t k = s[0] ? strlen(s) : 1, at = below(n + 1);
            if (n + k > room) break;
            memmove(buffer + at + k, buffer + at, n - at);
            memcpy(buffer + at, s, k);
            n += k;
            break;
        }
        case 3: {  /* repeat a piece */
            if (!n) break;
            size_t at = below(n), k = 1 + below(n - at), times_over = 1 + below(64);
            for (size_t r = 0; r < times_over && n + k <= room; r++) {
                memmove(buffer + at + k, buffer + at, n - at);
                n += k;
            }
            break;
        }
        case 4: {  /* splice in part of another seed */
            const char *s = SEEDS[below(SEED_COUNT)];
            size_t sn = strlen(s), from = below(sn), k = below(sn - from) + 1, at = below(n + 1);
            if (n + k > room) break;
            memmove(buffer + at + k, buffer + at, n - at);
            memcpy(buffer + at, s + from, k);
            n += k;
            break;
        }
        case 5:  /* cut it short */
            n = below(n + 1);
            break;
        default:  /* a random byte, anywhere */
            if (n < room) {
                size_t at = below(n + 1);
                memmove(buffer + at + 1, buffer + at, n - at);
                buffer[at] = (unsigned char)next();
                n++;
            }
        }
    }
    return n;
}

#define ROOM (1 << 16)
#define GUARD 64

/* chunks of data in random pieces: (bytes out, or -1 if refused), the bytes out in out */
static int64_t chunks_in_pieces(const unsigned char *data, size_t n, unsigned char *out, int random_pieces) {
    Chunks c = {0};
    char why[256] = "";  /* (written only when a piece is refused) */
    int64_t made = 0;
    size_t at = 0;
    while (at < n && !http_chunks_done(&c)) {
        size_t k = random_pieces ? 1 + below(n - at < 300 ? n - at : 300) : n - at;
        /* out for this piece: exactly k bytes, then a guard that must stay as it is */
        static unsigned char space[ROOM + GUARD];
        memset(space + k, 0xA5, GUARD);
        int64_t got = http_chunks(&c, (const char *)data + at, k, (char *)space, why, sizeof why);
        for (int g = 0; g < GUARD; g++)
            if (space[k + g] != 0xA5) wrong("http_chunks wrote past the space it was given", data, n);
        if (got < 0) return -1;
        if ((size_t)got > k) wrong("http_chunks gave back more bytes than it was given", data, n);
        if (strlen(why) >= sizeof why) wrong("a reason too long", data, n);
        memcpy(out + made, space, (size_t)got);
        made += got;
        at += k;
    }
    return made;
}

int main(int argc, char **argv) {
    long rounds = argc > 1 ? atol(argv[1]) : 100000;
    state = argc > 2 ? strtoull(argv[2], NULL, 10) | 1 : 88172645463325252ULL;
    guard_begin(ROOM);
    static unsigned char buffer[ROOM], whole[ROOM], pieces[ROOM], plain[ROOM], encoded[ROOM * 2];
    long heads = 0, bodies = 0;
    for (long round = 0; round < rounds; round++) {
        const char *seed = SEEDS[below(SEED_COUNT)];
        size_t n = strlen(seed);
        memcpy(buffer, seed, n);
        n = mutate(buffer, n, ROOM);

        /* the head: whole, and as it arrives (every length) */
        HttpHead head;
        char why[300] = "";
        size_t limit = 1 + below(n + 64);
        const unsigned char *data = at_the_end(buffer, n);
        int r = http_head((const char *)data, n, limit, &head, why, sizeof why);
        if (r == 1) {
            heads++;
            if (head.head_length > n || head.head_length > limit) wrong("a head longer than the answer", buffer, n);
            if (head.status < 100 || head.status > 599) wrong("a status HTTP doesn't have", buffer, n);
            if (strlen(head.location) >= sizeof head.location) wrong("Location too long", buffer, n);
            if (head.chunked && head.content_length != -1) wrong("chunked and a length", buffer, n);
        }
        if (n < 2048)
            for (size_t k = 0; k <= n; k++) http_head((const char *)at_the_end(buffer, k), k, limit, &head, why,
                                                      sizeof why);

        /* the body: whole and in pieces must agree */
        size_t start = r == 1 ? head.head_length : below(n + 1);
        int64_t a = chunks_in_pieces(buffer + start, n - start, whole, 0);
        int64_t b = chunks_in_pieces(buffer + start, n - start, pieces, 1);
        if ((a < 0) != (b < 0) || (a >= 0 && (a != b || memcmp(whole, pieces, (size_t)a) != 0)))
            wrong("chunks read whole and in pieces disagree", buffer + start, n - start);
        if (a > 0) bodies++;

        /* well-made chunks of random data come back exactly */
        if (round % 4 == 0) {
            size_t length = below(20000), e = 0;
            for (size_t i = 0; i < length; i++) plain[i] = (unsigned char)next();
            for (size_t i = 0; i < length;) {
                size_t k = 1 + below(length - i < 5000 ? length - i : 5000);
                e += (size_t)sprintf((char *)encoded + e, below(2) ? "%zx\r\n" : "%zX;ext=1\r\n", k);
                memcpy(encoded + e, plain + i, k);
                e += k;
                memcpy(encoded + e, "\r\n", 2);
                e += 2;
                i += k;
            }
            e += (size_t)sprintf((char *)encoded + e, below(2) ? "0\r\n\r\n" : "0\r\nA: b\r\n\r\n");
            int64_t got = chunks_in_pieces(encoded, e, pieces, 1);
            if (got != (int64_t)length || memcmp(pieces, plain, length) != 0)
                wrong("well-made chunks didn't come back as they were", encoded, e);
        }
    }
    printf("ok %ld (heads read: %ld, chunked bodies decoded: %ld)\n", rounds, heads, bodies);
    return 0;
}
