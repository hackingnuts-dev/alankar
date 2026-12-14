/* The debugger, in Alankar Studio for Windows: go through a program a line at a time, seeing every name's value
 * and what each line does, in plain English.
 *
 *   Click a line number (or press F9 on a line) for a breakpoint, a red dot: the program pauses before that line.
 *   Debug (Ctrl+F5) runs the program; with no breakpoints it pauses before its first line. F10 does the same and
 *   starts there too. While it is paused: the line is yellow in the code, the Debug panel (beside the Output) says
 *   what the line does and lists every name's value, a value that just changed in green with what it was.
 *   Step (F10) does that one line and pauses again; Continue (F5) goes on to the next breakpoint or 'pause here'
 *   line; Stop (Shift+F5) ends it. A question the program asks is answered in the Answer box, as in a run.
 *   A mistake that stops the program while it is debugged offers Fix with AI, beside the values.
 *
 * How: 'alankar debug --studio FILE' (alankar/tools/cli.py) builds the program for debugging and says each line's
 * explanation (alankar/debugger/explain.py), then runs it in the runtime's protocol mode (alankar/runtime/debug.py):
 * the program writes lines starting with the byte 01 (DEBUG_MARK), which the reader thread hands here
 * (WM_APP_DEBUG), and while it is paused it reads commands: 'names', 'step', 'continue', 'breakpoints 3,7'.
 * Each tab has its own breakpoints and debug run: the Debug struct, swapped with the tab (tabs.c).
 * The code can't be changed while a program is debugged (its line numbers would no longer match).
 * (Included in studio.c, after ask_ai.c and before tabs.c.)
 */

#define IDM_DEBUG 1104
#define IDM_STEP 1105
#define IDM_BREAKPOINT 1106
#define ID_DEBUG_BUTTON 3005
#define ID_DEBUG_CONTINUE 3010
#define ID_DEBUG_STEP 3011
#define ID_DEBUG_STOP 3012
#define ID_DEBUG_FIX 3013
#define ID_DEBUG_CLOSE 3014
#define ID_DEBUG_EXPLAIN 3015
#define ID_DEBUG_VALUES 3016
#define MAX_BREAKPOINTS 256
#define MAX_VALUES 256
#define COLOUR_DEBUG RGB(0x7C, 0x3A, 0xED)
#define COLOUR_PAUSED RGB(0xFE, 0xF0, 0x8A)       /* the line it is paused before */
#define COLOUR_BREAKPOINT RGB(0xDC, 0x26, 0x26)
#define COLOUR_CHANGED RGB(0xDC, 0xFC, 0xE7)      /* a value that changed in the last step */
#define COLOUR_PANEL RGB(0xF3, 0xF4, 0xF8)

typedef struct {
    wchar_t *name, *kind, *value, *was;   /* was: its value before this step, if it changed (else NULL) */
    BOOL is_new;                          /* given its first value in this step */
} DebugValue;

typedef struct {
    BOOL shown;            /* the Debug panel is shown: from Debug until the code is changed, Run, or its ✕ */
    BOOL active;           /* a debug run is going */
    BOOL paused;
    int paused_line;       /* the line it is paused before */
    int marked_line;       /* the line coloured yellow in the code (0: none) */
    BOOL collecting;       /* 'names' asked: the values are coming */
    BOOL breakpoints_changed;   /* changed while it ran: sent when it pauses */
    BOOL ended_with_mistake;
    int mistake_line;
    int breakpoints[MAX_BREAKPOINTS], breakpoint_count;
    int lines_seen;        /* the code's lines, to move breakpoints when lines are put in or taken out */
    wchar_t **explained;   /* each line's explanation, by line number (from 'alankar debug --studio') */
    int explained_count;
    DebugValue values[MAX_VALUES], fresh[MAX_VALUES];
    int value_count, fresh_count;
    int pauses;            /* (for tests) */
} Debug;

