/* alankar-scheduled.exe: what Windows Task Scheduler starts when a schedule that lasts after a restart is due.

       alankar-scheduled.exe "C:\...\daily_reminder.exe" --alankar-scheduled 1

   It has no window (it is built as a Windows program, not a console one), and it starts the Alankar program with no
   window either (CREATE_NO_WINDOW), so nothing flashes up on the screen; then it waits for the program to end and
   gives back what it ended with, so Task Scheduler shows how the last run went. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>

#include <wchar.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR line, int show) {
    (void)instance, (void)previous, (void)line, (void)show;
    int n = 0;
    wchar_t **words = CommandLineToArgvW(GetCommandLineW(), &n);
    if (!words || n < 2) return 2;
    /* the program's command line: itself, in quotes, then the rest as given */
    size_t room = 64;
    for (int i = 1; i < n; i++) room += wcslen(words[i]) + 3;
    wchar_t *command = (wchar_t *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, room * sizeof(wchar_t));
    wcscat(command, L"\"");
    wcscat(command, words[1]);
    wcscat(command, L"\"");
    for (int i = 2; i < n; i++) {
        wcscat(command, L" ");
        wcscat(command, words[i]);
    }
    STARTUPINFOW start = {0};
    PROCESS_INFORMATION started = {0};
    start.cb = sizeof start;
    if (!CreateProcessW(words[1], command, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &start, &started))
        return 3;
    WaitForSingleObject(started.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(started.hProcess, &code);
    CloseHandle(started.hThread);
    CloseHandle(started.hProcess);
    return (int)code;
}
