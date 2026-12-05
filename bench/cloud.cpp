// The cloud pillar's speed test, in C++: the same work as bench/cloud.alk, done the same way. Files and functions in
// the cloud are Alankar's own C (alankar/bridges/cloud), so this calls the very same C functions with the same
// values. Each upload's question is worked out and shown as the Alankar program shows it, and answered yes, as
// typed there. What it measures is what the Alankar language adds around that work. It runs against the fake AWS
// 'alankar bench --cloud' starts, and prints each kind's time for one, in milliseconds, then what the work found.

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <string>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

extern "C" {
int alk_cloud_upload_question(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_upload(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_files(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_download(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_function_question(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_function(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_run_on_file(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_everything(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_cleanup_question(const int64_t *, int64_t *, char **, Alloc);
int alk_cloud_cleanup(const int64_t *, int64_t *, char **, Alloc);
}

static void *allocate(int64_t size) { return malloc((size_t)size); }
static int64_t T(const char *text) { return (int64_t)(intptr_t)text; }
static const char *text(int64_t value) { return value ? (const char *)(intptr_t)value : ""; }

static int64_t call(int (*f)(const int64_t *, int64_t *, char **, Alloc), std::initializer_list<int64_t> given) {
    int64_t values[8] = {0}, answer = 0;  // (on the stack, as Alankar passes them)
    size_t i = 0;
    for (int64_t v : given) values[i++] = v;
    char *problem = nullptr;
    if (f(values, &answer, &problem, allocate)) {
        fprintf(stderr, "%s\n", problem ? problem : "failed");
        exit(1);
    }
    return answer;
}

static int64_t length(int64_t list) { return ((const List *)(intptr_t)list)->length; }

static double now_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// (as Alankar asks: the question, a space, and the answer typed; "" asks nothing)
static int64_t asked(int64_t question) {
    if (!*text(question)) return T("yes");
    printf("%s ", text(question));
    return T("yes");
}

static int64_t upload(const char *path) {
    int64_t question = call(alk_cloud_upload_question, {T(path)});
    return call(alk_cloud_upload, {T(path), asked(question)});
}

int main() {
    int64_t first = upload("bench_notes.txt");
    int64_t question = call(alk_cloud_function_question, {T("bench_count.alk")});
    int64_t counter = call(alk_cloud_function, {T("bench_count.alk"), asked(question)});

    double start = now_ms();
    for (int i = 0; i < 20; i++) first = upload("bench_notes.txt");
    printf("time upload %.6f\n", (now_ms() - start) / 20);

    int64_t listed = 0;
    start = now_ms();
    for (int i = 0; i < 20; i++) listed = length(call(alk_cloud_files, {}));
    printf("time list %.6f\n", (now_ms() - start) / 20);

    start = now_ms();
    for (int i = 0; i < 20; i++) call(alk_cloud_download, {first, T("bench_fetched.txt")});
    printf("time fetch %.6f\n", (now_ms() - start) / 20);

    int64_t said = T("");
    start = now_ms();
    for (int i = 0; i < 5; i++) said = call(alk_cloud_run_on_file, {counter, first});
    printf("time run %.6f\n", (now_ms() - start) / 5);

    int64_t things = 0;
    start = now_ms();
    for (int i = 0; i < 10; i++) things = length(call(alk_cloud_everything, {}));
    printf("time everything %.6f\n", (now_ms() - start) / 10);

    FILE *f = fopen("bench_fetched.txt", "rb");
    long fetched = 0;
    if (f) {
        fseek(f, 0, SEEK_END);
        fetched = ftell(f);
        fclose(f);
    }
    printf("fact %lld\n", (long long)listed);
    printf("fact %ld\n", fetched);
    printf("fact %s\n", text(said));
    printf("fact %lld\n", (long long)things);
    question = call(alk_cloud_cleanup_question, {});
    printf("%s\n", text(call(alk_cloud_cleanup, {asked(question)})));
    return 0;
}
