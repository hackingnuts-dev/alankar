/* Ask AI, in Alankar Studio for Windows: describe a program in plain English, and an AI writes it into the editor.
 * (Included in studio.c, so it shares Studio's window, editor and output panel.)
 *
 * The owner's rules (docs/plan-studio.md), each kept here:
 *   1. Off by default: until it is turned on in AI > AI settings, Ask AI starts nothing and sends nothing.
 *   2. The person's own keys, entered in AI settings, are kept only in Windows Credential Manager ("Alankar
 *      Studio/<provider>", CredWriteW). Never in a file, the registry, a log or the output; shown only as "sk-...abcd".
 *      Studio's settings in the registry are only: on or off, the AI, the model.
 *   3. Before anything is sent, the AI, the exact model and a rough cost are shown ('alankar ask-ai estimate', from
 *      a dated price table); Send is pressed after that, never before. Local models say they're free.
 *   4. What the AI writes is shown first as changes, red lines out and green lines in (review.c): only what the
 *      person applies (all, the ticked changes, or none) goes into the editor (Ctrl+Z puts back what was there),
 *      so the AI can't slip in a change that wasn't asked for. Nothing runs until Run is pressed.
 *      The one exception is said before Send, with a box to untick: Fix with AI test-runs each try for 10 seconds
 *      (a game hidden), to see whether it is fixed. Unticked, nothing runs.
 *   5. Studio works fully without it, offline: nothing is sent unless Ask AI is on and Send is pressed.
 *   6. Pictures and short videos (pictures.c) go with a request only when Send is pressed, each shown first as a
 *      preview with a ✕; they are kept only while the window is open, and the files written for the request are
 *      deleted when it is done. A model that can't see pictures is named, and isn't sent them.
 *
 * The asking itself is 'alankar ask-ai write' (alankar/tools/ask_ai.py): it reads the key from Credential Manager,
 * asks, has Alankar's checker look at the program, and asks for fixes. Stop ends it at any time.
 *
 * For tests: --test-ask FILE REQUEST OUT asks for the program described in REQUEST (UTF-8) as a person would (cost
 * first, then Send), and writes what Studio showed, the editor's text and whether anything ran to OUT;
 * --test-fix FILE EXPECTED OUT does the same with Fix with AI, EXPECTED being what the person says it should do
 * (--test-no-run before it unticks the test-run box);
 * --test-save-key PROVIDER KEYFILE OUT saves a key the way AI settings does and writes how it is shown.
 * With --test-ask and --test-fix, ALANKAR_STUDIO_TEST_ADD names a file of files to add as pictures (as if dropped),
 * and ALANKAR_STUDIO_TEST_GAME_PICTURE ticks "Include what the game showed"; ALANKAR_STUDIO_TEST_PICTURES lets a test
 * add files to an open window by WM_COPYDATA (pictures.c).
 * ALANKAR_STUDIO_SETTINGS_KEY and ALANKAR_CREDENTIAL_PREFIX keep tests away from the person's own settings and keys.
 */

#include <wincred.h>

#define IDM_ASK_AI 1301
#define IDM_AI_SETTINGS 1302
#define WM_APP_AI_OUTPUT (WM_APP + 3)
#define WM_APP_AI_DONE (WM_APP + 4)
#define ID_SET_ON 4001
#define ID_SET_PROVIDER 4002
#define ID_SET_MODEL 4003
#define ID_SET_FIND 4004
#define ID_SET_KEY 4005
#define ID_SET_KEY_SHOWN 4006
#define ID_SET_SAVE_KEY 4007
#define ID_SET_REMOVE_KEY 4008
#define ID_ASK_TEXT 4101
#define ID_ASK_COST 4102
#define ID_ASK_SEND 4103
#define ID_FIX_RUN 4104
#define IDM_FIX_AI 1303
#define ID_POPUP_OK 4901
#define ID_POPUP_CANCEL 4902

typedef struct {
    const wchar_t *id;         /* as alankar ask-ai knows it */
    const wchar_t *name;       /* as the settings show it */
    BOOL needs_key;
} AiProvider;

static const AiProvider AI_PROVIDERS[] = {
    {L"claude", L"Claude (Anthropic): your own key", TRUE},
    {L"openrouter", L"OpenRouter: your own key", TRUE},
    {L"ollama", L"Ollama: free, runs on this computer", FALSE},
    {L"lmstudio", L"LM Studio: free, runs on this computer", FALSE},
};
#define AI_PROVIDER_COUNT (int)(sizeof AI_PROVIDERS / sizeof AI_PROVIDERS[0])

static BOOL ai_on;                        /* off until the person turns it on */
static wchar_t ai_provider[32], ai_model[256];
static HANDLE ai_job, ai_process, ai_out, ai_reader;
static BOOL ai_stopping;
static wchar_t ai_request_path[MAX_PATH], ai_program_path[MAX_PATH];
static BOOL ai_fixing;                    /* (this request is Fix with AI's: the answer replaces the whole program) */
static wchar_t ai_output_path[MAX_PATH];  /* (Fix with AI: what the output panel showed) */
static wchar_t ai_pictures_path[MAX_PATH];   /* (the pictures written for one request: pictures.c) */
/* The AI's answer, waiting to be reviewed (review.c): what it would replace (from, to; to -1: all of it), the exit
   code it came with, and whether it was Fix with AI's. */
static wchar_t *ai_answer;
static DWORD ai_answer_code;
static BOOL ai_answer_fixing;
static LONG ai_answer_from, ai_answer_to;
#define WM_APP_AI_REVIEW (WM_APP + 5)   /* (posted when a tab with an answer waiting is shown) */
static const wchar_t *test_review_choice = L"";   /* (for tests: all, some, none or unchanged; how many applied) */
static int test_review_applied, test_review_changes;
static BOOL test_fix, test_fix_no_run;
static int programs_run;                  /* (for tests) how many times Run started a program */
static wchar_t test_ask_out[MAX_PATH], test_ask_request[MAX_PATH], test_cost_shown[1024];
static BOOL test_cost_before_send;

/* ---- settings: HKCU\Software\Alankar\Studio (no key is ever kept there) ------------------------------------------ */

static const wchar_t *settings_key(void)
{
    static wchar_t key[256];
    if (!key[0] && !GetEnvironmentVariableW(L"ALANKAR_STUDIO_SETTINGS_KEY", key, 256))
        wcscpy_s(key, 256, L"Software\\Alankar\\Studio");
    return key;
}

static void load_ai_settings(void)
{
    DWORD on = 0, size = sizeof on;
    if (RegGetValueW(HKEY_CURRENT_USER, settings_key(), L"AskAI", RRF_RT_REG_DWORD, NULL, &on, &size) != ERROR_SUCCESS)
        on = 0;
    ai_on = on != 0;
    size = sizeof ai_provider;
    if (RegGetValueW(HKEY_CURRENT_USER, settings_key(), L"AIProvider", RRF_RT_REG_SZ, NULL, ai_provider, &size))
        ai_provider[0] = 0;
    size = sizeof ai_model;
    if (RegGetValueW(HKEY_CURRENT_USER, settings_key(), L"AIModel", RRF_RT_REG_SZ, NULL, ai_model, &size))
        ai_model[0] = 0;
}

static void save_ai_settings(void)
{
    DWORD on = ai_on ? 1 : 0;
    RegSetKeyValueW(HKEY_CURRENT_USER, settings_key(), L"AskAI", REG_DWORD, &on, sizeof on);
    RegSetKeyValueW(HKEY_CURRENT_USER, settings_key(), L"AIProvider", REG_SZ, ai_provider,
                    (DWORD)((wcslen(ai_provider) + 1) * sizeof(wchar_t)));
    RegSetKeyValueW(HKEY_CURRENT_USER, settings_key(), L"AIModel", REG_SZ, ai_model,
                    (DWORD)((wcslen(ai_model) + 1) * sizeof(wchar_t)));
}

static const AiProvider *find_provider(const wchar_t *id)
{
    for (int i = 0; i < AI_PROVIDER_COUNT; i++)
        if (!wcscmp(AI_PROVIDERS[i].id, id)) return &AI_PROVIDERS[i];
    return NULL;
}

/* ---- keys: Windows Credential Manager only ----------------------------------------------------------------------- */

static void key_target(const wchar_t *provider, wchar_t *target, size_t size)
{
    wchar_t prefix[128];
    if (!GetEnvironmentVariableW(L"ALANKAR_CREDENTIAL_PREFIX", prefix, 128)) wcscpy_s(prefix, 128, L"Alankar Studio/");
    swprintf(target, size, L"%ls%ls", prefix, provider);
}

