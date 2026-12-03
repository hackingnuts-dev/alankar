/* The science and mathematics pillar's polynomials: factoring, and solving equations.

       f factored                                  (x - 1)(x + 4); 2xy(x + 2)
       the solutions of x squared is 2             -sqrt(2), sqrt(2)   (exact; real solutions only, smallest first)
       the solutions of x cubed minus x is 1       1.32471795724475    (no exact form found: a decimal)

   A polynomial in one symbol, with exact coefficients, is solved exactly where its solutions are fractions (found
   with the rational root theorem) or come from a quadratic (with square roots); what is left of a higher degree is
   solved as decimals (all its complex roots found at once by Durand-Kerner, the real ones kept and polished by
   Newton's method).
*/

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "algebra.h"

/* --- a polynomial in one symbol ------------------------------------------------------------------------------- */

typedef struct {
    int degree;
    int exact;            /* every coefficient a fraction (else some are decimals: see d) */
    Fraction c[65];       /* c[i]: the coefficient of s^i */
    double d[65];
} Polynomial;

#define MOST_DEGREE 64

/* e as a polynomial in s with numbers for coefficients; 0 if it isn't one. */
static int as_polynomial(Expr *e, const Expr *s, Polynomial *p) {
    memset(p, 0, sizeof *p);
    p->exact = 1;
    for (int i = 0; i <= MOST_DEGREE; i++) p->c[i] = (Fraction){ 0, 1 };
    Expr *expanded = expand(e);
    int count = expanded->kind == E_SUM ? expanded->count : 1;
    for (int i = 0; i < count; i++) {
        Expr *t = expanded->kind == E_SUM ? expanded->part[i] : expanded;
        Expr *k = whole(1), *rest = t;
        if (is_numeric(t)) {
            k = t;
            rest = NULL;
        } else if (t->kind == E_PRODUCT && is_numeric(t->part[0])) {
            k = t->part[0];
            if (t->count != 2) return 0;
            rest = t->part[1];
        }
        int n = 0;
        if (rest) {
            if (rest->kind == E_SYMBOL && strcmp(rest->name, s->name) == 0) n = 1;
            else if (rest->kind == E_POWER && rest->part[0]->kind == E_SYMBOL && strcmp(rest->part[0]->name, s->name) == 0
                     && rest->part[1]->kind == E_NUMBER && rest->part[1]->value.bottom == 1
                     && rest->part[1]->value.top > 0 && rest->part[1]->value.top <= MOST_DEGREE)
                n = (int)rest->part[1]->value.top;
            else return 0;
        }
        if (k->kind == E_DECIMAL) p->exact = 0;
        if (k->kind == E_NUMBER) p->c[n] = f_add(p->c[n], k->value);
        p->d[n] += to_decimal(k);
        if (n > p->degree) p->degree = n;
    }
    while (p->degree > 0 && (p->exact ? p->c[p->degree].top == 0 : p->d[p->degree] == 0)) p->degree--;
    return 1;
}

static Expr *polynomial_expr(const Polynomial *p, const Expr *s) {
    Expr *made = whole(0);
    for (int i = p->degree; i >= 0; i--) {
        Expr *k = p->exact ? number(p->c[i]) : decimal(p->d[i]);
        made = add(made, multiply(k, power((Expr *)s, whole(i))));
    }
    return made;
}

static Fraction p_value(const Polynomial *p, Fraction x) {
    Fraction total = { 0, 1 };
    for (int i = p->degree; i >= 0; i--) total = f_add(f_mul(total, x), p->c[i]);
    return total;
}

static long double p_rough(const Polynomial *p, long double x) {
    long double total = 0;
    for (int i = p->degree; i >= 0; i--) total = total * x + (long double)p->c[i].top / p->c[i].bottom;
    return total;
}

/* p divided by (s - root), exactly (the root is one). */
static void take_root(Polynomial *p, Fraction root) {
    Fraction carry = { 0, 1 };
    Fraction next[65];
    for (int i = p->degree; i >= 1; i--) {
        carry = f_add(f_mul(carry, root), p->c[i]);
        next[i - 1] = carry;
    }
    for (int i = 0; i < p->degree; i++) p->c[i] = next[i];
    p->c[p->degree] = (Fraction){ 0, 1 };
    p->degree--;
}

