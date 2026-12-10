# Five demos

Five things Alankar builds, each in under 50 lines. `alankar demos` builds and runs them all, in a folder of its
own (`~/.alankar/demos`), and says what each did; `alankar demos --only speed` runs one.

| Demo | What it does | Needs |
|---|---|---|
| [desktop_app.alk](desktop_app.alk) | A window that splits a bill between friends, with a tip | nothing more |
| [gpu_ai.alk](gpu_ai.alk) | A neural network learns to read handwritten digits, on the graphics card if there is an NVIDIA one | `alankar install ai` |
| [website/](website) | A guestbook website that keeps what visitors write, made safe to show | nothing more |
| [speed/](speed) | Counting primes, in Alankar and in C++ (`speed.cpp`, the same steps), timed and drawn as a chart | nothing more |
| [model_3d.alk](model_3d.alk) | A phone stand, checked for 3D printing and saved as STL, 3MF and STEP | Windows: nothing more; Linux: `alankar install design` |

`alankar demos` never downloads anything: a demo whose pillar isn't installed is skipped, with the command that
installs it (which says the size and licence, and asks first).

The speed demo times one task on your computer, the fastest of three runs each. The C++ is built by clang++
`-O3 -march=native` (the clang that comes with Zig), and Alankar is optimised for your computer too. `alankar
bench` times six tasks against two C++ compilers.

Run any one yourself: `alankar run desktop_app.alk`, `alankar run website/website.alk` (then open
http://localhost:8000), and so on.
