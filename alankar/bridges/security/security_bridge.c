/* The security and encryption pillar's side of a program: encryption, key pairs, signatures, fingerprints, stored
   passwords and random secrets, through libsodium (linked in, static). Each is one bridge call:
       int alk_sec_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Text is UTF-8 (char *), whole numbers int64, yes/no 0 or 1; a private key is a pointer to a Key (below).

   The methods, all libsodium's, none chosen by the program (so none can be chosen wrongly):
       a password becomes a key       Argon2id (crypto_pwhash), with a random salt for every encryption
       encrypting                     XChaCha20-Poly1305, in chunks (crypto_secretstream): a changed, missing or
                                      reordered chunk, or a cut-off end, is found, not decrypted
       encrypting for a public key    a random key for the stream, sealed for the key's X25519 half
                                      (crypto_box_seal), so only its private key can open it
       signing                        Ed25519, over the whole text or file (crypto_sign_init / update / final)
       fingerprints                   SHA-256 and SHA-512 (libsodium); MD5 and SHA-1 from Windows' own bcrypt.dll,
                                      only to check old files (the compiler warns, and strict mode refuses them)
       storing a password             Argon2id (crypto_pwhash_str): slow, salted, and its settings kept with it
       random secrets                 the operating system's generator (randombytes_buf)

   What is encrypted (a file, or text written as "alankar-encrypted:" and base 64) is:
       "ALKENC" 1, then how it was locked: 1 a password, 2 a public key, 3 a private key saved with a password
       for 1 and 3: Argon2id's operations limit and memory limit (8 bytes each), and the salt (16 bytes)
       for 2: the stream's key, sealed for the public key (80 bytes)
       the stream's header (24 bytes), then chunks of up to 64 KB, each 17 bytes longer than what it holds
   Everything before the chunks is checked with every chunk too (as additional data), so it can't be changed.

   Secrets (keys made from passwords, private keys) live in libsodium's guarded memory (sodium_malloc: locked out
   of the page file, with guard pages) and are wiped when done with. No message ever includes a password or a
   key; nothing is ever written to a log. */

#define WIN32_LEAN_AND_MEAN
#define _CRT_SECURE_NO_WARNINGS
#ifdef _WIN32
#include <windows.h>
#include <bcrypt.h>
#else
#include "old_hashes.h"  /* (MD5 and SHA-1, which Windows' BCrypt gives the bridge built for Windows) */
#endif

#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <sodium.h>

typedef void *(*Alloc)(int64_t);

#define CHUNK 65536
#define MAGIC "ALKENC"
#define MAGIC_SIZE 6
#define BY_PASSWORD 1
#define BY_PUBLIC_KEY 2
#define SAVED_KEY 3
#define SALT_SIZE crypto_pwhash_SALTBYTES                  /* 16 */
#define SEALED_SIZE (crypto_box_SEALBYTES + crypto_secretstream_xchacha20poly1305_KEYBYTES)   /* 48 + 32 */
#define LONGEST_PREFIX (MAGIC_SIZE + 2 + 16 + SALT_SIZE + SEALED_SIZE)

static const char ENCRYPTED_TEXT[] = "alankar-encrypted:";
static const char PUBLIC_KEY_TEXT[] = "alankar-public-key:";
static const char SIGNATURE_TEXT[] = "alankar-signature:";

/* A private key: both halves of a key pair (one to open what was encrypted for it, one to sign). */
typedef struct {
    unsigned char box_secret[crypto_box_SECRETKEYBYTES];      /* X25519 */
    unsigned char box_public[crypto_box_PUBLICKEYBYTES];
    unsigned char sign_secret[crypto_sign_SECRETKEYBYTES];    /* Ed25519 (its public half is inside it) */
} Key;

typedef struct { const char *public_key; Key *private_key; } KeyPair;   /* a record: a field in each 8 bytes */

/* --- giving answers ------------------------------------------------------------------------------------------- */

static char *text_of(const char *s, size_t n, Alloc alloc) {
    char *made = (char *)alloc((int64_t)n + 1);
    memcpy(made, s, n);
    made[n] = 0;
    return made;
}

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[700];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text_of(said, strlen(said), alloc);
    return 1;
}

static int ready(char **problem, Alloc alloc) {
    if (sodium_init() < 0) return fail(problem, alloc, "libsodium couldn't start (it found no random numbers).");
    return 0;
}

static const char *text_value(int64_t v) { return (const char *)(intptr_t)v; }

/* --- a growing buffer of bytes (what is being encrypted to, or decrypted to, when it is text) ----------------- */

typedef struct { unsigned char *bytes; size_t length, room; int secret; } Bytes;

static int bytes_add(Bytes *b, const void *data, size_t n) {
    if (b->length + n > b->room) {
        size_t room = b->room ? b->room : 4096;
        while (room < b->length + n) room *= 2;
        unsigned char *more = (unsigned char *)malloc(room);
        if (!more) return 0;
        if (b->length) memcpy(more, b->bytes, b->length);
        if (b->bytes) {
            sodium_memzero(b->bytes, b->room);  /* (what was decrypted is wiped, wherever it was) */
            free(b->bytes);
        }
        b->bytes = more, b->room = room;
    }
    memcpy(b->bytes + b->length, data, n);
    b->length += n;
    return 1;
}

