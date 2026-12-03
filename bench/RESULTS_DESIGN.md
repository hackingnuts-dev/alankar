# Design speed test: Alankar and C++

Design speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: the shelf bracket (examples/bracket) and the wing section (examples/wing), each made, measured and saved as STL and STEP, and a 100 by 100 mm plate with 100 holes made, measured and saved as STL; the fastest of 5 runs each.

| Program                                   | Time     | Alankar / it |
| ---                                       | ---:     | ---:         |
| Alankar                                   |  5.386 s |              |
| C++, cl /O2, OpenCASCADE 8.0.2 directly   |  5.302 s |         1.02 |

Alankar takes 1.02 times as long as C++ (the target is within 1.10: met).
Both made the same models: their volumes agree to a billionth (the bracket 22624.5575794782 cubic mm, the wing 1290183.22345277 cubic mm, the plate with 100 holes 46465.7082647117 cubic mm).

Timed one model at a time, the wing is nine tenths of the time and level (1.01x). The bracket (+50 ms) and the
plate (+40 ms) are slower by the checks Alankar's bridge makes, such as measuring each cut, which the C++ doesn't.
See [README.md](README.md#the-design-and-3d-pillar).

