"""The internet, for programs built for Linux: Alankar's own HTTP and HTTPS client (https.c), on Mbed TLS (pinned in
alankar/toolchain/internet.toml; 'alankar install internet') and POSIX sockets. On Windows, programs use Windows'
own WinINet and WinHTTP, and nothing here is built.

    http_answer.c   reading an answer's head and chunked body: plain C, tested and fuzzed by itself
    https.c         connections, TLS (certificates always checked, TLS 1.2 or newer), redirects and limits
"""

from __future__ import annotations

from pathlib import Path

from ...errors import BuildError

HERE = Path(__file__).parent
CLIENT = HERE / "https.c"
ANSWER = HERE / "http_answer.c"
PARTS = (HERE / "http_answer.h", HERE / "net.h", HERE / "alankar_mbedtls.h", HERE.parent / "linux" / "outline_names.h")

# where Linux systems keep the certificates they trust (https.c looks in the same places, in the same order)
TRUST_STORES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem",
                "/etc/ssl/cert.pem")


class MbedTlsMissing(BuildError):
    pillar = "internet"   # (what 'alankar install' gets it with: offered when a program needs it)


def uses_internet(sentences) -> bool:
    """A program for Linux that reaches the internet: getting pages, asking the AI, opening live connections,
    sending to pages, the cloud, or the sample scan's first download."""
    from ...checker.bare_metal import _nodes
    from ...reader.tree import AskAI, CloudStep, CloudValue, GetPage, HealthValue, OpenLive
    for node in _nodes(sentences, "linux"):
        if isinstance(node, (GetPage, AskAI, OpenLive, CloudValue, CloudStep)):
            return True
        if isinstance(node, HealthValue) and getattr(node, "op", None) == "sample scan":
            return True
        if type(node).__name__ == "SpeechValue" and getattr(node, "op", None) == "translate by ai":
            return True  # (the speech pillar's 'translated into ... by the AI' asks the AI)
    return False


def mbedtls() -> Path:
    from ...platforms import on_linux
    from ...tools.install import (_build_mbedtls_for_linux, build_for_glibc_if_needed, mbedtls_download,
                                  mbedtls_folder, mbedtls_installed)
    if not build_for_glibc_if_needed(mbedtls_installed, mbedtls_download(), _build_mbedtls_for_linux):
        how = "'alankar install internet'" if on_linux() else "'alankar install internet-for-linux'"
        raise MbedTlsMissing(f"This program uses the internet, which a program built for Linux reaches through Mbed "
                             f"TLS, and it isn't built yet. Run {how} (it says how big the download is and asks "
                             f"first).")
    return mbedtls_folder()


def linux_inputs() -> list:
    """The client (and the answer's reader), built for Linux by Zig, and Mbed TLS."""
    from ...tools.install import mbedtls_flags
    from ..linux import compile_bridge
    folder = mbedtls()
    flags = [*mbedtls_flags(), f"-I{folder / 'include'}"]
    version = folder / "include" / "mbedtls" / "build_info.h"
    return [compile_bridge(CLIENT, flags=flags, parts=[*PARTS, version]),
            compile_bridge(ANSWER, parts=[HERE / "http_answer.h"]),
            folder / "lib" / "libmbedtls.a"]