/* The saved key (UTF-8 in Credential Manager), or NULL; the caller wipes and frees it. */
static wchar_t *read_key(const wchar_t *provider)
{
    wchar_t target[256];
    key_target(provider, target, 256);
    PCREDENTIALW found = NULL;
    if (!CredReadW(target, CRED_TYPE_GENERIC, 0, &found)) return NULL;
    wchar_t *key = utf8_to_wide((const char *)found->CredentialBlob, (int)found->CredentialBlobSize);
    SecureZeroMemory(found->CredentialBlob, found->CredentialBlobSize);
    CredFree(found);
    return key;
}

static BOOL save_key(const wchar_t *provider, const wchar_t *key)
{
    while (*key == L' ' || *key == L'\t') key++;
    int length;
    char *bytes = wide_to_utf8(key, &length);
    while (length > 0 && (unsigned char)bytes[length - 1] <= ' ') bytes[--length] = 0;
    wchar_t target[256];
    key_target(provider, target, 256);
    CREDENTIALW credential = {0};
    credential.Type = CRED_TYPE_GENERIC;
    credential.TargetName = target;
    credential.CredentialBlobSize = (DWORD)length;
    credential.CredentialBlob = (LPBYTE)bytes;
    credential.Persist = CRED_PERSIST_LOCAL_MACHINE;
    credential.UserName = L"Alankar Studio";
    BOOL ok = length > 0 && CredWriteW(&credential, 0);
    SecureZeroMemory(bytes, (size_t)length);
    free(bytes);
    return ok;
}

static void delete_key(const wchar_t *provider)
{
    wchar_t target[256];
    key_target(provider, target, 256);
    CredDeleteW(target, CRED_TYPE_GENERIC, 0);
}

/* How a saved key is shown: its first three and last four characters ("sk-...abcd"), never more. */
static void key_shown(const wchar_t *provider, wchar_t *text, size_t size)
{
    wchar_t *key = read_key(provider);
    size_t n = key ? wcslen(key) : 0;
    if (!key || !n) swprintf(text, size, L"No key saved.");
    else if (n <= 12) swprintf(text, size, L"Saved: a short key.");
    else swprintf(text, size, L"Saved: %.3ls...%ls", key, key + n - 4);
    if (key) {
        SecureZeroMemory(key, n * sizeof(wchar_t));
        free(key);
    }
}

/* ---- running 'alankar ask-ai' ----------------------------------------------------------------------------------- */

/* 'alankar ask-ai WORDS', waited for (models, estimate): what it printed, or NULL if Alankar couldn't start. */
static wchar_t *ask_alankar(const wchar_t *words, DWORD *code)
{
    wchar_t python[MAX_PATH];
    if (!alankar_python(python)) return NULL;
    size_t n = wcslen(python) + wcslen(words) + 64;
    wchar_t *command = malloc(n * sizeof(wchar_t));
    swprintf(command, n, L"\"%ls\" -E -s -X utf8 -m alankar ask-ai %ls", python, words);
    SECURITY_ATTRIBUTES inherit = {sizeof inherit, NULL, TRUE};
    HANDLE out_read, out_write;
    CreatePipe(&out_read, &out_write, &inherit, 0);
    SetHandleInformation(out_read, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW start = {0};
    start.cb = sizeof start;
    start.dwFlags = STARTF_USESTDHANDLES;
    start.hStdOutput = out_write;
    start.hStdError = out_write;
    start.hStdInput = NULL;
    PROCESS_INFORMATION started;
    HCURSOR was = SetCursor(LoadCursorW(NULL, IDC_WAIT));
    BOOL ok = CreateProcessW(NULL, command, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, own_folder, &start, &started);
    CloseHandle(out_write);
    free(command);
    if (!ok) {
        CloseHandle(out_read);
        SetCursor(was);
        return NULL;
    }
    size_t have = 0, room = 4096;
    char *bytes = malloc(room);
    DWORD got;
    while (ReadFile(out_read, bytes + have, (DWORD)(room - have - 1), &got, NULL) && got) {
        have += got;
        if (room - have < 1024) bytes = realloc(bytes, room *= 2);
    }
    WaitForSingleObject(started.hProcess, 60000);
    *code = 1;
    GetExitCodeProcess(started.hProcess, code);
    CloseHandle(started.hProcess);
    CloseHandle(started.hThread);
    CloseHandle(out_read);
    SetCursor(was);
    wchar_t *text = utf8_to_wide(bytes, (int)have);
    free(bytes);
    wchar_t *to = text;   /* (Windows line ends: the \r taken out, so no line ends in a space) */
    for (wchar_t *c = text; *c; c++)
        if (*c != L'\r') *to++ = *c;
    *to = 0;
    return text;
}

static BOOL write_utf8_file(const wchar_t *path, const wchar_t *text)
{
    int n;
    char *bytes = wide_to_utf8(text, &n);
    HANDLE f = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_TEMPORARY, NULL);
    DWORD written = 0;
    BOOL ok = f != INVALID_HANDLE_VALUE && WriteFile(f, bytes, (DWORD)n, &written, NULL) && written == (DWORD)n;
    if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
    free(bytes);
    return ok;
}

static wchar_t *read_utf8_file(const wchar_t *path)
{
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return NULL;
    DWORD size = GetFileSize(f, NULL), got = 0;
    char *bytes = malloc((size_t)size + 1);
    ReadFile(f, bytes, size, &got, NULL);
    CloseHandle(f);
    wchar_t *text = utf8_to_wide(bytes, (int)got);
    free(bytes);
    return text;
}

static void ai_temp_paths(void)
{
    wchar_t temp[MAX_PATH];
    GetTempPathW(MAX_PATH, temp);
    swprintf(ai_request_path, MAX_PATH, L"%lsalankar-studio-ask-%lu-%d.txt", temp, GetCurrentProcessId(), tab_id);
    swprintf(ai_program_path, MAX_PATH, L"%lsalankar-studio-answer-%lu-%d.alk", temp,
             GetCurrentProcessId(), tab_id);
    swprintf(ai_output_path, MAX_PATH, L"%lsalankar-studio-output-%lu-%d.txt", temp, GetCurrentProcessId(), tab_id);
    swprintf(ai_pictures_path, MAX_PATH, L"%lsalankar-studio-pictures-%lu-%d.txt", temp, GetCurrentProcessId(),
             tab_id);
}

static void delete_written_pictures(const wchar_t *list);   /* (pictures.c) */

/* What 'alankar ask-ai estimate' (or fix-estimate) said, as the sentence to show: FALSE, with the reason, if none. */
static BOOL estimate_text(const wchar_t *said, DWORD code, wchar_t *text, size_t size)
{
    /* (one line of JSON; the "text" field is the sentence to show) */
    const wchar_t *field = code == 0 ? wcsstr(said, L"\"text\": \"") : NULL;
    if (field) {
        field += 9;
        size_t i = 0;
        for (const wchar_t *c = field; *c && *c != L'"' && i + 1 < size; c++) {
            if (*c == L'\\' && c[1]) c++;
            text[i++] = *c;
        }
        text[i] = 0;
    } else {
        const wchar_t *reason = wcsstr(said, L"AI: ");
        swprintf(text, size, L"%ls", reason ? reason + 4 : said);
    }
    return field != NULL;
}

static BOOL write_pictures(const wchar_t *list);   /* (pictures.c) */
static int pictures_to_send(void);

/* The pictures added, written for this one request (and deleted when it is done): ' --pictures "LIST"', or "" if
 * there are none. FALSE if they couldn't be written. */
static BOOL pictures_words(wchar_t *words, size_t size)
{
    words[0] = 0;
    if (!pictures_to_send()) return TRUE;
    if (!write_pictures(ai_pictures_path)) return FALSE;
    swprintf(words, size, L" --pictures \"%ls\"", ai_pictures_path);
    return TRUE;
}

/* The rough cost line for what is typed ('alankar ask-ai estimate'): FALSE, with the reason in text, if none. */
static BOOL ai_estimate(const wchar_t *request, wchar_t *text, size_t size)
{
    ai_temp_paths();
    wchar_t with[MAX_PATH + 20];
    if (!write_utf8_file(ai_request_path, request) || !pictures_words(with, MAX_PATH + 20)) {
        DeleteFileW(ai_request_path);
        swprintf(text, size, L"Studio couldn't write the request to its temporary folder.");
        return FALSE;
    }
    wchar_t words[MAX_PATH * 2 + 400];
    swprintf(words, MAX_PATH * 2 + 400, L"estimate %ls \"%ls\" \"%ls\"%ls", ai_provider, ai_model, ai_request_path,
             with);
    DWORD code;
    wchar_t *said = ask_alankar(words, &code);
    DeleteFileW(ai_request_path);
    delete_written_pictures(ai_pictures_path);
    if (!said) {
        swprintf(text, size, L"Alankar couldn't be started, so Ask AI can't work.");
        return FALSE;
    }
    BOOL found = estimate_text(said, code, text, size);
    free(said);
    return found;
}

