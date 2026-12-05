/* Alankar OS's maths functions: the ones C's maths library would give, which a program's 'the sine of ...',
   'the square root of ...' and 'x to the power of y' use.

   The processor has them itself: its x87 unit works out sines, logarithms and powers of two in 80 bits, 11 more
   than a decimal holds, so the answer, rounded to a decimal, is nearly always the closest one there is. The
   firmware starts the x87 unit in that 80-bit precision (UEFI specification 2.3.4.2: control word 0x037F).

   Like libc.c it is plain C with no firmware in it, so the tests build it for Windows too and check it against
   Python's own maths (tests/test_bare_metal.py). */

#ifdef ALANKAR_TESTING
#define NAME(name) alk_test_##name
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else  /* (on Linux, a .so) */
#define EXPORT __attribute__((visibility("default")))
#endif
typedef unsigned long long u64;
typedef signed long long i64;
/* Windows starts the x87 unit in 53 bits: the tests put it in 80, as the firmware does */
EXPORT void alk_test_x87_extended(void) { unsigned short word = 0x037F; __asm__ volatile("fldcw %0" : : "m"(word)); }
#else
#include "kernel.h"
#define NAME(name) name
#define EXPORT
#endif

static u64 bits_of(double x) { union { double d; u64 b; } u = {x}; return u.b; }
static double from_bits(u64 b) { union { u64 b; double d; } u = {b}; return u.d; }

EXPORT double NAME(fabs)(double x) { return from_bits(bits_of(x) & ~(1ULL << 63)); }

EXPORT double NAME(sqrt)(double x) {
    double r;
    __asm__("sqrtsd %1, %0" : "=x"(r) : "x"(x));
    return r;
}

/* the whole part, toward zero (minus 2.5 is minus 2; minus 0.5 is minus 0) */
EXPORT double NAME(trunc)(double x) {
    if (NAME(fabs)(x) >= 4503599627370496.0 || x != x) return x;  /* (2^52 and past: already whole) */
    double whole = (double)(i64)x;
    return from_bits(bits_of(whole) | (bits_of(x) & (1ULL << 63)));
}

EXPORT double NAME(floor)(double x) { double t = NAME(trunc)(x); return t > x ? t - 1 : t; }
EXPORT double NAME(ceil)(double x) { double t = NAME(trunc)(x); return t < x ? t + 1 : t; }

/* to the nearest whole number, halves away from zero (2.5 is 3, minus 2.5 is minus 3) */
EXPORT double NAME(round)(double x) {
    double t = NAME(trunc)(x);
    double left = x - t;  /* (exact) */
    if (left >= 0.5) return t + 1;
    if (left <= -0.5) return t - 1;
    return t;
}

EXPORT i64 NAME(llabs)(i64 n) { return n < 0 ? -n : n; }
EXPORT double NAME(fmin)(double a, double b) { return a != a ? b : b != b ? a : a < b ? a : b; }
EXPORT double NAME(fmax)(double a, double b) { return a != a ? b : b != b ? a : a > b ? a : b; }

/* what is left over after taking y away from x as often as it goes, exactly (the x87's partial remainder) */
EXPORT double NAME(fmod)(double x, double y) {
    double r;
    __asm__("fldl %2\n\t"
            "fldl %1\n"
            "1:\n\t"
            "fprem\n\t"
            "fnstsw %%ax\n\t"
            "testb $4, %%ah\n\t"
            "jnz 1b\n\t"
            "fstp %%st(1)\n\t"
            "fstpl %0"
            : "=m"(r) : "m"(x), "m"(y) : "ax", "cc");
    return r;
}

/* Angles past about a million radians lose their place in a turn, so they are brought back within one turn
   first (with the x87's own 66-bit pi). */
#define BRING_BACK                       \
    "fldpi\n\t"                          \
    "fadd %%st(0), %%st(0)\n\t"          \
    "fxch\n"                             \
    "1:\n\t"                             \
    "fprem1\n\t"                         \
    "fnstsw %%ax\n\t"                    \
    "testb $4, %%ah\n\t"                 \
    "jnz 1b\n\t"                         \
    "fstp %%st(1)\n\t"

