#!/bin/bash
mkdir -p ~/cuda-dl-scripts && cp /mnt/c/dev/alankar/bench/scripts/runs/cuda_download.py ~/cuda-dl-scripts/
cd ~ && timeout 5400 ~/.venvs/alankar/bin/python -I ~/cuda-dl-scripts/cuda_download.py /mnt/c/dev/alankar/bench/scripts/runs/cuda_pins.json < /dev/null > /mnt/c/dev/alankar/bench/scripts/runs/linux/cuda_dl.txt 2>&1
echo "exit $?" >> /mnt/c/dev/alankar/bench/scripts/runs/linux/cuda_dl.txt
