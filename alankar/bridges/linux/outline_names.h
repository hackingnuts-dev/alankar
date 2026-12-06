/* What 'alankar outline' needs to read a program built for Linux: a small table, in its own section (.alankar),
   naming the functions of Alankar's runtime that the program calls (Windows' names, as windows_api.c has them, and
   the bridges' own), where the program's own steps start (main), and which Alankar made it.

   A program for Windows names the Windows functions it uses in its imports, and says it was made with Alankar in
   its version information; a program for Linux is one file with nothing imported (or only Linux's own libraries)
   and no symbols, so it says the same things here. The table is a few hundred bytes; it changes nothing the
   program does. (alankar/understand/program.py reads it.)

   Alankar's own code (MIT, like Alankar). */

#ifndef ALANKAR_OUTLINE_NAMES_H
#define ALANKAR_OUTLINE_NAMES_H

typedef struct {
    const char *name;
    const void *address;
} AlankarName;

#define ALANKAR_NAME_AS(id, name, what) \
    __attribute__((used, section(".alankar"), aligned(16))) \
    static AlankarName alankar_name_##id = {name, (const void *)(what)};
#define ALANKAR_NAME(function) ALANKAR_NAME_AS(function, #function, function)

#endif
