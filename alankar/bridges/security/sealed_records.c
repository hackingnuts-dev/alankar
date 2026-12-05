/* Records kept encrypted: the security pillar's sealing for the database bridge's file (database_bridge.c), used by
   a program that keeps patient records (every healthcare program, and any that says 'keep what is remembered,
   encrypted'). Built against libsodium, as the rest of the pillar is.

   The records are sealed with their own key: 32 random bytes, made when the file is. That key is kept in the
   file's header twice over, never as it is:
     - sealed with a key made from the password (Argon2id: crypto_pwhash, a fresh 16-byte salt, moderate limits);
     - and, if the person asked for a recovery key when the file was made, sealed with a key made from it.
   The recovery key is 20 random bytes shown once, as 32 letters and digits in groups of 4, for the person to print
   or write down. It is never written anywhere by Alankar: not in the file, not beside it (if the program's output
   goes to a file, it isn't shown and none is made). Typed in place of the password, it opens the records and asks
   for a new password, which then takes the old one's place in the header; the records themselves stay as they
   are, and the recovery key keeps working.

   The password comes from ALANKAR_RECORDS_PASSWORD or, if that isn't set, is asked for when the records are first
   needed, without showing what is typed (twice, for a new file). Each line (one record) is sealed with
   XSalsa20-Poly1305 (crypto_secretbox, a fresh random nonce for each line), then written in base64. A line changed
   by anyone, or sealed with another key, won't open.

   The file's first line is its header:
       alankar sealed records 2 SALT OPSLIMIT MEMLIMIT BY_PASSWORD RECOVERY_SALT BY_RECOVERY CHECK
   (RECOVERY_SALT and BY_RECOVERY are "-" without a recovery key) where CHECK is the words "alankar records" sealed
   with the records' key. Version 1 files (the key made straight from the password, no recovery key) still open.
   Every key and password is wiped from memory when it is done with, and the records' key when the program ends. */

#define WIN32_LEAN_AND_MEAN
#ifdef _WIN32
#include <windows.h>
#else
#include <sys/stat.h>
#include <termios.h>
#include <unistd.h>
#endif

#include <ctype.h>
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

enum { KEY = crypto_secretbox_KEYBYTES, RECOVERY_BYTES = 20, RECOVERY_LETTERS = 32 };
static unsigned char key[KEY];  /* the records' own key */
static const char CHECK[] = "alankar records";
static const char LETTERS[] = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";  /* (no I, O, 0 or 1: easy to copy by hand) */
static const int VARIANT = sodium_base64_VARIANT_ORIGINAL;

static void stop(const char *message) {
    fflush(stdout);
    fprintf(stderr, "%s\n", message);
    exit(1);
}

static void forget_key(void) { sodium_memzero(key, sizeof key); }

/* A line typed without being shown (or, from a file or pipe, read as it is). */
static int read_line(const char *question, char *out, size_t size, int hidden) {
#ifdef _WIN32
    HANDLE in = GetStdHandle(STD_INPUT_HANDLE);
    DWORD mode = 0;
    int console = hidden && GetConsoleMode(in, &mode);
#else
    struct termios mode;
    int console = hidden && isatty(0) && tcgetattr(0, &mode) == 0;
#endif
    printf("%s", question);
    fflush(stdout);
#ifdef _WIN32
    if (console) SetConsoleMode(in, mode & ~ENABLE_ECHO_INPUT);
#else
    if (console) {
        struct termios quiet = mode;
        quiet.c_lflag &= ~(tcflag_t)ECHO;
        tcsetattr(0, TCSAFLUSH, &quiet);
    }
#endif
    int got = fgets(out, (int)size, stdin) != NULL;
    if (console) {
#ifdef _WIN32
        SetConsoleMode(in, mode);
#else
        tcsetattr(0, TCSAFLUSH, &mode);
#endif
        printf("\n");
    }
    if (!got) return 0;
    size_t n = strlen(out);
    while (n && (out[n - 1] == '\n' || out[n - 1] == '\r')) out[--n] = 0;
    return 1;
}

static int from_environment(const char *name, char *out, size_t size) {
#ifdef _WIN32
    DWORD n = GetEnvironmentVariableA(name, out, (DWORD)size);
    return n > 0 && n < size;
#else
    const char *value = getenv(name);
    size_t n = value ? strlen(value) : 0;
    if (!n || n >= size) return 0;
    memcpy(out, value, n + 1);
    return 1;
#endif
}

