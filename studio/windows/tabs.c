/* Tabs, in Alankar Studio for Windows: several programs open in one window, each with its own file, editor, Output
 * panel, Answer box, run and AI request, so one program can run while another is edited.
 * (Included in studio.c, after ask_ai.c.)
 *
 * How: the rest of Studio works on "the" editor, output, file and run (studio.c's and ask_ai.c's globals). Those
 * hold the current tab's; the other tabs keep theirs in their Tab. Switching tabs swaps them. When something comes
 * for a tab that isn't the current one (its program's output, a question, the end of its run, the AI's answer), its
 * values are swapped in just for that (enter_tab, leave_tab: everything happens on the window's thread, so nothing
 * else sees them), with in_background set so nothing moves the focus or the window's title.
 *
 *   - The tab bar: "+" (or Ctrl+T, Ctrl+N, File > New tab) opens a new program; a click chooses a tab, a drag moves
 *     it, its ✕ (highlighted under the mouse) or a middle-click closes it (Ctrl+W: the current one), Ctrl+Tab and
 *     Ctrl+Shift+Tab go to the next and the one before. A right-click on a tab: Close tab, Close other tabs (also in
 *     the File menu, for the current tab). A tab with changes asks first, each time. A dot after a tab's name:
 *     changes not saved yet; a triangle before it: its program is running; a question mark: its program waits for
 *     an answer.
 *   - File > Open, an example, and a .alk file opened from Explorer open in a new tab (or the tab that already has
 *     that file; or the one there is, if it is an untouched new program). A second Studio started with a file hands
 *     it to the one that is open (WM_COPYDATA), so there is one window.
 *   - Studio remembers the open tabs' files (HKCU\Software\Alankar\Studio: OpenTabs, CurrentTab) and opens them again
 *     the next time.
 *
 * For tests: --test-script SCRIPT OUT runs SCRIPT's lines one after another (see run_script_line) and writes reports
 * to OUT. It remembers tabs and hands files over only when ALANKAR_STUDIO_SETTINGS_KEY gives it settings of its own.
 */

#define MAX_TABS 64
#define ID_TABS 3005
#define IDM_NEW_TAB 1006
#define IDM_CLOSE_TAB 1007
#define IDM_NEXT_TAB 1008
#define IDM_PREVIOUS_TAB 1009
#define IDM_CLOSE_OTHER_TABS 1010
#define WM_TAB_MENU (WM_APP + 21)   /* (to the tab bar: open tab w's right-click menu; posted by a test script) */
#define TIMER_SCRIPT 3
#define COPYDATA_OPEN 0x414C4B31   /* "ALK1": a file to open, from a second Studio */
#define ONE_STUDIO L"AlankarStudioOne"

typedef struct {
    int id;
    HWND editor, output, input;
    ITextDocument *tom;
    wchar_t file_path[MAX_PATH];
    int error_line;
    HANDLE job, process, child_out, child_in, reader;
    ULONGLONG run_started;
    wchar_t times_path[MAX_PATH];
    BOOL stopping, making_placeholders, waiting_for_answer;
    BOOL files_missing, placeholders_after;   /* (the Output's "Create the missing pictures and sounds": studio.c) */
    HANDLE ai_job, ai_process, ai_out, ai_reader;
    BOOL ai_stopping, ai_fixing;
    wchar_t ai_request_path[MAX_PATH], ai_program_path[MAX_PATH], ai_output_path[MAX_PATH];
    wchar_t ai_pictures_path[MAX_PATH];
    wchar_t *ai_answer;   /* (the AI's answer, waiting to be reviewed when this tab is shown: review.c) */
    DWORD ai_answer_code;
    BOOL ai_answer_fixing;
    LONG ai_answer_from, ai_answer_to;
    Debug dbg;   /* (its breakpoints and debug run: debugger.c) */
} Tab;

static Tab *tabs[MAX_TABS];
static int tab_count, current, next_tab_id = 1;
static Tab *live;                 /* the tab whose values are in the globals now */
static int dragging = -1;         /* the tab being dragged, or -1 */
static int hover_close = -1;      /* the tab whose ✕ is under the mouse, or -1 */
static int pressed_close = -1;    /* the tab whose ✕ was pressed (it closes if the button comes up on it), or -1 */
static BOOL watching_mouse;       /* TrackMouseEvent asked for WM_MOUSELEAVE */
static wchar_t **script_lines;    /* a --test-script's lines (below), or NULL */
static BOOL remember_tabs;        /* keep the open tabs for next time (not in tests, unless they have settings) */

static int tabs_height(void) { return scale(30); }

/* ---- a tab's values in, and out of, the globals ------------------------------------------------------------------ */

static void save_context(Tab *t)
{
    t->id = tab_id;
    t->editor = editor;
    t->output = output;
    t->input = input;
    t->tom = tom;
    wcscpy_s(t->file_path, MAX_PATH, file_path);
    t->error_line = error_line;
    t->job = job;
    t->process = process;
    t->child_out = child_out;
    t->child_in = child_in;
    t->reader = reader;
    t->run_started = run_started;
    wcscpy_s(t->times_path, MAX_PATH, times_path);
    t->stopping = stopping;
    t->making_placeholders = making_placeholders;
    t->waiting_for_answer = waiting_for_answer;
    t->files_missing = files_missing;
    t->placeholders_after = placeholders_after;
    t->ai_job = ai_job;
    t->ai_process = ai_process;
    t->ai_out = ai_out;
    t->ai_reader = ai_reader;
    t->ai_stopping = ai_stopping;
    t->ai_fixing = ai_fixing;
    wcscpy_s(t->ai_output_path, MAX_PATH, ai_output_path);
    wcscpy_s(t->ai_request_path, MAX_PATH, ai_request_path);
    wcscpy_s(t->ai_program_path, MAX_PATH, ai_program_path);
    wcscpy_s(t->ai_pictures_path, MAX_PATH, ai_pictures_path);
    t->ai_answer = ai_answer;
    t->ai_answer_code = ai_answer_code;
    t->ai_answer_fixing = ai_answer_fixing;
    t->ai_answer_from = ai_answer_from;
    t->ai_answer_to = ai_answer_to;
    t->dbg = dbg;
}

