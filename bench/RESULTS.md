# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, --for-this-computer.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.093 s | 0.035 s | 0.037 s | 2.55x faster (-61%) | 1.03x slower (+3%) |
| Multiplying matrices (500 x 500) | 0.066 s | 0.029 s | 0.026 s | 2.49x faster (-60%) | 1.08x faster (-8%) |
| Finding primes (below 2 million) | 0.252 s | 0.136 s | 0.149 s | 1.69x faster (-41%) | 1.09x slower (+9%) |
| Simulating planets (5 million steps) | 0.217 s | 0.202 s | 0.219 s | 1.01x slower (+1%) | 1.09x slower (+9%) |
| Processing text | 0.076 s | 0.051 s | 0.049 s | 1.55x faster (-35%) | 1.03x faster (-3%) |
| Reading and writing files | 0.055 s | 0.030 s | 0.028 s | 1.99x faster (-50%) | 1.10x faster (-9%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.56x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 1.00x as long.
