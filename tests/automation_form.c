/* A small window for the automation pillar's tests (tests/test_automation.py builds it): "Alankar test form", with
   boxes labelled Name, City, Password (a password box) and Notes (several lines), a read-only box Total holding 42.50,
   a tick box "Gift wrap", and buttons Send (writes what is in the boxes to sent.txt, then the window says "Sent")
   and Clear. Nothing here touches anything but sent.txt, in the folder it runs in. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>

enum { NAME = 101, CITY, PASSWORD, NOTES, TOTAL, GIFT, SEND, CLEAR, STATUS };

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
    ShowWindow(w, show);
    MSG m;
    while (GetMessageW(&m, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(w, &m)) {
            TranslateMessage(&m);
            DispatchMessageW(&m);
        }
    }
    return 0;
}
