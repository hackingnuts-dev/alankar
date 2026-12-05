"""The runtime in a program for Linux (x86-64): the same helpers as on Windows, calling the same functions.

The few Windows functions they call are Alankar's own on Linux (alankar/bridges/linux/windows_api.c), so almost
everything a program does is made the same way for both. A Windows function that isn't there yet is a pillar that
is Windows only, for now (alankar/platforms.py): the program is refused while it is built, saying which, and what
Linux has for it. (platforms.refuse_for_linux finds those by their line first; this is in case one is missed.)
"""

from __future__ import annotations

from ..platforms import BY_KEY, WindowsOnlyForNow, windows_only_for_now

# Windows functions that windows_api.c doesn't have (yet), by the pillar that uses them.
NOT_ON_LINUX_YET = {name: "internet" for name in (
    "InternetOpenA", "InternetOpenUrlA", "InternetReadFile", "InternetCloseHandle", "InternetCrackUrlA",
    "InternetConnectA", "HttpOpenRequestA", "HttpSendRequestA", "HttpQueryInfoA")}

# C library functions that windows_api.c has its own of, on Linux: Zig's C library measures the whole text before
# strstr and strcspn look in it (see windows_api.c), so finding each line of a long text took as long as reading
# all of it. (Not strlen, though Zig's is slower than glibc's: LLVM knows what strlen does, and works out the
# length of fixed text itself, which made the text speed test 10% faster than calling windows_api.c's.)
RENAMED = {"strstr": "alk_strstr", "strcspn": "alk_strcspn"}

NotOnLinuxYet = WindowsOnlyForNow


def check_outside(name: str) -> None:
    if name in NOT_ON_LINUX_YET:
        raise windows_only_for_now(BY_KEY[NOT_ON_LINUX_YET[name]])


def with_its_line(mistake: WindowsOnlyForNow, program) -> WindowsOnlyForNow:
    """The same mistake, at the first line that uses that pillar (found while the program is made into
    instructions, where the line isn't known)."""
    from ..checker.bare_metal import _nodes
    from ..platforms import entry_for
    for node in _nodes(program.sentences, "linux"):
        if entry_for(node) is mistake.entry:
            return windows_only_for_now(mistake.entry, node.line)
    return mistake
