/* Reviewing the AI's changes, in Alankar Studio for Windows. What Ask AI or Fix with AI sends back doesn't go into
 * the editor straight away: its changes are shown first, as a diff, so the AI can't slip in a change that wasn't
 * asked for. Each change is a ticked row in a list; below, every change's lines: red (-) for a line taken out, green
 * (+) for one put in, two unchanged lines around each in grey. Then:
 *   Apply all       every change, as the AI sent it;
 *   Apply selected  only the ticked changes, the rest of the program as it was;
 *   Reject          none: the editor stays as it was (Esc and the window's ✕ do the same).
 * What is applied goes in as one step, which Ctrl+Z undoes. An answer that comes for a tab in the background waits
 * until that tab is shown.
 * (Included in ask_ai.c, after pictures.c.)
 *
 * For tests, with --test-ask and --test-fix (or a --test-script's ai-answer: tabs.c), when it is set:
 * ALANKAR_STUDIO_TEST_REVIEW is "all" (also, with --test-ask and --test-fix, when it isn't set), "reject",
 * or "some:1,3" (those changes ticked, the others not, then Apply selected). "hold:" before any of them ticks the
 * changes so but presses nothing, for a test to look, then press a button itself (WM_COMMAND with an ID below).
 */

#define ID_REVIEW_LIST 4201
#define ID_REVIEW_DIFF 4202
#define ID_REVIEW_ALL 4203
#define ID_REVIEW_SELECTED 4204
#define ID_REVIEW_REJECT 4205
#define REVIEW_AROUND 2                /* unchanged lines shown before and after each change */
#define REVIEW_TABLE_MOST 4000000      /* (line pairs compared one by one, at most; beyond, the middle is one change) */
#define COLOUR_TAKEN_OUT RGB(0x99, 0x1B, 0x1B)
#define COLOUR_TAKEN_OUT_BACK RGB(0xFE, 0xE2, 0xE2)
#define COLOUR_PUT_IN RGB(0x16, 0x65, 0x34)
#define COLOUR_PUT_IN_BACK RGB(0xDC, 0xFC, 0xE7)

typedef struct {
    const wchar_t *text;
    int length;
} ReviewLine;

typedef struct {
    int old_at, old_count, new_at, new_count;   /* (line indexes, from 0) */
    LONG shown_at;                              /* where its heading is in the diff */
} ReviewChange;

enum { REVIEW_NONE, REVIEW_ALL, REVIEW_SOME };

static ReviewLine *review_old, *review_new;
static int review_old_count, review_new_count;
static ReviewChange *review_changes;
static int review_change_count;
static HWND review_list, review_diff, review_selected;
static int review_choice;
static BOOL *review_ticked;    /* which changes were ticked when the window closed */
static wchar_t *test_review;   /* (for tests: what was shown and chosen, for the report) */

/* A text's lines (any of \r\n, \r and \n ends one; a last line break makes no empty line after it). */
static ReviewLine *split_lines(const wchar_t *text, int *count)
{
    int most = 1;
    for (const wchar_t *c = text; *c; c++)
        if (*c == L'\n' || *c == L'\r') most++;
    ReviewLine *lines = calloc((size_t)most, sizeof *lines);
    int n = 0;
    const wchar_t *c = text;
    while (*c) {
        const wchar_t *end = c;
        while (*end && *end != L'\n' && *end != L'\r') end++;
        lines[n].text = c;
        lines[n].length = (int)(end - c);
        n++;
        if (end[0] == L'\r' && end[1] == L'\n') end += 2;
        else if (*end) end++;
        c = end;
    }
    *count = n;
    return lines;
}

static BOOL same_line(const ReviewLine *a, const ReviewLine *b)
{
    return a->length == b->length && !wmemcmp(a->text, b->text, (size_t)a->length);
}

/* The changes from the old lines to the new: the most lines both have, in order, are kept; each run of other lines
   between two kept ones is a change (lines taken out, lines put in, or both). */