/* The divisors of n (n > 0) found by trial division (up to a million: a bigger prime factor is taken whole). */
static int divisors(int64_t n, int64_t *found, int room) {
    int64_t primes[64];
    int powers[64], np = 0;
    int64_t rest = n;
    for (int64_t f = 2; f * f <= rest && f <= 1000000; f++) {
        if (rest % f) continue;
        primes[np] = f;
        powers[np] = 0;
        while (rest % f == 0) {
            rest /= f;
            powers[np]++;
        }
        np++;
    }
    if (rest > 1) {
        primes[np] = rest;
        powers[np++] = 1;
    }
    int count = 1;
    found[0] = 1;
    for (int i = 0; i < np; i++) {
        int before = count;
        int64_t step = 1;
        for (int k = 1; k <= powers[i]; k++) {
            step *= primes[i];
            for (int j = 0; j < before && count < room; j++) found[count++] = found[j] * step;
        }
    }
    return count;
}

/* The polynomial with whole-number coefficients (the same roots): every coefficient times the lowest common
   denominator. */
static void whole_coefficients(const Polynomial *p, int64_t *a) {
    Fraction lcd = { 1, 1 };
    for (int i = 0; i <= p->degree; i++) {
        int64_t b = p->c[i].bottom, g = lcd.top;
        while (b) {
            int64_t t = g % b;
            g = b;
            b = t;
        }
        lcd = f_mul(lcd, fraction(p->c[i].bottom, g));
    }
    for (int i = 0; i <= p->degree; i++) {
        Fraction w = f_mul(p->c[i], lcd);
        a[i] = w.top;
    }
}

/* Every rational root of p, each as often as it is a root (its multiplicity), taken out of p. */
static int rational_roots(Polynomial *p, Fraction *roots, int room) {
    int count = 0;
    while (p->degree > 0 && p->c[0].top == 0 && count < room) {  /* 0 */
        roots[count++] = (Fraction){ 0, 1 };
        for (int i = 0; i < p->degree; i++) p->c[i] = p->c[i + 1];
        p->degree--;
    }
    if (p->degree == 0) return count;
    int64_t a[65];
    whole_coefficients(p, a);
    int64_t tops[4096], bottoms[4096];
    int nt = divisors(llabs(a[0]), tops, 4096), nb = divisors(llabs(a[p->degree]), bottoms, 4096);
    for (int i = 0; i < nt && p->degree > 0; i++)
        for (int j = 0; j < nb && p->degree > 0; j++)
            for (int sign = 1; sign >= -1 && p->degree > 0; sign -= 2) {
                int64_t g = tops[i], h = bottoms[j];
                while (h) {
                    int64_t t = g % h;
                    g = h;
                    h = t;
                }
                if (g != 1) continue;  /* (in lowest terms only, so each is tried once) */
                Fraction x = fraction(sign * tops[i], bottoms[j]);
                long double rough = p_rough(p, (long double)x.top / x.bottom), scale = 0;
                for (int k = 0; k <= p->degree; k++)
                    scale += fabsl((long double)p->c[k].top / p->c[k].bottom) * powl(fabsl((long double)x.top / x.bottom), k);
                if (fabsl(rough) > 1e-9L * (scale + 1)) continue;
                while (p->degree > 0 && p_value(p, x).top == 0 && count < room) {
                    roots[count++] = x;
                    take_root(p, x);
                }
            }
    return count;
}

/* Complex numbers, by hand (Microsoft's C has no complex type). */
typedef struct { double re, im; } Complex;
static Complex c_add(Complex a, Complex b) { return (Complex){ a.re + b.re, a.im + b.im }; }
static Complex c_sub(Complex a, Complex b) { return (Complex){ a.re - b.re, a.im - b.im }; }
static Complex c_mul(Complex a, Complex b) { return (Complex){ a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re }; }
static Complex c_div(Complex a, Complex b) {
    double d = b.re * b.re + b.im * b.im;
    return (Complex){ (a.re * b.re + a.im * b.im) / d, (a.im * b.re - a.re * b.im) / d };
}
static double c_abs(Complex a) { return hypot(a.re, a.im); }

/* The real roots of a polynomial with decimal coefficients, smallest first: all its roots found at once
   (Durand-Kerner), the real ones kept and polished with Newton's method on the polynomial itself. */