static void set_asking(BOOL asking)
{
    if (in_background) return;   /* (the Run button is the current tab's) */
    SetWindowTextW(run_button, asking ? L"\x25A0  Stop AI" : L"\x25B6  Run   (F5)");
    InvalidateRect(run_button, NULL, TRUE);
}

static DWORD WINAPI read_ai_output(LPVOID given)
{
    Reading *r = given;
    char buffer[4096 + 4];
    int kept = 0;
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(r->out, buffer + kept, 4096, &got, NULL) || got == 0) break;
        int n = kept + (int)got, whole = n, back = 0;
        while (back < 3 && back < n && ((unsigned char)buffer[n - 1 - back] & 0xC0) == 0x80) back++;
        if (back < n) {
            unsigned char lead = (unsigned char)buffer[n - 1 - back];
            int needs = lead >= 0xF0 ? 4 : lead >= 0xE0 ? 3 : lead >= 0xC0 ? 2 : 1;
            if (needs > back + 1) whole = n - back - 1;
        }
        PostMessageW(window, WM_APP_AI_OUTPUT, (WPARAM)r->id, (LPARAM)utf8_to_wide(buffer, whole));
        kept = n - whole;
        memmove(buffer, buffer + whole, (size_t)kept);
    }
    WaitForSingleObject(r->process, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(r->process, &code);
    PostMessageW(window, WM_APP_AI_DONE, code, (LPARAM)r->id);
    free(r);
    return 0;
}

/* 'alankar ask-ai WORDS' in the background (write, or fix); what it says appears in the output panel. */
static void ai_start(const wchar_t *words, const wchar_t *heading)
{
    wchar_t python[MAX_PATH];
    if (!alankar_python(python)) {
        append_output(L"Alankar isn't beside Studio, so Ask AI can't work.\n", COLOUR_MISTAKE, 0);
        return;
    }
    size_t size = wcslen(python) + wcslen(words) + 64;
    wchar_t *command = malloc(size * sizeof(wchar_t));
    swprintf(command, size, L"\"%ls\" -E -s -X utf8 -m alankar ask-ai %ls", python, words);
    SECURITY_ATTRIBUTES inherit = {sizeof inherit, NULL, TRUE};
    HANDLE out_read, out_write;
    CreatePipe(&out_read, &out_write, &inherit, 0);
    SetHandleInformation(out_read, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW start = {0};
    start.cb = sizeof start;
    start.dwFlags = STARTF_USESTDHANDLES;
    start.hStdOutput = out_write;
    start.hStdError = out_write;
    PROCESS_INFORMATION started;
    ai_job = CreateJobObjectW(NULL, NULL);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits = {0};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    SetInformationJobObject(ai_job, JobObjectExtendedLimitInformation, &limits, sizeof limits);
    BOOL ok = CreateProcessW(NULL, command, NULL, NULL, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED, NULL, own_folder,
                             &start, &started);
    CloseHandle(out_write);
    free(command);
    if (!ok) {
        CloseHandle(out_read);
        CloseHandle(ai_job);
        ai_job = NULL;
        DeleteFileW(ai_request_path);
        DeleteFileW(ai_output_path);
        delete_written_pictures(ai_pictures_path);
        append_output(L"Alankar couldn't be started, so Ask AI can't work.\n", COLOUR_MISTAKE, 0);
        return;
    }
    AssignProcessToJobObject(ai_job, started.hProcess);
    ResumeThread(started.hThread);
    CloseHandle(started.hThread);
    ai_process = started.hProcess;
    ai_out = out_read;
    ai_stopping = FALSE;
    append_output(heading, COLOUR_STUDIO, CFE_BOLD);
    ai_reader = CreateThread(NULL, 0, read_ai_output, reading(out_read, started.hProcess), 0, NULL);
    set_asking(TRUE);
}

/* Send: 'alankar ask-ai write'. */
static void ai_send(const wchar_t *request)
{
    clear_output();
    ai_temp_paths();
    DeleteFileW(ai_program_path);
    wchar_t with[MAX_PATH + 20];
    if (!write_utf8_file(ai_request_path, request) || !pictures_words(with, MAX_PATH + 20)) {
        DeleteFileW(ai_request_path);
        append_output(L"Studio couldn't write the request to its temporary folder.\n", COLOUR_MISTAKE, 0);
        return;
    }
    wchar_t words[MAX_PATH * 4 + 400];
    swprintf(words, MAX_PATH * 4 + 400, L"write %ls \"%ls\" \"%ls\" \"%ls\"%ls", ai_provider, ai_model,
             ai_request_path, ai_program_path, with);
    ai_fixing = FALSE;
    ai_start(words, L"Ask AI ...\n");
}

static void ai_stop(void)
{
    if (!ai_process) return;
    ai_stopping = TRUE;
    TerminateJobObject(ai_job, 1);
}

static void write_test_ask_report(DWORD code);
static void review_answer(void);   /* (review.c) */

/* The AI's answer (PROGRAM, kept) for the tab in the globals: kept with what it would replace (the selection, or all
   of it), and reviewed now if the tab is shown, or when it is (another tab's: tabs.c). */
static void ai_answered(wchar_t *program, DWORD code)
{
    CHARRANGE chosen;
    SendMessageW(editor, EM_EXGETSEL, 0, (LPARAM)&chosen);
    BOOL all = ai_fixing || chosen.cpMin == chosen.cpMax;
    free(ai_answer);
    ai_answer = program;
    ai_answer_code = code;
    ai_answer_fixing = ai_fixing;
    ai_answer_from = all ? 0 : chosen.cpMin;
    ai_answer_to = all ? -1 : chosen.cpMax;
    ai_fixing = FALSE;
    if (in_background) {
        append_output(L"\nThe AI's answer is ready: its changes are shown when you open this tab.\n", COLOUR_STUDIO,
                      CFE_BOLD);
        return;
    }
    review_answer();
}

/* The answer: its changes shown first (review.c); what the person applies replaces the selection, or the whole
   program (Ctrl+Z puts it back). Never run. */
static void ai_done(DWORD code)
{
    WaitForSingleObject(ai_reader, INFINITE);
    CloseHandle(ai_reader);
    CloseHandle(ai_process);
    CloseHandle(ai_out);
    CloseHandle(ai_job);
    ai_reader = ai_process = ai_out = ai_job = NULL;
    set_asking(FALSE);
    DeleteFileW(ai_request_path);
    DeleteFileW(ai_output_path);
    delete_written_pictures(ai_pictures_path);   /* (sent, or not: either way, not kept) */
    wchar_t *program = (code == 0 || code == 2) && !ai_stopping ? read_utf8_file(ai_program_path) : NULL;
    DeleteFileW(ai_program_path);
    if (ai_stopping) {
        append_output(L"\nStopped: nothing was put in the editor.\n", COLOUR_STUDIO, CFE_BOLD);
    } else if (ai_fixing && (code == 3 || code == 4)) {
        /* (3: nothing to fix, the AI wasn't asked; 4: no try was better. Either way the program is as it was) */
        append_output(L"\nThe program is as it was.\n", COLOUR_STUDIO, CFE_BOLD);
    } else if (program && program[0]) {
        ai_answered(program, code);   /* (which writes a test's report, once it is reviewed) */
        return;
    } else {
        append_output(L"\nNothing was put in the editor.\n", COLOUR_MISTAKE, CFE_BOLD);
    }
    ai_fixing = FALSE;
    free(program);
    if (test_ask_out[0]) write_test_ask_report(code);
}

/* ---- small popup windows (settings, asking) --------------------------------------------------------------------- */

static int popup_result;
static WNDPROC popup_handler;

static HWND popup_control(HWND parent, const wchar_t *kind, const wchar_t *text, DWORD style, int x, int y, int w,
                          int h, int id)
{
    HWND control = CreateWindowExW(!wcscmp(kind, L"EDIT") ? WS_EX_CLIENTEDGE : 0, kind, text,
                                   WS_CHILD | WS_VISIBLE | style, scale(x), scale(y), scale(w), scale(h), parent,
                                   (HMENU)(INT_PTR)id, instance, NULL);
    SendMessageW(control, WM_SETFONT, (WPARAM)ui_font, TRUE);
    return control;
}

static HWND popup_warning;   /* the text shown in red: a problem (the model can't see pictures, ...), or NULL */
static BOOL picture_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l, LRESULT *result);   /* (pictures.c) */