static int find_changes(void)
{
    int na = review_old_count, nb = review_new_count, start = 0, end_a = na, end_b = nb;
    while (start < na && start < nb && same_line(&review_old[start], &review_new[start])) start++;
    while (end_a > start && end_b > start && same_line(&review_old[end_a - 1], &review_new[end_b - 1])) {
        end_a--;
        end_b--;
    }
    int m = end_a - start, n = end_b - start;
    review_changes = calloc((size_t)m + n + 1, sizeof *review_changes);
    review_change_count = 0;
    if (!m && !n) return 0;
    if ((long long)(m + 1) * (n + 1) > REVIEW_TABLE_MOST) {   /* (very long and very different: one change) */
        ReviewChange *one = &review_changes[review_change_count++];
        one->old_at = one->new_at = start;
        one->old_count = m;
        one->new_count = n;
        return review_change_count;
    }
    /* kept[i][j]: how many lines old[start+i...] and new[start+j...] can keep */
    int width = n + 1, *kept = calloc((size_t)(m + 1) * width, sizeof(int));
    for (int i = m - 1; i >= 0; i--)
        for (int j = n - 1; j >= 0; j--)
            kept[i * width + j] = same_line(&review_old[start + i], &review_new[start + j])
                                      ? kept[(i + 1) * width + j + 1] + 1
                                      : max(kept[(i + 1) * width + j], kept[i * width + j + 1]);
    int i = 0, j = 0;
    ReviewChange *open = NULL;
    while (i < m || j < n) {
        if (i < m && j < n && same_line(&review_old[start + i], &review_new[start + j])
            && kept[i * width + j] == kept[(i + 1) * width + j + 1] + 1) {
            open = NULL;
            i++;
            j++;
            continue;
        }
        if (!open) {
            open = &review_changes[review_change_count++];
            open->old_at = start + i;
            open->new_at = start + j;
        }
        if (j < n && (i == m || kept[i * width + j + 1] >= kept[(i + 1) * width + j])) {
            open->new_count++;
            j++;
        } else {
            open->old_count++;
            i++;
        }
    }
    free(kept);
    return review_change_count;
}

/* "Line 107: changed", "Lines 3 to 5: taken out", "After line 12: 2 lines put in", ... */
static void describe_change(const ReviewChange *c, wchar_t *text, size_t size)
{
    wchar_t where[64];
    if (!c->old_count) {
        if (c->old_at == 0) wcscpy_s(where, 64, L"At the start");
        else swprintf(where, 64, L"After line %d", c->old_at);
    } else if (c->old_count == 1) {
        swprintf(where, 64, L"Line %d", c->old_at + 1);
    } else {
        swprintf(where, 64, L"Lines %d to %d", c->old_at + 1, c->old_at + c->old_count);
    }
    if (!c->old_count)
        swprintf(text, size, L"%ls: %d line%ls put in", where, c->new_count, c->new_count == 1 ? L"" : L"s");
    else if (!c->new_count)
        swprintf(text, size, L"%ls: taken out", where);
    else if (c->old_count == c->new_count)
        swprintf(text, size, L"%ls: changed", where);
    else
        swprintf(text, size, L"%ls: %d line%ls become %d", where, c->old_count, c->old_count == 1 ? L"" : L"s",
                 c->new_count);
}

/* ---- the diff's text, and its colours ---------------------------------------------------------------------------- */

typedef struct {
    wchar_t *text;
    size_t length, room;
} Built;

static void add_text(Built *b, const wchar_t *text, int n)
{
    if (n < 0) n = (int)wcslen(text);
    if (b->length + (size_t)n + 1 > b->room) {
        b->room = (b->length + (size_t)n + 1) * 2;
        b->text = realloc(b->text, b->room * sizeof(wchar_t));
    }
    wmemcpy(b->text + b->length, text, (size_t)n);
    b->length += (size_t)n;
    b->text[b->length] = 0;
}

enum { SHADE_HEADING, SHADE_AROUND, SHADE_OUT, SHADE_IN };
typedef struct {
    LONG from, to;
    int kind;
} Shade;

/* One line of the diff: its sign, its line number, its text (a RichEdit counts a line break as one character, \r). */
static void add_diff_line(Built *b, Shade *shades, int *shade_count, int kind, int number, const ReviewLine *line)
{
    wchar_t start[24];
    /* (a plain '-': Consolas has no minus sign of its own, and one from another font is wider) */
    swprintf(start, 24, L"%lc %5d   ", kind == SHADE_OUT ? L'-' : kind == SHADE_IN ? L'+' : L' ', number);
    LONG from = (LONG)b->length;
    add_text(b, start, -1);
    add_text(b, line->text, line->length);
    shades[*shade_count].from = from;
    shades[*shade_count].to = (LONG)b->length;
    shades[(*shade_count)++].kind = kind;
    add_text(b, L"\r", 1);
}