static Debug dbg;
static HWND debug_continue, debug_step, debug_stop, debug_fix, debug_close, debug_explain, debug_values;
static RECT debug_area;    /* where the Debug panel is, when it is shown (painted in paint_window) */
static void start_alankar(const wchar_t *doing, const wchar_t *words);
static void stop_program(void);
static void lay_out(void);

/* ---- breakpoints ------------------------------------------------------------------------------------------------- */

static BOOL has_breakpoint(int line)
{
    for (int i = 0; i < dbg.breakpoint_count; i++)
        if (dbg.breakpoints[i] == line) return TRUE;
    return FALSE;
}

static void debug_send(const char *text)
{
    if (!child_in) return;
    DWORD written;
    WriteFile(child_in, text, (DWORD)strlen(text), &written, NULL);
}

/* The breakpoints, to the paused program: 'breakpoints 3,7' (it answers with an end mark). */
static void send_breakpoints(void)
{
    char text[MAX_BREAKPOINTS * 8 + 32] = "breakpoints ";
    size_t at = strlen(text);
    for (int i = 0; i < dbg.breakpoint_count; i++)
        at += (size_t)snprintf(text + at, sizeof text - at, i ? ",%d" : "%d", dbg.breakpoints[i]);
    snprintf(text + at, sizeof text - at, "\n");
    debug_send(text);
    dbg.breakpoints_changed = FALSE;
}

static int by_number(const void *a, const void *b) { return *(const int *)a - *(const int *)b; }

static void toggle_breakpoint(int line)
{
    int lines = (int)SendMessageW(editor, EM_GETLINECOUNT, 0, 0);
    if (line < 1 || line > lines) return;
    dbg.lines_seen = lines;   /* (so the next change moves it with its line) */
    BOOL had = FALSE;
    for (int i = 0; i < dbg.breakpoint_count; i++) {
        if (dbg.breakpoints[i] != line) continue;
        dbg.breakpoints[i] = dbg.breakpoints[--dbg.breakpoint_count];
        had = TRUE;
        break;
    }
    if (!had) {
        if (dbg.breakpoint_count == MAX_BREAKPOINTS) {
            append_output(L"\nThat's as many breakpoints as a program can have: take one away first.\n",
                          COLOUR_MISTAKE, 0);
            return;
        }
        dbg.breakpoints[dbg.breakpoint_count++] = line;
    }
    qsort(dbg.breakpoints, (size_t)dbg.breakpoint_count, sizeof(int), by_number);
    if (dbg.active && dbg.paused) send_breakpoints();
    else if (dbg.active) dbg.breakpoints_changed = TRUE;
    InvalidateRect(gutter, NULL, TRUE);
}

/* The code changed: lines put in or taken out move the breakpoints below them with their lines. */
static void move_breakpoints(void)
{
    int lines = (int)SendMessageW(editor, EM_GETLINECOUNT, 0, 0), change = lines - dbg.lines_seen;
    int seen = dbg.lines_seen;
    dbg.lines_seen = lines;
    if (!change || !seen || !dbg.breakpoint_count) return;
    CHARRANGE at;
    SendMessageW(editor, EM_EXGETSEL, 0, (LPARAM)&at);
    int caret = (int)SendMessageW(editor, EM_EXLINEFROMCHAR, 0, at.cpMax) + 1, kept = 0;
    /* (the caret at the start of a line that has words: whole lines went in, or out, just above it, and its words
       are a line that was already there. Otherwise the change was at the caret's line itself: Enter at its end, or
       Backspace joining the next line to it) */
    LRESULT start = SendMessageW(editor, EM_LINEINDEX, (WPARAM)(caret - 1), 0);
    wchar_t first[2] = L"";
    TEXTRANGEW next = {{at.cpMax, at.cpMax + 1}, first};
    SendMessageW(editor, EM_GETTEXTRANGE, 0, (LPARAM)&next);
    BOOL whole_lines = at.cpMax == start && first[0] && first[0] != L'\r' && first[0] != L' ';
    int moved_from = whole_lines ? caret - change : caret - change + 1;   /* (old numbering: from here on, moved) */
    for (int i = 0; i < dbg.breakpoint_count; i++) {
        int line = dbg.breakpoints[i];
        if (change > 0 && line >= moved_from) line += change;   /* (lines put in above it) */
        else if (change < 0) {
            int gone_from = whole_lines ? caret : caret + 1, gone_to = gone_from - change - 1;   /* (old lines) */
            if (line >= gone_from && line <= gone_to) continue;   /* (its line was taken out) */
            if (line > gone_to) line += change;
        }
        if (line >= 1 && line <= lines && (!kept || dbg.breakpoints[kept - 1] != line))
            dbg.breakpoints[kept++] = line;
    }
    dbg.breakpoint_count = kept;
    InvalidateRect(gutter, NULL, TRUE);
}