static LRESULT CALLBACK popup_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    if (message == WM_CLOSE) {
        popup_result = 0;
        DestroyWindow(hwnd);
        return 0;
    }
    if (message == WM_CTLCOLORSTATIC) {
        SetBkMode((HDC)w, TRANSPARENT);
        if ((HWND)l == popup_warning) SetTextColor((HDC)w, COLOUR_MISTAKE);
        return (LRESULT)GetSysColorBrush(COLOR_WINDOW);
    }
    LRESULT pictures_said;
    if (picture_messages(hwnd, message, w, l, &pictures_said)) return pictures_said;
    if (popup_handler) {   /* (-1: not handled there) */
        LRESULT handled = popup_handler(hwnd, message, w, l);
        if (handled != -1) return handled;
    }
    return DefWindowProcW(hwnd, message, w, l);
}

static HWND make_popup(const wchar_t *title, int width, int height, WNDPROC handler)
{
    static BOOL registered;
    if (!registered) {
        WNDCLASSW kind = {0};
        kind.lpfnWndProc = popup_messages;
        kind.hInstance = instance;
        kind.lpszClassName = L"AlankarStudioPopup";
        kind.hCursor = LoadCursorW(NULL, IDC_ARROW);
        kind.hbrBackground = GetSysColorBrush(COLOR_WINDOW);
        RegisterClassW(&kind);
        registered = TRUE;
    }
    popup_handler = handler;
    RECT around;
    GetWindowRect(window, &around);
    RECT size = {0, 0, scale(width), scale(height)};
    AdjustWindowRectExForDpi(&size, WS_CAPTION | WS_SYSMENU, FALSE, WS_EX_DLGMODALFRAME, dpi);
    int w = size.right - size.left, h = size.bottom - size.top;
    return CreateWindowExW(WS_EX_DLGMODALFRAME | WS_EX_CONTROLPARENT, L"AlankarStudioPopup", title,
                           WS_CAPTION | WS_SYSMENU | WS_CLIPCHILDREN,
                           around.left + (around.right - around.left - w) / 2,
                           around.top + (around.bottom - around.top - h) / 2, w, h, window, NULL, instance, NULL);
}

/* Shown until it is closed; Studio's own window waits. popup_result: what closed it (1: OK or Send). */
static int show_popup(HWND popup, HWND first)
{
    popup_result = 0;
    EnableWindow(window, FALSE);
    ShowWindow(popup, SW_SHOW);
    SetFocus(first);
    MSG msg;
    while (IsWindow(popup) && GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (!IsDialogMessageW(popup, &msg)) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    EnableWindow(window, TRUE);
    SetForegroundWindow(window);
    popup_handler = NULL;
    return popup_result;
}

/* ---- fitting a popup to its text ---------------------------------------------------------------------------------
 * The asking popups (Ask AI, Fix with AI) are stacked from the top: each text as tall as it needs at this scaling,
 * measured with the popup's own font at its own width (a text's lines don't scale exactly with the scaling: at some,
 * three lines need more than three times one), then the buttons, and the popup is made to fit. Done again when a text
 * changes (the cost shown). */

typedef struct {
    HWND control;
    int kind;      /* FIT_TEXT: as tall as its text; FIT_FIXED: always this tall; FIT_CHECK: a tick box's text;
                      FIT_PICTURES: the Add button and the previews (pictures.c) */
    int at_least;  /* (points, at 100%) */
} FitRow;
enum { FIT_TEXT, FIT_FIXED, FIT_CHECK, FIT_PICTURES };
static int strip_height(void);   /* (pictures.c) */

static FitRow fit_rows[8];
static int fit_count;
static HWND fit_popup_window, fit_send, fit_cancel;

/* How tall a control's text is, in pixels, wrapped at WIDTH pixels (as a STATIC or a multi-line button draws it). */
static int text_height(HWND control, int width)
{
    int n = GetWindowTextLengthW(control);
    wchar_t *text = calloc((size_t)n + 1, sizeof(wchar_t));
    GetWindowTextW(control, text, n + 1);
    HDC dc = GetDC(control);
    HGDIOBJ was = SelectObject(dc, ui_font);
    RECT room = {0, 0, width, 0};
    DrawTextW(dc, text[0] ? text : L" ", -1, &room, DT_CALCRECT | DT_WORDBREAK | DT_EXPANDTABS | DT_EDITCONTROL);
    SelectObject(dc, was);
    ReleaseDC(control, dc);
    free(text);
    return room.bottom - room.top;
}

static void fit_popup(void)
{
    if (!fit_count || !IsWindow(fit_popup_window)) return;
    int left = scale(16), width = scale(588), gap = scale(8), y = scale(12), heights[8], total = 0;
    for (int i = 0; i < fit_count; i++) {
        const FitRow *row = &fit_rows[i];
        int h = scale(row->at_least);
        if (row->kind == FIT_TEXT) {
            int needed = text_height(row->control, width);
            if (needed > h) h = needed;
        } else if (row->kind == FIT_CHECK) {   /* (the box and the space after it, then the text) */
            int box = GetSystemMetricsForDpi(SM_CXMENUCHECK, dpi) + scale(6);
            int needed = text_height(row->control, width - box) + scale(4);
            if (needed > h) h = needed;
        } else if (row->kind == FIT_PICTURES) {
            h = scale(strip_height());
        }
        heights[i] = h;
        total += h + gap;
    }
    {   /* (taller than the screen, with two rows of pictures at a large scaling: the typing box gives way first,
           down to three lines) */
        MONITORINFO screen = {sizeof screen};
        GetMonitorInfoW(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &screen);
        int room = screen.rcWork.bottom - screen.rcWork.top - scale(12 + 4 + 30 + 14) - 2 * scale(40);
        for (int i = 0; i < fit_count && total > room; i++)
            if (fit_rows[i].kind == FIT_FIXED) {
                int less = min(total - room, heights[i] - scale(60));
                if (less > 0) heights[i] -= less, total -= less;
            }
    }
    for (int i = 0; i < fit_count; i++) {
        SetWindowPos(fit_rows[i].control, NULL, left, y, width, heights[i], SWP_NOZORDER | SWP_NOACTIVATE);
        y += heights[i] + gap;
    }
    y += scale(4);
    SetWindowPos(fit_send, NULL, scale(374), y, scale(120), scale(30), SWP_NOZORDER | SWP_NOACTIVATE);
    SetWindowPos(fit_cancel, NULL, scale(504), y, scale(100), scale(30), SWP_NOZORDER | SWP_NOACTIVATE);
    int want_w = scale(620), want_h = y + scale(30) + scale(14);
    RECT size = {0, 0, want_w, want_h};
    AdjustWindowRectExForDpi(&size, WS_CAPTION | WS_SYSMENU, FALSE, WS_EX_DLGMODALFRAME, dpi);
    int w = size.right - size.left, h = size.bottom - size.top;
    {   /* (the frame Windows really draws can differ from the one worked out: corrected by what the inside is) */
        RECT inside, outside;
        GetClientRect(fit_popup_window, &inside);
        GetWindowRect(fit_popup_window, &outside);
        if (inside.right > 0 && inside.bottom > 0) {
            w = want_w + (outside.right - outside.left) - inside.right;
            h = want_h + (outside.bottom - outside.top) - inside.bottom;
        }
    }
    RECT now, around;
    GetWindowRect(fit_popup_window, &now);
    GetWindowRect(window, &around);
    int x = now.left, top = now.top;
    if (!IsWindowVisible(fit_popup_window)) {   /* (before it is shown: centred on Studio, as make_popup does) */
        x = around.left + (around.right - around.left - w) / 2;
        top = around.top + (around.bottom - around.top - h) / 2;
    }
    SetWindowPos(fit_popup_window, NULL, x, top, w, h, SWP_NOZORDER | SWP_NOACTIVATE);
    InvalidateRect(fit_popup_window, NULL, TRUE);
}

/* A text in the popup changed: set it, and fit the popup to it. */
static void set_popup_text(HWND control, const wchar_t *text)
{
    if (popup_warning == control) popup_warning = NULL;
    SetWindowTextW(control, text);
    fit_popup();
}

/* A problem: shown in red, until the text is set again. */
static wchar_t test_warning[1024];   /* (for tests: the last problem shown in red) */

static void set_popup_warning(HWND control, const wchar_t *text)
{
    wcscpy_s(test_warning, 1024, text);
    SetWindowTextW(control, text);
    popup_warning = control;
    fit_popup();
}

#include "pictures.c"   /* pictures and short videos for Ask AI and Fix with AI */
#include "review.c"     /* the AI's changes, shown before they go into the editor */

/* ---- AI settings ------------------------------------------------------------------------------------------------ */

static HWND set_on, set_provider, set_model, set_key, set_key_shown, set_save_key, set_remove_key;

static int chosen_provider(void)
{
    int i = (int)SendMessageW(set_provider, CB_GETCURSEL, 0, 0);
    return i >= 0 && i < AI_PROVIDER_COUNT ? i : -1;
}

/* The models to choose from: the dated price table's, or (Find models) those Ollama or LM Studio has. */
static void fill_models(BOOL ask_local)
{
    int i = chosen_provider();
    if (i < 0) return;
    wchar_t typed[256];
    GetWindowTextW(set_model, typed, 256);
    SendMessageW(set_model, CB_RESETCONTENT, 0, 0);
    if (!AI_PROVIDERS[i].needs_key && !ask_local) {
        SetWindowTextW(set_model, typed);
        return;
    }
    wchar_t words[64];
    swprintf(words, 64, L"models %ls", AI_PROVIDERS[i].id);
    DWORD code;
    wchar_t *said = ask_alankar(words, &code);
    if (!said || code) {
        MessageBoxW(GetParent(set_model), said && wcsstr(said, L"AI: ") ? wcsstr(said, L"AI: ") + 4
                    : L"The models couldn't be listed.", L"AI settings", MB_ICONINFORMATION);
        SetWindowTextW(set_model, typed);
        free(said);
        return;
    }
    wchar_t *next = NULL, *first = NULL;
    for (wchar_t *line = wcstok(said, L"\n", &next); line; line = wcstok(NULL, L"\n", &next)) {
        while (*line == L' ') line++;
        if (!*line) continue;
        if (!first) first = line;
        SendMessageW(set_model, CB_ADDSTRING, 0, (LPARAM)line);
    }
    BOOL known = typed[0] && SendMessageW(set_model, CB_FINDSTRINGEXACT, (WPARAM)-1, (LPARAM)typed) != CB_ERR;
    SetWindowTextW(set_model, known ? typed : first ? first : typed);
    if (!first && ask_local)
        MessageBoxW(GetParent(set_model), L"No models were found there. Download one first (in LM Studio, or with "
                    L"'ollama pull'), then press Find models again.", L"AI settings", MB_ICONINFORMATION);
    free(said);
}

static void show_key_state(void)
{
    int i = chosen_provider();
    BOOL needs = i >= 0 && AI_PROVIDERS[i].needs_key;
    wchar_t text[96] = L"No key needed: it runs on this computer.";
    if (needs) key_shown(AI_PROVIDERS[i].id, text, 96);
    SetWindowTextW(set_key_shown, text);
    EnableWindow(set_key, needs);
    EnableWindow(set_save_key, needs);
    EnableWindow(set_remove_key, needs);
}

static LRESULT CALLBACK settings_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    (void)l;
    if (message != WM_COMMAND) return -1;
    int id = LOWORD(w), i = chosen_provider();
    if (id == ID_SET_PROVIDER && HIWORD(w) == CBN_SELCHANGE) {
        SetWindowTextW(set_model, L"");
        fill_models(FALSE);
        show_key_state();
    } else if (id == ID_SET_FIND && i >= 0) {
        fill_models(TRUE);
    } else if (id == ID_SET_SAVE_KEY && i >= 0) {
        int n = GetWindowTextLengthW(set_key);
        wchar_t *key = calloc((size_t)n + 1, sizeof(wchar_t));
        GetWindowTextW(set_key, key, n + 1);
        BOOL saved = n > 0 && save_key(AI_PROVIDERS[i].id, key);
        SecureZeroMemory(key, (size_t)n * sizeof(wchar_t));
        free(key);
        SetWindowTextW(set_key, L"");
        show_key_state();
        if (!saved) MessageBoxW(hwnd, n ? L"The key couldn't be saved in Windows Credential Manager."
                                        : L"Paste your key first.", L"AI settings", MB_ICONWARNING);
    } else if (id == ID_SET_REMOVE_KEY && i >= 0) {
        delete_key(AI_PROVIDERS[i].id);
        show_key_state();
    } else if (id == ID_POPUP_OK || id == IDOK) {   /* (IDOK: Enter) */
        ai_on = SendMessageW(set_on, BM_GETCHECK, 0, 0) == BST_CHECKED;
        wcscpy_s(ai_provider, 32, i >= 0 ? AI_PROVIDERS[i].id : L"");
        GetWindowTextW(set_model, ai_model, 256);
        for (size_t n = wcslen(ai_model); n && iswspace(ai_model[n - 1]); n--) ai_model[n - 1] = 0;
        wchar_t *start = ai_model;
        while (iswspace(*start)) start++;
        memmove(ai_model, start, (wcslen(start) + 1) * sizeof(wchar_t));
        save_ai_settings();
        popup_result = 1;
        DestroyWindow(hwnd);
    } else if (id == ID_POPUP_CANCEL || id == IDCANCEL) {
        DestroyWindow(hwnd);
    } else {
        return -1;
    }
    return 0;
}

