/* What a C object made by Microsoft's compiler may ask of Microsoft's C runtime that MinGW-w64's doesn't have,
   for a program linked by Zig (zig_windows.py). Linked into every Windows program; the linker keeps only what is
   used.

   _fltused: Microsoft's compiler marks every object that uses floating-point numbers by asking for this symbol
   (its C runtime then sets up printf's floating-point part). MinGW's C runtime needs no such setting up. */

int _fltused = 0x9875;