/* ---- the panel --------------------------------------------------------------------------------------------------- */

static void free_value(DebugValue *v)
{
    free(v->name);
    free(v->kind);
    free(v->value);
    free(v->was);
    memset(v, 0, sizeof *v);
}

static void free_debug(void)   /* (the tab is closing, or a new debug run starts) */
{
    for (int i = 0; i < dbg.value_count; i++) free_value(&dbg.values[i]);
    for (int i = 0; i < dbg.fresh_count; i++) free_value(&dbg.fresh[i]);
    for (int i = 0; i < dbg.explained_count; i++) free(dbg.explained[i]);
    free(dbg.explained);
    dbg.explained = NULL;
    dbg.value_count = dbg.fresh_count = dbg.explained_count = 0;
}

/* One line of the code, as written (without the spaces before it). */
static void code_line(int line, wchar_t *text, int size)
{
    text[0] = 0;
    LRESULT start = SendMessageW(editor, EM_LINEINDEX, (WPARAM)(line - 1), 0);
    if (start < 0 || size < 4) return;
    *(WORD *)text = (WORD)(size - 1);
    LRESULT n = SendMessageW(editor, EM_GETLINE, (WPARAM)(line - 1), (LPARAM)text);
    text[n] = 0;
    while (n > 0 && (text[n - 1] == L'\r' || text[n - 1] == L'\n')) text[--n] = 0;
    wchar_t *from = text;
    while (*from == L' ') from++;
    memmove(text, from, (wcslen(from) + 1) * sizeof(wchar_t));
}

