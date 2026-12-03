/* The science and mathematics pillar's algebra: expressions made of symbols and exact numbers, kept simplified as
   they are made, and worked on exactly: expanded, factored, solved, differentiated and integrated.

       use the symbols x and y
       f is x squared plus 3 times x minus 4          an expression: x^2 + 3x - 4
       show f factored                               (x - 1)(x + 4)
       show the solutions of f is 0                  -4, 1
       show the derivative of f                      2x + 3
       show the integral of f from 0 to 1            -13/6

   An expression is never changed once made (so it can be shared freely); the program holds a pointer to it.
   Numbers in expressions are exact fractions of 64-bit whole numbers (an answer that won't fit stops the program,
   saying so), or decimals (a decimal anywhere makes what it touches a decimal: 0.5 times x is 0.5x).

   Kept simplified ("automatic simplification", as in J. S. Cohen, Computer Algebra and Symbolic Computation):
   sums and products are flat, their numbers worked out, like terms collected (2x + 3x is 5x; x times x is x^2),
   and their parts in one order; powers of powers multiplied; nothing times 0, plus 0 or times 1. Expanding
   (multiplying out brackets) is only done when asked: 'f expanded'.
*/

#include <float.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "algebra.h"

/* --- stopping -------------------------------------------------------------------------------------------------- */

static StopFunction program_stop;

void alks_begin(StopFunction stop) { program_stop = stop; }

void alks_stop(const char *form, ...) {
    char message[2048];
    va_list args;
    va_start(args, form);
    vsnprintf(message, sizeof message, form, args);
    va_end(args);
    if (program_stop) program_stop(message);  /* (it doesn't come back) */
    fprintf(stderr, "%s\n", message);
    exit(1);
}

void *alks_memory(size_t size) {
    void *made = calloc(1, size);
    if (!made) alks_stop("There was no memory left for algebra.");
    return made;
}

/* --- exact fractions ------------------------------------------------------------------------------------------- */

static int64_t gcd64(int64_t a, int64_t b) {
    if (a < 0) a = -a;
    if (b < 0) b = -b;
    while (b) {
        int64_t t = a % b;
        a = b;
        b = t;
    }
    return a;
}

static void too_big(void) {
    alks_stop("An exact number in this algebra got too big (more than 18 digits above or below the line of a "
              "fraction). Use decimals for it instead, for example 0.5 rather than 1 divided by 2.");
}

static int64_t mul64(int64_t a, int64_t b) {
    if (a == 0 || b == 0) return 0;
    if (a == INT64_MIN || b == INT64_MIN) too_big();
    int64_t x = a < 0 ? -a : a, y = b < 0 ? -b : b;
    if (x > INT64_MAX / y) too_big();
    return a * b;
}

static int64_t add64(int64_t a, int64_t b) {
    if ((b > 0 && a > INT64_MAX - b) || (b < 0 && a < INT64_MIN + 1 - b)) too_big();
    return a + b;
}

Fraction fraction(int64_t top, int64_t bottom) {
    if (bottom == 0) alks_stop("I can't divide by zero in this algebra.");
    if (top == INT64_MIN || bottom == INT64_MIN) too_big();
    if (bottom < 0) {
        top = -top;
        bottom = -bottom;
    }
    int64_t g = gcd64(top, bottom);
    if (g > 1) {
        top /= g;
        bottom /= g;
    }
    return (Fraction){ top, bottom };
}

Fraction f_add(Fraction a, Fraction b) {
    int64_t g = gcd64(a.bottom, b.bottom);
    int64_t lcm = mul64(a.bottom / g, b.bottom);
    return fraction(add64(mul64(a.top, lcm / a.bottom), mul64(b.top, lcm / b.bottom)), lcm);
}

Fraction f_mul(Fraction a, Fraction b) {
    int64_t g1 = gcd64(a.top, b.bottom), g2 = gcd64(b.top, a.bottom);
    if (g1 == 0) g1 = 1;
    if (g2 == 0) g2 = 1;
    return fraction(mul64(a.top / g1, b.top / g2), mul64(a.bottom / g2, b.bottom / g1));
}

Fraction f_neg(Fraction a) { return (Fraction){ -a.top, a.bottom }; }

Fraction f_inv(Fraction a) { return fraction(a.bottom, a.top); }

int f_cmp(Fraction a, Fraction b) {
    /* (compared as long doubles, exactly enough for 63-bit parts that differ) */
    long double x = (long double)a.top * b.bottom, y = (long double)b.top * a.bottom;
    if (x == y) {
        Fraction d = f_add(a, f_neg(b));
        return (d.top > 0) - (d.top < 0);
    }
    return x < y ? -1 : 1;
}

static int f_is(Fraction a, int64_t n) { return a.bottom == 1 && a.top == n; }

static Fraction f_pow(Fraction a, int64_t n) {
    Fraction made = { 1, 1 };
    if (n < 0) {
        a = f_inv(a);
        n = -n;
    }
    while (n--) made = f_mul(made, a);
    return made;
}

/* --- making expressions -------------------------------------------------------------------------------------- */

