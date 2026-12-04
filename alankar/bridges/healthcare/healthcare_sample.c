/* 'the sample scan': a public CT scan of a test object, for learning, fetched the first time a program asks for it
   (after asking the person running it), and read from Alankar's cache after that, offline.

   It is the TAM-ARa phantom's supine CT (a model of a body made for testing scanners: not a person), from Zenodo
   record 18927128, under the Creative Commons Attribution 4.0 licence (CC BY 4.0). The archive is 42,462,485 bytes;
   it is used only if its MD5 is the one Zenodo publishes and its SHA-256 the one pinned here (and in
   alankar/toolchain/healthcare.toml, which 'alankar install --sample' uses: the two must agree, and a test checks
   that they do). It is unpacked with Windows' own tar into ALANKAR_HOME/cache (~/.alankar/cache), with a NOTICE.txt
   that gives the licence and the citation, which a scan's About box shows. Nothing is kept in a program's folder.

   An educational tool, not a medical device. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <urlmon.h>

#include <ctype.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "healthcare.h"
#include "healthcare_scan.h"

#define SAMPLE_NAME "TAM-ARa-CT-Supine"
#define SAMPLE_URL L"https://zenodo.org/api/records/18927128/files/TAM-ARa-CT-Supine.zip/content"
#define SAMPLE_SIZE 42462485LL
#define SAMPLE_MD5 "f35aa1b22fbe8bf6601f79a416079ba0"
#define SAMPLE_SHA256 "c3716effb84b619c68c4ef75f935c02887dbb726ee07c1755712aa7483173d54"

static const char *SAMPLE_NOTICE =
    "The TAM-ARa phantom: CT, supine\n"
    "\n"
    "A CT scan of the TAM-ARa dynamic anthropomorphic phantom, a model of a body made for testing scanners (not a\n"
    "person), from Zenodo record 18927128 (TAM-ARa-CT-Supine.zip, 42,462,485 bytes, MD5\n"
    "f35aa1b22fbe8bf6601f79a416079ba0, SHA-256 c3716effb84b619c68c4ef75f935c02887dbb726ee07c1755712aa7483173d54).\n"
    "\n"
    "Licence: Creative Commons Attribution 4.0 International (CC BY 4.0),\n"
    "https://creativecommons.org/licenses/by/4.0/. It is used here unchanged.\n"
    "\n"
    "Cite it as:\n"
    "Bakhtiari Moghaddam. (2026). DICOM Dataset of the TAM-ARa Dynamic Anthropomorphic Phantom: CT and CBCT\n"
    "Acquisitions in Supine and Upright Positions [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.18927128\n"
    "\n"
    "Alankar is an educational tool, not a medical device.\n";

int hc_load_scan(const char *path, HcScan **made, char **problem, Alloc alloc);
int64_t *hc_scan_answer(HcScan *scan, Alloc alloc);

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s) + 1;
    char *made = (char *)alloc((int64_t)n);
    memcpy(made, s, n);
    return made;
}

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[1600];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text(said, alloc);
    return 1;
}

/* ALANKAR_HOME, or ~/.alankar */
static void home(wchar_t *out, size_t size) {
    DWORD n = GetEnvironmentVariableW(L"ALANKAR_HOME", out, (DWORD)size);
    if (n > 0 && n < size) return;
    n = GetEnvironmentVariableW(L"USERPROFILE", out, (DWORD)size);
    if (n == 0 || n >= size) out[0] = 0;
    wcsncat(out, L"\\.alankar", size - wcslen(out) - 1);
}

static void narrow(const wchar_t *wide, char *out, int size) {
    if (!WideCharToMultiByte(CP_UTF8, 0, wide, -1, out, size, NULL, NULL)) out[0] = 0;
}