static void bytes_free(Bytes *b) {
    if (b->bytes) {
        sodium_memzero(b->bytes, b->room);
        free(b->bytes);
    }
    b->bytes = NULL, b->length = b->room = 0;
}

/* --- where bytes come from and go to: text in memory, or a file ---------------------------------------------- */

typedef struct {
    FILE *file;                 /* a file, or */
    const unsigned char *data;  /* bytes in memory */
    size_t length, at;
} Source;

static size_t source_read(Source *s, unsigned char *into, size_t n) {
    if (s->file) return fread(into, 1, n, s->file);
    size_t left = s->length - s->at;
    if (n > left) n = left;
    memcpy(into, s->data + s->at, n);
    s->at += n;
    return n;
}

typedef struct {
    FILE *file;                 /* a file (written as name.part, renamed when all is well), or */
    Bytes *bytes;               /* bytes in memory */
} Sink;

static int sink_write(Sink *s, const void *data, size_t n) {
    if (s->file) return fwrite(data, 1, n, s->file) == n;
    return bytes_add(s->bytes, data, n);
}

#ifdef _WIN32
static FILE *open_file(const char *name, const wchar_t *how) {
    wchar_t wide[MAX_PATH * 2];
    if (!MultiByteToWideChar(CP_UTF8, 0, name, -1, wide, MAX_PATH * 2)) return NULL;
    return _wfopen(wide, how);
}

