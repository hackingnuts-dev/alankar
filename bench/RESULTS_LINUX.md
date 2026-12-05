# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Linux 6.18.58.1-microsoft-standard-WSL2 (WSL 2), the fastest of 10 runs each. C++: clang++ -O3 -march=native -std=c++17, with glibc, and statically with musl. Alankar: LLVM, optimisation level 3, --for-this-computer, statically with musl.

| Task | clang C++ (glibc) | clang C++ (musl) | Alankar | Alankar vs clang (glibc) | Alankar vs clang (musl) |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.026 s | 0.024 s | 0.023 s | 1.13x faster (-12%) | 1.05x faster (-5%) |
| Multiplying matrices (500 x 500) | 0.015 s | 0.019 s | 0.015 s | 1.04x faster (-4%) | 1.32x faster (-24%) |
| Finding primes (below 2 million) | 0.111 s | 0.111 s | 0.111 s | 1.00x faster (-0%) | 1.01x slower (+1%) |
| Simulating planets (5 million steps) | 0.152 s | 0.152 s | 0.162 s | 1.06x slower (+6%) | 1.06x slower (+6%) |
| Processing text | 0.028 s | 0.031 s | 0.031 s | 1.10x slower (+10%) | 1.00x slower (+0%) |
| Reading and writing files | 0.008 s | 0.007 s | 0.006 s | 1.38x faster (-28%) | 1.27x faster (-21%) |


Against clang C++ with glibc (-O3 -march=native): within the plan's 10% target on 5 of 6 tasks; overall (geometric mean) Alankar takes 0.95x as long.
Against clang C++ with musl, static like Alankar (-O3 -march=native): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.92x as long.
