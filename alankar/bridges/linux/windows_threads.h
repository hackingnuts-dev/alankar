/* Windows' threads, locks, events and sockets, made from POSIX's, for the bridges built for Linux that use them
   (the web pillar's server and its live connections). Included by those bridges themselves, only when they aren't
   built for Windows, after msvc_names.h (which every bridge built for Linux has first).

   A slim reader/writer lock becomes a mutex (shared and exclusive alike: only ever held for a moment), a condition
   variable a pthread one, an event a mutex, a condition and a flag, and a socket a file descriptor. */

#ifndef ALANKAR_WINDOWS_THREADS_H
#define ALANKAR_WINDOWS_THREADS_H

#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

typedef uint32_t DWORD;
typedef int32_t LONG;
typedef int BOOL;
#define WINAPI
#define INFINITE 0xFFFFFFFFu
#ifndef FALSE
#define FALSE 0
#define TRUE 1
#endif

/* --- locks and conditions --- */

typedef pthread_mutex_t SRWLOCK;
#define SRWLOCK_INIT PTHREAD_MUTEX_INITIALIZER
#define InitializeSRWLock(l) pthread_mutex_init((l), NULL)
#define AcquireSRWLockExclusive(l) pthread_mutex_lock(l)
#define ReleaseSRWLockExclusive(l) pthread_mutex_unlock(l)
#define AcquireSRWLockShared(l) pthread_mutex_lock(l)
#define ReleaseSRWLockShared(l) pthread_mutex_unlock(l)

typedef pthread_cond_t CONDITION_VARIABLE;
#define CONDITION_VARIABLE_INIT PTHREAD_COND_INITIALIZER
#define WakeConditionVariable(c) pthread_cond_signal(c)
#define WakeAllConditionVariable(c) pthread_cond_broadcast(c)

static inline struct timespec alankar_after(DWORD milliseconds) {
    struct timespec when;
    clock_gettime(CLOCK_REALTIME, &when);
    when.tv_sec += milliseconds / 1000;
    when.tv_nsec += (long)(milliseconds % 1000) * 1000000L;
    if (when.tv_nsec >= 1000000000L) when.tv_sec++, when.tv_nsec -= 1000000000L;
    return when;
}

/* gives back 0 when the time ran out (as Windows does) */
static inline BOOL SleepConditionVariableSRW(CONDITION_VARIABLE *c, SRWLOCK *l, DWORD milliseconds, unsigned long f) {
    (void)f;
    if (milliseconds == INFINITE) return pthread_cond_wait(c, l) == 0;
    struct timespec when = alankar_after(milliseconds);
    return pthread_cond_timedwait(c, l, &when) == 0;
}

/* --- counting, all at once --- */

#define InterlockedIncrement(p) __atomic_add_fetch((p), 1, __ATOMIC_SEQ_CST)
#define InterlockedDecrement(p) __atomic_sub_fetch((p), 1, __ATOMIC_SEQ_CST)
#define InterlockedExchange(p, v) __atomic_exchange_n((p), (v), __ATOMIC_SEQ_CST)

/* --- events and threads: a HANDLE is one of these --- */

typedef struct AlankarHandle {
    int thread;                  /* 1: a thread's (closing it changes nothing: it is detached); 0: an event */
    pthread_mutex_t lock;
    pthread_cond_t changed;
    int set;
} *HANDLE;

static inline HANDLE CreateEventA(void *security, BOOL manual, BOOL set, const char *name) {
    (void)security, (void)manual, (void)name;  /* (only events that reset themselves are used) */
    HANDLE h = (HANDLE)calloc(1, sizeof *h);
    pthread_mutex_init(&h->lock, NULL);
    pthread_cond_init(&h->changed, NULL);
    h->set = set;
    return h;
}

static inline BOOL SetEvent(HANDLE h) {
    pthread_mutex_lock(&h->lock);
    h->set = 1;
    pthread_cond_signal(&h->changed);
    pthread_mutex_unlock(&h->lock);
    return 1;
}

#define WAIT_OBJECT_0 0u
#define WAIT_TIMEOUT 258u

static inline DWORD WaitForSingleObject(HANDLE h, DWORD milliseconds) {
    pthread_mutex_lock(&h->lock);
    struct timespec when = alankar_after(milliseconds == INFINITE ? 0 : milliseconds);
    int timed_out = 0;
    while (!h->set && !timed_out) {
        if (milliseconds == INFINITE) pthread_cond_wait(&h->changed, &h->lock);
        else timed_out = pthread_cond_timedwait(&h->changed, &h->lock, &when) == ETIMEDOUT;
    }
    int was = h->set;
    h->set = 0;  /* (it resets itself) */
    pthread_mutex_unlock(&h->lock);
    return was ? WAIT_OBJECT_0 : WAIT_TIMEOUT;
}

typedef DWORD (*LPTHREAD_START_ROUTINE)(void *);

typedef struct { LPTHREAD_START_ROUTINE start; void *given; } AlankarThreadStart;

static void *alankar_thread(void *given) {
    AlankarThreadStart start = *(AlankarThreadStart *)given;
    free(given);
    start.start(start.given);
    return NULL;
}

static inline HANDLE CreateThread(void *security, size_t stack, LPTHREAD_START_ROUTINE start, void *given,
                                  DWORD flags, DWORD *id) {
    (void)security, (void)flags, (void)id;
    AlankarThreadStart *s = (AlankarThreadStart *)malloc(sizeof *s);
    s->start = start, s->given = given;
    pthread_attr_t how;
    pthread_attr_init(&how);
    pthread_attr_setdetachstate(&how, PTHREAD_CREATE_DETACHED);
    if (stack) pthread_attr_setstacksize(&how, stack < 65536 ? 65536 : stack);
    pthread_t t;
    int failed = pthread_create(&t, &how, alankar_thread, s);
    pthread_attr_destroy(&how);
    if (failed) {
        free(s);
        return NULL;
    }
    HANDLE h = (HANDLE)calloc(1, sizeof *h);
    h->thread = 1;
    return h;
}

static inline BOOL CloseHandle(HANDLE h) {
    if (!h) return 0;
    if (!h->thread) {
        pthread_mutex_destroy(&h->lock);
        pthread_cond_destroy(&h->changed);
    }
    free(h);
    return 1;
}

static inline void Sleep(DWORD milliseconds) {
    struct timespec t = {(time_t)(milliseconds / 1000), (long)(milliseconds % 1000) * 1000000L};
    nanosleep(&t, NULL);
}

/* --- sockets --- */

typedef int SOCKET;
#define INVALID_SOCKET (-1)
#define SOCKET_ERROR (-1)
#define closesocket close
#define WSAGetLastError() errno
#define WSAEADDRINUSE EADDRINUSE
#define WSAEACCES EACCES

/* --- files --- */

#define INVALID_FILE_ATTRIBUTES 0xFFFFFFFFu
#define FILE_ATTRIBUTE_DIRECTORY 0x10u

static inline DWORD GetFileAttributesA(const char *path) {
    struct stat about;
    if (stat(path, &about)) return INVALID_FILE_ATTRIBUTES;
    return S_ISDIR(about.st_mode) ? FILE_ATTRIBUTE_DIRECTORY : 0x80u /* (FILE_ATTRIBUTE_NORMAL) */;
}

/* the program's own path (module: always the program's) */
static inline DWORD GetModuleFileNameA(void *module, char *out, DWORD size) {
    (void)module;
    ssize_t n = readlink("/proc/self/exe", out, size ? size - 1 : 0);
    if (n <= 0) return 0;
    out[n] = 0;
    return (DWORD)n;
}

#endif
