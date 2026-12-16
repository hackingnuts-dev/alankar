/* Alankar Studio for Windows: a small editor for Alankar programs, so nobody needs a terminal.
 *
 * Written in C on Windows' own parts only (user32, gdi32, comctl32, comdlg32, shell32, and the RichEdit control in
 * msftedit.dll), and compiled by the Zig that comes with Alankar (alankar/tools/studio.py): nothing to install,
 * no GPL code, a few hundred kilobytes, and it starts at once.
 *
 *   - the code area: line numbers, and colours for Alankar's words (keywords.h, made from the pattern table, so
 *     they are the compiler's own); Tab puts in 4 spaces, Enter keeps the line's indent (and moves in after ':');
 *   - Run (F5) saves the program and runs it with this Alankar ('alankar run'), with no console window; what it
 *     shows appears in the output panel, a mistake's 'Line N:' in red (double-click it to go to the line), and an
 *     Answer box sends typed answers to a program that asks. Stop (Shift+F5) ends it and everything it started;
 *   - tabs: each program in its own tab, with its own output and run (tabs.c, included below);
 *   - File: New tab, Open, Save, Save As, Close tab, Close other tabs; Examples: the five demos, copied to
 *     Documents\Alankar\Examples first, so the installed ones stay as they are;
 *   - AI: Ask AI (Ctrl+K) writes a program from a description, and Fix with AI (Ctrl+Shift+K) fixes the one in the
 *     editor, with an AI the person chooses; off until turned on in AI settings, and nothing it writes runs until
 *     Run is pressed, but for Fix with AI's test runs, said before Send (ask_ai.c, included below).
 *
 * Where it is: in a release's folder, beside python\ and examples\. An installed Alankar has a copy at its top
 * (beside 'current'), which the Start menu, the desktop and .alk files open: that copy starts the one in
 * versions\<current>\, so 'alankar upgrade' upgrades Studio too.
 *
 * For tests: alankar-studio.exe --test-run FILE OUT opens FILE, runs it, writes the output panel and what Studio
 * saw to OUT (UTF-8), and closes; --test-placeholders FILE OUT does the same with Run > Create placeholders.
 * --test-script SCRIPT OUT: see tabs.c.
 */

#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define COBJMACROS
#include <windows.h>
#include <commctrl.h>
#include <commdlg.h>
#include <richedit.h>
#include <richole.h>
#include <tom.h>
#include <shellapi.h>
#include <shlobj.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <wctype.h>

#include "keywords.h"   /* SENTENCE_WORDS, MATHS_WORDS, STUDIO_VERSION: made by alankar/tools/studio.py */

#define IDM_NEW 1001
#define IDM_OPEN 1002
#define IDM_SAVE 1003
#define IDM_SAVE_AS 1004
#define IDM_EXIT 1005
#define IDM_RUN 1101
#define IDM_STOP 1102
#define IDM_PLACEHOLDERS 1103
#define IDM_ABOUT 1201
#define IDM_EXAMPLE 2001          /* 2001..2005: the demos */
#define ID_EDITOR 3001
#define ID_OUTPUT 3002
#define ID_INPUT 3003
#define ID_RUN_BUTTON 3004
#define TIMER_COLOUR 1
#define TIMER_GUTTER 2
#define WM_APP_OUTPUT (WM_APP + 1)
#define WM_APP_DONE (WM_APP + 2)
#define WM_APP_ASKED (WM_APP + 6)   /* the program asked a question and now waits for an answer */
/* A program run by Studio writes this byte after a question, just before it waits (ALANKAR_ASK_SIGNAL, set below;
 * alankar/runtime/helpers.py). Studio takes it out of what it shows. */
#define ASK_SIGNAL '\x05'
/* A program being debugged starts each of its debugger's lines with this byte (debugger.c), up to the line's end. */
#define DEBUG_MARK '\x01'
#define WM_APP_DEBUG (WM_APP + 7)   /* one such line, for tab w */

/* Colours: the logo's, darkened enough to read on white */
#define COLOUR_TEXT RGB(0x1F, 0x23, 0x28)
#define COLOUR_SENTENCE RGB(0x1D, 0x4E, 0xD8)
#define COLOUR_MATHS RGB(0x7C, 0x3A, 0xED)
#define COLOUR_QUOTED RGB(0x15, 0x80, 0x3D)
#define COLOUR_NUMBER RGB(0xC2, 0x41, 0x0C)
#define COLOUR_NOTE RGB(0x6B, 0x72, 0x80)
#define COLOUR_MISTAKE RGB(0xB9, 0x1C, 0x1C)
#define COLOUR_STUDIO RGB(0x25, 0x63, 0xEB)
#define COLOUR_ANSWER RGB(0x0E, 0x74, 0x90)
#define COLOUR_WAITING RGB(0xCF, 0xFA, 0xFE)   /* the Answer row while the program waits for an answer */
#define COLOUR_BAR RGB(0x16, 0x12, 0x3F)
#define COLOUR_RUN RGB(0x2F, 0x6B, 0xFF)
#define COLOUR_STOP RGB(0xE1, 0x1D, 0x48)

typedef struct {
    const wchar_t *title;      /* in the Examples menu */
    const wchar_t *folder;     /* under examples\demos ("" for a demo that is one file there) */
    const wchar_t *file;       /* the program */
} Example;

static const Example EXAMPLES[] = {
    {L"A desktop app: split a bill between friends", L"", L"desktop_app.alk"},
    {L"A website: a guestbook", L"website", L"website.alk"},
    {L"Speed: counting primes, against C++", L"speed", L"speed.alk"},
    {L"A 3D model: a phone stand for 3D printing", L"", L"model_3d.alk"},
    {L"AI: a network learns to read handwriting", L"", L"gpu_ai.alk"},
};
#define EXAMPLE_COUNT (sizeof EXAMPLES / sizeof EXAMPLES[0])

static HINSTANCE instance;
static HWND window, editor, gutter, output, input, run_button, debug_button;
static HFONT ui_font, title_font, button_font, gutter_font;
static HICON big_icon;
static HACCEL accelerators;
static UINT dpi = 96;
static wchar_t own_folder[MAX_PATH];     /* the folder this .exe is in */
static wchar_t file_path[MAX_PATH];      /* the program open, "" for a new one */
static int error_line;                   /* the first line with a mistake, from the last run (0: none) */
static int keywords_coloured;            /* (for tests) sentence words coloured the last time */
static ITextDocument *tom;               /* to keep colouring out of Undo */
static WNDPROC editor_proc, output_proc, input_proc;

/* the running program */
static HANDLE job, process, child_out, child_in, reader;
static ULONGLONG run_started;
static wchar_t times_path[MAX_PATH];     /* where 'alankar run' writes how long building and running took */
static BOOL stopping;
static BOOL making_placeholders;         /* what runs is 'alankar assets missing', not the program */

/* A game's missing pictures and sounds: when a run says one "isn't in your game's folder", the Output's row shows
 * the button "Create the missing pictures and sounds" (for that tab), which makes them as Run > Create placeholders
 * does (stopping the game first, if it still runs). */
#define ID_MAKE_MISSING 1121
#define MISSING_SIGN L"isn't in your game's folder"
#define MISSING_TEXT L"Create the missing pictures and sounds"
static HWND missing_button;
static BOOL files_missing;               /* this tab's last run said a picture or sound is missing */
static BOOL placeholders_after;          /* the button was pressed while the game ran: make them when it stops */
static void show_missing(BOOL missing);
static void make_placeholders(void);

/* --test-run (or --test-placeholders: Run > Create placeholders), and --test-answer TEXT (typed into the Answer box
 * each time the program asks) */
static wchar_t test_out[MAX_PATH], test_answer[256];
static BOOL test_placeholders;
static int times_asked, times_answer_focused;   /* (for tests) questions asked, and the Answer box focused for them */
static BOOL waiting_for_answer;                 /* the program waits for an answer: the Answer row is highlighted */
static void show_waiting(BOOL waiting);
static void program_asked(void);

/* Tabs (tabs.c): the globals above are the current tab's. tab_id: the tab they belong to (a run's output comes back
 * marked with it); in_background: they are another tab's for a moment, so nothing moves the focus or the title. */
static int tab_id;
static BOOL in_background;
static HWND tab_bar;
static wchar_t test_script_out[MAX_PATH];   /* --test-script: where its reports go */
static int test_save_answer;                /* (a script's answer to "save the changes?") */
static int test_missing_answer;             /* (a script's answer to Fix with AI's "create the missing files?") */
static wchar_t script_log[4096];
static void lay_out(void);
static BOOL open_in_tab(const wchar_t *path);

/* What a reader thread needs: the pipe to read, the process, and the tab it is for. */
typedef struct {
    HANDLE out, process;
    int id;
    BOOL debugging;   /* a debug run: its DEBUG_MARK lines go to the debugger */
} Reading;

static BOOL run_is_debug;   /* (set by debugger.c while it starts a debug run) */

static Reading *reading(HANDLE out, HANDLE process)
{
    Reading *r = malloc(sizeof(Reading));
    r->out = out;
    r->process = process;
    r->id = tab_id;
    r->debugging = run_is_debug;
    return r;
}

static int scale(int points) { return MulDiv(points, (int)dpi, 96); }

/* ---- small helpers ---------------------------------------------------------------------------------------------- */

static wchar_t *utf8_to_wide(const char *bytes, int length)
{
    int n = MultiByteToWideChar(CP_UTF8, 0, bytes, length, NULL, 0);
    wchar_t *text = malloc(((size_t)n + 1) * sizeof(wchar_t));
    MultiByteToWideChar(CP_UTF8, 0, bytes, length, text, n);
    text[n] = 0;
    return text;
}

static char *wide_to_utf8(const wchar_t *text, int *length)
{
    int n = WideCharToMultiByte(CP_UTF8, 0, text, -1, NULL, 0, NULL, NULL);
    char *bytes = malloc((size_t)n);
    WideCharToMultiByte(CP_UTF8, 0, text, -1, bytes, n, NULL, NULL);
    if (length) *length = n - 1;
    return bytes;
}

static const wchar_t *file_name(const wchar_t *path)
{
    const wchar_t *slash = wcsrchr(path, L'\\');
    return slash ? slash + 1 : path;
}

static BOOL exists(const wchar_t *path) { return GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES; }

static int text_length(HWND control)
{
    GETTEXTLENGTHEX how = {GTL_DEFAULT | GTL_NUMCHARS, 1200};
    return (int)SendMessageW(control, EM_GETTEXTLENGTHEX, (WPARAM)&how, 0);
}

/* The control's text: with '\r' between lines (as the control counts characters), or "\r\n" (for files). */
static wchar_t *get_text(HWND control, BOOL crlf)
{
    int n = text_length(control) * (crlf ? 2 : 1) + 1;
    wchar_t *text = malloc((size_t)n * sizeof(wchar_t));
    GETTEXTEX how = {(DWORD)n * sizeof(wchar_t), crlf ? GT_USECRLF : GT_DEFAULT, 1200, NULL, NULL};
    LRESULT got = SendMessageW(control, EM_GETTEXTEX, (WPARAM)&how, (LPARAM)text);
    text[got] = 0;
    return text;
}

