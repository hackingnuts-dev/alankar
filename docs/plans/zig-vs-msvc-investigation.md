# Alankar: Windows Zig/MinGW/UCRT vs MSVC performance and floating-point investigation

**Research reference date:** December 7, 2026  
**Repository:** https://github.com/lazyKode/alankar  
**Project licence:** Apache-2.0  
**Purpose:** Engineering research and an actionable investigation brief for Claude.

## 1. Context and original question

Alankar is a plain-English programming language that lowers to LLVM IR using llvmlite, emits native objects, and links Windows executables using Zig (LLD + MinGW-w64, UCRT) instead of Microsoft's link.exe. Small C bridge libraries are compiled as well. Compared with MSVC builds, reported benchmarks are 7–10% slower with Zig in a signals pillar containing many events, map lookups, document text processing, and cloud upload buffering. One robotics camera-maths program produced different floating-point output.

Investigate likely causes, checks, and fixes for malloc/heap differences, stdio and file I/O, zig cc optimization and safety defaults (UBSan, stack protector, frame pointers), missing LTO or linker dead-code elimination, CPU targeting, floating-point contraction and math-library differences, and Windows timing noise. Provide concrete compiler/linker flags and profiling tools.

**Evidence boundary:** The reported slowdowns are user observations, not independently reproduced measurements. The preceding research used upstream documentation and Zig 0.15.2 source. Alankar's current repository, build logs, installed versions, executable imports, assembly and benchmark data have not been audited. Treat every suspected root cause as a hypothesis until tested. The example flags below are version-dependent; preserve the project's existing target, UCRT selection, libraries, ABI and entry-point settings in all experiments.

## 2. Executive summary

The linker itself is unlikely to be the primary explanation for a broad runtime regression. The highest-value first step is to distinguish differences in Alankar-generated machine code from differences in C bridge code, CRT linkage, linker layout, and OS effects. Modern MSVC and MinGW-w64 can both use UCRT; do not assume MinGW has an inherently slower allocator. The camera-maths discrepancy is a separate correctness issue, with FMA, fast-math, ABI, formatting and libm as leading candidates.

| Priority | Hypothesis | Most useful first test | Likely affected workloads |
|---|---|---|---|
| 1 | C bridge optimization/safety flags differ | Dump effective driver flags, compare assembly | All, especially signals/maps |
| 2 | LLVM IR passes or CPU target differ | Hash native objects; compare IR, target CPU/features and hot assembly | Signals/maps, camera maths |
| 3 | CRT wrappers, allocator usage or extra allocations | Import tables and WPA heap/CPU traces | Signals/maps/documents/uploads |
| 4 | MinGW formatted I/O, buffering, locking | Compare formatter symbols and I/O calls | Documents/uploads |
| 5 | Windows benchmark noise | Randomized paired runs, CPU/wall time, local mock network | All, especially I/O |
| 6 | Missing LTO or section optimization | Inspect bitcode/native objects, link map, hot calls | Bridge-heavy code |
| 7 | Frame-pointer or stack-protector overhead | Change one setting at a time, inspect hot code | Small hot functions |
| 8 | FMA, math library, precision or ABI | Compare raw floating-point bits and intermediate results | Camera maths |

## 3. Establish a controlled baseline

Record exact toolchain versions (`zig version`, `zig env`, MSVC `cl /Bv`, llvmlite version and `llvm.llvm_version_info`), all effective compiler/linker arguments, target triple, target data layout, CPU/features, optimization pipeline, CRT linkage, input hashes, thread counts, and random seeds.

```powershell
Get-FileHash .\alankar-msvc.obj -Algorithm SHA256
Get-FileHash .\alankar-zig.obj -Algorithm SHA256
```

If possible, construct an A/B experiment using the same generated LLVM native object and compatible bridge objects with each linker. Check COFF ABI, object directives, import libraries, entry points and CRT ownership before cross-linking. An MSVC object compiled with `/GL` is not a portable LLVM LTO object. If the objects cannot be shared safely, document the reason and isolate the remaining variables with microbenchmarks.

If generated objects differ, compare their IR, target machine settings and disassembly before blaming the linker. If identical objects perform differently, examine C bridges, imports, link layout, runtime initialization and OS behavior.

## 4. malloc/heap: UCRT vs MinGW vs MSVC

Modern MSVC uses Universal CRT; MinGW-w64 can use the same UCRT. MinGW-w64's upstream defaults changed to UCRT in version 12, but Zig bundles its own toolchain configuration. Verify what the executable actually uses. API-set imports may resolve to `ucrtbase.dll`; a DLL name alone does not reveal the entire call path.