static void load_context(Tab *t)
{
    tab_id = t->id;
    editor = t->editor;
    output = t->output;
    input = t->input;
    tom = t->tom;
    wcscpy_s(file_path, MAX_PATH, t->file_path);
    error_line = t->error_line;
    job = t->job;
    process = t->process;
    child_out = t->child_out;
    child_in = t->child_in;
    reader = t->reader;
    run_started = t->run_started;
    wcscpy_s(times_path, MAX_PATH, t->times_path);
    stopping = t->stopping;
    making_placeholders = t->making_placeholders;
    waiting_for_answer = t->waiting_for_answer;
    files_missing = t->files_missing;
    placeholders_after = t->placeholders_after;
    ai_job = t->ai_job;
    ai_process = t->ai_process;
    ai_out = t->ai_out;
    ai_reader = t->ai_reader;
    ai_stopping = t->ai_stopping;
    ai_fixing = t->ai_fixing;
    wcscpy_s(ai_output_path, MAX_PATH, t->ai_output_path);
    wcscpy_s(ai_request_path, MAX_PATH, t->ai_request_path);
    wcscpy_s(ai_program_path, MAX_PATH, t->ai_program_path);
    wcscpy_s(ai_pictures_path, MAX_PATH, t->ai_pictures_path);
    ai_answer = t->ai_answer;
    ai_answer_code = t->ai_answer_code;
    ai_answer_fixing = t->ai_answer_fixing;
    ai_answer_from = t->ai_answer_from;
    ai_answer_to = t->ai_answer_to;
    dbg = t->dbg;
    live = t;
}

static Tab *tab_by_id(int id)
{
    for (int i = 0; i < tab_count; i++)
        if (tabs[i]->id == id) return tabs[i];
    return NULL;
}

static int tab_index(Tab *t)
{
    for (int i = 0; i < tab_count; i++)
        if (tabs[i] == t) return i;
    return -1;
}

/* Work on tab t for a moment (something came for it); leave_tab puts the current tab back. */
static Tab *enter_tab(Tab *t)
{
    Tab *was = live;
    if (t != was) {
        save_context(was);
        load_context(t);
        in_background = TRUE;
    }
    return was;
}

static void leave_tab(Tab *was, Tab *t)
{
    if (t != was) {
        save_context(t);
        load_context(was);
        in_background = FALSE;
    }
    InvalidateRect(tab_bar, NULL, FALSE);
}

/* What a tab shows in the bar: these read the globals for the tab that is in them. */
static HANDLE tab_process(Tab *t) { return t == live ? process : t->process; }
static HANDLE tab_ai(Tab *t) { return t == live ? ai_process : t->ai_process; }
static BOOL tab_waiting(Tab *t) { return t == live ? waiting_for_answer : t->waiting_for_answer; }
static const wchar_t *tab_file(Tab *t) { return t == live ? file_path : t->file_path; }
static BOOL tab_changed(Tab *t) { return (BOOL)SendMessageW(t->editor, EM_GETMODIFY, 0, 0); }

/* ---- making and showing tabs ------------------------------------------------------------------------------------- */

static void make_tab_controls(void);   /* (studio.c: an editor, an output panel and an Answer box, in the globals) */

/* A new tab, made current, with nothing in it yet (new_program or open_program fills it). */
static Tab *add_tab(void)
{
    if (tab_count == MAX_TABS) {
        MessageBoxW(window, L"That's as many tabs as Studio keeps open: close one first.", L"Alankar Studio",
                    MB_ICONINFORMATION);
        return NULL;
    }
    if (live) {
        if (KillTimer(window, TIMER_COLOUR)) colour_program();
        save_context(live);
        ShowWindow(editor, SW_HIDE);
        ShowWindow(output, SW_HIDE);
        ShowWindow(input, SW_HIDE);
    }
    Tab *t = calloc(1, sizeof(Tab));
    t->id = next_tab_id++;
    tabs[tab_count] = t;
    current = tab_count++;
    /* (a new tab's values: nothing running, no file) */
    tab_id = t->id;
    file_path[0] = 0;
    error_line = 0;
    job = process = child_out = child_in = reader = NULL;
    stopping = making_placeholders = waiting_for_answer = FALSE;
    files_missing = placeholders_after = FALSE;
    times_path[0] = 0;
    ai_job = ai_process = ai_out = ai_reader = NULL;
    ai_stopping = ai_fixing = FALSE;
    ai_request_path[0] = ai_program_path[0] = ai_output_path[0] = ai_pictures_path[0] = 0;
    ai_answer = NULL;
    memset(&dbg, 0, sizeof dbg);
    tom = NULL;
    make_tab_controls();
    live = t;
    save_context(t);
    set_running(FALSE);
    lay_out();
    InvalidateRect(tab_bar, NULL, FALSE);
    return t;
}

static void show_tab(int index)
{
    if (index < 0 || index >= tab_count) return;
    if (index != current || live != tabs[index]) {
        if (KillTimer(window, TIMER_COLOUR)) colour_program();
        if (live) {
            save_context(live);
            ShowWindow(editor, SW_HIDE);
            ShowWindow(output, SW_HIDE);
            ShowWindow(input, SW_HIDE);
        }
        current = index;
        load_context(tabs[index]);
    }
    ShowWindow(editor, SW_SHOW);
    ShowWindow(output, SW_SHOW);
    ShowWindow(input, SW_SHOW);
    set_running(process != NULL);
    if (ai_process) set_asking(TRUE);
    lay_out();
    show_title();
    SetFocus(waiting_for_answer ? input : editor);
    if (ai_answer) PostMessageW(window, WM_APP_AI_REVIEW, 0, 0);   /* (the AI answered while it was hidden) */
}

/* An untouched new program: a file opened goes there rather than in a tab of its own. */
static BOOL untouched(void)
{
    return !file_path[0] && !SendMessageW(editor, EM_GETMODIFY, 0, 0) && !process && !ai_process;
}

static void new_tab(void)
{
    if (add_tab()) {
        new_program(FALSE);
        show_tab(current);
    }
}

/* Open a file in a tab: the one that has it already, this one if it is untouched, or a new one. */
static BOOL open_in_tab(const wchar_t *path)
{
    wchar_t full[MAX_PATH];
    GetFullPathNameW(path, MAX_PATH, full, NULL);
    for (int i = 0; i < tab_count; i++) {
        if (!_wcsicmp(tab_file(tabs[i]), full)) {
            show_tab(i);
            return TRUE;
        }
    }
    if (!exists(full)) {
        wchar_t message[MAX_PATH + 64];
        swprintf(message, MAX_PATH + 64, L"%ls couldn't be opened: it isn't there.", full);
        MessageBoxW(window, message, L"Alankar Studio", MB_ICONWARNING);
        return FALSE;
    }
    if (!live || !untouched()) {
        if (!add_tab()) return FALSE;
    }
    BOOL ok = open_program(full);
    show_tab(current);
    return ok;
}