static void shade_text(HWND control, LONG from, LONG to, COLORREF colour, COLORREF back, BOOL bold)
{
    CHARRANGE range = {from, to};
    CHARFORMAT2W format = {0};
    format.cbSize = sizeof format;
    format.dwMask = CFM_COLOR | CFM_BACKCOLOR | CFM_BOLD;
    format.crTextColor = colour;
    format.crBackColor = back;
    format.dwEffects = (bold ? CFE_BOLD : 0) | (back == CLR_NONE ? CFE_AUTOBACKCOLOR : 0);
    SendMessageW(control, EM_EXSETSEL, 0, (LPARAM)&range);
    SendMessageW(control, EM_SETCHARFORMAT, SCF_SELECTION, (LPARAM)&format);
}

static void fill_diff(void)
{
    Built b = {0};
    int shade_most = review_change_count;
    for (int i = 0; i < review_change_count; i++)
        shade_most += review_changes[i].old_count + review_changes[i].new_count + 2 * REVIEW_AROUND;
    Shade *shades = calloc((size_t)shade_most + 1, sizeof *shades);
    int shade_count = 0;
    for (int k = 0; k < review_change_count; k++) {
        ReviewChange *c = &review_changes[k];
        wchar_t said[128], heading[200];
        describe_change(c, said, 128);
        swprintf(heading, 200, L"%lsChange %d of %d. %ls", k ? L"\r" : L"", k + 1, review_change_count, said);
        c->shown_at = (LONG)b.length + (k ? 1 : 0);
        shades[shade_count].from = c->shown_at;
        add_text(&b, heading, -1);
        shades[shade_count].to = (LONG)b.length;
        shades[shade_count++].kind = SHADE_HEADING;
        add_text(&b, L"\r", 1);
        /* (the lines before it, unchanged, as they are in the old program) */
        for (int at = max(0, c->old_at - REVIEW_AROUND); at < c->old_at; at++)
            add_diff_line(&b, shades, &shade_count, SHADE_AROUND, at + 1, &review_old[at]);
        for (int at = c->old_at; at < c->old_at + c->old_count; at++)
            add_diff_line(&b, shades, &shade_count, SHADE_OUT, at + 1, &review_old[at]);
        for (int at = c->new_at; at < c->new_at + c->new_count; at++)
            add_diff_line(&b, shades, &shade_count, SHADE_IN, at + 1, &review_new[at]);
        int after = c->old_at + c->old_count;
        for (int at = after; at < min(review_old_count, after + REVIEW_AROUND); at++)
            add_diff_line(&b, shades, &shade_count, SHADE_AROUND, at + 1, &review_old[at]);
    }
    SetWindowTextW(review_diff, b.text ? b.text : L"");
    for (int i = 0; i < shade_count; i++) {
        const Shade *s = &shades[i];
        if (s->kind == SHADE_HEADING) shade_text(review_diff, s->from, s->to, COLOUR_STUDIO, CLR_NONE, TRUE);
        else if (s->kind == SHADE_AROUND) shade_text(review_diff, s->from, s->to, COLOUR_NOTE, CLR_NONE, FALSE);
        else if (s->kind == SHADE_OUT)
            shade_text(review_diff, s->from, s->to, COLOUR_TAKEN_OUT, COLOUR_TAKEN_OUT_BACK, FALSE);
        else shade_text(review_diff, s->from, s->to, COLOUR_PUT_IN, COLOUR_PUT_IN_BACK, FALSE);
    }
    CHARRANGE top = {0, 0};
    SendMessageW(review_diff, EM_EXSETSEL, 0, (LPARAM)&top);
    SendMessageW(review_diff, EM_SCROLLCARET, 0, 0);
    free(shades);
    free(b.text);
}

/* ---- the window --------------------------------------------------------------------------------------------------- */

static int ticked_count(void)
{
    int n = 0;
    for (int i = 0; i < review_change_count; i++)
        if (ListView_GetCheckState(review_list, i)) n++;
    return n;
}

