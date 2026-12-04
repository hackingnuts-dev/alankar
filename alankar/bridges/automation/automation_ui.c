/* The automation pillar: using other programs, through Windows' own UI Automation (the way screen readers see and
   use them).

   open the program "notepad" and call it editor      starts it, and waits for its window
   form is the window titled "Order form"            a window already open (its title has these words)
   type "Hello" into editor                           into its main text (or: into the box "Name" of form)
   fill in form with details                          details: a table of box names to text
   click "Save" in editor                             asks first
   press "ctrl+s" in editor                           asks first (except keys that only move about: tab, arrows...)
   the text showing in editor, the text in the box "Total" of form, the controls in form
   close the program window editor

Rules that nothing in a program can get round:
  - never on websites: a browser's windows, web pages shown inside other programs, and links are refused;
  - never passwords: nothing is typed into a box for a password (Windows marks them, or its name says so);
  - every click, and every key that could change or send something, is shown and asked about first ("all" agrees to
    the rest of that run's clicks and keys);
  - typing and keys go only to the window asked for: if it can't be brought to the front, nothing is sent. */

#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <ole2.h>
#include <shellapi.h>
#include <uiautomation.h>

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <wctype.h>

#include "automation.h"

enum { TITLE, PROGRAM, ID, WINDOW_FIELDS };

static IUIAutomation *uia;
static int clicks_agreed;  /* "all": no more questions this run */

static int ready(char **problem, Alloc alloc) {
    if (uia) return 0;
    HRESULT hr = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    if (FAILED(hr) && hr != RPC_E_CHANGED_MODE)
        return au_fail(problem, alloc, "Windows' UI Automation couldn't be started (0x%08lX).", (unsigned long)hr);
    hr = CoCreateInstance(&CLSID_CUIAutomation, NULL, CLSCTX_INPROC_SERVER, &IID_IUIAutomation, (void **)&uia);
    if (FAILED(hr))
        return au_fail(problem, alloc, "Windows' UI Automation couldn't be started (0x%08lX).", (unsigned long)hr);
    return 0;
}

/* --- words ------------------------------------------------------------------------------------------------------ */

/* A control's name as compared: lower case, no '&' (a menu's shortcut letter), no ':' or spaces at the end. */
static void tidied(const wchar_t *name, wchar_t *out, size_t room, int lower) {
    size_t n = 0;
    for (; name && *name && n + 1 < room; name++)
        if (*name != L'&') out[n++] = lower ? (wchar_t)towlower(*name) : *name;
    while (n && (out[n - 1] == L':' || iswspace(out[n - 1]) || out[n - 1] == L'.')) n--;
    out[n] = 0;
    wchar_t *start = out;
    while (iswspace(*start)) start++;
    if (start != out) memmove(out, start, (wcslen(start) + 1) * sizeof(wchar_t));
}

static void plain(const wchar_t *name, wchar_t *out, size_t room) { tidied(name, out, room, 1); }

static int secret_name(const wchar_t *name) {
    static const wchar_t *const words[] = {L"password", L"passcode", L"passphrase", L"pin", L"secret", L"otp",
                                           L"security code", L"cvv", L"cvc", L"one-time code", NULL};
    wchar_t p[256];
    plain(name, p, 256);
    for (int i = 0; words[i]; i++) {
        size_t n = wcslen(words[i]);
        for (wchar_t *at = wcsstr(p, words[i]); at; at = wcsstr(at + 1, words[i])) {
            int before = at == p || !iswalpha(at[-1]), after = !iswalpha(at[n]);
            if (before && after) return 1;
        }
    }
    return 0;
}

static char *bstr_utf8(BSTR b) { return au_utf8(b ? b : L"", -1); }

/* --- windows ------------------------------------------------------------------------------------------------------ */

static void program_of(HWND window, wchar_t *out, DWORD room) {
    DWORD pid = 0;
    out[0] = 0;
    GetWindowThreadProcessId(window, &pid);
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!process) return;
    wchar_t path[MAX_PATH];
    DWORD n = MAX_PATH;
    if (QueryFullProcessImageNameW(process, 0, path, &n)) {
        const wchar_t *slash = wcsrchr(path, L'\\');
        wcsncpy(out, slash ? slash + 1 : path, room - 1);
        out[room - 1] = 0;
    }
    CloseHandle(process);
}

static int a_browser(const wchar_t *program) {
    static const wchar_t *const browsers[] = {L"chrome.exe", L"msedge.exe", L"firefox.exe", L"brave.exe", L"opera.exe",
                                              L"iexplore.exe", L"vivaldi.exe", L"arc.exe", L"waterfox.exe",
                                              L"librewolf.exe", L"tor.exe", L"chromium.exe", L"msedgewebview2.exe",
                                              L"safari.exe", L"yandex.exe", L"whale.exe", NULL};
    for (int i = 0; browsers[i]; i++)
        if (!_wcsicmp(program, browsers[i])) return 1;
    return 0;
}

