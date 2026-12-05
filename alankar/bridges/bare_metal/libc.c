/* Alankar OS's own small C library: the few C functions the runtime's helpers use (copying memory, measuring and
   comparing text, making text from numbers and numbers from text). There is no C library on bare metal, so these
   are Alankar's own.

   Decimals become text exactly: the decimal's exact value is worked out as a big whole number (its bits times a
   power of 2 or of 5), and its digits are rounded the way printf rounds them, so a program shows the same text on
   bare metal as on Windows.

   This file is plain portable C with no firmware in it, so the tests also build it for Windows and check it
   against Python and Windows' own C library (tests/test_bare_metal.py). */

#ifdef ALANKAR_TESTING  /* (built for the tests on Windows or Linux: the functions get their own names) */
#define NAME(name) alk_test_##name
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else  /* (on Linux, a .so) */
#define EXPORT __attribute__((visibility("default")))
#endif
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef signed long long i64;
typedef u64 usize;
typedef __builtin_va_list va_list;
#define va_start(list, last) __builtin_va_start(list, last)
#define va_end(list) __builtin_va_end(list)
#define va_arg(list, kind) __builtin_va_arg(list, kind)
#define NULL ((void *)0)
#else
#include "kernel.h"
#define NAME(name) name
#define EXPORT
#endif

/* --- memory ------------------------------------------------------------------------------------------------ */

/* (written with the processor's own string instructions, so the compiler can't turn them back into calls to
   themselves) */
EXPORT void *NAME(memcpy)(void *to, const void *from, usize size) {
    void *start = to;
    __asm__ volatile("rep movsb" : "+D"(to), "+S"(from), "+c"(size) : : "memory");
    return start;
}

EXPORT void *NAME(memmove)(void *to, const void *from, usize size) {
    u8 *t = to;
    const u8 *f = from;
    if (t <= f || t >= f + size) return NAME(memcpy)(to, from, size);
    t += size - 1;
    f += size - 1;
    __asm__ volatile("std\n\trep movsb\n\tcld" : "+D"(t), "+S"(f), "+c"(size) : : "memory");
    return to;
}

EXPORT void *NAME(memset)(void *to, int value, usize size) {
    void *start = to;
    __asm__ volatile("rep stosb" : "+D"(to), "+c"(size) : "a"(value) : "memory");
    return start;
}

EXPORT int NAME(memcmp)(const void *a, const void *b, usize size) {
    const u8 *x = a, *y = b;
    for (usize i = 0; i < size; i++)
        if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
}

/* --- text ------------------------------------------------------------------------------------------------- */

EXPORT usize NAME(strlen)(const char *text) {
    usize length = 0;
    while (text[length]) length++;
    return length;
}

EXPORT int NAME(strcmp)(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return (u8)*a < (u8)*b ? -1 : (u8)*a > (u8)*b ? 1 : 0;
}

EXPORT int NAME(strncmp)(const char *a, const char *b, usize most) {
    for (; most; most--, a++, b++) {
        if (*a != *b) return (u8)*a < (u8)*b ? -1 : 1;
        if (!*a) return 0;
    }
    return 0;
}

EXPORT char *NAME(strchr)(const char *text, int letter) {
    for (;; text++) {
        if (*text == (char)letter) return (char *)text;
        if (!*text) return NULL;
    }
}

EXPORT char *NAME(strrchr)(const char *text, int letter) {
    const char *found = NULL;
    for (;; text++) {
        if (*text == (char)letter) found = text;
        if (!*text) return (char *)found;
    }
}

EXPORT char *NAME(strstr)(const char *text, const char *part) {
    usize length = NAME(strlen)(part);
    if (!length) return (char *)text;
    for (; *text; text++)
        if (*text == *part && NAME(strncmp)(text, part, length) == 0) return (char *)text;
    return NULL;
}

EXPORT usize NAME(strspn)(const char *text, const char *letters) {
    usize n = 0;
    while (text[n] && NAME(strchr)(letters, text[n])) n++;
    return n;
}