/* Stop the tab's program and its AI request, and wait for them: the tab is about to go. */
static void end_runs(void)
{
    free(ai_answer);   /* (an answer that was waiting to be reviewed goes with the tab) */
    ai_answer = NULL;
    free_debug();
    if (process) {
        stopping = TRUE;
        TerminateJobObject(job, 1);
        WaitForSingleObject(reader, INFINITE);
        CloseHandle(reader);
        CloseHandle(process);
        CloseHandle(child_out);
        CloseHandle(child_in);
        CloseHandle(job);
        reader = process = child_out = child_in = job = NULL;
    }
    if (ai_process) {
        ai_stopping = TRUE;
        TerminateJobObject(ai_job, 1);
        WaitForSingleObject(ai_reader, INFINITE);
        CloseHandle(ai_reader);
        CloseHandle(ai_process);
        CloseHandle(ai_out);
        CloseHandle(ai_job);
        ai_reader = ai_process = ai_out = ai_job = NULL;
        DeleteFileW(ai_request_path);
        DeleteFileW(ai_program_path);
        DeleteFileW(ai_output_path);
        delete_written_pictures(ai_pictures_path);
    }
}

/* Close tab index (asking to save it first, if it was changed); FALSE if the person chose Cancel. The last tab
 * closed leaves a new program. */
static BOOL close_tab(int index)
{
    if (index < 0 || index >= tab_count) return FALSE;
    show_tab(index);
    if (!may_leave()) return FALSE;
    end_runs();
    KillTimer(window, TIMER_COLOUR);
    Tab *t = tabs[index];
    if (tom) ITextDocument_Release(tom);
    DestroyWindow(editor);
    DestroyWindow(output);
    DestroyWindow(input);
    free(t);
    memmove(tabs + index, tabs + index + 1, (size_t)(tab_count - index - 1) * sizeof(Tab *));
    tab_count--;
    live = NULL;
    if (!tab_count) {
        new_tab();
        return TRUE;
    }
    current = index < tab_count ? index : tab_count - 1;
    load_context(tabs[current]);
    show_tab(current);
    InvalidateRect(tab_bar, NULL, FALSE);
    return TRUE;
}

/* Close every tab but tab keep, each with changes asked about first (shown, as Ctrl+W does); a Cancel stops there,
 * leaving the rest open. Then keep is the one shown. */
static void close_other_tabs(int keep)
{
    if (keep < 0 || keep >= tab_count) return;
    Tab *kept = tabs[keep];
    for (int i = tab_count - 1; i >= 0; i--) {   /* (from the end: closing one doesn't move those before it) */
        if (tabs[i] != kept && !close_tab(i)) break;
    }
    show_tab(tab_index(kept));
    InvalidateRect(tab_bar, NULL, FALSE);
}

/* Move a tab to another place in the bar (dragging it). */
static void move_tab(int from, int to)
{
    if (from == to || from < 0 || to < 0 || from >= tab_count || to >= tab_count) return;
    Tab *moved = tabs[from];
    Tab *was_current = tabs[current];
    if (from < to) memmove(tabs + from, tabs + from + 1, (size_t)(to - from) * sizeof(Tab *));
    else memmove(tabs + to + 1, tabs + to, (size_t)(from - to) * sizeof(Tab *));
    tabs[to] = moved;
    current = tab_index(was_current);
    InvalidateRect(tab_bar, NULL, FALSE);
}

/* ---- remembering the open tabs ----------------------------------------------------------------------------------- */

static void remember_open_tabs(void)
{
    if (!remember_tabs) return;
    size_t size = 1, kept = 0;
    for (int i = 0; i < tab_count; i++) size += wcslen(tab_file(tabs[i])) + 1;
    wchar_t *list = calloc(size, sizeof(wchar_t)), *at = list;
    DWORD chosen = 0;
    for (int i = 0; i < tab_count; i++) {
        const wchar_t *path = tab_file(tabs[i]);
        if (!path[0]) continue;   /* (a new program, never saved, has nothing to open again) */
        if (i == current) chosen = (DWORD)kept;
        wcscpy_s(at, size - (size_t)(at - list), path);
        at += wcslen(path) + 1;
        kept++;
    }
    *at = 0;
    HKEY key;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, settings_key(), 0, NULL, 0, KEY_SET_VALUE, NULL, &key, NULL) == 0) {
        RegSetValueExW(key, L"OpenTabs", 0, REG_MULTI_SZ, (const BYTE *)list,
                       (DWORD)((size_t)(at - list + 1) * sizeof(wchar_t)));
        RegSetValueExW(key, L"CurrentTab", 0, REG_DWORD, (const BYTE *)&chosen, sizeof chosen);
        RegCloseKey(key);
    }
    free(list);
}

/* Open the tabs that were open last time (each file still there); FALSE if there were none. */
static BOOL open_remembered_tabs(void)
{
    if (!remember_tabs) return FALSE;
    HKEY key;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, settings_key(), 0, KEY_QUERY_VALUE, &key)) return FALSE;
    DWORD size = 0, chosen = 0, chosen_size = sizeof chosen;
    RegQueryValueExW(key, L"CurrentTab", NULL, NULL, (BYTE *)&chosen, &chosen_size);
    BOOL any = FALSE;
    if (RegQueryValueExW(key, L"OpenTabs", NULL, NULL, NULL, &size) == 0 && size > sizeof(wchar_t)) {
        wchar_t *list = calloc(size / sizeof(wchar_t) + 2, sizeof(wchar_t));
        RegQueryValueExW(key, L"OpenTabs", NULL, NULL, (BYTE *)list, &size);
        int shown = -1, n = 0;
        for (wchar_t *path = list; *path; path += wcslen(path) + 1, n++) {
            if (!exists(path)) continue;   /* (moved or deleted since: left out, without a word) */
            if (live && !untouched() && !add_tab()) break;
            if (!live && !add_tab()) break;
            open_program(path);
            any = TRUE;
            if ((DWORD)n == chosen) shown = current;
        }
        free(list);
        if (any) show_tab(shown >= 0 ? shown : current);
    }
    RegCloseKey(key);
    return any;
}

/* ---- one Studio: a second one hands its file to the first ------------------------------------------------------ */

/* (which Studio is "the" one: one per settings key, so tests with settings of their own never reach the person's) */
static HANDLE one_studio_mark(void)
{
    UINT32 hash = 2166136261u;
    for (const wchar_t *c = settings_key(); *c; c++) hash = (hash ^ (UINT32)*c) * 16777619u;
    return (HANDLE)(UINT_PTR)(hash | 1u);
}

typedef struct {
    HANDLE mark;
    HWND found;
} Finding;

static BOOL CALLBACK find_studio(HWND hwnd, LPARAM l)
{
    Finding *finding = (Finding *)l;
    wchar_t kind[64];
    GetClassNameW(hwnd, kind, 64);
    if (!wcscmp(kind, L"AlankarStudio") && GetPropW(hwnd, ONE_STUDIO) == finding->mark) {
        finding->found = hwnd;
        return FALSE;
    }
    return TRUE;
}

