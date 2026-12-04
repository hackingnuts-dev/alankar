// The security speed test in C++: the same work as bench/security.alk, with the same library (libsodium), written
// as a C++ programmer would: std::string, std::vector, RAII for files. Each kind is timed on its own; it prints each
// kind's time for one, in milliseconds, then what the work gave that doesn't change from one run to the next (the
// file's SHA-256, the decrypted copy's, whether the signature checks out, whether the password matches), as the
// Alankar version does. Encrypted files have the same layout as Alankar's (Argon2id with the interactive limits,
// then XChaCha20-Poly1305 in 64 KB chunks, the header as additional data), so the two do the same work.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _CRT_SECURE_NO_WARNINGS
#define SODIUM_STATIC 1
#include <windows.h>
#include <sodium.h>

#include <chrono>
#include <cstdio>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#pragma comment(lib, "advapi32.lib")

static const size_t CHUNK = 65536;
static const char MAGIC[] = "ALKENC";

struct File {
    FILE *f;
    File(const char *name, const char *how) : f(std::fopen(name, how)) {
        if (!f) throw std::runtime_error(std::string("can't open ") + name);
    }
    ~File() { if (f) std::fclose(f); }
    size_t read(unsigned char *into, size_t n) { return std::fread(into, 1, n, f); }
    void write(const unsigned char *from, size_t n) {
        if (std::fwrite(from, 1, n, f) != n) throw std::runtime_error("write failed");
    }
    void close() { std::fclose(f); f = nullptr; }
};

static std::string hex(const unsigned char *bytes, size_t n) {
    std::string out(n * 2 + 1, '\0');
    sodium_bin2hex(&out[0], out.size(), bytes, n);
    out.resize(n * 2);
    return out;
}

static std::string base64(const char *label, const unsigned char *bytes, size_t n) {
    std::string out(sodium_base64_ENCODED_LEN(n, sodium_base64_VARIANT_ORIGINAL), '\0');
    sodium_bin2base64(&out[0], out.size(), bytes, n, sodium_base64_VARIANT_ORIGINAL);
    out.resize(std::strlen(out.c_str()));
    return label + out;
}

static std::vector<unsigned char> unbase64(const char *label, const std::string &text) {
    size_t skip = std::strlen(label);
    std::vector<unsigned char> out(text.size());
    size_t n = 0;
    if (text.compare(0, skip, label) != 0 ||
        sodium_base642bin(out.data(), out.size(), text.c_str() + skip, text.size() - skip, nullptr, &n, nullptr,
                          sodium_base64_VARIANT_ORIGINAL) != 0)
        return {};
    out.resize(n);
    return out;
}

static std::string sha256_file(const char *name) {
    File in(name, "rb");
    crypto_hash_sha256_state state;
    crypto_hash_sha256_init(&state);
    std::vector<unsigned char> buffer(1 << 20);
    size_t n;
    while ((n = in.read(buffer.data(), buffer.size())) > 0) crypto_hash_sha256_update(&state, buffer.data(), n);
    unsigned char digest[crypto_hash_sha256_BYTES];
    crypto_hash_sha256_final(&state, digest);
    return hex(digest, sizeof digest);
}

static void put_u64(unsigned char *at, uint64_t v) { for (int i = 0; i < 8; i++) at[i] = (unsigned char)(v >> (8 * i)); }
static uint64_t get_u64(const unsigned char *at) { uint64_t v = 0; for (int i = 7; i >= 0; i--) v = (v << 8) | at[i]; return v; }

