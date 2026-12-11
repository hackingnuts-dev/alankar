"""Windows' part of the sandbox (sandbox.py): an AppContainer for the program, in a job object.

Only Windows' own functions, through ctypes: CreateAppContainerProfile makes the container once (it is kept, as
"Alankar.Sandbox"), the run's folder is opened to it, and the program is started suspended, put in a job object
that limits its memory and processes and ends them all when closed, then resumed. Only its three pipes are
handed to it.
"""

from __future__ import annotations

import ctypes
import msvcrt
import os
import subprocess
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
userenv = ctypes.WinDLL("userenv", use_last_error=True)

HANDLE = wintypes.HANDLE
PSID = ctypes.c_void_p

ALREADY_EXISTS = 0x800700B7 - (1 << 32)   # (HRESULT_FROM_WIN32(ERROR_ALREADY_EXISTS), as a signed HRESULT)
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_SUSPENDED = 0x00000004
CREATE_UNICODE_ENVIRONMENT = 0x00000400
CREATE_NO_WINDOW = 0x08000000
STARTF_USESTDHANDLES = 0x00000100
HANDLE_FLAG_INHERIT = 0x00000001
PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009
JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS = 9
WAIT_TIMEOUT = 0x102
INFINITE = 0xFFFFFFFF


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p),
                ("bInheritHandle", wintypes.BOOL)]


class SECURITY_CAPABILITIES(ctypes.Structure):
    _fields_ = [("AppContainerSid", PSID), ("Capabilities", ctypes.c_void_p), ("CapabilityCount", wintypes.DWORD),
                ("Reserved", wintypes.DWORD)]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
                ("hStdInput", HANDLE), ("hStdOutput", HANDLE), ("hStdError", HANDLE)]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", HANDLE), ("hThread", HANDLE), ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD)]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD)]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("ReadOperationCount", "WriteOperationCount",
                                                     "OtherOperationCount", "ReadTransferCount",
                                                     "WriteTransferCount", "OtherTransferCount")]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION), ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


userenv.CreateAppContainerProfile.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                              wintypes.DWORD, ctypes.POINTER(PSID)]
userenv.CreateAppContainerProfile.restype = ctypes.c_long
userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(PSID)]
userenv.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
advapi32.ConvertSidToStringSidW.argtypes = [PSID, ctypes.POINTER(wintypes.LPWSTR)]
kernel32.LocalFree.argtypes = [ctypes.c_void_p]
kernel32.CreatePipe.argtypes = [ctypes.POINTER(HANDLE), ctypes.POINTER(HANDLE), ctypes.POINTER(SECURITY_ATTRIBUTES),
                                wintypes.DWORD]
kernel32.SetHandleInformation.argtypes = [HANDLE, wintypes.DWORD, wintypes.DWORD]
kernel32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                                       ctypes.POINTER(ctypes.c_size_t)]
kernel32.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p,
                                               ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                    wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                    ctypes.POINTER(STARTUPINFOEXW), ctypes.POINTER(PROCESS_INFORMATION)]
kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
kernel32.CreateJobObjectW.restype = HANDLE
kernel32.SetInformationJobObject.argtypes = [HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
kernel32.AssignProcessToJobObject.argtypes = [HANDLE, HANDLE]
kernel32.TerminateJobObject.argtypes = [HANDLE, wintypes.UINT]
kernel32.ResumeThread.argtypes = [HANDLE]
kernel32.ResumeThread.restype = wintypes.DWORD
kernel32.WaitForSingleObject.argtypes = [HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.GetExitCodeProcess.argtypes = [HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.TerminateProcess.argtypes = [HANDLE, wintypes.UINT]
kernel32.CloseHandle.argtypes = [HANDLE]


def _check(ok, what: str) -> None:
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error(), f"{what} failed")


class Container:
    """The AppContainer's SID: as Windows needs it (sid) and as text (text, for icacls)."""

    def __init__(self, sid: PSID, text: str):
        self.sid, self.text = sid, text


def container_sid(name: str, display: str, description: str) -> Container:
    """Make the AppContainer once (kept between runs, as Windows keeps them), or find the one already made."""
    sid = PSID()
    result = userenv.CreateAppContainerProfile(name, display, description, None, 0, ctypes.byref(sid))
    if result == ALREADY_EXISTS:
        result = userenv.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid))
    if result != 0:
        raise OSError(f"CreateAppContainerProfile said 0x{result & 0xFFFFFFFF:08X}")
    text = wintypes.LPWSTR()
    _check(advapi32.ConvertSidToStringSidW(sid, ctypes.byref(text)), "ConvertSidToStringSidW")
    try:
        return Container(sid, text.value)
    finally:
        kernel32.LocalFree(text)


