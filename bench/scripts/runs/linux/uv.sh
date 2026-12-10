#!/bin/bash
set -euo pipefail
want=f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9
work=$(mktemp -d)
cd "$work"
curl -fsSL -o uv.tar.gz https://github.com/astral-sh/uv/releases/download/0.13.13/uv-x86_64-unknown-linux-gnu.tar.gz
curl -fsSL -o uv.sha256 https://github.com/astral-sh/uv/releases/download/0.13.13/uv-x86_64-unknown-linux-gnu.tar.gz.sha256
got=$(sha256sum uv.tar.gz | cut -d' ' -f1)
echo "got  $got"; echo "want $want"; echo "file $(cut -d' ' -f1 uv.sha256)"
[ "$got" = "$want" ] && [ "$got" = "$(cut -d' ' -f1 uv.sha256)" ] || { echo "SHA-256 MISMATCH"; exit 1; }
tar -xzf uv.tar.gz
mkdir -p ~/.local/bin
install -m 755 uv-x86_64-unknown-linux-gnu/uv uv-x86_64-unknown-linux-gnu/uvx ~/.local/bin/
cd ~; rm -rf "${work:?}"
~/.local/bin/uv --version