static int replace_file(const char *from, const char *to) {
    wchar_t a[MAX_PATH * 2], b[MAX_PATH * 2];
    if (!MultiByteToWideChar(CP_UTF8, 0, from, -1, a, MAX_PATH * 2)) return 0;
    if (!MultiByteToWideChar(CP_UTF8, 0, to, -1, b, MAX_PATH * 2)) return 0;
    return MoveFileExW(a, b, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0;
}

static void remove_file(const char *name) {
    wchar_t wide[MAX_PATH * 2];
    if (MultiByteToWideChar(CP_UTF8, 0, name, -1, wide, MAX_PATH * 2)) DeleteFileW(wide);
}
#else  /* (Linux's file names are UTF-8 already, and rename replaces the old file in one step) */
static FILE *open_file(const char *name, const wchar_t *how) {
    char mode[8];
    int i = 0;
    for (; how[i] && i < 7; i++) mode[i] = (char)how[i];
    mode[i] = 0;
    return fopen(name, mode);
}

static int replace_file(const char *from, const char *to) { return rename(from, to) == 0; }

static void remove_file(const char *name) { remove(name); }
#endif

static void put_u64(unsigned char *at, uint64_t v) {
    for (int i = 0; i < 8; i++) at[i] = (unsigned char)(v >> (8 * i));
}

static uint64_t get_u64(const unsigned char *at) {
    uint64_t v = 0;
    for (int i = 7; i >= 0; i--) v = (v << 8) | at[i];
    return v;
}

/* --- a password made into a key ------------------------------------------------------------------------------- */

static int password_key(unsigned char *key, const char *password, const unsigned char *salt, uint64_t ops,
                        uint64_t mem, char **problem, Alloc alloc) {
    if (!*password) return fail(problem, alloc, "The password is empty, so it would protect nothing.");
    if (crypto_pwhash(key, crypto_secretstream_xchacha20poly1305_KEYBYTES, password, strlen(password), salt, ops,
                      (size_t)mem, crypto_pwhash_ALG_ARGON2ID13) != 0)
        return fail(problem, alloc, "There wasn't enough memory to make a key from the password (Argon2id needs "
                                    "%llu MB).", (unsigned long long)(mem >> 20));
    return 0;
}

/* --- encrypting and decrypting a stream ---------------------------------------------------------------------- */

/* how: BY_PASSWORD or SAVED_KEY (secret is the password), or BY_PUBLIC_KEY (secret is the 32-byte box key). */
static int encrypt_stream(Source *in, Sink *out, int how, const char *password, const unsigned char *box_public,
                          char **problem, Alloc alloc) {
    unsigned char prefix[LONGEST_PREFIX];
    size_t prefix_size = 0;
    unsigned char *key = (unsigned char *)sodium_malloc(crypto_secretstream_xchacha20poly1305_KEYBYTES);
    if (!key) return fail(problem, alloc, "There wasn't enough memory to keep the key safe.");
    memcpy(prefix, MAGIC, MAGIC_SIZE);
    prefix[MAGIC_SIZE] = 1, prefix[MAGIC_SIZE + 1] = (unsigned char)how;
    prefix_size = MAGIC_SIZE + 2;
    if (how == BY_PUBLIC_KEY) {
        crypto_secretstream_xchacha20poly1305_keygen(key);
        if (crypto_box_seal(prefix + prefix_size, key, crypto_secretstream_xchacha20poly1305_KEYBYTES,
                            box_public) != 0) {
            sodium_free(key);
            return fail(problem, alloc, "That public key can't be encrypted for.");
        }
        prefix_size += SEALED_SIZE;
    } else {
        uint64_t ops = crypto_pwhash_OPSLIMIT_INTERACTIVE, mem = crypto_pwhash_MEMLIMIT_INTERACTIVE;
        put_u64(prefix + prefix_size, ops), put_u64(prefix + prefix_size + 8, mem);
        unsigned char *salt = prefix + prefix_size + 16;
        randombytes_buf(salt, SALT_SIZE);
        prefix_size += 16 + SALT_SIZE;
        if (password_key(key, password, salt, ops, mem, problem, alloc)) {
            sodium_free(key);
            return 1;
        }
    }
    crypto_secretstream_xchacha20poly1305_state state;
    unsigned char header[crypto_secretstream_xchacha20poly1305_HEADERBYTES];
    crypto_secretstream_xchacha20poly1305_init_push(&state, header, key);
    sodium_free(key);  /* (wiped as it is freed) */
    int ok = sink_write(out, prefix, prefix_size) && sink_write(out, header, sizeof header);
    unsigned char *plain = (unsigned char *)sodium_malloc(CHUNK);
    unsigned char *sealed = (unsigned char *)malloc(CHUNK + crypto_secretstream_xchacha20poly1305_ABYTES);
    if (!plain || !sealed) ok = 0;
    /* read one chunk ahead, so the last one is marked as the last */
    size_t have = ok ? source_read(in, plain, CHUNK) : 0;
    unsigned char *next = ok ? (unsigned char *)sodium_malloc(CHUNK) : NULL;
    if (ok && !next) ok = 0;
    while (ok) {
        size_t more = have == CHUNK ? source_read(in, next, CHUNK) : 0;
        unsigned char tag = more ? 0 : crypto_secretstream_xchacha20poly1305_TAG_FINAL;
        unsigned long long sealed_size;
        crypto_secretstream_xchacha20poly1305_push(&state, sealed, &sealed_size, plain, have, prefix, prefix_size,
                                                   tag);
        if (!sink_write(out, sealed, (size_t)sealed_size)) ok = 0;
        if (tag) break;
        unsigned char *swap = plain;
        plain = next, next = swap, have = more;
    }
    sodium_memzero(&state, sizeof state);
    if (plain) sodium_free(plain);
    if (next) sodium_free(next);
    free(sealed);
    if (in->file && ferror(in->file)) return fail(problem, alloc, "The file couldn't be read to the end.");
    if (!ok) return fail(problem, alloc, "The encrypted copy couldn't be written (is the disk full?).");
    return 0;
}

/* Reads how it was locked, then decrypts; *how is set to what the prefix says. Wanted: what it must be (0: any). */
static int decrypt_stream(Source *in, Sink *out, int wanted, const char *password, const Key *private_key,
                          char **problem, Alloc alloc) {
    unsigned char prefix[LONGEST_PREFIX];
    size_t prefix_size = MAGIC_SIZE + 2;
    if (source_read(in, prefix, prefix_size) != prefix_size || memcmp(prefix, MAGIC, MAGIC_SIZE) != 0)
        return fail(problem, alloc, "This wasn't encrypted by Alankar, so it can't be decrypted here.");
    if (prefix[MAGIC_SIZE] != 1)
        return fail(problem, alloc, "This was encrypted by a newer Alankar (format %d); update Alankar to decrypt it.",
                    prefix[MAGIC_SIZE]);
    int how = prefix[MAGIC_SIZE + 1];
    if (wanted == SAVED_KEY && how != SAVED_KEY)
        return fail(problem, alloc, "This file isn't a private key saved by Alankar.");
    if (wanted != SAVED_KEY && how == SAVED_KEY)
        return fail(problem, alloc, "This is a saved private key: load it with 'the private key from ... with the "
                                    "password ...'.");
    if (how == BY_PUBLIC_KEY && !private_key)
        return fail(problem, alloc, "This was encrypted for someone's public key, so it is decrypted with their "
                                    "private key, not a password.");
    if (how == BY_PASSWORD && private_key)
        return fail(problem, alloc, "This was encrypted with a password, so it is decrypted with that password, not "
                                    "a private key.");
    if (how != BY_PASSWORD && how != BY_PUBLIC_KEY && how != SAVED_KEY)
        return fail(problem, alloc, "This wasn't encrypted by Alankar, so it can't be decrypted here.");
    unsigned char *key = (unsigned char *)sodium_malloc(crypto_secretstream_xchacha20poly1305_KEYBYTES);
    if (!key) return fail(problem, alloc, "There wasn't enough memory to keep the key safe.");
    if (how == BY_PUBLIC_KEY) {
        if (source_read(in, prefix + prefix_size, SEALED_SIZE) != SEALED_SIZE) {
            sodium_free(key);
            return fail(problem, alloc, "This is cut short: it ends before the encrypted part starts.");
        }
        if (crypto_box_seal_open(key, prefix + prefix_size, SEALED_SIZE, private_key->box_public,
                                 private_key->box_secret) != 0) {
            sodium_free(key);
            return fail(problem, alloc, "This wasn't encrypted for this private key's public key (or it was "
                                        "changed after it was encrypted).");
        }
        prefix_size += SEALED_SIZE;
    } else {
        if (source_read(in, prefix + prefix_size, 16 + SALT_SIZE) != 16 + SALT_SIZE) {
            sodium_free(key);
            return fail(problem, alloc, "This is cut short: it ends before the encrypted part starts.");
        }
        uint64_t ops = get_u64(prefix + prefix_size), mem = get_u64(prefix + prefix_size + 8);
        /* (settings past libsodium's 'sensitive' ones would only make the computer work for minutes: refused) */
        if (ops < crypto_pwhash_OPSLIMIT_MIN || ops > crypto_pwhash_OPSLIMIT_SENSITIVE ||
            mem < crypto_pwhash_MEMLIMIT_MIN || mem > crypto_pwhash_MEMLIMIT_SENSITIVE) {
            sodium_free(key);
            return fail(problem, alloc, "This asks for password settings Alankar never uses, so it was changed or "
                                        "isn't Alankar's.");
        }
        const unsigned char *salt = prefix + prefix_size + 16;
        prefix_size += 16 + SALT_SIZE;
        if (password_key(key, password, salt, ops, mem, problem, alloc)) {
            sodium_free(key);
            return 1;
        }
    }
    unsigned char header[crypto_secretstream_xchacha20poly1305_HEADERBYTES];
    crypto_secretstream_xchacha20poly1305_state state;
    if (source_read(in, header, sizeof header) != sizeof header ||
        crypto_secretstream_xchacha20poly1305_init_pull(&state, header, key) != 0) {
        sodium_free(key);
        return fail(problem, alloc, "This is cut short: it ends before the encrypted part starts.");
    }
    sodium_free(key);
    size_t sealed_room = CHUNK + crypto_secretstream_xchacha20poly1305_ABYTES;
    unsigned char *sealed = (unsigned char *)malloc(sealed_room);
    unsigned char *plain = (unsigned char *)sodium_malloc(CHUNK);
    int result = 0, first = 1;
    if (!sealed || !plain) result = fail(problem, alloc, "There wasn't enough memory to decrypt it.");
    while (!result) {
        size_t got = source_read(in, sealed, sealed_room);
        unsigned long long plain_size;
        unsigned char tag;
        if (got < crypto_secretstream_xchacha20poly1305_ABYTES ||
            crypto_secretstream_xchacha20poly1305_pull(&state, plain, &plain_size, &tag, sealed, got, prefix,
                                                       prefix_size) != 0) {
            if (how == BY_PUBLIC_KEY || !first)
                result = fail(problem, alloc, "It was changed after it was encrypted, or part of it is missing, so "
                                              "it wasn't decrypted.");
            else
                result = fail(problem, alloc, "The password is wrong, or it was changed after it was encrypted, so "
                                              "it wasn't decrypted.");
            break;
        }
        first = 0;
        if (!sink_write(out, plain, (size_t)plain_size)) {
            result = fail(problem, alloc, "The decrypted copy couldn't be written (is the disk full?).");
            break;
        }
        if (tag == crypto_secretstream_xchacha20poly1305_TAG_FINAL) {
            unsigned char extra;
            if (source_read(in, &extra, 1) == 1)
                result = fail(problem, alloc, "Something was added after the end of what was encrypted, so it "
                                              "wasn't trusted.");
            break;
        }
        if (got < sealed_room) {
            result = fail(problem, alloc, "It was cut short after it was encrypted (its end is missing), so it "
                                          "wasn't trusted.");
            break;
        }
    }
    sodium_memzero(&state, sizeof state);
    if (plain) sodium_free(plain);
    free(sealed);
    return result;
}

/* --- base 64, for encrypted text, public keys and signatures ------------------------------------------------- */

static char *as_text(const char *label, const unsigned char *bytes, size_t n, Alloc alloc) {
    size_t label_size = strlen(label);
    size_t size = sodium_base64_ENCODED_LEN(n, sodium_base64_VARIANT_ORIGINAL);
    char *made = (char *)alloc((int64_t)(label_size + size));
    memcpy(made, label, label_size);
    sodium_bin2base64(made + label_size, size, bytes, n, sodium_base64_VARIANT_ORIGINAL);
    return made;
}

/* The bytes after the label, or NULL (and *n untouched) if the text isn't that. Spaces and new lines (from text
   copied out of an e-mail) are skipped. */
static unsigned char *from_text(const char *label, const char *text, size_t *n) {
    while (*text == ' ' || *text == '\n' || *text == '\r' || *text == '\t') text++;
    size_t label_size = strlen(label);
    if (strncmp(text, label, label_size) != 0) return NULL;
    text += label_size;
    size_t length = strlen(text);
    unsigned char *bytes = (unsigned char *)malloc(length + 1);
    size_t got;
    if (!bytes || sodium_base642bin(bytes, length + 1, text, length, " \r\n\t", &got, NULL,
                                    sodium_base64_VARIANT_ORIGINAL) != 0) {
        free(bytes);
        return NULL;
    }
    *n = got;
    return bytes;
}

static int public_key_from(const char *text, unsigned char *box_public, unsigned char *sign_public,
                           char **problem, Alloc alloc) {
    size_t n = 0;
    unsigned char *bytes = from_text(PUBLIC_KEY_TEXT, text, &n);
    if (!bytes || n != crypto_box_PUBLICKEYBYTES + crypto_sign_PUBLICKEYBYTES) {
        free(bytes);
        return fail(problem, alloc, "That isn't a public key made by Alankar (one starts with \"%s\").",
                    PUBLIC_KEY_TEXT);
    }
    if (box_public) memcpy(box_public, bytes, crypto_box_PUBLICKEYBYTES);
    if (sign_public) memcpy(sign_public, bytes + crypto_box_PUBLICKEYBYTES, crypto_sign_PUBLICKEYBYTES);
    free(bytes);
    return 0;
}

static char *public_key_text(const Key *key, Alloc alloc) {
    unsigned char both[crypto_box_PUBLICKEYBYTES + crypto_sign_PUBLICKEYBYTES];
    memcpy(both, key->box_public, crypto_box_PUBLICKEYBYTES);
    crypto_sign_ed25519_sk_to_pk(both + crypto_box_PUBLICKEYBYTES, key->sign_secret);
    return as_text(PUBLIC_KEY_TEXT, both, sizeof both, alloc);
}

/* --- encrypting and decrypting text --------------------------------------------------------------------------- */

static int encrypt_text(const char *text, int how, const char *password, const unsigned char *box_public,
                        int64_t *answer, char **problem, Alloc alloc) {
    Source in = {0};
    in.data = (const unsigned char *)text, in.length = strlen(text);
    Bytes made = {0};
    Sink out = {NULL, &made};
    if (encrypt_stream(&in, &out, how, password, box_public, problem, alloc)) {
        bytes_free(&made);
        return 1;
    }
    *answer = (int64_t)(intptr_t)as_text(ENCRYPTED_TEXT, made.bytes, made.length, alloc);
    bytes_free(&made);
    return 0;
}

static int decrypt_text(const char *text, const char *password, const Key *key, int64_t *answer, char **problem,
                        Alloc alloc) {
    size_t n = 0;
    unsigned char *bytes = from_text(ENCRYPTED_TEXT, text, &n);
    if (!bytes)
        return fail(problem, alloc, "That isn't text encrypted by Alankar (it starts with \"%s\").", ENCRYPTED_TEXT);
    Source in = {0};
    in.data = bytes, in.length = n;
    Bytes made = {0};
    Sink out = {NULL, &made};
    int failed = decrypt_stream(&in, &out, 0, password, key, problem, alloc);
    free(bytes);
    if (failed) {
        bytes_free(&made);
        return 1;
    }
    if (made.length && memchr(made.bytes, 0, made.length)) {
        bytes_free(&made);
        return fail(problem, alloc, "What was encrypted isn't text (it has bytes text can't hold): decrypt it into "
                                    "a file instead.");
    }
    *answer = (int64_t)(intptr_t)text_of((const char *)(made.bytes ? made.bytes : (unsigned char *)""), made.length,
                                         alloc);
    bytes_free(&made);
    return 0;
}

/* encrypt "my message" with the password p */
__declspec(dllexport) int alk_sec_encrypt(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    return encrypt_text(text_value(values[0]), BY_PASSWORD, text_value(values[1]), NULL, answer, problem, alloc);
}

/* decrypt secret with the password p */
__declspec(dllexport) int alk_sec_decrypt(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    return decrypt_text(text_value(values[0]), text_value(values[1]), NULL, answer, problem, alloc);
}

/* encrypt "my message" for ravi's public key */
__declspec(dllexport) int alk_sec_encrypt_for(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    unsigned char box_public[crypto_box_PUBLICKEYBYTES];
    if (public_key_from(text_value(values[1]), box_public, NULL, problem, alloc)) return 1;
    return encrypt_text(text_value(values[0]), BY_PUBLIC_KEY, NULL, box_public, answer, problem, alloc);
}

/* decrypt secret with keys's private key */
__declspec(dllexport) int alk_sec_decrypt_with_key(const int64_t *values, int64_t *answer, char **problem,
                                                   Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    return decrypt_text(text_value(values[0]), NULL, (const Key *)(intptr_t)values[1], answer, problem, alloc);
}

/* --- encrypting and decrypting files -------------------------------------------------------------------------- */

/* The file written: `to` if it was given, otherwise the file's name with ".locked" added (encrypting) or taken
   off (decrypting). */
static int output_name(const char *file, const char *to, int encrypting, char *name, size_t size, char **problem,
                       Alloc alloc) {
    if (to && *to) {
        snprintf(name, size, "%s", to);
    } else if (encrypting) {
        snprintf(name, size, "%s.locked", file);
    } else {
        size_t n = strlen(file);
        if (n <= 7 || _stricmp(file + n - 7, ".locked") != 0)
            return fail(problem, alloc, "\"%s\" doesn't end in .locked, so say where the decrypted file goes: "
                                        "'decrypt the file \"%s\" with ... to \"name\"'.", file, file);
        snprintf(name, size, "%.*s", (int)(n - 7), file);
    }
    if (_stricmp(name, file) == 0)
        return fail(problem, alloc, "A file can't be encrypted or decrypted onto itself: give it another name.");
    return 0;
}

static int file_work(const char *file, const char *to, int encrypting, int how, const char *password,
                     const unsigned char *box_public, const Key *key, char **problem, Alloc alloc) {
    char name[MAX_PATH * 2], part[MAX_PATH * 2 + 8];
    if (output_name(file, to, encrypting, name, sizeof name, problem, alloc)) return 1;
    FILE *source = open_file(file, L"rb");
    if (!source) return fail(problem, alloc, "The file \"%s\" couldn't be opened.", file);
    snprintf(part, sizeof part, "%s.part", name);
    FILE *target = open_file(part, L"wb");
    if (!target) {
        fclose(source);
        return fail(problem, alloc, "\"%s\" couldn't be written.", name);
    }
    Source in = {source, NULL, 0, 0};
    Sink out = {target, NULL};
    int failed = encrypting ? encrypt_stream(&in, &out, how, password, box_public, problem, alloc)
                            : decrypt_stream(&in, &out, 0, password, key, problem, alloc);
    fclose(source);
    if (fclose(target) != 0 && !failed) failed = fail(problem, alloc, "\"%s\" couldn't be written.", name);
    if (failed) {
        remove_file(part);  /* (nothing half-decrypted, or decrypted but not trusted, is left behind) */
        return 1;
    }
    if (!replace_file(part, name)) {
        remove_file(part);
        return fail(problem, alloc, "\"%s\" couldn't be written (is it open in another program?).", name);
    }
    return 0;
}

/* encrypt the file "notes.txt" with the password p (to "notes.txt.locked", or the name after 'to') */
__declspec(dllexport) int alk_sec_encrypt_file(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    return file_work(text_value(values[0]), text_value(values[2]), 1, BY_PASSWORD, text_value(values[1]), NULL,
                     NULL, problem, alloc);
}

/* decrypt the file "notes.txt.locked" with the password p (to "notes.txt", or the name after 'to') */
__declspec(dllexport) int alk_sec_decrypt_file(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    return file_work(text_value(values[0]), text_value(values[2]), 0, BY_PASSWORD, text_value(values[1]), NULL,
                     NULL, problem, alloc);
}

/* encrypt the file "notes.txt" for ravi's public key */
__declspec(dllexport) int alk_sec_encrypt_file_for(const int64_t *values, int64_t *answer, char **problem,
                                                   Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    unsigned char box_public[crypto_box_PUBLICKEYBYTES];
    if (public_key_from(text_value(values[1]), box_public, NULL, problem, alloc)) return 1;
    return file_work(text_value(values[0]), text_value(values[2]), 1, BY_PUBLIC_KEY, NULL, box_public, NULL,
                     problem, alloc);
}

/* decrypt the file "notes.txt.locked" with keys's private key */
__declspec(dllexport) int alk_sec_decrypt_file_with_key(const int64_t *values, int64_t *answer, char **problem,
                                                        Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    return file_work(text_value(values[0]), text_value(values[2]), 0, BY_PUBLIC_KEY, NULL, NULL,
                     (const Key *)(intptr_t)values[1], problem, alloc);
}

/* --- key pairs ----------------------------------------------------------------------------------------------- */

static Key *new_key(char **problem, Alloc alloc) {
    Key *key = (Key *)sodium_malloc(sizeof(Key));  /* (kept for the program's life: a program holds few keys) */
    if (!key) fail(problem, alloc, "There wasn't enough memory to keep a private key safe.");
    return key;
}

/* a new key pair: a record, its public key (text, to share) and its private key (kept hidden) */
__declspec(dllexport) int alk_sec_key_pair(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values;
    if (ready(problem, alloc)) return 1;
    Key *key = new_key(problem, alloc);
    if (!key) return 1;
    unsigned char sign_public[crypto_sign_PUBLICKEYBYTES];
    crypto_box_keypair(key->box_public, key->box_secret);
    crypto_sign_keypair(sign_public, key->sign_secret);
    KeyPair *pair = (KeyPair *)alloc(sizeof(KeyPair));
    pair->public_key = public_key_text(key, alloc);
    pair->private_key = key;
    *answer = (int64_t)(intptr_t)pair;
    return 0;
}

/* the public key of a private key (one loaded from a file, say) */
__declspec(dllexport) int alk_sec_public_key(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)public_key_text((const Key *)(intptr_t)values[0], alloc);
    return 0;
}