static void set_format(HWND control, LONG start, LONG end, COLORREF colour, DWORD effects)
{
    CHARRANGE range = {start, end};
    CHARFORMAT2W format = {0};
    format.cbSize = sizeof format;
    format.dwMask = CFM_COLOR | CFM_BOLD | CFM_ITALIC;
    format.dwEffects = effects;
    format.crTextColor = colour;
    SendMessageW(control, EM_EXSETSEL, 0, (LPARAM)&range);
    SendMessageW(control, EM_SETCHARFORMAT, SCF_SELECTION, (LPARAM)&format);
}

static void set_font(HWND control, const wchar_t *face, int points)
{
    CHARFORMAT2W format = {0};
    format.cbSize = sizeof format;
    format.dwMask = CFM_FACE | CFM_SIZE | CFM_COLOR | CFM_BOLD | CFM_ITALIC;
    format.yHeight = points * 20;
    format.crTextColor = COLOUR_TEXT;
    wcscpy_s(format.szFaceName, LF_FACESIZE, face);
    SendMessageW(control, EM_SETCHARFORMAT, SCF_ALL, (LPARAM)&format);
    SendMessageW(control, EM_SETCHARFORMAT, SCF_DEFAULT, (LPARAM)&format);
}

/* ---- colouring --------------------------------------------------------------------------------------------------- */

static BOOL in_list(const wchar_t *const *list, const wchar_t *word, int length)
{
    for (; *list; list++)
        if ((int)wcslen(*list) == length && _wcsnicmp(*list, word, (size_t)length) == 0) return TRUE;
    return FALSE;
}

static BOOL is_letter(wchar_t c) { return iswalpha(c) || c == L'\'' || c == L'-' || c == L'_'; }

/* Colour the whole program again: a line's first word when a sentence starts with it, maths words, quoted text,
 * numbers, and notes. Kept out of Undo, and the view and selection stay where they were. */
static void colour_program(void)
{
    int length = text_length(editor);
    if (length > 400000) return;   /* (a file this big is shown plain) */
    wchar_t *text = get_text(editor, FALSE);
    CHARRANGE selection;
    POINT scroll;
    SendMessageW(editor, EM_EXGETSEL, 0, (LPARAM)&selection);
    SendMessageW(editor, EM_GETSCROLLPOS, 0, (LPARAM)&scroll);
    LRESULT mask = SendMessageW(editor, EM_SETEVENTMASK, 0, 0);
    LRESULT changed = SendMessageW(editor, EM_GETMODIFY, 0, 0);   /* (colours aren't a change to the program) */
    SendMessageW(editor, WM_SETREDRAW, FALSE, 0);
    if (tom) ITextDocument_Undo(tom, tomSuspend, NULL);

    set_format(editor, 0, -1, COLOUR_TEXT, 0);
    keywords_coloured = 0;
    int i = 0;
    while (i < length) {
        int line_start = i, line_end = i;
        while (line_end < length && text[line_end] != L'\r') line_end++;
        int j = line_start;
        while (j < line_end && (text[j] == L' ' || text[j] == L'\t')) j++;
        if (line_end - j >= 5 && _wcsnicmp(text + j, L"note:", 5) == 0) {
            set_format(editor, j, line_end, COLOUR_NOTE, CFE_ITALIC);
        } else {
            BOOL first = TRUE;
            while (j < line_end) {
                wchar_t c = text[j];
                if (c == L'"') {
                    int k = j + 1;
                    while (k < line_end && text[k] != L'"') k++;
                    if (k < line_end) k++;
                    set_format(editor, j, k, COLOUR_QUOTED, 0);
                    j = k;
                    first = FALSE;
                } else if (iswdigit(c) && (j == line_start || !is_letter(text[j - 1]))) {
                    int k = j;
                    while (k < line_end && (iswdigit(text[k]) || ((text[k] == L'.' || text[k] == L',')
                                                                  && k + 1 < line_end && iswdigit(text[k + 1]))))
                        k++;
                    set_format(editor, j, k, COLOUR_NUMBER, 0);
                    j = k;
                    first = FALSE;
                } else if (is_letter(c)) {
                    int k = j;
                    while (k < line_end && is_letter(text[k])) k++;
                    int n = k - j;
                    /* (a possessive is the name: "student's" is not a word of the language) */
                    if (first && in_list(SENTENCE_WORDS, text + j, n)) {
                        set_format(editor, j, k, COLOUR_SENTENCE, CFE_BOLD);
                        keywords_coloured++;
                    } else if (in_list(MATHS_WORDS, text + j, n)) {
                        set_format(editor, j, k, COLOUR_MATHS, 0);
                    }
                    j = k;
                    first = FALSE;
                } else {
                    j++;
                }
            }
        }
        i = line_end + 1;
    }

    if (tom) ITextDocument_Undo(tom, tomResume, NULL);
    SendMessageW(editor, EM_SETMODIFY, (WPARAM)changed, 0);
    SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&selection);
    SendMessageW(editor, EM_SETSCROLLPOS, 0, (LPARAM)&scroll);
    SendMessageW(editor, WM_SETREDRAW, TRUE, 0);
    SendMessageW(editor, EM_SETEVENTMASK, 0, mask);
    InvalidateRect(editor, NULL, TRUE);
    InvalidateRect(gutter, NULL, TRUE);
    free(text);
}

/* ---- the window's title and the file ----------------------------------------------------------------------------- */

static void show_title(void)
{
    if (tab_bar) InvalidateRect(tab_bar, NULL, FALSE);   /* (the tab's dot: changes not saved) */
    if (in_background) return;
    wchar_t title[MAX_PATH + 64];
    BOOL changed = (BOOL)SendMessageW(editor, EM_GETMODIFY, 0, 0);
    swprintf(title, MAX_PATH + 64, L"%ls%ls - Alankar Studio", changed ? L"*" : L"",
             file_path[0] ? file_name(file_path) : L"New program");
    SetWindowTextW(window, title);
    RECT bar = {0, 0, 100000, scale(64)};
    InvalidateRect(window, &bar, TRUE);
}

static BOOL write_program(const wchar_t *path)
{
    wchar_t *text = get_text(editor, TRUE);
    int length;
    char *bytes = wide_to_utf8(text, &length);
    free(text);
    HANDLE f = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    DWORD written = 0;
    BOOL ok = f != INVALID_HANDLE_VALUE && WriteFile(f, bytes, (DWORD)length, &written, NULL)
              && written == (DWORD)length;
    if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
    free(bytes);
    if (!ok) {
        wchar_t message[MAX_PATH + 100];
        swprintf(message, MAX_PATH + 100, L"%ls couldn't be saved. Is the folder one you can write in?", path);
        MessageBoxW(window, message, L"Alankar Studio", MB_ICONWARNING);
        return FALSE;
    }
    wcscpy_s(file_path, MAX_PATH, path);
    SendMessageW(editor, EM_SETMODIFY, FALSE, 0);
    show_title();
    return TRUE;
}

static void documents_folder(wchar_t *folder, const wchar_t *below)
{
    PWSTR documents = NULL;
    folder[0] = 0;
    if (SHGetKnownFolderPath(&FOLDERID_Documents, 0, NULL, &documents) == S_OK) {
        swprintf(folder, MAX_PATH, L"%ls\\Alankar%ls%ls", documents, below[0] ? L"\\" : L"", below);
        CoTaskMemFree(documents);
        SHCreateDirectoryExW(NULL, folder, NULL);
    }
}

static BOOL save_as(void)
{
    wchar_t path[MAX_PATH], folder[MAX_PATH];
    wcscpy_s(path, MAX_PATH, file_path[0] ? file_name(file_path) : L"my_program.alk");
    documents_folder(folder, L"");
    OPENFILENAMEW how = {0};
    how.lStructSize = sizeof how;
    how.hwndOwner = window;
    how.lpstrFilter = L"Alankar programs (*.alk)\0*.alk\0All files\0*.*\0";
    how.lpstrFile = path;
    how.nMaxFile = MAX_PATH;
    how.lpstrInitialDir = file_path[0] ? NULL : folder;
    how.lpstrDefExt = L"alk";
    how.Flags = OFN_OVERWRITEPROMPT | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
    if (!GetSaveFileNameW(&how)) return FALSE;
    return write_program(path);
}

static BOOL save(void) { return file_path[0] ? write_program(file_path) : save_as(); }

/* Before the program is replaced or Studio closes: save it, if it was changed and the person wants to. */
static BOOL may_leave(void)
{
    if (!SendMessageW(editor, EM_GETMODIFY, 0, 0)) return TRUE;
    wchar_t question[MAX_PATH + 64];
    swprintf(question, MAX_PATH + 64, L"Save the changes to %ls?", file_path[0] ? file_name(file_path)
                                                                              : L"the new program");
    int answer;
    if (test_script_out[0]) {   /* (a test script answers as it was told to, and the report says it was asked) */
        answer = test_save_answer ? test_save_answer : IDNO;
        size_t at = wcslen(script_log);
        swprintf(script_log + at, 4096 - at, L"[asked to save %ls: %ls] ", file_path[0] ? file_name(file_path)
                 : L"the new program", answer == IDYES ? L"yes" : answer == IDNO ? L"no" : L"cancel");
    } else {
        answer = MessageBoxW(window, question, L"Alankar Studio", MB_YESNOCANCEL | MB_ICONQUESTION);
    }
    if (answer == IDCANCEL) return FALSE;
    return answer == IDNO || save();
}

static void clear_output(void);

static BOOL open_program(const wchar_t *path)
{
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) {
        wchar_t message[MAX_PATH + 64];
        swprintf(message, MAX_PATH + 64, L"%ls couldn't be opened.", path);
        MessageBoxW(window, message, L"Alankar Studio", MB_ICONWARNING);
        return FALSE;
    }
    DWORD size = GetFileSize(f, NULL), got = 0;
    char *bytes = malloc((size_t)size + 1);
    ReadFile(f, bytes, size, &got, NULL);
    CloseHandle(f);
    char *start = bytes;
    if (got >= 3 && (unsigned char)bytes[0] == 0xEF && (unsigned char)bytes[1] == 0xBB
        && (unsigned char)bytes[2] == 0xBF) {
        start += 3;
        got -= 3;
    }
    wchar_t *text = utf8_to_wide(start, (int)got);
    free(bytes);
    SETTEXTEX how = {ST_DEFAULT, 1200};
    SendMessageW(editor, EM_SETTEXTEX, (WPARAM)&how, (LPARAM)text);
    free(text);
    GetFullPathNameW(path, MAX_PATH, file_path, NULL);
    SendMessageW(editor, EM_SETMODIFY, FALSE, 0);
    SendMessageW(editor, EM_EMPTYUNDOBUFFER, 0, 0);
    error_line = 0;
    colour_program();
    clear_output();
    show_title();
    return TRUE;
}

static void new_program(BOOL ask)
{
    if (ask && !may_leave()) return;
    SETTEXTEX how = {ST_DEFAULT, 1200};
    SendMessageW(editor, EM_SETTEXTEX, (WPARAM)&how, (LPARAM)L"show \"Hello from Alankar\"\r");
    file_path[0] = 0;
    error_line = 0;
    SendMessageW(editor, EM_SETMODIFY, FALSE, 0);
    SendMessageW(editor, EM_EMPTYUNDOBUFFER, 0, 0);
    colour_program();
    clear_output();
    show_title();
}

