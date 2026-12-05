/* The cloud pillar's bridge: files kept in the cloud (Amazon S3), small functions run in the cloud (AWS Lambda), and
   everything Alankar has made there, listed and cleaned up. Each is one bridge call:
       int alk_cloud_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Records are made with alloc, a field in each 8 bytes (text as char *, whole numbers as themselves), and lists as
   {length, capacity, items}.

       a cloud file       name, size (bytes), address ("s3://alankar-files-1a2b3c4d/notes.txt")
       a cloud function   name ("alankar-word-count-1a2b3c4d"), program ("word_count.alk"), address (its ARN)

   Safety. Nothing is made in the cloud without asking: each sentence that would make something first gives its
   question (..._question: "" when nothing new would be made), the program asks it with its own 'ask', and only
   "yes" goes ahead. Everything made is named alankar-..., tagged created-by=alankar, in the one region the AWS
   profile names, and written down in ~/.alankar/cloud/made.txt (names only), so 'alankar cloud list' and 'alankar
   cloud cleanup' (this same C, as a library) find all of it, even before AWS's own list of tagged things catches
   up. Cleaning up deletes only what carries the tag.

   Credentials. The bridge never holds a long-term key and never writes one down: it asks the AWS CLI for the
   profile's short-lived credentials ('aws configure export-credentials --profile alankar'; the profile switches
   from the person's own 'aws login' into the limited role alankar-cli) and keeps them in memory until they are
   about to end. Requests are signed with Signature Version 4 (SHA-256 and HMAC from Windows' CNG) and sent with
   WinHTTP over HTTPS. On Linux: SHA-256 and HMAC from Mbed TLS, sent with Alankar's own HTTPS client
   (alankar/bridges/internet), whose certificates are always checked.

   Tests: ALANKAR_CLOUD_ENDPOINT (http://127.0.0.1:port) sends everything to a fake AWS instead, path-style
   (/s3/bucket/key, /lambda/..., /tagging/, /sts/), with made-up keys from ALANKAR_CLOUD_TEST_KEYS (id:secret) and
   the region ALANKAR_CLOUD_REGION. The AWS CLI isn't used then. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>
#include <bcrypt.h>
typedef wchar_t PathChar;  /* (file names: UTF-16 on Windows, UTF-8 on Linux) */
#else
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include "mbedtls/md.h"
#include "mbedtls/md5.h"
#include "mbedtls/sha256.h"
#include "net.h"
typedef char PathChar;
#endif

#include <ctype.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

#define EXPORT __declspec(dllexport)

enum { F_NAME, F_SIZE, F_ADDRESS, FILE_FIELDS };
enum { FN_NAME, FN_PROGRAM, FN_ADDRESS, FUNCTION_FIELDS };

#define RUNNER_ROLE "alankar-function-runner"
#define LARGEST_FILE (100 * 1024 * 1024)

/* --- text ------------------------------------------------------------------------------------------------------ */

typedef struct { char *data; size_t length, room; } Text;

static void put(Text *t, const char *s, size_t n) {
    if (t->length + n + 1 > t->room) {
        t->room = (t->length + n + 1) * 2 + 256;
        t->data = (char *)realloc(t->data, t->room);
    }
    memcpy(t->data + t->length, s, n);
    t->length += n;
    t->data[t->length] = 0;
}

static void puts_(Text *t, const char *s) { put(t, s, strlen(s)); }

static void putf(Text *t, const char *form, ...) {
    char small[1024];
    va_list args;
    va_start(args, form);
    int n = vsnprintf(small, sizeof small, form, args);
    va_end(args);
    if (n < (int)sizeof small) { put(t, small, (size_t)n); return; }
    char *big = (char *)malloc((size_t)n + 1);
    va_start(args, form);
    vsnprintf(big, (size_t)n + 1, form, args);
    va_end(args);
    put(t, big, (size_t)n);
    free(big);
}

static const char *of(const Text *t) { return t->data ? t->data : ""; }

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s);
    char *t = (char *)alloc((int64_t)n + 1);
    memcpy(t, s, n + 1);
    return t;
}

static const char *text_of(int64_t value) { return value ? (const char *)(intptr_t)value : ""; }

static int64_t *record(int fields, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(fields * 8);
    memset(r, 0, fields * 8);
    return r;
}

static List *list(Alloc alloc) {
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = 8;
    l->items = (int64_t *)alloc(l->capacity * 8);
    return l;
}

static void push(List *l, int64_t item, Alloc alloc) {
    if (l->length == l->capacity) {
        int64_t *more = (int64_t *)alloc(l->capacity * 2 * 8);
        memcpy(more, l->items, l->length * 8);
        l->items = more;
        l->capacity *= 2;
    }
    l->items[l->length++] = item;
}

/* the problem a bridge call gives back (the message is kept short enough for one line of a program's output) */
static char said_problem[2048];

static int failed(const char *form, ...) {
    va_list args;
    va_start(args, form);
    vsnprintf(said_problem, sizeof said_problem, form, args);
    va_end(args);
    return 1;
}

static int give_problem(char **problem, Alloc alloc) {
    *problem = text(said_problem[0] ? said_problem : "Something went wrong in the cloud.", alloc);
    return 1;
}

static int fail(char **problem, Alloc alloc, const char *form, ...) {
    va_list args;
    va_start(args, form);
    vsnprintf(said_problem, sizeof said_problem, form, args);
    va_end(args);
    return give_problem(problem, alloc);
}

/* "1.2 KB" */
static void size_words(int64_t bytes, char *out, size_t room) {
    if (bytes < 1024) snprintf(out, room, "%lld bytes", (long long)bytes);
    else if (bytes < 1024 * 1024) snprintf(out, room, "%.1f KB", bytes / 1024.0);
    else snprintf(out, room, "%.1f MB", bytes / (1024.0 * 1024.0));
}

/* --- hashing (Windows' CNG; on Linux, Mbed TLS) ------------------------------------------------------------------ */

#ifdef _WIN32
static int digest(LPCWSTR algorithm, const void *key, size_t key_length, const void *data, size_t length,
                  unsigned char *out, ULONG out_length) {
    BCRYPT_ALG_HANDLE alg = NULL;
    BCRYPT_HASH_HANDLE hash = NULL;
    int ok = BCryptOpenAlgorithmProvider(&alg, algorithm, NULL, key ? BCRYPT_ALG_HANDLE_HMAC_FLAG : 0) == 0 &&
             BCryptCreateHash(alg, &hash, NULL, 0, (PUCHAR)key, (ULONG)key_length, 0) == 0 &&
             BCryptHashData(hash, (PUCHAR)data, (ULONG)length, 0) == 0 &&
             BCryptFinishHash(hash, out, out_length, 0) == 0;
    if (hash) BCryptDestroyHash(hash);
    if (alg) BCryptCloseAlgorithmProvider(alg, 0);
    return ok;
}

static void sha256(const void *data, size_t length, unsigned char out[32]) {
    digest(BCRYPT_SHA256_ALGORITHM, NULL, 0, data, length, out, 32);
}

static void hmac(const void *key, size_t key_length, const char *data, unsigned char out[32]) {
    digest(BCRYPT_SHA256_ALGORITHM, key, key_length, data, strlen(data), out, 32);
}

static void random_bytes(unsigned char *out, size_t n) {
    BCryptGenRandom(NULL, out, (ULONG)n, BCRYPT_USE_SYSTEM_PREFERRED_RNG);
}

/* (S3's Content-MD5: a checksum it asks for, not security) */
static void md5_of(const void *data, size_t length, unsigned char out[16]) {
    digest(BCRYPT_MD5_ALGORITHM, NULL, 0, data, length, out, 16);
}
#else
#define SecureZeroMemory explicit_bzero  /* (a wipe the compiler can't leave out) */

static void Sleep(unsigned milliseconds) {
    struct timespec t = {milliseconds / 1000, (long)(milliseconds % 1000) * 1000000L};
    while (nanosleep(&t, &t) != 0) {}
}

static void md5_of(const void *data, size_t length, unsigned char out[16]) {
    mbedtls_md5((const unsigned char *)data, length, out);
}

static void sha256(const void *data, size_t length, unsigned char out[32]) {
    mbedtls_sha256((const unsigned char *)data, length, out, 0);
}

static void hmac(const void *key, size_t key_length, const char *data, unsigned char out[32]) {
    mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), (const unsigned char *)key, key_length,
                    (const unsigned char *)data, strlen(data), out);
}

static void random_bytes(unsigned char *out, size_t n) {
    while (n) {
        ssize_t got = getrandom(out, n, 0);
        if (got <= 0) continue;
        out += got;
        n -= (size_t)got;
    }
}
#endif

static void hex(const unsigned char *bytes, size_t n, char *out) {
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < n; i++) {
        out[2 * i] = digits[bytes[i] >> 4];
        out[2 * i + 1] = digits[bytes[i] & 15];
    }
    out[2 * n] = 0;
}

static void sha256_hex(const void *data, size_t length, char out[65]) {
    unsigned char d[32];
    sha256(data, length, d);
    hex(d, 32, out);
}

