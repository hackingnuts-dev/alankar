# Documents and print speed test: Alankar and C++

Documents and print speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with documents costs, the fastest of 3 runs for each. The PDF writer is Alankar's own C, so C++ (cl /O2) calls the same C functions with the same values, and reads with the same PDFium: the difference is what the Alankar language adds around the work.

| Work                      | Alankar      | C++          | Alankar / C++ |
| ---                       | ---:         | ---:         | ---:          |
| make and save a report    |     8.279 ms |     8.196 ms |          1.01 |
| make and save 63 labels   |     4.226 ms |     4.349 ms |          0.97 |
| read a report's text      |     3.588 ms |     3.512 ms |          1.02 |
| one of each               |    16.093 ms |    16.057 ms |          1.00 |

One of every kind takes Alankar 1.00 times as long as C++ (the target is within 1.10: met).

Both made the same: a report of 7 pages with 5136 characters of text, and 3 sheets of labels with 2305 characters.