| Potential difference | Check | Fix or experiment |
|---|---|---|
| Legacy MSVCRT vs UCRT | Import tables and resolved runtime modules | Select the intended retail UCRT target |
| Debug heap vs retail | `ucrtbased.dll`, `_malloc_dbg`, debug CRT linkage | Match retail/release builds |
| Static vs dynamic CRT | Link map, imports, call stacks | Match linkage where practical |
| Extra allocation wrappers/copies | WPA CPU stacks, allocation call counts | Remove redundant wrappers/copies, batch operations |
| Different allocation sizes/frequency | WPR Heap Usage; instrument allocation sizes | Reserve map capacity, reuse event and document buffers |
| Heap contention | WPA thread waits, heap stacks | Pool or batch objects if measurements justify it |
| Cross-CRT allocation/free | Audit ownership across DLL/FFI boundaries | Free via the originating allocator; explicit ownership API |

```powershell
dumpbin /IMPORTS alankar-msvc.exe > msvc-imports.txt
dumpbin /IMPORTS alankar-zig.exe > zig-imports.txt
llvm-readobj --coff-imports alankar-msvc.exe
llvm-readobj --coff-imports alankar-zig.exe
```

Look for `ucrtbase.dll`, `ucrtbased.dll`, `msvcrt.dll`, API-set heap imports, `malloc`, `calloc`, `realloc`, `free`, `_aligned_malloc`, `_malloc_dbg`. Confirm loaded modules and resolved calls with a debugger/WPA. Inspect statically linked functions too; they may not appear in imports.

Microbenchmark sizes 32, 64, 256, 4096, and 65536 bytes; mixed lifetimes; realloc growth; and multithreaded allocation. Ensure the allocated data is used and operations are not optimized away. Match allocation counts and record bytes, wall time, CPU time and peak memory.

If allocation is a demonstrated hotspot, experiment with capacity reservation, reuse, object pools or the MIT-licensed mimalloc. A centralized `alankar_alloc`, `alankar_realloc`, `alankar_free` interface can enforce ownership. Do not change allocator as an unmeasured workaround.

Sources:
- Microsoft Universal CRT: https://learn.microsoft.com/en-us/cpp/porting/upgrade-your-code-to-the-universal-crt
- Microsoft CRT debug heap: https://learn.microsoft.com/en-us/cpp/c-runtime-library/crt-debug-heap-details
- MinGW-w64 project: https://www.mingw-w64.org/
- mimalloc: https://github.com/microsoft/mimalloc

## 5. MinGW stdio and Windows file I/O

MinGW-w64 headers can select compatibility formatting paths such as `__mingw_vfprintf` and `__mingw_vsnprintf`. These may differ from UCRT formatting in speed and behavior, depending on the installed headers, runtime, format specifiers and locale. Not all stdio calls necessarily differ.

| Cause | Check | Fix or experiment |
|---|---|---|
| MinGW formatting implementation | Symbols, disassembly, CPU stacks | A/B test the UCRT formatting route if available |
| Many small writes | WPA File I/O; Process Monitor | Batch writes; larger buffers |
| Stream locking | CPU stacks and lock contention | Exclusive stream ownership or externally synchronized non-locking APIs |
| Text-mode CRLF translation | Compare text and binary mode with appropriate inputs | Use `rb`/`wb` for byte-oriented files |
| Excessive flushes/open-close cycles | Count fflush, CreateFileW, write operations | Reduce unnecessary flushing/reopen; preserve durability requirements |
| Console rendering | Redirect to NUL or identical files | Separate console costs from processing |
| Buffer growth/copies | Profile memcpy/memmove/realloc | Reserve and reuse buffers |
| Disk/network variability | WPA Disk/File/Network I/O | Separate CPU processing from I/O; use local deterministic fixtures |

Diagnostic (preserve existing target options):

```powershell
zig cc -O2 -D__USE_MINGW_ANSI_STDIO=0 -c bridge.c -o bridge-ucrt.obj
zig cc -O2 -D__USE_MINGW_ANSI_STDIO=1 -c bridge.c -o bridge-mingw.obj
```

Verify the preprocessed headers and generated symbols actually switch implementations. Do not ship this switch without testing formatting specifiers, `long double`, locale, return values and error behavior. Some bundled header configurations may ignore or redefine the macro.

Test full buffering before any I/O on an opened stream:

```c
FILE *file = fopen(path, "wb");
if (!file) return -1;
if (setvbuf(file, NULL, _IOFBF, 256 * 1024) != 0) {
    fclose(file);
    return -1;
}
/* perform writes, check errors, and close */
```

Test 4 KiB, 16 KiB, 64 KiB, 256 KiB and 1 MiB buffers. `_fwrite_nolock()` is a possible experiment only when the stream is owned exclusively or correctly externally synchronized. For binary stdout use `_setmode(_fileno(stdout), _O_BINARY)` with `<fcntl.h>` and `<io.h>` as appropriate; do not change text semantics indiscriminately.