static Expr *made(ExprKind kind, int count) {
    Expr *e = alks_memory(sizeof *e + (size_t)count * sizeof(Expr *));
    e->kind = kind;
    e->count = count;
    return e;
}

Expr *number(Fraction value) {
    Expr *e = made(E_NUMBER, 0);
    e->value = value;
    return e;
}

Expr *whole(int64_t n) { return number((Fraction){ n, 1 }); }

Expr *decimal(double d) {
    if (!isfinite(d)) alks_stop("A decimal in this algebra can't be infinite or not a number.");
    Expr *e = made(E_DECIMAL, 0);
    e->decimal = d;
    return e;
}

Expr *alks_symbol(const char *name) {
    Expr *e = made(E_SYMBOL, 0);
    e->name = _strdup(name);
    return e;
}

Expr *alks_whole(int64_t n) { return whole(n); }

/* A decimal written in the program (0.25) is exact when it has few digits: 1/4, not 0.25 as a binary decimal. */
Expr *alks_decimal(double d) {
    for (int64_t scale = 1; scale <= 1000000000000LL; scale *= 10) {
        double top = d * (double)scale;
        if (fabs(top) < 9e15 && top == floor(top) && (double)(int64_t)top / (double)scale == d)
            return number(fraction((int64_t)top, scale));
    }
    return decimal(d);
}

int is_number(const Expr *e) { return e->kind == E_NUMBER; }
int is_numeric(const Expr *e) { return e->kind == E_NUMBER || e->kind == E_DECIMAL; }
static int is_value(const Expr *e, int64_t n) { return e->kind == E_NUMBER && f_is(e->value, n); }

/* --- order: the one order the parts of sums and products are kept in ---------------------------------------------- */

static int kind_rank(ExprKind k) {
    switch (k) {
    case E_NUMBER: case E_DECIMAL: return 0;
    case E_SYMBOL: return 2;
    case E_POWER: return 2;     /* (x^2 sits with x) */
    case E_PRODUCT: return 2;
    case E_SUM: return 3;
    case E_FUNCTION: return 4;
    }
    return 5;
}

/* The base and exponent an expression is a power of (x is x^1). */
static const Expr *base_of(const Expr *e) { return e->kind == E_POWER ? e->part[0] : e; }

int compare(const Expr *a, const Expr *b) {
    if (a == b) return 0;
    if (is_numeric(a) && is_numeric(b)) {
        double x = a->kind == E_NUMBER ? (double)a->value.top / a->value.bottom : a->decimal;
        double y = b->kind == E_NUMBER ? (double)b->value.top / b->value.bottom : b->decimal;
        if (x != y) return x < y ? -1 : 1;
        if (a->kind != b->kind) return a->kind == E_NUMBER ? -1 : 1;
        return a->kind == E_NUMBER ? f_cmp(a->value, b->value) : 0;
    }
    int ra = kind_rank(a->kind), rb = kind_rank(b->kind);
    if (ra != rb) return ra < rb ? -1 : 1;
    if (a->kind == E_POWER || b->kind == E_POWER) {  /* by base, then exponent */
        int by = compare(base_of(a), base_of(b));
        if (by) return by;
        Expr one = { E_NUMBER };
        one.value = (Fraction){ 1, 1 };
        const Expr *ea = a->kind == E_POWER ? a->part[1] : &one, *eb = b->kind == E_POWER ? b->part[1] : &one;
        return compare(ea, eb);
    }
    if (a->kind != b->kind) return a->kind < b->kind ? -1 : 1;
    switch (a->kind) {
    case E_SYMBOL: return strcmp(a->name, b->name);
    case E_FUNCTION:
        if (a->function != b->function) return a->function < b->function ? -1 : 1;
        return compare(a->part[0], b->part[0]);
    default:
        for (int i = 0; i < a->count && i < b->count; i++) {
            int by = compare(a->part[a->count - 1 - i], b->part[b->count - 1 - i]);
            if (by) return by;
        }
        return (a->count > b->count) - (a->count < b->count);
    }
}

int same(const Expr *a, const Expr *b) { return compare(a, b) == 0 && a->kind == b->kind; }

static int by_order(const void *a, const void *b) { return compare(*(Expr *const *)a, *(Expr *const *)b); }

/* --- sums -------------------------------------------------------------------------------------------------------- */

/* A term as its number and the rest: 3x^2 is 3 and x^2; x is 1 and x; 5 is 5 and nothing. */
static Expr *split_term(Expr *t, Expr **number_part) {
    if (is_numeric(t)) {
        *number_part = t;
        return NULL;
    }
    if (t->kind == E_PRODUCT && is_numeric(t->part[0])) {
        *number_part = t->part[0];
        if (t->count == 2) return t->part[1];
        Expr *rest = made(E_PRODUCT, t->count - 1);
        memcpy(rest->part, t->part + 1, (size_t)(t->count - 1) * sizeof(Expr *));
        return rest;
    }
    *number_part = whole(1);
    return t;
}

static Expr *numeric_add(Expr *a, Expr *b) {
    if (a->kind == E_NUMBER && b->kind == E_NUMBER) return number(f_add(a->value, b->value));
    return decimal(to_decimal(a) + to_decimal(b));
}