static int real_roots(const double *coefficients, int degree, double *roots) {
    if (degree < 1) return 0;
    double lead = coefficients[degree];
    double a[65];
    Complex z[64];
    for (int i = 0; i <= degree; i++) a[i] = coefficients[i] / lead;
    double radius = 0;
    for (int i = 0; i < degree; i++) radius = fmax(radius, fabs(a[i]));
    radius += 1;
    for (int i = 0; i < degree; i++) {
        double angle = 2 * 3.14159265358979323846 * i / degree + 0.4;
        z[i] = (Complex){ radius * cos(angle), radius * sin(angle) };
    }
    for (int round = 0; round < 5000; round++) {
        double moved = 0;
        for (int i = 0; i < degree; i++) {
            Complex top = { 1, 0 }, below = { 1, 0 };
            for (int k = degree - 1; k >= 0; k--) top = c_add(c_mul(top, z[i]), (Complex){ a[k], 0 });
            for (int j = 0; j < degree; j++)
                if (j != i) below = c_mul(below, c_sub(z[i], z[j]));
            Complex step = c_div(top, below);
            if (!isfinite(step.re) || !isfinite(step.im)) step = (Complex){ 1e-9 * radius, 1e-9 * radius };
            z[i] = c_sub(z[i], step);
            moved = fmax(moved, c_abs(step));
        }
        if (moved < 1e-15 * radius) break;
    }
    int count = 0;
    for (int i = 0; i < degree; i++) {
        if (fabs(z[i].im) > 1e-6 * (1 + c_abs(z[i]))) continue;
        double x = z[i].re;
        for (int k = 0; k < 60; k++) {
            double value = 0, slope = 0;
            for (int j = degree; j >= 0; j--) {
                slope = slope * x + value;
                value = value * x + coefficients[j];
            }
            if (slope == 0) break;
            double step = value / slope;
            x -= step;
            if (fabs(step) <= 1e-16 * fabs(x)) break;
        }
        int seen = 0;
        for (int j = 0; j < count; j++)
            if (fabs(roots[j] - x) <= 1e-9 * (1 + fabs(x))) seen = 1;
        if (!seen) roots[count++] = x;
    }
    for (int i = 1; i < count; i++)
        for (int j = i; j > 0 && roots[j - 1] > roots[j]; j--) {
            double t = roots[j];
            roots[j] = roots[j - 1];
            roots[j - 1] = t;
        }
    return count;
}

/* --- solving ------------------------------------------------------------------------------------------------- */

static Expr *found[128];
static int found_count;

static void keep_solution(Expr *x) {
    for (int i = 0; i < found_count; i++)
        if (same(found[i], x)) return;
    if (found_count < 128) found[found_count++] = x;
}

static int by_value(const void *a, const void *b) {
    double x = evaluate(*(Expr *const *)a), y = evaluate(*(Expr *const *)b);
    return (x > y) - (x < y);
}

/* How often a term has s as a factor (x^2 y: x twice), or -1 if s is in it some other way (sin(x)). */
static int64_t power_of(const Expr *t, const Expr *s) {
    if (!has_symbol(t, s)) return 0;
    if (t->kind == E_SYMBOL) return 1;
    if (t->kind == E_POWER && t->part[0]->kind == E_SYMBOL && !has_symbol(t->part[1], s)
        && t->part[1]->kind == E_NUMBER && t->part[1]->value.bottom == 1 && t->part[1]->value.top > 0)
        return t->part[1]->value.top;
    if (t->kind == E_PRODUCT) {
        int64_t total = 0;
        for (int i = 0; i < t->count; i++) {
            int64_t n = power_of(t->part[i], s);
            if (n < 0) return -1;
            total += n;
        }
        return total;
    }
    return -1;
}

/* An equation whose coefficients have other symbols in them (x + y = 3, for y): of degree 1 or 2 in s, solved by
   the formula. 0 if it isn't one. */
static int solve_with_symbols(Expr *e, const Expr *s) {
    Expr *c[3] = { whole(0), whole(0), whole(0) };
    Expr *expanded = expand(e);
    int count = expanded->kind == E_SUM ? expanded->count : 1, degree = 0;
    for (int i = 0; i < count; i++) {
        Expr *t = expanded->kind == E_SUM ? expanded->part[i] : expanded;
        int64_t n = power_of(t, s);
        if (n < 0 || n > 2) return 0;
        c[n] = add(c[n], divide(t, power((Expr *)s, whole(n))));
        if (n > degree) degree = (int)n;
    }
    if (degree == 1) {
        keep_solution(expand(divide(negate(c[0]), c[1])));
        return 1;
    }
    if (degree == 2) {  /* (-b - sqrt(b^2 - 4ac)) / 2a, then + */
        Expr *d = expand(subtract(multiply(c[1], c[1]), multiply(whole(4), multiply(c[2], c[0]))));
        Expr *root = power(d, number((Fraction){ 1, 2 })), *over = multiply(whole(2), c[2]);
        keep_solution(divide(subtract(negate(c[1]), root), over));
        keep_solution(divide(add(negate(c[1]), root), over));
        return 1;
    }
    return 0;
}

