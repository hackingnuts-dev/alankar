/* Alankar's HTTP and HTTPS client, for programs built for Linux (on Windows, programs use WinINet and WinHTTP).
   Built on Mbed TLS (pinned in alankar/toolchain/internet.toml; 'alankar install internet') and POSIX sockets.

   Its rules, which nothing in a program can change:
     - every HTTPS connection's certificate is checked, and its name against the address asked for, with the
       certificates this computer trusts (Ubuntu's /etc/ssl/certs/ca-certificates.crt, or the like on other Linux
       systems). There is no way to turn the check off. ALANKAR_CA_FILE can name another file of trusted
       certificates instead (for tests against a server of one's own); a program using it says so, each time it
       starts, on its error output.
     - TLS 1.2 or newer only (Mbed TLS 3.6 has nothing older in it at all).
     - a redirect from https to http is never followed: the program is told why.
     - every answer has limits: CONNECT_SECONDS to connect (and finish the handshake), QUIET_SECONDS with nothing
       arriving, WHOLE_SECONDS for all of it, MAX_HEAD bytes of headers, MAX_BODY bytes of answer, MAX_REDIRECTS.
       (ALANKAR_NET_QUIET_SECONDS can make the quiet limit shorter, for tests; nothing makes any limit longer.)
       A live connection has no WHOLE_SECONDS (it is open as long as the program wants), and waits for its next
       message as long as it takes, but a message that starts arriving must keep arriving.
   Anything refused is said in plain English, and the request isn't sent.

   For a program:
       int alk_net_request(method, address, headers, body, &status, &answer)
           0: answer is the answer's text (malloc'd), status its code; 1: answer is why there was none (malloc'd)
   For the web bridge's live connections (WebSocket), a connection of its own: alk_net_open, _write, _read,
   _close, and alk_net_exchange, which sends a request on it and reads the answer's head. */

#include "net.h"

#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <signal.h>

#include "mbedtls/ctr_drbg.h"
#include "mbedtls/entropy.h"
#include "mbedtls/error.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/ssl.h"
#include "mbedtls/x509_crt.h"
#include "psa/crypto.h"

#define CONNECT_SECONDS 30
#define QUIET_SECONDS 60
#define WHOLE_SECONDS 300
#define MAX_HEAD (64 * 1024)
#define MAX_BODY ((int64_t)256 * 1024 * 1024)
#define MAX_REDIRECTS 10

static const char *TRUST_STORES[] = {
    "/etc/ssl/certs/ca-certificates.crt",                /* Debian, Ubuntu */
    "/etc/pki/tls/certs/ca-bundle.crt",                  /* Fedora, RHEL */
    "/etc/ssl/ca-bundle.pem",                            /* openSUSE */
    "/etc/ssl/cert.pem",                                 /* Alpine, Arch */
};

/* --- what went wrong ---------------------------------------------------------------------------------------- */

typedef struct { char text[1024]; } Problem;

static int say(Problem *p, const char *form, ...) {
    va_list a;
    va_start(a, form);
    vsnprintf(p->text, sizeof p->text, form, a);
    va_end(a);
    return -1;
}

static int64_t now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* --- trust: once for the whole program ------------------------------------------------------------------------ */

static struct {
    pthread_once_t once;
    int ready;
    char why[512];
    mbedtls_x509_crt trusted;
    mbedtls_entropy_context entropy;
    mbedtls_ctr_drbg_context random;
} trust = {PTHREAD_ONCE_INIT};

