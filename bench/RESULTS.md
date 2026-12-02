# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 5 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, --for-this-computer.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.072 s | 0.027 s | 0.027 s | 2.69x faster (-63%) | 1.01x slower (+1%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.020 s | 0.020 s | 2.43x faster (-59%) | 1.04x faster (-4%) |
| Finding primes (below 2 million) | 0.193 s | 0.116 s | 0.115 s | 1.67x faster (-40%) | 1.01x faster (-1%) |
| Simulating planets (5 million steps) | 0.167 s | 0.156 s | 0.165 s | 1.01x faster (-1%) | 1.06x slower (+6%) |
| Processing text | 0.057 s | 0.040 s | 0.042 s | 1.35x faster (-26%) | 1.06x slower (+6%) |
| Reading and writing files | 0.039 s | 0.019 s | 0.018 s | 2.17x faster (-54%) | 1.08x faster (-7%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.56x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 1.00x as long.