static void ai_settings(void)
{
    load_ai_settings();
    HWND popup = make_popup(L"AI settings", 560, 352, settings_messages);
    set_on = popup_control(popup, L"BUTTON", L"Turn on Ask AI (it is off until you turn it on; Studio works fully "
                           L"without it)", BS_AUTOCHECKBOX | WS_TABSTOP, 16, 14, 528, 24, ID_SET_ON);
    SendMessageW(set_on, BM_SETCHECK, ai_on ? BST_CHECKED : BST_UNCHECKED, 0);
    popup_control(popup, L"STATIC", L"AI:", 0, 16, 54, 70, 22, 0);
    set_provider = popup_control(popup, L"COMBOBOX", L"", CBS_DROPDOWNLIST | WS_VSCROLL | WS_TABSTOP, 90, 50, 454,
                                 200, ID_SET_PROVIDER);
    for (int i = 0; i < AI_PROVIDER_COUNT; i++)
        SendMessageW(set_provider, CB_ADDSTRING, 0, (LPARAM)AI_PROVIDERS[i].name);
    popup_control(popup, L"STATIC", L"Model:", 0, 16, 92, 70, 22, 0);
    set_model = popup_control(popup, L"COMBOBOX", L"", CBS_DROPDOWN | CBS_AUTOHSCROLL | WS_VSCROLL | WS_TABSTOP, 90,
                              88, 330, 240, ID_SET_MODEL);
    popup_control(popup, L"BUTTON", L"Find models", WS_TABSTOP, 430, 87, 114, 28, ID_SET_FIND);
    popup_control(popup, L"STATIC", L"Your key:", 0, 16, 138, 70, 22, 0);
    set_key = popup_control(popup, L"EDIT", L"", ES_PASSWORD | ES_AUTOHSCROLL | WS_TABSTOP, 90, 134, 330, 26,
                            ID_SET_KEY);
    SendMessageW(set_key, EM_SETCUEBANNER, TRUE, (LPARAM)L"Paste your API key here");
    set_save_key = popup_control(popup, L"BUTTON", L"Save key", WS_TABSTOP, 430, 133, 114, 28, ID_SET_SAVE_KEY);
    set_key_shown = popup_control(popup, L"STATIC", L"", 0, 90, 168, 330, 22, ID_SET_KEY_SHOWN);
    set_remove_key = popup_control(popup, L"BUTTON", L"Remove key", WS_TABSTOP, 430, 166, 114, 28, ID_SET_REMOVE_KEY);
    popup_control(popup, L"STATIC", L"Keys are kept only in Windows Credential Manager, never in a file, and are never "
                  L"shown again in full. Before anything is sent, Studio shows the model and a rough cost, and waits "
                  L"for you to press Send. What the AI writes never runs until you press Run.", 0, 16, 210, 528, 80, 0);
    popup_control(popup, L"BUTTON", L"OK", BS_DEFPUSHBUTTON | WS_TABSTOP, 330, 306, 100, 30, ID_POPUP_OK);
    popup_control(popup, L"BUTTON", L"Cancel", WS_TABSTOP, 444, 306, 100, 30, ID_POPUP_CANCEL);
    for (int i = 0; i < AI_PROVIDER_COUNT; i++)
        if (!wcscmp(AI_PROVIDERS[i].id, ai_provider)) SendMessageW(set_provider, CB_SETCURSEL, (WPARAM)i, 0);
    SetWindowTextW(set_model, ai_model);
    if (chosen_provider() >= 0 && AI_PROVIDERS[chosen_provider()].needs_key) fill_models(FALSE);
    show_key_state();
    show_popup(popup, set_on);
}

/* ---- asking ----------------------------------------------------------------------------------------------------- */

static HWND ask_text, ask_cost, ask_send;
static BOOL cost_shown;   /* Send is a second press: the cost is shown first, for exactly what is typed */

static wchar_t test_pictures_sent[PICTURES_MOST * 210];   /* (for tests: what the pictures sent were) */