static int64_t *window_record(HWND window, Alloc alloc) {
    wchar_t title[512], program[MAX_PATH];
    GetWindowTextW(window, title, 512);
    program_of(window, program, MAX_PATH);
    int64_t *r = (int64_t *)alloc(WINDOW_FIELDS * 8);
    char *t = au_utf8(title, -1), *p = au_utf8(program, -1);
    r[TITLE] = (int64_t)(intptr_t)au_text(t, alloc);
    r[PROGRAM] = (int64_t)(intptr_t)au_text(p, alloc);
    r[ID] = (int64_t)(intptr_t)window;
    free(t), free(p);
    return r;
}

static int refuse_websites(HWND window, const char *what, char **problem, Alloc alloc) {
    wchar_t program[MAX_PATH];
    program_of(window, program, MAX_PATH);
    if (a_browser(program)) {
        char *p = au_utf8(program, -1);
        au_fail(problem, alloc, "%s is a web browser (%s). Alankar's automation never acts on websites: a program "
                "that needs a website's data should ask for it with 'get the page'.", what, p);
        free(p);
        return 1;
    }
    return 0;
}

static HWND window_of(const int64_t *record, char **problem, Alloc alloc) {
    HWND window = (HWND)(intptr_t)record[ID];
    if (!IsWindow(window)) {
        au_fail(problem, alloc, "The window \"%s\" has closed.", au_text_of(record[TITLE]));
        return NULL;
    }
    if (refuse_websites(window, "That window", problem, alloc)) return NULL;
    return window;
}

typedef struct {
    const wchar_t *words;   /* title has these (lower case) */
    DWORD pid;
    const wchar_t *program; /* or: belongs to this program (e.g. notepad.exe) */
    HWND *before;           /* windows that were there already (not these) */
    int before_count;
    HWND found;
} Search;

static int usable(HWND w) {
    if (!IsWindowVisible(w) || GetWindow(w, GW_OWNER)) return 0;
    wchar_t title[8];
    return GetWindowTextW(w, title, 8) > 0;
}

static BOOL CALLBACK each_window(HWND w, LPARAM data) {
    Search *s = (Search *)data;
    if (!usable(w)) return TRUE;
    for (int i = 0; i < s->before_count; i++)
        if (s->before[i] == w) return TRUE;
    if (s->words) {
        wchar_t title[512], low[512];
        GetWindowTextW(w, title, 512);
        plain(title, low, 512);
        if (!wcsstr(low, s->words)) return TRUE;
        s->found = w;
        return FALSE;
    }
    DWORD pid = 0;
    GetWindowThreadProcessId(w, &pid);
    wchar_t program[MAX_PATH];
    program_of(w, program, MAX_PATH);
    if (pid == s->pid || (s->program && !_wcsicmp(program, s->program))) {
        s->found = w;
        return FALSE;
    }
    return TRUE;
}

static BOOL CALLBACK collect(HWND w, LPARAM data) {
    Search *s = (Search *)data;
    if (usable(w) && s->before_count < 4096) s->before[s->before_count++] = w;
    return TRUE;
}

/* the window titled "Order form": the first (front-most) open window whose title has these words; waits up to 5
   seconds for one to appear */