static void open_dialog(void)   /* (in a tab of its own: see open_in_tab) */
{
    wchar_t path[MAX_PATH] = L"", folder[MAX_PATH];
    documents_folder(folder, L"");
    OPENFILENAMEW how = {0};
    how.lStructSize = sizeof how;
    how.hwndOwner = window;
    how.lpstrFilter = L"Alankar programs (*.alk)\0*.alk\0All files\0*.*\0";
    how.lpstrFile = path;
    how.nMaxFile = MAX_PATH;
    how.lpstrInitialDir = folder;
    how.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
    if (GetOpenFileNameW(&how)) open_in_tab(path);
}

/* Copy a demo's files (and folders) to Documents\Alankar\Examples\<name>, if they aren't there yet. */
static void copy_folder(const wchar_t *from, const wchar_t *to)
{
    wchar_t pattern[MAX_PATH];
    WIN32_FIND_DATAW found;
    SHCreateDirectoryExW(NULL, to, NULL);
    swprintf(pattern, MAX_PATH, L"%ls\\*", from);
    HANDLE search = FindFirstFileW(pattern, &found);
    if (search == INVALID_HANDLE_VALUE) return;
    do {
        if (!wcscmp(found.cFileName, L".") || !wcscmp(found.cFileName, L"..")) continue;
        wchar_t a[MAX_PATH], b[MAX_PATH];
        swprintf(a, MAX_PATH, L"%ls\\%ls", from, found.cFileName);
        swprintf(b, MAX_PATH, L"%ls\\%ls", to, found.cFileName);
        if (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) copy_folder(a, b);
        else CopyFileW(a, b, TRUE);   /* (TRUE: one the person has changed is kept) */
    } while (FindNextFileW(search, &found));
    FindClose(search);
}

static void open_example(int which)
{
    const Example *e = &EXAMPLES[which];
    wchar_t demos[MAX_PATH], from[MAX_PATH], to[MAX_PATH], name[64], program[MAX_PATH];
    swprintf(demos, MAX_PATH, L"%ls\\examples\\demos", own_folder);
    wcscpy_s(name, 64, e->folder[0] ? e->folder : e->file);
    wchar_t *dot = wcsrchr(name, L'.');
    if (dot) *dot = 0;
    documents_folder(to, L"Examples");
    wcscat_s(to, MAX_PATH, L"\\");
    wcscat_s(to, MAX_PATH, name);
    if (e->folder[0]) {
        swprintf(from, MAX_PATH, L"%ls\\%ls", demos, e->folder);
        copy_folder(from, to);
    } else {
        SHCreateDirectoryExW(NULL, to, NULL);
        swprintf(from, MAX_PATH, L"%ls\\%ls", demos, e->file);
        swprintf(program, MAX_PATH, L"%ls\\%ls", to, e->file);
        CopyFileW(from, program, TRUE);
    }
    swprintf(program, MAX_PATH, L"%ls\\%ls", to, e->file);
    if (!exists(program)) {
        wchar_t message[MAX_PATH * 2];
        swprintf(message, MAX_PATH * 2, L"The example isn't here: %ls", from);
        MessageBoxW(window, message, L"Alankar Studio", MB_ICONWARNING);
        return;
    }
    open_in_tab(program);   /* (a tab of its own, unless this one is an untouched new program) */
}

/* ---- the output panel -------------------------------------------------------------------------------------------- */

static void append_output(const wchar_t *text, COLORREF colour, DWORD effects)
{
    /* (one line end: the control counts "\r" as one character) */
    size_t n = wcslen(text);
    wchar_t *plain = malloc((n + 1) * sizeof(wchar_t));
    size_t k = 0;
    for (size_t i = 0; i < n; i++) {
        if (text[i] == L'\r' && i + 1 < n && text[i + 1] == L'\n') continue;
        plain[k++] = text[i] == L'\n' ? L'\r' : text[i];
    }
    plain[k] = 0;
    int end = text_length(output);
    SendMessageW(output, EM_SETREADONLY, FALSE, 0);
    set_format(output, end, end, colour, effects);
    SendMessageW(output, EM_REPLACESEL, FALSE, (LPARAM)plain);
    SendMessageW(output, EM_SETREADONLY, TRUE, 0);
    SendMessageW(output, WM_VSCROLL, SB_BOTTOM, 0);
    free(plain);
}

static void clear_output(void)
{
    SendMessageW(output, EM_SETREADONLY, FALSE, 0);
    SETTEXTEX how = {ST_DEFAULT, 1200};
    SendMessageW(output, EM_SETTEXTEX, (WPARAM)&how, (LPARAM)L"");
    SendMessageW(output, EM_SETREADONLY, TRUE, 0);
}

/* The number after "Line " at a line's start ("Line 3: ..."), or 0. */
static int mistake_line(const wchar_t *line)
{
    while (*line == L' ') line++;
    if (wcsncmp(line, L"Line ", 5)) return 0;
    wchar_t *end;
    long n = wcstol(line + 5, &end, 10);
    return (n > 0 && (*end == L':' || *end == L',')) ? (int)n : 0;
}

/* Colour the output's mistakes red; gives how many, and the first one's line in the program. */
static int colour_mistakes(int *first)
{
    wchar_t *text = get_text(output, FALSE);
    int length = (int)wcslen(text), count = 0, i = 0;
    *first = 0;
    LRESULT mask = SendMessageW(output, EM_SETEVENTMASK, 0, 0);
    while (i < length) {
        int end = i;
        while (end < length && text[end] != L'\r') end++;
        wchar_t keep = text[end];
        text[end] = 0;
        int n = mistake_line(text + i);
        text[end] = keep;
        if (n) {
            set_format(output, i, end, COLOUR_MISTAKE, 0);
            if (!*first) *first = n;
            count++;
        }
        i = end + 1;
    }
    SendMessageW(output, EM_SETEVENTMASK, 0, mask);
    free(text);
    return count;
}

static void go_to_line(int line)
{
    LRESULT start = SendMessageW(editor, EM_LINEINDEX, (WPARAM)(line - 1), 0);
    if (start < 0) return;
    LRESULT length = SendMessageW(editor, EM_LINELENGTH, (WPARAM)start, 0);
    CHARRANGE range = {(LONG)start, (LONG)(start + length)};
    SendMessageW(editor, EM_EXSETSEL, 0, (LPARAM)&range);
    SendMessageW(editor, EM_SCROLLCARET, 0, 0);
    if (!in_background) SetFocus(editor);
    InvalidateRect(gutter, NULL, TRUE);
}

/* ---- running the program ----------------------------------------------------------------------------------------- */

static void set_running(BOOL running)
{
    EnableWindow(input, running);
    if (in_background) return;   /* (the Run button is the current tab's) */
    EnableWindow(debug_button, !running);
    SetWindowTextW(run_button, running ? L"\x25A0  Stop" : L"\x25B6  Run   (F5)");
    InvalidateRect(run_button, NULL, TRUE);
}

static DWORD WINAPI read_output(LPVOID given)
{
    Reading *r = given;   /* (its own copy of the pipe and process: the tab's globals change when tabs do) */
    char buffer[4096 + 4];
    int kept = 0;   /* bytes of a character cut in two, kept for the next read */
    char *mark = r->debugging ? malloc(65536) : NULL;   /* a debugger line, as it comes (debug runs only) */
    int mark_length = -1;   /* -1: not in one */
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(r->out, buffer + kept, 4096, &got, NULL) || got == 0) break;
        int n = kept + (int)got, whole = n;
        /* (don't cut a UTF-8 character: keep its first bytes until the rest comes) */
        int back = 0;
        while (back < 3 && back < n && ((unsigned char)buffer[n - 1 - back] & 0xC0) == 0x80) back++;
        if (back < n) {
            unsigned char lead = (unsigned char)buffer[n - 1 - back];
            int needs = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
            if (needs > back + 1) whole = n - back - 1;
        }
        /* (the ask signal: show what comes before it, then say the program waits; one byte, so never cut in two) */
        /* (a debug run: a DEBUG_MARK, anywhere, starts a debugger line, to the line's end: kept apart) */
        int from = 0;
        for (int i = 0; i < whole; i++) {
            if (mark_length >= 0) {
                if (buffer[i] == '\n') {
                    PostMessageW(window, WM_APP_DEBUG, (WPARAM)r->id, (LPARAM)utf8_to_wide(mark, mark_length));
                    mark_length = -1;
                    from = i + 1;
                } else if (buffer[i] != '\r' && mark_length < 65535) {
                    mark[mark_length++] = buffer[i];
                }
                continue;
            }
            if (buffer[i] != ASK_SIGNAL && !(mark && buffer[i] == DEBUG_MARK)) continue;
            if (i > from) PostMessageW(window, WM_APP_OUTPUT, (WPARAM)r->id, (LPARAM)utf8_to_wide(buffer + from, i - from));
            if (buffer[i] == ASK_SIGNAL) PostMessageW(window, WM_APP_ASKED, (WPARAM)r->id, 0);
            else mark_length = 0;
            from = i + 1;
        }
        if (mark_length < 0 && whole > from)
            PostMessageW(window, WM_APP_OUTPUT, (WPARAM)r->id, (LPARAM)utf8_to_wide(buffer + from, whole - from));
        kept = n - whole;
        memmove(buffer, buffer + whole, (size_t)kept);
    }
    WaitForSingleObject(r->process, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(r->process, &code);
    PostMessageW(window, WM_APP_DONE, code, (LPARAM)r->id);
    free(mark);
    free(r);
    return 0;
}

/* The Python that runs Alankar: this release's own (beside Studio), or ALANKAR_STUDIO_PYTHON (for tests). */
static BOOL alankar_python(wchar_t *python)
{
    if (GetEnvironmentVariableW(L"ALANKAR_STUDIO_PYTHON", python, MAX_PATH) && exists(python)) return TRUE;
    swprintf(python, MAX_PATH, L"%ls\\python\\python.exe", own_folder);
    return exists(python);
}

#include "ask_ai.c"     /* Ask AI: AI settings, and asking for a program (off until it is turned on) */
#include "debugger.c"   /* the debugger: breakpoints, Step and Continue, every name's value, each line explained */
#include "tabs.c"       /* tabs: several programs open, each with its own file, output and run */

static void start_alankar(const wchar_t *doing, const wchar_t *words);
static void stop_program(void);

static void run_program(void)
{
    if (process || ai_process) return;   /* (never while the AI is writing: Run is pressed afterwards) */
    if (!save()) return;
    hide_debug_panel();
    programs_run++;
    /* (Alankar writes how long building and running took to times_path: shown when the program finishes) */
    wchar_t temp[MAX_PATH], words[MAX_PATH + 64];
    GetTempPathW(MAX_PATH, temp);
    swprintf(times_path, MAX_PATH, L"%lsalankar-studio-times-%lu-%d.txt", temp, GetCurrentProcessId(), tab_id);
    DeleteFileW(times_path);
    swprintf(words, MAX_PATH + 64, L"run --times-file \"%ls\"", times_path);
    making_placeholders = FALSE;
    start_alankar(L"Running", words);
}