/* A new password, typed twice (or from the environment variable named). */
static void new_password(const char *variable, const char *question, char *out, size_t size) {
    if (from_environment(variable, out, size)) return;
    if (!read_line(question, out, size, 1) || !*out)
        stop("The records are kept encrypted, so they need a password: type it when asked, or set "
             "ALANKAR_RECORDS_PASSWORD.");
    char again[512];
    if (!read_line("The same password again: ", again, sizeof again, 1) || strcmp(again, out) != 0) {
        sodium_memzero(again, sizeof again);
        sodium_memzero(out, size);
        stop("The two passwords weren't the same, so no records were kept. Run the program again.");
    }
    sodium_memzero(again, sizeof again);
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

/* bytes sealed with a key (a fresh nonce first), in base64 */
static char *seal_with(const unsigned char *with, const unsigned char *bytes, size_t n) {
    size_t total = crypto_secretbox_NONCEBYTES + crypto_secretbox_MACBYTES + n;
    unsigned char *box = (unsigned char *)malloc(total);
    if (!box) stop("The program ran out of memory.");
    randombytes_buf(box, crypto_secretbox_NONCEBYTES);
    crypto_secretbox_easy(box + crypto_secretbox_NONCEBYTES, bytes, n, box, with);
    char *text = base64(box, total);
    free(box);
    return text;
}

/* what seal_with sealed, opened (NULL if it won't open with this key) */
static unsigned char *unseal_with(const unsigned char *with, const char *sealed, size_t n, size_t *length) {
    size_t total;
    unsigned char *box = from_base64(sealed, n, &total);
    if (!box || total < crypto_secretbox_NONCEBYTES + crypto_secretbox_MACBYTES) {
        free(box);
        return NULL;
    }
    size_t plain_length = total - crypto_secretbox_NONCEBYTES - crypto_secretbox_MACBYTES;
    unsigned char *plain = (unsigned char *)malloc(plain_length + 1);
    if (!plain) stop("The program ran out of memory.");
    if (crypto_secretbox_open_easy(plain, box + crypto_secretbox_NONCEBYTES, total - crypto_secretbox_NONCEBYTES,
                                   box, with) != 0) {
        free(box), free(plain);
        return NULL;
    }
    free(box);
    plain[plain_length] = 0;
    *length = plain_length;
    return plain;
}

static char *seal(const char *line, size_t n) { return seal_with(key, (const unsigned char *)line, n); }

static char *unseal(const char *sealed, size_t n, size_t *length) {
    return (char *)unseal_with(key, sealed, n, length);
}

static void from_password(unsigned char *out, const char *secret, const unsigned char *salt, unsigned long long ops,
                          size_t mem) {
    if (crypto_pwhash(out, KEY, secret, strlen(secret), salt, ops, mem, crypto_pwhash_ALG_ARGON2ID13) != 0)
        stop("There wasn't enough memory to make the records' key from the password.");
}

/* The key a recovery key's 20 bytes make (with its salt): they are random, so one hash is enough. */
static void from_recovery(unsigned char *out, const unsigned char *code, const unsigned char *salt) {
    crypto_generichash(out, KEY, code, RECOVERY_BYTES, salt, crypto_pwhash_SALTBYTES);
}

/* A typed recovery key's 20 bytes (dashes, spaces and small letters allowed); 0 if it isn't one. */
static int recovery_bytes(const char *typed, unsigned char *code) {
    char letters[RECOVERY_LETTERS];
    int n = 0;
    for (const char *c = typed; *c; c++) {
        if (*c == '-' || *c == ' ') continue;
        const char *at = strchr(LETTERS, toupper((unsigned char)*c));
        if (!at || !*c || n == RECOVERY_LETTERS) return 0;
        letters[n++] = (char)(at - LETTERS);
    }
    if (n != RECOVERY_LETTERS) return 0;
    memset(code, 0, RECOVERY_BYTES);
    for (int i = 0; i < RECOVERY_LETTERS * 5; i++)  /* (5 bits a letter, first bit first) */
        if (letters[i / 5] & (16 >> (i % 5))) code[i / 8] |= (unsigned char)(128 >> (i % 8));
    sodium_memzero(letters, sizeof letters);
    return 1;
}

static void recovery_text(const unsigned char *code, char *out) {  /* out: 8 groups of 4, 40 bytes */
    int at = 0;
    for (int letter = 0; letter < RECOVERY_LETTERS; letter++) {
        int value = 0;
        for (int b = 0; b < 5; b++) {
            int i = letter * 5 + b;
            value = value * 2 + ((code[i / 8] >> (7 - i % 8)) & 1);
        }
        if (letter && letter % 4 == 0) out[at++] = '-';
        out[at++] = LETTERS[value];
    }
    out[at] = 0;
}

static int output_goes_to_a_file(void) {
#ifdef _WIN32
    return GetFileType(GetStdHandle(STD_OUTPUT_HANDLE)) == FILE_TYPE_DISK;
#else
    struct stat about;
    return fstat(1, &about) == 0 && S_ISREG(about.st_mode);
#endif
}

/* Asked when the records are first made: a recovery key? (ALANKAR_RECORDS_RECOVERY=yes or no answers without
   asking; with the password from ALANKAR_RECORDS_PASSWORD and no answer given, none is made, silently.) */
static int wants_recovery(int password_given) {
    char answer[64];
    if (!from_environment("ALANKAR_RECORDS_RECOVERY", answer, sizeof answer)) {
        if (password_given) return 0;
        if (!read_line("Make a recovery key, to open the records if the password is ever lost? (yes or no): ",
                       answer, sizeof answer, 0))
            return 0;
    }
    for (char *c = answer; *c; c++) *c = (char)tolower((unsigned char)*c);
    if (strcmp(answer, "yes") != 0 && strcmp(answer, "y") != 0) return 0;
    if (output_goes_to_a_file()) {
        fprintf(stderr, "No recovery key was made: it is only ever shown on the screen, and this program's output "
                        "goes to a file, where it could end up kept beside the records.\n");
        return 0;
    }
    return 1;
}

/* The header line for the records' key: sealed under the password (a fresh salt), and the recovery part as it is. */
static char *header_for(const char *secret, const char *recovery_part) {
    unsigned char salt[crypto_pwhash_SALTBYTES], by_password[KEY];
    randombytes_buf(salt, sizeof salt);
    unsigned long long ops = crypto_pwhash_OPSLIMIT_MODERATE;
    size_t mem = crypto_pwhash_MEMLIMIT_MODERATE;
    from_password(by_password, secret, salt, ops, mem);
    char *salt_text = base64(salt, sizeof salt), *sealed_key = seal_with(by_password, key, KEY);
    char *check = seal(CHECK, sizeof CHECK - 1);
    sodium_memzero(by_password, sizeof by_password);
    size_t size = strlen(salt_text) + strlen(sealed_key) + strlen(recovery_part) + strlen(check) + 100;
    char *header = (char *)malloc(size);
    if (!header) stop("The program ran out of memory.");
    snprintf(header, size, "alankar sealed records 2 %s %llu %zu %s %s %s", salt_text, ops, mem, sealed_key,
             recovery_part, check);
    free(salt_text), free(sealed_key), free(check);
    return header;
}

static void new_file(char **new_header, const char *store_name) {
    char secret[512], question[1400];
    int given = from_environment("ALANKAR_RECORDS_PASSWORD", secret, sizeof secret);
    snprintf(question, sizeof question, "A password for the encrypted records in %s: ", store_name);
    if (!given) new_password("ALANKAR_RECORDS_PASSWORD", question, secret, sizeof secret);
    randombytes_buf(key, sizeof key);
    char *recovery_part = NULL;
    if (wants_recovery(given)) {
        unsigned char code[RECOVERY_BYTES], salt[crypto_pwhash_SALTBYTES], by_recovery[KEY];
        char shown[48];
        randombytes_buf(code, sizeof code);
        randombytes_buf(salt, sizeof salt);
        from_recovery(by_recovery, code, salt);
        char *salt_text = base64(salt, sizeof salt), *sealed_key = seal_with(by_recovery, key, KEY);
        recovery_part = (char *)malloc(strlen(salt_text) + strlen(sealed_key) + 2);
        if (!recovery_part) stop("The program ran out of memory.");
        sprintf(recovery_part, "%s %s", salt_text, sealed_key);
        free(salt_text), free(sealed_key);
        recovery_text(code, shown);
        printf("\nYour recovery key (shown only this once):\n\n    %s\n\n"
               "Print it or write it down, and keep it somewhere safe, away from this computer: it isn't kept "
               "anywhere else, and anyone who has it can read the records. If the password is ever lost, type the "
               "recovery key when the password is asked for.\n\n", shown);
        fflush(stdout);
        sodium_memzero(code, sizeof code), sodium_memzero(by_recovery, sizeof by_recovery);
        sodium_memzero(shown, sizeof shown);
    }
    *new_header = header_for(secret, recovery_part ? recovery_part : "- -");
    sodium_memzero(secret, sizeof secret);
    free(recovery_part);
}

static void wrong_password(const char *store_name) {
    forget_key();
    char message[1400];
    snprintf(message, sizeof message, "That isn't the password (or the recovery key) for the encrypted records in "
                                      "%s.", store_name);
    stop(message);
}

static int check_opens(const char *check) {
    size_t length;
    char *opened = unseal(check, strlen(check), &length);
    int right = opened && length == sizeof CHECK - 1 && memcmp(opened, CHECK, length) == 0;
    free(opened);
    return right;
}

/* The secret for a file that has records: the password, or a recovery key. */
static void typed_secret(const char *store_name, char *out, size_t size) {
    if (from_environment("ALANKAR_RECORDS_PASSWORD", out, size)) return;
    char question[1400];
    snprintf(question, sizeof question, "The password for the encrypted records in %s: ", store_name);
    if (!read_line(question, out, size, 1) || !*out)
        stop("The records are kept encrypted, so they need a password: type it when asked, or set "
             "ALANKAR_RECORDS_PASSWORD.");
}

static void open_key(const char *header, char **new_header, const char *store_name) {
    if (!header) {
        new_file(new_header, store_name);
        return;
    }
    char salt_text[200], sealed_key[400], recovery_salt[200], by_recovery_text[400], check[400];
    unsigned long long ops;
    size_t mem;
    int version = 0;
    sscanf(header, "alankar sealed records %d", &version);
    int read = version == 1 ? sscanf(header, "alankar sealed records 1 %199s %llu %zu %399s", salt_text, &ops, &mem,
                                     check) == 4
             : version == 2 ? sscanf(header, "alankar sealed records 2 %199s %llu %zu %399s %199s %399s %399s",
                                     salt_text, &ops, &mem, sealed_key, recovery_salt, by_recovery_text,
                                     check) == 7
             : 0;
    if (!read) stop("The encrypted records' file has a header Alankar can't read.");
    size_t salt_length;
    unsigned char *salt = from_base64(salt_text, strlen(salt_text), &salt_length);
    if (!salt || salt_length != crypto_pwhash_SALTBYTES) stop("The encrypted records' file has a damaged header.");
    char secret[512];
    typed_secret(store_name, secret, sizeof secret);
    unsigned char made[KEY], code[RECOVERY_BYTES];
    int recovered = 0;
    if (version == 1) {
        from_password(key, secret, salt, ops, mem);
    } else {
        size_t length;
        unsigned char *opened = NULL;
        if (strcmp(by_recovery_text, "-") != 0 && recovery_bytes(secret, code)) {  /* a recovery key */
            size_t recovery_salt_length;
            unsigned char *rsalt = from_base64(recovery_salt, strlen(recovery_salt), &recovery_salt_length);
            if (rsalt && recovery_salt_length == crypto_pwhash_SALTBYTES) {
                from_recovery(made, code, rsalt);
                opened = unseal_with(made, by_recovery_text, strlen(by_recovery_text), &length);
                recovered = opened != NULL;
            }
            free(rsalt);
            sodium_memzero(code, sizeof code);
        }
        if (!opened) {  /* the password */
            from_password(made, secret, salt, ops, mem);
            opened = unseal_with(made, sealed_key, strlen(sealed_key), &length);
        }
        sodium_memzero(made, sizeof made);
        if (!opened || length != KEY) {
            free(opened), free(salt);
            sodium_memzero(secret, sizeof secret);
            wrong_password(store_name);
        }
        memcpy(key, opened, KEY);
        sodium_memzero(opened, length);
        free(opened);
    }
    sodium_memzero(secret, sizeof secret);
    free(salt);
    if (!check_opens(check)) wrong_password(store_name);
    if (recovered) {  /* a new password, in the old one's place (the recovery key keeps working) */
        char question[1400], recovery_part[620];
        printf("The records were opened with the recovery key.\n");
        snprintf(question, sizeof question, "A new password for the encrypted records in %s: ", store_name);
        new_password("ALANKAR_RECORDS_NEW_PASSWORD", question, secret, sizeof secret);
        snprintf(recovery_part, sizeof recovery_part, "%s %s", recovery_salt, by_recovery_text);
        *new_header = header_for(secret, recovery_part);
        sodium_memzero(secret, sizeof secret);
        printf("The records have the new password now. The recovery key still opens them too.\n");
        fflush(stdout);
    }
}

static const AlkdSealing HOOKS = {open_key, seal, unseal};

/* At the program's start (before the database is used): its records are kept encrypted. */
void alks_seal_records(void) {
    if (sodium_init() < 0) stop("The encryption library couldn't start.");
    atexit(forget_key);
    alkd_sealing(&HOOKS);
}