/* save keys's private key to "me.key" with the password p: encrypted, never as it is */
__declspec(dllexport) int alk_sec_save_key(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    if (ready(problem, alloc)) return 1;
    const Key *key = (const Key *)(intptr_t)values[0];
    const char *file = text_value(values[1]);
    char part[MAX_PATH * 2 + 8];
    snprintf(part, sizeof part, "%s.part", file);
    FILE *target = open_file(part, L"wb");
    if (!target) return fail(problem, alloc, "\"%s\" couldn't be written.", file);
    Source in = {0};
    in.data = (const unsigned char *)key, in.length = sizeof(Key);
    Sink out = {target, NULL};
    int failed = encrypt_stream(&in, &out, SAVED_KEY, text_value(values[2]), NULL, problem, alloc);
    if (fclose(target) != 0 && !failed) failed = fail(problem, alloc, "\"%s\" couldn't be written.", file);
    if (failed || !replace_file(part, file)) {
        remove_file(part);
        return failed ? 1 : fail(problem, alloc, "\"%s\" couldn't be written.", file);
    }
    return 0;
}

/* the private key from "me.key" with the password p */
__declspec(dllexport) int alk_sec_load_key(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    const char *file = text_value(values[0]);
    FILE *source = open_file(file, L"rb");
    if (!source) return fail(problem, alloc, "The file \"%s\" couldn't be opened.", file);
    Source in = {source, NULL, 0, 0};
    Bytes made = {0};
    Sink out = {NULL, &made};
    int failed = decrypt_stream(&in, &out, SAVED_KEY, text_value(values[1]), NULL, problem, alloc);
    fclose(source);
    if (!failed && made.length != sizeof(Key))
        failed = fail(problem, alloc, "\"%s\" doesn't hold a private key Alankar can use.", file);
    Key *key = failed ? NULL : new_key(problem, alloc);
    if (key) memcpy(key, made.bytes, sizeof(Key));
    bytes_free(&made);
    if (!key) return 1;
    *answer = (int64_t)(intptr_t)key;
    return 0;
}