/* Run > Create placeholders: 'alankar assets missing' makes a placeholder for each sound and picture the program
 * uses that isn't there (each one new: a file that is there is never changed), and says what it made. */
static void make_placeholders(void)
{
    if (ai_process) return;
    if (process) {   /* (the button, pressed while the game still runs: it is stopped, then they are made) */
        placeholders_after = TRUE;
        stop_program();
        return;
    }
    if (!save()) return;
    times_path[0] = 0;
    making_placeholders = TRUE;
    start_alankar(L"Making placeholders for the files used by", L"assets missing");
}

/* Run this Alankar ('python -m alankar WORDS FILE') in the program's folder, its output in the output panel. */
static void start_alankar(const wchar_t *doing, const wchar_t *words)
{
    wchar_t python[MAX_PATH];
    clear_output();
    show_missing(FALSE);
    error_line = 0;
    InvalidateRect(gutter, NULL, TRUE);
    if (!alankar_python(python)) {
        append_output(L"Alankar isn't beside Studio (python\\python.exe), so programs can't be run. "
                      L"Install Alankar again to put it back.\n", COLOUR_MISTAKE, 0);
        return;
    }
    wchar_t message[MAX_PATH + 80], folder[MAX_PATH], command[MAX_PATH * 4];
    swprintf(message, MAX_PATH + 80, L"%ls %ls ...\n", doing, file_name(file_path));
    append_output(message, COLOUR_STUDIO, CFE_BOLD);
    wcscpy_s(folder, MAX_PATH, file_path);
    *wcsrchr(folder, L'\\') = 0;
    swprintf(command, MAX_PATH * 4, L"\"%ls\" -E -s -X utf8 -m alankar %ls \"%ls\"", python, words, file_path);

    SECURITY_ATTRIBUTES inherit = {sizeof inherit, NULL, TRUE};
    HANDLE out_read, out_write, in_read, in_write;
    CreatePipe(&out_read, &out_write, &inherit, 0);
    CreatePipe(&in_read, &in_write, &inherit, 0);
    SetHandleInformation(out_read, HANDLE_FLAG_INHERIT, 0);
    SetHandleInformation(in_write, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW start = {0};
    start.cb = sizeof start;
    start.dwFlags = STARTF_USESTDHANDLES;
    start.hStdInput = in_read;
    start.hStdOutput = out_write;
    start.hStdError = out_write;
    PROCESS_INFORMATION started;
    job = CreateJobObjectW(NULL, NULL);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits = {0};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limits, sizeof limits);
    BOOL ok = CreateProcessW(NULL, command, NULL, NULL, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED
                             | CREATE_UNICODE_ENVIRONMENT, NULL, folder, &start, &started);
    CloseHandle(out_write);
    CloseHandle(in_read);
    if (!ok) {
        CloseHandle(out_read);
        CloseHandle(in_write);
        CloseHandle(job);
        job = NULL;
        append_output(L"Alankar couldn't be started.\n", COLOUR_MISTAKE, 0);
        return;
    }
    AssignProcessToJobObject(job, started.hProcess);
    ResumeThread(started.hThread);
    CloseHandle(started.hThread);
    process = started.hProcess;
    child_out = out_read;
    child_in = in_write;
    stopping = FALSE;
    run_started = GetTickCount64();
    reader = CreateThread(NULL, 0, read_output, reading(out_read, started.hProcess), 0, NULL);
    set_running(TRUE);
}

static void stop_program(void)
{
    if (!process) return;
    stopping = TRUE;
    TerminateJobObject(job, 1);
}

/* How long building and running took, from what 'alankar run' wrote ("built=S" and "ran=S" lines); FALSE when it
 * wrote nothing (a mistake stopped the build, or the program was stopped). */
