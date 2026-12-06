/* Built into raylib for Linux (alankar/bridges/games: raylib_linux_library), and only there.

   raylib for Linux has GLFW's X11 and Wayland backends both. Left to itself, GLFW would choose Wayland wherever
   there is a Wayland desktop; Alankar chooses X11 whenever there is an X server (DISPLAY: every Wayland desktop,
   WSLg's too, has XWayland), so windows look and behave the same everywhere (their place on the screen can be set,
   and the window's own title bar is drawn by the desktop), and Wayland only where there is no X server.
   ALANKAR_WAYLAND=1 chooses Wayland anyway. raylib's rcore.c is built with glfwInit renamed to this. */

#include <stdlib.h>

void glfwInitHint(int hint, int value);
int glfwInit(void);

#define GLFW_PLATFORM 0x00050003
#define GLFW_PLATFORM_WAYLAND 0x00060003
#define GLFW_PLATFORM_X11 0x00060004
#define GLFW_ANY_PLATFORM 0x00060000

/* Is there a desktop to open a window on (an X server or a Wayland one)? Drawing a picture needs one too: raylib
   draws with OpenGL, in a window (a hidden one, for a picture). */
int alankar_has_desktop(void) {
    const char *display = getenv("DISPLAY"), *wayland = getenv("WAYLAND_DISPLAY");
    return (display && display[0]) || (wayland && wayland[0]);
}

const char *alankar_no_desktop(void) {
    return "there is no desktop to show it on (neither DISPLAY nor WAYLAND_DISPLAY is set). Run the program on a "
           "Linux desktop (in WSL, WSLg gives Windows 11 one).";
}

int alankar_glfw_init(void) {
    const char *display = getenv("DISPLAY"), *wayland = getenv("WAYLAND_DISPLAY"), *chosen = getenv("ALANKAR_WAYLAND");
    int platform = GLFW_ANY_PLATFORM;
#if defined(ALANKAR_GLFW_WAYLAND)
    if (chosen && chosen[0] == '1' && wayland && wayland[0]) platform = GLFW_PLATFORM_WAYLAND;
    else
#endif
    if (display && display[0]) platform = GLFW_PLATFORM_X11;
    (void)wayland; (void)chosen;
    glfwInitHint(GLFW_PLATFORM, platform);
    return glfwInit();
}