def grant_folder(folder: Path, container: Container) -> None:
    """Let the container read and write the run's folder, and everything in it (only that folder)."""
    icacls = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "icacls.exe"
    done = subprocess.run([str(icacls), str(folder), "/grant", f"*{container.text}:(OI)(CI)M", "/T", "/Q"],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise OSError(f"icacls couldn't open the folder to the sandbox: {(done.stdout + done.stderr).strip()}")


def _pipe(child_reads: bool):
    """A pipe whose child end can be handed to the program and whose parent end can't."""
    attributes = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), None, True)
    read, write = HANDLE(), HANDLE()
    _check(kernel32.CreatePipe(ctypes.byref(read), ctypes.byref(write), ctypes.byref(attributes), 0), "CreatePipe")
    child, parent = (read, write) if child_reads else (write, read)
    _check(kernel32.SetHandleInformation(parent, HANDLE_FLAG_INHERIT, 0), "SetHandleInformation")
    fd = msvcrt.open_osfhandle(parent.value, os.O_WRONLY if child_reads else os.O_RDONLY)
    return child, os.fdopen(fd, "wb" if child_reads else "rb", buffering=0)


def _environment_block(env: dict[str, str]):
    text = "".join(f"{k}={v}\0" for k, v in sorted(env.items(), key=lambda kv: kv[0].upper())) + "\0"
    return ctypes.create_unicode_buffer(text, len(text))


class Child:
    def __init__(self, process: HANDLE, job: HANDLE, stdin, stdout, stderr):
        self.process, self.job = process, job
        self.stdin, self.stdout, self.stderr = stdin, stdout, stderr

    def wait(self, seconds: float) -> tuple[int | None, bool]:
        """The exit code (None if it was stopped), and whether it ran out of time. Everything it started ends."""
        waited = kernel32.WaitForSingleObject(self.process, max(0, int(seconds * 1000)))
        timed_out = waited == WAIT_TIMEOUT
        code = None
        if not timed_out:
            exit_code = wintypes.DWORD()
            _check(kernel32.GetExitCodeProcess(self.process, ctypes.byref(exit_code)), "GetExitCodeProcess")
            code = ctypes.c_int32(exit_code.value).value
        kernel32.TerminateJobObject(self.job, 1)   # (anything it left running; its pipes close with it)
        kernel32.WaitForSingleObject(self.process, INFINITE)
        return code, timed_out

    def close(self) -> None:
        for handle in (self.process, self.job):
            kernel32.CloseHandle(handle)


def start(command: str, program: str, folder: str, env: dict[str, str], container: Container | None,
          memory: int, processes: int) -> Child:
    """Start the program suspended (in the container, if given), put it in a limiting job object, then let it
    run. Only its three pipes are handed to it."""
    in_child, stdin = _pipe(child_reads=True)
    out_child, stdout = _pipe(child_reads=False)
    err_child, stderr = _pipe(child_reads=False)
    handles = (HANDLE * 3)(in_child, out_child, err_child)

    size = ctypes.c_size_t()
    kernel32.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
    attributes = ctypes.create_string_buffer(size.value)
    _check(kernel32.InitializeProcThreadAttributeList(attributes, 2, 0, ctypes.byref(size)),
           "InitializeProcThreadAttributeList")
    capabilities = SECURITY_CAPABILITIES(container.sid if container else None, None, 0, 0)
    try:
        _check(kernel32.UpdateProcThreadAttribute(attributes, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, handles,
                                                  ctypes.sizeof(handles), None, None), "UpdateProcThreadAttribute")
        if container:
            _check(kernel32.UpdateProcThreadAttribute(attributes, 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
                                                      ctypes.byref(capabilities), ctypes.sizeof(capabilities),
                                                      None, None), "UpdateProcThreadAttribute")
        info = STARTUPINFOEXW()
        info.StartupInfo.cb = ctypes.sizeof(STARTUPINFOEXW)
        info.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        info.StartupInfo.hStdInput, info.StartupInfo.hStdOutput, info.StartupInfo.hStdError = handles
        info.lpAttributeList = ctypes.cast(attributes, ctypes.c_void_p)
        process = PROCESS_INFORMATION()
        line = ctypes.create_unicode_buffer(command)
        flags = EXTENDED_STARTUPINFO_PRESENT | CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT | CREATE_NO_WINDOW
        block = _environment_block(env) if env is not None else None
        _check(kernel32.CreateProcessW(program, line, None, None, True, flags, block, folder,
                                       ctypes.byref(info), ctypes.byref(process)), "CreateProcessW")
    finally:
        kernel32.DeleteProcThreadAttributeList(attributes)
        for handle in handles:
            kernel32.CloseHandle(handle)

    job = kernel32.CreateJobObjectW(None, None)
    try:
        _check(job, "CreateJobObjectW")
        limits = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        limits.BasicLimitInformation.LimitFlags = (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_JOB_MEMORY
                                                   | JOB_OBJECT_LIMIT_ACTIVE_PROCESS
                                                   | JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION)
        limits.BasicLimitInformation.ActiveProcessLimit = processes
        limits.JobMemoryLimit = memory
        _check(kernel32.SetInformationJobObject(job, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
                                                ctypes.byref(limits), ctypes.sizeof(limits)),
               "SetInformationJobObject")
        _check(kernel32.AssignProcessToJobObject(job, process.hProcess), "AssignProcessToJobObject")
    except OSError:
        kernel32.TerminateProcess(process.hProcess, 1)
        for handle in (process.hProcess, process.hThread, job):
            if handle:
                kernel32.CloseHandle(handle)
        raise
    kernel32.ResumeThread(process.hThread)
    kernel32.CloseHandle(process.hThread)
    return Child(process.hProcess, job, stdin, stdout, stderr)