/* How a private key is written when shown: never what it is. */
__declspec(dllexport) char *alk_sec_key_text(void *key, Alloc alloc) {
    (void)key;
    static const char hidden[] = "a private key (hidden)";
    return text_of(hidden, sizeof hidden - 1, alloc);
}

/* --- signing and checking signatures ------------------------------------------------------------------------- */

static int feed(crypto_sign_state *state, const char *what, int is_file, char **problem, Alloc alloc) {
    if (!is_file) {
        crypto_sign_update(state, (const unsigned char *)what, strlen(what));
        return 0;
    }
    FILE *f = open_file(what, L"rb");
    if (!f) return fail(problem, alloc, "The file \"%s\" couldn't be opened.", what);
    unsigned char *buffer = (unsigned char *)malloc(CHUNK);
    size_t n;
    while (buffer && (n = fread(buffer, 1, CHUNK, f)) > 0) crypto_sign_update(state, buffer, n);
    int bad = !buffer || ferror(f);
    free(buffer);
    fclose(f);
    if (bad) return fail(problem, alloc, "The file \"%s\" couldn't be read to the end.", what);
    return 0;
}

static int sign(const char *what, int is_file, const Key *key, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    crypto_sign_state state;
    crypto_sign_init(&state);
    if (feed(&state, what, is_file, problem, alloc)) return 1;
    unsigned char signature[crypto_sign_BYTES];
    crypto_sign_final_create(&state, signature, NULL, key->sign_secret);
    sodium_memzero(&state, sizeof state);
    *answer = (int64_t)(intptr_t)as_text(SIGNATURE_TEXT, signature, sizeof signature, alloc);
    return 0;
}