__declspec(dllexport) int alk_au_window(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *words = au_text_of(values[0]);
    wchar_t *wide = au_wide(words), low[512];
    plain(wide, low, 512);
    free(wide);
    if (!*low) return au_fail(problem, alloc, "Say which window, by words in its title.");
    Search s = {0};
    s.words = low;
    for (int tries = 0; tries < 50 && !s.found; tries++) {
        EnumWindows(each_window, (LPARAM)&s);
        if (!s.found) Sleep(100);
    }
    if (!s.found) return au_fail(problem, alloc, "No open window has \"%s\" in its title.", words);
    if (refuse_websites(s.found, "That window", problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)window_record(s.found, alloc);
    return 0;
}

/* open the program "notepad" and call it editor: starts it and waits (up to 15 seconds) for its window */
__declspec(dllexport) int alk_au_open(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *program = au_text_of(values[0]);
    wchar_t *wide = au_wide(program);
    wchar_t name[MAX_PATH];
    const wchar_t *slash = wcsrchr(wide, L'\\');
    wcsncpy(name, slash ? slash + 1 : wide, MAX_PATH - 5);
    name[MAX_PATH - 5] = 0;
    if (!wcschr(name, L'.')) wcscat(name, L".exe");
    if (a_browser(name)) {
        free(wide);
        return au_fail(problem, alloc, "\"%s\" is a web browser. Alankar's automation never acts on websites.",
                       program);
    }
    Search s = {0};
    s.before = (HWND *)malloc(4096 * sizeof(HWND));
    EnumWindows(collect, (LPARAM)&s);
    SHELLEXECUTEINFOW run = {sizeof run};
    run.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_FLAG_NO_UI;
    run.lpFile = wide;
    run.nShow = SW_SHOWNORMAL;
    if (!ShellExecuteExW(&run)) {
        free(wide), free(s.before);
        return au_fail(problem, alloc, "\"%s\" couldn't be started: Windows has no program by that name (give its "
                       "full path, or the name it is started by, like \"notepad\" or \"mspaint\").", program);
    }
    s.pid = run.hProcess ? GetProcessId(run.hProcess) : 0;
    s.program = name;
    if (run.hProcess) WaitForInputIdle(run.hProcess, 5000);
    for (int tries = 0; tries < 150 && !s.found; tries++) {
        EnumWindows(each_window, (LPARAM)&s);
        if (!s.found) Sleep(100);
    }
    if (run.hProcess) CloseHandle(run.hProcess);
    free(wide), free(s.before);
    if (!s.found) return au_fail(problem, alloc, "\"%s\" started, but no window of its own appeared.", program);
    if (refuse_websites(s.found, "Its window", problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)window_record(s.found, alloc);
    return 0;
}

/* close the program window editor (as its close button does: it may ask to save) */
__declspec(dllexport) int alk_au_close(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    PostMessageW(window, WM_CLOSE, 0, 0);
    for (int i = 0; i < 30 && IsWindow(window); i++) Sleep(100);
    return 0;
}

/* --- the controls in a window ---------------------------------------------------------------------------------- */

enum { BOXES = 1, CLICKABLE = 2, READABLE = 4 };

static int kind_fits(CONTROLTYPEID type, int wanted) {
    if ((wanted & BOXES) && (type == UIA_EditControlTypeId || type == UIA_DocumentControlTypeId ||
                             type == UIA_ComboBoxControlTypeId))
        return 1;
    if ((wanted & CLICKABLE) && (type == UIA_ButtonControlTypeId || type == UIA_MenuItemControlTypeId ||
                                 type == UIA_CheckBoxControlTypeId || type == UIA_RadioButtonControlTypeId ||
                                 type == UIA_ListItemControlTypeId || type == UIA_TabItemControlTypeId ||
                                 type == UIA_SplitButtonControlTypeId || type == UIA_TreeItemControlTypeId ||
                                 type == UIA_HyperlinkControlTypeId))
        return 1;
    if ((wanted & READABLE) && type == UIA_TextControlTypeId) return 1;
    return 0;
}

static const char *kind_words(CONTROLTYPEID type) {
    /* (UI Automation's control types are constants, not macros, so this is a table rather than a switch) */
    const struct { CONTROLTYPEID type; const char *words; } kinds[] = {
        {UIA_ButtonControlTypeId, "button"}, {UIA_SplitButtonControlTypeId, "button"},
        {UIA_MenuItemControlTypeId, "menu item"}, {UIA_CheckBoxControlTypeId, "tick box"},
        {UIA_RadioButtonControlTypeId, "choice"}, {UIA_ListItemControlTypeId, "list item"},
        {UIA_TabItemControlTypeId, "tab"}, {UIA_TreeItemControlTypeId, "tree item"},
        {UIA_HyperlinkControlTypeId, "link"}, {UIA_EditControlTypeId, "box"},
        {UIA_DocumentControlTypeId, "document"}, {UIA_ComboBoxControlTypeId, "drop-down box"},
        {UIA_TextControlTypeId, "text"}};
    for (size_t i = 0; i < sizeof kinds / sizeof kinds[0]; i++)
        if (kinds[i].type == type) return kinds[i].words;
    return NULL;
}

static int web_content(IUIAutomationElement *e) {
    BSTR framework = NULL;
    int web = 0;
    if (SUCCEEDED(IUIAutomationElement_get_CurrentFrameworkId(e, &framework)) && framework)
        web = !_wcsicmp(framework, L"Chrome") || !_wcsicmp(framework, L"Gecko") || !_wcsicmp(framework, L"WebView");
    SysFreeString(framework);
    return web;
}

/* The first control of these kinds named this (name NULL: the first of these kinds, documents before boxes), in
   the window; waits up to 5 seconds for it to appear. AddRef'd: release it. */
static IUIAutomationElement *find_control(HWND window, const char *name, int wanted, CONTROLTYPEID *type_found,
                                          int patience) {
    wchar_t want[256] = L"";
    if (name) {
        wchar_t *w = au_wide(name);
        plain(w, want, 256);
        free(w);
    }
    for (int tries = 0; tries < patience; tries++) {
        IUIAutomationElement *root = NULL, *best = NULL;
        IUIAutomationCondition *all = NULL;
        IUIAutomationElementArray *found = NULL;
        CONTROLTYPEID best_type = 0;
        if (FAILED(IUIAutomation_ElementFromHandle(uia, window, &root)) || !root) return NULL;
        IUIAutomation_CreateTrueCondition(uia, &all);
        if (SUCCEEDED(IUIAutomationElement_FindAll(root, TreeScope_Descendants, all, &found)) && found) {
            int n = 0;
            IUIAutomationElementArray_get_Length(found, &n);
            for (int i = 0; i < n && !best; i++) {
                IUIAutomationElement *e = NULL;
                IUIAutomationElementArray_GetElement(found, i, &e);
                if (!e) continue;
                CONTROLTYPEID type = 0;
                IUIAutomationElement_get_CurrentControlType(e, &type);
                int fits = kind_fits(type, wanted);
                if (fits && name) {
                    BSTR got = NULL;
                    wchar_t have[256];
                    IUIAutomationElement_get_CurrentName(e, &got);
                    plain(got, have, 256);
                    SysFreeString(got);
                    fits = !wcscmp(have, want);
                } else if (fits && !name) {  /* (the main text: a document, or else the first box) */
                    fits = type == UIA_DocumentControlTypeId || type == UIA_EditControlTypeId;
                }
                if (fits) best = e, best_type = type;
                else IUIAutomationElement_Release(e);
            }
            if (!best && !name) {  /* (no document: any box) */
                for (int i = 0; i < n && !best; i++) {
                    IUIAutomationElement *e = NULL;
                    IUIAutomationElementArray_GetElement(found, i, &e);
                    CONTROLTYPEID type = 0;
                    if (e) IUIAutomationElement_get_CurrentControlType(e, &type);
                    if (e && kind_fits(type, BOXES)) best = e, best_type = type;
                    else if (e) IUIAutomationElement_Release(e);
                }
            }
            IUIAutomationElementArray_Release(found);
        }
        IUIAutomationCondition_Release(all);
        IUIAutomationElement_Release(root);
        if (best) {
            if (type_found) *type_found = best_type;
            return best;
        }
        Sleep(100);
    }
    return NULL;
}

static int not_found(HWND window, const char *name, const char *what, char **problem, Alloc alloc) {
    wchar_t title[256];
    GetWindowTextW(window, title, 256);
    char *t = au_utf8(title, -1);
    if (name) au_fail(problem, alloc, "\"%s\" has no %s called \"%s\" (\"the controls in\" the window lists what it "
                      "has).", t, what, name);
    else au_fail(problem, alloc, "\"%s\" has no box to type into.", t);
    free(t);
    return 1;
}

/* Typing and keys go to this window only: it is brought to the front, and if it isn't then, nothing is sent. */
static int to_front(HWND window, char **problem, Alloc alloc) {
    if (IsIconic(window)) ShowWindow(window, SW_RESTORE);
    for (int tries = 0; tries < 20; tries++) {
        SetForegroundWindow(window);
        HWND front = GetForegroundWindow();
        if (front == window || GetAncestor(front, GA_ROOTOWNER) == window) return 0;
        if (tries == 5) {  /* (Windows lets a program bring a window forward after a key press of its own) */
            INPUT nothing[2] = {{INPUT_KEYBOARD}, {INPUT_KEYBOARD}};
            nothing[0].ki.wVk = nothing[1].ki.wVk = VK_MENU;
            nothing[1].ki.dwFlags = KEYEVENTF_KEYUP;
            nothing[0].ki.dwExtraInfo = nothing[1].ki.dwExtraInfo = AU_KEYS_TAG;
            SendInput(2, nothing, sizeof(INPUT));
        }
        Sleep(50);
    }
    wchar_t title[256];
    GetWindowTextW(window, title, 256);
    char *t = au_utf8(title, -1);
    au_fail(problem, alloc, "\"%s\" couldn't be brought to the front, so nothing was typed (keys only go to the "
            "window asked for).", t);
    free(t);
    return 1;
}

/* The box is checked before anything is typed: never a password box, never web content. */
static int refuse_box(IUIAutomationElement *box, const char *name, char **problem, Alloc alloc) {
    BOOL password = FALSE;
    BSTR got = NULL;
    IUIAutomationElement_get_CurrentIsPassword(box, &password);
    IUIAutomationElement_get_CurrentName(box, &got);
    int secret = password || secret_name(got);
    char *said = bstr_utf8(got);
    SysFreeString(got);
    int refused = 0;
    if (secret)
        refused = au_fail(problem, alloc, "\"%s\" is for a password or other secret. Alankar's automation never types "
                          "passwords: the person types those themselves.", name ? name : said);
    else if (web_content(box))
        refused = au_fail(problem, alloc, "\"%s\" is part of a web page. Alankar's automation never acts on "
                          "websites.", name ? name : said);
    free(said);
    return refused;
}

static void send_text(const wchar_t *text, int lines_allowed) {
    for (const wchar_t *c = text; *c; c++) {
        INPUT key[2] = {{INPUT_KEYBOARD}, {INPUT_KEYBOARD}};
        if (*c == L'\r') continue;
        if (*c == L'\n' && lines_allowed) {
            key[0].ki.wVk = key[1].ki.wVk = VK_RETURN;
        } else {
            key[0].ki.wScan = key[1].ki.wScan = *c;
            key[0].ki.dwFlags = KEYEVENTF_UNICODE;
            key[1].ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP;
        }
        key[1].ki.dwFlags |= KEYEVENTF_KEYUP;
        key[0].ki.dwExtraInfo = key[1].ki.dwExtraInfo = AU_KEYS_TAG;
        SendInput(2, key, sizeof(INPUT));
    }
    Sleep(30);
}

/* Keys go to whatever has the focus when they are taken in, and focus moves in the other program's own time: so
   nothing is typed until the box itself has it (asked again every tenth of a second, for up to 3 seconds). */
static int focus_on(IUIAutomationElement *box, const char *name, char **problem, Alloc alloc) {
    for (int tries = 0; tries < 60; tries++) {
        BOOL has = FALSE;
        if (tries % 2 == 0) IUIAutomationElement_SetFocus(box);
        Sleep(tries ? 50 : 10);
        if (SUCCEEDED(IUIAutomationElement_get_CurrentHasKeyboardFocus(box, &has)) && has) return 0;
    }
    return au_fail(problem, alloc, "%s%s%s couldn't be given the keyboard, so nothing was typed (keys only go to the "
                   "box asked for).", name ? "\"" : "", name ? name : "The window's main box", name ? "\"" : "");
}

/* What was typed has been taken in: the box's text stays the same for a tenth of a second (up to 3 seconds). */
static void settled(IUIAutomationElement *box) {
    BSTR before = NULL;
    for (int tries = 0; tries < 60; tries++) {
        Sleep(50);
        VARIANT v;
        VariantInit(&v);
        BSTR now = NULL;
        if (SUCCEEDED(IUIAutomationElement_GetCurrentPropertyValue(box, UIA_ValueValuePropertyId, &v)) &&
            v.vt == VT_BSTR) {
            now = v.bstrVal;
            v.vt = VT_EMPTY;
        }
        VariantClear(&v);
        int same = before && now && !wcscmp(before, now);
        SysFreeString(before);
        before = now;
        if (same || !now) break;  /* (a box without a value to read: the wait above is all) */
    }
    SysFreeString(before);
}

static int many_lines(IUIAutomationElement *box, CONTROLTYPEID type) {
    if (type == UIA_DocumentControlTypeId) return 1;
    UIA_HWND native = NULL;
    IUIAutomationElement_get_CurrentNativeWindowHandle(box, &native);
    return native && (GetWindowLongPtrW((HWND)native, GWL_STYLE) & ES_MULTILINE);
}

/* type "Hello" into editor (box "": its main text) or into the box "Name" of form */
__declspec(dllexport) int alk_au_type(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    const char *name = *au_text_of(values[1]) ? au_text_of(values[1]) : NULL, *text = au_text_of(values[2]);
    CONTROLTYPEID type = 0;
    IUIAutomationElement *box = find_control(window, name, BOXES, &type, 50);
    if (!box) return not_found(window, name, "box", problem, alloc);
    int failed = refuse_box(box, name, problem, alloc);
    int lines = !failed && many_lines(box, type);
    if (!failed && !lines && strpbrk(text, "\r\n"))
        failed = au_fail(problem, alloc, "\"%s\" holds one line, and the text has a line break in it: in a box of "
                         "one line, that would press Enter, which can send a form. Type each line separately.",
                         name ? name : "That box");
    if (!failed) {
        IUIAutomationElement_SetFocus(box);
        failed = to_front(window, problem, alloc);
    }
    if (!failed) failed = focus_on(box, name, problem, alloc);
    if (!failed) {
        wchar_t *wide = au_wide(text);
        send_text(wide, lines);
        free(wide);
        settled(box);
    }
    IUIAutomationElement_Release(box);
    return failed;
}

/* fill in form with details: each box named in the first list is given the text in the second (what was in it is
   replaced). Nothing is sent: a form is sent by clicking its button, which asks first. */
__declspec(dllexport) int alk_au_fill(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    const List *names = (const List *)(intptr_t)values[1], *texts = (const List *)(intptr_t)values[2];
    for (int64_t i = 0; i < names->length; i++) {  /* (every box is checked before any is filled) */
        const char *name = au_text_of(names->items[i]);
        IUIAutomationElement *box = find_control(window, name, BOXES, NULL, 50);
        if (!box) return not_found(window, name, "box", problem, alloc);
        int refused = refuse_box(box, name, problem, alloc);
        IUIAutomationElement_Release(box);
        if (refused) return 1;
        if (strpbrk(au_text_of(texts->items[i]), "\r\n"))
            return au_fail(problem, alloc, "The text for \"%s\" has a line break in it: a form's box holds one line.",
                           name);
    }
    for (int64_t i = 0; i < names->length; i++) {
        const char *name = au_text_of(names->items[i]);
        IUIAutomationElement *box = find_control(window, name, BOXES, NULL, 50);
        if (!box) return not_found(window, name, "box", problem, alloc);
        IUIAutomationValuePattern *value = NULL;
        BOOL read_only = FALSE;
        IUIAutomationElement_GetCurrentPatternAs(box, UIA_ValuePatternId, &IID_IUIAutomationValuePattern,
                                                 (void **)&value);
        if (value) IUIAutomationValuePattern_get_CurrentIsReadOnly(value, &read_only);
        int failed = 0;
        if (value && !read_only) {
            wchar_t *wide = au_wide(au_text_of(texts->items[i]));
            BSTR b = SysAllocString(wide);
            if (FAILED(IUIAutomationValuePattern_SetValue(value, b)))
                failed = au_fail(problem, alloc, "\"%s\" couldn't be filled in.", name);
            SysFreeString(b), free(wide);
        } else {
            failed = au_fail(problem, alloc, "\"%s\" can't be written in (it is read-only).", name);
        }
        if (value) IUIAutomationValuePattern_Release(value);
        IUIAutomationElement_Release(box);
        if (failed) return 1;
    }
    return 0;
}

/* --- clicking and keys: asked about first ---------------------------------------------------------------------- */

static void title_of(HWND window, char *out, size_t room) {
    wchar_t title[256];
    GetWindowTextW(window, title, 256);
    char *t = au_utf8(title, -1);
    snprintf(out, room, "%s", t);
    free(t);
}

/* The question asked before click "Save" in editor; "" if the person already said all. */
__declspec(dllexport) int alk_au_click_question(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    /* (found first, so a button that isn't there, or a link, fails before the person is asked anything) */
    const char *name = au_text_of(values[1]);
    CONTROLTYPEID type = 0;
    IUIAutomationElement *e = find_control(window, name, CLICKABLE, &type, 50);
    if (!e) return not_found(window, name, "button or menu item", problem, alloc);
    int web = type == UIA_HyperlinkControlTypeId || web_content(e);
    IUIAutomationElement_Release(e);
    if (web) return au_fail(problem, alloc, "\"%s\" is a link or part of a web page. Alankar's automation never acts "
                            "on websites.", name);
    char title[256], said[1024];
    title_of(window, title, sizeof title);
    if (clicks_agreed) said[0] = 0;
    else snprintf(said, sizeof said, "Click \"%s\" in \"%s\"? Type yes to click it, no not to, or all to click and "
                  "press keys without asking again this time:", au_text_of(values[1]), title);
    *answer = (int64_t)(intptr_t)au_text(said, alloc);
    return 0;
}

static int said_no(const char *answer, const char *what, char **problem, Alloc alloc) {
    int agreed = au_agreed(answer);
    if (agreed == 2) clicks_agreed = 1;
    if (!agreed) return au_fail(problem, alloc, "Not done: the person said no to %s.", what);
    return 0;
}

__declspec(dllexport) int alk_au_click(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    const char *name = au_text_of(values[1]);
    char what[512];
    snprintf(what, sizeof what, "clicking \"%s\"", name);
    if (!clicks_agreed && said_no(au_text_of(values[2]), what, problem, alloc)) return 1;
    CONTROLTYPEID type = 0;
    IUIAutomationElement *e = find_control(window, name, CLICKABLE, &type, 50);
    if (!e) return not_found(window, name, "button or menu item", problem, alloc);
    int failed = 0;
    if (type == UIA_HyperlinkControlTypeId || web_content(e)) {
        failed = au_fail(problem, alloc, "\"%s\" is a link or part of a web page. Alankar's automation never acts on "
                         "websites.", name);
    } else {
        IUIAutomationInvokePattern *invoke = NULL;
        IUIAutomationTogglePattern *toggle = NULL;
        IUIAutomationSelectionItemPattern *select = NULL;
        IUIAutomationExpandCollapsePattern *expand = NULL;
        IUIAutomationLegacyIAccessiblePattern *legacy = NULL;
        HRESULT hr = E_FAIL;
        if (SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(e, UIA_InvokePatternId,
                &IID_IUIAutomationInvokePattern, (void **)&invoke)) && invoke) {
            hr = IUIAutomationInvokePattern_Invoke(invoke);
            IUIAutomationInvokePattern_Release(invoke);
        } else if (SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(e, UIA_TogglePatternId,
                       &IID_IUIAutomationTogglePattern, (void **)&toggle)) && toggle) {
            hr = IUIAutomationTogglePattern_Toggle(toggle);
            IUIAutomationTogglePattern_Release(toggle);
        } else if (SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(e, UIA_SelectionItemPatternId,
                       &IID_IUIAutomationSelectionItemPattern, (void **)&select)) && select) {
            hr = IUIAutomationSelectionItemPattern_Select(select);
            IUIAutomationSelectionItemPattern_Release(select);
        } else if (SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(e, UIA_ExpandCollapsePatternId,
                       &IID_IUIAutomationExpandCollapsePattern, (void **)&expand)) && expand) {
            hr = IUIAutomationExpandCollapsePattern_Expand(expand);
            IUIAutomationExpandCollapsePattern_Release(expand);
        } else if (SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(e, UIA_LegacyIAccessiblePatternId,
                       &IID_IUIAutomationLegacyIAccessiblePattern, (void **)&legacy)) && legacy) {
            hr = IUIAutomationLegacyIAccessiblePattern_DoDefaultAction(legacy);
            IUIAutomationLegacyIAccessiblePattern_Release(legacy);
        }
        if (FAILED(hr)) failed = au_fail(problem, alloc, "\"%s\" couldn't be clicked.", name);
        Sleep(100);  /* (what it does starts) */
    }
    IUIAutomationElement_Release(e);
    return failed;
}

