/* Alankar's HTTP and HTTPS client (https.c), for the other bridges of a program built for Linux: the web bridge's
   live connections and 'send to the page', the cloud pillar, and the sample scan's download. Its rules (always
   checked certificates, TLS 1.2 or newer, no https-to-http redirects, limits on everything) are https.c's. */

#ifndef ALANKAR_NET_H
#define ALANKAR_NET_H

#include <stddef.h>
#include <stdint.h>

#include "http_answer.h"

/* method ("GET", "POST", ...) to address, with headers ("Name: value\r\n" each, or NULL) and body (or NULL):
   0, with *status the answer's code and *answer its text; or 1, with *answer why there was none. Either way
   *answer is malloc'd. */
int alk_net_request(const char *method, const char *address, const char *headers, const char *body,
                    int64_t *status, char **answer);

/* the same, with a body of body_length bytes (which may hold zeros), and the answer's length in *answer_length */
int alk_net_request_bytes(const char *method, const char *address, const char *headers, const char *body,
                          size_t body_length, int64_t *status, char **answer, int64_t *answer_length);

/* the same, also with the answer's head as text (its status line and headers, malloc'd) in *answer_head */
int alk_net_request_head(const char *method, const char *address, const char *headers, const char *body,
                         size_t body_length, int64_t *status, char **answer, int64_t *answer_length,
                         char **answer_head);

typedef struct Net Net;

/* a GET to address with headers, kept open after its answer's head (for a live connection): NULL if it failed */
Net *alk_net_exchange(const char *address, const char *headers, HttpHead *head, char **early, int64_t *early_length,
                      char *problem, size_t problem_size);
int alk_net_write(Net *n, const char *data, size_t length);
int64_t alk_net_read(Net *n, char *into, size_t room);
void alk_net_shutdown(Net *n);
void alk_net_close(Net *n);

#endif