static int check(const char *signature_text, const char *what, int is_file, const char *public_text,
                 int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    unsigned char sign_public[crypto_sign_PUBLICKEYBYTES];
    if (public_key_from(public_text, NULL, sign_public, problem, alloc)) return 1;
    size_t n = 0;
    unsigned char *signature = from_text(SIGNATURE_TEXT, signature_text, &n);
    if (!signature || n != crypto_sign_BYTES) {
        free(signature);
        *answer = 0;  /* (not a signature at all: it doesn't check out) */
        return 0;
    }
    crypto_sign_state state;
    crypto_sign_init(&state);
    if (feed(&state, what, is_file, problem, alloc)) {
        free(signature);
        return 1;
    }
    *answer = crypto_sign_final_verify(&state, signature, sign_public) == 0;
    free(signature);
    return 0;
}

/* sign message with keys's private key */
__declspec(dllexport) int alk_sec_sign(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    return sign(text_value(values[0]), 0, (const Key *)(intptr_t)values[1], answer, problem, alloc);
}

/* sign the file "report.pdf" with keys's private key */
__declspec(dllexport) int alk_sec_sign_file(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    return sign(text_value(values[0]), 1, (const Key *)(intptr_t)values[1], answer, problem, alloc);
}

/* the signature s of message checks out with ravi's public key */
__declspec(dllexport) int alk_sec_check(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    return check(text_value(values[0]), text_value(values[1]), 0, text_value(values[2]), answer, problem, alloc);
}