static void ask_cost_again(void)
{
    cost_shown = FALSE;   /* (changed: the cost is shown again before Send) */
    SetWindowTextW(ask_send, L"See the cost");
    set_popup_text(ask_cost, L"Press See the cost (or Ctrl+Enter): Studio shows the model and a rough cost before "
                   L"anything is sent.");
}

/* Pictures were added or removed: the cost is shown again (or, if one couldn't be added, why, in red). */
static void ask_pictures_changed(void)
{
    ask_cost_again();
    if (picture_problem[0]) set_popup_warning(ask_cost, picture_problem);
}

static LRESULT CALLBACK ask_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    (void)l;
    if (message != WM_COMMAND) return -1;
    int id = LOWORD(w);
    if (id == ID_ASK_TEXT && HIWORD(w) == EN_CHANGE && cost_shown) {
        ask_cost_again();
    } else if (id == ID_ASK_SEND || id == IDOK) {
        int n = GetWindowTextLengthW(ask_text);
        wchar_t *request = calloc((size_t)n + 1, sizeof(wchar_t));
        GetWindowTextW(ask_text, request, n + 1);
        if (!n) {
            set_popup_text(ask_cost, picture_count ? L"Say what you want first: the pictures go with your words."
                                                   : L"Describe the program you want first.");
        } else if (!cost_shown) {
            wchar_t text[1024];
            cost_shown = ai_estimate(request, text, 1024);
            if (cost_shown) {   /* (if not: why, in red; a model that can't see the pictures is named, and which can) */
                set_popup_text(ask_cost, text);
                SetWindowTextW(ask_send, L"Send");
                wcscpy_s(test_cost_shown, 1024, text);
            } else {
                set_popup_warning(ask_cost, text);
                if (test_ask_out[0]) PostMessageW(hwnd, WM_COMMAND, ID_POPUP_CANCEL, 0);   /* (a test: not sent) */
            }
        } else {
            test_cost_before_send = test_cost_shown[0] != 0;
            GetWindowTextW(picture_strip, test_pictures_sent, PICTURES_MOST * 210);
            ai_send(request);
            popup_result = 1;
            DestroyWindow(hwnd);
        }
        free(request);
    } else if (id == ID_POPUP_CANCEL || id == IDCANCEL) {
        DestroyWindow(hwnd);
    } else {
        return -1;
    }
    return 0;
}

/* The description box keeps Enter for new lines, but Tab and Shift+Tab move on (to See the cost, Send, Cancel), and
 * Ctrl+Enter presses See the cost, then Send: all of it works from the keyboard. (Found in the clean VM: a box of
 * several lines otherwise keeps Tab for itself.) */
static LRESULT CALLBACK ask_text_keys(HWND hwnd, UINT message, WPARAM w, LPARAM l, UINT_PTR id, DWORD_PTR data)
{
    (void)id;
    (void)data;
    BOOL control = GetKeyState(VK_CONTROL) < 0;
    if (message == WM_KEYDOWN && w == VK_TAB && !control) {
        SetFocus(GetNextDlgTabItem(GetParent(hwnd), hwnd, GetKeyState(VK_SHIFT) < 0));
        return 0;
    }
    if (message == WM_KEYDOWN && w == VK_RETURN && control) {
        PostMessageW(GetParent(hwnd), WM_COMMAND, ID_ASK_SEND, 0);
        return 0;
    }
    if (message == WM_CHAR && ((w == L'\t' && !control) || w == L'\n')) return 0;   /* (Tab's, and Ctrl+Enter's ^J) */
    /* Ctrl+V (or Paste): a picture, or files copied in File Explorer, are added to the pictures; text is pasted. */
    if ((message == WM_PASTE || (message == WM_CHAR && w == 0x16)) && picture_strip
        && paste_pictures(GetParent(hwnd)))
        return 0;
    return DefSubclassProc(hwnd, message, w, l);
}

/* TRUE if the AI can be asked now: it is turned on, one is chosen, and nothing runs in this tab. If not, says why
 * (and, when it is off, offers AI settings). */
static BOOL ai_ready(const wchar_t *title)
{
    load_ai_settings();
    if (!ai_on || !find_provider(ai_provider)) {
        /* (off: nothing is started, nothing is sent) */
        if (test_ask_out[0]) {
            write_test_ask_report(0);
            return FALSE;
        }
        if (test_script_out[0]) {   /* (a test script: said in its report, not asked) */
            size_t at = wcslen(script_log);
            swprintf(script_log + at, 4096 - at, L"[%ls: Ask AI is off, nothing was sent] ", title);
            return FALSE;
        }
        if (MessageBoxW(window, ai_on ? L"Choose an AI in AI settings first." :
                        L"Ask AI is off. It writes a program from what you describe, or fixes one, using an AI you "
                        L"choose: Claude or OpenRouter with your own key, or a free model on this computer (Ollama, "
                        L"LM Studio).\n\nOpen AI settings to turn it on?", title, MB_YESNO | MB_ICONINFORMATION)
            == IDYES)
            ai_settings();
        return FALSE;
    }
    if (process || ai_process) {
        MessageBoxW(window, L"Wait for the program (or the AI) to finish, or press Stop, first.", title,
                    MB_ICONINFORMATION);
        return FALSE;
    }
    return TRUE;
}

static void ask_ai(void)
{
    if (!ai_ready(L"Ask AI")) return;
    const AiProvider *chosen = find_provider(ai_provider);
    wchar_t title[128];
    swprintf(title, 128, L"Ask AI: %ls", chosen->name);
    HWND popup = make_popup(title, 620, 330, ask_messages);
    HWND about_text = popup_control(popup, L"STATIC", L"Describe the program you want, in plain English. The AI "
                                    L"writes it into the editor (replacing what is selected, or the whole program); "
                                    L"nothing runs until you press Run.", 0, 16, 12, 588, 44, 0);
    ask_text = popup_control(popup, L"EDIT", L"", ES_MULTILINE | ES_AUTOVSCROLL | ES_WANTRETURN | WS_VSCROLL
                             | WS_TABSTOP, 16, 60, 588, 120, ID_ASK_TEXT);
    SendMessageW(ask_text, EM_SETLIMITTEXT, 4000, 0);
    SetWindowSubclass(ask_text, ask_text_keys, 1, 0);
    HWND strip = make_picture_strip(popup, 188);
    pictures_changed = ask_pictures_changed;
    ask_cost = popup_control(popup, L"STATIC", L"Press See the cost (or Ctrl+Enter): Studio shows the model and a "
                             L"rough cost before anything is sent.", 0, 16, 226, 588, 84, ID_ASK_COST);
    ask_send = popup_control(popup, L"BUTTON", L"See the cost", BS_DEFPUSHBUTTON | WS_TABSTOP, 374, 322, 120, 30,
                             ID_ASK_SEND);
    HWND cancel = popup_control(popup, L"BUTTON", L"Cancel", WS_TABSTOP, 504, 322, 100, 30, ID_POPUP_CANCEL);
    FitRow rows[] = {{about_text, FIT_TEXT, 0}, {ask_text, FIT_FIXED, 120}, {strip, FIT_PICTURES, 30},
                     {ask_cost, FIT_TEXT, 64}};
    memcpy(fit_rows, rows, sizeof rows);
    fit_count = (int)(sizeof rows / sizeof rows[0]);
    fit_popup_window = popup, fit_send = ask_send, fit_cancel = cancel;
    popup_warning = NULL;
    test_warning[0] = 0;
    fit_popup();
    cost_shown = FALSE;
    test_pictures_sent[0] = 0;
    if (test_ask_out[0]) {   /* --test-ask: type the request, See the cost, then Send, as a person would */
        wchar_t *request = read_utf8_file(test_ask_request);
        SetWindowTextW(ask_text, request ? request : L"");
        free(request);
        add_test_pictures();
        PostMessageW(popup, WM_COMMAND, ID_ASK_SEND, 0);
        PostMessageW(popup, WM_COMMAND, ID_ASK_SEND, 0);
    }
    show_popup(popup, ask_text);
    clear_pictures();   /* (kept only while the dialog is open: written, for Send, to files deleted when done) */
    if (test_ask_out[0] && !ai_process) write_test_ask_report(1);   /* (the cost couldn't be shown: not sent) */
}

/* ---- Fix with AI ------------------------------------------------------------------------------------------------ */

/* The program (saved first, as Run does), what it showed when it last ran, and what the person says it should do,
 * go to 'alankar ask-ai fix' (alankar/ai/fixer.py), which asks the AI for the whole program fixed, checks each try,
 * and (with the box ticked) test-runs it for 10 seconds, until one works or the tries run out. The answer replaces
 * the whole program in the editor (Ctrl+Z puts it back); it isn't saved, and isn't run, until Run is pressed. */