EXPORT usize NAME(strcspn)(const char *text, const char *letters) {
    usize n = 0;
    while (text[n] && !NAME(strchr)(letters, text[n])) n++;
    return n;
}

EXPORT int NAME(isspace)(int c) { return c == ' ' || (c >= '\t' && c <= '\r'); }
EXPORT int NAME(isdigit)(int c) { return c >= '0' && c <= '9'; }
EXPORT int NAME(isalpha)(int c) { return (c | 32) >= 'a' && (c | 32) <= 'z'; }
EXPORT int NAME(toupper)(int c) { return c >= 'a' && c <= 'z' ? c - 32 : c; }
EXPORT int NAME(tolower)(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }

/* --- the exact digits of a decimal ------------------------------------------------------------------------- */

#define LIMBS 90  /* 2880 bits: enough for the biggest (2^1024) and the smallest (5^1074 times 2^53) */

typedef struct { u32 limb[LIMBS]; int used; } big;

static void big_times(big *n, u32 by) {
    u64 carry = 0;
    for (int i = 0; i < n->used; i++) {
        u64 made = (u64)n->limb[i] * by + carry;
        n->limb[i] = (u32)made;
        carry = made >> 32;
    }
    if (carry) n->limb[n->used++] = (u32)carry;
}

static u32 big_divide(big *n, u32 by) {  /* n /= by; gives back what is left over */
    u64 left = 0;
    for (int i = n->used - 1; i >= 0; i--) {
        u64 part = (left << 32) | n->limb[i];
        n->limb[i] = (u32)(part / by);
        left = part % by;
    }
    while (n->used && !n->limb[n->used - 1]) n->used--;
    return (u32)left;
}

/* Every significant digit of x (more than 0, finite), exactly: x = 0.digits times 10^point. Gives back how many
   digits (at most 800), with no zeros at the end. */
static int exact_digits(double x, char *digits, int *point) {
    union { double d; u64 bits; } u = {x};
    int exponent = (int)((u.bits >> 52) & 0x7FF);
    u64 mantissa = u.bits & ((1ULL << 52) - 1);
    if (exponent) mantissa |= 1ULL << 52;
    else exponent = 1;
    exponent -= 1075;  /* x = mantissa * 2^exponent */
    big n = {{(u32)mantissa, (u32)(mantissa >> 32)}, mantissa >> 32 ? 2 : 1};
    int fives = 0;
    if (exponent >= 0) {
        for (int e = exponent; e > 0; e -= 31) big_times(&n, 1u << (e > 31 ? 31 : e));
    } else {
        fives = -exponent;  /* mantissa / 2^k = mantissa * 5^k / 10^k */
        for (int k = fives; k > 0; k -= 13) {
            u32 power = 1;
            for (int i = 0; i < (k > 13 ? 13 : k); i++) power *= 5;
            big_times(&n, power);
        }
    }
    char reversed[820];
    int count = 0;
    while (n.used) {
        u32 nine = big_divide(&n, 1000000000u);
        for (int i = 0; i < 9; i++) { reversed[count++] = (char)('0' + nine % 10); nine /= 10; }
    }
    while (count > 1 && reversed[count - 1] == '0') count--;  /* (zeros at the front of the last group) */
    int length = 0;
    for (int i = count - 1; i >= 0; i--) digits[length++] = reversed[i];
    *point = length - fives;
    while (length > 1 && digits[length - 1] == '0') length--;
    return length;
}

/* Keep `keep` digits of the exact digits, rounding the rest away the way printf does (a tie to an even digit).
   Gives back how many digits are left; point may grow by one (9.99 to 10.0). */
static int round_digits(char *digits, int count, int keep, int *point) {
    if (keep >= count) return count;
    if (keep < 0) return 0;
    int up;
    if (digits[keep] > '5') up = 1;
    else if (digits[keep] < '5') up = 0;
    else {
        int more = 0;
        for (int i = keep + 1; i < count; i++) if (digits[i] != '0') { more = 1; break; }
        up = more || (keep > 0 && (digits[keep - 1] - '0') % 2 == 1);
    }
    if (!up) {
        while (keep > 0 && digits[keep - 1] == '0') keep--;
        return keep;
    }
    int i = keep - 1;
    while (i >= 0 && digits[i] == '9') i--;
    if (i < 0) {  /* every digit was 9: 999 becomes 1000 */
        digits[0] = '1';
        *point += 1;
        return 1;
    }
    digits[i]++;
    return i + 1;
}