static Expr *numeric_mul(Expr *a, Expr *b) {
    if (a->kind == E_NUMBER && b->kind == E_NUMBER) return number(f_mul(a->value, b->value));
    return decimal(to_decimal(a) * to_decimal(b));
}

double to_decimal(const Expr *e) {
    return e->kind == E_NUMBER ? (double)e->value.top / (double)e->value.bottom : e->decimal;
}

Expr *sum_of(Expr **terms, int count) {
    /* flatten */
    int room = 0;
    for (int i = 0; i < count; i++) room += terms[i]->kind == E_SUM ? terms[i]->count : 1;
    Expr **all = alks_memory((size_t)(room + 1) * sizeof *all);
    int n = 0;
    for (int i = 0; i < count; i++) {
        if (terms[i]->kind == E_SUM)
            for (int j = 0; j < terms[i]->count; j++) all[n++] = terms[i]->part[j];
        else all[n++] = terms[i];
    }
    /* collect like terms: the same rest, numbers added */
    Expr **rests = alks_memory((size_t)(n + 1) * sizeof *rests), **numbers = alks_memory((size_t)(n + 1) * sizeof *numbers);
    int kinds = 0;
    Expr *constant = whole(0);
    for (int i = 0; i < n; i++) {
        Expr *k;
        Expr *rest = split_term(all[i], &k);
        if (!rest) {
            constant = numeric_add(constant, k);
            continue;
        }
        int found = -1;
        for (int j = 0; j < kinds; j++)
            if (same(rests[j], rest)) found = j;
        if (found < 0) {
            rests[kinds] = rest;
            numbers[kinds++] = k;
        } else numbers[found] = numeric_add(numbers[found], k);
    }
    Expr **kept = alks_memory((size_t)(kinds + 2) * sizeof *kept);
    int m = 0;
    if (!(constant->kind == E_NUMBER && f_is(constant->value, 0))) kept[m++] = constant;
    for (int j = 0; j < kinds; j++) {
        if (numbers[j]->kind == E_NUMBER && f_is(numbers[j]->value, 0)) continue;
        Expr *pair[2] = { numbers[j], rests[j] };
        kept[m++] = product_of(pair, 2);
    }
    free(all);
    free(rests);
    free(numbers);
    if (m == 0) return whole(0);
    if (m == 1) return kept[0];
    qsort(kept, (size_t)m, sizeof *kept, by_order);
    Expr *e = made(E_SUM, m);
    memcpy(e->part, kept, (size_t)m * sizeof *kept);
    free(kept);
    return e;
}

Expr *add(Expr *a, Expr *b) {
    Expr *pair[2] = { a, b };
    return sum_of(pair, 2);
}

Expr *negate(Expr *a) { return multiply(whole(-1), a); }

Expr *subtract(Expr *a, Expr *b) { return add(a, negate(b)); }

/* --- products ---------------------------------------------------------------------------------------------------- */

static Expr *exponent_of(Expr *e) { return e->kind == E_POWER ? e->part[1] : whole(1); }

Expr *product_of(Expr **factors, int count) {
    int room = 0;
    for (int i = 0; i < count; i++) room += factors[i]->kind == E_PRODUCT ? factors[i]->count : 1;
    Expr **all = alks_memory((size_t)(room + 1) * sizeof *all);
    int n = 0;
    for (int i = 0; i < count; i++) {
        if (factors[i]->kind == E_PRODUCT)
            for (int j = 0; j < factors[i]->count; j++) all[n++] = factors[i]->part[j];
        else all[n++] = factors[i];
    }
    /* collect like bases: their exponents added */
    Expr **bases = alks_memory((size_t)(n + 1) * sizeof *bases), **powers = alks_memory((size_t)(n + 1) * sizeof *powers);
    int kinds = 0;
    Expr *coefficient = whole(1);
    for (int i = 0; i < n; i++) {
        Expr *f = all[i];
        if (is_numeric(f)) {
            coefficient = numeric_mul(coefficient, f);
            continue;
        }
        Expr *base = (Expr *)base_of(f), *power = exponent_of(f);
        if (is_numeric(base)) {  /* (a number to a power that isn't worked out, as sqrt(2): kept as it is) */
            base = f;
            power = whole(1);
        }
        int found = -1;
        for (int j = 0; j < kinds; j++)
            if (same(bases[j], base)) found = j;
        if (found < 0) {
            bases[kinds] = base;
            powers[kinds++] = power;
        } else powers[found] = add(powers[found], power);
    }
    if (coefficient->kind == E_NUMBER && f_is(coefficient->value, 0)) {
        free(all); free(bases); free(powers);
        return whole(0);
    }
    room = kinds + 2;
    Expr **kept = alks_memory((size_t)room * sizeof *kept);
    int m = 0;
    for (int j = 0; j < kinds; j++) {
        Expr *f = bases[j]->kind == E_POWER && same(powers[j], whole(1)) ? bases[j] : power(bases[j], powers[j]);
        int pieces = f->kind == E_PRODUCT ? f->count : 1;
        if (m + pieces + 1 > room) {
            room = (m + pieces + 1) * 2;
            kept = realloc(kept, (size_t)room * sizeof *kept);
            if (!kept) alks_stop("There was no memory left for algebra.");
        }
        if (is_numeric(f)) coefficient = numeric_mul(coefficient, f);
        else if (f->kind == E_PRODUCT) {  /* (a power that came apart: (2x)^2 is 4x^2) */
            for (int k = 0; k < f->count; k++) {
                if (is_numeric(f->part[k])) coefficient = numeric_mul(coefficient, f->part[k]);
                else kept[m++] = f->part[k];
            }
        } else kept[m++] = f;
    }
    free(all); free(bases); free(powers);
    if (coefficient->kind == E_NUMBER && f_is(coefficient->value, 0)) return whole(0);
    if (m == 0) return coefficient;
    qsort(kept, (size_t)m, sizeof *kept, by_order);
    int with_number = !(coefficient->kind == E_NUMBER && f_is(coefficient->value, 1));
    if (m == 1 && !with_number) {
        Expr *only = kept[0];
        free(kept);
        return only;
    }
    Expr *e = made(E_PRODUCT, m + with_number);
    if (with_number) e->part[0] = coefficient;
    memcpy(e->part + with_number, kept, (size_t)m * sizeof *kept);
    free(kept);
    return e;
}

