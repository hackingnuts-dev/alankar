"""The certificate check for Alankar's own HTTPS requests ('alankar upgrade', pillar downloads, Ask AI's Claude and
OpenRouter): the operating system's own check, through truststore (MIT; it comes with Alankar, as the MCP SDK's
HTTP library needs it).

Why: on Windows, Python's own check reads only the root certificates already on the computer, and a fresh Windows
has few of them; Windows itself fetches a missing root the first time it is needed. So on a new computer, before
any other program had fetched GitHub's root, 'alankar upgrade --check' failed with CERTIFICATE_VERIFY_FAILED
(the clean VM, 2026-12-11). truststore asks Windows to check the certificate, as a browser does, so Windows fetches
the root. On Linux it uses the system's certificates, as Python does. Certificates are always checked.
"""

from __future__ import annotations

import ssl


def https_context() -> ssl.SSLContext:
    """An SSL context that checks certificates the way the operating system does (Python's own check if truststore
    isn't there, as in a source checkout without it)."""
    try:
        import truststore
    except ImportError:
        return ssl.create_default_context()
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
