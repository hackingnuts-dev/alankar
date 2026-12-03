/* The science and mathematics pillar's calculus: derivatives (always exact), integrals (exact where a rule fits,
   otherwise, between limits, worked out as a decimal), and limits worked out numerically.

       the derivative of f                         with respect to its one symbol
       the derivative of f with respect to x
       the integral of f                           no "+ C": the program adds its own constant if it wants one
       the integral of f from 0 to 1               exact (-13/6) where the integral is found, else a decimal
*/

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "algebra.h"

/* --- derivatives ------------------------------------------------------------------------------------------------- */

Expr *derivative(Expr *e, const Expr *s) {
    if (!has_symbol(e, s)) return whole(0);
    switch (e->kind) {
    case E_SYMBOL:
        return whole(1);  /* (it is s: had it been another symbol, has_symbol would have said no) */
    case E_SUM: {
        Expr **terms = alks_memory((size_t)e->count * sizeof *terms);
        for (int i = 0; i < e->count; i++) terms[i] = derivative(e->part[i], s);
        Expr *made = sum_of(terms, e->count);
        free(terms);
        return made;
    }
    case E_PRODUCT: {  /* (fgh)' = f'gh + fg'h + fgh' */
        Expr **terms = alks_memory((size_t)e->count * sizeof *terms);
        Expr **factors = alks_memory((size_t)e->count * sizeof *factors);
        for (int i = 0; i < e->count; i++) {
            for (int j = 0; j < e->count; j++) factors[j] = i == j ? derivative(e->part[j], s) : e->part[j];
            terms[i] = product_of(factors, e->count);
        }
        Expr *made = sum_of(terms, e->count);
        free(terms);
        free(factors);
        return made;
    }
    case E_POWER: {
        Expr *b = e->part[0], *x = e->part[1];
        if (!has_symbol(x, s))  /* (b^x)' = x b^(x-1) b' */
            return product_of((Expr *[]){ x, power(b, subtract(x, whole(1))), derivative(b, s) }, 3);
        if (!has_symbol(b, s))  /* (b^x)' = b^x ln(b) x' */
            return product_of((Expr *[]){ e, function(F_LN, b), derivative(x, s) }, 3);
        /* (b^x)' = b^x (x' ln(b) + x b'/b) */
        Expr *inside = add(multiply(derivative(x, s), function(F_LN, b)), divide(multiply(x, derivative(b, s)), b));
        return multiply(e, inside);
    }
    case E_FUNCTION: {
        Expr *u = e->part[0], *du = derivative(u, s);
        switch (e->function) {
        case F_SIN: return multiply(function(F_COS, u), du);
        case F_COS: return negate(multiply(function(F_SIN, u), du));
        case F_TAN: return multiply(power(function(F_COS, u), whole(-2)), du);
        case F_EXP: return multiply(e, du);
        case F_LN: return divide(du, u);
        }
    }
    default:
        return whole(0);
    }
}

/* --- integrals ----------------------------------------------------------------------------------------------- */

/* e with every part that is the same as `part` replaced (substitute() replaces only symbols). */
static Expr *replace(Expr *e, const Expr *part, Expr *with) {
    if (same(e, part)) return with;
    if (e->count == 0) return e;
    Expr **parts = alks_memory((size_t)e->count * sizeof *parts);
    int changed = 0;
    for (int i = 0; i < e->count; i++) {
        parts[i] = replace(e->part[i], part, with);
        changed |= parts[i] != e->part[i];
    }
    Expr *made = changed ? rebuild(e, parts) : e;
    free(parts);
    return made;
}

/* If e is a s + b (a and b free of s, a not 0): a; otherwise NULL. */
static Expr *linear_in(Expr *e, const Expr *s) {
    Expr *d = derivative(e, s);
    if (has_symbol(d, s) || (is_numeric(d) && to_decimal(d) == 0)) return NULL;
    return d;
}

static Expr *integral_of_term(Expr *e, const Expr *s);

/* The integral of a sum: each term's; NULL if one can't be found. */
static Expr *integral_of_sum(Expr *e, const Expr *s) {
    Expr **terms = alks_memory((size_t)e->count * sizeof *terms);
    for (int i = 0; i < e->count; i++) {
        terms[i] = integral_of_term(e->part[i], s);
        if (!terms[i]) {
            free(terms);
            return NULL;
        }
    }
    Expr *made = sum_of(terms, e->count);
    free(terms);
    return made;
}

/* The rules, for something that isn't a sum: a number times x^n, (ax + b)^n, exp, sin, cos of ax + b, 1/(ax + b),
   ln(ax + b); f'(x) times a power or function of f(x) (substitution, when f' is there exactly). */