/* --- making text: vsnprintf ------------------------------------------------------------------------------- */

typedef struct { char *into; usize room, made; } output;

static void put(output *out, char c) {
    if (out->made + 1 < out->room) out->into[out->made] = c;
    out->made++;
}

static void put_padded(output *out, const char *text, usize length, int width, int left, char pad) {
    if (left) pad = ' ';
    if (pad == '0' && length && (text[0] == '-' || text[0] == '+' || text[0] == ' ')) {
        put(out, text[0]);  /* (a sign goes before the zeros) */
        text++;
        length--;
        width--;
    }
    if (!left) for (int i = (int)length; i < width; i++) put(out, pad);
    for (usize i = 0; i < length; i++) put(out, text[i]);
    if (left) for (int i = (int)length; i < width; i++) put(out, ' ');
}

/* A decimal, with %f, %e or %g. */
static int format_decimal(char *made, double x, char how, int precision, int sign_plus, int sign_space, int alternative) {
    int length = 0;
    union { double d; u64 bits; } u = {x};
    int negative = (int)(u.bits >> 63);
    if (negative) made[length++] = '-';
    else if (sign_plus) made[length++] = '+';
    else if (sign_space) made[length++] = ' ';
    if (((u.bits >> 52) & 0x7FF) == 0x7FF) {
        const char *word = (u.bits & ((1ULL << 52) - 1)) ? "nan" : "inf";
        for (int i = 0; i < 3; i++) made[length++] = word[i];
        return length;
    }
    if (precision < 0) precision = 6;
    if (negative) x = -x;
    char digits[820];
    int point = 1, count = 0;
    if (x != 0) count = exact_digits(x, digits, &point);
    int exponential = how == 'e';
    if (how == 'g') {
        if (precision == 0) precision = 1;
        count = round_digits(digits, count, precision, &point);  /* (rounding again below changes nothing) */
        int e = count ? point - 1 : 0;
        if (e < precision && e >= -4) { how = 'f'; precision = precision - 1 - e; }
        else { how = 'e'; exponential = 1; precision = precision - 1; }
    }
    if (how == 'f') {
        count = round_digits(digits, count, point + precision, &point);
        if (!count) point = 1;
        if (point <= 0) made[length++] = '0';
        else for (int i = 0; i < point; i++) made[length++] = i < count ? digits[i] : '0';
        char fraction[820];
        int written = 0;
        for (int i = 0; i < precision; i++) {
            int at = point + i;
            fraction[written++] = (at >= 0 && at < count) ? digits[at] : '0';
        }
        if (how == 'f' && alternative < 0)  /* %g: no zeros at the end (unless #) */
            while (written && fraction[written - 1] == '0') written--;
        if (written || alternative > 0) made[length++] = '.';
        for (int i = 0; i < written; i++) made[length++] = fraction[i];
        return length;
    }
    (void)exponential;
    count = round_digits(digits, count, precision + 1, &point);
    int e = count ? point - 1 : 0;
    made[length++] = count ? digits[0] : '0';
    char fraction[820];
    int written = 0;
    for (int i = 1; i <= precision; i++) fraction[written++] = i < count ? digits[i] : '0';
    if (alternative < 0) while (written && fraction[written - 1] == '0') written--;
    if (written || alternative > 0) made[length++] = '.';
    for (int i = 0; i < written; i++) made[length++] = fraction[i];
    made[length++] = 'e';
    made[length++] = e < 0 ? '-' : '+';
    if (e < 0) e = -e;
    char exponent_digits[4];
    int n = 0;
    do { exponent_digits[n++] = (char)('0' + e % 10); e /= 10; } while (e);
    if (n < 2) exponent_digits[n++] = '0';
    while (n) made[length++] = exponent_digits[--n];
    return length;
}

