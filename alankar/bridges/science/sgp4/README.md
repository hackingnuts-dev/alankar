# SGP4

`SGP4.cpp` and `SGP4.h` are David Vallado's reference implementation of the SGP4/SDP4 satellite orbit model
(the 2020 version: "Revisiting Spacetrack Report #3", Vallado, Crawford, Hujsak and Kelso, AIAA 2006-6753),
unchanged, as distributed in Brandon Rhodes' python-sgp4 package, release 2.27 (MIT licence, see `LICENSE`):

    https://files.pythonhosted.org/packages/source/s/sgp4/sgp4-2.27.tar.gz
    SHA-256 06d37247c6985739b707b8b39b6b83e06e8af783b2531e31965501ba983985f9

The same release's verification data, `SGP4-VER.TLE` and `tcppver.out` (Vallado's published test cases and the
positions his code gives for them), are in `tests/science/`, where `tests/test_science.py` checks Alankar's answers
against them.