static void trust_begin(void) {
    signal(SIGPIPE, SIG_IGN);  /* (a server that goes away mid-request is a failed send, not the program's end) */
    if (psa_crypto_init() != PSA_SUCCESS) {
        snprintf(trust.why, sizeof trust.why, "the cryptography couldn't start");
        return;
    }
    mbedtls_entropy_init(&trust.entropy);
    mbedtls_ctr_drbg_init(&trust.random);
    if (mbedtls_ctr_drbg_seed(&trust.random, mbedtls_entropy_func, &trust.entropy,
                              (const unsigned char *)"alankar", 7) != 0) {
        snprintf(trust.why, sizeof trust.why, "this computer gave no randomness to make a secure connection with");
        return;
    }
    mbedtls_x509_crt_init(&trust.trusted);
    const char *chosen = getenv("ALANKAR_CA_FILE");
    if (chosen && *chosen) {
        fprintf(stderr, "Note: this program trusts only the certificates in %s (ALANKAR_CA_FILE), not this "
                "computer's own.\n", chosen);
        if (mbedtls_x509_crt_parse_file(&trust.trusted, chosen) < 0 || !trust.trusted.raw.p) {
            snprintf(trust.why, sizeof trust.why, "the trusted certificates in %s (ALANKAR_CA_FILE) couldn't be "
                     "read", chosen);
            return;
        }
        trust.ready = 1;
        return;
    }
    for (size_t i = 0; i < sizeof TRUST_STORES / sizeof TRUST_STORES[0]; i++) {
        if (access(TRUST_STORES[i], R_OK) != 0) continue;
        int failed = mbedtls_x509_crt_parse_file(&trust.trusted, TRUST_STORES[i]);
        if (failed >= 0 && trust.trusted.raw.p) {  /* (a few it can't read, among hundreds, are left out) */
            trust.ready = 1;
            return;
        }
    }
    snprintf(trust.why, sizeof trust.why, "this computer has no certificates it trusts (in "
             "/etc/ssl/certs/ca-certificates.crt): install its ca-certificates package");
}

/* --- a connection: a socket, and TLS over it for https -------------------------------------------------------- */

typedef struct Net {
    int fd;
    int secure;
    int64_t deadline;             /* when the whole exchange must be over */
    mbedtls_ssl_context ssl;
    mbedtls_ssl_config conf;
    char host[256];
    pthread_mutex_t lock;         /* a live connection is read on one thread and written on others: one at a time */
} Net;

/* wait until fd can be read (or written), at most until the deadline and QUIET_SECONDS: 1 ready, 0 time is up */
static int64_t quiet_ms(void) {
    /* ALANKAR_NET_QUIET_SECONDS can make it shorter (for tests), never longer */
    static int64_t chosen = -1;
    if (chosen < 0) {
        const char *given = getenv("ALANKAR_NET_QUIET_SECONDS");
        long seconds = given ? strtol(given, NULL, 10) : 0;
        chosen = (seconds > 0 && seconds < QUIET_SECONDS ? seconds : QUIET_SECONDS) * 1000;
    }
    return chosen;
}

static int wait_for(Net *n, int writing) {
    int64_t left = quiet_ms();
    if (n->deadline != INT64_MAX) {  /* (a live connection has no deadline: only the quiet limit, for each part) */
        int64_t until = n->deadline - now_ms();
        if (until <= 0) return 0;
        if (until < left) left = until;
    }
    struct pollfd p = {n->fd, (short)(writing ? POLLOUT : POLLIN), 0};
    for (;;) {
        int r = poll(&p, 1, (int)left);
        if (r > 0) return 1;
        if (r == 0) return 0;
        if (errno != EINTR) return 1;  /* (the read or write that follows says what is wrong) */
    }
}

static int bio_send(void *given, const unsigned char *data, size_t length) {
    Net *n = given;
    if (!wait_for(n, 1)) return MBEDTLS_ERR_SSL_TIMEOUT;
    ssize_t sent = send(n->fd, data, length, MSG_NOSIGNAL);
    if (sent < 0) return errno == EAGAIN || errno == EINTR ? MBEDTLS_ERR_SSL_WANT_WRITE : MBEDTLS_ERR_NET_SEND_FAILED;
    return (int)sent;
}

static int bio_receive(void *given, unsigned char *data, size_t length) {
    Net *n = given;
    if (!wait_for(n, 0)) return MBEDTLS_ERR_SSL_TIMEOUT;
    ssize_t got = recv(n->fd, data, length, 0);
    if (got < 0) return errno == EAGAIN || errno == EINTR ? MBEDTLS_ERR_SSL_WANT_READ : MBEDTLS_ERR_NET_RECV_FAILED;
    return (int)got;
}