Expr *multiply(Expr *a, Expr *b) {
    Expr *pair[2] = { a, b };
    return product_of(pair, 2);
}

Expr *divide(Expr *a, Expr *b) {
    if (is_value(b, 0)) alks_stop("I can't divide by zero in this algebra.");
    return multiply(a, power(b, whole(-1)));
}

/* --- powers -------------------------------------------------------------------------------------------------------- */

/* The whole number n is a perfect power: n = root^k (root found, or 0). */
static int64_t whole_root(int64_t n, int64_t k) {
    if (n < 0) return 0;
    int64_t guess = (int64_t)llround(pow((double)n, 1.0 / (double)k));
    for (int64_t r = guess > 1 ? guess - 1 : 0; r <= guess + 1; r++) {
        int64_t p = 1;
        int overflow = 0;
        for (int64_t i = 0; i < k && !overflow; i++) {
            if (r != 0 && p > INT64_MAX / r) overflow = 1;
            else p *= r;
        }
        if (!overflow && p == n) return r;
    }
    return -1;
}

/* A fraction to a fraction's power, exactly where it can be: 4^(1/2) is 2, 8^(2/3) is 4, 12^(1/2) is 2 sqrt(3).
   NULL if it is left as it is. */
static Expr *exact_root(Fraction base, Fraction exponent) {
    if (base.top < 0) return NULL;
    if (exponent.bottom == 1) return number(f_pow(base, exponent.top));
    if (exponent.bottom > 64) return NULL;
    int64_t top_root = whole_root(base.top, exponent.bottom), bottom_root = whole_root(base.bottom, exponent.bottom);
    if (top_root >= 0 && bottom_root > 0)
        return number(f_pow(fraction(top_root, bottom_root), exponent.top));
    if (exponent.bottom == 2 && base.bottom == 1 && exponent.top == 1) {  /* sqrt(12) is 2 sqrt(3) */
        int64_t outside = 1, inside = base.top;
        for (int64_t f = 2; f * f <= inside && f < 3037000499LL; f++)
            while (inside % (f * f) == 0) {
                inside /= f * f;
                outside *= f;
            }
        if (outside > 1) {
            Expr *rest = made(E_POWER, 2);
            rest->part[0] = whole(inside);
            rest->part[1] = number(fraction(1, 2));
            Expr *pair[2] = { whole(outside), rest };
            Expr *e = made(E_PRODUCT, 2);
            memcpy(e->part, pair, sizeof pair);
            return e;
        }
    }
    return NULL;
}