static void fill_debug_panel(void)
{
    if (in_background || !debug_explain) return;
    wchar_t said[2400], line_text[400];
    if (dbg.active && dbg.paused) {
        code_line(dbg.paused_line, line_text, 400);
        const wchar_t *means = dbg.paused_line < dbg.explained_count && dbg.explained[dbg.paused_line]
                               ? dbg.explained[dbg.paused_line] : L"";
        swprintf(said, 2400, L"Paused before line %d:  %ls\r\n%ls%ls(Step (F10) does this line; Continue (F5) goes "
                 L"on to the next breakpoint.)", dbg.paused_line, line_text, means, means[0] ? L"\r\n" : L"");
    } else if (dbg.active) {
        swprintf(said, 2400, L"%ls", waiting_for_answer
                 ? L"The program asks a question: type the answer in the Answer box and press Enter."
                 : L"Running... It pauses at the next breakpoint (a red dot) or 'pause here' line.");
    } else if (dbg.ended_with_mistake) {
        swprintf(said, 2400, L"The program stopped with a mistake on line %d (in red in the Output). Fix with AI can "
                 L"fix it, or change the line and press Debug again. Below: the values when it last paused.",
                 dbg.mistake_line);
    } else {
        swprintf(said, 2400, L"The program finished. Below: the values when it last paused. Press Debug (Ctrl+F5) "
                 L"to go through it again; click a line number to add or take away a breakpoint.");
    }
    SetWindowTextW(debug_explain, said);

    SendMessageW(debug_values, WM_SETREDRAW, FALSE, 0);
    SendMessageW(debug_values, LVM_DELETEALLITEMS, 0, 0);
    for (int i = 0; i < dbg.value_count; i++) {
        DebugValue *v = &dbg.values[i];
        LVITEMW item = {0};
        item.mask = LVIF_TEXT;
        item.iItem = i;
        item.pszText = v->name;
        SendMessageW(debug_values, LVM_INSERTITEMW, 0, (LPARAM)&item);
        size_t n = wcslen(v->value) + (v->was ? wcslen(v->was) : 0) + 32;
        wchar_t *shown = malloc(n * sizeof(wchar_t));
        if (v->was) swprintf(shown, n, L"%ls   (was %ls)", v->value, v->was);
        else if (v->is_new && dbg.pauses > 1) swprintf(shown, n, L"%ls   (new)", v->value);
        else swprintf(shown, n, L"%ls", v->value);
        item.iSubItem = 1;
        item.pszText = shown;
        SendMessageW(debug_values, LVM_SETITEMTEXTW, (WPARAM)i, (LPARAM)&item);
        item.iSubItem = 2;
        item.pszText = v->kind;
        SendMessageW(debug_values, LVM_SETITEMTEXTW, (WPARAM)i, (LPARAM)&item);
        free(shown);
    }
    SendMessageW(debug_values, WM_SETREDRAW, TRUE, 0);
    InvalidateRect(debug_values, NULL, TRUE);

    BOOL paused = dbg.active && dbg.paused;
    EnableWindow(debug_continue, paused);
    EnableWindow(debug_step, paused);
    ShowWindow(debug_continue, dbg.active ? SW_SHOW : SW_HIDE);
    ShowWindow(debug_step, dbg.active ? SW_SHOW : SW_HIDE);
    ShowWindow(debug_stop, dbg.active ? SW_SHOW : SW_HIDE);
    ShowWindow(debug_fix, !dbg.active && dbg.ended_with_mistake ? SW_SHOW : SW_HIDE);
    ShowWindow(debug_close, dbg.active ? SW_HIDE : SW_SHOW);
}

/* Where the Debug panel's controls go (from lay_out), or hidden. */
static void lay_out_debug(int x, int y, int w, int h)
{
    HWND all[] = {debug_continue, debug_step, debug_stop, debug_fix, debug_close, debug_explain, debug_values};
    if (!dbg.shown || in_background) {
        SetRectEmpty(&debug_area);
        for (int i = 0; i < 7; i++) ShowWindow(all[i], SW_HIDE);
        return;
    }
    SetRect(&debug_area, x, y, x + w, y + h);
    int m = scale(6), row = scale(28), at = x + m;
    MoveWindow(debug_continue, at, y + m, scale(84), row, TRUE);
    MoveWindow(debug_step, at + scale(90), y + m, scale(64), row, TRUE);
    MoveWindow(debug_stop, at + scale(160), y + m, scale(60), row, TRUE);
    MoveWindow(debug_fix, at, y + m, scale(110), row, TRUE);
    MoveWindow(debug_close, x + w - m - scale(28), y + m, scale(28), row, TRUE);
    int explain_top = y + m + row + m, explain_height = scale(84);
    MoveWindow(debug_explain, x + m, explain_top, w - 2 * m, explain_height, TRUE);
    int list_top = explain_top + explain_height + m;
    MoveWindow(debug_values, x + m, list_top, w - 2 * m, y + h - m - list_top, TRUE);
    int list_width = w - 2 * m - GetSystemMetrics(SM_CXVSCROLL) - scale(4);
    SendMessageW(debug_values, LVM_SETCOLUMNWIDTH, 0, list_width * 3 / 10);
    SendMessageW(debug_values, LVM_SETCOLUMNWIDTH, 1, list_width * 4 / 10);
    SendMessageW(debug_values, LVM_SETCOLUMNWIDTH, 2, list_width * 3 / 10);
    ShowWindow(debug_explain, SW_SHOW);
    ShowWindow(debug_values, SW_SHOW);
    fill_debug_panel();
}