/* why the server's certificate wasn't accepted, in plain English */
static void certificate_problem(Net *n, Problem *p) {
    uint32_t flags = mbedtls_ssl_get_verify_result(&n->ssl);
    const char *why;
    if (flags & MBEDTLS_X509_BADCERT_EXPIRED) why = "its certificate has expired";
    else if (flags & MBEDTLS_X509_BADCERT_FUTURE) why = "its certificate isn't valid yet";
    else if (flags & MBEDTLS_X509_BADCERT_CN_MISMATCH) why = "its certificate is for a different name";
    else if (flags & MBEDTLS_X509_BADCERT_REVOKED) why = "its certificate has been revoked";
    else if (flags & MBEDTLS_X509_BADCERT_NOT_TRUSTED)
        why = "its certificate isn't signed by anyone this computer trusts (it may have signed it itself)";
    else why = "its certificate isn't acceptable";
    say(p, "%s's identity couldn't be checked: %s. Nothing was sent to it, as anyone could be pretending to be it",
        n->host, why);
}

static void tls_problem(Net *n, int error, Problem *p) {
    if (error == MBEDTLS_ERR_X509_CERT_VERIFY_FAILED) {
        certificate_problem(n, p);
    } else if (error == MBEDTLS_ERR_SSL_TIMEOUT) {
        say(p, "%s took too long to answer", n->host);
    } else if (error == MBEDTLS_ERR_SSL_BAD_PROTOCOL_VERSION) {
        say(p, "%s only offers an old version of TLS (older than 1.2), which isn't safe any more", n->host);
    } else if (error == MBEDTLS_ERR_SSL_HANDSHAKE_FAILURE || error == MBEDTLS_ERR_SSL_FATAL_ALERT_MESSAGE) {
        say(p, "%s and this program couldn't agree on a safe way to connect", n->host);
    } else {
        char said[200];
        mbedtls_strerror(error, said, sizeof said);
        say(p, "the secure connection to %s failed (%s)", n->host, said);
    }
}

void alk_net_close(Net *n) {
    if (!n) return;
    if (n->secure) {
        n->deadline = now_ms() + 1000;  /* (saying goodbye waits a second at most) */
        mbedtls_ssl_close_notify(&n->ssl);
        mbedtls_ssl_free(&n->ssl);
        mbedtls_ssl_config_free(&n->conf);
    }
    if (n->fd >= 0) close(n->fd);
    pthread_mutex_destroy(&n->lock);
    free(n);
}