Expr *power(Expr *base, Expr *exponent) {
    if (is_value(exponent, 0)) return whole(1);
    if (is_value(exponent, 1)) return base;
    if (is_value(base, 1)) return whole(1);
    if (is_value(base, 0)) {
        if (is_numeric(exponent) && to_decimal(exponent) < 0) alks_stop("I can't divide by zero in this algebra.");
        if (is_numeric(exponent)) return whole(0);
    }
    if (base->kind == E_NUMBER && exponent->kind == E_NUMBER) {
        Fraction b = base->value, x = exponent->value;
        if (x.bottom == 1 && (x.top > 4096 || x.top < -4096)) too_big();
        if (b.top < 0 && x.bottom != 1) {
            if (x.bottom % 2 == 1) {  /* (-8)^(1/3) is -2 */
                Expr *r = exact_root(f_neg(b), x);
                if (r) return x.top % 2 ? negate(r) : r;
            }
            alks_stop("This algebra keeps to real numbers, so it can't take an even root of a negative number.");
        }
        Expr *r = exact_root(b, x);
        if (r) return r;
        if (x.top < 0) {  /* 2^(-1/2) is sqrt(2)/2 */
            Expr *up = power(base, number(f_neg(x)));
            if (up->kind == E_POWER) {  /* (left as 1/sqrt(2)) */
                Expr *e = made(E_POWER, 2);
                e->part[0] = base;
                e->part[1] = exponent;
                return e;
            }
            return divide(whole(1), up);
        }
        if (x.top > x.bottom) {  /* 2^(3/2) is 2 sqrt(2) */
            int64_t whole_part = x.top / x.bottom;
            Expr *left = number(f_pow(b, whole_part));
            return multiply(left, power(base, number(fraction(x.top % x.bottom, x.bottom))));
        }
    }
    if (is_numeric(base) && is_numeric(exponent)) {
        double b = to_decimal(base), x = to_decimal(exponent);
        if (b < 0 && x != floor(x))
            alks_stop("This algebra keeps to real numbers, so it can't take a root of a negative number.");
        return decimal(pow(b, x));
    }
    if (base->kind == E_POWER && exponent->kind == E_NUMBER && exponent->value.bottom == 1)
        return power(base->part[0], multiply(base->part[1], exponent));  /* (x^2)^3 is x^6 */
    if (base->kind == E_POWER && is_numeric(base->part[1]) && is_numeric(exponent) && base->part[0]->kind == E_SYMBOL
        && to_decimal(base->part[1]) > 0 && fmod(to_decimal(base->part[1]), 2) != 0)
        return power(base->part[0], multiply(base->part[1], exponent));  /* (x^3)^(1/3) is x (taken as real) */
    if (base->kind == E_PRODUCT && exponent->kind == E_NUMBER && exponent->value.bottom == 1) {
        Expr **parts = alks_memory((size_t)base->count * sizeof *parts);  /* (2x)^2 is 4x^2 */
        for (int i = 0; i < base->count; i++) parts[i] = power(base->part[i], exponent);
        Expr *e = product_of(parts, base->count);
        free(parts);
        return e;
    }
    if (base->kind == E_FUNCTION && base->function == F_EXP)  /* exp(x)^2 is exp(2x) */
        return function(F_EXP, multiply(base->part[0], exponent));
    Expr *e = made(E_POWER, 2);
    e->part[0] = base;
    e->part[1] = exponent;
    return e;
}

/* --- functions ------------------------------------------------------------------------------------------------- */

static const char *FUNCTION_NAMES[] = { "sin", "cos", "tan", "exp", "ln" };

Expr *function(FunctionKind which, Expr *x) {
    if (is_numeric(x) && x->kind == E_DECIMAL) {
        double v = x->decimal;
        switch (which) {
        case F_SIN: return decimal(sin(v));
        case F_COS: return decimal(cos(v));
        case F_TAN: return decimal(tan(v));
        case F_EXP: return decimal(exp(v));
        case F_LN:
            if (v <= 0) alks_stop("The natural logarithm is only for numbers more than 0, but here it was given %g.", v);
            return decimal(log(v));
        }
    }
    if (is_value(x, 0)) {
        if (which == F_SIN || which == F_TAN) return whole(0);
        if (which == F_COS || which == F_EXP) return whole(1);
        if (which == F_LN) alks_stop("The natural logarithm of 0 has no value.");
    }
    if (which == F_LN && is_value(x, 1)) return whole(0);
    if (which == F_LN && x->kind == E_NUMBER && f_cmp(x->value, (Fraction){ 0, 1 }) <= 0)
        alks_stop("The natural logarithm is only for numbers more than 0.");
    if (which == F_LN && x->kind == E_FUNCTION && x->function == F_EXP) return x->part[0];
    if (which == F_EXP && x->kind == E_FUNCTION && x->function == F_LN) return x->part[0];
    if ((which == F_SIN || which == F_TAN) && x->kind == E_PRODUCT && is_numeric(x->part[0]) && to_decimal(x->part[0]) < 0)
        return negate(function(which, negate(x)));  /* sin(-x) is -sin(x) */
    if (which == F_COS && x->kind == E_PRODUCT && is_numeric(x->part[0]) && to_decimal(x->part[0]) < 0)
        return function(which, negate(x));
    Expr *e = made(E_FUNCTION, 1);
    e->function = which;
    e->part[0] = x;
    return e;
}

/* --- what an expression holds ------------------------------------------------------------------------------- */

int has_symbol(const Expr *e, const Expr *symbol) {
    if (e->kind == E_SYMBOL) return symbol ? strcmp(e->name, symbol->name) == 0 : 1;
    for (int i = 0; i < e->count; i++)
        if (has_symbol(e->part[i], symbol)) return 1;
    return 0;
}

/* Every symbol in it, each once, in name order. */
int symbols_in(const Expr *e, Expr **found, int count, int room) {
    if (e->kind == E_SYMBOL) {
        for (int i = 0; i < count; i++)
            if (strcmp(found[i]->name, e->name) == 0) return count;
        if (count < room) {
            int at = count;
            while (at > 0 && strcmp(found[at - 1]->name, e->name) > 0) {
                found[at] = found[at - 1];
                at--;
            }
            found[at] = (Expr *)e;
            count++;
        }
        return count;
    }
    for (int i = 0; i < e->count; i++) count = symbols_in(e->part[i], found, count, room);
    return count;
}

