/* The science and mathematics pillar's bridge, for algebra and calculus (alankar/bridges/science/pillar.py):
   every function has the shape of a bridge call (int f(values, &answer, &problem, alloc)), so the program calls it
   as it calls the AI pillar's. Built as one piece with the algebra it uses:

       algebra.c    expressions: made, kept simplified, expanded, written
       calculus.c   derivatives and integrals
       solving.c    factoring and solving

   A mistake (dividing by zero, a number too big, an equation it can't solve) stops the function at once
   (alks_stop jumps back here) and the program is told why, like any other mistake it makes.
*/

#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "algebra.c"
#include "calculus.c"
#include "solving.c"

typedef void *(*Alloc)(int64_t size);

#define EXPORT

static jmp_buf *catcher;
static char said[2048];

static void caught(const char *message) {
    snprintf(said, sizeof said, "%s", message);
    longjmp(*catcher, 1);
}

static char *copy_text(const char *text, Alloc alloc) {
    size_t n = strlen(text);
    char *made = alloc((int64_t)n + 1);
    memcpy(made, text, n + 1);
    return made;
}

/* Each function starts with BEGIN: where a mistake comes back to, to be told to the program. */
#define BEGIN                                       \
    jmp_buf here;                                   \
    catcher = &here;                                \
    program_stop = caught;                          \
    if (setjmp(here)) {                             \
        *problem = copy_text(said, alloc);          \
        return 1;                                   \
    }

#define EXPR(i) ((Expr *)(intptr_t)values[i])
#define GIVE(e) (*answer = (int64_t)(intptr_t)(e))

static double as_double(int64_t bits) {
    double d;
    memcpy(&d, &bits, sizeof d);
    return d;
}

static int64_t as_bits(double d) {
    int64_t bits;
    memcpy(&bits, &d, sizeof bits);
    return bits;
}

static Expr *the_symbol(Expr *e, const char *doing) {
    if (e->kind != E_SYMBOL)
        alks_stop("'%s' needs a symbol, such as x, but was given %s.", doing, alks_text(e));
    return e;
}

/* --- making -------------------------------------------------------------------------------------------------- */

EXPORT int alk_sci_symbol(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    GIVE(alks_symbol((const char *)(intptr_t)values[0]));
    return 0;
}

EXPORT int alk_sci_whole(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    GIVE(alks_whole(values[0]));
    return 0;
}

EXPORT int alk_sci_decimal(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    GIVE(alks_decimal(as_double(values[0])));
    return 0;
}

/* values: a, b, and which: 0 plus, 1 minus, 2 times, 3 divided by, 4 to the power of */
EXPORT int alk_sci_arithmetic(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Expr *a = EXPR(0), *b = EXPR(1);
    switch (values[2]) {
    case 0: GIVE(add(a, b)); break;
    case 1: GIVE(subtract(a, b)); break;
    case 2: GIVE(multiply(a, b)); break;
    case 3: GIVE(divide(a, b)); break;
    default: GIVE(power(a, b)); break;
    }
    return 0;
}

EXPORT int alk_sci_negate(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    GIVE(negate(EXPR(0)));
    return 0;
}

/* which: 0 sin, 1 cos, 2 tan, 3 exp, 4 ln, 5 square root, 6 logarithm (base 10) */
EXPORT int alk_sci_function(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Expr *x = EXPR(0);
    int64_t which = values[1];
    if (which == 5) GIVE(power(x, number(fraction(1, 2))));
    else if (which == 6) GIVE(divide(function(F_LN, x), function(F_LN, whole(10))));
    else GIVE(function((FunctionKind)which, x));
    return 0;
}

/* --- working on expressions ---------------------------------------------------------------------------------- */

EXPORT int alk_sci_expand(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    GIVE(expand(EXPR(0)));
    return 0;
}

EXPORT int alk_sci_factor(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    GIVE(factor(EXPR(0)));
    return 0;
}

/* f where x is 2: the symbol replaced by the value */
EXPORT int alk_sci_where(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    GIVE(substitute(EXPR(0), the_symbol(EXPR(1), "where"), EXPR(2)));
    return 0;
}

EXPORT int alk_sci_value(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    *answer = as_bits(evaluate(EXPR(0)));
    return 0;
}

/* Are they the same expression? (Both are expanded first, so (x + 1)^2 is x^2 + 2x + 1.) */
EXPORT int alk_sci_same(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Expr *difference = expand(subtract(EXPR(0), EXPR(1)));
    *answer = is_numeric(difference) && to_decimal(difference) == 0;
    return 0;
}

/* --- calculus -------------------------------------------------------------------------------------------------- */

static Expr *symbol_for(Expr *e, Expr *given, const char *doing) {
    return given ? the_symbol(given, doing) : only_symbol(e, doing);
}

EXPORT int alk_sci_derivative(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Expr *e = EXPR(0);
    GIVE(derivative(e, symbol_for(e, EXPR(1), "the derivative of")));
    return 0;
}

EXPORT int alk_sci_integral(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Expr *e = EXPR(0), *s = symbol_for(e, EXPR(1), "the integral of");
    Expr *found = integral(e, s);
    if (!found)
        alks_stop("I couldn't find the integral of %s exactly. Between two limits ('the integral of f from 0 to 1') "
                  "it can still be worked out, as a decimal.", alks_text(e));
    GIVE(found);
    return 0;
}

/* The integral between two limits: exact where the integral is found and the limits are exact, and it agrees with
   the integral worked out as a decimal (it wouldn't if the expression has no value somewhere between them, as 1/x
   at 0); otherwise the decimal. */
EXPORT int alk_sci_integral_between(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Expr *e = EXPR(0), *s = symbol_for(e, EXPR(1), "the integral of"), *from = EXPR(2), *to = EXPR(3);
    if (!is_numeric(from) || !is_numeric(to))
        alks_stop("The limits of an integral must be numbers, but these are %s and %s.", alks_text(from), alks_text(to));
    double numeric = integral_as_decimal(e, s, to_decimal(from), to_decimal(to));
    Expr *found = integral(e, s), *exact = NULL;
    if (found) {
        jmp_buf trying;
        jmp_buf *outer = catcher;
        catcher = &trying;
        if (!setjmp(trying)) {  /* (a mistake here only means the exact answer can't be used) */
            Expr *made = subtract(substitute(found, s, to), substitute(found, s, from));
            double v = evaluate(made);
            if (fabs(v - numeric) <= 1e-7 * (1 + fabs(numeric))) exact = made;
        }
        catcher = outer;
    }
    GIVE(exact ? exact : decimal(numeric));
    return 0;
}

/* --- solving --------------------------------------------------------------------------------------------------- */

typedef struct { int64_t length, capacity; int64_t *items; } List;

/* values: the two sides of the equation, and the symbol to solve for (or none: its one symbol) */
EXPORT int alk_sci_solutions(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Expr *left = EXPR(0), *right = EXPR(1);
    Expr *s = symbol_for(subtract(left, right), EXPR(2), "the solutions of");
    int count = solve(left, right, s);
    List *list = alloc(sizeof *list);
    list->length = count;
    list->capacity = count < 4 ? 4 : count;
    list->items = alloc(list->capacity * 8);
    for (int i = 0; i < count; i++) list->items[i] = (int64_t)(intptr_t)solution(i);
    GIVE(list);
    return 0;
}

/* --- as text --------------------------------------------------------------------------------------------------- */

EXPORT char *alk_sci_text(void *value, Alloc alloc) {
    if (!value) return copy_text("nothing", alloc);
    char *made = alks_text(value);
    char *given = copy_text(made, alloc);
    free(made);
    return given;
}