static void base64(const unsigned char *data, size_t n, Text *out) {
    static const char letters[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    char four[4];
    for (size_t i = 0; i < n; i += 3) {
        uint32_t v = (uint32_t)data[i] << 16 | (i + 1 < n ? (uint32_t)data[i + 1] << 8 : 0) |
                     (i + 2 < n ? data[i + 2] : 0);
        four[0] = letters[v >> 18 & 63];
        four[1] = letters[v >> 12 & 63];
        four[2] = i + 1 < n ? letters[v >> 6 & 63] : '=';
        four[3] = i + 2 < n ? letters[v & 63] : '=';
        put(out, four, 4);
    }
}

/* a key or a name in a URL: letters, digits and - _ . ~ as they are; / kept when it separates folders */
static void url_encode(Text *out, const char *s, int keep_slash) {
    for (const unsigned char *c = (const unsigned char *)s; *c; c++) {
        if (isalnum(*c) || *c == '-' || *c == '_' || *c == '.' || *c == '~' || (keep_slash && *c == '/'))
            put(out, (const char *)c, 1);
        else
            putf(out, "%%%02X", *c);
    }
}

/* --- Signature Version 4 ------------------------------------------------------------------------------------------ */

typedef struct { const char *name, *value; } Header;   /* lower-case names, in order */

/* The Authorization header for a request: headers (host first among them, as sent) sorted by name. */
static void signature(Text *out, const char *method, const char *path, const char *query, const Header *headers,
                      int count, const char *payload_hash, const char *amz_date, const char *region,
                      const char *service, const char *key_id, const char *secret) {
    Text canonical = {0}, names = {0};
    putf(&canonical, "%s\n%s\n%s\n", method, path, query);
    for (int i = 0; i < count; i++) {
        putf(&canonical, "%s:%s\n", headers[i].name, headers[i].value);
        if (i) puts_(&names, ";");
        puts_(&names, headers[i].name);
    }
    putf(&canonical, "\n%s\n%s", of(&names), payload_hash);
    char date[9], scope[160], canonical_hash[65];
    memcpy(date, amz_date, 8);
    date[8] = 0;
    snprintf(scope, sizeof scope, "%s/%s/%s/aws4_request", date, region, service);
    sha256_hex(canonical.data, canonical.length, canonical_hash);
    Text to_sign = {0};
    putf(&to_sign, "AWS4-HMAC-SHA256\n%s\n%s\n%s", amz_date, scope, canonical_hash);
    char first[300];
    snprintf(first, sizeof first, "AWS4%s", secret);
    unsigned char k[32];
    hmac(first, strlen(first), date, k);
    hmac(k, 32, region, k);
    hmac(k, 32, service, k);
    hmac(k, 32, "aws4_request", k);
    unsigned char sig[32];
    hmac(k, 32, of(&to_sign), sig);
    char sig_hex[65];
    hex(sig, 32, sig_hex);
    putf(out, "AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s", key_id, scope, of(&names),
         sig_hex);
    SecureZeroMemory(first, sizeof first);
    SecureZeroMemory(k, sizeof k);
    free(canonical.data);
    free(names.data);
    free(to_sign.data);
}

/* --- where requests go, and who signs them ----------------------------------------------------------------------- */

static char endpoint_host[256];   /* (tests: the fake AWS) */
static int endpoint_port;
static int using_fake = -1;
static char region[32];
static char key_id[128], secret_key[128];
static char *session_token;
static time_t credentials_end;
static char account[16];

static const char *profile(void) {
    const char *p = getenv("ALANKAR_CLOUD_PROFILE");
    return p && *p ? p : "alankar";
}

static int safe_profile(const char *p) {
    for (; *p; p++)
        if (!isalnum((unsigned char)*p) && *p != '-' && *p != '_') return 0;
    return 1;
}

static int fake(void) {
    if (using_fake >= 0) return using_fake;
    const char *e = getenv("ALANKAR_CLOUD_ENDPOINT");
    using_fake = 0;
    if (e && !strncmp(e, "http://127.0.0.1:", 17)) {
        using_fake = 1;
        snprintf(endpoint_host, sizeof endpoint_host, "127.0.0.1");
        endpoint_port = atoi(e + 17);
    }
    return using_fake;
}



/* Run the AWS CLI with these words after 'aws'; what it printed (both streams) goes into out: its exit code, or -2
   if it isn't installed. */
#ifdef _WIN32
static int run_aws(const char *words, Text *out) {
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
    HANDLE reading, writing;
    if (!CreatePipe(&reading, &writing, &sa, 0)) return -1;
    SetHandleInformation(reading, HANDLE_FLAG_INHERIT, 0);
    STARTUPINFOW si = {sizeof si};
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdOutput = si.hStdError = writing;
    /* (never the program's own input: the AWS CLI mustn't take what the person types for the program) */
    HANDLE nothing = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, NULL);
    si.hStdInput = nothing;
    PROCESS_INFORMATION pi;
    wchar_t command[900];
    swprintf(command, 900, L"aws %hs", words);
    BOOL started = CreateProcessW(NULL, command, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi);
    if (!started) {  /* (installed, but not yet on this terminal's PATH: where its installer puts it) */
        wchar_t folder[MAX_PATH] = L"";
        GetEnvironmentVariableW(L"ProgramFiles", folder, MAX_PATH);
        swprintf(command, 900, L"\"%s\\Amazon\\AWSCLIV2\\aws.exe\" %hs", folder, words);
        started = CreateProcessW(NULL, command, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi);
    }
    CloseHandle(writing);
    if (nothing != INVALID_HANDLE_VALUE) CloseHandle(nothing);
    if (!started) {
        CloseHandle(reading);
        return -2;
    }
    char buffer[4096];
    DWORD got;
    while (ReadFile(reading, buffer, sizeof buffer, &got, NULL) && got) put(out, buffer, got);
    CloseHandle(reading);
    WaitForSingleObject(pi.hProcess, 60000);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    return (int)code;
}
#else
static int run_aws(const char *words, Text *out) {
    /* (words are Alankar's own, with a profile name of only letters, digits, - and _: nothing for the shell to read
       differently; never the program's own input, as on Windows) */
    char command[900];
    snprintf(command, sizeof command, "command -v aws > /dev/null || exit 127; aws %s < /dev/null 2>&1", words);
    FILE *f = popen(command, "r");
    if (!f) return -1;
    char buffer[4096];
    size_t got;
    while ((got = fread(buffer, 1, sizeof buffer, f)) > 0) put(out, buffer, got);
    int status = pclose(f);
    if (status == -1 || !WIFEXITED(status)) return 1;
    return WEXITSTATUS(status) == 127 ? -2 : WEXITSTATUS(status);
}
#endif

/* the next line of a text, cut off where it ends (each walk keeps its own place, so walks can be inside walks) */
static char *next_line(char **at) {
    char *s = *at;
    while (*s == '\n' || *s == '\r') s++;
    if (!*s) return NULL;
    char *e = s + strcspn(s, "\r\n");
    if (*e) {
        *e = 0;
        *at = e + 1;
    } else {
        *at = e;
    }
    return s;
}

static void trim(char *s) {
    size_t n = strlen(s);
    while (n && isspace((unsigned char)s[n - 1])) s[--n] = 0;
    size_t start = 0;
    while (s[start] && isspace((unsigned char)s[start])) start++;
    memmove(s, s + start, n - start + 1);
}

/* the value of "name": "..." in JSON (the first), unescaped; 0 if there is none */
static int json_string(const char *json, const char *name, char *out, size_t room) {
    char key[128];
    snprintf(key, sizeof key, "\"%s\"", name);
    const char *at = strstr(json, key);
    if (!at) return 0;
    at += strlen(key);
    while (*at && isspace((unsigned char)*at)) at++;
    if (*at != ':') return 0;
    at++;
    while (*at && isspace((unsigned char)*at)) at++;
    if (*at != '"') return 0;
    at++;
    size_t n = 0;
    while (*at && *at != '"' && n + 4 < room) {
        if (*at == '\\' && at[1]) {
            at++;
            char c = *at;
            if (c == 'n') out[n++] = '\n';
            else if (c == 't') out[n++] = '\t';
            else if (c == 'r') out[n++] = '\r';
            else if (c == 'u' && isxdigit((unsigned char)at[1])) {
                unsigned code = (unsigned)strtoul((char[5]){at[1], at[2], at[3], at[4], 0}, NULL, 16);
                at += 4;
                if (code < 0x80) out[n++] = (char)code;
                else if (code < 0x800) { out[n++] = (char)(0xC0 | code >> 6); out[n++] = (char)(0x80 | (code & 63)); }
                else {
                    out[n++] = (char)(0xE0 | code >> 12);
                    out[n++] = (char)(0x80 | (code >> 6 & 63));
                    out[n++] = (char)(0x80 | (code & 63));
                }
            } else out[n++] = c;
            at++;
        } else out[n++] = *at++;
    }
    out[n] = 0;
    return 1;
}

static const char *SIGN_IN_AGAIN =
    "Sign in to AWS again in a terminal ('aws login --profile %s', the profile the alankar profile switches from), "
    "then run this again.";