/* the signature s of the file "report.pdf" checks out with ravi's public key */
__declspec(dllexport) int alk_sec_check_file(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    return check(text_value(values[0]), text_value(values[1]), 1, text_value(values[2]), answer, problem, alloc);
}

/* --- fingerprints --------------------------------------------------------------------------------------------- */

enum { SHA256 = 0, SHA512 = 1, SHA1 = 2, MD5 = 3 };

typedef struct {
    int which;
    crypto_hash_sha256_state sha256;
    crypto_hash_sha512_state sha512;
#ifdef _WIN32
    BCRYPT_ALG_HANDLE algorithm;
    BCRYPT_HASH_HANDLE hash;
#else
    OldHash old;
#endif
} Hashing;

static int hash_start(Hashing *h, int which, char **problem, Alloc alloc) {
    memset(h, 0, sizeof *h);
    h->which = which;
    if (which == SHA256) return crypto_hash_sha256_init(&h->sha256), 0;
    if (which == SHA512) return crypto_hash_sha512_init(&h->sha512), 0;
#ifdef _WIN32
    if (BCryptOpenAlgorithmProvider(&h->algorithm, which == SHA1 ? BCRYPT_SHA1_ALGORITHM : BCRYPT_MD5_ALGORITHM,
                                    NULL, 0) != 0 ||
        BCryptCreateHash(h->algorithm, &h->hash, NULL, 0, NULL, 0, 0) != 0)
        return fail(problem, alloc, "Windows' cryptography wouldn't work out an %s.", which == SHA1 ? "SHA-1" : "MD5");
#else
    (void)problem, (void)alloc;
    old_hash_start(&h->old, which == SHA1);
#endif
    return 0;
}

static void hash_add(Hashing *h, const unsigned char *data, size_t n) {
    if (h->which == SHA256) crypto_hash_sha256_update(&h->sha256, data, n);
    else if (h->which == SHA512) crypto_hash_sha512_update(&h->sha512, data, n);
#ifdef _WIN32
    else BCryptHashData(h->hash, (PUCHAR)data, (ULONG)n, 0);
#else
    else old_hash_add(&h->old, data, n);
#endif
}

