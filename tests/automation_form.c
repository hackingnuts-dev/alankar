/* A small window for the automation pillar's tests (tests/test_automation.py builds it): "Alankar test form", with
   boxes labelled Name, City, Password (a password box) and Notes (several lines), a read-only box Total holding 42.50,
   a tick box "Gift wrap", and buttons Send (writes what is in the boxes to sent.txt, then the window says "Sent")
   and Clear. Nothing here touches anything but sent.txt, in the folder it runs in.

   While it is the window in front, it takes only the keys Alankar's automation sends (each carries AU_KEYS_TAG in
   its dwExtraInfo) and no mouse buttons over it: a key typed on the keyboard, or sent by another program, while the
   tests run would otherwise land in whichever box has the focus and change what the test reads back. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>

enum { NAME = 101, CITY, PASSWORD, NOTES, TOTAL, GIFT, SEND, CLEAR, STATUS };

#define AU_KEYS_TAG ((ULONG_PTR)0x414C4B21)  /* (as in alankar/bridges/automation/automation.h) */

static HWND form;

static int in_front(void) {
    HWND front = GetForegroundWindow();
    return form && front && (front == form || GetAncestor(front, GA_ROOTOWNER) == form);
}

static LRESULT CALLBACK only_alankars_keys(int code, WPARAM wp, LPARAM lp) {
    if (code == HC_ACTION && in_front() && ((KBDLLHOOKSTRUCT *)lp)->dwExtraInfo != AU_KEYS_TAG) return 1;
    return CallNextHookEx(NULL, code, wp, lp);
}

static LRESULT CALLBACK no_clicks_on_it(int code, WPARAM wp, LPARAM lp) {
    if (code == HC_ACTION && wp != WM_MOUSEMOVE && form) {
        HWND under = WindowFromPoint(((MSLLHOOKSTRUCT *)lp)->pt);
        if (under && GetAncestor(under, GA_ROOT) == form) return 1;  /* (the tests click through UI Automation) */
    }
    return CallNextHookEx(NULL, code, wp, lp);
}

static HWND make(HWND parent, const wchar_t *kind, const wchar_t *text, DWORD style, int x, int y, int w, int h, int id) {
    return CreateWindowExW(0, kind, text, WS_CHILD | WS_VISIBLE | style, x, y, w, h, parent, (HMENU)(INT_PTR)id,
                           GetModuleHandleW(NULL), NULL);
}

static void label_and_box(HWND w, const wchar_t *label, int id, DWORD style, int y, int h) {
    make(w, L"STATIC", label, 0, 10, y + 3, 80, 20, 0);
    make(w, L"EDIT", L"", WS_BORDER | WS_TABSTOP | ES_AUTOHSCROLL | style, 100, y, 260, h, id);
}

static LRESULT CALLBACK proc(HWND w, UINT message, WPARAM wp, LPARAM lp) {
    switch (message) {
        case WM_CREATE:
            label_and_box(w, L"Name:", NAME, 0, 10, 24);
            label_and_box(w, L"City:", CITY, 0, 40, 24);
            label_and_box(w, L"Password:", PASSWORD, ES_PASSWORD, 70, 24);
            label_and_box(w, L"Notes:", NOTES, ES_MULTILINE | ES_WANTRETURN | ES_AUTOVSCROLL, 100, 60);
            label_and_box(w, L"Total:", TOTAL, ES_READONLY, 170, 24);
            SetDlgItemTextW(w, TOTAL, L"42.50");
            make(w, L"BUTTON", L"Gift wrap", BS_AUTOCHECKBOX | WS_TABSTOP, 100, 200, 120, 24, GIFT);
            make(w, L"BUTTON", L"&Send", BS_PUSHBUTTON | WS_TABSTOP, 100, 230, 80, 28, SEND);
            make(w, L"BUTTON", L"Clear", BS_PUSHBUTTON | WS_TABSTOP, 190, 230, 80, 28, CLEAR);
            make(w, L"STATIC", L"Not sent", 0, 100, 265, 200, 20, STATUS);
            return 0;
        case WM_COMMAND:
            if (LOWORD(wp) == SEND) {
                wchar_t name[256], city[256], notes[1024];
                GetDlgItemTextW(w, NAME, name, 256);
                GetDlgItemTextW(w, CITY, city, 256);
                GetDlgItemTextW(w, NOTES, notes, 1024);
                int gift = IsDlgButtonChecked(w, GIFT) == BST_CHECKED;
                FILE *f = _wfopen(L"sent.txt", L"w, ccs=UTF-8");
                if (f) {
                    fwprintf(f, L"%ls|%ls|%ls|%d", name, city, notes, gift);
                    fclose(f);
                }
                SetDlgItemTextW(w, STATUS, L"Sent");
            } else if (LOWORD(wp) == CLEAR) {
                SetDlgItemTextW(w, NAME, L"");
                SetDlgItemTextW(w, CITY, L"");
            }
            return 0;
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcW(w, message, wp, lp);
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show) {
    (void)previous, (void)command;
    WNDCLASSW c = {0};
    c.lpfnWndProc = proc;
    c.hInstance = instance;
    c.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    c.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    c.lpszClassName = L"AlankarTestForm";
    RegisterClassW(&c);
    HWND w = CreateWindowExW(0, L"AlankarTestForm", L"Alankar test form", WS_OVERLAPPEDWINDOW, CW_USEDEFAULT,
                             CW_USEDEFAULT, 400, 340, NULL, NULL, instance, NULL);
    form = w;
    HHOOK keys = SetWindowsHookExW(WH_KEYBOARD_LL, only_alankars_keys, instance, 0);
    HHOOK mouse = SetWindowsHookExW(WH_MOUSE_LL, no_clicks_on_it, instance, 0);
    ShowWindow(w, show);
    MSG m;
    while (GetMessageW(&m, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(w, &m)) {
            TranslateMessage(&m);
            DispatchMessageW(&m);
        }
    }
    if (keys) UnhookWindowsHookEx(keys);
    if (mouse) UnhookWindowsHookEx(mouse);
    return 0;
}
