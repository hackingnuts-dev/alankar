"""The person's own AI keys, kept only in Windows Credential Manager: a generic credential named
"Alankar Studio/<provider>", for this Windows user, which Studio's AI settings saves (studio/windows/ask_ai.c, with
CredWriteW) and Alankar reads here when Send is pressed. A key is never written to a file, a setting, a log, the
output or git, and is never shown again in full (shown(): "sk-...abcd").

The key's bytes are UTF-8, the same as Studio writes them. On Linux there is no key store yet (the plan is
libsecret): AI with a key is off there, and local models still work.
"""

from __future__ import annotations

import ctypes
import os
import sys

PREFIX = "Alankar Studio/"
PREFIX_SETTING = "ALANKAR_CREDENTIAL_PREFIX"   # (tests: their own names, never the person's keys)
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2


def target(provider: str) -> str:
    return os.environ.get(PREFIX_SETTING, PREFIX) + provider


if sys.platform == "win32":
    from ctypes import wintypes

    class _Credential(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]

    _advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    _advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.POINTER(ctypes.POINTER(_Credential))]
    _advapi.CredReadW.restype = wintypes.BOOL
    _advapi.CredWriteW.argtypes = [ctypes.POINTER(_Credential), wintypes.DWORD]
    _advapi.CredWriteW.restype = wintypes.BOOL
    _advapi.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    _advapi.CredDeleteW.restype = wintypes.BOOL
    _advapi.CredFree.argtypes = [ctypes.c_void_p]
    _advapi.CredFree.restype = None


def available() -> bool:
    return sys.platform == "win32"


def read(provider: str) -> str | None:
    """The key saved for this provider, or None."""
    if not available():
        return None
    found = ctypes.POINTER(_Credential)()
    if not _advapi.CredReadW(target(provider), CRED_TYPE_GENERIC, 0, ctypes.byref(found)):
        return None
    try:
        blob = bytes(found.contents.CredentialBlob[: found.contents.CredentialBlobSize])
        return blob.decode("utf-8").strip() or None
    finally:
        _advapi.CredFree(found)


def save(provider: str, key: str) -> None:
    """(Studio saves keys itself; this is for tests, with their own PREFIX_SETTING.)"""
    if not available():
        raise OSError("There is no key store here: keys are kept in Windows Credential Manager.")
    blob = key.strip().encode("utf-8")
    buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    credential = _Credential(Type=CRED_TYPE_GENERIC, TargetName=target(provider), CredentialBlobSize=len(blob),
                             CredentialBlob=ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)),
                             Persist=CRED_PERSIST_LOCAL_MACHINE, UserName="Alankar Studio")
    if not _advapi.CredWriteW(ctypes.byref(credential), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def delete(provider: str) -> bool:
    return available() and bool(_advapi.CredDeleteW(target(provider), CRED_TYPE_GENERIC, 0))


def shown(key: str | None) -> str:
    """How a saved key is shown: its start and last four characters only."""
    if not key:
        return "no key saved"
    return f"{key[:3]}...{key[-4:]}" if len(key) > 12 else "a short key (saved)"
