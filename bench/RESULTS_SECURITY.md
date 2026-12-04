# Security speed test: Alankar and C++

Security speed test on Intel(R) Core(TM) Ultra 9 275HX, Windows 11: what one of each kind of secret work costs, the fastest of 5 runs for each; C++ (cl /O2) calls the same library, libsodium, directly.

| Work                 | Alankar      | C++          | Alankar / C++ |
| ---                  | ---:         | ---:         | ---:          |
| SHA-256 of 16 MB     |   38.9718 ms |   39.1711 ms |          0.99 |
| encrypt 16 MB        |   60.1862 ms |   60.7245 ms |          0.99 |
| decrypt 16 MB        |   61.4945 ms |   62.6306 ms |          0.98 |
| sign 16 MB           |   26.8348 ms |   26.8562 ms |          1.00 |
| check its signature  |   26.8011 ms |   26.8466 ms |          1.00 |
| protect a password   |   37.2363 ms |   36.2632 ms |          1.03 |
| a new key pair       |    0.0370 ms |    0.0403 ms |          0.92 |
| a random key         |    0.0001 ms |    0.0001 ms |          0.97 |
| one of each          |   251.562 ms |   252.533 ms |          1.00 |

One of every kind takes Alankar 1.00 times as long as C++ (the target is within 1.10: met).
Both did the same work: the same SHA-256 of the file, a decrypted copy that is the file exactly, a signature that checks out and a password that matches.
