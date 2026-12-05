/* Alankar OS's scheduler: steps that run at the same time, taking turns.

   'do these at the same time:' starts each of its steps as a task, with a stack of its own. One task runs at a
   time, and tasks take turns at safe moments:

     - while a task waits ('wait 1 second'), the others run; when they are all waiting, the computer rests until
       the first of them is due
     - while a task waits for a key, the others run
     - after a task shows a line, if it has had its turn (TURN milliseconds) the next task runs

   So two programs that show a line, wait, and show another take turns, as they would on Windows, and a task that
   never waits still lets the others run every line or so. A task only ever stops at those moments, never in the
   middle of a step, so tasks need no locks.

   Switching from one task to another saves the registers the Microsoft x64 calling convention says a function
   must keep (rbx, rbp, rdi, rsi, r12 to r15, xmm6 to xmm15) on the task's own stack, and moves to the other's. */

#include "kernel.h"

#define STACK_SIZE (256 * 1024)
#define TURN 20                     /* milliseconds */

typedef struct task {
    u64 stack_pointer;              /* (while it isn't running) */
    u8 *stack;
    int (*work)(void *context);
    void *context;
    int finished;
    u64 wake_at;                    /* the time stamp it waits for (0: ready) */
    struct task *next;              /* the tasks, in a ring, in the order they started */
} task;

static task first_task;             /* the program itself */
static task *running = &first_task;
static int others;                  /* how many tasks besides the program itself */
static u64 turn_began;
static int stopping;

/* Save this task's registers and stack pointer (into *save), then carry on from to's stack pointer. */
__attribute__((naked)) static void switch_stacks(u64 *save, u64 to) {
    __asm__ volatile(
        "push %rbp\n push %rbx\n push %rdi\n push %rsi\n push %r12\n push %r13\n push %r14\n push %r15\n"
        "sub $168, %rsp\n"
        "movdqu %xmm6, 0(%rsp)\n movdqu %xmm7, 16(%rsp)\n movdqu %xmm8, 32(%rsp)\n movdqu %xmm9, 48(%rsp)\n"
        "movdqu %xmm10, 64(%rsp)\n movdqu %xmm11, 80(%rsp)\n movdqu %xmm12, 96(%rsp)\n movdqu %xmm13, 112(%rsp)\n"
        "movdqu %xmm14, 128(%rsp)\n movdqu %xmm15, 144(%rsp)\n"
        "mov %rsp, (%rcx)\n"
        "mov %rdx, %rsp\n"
        "movdqu 0(%rsp), %xmm6\n movdqu 16(%rsp), %xmm7\n movdqu 32(%rsp), %xmm8\n movdqu 48(%rsp), %xmm9\n"
        "movdqu 64(%rsp), %xmm10\n movdqu 80(%rsp), %xmm11\n movdqu 96(%rsp), %xmm12\n movdqu 112(%rsp), %xmm13\n"
        "movdqu 128(%rsp), %xmm14\n movdqu 144(%rsp), %xmm15\n"
        "add $168, %rsp\n"
        "pop %r15\n pop %r14\n pop %r13\n pop %r12\n pop %rsi\n pop %rdi\n pop %rbx\n pop %rbp\n"
        "ret\n");
}

static u64 now(void) {
    i64 stamp;
    alk_os_ticks(&stamp);
    return (u64)stamp;
}

static u64 stamps_per_ms(void) {
    i64 per_second;
    alk_os_ticks_per_second(&per_second);
    return (u64)per_second / 1000 + 1;
}

static void switch_to(task *next) {
    task *was = running;
    running = next;
    turn_began = now();
    if (next != was) switch_stacks(&was->stack_pointer, next->stack_pointer);
}

/* Give the next task that is ready its turn (this one too, if it is the only one ready). When none is ready,
   rest until the first is due. */
static void next_turn(void) {
    for (;;) {
        u64 time = now(), soonest = ~0ULL;
        task *t = running;
        do {
            t = t->next;
            if (!t->finished) {
                if (t->wake_at <= time) {
                    t->wake_at = 0;
                    switch_to(t);
                    return;
                }
                if (t->wake_at < soonest) soonest = t->wake_at;
            }
        } while (t != running);
        u64 rest = (soonest - time) / stamps_per_ms();  /* (no one is ready: rest, a millisecond at most) */
        alk_os_system->boot_services->stall(rest ? 1000 : 50);
    }
}

/* Where every task begins: run its steps, then never run again. */
static void task_begins(void) {
    task *me = running;
    me->work(me->context);
    me->finished = 1;
    next_turn();
    alk_os_panic("Alankar OS went back to a task that had finished. (This is a mistake in Alankar.)");
}

/* 'do these at the same time:' starts a step: as a task, ready to run at the next turn. */
void *alk_thread_start(int (*work)(void *context), void *context, i64 counted) {
    (void)counted;
    if (!first_task.next) first_task.next = &first_task;
    task *made = alk_alloc(sizeof(task));
    memset(made, 0, sizeof *made);
    made->stack = alk_alloc(STACK_SIZE);
    made->work = work;
    made->context = context;
    /* the new stack, as switch_stacks leaves one: the saved registers (zeros), then where to go (task_begins), and
       a pretend return address under it, so task_begins starts with the stack lined up as after a call */
    u64 top = ((u64)made->stack + STACK_SIZE) & ~15ULL;
    u64 *slot = (u64 *)top;
    *--slot = 0;
    *--slot = (u64)task_begins;
    made->stack_pointer = (u64)slot - (168 + 8 * 8);  /* (the xmm registers' room, then the 8 registers) */
    memset((void *)made->stack_pointer, 0, 168 + 8 * 8);
    task *last = &first_task;
    while (last->next != &first_task) last = last->next;
    last->next = made;
    made->next = &first_task;
    others++;
    return made;
}

void alk_thread_begin(void) {}
void alk_thread_done(void) {}

/* Wait for a task to finish (taking turns meanwhile), then let it go. */
void alk_thread_finish(void *handle) {
    task *done = handle;
    while (!done->finished) next_turn();
    task *before = &first_task;
    while (before->next != done) before = before->next;
    before->next = done->next;
    alk_free(done->stack);
    alk_free(done);
    others--;
}

/* Is anything else running at the same time? (And no problem stopping the program.) */
int alk_os_taking_turns(void) { return others > 0 && !stopping; }

/* Wait this long, letting the other tasks run meanwhile. */
void alk_os_sleep(u32 milliseconds) {
    running->wake_at = now() + (u64)milliseconds * stamps_per_ms();
    next_turn();
}

/* A line was shown: if this task has had its turn, let the next one run. */
void alk_os_line_shown(void) {
    if (alk_os_taking_turns() && now() - turn_began >= TURN * stamps_per_ms()) next_turn();
}

/* A problem is stopping the program: no more turns. */
void alk_os_stop_taking_turns(void) { stopping = 1; }