static BOOL read_times(double *built, double *ran)
{
    HANDLE f = CreateFileW(times_path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return FALSE;
    char text[128] = {0};
    DWORD got = 0;
    ReadFile(f, text, sizeof text - 1, &got, NULL);
    CloseHandle(f);
    DeleteFileW(times_path);
    const char *b = strstr(text, "built="), *r = strstr(text, "ran=");
    if (!b || !r) return FALSE;
    *built = atof(b + 6);
    *ran = atof(r + 4);
    return TRUE;
}

/* A time to read at a glance: "0.13 s" under 10 seconds, "14.5 s" above. */
static void seconds_text(wchar_t *text, size_t size, double seconds)
{
    swprintf(text, size, seconds < 10 ? L"%.2f s" : L"%.1f s", seconds);
}

/* (for tests) the output's lines that reach past the panel's right edge, where they can't be read */
static int lines_cut_off(void)
{
    RECT area;
    GetClientRect(output, &area);
    int cut = 0;
    LRESULT lines = SendMessageW(output, EM_GETLINECOUNT, 0, 0);
    for (LRESULT i = 0; i < lines; i++) {
        LRESULT start = SendMessageW(output, EM_LINEINDEX, (WPARAM)i, 0);
        LRESULT length = SendMessageW(output, EM_LINELENGTH, (WPARAM)start, 0);
        if (start < 0 || length <= 0) continue;
        POINTL at;
        SendMessageW(output, EM_POSFROMCHAR, (WPARAM)&at, start + length - 1);
        if (at.x > area.right - scale(4)) cut++;
    }
    return cut;
}

static void program_done(DWORD code)
{
    WaitForSingleObject(reader, INFINITE);
    CloseHandle(reader);
    CloseHandle(process);
    CloseHandle(child_out);
    CloseHandle(child_in);
    CloseHandle(job);
    reader = process = child_out = child_in = job = NULL;
    HWND had_focus = GetFocus();
    set_running(FALSE);
    show_waiting(FALSE);
    /* (the Answer box is turned off now: the cursor goes back to the code, or the keyboard would do nothing) */
    if (!in_background && (had_focus == input || !GetFocus())) SetFocus(editor);

    int first, mistakes = colour_mistakes(&first);
    wchar_t message[200], built_text[32], ran_text[32];
    double seconds = (double)(GetTickCount64() - run_started) / 1000.0, built = 0, ran = 0;
    BOOL timed = read_times(&built, &ran);
    if (stopping) {
        append_output(L"\nStopped.\n", COLOUR_STUDIO, CFE_BOLD);
    } else if (making_placeholders) {
        append_output(code == 0 ? L"\nDone. Press Run to try the game with them; replace each with your own file "
                                  L"when you have it.\n"
                                : L"\nThe placeholders couldn't all be made: see above.\n",
                      code == 0 ? COLOUR_STUDIO : COLOUR_MISTAKE, CFE_BOLD);
    } else if (code == 0 && timed) {
        /* building and running apart: a program's own speed is the second ("Built in 0.22 s · Ran in 0.14 s") */
        seconds_text(built_text, 32, built);
        seconds_text(ran_text, 32, ran);
        swprintf(message, 200, L"\nBuilt in %ls \x00B7 Ran in %ls\n", built_text, ran_text);
        append_output(message, COLOUR_STUDIO, CFE_BOLD);
    } else if (code == 0) {
        swprintf(message, 200, L"\nFinished in %.1f seconds.\n", seconds);
        append_output(message, COLOUR_STUDIO, CFE_BOLD);
    } else if (mistakes) {
        swprintf(message, 200, L"\n%d mistake%ls to fix, the first on line %d: double-click a red line to go to "
                 L"it.\n", mistakes, mistakes == 1 ? L"" : L"s", first);
        append_output(message, COLOUR_MISTAKE, CFE_BOLD);
        error_line = first;
        go_to_line(first);
    } else {
        swprintf(message, 200, L"\nThe program ended with exit code %lu.\n", (unsigned long)code);
        append_output(message, COLOUR_MISTAKE, CFE_BOLD);
    }
    debug_ended(code != 0 ? mistakes : 0, first);   /* (a debug run: the code can be changed again) */
    InvalidateRect(gutter, NULL, TRUE);
    if (!making_placeholders) {   /* (the whole output, in case the words came in two pieces) */
        wchar_t *all = get_text(output, FALSE);
        if (wcsstr(all, MISSING_SIGN)) show_missing(TRUE);
        free(all);
    }

    if (test_out[0]) {   /* --test-run: what Studio saw, then close */
        wchar_t *shown = get_text(output, FALSE);
        wchar_t *report = malloc((wcslen(shown) + 300) * sizeof(wchar_t));
        swprintf(report, wcslen(shown) + 300, L"%ls\nexit=%lu\nmistakes=%d\nerror_line=%d\nkeywords_coloured=%d\n"
                 L"lines_shown=%d\nlines_cut_off=%d\nasked=%d\nanswer_focused=%d\nmissing_button=%d\n", shown,
                 (unsigned long)code, mistakes, error_line, keywords_coloured,
                 (int)SendMessageW(output, EM_GETLINECOUNT, 0, 0), lines_cut_off(), times_asked,
                 times_answer_focused, IsWindowVisible(missing_button) != 0);
        for (wchar_t *c = report; *c; c++)
            if (*c == L'\r') *c = L'\n';
        int n;
        char *bytes = wide_to_utf8(report, &n);
        HANDLE f = CreateFileW(test_out, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
        DWORD written;
        WriteFile(f, bytes, (DWORD)n, &written, NULL);
        CloseHandle(f);
        free(bytes);
        free(report);
        free(shown);
        SendMessageW(editor, EM_SETMODIFY, FALSE, 0);
        DestroyWindow(window);
        return;
    }
    if (placeholders_after) {   /* (the button was pressed while the game ran: now they are made) */
        placeholders_after = FALSE;
        make_placeholders();
    }
}

/* The button for this tab's missing pictures and sounds, shown or not (only for the tab on screen). */
static void show_missing(BOOL missing)
{
    files_missing = missing;
    if (!in_background && missing_button) {
        ShowWindow(missing_button, missing ? SW_SHOW : SW_HIDE);
        lay_out();
    }
}

/* Highlight the Answer row while the program waits for an answer (painted in paint_window), or stop. */
static void show_waiting(BOOL waiting)
{
    if (waiting_for_answer == waiting) return;
    waiting_for_answer = waiting;
    InvalidateRect(window, NULL, FALSE);
}

static void send_answer(void)
{
    if (!child_in) return;
    int n = GetWindowTextLengthW(input);
    wchar_t *answer = malloc(((size_t)n + 2) * sizeof(wchar_t));
    GetWindowTextW(input, answer, n + 1);
    wcscat_s(answer, (size_t)n + 2, L"\n");
    int length;
    char *bytes = wide_to_utf8(answer, &length);
    DWORD written;
    WriteFile(child_in, bytes, (DWORD)length, &written, NULL);
    append_output(answer, COLOUR_ANSWER, CFE_BOLD);
    SetWindowTextW(input, L"");
    free(bytes);
    free(answer);
    show_waiting(FALSE);
}

/* The program asked a question and waits: put the cursor in the Answer box, highlight its row, and flash Studio's
 * taskbar button if another window is in front. */
static void program_asked(void)
{
    times_asked++;
    show_waiting(TRUE);
    if (!in_background) SetFocus(input);   /* (another tab's question: its "?" in the tab bar says so) */
    if (GetFocus() == input) times_answer_focused++;
    if (GetForegroundWindow() != window) {
        FLASHWINFO flash = {sizeof flash, window, FLASHW_TRAY | FLASHW_TIMERNOFG, 0, 0};
        FlashWindowEx(&flash);
    }
    if (test_answer[0]) {   /* (for tests: answer as a person would) */
        SetWindowTextW(input, test_answer);
        send_answer();
    }
}

/* ---- controls' own handling -------------------------------------------------------------------------------------- */

static LRESULT CALLBACK editor_keys(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    if (message == WM_KEYDOWN && w == VK_TAB && !(GetKeyState(VK_CONTROL) & 0x8000)) {
        SendMessageW(hwnd, EM_REPLACESEL, TRUE, (LPARAM)L"    ");   /* Alankar moves in by 4 spaces */
        return 0;
    }
    if (message == WM_CHAR && w == L'\t') return 0;
    if (message == WM_CHAR && w == L'\r') {
        /* Enter: the new line starts as far in as this one, and 4 further after a ':' */
        CHARRANGE at;
        SendMessageW(hwnd, EM_EXGETSEL, 0, (LPARAM)&at);
        LRESULT line = SendMessageW(hwnd, EM_EXLINEFROMCHAR, 0, at.cpMin);
        LRESULT start = SendMessageW(hwnd, EM_LINEINDEX, (WPARAM)line, 0);
        wchar_t *text = get_text(hwnd, FALSE);
        int indent = 0;
        while (text[start + indent] == L' ') indent++;
        int last = at.cpMin - 1;
        while (last >= start && text[last] == L' ') last--;
        if (last >= start && text[last] == L':') indent += 4;
        free(text);
        LRESULT r = CallWindowProcW(editor_proc, hwnd, message, w, l);
        if (indent > 0 && indent < 200) {
            wchar_t spaces[201];
            for (int i = 0; i < indent; i++) spaces[i] = L' ';
            spaces[indent] = 0;
            SendMessageW(hwnd, EM_REPLACESEL, TRUE, (LPARAM)spaces);
        }
        return r;
    }
    return CallWindowProcW(editor_proc, hwnd, message, w, l);
}

static LRESULT CALLBACK output_clicks(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    if (message == WM_LBUTTONDBLCLK) {
        LRESULT r = CallWindowProcW(output_proc, hwnd, message, w, l);
        CHARRANGE at;
        SendMessageW(hwnd, EM_EXGETSEL, 0, (LPARAM)&at);
        LRESULT line = SendMessageW(hwnd, EM_EXLINEFROMCHAR, 0, at.cpMin);
        wchar_t text[512] = {0};
        *(WORD *)text = 510;
        LRESULT n = SendMessageW(hwnd, EM_GETLINE, (WPARAM)line, (LPARAM)text);
        text[n] = 0;
        int go = mistake_line(text);
        if (go) go_to_line(go);
        return r;
    }
    return CallWindowProcW(output_proc, hwnd, message, w, l);
}

static LRESULT CALLBACK input_keys(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    if (message == WM_CHAR && w == L'\r') {
        send_answer();
        return 0;
    }
    return CallWindowProcW(input_proc, hwnd, message, w, l);
}

/* The line numbers beside the code. */
static LRESULT CALLBACK gutter_paint(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    if (message == WM_PAINT) {
        PAINTSTRUCT paint;
        HDC dc = BeginPaint(hwnd, &paint);
        RECT area;
        GetClientRect(hwnd, &area);
        HBRUSH back = CreateSolidBrush(RGB(0xF3, 0xF4, 0xF8));
        FillRect(dc, &area, back);
        DeleteObject(back);
        SelectObject(dc, gutter_font);
        SetBkMode(dc, TRANSPARENT);
        RECT editor_area;
        GetClientRect(editor, &editor_area);
        LRESULT line = SendMessageW(editor, EM_GETFIRSTVISIBLELINE, 0, 0);
        LRESULT lines = SendMessageW(editor, EM_GETLINECOUNT, 0, 0);
        TEXTMETRICW metrics;
        GetTextMetricsW(dc, &metrics);
        for (; line < lines; line++) {
            LRESULT index = SendMessageW(editor, EM_LINEINDEX, (WPARAM)line, 0);
            if (index < 0) break;
            POINTL at;
            SendMessageW(editor, EM_POSFROMCHAR, (WPARAM)&at, index);
            if (at.y > editor_area.bottom) break;
            wchar_t number[16];
            swprintf(number, 16, L"%d", (int)line + 1);
            RECT box = {0, at.y, area.right - scale(8), at.y + metrics.tmHeight + 4};
            if (line + 1 == dbg.marked_line) {   /* (the line a debugged program is paused before) */
                HBRUSH yellow = CreateSolidBrush(COLOUR_PAUSED);
                RECT mark = {0, at.y, area.right, at.y + metrics.tmHeight + 2};
                FillRect(dc, &mark, yellow);
                DeleteObject(yellow);
                SetTextColor(dc, COLOUR_TEXT);
            } else if (line + 1 == error_line) {
                HBRUSH red = CreateSolidBrush(RGB(0xFE, 0xE2, 0xE2));
                RECT mark = {0, at.y, area.right, at.y + metrics.tmHeight + 2};
                FillRect(dc, &mark, red);
                DeleteObject(red);
                SetTextColor(dc, COLOUR_MISTAKE);
            } else {
                SetTextColor(dc, RGB(0x9C, 0xA3, 0xAF));
            }
            DrawTextW(dc, number, -1, &box, DT_RIGHT | DT_TOP | DT_SINGLELINE | DT_NOPREFIX);
            if (has_breakpoint((int)line + 1)) {   /* (a breakpoint: a red dot before the number) */
                int size = scale(10), top = at.y + (metrics.tmHeight - size) / 2 + 1;
                HBRUSH red = CreateSolidBrush(COLOUR_BREAKPOINT);
                HPEN edge = CreatePen(PS_SOLID, 1, COLOUR_BREAKPOINT);
                HGDIOBJ old_brush = SelectObject(dc, red), old_pen = SelectObject(dc, edge);
                Ellipse(dc, scale(4), top, scale(4) + size, top + size);
                SelectObject(dc, old_brush);
                SelectObject(dc, old_pen);
                DeleteObject(red);
                DeleteObject(edge);
            }
        }
        EndPaint(hwnd, &paint);
        return 0;
    }
    if (message == WM_LBUTTONDOWN) {   /* (a click on a line's number: a breakpoint there, or not) */
        POINTL at = {scale(8), (LONG)(short)HIWORD(l)};
        LRESULT index = SendMessageW(editor, EM_CHARFROMPOS, 0, (LPARAM)&at);
        LRESULT line = SendMessageW(editor, EM_EXLINEFROMCHAR, 0, index);
        POINTL top;
        SendMessageW(editor, EM_POSFROMCHAR, (WPARAM)&top, SendMessageW(editor, EM_LINEINDEX, (WPARAM)line, 0));
        HDC dc = GetDC(hwnd);
        HGDIOBJ old = SelectObject(dc, gutter_font);
        TEXTMETRICW metrics;
        GetTextMetricsW(dc, &metrics);
        SelectObject(dc, old);
        ReleaseDC(hwnd, dc);
        if (at.y >= top.y && at.y < top.y + metrics.tmHeight + 4) toggle_breakpoint((int)line + 1);
        return 0;
    }
    if (message == WM_ERASEBKGND) return 1;
    return DefWindowProcW(hwnd, message, w, l);
}

/* ---- the window ------------------------------------------------------------------------------------------------- */

static void make_fonts(void)
{
    if (ui_font) DeleteObject(ui_font);
    if (title_font) DeleteObject(title_font);
    if (button_font) DeleteObject(button_font);
    if (gutter_font) DeleteObject(gutter_font);
    int px = -MulDiv(10, (int)dpi, 72);
    ui_font = CreateFontW(px, 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI");
    title_font = CreateFontW(-MulDiv(15, (int)dpi, 72), 0, 0, 0, FW_SEMIBOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                             CLEARTYPE_QUALITY, 0, L"Segoe UI");
    button_font = CreateFontW(-MulDiv(12, (int)dpi, 72), 0, 0, 0, FW_BOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                              CLEARTYPE_QUALITY, 0, L"Segoe UI");
    gutter_font = CreateFontW(-MulDiv(11, (int)dpi, 72), 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                              CLEARTYPE_QUALITY, 0, L"Consolas");
    for (int i = 0; i < tab_count; i++) SendMessageW(tabs[i]->input, WM_SETFONT, (WPARAM)ui_font, TRUE);
    if (input) SendMessageW(input, WM_SETFONT, (WPARAM)ui_font, TRUE);
    if (missing_button) SendMessageW(missing_button, WM_SETFONT, (WPARAM)ui_font, TRUE);
    set_debug_fonts();
}

static int bar_height(void) { return scale(64); }
static int answer_height(void) { return scale(34); }
static int label_height(void) { return scale(24); }

static void lay_out(void)
{
    RECT area;
    GetClientRect(window, &area);
    int w = area.right, h = area.bottom;
    int top = bar_height() + tabs_height(), answer = answer_height(), label = label_height();
    int out = h / 3 > scale(130) ? h / 3 : scale(130);
    int code_height = h - top - label - out - answer;
    if (code_height < scale(60)) code_height = scale(60);
    int g = scale(52);
    MoveWindow(tab_bar, 0, bar_height(), w, tabs_height(), TRUE);
    MoveWindow(run_button, w - scale(170), scale(10), scale(156), scale(44), TRUE);
    MoveWindow(debug_button, w - scale(340), scale(10), scale(156), scale(44), TRUE);
    MoveWindow(gutter, 0, top, g, code_height, TRUE);
    MoveWindow(editor, g, top, w - g, code_height, TRUE);
    /* (the Debug panel, when it is shown: beside the Output, on the right) */
    int panel = dbg.shown && !in_background ? (w * 2 / 5 > scale(360) ? w * 2 / 5 : scale(360)) : 0;
    if (panel > w - scale(200)) panel = w - scale(200);
    MoveWindow(output, 0, top + code_height + label, w - panel, out, TRUE);
    if (missing_button) {   /* (in the Output's row, at its right: as wide as its words need) */
        int wide = scale(300);
        HDC dc = GetDC(missing_button);
        HFONT was = SelectObject(dc, ui_font);
        SIZE words;
        if (GetTextExtentPoint32W(dc, MISSING_TEXT, (int)wcslen(MISSING_TEXT), &words))
            wide = words.cx * 11 / 10 + scale(32);   /* (its words are semibold: a little wider than measured) */
        SelectObject(dc, was);
        ReleaseDC(missing_button, dc);
        MoveWindow(missing_button, w - panel - wide - scale(6), top + code_height + scale(1), wide,
                   label - scale(2), TRUE);
        if (!in_background) ShowWindow(missing_button, files_missing ? SW_SHOW : SW_HIDE);   /* (the shown tab's) */
    }
    lay_out_debug(w - panel, top + code_height, panel, label + out);
    MoveWindow(input, scale(86), top + code_height + label + out + scale(5), w - scale(98), answer - scale(10),
               TRUE);
    InvalidateRect(window, NULL, TRUE);
    /* (all of the code and the output painted again: when the window is snapped or resized, text wrapped for the
       old width could otherwise stay at the right edge) */
    RedrawWindow(editor, NULL, NULL, RDW_INVALIDATE | RDW_ERASE | RDW_FRAME);
    RedrawWindow(output, NULL, NULL, RDW_INVALIDATE | RDW_ERASE | RDW_FRAME);
}

static void paint_window(void)
{
    PAINTSTRUCT paint;
    HDC dc = BeginPaint(window, &paint);
    RECT area;
    GetClientRect(window, &area);
    RECT bar = {0, 0, area.right, bar_height()};
    HBRUSH dark = CreateSolidBrush(COLOUR_BAR);
    FillRect(dc, &bar, dark);
    DeleteObject(dark);
    DrawIconEx(dc, scale(12), scale(8), big_icon, scale(48), scale(48), 0, NULL, DI_NORMAL);
    SetBkMode(dc, TRANSPARENT);
    SelectObject(dc, title_font);
    SetTextColor(dc, RGB(0xFF, 0xFF, 0xFF));
    RECT title = {scale(72), scale(6), area.right - scale(360), scale(34)};
    DrawTextW(dc, L"Alankar Studio", -1, &title, DT_LEFT | DT_SINGLELINE | DT_NOPREFIX);
    SelectObject(dc, ui_font);
    SetTextColor(dc, RGB(0x00, 0xFF, 0xD5));
    RECT name = {scale(72), scale(36), area.right - scale(360), scale(58)};
    DrawTextW(dc, file_path[0] ? file_path : L"New program (Save to give it a name)", -1, &name,
              DT_LEFT | DT_SINGLELINE | DT_NOPREFIX | DT_PATH_ELLIPSIS);

    RECT code;
    GetWindowRect(editor, &code);
    MapWindowPoints(NULL, window, (POINT *)&code, 2);
    RECT label = {0, code.bottom, area.right, code.bottom + label_height()};
    HBRUSH light = CreateSolidBrush(RGB(0xE5, 0xE7, 0xEB));
    FillRect(dc, &label, light);
    SetTextColor(dc, RGB(0x37, 0x41, 0x51));
    RECT words = {scale(10), label.top, area.right, label.bottom};
    DrawTextW(dc, L"Output", -1, &words, DT_LEFT | DT_VCENTER | DT_SINGLELINE);
    RECT out;
    GetWindowRect(output, &out);
    MapWindowPoints(NULL, window, (POINT *)&out, 2);
    RECT answer_row = {0, out.bottom, area.right, area.bottom};
    if (waiting_for_answer) {   /* (the program waits: the row in the answer colour, so it can't be missed) */
        HBRUSH waiting = CreateSolidBrush(COLOUR_WAITING);
        FillRect(dc, &answer_row, waiting);
        DeleteObject(waiting);
        SetTextColor(dc, COLOUR_ANSWER);
    } else {
        FillRect(dc, &answer_row, light);
    }
    DeleteObject(light);
    RECT ask = {scale(10), out.bottom, scale(84), area.bottom};
    HFONT plain = NULL;
    if (waiting_for_answer && button_font) plain = SelectObject(dc, button_font);
    DrawTextW(dc, L"Answer:", -1, &ask, DT_LEFT | DT_VCENTER | DT_SINGLELINE);
    if (plain) SelectObject(dc, plain);
    if (!IsRectEmpty(&debug_area)) {   /* (the Debug panel's background, with a line between it and the Output) */
        HBRUSH panel = CreateSolidBrush(COLOUR_PANEL), edge = CreateSolidBrush(RGB(0xD1, 0xD5, 0xDB));
        FillRect(dc, &debug_area, panel);
        RECT line = {debug_area.left, debug_area.top, debug_area.left + 1, debug_area.bottom};
        FillRect(dc, &line, edge);
        DeleteObject(panel);
        DeleteObject(edge);
    }
    EndPaint(window, &paint);
}

/* The Output's "Create the missing pictures and sounds": amber with white words, so it is seen at once (white on
 * this amber: a contrast of 5 to 1), on the Output row's grey. */
static void draw_missing_button(const DRAWITEMSTRUCT *item)
{
    HDC dc = item->hDC;
    RECT r = item->rcItem;
    HBRUSH row = CreateSolidBrush(RGB(0xE5, 0xE7, 0xEB));
    FillRect(dc, &r, row);
    DeleteObject(row);
    COLORREF fill = item->itemState & ODS_SELECTED ? RGB(0x92, 0x40, 0x0E) : RGB(0xB4, 0x53, 0x09);
    HBRUSH brush = CreateSolidBrush(fill);
    HPEN pen = CreatePen(PS_SOLID, 1, fill);
    HGDIOBJ old_brush = SelectObject(dc, brush), old_pen = SelectObject(dc, pen);
    RoundRect(dc, r.left, r.top, r.right, r.bottom, scale(8), scale(8));
    SelectObject(dc, old_brush);
    SelectObject(dc, old_pen);
    DeleteObject(brush);
    DeleteObject(pen);
    HFONT bold = CreateFontW(-MulDiv(10, (int)dpi, 72), 0, 0, 0, FW_SEMIBOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                             CLEARTYPE_QUALITY, 0, L"Segoe UI");
    HGDIOBJ old_font = SelectObject(dc, bold);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, RGB(0xFF, 0xFF, 0xFF));
    DrawTextW(dc, MISSING_TEXT, -1, &r, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    SelectObject(dc, old_font);
    DeleteObject(bold);
    if (item->itemState & ODS_FOCUS) {
        RECT focus = {r.left + 3, r.top + 3, r.right - 3, r.bottom - 3};
        DrawFocusRect(dc, &focus);
    }
}

static void draw_run_button(const DRAWITEMSTRUCT *item)
{
    HDC dc = item->hDC;
    RECT r = item->rcItem;
    HBRUSH bar = CreateSolidBrush(COLOUR_BAR);
    FillRect(dc, &r, bar);
    DeleteObject(bar);
    COLORREF fill = item->CtlID == ID_DEBUG_BUTTON ? COLOUR_DEBUG : process ? COLOUR_STOP : COLOUR_RUN;
    if (item->itemState & ODS_DISABLED) fill = RGB(0x4B, 0x48, 0x6B);   /* (Debug, while a program runs) */
    if (item->itemState & ODS_SELECTED) fill = RGB(GetRValue(fill) * 3 / 4, GetGValue(fill) * 3 / 4,
                                                   GetBValue(fill) * 3 / 4);
    HBRUSH brush = CreateSolidBrush(fill);
    HPEN pen = CreatePen(PS_SOLID, 1, fill);
    SelectObject(dc, brush);
    SelectObject(dc, pen);
    RoundRect(dc, r.left, r.top, r.right, r.bottom, scale(12), scale(12));
    DeleteObject(brush);
    DeleteObject(pen);
    wchar_t text[64];
    GetWindowTextW(item->hwndItem, text, 64);
    SelectObject(dc, button_font);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, RGB(0xFF, 0xFF, 0xFF));
    DrawTextW(dc, text, -1, &r, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    if (item->itemState & ODS_FOCUS) {
        RECT focus = {r.left + 4, r.top + 4, r.right - 4, r.bottom - 4};
        DrawFocusRect(dc, &focus);
    }
}

static HMENU make_menu(void)
{
    HMENU bar = CreateMenu(), file = CreatePopupMenu(), run = CreatePopupMenu(), examples = CreatePopupMenu(),
          ai = CreatePopupMenu(), help = CreatePopupMenu();
    AppendMenuW(file, MF_STRING, IDM_NEW_TAB, L"&New tab\tCtrl+T");
    AppendMenuW(file, MF_STRING, IDM_OPEN, L"&Open...\tCtrl+O");
    AppendMenuW(file, MF_STRING, IDM_SAVE, L"&Save\tCtrl+S");
    AppendMenuW(file, MF_STRING, IDM_SAVE_AS, L"Save &As...\tCtrl+Shift+S");
    AppendMenuW(file, MF_STRING, IDM_CLOSE_TAB, L"&Close tab\tCtrl+W");
    AppendMenuW(file, MF_STRING, IDM_CLOSE_OTHER_TABS, L"Close o&ther tabs");
    AppendMenuW(file, MF_SEPARATOR, 0, NULL);
    AppendMenuW(file, MF_STRING, IDM_EXIT, L"E&xit");
    AppendMenuW(run, MF_STRING, IDM_RUN, L"&Run\tF5");
    AppendMenuW(run, MF_STRING, IDM_STOP, L"&Stop\tShift+F5");
    AppendMenuW(run, MF_SEPARATOR, 0, NULL);
    AppendMenuW(run, MF_STRING, IDM_DEBUG, L"&Debug (pause and look inside)\tCtrl+F5");
    AppendMenuW(run, MF_STRING, IDM_STEP, L"S&tep: one line\tF10");
    AppendMenuW(run, MF_STRING, IDM_BREAKPOINT, L"&Breakpoint on this line, or not\tF9");
    AppendMenuW(run, MF_SEPARATOR, 0, NULL);
    AppendMenuW(run, MF_STRING, IDM_PLACEHOLDERS, L"Create &placeholders for missing sounds and pictures");
    for (int i = 0; i < (int)EXAMPLE_COUNT; i++) AppendMenuW(examples, MF_STRING, IDM_EXAMPLE + i, EXAMPLES[i].title);
    AppendMenuW(ai, MF_STRING, IDM_ASK_AI, L"&Ask AI to write a program...\tCtrl+K");
    AppendMenuW(ai, MF_STRING, IDM_FIX_AI, L"&Fix this program with AI...\tCtrl+Shift+K");
    AppendMenuW(ai, MF_STRING, IDM_AI_SETTINGS, L"AI &settings...");
    AppendMenuW(help, MF_STRING, IDM_ABOUT, L"&About Alankar Studio");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)file, L"&File");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)run, L"&Run");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)examples, L"&Examples");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)ai, L"&AI");
    AppendMenuW(bar, MF_POPUP, (UINT_PTR)help, L"&Help");
    return bar;
}