Sources:
- MinGW stdio header: https://github.com/mingw-w64/mingw-w64/blob/master/mingw-w64-headers/crt/stdio.h
- Microsoft setvbuf: https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/setvbuf
- Microsoft _fwrite_nolock: https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/fwrite-nolock
- Microsoft text/binary mode: https://learn.microsoft.com/en-us/cpp/c-runtime-library/text-and-binary-mode-file-i-o

## 6. zig cc defaults: optimization, UBSan, stack protector and frame pointers

The prior research examined **Zig 0.15.2**, not an unspecified latest Zig installation. In that source, the `zig cc` driver's optimization modes map to the following defaults (subject to explicit overrides and platform support):

| C compilation setting | Debug | ReleaseSafe | ReleaseFast | ReleaseSmall |
|---|---|---|---|---|
| Optimization | -O0 | -O2 | -O2 | -Os |
| C UBSan | Full | Trap | Off | Off |
| Stack protector | On where supported | On where supported | Off by default | Off by default |
| Frame pointer | Retained | Retained | Retained | Target-dependent |
| Stack checking | Enabled where supported | Enabled where supported | Normally disabled | Normally disabled |

A particularly important driver detail: Zig 0.15.2 maps `zig cc -O1`, `-O2`, and `-O3` into ReleaseFast configuration, which ordinarily supplies `-O2` to Clang. Verify the actual effective argument ordering and emitted code; do not assume `-O3` automatically means the same thing as standalone Clang `-O3`. Zig-native optimization modes and the `zig cc` interface are related but not identical configuration surfaces.

```powershell
zig version
zig env
zig cc -v -O3 -c bridge.c -o bridge.obj
zig cc -### -O3 -c bridge.c -o bridge.obj
zig cc -O3 -S bridge.c -o bridge.s
```

Verbose/dry-run support and forwarded options vary; inspect the compiler's actual output and disassembly if a flag is unavailable. For actual Clang -O3 comparisons, use a compatible standalone Clang as a controlled experiment if Zig cannot produce the intended level.

| Flag | Purpose | Production guidance |
|---|---|---|
| `-O2` / `-O3` | Optimized C code | Verify effective optimization |
| `-DNDEBUG` | Disable standard C assertions | Match equivalent release behavior |
| `-fno-sanitize=undefined` | Disable UBSan checks | Controlled A/B; keep separate sanitized testing |
| `-fsanitize=undefined` | Detect UB | Test/debug configuration |
| `-fomit-frame-pointer` | Reduce register pressure/prologue overhead | Benchmark and verify unwind/debug compatibility |
| `-fno-omit-frame-pointer` | Preserve frame pointer | Useful for diagnostic builds |
| `-fno-stack-protector` | Remove stack canaries | Diagnostic only; not recommended for untrusted production workloads |
| `-fstack-protector-strong` | Protect vulnerable functions | Prefer where supported; verify linking and runtime support |
| `-ffunction-sections -fdata-sections` | Enable finer-grained dead stripping | Test with linker GC |

Look for `__ubsan_handle_*`, trap instructions (`ud2` on x86), and extra overflow/alignment/null checks. Trap-based UBSan may not have handler symbols. Look for `__stack_chk_guard`, `__stack_chk_fail`, `__security_check_cookie` or relevant compiler-specific prologues. Absence of these exact symbols is not conclusive. Windows x64 unwind metadata generally allows unwinding without a conventional frame chain, but test profiler compatibility. Zig-specific C sanitizer options include `-fsanitize-c=trap`, `-fsanitize-c=full`, `-fno-sanitize-c` in relevant versions; confirm accepted syntax with the installed version.

Sources (pinned version):
- https://github.com/ziglang/zig/blob/0.15.2/src/main.zig
- https://github.com/ziglang/zig/blob/0.15.2/src/Compilation.zig
- https://github.com/ziglang/zig/blob/0.15.2/src/Package/Module.zig
- Clang options: https://clang.llvm.org/docs/ClangCommandLineReference.html
- Clang UBSan: https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html

## 7. LTO, /OPT:REF and linker optimization

| Optimization | MSVC | Clang/LLD/MinGW equivalent |
|---|---|---|
| Whole-program optimization | `/GL` | `-flto=full` |
| Link-time optimization | `/LTCG` | `-flto` |
| ThinLTO | No direct equivalent | `-flto=thin` |
| Function-level sections | `/Gy` | `-ffunction-sections` |
| Data-level sections | `/Gw` | `-fdata-sections` |
| Dead code elimination | `/OPT:REF` | `--gc-sections` (GNU-style), `/OPT:REF` (COFF lld-link) |
| Identical code folding | `/OPT:ICF` | `--icf=all` (where supported), `/OPT:ICF` (COFF lld-link) |

Bridge-only LTO experiment:

