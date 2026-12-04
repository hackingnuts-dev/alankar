# Signals speed test: Alankar and C++

Signals speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of work with sounds costs, the fastest of 5 runs for each; C++ (cl /O2) uses the same methods, and the same model (BirdNET+ V3.0, powered by BirdNET) through the same ONNX Runtime.

| Work                   | Alankar      | C++          | Alankar / C++ |
| ---                    | ---:         | ---:         | ---:          |
| read a minute's WAV    |     3.930 ms |     5.703 ms |          0.69 |
| make a minute's tone   |    10.578 ms |    10.194 ms |          1.04 |
| strongest frequency    |    52.225 ms |    47.448 ms |          1.10 |
| events in a minute     |    16.013 ms |    14.938 ms |          1.07 |
| save a minute's WAV    |     4.745 ms |     4.926 ms |          0.96 |
| name 30 s of sounds    |    94.724 ms |    93.575 ms |          1.01 |
| one of each            |   182.214 ms |   176.783 ms |          1.03 |

One of every kind takes Alankar 1.03 times as long as C++ (the target is within 1.10: met).
Both found the same: the strongest frequency (534.4 hertz), 65 events (the first at 0.5 seconds), and 3 sounds named in the first half minute (the first: European Fire-Bellied Toad).