static int signed_in(void) {
    if (fake()) {
        if (!key_id[0]) {
            const char *keys = getenv("ALANKAR_CLOUD_TEST_KEYS");
            const char *colon = keys ? strchr(keys, ':') : NULL;
            if (!colon) return failed("ALANKAR_CLOUD_TEST_KEYS (id:secret) is needed with ALANKAR_CLOUD_ENDPOINT.");
            snprintf(key_id, sizeof key_id, "%.*s", (int)(colon - keys), keys);
            snprintf(secret_key, sizeof secret_key, "%s", colon + 1);
            const char *r = getenv("ALANKAR_CLOUD_REGION");
            snprintf(region, sizeof region, "%s", r && *r ? r : "us-east-1");
            credentials_end = (time_t)-1;
        }
        return 0;
    }
    if (key_id[0] && time(NULL) + 300 < credentials_end) return 0;
    const char *p = profile();
    if (!safe_profile(p)) return failed("The AWS profile's name \"%s\" can only have letters, digits, - and _.", p);
    char words[200];
    if (!region[0]) {
        Text out = {0};
        snprintf(words, sizeof words, "configure get region --profile %s", p);
        int code = run_aws(words, &out);
        if (code == -2) {
            free(out.data);
            return failed("The AWS CLI isn't installed (the 'aws' command): the cloud is reached through it. "
                          "docs/cloud.md says how to set it up.");
        }
        int no_profile = strstr(of(&out), "could not be found") != NULL;
        snprintf(region, sizeof region, "%s", of(&out));
        trim(region);
        free(out.data);
        if (no_profile)
            return region[0] = 0, failed("There is no AWS profile \"%s\" on this computer. docs/cloud.md says how to "
                                         "set up the alankar profile (it switches into the limited role alankar-cli).",
                                         p);
        if (code != 0 || !region[0] || strchr(region, ' '))
            return region[0] = 0, failed("The AWS profile \"%s\" has no region. Set the one region Alankar may use: "
                                         "'aws configure set region us-east-1 --profile %s'.", p, p);
    }
    Text out = {0};
    snprintf(words, sizeof words, "configure export-credentials --profile %s --format process", p);
    int code = run_aws(words, &out);
    char version[8] = "";
    if (code != 0 || !json_string(of(&out), "AccessKeyId", key_id, sizeof key_id) ||
        !json_string(of(&out), "SecretAccessKey", secret_key, sizeof secret_key)) {
        key_id[0] = 0;
        char source[80] = "alankar-owner";
        Text src = {0};
        snprintf(words, sizeof words, "configure get source_profile --profile %s", p);
        if (run_aws(words, &src) == 0 && src.length && src.length < sizeof source) {
            snprintf(source, sizeof source, "%s", of(&src));
            trim(source);
        }
        free(src.data);
        char said[400];
        snprintf(said, sizeof said, "%s", of(&out));
        trim(said);
        for (char *c = said; *c; c++)
            if (*c == '\r' || *c == '\n') *c = ' ';
        SecureZeroMemory(out.data, out.length);
        free(out.data);
        char again[300];
        snprintf(again, sizeof again, SIGN_IN_AGAIN, source);
        return failed("Alankar couldn't get short-lived AWS credentials for the profile \"%s\". %s (The AWS CLI "
                      "said: %s)", p, again, said[0] && !strstr(said, "Secret") ? said : "nothing");
    }
    (void)version;
    char token[4096] = "", expires[64] = "";
    json_string(of(&out), "SessionToken", token, sizeof token);
    json_string(of(&out), "Expiration", expires, sizeof expires);
    SecureZeroMemory(out.data, out.length);
    free(out.data);
    free(session_token);
    session_token = token[0] ? _strdup(token) : NULL;
    SecureZeroMemory(token, sizeof token);
    struct tm when = {0};
    if (sscanf(expires, "%d-%d-%dT%d:%d:%d", &when.tm_year, &when.tm_mon, &when.tm_mday, &when.tm_hour, &when.tm_min,
               &when.tm_sec) == 6) {
        when.tm_year -= 1900;
        when.tm_mon -= 1;
        credentials_end = _mkgmtime(&when);
    } else {
        credentials_end = time(NULL) + 900;
    }
    return 0;
}

/* --- HTTP ---------------------------------------------------------------------------------------------------------- */

typedef struct {
    int status;
    Text body;
    char function_error[128];   /* (X-Amz-Function-Error: a cloud function that failed) */
    char error_type[200];       /* (x-amzn-ErrorType) */
} Answer;

#ifdef _WIN32
static HINTERNET session;

static wchar_t *wide(const char *s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    wchar_t *w = (wchar_t *)malloc((size_t)(n > 0 ? n : 1) * sizeof(wchar_t));
    if (n <= 0 || !MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n)) w[0] = 0;
    return w;
}

static void header_value(HINTERNET request, const wchar_t *name, char *out, size_t room) {
    wchar_t value[256];
    DWORD size = sizeof value;
    out[0] = 0;
    if (WinHttpQueryHeaders(request, WINHTTP_QUERY_CUSTOM, name, value, &size, WINHTTP_NO_HEADER_INDEX))
        WideCharToMultiByte(CP_UTF8, 0, value, -1, out, (int)room, NULL, NULL);
}

#define path_of wide  /* (a file's name, for the functions below) */
#else
static char *path_of(const char *s) { return _strdup(s); }

/* one header's value, from an answer's head (its name in any case): "" if it has none */
static void header_value(const char *head, const char *name, char *out, size_t room) {
    out[0] = 0;
    size_t n = strlen(name);
    for (const char *line = head; line && *line; line = strchr(line, '\n') ? strchr(line, '\n') + 1 : NULL) {
        if (_strnicmp(line, name, n) || line[n] != ':') continue;
        const char *v = line + n + 1;
        while (*v == ' ' || *v == '\t') v++;
        size_t length = strcspn(v, "\r\n");
        snprintf(out, room, "%.*s", (int)length, v);
        return;
    }
}
#endif

typedef struct {
    const char *method;
    const char *service;       /* s3, lambda, tagging, sts */
    const char *bucket;        /* (S3: the bucket, or NULL) */
    const char *path;          /* after the bucket (S3) or the host: "/notes.txt", "/2015-03-31/functions" */
    const char *query;         /* canonical: "tagging=", "list-type=2", "" */
    const char *content_type, *content_md5, *target;
    const void *body;
    size_t body_length;
} Call;

static int send_call(const Call *c, Answer *a) {
    memset(a, 0, sizeof *a);
    if (signed_in()) return 1;
    char host[300], path_prefix[300] = "";
    int port = 443, secure = 1;
    char connect_host[300];
    if (fake()) {
        snprintf(host, sizeof host, "127.0.0.1:%d", endpoint_port);
        snprintf(connect_host, sizeof connect_host, "127.0.0.1");
        port = endpoint_port;
        secure = 0;
        if (c->bucket) snprintf(path_prefix, sizeof path_prefix, "/%s/%s", c->service, c->bucket);
        else snprintf(path_prefix, sizeof path_prefix, "/%s", c->service);
    } else if (c->bucket) {
        snprintf(host, sizeof host, "%s.s3.%s.amazonaws.com", c->bucket, region);
        snprintf(connect_host, sizeof connect_host, "%s", host);
    } else {
        snprintf(host, sizeof host, "%s.%s.amazonaws.com", c->service, region);
        snprintf(connect_host, sizeof connect_host, "%s", host);
    }
    Text path = {0};
    puts_(&path, path_prefix);
    puts_(&path, c->path);
    char amz_date[17], payload_hash[65];
#ifdef _WIN32
    SYSTEMTIME now;
    GetSystemTime(&now);
    snprintf(amz_date, sizeof amz_date, "%04d%02d%02dT%02d%02d%02dZ", now.wYear, now.wMonth, now.wDay, now.wHour,
             now.wMinute, now.wSecond);
#else
    time_t seconds = time(NULL);
    struct tm now;
    gmtime_r(&seconds, &now);
    snprintf(amz_date, sizeof amz_date, "%04d%02d%02dT%02d%02d%02dZ", now.tm_year + 1900, now.tm_mon + 1,
             now.tm_mday, now.tm_hour, now.tm_min, now.tm_sec);
#endif
    sha256_hex(c->body ? c->body : "", c->body ? c->body_length : 0, payload_hash);
    Header headers[8];
    int count = 0;
    if (c->content_md5) headers[count++] = (Header){"content-md5", c->content_md5};
    if (c->content_type) headers[count++] = (Header){"content-type", c->content_type};
    headers[count++] = (Header){"host", host};
    headers[count++] = (Header){"x-amz-content-sha256", payload_hash};
    headers[count++] = (Header){"x-amz-date", amz_date};
    if (session_token) headers[count++] = (Header){"x-amz-security-token", session_token};
    if (c->target) headers[count++] = (Header){"x-amz-target", c->target};
    Text authorization = {0};
    signature(&authorization, c->method, of(&path), c->query, headers, count, payload_hash, amz_date, region,
              c->service, key_id, secret_key);
    Text sent = {0};
    for (int i = 0; i < count; i++)
        if (strcmp(headers[i].name, "host")) putf(&sent, "%s: %s\r\n", headers[i].name, headers[i].value);
    putf(&sent, "authorization: %s\r\n", of(&authorization));
    free(authorization.data);
    Text target = {0};
    puts_(&target, of(&path));
    if (c->query[0]) putf(&target, "?%s", c->query);
    free(path.data);

#ifdef _WIN32
    if (!session)
        session = WinHttpOpen(L"Alankar", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME,
                              WINHTTP_NO_PROXY_BYPASS, 0);
    int result = 1;
    wchar_t *w_host = wide(connect_host), *w_method = wide(c->method), *w_target = wide(of(&target)),
            *w_headers = wide(of(&sent));
    HINTERNET link = session ? WinHttpConnect(session, w_host, (INTERNET_PORT)port, 0) : NULL;
    HINTERNET request = link ? WinHttpOpenRequest(link, w_method, w_target, NULL, WINHTTP_NO_REFERER,
                                                  WINHTTP_DEFAULT_ACCEPT_TYPES, secure ? WINHTTP_FLAG_SECURE : 0)
                             : NULL;
    if (request) {
        WinHttpSetTimeouts(request, 15000, 15000, 60000, 120000);
        if (WinHttpSendRequest(request, w_headers, (DWORD)-1L, (LPVOID)c->body, (DWORD)c->body_length,
                               (DWORD)c->body_length, 0) &&
            WinHttpReceiveResponse(request, NULL)) {
            DWORD status = 0, size = sizeof status;
            WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, NULL, &status, &size,
                                NULL);
            a->status = (int)status;
            header_value(request, L"X-Amz-Function-Error", a->function_error, sizeof a->function_error);
            header_value(request, L"x-amzn-ErrorType", a->error_type, sizeof a->error_type);
            DWORD got;
            char buffer[16384];
            while (WinHttpReadData(request, buffer, sizeof buffer, &got) && got) put(&a->body, buffer, got);
            result = 0;
        }
    }
    if (result) {
        DWORD error = GetLastError();
        failed("Alankar couldn't reach AWS (%s): %s.", connect_host,
               error == ERROR_WINHTTP_NAME_NOT_RESOLVED ? "the name couldn't be found; is the computer online?" :
               error == ERROR_WINHTTP_TIMEOUT ? "it didn't answer in time" :
               error == ERROR_WINHTTP_CANNOT_CONNECT ? "the connection was refused" : "the connection failed");
    }
    if (request) WinHttpCloseHandle(request);
    if (link) WinHttpCloseHandle(link);
    free(w_host), free(w_method), free(w_target), free(w_headers);
