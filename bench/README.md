# The speed test

The plan's benchmark: the same six programs written in Alankar (`NAME.alk`) and in C++ (`NAME.cpp`), built with
full optimisation and timed on the same machine. The target is Alankar within 10% of C++ on every task.

    alankar bench                       build both versions of every task, run each 5 times, print the table
    alankar bench --runs 10 --task primes
    alankar bench --markdown bench/RESULTS.md

Each pair does the same work with the same steps (and, for decimals, the same arithmetic in the same order),
and `alankar bench` checks that they print exactly the same answers. C++ is built with Microsoft's `cl /O2`
and the static C runtime; Alankar with LLVM at level 3. Times are whole runs, start to finish; the fastest of
the runs counts. The latest numbers are in [RESULTS.md](RESULTS.md).

`simulate_planets.alk` is the classic n-body test, with a list of planets: the pairs change each other's
velocities with `change item i of planets's vx to ...`, and `for each planet in planets:` moves each one.

## What the first results say (no optimising yet)

- **Finding primes, simulating planets, processing text:** within the 10% target (planets and primes slightly
  faster than C++).
- **Sorting a million numbers (+32%):** Alankar sorts with the C library's `qsort`, which calls a comparing
  function through a pointer for every comparison; C++'s `std::sort` has the comparison built in.
- **Multiplying matrices:** at first +18%: every `item k of row` was a call that checked the position. Now
  checks that can't fail are left out (see alankar/translator/checks.py) and the list's memory is read
  directly, so LLVM turns the inner loop into vector instructions. Both versions now multiply row by row
  (`answers[j] += r * b[k][j]`), the order whose inner loop can be vectorised at all; each answer is still added
  up in the same order, so the results are the same as row by column.
- **Reading and writing files:** at first about 370 times slower, because `add ... to the end of the file` opened
  the file, added one line and closed it again, a hundred thousand times (C++ written that way took as long).
  Now the file is kept open behind the scenes with a 64 KB buffer, and flushed and closed whenever anything
  else could look at it: Alankar is now faster than the C++ version.