/* connect to host:port (with TLS when secure), within the deadline */
static Net *net_open(const char *host, int port, int secure, int64_t deadline, Problem *p) {
    if (secure) {
        pthread_once(&trust.once, trust_begin);
        if (!trust.ready) { say(p, "%s", trust.why); return NULL; }
    }
    Net *n = calloc(1, sizeof *n);
    n->fd = -1;
    n->deadline = deadline;
    pthread_mutex_init(&n->lock, NULL);
    snprintf(n->host, sizeof n->host, "%s", host);
    char service[16];
    snprintf(service, sizeof service, "%d", port);
    struct addrinfo hints = {0}, *found = NULL;
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    int looked = getaddrinfo(host, service, &hints, &found);
    if (looked != 0 || !found) {
        say(p, "there is no computer called %s (or this computer isn't connected to the internet)", host);
        free(n);
        return NULL;
    }
    int connected = 0, refused = 0;
    for (struct addrinfo *a = found; a && !connected; a = a->ai_next) {
        int fd = socket(a->ai_family, a->ai_socktype | SOCK_CLOEXEC, a->ai_protocol);
        if (fd < 0) continue;
        int flags = fcntl(fd, F_GETFL, 0);
        fcntl(fd, F_SETFL, flags | O_NONBLOCK);
        int r = connect(fd, a->ai_addr, a->ai_addrlen);
        if (r != 0 && errno == EINPROGRESS) {
            n->fd = fd;
            int64_t until = now_ms() + CONNECT_SECONDS * 1000;
            int64_t saved = n->deadline;
            if (until < n->deadline) n->deadline = until;
            int ready = wait_for(n, 1);
            n->deadline = saved;
            int error = 0;
            socklen_t size = sizeof error;
            if (ready && getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &size) == 0 && error == 0) r = 0;
            else if (error == ECONNREFUSED) refused = 1;
        }
        if (r == 0) {
            fcntl(fd, F_SETFL, flags);  /* (blocking again: poll says when to read and write) */
            int yes = 1;
            setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &yes, sizeof yes);
            n->fd = fd;
            connected = 1;
        } else {
            close(fd);
            n->fd = -1;
        }
    }
    freeaddrinfo(found);
    if (!connected) {
        if (refused) say(p, "there was no answer");  /* (as on Windows: nothing listens there) */
        else say(p, "there was no answer (%s may be down, or this computer isn't connected to the internet)", host);
        free(n);
        return NULL;
    }
    if (!secure) return n;

    n->secure = 1;
    mbedtls_ssl_init(&n->ssl);
    mbedtls_ssl_config_init(&n->conf);
    int e = mbedtls_ssl_config_defaults(&n->conf, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM,
                                        MBEDTLS_SSL_PRESET_DEFAULT);
    if (e == 0) {
        mbedtls_ssl_conf_authmode(&n->conf, MBEDTLS_SSL_VERIFY_REQUIRED);  /* (always: there is no other way) */
        mbedtls_ssl_conf_ca_chain(&n->conf, &trust.trusted, NULL);
        mbedtls_ssl_conf_rng(&n->conf, mbedtls_ctr_drbg_random, &trust.random);
        mbedtls_ssl_conf_min_tls_version(&n->conf, MBEDTLS_SSL_VERSION_TLS1_2);
        e = mbedtls_ssl_setup(&n->ssl, &n->conf);
    }
    if (e == 0) e = mbedtls_ssl_set_hostname(&n->ssl, host);  /* (its certificate must be for this name) */
    if (e != 0) {
        say(p, "a secure connection to %s couldn't be set up", host);
        alk_net_close(n);
        return NULL;
    }
    mbedtls_ssl_set_bio(&n->ssl, n, bio_send, bio_receive, NULL);
    int64_t saved = n->deadline, until = now_ms() + CONNECT_SECONDS * 1000;
    if (until < n->deadline) n->deadline = until;
    while ((e = mbedtls_ssl_handshake(&n->ssl)) != 0) {
        if (e == MBEDTLS_ERR_SSL_WANT_READ || e == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
        tls_problem(n, e, p);
        alk_net_close(n);
        return NULL;
    }
    n->deadline = saved;
    if (mbedtls_ssl_get_verify_result(&n->ssl) != 0) {  /* (the handshake has already refused it; to be sure) */
        certificate_problem(n, p);
        alk_net_close(n);
        return NULL;
    }
    return n;
}

