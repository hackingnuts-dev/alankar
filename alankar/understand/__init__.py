"""Understanding your own programs (the security and encryption pillar's tools): what is in a Windows program you
built, read from the program alone, without its source.

    alankar functions app.exe          every function in it: where it is, how big, what it calls
    alankar instructions app.exe       its machine instructions (one function, or all), with names and text shown
    alankar outline app.exe            a plain-English outline of what it does

    program.py       reading the program file: its parts (sections), what it uses from Windows (imports), where its
                     functions are (the exception tables every 64-bit Windows program has), its version information
    machine.py       its machine instructions, through Microsoft's own disassembler (dumpbin, which comes with the
                     Build Tools Alankar already needs), and the functions they make up
    outline.py       the plain-English outline

The boundary (from the plan): these tools are for software you own or have permission to examine. They read a
program and never change it. A program Alankar built says so in its version information, and is examined freely;
any other needs '--mine' (you saying it is yours, or that you may examine it). A program that is packed or
protected (its code hidden until it runs) is refused, even with '--mine': Alankar doesn't take protections apart.
"""