#else
    (void)port;
    Text address = {0};
    putf(&address, "%s://%s%s", secure ? "https" : "http", host, of(&target));
    char *got = NULL, *head = NULL;
    int64_t status = 0, length = 0;
    int result = alk_net_request_head(c->method, of(&address), of(&sent), (const char *)c->body, c->body_length,
                                      &status, &got, &length, &head);
    if (result) {
        failed("Alankar couldn't reach AWS (%s): %s.", connect_host, got);
    } else {
        a->status = (int)status;
        put(&a->body, got, (size_t)length);
        header_value(head, "X-Amz-Function-Error", a->function_error, sizeof a->function_error);
        header_value(head, "x-amzn-ErrorType", a->error_type, sizeof a->error_type);
    }
    free(got);
    free(head);
    free(address.data);
#endif
    free(target.data);
    free(sent.data);
    return result;
}

static void done(Answer *a) { free(a->body.data); }

/* the text between <name> and </name>, from `from` on (XML); 0 if there is none */
static const char *xml_value(const char *from, const char *name, char *out, size_t room) {
    char open[80], close[80];
    snprintf(open, sizeof open, "<%s>", name);
    snprintf(close, sizeof close, "</%s>", name);
    const char *a = strstr(from, open);
    if (!a) return NULL;
    a += strlen(open);
    const char *b = strstr(a, close);
    if (!b) return NULL;
    size_t n = 0;
    for (const char *c = a; c < b && n + 1 < room;) {
        if (*c == '&') {
            static const char *names[] = {"&amp;", "&lt;", "&gt;", "&quot;", "&apos;"};
            static const char chars[] = "&<>\"'";
            int found = 0;
            for (int k = 0; k < 5; k++)
                if (!strncmp(c, names[k], strlen(names[k]))) {
                    out[n++] = chars[k];
                    c += strlen(names[k]);
                    found = 1;
                    break;
                }
            if (!found) out[n++] = *c++;
        } else out[n++] = *c++;
    }
    out[n] = 0;
    return b + strlen(close);
}

/* AWS's reason for refusing, said plainly */
static int refused(const Answer *a, const char *doing) {
    char code[200] = "", message[600] = "";
    const char *body = of(&a->body);
    if (!xml_value(body, "Code", code, sizeof code)) {
        snprintf(code, sizeof code, "%s", a->error_type);
        char *colon = strchr(code, ':');
        if (colon) *colon = 0;
        if (!code[0]) json_string(body, "__type", code, sizeof code);
    }
    if (!xml_value(body, "Message", message, sizeof message) && !json_string(body, "message", message, sizeof message))
        json_string(body, "Message", message, sizeof message);
    if (strstr(code, "ExpiredToken") || strstr(code, "InvalidClientTokenId") || strstr(code, "TokenRefreshRequired")) {
        key_id[0] = 0;
        return failed("AWS said the sign-in has ended while %s. Sign in to AWS again ('aws login'), then run this "
                      "again.", doing);
    }
    if (strstr(code, "AccessDenied") || a->status == 403)
        return failed("AWS refused while %s: the alankar role isn't allowed to do that (%s%s%s). Alankar may only "
                      "make and change things named alankar-... in its one region; docs/cloud.md has the policy.",
                      doing, code[0] ? code : "access denied", message[0] ? ": " : "", message);
    return failed("AWS refused while %s (%d %s%s%s).", doing, a->status, code[0] ? code : "error",
                  message[0] ? ": " : "", message);
}

/* --- what Alankar has made: ~/.alankar/cloud/made.txt ----------------------------------------------------------- */

#ifdef _WIN32
static void made_file(wchar_t *out, size_t room) {
    wchar_t home[MAX_PATH] = L"";
    if (!GetEnvironmentVariableW(L"ALANKAR_HOME", home, MAX_PATH) || !home[0]) {
        GetEnvironmentVariableW(L"USERPROFILE", home, MAX_PATH);
        wcscat_s(home, MAX_PATH, L"\\.alankar");
    }
    CreateDirectoryW(home, NULL);
    swprintf(out, room, L"%s\\cloud", home);
    CreateDirectoryW(out, NULL);
    wcscat_s(out, room, L"\\made.txt");
}