typedef struct {
    WORD keys[8];
    int count;
    int moves_only;  /* only keys that move about (tab, arrows, ...): not asked about */
} Keys;

static int parse_keys(const char *written, Keys *k, char *problem, size_t room) {
    static const struct { const char *name; WORD key; int moves; } named[] = {
        {"ctrl", VK_CONTROL, 0}, {"control", VK_CONTROL, 0}, {"alt", VK_MENU, 0}, {"shift", VK_SHIFT, 1},
        {"enter", VK_RETURN, 0}, {"return", VK_RETURN, 0}, {"tab", VK_TAB, 1}, {"escape", VK_ESCAPE, 1},
        {"esc", VK_ESCAPE, 1}, {"space", VK_SPACE, 0}, {"backspace", VK_BACK, 0}, {"delete", VK_DELETE, 0},
        {"del", VK_DELETE, 0}, {"up", VK_UP, 1}, {"down", VK_DOWN, 1}, {"left", VK_LEFT, 1}, {"right", VK_RIGHT, 1},
        {"home", VK_HOME, 1}, {"end", VK_END, 1}, {"page up", VK_PRIOR, 1}, {"pageup", VK_PRIOR, 1},
        {"page down", VK_NEXT, 1}, {"pagedown", VK_NEXT, 1}, {NULL, 0, 0}};
    char copy[128], *save = NULL;
    snprintf(copy, sizeof copy, "%s", written);
    for (char *c = copy; *c; c++) *c = (char)tolower((unsigned char)*c);
    k->count = 0, k->moves_only = 1;
    for (char *part = strtok_s(copy, "+", &save); part; part = strtok_s(NULL, "+", &save)) {
        while (*part == ' ') part++;
        size_t n = strlen(part);
        while (n && part[n - 1] == ' ') part[--n] = 0;
        WORD key = 0;
        int moves = 0;
        if (!strcmp(part, "win") || !strcmp(part, "windows")) {
            snprintf(problem, room, "The Windows key acts on Windows itself, not on the window: it isn't pressed "
                     "here.");
            return 0;
        }
        for (int i = 0; named[i].name && !key; i++)
            if (!strcmp(part, named[i].name)) key = named[i].key, moves = named[i].moves;
        if (!key && part[0] == 'f' && atoi(part + 1) >= 1 && atoi(part + 1) <= 12) key = (WORD)(VK_F1 + atoi(part + 1) - 1);
        if (!key && n == 1 && (isalnum((unsigned char)part[0]))) key = (WORD)toupper((unsigned char)part[0]);
        if (!key || k->count == 8) {
            snprintf(problem, room, "\"%s\" isn't a key here. Write keys like \"ctrl+s\", \"alt+f\", \"enter\", \"tab\", "
                     "\"shift+tab\", \"f5\" or \"page down\".", part);
            return 0;
        }
        k->keys[k->count++] = key;
        k->moves_only &= moves;
    }
    if (!k->count) {
        snprintf(problem, room, "Say which keys, like \"ctrl+s\".");
        return 0;
    }
    return 1;
}

