# Web speed test: Alankar and C++

Web speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: the booking website (examples/booking) in Alankar and in C++ (bench/booking.cpp, cl /O2), on 127.0.0.1, with 200 bookings kept; bench/load.c asks one address over 32 connections at once (each kept open) for 5 seconds; the best of 3 runs each.

| Address | What answering it takes | Alankar, a second | C++, a second | Alankar / C++ | Alankar 99% within | C++ 99% within |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `/list` | every booking, read from the file, sorted by night, as lines of text | 12,476 | 9,077 | 1.37 | 3.42 ms | 4.47 ms |
| `/bookings` | the same, as JSON | 10,942 | 9,375 | 1.17 | 4.00 ms | 4.35 ms |
| `/all` | the same, filled into the page all.html (each value made safe) | 6,688 | 5,393 | 1.24 | 7.07 ms | 8.53 ms |
| `/` | the page's index.html, a file from the folder (answered on the connection's own thread) | 18,719 | 18,696 | 1.00 | 2.00 ms | 2.00 ms |

Both gave the same answers, byte for byte, to the same 18 requests (bookings made, refused and cancelled) and to every address above, before they were timed.
Alankar answers 1.00 times as many requests a second as C++ at its lowest (the target is at least 0.91: met).
No request went wrong.