static HWND fix_text, fix_cost, fix_send, fix_run;
static HWND fix_game;   /* "Include what the game showed" (NULL when Fix with AI isn't open) */

static void fix_cost_again(void);

/* A picture's ✕ (or Delete): removed; the game's own picture unticks "Include what the game showed" with it. */
static void removed_by_person(int index)
{
    if (index >= 0 && index < picture_count && pictures[index].from_game && fix_game)
        SendMessageW(fix_game, BM_SETCHECK, BST_UNCHECKED, 0);
    remove_picture(index);
    picture_problem[0] = 0;
    pictures_were_changed();
}

/* "Include what the game showed", ticked: a hidden 10-second test run of the game now ('alankar ask-ai
 * game-picture', as Fix's own test runs), its last frame added to the pictures, to be seen (and removed, if not
 * wanted) before anything is sent. Unticked: that picture is removed. */
static void fix_game_picture(BOOL wanted)
{
    for (int i = picture_count - 1; i >= 0; i--)
        if (pictures[i].from_game) remove_picture(i);
    picture_problem[0] = 0;
    if (wanted) {
        wchar_t temp[MAX_PATH], picture[MAX_PATH], words[MAX_PATH * 2 + 64];
        GetTempPathW(MAX_PATH, temp);
        swprintf(picture, MAX_PATH, L"%lsalankar-studio-game-%lu-%d.png", temp, GetCurrentProcessId(), tab_id);
        swprintf(words, MAX_PATH * 2 + 64, L"game-picture \"%ls\" \"%ls\"", file_path, picture);
        set_popup_text(fix_cost, L"Test-running the game hidden for 10 seconds, for a picture of what it shows...");
        UpdateWindow(fix_cost);
        DWORD code = 1;
        wchar_t *said = ask_alankar(words, &code);
        BOOL added = said && code == 0
                     && add_picture_file(picture, L"what the game showed at the end of a 10-second hidden test run",
                                         L"The game at 10 s", TRUE);
        if (!added) {
            SendMessageW(fix_game, BM_SETCHECK, BST_UNCHECKED, 0);
            if (!said) swprintf(picture_problem, 600, L"Alankar couldn't be started, so the game couldn't be run.");
            else if (!picture_problem[0]) estimate_text(said, 1, picture_problem, 600);   /* (its words, after AI:) */
        }
        DeleteFileW(picture);   /* (the picture is in Studio's memory now; the file isn't kept) */
        free(said);
    }
    pictures_were_changed();
}

static void fix_pictures_changed(void)
{
    fix_cost_again();
    if (picture_problem[0]) set_popup_warning(fix_cost, picture_problem);
}

/* The files 'fix' and 'fix-estimate' read: what the person typed, and what the output panel shows. */
static BOOL fix_files(void)
{
    ai_temp_paths();
    int n = GetWindowTextLengthW(fix_text);
    wchar_t *expected = calloc((size_t)n + 1, sizeof(wchar_t)), *shown = get_text(output, FALSE);
    GetWindowTextW(fix_text, expected, n + 1);
    for (wchar_t *c = shown; *c; c++)
        if (*c == L'\r') *c = L'\n';
    BOOL ok = write_utf8_file(ai_request_path, expected) && write_utf8_file(ai_output_path, shown);
    free(expected);
    free(shown);
    return ok;
}

/* FALSE if the pictures couldn't be written. */
static BOOL fix_words(BOOL estimate, wchar_t *words, size_t size)
{
    BOOL run = SendMessageW(fix_run, BM_GETCHECK, 0, 0) == BST_CHECKED;
    wchar_t with[MAX_PATH + 20];
    if (!pictures_words(with, MAX_PATH + 20)) return FALSE;
    if (estimate)
        swprintf(words, size, L"fix-estimate %ls \"%ls\" \"%ls\" \"%ls\" \"%ls\"%ls%ls", ai_provider, ai_model,
                 file_path, ai_request_path, ai_output_path, run ? L"" : L" --no-run", with);
    else
        swprintf(words, size, L"fix %ls \"%ls\" \"%ls\" \"%ls\" \"%ls\" \"%ls\"%ls%ls", ai_provider, ai_model,
                 file_path, ai_request_path, ai_output_path, ai_program_path, run ? L"" : L" --no-run", with);
    return TRUE;
}

static void fix_cost_again(void)
{
    cost_shown = FALSE;   /* (changed: the cost is shown again before Send) */
    SetWindowTextW(fix_send, L"See the cost");
    set_popup_text(fix_cost, L"Press See the cost (or Ctrl+Enter): Studio shows the model and a rough cost before "
                   L"anything is sent.");
}

static LRESULT CALLBACK fix_messages(HWND hwnd, UINT message, WPARAM w, LPARAM l)
{
    (void)l;
    if (message != WM_COMMAND) return -1;
    int id = LOWORD(w);
    if ((id == ID_ASK_TEXT && HIWORD(w) == EN_CHANGE) || (id == ID_FIX_RUN && HIWORD(w) == BN_CLICKED)) {
        if (cost_shown) fix_cost_again();
    } else if (id == ID_FIX_GAME && HIWORD(w) == BN_CLICKED) {
        fix_game_picture(SendMessageW(fix_game, BM_GETCHECK, 0, 0) == BST_CHECKED);
    } else if (id == ID_ASK_SEND || id == IDOK) {
        wchar_t text[1024], words[MAX_PATH * 6 + 400];
        size_t at = MAX_PATH * 6 + 400;
        if (!fix_files()) {
            set_popup_warning(fix_cost, L"Studio couldn't write to its temporary folder.");
        } else if (!cost_shown) {
            DWORD code = 1;
            wchar_t *said = fix_words(TRUE, words, at) ? ask_alankar(words, &code) : NULL;
            if (said) {
                cost_shown = estimate_text(said, code, text, 1024);
                free(said);
            } else {
                swprintf(text, 1024, L"Alankar couldn't be started, so Fix with AI can't work.");
            }
            DeleteFileW(ai_request_path);
            DeleteFileW(ai_output_path);
            delete_written_pictures(ai_pictures_path);
            if (cost_shown) {   /* (if not: why, in red; a model that can't see the pictures is named, and which can) */
                set_popup_text(fix_cost, text);
                SetWindowTextW(fix_send, L"Send");
                wcscpy_s(test_cost_shown, 1024, text);
            } else {
                set_popup_warning(fix_cost, text);
                if (test_ask_out[0]) PostMessageW(hwnd, WM_COMMAND, ID_POPUP_CANCEL, 0);   /* (a test: not sent) */
            }
        } else if (!fix_words(FALSE, words, at)) {
            set_popup_warning(fix_cost, L"Studio couldn't write the pictures to its temporary folder.");
        } else {
            test_cost_before_send = test_cost_shown[0] != 0;
            GetWindowTextW(picture_strip, test_pictures_sent, PICTURES_MOST * 210);
            clear_output();
            DeleteFileW(ai_program_path);
            ai_fixing = TRUE;
            wchar_t heading[MAX_PATH + 64];
            swprintf(heading, MAX_PATH + 64, L"Fix %ls with AI ...\n", file_name(file_path));
            ai_start(words, heading);
            if (!ai_process) ai_fixing = FALSE;
            popup_result = 1;
            DestroyWindow(hwnd);
        }
    } else if (id == ID_POPUP_CANCEL || id == IDCANCEL) {
        DestroyWindow(hwnd);
    } else {
        return -1;
    }
    return 0;
}

/* The pictures and sounds the Output says aren't in the game's folder ("NAME isn't in your game's folder", from
 * the checker and from the game), each once, joined with ", ": FALSE if none. */
static BOOL missing_names(wchar_t *names, size_t size)
{
    names[0] = 0;
    wchar_t *shown = get_text(output, FALSE);
    size_t sign = wcslen(MISSING_SIGN);
    for (wchar_t *at = wcsstr(shown, MISSING_SIGN); at; at = wcsstr(at + sign, MISSING_SIGN)) {
        wchar_t *end = at;
        while (end > shown && end[-1] == L' ') end--;
        wchar_t *start = end;
        while (start > shown && !iswspace(start[-1])) start--;
        size_t length = (size_t)(end - start);
        if (!length || length > MAX_PATH) continue;
        wchar_t name[MAX_PATH + 1];
        wcsncpy_s(name, MAX_PATH + 1, start, length);
        BOOL seen = FALSE;   /* (each once: the checker says it, and the game again) */
        for (wchar_t *found = wcsstr(names, name); found && !seen; found = wcsstr(found + 1, name)) {
            wchar_t after = found[length];
            seen = (found == names || found[-1] == L' ') && (after == 0 || after == L',');
        }
        if (!seen && wcslen(names) + length + 3 < size) {
            if (names[0]) wcscat_s(names, size, L", ");
            wcscat_s(names, size, name);
        }
    }
    free(shown);
    return names[0] != 0;
}