/* The one symbol an expression is in, for 'the derivative of f' without 'with respect to'. */
Expr *only_symbol(const Expr *e, const char *doing) {
    Expr *found[2];
    int count = symbols_in(e, found, 0, 2);
    if (count == 1) return found[0];
    if (count == 0) alks_stop("'%s' needs an expression with a symbol in it, such as x squared.", doing);
    alks_stop("'%s' needs to know which symbol: this expression has %s and %s (and maybe more). Add 'with respect "
              "to %s' (or 'for %s').", doing, found[0]->name, found[1]->name, found[0]->name, found[0]->name);
    return NULL;
}

/* --- rebuilding (after a change to the parts) -------------------------------------------------------------- */

Expr *rebuild(Expr *e, Expr **parts) {
    switch (e->kind) {
    case E_SUM: return sum_of(parts, e->count);
    case E_PRODUCT: return product_of(parts, e->count);
    case E_POWER: return power(parts[0], parts[1]);
    case E_FUNCTION: return function(e->function, parts[0]);
    default: return e;
    }
}

Expr *substitute(Expr *e, const Expr *symbol, Expr *value) {
    if (e->kind == E_SYMBOL) return strcmp(e->name, symbol->name) == 0 ? value : e;
    if (e->count == 0) return e;
    Expr **parts = alks_memory((size_t)e->count * sizeof *parts);
    int changed = 0;
    for (int i = 0; i < e->count; i++) {
        parts[i] = substitute(e->part[i], symbol, value);
        changed |= parts[i] != e->part[i];
    }
    Expr *made_now = changed ? rebuild(e, parts) : e;
    free(parts);
    return made_now;
}

/* --- expanding ------------------------------------------------------------------------------------------------- */

static Expr *multiply_out(Expr *a, Expr *b) {
    if (a->kind != E_SUM && b->kind != E_SUM) return multiply(a, b);
    int na = a->kind == E_SUM ? a->count : 1, nb = b->kind == E_SUM ? b->count : 1;
    Expr **terms = alks_memory((size_t)na * nb * sizeof *terms);
    for (int i = 0; i < na; i++)
        for (int j = 0; j < nb; j++)
            terms[i * nb + j] = multiply(a->kind == E_SUM ? a->part[i] : a, b->kind == E_SUM ? b->part[j] : b);
    Expr *e = sum_of(terms, na * nb);
    free(terms);
    return e;
}

Expr *expand(Expr *e) {
    switch (e->kind) {
    case E_SUM: {
        Expr **parts = alks_memory((size_t)e->count * sizeof *parts);
        for (int i = 0; i < e->count; i++) parts[i] = expand(e->part[i]);
        Expr *made_now = sum_of(parts, e->count);
        free(parts);
        return made_now;
    }
    case E_PRODUCT: {
        Expr *made_now = whole(1);
        for (int i = 0; i < e->count; i++) made_now = multiply_out(made_now, expand(e->part[i]));
        return made_now;
    }
    case E_POWER: {
        Expr *base = expand(e->part[0]), *x = e->part[1];
        if (base->kind == E_SUM && x->kind == E_NUMBER && x->value.bottom == 1 && x->value.top > 0) {
            if (x->value.top > 200) alks_stop("Expanding a power of more than 200 is too much work.");
            Expr *made_now = whole(1);
            for (int64_t i = 0; i < x->value.top; i++) made_now = multiply_out(made_now, base);
            return made_now;
        }
        return power(base, x);
    }
    case E_FUNCTION: return function(e->function, expand(e->part[0]));
    default: return e;
    }
}

/* --- numbers ------------------------------------------------------------------------------------------------------ */

double evaluate(const Expr *e) {
    switch (e->kind) {
    case E_NUMBER: case E_DECIMAL: return to_decimal(e);
    case E_SYMBOL:
        alks_stop("'%s' is still a symbol here, so this can't be worked out as a number. Give it a value first, for "
                  "example 'the value of f where %s is 2'.", e->name, e->name);
        return 0;
    case E_SUM: {
        double total = 0;
        for (int i = 0; i < e->count; i++) total += evaluate(e->part[i]);
        return total;
    }
    case E_PRODUCT: {
        double total = 1;
        for (int i = 0; i < e->count; i++) total *= evaluate(e->part[i]);
        return total;
    }
    case E_POWER: return pow(evaluate(e->part[0]), evaluate(e->part[1]));
    case E_FUNCTION: {
        double x = evaluate(e->part[0]);
        switch (e->function) {
        case F_SIN: return sin(x);
        case F_COS: return cos(x);
        case F_TAN: return tan(x);
        case F_EXP: return exp(x);
        case F_LN: return log(x);
        }
    }
    }
    return NAN;
}

