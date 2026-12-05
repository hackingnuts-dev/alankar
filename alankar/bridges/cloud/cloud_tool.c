/* 'alankar cloud list' and 'alankar cloud cleanup' on Linux: cloud.c's own functions, in a small program of their
   own (on Windows, cloud.c is a library that Python calls through ctypes; on Linux, cloud.c is built with Mbed TLS
   for musl, which Python's glibc can't load, so Python runs this instead).

       alankar-cloud text NAME [VALUE...]     the text NAME gives back
       alankar-cloud texts NAME [VALUE...]    the list of texts it gives back, each ended by a zero byte

   What went wrong goes to its error output, and it ends with 1. */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*Alloc)(int64_t);
typedef int (*CloudCall)(const int64_t *, int64_t *, char **, Alloc);
typedef struct { int64_t length, capacity; int64_t *items; } List;

int alk_cloud_everything(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_cleanup_question(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_cleanup(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_signature_for_test(const int64_t *, int64_t *, char **, Alloc);
void *alk_cloud_allocate(int64_t size);

static const struct { const char *name; CloudCall call; } CALLS[] = {
    {"alk_cloud_everything", alk_cloud_everything},
    {"alk_cloud_cleanup_question", alk_cloud_cleanup_question},
    {"alk_cloud_cleanup", alk_cloud_cleanup},
    {"alk_cloud_signature_for_test", alk_cloud_signature_for_test},
};

int main(int argc, char **argv) {
    if (argc < 3 || (strcmp(argv[1], "text") && strcmp(argv[1], "texts"))) {
        fprintf(stderr, "alankar-cloud text|texts NAME [VALUE...]\n");
        return 2;
    }
    CloudCall call = NULL;
    for (size_t i = 0; i < sizeof CALLS / sizeof CALLS[0]; i++)
        if (!strcmp(CALLS[i].name, argv[2])) call = CALLS[i].call;
    if (!call) {
        fprintf(stderr, "alankar-cloud: there is no %s\n", argv[2]);
        return 2;
    }
    int64_t values[16] = {0};
    for (int i = 3; i < argc && i - 3 < 16; i++) values[i - 3] = (int64_t)(intptr_t)argv[i];
    int64_t answer = 0;
    char *problem = NULL;
    if (call(values, &answer, &problem, alk_cloud_allocate)) {
        fputs(problem ? problem : "the cloud call failed", stderr);
        return 1;
    }
    if (!strcmp(argv[1], "text")) {
        if (answer) fputs((const char *)(intptr_t)answer, stdout);
    } else if (answer) {
        const List *l = (const List *)(intptr_t)answer;
        for (int64_t i = 0; i < l->length; i++) {
            const char *item = (const char *)(intptr_t)l->items[i];
            fwrite(item ? item : "", 1, item ? strlen(item) + 1 : 1, stdout);
        }
    }
    return 0;
}