/* The question asked before press "ctrl+s" in editor; "" if there is none to ask (keys that only move about, or the
   person already said all). */
__declspec(dllexport) int alk_au_press_question(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    Keys k;
    char wrong[256], title[256], said[1024];
    if (!parse_keys(au_text_of(values[1]), &k, wrong, sizeof wrong)) return au_fail(problem, alloc, "%s", wrong);
    title_of(window, title, sizeof title);
    if (clicks_agreed || k.moves_only) said[0] = 0;
    else snprintf(said, sizeof said, "Press %s in \"%s\"? Type yes to press it, no not to, or all to click and press "
                  "keys without asking again this time:", au_text_of(values[1]), title);
    *answer = (int64_t)(intptr_t)au_text(said, alloc);
    return 0;
}

__declspec(dllexport) int alk_au_press(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    Keys k;
    char wrong[256], what[256];
    if (!parse_keys(au_text_of(values[1]), &k, wrong, sizeof wrong)) return au_fail(problem, alloc, "%s", wrong);
    snprintf(what, sizeof what, "pressing %s", au_text_of(values[1]));
    if (!clicks_agreed && !k.moves_only && said_no(au_text_of(values[2]), what, problem, alloc)) return 1;
    if (to_front(window, problem, alloc)) return 1;
    INPUT keys[16] = {0};
    for (int i = 0; i < k.count; i++) {
        keys[i].type = keys[2 * k.count - 1 - i].type = INPUT_KEYBOARD;
        keys[i].ki.wVk = keys[2 * k.count - 1 - i].ki.wVk = k.keys[i];
        keys[2 * k.count - 1 - i].ki.dwFlags = KEYEVENTF_KEYUP;
        keys[i].ki.dwExtraInfo = keys[2 * k.count - 1 - i].ki.dwExtraInfo = AU_KEYS_TAG;
    }
    SendInput((UINT)(2 * k.count), keys, sizeof(INPUT));
    Sleep(100);
    return 0;
}