/* A file's MD5 or SHA-256, in hexadecimal (Windows' own cryptography). */
static int fingerprint(const wchar_t *path, LPCWSTR algorithm, char *hex) {
    BCRYPT_ALG_HANDLE alg = NULL;
    BCRYPT_HASH_HANDLE hash = NULL;
    unsigned char digest[32];
    DWORD length = 0, got = 0;
    int ok = 0;
    FILE *f = _wfopen(path, L"rb");
    if (!f) return 0;
    if (BCryptOpenAlgorithmProvider(&alg, algorithm, NULL, 0) == 0 &&
        BCryptGetProperty(alg, BCRYPT_HASH_LENGTH, (PUCHAR)&length, sizeof length, &got, 0) == 0 &&
        length <= sizeof digest && BCryptCreateHash(alg, &hash, NULL, 0, NULL, 0, 0) == 0) {
        static unsigned char part[1 << 20];
        size_t n;
        ok = 1;
        while ((n = fread(part, 1, sizeof part, f)) > 0)
            if (BCryptHashData(hash, part, (ULONG)n, 0) != 0) ok = 0;
        if (ok && BCryptFinishHash(hash, digest, length, 0) == 0) {
            for (DWORD i = 0; i < length; i++) sprintf(hex + 2 * i, "%02x", digest[i]);
        } else {
            ok = 0;
        }
    }
    if (hash) BCryptDestroyHash(hash);
    if (alg) BCryptCloseAlgorithmProvider(alg, 0);
    fclose(f);
    return ok;
}

static int installed(const wchar_t *folder) {
    wchar_t marker[1100];
    swprintf(marker, 1100, L"%ls\\.alankar-installed", folder);
    FILE *f = _wfopen(marker, L"rb");
    if (!f) return 0;
    char kept[80] = "";
    size_t n = fread(kept, 1, sizeof kept - 1, f);
    fclose(f);
    kept[n] = 0;
    return strncmp(kept, SAMPLE_SHA256, 64) == 0;
}

static int64_t file_size(const wchar_t *path) {
    WIN32_FILE_ATTRIBUTE_DATA facts;
    if (!GetFileAttributesExW(path, GetFileExInfoStandard, &facts)) return -1;
    return ((int64_t)facts.nFileSizeHigh << 32) | facts.nFileSizeLow;
}

static void remove_folder(const wchar_t *folder) {
    wchar_t pattern[1100];
    swprintf(pattern, 1100, L"%ls\\*", folder);
    WIN32_FIND_DATAW entry;
    HANDLE h = FindFirstFileW(pattern, &entry);
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (wcscmp(entry.cFileName, L".") == 0 || wcscmp(entry.cFileName, L"..") == 0) continue;
            wchar_t path[1100];
            swprintf(path, 1100, L"%ls\\%ls", folder, entry.cFileName);
            if (entry.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) remove_folder(path);
            else DeleteFileW(path);
        } while (FindNextFileW(h, &entry));
        FindClose(h);
    }
    RemoveDirectoryW(folder);
}