```powershell
zig cc -O2 -flto=thin -c bridge.c -o bridge.obj
zig cc -O2 -flto=thin -c runtime.c -o runtime.obj
zig cc -O2 -flto=thin alankar.obj bridge.obj runtime.obj -o alankar.exe
```

Section GC experiment:

```powershell
zig cc -O2 -ffunction-sections -fdata-sections -c bridge.c -o bridge.obj
zig cc -O2 alankar.obj bridge.obj -Wl,--gc-sections -o alankar.exe
```

**Important:** Zig parses linker options itself. Standalone LLD support does not guarantee support via `zig cc`. Check actual option handling, defaults and link results. Do not assume linker dead stripping is currently absent. Generate link maps where supported (MSVC `/MAP`; GNU-style `-Wl,-Map,output.map` if accepted; standalone COFF LLD `/MAP`). Check section sizes, live symbols, and actual hot code. ICF may change function address identity, which matters for callback identity in signals.

```powershell
llvm-size alankar-msvc.exe alankar-zig.exe
llvm-readobj --sections alankar-msvc.exe
llvm-readobj --sections alankar-zig.exe
```

**Critical architectural limitation:** `target_machine.emit_object(module)` yields native machine code; LTO cannot reconstruct the original IR to inline a C bridge into that already-emitted code. To enable cross-language LTO, emit compatible LLVM bitcode from llvmlite (`module.as_bitcode()`), compile bridge code to compatible LLVM bitcode, and use a tested LTO linker pipeline. Plain bitcode may lack ThinLTO summaries; start with full LTO or generate proper summaries. Match LLVM versions, IR features, target triple, data layout, calling conventions, runtime and symbol visibility. Consider compiling tiny bridge operations directly into Alankar IR where safe and appropriate. Do not assume whole-program LTO will work without validation.

Sources:
- LLVM ThinLTO: https://clang.llvm.org/docs/ThinLTO.html
- Microsoft /OPT: https://learn.microsoft.com/en-us/cpp/build/reference/opt-optimizations
- Microsoft /GL: https://learn.microsoft.com/en-us/cpp/build/reference/gl-whole-program-optimization
- Microsoft /LTCG: https://learn.microsoft.com/en-us/cpp/build/reference/ltcg-link-time-code-generation
- LLD MinGW options: https://github.com/llvm/llvm-project/blob/main/lld/MinGW/Options.td

## 8. CPU targeting and LLVM optimization

Target settings must match across generated Alankar code and C bridge objects. The flags used when linking native objects do not retroactively change their instruction selection.

| Target | Common Clang option | Notes |
|---|---|---|
| Portable x64 | `-march=x86-64` | Broad compatibility |
| x86-64-v2 | `-march=x86-64-v2` | Additional SSE features |
| x86-64-v3 | `-march=x86-64-v3` | AVX2, FMA and related features |
| x86-64-v4 | `-march=x86-64-v4` | AVX-512 feature group |
| Local CPU | `-march=native` | Benchmark on same host; not portable |

Zig-specific diagnostic examples (verify version):

```powershell
zig targets
zig cc -O2 -mcpu=baseline -c bridge.c -o bridge-baseline.obj
zig cc -O2 -mcpu=native -c bridge.c -o bridge-native.obj
```

llvmlite must be configured independently. Illustrative modern API, not a drop-in patch; `module` must be an existing `ModuleRef`. Use the project's actual Windows target triple (do not blindly use host triple for cross-compilation), and initialize all required targets for cross-compilation. Only use native CPU features when targeting the actual host architecture and a compatible ABI.

```python
from llvmlite import binding as llvm

llvm.initialize_native_target()
llvm.initialize_native_asmprinter()
triple = llvm.get_default_triple()  # host-native experiment only
cpu = llvm.get_host_cpu_name()
features = llvm.get_host_cpu_features().flatten()
target = llvm.Target.from_triple(triple)
tm = target.create_target_machine(cpu=cpu, features=features, opt=3)
module.triple = triple
module.data_layout = str(tm.target_data)
module.verify()
pto = llvm.create_pipeline_tuning_options(speed_level=3)
pto.loop_vectorization = True
pto.slp_vectorization = True
pto.loop_unrolling = True
pb = llvm.create_pass_builder(tm, pto)
mpm = pb.getModulePassManager()
mpm.run(module, pb)
module.verify()
object_code = tm.emit_object(module)
```

Target-machine `opt=3` is not a replacement for the IR optimization pipeline. Check installed llvmlite version (legacy pass-manager API removed in 0.45); use version-appropriate calls. Set data layout consistently before target-dependent IR construction/optimization, not just before emission. Compare optimized IR, assembly and hot functions. Inspect `ymm`, `vfmadd*`, vectorization, call density, stack spills and extra branches.

```powershell
llvm-objdump -d alankar-msvc.exe > msvc-asm.txt
llvm-objdump -d alankar-zig.exe > zig-asm.txt
```

