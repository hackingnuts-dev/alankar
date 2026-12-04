/* Records kept encrypted: the security pillar's sealing for the database bridge's file (database_bridge.c), used by
   a program that keeps patient records (every healthcare program, and any that says 'keep what is remembered,
   encrypted'). Built against libsodium, as the rest of the pillar is.

   The password comes from ALANKAR_RECORDS_PASSWORD or, if that isn't set, is asked for when the records are first
   needed, without showing what is typed (twice, for a new file, so a typing mistake can't lock them away). A key
   is made from it with Argon2id (crypto_pwhash: a fresh 16-byte salt for each file, the moderate limits), and each
   line (one record) is sealed with XSalsa20-Poly1305 (crypto_secretbox, a fresh random nonce for each line), then
   written in base64. A line changed by anyone, or sealed with another password, won't open.

   The file's first line is its header:
       alankar sealed records 1 SALT OPSLIMIT MEMLIMIT CHECK
   where CHECK is the words "alankar records" sealed with the key, so a wrong password is found at once, before any
   record is read. The password and key are wiped from memory when the program ends. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <sodium.h>

typedef struct {
    void (*open_key)(const char *header, char **new_header, const char *store_name);
    char *(*seal)(const char *line, size_t n);
    char *(*unseal)(const char *sealed, size_t n, size_t *length);
} AlkdSealing;

void alkd_sealing(const AlkdSealing *hooks);

static unsigned char key[crypto_secretbox_KEYBYTES];
static const char CHECK[] = "alankar records";
static const int VARIANT = sodium_base64_VARIANT_ORIGINAL;

static void stop(const char *message) {
    fprintf(stderr, "%s\n", message);
    fflush(stdout);
    exit(1);
}

static void forget_key(void) { sodium_memzero(key, sizeof key); }

/* A line typed without being shown (or, from a file or pipe, read as it is). */
static int read_hidden(const char *question, char *out, size_t size) {
    HANDLE in = GetStdHandle(STD_INPUT_HANDLE);
    DWORD mode = 0;
    int console = GetConsoleMode(in, &mode);
    printf("%s", question);
    fflush(stdout);
    if (console) SetConsoleMode(in, mode & ~ENABLE_ECHO_INPUT);
    int got = fgets(out, (int)size, stdin) != NULL;
    if (console) {
        SetConsoleMode(in, mode);
        printf("\n");
    }
    if (!got) return 0;
    size_t n = strlen(out);
    while (n && (out[n - 1] == '\n' || out[n - 1] == '\r')) out[--n] = 0;
    return 1;
}

static void password(int is_new, const char *store_name, char *out, size_t size) {
    DWORD n = GetEnvironmentVariableA("ALANKAR_RECORDS_PASSWORD", out, (DWORD)size);
    if (n > 0 && n < size) return;
    char question[1400];
    snprintf(question, sizeof question, is_new ? "A password for the encrypted records in %s: "
                                               : "The password for the encrypted records in %s: ", store_name);
    if (!read_hidden(question, out, size) || !*out)
        stop("The records are kept encrypted, so they need a password: type it when asked, or set "
             "ALANKAR_RECORDS_PASSWORD.");
    if (is_new) {
        char again[512];
        if (!read_hidden("The same password again: ", again, sizeof again) || strcmp(again, out) != 0) {
            sodium_memzero(again, sizeof again);
            sodium_memzero(out, size);
            stop("The two passwords weren't the same, so no records were kept. Run the program again.");
        }
        sodium_memzero(again, sizeof again);
    }
}

static char *base64(const unsigned char *bytes, size_t n) {
    size_t size = sodium_base64_encoded_len(n, VARIANT);
    char *text = (char *)malloc(size);
    if (!text) stop("The program ran out of memory.");
    sodium_bin2base64(text, size, bytes, n, VARIANT);
    return text;
}

static unsigned char *from_base64(const char *text, size_t n, size_t *length) {
    unsigned char *bytes = (unsigned char *)malloc(n + 1);
    if (!bytes) stop("The program ran out of memory.");
    if (sodium_base642bin(bytes, n, text, n, NULL, length, NULL, VARIANT) != 0) {
        free(bytes);
        return NULL;
    }
    return bytes;
}

