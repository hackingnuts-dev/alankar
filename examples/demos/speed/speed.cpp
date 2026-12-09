// Demo 4's C++ twin: count the primes below two million by trial division, the same steps as speed.alk.
#include <cstdio>

int main() {
    const long long limit = 2000000;
    long long count = 1;
    for (long long n = 3; n < limit; n += 2) {
        bool prime = true;
        for (long long divisor = 3; divisor * divisor <= n; divisor += 2) {
            if (n % divisor == 0) {
                prime = false;
                break;
            }
        }
        if (prime) count++;
    }
    std::printf("%lld\n", count);
}