static void hide_debug_panel(void)
{
    if (!dbg.shown || dbg.active) return;
    dbg.shown = FALSE;
    lay_out();
}

/* The panel's controls and the Debug button (make_controls): shared by the tabs, filled from the tab shown. */
static void make_debug_controls(HWND parent)
{
    debug_button = CreateWindowExW(0, L"BUTTON", L"Debug   (Ctrl+F5)", WS_CHILD | WS_VISIBLE | WS_TABSTOP
                                   | BS_OWNERDRAW, 0, 0, 0, 0, parent, (HMENU)ID_DEBUG_BUTTON, instance, NULL);
    struct { HWND *control; const wchar_t *text; int id; } buttons[] = {
        {&debug_continue, L"Continue", ID_DEBUG_CONTINUE}, {&debug_step, L"Step", ID_DEBUG_STEP},
        {&debug_stop, L"Stop", ID_DEBUG_STOP}, {&debug_fix, L"Fix with AI...", ID_DEBUG_FIX},
        {&debug_close, L"\x2715", ID_DEBUG_CLOSE},
    };
    for (int i = 0; i < 5; i++) {
        *buttons[i].control = CreateWindowExW(0, L"BUTTON", buttons[i].text, WS_CHILD | WS_TABSTOP | BS_PUSHBUTTON,
                                              0, 0, 0, 0, parent, (HMENU)(INT_PTR)buttons[i].id, instance, NULL);
    }
    debug_explain = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", L"", WS_CHILD | WS_VSCROLL | ES_MULTILINE
                                    | ES_READONLY | ES_AUTOVSCROLL, 0, 0, 0, 0, parent, (HMENU)ID_DEBUG_EXPLAIN,
                                    instance, NULL);
    debug_values = CreateWindowExW(WS_EX_CLIENTEDGE, WC_LISTVIEWW, L"", WS_CHILD | WS_TABSTOP | LVS_REPORT
                                   | LVS_SINGLESEL | LVS_SHOWSELALWAYS | LVS_NOSORTHEADER, 0, 0, 0, 0, parent,
                                   (HMENU)ID_DEBUG_VALUES, instance, NULL);
    SendMessageW(debug_values, LVM_SETEXTENDEDLISTVIEWSTYLE, 0, LVS_EX_FULLROWSELECT | LVS_EX_GRIDLINES
                 | LVS_EX_DOUBLEBUFFER);
    const wchar_t *headings[] = {L"Name", L"Value", L"Kind"};
    for (int i = 0; i < 3; i++) {
        LVCOLUMNW column = {0};
        column.mask = LVCF_TEXT | LVCF_WIDTH;
        column.pszText = (wchar_t *)headings[i];
        column.cx = scale(80);
        SendMessageW(debug_values, LVM_INSERTCOLUMNW, (WPARAM)i, (LPARAM)&column);
    }
}

static void set_debug_fonts(void)   /* (make_fonts: also when the scaling changes) */
{
    HWND all[] = {debug_continue, debug_step, debug_stop, debug_fix, debug_close, debug_explain, debug_values};
    for (int i = 0; i < 7; i++)
        if (all[i]) SendMessageW(all[i], WM_SETFONT, (WPARAM)ui_font, TRUE);
}

/* The values list's rows: one that changed in the last step, or is new, in green. */
static LRESULT debug_values_draw(NMLVCUSTOMDRAW *draw)
{
    if (draw->nmcd.dwDrawStage == CDDS_PREPAINT) return CDRF_NOTIFYITEMDRAW;
    if (draw->nmcd.dwDrawStage == CDDS_ITEMPREPAINT) {
        int i = (int)draw->nmcd.dwItemSpec;
        if (i >= 0 && i < dbg.value_count && (dbg.values[i].was || (dbg.values[i].is_new && dbg.pauses > 1))) {
            draw->clrTextBk = COLOUR_CHANGED;
            draw->clrText = RGB(0x14, 0x53, 0x2D);
        }
        return CDRF_NEWFONT;
    }
    return CDRF_DODEFAULT;
}

