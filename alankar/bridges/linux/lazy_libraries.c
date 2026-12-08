/* Linux's own libraries, loaded when a program first needs one (system_libraries.toml; alankar/bridges/linux/lazy.py).

   A program for Linux that shows a window, plays a sound, prints or reads a calendar uses libraries that come with
   the system (GTK 4, PulseAudio, CUPS, ICU, ...). It isn't linked with them: each function it calls from one is a
   small trampoline (made by lazy.py, beside this file's code) that, the first time, loads the library with dlopen,
   finds the function with dlsym, and from then on jumps straight to it. So:
   - building the program needs none of those libraries, nor their headers (no -dev packages, no pkg-config);
   - the program starts on any Linux with glibc, and only needs a library when it first uses something from it;
   - when that library isn't there (a minimal server, say), it says plainly what is missing and which package
     brings it, and offers to install it, asking first: it never installs anything without a yes.

   ICU puts its version into every function's name (ucal_open_74): its libraries are found by trying the versions
   from newest to oldest, and each function is looked up with that version added. */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

struct alk_library {
    const char *what;        /* what the program uses it for: "windows (GTK 4)" */
    const char *names;       /* its sonames, separated by '|': "libgtk-4.so.1" */
    const char *packages;    /* Ubuntu's (Debian's) packages that bring it, newest naming first: "libgtk-4-1" */
    int versioned;           /* 1: ICU (names and functions carry the version) */
};

/* made by lazy.py, for this program: */
extern const struct alk_library alk_libraries[];
extern const int alk_library_count;
extern const char *const alk_function_names[];
extern const int alk_function_library[];
extern void *alk_function_addresses[];

static void *handles[64];
static int versions[64];
static pthread_mutex_t loading = PTHREAD_MUTEX_INITIALIZER;

static int at_a_terminal(void) { return isatty(STDIN_FILENO) && isatty(STDERR_FILENO); }

