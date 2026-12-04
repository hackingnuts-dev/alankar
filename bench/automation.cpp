// The automation speed test, in C++: the same work as bench/automation.alk, done the same way. Planned changes to
// files and other programs' windows are worked by Alankar's own C (alankar/bridges/automation), so this calls the very
// same C functions, with the same values, shows the same plans and reads the same answers from what is typed in (5
// noes, then 10 yeses). What it measures is what the Alankar language adds around that work. It prints each kind's
// time for one, in milliseconds, then what the work made.

#include <windows.h>

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <string>

extern "C" {
#include "automation.h"
int alk_au_plan_begin(const int64_t *, int64_t *, char **, Alloc);
int alk_au_plan_move(const int64_t *, int64_t *, char **, Alloc);
int alk_au_plan_preview(const int64_t *, int64_t *, char **, Alloc);
int alk_au_plan_count(const int64_t *, int64_t *, char **, Alloc);
int alk_au_plan_carry_out(const int64_t *, int64_t *, char **, Alloc);
int alk_au_undo_preview(const int64_t *, int64_t *, char **, Alloc);
int alk_au_undo_count(const int64_t *, int64_t *, char **, Alloc);
int alk_au_undo_carry_out(const int64_t *, int64_t *, char **, Alloc);
int alk_au_open(const int64_t *, int64_t *, char **, Alloc);
int alk_au_read(const int64_t *, int64_t *, char **, Alloc);
int alk_au_fill(const int64_t *, int64_t *, char **, Alloc);
int alk_au_close(const int64_t *, int64_t *, char **, Alloc);
}

static void *allocate(int64_t size) { return malloc((size_t)size); }

static int64_t T(const char *text) { return (int64_t)(intptr_t)text; }

static char *copy(const std::string &s) {
    char *out = (char *)malloc(s.size() + 1);
    memcpy(out, s.c_str(), s.size() + 1);
    return out;
}

static int64_t call(int (*f)(const int64_t *, int64_t *, char **, Alloc), std::initializer_list<int64_t> given) {
    int64_t values[8], answer = 0;  // (on the stack, as Alankar passes them)
    size_t i = 0;
    for (int64_t v : given) values[i++] = v;
    char *problem = nullptr;
    if (f(values, &answer, &problem, allocate)) {
        fprintf(stderr, "%s\n", problem ? problem : "failed");
        exit(1);
    }
    return answer;
}

static void show(int64_t text) { printf("%s\n", (const char *)(intptr_t)text); }

static char *ask(const char *question) {  // (as Alankar's ask: the question, then a line typed in)
    printf("%s", question);
    fflush(stdout);
    char line[256];
    if (!fgets(line, sizeof line, stdin)) exit(1);
    line[strcspn(line, "\r\n")] = 0;
    return copy(line);
}

static const char *QUESTION = "Go ahead? Type yes to make these changes (anything else changes nothing): ";

// show, ask if there is anything to do, carry out: as the translator writes 'plan these changes:' and 'undo'
static void show_ask_carry_out(int64_t preview, int (*count)(const int64_t *, int64_t *, char **, Alloc),
                               int (*carry_out)(const int64_t *, int64_t *, char **, Alloc)) {
    show(preview);
    if (call(count, {}) == 0) {
        call(carry_out, {T("")});
        return;
    }
    show(call(carry_out, {T(ask(QUESTION))}));
}

static const char *TYPES[] = {"Pictures", "Documents", "Music", "Archives"};
static const char *ENDINGS[] = {".jpg", ".pdf", ".mp3", ".zip"};

static void plan_moves() {
    call(alk_au_plan_begin, {T("bench.undo")});
    for (int n = 1; n <= 1000; n++) {
        int which = n % 4;
        char *from = copy("files/f" + std::to_string(n) + ENDINGS[which]);
        char *to = copy(std::string("files/") + TYPES[which] + "/");
        call(alk_au_plan_move, {T(from), T(to)});
    }
    show_ask_carry_out(call(alk_au_plan_preview, {}), alk_au_plan_count, alk_au_plan_carry_out);
}

static double now_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

static List *list_of(std::initializer_list<const char *> texts) {
    List *l = au_list(4, allocate);
    for (const char *t : texts) au_push(l, T(t), allocate);
    return l;
}

int main() {
    SetConsoleOutputCP(CP_UTF8);
    CreateDirectoryA("files", NULL);
    for (int n = 1; n <= 1000; n++) {
        std::string path = "files/f" + std::to_string(n) + ENDINGS[n % 4];
        FILE *f = fopen(path.c_str(), "wb");
        fprintf(f, "file %d", n);
        fclose(f);
    }

    double start = now_ms();
    for (int r = 0; r < 5; r++) plan_moves();
    printf("time plan %.6f\n", (now_ms() - start) / 5);

    start = now_ms();
    for (int r = 0; r < 5; r++) {
        plan_moves();
        show_ask_carry_out(call(alk_au_undo_preview, {T("bench.undo")}), alk_au_undo_count, alk_au_undo_carry_out);
    }
    printf("time tidy %.6f\n", (now_ms() - start) / 5);

    int64_t form = call(alk_au_open, {T("form.exe")});
    int64_t total = T("");
    start = now_ms();
    for (int r = 0; r < 200; r++) total = call(alk_au_read, {form, T("Total")});
    printf("time read %.6f\n", (now_ms() - start) / 200);

    List *names = list_of({"Name", "City"}), *texts = list_of({"Asha Rao", "Pune"});
    start = now_ms();
    for (int r = 0; r < 100; r++) call(alk_au_fill, {form, T((const char *)names), T((const char *)texts)});
    printf("time fill %.6f\n", (now_ms() - start) / 100);

    int files = 0;
    WIN32_FIND_DATAA found;
    HANDLE h = FindFirstFileA("files\\*", &found);
    do
        if (!(found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) files++;
    while (FindNextFileA(h, &found));
    FindClose(h);
    printf("fact %d files back where they were\n", files);
    printf("fact total %s\n", (const char *)(intptr_t)total);
    printf("fact city %s\n", (const char *)(intptr_t)call(alk_au_read, {form, T("City")}));
    call(alk_au_close, {form});
    return 0;
}