static char *read_all(const wchar_t *name, size_t *length) {
    HANDLE f = CreateFileW(name, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return NULL;
    LARGE_INTEGER size;
    GetFileSizeEx(f, &size);
    if (size.QuadPart > LARGEST_FILE) {
        CloseHandle(f);
        if (length) *length = (size_t)-1;
        return NULL;
    }
    char *all = (char *)malloc((size_t)size.QuadPart + 1);
    DWORD got = 0;
    ReadFile(f, all, (DWORD)size.QuadPart, &got, NULL);
    CloseHandle(f);
    all[got] = 0;
    if (length) *length = got;
    return all;
}

/* the whole of a file is data (or, adding: data goes at its end): 1 if it was written */
static int write_file(const wchar_t *name, const char *data, size_t length, int adding) {
    HANDLE f = CreateFileW(name, adding ? FILE_APPEND_DATA : GENERIC_WRITE, adding ? FILE_SHARE_READ : 0, NULL,
                           adding ? OPEN_ALWAYS : CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return 0;
    DWORD wrote = 0;
    BOOL ok = WriteFile(f, data, (DWORD)length, &wrote, NULL);
    CloseHandle(f);
    return ok && wrote == length;
}

/* the size of a file (not a folder): 1 if there is one */
static int file_size(const char *path, int64_t *size) {
    wchar_t *w = wide(path);
    WIN32_FILE_ATTRIBUTE_DATA about;
    int found = GetFileAttributesExW(w, GetFileExInfoStandard, &about) && !(about.dwFileAttributes &
                                                                             FILE_ATTRIBUTE_DIRECTORY);
    free(w);
    if (found) *size = (int64_t)about.nFileSizeHigh << 32 | about.nFileSizeLow;
    return found;
}
#else
static void made_file(char *out, size_t room) {
    const char *home = getenv("ALANKAR_HOME");
    char folder[MAX_PATH];
    if (home && *home) snprintf(folder, sizeof folder, "%s", home);
    else snprintf(folder, sizeof folder, "%s/.alankar", getenv("HOME") ? getenv("HOME") : ".");
    mkdir(folder, 0755);
    snprintf(out, room, "%s/cloud", folder);
    mkdir(out, 0755);
    size_t used = strlen(out);
    snprintf(out + used, room - used, "/made.txt");
}

static char *read_all(const char *name, size_t *length) {
    FILE *f = fopen(name, "rb");
    if (!f) return NULL;
    struct stat about;
    if (fstat(fileno(f), &about) != 0 || about.st_size > LARGEST_FILE) {
        fclose(f);
        if (length) *length = (size_t)-1;
        return NULL;
    }
    char *all = (char *)malloc((size_t)about.st_size + 1);
    size_t got = fread(all, 1, (size_t)about.st_size, f);
    fclose(f);
    all[got] = 0;
    if (length) *length = got;
    return all;
}

static int write_file(const char *name, const char *data, size_t length, int adding) {
    FILE *f = fopen(name, adding ? "ab" : "wb");
    if (!f) return 0;
    int ok = fwrite(data, 1, length, f) == length;
    return fclose(f) == 0 && ok;
}

static int file_size(const char *path, int64_t *size) {
    struct stat about;
    if (stat(path, &about) != 0 || S_ISDIR(about.st_mode)) return 0;
    *size = (int64_t)about.st_size;
    return 1;
}
#endif

/* each line of made.txt: "bucket NAME REGION" or "function NAME REGION" */
static void remember(const char *kind, const char *name) {
    PathChar path[MAX_PATH];
    made_file(path, MAX_PATH);
    char line[400];
    int n = snprintf(line, sizeof line, "%s %s %s\n", kind, name, region);
    write_file(path, line, (size_t)n, 1);
}

static void forget(const char *kind, const char *name) {
    PathChar path[MAX_PATH];
    made_file(path, MAX_PATH);
    char *all = read_all(path, NULL);
    if (!all) return;
    Text kept = {0};
    char wanted[400];
    snprintf(wanted, sizeof wanted, "%s %s %s", kind, name, region);
    char *walk = all;
    for (char *line; (line = next_line(&walk)) != NULL;)
        if (strcmp(line, wanted)) putf(&kept, "%s\n", line);
    free(all);
    write_file(path, of(&kept), kept.length, 0);
    free(kept.data);
}

/* the names of this kind in made.txt, for this region: "name\n" each */
static void remembered(const char *kind, Text *names) {
    PathChar path[MAX_PATH];
    made_file(path, MAX_PATH);
    char *all = read_all(path, NULL);
    if (!all) return;
    char *walk = all;
    for (char *line; (line = next_line(&walk)) != NULL;) {
        char k[32], name[256], r[64];
        if (sscanf(line, "%31s %255s %63s", k, name, r) == 3 && !strcmp(k, kind) && !strcmp(r, region))
            putf(names, "%s\n", name);
    }
    free(all);
}

/* --- what AWS lists with Alankar's tag ------------------------------------------------------------------------------ */

/* the names of everything of this type ("s3:bucket", "lambda:function") tagged created-by=alankar: "name\n" each */
/* (Some accounts may not use the tagging API at all: an AWS Free plan account's own organization denies it to every
   role. Then the record in made.txt is what counts, which is still safe, as each thing is checked for the tag before
   it is listed or deleted; only what was made on another computer can't be found that way.) */
static int tagged(const char *type, Text *names) {
    char body[300];
    snprintf(body, sizeof body,
             "{\"TagFilters\":[{\"Key\":\"created-by\",\"Values\":[\"alankar\"]}],\"ResourceTypeFilters\":[\"%s\"]}",
             type);
    Call c = {"POST", "tagging", NULL, "/", "", "application/x-amz-json-1.1", NULL,
              "ResourceGroupsTaggingAPI_20170126.GetResources", body, strlen(body)};
    Answer a;
    if (send_call(&c, &a)) return 1;
    if ((a.status == 400 || a.status == 403) &&
        (strstr(a.error_type, "AccessDenied") || strstr(of(&a.body), "AccessDenied"))) {
        done(&a);  /* (not allowed here: go by the record alone) */
        return 0;
    }
    if (a.status != 200) {
        int r = refused(&a, "listing what Alankar made");
        done(&a);
        return r;
    }
    const char *at = of(&a.body);
    char arn[400];
    while ((at = strstr(at, "\"ResourceARN\"")) != NULL) {
        if (!json_string(at, "ResourceARN", arn, sizeof arn)) break;
        at += 13;
        const char *name = strrchr(arn, ':');
        if (name) putf(names, "%s\n", name + 1);
    }
    done(&a);
    return 0;
}

static int listed(const Text *names, const char *name) {
    size_t n = strlen(name);
    for (const char *at = of(names); (at = strstr(at, name)) != NULL; at += n)
        if ((at == of(names) || at[-1] == '\n') && at[n] == '\n') return 1;
    return 0;
}

/* --- buckets and files ------------------------------------------------------------------------------------------ */

static int bucket_exists(const char *bucket, int *exists) {
    Call c = {"HEAD", "s3", bucket, "/", ""};
    Answer a;
    if (send_call(&c, &a)) return 1;
    *exists = a.status == 200;
    int r = 0;
    if (a.status != 200 && a.status != 404) r = refused(&a, "looking for Alankar's storage");
    done(&a);
    return r;
}

static int is_alankars_bucket(const char *bucket) {
    Call c = {"GET", "s3", bucket, "/", "tagging="};
    Answer a;
    if (send_call(&c, &a)) return 0;
    int yes = a.status == 200 && strstr(of(&a.body), "<Key>created-by</Key><Value>alankar</Value>") != NULL;
    done(&a);
    return yes;
}

/* Alankar's storage bucket in this region, if there is one (out: "" when there isn't) */
static int find_bucket(char *out, size_t room) {
    out[0] = 0;
    Text names = {0};
    remembered("bucket", &names);
    if (!names.length && tagged("s3:bucket", &names)) {
        free(names.data);
        return 1;
    }
    for (char *walk = names.data ? names.data : (char *)"", *name; (name = next_line(&walk)) != NULL;) {
        if (strncmp(name, "alankar-files-", 14)) continue;
        int exists = 0;
        if (bucket_exists(name, &exists)) {
            free(names.data);
            return 1;
        }
        if (exists) {
            snprintf(out, room, "%s", name);
            break;
        }
        forget("bucket", name);   /* (deleted some other way) */
    }
    free(names.data);
    return 0;
}

static int make_bucket(char *out, size_t room) {
    unsigned char random[4];
    random_bytes(random, sizeof random);
    char suffix[9];
    hex(random, 4, suffix);
    snprintf(out, room, "alankar-files-%s", suffix);
    /* (us-east-1 takes no LocationConstraint; every other region needs its own) */
    char body[300] = "";
    if (strcmp(region, "us-east-1"))
        snprintf(body, sizeof body, "<CreateBucketConfiguration xmlns=\"http://s3.amazonaws.com/doc/2006-03-01/\">"
                 "<LocationConstraint>%s</LocationConstraint></CreateBucketConfiguration>", region);
    Call c = {"PUT", "s3", out, "/", "", body[0] ? "application/xml" : NULL, NULL, NULL, body[0] ? body : NULL,
              strlen(body)};
    Answer a;
    if (send_call(&c, &a)) return 1;
    if (a.status != 200) {
        int r = refused(&a, "making Alankar's storage");
        done(&a);
        return r;
    }
    done(&a);
    remember("bucket", out);
    const char *tags = "<Tagging xmlns=\"http://s3.amazonaws.com/doc/2006-03-01/\"><TagSet>"
                       "<Tag><Key>created-by</Key><Value>alankar</Value></Tag>"
                       "<Tag><Key>alankar-use</Key><Value>files</Value></Tag></TagSet></Tagging>";
    unsigned char md5[16];
    md5_of(tags, strlen(tags), md5);
    Text md5_text = {0};
    base64(md5, 16, &md5_text);
    Call t = {"PUT", "s3", out, "/", "tagging=", "application/xml", of(&md5_text), NULL, tags, strlen(tags)};
    int r = send_call(&t, &a);
    free(md5_text.data);
    if (!r && a.status != 200 && a.status != 204) r = refused(&a, "tagging Alankar's storage");
    if (!r) done(&a);
    if (r) {   /* (nothing untagged is left behind) */
        Call d = {"DELETE", "s3", out, "/", ""};
        Answer gone;
        if (!send_call(&d, &gone)) {
            if (gone.status == 204) forget("bucket", out);
            done(&gone);
        }
    }
    return r;
}

static const char *base_name(const char *path) {
    const char *slash = strrchr(path, '/'), *back = strrchr(path, '\\');
    const char *last = slash > back ? slash : back;
    return last ? last + 1 : path;
}

static int64_t *cloud_file(const char *bucket, const char *key, int64_t size, Alloc alloc) {
    int64_t *f = record(FILE_FIELDS, alloc);
    f[F_NAME] = (int64_t)(intptr_t)text(key, alloc);
    f[F_SIZE] = size;
    char address[600];
    snprintf(address, sizeof address, "s3://%s/%s", bucket, key);
    f[F_ADDRESS] = (int64_t)(intptr_t)text(address, alloc);
    return f;
}

/* "s3://bucket/key" into its parts */
static int address_parts(const char *address, char *bucket, size_t bucket_room, const char **key) {
    if (strncmp(address, "s3://", 5)) return 0;
    const char *slash = strchr(address + 5, '/');
    if (!slash || (size_t)(slash - address - 5) >= bucket_room) return 0;
    snprintf(bucket, bucket_room, "%.*s", (int)(slash - address - 5), address + 5);
    *key = slash + 1;
    return **key != 0;
}

static int agreed(const char *answer) {
    char word[8];
    size_t n = 0;
    while (*answer && isspace((unsigned char)*answer)) answer++;
    while (*answer && n + 1 < sizeof word) word[n++] = (char)tolower((unsigned char)*answer++);
    while (n && isspace((unsigned char)word[n - 1])) n--;
    word[n] = 0;
    return !strcmp(word, "yes") || !strcmp(word, "y");
}

/* the question before putting a file in the cloud */
EXPORT int alk_cloud_upload_question(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = text_of(values[0]);
    int64_t size = 0;
    if (!file_size(path, &size)) return fail(problem, alloc, "There is no file \"%s\" to put in the cloud.", path);
    if (size > LARGEST_FILE)
        return fail(problem, alloc, "\"%s\" is too big to put in the cloud from Alankar (at most 100 MB).", path);
    char bucket[100];
    if (find_bucket(bucket, sizeof bucket)) return give_problem(problem, alloc);
    char size_said[40];
    size_words(size, size_said, sizeof size_said);
    char question[1200];
    if (bucket[0])
        snprintf(question, sizeof question, "Put %s (%s) in Alankar's cloud storage (the S3 bucket %s, in %s)? "
                 "Keeping it there uses a tiny amount of your AWS credits until it is cleaned up. Type yes to go "
                 "ahead:", base_name(path), size_said, bucket, region);
    else
        snprintf(question, sizeof question, "This makes Alankar's cloud storage: an S3 bucket named alankar-files-... "
                 "in %s, tagged created-by=alankar (only Alankar's files go in it, and 'alankar cloud cleanup' "
                 "deletes it), then puts %s (%s) in it. It uses a tiny amount of your AWS credits until it is "
                 "cleaned up. Type yes to make it:", region, base_name(path), size_said);
    *answer = (int64_t)(intptr_t)text(question, alloc);
    return 0;
}

/* f is a cloud copy of "notes.txt" */
EXPORT int alk_cloud_upload(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = text_of(values[0]);
    if (!agreed(text_of(values[1])))
        return fail(problem, alloc, "Nothing was put in the cloud: the answer wasn't yes.");
    PathChar *w = path_of(path);
    size_t length = 0;
    char *bytes = read_all(w, &length);
    free(w);
    if (!bytes) return fail(problem, alloc, length == (size_t)-1 ? "\"%s\" is too big to put in the cloud (at most "
                                                                   "100 MB)." : "The file \"%s\" couldn't be read.",
                            path);
    char bucket[100];
    if (find_bucket(bucket, sizeof bucket) || (!bucket[0] && make_bucket(bucket, sizeof bucket))) {
        free(bytes);
        return give_problem(problem, alloc);
    }
    const char *key = base_name(path);
    Text where = {0};
    puts_(&where, "/");
    url_encode(&where, key, 0);
    Call c = {"PUT", "s3", bucket, of(&where), "", "application/octet-stream", NULL, NULL, bytes, length};
    Answer a;
    int r = send_call(&c, &a);
    free(bytes);
    free(where.data);
    if (r) return give_problem(problem, alloc);
    if (a.status != 200) {
        refused(&a, "putting the file in the cloud");
        done(&a);
        return give_problem(problem, alloc);
    }
    done(&a);
    *answer = (int64_t)(intptr_t)cloud_file(bucket, key, (int64_t)length, alloc);
    return 0;
}

/* the cloud files: everything in Alankar's storage */
EXPORT int alk_cloud_files(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    List *files = list(alloc);
    char bucket[100];
    if (find_bucket(bucket, sizeof bucket)) return give_problem(problem, alloc);
    char token[1100] = "";
    while (bucket[0]) {
        Text query = {0};
        if (token[0]) {
            puts_(&query, "continuation-token=");
            url_encode(&query, token, 0);
            puts_(&query, "&");
        }
        puts_(&query, "list-type=2");
        Call c = {"GET", "s3", bucket, "/", of(&query)};
        Answer a;
        int r = send_call(&c, &a);
        free(query.data);
        if (r) return give_problem(problem, alloc);
        if (a.status != 200) {
            refused(&a, "listing the cloud files");
            done(&a);
            return give_problem(problem, alloc);
        }
        const char *at = of(&a.body);
        char key[1100], size[40];
        while ((at = strstr(at, "<Contents>")) != NULL) {
            const char *end = strstr(at, "</Contents>");
            if (!end) break;
            if (xml_value(at, "Key", key, sizeof key) && xml_value(at, "Size", size, sizeof size))
                push(files, (int64_t)(intptr_t)cloud_file(bucket, key, _atoi64(size), alloc), alloc);
            at = end;
        }
        char truncated[8] = "";
        xml_value(of(&a.body), "IsTruncated", truncated, sizeof truncated);
        if (strcmp(truncated, "true") || !xml_value(of(&a.body), "NextContinuationToken", token, sizeof token))
            token[0] = 0;
        done(&a);
        if (!token[0]) break;
    }
    *answer = (int64_t)(intptr_t)files;
    return 0;
}

static int write_all(const char *path, const void *data, size_t length) {
    PathChar *w = path_of(path);
    int ok = write_file(w, (const char *)data, length, 0);
    free(w);
    return ok;
}

/* save f to "copy.txt": the cloud file, fetched */
EXPORT int alk_cloud_download(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const int64_t *file = (const int64_t *)(intptr_t)values[0];
    const char *path = text_of(values[1]), *key;
    char bucket[100];
    if (!address_parts(text_of(file[F_ADDRESS]), bucket, sizeof bucket, &key))
        return fail(problem, alloc, "\"%s\" isn't the address of a cloud file.", text_of(file[F_ADDRESS]));
    Text where = {0};
    puts_(&where, "/");
    url_encode(&where, key, 0);
    Call c = {"GET", "s3", bucket, of(&where), ""};
    Answer a;
    int r = send_call(&c, &a);
    free(where.data);
    if (r) return give_problem(problem, alloc);
    if (a.status == 404) {
        done(&a);
        return fail(problem, alloc, "The cloud file %s isn't there any more (it may have been cleaned up).", key);
    }
    if (a.status != 200) {
        refused(&a, "fetching the cloud file");
        done(&a);
        return give_problem(problem, alloc);
    }
    int ok = write_all(path, a.body.data ? a.body.data : "", a.body.length);
    done(&a);
    if (!ok) return fail(problem, alloc, "The file \"%s\" couldn't be written.", path);
    return 0;
}

/* --- functions -------------------------------------------------------------------------------------------------- */

static int find_account(void) {
    if (account[0]) return 0;
    const char *body = "Action=GetCallerIdentity&Version=2011-06-15";
    Call c = {"POST", "sts", NULL, "/", "", "application/x-www-form-urlencoded; charset=utf-8", NULL, NULL, body,
              strlen(body)};
    Answer a;
    if (send_call(&c, &a)) return 1;
    int r = 0;
    if (a.status != 200 || !xml_value(of(&a.body), "Account", account, sizeof account))
        r = refused(&a, "finding the AWS account");
    done(&a);
    return r;
}

/* the folder the program is in */
#ifdef _WIN32
static void program_folder(wchar_t *out, size_t room) {
    GetModuleFileNameW(NULL, out, (DWORD)room);
    wchar_t *slash = wcsrchr(out, L'\\');
    if (slash) slash[1] = 0;
}
#else
static void program_folder(char *out, size_t room) {
    ssize_t n = readlink("/proc/self/exe", out, room - 1);
    out[n > 0 ? n : 0] = 0;
    char *slash = strrchr(out, '/');
    if (slash) slash[1] = 0;
}
#endif

/* a function's package (built with the program: name.function.zip), and the cloud function's name for it:
   alankar-<program>-<its fingerprint>, so the same program is made only once and a changed one is made anew */
static char *package(const char *program, size_t *length, char *name, size_t room) {
    PathChar folder[MAX_PATH], path[MAX_PATH];
    program_folder(folder, MAX_PATH);
    char stem[200];
    snprintf(stem, sizeof stem, "%s", base_name(program));
    char *dot = strrchr(stem, '.');
    if (dot) *dot = 0;
#ifdef _WIN32
    swprintf(path, MAX_PATH, L"%s%hs.function.zip", folder, stem);
#else
    snprintf(path, MAX_PATH, "%s%s.function.zip", folder, stem);
#endif
    char *bytes = read_all(path, length);
    if (!bytes) return NULL;
    unsigned char d[32];
    sha256(bytes, *length, d);
    char print[65];
    hex(d, 32, print);
    char slug[48];
    size_t n = 0;
    for (const char *c = stem; *c && n + 1 < 33; c++)
        slug[n++] = isalnum((unsigned char)*c) ? (char)tolower((unsigned char)*c) : '-';
    slug[n] = 0;
    snprintf(name, room, "alankar-%s-%.8s", slug, print);
    return bytes;
}

static int function_about(const char *name, char *state, size_t room, char *arn, size_t arn_room, int *alankars);

/* a function's state ("" if there is no such function) and its ARN */
static int function_state(const char *name, char *state, size_t room, char *arn, size_t arn_room) {
    return function_about(name, state, room, arn, arn_room, NULL);
}

/* the same, and whether it carries Alankar's tag (GetFunction gives its tags too) */
static int function_about(const char *name, char *state, size_t room, char *arn, size_t arn_room, int *alankars) {
    char path[300];
    snprintf(path, sizeof path, "/2015-03-31/functions/%s", name);
    Call c = {"GET", "lambda", NULL, path, ""};
    Answer a;
    if (send_call(&c, &a)) return 1;
    state[0] = 0;
    if (arn) arn[0] = 0;
    int r = 0;
    if (a.status == 200) {
        if (!json_string(of(&a.body), "State", state, room)) snprintf(state, room, "Active");
        if (arn) json_string(of(&a.body), "FunctionArn", arn, arn_room);
        const char *tags = strstr(of(&a.body), "\"Tags\"");
        char value[40] = "";
        if (alankars) *alankars = tags && json_string(tags, "created-by", value, sizeof value) &&
                                  !strcmp(value, "alankar");
    } else if (a.status != 404) {
        r = refused(&a, "looking for the cloud function");
    }
    done(&a);
    return r;
}

/* the question before making a cloud function ("" when it is already there) */
EXPORT int alk_cloud_function_question(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *program = text_of(values[0]);
    size_t length;
    char name[100];
    char *bytes = package(program, &length, name, sizeof name);
    if (!bytes) return fail(problem, alloc, "The cloud function's package for %s isn't next to the program: build "
                            "the program again.", program);
    free(bytes);
    char state[40];
    if (function_state(name, state, sizeof state, NULL, 0)) return give_problem(problem, alloc);
    if (state[0]) {
        *answer = (int64_t)(intptr_t)text("", alloc);
        return 0;
    }
    char question[1200];
    snprintf(question, sizeof question, "This makes a cloud function, %s, in AWS Lambda (%s) from %s, tagged "
             "created-by=alankar ('alankar cloud cleanup' deletes it). It runs on Node.js 22 with 256 MB, for at most "
             "30 seconds a time. Each run uses a tiny amount of your AWS credits, if any (Lambda's free allowance is "
             "a million runs a month). Type yes to make it:", name, region, base_name(program));
    *answer = (int64_t)(intptr_t)text(question, alloc);
    return 0;
}

/* counter is a cloud function from "word_count.alk" */
EXPORT int alk_cloud_function(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *program = text_of(values[0]);
    size_t length;
    char name[100];
    char *bytes = package(program, &length, name, sizeof name);
    if (!bytes) return fail(problem, alloc, "The cloud function's package for %s isn't next to the program: build "
                            "the program again.", program);
    char state[40], arn[300];
    if (function_state(name, state, sizeof state, arn, sizeof arn)) {
        free(bytes);
        return give_problem(problem, alloc);
    }
    if (!state[0]) {
        if (!agreed(text_of(values[1]))) {
            free(bytes);
            return fail(problem, alloc, "No cloud function was made: the answer wasn't yes.");
        }
        if (find_account()) {
            free(bytes);
            return give_problem(problem, alloc);
        }
        Text body = {0};
        putf(&body, "{\"FunctionName\":\"%s\",\"Runtime\":\"nodejs22.x\",\"Role\":\"arn:aws:iam::%s:role/" RUNNER_ROLE
             "\",\"Handler\":\"index.handler\",\"Timeout\":30,\"MemorySize\":256,\"Architectures\":[\"arm64\"],"
             "\"Description\":\"Made by Alankar from %s\",\"Tags\":{\"created-by\":\"alankar\",\"alankar-program\":"
             "\"%s\"},\"Code\":{\"ZipFile\":\"", name, account, base_name(program), base_name(program));
        base64((const unsigned char *)bytes, length, &body);
        puts_(&body, "\"}}");
        free(bytes);
        int r = 1;
        Answer a = {0};
        /* (a role made a moment ago can't be used by Lambda for a few seconds: try again a few times) */
        for (int attempt = 0; attempt < 6; attempt++) {
            Call c = {"POST", "lambda", NULL, "/2015-03-31/functions", "", "application/json", NULL, NULL, body.data,
                      body.length};
            if (send_call(&c, &a)) break;
            if (a.status == 201 || a.status == 200) {
                r = 0;
                break;
            }
            if (a.status == 400 && strstr(of(&a.body), "cannot be assumed") && attempt < 5) {
                done(&a);
                Sleep(4000);
                continue;
            }
            if (a.status == 400 && strstr(of(&a.body), RUNNER_ROLE))
                failed("AWS couldn't give the cloud function its role, " RUNNER_ROLE ": is it made, and does Lambda "
                       "trust it? docs/cloud.md says how to make it.");
            else
                refused(&a, "making the cloud function");
            break;
        }
        free(body.data);
        if (r) {
            if (a.body.data) done(&a);
            return give_problem(problem, alloc);
        }
        json_string(of(&a.body), "FunctionArn", arn, sizeof arn);
        done(&a);
        remember("function", name);
        /* (a new function is Pending for a few seconds: wait until it can run) */
        for (int waited = 0; waited < 120; waited++) {
            if (function_state(name, state, sizeof state, NULL, 0)) return give_problem(problem, alloc);
            if (!strcmp(state, "Active")) break;
            if (!strcmp(state, "Failed"))
                return fail(problem, alloc, "AWS couldn't get the cloud function %s ready.", name);
            Sleep(1000);
        }
    } else {
        free(bytes);
    }
    int64_t *f = record(FUNCTION_FIELDS, alloc);
    f[FN_NAME] = (int64_t)(intptr_t)text(name, alloc);
    f[FN_PROGRAM] = (int64_t)(intptr_t)text(base_name(program), alloc);
    f[FN_ADDRESS] = (int64_t)(intptr_t)text(arn, alloc);
    *answer = (int64_t)(intptr_t)f;
    return 0;
}

static void json_text(Text *out, const char *s) {
    puts_(out, "\"");
    for (const unsigned char *c = (const unsigned char *)s; *c; c++) {
        if (*c == '"' || *c == '\\') putf(out, "\\%c", *c);
        else if (*c == '\n') puts_(out, "\\n");
        else if (*c == '\r') puts_(out, "\\r");
        else if (*c == '\t') puts_(out, "\\t");
        else if (*c < 0x20) putf(out, "\\u%04x", *c);
        else put(out, (const char *)c, 1);
    }
    puts_(out, "\"");
}

static int run_function(const int64_t *function, const char *event, int64_t *answer, char **problem, Alloc alloc) {
    char path[300];
    snprintf(path, sizeof path, "/2015-03-31/functions/%s/invocations", text_of(function[FN_NAME]));
    Call c = {"POST", "lambda", NULL, path, "", "application/json", NULL, NULL, event, strlen(event)};
    Answer a;
    if (send_call(&c, &a)) return give_problem(problem, alloc);
    if (a.status == 404) {
        done(&a);
        return fail(problem, alloc, "The cloud function %s isn't there any more (it may have been cleaned up).",
                    text_of(function[FN_NAME]));
    }
    if (a.status != 200) {
        refused(&a, "running the cloud function");
        done(&a);
        return give_problem(problem, alloc);
    }
    static char said[1 << 20];
    if (a.function_error[0]) {
        char message[1000] = "";
        json_string(of(&a.body), "errorMessage", message, sizeof message);
        done(&a);
        return fail(problem, alloc, "The cloud function %s failed in the cloud: %s", text_of(function[FN_NAME]),
                    message[0] ? message : "AWS gave no reason");
    }
    char code[8] = "0";
    const char *code_at = strstr(of(&a.body), "\"code\":");
    if (code_at) snprintf(code, sizeof code, "%d", atoi(code_at + 7));
    if (strcmp(code, "0")) {
        json_string(of(&a.body), "problem", said, sizeof said);
        trim(said);
        done(&a);
        return fail(problem, alloc, "The cloud function %s stopped: %.900s", text_of(function[FN_NAME]),
                    said[0] ? said : "it gave no reason");
    }
    said[0] = 0;
    json_string(of(&a.body), "output", said, sizeof said);
    done(&a);
    size_t n = strlen(said);
    while (n && (said[n - 1] == '\n' || said[n - 1] == '\r')) said[--n] = 0;
    *answer = (int64_t)(intptr_t)text(said, alloc);
    return 0;
}

/* the result of counter on f: the function run in the cloud on a cloud file (it reads it there) */
EXPORT int alk_cloud_run_on_file(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const int64_t *function = (const int64_t *)(intptr_t)values[0], *file = (const int64_t *)(intptr_t)values[1];
    const char *key;
    char bucket[100];
    if (!address_parts(text_of(file[F_ADDRESS]), bucket, sizeof bucket, &key))
        return fail(problem, alloc, "\"%s\" isn't the address of a cloud file.", text_of(file[F_ADDRESS]));
    Text event = {0};
    puts_(&event, "{\"bucket\":");
    json_text(&event, bucket);
    puts_(&event, ",\"key\":");
    json_text(&event, key);
    puts_(&event, "}");
    int r = run_function(function, of(&event), answer, problem, alloc);
    free(event.data);
    return r;
}

/* the result of counter on "some text": the function run in the cloud on text sent with it */
EXPORT int alk_cloud_run_on_text(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const int64_t *function = (const int64_t *)(intptr_t)values[0];
    const char *given = text_of(values[1]);
    if (strlen(given) > 5 * 1024 * 1024)
        return fail(problem, alloc, "Text sent to a cloud function can be at most 5 MB: put it in a cloud file "
                    "instead.");
    Text event = {0};
    puts_(&event, "{\"text\":");
    json_text(&event, given);
    puts_(&event, "}");
    int r = run_function(function, of(&event), answer, problem, alloc);
    free(event.data);
    return r;
}

/* --- everything Alankar made, and cleaning it up --------------------------------------------------------------- */

typedef struct {
    Text buckets, functions;      /* names, "name\n" each: only ones that are there and carry Alankar's tag */
} Made;

static int everything_made(Made *m) {
    memset(m, 0, sizeof *m);
    if (signed_in()) return 1;
    Text names = {0};
    remembered("bucket", &names);
    if (tagged("s3:bucket", &names)) {
        free(names.data);
        return 1;
    }
    for (char *walk = names.data ? names.data : (char *)"", *name; (name = next_line(&walk)) != NULL;) {
        if (strncmp(name, "alankar-", 8) || listed(&m->buckets, name)) continue;
        int exists = 0;
        if (bucket_exists(name, &exists)) {
            free(names.data);
            return 1;
        }
        if (!exists) forget("bucket", name);
        else if (is_alankars_bucket(name)) putf(&m->buckets, "%s\n", name);
    }
    free(names.data);
    names = (Text){0};
    remembered("function", &names);
    if (tagged("lambda:function", &names)) {
        free(names.data);
        return 1;
    }
    for (char *walk = names.data ? names.data : (char *)"", *name; (name = next_line(&walk)) != NULL;) {
        if (strncmp(name, "alankar-", 8) || listed(&m->functions, name)) continue;
        char state[40];
        int alankars = 0;
        if (function_about(name, state, sizeof state, NULL, 0, &alankars)) {
            free(names.data);
            return 1;
        }
        if (!state[0]) forget("function", name);
        else if (alankars) putf(&m->functions, "%s\n", name);
    }
    free(names.data);
    return 0;
}

/* how many files a bucket holds, and their size */
static int bucket_contents(const char *bucket, int64_t *count, int64_t *bytes, Text *keys) {
    *count = *bytes = 0;
    char token[1100] = "";
    for (;;) {
        Text query = {0};
        if (token[0]) {
            puts_(&query, "continuation-token=");
            url_encode(&query, token, 0);
            puts_(&query, "&");
        }
        puts_(&query, "list-type=2");
        Call c = {"GET", "s3", bucket, "/", of(&query)};
        Answer a;
        int r = send_call(&c, &a);
        free(query.data);
        if (r) return 1;
        if (a.status != 200) {
            r = refused(&a, "looking in Alankar's storage");
            done(&a);
            return r;
        }
        const char *at = of(&a.body);
        char key[1100], size[40];
        while ((at = strstr(at, "<Contents>")) != NULL) {
            const char *end = strstr(at, "</Contents>");
            if (!end) break;
            if (xml_value(at, "Key", key, sizeof key) && xml_value(at, "Size", size, sizeof size)) {
                (*count)++;
                *bytes += _atoi64(size);
                if (keys) putf(keys, "%s\n", key);
            }
            at = end;
        }
        char truncated[8] = "";
        xml_value(of(&a.body), "IsTruncated", truncated, sizeof truncated);
        if (strcmp(truncated, "true") || !xml_value(of(&a.body), "NextContinuationToken", token, sizeof token))
            token[0] = 0;
        done(&a);
        if (!token[0]) return 0;
    }
}

/* one line for each thing: "the S3 bucket alankar-files-1a2b3c4d in us-east-1, with 2 files (1.2 KB)" */
static int describe(const Made *m, Text *out) {
    char *copy = _strdup(of(&m->buckets));
    for (char *walk = copy, *name; (name = next_line(&walk)) != NULL;) {
        int64_t count, bytes;
        if (bucket_contents(name, &count, &bytes, NULL)) {
            free(copy);
            return 1;
        }
        char size[40];
        size_words(bytes, size, sizeof size);
        putf(out, "the S3 bucket %s in %s, with %lld file%s (%s)\n", name, region, (long long)count,
             count == 1 ? "" : "s", size);
    }
    free(copy);
    copy = _strdup(of(&m->functions));
    for (char *walk = copy, *name; (name = next_line(&walk)) != NULL;)
        putf(out, "the Lambda function %s in %s\n", name, region);
    free(copy);
    return 0;
}

/* everything Alankar made in the cloud: a line of text for each thing */
EXPORT int alk_cloud_everything(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    Made m;
    Text lines = {0};
    if (everything_made(&m) || describe(&m, &lines)) {
        free(m.buckets.data), free(m.functions.data), free(lines.data);
        return give_problem(problem, alloc);
    }
    List *all = list(alloc);
    for (char *walk = lines.data ? lines.data : (char *)"", *line; (line = next_line(&walk)) != NULL;)
        push(all, (int64_t)(intptr_t)text(line, alloc), alloc);
    free(m.buckets.data), free(m.functions.data), free(lines.data);
    *answer = (int64_t)(intptr_t)all;
    return 0;
}

/* the question before cleaning up ("" when there is nothing to delete) */
EXPORT int alk_cloud_cleanup_question(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    Made m;
    Text lines = {0};
    if (everything_made(&m) || describe(&m, &lines)) {
        free(m.buckets.data), free(m.functions.data), free(lines.data);
        return give_problem(problem, alloc);
    }
    Text question = {0};
    if (lines.length) {
        puts_(&question, "This deletes everything Alankar made in the cloud, for good:\n");
        for (char *walk = lines.data, *line; (line = next_line(&walk)) != NULL;) putf(&question, "  %s\n", line);
        puts_(&question, "Type yes to delete it all:");
    }
    *answer = (int64_t)(intptr_t)text(of(&question), alloc);
    free(m.buckets.data), free(m.functions.data), free(lines.data), free(question.data);
    return 0;
}

static int delete_bucket(const char *bucket, Text *said) {
    int64_t count, bytes;
    Text keys = {0};
    if (bucket_contents(bucket, &count, &bytes, &keys)) return 1;
    for (char *walk = keys.data ? keys.data : (char *)"", *key; (key = next_line(&walk)) != NULL;) {
        Text where = {0};
        puts_(&where, "/");
        url_encode(&where, key, 0);
        Call c = {"DELETE", "s3", bucket, of(&where), ""};
        Answer a;
        int r = send_call(&c, &a);
        free(where.data);
        if (r) return free(keys.data), 1;
        if (a.status != 204 && a.status != 200 && a.status != 404) {
            refused(&a, "deleting a cloud file");
            done(&a);
            return free(keys.data), 1;
        }
        done(&a);
    }
    free(keys.data);
    Call c = {"DELETE", "s3", bucket, "/", ""};
    Answer a;
    if (send_call(&c, &a)) return 1;
    int r = 0;
    if (a.status == 204 || a.status == 200 || a.status == 404) {
        forget("bucket", bucket);
        putf(said, "Deleted the S3 bucket %s and the %lld file%s in it.\n", bucket, (long long)count,
             count == 1 ? "" : "s");
    } else {
        r = refused(&a, "deleting Alankar's storage");
    }
    done(&a);
    return r;
}

static int delete_function(const char *name, Text *said) {
    char path[300];
    snprintf(path, sizeof path, "/2015-03-31/functions/%s", name);
    Call c = {"DELETE", "lambda", NULL, path, ""};
    Answer a;
    if (send_call(&c, &a)) return 1;
    int r = 0;
    if (a.status == 204 || a.status == 200 || a.status == 404) {
        forget("function", name);
        putf(said, "Deleted the Lambda function %s.\n", name);
    } else {
        r = refused(&a, "deleting a cloud function");
    }
    done(&a);
    return r;
}

/* clean up the cloud: everything Alankar made, deleted (with the answer to the question: only yes deletes) */
EXPORT int alk_cloud_cleanup(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    Made m;
    if (everything_made(&m)) return give_problem(problem, alloc);
    Text said = {0};
    int r = 0;
    if (!m.buckets.length && !m.functions.length) {
        puts_(&said, "Nothing in the cloud was made by Alankar.");
    } else if (!agreed(text_of(values[0]))) {
        puts_(&said, "Nothing was deleted: the answer wasn't yes.");
    } else {
        char *functions = _strdup(of(&m.functions)), *buckets = _strdup(of(&m.buckets));
        for (char *walk = functions, *name; !r && (name = next_line(&walk)) != NULL;) r = delete_function(name, &said);
        for (char *walk = buckets, *name; !r && (name = next_line(&walk)) != NULL;) r = delete_bucket(name, &said);
        free(functions);
        free(buckets);
        if (said.length && said.data[said.length - 1] == '\n') said.data[--said.length] = 0;
    }
    free(m.buckets.data), free(m.functions.data);
    if (r) {
        free(said.data);
        return give_problem(problem, alloc);
    }
    *answer = (int64_t)(intptr_t)text(of(&said), alloc);
    free(said.data);
    return 0;
}

/* --- for 'alankar cloud' (this file built as a library) and the tests ------------------------------------------ */

EXPORT void *alk_cloud_allocate(int64_t size) { return calloc(1, (size_t)size); }

/* the Authorization header for one request, as AWS's own Signature Version 4 examples sign it (the tests check it
   against them): values are method, host, path, query, date (20150830T123600Z), key id, secret, region, service,
   payload; only host and x-amz-date are signed */
EXPORT int alk_cloud_signature_for_test(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem;
    const char *payload = text_of(values[9]);
    char payload_hash[65];
    sha256_hex(payload, strlen(payload), payload_hash);
    Header headers[2] = {{"host", text_of(values[1])}, {"x-amz-date", text_of(values[4])}};
    Text out = {0};
    signature(&out, text_of(values[0]), text_of(values[2]), text_of(values[3]), headers, 2, payload_hash,
              text_of(values[4]), text_of(values[7]), text_of(values[8]), text_of(values[5]), text_of(values[6]));
    *answer = (int64_t)(intptr_t)text(of(&out), alloc);
    free(out.data);
    return 0;
}