static int run(char *const argv[], int quiet) {
    pid_t child = fork();
    if (child < 0) return -1;
    if (child == 0) {
        if (quiet) {
            FILE *nowhere = freopen("/dev/null", "w", stdout);
            nowhere = freopen("/dev/null", "w", stderr);
            (void)nowhere;
        }
        execvp(argv[0], argv);
        _exit(127);
    }
    int status = 0;
    while (waitpid(child, &status, 0) < 0 && errno == EINTR) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

/* the first of the library's packages this system's apt knows (Ubuntu renamed some: libglib2.0-0t64 from 24.04) */
static int known_package(const char *packages, char *chosen, size_t size) {
    char list[256];
    snprintf(list, sizeof list, "%s", packages);
    int have_apt = access("/usr/bin/apt-cache", X_OK) == 0;
    for (char *name = strtok(list, "|"); name; name = strtok(NULL, "|")) {
        char *argv[] = {"apt-cache", "show", "--no-all-versions", name, NULL};
        if (!have_apt || run(argv, 1) == 0) {
            snprintf(chosen, size, "%s", name);
            return have_apt;
        }
    }
    snprintf(chosen, size, "%s", packages);   /* (no apt, or none known: all the names, for the person to look up) */
    for (char *bar = strchr(chosen, '|'); bar; bar = strchr(bar, '|')) *bar = '/';
    return 0;
}

static void *open_library(int index) {
    const struct alk_library *library = &alk_libraries[index];
    char names[256], name[128];
    snprintf(names, sizeof names, "%s", library->names);
    for (char *each = strtok(names, "|"); each; each = strtok(NULL, "|")) {
        if (library->versioned) {   /* libicuuc.so.%d: the newest there is */
            for (int version = 99; version >= 50; version--) {
                snprintf(name, sizeof name, each, version);
                void *handle = dlopen(name, RTLD_NOW | RTLD_GLOBAL);
                if (handle) { versions[index] = version; return handle; }
            }
        } else {
            void *handle = dlopen(each, RTLD_NOW | RTLD_GLOBAL);
            if (handle) return handle;
        }
    }
    return NULL;
}

/* The library isn't there: say so, and offer to install it (asking first). Gives back its handle, if the install
   made it loadable; otherwise the program stops, as it can't do what it was asked. */
static void *missing(int index) {
    const struct alk_library *library = &alk_libraries[index];
    char package[160], shown[160];
    snprintf(shown, sizeof shown, "%s", library->names);
    for (char *bar = strchr(shown, '|'); bar; bar = strchr(bar, '|')) *bar = ' ';
    if (library->versioned) { char *mark = strstr(shown, "%d"); if (mark) { mark[0] = 'N'; memmove(mark + 1, mark + 2, strlen(mark + 2) + 1); } }
    int apt = known_package(library->packages, package, sizeof package);
    fprintf(stderr, "\nThis program uses %s, which needs a library this computer doesn't have: %s.\n", library->what, shown);
    if (!apt) {
        fprintf(stderr, "Install it with your system's package manager (on Ubuntu or Debian it comes in %s), then run "
                        "the program again.\n", package);
        exit(1);
    }
    fprintf(stderr, "It comes in Ubuntu's package %s. To install it:\n    sudo apt install %s\n", package, package);
    if (!at_a_terminal()) {
        fprintf(stderr, "Run that, then run the program again.\n");
        exit(1);
    }
    fprintf(stderr, "Install it now? sudo will ask for your password. [y/N] ");
    fflush(stderr);
    char answer[16] = "";
    if (!fgets(answer, sizeof answer, stdin) || (answer[0] != 'y' && answer[0] != 'Y')) {
        fprintf(stderr, "Nothing was installed. Run the command above when you want to, then run the program again.\n");
        exit(1);
    }
    char *argv[] = {"sudo", "apt", "install", package, NULL};
    int status = run(argv, 0);
    void *handle = status == 0 ? open_library(index) : NULL;
    if (!handle) {
        fprintf(stderr, "It still isn't there (the install %s). Run the command above, then run the program again.\n",
                status == 0 ? "finished, but the library can't be loaded" : "didn't finish");
        exit(1);
    }
    fprintf(stderr, "Installed: carrying on.\n");
    return handle;
}

/* Called by a trampoline the first time: the function's address (kept, so the trampoline jumps straight there next
   time). */
void *alk_lazy_resolve(long which) {
    pthread_mutex_lock(&loading);
    void *found = alk_function_addresses[which];
    if (!found) {
        int index = alk_function_library[which];
        if (!handles[index]) {
            void *handle = open_library(index);
            handles[index] = handle ? handle : missing(index);
        }
        if (alk_libraries[index].versioned) {
            char name[160];
            snprintf(name, sizeof name, "%s_%d", alk_function_names[which], versions[index]);
            found = dlsym(handles[index], name);
        } else {
            found = dlsym(handles[index], alk_function_names[which]);
        }
        if (!found) {
            char package[160];
            known_package(alk_libraries[index].packages, package, sizeof package);
            fprintf(stderr, "\nThis program uses %s, and this computer's copy of it is too old: it has no %s. Update "
                            "it (on Ubuntu: sudo apt install --only-upgrade %s), then run the program again.\n",
                    alk_libraries[index].what, alk_function_names[which], package);
            exit(1);
        }
        __atomic_store_n(&alk_function_addresses[which], found, __ATOMIC_RELEASE);
    }
    pthread_mutex_unlock(&loading);
    return found;
}

/* The trampolines' shared part: every argument register is kept (integers, and the eight vector ones, which a
   variadic call also counts in %al), the function is found, and the call carries on to it as if made directly. */
__asm__(
    ".text\n"
    ".globl alk_lazy_common\n"
    ".hidden alk_lazy_common\n"
    ".type alk_lazy_common,@function\n"
    "alk_lazy_common:\n"
    "    pushq %rdi\n    pushq %rsi\n    pushq %rdx\n    pushq %rcx\n    pushq %r8\n    pushq %r9\n    pushq %rax\n"
    "    subq $128, %rsp\n"
    "    movdqu %xmm0, 0(%rsp)\n    movdqu %xmm1, 16(%rsp)\n    movdqu %xmm2, 32(%rsp)\n    movdqu %xmm3, 48(%rsp)\n"
    "    movdqu %xmm4, 64(%rsp)\n    movdqu %xmm5, 80(%rsp)\n    movdqu %xmm6, 96(%rsp)\n    movdqu %xmm7, 112(%rsp)\n"
    "    movq %r11, %rdi\n"
    "    call alk_lazy_resolve\n"
    "    movq %rax, %r11\n"
    "    movdqu 0(%rsp), %xmm0\n    movdqu 16(%rsp), %xmm1\n    movdqu 32(%rsp), %xmm2\n    movdqu 48(%rsp), %xmm3\n"
    "    movdqu 64(%rsp), %xmm4\n    movdqu 80(%rsp), %xmm5\n    movdqu 96(%rsp), %xmm6\n    movdqu 112(%rsp), %xmm7\n"
    "    addq $128, %rsp\n"
    "    popq %rax\n    popq %r9\n    popq %r8\n    popq %rcx\n    popq %rdx\n    popq %rsi\n    popq %rdi\n"
    "    jmpq *%r11\n"
    ".size alk_lazy_common, .-alk_lazy_common\n");