/* --- reading -------------------------------------------------------------------------------------------------- */

static char *text_of(IUIAutomationElement *e) {  /* malloc'd */
    IUIAutomationValuePattern *value = NULL;
    IUIAutomationTextPattern *text = NULL;
    BSTR got = NULL;
    if (SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(e, UIA_TextPatternId, &IID_IUIAutomationTextPattern,
                                                           (void **)&text)) && text) {
        IUIAutomationTextRange *range = NULL;
        if (SUCCEEDED(IUIAutomationTextPattern_get_DocumentRange(text, &range)) && range) {
            IUIAutomationTextRange_GetText(range, -1, &got);
            IUIAutomationTextRange_Release(range);
        }
        IUIAutomationTextPattern_Release(text);
    }
    if (!got && SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(e, UIA_ValuePatternId,
                                                                   &IID_IUIAutomationValuePattern, (void **)&value)) &&
        value) {
        IUIAutomationValuePattern_get_CurrentValue(value, &got);
        IUIAutomationValuePattern_Release(value);
    }
    if (!got) IUIAutomationElement_get_CurrentName(e, &got);
    char *out = bstr_utf8(got);
    SysFreeString(got);
    for (char *r = out, *w = out;; r++) {  /* (lines end \n, as in the program's own text) */
        if (*r == '\r') {
            if (r[1] != '\n') *w++ = '\n';
            continue;
        }
        *w++ = *r;
        if (!*r) break;
    }
    return out;
}

