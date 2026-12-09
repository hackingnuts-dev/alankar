# Other people's software in Alankar's releases

Alankar itself is under the Apache License 2.0 (`LICENSE`, `NOTICE`). A release also carries the software below,
each piece under its own licence, which is not changed by Alankar's. Each piece's own licence text goes with it in
the release (the folder is given for each). What Alankar downloads only when asked (`alankar install ...`) isn't
listed here: each of those is pinned, with its licence, in `alankar/toolchain/*.toml`, and described in
`docs/*-licences.md`.

Nothing in a release is under the GPL or the AGPL. OpenCASCADE is under the LGPL 2.1 (with Open CASCADE's
exception), as separate DLLs that can be replaced.

## Both releases (Windows and Linux)

| What | Version | Licence | Its licence text in the release |
|---|---|---|---|
| Python | 3.14 (Windows: python.org's embeddable package; Linux: python-build-standalone) | PSF License 2.0; Linux's build also carries OpenSSL (Apache 2.0), libffi (MIT), SQLite (public domain), and others, all permissive | `python/LICENSE.txt` (Windows), `python/lib/python3.14/LICENSE.txt` (Linux) |
| llvmlite (with LLVM) | 0.50.0 | BSD 2-Clause; LLVM: Apache 2.0 with LLVM exception | `llvmlite-0.50.0.dist-info/licenses/` |
| Capstone (the disassembler `alankar instructions` and `outline` read programs with) | 5.0.9 | BSD 3-Clause, Copyright (c) 2013, COSEINC | `capstone-5.0.9.dist-info/LICENSE.TXT` |
| Zig (ziglang) | 0.17.1 | MIT (Expat); the C library headers and sources it carries keep their own licences (`ziglang/lib/libc/glibc/LICENSES`, ...) | `ziglang/LICENSE` |
| pygls | 2.1.1 | Apache 2.0 | `pygls-2.1.1.dist-info/licenses/` |
| lsprotocol | 2025.0.0 | MIT | `lsprotocol-2025.0.0.dist-info/licenses/` |
| cattrs | 26.2.1 | MIT | `cattrs-26.2.1.dist-info/licenses/` |
| attrs | 26.1.0 | MIT | `attrs-26.1.0.dist-info/licenses/` |
| typing-extensions | 4.16.0 | PSF License 2.0 | `typing_extensions-4.16.0.dist-info/licenses/` |
| mcp (the official MCP Python SDK, for `alankar mcp`) | 2.3.0 | MIT | `mcp-2.3.0.dist-info/licenses/` |
| mcp-types | 2.3.0 | MIT | `mcp_types-2.3.0.dist-info/licenses/` |
| anyio | 4.16.0 | MIT | `anyio-4.16.0.dist-info/licenses/` |
| pydantic | 2.14.4 | MIT | `pydantic-2.14.4.dist-info/licenses/` |
| pydantic-core | 2.50.5 | MIT | `pydantic_core-2.50.5.dist-info/licenses/` |
| annotated-types | 0.8.0 | MIT | `annotated_types-0.8.0.dist-info/licenses/` |
| typing-inspection | 0.4.5 | MIT | `typing_inspection-0.4.5.dist-info/licenses/` |
| starlette | 1.10.0 | BSD 3-Clause | `starlette-1.10.0.dist-info/licenses/` |
| uvicorn | 0.56.0 | BSD 3-Clause | `uvicorn-0.56.0.dist-info/licenses/` |
| sse-starlette | 3.7.1 | BSD 3-Clause | `sse_starlette-3.7.1.dist-info/licenses/` |
| click | 8.5.1 | BSD 3-Clause | `click-8.5.1.dist-info/licenses/` |
| httpx2 | 2.18.1 | BSD 3-Clause | `httpx2-2.18.1.dist-info/licenses/` |
| httpcore2 | 2.18.1 | BSD 3-Clause | `httpcore2-2.18.1.dist-info/licenses/` |
| h11 | 0.16.0 | MIT | `h11-0.16.0.dist-info/licenses/` |
| idna | 3.21 | BSD 3-Clause | `idna-3.21.dist-info/licenses/` |
| truststore | 0.10.5 | MIT | `truststore-0.10.5.dist-info/licenses/` |
| jsonschema | 4.26.0 | MIT | `jsonschema-4.26.0.dist-info/licenses/` |
| jsonschema-specifications | 2025.9.1 | MIT | `jsonschema_specifications-2025.9.1.dist-info/licenses/` |
| referencing | 0.37.0 | MIT | `referencing-0.37.0.dist-info/licenses/` |
| rpds-py | 2026.9.1 | MIT | `rpds_py-2026.9.1.dist-info/licenses/` |
| PyJWT | 2.15.1 | MIT | `pyjwt-2.15.1.dist-info/licenses/` |
| python-multipart | 0.0.34 | Apache 2.0 | `python_multipart-0.0.34.dist-info/licenses/` |
| cryptography (its wheel carries OpenSSL, Apache 2.0) | 51.0.1 | Apache 2.0 (or BSD 3-Clause, as you choose) | `cryptography-51.0.1.dist-info/licenses/` |
| cffi | 2.1.1 | MIT No Attribution (MIT-0) | `cffi-2.1.1.dist-info/licenses/` |
| pycparser | 3.12 | BSD 3-Clause | `pycparser-3.12.dist-info/licenses/` |
| opentelemetry-api | 1.46.1 | Apache 2.0 | `opentelemetry_api-1.46.1.dist-info/licenses/` |
| SGP4 (in Alankar's source) | as in python-sgp4 2.27 | MIT | `alankar/bridges/science/sgp4/LICENSE` |
| libsodium, in Alankar's signature check (`alankar_signatures.dll`, `libalankar_signatures.so`: packs and `alankar upgrade` check signatures with it), built by Zig from its pinned source | 1.0.22 | ISC | `LICENSE-libsodium`, beside the library in `alankar/bridges/prebuilt/signatures-*` (Windows) or `alankar/bridges/prebuilt-linux/signatures-*` (Linux) |

(The `.dist-info` folders are in the release's Python packages folder: `python/Lib/site-packages` on Windows,
`python/lib/python3.14/site-packages` on Linux.)

The Windows release's Python packages also hold pywin32, which the MCP Python SDK uses on Windows only:

| What | Version | Licence | Its licence text in the release |
|---|---|---|---|
| pywin32 | 312 | PSF License 2.0 | `pywin32-312.dist-info/licenses/` |

## The Windows release

Built by Microsoft's compiler when the release is made, so a person's computer needs no Build Tools. All of it is
in `python/Lib/site-packages/alankar/bridges/prebuilt/`:

| What | Version | Licence | Its licence text |
|---|---|---|---|
| OpenCASCADE Technology (the design and 3D pillar): the DLLs the bridge needs, built from OCCT's pinned source (`alankar/toolchain/design.toml`), unchanged | 8.0.2 | LGPL 2.1 with Open CASCADE's exception | `design-occt-8.0.2-*/LICENSE_LGPL_21.txt` and `OCCT_LGPL_EXCEPTION.txt` |
| whisper.cpp and ggml (hearing speech): `whisper.dll`, ggml's DLLs for the processor and, through Vulkan, graphics cards, built from the pinned source (`alankar/toolchain/speech.toml`) | 1.9.6 | MIT, Copyright (c) 2023-2026 The ggml authors | `whisper-1.9.6-vulkan-*/LICENSE` |
| The Vulkan headers, used to build ggml's Vulkan DLL (from the LunarG Vulkan SDK 1.4.363.1; the program uses the `vulkan-1.dll` that comes with the graphics driver) | 1.4.363 | Apache 2.0 | (headers only: nothing of the SDK is shipped) |
| Microsoft's C++ runtime: the DLLs of `Microsoft.VC143.CRT` (`msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `concrt140.dll`, ...), unchanged | 14.44.35112 | Microsoft's Distributable Code terms (below) | this file |
| Alankar's bridge to LibTorch (`alankar_torch.dll`) and its two tools | Alankar's own | Apache 2.0 | (LibTorch itself, BSD 3-Clause, is downloaded by `alankar install ai`) |

The embeddable Python also carries its own copy of `vcruntime140.dll` and `vcruntime140_1.dll`, which python.org
ships under the same Microsoft terms.

### Microsoft's C++ runtime: the terms it is passed on under

The runtime DLLs come, unchanged, from the Build Tools' `VC\Redist\MSVC\14.44.35112\x64\Microsoft.VC143.CRT`
folder. Microsoft's list of the files a program may carry with it, "Distributable Code Files for Visual Studio
2022" (https://learn.microsoft.com/visualstudio/releases/2022/redistribution, the page `https://aka.ms/vs/17/redist.txt`
points to; updated 11 September 2025), says, under "Visual C++ Runtime Files":

> Subject to the License Terms for the software, you may copy and distribute with your program any of the files
> within the following folder and its subfolders except as noted below. You may not modify these files.
>
> - [VisualStudioFolder]\VC\redist

and excludes only the `debug_nonredist` folders (none of whose files Alankar ships). The same page says that this
list is the one the "Distributable Code" section of the Visual Studio 2022 licence refers to, and that "If you have
a validly licensed copy of such software, you may copy and distribute with your program the unmodified form of the
files listed below, subject to the License Terms for the software."

So:

- The files are passed on unmodified, only as part of Alankar (and, by `alankar build`, of the programs it makes,
  next to the program that needs them).
- Microsoft keeps its rights in them. They are not under Alankar's Apache License, and nothing in Alankar's licence
  applies to them.
- Whoever passes them on (Alankar's release, or a person sharing a program Alankar built) does so under Microsoft's
  terms: not modifying them, not using Microsoft's names or marks to suggest an endorsement, and keeping them
  subject to those terms.
- The computer that makes a release must hold a valid Visual Studio 2022 licence that includes those terms.

## The Linux release

Built with Zig when the release is made, so a person's computer needs no -dev packages. All of it is in
`python/lib/python3.14/site-packages/alankar/bridges/prebuilt-linux/`:

| What | Version | Licence | Its licence text |
|---|---|---|---|
| raylib (games, the design window, the simulation), built from its pinned source | as in `alankar/toolchain/games.toml` | zlib | `raylib-LICENSE.txt` |
| Alankar's bridges to Linux's own libraries (GTK 4, cairo, PulseAudio, CUPS, ICU, ...): Alankar's code, built against those libraries' headers; the libraries themselves are Linux's, loaded when a program first uses them, never shipped | Alankar's own | Apache 2.0 | |
| Alankar's bridge to LibTorch, built against libstdc++'s headers | Alankar's own | Apache 2.0; libstdc++: GPL 3 with the GCC Runtime Library Exception, which allows this | |