static void show_ticked(void)
{
    int n = ticked_count();
    wchar_t text[64];
    swprintf(text, 64, L"Apply selected (%d of %d)", n, review_change_count);
    SetWindowTextW(review_selected, text);
    EnableWindow(review_selected, n > 0);
}

/* Change i, at the top of the diff. */
static void show_change(int i)
{
    if (i < 0 || i >= review_change_count) return;
    LONG line = (LONG)SendMessageW(review_diff, EM_EXLINEFROMCHAR, 0, review_changes[i].shown_at);
    LONG top = (LONG)SendMessageW(review_diff, EM_GETFIRSTVISIBLELINE, 0, 0);
    SendMessageW(review_diff, EM_LINESCROLL, 0, line - top);
}

static LRESULT CALLBACK review_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    if (message == WM_COMMAND) {
        int id = LOWORD(w);
        if (id == ID_REVIEW_ALL || id == ID_REVIEW_SELECTED || id == ID_REVIEW_REJECT || id == IDCANCEL) {
            if (id == ID_REVIEW_SELECTED && !ticked_count()) return 0;
            review_choice = id == ID_REVIEW_ALL ? REVIEW_ALL : id == ID_REVIEW_SELECTED ? REVIEW_SOME : REVIEW_NONE;
            popup_result = review_choice != REVIEW_NONE;
            for (int i = 0; i < review_change_count; i++)
                review_ticked[i] = review_choice == REVIEW_ALL || ListView_GetCheckState(review_list, i);
            if (test_review) {   /* (for tests: the rows as they were ticked when it closed, then the diff) */
                Built b = {0};
                add_text(&b, test_review, -1);
                for (int i = 0; i < review_change_count; i++) {
                    wchar_t row[160];
                    ListView_GetItemText(review_list, i, 0, row, 160);
                    add_text(&b, ListView_GetCheckState(review_list, i) ? L"[x] " : L"[ ] ", 4);
                    add_text(&b, row, -1);
                    add_text(&b, L"\n", 1);
                }
                wchar_t *diff = get_text(review_diff, FALSE);
                add_text(&b, diff, -1);
                free(diff);
                free(test_review);
                test_review = b.text;
            }
            DestroyWindow(hwnd);
            return 0;
        }
        if (id == IDOK) return 0;   /* (Enter alone, outside a button: nothing; a button is pressed on purpose) */
    }
    if (message == WM_NOTIFY && ((NMHDR *)l)->idFrom == ID_REVIEW_LIST && ((NMHDR *)l)->code == LVN_ITEMCHANGED) {
        const NMLISTVIEW *changed = (const NMLISTVIEW *)l;
        if (changed->uChanged & LVIF_STATE) {
            if ((changed->uNewState ^ changed->uOldState) & LVIS_STATEIMAGEMASK) show_ticked();
            if ((changed->uNewState & LVIS_SELECTED) && !(changed->uOldState & LVIS_SELECTED))
                show_change(changed->iItem);
        }
        return 0;
    }
    return -1;
}

/* Ticks from a test's "some:1,3" (changes counted from 1); the others unticked. */
static void tick_for_test(const wchar_t *which)
{
    for (int i = 0; i < review_change_count; i++) ListView_SetCheckState(review_list, i, FALSE);
    for (const wchar_t *c = which; *c;) {
        int n = (int)wcstol(c, (wchar_t **)&c, 10);
        if (n >= 1 && n <= review_change_count) ListView_SetCheckState(review_list, n - 1, TRUE);
        while (*c && (*c < L'0' || *c > L'9')) c++;
    }
}

/* Show the changes (review_changes, found already) and wait for the person's choice: REVIEW_ALL, REVIEW_SOME (which
   ones: review_ticked) or REVIEW_NONE. */
