# Web speed test: Alankar and C++

Web speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: the booking website (examples/booking) in Alankar and in C++ (bench/booking.cpp, cl /O2, and clang++ -O3 -march=native -std=c++17), on 127.0.0.1, with 200 bookings kept; bench/load.c asks one address over 32 connections at once (each kept open) for 5 seconds; the best of 3 runs each.

| Address | What answering it takes | Alankar, a second | MSVC C++, a second | clang C++, a second | Alankar / MSVC | Alankar / clang | Alankar 99% within | MSVC 99% within | clang 99% within |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `/list` | every booking, read from the file, sorted by night, as lines of text | 12,684 | 9,395 | 8,788 | 1.35 | 1.44 | 3.88 ms | 4.73 ms | 5.04 ms |
| `/bookings` | the same, as JSON | 11,093 | 9,546 | 8,738 | 1.16 | 1.27 | 4.39 ms | 5.26 ms | 5.12 ms |
| `/all` | the same, filled into the page all.html (each value made safe) | 6,988 | 5,809 | 5,419 | 1.20 | 1.29 | 6.20 ms | 6.87 ms | 7.84 ms |
| `/` | the page's index.html, a file from the folder (answered on the connection's own thread) | 18,872 | 18,986 | 18,952 | 0.99 | 1.00 | 1.96 ms | 1.93 ms | 1.94 ms |

All gave the same answers, byte for byte, to the same 18 requests (bookings made, refused and cancelled) and to every address above, before they were timed.
Against Microsoft C++ (cl /O2), Alankar answers 0.99 times as many requests a second at its lowest (the target is at least 0.91: met).
Against clang C++ (-O3 -march=native -std=c++17), Alankar answers 1.00 times as many requests a second at its lowest (the target is at least 0.91: met).
No request went wrong.
