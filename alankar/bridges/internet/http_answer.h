/* Reading an HTTP/1.1 answer: its head (the status line and headers) and a chunked body. Plain C with no network in
   it, so it can be tested and fuzzed by itself (tests/test_https.py), and used by the client in https.c.

   Both are strict, and given limits by the caller: a head that isn't HTTP, a header without a colon, a length that
   isn't a number (or two that disagree), a chunk size that isn't hexadecimal or is too big, or anything longer than
   allowed is refused with a reason in plain English, never guessed at. */

#ifndef ALANKAR_HTTP_ANSWER_H
#define ALANKAR_HTTP_ANSWER_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    int status;                   /* 100 to 599 */
    int64_t content_length;       /* -1: not given */
    int chunked;                  /* the body comes in chunks (Transfer-Encoding: chunked) */
    int upgrade;                  /* Upgrade: websocket was answered */
    char location[2048];          /* Location (where a redirect goes), "" if none */
    char accept[64];              /* Sec-WebSocket-Accept, "" if none */
    size_t head_length;           /* the head's bytes, with the empty line that ends it */
} HttpHead;

/* The head at the start of data (length bytes so far): 1 when it is all there (head filled in), 0 when more is
   needed (and limit isn't reached yet), -1 when it isn't a head this client accepts (problem says why). */
int http_head(const char *data, size_t length, size_t limit, HttpHead *head, char *problem, size_t problem_size);

typedef struct {
    int state;                    /* where in the chunks it is (http_answer.c) */
    uint64_t left;                /* the bytes of this chunk still to come, or its size so far */
    size_t line;                  /* the length of the line being read (a size, an extension, a trailer) */
    size_t trailers;              /* the trailer's bytes so far */
    int digits;                   /* hexadecimal digits in this chunk's size */
} Chunks;

/* Decode the next n bytes of a chunked body into out (which has room for n: the decoded bytes are never more than
   the bytes in). Gives back how many bytes went into out, or -1 when the body isn't well chunked (problem says
   why). http_chunks_done says when the last chunk (and its trailer) has come: bytes after it are ignored. */
int64_t http_chunks(Chunks *c, const char *in, size_t n, char *out, char *problem, size_t problem_size);
int http_chunks_done(const Chunks *c);

#endif