static int review_window(const wchar_t *intro)
{
    free(review_ticked);
    review_ticked = calloc((size_t)review_change_count + 1, sizeof(BOOL));
    MONITORINFO screen = {sizeof screen};   /* (as wide as there is room for, up to 820 points) */
    GetMonitorInfoW(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &screen);
    int width = min(820, MulDiv(screen.rcWork.right - screen.rcWork.left - scale(40), 96, (int)dpi));
    int left = 16, inner = width - 2 * left;
    HWND popup = make_popup(L"Review the AI's changes", width, 560, review_messages);
    HWND said = popup_control(popup, L"STATIC", intro, SS_LEFT, left, 12, inner, 40, 0);
    review_list = CreateWindowExW(WS_EX_CLIENTEDGE, WC_LISTVIEWW, L"",
                                  WS_CHILD | WS_VISIBLE | WS_TABSTOP | LVS_REPORT | LVS_NOCOLUMNHEADER |
                                  LVS_SINGLESEL | LVS_SHOWSELALWAYS,
                                  0, 0, 10, 10, popup, (HMENU)(INT_PTR)ID_REVIEW_LIST, instance, NULL);
    SendMessageW(review_list, WM_SETFONT, (WPARAM)ui_font, TRUE);
    ListView_SetExtendedListViewStyle(review_list, LVS_EX_CHECKBOXES | LVS_EX_FULLROWSELECT);
    LVCOLUMNW column = {0};
    column.mask = LVCF_WIDTH;
    column.cx = scale(inner) - GetSystemMetricsForDpi(SM_CXVSCROLL, dpi) - scale(6);
    ListView_InsertColumn(review_list, 0, &column);
    for (int i = 0; i < review_change_count; i++) {
        wchar_t described[128], row[160];
        describe_change(&review_changes[i], described, 128);
        swprintf(row, 160, L"Change %d. %ls", i + 1, described);
        LVITEMW item = {0};
        item.mask = LVIF_TEXT;
        item.iItem = i;
        item.pszText = row;
        ListView_InsertItem(review_list, &item);
        ListView_SetCheckState(review_list, i, TRUE);
    }
    review_diff = CreateWindowExW(WS_EX_CLIENTEDGE, MSFTEDIT_CLASS, L"",
                                  WS_CHILD | WS_VISIBLE | WS_TABSTOP | WS_VSCROLL | WS_HSCROLL | ES_MULTILINE |
                                  ES_READONLY | ES_AUTOVSCROLL | ES_AUTOHSCROLL,
                                  0, 0, 10, 10, popup, (HMENU)(INT_PTR)ID_REVIEW_DIFF, instance, NULL);
    SendMessageW(review_diff, EM_SETTARGETDEVICE, 0, 1);   /* (long lines aren't wrapped: they scroll) */
    set_font(review_diff, L"Consolas", 10);
    fill_diff();
    HWND all = popup_control(popup, L"BUTTON", L"Apply all", BS_DEFPUSHBUTTON | WS_TABSTOP, 0, 0, 10, 10,
                             ID_REVIEW_ALL);
    review_selected = popup_control(popup, L"BUTTON", L"Apply selected", BS_PUSHBUTTON | WS_TABSTOP, 0, 0, 10, 10,
                                    ID_REVIEW_SELECTED);
    HWND reject = popup_control(popup, L"BUTTON", L"Reject", BS_PUSHBUTTON | WS_TABSTOP, 0, 0, 10, 10,
                                ID_REVIEW_REJECT);
    show_ticked();

    /* (laid out at this scaling: the words as tall as they need, the list up to 5 rows, the diff the rest, all
       within the screen) */
    int words = max(text_height(said, scale(inner)), scale(20));
    int row = scale(22), rows = min(max(review_change_count, 2), 5), list_h = rows * row + scale(6);
    int diff_h = scale(380), buttons = scale(30), gap = scale(8);
    int room = screen.rcWork.bottom - screen.rcWork.top - scale(40) - GetSystemMetricsForDpi(SM_CYCAPTION, dpi);
    int total = scale(12) + words + gap + list_h + gap + diff_h + gap + scale(4) + buttons + scale(14);
    if (total > room) diff_h = max(scale(120), diff_h - (total - room));
    int y = scale(12);
    SetWindowPos(said, NULL, scale(left), y, scale(inner), words, SWP_NOZORDER);
    y += words + gap;
    SetWindowPos(review_list, NULL, scale(left), y, scale(inner), list_h, SWP_NOZORDER);
    y += list_h + gap;
    SetWindowPos(review_diff, NULL, scale(left), y, scale(inner), diff_h, SWP_NOZORDER);
    y += diff_h + gap + scale(4);
    SetWindowPos(all, NULL, scale(width - left - 100 - 10 - 170 - 10 - 110), y, scale(110), buttons, SWP_NOZORDER);
    SetWindowPos(review_selected, NULL, scale(width - left - 100 - 10 - 170), y, scale(170), buttons, SWP_NOZORDER);
    SetWindowPos(reject, NULL, scale(width - left - 100), y, scale(100), buttons, SWP_NOZORDER);
    int want_h = y + buttons + scale(14);
    RECT size = {0, 0, scale(width), want_h};
    AdjustWindowRectExForDpi(&size, WS_CAPTION | WS_SYSMENU, FALSE, WS_EX_DLGMODALFRAME, dpi);
    RECT around;
    GetWindowRect(window, &around);
    int w = size.right - size.left, h = size.bottom - size.top;
    int x = around.left + (around.right - around.left - w) / 2, top = around.top + (around.bottom - around.top - h) / 2;
    x = max(screen.rcWork.left, min(x, screen.rcWork.right - w));   /* (centred on Studio, but on the screen) */
    top = max(screen.rcWork.top, min(top, screen.rcWork.bottom - h));
    SetWindowPos(popup, NULL, x, top, w, h, SWP_NOZORDER);
    ListView_SetItemState(review_list, 0, LVIS_SELECTED | LVIS_FOCUSED, LVIS_SELECTED | LVIS_FOCUSED);

    review_choice = REVIEW_NONE;
    wchar_t test_says[64] = L"";
    BOOL said_for_test = GetEnvironmentVariableW(L"ALANKAR_STUDIO_TEST_REVIEW", test_says, 64) > 0;
    if (test_ask_out[0] || said_for_test) {
        if (!said_for_test) wcscpy_s(test_says, 64, L"all");
        free(test_review);
        test_review = _wcsdup(L"");
        const wchar_t *what = test_says;
        BOOL hold = !wcsncmp(what, L"hold:", 5);
        if (hold) what += 5;
        if (!wcsncmp(what, L"some:", 5)) tick_for_test(what + 5);
        if (!hold)
            PostMessageW(popup, WM_COMMAND, !wcsncmp(what, L"some:", 5) ? ID_REVIEW_SELECTED
                                            : !wcscmp(what, L"reject") ? ID_REVIEW_REJECT : ID_REVIEW_ALL, 0);
    }
    show_popup(popup, all);
    return review_choice;
}

