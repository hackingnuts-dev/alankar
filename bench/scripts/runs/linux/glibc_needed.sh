#!/bin/bash
# The newest glibc symbol version each ELF file in the Linux release needs, highest first: the release's real
# minimum glibc (files Alankar only uses for some pillars are shown by name).
R="$HOME/alankar-release/linux"
find "$R" -type f \( -name "*.so*" -o -perm -u+x \) -print0 |
while IFS= read -r -d '' f; do
    head -c 4 "$f" 2>/dev/null | grep -q $'\x7fELF' || continue
    v=$(objdump -T "$f" 2>/dev/null | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1)
    [ -n "$v" ] && echo "$v ${f#$R/}"
done | sort -rV | head -8
