#!/bin/bash
# What the dev Ubuntu has for prebuilding the LibTorch bridge: libstdc++ headers, LibTorch's installs, and the
# highest GLIBCXX / GLIBC versions LibTorch and today's bridge ask for.
ls -d /usr/include/c++/* 2>/dev/null
ls -d "$HOME"/.alankar/libtorch* "$HOME"/.alankar/ai* 2>/dev/null
for lib in $(ls -d "$HOME"/.alankar/libtorch*/lib/libtorch_cpu.so "$HOME"/.alankar/*/libtorch/lib/libtorch_cpu.so 2>/dev/null); do
    echo "$lib: $(objdump -T "$lib" | grep -o 'GLIBCXX_[0-9.]*' | sort -uV | tail -1) $(objdump -T "$lib" | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1)"
done
for b in $(find "$HOME/.alankar/cache" -name libalankar_torch.so 2>/dev/null | head -3); do
    echo "$b: $(objdump -T "$b" | grep -o 'GLIBCXX_[0-9.]*' | sort -uV | tail -1) $(objdump -T "$b" | grep -o 'CXXABI_[0-9.]*' | sort -uV | tail -1) $(objdump -T "$b" | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1)"
done
echo "this libstdc++: $(objdump -T /usr/lib/x86_64-linux-gnu/libstdc++.so.6 | grep -o 'GLIBCXX_[0-9.]*' | sort -uV | tail -1)"
apt-cache policy libstdc++-13-dev libstdc++-14-dev 2>/dev/null | grep -E "^libstd|Installed|Candidate"
