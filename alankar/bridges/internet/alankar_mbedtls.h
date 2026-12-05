/* Alankar's settings for Mbed TLS, on top of its own defaults (include/mbedtls/mbedtls_config.h), for programs built
   for Linux. Used both when Mbed TLS itself is built ('alankar install internet') and when https.c is, so the two
   always agree.

   Threads: a program may make requests from several threads at once (a website's steps, live connections), so Mbed
   TLS's shared state (its random numbers, PSA's keys) is guarded with pthread locks. */

#define MBEDTLS_THREADING_C
#define MBEDTLS_THREADING_PTHREAD