/* The program with only the ticked changes: the old lines, each ticked change's new lines in place of its old. */
static wchar_t *with_ticked_changes(BOOL ends_with_line_break)
{
    Built b = {0};
    add_text(&b, L"", 0);
    int at = 0;
    BOOL first = TRUE;
    for (int k = 0; k <= review_change_count; k++) {
        int upto = k < review_change_count ? review_changes[k].old_at : review_old_count;
        for (; at < upto; at++) {
            if (!first) add_text(&b, L"\r\n", 2);
            add_text(&b, review_old[at].text, review_old[at].length);
            first = FALSE;
        }
        if (k == review_change_count) break;
        const ReviewChange *c = &review_changes[k];
        const ReviewLine *lines = review_ticked[k] ? review_new + c->new_at : review_old + c->old_at;
        int count = review_ticked[k] ? c->new_count : c->old_count;
        for (int i = 0; i < count; i++) {
            if (!first) add_text(&b, L"\r\n", 2);
            add_text(&b, lines[i].text, lines[i].length);
            first = FALSE;
        }
        at = c->old_at + c->old_count;
    }
    if (ends_with_line_break && !first) add_text(&b, L"\r\n", 2);
    return b.text;
}

/* ---- the AI's answer, waiting to be reviewed ------------------------------------------------------------------------
 * ai_done keeps it (ai_answer, with the part of the editor it would replace) and, if its tab is the one shown,
 * reviews it at once; otherwise when that tab is shown (tabs.c). */

