"""Which OpenGL this Windows computer's graphics driver offers a program: game windows, the robot simulator in 3D
and the healthcare and design views need OpenGL 3.3. Windows' basic display driver (in a virtual machine without
3D acceleration, over Remote Desktop, or before the graphics card's driver is installed) offers only OpenGL 1.1,
"GDI Generic". Asked as GLFW (raylib) asks: through WGL, in a hidden window of this process.

Used by 'alankar doctor', and by the tests, to skip what a computer without it can't do.
(A game that can't open its window says the same in its own words: alankar/bridges/games/games_bridge.c.)
"""

from __future__ import annotations

import functools
import sys

NEEDED = (3, 3)


@functools.cache
def offered() -> tuple[str, str] | None:
    """(version, renderer), e.g. ("4.6.0 NVIDIA 591.44", "NVIDIA GeForce RTX 4070 Laptop GPU/PCIe/SSE2"), or None
    when it can't be asked (not Windows, or no OpenGL at all)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    user32, gdi32, opengl = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.opengl32
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                       wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    opengl.wglCreateContext.restype = ctypes.c_void_p
    opengl.wglCreateContext.argtypes = [wintypes.HDC]
    opengl.wglMakeCurrent.argtypes = [wintypes.HDC, ctypes.c_void_p]
    opengl.wglDeleteContext.argtypes = [ctypes.c_void_p]
    opengl.glGetString.restype = ctypes.c_char_p
    opengl.glGetString.argtypes = [ctypes.c_uint]
    gdi32.ChoosePixelFormat.argtypes = [wintypes.HDC, ctypes.c_void_p]
    gdi32.SetPixelFormat.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_void_p]

    class PIXELFORMATDESCRIPTOR(ctypes.Structure):
        _fields_ = [("nSize", wintypes.WORD), ("nVersion", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("iPixelType", ctypes.c_ubyte), ("cColorBits", ctypes.c_ubyte), ("rest", ctypes.c_ubyte * 16),
                    ("cDepthBits", ctypes.c_ubyte), ("more", ctypes.c_ubyte * 5), ("dwLayerMask", wintypes.DWORD),
                    ("dwVisibleMask", wintypes.DWORD), ("dwDamageMask", wintypes.DWORD)]

    window = user32.CreateWindowExW(0, "STATIC", "opengl check", 0, 0, 0, 16, 16, None, None, None, None)
    if not window:
        return None
    dc = None
    try:
        dc = user32.GetDC(window)
        pfd = PIXELFORMATDESCRIPTOR(nSize=ctypes.sizeof(PIXELFORMATDESCRIPTOR), nVersion=1,
                                    dwFlags=0x4 | 0x20 | 0x1, iPixelType=0, cColorBits=32, cDepthBits=24)
        format_number = gdi32.ChoosePixelFormat(dc, ctypes.byref(pfd))
        if not format_number or not gdi32.SetPixelFormat(dc, format_number, ctypes.byref(pfd)):
            return None
        context = opengl.wglCreateContext(dc)
        if not context:
            return None
        try:
            if not opengl.wglMakeCurrent(dc, context):
                return None
            version = (opengl.glGetString(0x1F02) or b"").decode("ascii", "replace").strip()   # (GL_VERSION)
            renderer = (opengl.glGetString(0x1F01) or b"").decode("ascii", "replace").strip()  # (GL_RENDERER)
            return (version, renderer) if version else None
        finally:
            opengl.wglMakeCurrent(None, None)
            opengl.wglDeleteContext(context)
    except OSError:
        return None
    finally:
        if dc:
            user32.ReleaseDC(window, dc)
        user32.DestroyWindow(window)


def number(version: str) -> tuple[int, int]:
    """(major, minor) of a GL_VERSION string ("4.6.0 NVIDIA 591.44" -> (4, 6)); (0, 0) if it has none."""
    try:
        major, minor = version.split()[0].split(".")[:2]
        return int(major), int(minor)
    except (IndexError, ValueError):
        return 0, 0


def has_33() -> bool:
    """Whether a program on this Windows computer can have OpenGL 3.3 (or later)."""
    found = offered()
    return found is not None and number(found[0]) >= NEEDED


def what_to_do() -> str:
    return ("install the driver for the graphics card from its maker (NVIDIA, AMD or Intel), or from Windows Update; "
            "Windows' basic display driver can't draw games. In a virtual machine, turn on its 3D acceleration; over "
            "Remote Desktop, run the program on the computer itself.")
