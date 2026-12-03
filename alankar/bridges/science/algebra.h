/* The science and mathematics pillar's algebra (algebra.c, calculus.c, solving.c): what they share. */

#ifndef ALKS_ALGEBRA_H
#define ALKS_ALGEBRA_H

#include <stddef.h>
#include <stdint.h>

typedef void (*StopFunction)(const char *message);

typedef struct { int64_t top, bottom; } Fraction;  /* always in lowest terms, bottom > 0 */

typedef enum { E_NUMBER, E_DECIMAL, E_SYMBOL, E_SUM, E_PRODUCT, E_POWER, E_FUNCTION } ExprKind;
typedef enum { F_SIN, F_COS, F_TAN, F_EXP, F_LN } FunctionKind;

typedef struct Expr {
    ExprKind kind;
    int count;                  /* how many parts (a sum's terms, a product's factors; a power: 2; a function: 1) */
    Fraction value;             /* E_NUMBER */
    double decimal;             /* E_DECIMAL */
    const char *name;           /* E_SYMBOL */
    FunctionKind function;      /* E_FUNCTION */
    struct Expr *part[];
} Expr;

void alks_begin(StopFunction stop);
void alks_stop(const char *form, ...);
void *alks_memory(size_t size);

Fraction fraction(int64_t top, int64_t bottom);
Fraction f_add(Fraction a, Fraction b);
Fraction f_mul(Fraction a, Fraction b);
Fraction f_neg(Fraction a);
Fraction f_inv(Fraction a);
int f_cmp(Fraction a, Fraction b);

Expr *number(Fraction value);
Expr *whole(int64_t n);
Expr *decimal(double d);
int is_number(const Expr *e);
int is_numeric(const Expr *e);
double to_decimal(const Expr *e);

Expr *sum_of(Expr **terms, int count);
Expr *product_of(Expr **factors, int count);
Expr *add(Expr *a, Expr *b);
Expr *subtract(Expr *a, Expr *b);
Expr *negate(Expr *a);
Expr *multiply(Expr *a, Expr *b);
Expr *divide(Expr *a, Expr *b);
Expr *power(Expr *base, Expr *exponent);
Expr *function(FunctionKind which, Expr *x);
Expr *rebuild(Expr *e, Expr **parts);

int compare(const Expr *a, const Expr *b);
int same(const Expr *a, const Expr *b);
int has_symbol(const Expr *e, const Expr *symbol);
int symbols_in(const Expr *e, Expr **found, int count, int room);
Expr *only_symbol(const Expr *e, const char *doing);
Expr *substitute(Expr *e, const Expr *symbol, Expr *value);
Expr *expand(Expr *e);
double evaluate(const Expr *e);
double evaluate_at(const Expr *e, const Expr *symbol, double x);

Expr *derivative(Expr *e, const Expr *symbol);
Expr *integral(Expr *e, const Expr *symbol);  /* NULL if it can't be found exactly */

Expr *alks_symbol(const char *name);
Expr *alks_whole(int64_t n);
Expr *alks_decimal(double d);
char *alks_text(Expr *e);

#endif