/* If a Studio is open already: give it the file (or just bring it to the front) and say TRUE. */
static BOOL hand_to_open_studio(const wchar_t *path)
{
    Finding finding = {one_studio_mark(), NULL};
    EnumWindows(find_studio, (LPARAM)&finding);
    if (!finding.found) return FALSE;
    wchar_t full[MAX_PATH] = L"";
    if (path) GetFullPathNameW(path, MAX_PATH, full, NULL);
    DWORD owner = 0;
    GetWindowThreadProcessId(finding.found, &owner);
    AllowSetForegroundWindow(owner);
    COPYDATASTRUCT data = {COPYDATA_OPEN, (DWORD)((wcslen(full) + 1) * sizeof(wchar_t)), full};
    DWORD_PTR result = 0;
    return SendMessageTimeoutW(finding.found, WM_COPYDATA, 0, (LPARAM)&data, SMTO_ABORTIFHUNG, 5000, &result) != 0;
}

static void handed_a_file(const COPYDATASTRUCT *data)
{
    if (data->dwData != COPYDATA_OPEN || data->cbData < sizeof(wchar_t)) return;
    size_t n = data->cbData / sizeof(wchar_t);
    wchar_t path[MAX_PATH] = L"";
    wcsncpy_s(path, MAX_PATH, (const wchar_t *)data->lpData, n < MAX_PATH ? n : MAX_PATH - 1);
    if (path[0]) open_in_tab(path);
    if (IsIconic(window)) ShowWindow(window, SW_RESTORE);
    SetForegroundWindow(window);
}

/* ---- the tab bar ------------------------------------------------------------------------------------------------- */

static int tab_width(void)
{
    RECT area;
    GetClientRect(tab_bar, &area);
    int room = area.right - scale(44), width = scale(190);
    if (tab_count && room / tab_count < width) width = room / tab_count;
    return width < scale(70) ? scale(70) : width;
}

static RECT tab_rect(int index)
{
    int w = tab_width();
    RECT r = {scale(6) + index * w, scale(4), scale(6) + (index + 1) * w - scale(2), tabs_height()};
    return r;
}

/* A tab's ✕: a square at its right end, in the middle of the tab's height below its top line. */
static RECT close_rect(int index)
{
    RECT r = tab_rect(index);
    int size = scale(18), top = r.top + scale(3) + (r.bottom - r.top - scale(3) - size) / 2;
    RECT c = {r.right - scale(5) - size, top, r.right - scale(5), top + size};
    return c;
}

/* Which tab's ✕ is at x, y (-1: none) */
static int close_at(int x, int y)
{
    POINT p = {x, y};
    for (int i = 0; i < tab_count; i++) {
        RECT c = close_rect(i);
        if (PtInRect(&c, p)) return i;
    }
    return -1;
}

static void set_hover_close(int index)
{
    if (index == hover_close) return;
    hover_close = index;
    InvalidateRect(tab_bar, NULL, FALSE);
}

/* A tab's right-click menu (the same commands as the File menu's, for that tab). */
static HMENU tab_menu(void)
{
    HMENU menu = CreatePopupMenu();
    AppendMenuW(menu, MF_STRING, IDM_CLOSE_TAB, L"&Close tab\tCtrl+W");
    AppendMenuW(menu, MF_STRING | (tab_count > 1 ? 0 : MF_GRAYED), IDM_CLOSE_OTHER_TABS, L"Close &other tabs");
    return menu;
}

static void tab_menu_command(Tab *t, int command)
{
    int index = tab_index(t);
    if (index < 0) return;   /* (closed meanwhile) */
    if (command == IDM_CLOSE_TAB) close_tab(index);
    else if (command == IDM_CLOSE_OTHER_TABS) close_other_tabs(index);
}

/* Show tab index's right-click menu at the screen point, and do what is chosen. */
static void show_tab_menu(int index, POINT at)
{
    if (index < 0 || index >= tab_count) return;
    Tab *t = tabs[index];
    HMENU menu = tab_menu();
    int chosen = TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_LEFTALIGN | TPM_TOPALIGN, at.x, at.y, 0,
                                window, NULL);
    DestroyMenu(menu);
    if (chosen) tab_menu_command(t, chosen);
}

static RECT plus_rect(void)
{
    RECT last = tab_rect(tab_count);
    RECT r = {last.left + scale(2), scale(5), last.left + scale(32), tabs_height() - scale(3)};
    return r;
}

/* Which tab is at x (-1: none; tab_count: the "+") */
static int tab_at(int x, int y)
{
    POINT p = {x, y};
    RECT plus = plus_rect();
    if (PtInRect(&plus, p)) return tab_count;
    for (int i = 0; i < tab_count; i++) {
        RECT r = tab_rect(i);
        if (x >= r.left && x < r.right + scale(2)) return i;
    }
    return -1;
}

static void tab_label(Tab *t, wchar_t *text, size_t size)
{
    const wchar_t *path = tab_file(t);
    swprintf(text, size, L"%ls%ls%ls", tab_waiting(t) ? L"? " : (tab_process(t) || tab_ai(t)) ? L"\x25B6 " : L"",
             path[0] ? file_name(path) : L"New program", tab_changed(t) ? L" \x25CF" : L"");
}

