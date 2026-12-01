# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, for any x86-64.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.072 s | 0.027 s | 0.044 s | 1.62x faster (-38%) | 1.62x slower (+62%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.021 s | 0.029 s | 1.67x faster (-40%) | 1.33x slower (+33%) |
| Finding primes (below 2 million) | 0.192 s | 0.115 s | 0.181 s | 1.06x faster (-6%) | 1.58x slower (+58%) |
| Simulating planets (5 million steps) | 0.167 s | 0.156 s | 0.175 s | 1.05x slower (+5%) | 1.12x slower (+12%) |
| Processing text | 0.061 s | 0.039 s | 0.059 s | 1.03x faster (-3%) | 1.53x slower (+53%) |
| Reading and writing files | 0.038 s | 0.019 s | 0.025 s | 1.48x faster (-33%) | 1.31x slower (+31%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.79x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 0 of 6 tasks; overall (geometric mean) Alankar takes 1.40x as long.
