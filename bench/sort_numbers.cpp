// Benchmark: sort a million numbers (the same numbers as sort_numbers.alk).
#include <algorithm>
#include <cstdio>
#include <vector>

int main() {
    long long seed = 42;
    std::vector<long long> numbers;
    for (int i = 0; i < 1000000; i++) {
        seed = (seed * 1103515245 + 12345) % 2147483648LL;
        numbers.push_back(seed);
    }
    std::vector<long long> in_order = numbers;
    std::sort(in_order.begin(), in_order.end());
    std::printf("%lld\n%lld\n%lld\n", in_order[0], in_order[499999], in_order[999999]);
}