static char *hash_end(Hashing *h, Alloc alloc) {
    unsigned char digest[64];
    size_t n = h->which == SHA256 ? 32 : h->which == SHA512 ? 64 : h->which == SHA1 ? 20 : 16;
    if (h->which == SHA256) crypto_hash_sha256_final(&h->sha256, digest);
    else if (h->which == SHA512) crypto_hash_sha512_final(&h->sha512, digest);
    else {
#ifdef _WIN32
        BCryptFinishHash(h->hash, digest, (ULONG)n, 0);
        BCryptDestroyHash(h->hash);
        BCryptCloseAlgorithmProvider(h->algorithm, 0);
#else
        old_hash_end(&h->old, digest);
#endif
    }
    char *made = (char *)alloc((int64_t)n * 2 + 1);
    sodium_bin2hex(made, n * 2 + 1, digest, n);
    return made;
}

/* the SHA-256 of "text" (and SHA-512, SHA-1, MD5): lowercase hexadecimal, as sha256sum writes it */
__declspec(dllexport) int alk_sec_hash(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    Hashing h;
    if (hash_start(&h, (int)values[1], problem, alloc)) return 1;
    const char *text = text_value(values[0]);
    hash_add(&h, (const unsigned char *)text, strlen(text));
    *answer = (int64_t)(intptr_t)hash_end(&h, alloc);
    return 0;
}

/* the SHA-256 of the file "photo.jpg" */
__declspec(dllexport) int alk_sec_hash_file(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    const char *file = text_value(values[0]);
    FILE *f = open_file(file, L"rb");
    if (!f) return fail(problem, alloc, "The file \"%s\" couldn't be opened.", file);
    Hashing h;
    if (hash_start(&h, (int)values[1], problem, alloc)) {
        fclose(f);
        return 1;
    }
    unsigned char *buffer = (unsigned char *)malloc(1 << 20);
    size_t n;
    while (buffer && (n = fread(buffer, 1, 1 << 20, f)) > 0) hash_add(&h, buffer, n);
    int bad = !buffer || ferror(f);
    free(buffer);
    fclose(f);
    char *made = hash_end(&h, alloc);
    if (bad) return fail(problem, alloc, "The file \"%s\" couldn't be read to the end.", file);
    *answer = (int64_t)(intptr_t)made;
    return 0;
}

/* --- storing passwords ---------------------------------------------------------------------------------------- */

/* protect p for storing: "$argon2id$v=19$m=65536,t=2,p=1$<salt>$<hash>", safe to keep in a file or a database */
__declspec(dllexport) int alk_sec_protect(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    const char *password = text_value(values[0]);
    if (!*password) return fail(problem, alloc, "The password is empty, so there is nothing to protect.");
    char stored[crypto_pwhash_STRBYTES];
    if (crypto_pwhash_str(stored, password, strlen(password), crypto_pwhash_OPSLIMIT_INTERACTIVE,
                          crypto_pwhash_MEMLIMIT_INTERACTIVE) != 0)
        return fail(problem, alloc, "There wasn't enough memory to protect the password (Argon2id needs 64 MB).");
    *answer = (int64_t)(intptr_t)text_of(stored, strlen(stored), alloc);
    return 0;
}

/* the password p matches stored */
__declspec(dllexport) int alk_sec_password_matches(const int64_t *values, int64_t *answer, char **problem,
                                                   Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    const char *password = text_value(values[0]), *stored = text_value(values[1]);
    if (strncmp(stored, "$argon2id$", 10) != 0 && strncmp(stored, "$argon2i$", 9) != 0)
        return fail(problem, alloc, "That isn't a password protected for storing (one starts with \"$argon2id$\"): "
                                    "make one with 'protect ... for storing'.");
    *answer = crypto_pwhash_str_verify(stored, password, strlen(password)) == 0;
    return 0;
}

/* --- random secrets ------------------------------------------------------------------------------------------ */

/* a random key of 32 bytes: in hexadecimal (64 letters and digits) */
__declspec(dllexport) int alk_sec_random_key(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    if (ready(problem, alloc)) return 1;
    int64_t n = values[0];
    if (n < 1 || n > 1024) return fail(problem, alloc, "A random key is 1 to 1024 bytes long, not %lld.", (long long)n);
    /* (on the stack and wiped after: the key goes back as ordinary text anyway, so guarded memory would only add
       two page allocations to every key) */
    unsigned char bytes[1024];
    randombytes_buf(bytes, (size_t)n);
    char *made = (char *)alloc(n * 2 + 1);
    sodium_bin2hex(made, (size_t)n * 2 + 1, bytes, (size_t)n);
    sodium_memzero(bytes, (size_t)n);
    *answer = (int64_t)(intptr_t)made;
    return 0;
}

/* a random password of 20 letters: capital and small letters and digits, each equally likely */
__declspec(dllexport) int alk_sec_random_password(const int64_t *values, int64_t *answer, char **problem,
                                                  Alloc alloc) {
    static const char letters[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    if (ready(problem, alloc)) return 1;
    int64_t n = values[0];
    if (n < 8 || n > 1024)
        return fail(problem, alloc, "A random password is 8 to 1024 letters long, not %lld (fewer than 8 are too "
                                    "easy to guess).", (long long)n);
    char *made = (char *)alloc(n + 1);
    for (int64_t i = 0; i < n; i++) made[i] = letters[randombytes_uniform(sizeof letters - 1)];
    made[n] = 0;
    *answer = (int64_t)(intptr_t)made;
    return 0;
}