/* The value of e where `symbol` is x (a number): for working out integrals and solutions as decimals. */
double evaluate_at(const Expr *e, const Expr *symbol, double x) {
    switch (e->kind) {
    case E_NUMBER: case E_DECIMAL: return to_decimal(e);
    case E_SYMBOL:
        if (strcmp(e->name, symbol->name) == 0) return x;
        alks_stop("'%s' is still a symbol here, so this can't be worked out as a number.", e->name);
        return 0;
    case E_SUM: {
        double total = 0;
        for (int i = 0; i < e->count; i++) total += evaluate_at(e->part[i], symbol, x);
        return total;
    }
    case E_PRODUCT: {
        double total = 1;
        for (int i = 0; i < e->count; i++) total *= evaluate_at(e->part[i], symbol, x);
        return total;
    }
    case E_POWER: return pow(evaluate_at(e->part[0], symbol, x), evaluate_at(e->part[1], symbol, x));
    case E_FUNCTION: {
        double v = evaluate_at(e->part[0], symbol, x);
        switch (e->function) {
        case F_SIN: return sin(v);
        case F_COS: return cos(v);
        case F_TAN: return tan(v);
        case F_EXP: return exp(v);
        case F_LN: return log(v);
        }
    }
    }
    return NAN;
}

/* --- writing ---------------------------------------------------------------------------------------------------- */

typedef struct { char *text; size_t length, room; } Writing;

static void put(Writing *w, const char *text) {
    size_t n = strlen(text);
    if (w->length + n + 1 > w->room) {
        w->room = (w->length + n + 1) * 2 + 64;
        w->text = realloc(w->text, w->room);
        if (!w->text) alks_stop("There was no memory left for algebra.");
    }
    memcpy(w->text + w->length, text, n + 1);
    w->length += n;
}

static void write_expr(Writing *w, const Expr *e, int inside);

static void write_fraction(Writing *w, Fraction f) {
    char made_text[64];
    if (f.bottom == 1) snprintf(made_text, sizeof made_text, "%lld", (long long)f.top);
    else snprintf(made_text, sizeof made_text, "%lld/%lld", (long long)f.top, (long long)f.bottom);
    put(w, made_text);
}

static void write_decimal(Writing *w, double d) {
    char made_text[64];
    snprintf(made_text, sizeof made_text, "%.15g", d);
    put(w, made_text);
}

/* Are all the symbols in this product one letter (so they can be written side by side: 3xy)? */
static int short_names(const Expr *e) {
    if (e->kind == E_SYMBOL) return strlen(e->name) == 1;
    if (e->kind == E_FUNCTION) return 1;
    for (int i = 0; i < e->count; i++)
        if (!short_names(e->part[i])) return 0;
    return 1;
}

/* inside: 0 at the top or in a sum; 1 as a factor of a product; 2 as a base or exponent of a power */
static void write_power(Writing *w, const Expr *base, const Expr *x) {
    if (x->kind == E_NUMBER && f_is(x->value, 1)) {
        write_expr(w, base, 1);
        return;
    }
    if (x->kind == E_NUMBER && x->value.top == 1 && x->value.bottom == 2) {
        put(w, "sqrt(");
        write_expr(w, base, 0);
        put(w, ")");
        return;
    }
    int bracket = base->kind == E_SUM || base->kind == E_PRODUCT || base->kind == E_POWER
                  || (base->kind == E_NUMBER && (base->value.top < 0 || base->value.bottom != 1))
                  || (base->kind == E_DECIMAL && base->decimal < 0);
    if (bracket) put(w, "(");
    write_expr(w, base, bracket ? 0 : 2);
    if (bracket) put(w, ")");
    put(w, "^");
    int simple = (x->kind == E_NUMBER && x->value.bottom == 1 && x->value.top >= 0) || x->kind == E_SYMBOL;
    if (!simple) put(w, "(");
    write_expr(w, x, 0);
    if (!simple) put(w, ")");
}