/* The solutions of lhs = rhs for s, kept for alks_solution (how many). */
int solve(Expr *lhs, Expr *rhs, const Expr *s) {
    found_count = 0;
    Expr *e = subtract(lhs, rhs);
    if (!has_symbol(e, s))
        alks_stop("This equation has no %s in it to solve for.", s->name);
    Polynomial p;
    Expr *others[2];
    if (!as_polynomial(e, s, &p) && symbols_in(e, others, 0, 2) > 1 && solve_with_symbols(e, s))
        return found_count;  /* (in the order the formula gives them: other symbols have no order) */
    if (!as_polynomial(e, s, &p))
        alks_stop("I can only solve equations that are polynomials in %s (%s added, multiplied by numbers and raised "
                  "to whole powers), and this one isn't: %s. To find where an expression is 0 as a decimal, try "
                  "values of %s with 'the value of ... where %s is ...'.", s->name, s->name, alks_text(e), s->name,
                  s->name);
    if (p.degree == 0) return 0;  /* (a number that isn't 0: no solutions) */
    if (p.exact) {
        Fraction roots[64];
        int n = rational_roots(&p, roots, 64);
        for (int i = 0; i < n; i++) keep_solution(number(roots[i]));
        if (p.degree == 1) keep_solution(number(f_mul(f_neg(p.c[0]), f_inv(p.c[1]))));
        else if (p.degree == 2) {  /* (-b +- sqrt(b^2 - 4ac)) / 2a */
            Fraction a = p.c[2], b = p.c[1], c = p.c[0];
            Fraction d = f_add(f_mul(b, b), f_neg(f_mul((Fraction){ 4, 1 }, f_mul(a, c))));
            if (d.top >= 0) {
                Expr *root = power(number(d), number((Fraction){ 1, 2 }));
                Expr *over = number(f_inv(f_mul((Fraction){ 2, 1 }, a)));
                keep_solution(multiply(subtract(number(f_neg(b)), root), over));
                keep_solution(multiply(add(number(f_neg(b)), root), over));
            }
        } else if (p.degree > 2) {
            double coefficients[65], roots_found[64];
            for (int i = 0; i <= p.degree; i++) coefficients[i] = (double)p.c[i].top / p.c[i].bottom;
            int m = real_roots(coefficients, p.degree, roots_found);
            for (int i = 0; i < m; i++) keep_solution(decimal(roots_found[i]));
        }
    } else {
        double roots_found[64];
        int m = real_roots(p.d, p.degree, roots_found);
        for (int i = 0; i < m; i++) keep_solution(decimal(roots_found[i]));
    }
    qsort(found, (size_t)found_count, sizeof *found, by_value);
    return found_count;
}

Expr *solution(int64_t i) {
    if (i < 0 || i >= found_count) alks_stop("There is no solution %lld.", (long long)i + 1);
    return found[i];
}

/* --- factoring ------------------------------------------------------------------------------------------------ */