/* A tab's own controls (tabs.c's add_tab): its editor, Output panel and Answer box, into the globals. */
static void make_tab_controls(void)
{
    editor = CreateWindowExW(0, MSFTEDIT_CLASS, L"", WS_CHILD | WS_VISIBLE | WS_VSCROLL | WS_HSCROLL | ES_MULTILINE
                             | ES_AUTOVSCROLL | ES_AUTOHSCROLL | ES_WANTRETURN | ES_NOHIDESEL | WS_TABSTOP,
                             0, 0, 0, 0, window, (HMENU)ID_EDITOR, instance, NULL);
    SendMessageW(editor, EM_EXLIMITTEXT, 0, 16 * 1024 * 1024);
    SendMessageW(editor, EM_SETTEXTMODE, TM_RICHTEXT | TM_MULTILEVELUNDO | TM_MULTICODEPAGE, 0);
    set_font(editor, L"Consolas", 12);
    RECT margins = {scale(6), scale(4), 0, 0};
    SendMessageW(editor, EM_SETRECT, 1, (LPARAM)&margins);
    SendMessageW(editor, EM_SETEVENTMASK, 0, ENM_CHANGE | ENM_SCROLL | ENM_UPDATE);
    IRichEditOle *ole = NULL;
    tom = NULL;
    SendMessageW(editor, EM_GETOLEINTERFACE, 0, (LPARAM)&ole);
    if (ole) {
        static const GUID text_document = {0x8CC497C0, 0xA1DF, 0x11CE, {0x80, 0x98, 0x00, 0xAA, 0x00, 0x47, 0xBE,
                                                                         0x5D}};
        ole->lpVtbl->QueryInterface(ole, &text_document, (void **)&tom);
        ole->lpVtbl->Release(ole);
    }
    editor_proc = (WNDPROC)SetWindowLongPtrW(editor, GWLP_WNDPROC, (LONG_PTR)editor_keys);

    /* (long lines wrap at the panel's edge, whatever its size: margins, not a fixed rectangle, and the scroll bar is
       always there, so the width they wrap at doesn't change when one is needed) */
    output = CreateWindowExW(0, MSFTEDIT_CLASS, L"", WS_CHILD | WS_VISIBLE | WS_VSCROLL | ES_MULTILINE
                             | ES_AUTOVSCROLL | ES_DISABLENOSCROLL | ES_READONLY | ES_NOHIDESEL, 0, 0, 0, 0, window,
                             (HMENU)ID_OUTPUT, instance, NULL);
    SendMessageW(output, EM_SETBKGNDCOLOR, 0, RGB(0xFA, 0xFA, 0xFC));
    set_font(output, L"Consolas", 11);
    SendMessageW(output, EM_SETTARGETDEVICE, 0, 0);   /* (0: wrap at the window's edge) */
    SendMessageW(output, EM_SETMARGINS, EC_LEFTMARGIN | EC_RIGHTMARGIN, MAKELPARAM(scale(8), scale(8)));
    output_proc = (WNDPROC)SetWindowLongPtrW(output, GWLP_WNDPROC, (LONG_PTR)output_clicks);

    input = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", L"", WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_AUTOHSCROLL,
                            0, 0, 0, 0, window, (HMENU)ID_INPUT, instance, NULL);
    SendMessageW(input, EM_SETCUEBANNER, TRUE, (LPARAM)L"When the program asks, type the answer here and press Enter");
    SendMessageW(input, WM_SETFONT, (WPARAM)ui_font, FALSE);
    input_proc = (WNDPROC)SetWindowLongPtrW(input, GWLP_WNDPROC, (LONG_PTR)input_keys);
    EnableWindow(input, FALSE);
}

