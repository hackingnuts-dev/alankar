"""The runtime in a program for Linux (x86-64): the same helpers as on Windows, calling the same functions.

The few Windows functions they call are Alankar's own on Linux (alankar/bridges/linux/windows_api.c), so almost
everything a program does is made the same way for both. What isn't there yet is a mistake, made while building,
that says what the program uses it for, and what Linux has for it.
"""

from __future__ import annotations

from ..errors import AlankarError

# Windows functions that windows_api.c doesn't have (yet): what a program uses them for, and Linux's own way.
NOT_ON_LINUX_YET = {
    name: ("the internet (getting web pages, asking the AI)", "libcurl, with the system's certificates")
    for name in ("InternetOpenA", "InternetOpenUrlA", "InternetReadFile", "InternetCloseHandle", "InternetCrackUrlA",
                 "InternetConnectA", "HttpOpenRequestA", "HttpSendRequestA", "HttpQueryInfoA")
}


class NotOnLinuxYet(AlankarError):
    """A program uses something Alankar can't do on Linux yet."""


def check_outside(name: str) -> None:
    if name in NOT_ON_LINUX_YET:
        what, instead = NOT_ON_LINUX_YET[name]
        raise NotOnLinuxYet(f"This program uses {what}, which Alankar can't do in a program built for Linux yet.",
                            why=f"On Windows it goes through Windows' own functions; on Linux it will go through "
                                f"{instead}.",
                            fix="Build it for Windows, or put those steps inside 'if building for windows:', so "
                                "they are left out of the Linux build.")


INTERNET = ("GetPage", "AskAI", "AiValue", "AiStep")  # the sentences and values that reach the internet


def with_its_line(mistake: NotOnLinuxYet, program) -> AlankarError:
    """The same mistake, at the first line that needs what isn't there (it is found while the program is made
    into instructions, where the line isn't known)."""
    from ..checker.bare_metal import _nodes
    for node in _nodes(program.sentences, "linux"):
        if type(node).__name__ in INTERNET:
            return NotOnLinuxYet(mistake.what, at=node.line, why=mistake.why, fix=mistake.fix)
    return mistake