/* the text showing in editor (box ""), or the text in the box "Total" of form */
__declspec(dllexport) int alk_au_read(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    const char *name = *au_text_of(values[1]) ? au_text_of(values[1]) : NULL;
    IUIAutomationElement *e = NULL;  /* (a box before a label with the same words: "Total:" then its box) */
    for (int tries = 0; tries < 25 && !e; tries++) {
        e = find_control(window, name, BOXES, NULL, 1);
        if (!e && name) e = find_control(window, name, READABLE, NULL, 1);
        if (!e) Sleep(100);
    }
    if (!e) return not_found(window, name, "box or text", problem, alloc);
    BOOL password = FALSE;
    IUIAutomationElement_get_CurrentIsPassword(e, &password);
    if (password) {
        IUIAutomationElement_Release(e);
        return au_fail(problem, alloc, "\"%s\" holds a password, which isn't read.", name ? name : "That box");
    }
    char *text = text_of(e);
    IUIAutomationElement_Release(e);
    *answer = (int64_t)(intptr_t)au_text(text, alloc);
    free(text);
    return 0;
}

/* the controls in form: what can be used, in words ("button \"Save\"", "box \"Name\"") */
__declspec(dllexport) int alk_au_controls(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    HWND window = window_of((const int64_t *)(intptr_t)values[0], problem, alloc);
    if (!window) return 1;
    List *out = au_list(16, alloc);
    IUIAutomationElement *root = NULL;
    IUIAutomationCondition *all = NULL;
    IUIAutomationElementArray *found = NULL;
    IUIAutomation_ElementFromHandle(uia, window, &root);
    IUIAutomation_CreateTrueCondition(uia, &all);
    if (root && SUCCEEDED(IUIAutomationElement_FindAll(root, TreeScope_Descendants, all, &found)) && found) {
        int n = 0;
        IUIAutomationElementArray_get_Length(found, &n);
        for (int i = 0; i < n; i++) {
            IUIAutomationElement *e = NULL;
            IUIAutomationElementArray_GetElement(found, i, &e);
            if (!e) continue;
            CONTROLTYPEID type = 0;
            BOOL offscreen = FALSE;
            IUIAutomationElement_get_CurrentControlType(e, &type);
            IUIAutomationElement_get_CurrentIsOffscreen(e, &offscreen);
            const char *kind = kind_words(type);
            if (kind && !offscreen && type != UIA_TextControlTypeId) {
                BSTR got = NULL;
                IUIAutomationElement_get_CurrentName(e, &got);
                wchar_t clean[256];
                tidied(got, clean, 256, 0);
                SysFreeString(got);
                char *name = au_utf8(clean, -1), line[400];
                snprintf(line, sizeof line, "%s \"%s\"", kind, name);
                if (*name) au_push(out, (int64_t)(intptr_t)au_text(line, alloc), alloc);
                free(name);
            }
            IUIAutomationElement_Release(e);
        }
        IUIAutomationElementArray_Release(found);
    }
    if (all) IUIAutomationCondition_Release(all);
    if (root) IUIAutomationElement_Release(root);
    *answer = (int64_t)(intptr_t)out;
    return 0;
}