static void paint_tabs(HWND hwnd)
{
    PAINTSTRUCT paint;
    HDC dc = BeginPaint(hwnd, &paint);
    RECT area;
    GetClientRect(hwnd, &area);
    HDC memory = CreateCompatibleDC(dc);
    HBITMAP picture = CreateCompatibleBitmap(dc, area.right, area.bottom);
    HGDIOBJ old_picture = SelectObject(memory, picture);
    HBRUSH back = CreateSolidBrush(RGB(0xE5, 0xE7, 0xEB));
    FillRect(memory, &area, back);
    DeleteObject(back);
    SetBkMode(memory, TRANSPARENT);
    SelectObject(memory, ui_font);
    for (int i = 0; i < tab_count; i++) {
        RECT r = tab_rect(i);
        BOOL chosen = i == current;
        HBRUSH fill = CreateSolidBrush(chosen ? RGB(0xFF, 0xFF, 0xFF) : RGB(0xD1, 0xD5, 0xDB));
        FillRect(memory, &r, fill);
        DeleteObject(fill);
        if (chosen) {   /* (the current tab: a line in the run colour along its top) */
            RECT line = {r.left, r.top, r.right, r.top + scale(3)};
            HBRUSH run = CreateSolidBrush(COLOUR_RUN);
            FillRect(memory, &line, run);
            DeleteObject(run);
        }
        wchar_t text[MAX_PATH + 16];
        tab_label(tabs[i], text, MAX_PATH + 16);
        SetTextColor(memory, tab_waiting(tabs[i]) ? COLOUR_ANSWER : chosen ? COLOUR_TEXT : RGB(0x37, 0x41, 0x51));
        RECT cross = close_rect(i);
        RECT words = {r.left + scale(10), r.top + scale(2), cross.left - scale(3), r.bottom};
        DrawTextW(memory, text, -1, &words, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX | DT_END_ELLIPSIS);
        /* (its ✕: grey, and on a darker rounded square, in the text's colour, under the mouse) */
        BOOL over = i == hover_close;
        if (over) {
            HBRUSH under = CreateSolidBrush(chosen ? RGB(0xD1, 0xD5, 0xDB) : RGB(0xB8, 0xBE, 0xC7));
            HGDIOBJ old_brush = SelectObject(memory, under);
            HGDIOBJ old_pen = SelectObject(memory, GetStockObject(NULL_PEN));
            RoundRect(memory, cross.left, cross.top, cross.right + 1, cross.bottom + 1, scale(6), scale(6));
            SelectObject(memory, old_brush);
            SelectObject(memory, old_pen);
            DeleteObject(under);
        }
        int arm = scale(4), mx = (cross.left + cross.right) / 2, my = (cross.top + cross.bottom) / 2;
        /* (2 pixels at 100%, in a dark grey, so it's easy to see; the text's colour under the mouse) */
        HPEN pen = CreatePen(PS_SOLID, scale(2) > 2 ? scale(2) : 2, over ? COLOUR_TEXT : RGB(0x4B, 0x55, 0x63));
        HGDIOBJ old_pen = SelectObject(memory, pen);
        MoveToEx(memory, mx - arm, my - arm, NULL);
        LineTo(memory, mx + arm + 1, my + arm + 1);
        MoveToEx(memory, mx + arm, my - arm, NULL);
        LineTo(memory, mx - arm - 1, my + arm + 1);
        SelectObject(memory, old_pen);
        DeleteObject(pen);
    }
    RECT plus = plus_rect();
    SelectObject(memory, button_font);
    SetTextColor(memory, RGB(0x37, 0x41, 0x51));
    DrawTextW(memory, L"+", -1, &plus, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    BitBlt(dc, 0, 0, area.right, area.bottom, memory, 0, 0, SRCCOPY);
    SelectObject(memory, old_picture);
    DeleteObject(picture);
    DeleteDC(memory);
    EndPaint(hwnd, &paint);
}

static LRESULT CALLBACK tab_bar_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    int x = (short)LOWORD(l), y = (short)HIWORD(l);
    switch (message) {
    case WM_PAINT:
        paint_tabs(hwnd);
        return 0;
    case WM_ERASEBKGND:
        return 1;
    case WM_LBUTTONDOWN: {
        int at = tab_at(x, y), cross = close_at(x, y);
        if (cross >= 0) {   /* (its ✕: it closes if the button comes up on it) */
            pressed_close = cross;
            SetCapture(hwnd);
        } else if (at == tab_count) {
            new_tab();
        } else if (at >= 0) {
            show_tab(at);
            dragging = at;
            SetCapture(hwnd);
        }
        return 0;
    }
    case WM_MOUSEMOVE:
        if (dragging >= 0) {
            int at = tab_at(x, y);
            if (at >= 0 && at < tab_count && at != dragging) {
                move_tab(dragging, at);
                dragging = at;
            }
        }
        set_hover_close(dragging >= 0 ? -1 : close_at(x, y));
        if (!watching_mouse && !script_lines) {   /* (a test script's mouse isn't the real one: no leaving) */
            TRACKMOUSEEVENT leave = {sizeof leave, TME_LEAVE, hwnd, 0};
            watching_mouse = TrackMouseEvent(&leave);
        }
        return 0;
    case WM_MOUSELEAVE:
        watching_mouse = FALSE;
        set_hover_close(-1);
        return 0;
    case WM_LBUTTONUP:
        if (pressed_close >= 0) {
            int pressed = pressed_close;
            pressed_close = -1;
            if (GetCapture() == hwnd) ReleaseCapture();
            if (close_at(x, y) == pressed) {
                close_tab(pressed);
                set_hover_close(close_at(x, y));
            }
            return 0;
        }
        /* fall through */
    case WM_CAPTURECHANGED:
        pressed_close = -1;
        if (dragging >= 0) {
            dragging = -1;
            if (GetCapture() == hwnd) ReleaseCapture();
        }
        return 0;
    case WM_RBUTTONUP: {
        int at = tab_at(x, y);
        if (at >= 0 && at < tab_count) {
            POINT p = {x, y};
            ClientToScreen(hwnd, &p);
            show_tab_menu(at, p);
        }
        return 0;
    }
    case WM_TAB_MENU: {   /* (a test script: tab w's menu, under the middle of that tab; w -1: the File menu) */
        RECT r = tab_rect((int)w < 0 ? 0 : (int)w);
        POINT p = {(int)w < 0 ? r.left : (r.left + r.right) / 2, (int)w < 0 ? 0 : r.bottom};
        ClientToScreen(hwnd, &p);
        if ((int)w >= 0) show_tab_menu((int)w, p);
        else {
            int chosen = TrackPopupMenu(GetSubMenu(GetMenu(window), 0), TPM_RETURNCMD | TPM_LEFTALIGN | TPM_TOPALIGN,
                                        p.x, p.y, 0, window, NULL);
            if (chosen) SendMessageW(window, WM_COMMAND, MAKEWPARAM(chosen, 0), 0);
        }
        return 0;
    }
    case WM_MBUTTONUP: {
        int at = tab_at(x, y);
        if (at >= 0 && at < tab_count) close_tab(at);
        return 0;
    }
    case WM_LBUTTONDBLCLK:
        if (tab_at(x, y) < 0) new_tab();
        return 0;
    }
    return DefWindowProcW(hwnd, message, w, l);
}

static void make_tab_bar(HWND parent)
{
    WNDCLASSW kind = {0};
    kind.lpfnWndProc = tab_bar_messages;
    kind.hInstance = instance;
    kind.lpszClassName = L"AlankarStudioTabs";
    kind.hCursor = LoadCursorW(NULL, IDC_ARROW);
    kind.style = CS_DBLCLKS;
    RegisterClassW(&kind);
    tab_bar = CreateWindowExW(0, L"AlankarStudioTabs", L"", WS_CHILD | WS_VISIBLE, 0, 0, 0, 0, parent,
                              (HMENU)ID_TABS, instance, NULL);
}

/* Before Studio closes: each tab with changes is shown and the person asked; FALSE if they chose Cancel. */
static BOOL may_close_all(void)
{
    remember_open_tabs();   /* (as they are now, before any is closed) */
    for (int i = 0; i < tab_count; i++) {
        if (!tab_changed(tabs[i])) continue;
        show_tab(i);
        if (!may_leave()) return FALSE;
    }
    return TRUE;
}

static void end_all_runs(void)
{
    for (int i = 0; i < tab_count; i++) {
        Tab *was = enter_tab(tabs[i]);
        end_runs();
        leave_tab(was, tabs[i]);
    }
}

