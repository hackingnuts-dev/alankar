# Science speed test: Alankar and C++

Science speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: every pass over Greenwich above 10 degrees, in the week after their elements, of the 155 satellites in visual.tle (5452 passes); the fastest of 5 runs each.

| Program                          | Time     | Alankar / it |
| ---                              | ---:     | ---:         |
| Alankar                          |  0.514 s |              |
| C++, cl /O2                      |  0.516 s |         1.00 |
| C++, clang++ -O3 -march=native   |  0.533 s |         0.96 |

Alankar takes 1.00 times as long as C++ (cl) (the target is within 1.10: met).
Alankar and C++ (cl) found exactly the same passes.
clang's agree to within a second and a hundredth of a degree (its maths library rounds a little differently).