EXPORT double NAME(sin)(double x) {
    double r;
    if (NAME(fabs)(x) < 1e6) __asm__("fldl %1\n\tfsin\n\tfstpl %0" : "=m"(r) : "m"(x));
    else __asm__("fldl %1\n\t" BRING_BACK "fsin\n\tfstpl %0" : "=m"(r) : "m"(x) : "ax", "cc");
    return r;
}

EXPORT double NAME(cos)(double x) {
    double r;
    if (NAME(fabs)(x) < 1e6) __asm__("fldl %1\n\tfcos\n\tfstpl %0" : "=m"(r) : "m"(x));
    else __asm__("fldl %1\n\t" BRING_BACK "fcos\n\tfstpl %0" : "=m"(r) : "m"(x) : "ax", "cc");
    return r;
}

EXPORT double NAME(tan)(double x) {
    double r;
    if (NAME(fabs)(x) < 1e6) __asm__("fldl %1\n\tfptan\n\tfstp %%st(0)\n\tfstpl %0" : "=m"(r) : "m"(x));
    else __asm__("fldl %1\n\t" BRING_BACK "fptan\n\tfstp %%st(0)\n\tfstpl %0" : "=m"(r) : "m"(x) : "ax", "cc");
    return r;
}

/* the angle whose tangent is y / x, in the right quarter of the circle for their signs */
EXPORT double NAME(atan2)(double y, double x) {
    double r;
    __asm__("fldl %1\n\tfldl %2\n\tfpatan\n\tfstpl %0" : "=m"(r) : "m"(y), "m"(x));
    return r;
}

EXPORT double NAME(atan)(double x) { return NAME(atan2)(x, 1.0); }

/* asin x = atan2(x, sqrt(1 - x^2)) and acos x = atan2(sqrt(1 - x^2), x), with 1 - x^2 worked out in 80 bits as
   (1 - x)(1 + x) */
EXPORT double NAME(asin)(double x) {
    if (x > 1 || x < -1) return from_bits(0x7FF8000000000000ULL);
    double r;
    __asm__("fldl %1\n\t"
            "fld1\n\tfldl %1\n\tfsubrp\n\t"
            "fld1\n\tfldl %1\n\tfaddp\n\t"
            "fmulp\n\tfsqrt\n\t"
            "fpatan\n\tfstpl %0" : "=m"(r) : "m"(x));
    return r;
}

EXPORT double NAME(acos)(double x) {
    if (x > 1 || x < -1) return from_bits(0x7FF8000000000000ULL);
    double r;
    __asm__("fld1\n\tfldl %1\n\tfsubrp\n\t"
            "fld1\n\tfldl %1\n\tfaddp\n\t"
            "fmulp\n\tfsqrt\n\t"
            "fldl %1\n\t"
            "fpatan\n\tfstpl %0" : "=m"(r) : "m"(x));
    return r;
}

/* 2^t, for t in 80 bits on the top of the x87's stack: 2^(whole part) times 2^(the rest) */
#define TWO_TO_THE                       \
    "fld %%st(0)\n\t"                    \
    "frndint\n\t"                        \
    "fsubr %%st(0), %%st(1)\n\t"         \
    "fxch\n\t"                           \
    "f2xm1\n\t"                          \
    "fld1\n\t"                           \
    "faddp\n\t"                          \
    "fscale\n\t"                         \
    "fstp %%st(1)\n\t"

static const double infinity_ = 1.0 / 0.0;

EXPORT double NAME(exp)(double x) {
    if (x != x) return x;
    if (x > 709.8) return infinity_;
    if (x < -745.2) return 0;
    double r;
    __asm__("fldl %1\n\tfldl2e\n\tfmulp\n\t" TWO_TO_THE "fstpl %0" : "=m"(r) : "m"(x));
    return r;
}