/* ---- the line it is paused before -------------------------------------------------------------------------------- */

/* Colour a line's background in the code (0: none), kept out of Undo and not a change to the program. */
static void mark_line(int line)
{
    if (line == dbg.marked_line) return;
    CHARRANGE selection;
    POINT scroll;
    SendMessageW(editor, EM_EXGETSEL, 0, (LPARAM)&selection);
    SendMessageW(editor, EM_GETSCROLLPOS, 0, (LPARAM)&scroll);
    LRESULT mask = SendMessageW(editor, EM_SETEVENTMASK, 0, 0);
    LRESULT changed = SendMessageW(editor, EM_GETMODIFY, 0, 0);
    if (tom) ITextDocument_Undo(tom, tomSuspend, NULL);
    for (int pass = 0; pass < 2; pass++) {
        int which = pass == 0 ? dbg.marked_line : line;
        if (which < 1) continue;
        LRESULT start = SendMessageW(editor, EM_LINEINDEX, (WPARAM)(which - 1), 0);
        if (start < 0) continue;
        LRESULT length = SendMessageW(editor, EM_LINELENGTH, (WPARAM)start, 0);
        CHARRANGE range = {(LONG)start, (LONG)(start + length + 1)};
        CHARFORMAT2W format = {0};
        format.cbSize = sizeof format;
        format.dwMask = CFM_BACKCOLOR;
        if (pass == 0) format.dwEffects = CFE_AUTOBACKCOLOR;
        else format.crBackColor = COLOUR_PAUSED;
        SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&range);
        SendMessageW(editor, EM_SETCHARFORMAT, SCF_SELECTION, (LPARAM)&format);
    }
    if (tom) ITextDocument_Undo(tom, tomResume, NULL);
    SendMessageW(editor, EM_SETMODIFY, (WPARAM)changed, 0);
    SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&selection);
    SendMessageW(editor, EM_SETSCROLLPOS, 0, (LPARAM)&scroll);
    SendMessageW(editor, EM_SETEVENTMASK, 0, mask);
    dbg.marked_line = line;
    InvalidateRect(gutter, NULL, TRUE);
}

/* The caret to the start of the line, scrolled into view. */
static void show_line(int line)
{
    LRESULT start = SendMessageW(editor, EM_LINEINDEX, (WPARAM)(line - 1), 0);
    if (start < 0) return;
    CHARRANGE at = {(LONG)start, (LONG)start};
    SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&at);
    SendMessageW(editor, EM_SCROLLCARET, 0, 0);
    InvalidateRect(gutter, NULL, TRUE);
}

/* ---- the debug run ----------------------------------------------------------------------------------------------- */

/* Debug (Ctrl+F5): run the program, pausing at breakpoints and 'pause here' lines, or before its first line when
 * there are no breakpoints (or from_start: F10). */
static void start_debugging(BOOL from_start)
{
    if (process || ai_process) return;
    if (!save()) return;
    free_debug();
    BOOL first = from_start || dbg.breakpoint_count == 0;
    dbg.shown = dbg.active = TRUE;
    dbg.paused = dbg.collecting = dbg.breakpoints_changed = dbg.ended_with_mistake = FALSE;
    dbg.paused_line = dbg.mistake_line = dbg.pauses = 0;
    char lines[MAX_BREAKPOINTS * 8 + 8] = "";
    size_t at = 0;
    for (int i = 0; i < dbg.breakpoint_count; i++)
        at += (size_t)snprintf(lines + at, sizeof lines - at, i ? ",%d" : "%d", dbg.breakpoints[i]);
    SetEnvironmentVariableA("ALANKAR_BREAKPOINTS", lines);
    times_path[0] = 0;
    making_placeholders = FALSE;
    run_is_debug = TRUE;
    start_alankar(L"Debugging", first ? L"debug --studio --step" : L"debug --studio");
    run_is_debug = FALSE;
    SetEnvironmentVariableA("ALANKAR_BREAKPOINTS", NULL);
    if (!process) {
        dbg.active = FALSE;
        lay_out();
        return;
    }
    programs_run++;
    SendMessageW(editor, EM_SETREADONLY, TRUE, 0);
    append_output(first && dbg.breakpoint_count == 0
                  ? L"It pauses before its first line. (Click a line number for a breakpoint, a red dot: it pauses "
                    L"before that line.)\n"
                  : first ? L"It pauses before its first line, then at each breakpoint.\n"
                          : L"It pauses at each breakpoint (a red dot) and 'pause here' line.\n", COLOUR_STUDIO, 0);
    lay_out();
}