static int net_write(Net *n, const char *data, size_t length, Problem *p) {
    while (length) {
        int sent;
        if (n->secure) {
            sent = mbedtls_ssl_write(&n->ssl, (const unsigned char *)data, length);
            if (sent == MBEDTLS_ERR_SSL_WANT_READ || sent == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
            if (sent < 0) { tls_problem(n, sent, p); return -1; }
        } else {
            sent = bio_send(n, (const unsigned char *)data, length);
            if (sent == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
            if (sent == MBEDTLS_ERR_SSL_TIMEOUT) return say(p, "%s took too long to take the request", n->host);
            if (sent < 0) return say(p, "the connection to %s broke while sending", n->host);
        }
        data += sent;
        length -= (size_t)sent;
    }
    return 0;
}

/* some bytes (up to room): how many; 0 at the end; -1 if it failed (p says why) */
static int64_t net_read(Net *n, char *into, size_t room, Problem *p) {
    for (;;) {
        int got;
        if (n->secure) {
            got = mbedtls_ssl_read(&n->ssl, (unsigned char *)into, room);
            if (got == MBEDTLS_ERR_SSL_WANT_READ || got == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
            if (got == MBEDTLS_ERR_SSL_RECEIVED_NEW_SESSION_TICKET) continue;  /* (TLS 1.3: nothing to read yet) */
            if (got == MBEDTLS_ERR_SSL_PEER_CLOSE_NOTIFY) return 0;
            if (got == MBEDTLS_ERR_SSL_TIMEOUT) return say(p, "%s stopped answering (nothing came for a while)",
                                                           n->host);
            if (got < 0) { tls_problem(n, got, p); return -1; }
            return got;
        }
        got = bio_receive(n, (unsigned char *)into, room);
        if (got == MBEDTLS_ERR_SSL_WANT_READ) continue;
        if (got == MBEDTLS_ERR_SSL_TIMEOUT) return say(p, "%s stopped answering (nothing came for a while)", n->host);
        if (got < 0) return say(p, "the connection to %s broke", n->host);
        return got;
    }
}

/* --- addresses ------------------------------------------------------------------------------------------------ */

typedef struct {
    int secure;
    char host[256];
    int port;
    char path[4096];               /* with its query; no fragment */
} Address;

static int read_address(const char *text, Address *a, Problem *p) {
    memset(a, 0, sizeof *a);
    const char *rest;
    if (strncasecmp(text, "https://", 8) == 0) a->secure = 1, rest = text + 8, a->port = 443;
    else if (strncasecmp(text, "http://", 7) == 0) rest = text + 7, a->port = 80;
    else return say(p, "'%s' isn't a web address (it starts with https:// or http://)", text);
    for (const char *c = text; *c; c++)
        if ((unsigned char)*c <= 32 || *c == 127) return say(p, "the address '%s' has a space or control character in "
                                                           "it", text);
    size_t authority = strcspn(rest, "/?#");
    const char *at = memchr(rest, '@', authority);
    if (at) return say(p, "the address '%s' has a name and password in it, which this client doesn't send", text);
    const char *h = rest, *end = rest + authority;
    const char *colon;
    if (*h == '[') {  /* an IPv6 address: [::1]:8000 */
        const char *close_bracket = memchr(h, ']', authority);
        if (!close_bracket) return say(p, "the address '%s' isn't one I can read", text);
        if ((size_t)(close_bracket - h - 1) >= sizeof a->host) return say(p, "the address '%s' is too long", text);
        memcpy(a->host, h + 1, (size_t)(close_bracket - h - 1));
        colon = close_bracket + 1 < end && close_bracket[1] == ':' ? close_bracket + 1 : NULL;
    } else {
        colon = memchr(h, ':', authority);
        size_t length = (size_t)((colon ? colon : end) - h);
        if (length == 0 || length >= sizeof a->host) return say(p, "the address '%s' has no computer's name in it",
                                                                text);
        memcpy(a->host, h, length);
    }
    if (colon) {
        int port = 0;
        const char *c = colon + 1;
        if (c == end) return say(p, "the address '%s' has a colon but no port", text);
        for (; c < end; c++) {
            if (*c < '0' || *c > '9' || port > 65535) return say(p, "the address '%s' has a port that isn't one",
                                                                 text);
            port = port * 10 + (*c - '0');
        }
        if (port < 1 || port > 65535) return say(p, "the address '%s' has a port that isn't one", text);
        a->port = port;
    }
    const char *path = end;
    size_t length = strcspn(path, "#");
    if (length == 0) snprintf(a->path, sizeof a->path, "/");
    else if (*path == '?') snprintf(a->path, sizeof a->path, "/%.*s", (int)length, path);
    else if (length >= sizeof a->path) return say(p, "the address '%s' is too long", text);
    else memcpy(a->path, path, length);
    return 0;
}

/* where a redirect's Location goes, from the address it came from */
static void resolve(const Address *from, const char *location, char *out, size_t size) {
    if (strncasecmp(location, "http://", 7) == 0 || strncasecmp(location, "https://", 8) == 0) {
        snprintf(out, size, "%s", location);
        return;
    }
    char base[400];
    if (strchr(from->host, ':')) snprintf(base, sizeof base, "%s://[%s]:%d", from->secure ? "https" : "http",
                                          from->host, from->port);
    else snprintf(base, sizeof base, "%s://%s:%d", from->secure ? "https" : "http", from->host, from->port);
    if (location[0] == '/' && location[1] == '/') snprintf(out, size, "%s:%s", from->secure ? "https" : "http",
                                                           location);
    else if (location[0] == '/') snprintf(out, size, "%s%s", base, location);
    else {
        char folder[4096];
        snprintf(folder, sizeof folder, "%s", from->path);
        char *q = strchr(folder, '?');
        if (q) *q = 0;
        char *slash = strrchr(folder, '/');
        if (slash) slash[1] = 0;
        snprintf(out, size, "%s%s%s", base, folder, location);
    }
}

/* --- one request, and its answer -------------------------------------------------------------------------------- */

typedef struct { char *text; int64_t length, room; } Grown;

static int grow(Grown *g, const char *data, int64_t n) {
    if (g->length + n + 1 > g->room) {
        int64_t room = g->room ? g->room : 8192;
        while (room < g->length + n + 1) room *= 2;
        char *bigger = realloc(g->text, (size_t)room);
        if (!bigger) return -1;
        g->text = bigger, g->room = room;
    }
    memcpy(g->text + g->length, data, (size_t)n);
    g->length += n;
    g->text[g->length] = 0;
    return 0;
}

static int send_request(Net *n, const Address *a, const char *method, const char *headers, const char *body,
                        size_t body_length, int upgrade, Problem *p) {
    char host[300];
    int usual = a->port == (a->secure ? 443 : 80);
    if (strchr(a->host, ':')) snprintf(host, sizeof host, usual ? "[%s]" : "[%s]:%d", a->host, a->port);
    else snprintf(host, sizeof host, usual ? "%s" : "%s:%d", a->host, a->port);
    size_t room = strlen(a->path) + strlen(host) + (headers ? strlen(headers) : 0) + 300;
    char *head = malloc(room);
    int length = snprintf(head, room, "%s %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: Alankar\r\nAccept: */*\r\n"
                          "Accept-Encoding: identity\r\n%s%s", method, a->path, host,
                          upgrade ? "" : "Connection: close\r\n", headers ? headers : "");
    if (body) length += snprintf(head + length, room - (size_t)length, "Content-Length: %zu\r\n", body_length);
    length += snprintf(head + length, room - (size_t)length, "\r\n");
    int failed = net_write(n, head, (size_t)length, p);
    free(head);
    if (!failed && body_length) failed = net_write(n, body, body_length, p);
    return failed;
}

/* the answer's head, into head; what came after it (the body's start) into rest */
static int read_head(Net *n, HttpHead *head, Grown *rest, char **raw, Problem *p) {
    Grown got = {0};
    char part[16384];
    for (;;) {
        char why[300];
        int r = got.length ? http_head(got.text, (size_t)got.length, MAX_HEAD, head, why, sizeof why) : 0;
        if (r < 0) { free(got.text); return say(p, "%s: %s", n->host, why); }
        if (r > 0) break;
        int64_t k = net_read(n, part, sizeof part, p);
        if (k < 0) { free(got.text); return -1; }
        if (k == 0) {
            free(got.text);
            return say(p, got.length ? "%s closed the connection in the middle of its answer"
                                     : "%s closed the connection without answering", n->host);
        }
        if (grow(&got, part, k)) { free(got.text); return say(p, "the program ran out of memory"); }
    }
    *rest = (Grown){0};
    if (got.length > (int64_t)head->head_length &&
        grow(rest, got.text + head->head_length, got.length - (int64_t)head->head_length)) {
        free(got.text);
        return say(p, "the program ran out of memory");
    }
    if (raw) {  /* (the head itself, as text: for a caller that wants other headers from it) */
        *raw = malloc(head->head_length + 1);
        memcpy(*raw, got.text, head->head_length);
        (*raw)[head->head_length] = 0;
    }
    free(got.text);
    return 0;
}

/* the answer's body (after its head), whole, into body */
static int read_body(Net *n, const HttpHead *head, const char *method, Grown *start, Grown *body, Problem *p) {
    int no_body = strcmp(method, "HEAD") == 0 || head->status == 204 || head->status == 304 || head->status < 200;
    *body = (Grown){0};
    grow(body, "", 0);
    if (no_body) return 0;
    Chunks chunks = {0};
    char part[16384], *decoded = malloc(sizeof part > (size_t)start->length ? sizeof part : (size_t)start->length);
    int64_t taken = 0;
    const char *data = start->text;
    int64_t length = start->length;
    int result = 0;
    for (;;) {
        if (length > 0) {
            if (head->chunked) {
                char why[300];
                int64_t made = http_chunks(&chunks, data, (size_t)length, decoded, why, sizeof why);
                if (made < 0) { result = say(p, "%s: %s", n->host, why); break; }
                if (body->length + made > MAX_BODY) {
                    result = say(p, "its answer is bigger than %lld MB, more than a program takes",
                                 (long long)(MAX_BODY >> 20));
                    break;
                }
                grow(body, decoded, made);
                if (http_chunks_done(&chunks)) break;
            } else {
                int64_t use = length;
                if (head->content_length >= 0 && taken + use > head->content_length) use = head->content_length - taken;
                if (body->length + use > MAX_BODY) {
                    result = say(p, "its answer is bigger than %lld MB, more than a program takes",
                                 (long long)(MAX_BODY >> 20));
                    break;
                }
                grow(body, data, use);
                taken += use;
            }
        }
        if (!head->chunked && head->content_length >= 0 && taken >= head->content_length) break;
        if (head->content_length > MAX_BODY) {
            result = say(p, "its answer is bigger than %lld MB, more than a program takes", (long long)(MAX_BODY >> 20));
            break;
        }
        int64_t k = net_read(n, part, sizeof part, p);
        if (k < 0) { result = -1; break; }
        if (k == 0) {
            if (head->chunked || head->content_length >= 0)
                result = say(p, "%s closed the connection before its answer was all there", n->host);
            break;
        }
        data = part;
        length = k;
    }
    free(decoded);
    if (result) { free(body->text); *body = (Grown){0}; }
    return result;
}

static char *copy_text(const char *s) {
    size_t n = strlen(s);
    char *t = malloc(n + 1);
    memcpy(t, s, n + 1);
    return t;
}

int alk_net_request(const char *method, const char *address, const char *headers, const char *body,
                    int64_t *status, char **answer) {
    int64_t length;
    return alk_net_request_head(method, address, headers, body, body ? strlen(body) : 0, status, answer, &length,
                                NULL);
}

int alk_net_request_bytes(const char *method, const char *address, const char *headers, const char *body,
                          size_t body_length, int64_t *status, char **answer, int64_t *answer_length) {
    return alk_net_request_head(method, address, headers, body, body_length, status, answer, answer_length, NULL);
}

int alk_net_request_head(const char *method, const char *address, const char *headers, const char *body,
                         size_t body_length, int64_t *status, char **answer, int64_t *answer_length,
                         char **answer_head) {
    Problem p = {""};
    char current[8192];
    snprintf(current, sizeof current, "%s", address);
    char verb[16];
    snprintf(verb, sizeof verb, "%s", method);
    const char *sending = body;
    int64_t deadline = now_ms() + WHOLE_SECONDS * 1000;
    char first_host[256] = "";
    *status = 0;
    *answer_length = 0;
    for (int hops = 0;; hops++) {
        Address a;
        if (read_address(current, &a, &p)) break;
        if (!hops) snprintf(first_host, sizeof first_host, "%s", a.host);
        else if (strcasecmp(first_host, a.host) != 0) headers = NULL;  /* (a key is never sent on to another computer) */
        Net *n = net_open(a.host, a.port, a.secure, deadline, &p);
        if (!n) break;
        HttpHead head;
        Grown rest = {0}, got = {0};
        char *raw = NULL;
        if (send_request(n, &a, verb, headers, sending, sending ? body_length : 0, 0, &p) ||
            read_head(n, &head, &rest, &raw, &p)) {
            alk_net_close(n);
            break;
        }
        int redirect = (head.status == 301 || head.status == 302 || head.status == 303 || head.status == 307 ||
                        head.status == 308) && head.location[0];
        if (redirect) {
            free(raw);
            free(rest.text);
            alk_net_close(n);
            if (hops == MAX_REDIRECTS) { say(&p, "it sent me on more than %d times", MAX_REDIRECTS); break; }
            char next[8192];
            resolve(&a, head.location, next, sizeof next);
            if (a.secure && strncasecmp(next, "https://", 8) != 0) {
                say(&p, "it sent me on to '%s', which isn't secure (http, not https), so I didn't go there", next);
                break;
            }
            if (head.status == 303 || ((head.status == 301 || head.status == 302) && strcmp(verb, "POST") == 0)) {
                snprintf(verb, sizeof verb, "GET");  /* (as browsers do: the form's answer is fetched) */
                sending = NULL;
            }
            snprintf(current, sizeof current, "%s", next);
            continue;
        }
        int failed = read_body(n, &head, verb, &rest, &got, &p);
        free(rest.text);
        alk_net_close(n);
        if (failed) {
            free(raw);
            break;
        }
        *status = head.status;
        *answer = got.text;
        *answer_length = got.length;
        if (answer_head) *answer_head = raw;
        else free(raw);
        return 0;
    }
    if (!p.text[0]) say(&p, "there was no answer");
    *answer = copy_text(p.text);
    return 1;
}

/* --- for the web bridge: a connection of its own (a live connection, after its handshake) --------------------- */

/* Open address (http or https), send the request (method, path's headers, no body) and read the answer's head:
   the connection, with head filled in and what came after the head in early (malloc'd, early_length bytes); NULL
   if it failed (problem says why). */
Net *alk_net_exchange(const char *address, const char *headers, HttpHead *head, char **early, int64_t *early_length,
                      char *problem, size_t problem_size) {
    Problem p = {""};
    Address a;
    Net *n = NULL;
    Grown rest = {0};
    if (!read_address(address, &a, &p) && (n = net_open(a.host, a.port, a.secure, now_ms() + CONNECT_SECONDS * 2000,
                                                       &p))) {
        if (send_request(n, &a, "GET", headers, NULL, 0, 1, &p) || read_head(n, head, &rest, NULL, &p)) {
            alk_net_close(n);
            n = NULL;
        }
    }
    if (!n) {
        snprintf(problem, problem_size, "%s", p.text[0] ? p.text : "there was no answer");
        return NULL;
    }
    n->deadline = INT64_MAX;  /* (a live connection lasts as long as it is open: each read waits QUIET_SECONDS) */
    *early = rest.text;
    *early_length = rest.length;
    return n;
}

/* write all of data: 0, or -1 if the connection broke */
int alk_net_write(Net *n, const char *data, size_t length) {
    Problem p;
    pthread_mutex_lock(&n->lock);
    int failed = net_write(n, data, length, &p);
    pthread_mutex_unlock(&n->lock);
    return failed;
}

/* read some bytes, waiting as long as it takes: how many, 0 at the end, -1 if it broke. The wait is outside the
   lock (writes go on meanwhile); only reading what has arrived is inside it. */
int64_t alk_net_read(Net *n, char *into, size_t room) {
    Problem p;
    for (;;) {
        int pending = 0;
        if (n->secure) {
            pthread_mutex_lock(&n->lock);
            pending = mbedtls_ssl_get_bytes_avail(&n->ssl) > 0 || mbedtls_ssl_check_pending(&n->ssl);
            pthread_mutex_unlock(&n->lock);
        }
        if (pending) break;
        struct pollfd q = {n->fd, POLLIN, 0};
        int r = poll(&q, 1, -1);
        if (r > 0) break;
        if (r < 0 && errno != EINTR) return -1;
    }
    pthread_mutex_lock(&n->lock);
    int64_t got = net_read(n, into, room, &p);  /* (its deadline is for ever: a quiet live connection is still open) */
    pthread_mutex_unlock(&n->lock);
    return got;
}

/* stop the other side's reads and writes (from another thread, to end a read that is waiting) */
void alk_net_shutdown(Net *n) { shutdown(n->fd, SHUT_RDWR); }

/* --- what 'alankar outline' reads (alankar/bridges/linux/outline_names.h) ------------------------------------- */

#include "../linux/outline_names.h"
ALANKAR_NAME(alk_net_request)
ALANKAR_NAME(alk_net_request_bytes)
ALANKAR_NAME(alk_net_request_head)
ALANKAR_NAME(alk_net_exchange)