/* A product written as its number (if any) times what goes above the line, over what goes below. */
static void write_product(Writing *w, const Expr *e, int inside) {
    Fraction k = { 1, 1 };
    double kd = 1;
    int decimal_k = 0, first = 0;
    if (e->kind == E_PRODUCT && is_numeric(e->part[0])) {
        if (e->part[0]->kind == E_NUMBER) k = e->part[0]->value;
        else {
            decimal_k = 1;
            kd = e->part[0]->decimal;
        }
        first = 1;
    }
    const Expr *parts[256];
    int count = 0;
    if (e->kind == E_PRODUCT)
        for (int i = first; i < e->count && count < 256; i++) parts[count++] = e->part[i];
    else parts[count++] = e;
    /* above and below the line: x^-2 goes below as x^2 */
    const Expr *above[256], *below_base[256], *below_power[256];
    int na = 0, nb = 0;
    for (int i = 0; i < count; i++) {
        const Expr *p = parts[i];
        if (p->kind == E_POWER && is_numeric(p->part[1]) && to_decimal(p->part[1]) < 0) {
            below_base[nb] = p->part[0];
            below_power[nb++] = p->part[1];
        } else above[na++] = p;
    }
    int negative = decimal_k ? kd < 0 : k.top < 0;
    if (negative) {
        put(w, "-");
        if (decimal_k) kd = -kd;
        else k.top = -k.top;
    }
    int side_by_side = short_names(e);
    int wrote = 0;
    if (decimal_k) {
        if (kd != 1 || na == 0) {
            write_decimal(w, kd);
            wrote = 1;
        }
    } else if (k.top != 1 || na == 0) {
        char made_text[32];
        snprintf(made_text, sizeof made_text, "%lld", (long long)k.top);
        put(w, made_text);
        wrote = 1;
    }
    for (int i = 0; i < na; i++) {
        if (wrote) {  /* 3x, 2x(x + 1), 2x sin(x), 2 sqrt(3), 3*x_speed */
            const Expr *p = above[i];
            int named = p->kind == E_FUNCTION || (p->kind == E_POWER && p->part[1]->kind == E_NUMBER
                                                  && p->part[1]->value.top == 1 && p->part[1]->value.bottom == 2);
            if (!side_by_side || p->kind == E_NUMBER) put(w, "*");
            else if (named) put(w, " ");
        }
        if (above[i]->kind == E_SUM) {
            put(w, "(");
            write_expr(w, above[i], 0);
            put(w, ")");
        } else if (above[i]->kind == E_POWER) write_power(w, above[i]->part[0], above[i]->part[1]);
        else write_expr(w, above[i], 1);
        wrote = 1;
    }
    int64_t bottom = decimal_k ? 1 : k.bottom;
    if (nb == 0 && bottom == 1) return;
    put(w, "/");
    int several = (nb + (bottom != 1)) > 1;
    if (several) put(w, "(");
    int put_any = 0;
    if (bottom != 1) {
        char made_text[32];
        snprintf(made_text, sizeof made_text, "%lld", (long long)bottom);
        put(w, made_text);
        put_any = 1;
    }
    for (int i = 0; i < nb; i++) {
        if (put_any && !side_by_side) put(w, "*");
        Expr positive = { E_NUMBER };
        if (below_power[i]->kind == E_NUMBER) positive.value = f_neg(below_power[i]->value);
        else {
            positive.kind = E_DECIMAL;
            positive.decimal = -below_power[i]->decimal;
        }
        if (below_base[i]->kind == E_SUM && is_value(&positive, 1)) {
            put(w, "(");
            write_expr(w, below_base[i], 0);
            put(w, ")");
        } else write_power(w, below_base[i], &positive);
        put_any = 1;
    }
    if (several) put(w, ")");
    (void)inside;
}

/* The order a sum is written in: the highest powers first (x^2 + 3x - 4), numbers last. */
static double degree_of(const Expr *e) {
    switch (e->kind) {
    case E_NUMBER: case E_DECIMAL: return -1;
    case E_SYMBOL: return 1;
    case E_POWER: return is_numeric(e->part[1]) ? to_decimal(e->part[1]) * (degree_of(e->part[0]) > 0 ? degree_of(e->part[0]) : 1) : 1;
    case E_PRODUCT: {
        double total = 0;
        for (int i = 0; i < e->count; i++)
            if (!is_numeric(e->part[i])) total += degree_of(e->part[i]);
        return total;
    }
    case E_FUNCTION: return 0.5;
    case E_SUM: return 1;
    }
    return 0;
}

static int by_degree(const void *a, const void *b) {
    const Expr *x = *(const Expr *const *)a, *y = *(const Expr *const *)b;
    double dx = degree_of(x), dy = degree_of(y);
    if (dx != dy) return dx > dy ? -1 : 1;
    return compare(x, y);
}

static int written_negative(const Expr *e) {
    if (e->kind == E_NUMBER) return e->value.top < 0;
    if (e->kind == E_DECIMAL) return e->decimal < 0;
    if (e->kind == E_PRODUCT && is_numeric(e->part[0])) return written_negative(e->part[0]);
    return 0;
}

static void write_expr(Writing *w, const Expr *e, int inside) {
    switch (e->kind) {
    case E_NUMBER:
        write_fraction(w, e->value);
        return;
    case E_DECIMAL:
        write_decimal(w, e->decimal);
        return;
    case E_SYMBOL:
        put(w, e->name);
        return;
    case E_SUM: {
        const Expr **terms = alks_memory((size_t)e->count * sizeof *terms);
        memcpy(terms, e->part, (size_t)e->count * sizeof *terms);
        qsort(terms, (size_t)e->count, sizeof *terms, by_degree);
        for (int i = 0; i < e->count; i++) {
            const Expr *t = terms[i];
            if (i > 0) {
                if (written_negative(t)) {
                    put(w, " - ");
                    Expr *positive = negate((Expr *)t);
                    write_expr(w, positive, 0);
                    continue;
                }
                put(w, " + ");
            }
            write_expr(w, t, 0);
        }
        free(terms);
        return;
    }
    case E_PRODUCT:
        write_product(w, e, inside);
        return;
    case E_POWER:
        if (is_numeric(e->part[1]) && to_decimal(e->part[1]) < 0) write_product(w, e, inside);
        else write_power(w, e->part[0], e->part[1]);
        return;
    case E_FUNCTION:
        put(w, FUNCTION_NAMES[e->function]);
        put(w, "(");
        write_expr(w, e->part[0], 0);
        put(w, ")");
        return;
    }
}

char *alks_text(Expr *e) {
    Writing w = { 0 };
    put(&w, "");
    write_expr(&w, e, 0);
    return w.text;
}