Provide a portable baseline build and optional native/x86-64-v3 profile; never enable unsupported instructions for general distribution. For reproducible maths use a documented target and explicit floating-point policy.

Sources:
- https://llvmlite.readthedocs.io/en/latest/user-guide/binding/target-information.html
- https://llvmlite.readthedocs.io/en/latest/user-guide/binding/optimization-passes.html
- https://clang.llvm.org/docs/ClangCommandLineReference.html

## 9. Camera maths: FMA contraction and fast-math

Treat numerical correctness as a separate release gate from throughput. Modern MSVC (VS 2022 onward) defaults to `/fp:precise` with contraction disabled unless requested; older MSVC versions could contract in precise mode. Clang's default precise model allows contraction within an expression (`-ffp-contract=on`). Zig's effective Clang arguments and llvmlite-generated IR must be inspected independently.

A fused multiply-add rounds once, whereas a separate multiply then add rounds twice. For binary64, with round-to-nearest-even, a=1+2^-27, b=1-2^-27, c=-1, separate operations give 0.0, while the fused operation gives -2^-54 (~-5.551115123125783e-17). FMA is often more accurate, but not bitwise identical. Small differences can accumulate in camera transforms, calibration, normalization and iterative geometry.

| Cause | How to check | Fix |
|---|---|---|
| FMA contraction | Inspect `vfmadd*` instructions and compare intermediates | `-ffp-contract=off` on C; remove unintended LLVM contract/fast flags |
| Fast-math reassociation | Compare IR and arithmetic ordering | `-fno-fast-math`; ordinary IR without fast flags |
| Explicit FMA calls | Search `fma`, `llvm.fma`, `llvm.fmuladd` | Define whether fusion is part of language semantics |
| Different CPU features | Inspect target features, native vs baseline | Pin CPU and FP policy for reproducibility |
| FTZ/DAZ, rounding mode | Compare MXCSR, `fegetround()` on actual worker threads | Set/document a consistent FP environment |
| UB or ABI mismatch | Check types, padding, alignment, varargs, sanitizer tests | Fix correctness before tuning |

C bridge diagnostic flags:

```powershell
zig cc -O2 -fno-fast-math -ffp-contract=off -c camera_math.c -o camera_math.obj
zig cc -O2 -ffp-model=strict -ffp-contract=off -c camera_math.c -o camera_math-strict.obj
cl /O2 /fp:strict /c camera_math.c
```

An additional x86 diagnostic is `-mno-fma` if supported. This does not prohibit intentional `fma()` calls, which may use a library implementation. Confirm the accepted flags and actual code generation. Do not assume strict mode alone guarantees cross-toolchain bitwise equality.

Audit generated Alankar LLVM IR for `fast`, `contract`, `reassoc`, `afn`, `arcp`, `nsz`, `nnan`, `ninf`, as well as `llvm.fma`, `llvm.fmuladd`, and constrained floating-point intrinsics. Begin with ordinary operations:

```llvm
%product = fmul double %a, %b
%result = fadd double %product, %c
```

If the language promises dynamic rounding or exception semantics, use LLVM constrained FP intrinsics as appropriate. Also audit target-machine fusion options and optimized IR/assembly; flags on C bridges do not alter existing Alankar IR. Disable unsafe algebraic transformations for the reproducibility profile.

Sources:
- Clang floating-point behavior: https://clang.llvm.org/docs/UsersManual.html#controlling-floating-point-behavior
- MSVC /fp: https://learn.microsoft.com/en-us/cpp/build/reference/fp-specify-floating-point-behavior
- LLVM IR reference (fast math and constrained FP): https://llvm.org/docs/LangRef.html

## 10. libm, long double and output formatting

Both builds may use UCRT for common double-precision operations yet differ because of compiler builtins, compatibility wrappers, long-double implementations, intrinsics or formatting. Windows does not necessarily have a distinct Unix-style `libm` DLL.

| Function/category | Potential difference | Check/fix |
|---|---|---|
| sin/cos/tan, atan2, acos, asin | Algorithm, approximation and edge-case handling | Identify actual imported/static function; compare raw bits on fixed input vectors |
| pow/exp/log | Different approximation and rounding | Disable selected builtins in diagnostic build; use same implementation if needed |
| sqrt | Runtime call vs hardware instruction | Compare assembly and FP settings |
| fma | Hardware vs software fusion | Specify intentional fused semantics |
| sinf/cosf/sqrtf vs double variants | Intermediate precision | Define exact language precision and bridge types |
| long double functions | MSVC 64-bit double-equivalent vs common MinGW extended precision | Avoid long double in portable FFI; measure actual size and mantissa |
| printf/snprintf | Decimal conversion or locale | Compare raw bits before blaming arithmetic |