/* the logarithms: log2 of x, times ln 2, log10 2 or 1 */
static double logarithm(double x, int which) {
    if (x != x || x < 0) return from_bits(0x7FF8000000000000ULL);
    if (x == 0) return -infinity_;
    if (x == infinity_) return x;
    double r;
    if (which == 0) __asm__("fldln2\n\tfldl %1\n\tfyl2x\n\tfstpl %0" : "=m"(r) : "m"(x));
    else if (which == 1) __asm__("fldlg2\n\tfldl %1\n\tfyl2x\n\tfstpl %0" : "=m"(r) : "m"(x));
    else __asm__("fld1\n\tfldl %1\n\tfyl2x\n\tfstpl %0" : "=m"(r) : "m"(x));
    return r;
}

EXPORT double NAME(log)(double x) { return logarithm(x, 0); }
EXPORT double NAME(log10)(double x) { return logarithm(x, 1); }
EXPORT double NAME(log2)(double x) { return logarithm(x, 2); }

EXPORT double NAME(pow)(double x, double y) {
    if (y == 0) return 1;
    if (x == 1) return 1;
    if (x != x || y != y) return from_bits(0x7FF8000000000000ULL);
    int whole = y == NAME(trunc)(y) && NAME(fabs)(y) < 9007199254740992.0;
    int odd = whole && NAME(fmod)(y, 2.0) != 0;
    if (x == 0) return y > 0 ? (odd ? x : 0.0) : (odd ? 1.0 / x : infinity_);
    if (x < 0 && !whole) return from_bits(0x7FF8000000000000ULL);  /* (no real answer) */
    double size = NAME(fabs)(x);
    if (whole && NAME(fabs)(y) <= 64) {  /* multiplied out: exact while the answer fits */
        double answer = 1, base = size;
        u64 times = (u64)NAME(fabs)(y);
        while (times) { if (times & 1) answer *= base; base *= base; times >>= 1; }
        if (y < 0) answer = 1 / answer;
        return odd && x < 0 ? -answer : answer;
    }
    if (size == infinity_) return (y > 0) ? (odd && x < 0 ? -infinity_ : infinity_) : 0;
    double t;  /* y times log2 |x|, then 2 to that */
    __asm__("fldl %1\n\tfldl %2\n\tfyl2x\n\tfstpl %0" : "=m"(t) : "m"(y), "m"(size));
    double answer;
    if (t > 1024) answer = infinity_;
    else if (t < -1080) answer = 0;
    else __asm__("fldl %1\n\tfldl %2\n\tfyl2x\n\t" TWO_TO_THE "fstpl %0" : "=m"(answer) : "m"(y), "m"(size));
    return odd && x < 0 ? -answer : answer;
}

EXPORT double NAME(hypot)(double x, double y) {
    double r;
    __asm__("fldl %1\n\tfmul %%st(0), %%st(0)\n\tfldl %2\n\tfmul %%st(0), %%st(0)\n\tfaddp\n\tfsqrt\n\tfstpl %0"
            : "=m"(r) : "m"(x), "m"(y));
    return r;
}

EXPORT double NAME(cbrt)(double x) {
    if (x == 0 || x != x || NAME(fabs)(x) == infinity_) return x;
    double r = NAME(pow)(NAME(fabs)(x), 1.0 / 3.0);
    r = r - (r * r * r - NAME(fabs)(x)) / (3 * r * r);  /* (one step of Newton's method: 27 gives 3 exactly) */
    return x < 0 ? -r : r;
}

/* sinh near 0 by its series (x + x^3/3! + ... + x^19/19!), where e^x - e^-x would lose digits to cancelling */
static double small_sinh(double x) {
    double term = x, sum = x, square = x * x;
    for (int n = 3; n <= 19; n += 2) { term *= square / ((n - 1) * n); sum += term; }
    return sum;
}

EXPORT double NAME(sinh)(double x) {
    if (NAME(fabs)(x) < 1) return small_sinh(x);
    double e = NAME(exp)(x);
    return (e - 1 / e) / 2;
}
EXPORT double NAME(cosh)(double x) { double e = NAME(exp)(x); return (e + 1 / e) / 2; }
EXPORT double NAME(tanh)(double x) {
    if (x > 20) return 1;
    if (x < -20) return -1;
    if (NAME(fabs)(x) < 1) { double sh = small_sinh(x); return sh / NAME(sqrt)(1 + sh * sh); }
    double e = NAME(exp)(2 * x);
    return (e - 1) / (e + 1);
}
