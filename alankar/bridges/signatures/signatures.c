/* Alankar's own signature check: libsodium's Ed25519 verification and BLAKE2b, built with libsodium (from the same
   pinned source as the security pillar) into one small library that Alankar's Python calls through ctypes. Only
   these functions are exported; no cryptography is written here, only passed through. */

#include <stddef.h>
#include <sodium.h>

#if defined(_WIN32)
#define ALANKAR_EXPORT __declspec(dllexport)
#else
#define ALANKAR_EXPORT __attribute__((visibility("default")))
#endif

ALANKAR_EXPORT int alankar_sodium_init(void) {
    return sodium_init();   /* 0: started; 1: already started; -1: couldn't */
}

/* 0 when sig (64 bytes) is pk's (32 bytes) Ed25519 signature of the message; -1 otherwise. */
ALANKAR_EXPORT int alankar_ed25519_verify(const unsigned char *sig, const unsigned char *message,
                                          unsigned long long length, const unsigned char *pk) {
    return crypto_sign_ed25519_verify_detached(sig, message, length, pk);
}

/* BLAKE2b, in pieces (a file is read a part at a time): the state's size and alignment, then start, add, finish. */
ALANKAR_EXPORT size_t alankar_blake2b_state_bytes(void) {
    return crypto_generichash_blake2b_statebytes();
}

ALANKAR_EXPORT size_t alankar_blake2b_state_alignment(void) {
    return 64;   /* (crypto_generichash_blake2b_state is declared with 64-byte alignment) */
}

ALANKAR_EXPORT int alankar_blake2b_start(void *state, size_t out_length) {
    return crypto_generichash_blake2b_init((crypto_generichash_blake2b_state *) state, NULL, 0, out_length);
}

ALANKAR_EXPORT int alankar_blake2b_add(void *state, const unsigned char *data, unsigned long long length) {
    return crypto_generichash_blake2b_update((crypto_generichash_blake2b_state *) state, data, length);
}

ALANKAR_EXPORT int alankar_blake2b_finish(void *state, unsigned char *out, size_t out_length) {
    return crypto_generichash_blake2b_final((crypto_generichash_blake2b_state *) state, out, out_length);
}