static Expr *integral_of_term(Expr *e, const Expr *s) {
    if (!has_symbol(e, s)) return multiply(e, (Expr *)s);
    if (e->kind == E_SUM) return integral_of_sum(e, s);
    if (e->kind == E_PRODUCT) {  /* the factors free of s come out */
        Expr **constant = alks_memory((size_t)e->count * sizeof *constant);
        Expr **rest = alks_memory((size_t)e->count * sizeof *rest);
        int nc = 0, nr = 0;
        for (int i = 0; i < e->count; i++) {
            if (has_symbol(e->part[i], s)) rest[nr++] = e->part[i];
            else constant[nc++] = e->part[i];
        }
        Expr *k = product_of(constant, nc), *inner = product_of(rest, nr);
        free(constant);
        free(rest);
        if (nc > 0) {
            Expr *found = integral_of_term(inner, s);
            return found ? multiply(k, found) : NULL;
        }
        /* f'(x) g(f(x)): try each factor as g(u), the rest as u' times a number */
        for (int i = 0; i < e->count; i++) {
            Expr *g = e->part[i], *u = NULL;
            if (g->kind == E_FUNCTION) u = g->part[0];
            else if (g->kind == E_POWER && !has_symbol(g->part[1], s)) u = g->part[0];
            if (!u || u->kind == E_SYMBOL) continue;
            Expr **others = alks_memory((size_t)e->count * sizeof *others);
            int n = 0;
            for (int j = 0; j < e->count; j++)
                if (j != i) others[n++] = e->part[j];
            Expr *rest_of = product_of(others, n);
            free(others);
            Expr *ratio = divide(rest_of, derivative(u, s));
            if (has_symbol(ratio, s)) continue;
            Expr *t = alks_symbol("\x01u");  /* (a symbol no program can write) */
            Expr *outer = integral_of_term(replace(g, u, t), t);
            if (!outer) continue;
            return multiply(ratio, substitute(outer, t, u));
        }
        return NULL;
    }
    if (e->kind == E_SYMBOL) return divide(power(e, whole(2)), whole(2));
    if (e->kind == E_POWER) {
        Expr *b = e->part[0], *n = e->part[1];
        if (!has_symbol(n, s)) {
            Expr *a = linear_in(b, s);
            if (!a) return NULL;
            if (is_numeric(n) && to_decimal(n) == -1) return divide(function(F_LN, b), a);  /* ln(ax + b)/a */
            Expr *n1 = add(n, whole(1));
            return divide(power(b, n1), multiply(a, n1));
        }
        if (!has_symbol(b, s)) {  /* b^(ax + c) = exp((ax + c) ln b) */
            Expr *a = linear_in(n, s);
            if (!a) return NULL;
            return divide(e, multiply(a, function(F_LN, b)));
        }
        return NULL;
    }
    if (e->kind == E_FUNCTION) {
        Expr *u = e->part[0], *a = linear_in(u, s);
        if (!a) return NULL;
        switch (e->function) {
        case F_EXP: return divide(e, a);
        case F_SIN: return divide(negate(function(F_COS, u)), a);
        case F_COS: return divide(function(F_SIN, u), a);
        case F_TAN: return divide(negate(function(F_LN, function(F_COS, u))), a);
        case F_LN: return divide(subtract(multiply(u, e), u), a);  /* u ln u - u */
        }
    }
    return NULL;
}

Expr *integral(Expr *e, const Expr *s) {
    Expr *found = integral_of_term(e, s);
    if (found) return found;
    Expr *multiplied = expand(e);  /* (x + 1)(x - 1) is x^2 - 1 */
    if (!same(multiplied, e)) return integral_of_term(multiplied, s);
    return NULL;
}

/* --- integrals as decimals: adaptive Gauss-Kronrod (7 and 15 points) ------------------------------------------ */

static const double KRONROD_X[8] = { 0.991455371120812639206854697526329, 0.949107912342758524526189684047851,
                                     0.864864423359769072789712788640926, 0.741531185599394439863864773280788,
                                     0.586087235467691130294144845693013, 0.405845151377397166906606412076961,
                                     0.207784955007898467600689403773245, 0.000000000000000000000000000000000 };
static const double KRONROD_W[8] = { 0.022935322010529224963732008058970, 0.063092092629978553290700663189204,
                                     0.104790010322250183839876322541518, 0.140653259715525918745189590510238,
                                     0.169004726639267902826583426598550, 0.190350578064785409913256402421014,
                                     0.204432940075298892414161999234649, 0.209482141084727828012999174891714 };
static const double GAUSS_W[4] = { 0.129484966168869693270611432679082, 0.279705391489276667901467771423780,
                                   0.381830050505118944950369775488975, 0.417959183673469387755102040816327 };

static void rule(const Expr *f, const Expr *s, double a, double b, double *kronrod, double *error) {
    double middle = (a + b) / 2, half = (b - a) / 2, k = 0, g = 0;
    for (int i = 0; i < 8; i++) {
        double x = KRONROD_X[i] * half;
        double y = i == 7 ? evaluate_at(f, s, middle) : evaluate_at(f, s, middle - x) + evaluate_at(f, s, middle + x);
        k += KRONROD_W[i] * y;
        if (i % 2 == 1) g += GAUSS_W[i / 2] * y;
    }
    *kronrod = k * half;
    *error = fabs((k - g) * half);
}

static double adapt(const Expr *f, const Expr *s, double a, double b, double whole_value, double tolerance, int depth) {
    double value, error;
    rule(f, s, a, b, &value, &error);
    if (!isfinite(value))
        alks_stop("This integral has no value between these limits: the expression isn't finite there.");
    if (error <= tolerance || depth > 40 || b - a < 1e-14 * (fabs(a) + fabs(b) + 1)) return value;
    double middle = (a + b) / 2;
    return adapt(f, s, a, middle, whole_value, tolerance / 2, depth + 1)
           + adapt(f, s, middle, b, whole_value, tolerance / 2, depth + 1);
}

double integral_as_decimal(const Expr *f, const Expr *s, double a, double b) {
    if (a == b) return 0;
    if (a > b) return -integral_as_decimal(f, s, b, a);
    double rough, error;
    rule(f, s, a, b, &rough, &error);
    double tolerance = fmax(1e-12 * fabs(rough), 1e-14);
    return adapt(f, s, a, b, rough, tolerance, 0);
}