/* ---- --test-script ----------------------------------------------------------------------------------------------- */

static int script_count, script_at;
static ULONGLONG script_waiting_since;

static void script_report(const wchar_t *heading)
{
    size_t size = 4096 + 8192 + (size_t)dbg.value_count * 600;   /* (and the debugger's: debug_report) */
    for (int i = 0; i < tab_count; i++) size += 2048 + (size_t)text_length(tabs[i]->output);
    wchar_t *report = calloc(size, sizeof(wchar_t));
    size_t at = 0;
    HWND focus = GetFocus();
    at += swprintf(report + at, size - at, L"=== %ls\ntabs=%d\ncurrent=%d\nfocus=%ls\nhover_close=%d\n"
                   L"missing_button=%d\n", heading, tab_count, current + 1,
                   focus == input ? L"answer" : focus == editor ? L"code" : L"other", hover_close + 1,
                   IsWindowVisible(missing_button) != 0);
    for (int i = 0; i < tab_count; i++) {
        Tab *t = tabs[i];
        wchar_t label[MAX_PATH + 16];
        tab_label(t, label, MAX_PATH + 16);
        wchar_t *shown = get_text(t->output, FALSE);
        for (wchar_t *c = shown; *c; c++)
            if (*c == L'\r') *c = L'\n';
        at += swprintf(report + at, size - at, L"tab %d: label=%ls | file=%ls | changed=%d | running=%d | waiting=%d"
                       L" | visible=%d | code_length=%d\n--- output %d\n%ls\n--- end %d\n", i + 1, label, tab_file(t),
                       tab_changed(t) != 0, tab_process(t) != NULL, tab_waiting(t) != 0, IsWindowVisible(t->editor) != 0,
                       text_length(t->editor), i + 1, shown, i + 1);
        free(shown);
    }
    debug_report(report, size, &at);   /* (the shown tab's debugger) */
    at += swprintf(report + at, size - at, L"log=%ls\n", script_log);
    script_log[0] = 0;
    int n;
    char *bytes = wide_to_utf8(report, &n);
    HANDLE f = CreateFileW(test_script_out, FILE_APPEND_DATA, FILE_SHARE_READ, NULL, OPEN_ALWAYS, 0, NULL);
    DWORD written;
    WriteFile(f, bytes, (DWORD)n, &written, NULL);
    CloseHandle(f);
    free(bytes);
    free(report);
}

static BOOL CALLBACK add_open_menu(HWND hwnd, LPARAM l)
{
    wchar_t kind[16];
    DWORD owner = 0;
    GetWindowThreadProcessId(hwnd, &owner);
    GetClassNameW(hwnd, kind, 16);
    if (owner == GetCurrentProcessId() && IsWindowVisible(hwnd) && !wcscmp(kind, L"#32768")) {   /* (a menu) */
        RECT m;
        GetWindowRect(hwnd, &m);
        UnionRect((RECT *)l, (RECT *)l, &m);
    }
    return TRUE;
}

/* The window as it is on screen, to a 32-bit BMP file: drawn by itself (PrintWindow), or (from_screen) copied from
 * the screen with any menu of Studio's that is open over it. */
static void script_screenshot(const wchar_t *path, BOOL from_screen)
{
    RECT r;
    GetWindowRect(window, &r);
    if (from_screen) {   /* (the frame as drawn, without the invisible edges that would show what is behind) */
        typedef HRESULT (WINAPI *Attribute)(HWND, DWORD, void *, DWORD);
        HMODULE dwm = LoadLibraryW(L"dwmapi.dll");
        Attribute get = dwm ? (Attribute)(void *)GetProcAddress(dwm, "DwmGetWindowAttribute") : NULL;
        RECT frame;
        if (get && get(window, 9, &frame, sizeof frame) == S_OK) r = frame;   /* (9: DWMWA_EXTENDED_FRAME_BOUNDS) */
        if (dwm) FreeLibrary(dwm);
        EnumWindows(add_open_menu, (LPARAM)&r);
    }
    int w = r.right - r.left, h = r.bottom - r.top;
    HDC screen = GetDC(NULL), memory = CreateCompatibleDC(screen);
    BITMAPINFO info = {{sizeof(BITMAPINFOHEADER), w, -h, 1, 32, BI_RGB}};
    void *bits = NULL;
    HBITMAP picture = CreateDIBSection(screen, &info, DIB_RGB_COLORS, &bits, NULL, 0);
    HGDIOBJ old = SelectObject(memory, picture);
    if (from_screen) BitBlt(memory, 0, 0, w, h, screen, r.left, r.top, SRCCOPY);
    else PrintWindow(window, memory, 2);   /* (2: PW_RENDERFULLCONTENT) */
    GdiFlush();
    BITMAPFILEHEADER head = {0x4D42, (DWORD)(sizeof(BITMAPFILEHEADER) + sizeof(BITMAPINFOHEADER) + w * h * 4), 0, 0,
                             sizeof(BITMAPFILEHEADER) + sizeof(BITMAPINFOHEADER)};
    HANDLE f = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
    DWORD written;
    WriteFile(f, &head, sizeof head, &written, NULL);
    WriteFile(f, &info.bmiHeader, sizeof info.bmiHeader, &written, NULL);
    WriteFile(f, bits, (DWORD)(w * h * 4), &written, NULL);
    CloseHandle(f);
    SelectObject(memory, old);
    DeleteObject(picture);
    DeleteDC(memory);
    ReleaseDC(NULL, screen);
}

/* A key, as the person would press it: its command from Studio's own accelerator table (so the test fails if the
 * key isn't bound), sent as the key would send it. */
static BOOL script_key(const wchar_t *keys)
{
    BYTE flags = FVIRTKEY;
    WORD key = 0;
    wchar_t name[64];
    wcscpy_s(name, 64, keys);
    for (wchar_t *part = name, *next; part && *part; part = next) {
        next = wcschr(part, L'+');
        if (next) *next++ = 0;
        if (!_wcsicmp(part, L"ctrl")) flags |= FCONTROL;
        else if (!_wcsicmp(part, L"shift")) flags |= FSHIFT;
        else if (!_wcsicmp(part, L"tab")) key = VK_TAB;
        else if (!_wcsicmp(part, L"f5")) key = VK_F5;
        else if (!_wcsicmp(part, L"f9")) key = VK_F9;
        else if (!_wcsicmp(part, L"f10")) key = VK_F10;
        else if (wcslen(part) == 1) key = (WORD)towupper(part[0]);
    }
    ACCEL table[64];
    int n = CopyAcceleratorTableW(accelerators, table, 64);
    for (int i = 0; i < n; i++) {
        if (table[i].key == key && (table[i].fVirt & (FCONTROL | FSHIFT | FALT | FVIRTKEY)) == flags) {
            SendMessageW(window, WM_COMMAND, MAKEWPARAM(table[i].cmd, 1), 0);
            return TRUE;
        }
    }
    return FALSE;
}