/* What all the tabs share: the line numbers, the tab bar and the Run button. */
static void make_controls(HWND hwnd)
{
    WNDCLASSW lines = {0};
    lines.lpfnWndProc = gutter_paint;
    lines.hInstance = instance;
    lines.lpszClassName = L"AlankarStudioLineNumbers";
    lines.hCursor = LoadCursorW(NULL, IDC_HAND);   /* (a click on a line number: a breakpoint) */
    RegisterClassW(&lines);
    gutter = CreateWindowExW(0, L"AlankarStudioLineNumbers", L"", WS_CHILD | WS_VISIBLE, 0, 0, 0, 0, hwnd, NULL,
                             instance, NULL);
    make_tab_bar(hwnd);
    run_button = CreateWindowExW(0, L"BUTTON", L"", WS_CHILD | WS_VISIBLE | WS_TABSTOP | BS_OWNERDRAW, 0, 0, 0, 0,
                                 hwnd, (HMENU)ID_RUN_BUTTON, instance, NULL);
    make_debug_controls(hwnd);
    missing_button = CreateWindowExW(0, L"BUTTON", MISSING_TEXT, WS_CHILD | WS_TABSTOP | BS_OWNERDRAW, 0, 0, 0, 0,
                                     hwnd, (HMENU)ID_MAKE_MISSING, instance, NULL);
    make_fonts();
    SetWindowTextW(run_button, L"\x25B6  Run   (F5)");
}

static LRESULT CALLBACK window_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    switch (message) {
    case WM_CREATE:
        window = hwnd;
        dpi = GetDpiForWindow(hwnd);
        {   /* (ALANKAR_STUDIO_TEST_DPI, for tests only: lay out as at that scaling, 96 = 100% to 288 = 300%) */
            wchar_t test_dpi[8];
            if (GetEnvironmentVariableW(L"ALANKAR_STUDIO_TEST_DPI", test_dpi, 8)) {
                int asked = _wtoi(test_dpi);
                if (asked >= 96 && asked <= 288) dpi = (UINT)asked;
            }
        }
        make_controls(hwnd);
        SetTimer(hwnd, TIMER_GUTTER, 150, NULL);
        return 0;
    case WM_SIZE:
        lay_out();
        return 0;
    case WM_GETMINMAXINFO:
        ((MINMAXINFO *)l)->ptMinTrackSize.x = scale(560);
        ((MINMAXINFO *)l)->ptMinTrackSize.y = scale(420);
        return 0;
    case WM_DPICHANGED: {
        dpi = HIWORD(w);
        RECT *suggested = (RECT *)l;
        make_fonts();
        SetWindowPos(hwnd, NULL, suggested->left, suggested->top, suggested->right - suggested->left,
                     suggested->bottom - suggested->top, SWP_NOZORDER | SWP_NOACTIVATE);
        lay_out();
        return 0;
    }
    case WM_PAINT:
        paint_window();
        return 0;
    case WM_DRAWITEM:
        if (w == ID_RUN_BUTTON || w == ID_DEBUG_BUTTON) {
            draw_run_button((const DRAWITEMSTRUCT *)l);
            return TRUE;
        }
        if (w == ID_MAKE_MISSING) {
            draw_missing_button((const DRAWITEMSTRUCT *)l);
            return TRUE;
        }
        break;
    case WM_TIMER:
        if (w == TIMER_COLOUR) {
            KillTimer(hwnd, TIMER_COLOUR);
            colour_program();
        } else if (w == TIMER_SCRIPT) {
            script_step();
        } else if (w == TIMER_GUTTER) {
            static LRESULT seen_line = -1, seen_count = -1;
            static POINT seen_scroll = {-1, -1};
            POINT scroll;
            LRESULT line = SendMessageW(editor, EM_GETFIRSTVISIBLELINE, 0, 0);
            LRESULT count = SendMessageW(editor, EM_GETLINECOUNT, 0, 0);
            SendMessageW(editor, EM_GETSCROLLPOS, 0, (LPARAM)&scroll);
            if (line != seen_line || count != seen_count || scroll.y != seen_scroll.y) {
                seen_line = line;
                seen_count = count;
                seen_scroll = scroll;
                InvalidateRect(gutter, NULL, TRUE);
            }
        }
        return 0;
    case WM_INITMENUPOPUP:   /* (File > Close other tabs: only when there are others) */
        EnableMenuItem((HMENU)w, IDM_CLOSE_OTHER_TABS, MF_BYCOMMAND | (tab_count > 1 ? MF_ENABLED : MF_GRAYED));
        break;
    case WM_COMMAND: {
        int id = LOWORD(w);
        if (id == ID_EDITOR && HIWORD(w) == EN_CHANGE) {
            if ((HWND)l != editor) {   /* (another tab's code, changed without it in the globals: its dot) */
                InvalidateRect(tab_bar, NULL, FALSE);
                return 0;
            }
            if (error_line) {
                error_line = 0;
                InvalidateRect(gutter, NULL, TRUE);
            }
            move_breakpoints();
            hide_debug_panel();   /* (its values were for the code as it was) */
            SetTimer(hwnd, TIMER_COLOUR, 150, NULL);
            show_title();
            return 0;
        }
        if (id == ID_EDITOR && (HIWORD(w) == EN_VSCROLL || HIWORD(w) == EN_UPDATE)) {
            InvalidateRect(gutter, NULL, TRUE);
            return 0;
        }
        if (id == ID_RUN_BUTTON && ai_process) {
            ai_stop();
            return 0;
        }
        if (id == ID_RUN_BUTTON) id = process ? IDM_STOP : IDM_RUN;
        if (id == ID_DEBUG_BUTTON) id = IDM_DEBUG;
        switch (id) {
        case IDM_DEBUG: start_debugging(FALSE); break;
        case IDM_STEP:   /* (F10: one line, or start debugging before the first line) */
            if (dbg.active) debug_go("step\n");
            else start_debugging(TRUE);
            break;
        case ID_DEBUG_STEP: debug_go("step\n"); break;
        case ID_DEBUG_CONTINUE: debug_go("continue\n"); break;
        case ID_DEBUG_STOP: stop_program(); break;
        case ID_DEBUG_FIX: fix_ai(); break;
        case ID_DEBUG_CLOSE: hide_debug_panel(); break;
        case IDM_BREAKPOINT: {   /* (F9: on the caret's line) */
            CHARRANGE at;
            SendMessageW(editor, EM_EXGETSEL, 0, (LPARAM)&at);
            toggle_breakpoint((int)SendMessageW(editor, EM_EXLINEFROMCHAR, 0, at.cpMin) + 1);
            break;
        }
        case IDM_ASK_AI: ask_ai(); break;
        case IDM_FIX_AI: fix_ai(); break;
        case IDM_AI_SETTINGS: ai_settings(); break;
        case IDM_NEW:
        case IDM_NEW_TAB: new_tab(); break;
        case IDM_CLOSE_TAB: close_tab(current); break;
        case IDM_CLOSE_OTHER_TABS: close_other_tabs(current); break;
        case IDM_NEXT_TAB: show_tab((current + 1) % tab_count); break;
        case IDM_PREVIOUS_TAB: show_tab((current + tab_count - 1) % tab_count); break;
        case IDM_OPEN: open_dialog(); break;
        case IDM_SAVE: save(); break;
        case IDM_SAVE_AS: save_as(); break;
        case IDM_EXIT: SendMessageW(hwnd, WM_CLOSE, 0, 0); break;
        case IDM_RUN:   /* (F5: while a debugged program is paused, it goes on) */
            if (dbg.active) debug_go("continue\n");
            else run_program();
            break;
        case IDM_PLACEHOLDERS: make_placeholders(); break;
        case ID_MAKE_MISSING: make_placeholders(); break;   /* (the Output's button) */
        case IDM_STOP: stop_program(); break;
        case IDM_ABOUT:
            MessageBoxW(hwnd, L"Alankar Studio " STUDIO_VERSION L"\n\nWrite a program in plain English, then press "
                        L"Run (F5).\nExamples has five programs to start from.\n\nPart of Alankar: the code is under "
                        L"the Apache licence 2.0; the logo is \x00A9 2026 Alankar Sharma, all rights reserved.",
                        L"About Alankar Studio", MB_ICONINFORMATION);
            break;
        default:
            if (id >= IDM_EXAMPLE && id < IDM_EXAMPLE + (int)EXAMPLE_COUNT) open_example(id - IDM_EXAMPLE);
        }
        return 0;
    }
    /* (from a run or an AI request, marked with its tab: handled in that tab, even when another is shown; one for a
        tab closed since is dropped) */
    case WM_APP_OUTPUT:
    case WM_APP_AI_OUTPUT: {
        wchar_t *text = (wchar_t *)l;
        Tab *t = tab_by_id((int)w);
        if (t) {
            Tab *was = enter_tab(t);
            append_output(text, COLOUR_TEXT, 0);
            if (message == WM_APP_OUTPUT && !making_placeholders && wcsstr(text, MISSING_SIGN)) show_missing(TRUE);
            leave_tab(was, t);
        }
        free(text);
        return 0;
    }
    case WM_APP_ASKED: {
        Tab *t = tab_by_id((int)w);
        if (t) {
            Tab *was = enter_tab(t);
            program_asked();
            leave_tab(was, t);
        }
        return 0;
    }
    case WM_APP_DONE:
    case WM_APP_AI_DONE: {
        Tab *t = tab_by_id((int)l);
        if (t) {
            Tab *was = enter_tab(t);
            if (message == WM_APP_DONE) program_done((DWORD)w);
            else ai_done((DWORD)w);
            if (tab_by_id((int)l)) leave_tab(was, t);   /* (a --test-run closes Studio when it ends) */
        }
        return 0;
    }
    case WM_APP_DEBUG: {   /* (a line from a debugged program, for its tab) */
        wchar_t *text = (wchar_t *)l;
        Tab *t = tab_by_id((int)w);
        if (t) {
            Tab *was = enter_tab(t);
            debug_mark(text);
            leave_tab(was, t);
        }
        free(text);
        return 0;
    }
    case WM_NOTIFY:
        if (((NMHDR *)l)->idFrom == ID_DEBUG_VALUES && ((NMHDR *)l)->code == NM_CUSTOMDRAW)
            return debug_values_draw((NMLVCUSTOMDRAW *)l);
        break;
    case WM_APP_AI_REVIEW:   /* (the tab shown has the AI's answer waiting: its changes, to review) */
        review_answer();
        return 0;
    case WM_COPYDATA:   /* (a second Studio hands over its file) */
        handed_a_file((const COPYDATASTRUCT *)l);
        return TRUE;
    case WM_SETFOCUS:
        SetFocus(waiting_for_answer ? input : editor);
        return 0;
    case WM_CLOSE:
        if (!test_out[0] && !may_close_all()) return 0;   /* (each tab with changes is asked about) */
        end_all_runs();
        DestroyWindow(hwnd);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, message, w, l);
}