/* e factored as a polynomial in s: the number in front, then (b s - a) for each fraction a/b that is a root (as
often as it is one), then what is left (with whole coefficients, as a polynomial with no fraction roots). */
static Expr *factor_one_symbol(Expr *e, const Expr *s) {
    Polynomial p;
    if (!as_polynomial(e, s, &p) || !p.exact || p.degree < 2) return e;
    Fraction roots[64];
    int n = rational_roots(&p, roots, 64);
    if (n == 0) return e;
    /* e = rest * prod (s - a/b) = rest / prod(b) * prod (b s - a) */
    Fraction scale = { 1, 1 };
    for (int i = 0; i < n; i++) scale = f_mul(scale, (Fraction){ 1, roots[i].bottom });
    for (int i = 0; i <= p.degree; i++) p.c[i] = f_mul(p.c[i], scale);
    /* what is left: its number taken out, so its coefficients are whole with nothing in common */
    int64_t a[65];
    whole_coefficients(&p, a);
    int64_t g = 0;
    for (int i = 0; i <= p.degree; i++) {
        int64_t x = llabs(a[i]), y = g;
        while (y) {
            int64_t t = x % y;
            x = y;
            y = t;
        }
        g = x;
    }
    if (a[p.degree] < 0) g = -g;  /* (what is left starts with a positive number) */
    /* p.c[i] = k * (a[i] / g), with k = p.c[degree] * g / a[degree] */
    Fraction k = f_mul(p.c[p.degree], fraction(g, a[p.degree]));
    Polynomial left = p;
    left.exact = 1;
    for (int i = 0; i <= p.degree; i++) left.c[i] = fraction(a[i] / g, 1);
    Expr **factors = alks_memory((size_t)(n + 2) * sizeof *factors);
    int m = 0;
    factors[m++] = number(k);
    if (left.degree > 0) factors[m++] = polynomial_expr(&left, s);
    for (int i = 0; i < n; i++) {
        int times = 1;
        while (i + 1 < n && f_cmp(roots[i + 1], roots[i]) == 0) {
            times++;
            i++;
        }
        Expr *f = subtract(multiply(whole(roots[i].bottom), (Expr *)s), whole(roots[i].top));
        factors[m++] = power(f, whole(times));
    }
    Expr *made = product_of(factors, m);
    free(factors);
    return made;
}

/* How often a term has the symbol as a factor: 3x^2y is x twice; sin(x) is never (0). */
static int64_t times_in(const Expr *t, const Expr *symbol) {
    if (t->kind == E_SYMBOL) return strcmp(t->name, symbol->name) == 0;
    if (t->kind == E_POWER && t->part[0]->kind == E_SYMBOL && strcmp(t->part[0]->name, symbol->name) == 0
        && t->part[1]->kind == E_NUMBER && t->part[1]->value.bottom == 1 && t->part[1]->value.top > 0)
        return t->part[1]->value.top;
    if (t->kind == E_PRODUCT) {
        int64_t total = 0;
        for (int i = 0; i < t->count; i++) total += times_in(t->part[i], symbol);
        return total;
    }
    return 0;
}

static Fraction number_part(const Expr *t, int *exact) {
    const Expr *k = is_numeric(t) ? t : t->kind == E_PRODUCT && is_numeric(t->part[0]) ? t->part[0] : NULL;
    if (!k) return (Fraction){ 1, 1 };
    if (k->kind != E_NUMBER) {
        *exact = 0;
        return (Fraction){ 1, 1 };
    }
    return k->value;
}

static int64_t gcd_of(int64_t a, int64_t b) {
    a = llabs(a);
    b = llabs(b);
    while (b) {
        int64_t t = a % b;
        a = b;
        b = t;
    }
    return a;
}

/* What every term of a sum has in common: the greatest common divisor of their numbers (as fractions), and each
   symbol as often as the term with the fewest of it. NULL if only 1. */
static Expr *common_factor(Expr *e) {
    if (e->kind != E_SUM) return NULL;
    Expr *symbols[32];
    int ns = symbols_in(e, symbols, 0, 32);
    Expr *common = whole(1);
    for (int k = 0; k < ns; k++) {
        int64_t fewest = INT64_MAX;
        for (int i = 0; i < e->count; i++) {
            int64_t n = times_in(e->part[i], symbols[k]);
            if (n < fewest) fewest = n;
        }
        if (fewest > 0) common = multiply(common, power(symbols[k], whole(fewest)));
    }
    int exact = 1;
    Fraction g = { 0, 1 };
    for (int i = 0; i < e->count; i++) {
        Fraction f = number_part(e->part[i], &exact);
        int64_t top = gcd_of(g.top, f.top);
        int64_t bottom = g.bottom / gcd_of(g.bottom, f.bottom) * f.bottom;  /* (the lowest common multiple) */
        g = fraction(top, bottom);
    }
    if (exact && g.top != 0 && !(g.top == 1 && g.bottom == 1)) common = multiply(common, number(g));
    if (is_numeric(common) && to_decimal(common) == 1) return NULL;
    return common;
}

Expr *factor(Expr *e) {
    Expr *expanded = expand(e);
    Expr *common = common_factor(expanded);
    Expr *rest = common ? expand(divide(expanded, common)) : expanded;
    Expr *symbols[2];
    if (symbols_in(rest, symbols, 0, 2) == 1) rest = factor_one_symbol(rest, symbols[0]);
    if (!common) return rest;
    return multiply(common, rest);  /* (a product keeps a sum inside it as it is: 2x(x + 2)) */
}