static void encrypt_file(const char *from, const char *to, const std::string &password) {
    unsigned char prefix[6 + 2 + 16 + crypto_pwhash_SALTBYTES];
    std::memcpy(prefix, MAGIC, 6);
    prefix[6] = 1, prefix[7] = 1;
    uint64_t ops = crypto_pwhash_OPSLIMIT_INTERACTIVE, mem = crypto_pwhash_MEMLIMIT_INTERACTIVE;
    put_u64(prefix + 8, ops), put_u64(prefix + 16, mem);
    randombytes_buf(prefix + 24, crypto_pwhash_SALTBYTES);
    unsigned char key[crypto_secretstream_xchacha20poly1305_KEYBYTES];
    if (crypto_pwhash(key, sizeof key, password.data(), password.size(), prefix + 24, ops, (size_t)mem,
                      crypto_pwhash_ALG_ARGON2ID13) != 0)
        throw std::runtime_error("out of memory");
    crypto_secretstream_xchacha20poly1305_state state;
    unsigned char header[crypto_secretstream_xchacha20poly1305_HEADERBYTES];
    crypto_secretstream_xchacha20poly1305_init_push(&state, header, key);
    sodium_memzero(key, sizeof key);
    std::string part = std::string(to) + ".part";
    {
        File in(from, "rb"), out(part.c_str(), "wb");
        out.write(prefix, sizeof prefix);
        out.write(header, sizeof header);
        std::vector<unsigned char> plain(CHUNK), next(CHUNK), sealed(CHUNK + crypto_secretstream_xchacha20poly1305_ABYTES);
        size_t have = in.read(plain.data(), CHUNK);
        for (;;) {
            size_t more = have == CHUNK ? in.read(next.data(), CHUNK) : 0;
            unsigned char tag = more ? 0 : crypto_secretstream_xchacha20poly1305_TAG_FINAL;
            unsigned long long n;
            crypto_secretstream_xchacha20poly1305_push(&state, sealed.data(), &n, plain.data(), have, prefix,
                                                       sizeof prefix, tag);
            out.write(sealed.data(), (size_t)n);
            if (tag) break;
            plain.swap(next), have = more;
        }
    }
    MoveFileExA(part.c_str(), to, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
}

static void decrypt_file(const char *from, const char *to, const std::string &password) {
    std::string part = std::string(to) + ".part";
    {
        File in(from, "rb"), out(part.c_str(), "wb");
        unsigned char prefix[6 + 2 + 16 + crypto_pwhash_SALTBYTES];
        if (in.read(prefix, sizeof prefix) != sizeof prefix || std::memcmp(prefix, MAGIC, 6) != 0 || prefix[7] != 1)
            throw std::runtime_error("not encrypted with a password");
        unsigned char key[crypto_secretstream_xchacha20poly1305_KEYBYTES];
        if (crypto_pwhash(key, sizeof key, password.data(), password.size(), prefix + 24, get_u64(prefix + 8),
                          (size_t)get_u64(prefix + 16), crypto_pwhash_ALG_ARGON2ID13) != 0)
            throw std::runtime_error("out of memory");
        unsigned char header[crypto_secretstream_xchacha20poly1305_HEADERBYTES];
        crypto_secretstream_xchacha20poly1305_state state;
        if (in.read(header, sizeof header) != sizeof header ||
            crypto_secretstream_xchacha20poly1305_init_pull(&state, header, key) != 0)
            throw std::runtime_error("damaged");
        sodium_memzero(key, sizeof key);
        std::vector<unsigned char> sealed(CHUNK + crypto_secretstream_xchacha20poly1305_ABYTES), plain(CHUNK);
        for (;;) {
            size_t n = in.read(sealed.data(), sealed.size());
            unsigned long long got;
            unsigned char tag;
            if (crypto_secretstream_xchacha20poly1305_pull(&state, plain.data(), &got, &tag, sealed.data(), n, prefix,
                                                           sizeof prefix) != 0)
                throw std::runtime_error("wrong password or changed");
            out.write(plain.data(), (size_t)got);
            if (tag == crypto_secretstream_xchacha20poly1305_TAG_FINAL) break;
        }
    }
    MoveFileExA(part.c_str(), to, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
}

struct KeyPair {
    std::string public_key;
    unsigned char *secret;  // box secret (32), sign secret (64), in sodium_malloc'd memory
    KeyPair() : secret((unsigned char *)sodium_malloc(32 + crypto_sign_SECRETKEYBYTES)) {
        unsigned char pub[32 + crypto_sign_PUBLICKEYBYTES];
        crypto_box_keypair(pub, secret);
        crypto_sign_keypair(pub + 32, secret + 32);
        public_key = base64("alankar-public-key:", pub, sizeof pub);
    }
    ~KeyPair() { sodium_free(secret); }
    KeyPair(const KeyPair &) = delete;
};

static void feed_file(crypto_sign_state *state, const char *name) {
    File in(name, "rb");
    std::vector<unsigned char> buffer(CHUNK);
    size_t n;
    while ((n = in.read(buffer.data(), CHUNK)) > 0) crypto_sign_update(state, buffer.data(), n);
}

static std::string sign_file(const char *name, const KeyPair &keys) {
    crypto_sign_state state;
    crypto_sign_init(&state);
    feed_file(&state, name);
    unsigned char signature[crypto_sign_BYTES];
    crypto_sign_final_create(&state, signature, nullptr, keys.secret + 32);
    return base64("alankar-signature:", signature, sizeof signature);
}

static bool check_file(const std::string &signature_text, const char *name, const std::string &public_text) {
    std::vector<unsigned char> pub = unbase64("alankar-public-key:", public_text);
    std::vector<unsigned char> signature = unbase64("alankar-signature:", signature_text);
    if (pub.size() != 32 + crypto_sign_PUBLICKEYBYTES || signature.size() != crypto_sign_BYTES) return false;
    crypto_sign_state state;
    crypto_sign_init(&state);
    feed_file(&state, name);
    return crypto_sign_final_verify(&state, signature.data(), pub.data() + 32) == 0;
}

static std::string protect(const std::string &password) {
    char stored[crypto_pwhash_STRBYTES];
    if (crypto_pwhash_str(stored, password.data(), password.size(), crypto_pwhash_OPSLIMIT_INTERACTIVE,
                          crypto_pwhash_MEMLIMIT_INTERACTIVE) != 0)
        throw std::runtime_error("out of memory");
    return stored;
}

static std::string random_key(size_t n) {
    std::vector<unsigned char> bytes(n);
    randombytes_buf(bytes.data(), n);
    return hex(bytes.data(), n);
}

static std::string random_password(size_t n) {
    static const char letters[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    std::string out(n, ' ');
    for (auto &c : out) c = letters[randombytes_uniform(sizeof letters - 1)];
    return out;
}

template <class Work>
static double each_ms(int times, Work work) {
    auto started = std::chrono::steady_clock::now();
    for (int i = 0; i < times; i++) work();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count() / times;
}

int main() {
    if (sodium_init() < 0) return 1;
    try {
        std::string password = random_password(20);
        auto keys = std::make_unique<KeyPair>();
        std::string f = sha256_file("data.bin");
        std::string signature = sign_file("data.bin", *keys);
        std::string stored = protect(password);
        std::string k = random_key(32);
        bool good = check_file(signature, "data.bin", keys->public_key);

        std::printf("fingerprint %.6f\n", each_ms(20, [&] { f = sha256_file("data.bin"); }));
        std::printf("encrypt %.6f\n", each_ms(5, [&] { encrypt_file("data.bin", "data.locked", password); }));
        std::printf("decrypt %.6f\n", each_ms(5, [&] { decrypt_file("data.locked", "data.out", password); }));
        std::printf("sign %.6f\n", each_ms(10, [&] { signature = sign_file("data.bin", *keys); }));
        std::printf("check %.6f\n", each_ms(10, [&] { good = check_file(signature, "data.bin", keys->public_key); }));
        std::printf("protect %.6f\n", each_ms(5, [&] { stored = protect(password); }));
        std::printf("key_pair %.6f\n", each_ms(1000, [&] { keys = std::make_unique<KeyPair>(); }));
        std::printf("random_key %.6f\n", each_ms(10000, [&] { k = random_key(32); }));

        std::printf("%s\n%s\n%s\n%s\n", f.c_str(), sha256_file("data.out").c_str(), good ? "yes" : "no",
                    crypto_pwhash_str_verify(stored.c_str(), password.data(), password.size()) == 0 ? "yes" : "no");
    } catch (const std::exception &problem) {
        std::fprintf(stderr, "%s\n", problem.what());
        return 1;
    }
    return 0;
}