static void review_answer(void)
{
    if (!ai_answer || in_background) return;
    wchar_t *answer = ai_answer;
    ai_answer = NULL;
    DWORD code = ai_answer_code;
    BOOL fixing = ai_answer_fixing;
    wchar_t *all = get_text(editor, FALSE);
    LONG length = (LONG)wcslen(all), from = ai_answer_from, to = ai_answer_to;
    if (to < 0 || to > length) from = 0, to = length;
    if (from < 0 || from > to) from = 0;
    wchar_t *old = calloc((size_t)(to - from) + 1, sizeof(wchar_t));
    wmemcpy(old, all + from, (size_t)(to - from));
    free(all);
    free(review_old);
    free(review_new);
    free(review_changes);
    review_old = split_lines(old, &review_old_count);
    review_new = split_lines(answer, &review_new_count);
    int changes = find_changes(), choice = REVIEW_NONE, applied = 0;
    if (!changes) {
        append_output(fixing ? L"\nThe AI sent the program back unchanged: the program is as it was.\n"
                             : L"\nThe AI's answer is the same as what is in the editor: nothing changed.\n",
                      COLOUR_STUDIO, CFE_BOLD);
    } else {
        wchar_t intro[600];
        if (!review_old_count)
            swprintf(intro, 600, L"The AI wrote %d line%ls. Read them below, then Apply all to put them in the "
                     L"editor, or Reject. Nothing runs until you press Run.", review_new_count,
                     review_new_count == 1 ? L"" : L"s");
        else
            swprintf(intro, 600, L"The AI changed %d place%ls. Red lines (-) would be taken out, green lines (+) "
                     L"put in. Untick a change to leave that part as it is, then Apply selected; or Apply all; or "
                     L"Reject to keep the program as it is. Ctrl+Z undoes what is applied.", changes,
                     changes == 1 ? L"" : L"s");
        choice = review_window(intro);
        for (int k = 0; k < changes; k++)
            if (review_ticked[k] && choice != REVIEW_NONE) applied++;
    }
    if (choice != REVIEW_NONE && applied) {
        BOOL break_at_end = to > from && (old[to - from - 1] == L'\r' || old[to - from - 1] == L'\n');
        wchar_t *program = applied == changes ? _wcsdup(answer) : with_ticked_changes(break_at_end);
        CHARRANGE replaced = {from, to};
        SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&replaced);
        SendMessageW(editor, EM_REPLACESEL, TRUE, (LPARAM)program);   /* (TRUE: Ctrl+Z undoes it) */
        colour_program();
        SendMessageW(editor, EM_SETSEL, 0, 0);
        SendMessageW(editor, EM_SCROLLCARET, 0, 0);
        free(program);
        if (applied < changes) {
            wchar_t said[400];
            swprintf(said, 400, L"\nApplied %d of %d changes; the others were left as they were. The program hasn't "
                     L"been checked with only some of them: read it, then press Run (F5), which checks and saves it. "
                     L"Ctrl+Z puts back what was there.\n", applied, changes);
            append_output(said, COLOUR_STUDIO, CFE_BOLD);
        } else if (fixing) {
            append_output(code == 0 ? L"\nThe fixed program is in the editor, not saved yet: read it, then press Run "
                                      L"(F5), which saves it. Ctrl+Z puts back what was there.\n"
                                    : L"\nThe best try, better than before, is in the editor, not saved, with the "
                                      L"problems above still in it. Ask again, saying more about what it should do, "
                                      L"or fix the rest yourself. Ctrl+Z puts back what was there.\n",
                          code == 0 ? COLOUR_STUDIO : COLOUR_MISTAKE, CFE_BOLD);
        } else {
            append_output(code == 0 ? L"\nThe program is in the editor. Nothing has run: read it, then press Run (F5) "
                                      L"when you're ready. Ctrl+Z puts back what was there.\n"
                                    : L"\nThe program is in the editor, with the mistakes above still in it. Nothing "
                                      L"has run. Fix them, or ask again. Ctrl+Z puts back what was there.\n",
                          code == 0 ? COLOUR_STUDIO : COLOUR_MISTAKE, CFE_BOLD);
        }
    } else if (changes) {
        append_output(fixing ? L"\nYou rejected the AI's changes: the program is as it was.\n"
                             : L"\nYou rejected the AI's program: nothing was put in the editor.\n",
                      COLOUR_STUDIO, CFE_BOLD);
    }
    test_review_choice = !changes ? L"unchanged" : choice == REVIEW_NONE || !applied ? L"none"
                         : applied < changes ? L"some" : L"all";
    test_review_applied = applied;
    test_review_changes = changes;
    SetFocus(editor);
    free(old);
    free(answer);
    if (test_ask_out[0]) write_test_ask_report(code);
}