/* An installed Alankar's top-level copy starts the Studio of the version in use (versions\<current>\). */
static BOOL hand_on_to_version_in_use(void)
{
    wchar_t current[MAX_PATH], version[64] = {0}, target[MAX_PATH], own[MAX_PATH];
    swprintf(current, MAX_PATH, L"%ls\\current", own_folder);
    HANDLE f = CreateFileW(current, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return FALSE;
    char bytes[64] = {0};
    DWORD got = 0;
    ReadFile(f, bytes, 63, &got, NULL);
    CloseHandle(f);
    for (int i = 0; i < (int)got && bytes[i] > ' '; i++) version[i] = (wchar_t)bytes[i];
    swprintf(target, MAX_PATH, L"%ls\\versions\\%ls\\alankar-studio.exe", own_folder, version);
    GetModuleFileNameW(NULL, own, MAX_PATH);
    if (!version[0] || !exists(target) || !_wcsicmp(target, own)) return FALSE;
    /* the same arguments: what follows the program's own name on its command line */
    const wchar_t *rest = GetCommandLineW();
    if (*rest == L'"') {
        rest = wcschr(rest + 1, L'"');
        rest = rest ? rest + 1 : L"";
    } else {
        while (*rest && *rest != L' ') rest++;
    }
    size_t n = wcslen(target) + wcslen(rest) + 4;
    wchar_t *command = malloc(n * sizeof(wchar_t));
    swprintf(command, n, L"\"%ls\"%ls", target, rest);
    STARTUPINFOW start = {0};
    start.cb = sizeof start;
    PROCESS_INFORMATION started;
    BOOL ok = CreateProcessW(target, command, NULL, NULL, FALSE, 0, NULL, NULL, &start, &started);
    free(command);
    if (!ok) return FALSE;
    AllowSetForegroundWindow(started.dwProcessId);
    CloseHandle(started.hThread);
    CloseHandle(started.hProcess);
    return TRUE;
}

int WINAPI wWinMain(HINSTANCE hinstance, HINSTANCE previous, PWSTR command_line, int show)
{
    (void)previous;
    (void)command_line;
    instance = hinstance;
    GetModuleFileNameW(NULL, own_folder, MAX_PATH);
    *wcsrchr(own_folder, L'\\') = 0;
    if (hand_on_to_version_in_use()) return 0;

    int count;
    wchar_t **args = CommandLineToArgvW(GetCommandLineW(), &count);
    const wchar_t *open_first = NULL;
    wchar_t script_path[MAX_PATH] = L"";
    for (int i = 1; i < count; i++) {
        if (!wcscmp(args[i], L"--test-answer") && i + 1 < count) {
            wcscpy_s(test_answer, 256, args[++i]);
        } else if ((!wcscmp(args[i], L"--test-run") || !wcscmp(args[i], L"--test-placeholders")) && i + 2 < count) {
            test_placeholders = !wcscmp(args[i], L"--test-placeholders");
            open_first = args[i + 1];
            wcscpy_s(test_out, MAX_PATH, args[i + 2]);
            i += 2;
        } else if (!wcscmp(args[i], L"--test-no-run")) {
            test_fix_no_run = TRUE;
        } else if ((!wcscmp(args[i], L"--test-ask") || !wcscmp(args[i], L"--test-fix")) && i + 3 < count) {
            test_fix = !wcscmp(args[i], L"--test-fix");
            open_first = args[i + 1];
            wcscpy_s(test_ask_request, MAX_PATH, args[i + 2]);
            wcscpy_s(test_ask_out, MAX_PATH, args[i + 3]);
            i += 3;
        } else if (!wcscmp(args[i], L"--test-script") && i + 2 < count) {
            wcscpy_s(script_path, MAX_PATH, args[i + 1]);
            wcscpy_s(test_script_out, MAX_PATH, args[i + 2]);
            i += 2;
        } else if (!wcscmp(args[i], L"--test-save-key") && i + 3 < count) {
            int code = test_save_key(args[i + 1], args[i + 2], args[i + 3]);
            LocalFree(args);
            return code;
        } else if (!open_first) {
            open_first = args[i];
        }
    }

    /* One Studio, which keeps its tabs for next time: a second one started (a .alk double-clicked) hands its file
     * to it and ends. Tests have neither, unless a script has settings of its own (ALANKAR_STUDIO_SETTINGS_KEY). */
    wchar_t own_settings[8];
    BOOL testing = test_out[0] || test_ask_out[0] || test_script_out[0];
    remember_tabs = !testing || (test_script_out[0]
                                 && GetEnvironmentVariableW(L"ALANKAR_STUDIO_SETTINGS_KEY", own_settings, 8));
    if (remember_tabs && hand_to_open_studio(open_first)) {
        LocalFree(args);
        return 0;
    }

    /* (programs Studio runs inherit this, and say when a question waits for an answer: see ASK_SIGNAL) */
    SetEnvironmentVariableW(L"ALANKAR_ASK_SIGNAL", L"1");
    CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    INITCOMMONCONTROLSEX common = {sizeof common, ICC_STANDARD_CLASSES | ICC_LISTVIEW_CLASSES};
    InitCommonControlsEx(&common);
    LoadLibraryW(L"Msftedit.dll");
    big_icon = (HICON)LoadImageW(hinstance, MAKEINTRESOURCEW(1), IMAGE_ICON, 256, 256, LR_DEFAULTCOLOR);

    WNDCLASSEXW kind = {0};
    kind.cbSize = sizeof kind;
    kind.lpfnWndProc = window_messages;
    kind.hInstance = hinstance;
    kind.lpszClassName = L"AlankarStudio";
    kind.hCursor = LoadCursorW(NULL, IDC_ARROW);
    kind.hIcon = LoadIconW(hinstance, MAKEINTRESOURCEW(1));
    kind.hIconSm = (HICON)LoadImageW(hinstance, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON),
                                     GetSystemMetrics(SM_CYSMICON), 0);
    kind.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    RegisterClassExW(&kind);

    /* 1000 x 720 at 100% scaling, but never bigger than the screen's free area (above the taskbar), and centred */
    UINT system_dpi = GetDpiForSystem();
    RECT free_area;
    SystemParametersInfoW(SPI_GETWORKAREA, 0, &free_area, 0);
    int width = MulDiv(1000, (int)system_dpi, 96), height = MulDiv(720, (int)system_dpi, 96);
    int free_width = free_area.right - free_area.left, free_height = free_area.bottom - free_area.top;
    if (width > free_width) width = free_width;
    if (height > free_height) height = free_height;
    HWND hwnd = CreateWindowExW(0, L"AlankarStudio", L"Alankar Studio", WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN,
                                free_area.left + (free_width - width) / 2, free_area.top + (free_height - height) / 2,
                                width, height, NULL, make_menu(), hinstance, NULL);
    ACCEL keys[] = {
        {FVIRTKEY, VK_F5, IDM_RUN},
        {FVIRTKEY | FSHIFT, VK_F5, IDM_STOP},
        {FVIRTKEY | FCONTROL, VK_F5, IDM_DEBUG},
        {FVIRTKEY, VK_F10, IDM_STEP},
        {FVIRTKEY, VK_F9, IDM_BREAKPOINT},
        {FVIRTKEY | FCONTROL, 'N', IDM_NEW_TAB},
        {FVIRTKEY | FCONTROL, 'T', IDM_NEW_TAB},
        {FVIRTKEY | FCONTROL, 'W', IDM_CLOSE_TAB},
        {FVIRTKEY | FCONTROL, VK_TAB, IDM_NEXT_TAB},
        {FVIRTKEY | FCONTROL | FSHIFT, VK_TAB, IDM_PREVIOUS_TAB},
        {FVIRTKEY | FCONTROL, 'O', IDM_OPEN},
        {FVIRTKEY | FCONTROL, 'S', IDM_SAVE},
        {FVIRTKEY | FCONTROL | FSHIFT, 'S', IDM_SAVE_AS},
        {FVIRTKEY | FCONTROL, 'K', IDM_ASK_AI},
        {FVIRTKEY | FCONTROL | FSHIFT, 'K', IDM_FIX_AI},
    };
    accelerators = CreateAcceleratorTableW(keys, sizeof keys / sizeof keys[0]);

    if (remember_tabs) SetPropW(hwnd, ONE_STUDIO, one_studio_mark());
    BOOL reopened = open_remembered_tabs();
    if (open_first && exists(open_first)) open_in_tab(open_first);
    else if (!reopened) new_tab();   /* (nothing to save yet: setting the code's font counts as a change) */
    ShowWindow(hwnd, show);
    UpdateWindow(hwnd);
    show_tab(current);
    if (script_path[0]) start_script(script_path);
    if (test_out[0]) PostMessageW(hwnd, WM_COMMAND, test_placeholders ? IDM_PLACEHOLDERS : IDM_RUN, 0);
    if (test_ask_out[0]) PostMessageW(hwnd, WM_COMMAND, test_fix ? IDM_FIX_AI : IDM_ASK_AI, 0);

    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (!TranslateAcceleratorW(hwnd, accelerators, &msg)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    LocalFree(args);
    CoUninitialize();
    return 0;
}