/* The archive, checked (size, MD5, SHA-256), then unpacked into folder, with its notice and the marker last. */
static int fetch(const wchar_t *cache, const wchar_t *folder, char **problem, Alloc alloc) {
    wchar_t archive[1100], part[1100], unpacking[1100], inner[1100], notice[1100], marker[1100], tar[600];
    swprintf(archive, 1100, L"%ls\\" SAMPLE_NAME L".zip", cache);
    swprintf(part, 1100, L"%ls.part", archive);
    CreateDirectoryW(cache, NULL);
    if (file_size(archive) != SAMPLE_SIZE) {
        printf("Downloading 40.5 MiB...\n");
        fflush(stdout);
        DeleteFileW(part);
        HRESULT got = URLDownloadToFileW(NULL, SAMPLE_URL, part, 0, NULL);
        if (got != S_OK) {
            DeleteFileW(part);
            return fail(problem, alloc, "The sample scan couldn't be downloaded (Windows said 0x%08lx): is this "
                        "computer on the internet?", (unsigned long)got);
        }
        if (!MoveFileExW(part, archive, MOVEFILE_REPLACE_EXISTING))
            return fail(problem, alloc, "The sample scan was downloaded, but couldn't be kept in the cache.");
    }
    char md5[65] = "", sha256[65] = "";
    int64_t size = file_size(archive);
    if (size != SAMPLE_SIZE || !fingerprint(archive, BCRYPT_MD5_ALGORITHM, md5) ||
        !fingerprint(archive, BCRYPT_SHA256_ALGORITHM, sha256) || strcmp(md5, SAMPLE_MD5) != 0 ||
        strcmp(sha256, SAMPLE_SHA256) != 0) {
        DeleteFileW(archive);
        return fail(problem, alloc, "The sample scan that was downloaded isn't the one expected (%lld bytes, MD5 %s, "
                    "SHA-256 %s), so it was deleted, unused. Try again later.", (long long)size, md5, sha256);
    }
    printf("Checked: MD5 and SHA-256 match. Unpacking...\n");
    fflush(stdout);
    swprintf(unpacking, 1100, L"%ls.unpacking", folder);
    remove_folder(unpacking);
    CreateDirectoryW(unpacking, NULL);
    GetSystemDirectoryW(tar, 500);
    wcscat(tar, L"\\tar.exe");
    wchar_t command[4000];
    swprintf(command, 4000, L"\"%ls\" -x -f \"%ls\" -C \"%ls\"", tar, archive, unpacking);
    STARTUPINFOW start = {sizeof start};
    PROCESS_INFORMATION process;
    if (!CreateProcessW(tar, command, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &start, &process))
        return fail(problem, alloc, "The sample scan couldn't be unpacked: Windows' tar.exe isn't there (it comes "
                    "with Windows 10 from 2018 on). 'alankar install --sample' can unpack it instead.");
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hProcess), CloseHandle(process.hThread);
    swprintf(inner, 1100, L"%ls\\" SAMPLE_NAME, unpacking);
    if (code != 0 || GetFileAttributesW(inner) == INVALID_FILE_ATTRIBUTES) {
        remove_folder(unpacking);
        return fail(problem, alloc, "The sample scan couldn't be unpacked (tar said %lu).", (unsigned long)code);
    }
    remove_folder(folder);
    if (!MoveFileExW(inner, folder, 0)) {
        remove_folder(unpacking);
        return fail(problem, alloc, "The sample scan was unpacked, but couldn't be put in the cache.");
    }
    remove_folder(unpacking);
    swprintf(notice, 1100, L"%ls\\NOTICE.txt", folder);
    FILE *f = _wfopen(notice, L"wb");
    if (f) fputs(SAMPLE_NOTICE, f), fclose(f);
    swprintf(marker, 1100, L"%ls\\.alankar-installed", folder);
    f = _wfopen(marker, L"wb");
    if (!f) return fail(problem, alloc, "The sample scan was unpacked, but its marker couldn't be written.");
    fputs(SAMPLE_SHA256 "\n", f);
    fclose(f);
    return 0;
}

/* the sample scan */
__declspec(dllexport) int alk_hc_sample_scan(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    wchar_t base[1000], cache[1100], folder[1100];
    home(base, 1000);
    swprintf(cache, 1100, L"%ls\\cache", base);
    swprintf(folder, 1100, L"%ls\\" SAMPLE_NAME, cache);
    char shown[2200];
    narrow(cache, shown, sizeof shown);
    if (!installed(folder)) {
        printf("This program uses a sample CT scan of a test object: the TAM-ARa phantom, a model of a body made for\n"
               "testing scanners (not a person).\n"
               "  Size:    40.5 MiB (42,462,485 bytes), from Zenodo: https://doi.org/10.5281/zenodo.18927128\n"
               "  Licence: Creative Commons Attribution 4.0 (CC BY 4.0)\n"
               "It is downloaded once, checked, and kept in %s; after that it works offline.\n"
               "Download it now? (yes or no) ", shown);
        fflush(stdout);
        char said[64] = "";
        if (!fgets(said, sizeof said, stdin)) said[0] = 0;
        for (char *c = said; *c; c++) *c = (char)tolower((unsigned char)*c);
        if (strncmp(said, "yes", 3) != 0 && strncmp(said, "y\n", 2) != 0 && strcmp(said, "y") != 0)
            return fail(problem, alloc, "The sample scan wasn't downloaded. To get it later, run 'alankar install "
                        "--sample', or run this program again and answer yes.");
        if (fetch(cache, folder, problem, alloc)) return 1;
        printf("The sample scan is ready.\n");
        fflush(stdout);
    }
    char path[2200];
    narrow(folder, path, sizeof path);
    HcScan *scan;
    if (hc_load_scan(path, &scan, problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)hc_scan_answer(scan, alloc);
    return 0;
}
