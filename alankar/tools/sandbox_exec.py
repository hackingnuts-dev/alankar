"""Linux's part of the sandbox (sandbox.py), run as its own process before the program, which it becomes:

    python -I sandbox_exec.py FOLDER landlock|limits MEMORY PROCESSES SECONDS -- PROGRAM [WORDS...]

It limits memory, processes, file size and processor time, stops the program ever gaining privileges, and (with
'landlock') shuts it in with Landlock: the system's folders read-only, its own FOLDER read-write, nothing else
(not the person's home), and on Landlock 4 and later no TCP connections. Then it runs the program in its place.
If anything can't be set up it exits with 125 and says why, having run nothing.
"""

import ctypes
import os
import resource
import sys

FAILED = 125

# Landlock (linux/landlock.h)
CREATE_RULESET, ADD_RULE, RESTRICT_SELF = 444, 445, 446
RULE_PATH_BENEATH = 1
EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
REMOVE_DIR, REMOVE_FILE, MAKE_CHAR, MAKE_DIR, MAKE_REG, MAKE_SOCK, MAKE_FIFO, MAKE_BLOCK, MAKE_SYM = (
    1 << 4, 1 << 5, 1 << 6, 1 << 7, 1 << 8, 1 << 9, 1 << 10, 1 << 11, 1 << 12)
REFER, TRUNCATE = 1 << 13, 1 << 14
NET_BIND_TCP, NET_CONNECT_TCP = 1 << 0, 1 << 1
READ_ONLY = EXECUTE | READ_FILE | READ_DIR
SYSTEM = ["/usr", "/lib", "/lib64", "/lib32", "/bin", "/sbin", "/etc", "/opt", "/proc", "/sys", "/run",
          "/tmp/.X11-unix", "/usr/share/fonts"]
DEVICES = ["/dev/null", "/dev/zero", "/dev/random", "/dev/urandom", "/dev/tty", "/dev/dri", "/dev/shm"]


class RulesetAttr(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64), ("handled_access_net", ctypes.c_uint64)]


class PathBeneath(ctypes.Structure):
    # (the kernel's struct is packed: 12 bytes. Python 3.14 wants the layout named when _pack_ is set, or it warns
    # on every sandboxed run; "ms" is the layout it used anyway, and the only one that allows _pack_)
    _layout_ = "ms"
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def fail(why: str) -> None:
    print(f"The sandbox couldn't be set up: {why}. Nothing was run.", file=sys.stderr, flush=True)
    os._exit(FAILED)


def landlock(folder: str) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    abi = libc.syscall(CREATE_RULESET, None, 0, 1)
    if abi < 1:
        fail("this Linux has no Landlock (Linux 5.13 or newer, with Landlock turned on)")
    fs = READ_ONLY | WRITE_FILE | REMOVE_DIR | REMOVE_FILE | MAKE_CHAR | MAKE_DIR | MAKE_REG | MAKE_SOCK | \
        MAKE_FIFO | MAKE_BLOCK | MAKE_SYM
    if abi >= 2:
        fs |= REFER
    if abi >= 3:
        fs |= TRUNCATE
    net = NET_BIND_TCP | NET_CONNECT_TCP if abi >= 4 else 0
    attr = RulesetAttr(fs, net)
    size = ctypes.sizeof(RulesetAttr) if abi >= 4 else 8
    ruleset = libc.syscall(CREATE_RULESET, ctypes.byref(attr), size, 0)
    if ruleset < 0:
        fail(f"landlock_create_ruleset said {os.strerror(ctypes.get_errno())}")

    def allow(path: str, access: int) -> None:
        try:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except OSError:
            return                                   # (not on this computer)
        if not os.path.isdir(path):
            access &= EXECUTE | WRITE_FILE | READ_FILE | (TRUNCATE if abi >= 3 else 0)
        rule = PathBeneath(access & fs, fd)
        done = libc.syscall(ADD_RULE, ruleset, RULE_PATH_BENEATH, ctypes.byref(rule), 0)
        os.close(fd)
        if done < 0:
            fail(f"landlock_add_rule for {path} said {os.strerror(ctypes.get_errno())}")

    for path in SYSTEM:
        allow(path, READ_ONLY)
    for path in DEVICES:
        allow(path, READ_ONLY | WRITE_FILE)
    allow(folder, fs)
    if libc.prctl(38, 1, 0, 0, 0) != 0:              # (PR_SET_NO_NEW_PRIVS)
        fail("prctl(PR_SET_NO_NEW_PRIVS) failed")
    if libc.syscall(RESTRICT_SELF, ruleset, 0) < 0:
        fail(f"landlock_restrict_self said {os.strerror(ctypes.get_errno())}")
    os.close(ruleset)


def main() -> None:
    folder, mode, memory, processes, seconds, dashes, program, *words = sys.argv[1:]
    if dashes != "--" or mode not in ("landlock", "limits"):
        fail("it was started the wrong way")
    try:
        resource.setrlimit(resource.RLIMIT_AS, (int(memory) * 2, int(memory) * 2))   # (address space, not use)
        resource.setrlimit(resource.RLIMIT_CPU, (int(seconds), int(seconds) + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 ** 3, 1024 ** 3))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        soft, hard = resource.getrlimit(resource.RLIMIT_NPROC)
        mine = len([p for p in os.listdir("/proc") if p.isdigit()]) + int(processes)   # (counted per user)
        resource.setrlimit(resource.RLIMIT_NPROC, (min(mine, hard) if hard >= 0 else mine, hard))
    except (ValueError, OSError) as problem:
        fail(f"the limits couldn't be set ({problem})")
    if mode == "landlock":
        landlock(folder)
    os.chdir(folder)
    try:
        os.execv(program, [program, *words])
    except OSError as problem:
        fail(f"the program couldn't start ({problem})")


main()
