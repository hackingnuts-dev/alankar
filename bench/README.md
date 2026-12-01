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

`simulate_planets.alk` is the classic n-body test. Alankar can't change one record inside a list, so each planet
is a record of its own and the ten pairs are written out; the file was made by a short script for that reason.

## What the first results say (no optimising yet)

- **Finding primes, simulating planets, processing text:** within the 10% target (planets and primes slightly
  faster than C++).
- **Sorting a million numbers (+32%):** Alankar sorts with the C library's `qsort`, which calls a comparing
  function through a pointer for every comparison; C++'s `std::sort` has the comparison built in.
- **Multiplying matrices (+18%):** every `item k of row` is a call that checks the position is inside the list;
  C++'s `row[k]` checks nothing, and its inner loop can be vectorised.
- **Reading and writing files:** at first about 370 times slower, because `add ... to the end of the file` opened
  the file, added one line and closed it again, a hundred thousand times (C++ written that way took as long).
  Now the file is kept open behind the scenes with a 64 KB buffer, and flushed and closed whenever anything
  else could look at it: Alankar is now faster than the C++ version.
