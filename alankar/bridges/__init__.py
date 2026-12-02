"""Bridges: ways for an Alankar program to use work written in other languages.

    python.py         the Python bridge: any Python library, through plain-English wrappers (at Python speed)
    python_bridge.c   the small piece of C built into a program that uses it
    build.py          builds such pieces once with Microsoft's compiler, and keeps them for next time

    torch/            the AI pillar's bridge to LibTorch (PyTorch's C++ core), with no Python in it
"""