static char *seal(const char *line, size_t n) {
    size_t total = crypto_secretbox_NONCEBYTES + crypto_secretbox_MACBYTES + n;
    unsigned char *box = (unsigned char *)malloc(total);
    if (!box) stop("The program ran out of memory.");
    randombytes_buf(box, crypto_secretbox_NONCEBYTES);
    crypto_secretbox_easy(box + crypto_secretbox_NONCEBYTES, (const unsigned char *)line, n, box, key);
    char *text = base64(box, total);
    free(box);
    return text;
}

static char *unseal(const char *sealed, size_t n, size_t *length) {
    size_t total;
    unsigned char *box = from_base64(sealed, n, &total);
    if (!box || total < crypto_secretbox_NONCEBYTES + crypto_secretbox_MACBYTES) {
        free(box);
        return NULL;
    }
    size_t plain_length = total - crypto_secretbox_NONCEBYTES - crypto_secretbox_MACBYTES;
    char *plain = (char *)malloc(plain_length + 1);
    if (!plain) stop("The program ran out of memory.");
    if (crypto_secretbox_open_easy((unsigned char *)plain, box + crypto_secretbox_NONCEBYTES,
                                   total - crypto_secretbox_NONCEBYTES, box, key) != 0) {
        free(box), free(plain);
        return NULL;
    }
    free(box);
    plain[plain_length] = 0;
    *length = plain_length;
    return plain;
}

static void make_key(const char *secret, const unsigned char *salt, unsigned long long ops, size_t mem) {
    if (crypto_pwhash(key, sizeof key, secret, strlen(secret), salt, ops, mem, crypto_pwhash_ALG_ARGON2ID13) != 0)
        stop("There wasn't enough memory to make the records' key from the password.");
}

static void open_key(const char *header, char **new_header, const char *store_name) {
    char secret[512];
    if (!header) {  /* a new file: a new password, salt and check */
        password(1, store_name, secret, sizeof secret);
        unsigned char salt[crypto_pwhash_SALTBYTES];
        randombytes_buf(salt, sizeof salt);
        unsigned long long ops = crypto_pwhash_OPSLIMIT_MODERATE;
        size_t mem = crypto_pwhash_MEMLIMIT_MODERATE;
        make_key(secret, salt, ops, mem);
        sodium_memzero(secret, sizeof secret);
        char *salt_text = base64(salt, sizeof salt), *check = seal(CHECK, sizeof CHECK - 1);
        size_t size = strlen(salt_text) + strlen(check) + 100;
        *new_header = (char *)malloc(size);
        snprintf(*new_header, size, "alankar sealed records 1 %s %llu %zu %s", salt_text, ops, mem, check);
        free(salt_text), free(check);
        return;
    }
    char salt_text[200], check[400];
    unsigned long long ops;
    size_t mem;
    int version;
    if (sscanf(header, "alankar sealed records %d %199s %llu %zu %399s", &version, salt_text, &ops, &mem, check) != 5 ||
        version != 1)
        stop("The encrypted records' file has a header Alankar can't read.");
    size_t salt_length;
    unsigned char *salt = from_base64(salt_text, strlen(salt_text), &salt_length);
    if (!salt || salt_length != crypto_pwhash_SALTBYTES) stop("The encrypted records' file has a damaged header.");
    password(0, store_name, secret, sizeof secret);
    make_key(secret, salt, ops, mem);
    sodium_memzero(secret, sizeof secret);
    free(salt);
    size_t length;
    char *opened = unseal(check, strlen(check), &length);
    int right = opened && length == sizeof CHECK - 1 && memcmp(opened, CHECK, length) == 0;
    free(opened);
    if (!right) {
        forget_key();
        char message[1400];
        snprintf(message, sizeof message, "That isn't the password for the encrypted records in %s.", store_name);
        stop(message);
    }
}

static const AlkdSealing HOOKS = {open_key, seal, unseal};

/* At the program's start (before the database is used): its records are kept encrypted. */
void alks_seal_records(void) {
    if (sodium_init() < 0) stop("The encryption library couldn't start.");
    atexit(forget_key);
    alkd_sealing(&HOOKS);
}