static void debug_go(const char *how)   /* ("step\n" or "continue\n": only while paused) */
{
    if (!dbg.active || !dbg.paused) return;
    if (dbg.breakpoints_changed) send_breakpoints();
    debug_send(how);
    dbg.paused = FALSE;
    EnableWindow(input, TRUE);
    mark_line(0);
    fill_debug_panel();
}

/* A value as the program sends it: new lines and tabs written as \n and \t. Shown on one line: ↵ for a new line. */
static wchar_t *unescaped(const wchar_t *text)
{
    wchar_t *out = malloc((wcslen(text) + 1) * sizeof(wchar_t)), *to = out;
    for (const wchar_t *c = text; *c; c++) {
        if (c[0] == L'\\' && c[1] == L'n') { *to++ = L'\x21B5'; c++; }
        else if (c[0] == L'\\' && c[1] == L't') { *to++ = L' '; c++; }
        else *to++ = *c;
    }
    *to = 0;
    return out;
}

/* The values just come: each one's value before (if it changed) or new, then they are the ones shown. */
static void values_came(void)
{
    for (int i = 0; i < dbg.fresh_count; i++) {
        DebugValue *v = &dbg.fresh[i];
        v->is_new = TRUE;
        for (int j = 0; j < dbg.value_count; j++) {
            if (wcscmp(dbg.values[j].name, v->name)) continue;
            v->is_new = FALSE;
            if (wcscmp(dbg.values[j].value, v->value)) v->was = _wcsdup(dbg.values[j].value);
            break;
        }
    }
    for (int i = 0; i < dbg.value_count; i++) free_value(&dbg.values[i]);
    memcpy(dbg.values, dbg.fresh, sizeof(DebugValue) * (size_t)dbg.fresh_count);
    dbg.value_count = dbg.fresh_count;
    memset(dbg.fresh, 0, sizeof dbg.fresh);
    dbg.fresh_count = 0;
}

/* One line from the program being debugged (its 01 mark taken off), in its tab. */
static void debug_mark(const wchar_t *mark)
{
    if (!wcsncmp(mark, L"line\t", 5)) {   /* line TAB N TAB what it does */
        int line = _wtoi(mark + 5);
        const wchar_t *words = wcschr(mark + 5, L'\t');
        if (line < 1 || line > 1000000 || !words) return;
        if (line >= dbg.explained_count) {
            int more = line + 64;
            dbg.explained = realloc(dbg.explained, (size_t)more * sizeof(wchar_t *));
            memset(dbg.explained + dbg.explained_count, 0, (size_t)(more - dbg.explained_count) * sizeof(wchar_t *));
            dbg.explained_count = more;
        }
        free(dbg.explained[line]);
        dbg.explained[line] = _wcsdup(words + 1);
    } else if (!wcsncmp(mark, L"paused ", 7)) {
        dbg.paused_line = _wtoi(mark + 7);
        dbg.collecting = TRUE;
        dbg.fresh_count = 0;
        debug_send("names\n");
    } else if (!wcsncmp(mark, L"name\t", 5) && dbg.collecting && dbg.fresh_count < MAX_VALUES) {
        const wchar_t *name = mark + 5, *kind = wcschr(name, L'\t'), *value = kind ? wcschr(kind + 1, L'\t') : NULL;
        if (!value) return;
        DebugValue *v = &dbg.fresh[dbg.fresh_count++];
        v->name = _wcsdup(name);
        v->name[kind - name] = 0;
        v->kind = _wcsdup(kind + 1);
        v->kind[value - kind - 1] = 0;
        v->value = unescaped(value + 1);
    } else if (!wcscmp(mark, L"end") && dbg.collecting) {   /* (the end of the values: it is paused) */
        dbg.collecting = FALSE;
        values_came();
        dbg.paused = TRUE;
        dbg.pauses++;
        if (dbg.breakpoints_changed) send_breakpoints();
        EnableWindow(input, FALSE);   /* (while it is paused, what is typed would be read as a command) */
        mark_line(dbg.paused_line);
        if (!in_background) {
            show_line(dbg.paused_line);
            if (GetForegroundWindow() != window) {
                FLASHWINFO flash = {sizeof flash, window, FLASHW_TRAY | FLASHW_TIMERNOFG, 0, 0};
                FlashWindowEx(&flash);
            }
        }
        fill_debug_panel();
    }
}