static void script_mouse(UINT down, UINT up, int index, int to)
{
    RECT r = index == -1 ? plus_rect() : tab_rect(index);
    LPARAM at = MAKELPARAM((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    SendMessageW(tab_bar, down, 0, at);
    if (to >= 0) {
        RECT goal = tab_rect(to);
        SendMessageW(tab_bar, WM_MOUSEMOVE, MK_LBUTTON, MAKELPARAM((goal.left + goal.right) / 2,
                                                                  (goal.top + goal.bottom) / 2));
        at = MAKELPARAM((goal.left + goal.right) / 2, (goal.top + goal.bottom) / 2);
    }
    if (up) SendMessageW(tab_bar, up, 0, at);
}

static void script_say(const wchar_t *format, const wchar_t *what)
{
    size_t at = wcslen(script_log);
    swprintf(script_log + at, 4096 - at, format, what);
}

/* A tab's right-click menu, as the log shows it: "Close tab | Close other tabs (greyed)". */
static void script_menu_items(void)
{
    HMENU menu = tab_menu();
    script_say(L"%ls", L"[tab menu: ");
    for (int i = 0; i < GetMenuItemCount(menu); i++) {
        wchar_t text[64];
        GetMenuStringW(menu, (UINT)i, text, 64, MF_BYPOSITION);
        wchar_t *tab = wcschr(text, L'\t');
        if (tab) *tab = 0;
        for (wchar_t *from = text, *to = text;; from++)   /* (without the & of its key) */
            if (*from != L'&' && !(*to++ = *from)) break;
        script_say(i ? L" | %ls" : L"%ls", text);
        if (GetMenuState(menu, (UINT)i, MF_BYPOSITION) & MF_GRAYED) script_say(L"%ls", L" (greyed)");
    }
    script_say(L"%ls", L"] ");
    DestroyMenu(menu);
}

/* One line of a test script; FALSE while it waits (it is tried again). The lines:
 *   open PATH | key KEYS (ctrl+t, ctrl+w, ctrl+tab, ctrl+shift+tab, f5...) | plus | click N | middle N | drag N M
 *   close-box N (a click on its ✕) | hover N (the mouse over its ✕; 0: over the first tab's name)
 *   tab-menu N show|close|others (show: the real menu, open until end-menu; close, others: that menu's command,
 *   after the log lists the menu) | file-menu (the real File menu, open until end-menu) | end-menu
 *   menu-command close|others (the File menu's command)
 *   type TEXT (at the end of the code) | answer TEXT (in the Answer box, then Enter) | save-answer yes|no|cancel
 *   missing-answer yes|no|cancel (to Fix with AI's "create the missing pictures and sounds?")
 *   ai-answer N TEXT (Fix with AI's answer comes for tab N, '|' for each line break: review.c)
 *   line-number N (a click on line N's number: a breakpoint, or not) | debug-button continue|step|stop|close
 *   put-in N TEXT (at the start of line N, '|' for each line break) | take-out N M (lines N to M, whole)
 *   wait-done N | wait-asked N | wait-tabs N | wait-paused N (the shown tab's debugged program paused before line
 *   N; 0: any) | wait-debug-done
 *   wait-ms MS | report HEADING | screenshot PATH | screenshot-screen PATH (with an open menu) | quit
 *   missing-button (the Output's "Create the missing pictures and sounds", pressed) | wait-missing (until it shows)
 * N: a tab's place in the bar, from 1. A wait gives up after 90 s (the report says so). */
static BOOL run_script_line(const wchar_t *line)
{
    wchar_t verb[32] = L"";
    const wchar_t *rest = line;
    int i = 0;
    while (*rest && *rest != L' ' && i < 31) verb[i++] = *rest++;
    verb[i] = 0;
    while (*rest == L' ') rest++;
    int n = _wtoi(rest), m = 0;
    const wchar_t *second = wcschr(rest, L' ');
    if (second) m = _wtoi(second + 1);
    Tab *t = n >= 1 && n <= tab_count ? tabs[n - 1] : NULL;
    if (!wcsncmp(verb, L"wait-", 5)) {
        BOOL done = !wcscmp(verb, L"wait-done") ? t && !tab_process(t)
                  : !wcscmp(verb, L"wait-asked") ? t && tab_waiting(t)
                  : !wcscmp(verb, L"wait-tabs") ? tab_count == n
                  : !wcscmp(verb, L"wait-paused") ? dbg.active && dbg.paused && (!n || dbg.paused_line == n)
                  : !wcscmp(verb, L"wait-debug-done") ? !dbg.active
                  : !wcscmp(verb, L"wait-ms") ? GetTickCount64() - script_waiting_since >= (ULONGLONG)n
                  : !wcscmp(verb, L"wait-missing") ? IsWindowVisible(missing_button)
                  : TRUE;
        if (!done && GetTickCount64() - script_waiting_since > 90000) {
            script_say(L"[gave up waiting: %ls] ", line);
            return TRUE;
        }
        return done;
    }
    if (!wcscmp(verb, L"open")) open_in_tab(rest);
    else if (!wcscmp(verb, L"key")) {
        if (!script_key(rest)) script_say(L"[no such key: %ls] ", rest);
    }
    else if (!wcscmp(verb, L"plus")) script_mouse(WM_LBUTTONDOWN, WM_LBUTTONUP, -1, -1);
    else if (!wcscmp(verb, L"click")) script_mouse(WM_LBUTTONDOWN, WM_LBUTTONUP, n - 1, -1);
    else if (!wcscmp(verb, L"middle")) script_mouse(WM_MBUTTONDOWN, WM_MBUTTONUP, n - 1, -1);
    else if (!wcscmp(verb, L"drag")) script_mouse(WM_LBUTTONDOWN, WM_LBUTTONUP, n - 1, m - 1);
    else if (!wcscmp(verb, L"close-box") && t) {
        RECT c = close_rect(n - 1);
        LPARAM at = MAKELPARAM((c.left + c.right) / 2, (c.top + c.bottom) / 2);
        SendMessageW(tab_bar, WM_LBUTTONDOWN, MK_LBUTTON, at);
        SendMessageW(tab_bar, WM_LBUTTONUP, 0, at);
    } else if (!wcscmp(verb, L"hover")) {
        RECT c = t ? close_rect(n - 1) : tab_rect(0);
        LPARAM at = t ? MAKELPARAM((c.left + c.right) / 2, (c.top + c.bottom) / 2)
                      : MAKELPARAM(c.left + scale(14), (c.top + c.bottom) / 2);
        SendMessageW(tab_bar, WM_MOUSEMOVE, 0, at);
    } else if (!wcscmp(verb, L"tab-menu") && t) {
        const wchar_t *choice = second ? second + 1 : L"";
        if (!wcscmp(choice, L"show")) PostMessageW(tab_bar, WM_TAB_MENU, (WPARAM)(n - 1), 0);
        else {
            script_menu_items();
            tab_menu_command(t, !wcscmp(choice, L"others") ? IDM_CLOSE_OTHER_TABS : IDM_CLOSE_TAB);
        }
    } else if (!wcscmp(verb, L"file-menu")) PostMessageW(tab_bar, WM_TAB_MENU, (WPARAM)-1, 0);
    else if (!wcscmp(verb, L"end-menu")) EndMenu();
    else if (!wcscmp(verb, L"menu-command")) {   /* (as File > Close tab or Close other tabs is chosen) */
        SendMessageW(window, WM_COMMAND, MAKEWPARAM(!wcscmp(rest, L"others") ? IDM_CLOSE_OTHER_TABS : IDM_CLOSE_TAB,
                                                    0), 0);
    }
    else if (!wcscmp(verb, L"line-number")) {   /* (a click on line N's number, in the shown tab) */
        LRESULT start = SendMessageW(editor, EM_LINEINDEX, (WPARAM)(n - 1), 0);
        POINTL at = {0, 0};
        if (start >= 0) SendMessageW(editor, EM_POSFROMCHAR, (WPARAM)&at, start);
        SendMessageW(gutter, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(scale(20), at.y + scale(4)));
        SendMessageW(gutter, WM_LBUTTONUP, 0, MAKELPARAM(scale(20), at.y + scale(4)));
    } else if (!wcscmp(verb, L"put-in") || !wcscmp(verb, L"take-out")) {
        /* (put-in N TEXT: TEXT at the start of line N, '|' for each line break; take-out N M: lines N to M, whole) */
        LRESULT from = SendMessageW(editor, EM_LINEINDEX, (WPARAM)(n - 1), 0);
        LRESULT to = verb[0] == L'p' ? from : SendMessageW(editor, EM_LINEINDEX, (WPARAM)m, 0);
        wchar_t *text = _wcsdup(verb[0] == L'p' && second ? second + 1 : L"");
        for (wchar_t *c = text; *c; c++)
            if (*c == L'|') *c = L'\r';
        CHARRANGE range = {(LONG)from, (LONG)(to < 0 ? text_length(editor) : to)};
        SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&range);
        SendMessageW(editor, EM_REPLACESEL, TRUE, (LPARAM)text);
        free(text);
    } else if (!wcscmp(verb, L"debug-button")) {   /* (a button of the Debug panel, as it is clicked) */
        int id = !wcscmp(rest, L"continue") ? ID_DEBUG_CONTINUE : !wcscmp(rest, L"step") ? ID_DEBUG_STEP
               : !wcscmp(rest, L"stop") ? ID_DEBUG_STOP : !wcscmp(rest, L"close") ? ID_DEBUG_CLOSE : 0;
        HWND button = id ? GetDlgItem(window, id) : NULL;
        if (button && IsWindowVisible(button) && IsWindowEnabled(button))
            SendMessageW(window, WM_COMMAND, MAKEWPARAM(id, BN_CLICKED), (LPARAM)button);
        else script_say(L"[no such button to press: %ls] ", rest);
    } else if (!wcscmp(verb, L"missing-button")) {   /* (the Output's "Create the missing pictures and sounds") */
        if (IsWindowVisible(missing_button))
            SendMessageW(window, WM_COMMAND, MAKEWPARAM(ID_MAKE_MISSING, BN_CLICKED), (LPARAM)missing_button);
        else script_say(L"%ls", L"[no such button to press: missing-button] ");
    } else if (!wcscmp(verb, L"ai-answer") && t && second) {   /* (as Fix with AI's answer comes for tab N) */
        wchar_t *program = _wcsdup(second + 1);
        for (wchar_t *c = program; *c; c++)
            if (*c == L'|') *c = L'\n';
        Tab *was = enter_tab(t);
        ai_fixing = TRUE;
        ai_answered(program, 0);
        leave_tab(was, t);
    } else if (!wcscmp(verb, L"type")) {
        CHARRANGE end = {-1, -1};
        SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&end);
        SendMessageW(editor, EM_REPLACESEL, TRUE, (LPARAM)rest);
    } else if (!wcscmp(verb, L"answer")) {   /* (typed into the shown tab's Answer box, and Enter pressed) */
        SetWindowTextW(input, rest);
        SendMessageW(input, WM_CHAR, L'\r', 0);
    } else if (!wcscmp(verb, L"save-answer")) {
        test_save_answer = !wcscmp(rest, L"yes") ? IDYES : !wcscmp(rest, L"no") ? IDNO : IDCANCEL;
    } else if (!wcscmp(verb, L"missing-answer")) {
        test_missing_answer = !wcscmp(rest, L"yes") ? IDYES : !wcscmp(rest, L"no") ? IDNO : IDCANCEL;
    } else if (!wcscmp(verb, L"report")) script_report(rest);
    else if (!wcscmp(verb, L"screenshot")) {
        UpdateWindow(window);
        RedrawWindow(window, NULL, NULL, RDW_INVALIDATE | RDW_UPDATENOW | RDW_ALLCHILDREN);
        script_screenshot(rest, FALSE);
    } else if (!wcscmp(verb, L"screenshot-screen")) {
        RedrawWindow(window, NULL, NULL, RDW_INVALIDATE | RDW_UPDATENOW | RDW_ALLCHILDREN);
        script_screenshot(rest, TRUE);
    } else if (!wcscmp(verb, L"quit")) PostMessageW(window, WM_CLOSE, 0, 0);
    else script_say(L"[unknown line: %ls] ", line);
    return TRUE;
}

static void script_step(void)
{
    while (script_at < script_count) {
        if (!run_script_line(script_lines[script_at])) return;
        script_at++;
        script_waiting_since = GetTickCount64();
        if (script_at < script_count && !wcsncmp(script_lines[script_at], L"wait-", 5)) return;  /* (messages first) */
    }
    KillTimer(window, TIMER_SCRIPT);
}

static void start_script(const wchar_t *path)
{
    wchar_t *text = read_utf8_file(path);
    if (!text) return;
    script_lines = calloc(wcslen(text) + 2, sizeof(wchar_t *));
    for (wchar_t *line = text, *next; line && *line; line = next) {
        next = wcschr(line, L'\n');
        if (next) *next++ = 0;
        size_t length = wcslen(line);
        while (length && (line[length - 1] == L'\r' || line[length - 1] == L' ')) line[--length] = 0;
        if (length && line[0] != L'#') script_lines[script_count++] = line;
    }
    script_waiting_since = GetTickCount64();
    SetTimer(window, TIMER_SCRIPT, 30, NULL);
}