EXPORT int NAME(vsnprintf)(char *into, usize room, const char *form, va_list values) {
    output out = {into, room, 0};
    for (; *form; form++) {
        if (*form != '%') { put(&out, *form); continue; }
        form++;
        int left = 0, plus = 0, space = 0, alternative = 0;
        char pad = ' ';
        for (;; form++) {
            if (*form == '-') left = 1;
            else if (*form == '+') plus = 1;
            else if (*form == ' ') space = 1;
            else if (*form == '#') alternative = 1;
            else if (*form == '0') pad = '0';
            else break;
        }
        int width = 0, precision = -1;
        if (*form == '*') { width = va_arg(values, int); form++; if (width < 0) { left = 1; width = -width; } }
        else while (*form >= '0' && *form <= '9') width = width * 10 + (*form++ - '0');
        if (*form == '.') {
            form++;
            precision = 0;
            if (*form == '*') { precision = va_arg(values, int); form++; }
            else while (*form >= '0' && *form <= '9') precision = precision * 10 + (*form++ - '0');
        }
        int size = 0;  /* 0 int, 1 long (32 bits here, as on Windows), 2 long long, 3 size_t */
        for (;; form++) {
            if (*form == 'l') size++;
            else if (*form == 'h') continue;
            else if (*form == 'z' || *form == 'j' || *form == 't' || *form == 'I') { size = 2; if (form[1] == '6' && form[2] == '4') form += 2; }
            else break;
        }
        char made[900];
        int length = 0;
        switch (*form) {
        case 'd': case 'i': case 'u': case 'x': case 'X': case 'p': {
            int is_signed = *form == 'd' || *form == 'i';
            u64 n;
            if (*form == 'p') { n = (u64)va_arg(values, void *); size = 2; }
            else if (size >= 2) n = va_arg(values, u64);
            else n = is_signed ? (u64)(i64)va_arg(values, int) : (u64)va_arg(values, unsigned int);
            int negative = is_signed && (i64)n < 0;
            if (negative) n = (u64)0 - n;
            int base = (*form == 'x' || *form == 'X' || *form == 'p') ? 16 : 10;
            const char *letters = *form == 'X' ? "0123456789ABCDEF" : "0123456789abcdef";
            char reversed[24];
            int count = 0;
            do { reversed[count++] = letters[n % (u64)base]; n /= (u64)base; } while (n);
            if (negative) made[length++] = '-';
            else if (is_signed && plus) made[length++] = '+';
            else if (is_signed && space) made[length++] = ' ';
            for (int i = count; i < precision; i++) made[length++] = '0';
            while (count) made[length++] = reversed[--count];
            if (precision >= 0) pad = ' ';
            put_padded(&out, made, (usize)length, width, left, pad);
            break;
        }
        case 'c':
            made[0] = (char)va_arg(values, int);
            put_padded(&out, made, 1, width, left, ' ');
            break;
        case 's': {
            const char *text = va_arg(values, const char *);
            if (!text) text = "(null)";
            usize n = 0;
            while (text[n] && (precision < 0 || n < (usize)precision)) n++;
            put_padded(&out, text, n, width, left, ' ');
            break;
        }
        case 'f': case 'F': case 'e': case 'E': case 'g': case 'G': {
            char how = (char)(*form | 32);
            length = format_decimal(made, va_arg(values, double), how, precision, plus, space,
                                    how == 'g' ? (alternative ? 1 : -1) : alternative);
            if (*form == 'E' || *form == 'G' || *form == 'F')
                for (int i = 0; i < length; i++) if (made[i] >= 'a' && made[i] <= 'z') made[i] = (char)(made[i] - 32);
            put_padded(&out, made, (usize)length, width, left, pad);
            break;
        }
        case '%':
            put(&out, '%');
            break;
        default:  /* (a form Alankar never writes: shown as it is) */
            put(&out, '%');
            if (*form) put(&out, *form);
            else form--;
        }
    }
    if (room) out.into[out.made < room ? out.made : room - 1] = 0;
    return (int)out.made;
}

