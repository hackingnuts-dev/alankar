# Speed test: Alankar and C++

On Intel(R) Core(TM) Ultra 9 275HX, Windows 11, the fastest of 7 runs each. C++: Microsoft cl /O2, and clang++ -O3 -march=native -std=c++17; Alankar: LLVM level 3, --for-this-computer.

| Task | MSVC C++ | clang C++ | Alankar | Alankar vs MSVC | Alankar vs clang |
| --- | ---: | ---: | ---: | --- | --- |
| Sorting a million numbers | 0.072 s | 0.026 s | 0.028 s | 2.57x faster (-61%) | 1.05x slower (+5%) |
| Multiplying matrices (500 x 500) | 0.048 s | 0.020 s | 0.019 s | 2.58x faster (-61%) | 1.07x faster (-6%) |
| Finding primes (below 2 million) | 0.188 s | 0.114 s | 0.113 s | 1.67x faster (-40%) | 1.00x faster (-0%) |
| Simulating planets (5 million steps) | 0.165 s | 0.153 s | 0.164 s | 1.01x faster (-1%) | 1.07x slower (+7%) |
| Processing text | 0.055 s | 0.039 s | 0.036 s | 1.53x faster (-35%) | 1.09x faster (-9%) |
| Reading and writing files | 0.039 s | 0.019 s | 0.017 s | 2.31x faster (-57%) | 1.11x faster (-10%) |


Against Microsoft C++ (cl /O2): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.54x as long.
Against clang C++ (-O3 -march=native): within the plan's 10% target on 6 of 6 tasks; overall (geometric mean) Alankar takes 0.98x as long.