Check actual type widths and precision with both toolchains:

```c
#include <stdio.h>
#include <float.h>
int main(void) {
    printf("float: %zu, double: %zu, long double: %zu\n",
           sizeof(float), sizeof(double), sizeof(long double));
    printf("DBL_MANT_DIG: %d, LDBL_MANT_DIG: %d\n",
           DBL_MANT_DIG, LDBL_MANT_DIG);
    return 0;
}
```

Check actual floating-point control immediately before the numerical workload, on relevant worker threads (x86/x64 example):

```c
#include <stdio.h>
#include <fenv.h>
#include <xmmintrin.h>
void print_fp_environment(void) {
    printf("Rounding: %d, MXCSR: 0x%08X\n", fegetround(), _mm_getcsr());
}
```

Use round-to-nearest and consistent FTZ (bit 15)/DAZ (bit 6) policy for the comparison; disabling FTZ/DAZ is a useful IEEE-like baseline. If changing control registers, preserve unrelated bits and restore them when required. On 32-bit x86 also consider x87 precision/control settings.

Test selected builtin replacements:

```powershell
zig cc -O2 -fno-fast-math -ffp-contract=off -fno-builtin-sin -fno-builtin-cos -fno-builtin-pow -c camera_math.c -o camera_math.obj
```

`-fno-builtin` is a broader diagnostic only; it may slow down unrelated memcpy/memset operations. It does not guarantee identical library implementations.

Compare raw bits independently of printed decimal strings:

```c
#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <string.h>
void print_double_bits(double value) {
    uint64_t bits;
    memcpy(&bits, &value, sizeof(bits));
    printf("%.17g | 0x%016" PRIx64 "\n", value, bits);
}
```

Identical bits with different text indicate formatting. Small ULP differences suggest rounding or approximation; large differences at the first divergent operation warrant investigation of ABI, precision, uninitialized data, UB, input ordering or logic. Test NaN, infinity, signed zero, subnormals and domain boundaries. Use a high-precision reference where appropriate. Define absolute/relative and ULP tolerances as well as domain-specific camera metrics (pixel reprojection error, angular error, matrix orthogonality). Do not silently update golden outputs or increase tolerances merely to make tests pass. If exact cross-toolchain reproducibility is required for transcendental functions, evaluate a shared deterministic math implementation with an appropriate licence and validated accuracy.

Sources:
- MSVC data type ranges: https://learn.microsoft.com/en-us/cpp/cpp/data-type-ranges
- MSVC floating-point support: https://learn.microsoft.com/en-us/cpp/build/reference/fp-specify-floating-point-behavior
- Clang user manual: https://clang.llvm.org/docs/UsersManual.html
- MinGW-w64 source: https://github.com/mingw-w64/mingw-w64

## 11. Windows timing noise and benchmarking protocol

| Cause | Check | Mitigation |
|---|---|---|
| CPU frequency/power changes | WPA power/CPU data, clock monitoring | Stable power conditions, randomized alternating builds |
| Thermal throttling | CPU temperature/frequency | Cooldown, paired tests |
| P-core/E-core migration | WPA CPU usage and scheduling | Controlled affinity experiment; same core class |
| Defender scans/new executable startup | Process Monitor, ETW | Separate startup from steady state; do not disable security as a default |
| Background processes | WPA sampled and precise CPU usage | Minimize unrelated work |
| File caching | Cold/warm runs | Report separately |
| Network latency | Network I/O traces | Deterministic local mock server; separate live-network tests |
| Thread contention | WPA CPU Usage (Precise) | Match thread counts, inspect waits |
| Timer overhead | Empty-batch control | Time sufficiently large batches |
| Address layout/cache effects | Repeated launches | Report distributions, not one run |

Use QueryPerformanceCounter (QPC) for high-resolution wall-time intervals. Cache QueryPerformanceFrequency outside the timed loop. Example:

```c
#include <windows.h>
LARGE_INTEGER frequency, start, end;
QueryPerformanceFrequency(&frequency);
QueryPerformanceCounter(&start);
/* execute benchmark */
QueryPerformanceCounter(&end);
double ms = 1000.0 * (double)(end.QuadPart - start.QuadPart) /
            (double)frequency.QuadPart;
```

QPC does not require thread pinning for correctness. Affinity is a performance-control experiment. Also collect CPU time (`GetProcessTimes`), operation counts, and ETW/PMU counters. Use the same timer implementation, same measurement boundaries and same workload in both builds.

Suggested protocol: 5 warm-up runs; 30–50 measured samples per configuration; randomized or alternating MSVC/Zig order; preferably at least one second of steady-state computation per sample; identical inputs, random seeds, event counts, thread counts and output correctness checks. Report median, p95, dispersion and paired confidence interval for runtime ratios. Report startup, cold/warm I/O, CPU-only and end-to-end performance separately. Do not run instrumented heap traces as the primary latency benchmark because tracing can perturb timing.