EXPORT int NAME(snprintf)(char *into, usize room, const char *form, ...) {
    va_list values;
    va_start(values, form);
    int made = NAME(vsnprintf)(into, room, form, values);
    va_end(values);
    return made;
}

EXPORT int NAME(sprintf)(char *into, const char *form, ...) {
    va_list values;
    va_start(values, form);
    int made = NAME(vsnprintf)(into, (usize)1 << 30, form, values);
    va_end(values);
    return made;
}

/* --- numbers from text ------------------------------------------------------------------------------------ */

EXPORT i64 NAME(strtoll)(const char *text, char **end, int base) {
    const char *at = text;
    while (NAME(isspace)(*at)) at++;
    int negative = *at == '-';
    if (*at == '-' || *at == '+') at++;
    if (base == 0) base = 10;
    u64 n = 0;
    const char *digits_start = at;
    for (;; at++) {
        int d = *at >= '0' && *at <= '9' ? *at - '0' : (*at | 32) >= 'a' && (*at | 32) <= 'z' ? (*at | 32) - 'a' + 10 : 99;
        if (d >= base) break;
        n = n * (u64)base + (u64)d;
    }
    if (end) *end = (char *)(at == digits_start ? text : at);
    return negative ? -(i64)n : (i64)n;
}

EXPORT int NAME(atoi)(const char *text) { return (int)NAME(strtoll)(text, NULL, 10); }

static const double tens[] = {1e0, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10, 1e11, 1e12, 1e13, 1e14, 1e15,
                              1e16, 1e17, 1e18, 1e19, 1e20, 1e21, 1e22};

/* A decimal from text. Up to 15 significant digits and a power of ten up to 22 is exact (as nearly all typed
   numbers are); past that it is within a few parts in 10^16. */
EXPORT double NAME(strtod)(const char *text, char **end) {
    const char *at = text;
    while (NAME(isspace)(*at)) at++;
    int negative = *at == '-';
    if (*at == '-' || *at == '+') at++;
    if ((at[0] | 32) == 'i' && (at[1] | 32) == 'n' && (at[2] | 32) == 'f') {
        if (end) *end = (char *)(at + 3);
        union { u64 bits; double d; } inf = {0x7FF0000000000000ULL};
        return negative ? -inf.d : inf.d;
    }
    u64 mantissa = 0;
    int digits = 0, exponent = 0, any = 0;
    for (; *at >= '0' && *at <= '9'; at++, any = 1) {
        if (digits < 19) { mantissa = mantissa * 10 + (u64)(*at - '0'); if (mantissa) digits++; }
        else exponent++;
    }
    if (*at == '.') {
        at++;
        for (; *at >= '0' && *at <= '9'; at++, any = 1)
            if (digits < 19) { mantissa = mantissa * 10 + (u64)(*at - '0'); if (mantissa) digits++; exponent--; }
    }
    if (!any) { if (end) *end = (char *)text; return 0; }
    if ((*at | 32) == 'e') {
        const char *e = at + 1;
        int e_negative = *e == '-';
        if (*e == '-' || *e == '+') e++;
        if (*e >= '0' && *e <= '9') {
            int n = 0;
            for (; *e >= '0' && *e <= '9'; e++) if (n < 10000) n = n * 10 + (*e - '0');
            exponent += e_negative ? -n : n;
            at = e;
        }
    }
    if (end) *end = (char *)at;
    double value = (double)mantissa;
    if (exponent >= 0 && exponent <= 22) value *= tens[exponent];
    else if (exponent < 0 && exponent >= -22) value /= tens[-exponent];
    else if (mantissa) {
        int e = exponent;
        while (e > 22) { value *= 1e22; e -= 22; if (value > 1.7e308) break; }
        while (e < -22) { value /= 1e22; e += 22; if (value == 0) break; }
        if (e > 0) value *= tens[e]; else if (e < 0) value /= tens[-e];
    }
    return negative ? -value : value;
}
