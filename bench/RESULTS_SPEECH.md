# Speech and language speed test: Alankar and C++

Speech and language speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with speech costs, the fastest of 3 runs for each; C++ (cl /O2) uses the same methods, libraries and models. Speech is heard on the graphics card; translating runs on the processor (ONNX Runtime), and reading aloud is Windows' own voice.

| Work                    | Alankar      | C++          | Alankar / C++ |
| ---                     | ---:         | ---:         | ---:          |
| hear 11 s of speech     |   372.846 ms |   368.241 ms |          1.01 |
| translate into Hindi    |   282.060 ms |   256.433 ms |          1.10 |
| translate into English  |   128.686 ms |   124.587 ms |          1.03 |
| read a sentence aloud   |    21.353 ms |    21.527 ms |          0.99 |
| find the command        |     0.003 ms |     0.007 ms |          0.46 |
| one of each             |   804.947 ms |   770.795 ms |          1.04 |

One of every kind takes Alankar 1.04 times as long as C++ (the target is within 1.10: met).

Hearing the same 11 seconds on the processor instead:

| Hearing                 | Alankar      | C++          |
| ---                     | ---:         | ---:         |
| on the graphics card    |     372.8 ms |     368.2 ms |
| on the processor        |    4926.3 ms |    4946.4 ms |

The graphics card hears it 13.2 times as fast as the processor (in Alankar; 13.4 times in C++).

Both found the same: heard "And so, my fellow Americans, ask not what your country can do for you, ask what you can do for your country."; translated into "मौसम आज बहुत अच्छा है. मैं कल सुबह स्टेशन में आप मिलेंगे." and back into "Remind me of buying milk."; read aloud in 2.1 seconds; the command was "lights off". The processor heard the same words as the card.