Formula: slowdown (%) = 100 * (Zig median / MSVC median - 1).

Sources:
- Microsoft QPC: https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps
- GetProcessTimes: https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes
- Windows Performance Toolkit: https://learn.microsoft.com/en-us/windows-hardware/test/wpt/

## 12. Profiling tools and concrete commands

| Tool | Use | Official source |
|---|---|---|
| Windows Performance Recorder (WPR) | Record ETW traces | https://learn.microsoft.com/en-us/windows-hardware/test/wpt/introduction-to-wpr |
| Windows Performance Analyzer (WPA) | CPU stacks, thread waits, heap, disk/file/network I/O | https://learn.microsoft.com/en-us/windows-hardware/test/wpt/ |
| Xperf | Advanced ETW/PMU collection | https://learn.microsoft.com/en-us/windows-hardware/test/wpt/xperf-command-line-reference |
| PMU recording | Cycles, instructions, branch/cache events | https://learn.microsoft.com/en-us/windows-hardware/test/wpt/recording-pmu-events |
| Intel VTune | Hotspots and microarchitecture | https://www.intel.com/content/www/us/en/developer/tools/oneapi/vtune-profiler.html |
| AMD uProf | CPU profiling on supported AMD systems | https://www.amd.com/en/developer/uprof.html |
| Process Monitor | File/process activity | https://learn.microsoft.com/en-us/sysinternals/downloads/procmon |
| LLVM objdump | Disassembly | https://llvm.org/docs/CommandGuide/llvm-objdump.html |
| LLVM MCA | Static instruction throughput estimates | https://llvm.org/docs/CommandGuide/llvm-mca.html |
| DUMPBIN | Windows executable/object inspection | https://learn.microsoft.com/en-us/cpp/build/reference/dumpbin-reference |

Run WPR in an elevated PowerShell session with the Windows Performance Toolkit installed. Check available profiles first (`wpr -profiles`). Example CPU traces:

```powershell
wpr -start CPU -filemode
.\alankar-msvc.exe
wpr -stop msvc-trace.etl
wpr -start CPU -filemode
.\alankar-zig.exe
wpr -stop zig-trace.etl
wpa.exe msvc-trace.etl
wpa.exe zig-trace.etl
```

Use equivalent optimized builds with symbols. Confirm symbol resolution for the Zig build (CodeView/PDB if supported by the selected toolchain, or appropriate alternative). Use WPR GUI or custom WPR profiles for heap, disk/file I/O and networking. Enumerate available hardware counter sources:

```powershell
wpr -pmcsources
xperf -pmcsources
```

Use supported processor-specific events via a custom WPR profile, VTune or uProf. Hardware/OS/virtualization configurations can restrict PMU access. On Windows, Linux `perf` inside WSL is not a replacement for profiling native Windows executables.

| Measurement | Interpretation (hypothesis, not proof) |
|---|---|
| More retired instructions and proportionally more cycles | Extra checks or less efficient code |
| Similar instructions, higher cache miss rates | Memory layout/allocation/locality issue |
| Similar CPU time/cycles, longer wall time | Scheduling, waits, disk or network |
| More allocations | Runtime/data-structure behavior |
| More time in `__mingw_vfprintf` | Formatting implementation |
| More time in `RtlAllocateHeap` | Allocation path/contention |
| More branch mispredictions | Branch-heavy map or event dispatch |
| FMA in one binary only | Possible numeric contraction difference |

Collect retired instructions, cycles, IPC, branch mispredictions, cache misses, context switches, page faults, allocations/bytes and I/O calls as available. Normalize by operation count. Avoid overinterpreting sampling differences without confidence intervals and equivalent workloads.

## 13. Priorities by affected pillar

| Pillar | Inspect first | Candidate fix after confirmation |
|---|---|---|
| Signals/events | Dispatch calls, allocations, atomics, callbacks, branches | Reuse events, batch dispatch, inline hot bridges, reduce avoidable overhead |
| Maps | Hash implementation, collision/load factor, allocation, cache misses | Reserve capacity, improve locality, align CPU targets |
| Documents | malloc/realloc, memcpy, string conversion, formatting | Reuse buffers, batch I/O, verify formatter |
| Cloud upload buffering | Copies, buffer growth, locks, network waits | Preallocate, reuse buffers, mock network for CPU benchmarks |
| Robotics/camera | FMA, fast math, libm, FP environment, ABI | Explicit numerical semantics, shared math where necessary, regression tests |

Additional audit: MSVC vs MinGW atomic code generation and memory ordering; struct packing/padding/alignment; calling conventions and variadic arguments; long double; LLVM attributes (`noalias`, `readonly`, `nonnull`); random seeds and iteration order; signed overflow and undefined behavior; debug assertions with side effects; changes in algorithms or operation counts. Never assume equal benchmark output or behavior merely because the source looks similar.