/* Fix with AI, when the last run said pictures or sounds are missing: the AI can't make them, so Studio offers to,
 * as "Create the missing pictures and sounds" does (on this computer: no AI is asked, nothing is sent and it costs
 * nothing). TRUE: done here (made, or cancelled); FALSE: go on to the AI. */
static BOOL fix_missing_files_first(void)
{
    wchar_t names[1024];
    if (!files_missing || !missing_names(names, 1024)) return FALSE;
    wchar_t question[1400];
    swprintf(question, 1400, L"Your game's folder doesn't have these yet: %ls.\n\nAlankar can create the missing "
             L"pictures and sounds now, on this computer: no AI is asked, nothing is sent, and it costs nothing. Then "
             L"press Run.\n\nYes: create them.\nNo: send the program to the AI anyway.\nCancel: do neither.", names);
    int answer;
    if (test_script_out[0]) {   /* (a test script answers as it was told to; the report says it was asked) */
        answer = test_missing_answer ? test_missing_answer : IDCANCEL;
        size_t at = wcslen(script_log);
        swprintf(script_log + at, 4096 - at, L"[asked to create the missing files (%ls): %ls] ", names,
                 answer == IDYES ? L"yes" : answer == IDNO ? L"no" : L"cancel");
    } else {
        answer = MessageBoxW(window, question, L"Fix with AI: missing pictures and sounds",
                             MB_YESNOCANCEL | MB_ICONQUESTION);
    }
    if (answer == IDNO) return FALSE;
    if (answer == IDYES) make_placeholders();
    return TRUE;
}

static void fix_ai(void)
{
    if (fix_missing_files_first()) return;
    if (!ai_ready(L"Fix with AI")) return;
    /* (saved first, as Run does: the AI is told about the files in the program's folder, and each try is
       test-run there) */
    if (!save()) {
        if (test_ask_out[0]) write_test_ask_report(1);
        return;
    }
    const AiProvider *chosen = find_provider(ai_provider);
    wchar_t title[128], about[MAX_PATH + 400];
    swprintf(title, 128, L"Fix with AI: %ls", chosen->name);
    HWND popup = make_popup(title, 620, 380, fix_messages);
    swprintf(about, MAX_PATH + 400, L"The AI reads %ls, what it showed when it last ran, and what you say below, "
             L"then fixes the whole program. The fixed program replaces it in the editor, not saved: Ctrl+Z puts "
             L"back what was there.", file_name(file_path));
    HWND about_text = popup_control(popup, L"STATIC", about, 0, 16, 12, 588, 44, 0);
    HWND what_text = popup_control(popup, L"STATIC", L"What should it do, or what is wrong? (You can leave this "
                                   L"empty.)", 0, 16, 62, 588, 20, 0);
    fix_text = popup_control(popup, L"EDIT", L"", ES_MULTILINE | ES_AUTOVSCROLL | ES_WANTRETURN | WS_VSCROLL
                             | WS_TABSTOP, 16, 84, 588, 100, ID_ASK_TEXT);
    SendMessageW(fix_text, EM_SETLIMITTEXT, 4000, 0);
    SetWindowSubclass(fix_text, ask_text_keys, 1, 0);
    fix_run = popup_control(popup, L"BUTTON", L"Test-run each try for 10 seconds (a game runs hidden), to see that "
                            L"it works", BS_AUTOCHECKBOX | BS_MULTILINE | WS_TABSTOP, 16, 192, 588, 24, ID_FIX_RUN);
    SendMessageW(fix_run, BM_SETCHECK, test_fix_no_run ? BST_UNCHECKED : BST_CHECKED, 0);
    HWND strip = make_picture_strip(popup, 220);
    pictures_changed = fix_pictures_changed;
    fix_game = popup_control(popup, L"BUTTON", L"Include what the game showed: Studio runs the game hidden for 10 "
                             L"seconds now, and adds its last frame to the pictures above", BS_AUTOCHECKBOX
                             | BS_MULTILINE | WS_TABSTOP, 16, 256, 588, 24, ID_FIX_GAME);
    fix_cost = popup_control(popup, L"STATIC", L"", 0, 16, 288, 588, 104, ID_ASK_COST);
    fix_send = popup_control(popup, L"BUTTON", L"See the cost", BS_DEFPUSHBUTTON | WS_TABSTOP, 374, 400, 120, 30,
                             ID_ASK_SEND);
    HWND cancel = popup_control(popup, L"BUTTON", L"Cancel", WS_TABSTOP, 504, 400, 100, 30, ID_POPUP_CANCEL);
    FitRow rows[] = {{about_text, FIT_TEXT, 0}, {what_text, FIT_TEXT, 0}, {fix_text, FIT_FIXED, 100},
                     {fix_run, FIT_CHECK, 24}, {strip, FIT_PICTURES, 30}, {fix_game, FIT_CHECK, 24},
                     {fix_cost, FIT_TEXT, 64}};
    memcpy(fit_rows, rows, sizeof rows);
    fit_count = (int)(sizeof rows / sizeof rows[0]);
    fit_popup_window = popup, fit_send = fix_send, fit_cancel = cancel;
    popup_warning = NULL;
    test_warning[0] = 0;
    test_pictures_sent[0] = 0;
    fix_cost_again();   /* (sets the cost text, and fits the popup to all of it) */
    if (test_ask_out[0]) {   /* --test-fix: type what it should do, See the cost, then Send, as a person would */
        wchar_t *expected = read_utf8_file(test_ask_request);
        SetWindowTextW(fix_text, expected ? expected : L"");
        free(expected);
        add_test_pictures();
        if (GetEnvironmentVariableW(L"ALANKAR_STUDIO_TEST_GAME_PICTURE", NULL, 0)) {   /* (the box, ticked) */
            SendMessageW(fix_game, BM_SETCHECK, BST_CHECKED, 0);
            fix_game_picture(TRUE);
        }
        PostMessageW(popup, WM_COMMAND, ID_ASK_SEND, 0);
        PostMessageW(popup, WM_COMMAND, ID_ASK_SEND, 0);
    }
    show_popup(popup, fix_text);
    fix_game = NULL;
    clear_pictures();   /* (kept only while the dialog is open: written, for Send, to files deleted when done) */
    if (test_ask_out[0] && !ai_process) write_test_ask_report(1);   /* (the cost couldn't be shown: not sent) */
}

/* --test-ask: what Studio showed, what is in the editor, and whether anything ran; then close */
static void write_test_ask_report(DWORD code)
{
    wchar_t *shown = get_text(output, FALSE), *code_text = get_text(editor, FALSE);
    const wchar_t *reviewed = test_review ? test_review : L"";
    size_t n = wcslen(shown) + wcslen(code_text) + wcslen(test_cost_shown) + wcslen(test_pictures_sent)
               + wcslen(test_warning) + wcslen(reviewed) + 600;
    wchar_t *report = malloc(n * sizeof(wchar_t));
    swprintf(report, n, L"ai_on=%d\nprovider=%ls\nmodel=%ls\ncost_shown=%ls\ncost_before_send=%d\nexit=%lu\n"
             L"programs_run=%d\npictures_sent=%ls\nwarning=%ls\nreview=%ls\nreview_changes=%d\nreview_applied=%d\n"
             L"--- review\n%ls\n--- output\n%ls\n--- editor\n%ls\n", ai_on, ai_provider, ai_model, test_cost_shown,
             test_cost_before_send, (unsigned long)code, programs_run, test_pictures_sent, test_warning,
             test_review_choice, test_review_changes, test_review_applied, reviewed, shown, code_text);
    for (wchar_t *c = report; *c; c++)
        if (*c == L'\r') *c = L'\n';
    write_utf8_file(test_ask_out, report);
    free(report);
    free(shown);
    free(code_text);
    SendMessageW(editor, EM_SETMODIFY, FALSE, 0);
    DestroyWindow(window);
}

/* --test-save-key PROVIDER KEYFILE OUT: save the key as AI settings does; OUT says how it is shown now */
static int test_save_key(const wchar_t *provider, const wchar_t *key_file, const wchar_t *out)
{
    wchar_t *key = read_utf8_file(key_file), text[128];
    BOOL saved = key && save_key(provider, key);
    if (key) {
        SecureZeroMemory(key, wcslen(key) * sizeof(wchar_t));
        free(key);
    }
    key_shown(provider, text, 128);
    wchar_t report[200];
    swprintf(report, 200, L"saved=%d\nshown=%ls\n", saved, text);
    write_utf8_file(out, report);
    return saved ? 0 : 1;
}
