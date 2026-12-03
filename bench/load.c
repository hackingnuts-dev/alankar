/* The web speed test's client: many connections at once, each asking for the same addresses again and again
   (keeping its connection open, as a browser does), for a number of seconds.

       load.exe PORT SECONDS CONNECTIONS ADDRESS [ADDRESS ...]

   Each connection goes through the addresses in turn. At the end it writes one JSON line: how many requests were
   answered, how many a second, how many went wrong (not 2xx/3xx, or the connection failed), and how long answers
   took (the middle one, and 99 in 100 within). Used by 'alankar bench --web' (alankar/tools/bench_web.py). */

#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#pragma comment(lib, "ws2_32.lib")

#define MAX_TIMES 2000000

static int port, seconds, connections, address_count;
static char **addresses;
static volatile LONG going = 1;
static volatile LONG64 answered, wrong;
static double frequency;
static float *times;          /* how long each answer took, in microseconds (shared, by position) */
static volatile LONG64 time_count;
static volatile LONG told;   /* the first thing that went wrong is said (on stderr) */

static void say_wrong(const char *what, int code) {
    if (InterlockedExchange(&told, 1) == 0) fprintf(stderr, "load: %s (%d)\n", what, code);
}

static double now(void) {
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / frequency;
}

static SOCKET connect_to(void) {
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    struct sockaddr_in where = {0};
    where.sin_family = AF_INET;
    where.sin_port = htons((u_short)port);
    where.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(s, (struct sockaddr *)&where, sizeof where) != 0) {
        say_wrong("can't connect", WSAGetLastError());
        closesocket(s);
        return INVALID_SOCKET;
    }
    BOOL yes = TRUE;
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&yes, sizeof yes);
    DWORD wait = 10000;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&wait, sizeof wait);
    return s;
}

/* One answer: its status, or 0 if the connection failed. The whole answer is read (by Content-Length). */
static int read_answer(SOCKET s, char *buffer, int room, int *keep) {
    int have = 0;
    char *end = NULL;
    while (!end) {
        if (have >= room - 1) return 0;
        int got = recv(s, buffer + have, room - 1 - have, 0);
        if (got <= 0) return 0;
        have += got;
        buffer[have] = 0;
        end = strstr(buffer, "\r\n\r\n");
    }
    int status = atoi(buffer + 9);
    long long length = 0;
    char *found = strstr(buffer, "Content-Length:");
    if (!found) found = strstr(buffer, "content-length:");
    if (found) length = _strtoi64(found + 15, NULL, 10);
    *keep = !(strstr(buffer, "Connection: close") || strstr(buffer, "connection: close"));
    long long body = have - (end + 4 - buffer);
    while (body < length) {
        int got = recv(s, buffer, room - 1, 0);
        if (got <= 0) return 0;
        body += got;
    }
    return status;
}

static DWORD WINAPI client(void *given) {
    int which = (int)(intptr_t)given;
    char *buffer = malloc(1 << 20);
    char **asks = malloc(sizeof(char *) * (size_t)address_count);
    int *lengths = malloc(sizeof(int) * (size_t)address_count);
    for (int i = 0; i < address_count; i++) {
        asks[i] = malloc(2048);
        lengths[i] = snprintf(asks[i], 2048, "GET %s HTTP/1.1\r\nHost: localhost:%d\r\nUser-Agent: alankar-load\r\n"
                                             "Accept: */*\r\n\r\n", addresses[i], port);
    }
    SOCKET s = connect_to();
    int next = which % address_count;
    while (going) {
        if (s == INVALID_SOCKET) {
            InterlockedIncrement64(&wrong);
            Sleep(1);
            s = connect_to();
            continue;
        }
        double start = now();
        int keep = 1, status = 0;
        if (send(s, asks[next], lengths[next], 0) == lengths[next]) status = read_answer(s, buffer, 1 << 20, &keep);
        double took = now() - start;
        if (!going) break;
        if (status >= 200 && status < 400) {
            InterlockedIncrement64(&answered);
            LONG64 at = InterlockedIncrement64(&time_count) - 1;
            if (at < MAX_TIMES) times[at] = (float)(took * 1e6);
        } else {
            InterlockedIncrement64(&wrong);
            say_wrong(status ? "answered with status" : "the connection failed", status ? status : WSAGetLastError());
        }
        if (!status || !keep) {
            /* closed at once (a reset), so no socket is left waiting to time out: a run of many failures would
               otherwise use up the computer's ports (Windows keeps each closed one for up to 4 minutes) */
            struct linger now_ = {1, 0};
            setsockopt(s, SOL_SOCKET, SO_LINGER, (const char *)&now_, sizeof now_);
            closesocket(s);
            if (!status) Sleep(1);
            s = connect_to();
        }
        next = (next + 1) % address_count;
    }
    if (s != INVALID_SOCKET) closesocket(s);
    return 0;
}

static int by_size(const void *a, const void *b) {
    float x = *(const float *)a, y = *(const float *)b;
    return x < y ? -1 : x > y;
}

int main(int argc, char **argv) {
    if (argc < 5) {
        fprintf(stderr, "load.exe PORT SECONDS CONNECTIONS ADDRESS [ADDRESS ...]\n");
        return 2;
    }
    port = atoi(argv[1]);
    seconds = atoi(argv[2]);
    connections = atoi(argv[3]);
    addresses = argv + 4;
    address_count = argc - 4;
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    frequency = (double)f.QuadPart;
    times = malloc(sizeof(float) * MAX_TIMES);
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
    HANDLE *threads = malloc(sizeof(HANDLE) * (size_t)connections);
    double start = now();
    for (int i = 0; i < connections; i++)
        threads[i] = CreateThread(NULL, 256 * 1024, client, (void *)(intptr_t)i, STACK_SIZE_PARAM_IS_A_RESERVATION, NULL);
    Sleep((DWORD)seconds * 1000);
    InterlockedExchange(&going, 0);
    double took = now() - start;
    for (int i = 0; i < connections; i++) {
        WaitForSingleObject(threads[i], 15000);
        CloseHandle(threads[i]);
    }
    long long count = time_count < MAX_TIMES ? time_count : MAX_TIMES;
    qsort(times, (size_t)count, sizeof(float), by_size);
    double middle = count ? times[count / 2] / 1000.0 : 0, p99 = count ? times[(count * 99) / 100] / 1000.0 : 0;
    printf("{\"requests\": %lld, \"seconds\": %.3f, \"per_second\": %.1f, \"wrong\": %lld, \"middle_ms\": %.3f, "
           "\"p99_ms\": %.3f}\n", (long long)answered, took, (double)answered / took, (long long)wrong, middle, p99);
    return 0;
}