/* The debug run ended (program_done): the code can be changed again; a mistake offers Fix with AI. */
static void debug_ended(int mistakes, int first)
{
    if (!dbg.active) return;
    dbg.active = dbg.paused = dbg.collecting = FALSE;
    mark_line(0);
    SendMessageW(editor, EM_SETREADONLY, FALSE, 0);
    if (mistakes && !stopping) {
        dbg.ended_with_mistake = TRUE;
        dbg.mistake_line = first;
        append_output(L"Fix with AI can fix it: press Fix with AI... beside the values (or Ctrl+Shift+K).\n",
                      COLOUR_STUDIO, CFE_BOLD);
    }
    fill_debug_panel();
    lay_out();
}

/* For tests (a --test-script's report): the debugger's state, its explanation and its values. */
static void debug_report(wchar_t *report, size_t size, size_t *at)
{
    wchar_t lines[MAX_BREAKPOINTS * 8 + 8] = L"", said[2400] = L"";
    size_t n = 0;
    for (int i = 0; i < dbg.breakpoint_count; i++)
        n += (size_t)swprintf(lines + n, MAX_BREAKPOINTS * 8 + 8 - n, i ? L",%d" : L"%d", dbg.breakpoints[i]);
    if (debug_explain) GetWindowTextW(debug_explain, said, 2400);
    for (wchar_t *c = said; *c; c++)
        if (*c == L'\r') *c = L' ';
    *at += (size_t)swprintf(report + *at, size - *at, L"debug: shown=%d active=%d paused=%d line=%d marked=%d "
                            L"breakpoints=%ls pauses=%d mistake=%d fix_shown=%d readonly=%d step_enabled=%d "
                            L"continue_enabled=%d\n--- explanation\n%ls\n--- values\n", dbg.shown, dbg.active,
                            dbg.paused, dbg.paused_line, dbg.marked_line, lines, dbg.pauses, dbg.ended_with_mistake,
                            IsWindowVisible(debug_fix) != 0, (GetWindowLongW(editor, GWL_STYLE) & ES_READONLY) != 0,
                            IsWindowEnabled(debug_step) != 0, IsWindowEnabled(debug_continue) != 0, said);
    for (int i = 0; i < dbg.value_count && *at < size - 600; i++) {   /* (each part cut to fit its 600) */
        DebugValue *v = &dbg.values[i];
        *at += (size_t)swprintf(report + *at, size - *at, L"%.100ls | %.50ls | %.200ls%ls%.200ls%ls\n", v->name,
                                v->kind, v->value,
                                v->was ? L" | was " : L"", v->was ? v->was : L"",
                                v->is_new && dbg.pauses > 1 ? L" | new" : L"");
    }
    *at += (size_t)swprintf(report + *at, size - *at, L"--- end debug\n");
}
