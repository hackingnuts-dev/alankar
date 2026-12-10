#!/bin/bash
ls -la /usr/lib/wsl/lib/ 2>/dev/null | grep -E "libcuda\.so|libnvidia-ml" | head -4
timeout 30 /usr/lib/wsl/lib/nvidia-smi --query-gpu=name,driver_version,memory.total,compute_cap --format=csv < /dev/null 2>&1
timeout 30 /usr/lib/wsl/lib/nvidia-smi < /dev/null 2>&1 | grep -o "CUDA Version: [0-9.]*"
df -h ~ | tail -1