## 14. Proposed compiler profiles (validate against installed version)

These are proposed C bridge flags, not verified complete commands for Alankar. Alankar-generated IR and machine-code optimization must be configured separately. Preserve existing target selection, CRT and linking settings.

### A. Debug / verification

```text
-O0 -g -fsanitize=undefined -fno-omit-frame-pointer
-fstack-protector-strong -fno-fast-math -ffp-contract=off
```

IR optimization: level 0 or 1. Consider other supported sanitizer configurations in separate correctness tests. Keep symbols and useful diagnostics.

### B. Optimized release

```text
-O2 -DNDEBUG -fno-sanitize=undefined -fomit-frame-pointer
-fstack-protector-strong -ffunction-sections -fdata-sections
-fno-fast-math -ffp-contract=off
```

IR optimization: level 3 as a candidate. Test `-fomit-frame-pointer` independently. Preserve needed language-level safety and runtime checks; compiler UBSan is not a substitute for language safety. Use portable CPU baseline by default; optional native target. Add LTO and section GC only after verifying support and measured value. Keep stack protection unless there is a documented, reviewed reason not to.

### C. Reproducible numerical computing

```text
-O2 -DNDEBUG -fno-fast-math -ffp-model=strict
-ffp-contract=off -fstack-protector-strong
```

LLVM IR: no unintended fast-math flags; explicit precision, rounding and contraction semantics; use constrained operations where required. Pin CPU policy, math implementation and environment. Strict settings are a reproducibility starting point, not a bitwise guarantee across libraries/toolchains.

## 15. Action plan and acceptance criteria for Claude

Use this section as an investigation brief, not as permission to claim unperformed tests. If you have repository and Windows build access, inspect the project before proposing patches. If access is unavailable, state exactly what evidence is missing and provide commands or scripts for the user to run.

- [ ] Identify and record exact versions and Windows compiler/linker invocation paths.
- [ ] Locate benchmark sources, build orchestration, llvmlite target/pass configuration, bridge flags and CRT selection.
- [ ] Reproduce both builds with matching inputs and a controlled benchmark protocol; preserve baseline artifacts/logs.
- [ ] Verify actual generated object identity or document why an identical-object link comparison is impossible.
- [ ] Inspect imports, resolved CRT functions, object directives, linker options and optimized IR/assembly.
- [ ] Measure C bridge optimization/sanitizer/frame-pointer effects one factor at a time; keep protections in production unless justified.
- [ ] Compare portable vs native CPU targeting in both llvmlite and the C compiler; validate on supported hosts.
- [ ] Profile CPU, allocation, formatting, file I/O, scheduling and networking for the affected pillars.
- [ ] Test LTO/section elimination only if supported and justified; check bitcode compatibility and callback identity.
- [ ] Find the first divergent floating-point intermediate; distinguish formatting from numeric divergence; audit FMA, precision, libm, ABI and FP environment.
- [ ] Make minimal, evidence-backed changes, with independent build options for safety, speed and reproducibility.
- [ ] Run all regression tests and pillar benchmarks; retain old/new results, variance and correctness evidence.
- [ ] Document final defaults, optional flags, supported targets and known limitations. Do not hide a failure by altering test expectations without justification.

**Deliverables requested from Claude:** (1) Root-cause report with file/line references and evidence, separating verified findings from hypotheses; (2) minimal patch or proposed changes with version-compatible flags; (3) reproducible benchmark and profiling scripts with documented usage; (4) before/after table by pillar including runtime statistics and correctness; (5) camera-maths explanation and regression tests; (6) remaining risks/uncertainties and rollback instructions. If any test cannot be run, mark it NOT RUN rather than reporting a pass.

**Success criteria:** Recover as much of the measured regression as is justified without sacrificing correctness, safety or portability. Aim for parity with the MSVC baseline within measured uncertainty, not a guaranteed 7–10% recovery. Establish a documented camera-maths numerical policy and validate it against appropriate reference data. Keep Zig as the default Windows toolchain unless controlled evidence supports a change.

## 16. Limitations and conclusion

This brief reproduces and organizes the prior research with source URLs and additional engineering safeguards. It does not assert that any specific issue is a confirmed Alankar bug. No repository files were modified, no Windows benchmark was run, and no toolchain options were tested in the project's environment. The research reference date is inherited from the earlier answer; the linked documentation was not re-fetched for this packaging task. Some sources are version-pinned, and others may change. Verify all options using the installed toolchain before applying them.

Primary conclusion: **Do not blame Zig or replace UCRT prematurely.** Establish controlled object/bridge/CRT comparisons first. Separately diagnose the camera numerical discrepancy. Optimize only after the evidence identifies the actual bottleneck.
