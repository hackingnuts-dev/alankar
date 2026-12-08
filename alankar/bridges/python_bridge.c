/* Alankar's Python bridge: the piece of C built into a program that uses a Python function.

   Python is loaded the first time it is needed, from python3.dll: the "stable ABI", whose functions are the
   same for every Python from 3.10 on, so a program keeps working when Python is updated. Each call holds
   Python's lock (the GIL) only while it runs, so the program's threads can each use Python in turn.

   Values cross the bridge as 8-byte slots, the way Alankar keeps list items: a whole number, a decimal
   number's bits, a pointer to text (UTF-8, ending in 0), 0 or 1 for yes or no, a pointer to a list
   ({length, capacity, items}), or a Python object of its own ("a Python value"). Everything made for the
   program is made with the program's own memory function (alloc), so the program can keep it, grow it and
   let it go exactly as it does its own values. See alankar/bridges/python.py.

   On Linux, Python is loaded the same way, from its shared library (libpython3.X.so.1.0, with dlopen), so the
   program is linked with glibc (as Python is) and stays able to say plainly when Python isn't there. Python is
   started with its home set (the folder it is installed in), so its own libraries are found whichever Python it
   is. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#include <glob.h>
#include <pthread.h>
#include <stdlib.h>
#include <unistd.h>
#include <wchar.h>
#endif
#include <stdint.h>
#include <stdlib.h>  /* (getenv: undeclared, C took it to give back an int, and on Windows its 64-bit answer was cut to
                        32 bits, so a program with ALANKAR_PYTHON_HOME set stopped with an access violation) */
#include <string.h>
#include <stdio.h>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } AlkList;
typedef struct PyObject PyObject;
typedef intptr_t Py_ssize_t;

/* What kind each value is (alankar/bridges/python.py: KIND_CODES) */
enum { K_NOTHING = 0, K_WHOLE = 1, K_DECIMAL = 2, K_TEXT = 3, K_YES_NO = 4, K_PYTHON = 5, K_LIST = 16 };

#define PY_FUNCTIONS(X) \
    X(void, Py_InitializeEx, (int)) \
    X(int, Py_IsInitialized, (void)) \
    X(void *, PyEval_SaveThread, (void)) \
    X(int, PyGILState_Ensure, (void)) \
    X(void, PyGILState_Release, (int)) \
    X(PyObject *, PyImport_ImportModule, (const char *)) \
    X(PyObject *, PyObject_GetAttrString, (PyObject *, const char *)) \
    X(PyObject *, PyObject_CallObject, (PyObject *, PyObject *)) \
    X(PyObject *, PyTuple_New, (Py_ssize_t)) \
    X(int, PyTuple_SetItem, (PyObject *, Py_ssize_t, PyObject *)) \
    X(PyObject *, PyLong_FromLongLong, (long long)) \
    X(long long, PyLong_AsLongLong, (PyObject *)) \
    X(PyObject *, PyFloat_FromDouble, (double)) \
    X(double, PyFloat_AsDouble, (PyObject *)) \
    X(PyObject *, PyUnicode_FromString, (const char *)) \
    X(const char *, PyUnicode_AsUTF8AndSize, (PyObject *, Py_ssize_t *)) \
    X(PyObject *, PyBool_FromLong, (long)) \
    X(PyObject *, PyList_New, (Py_ssize_t)) \
    X(int, PyList_SetItem, (PyObject *, Py_ssize_t, PyObject *)) \
    X(Py_ssize_t, PySequence_Size, (PyObject *)) \
    X(PyObject *, PySequence_GetItem, (PyObject *, Py_ssize_t)) \
    X(PyObject *, PyNumber_Index, (PyObject *)) \
    X(PyObject *, PyNumber_Float, (PyObject *)) \
    X(int, PyObject_IsTrue, (PyObject *)) \
    X(int, PyObject_IsInstance, (PyObject *, PyObject *)) \
    X(PyObject *, PyObject_Str, (PyObject *)) \
    X(PyObject *, PyErr_Occurred, (void)) \
    X(void, PyErr_Fetch, (PyObject **, PyObject **, PyObject **)) \
    X(void, PyErr_NormalizeException, (PyObject **, PyObject **, PyObject **)) \
    X(void, PyErr_Clear, (void)) \
    X(void, Py_IncRef, (PyObject *)) \
    X(void, Py_DecRef, (PyObject *)) \
    X(PyObject *, PySys_GetObject, (const char *))

#define DECLARE(ret, name, params) static ret (*p_##name) params;
PY_FUNCTIONS(DECLARE)

#ifdef _WIN32
static INIT_ONCE started = INIT_ONCE_STATIC_INIT;
#else
static pthread_once_t started = PTHREAD_ONCE_INIT;
static const char *start_config;  /* (what start_python is given: pthread_once passes nothing) */
#endif
static char start_problem[2048];  /* why Python couldn't be started ("" when it was) */
static PyObject *str_type, *bool_type, *float_type;

/* Is this value of this Python kind? (a kind that can't be asked about is no) */
static int is_instance(PyObject *value, PyObject *kind) {
    int found = p_PyObject_IsInstance(value, kind);
    if (found < 0) { p_PyErr_Clear(); return 0; }
    return found;
}

/* --- text ---------------------------------------------------------------------------------------- */

static char *copy_text(Alloc alloc, const char *text, size_t length) {
    char *made = (char *)alloc((int64_t)length + 1);
    memcpy(made, text, length);
    made[length] = 0;
    return made;
}

static char *made_text(Alloc alloc, const char *text) { return copy_text(alloc, text, strlen(text)); }

/* str(value), as UTF-8 in this buffer ("" if Python can't say) */
static void as_text(PyObject *value, char *into, size_t room) {
    into[0] = 0;
    PyObject *shown = value ? p_PyObject_Str(value) : NULL;
    if (!shown) { p_PyErr_Clear(); return; }
    Py_ssize_t length = 0;
    const char *utf8 = p_PyUnicode_AsUTF8AndSize(shown, &length);
    if (utf8) {
        size_t n = (size_t)length < room - 1 ? (size_t)length : room - 1;
        memcpy(into, utf8, n);
        into[n] = 0;
    } else {
        p_PyErr_Clear();
    }
    p_Py_DecRef(shown);
}

/* The name of a value's kind in Python: int, str, list, ... */
static void kind_name(PyObject *value, char *into, size_t room) {
    PyObject *kind = value ? p_PyObject_GetAttrString(value, "__class__") : NULL;
    PyObject *name = kind ? p_PyObject_GetAttrString(kind, "__name__") : NULL;
    as_text(name, into, room);
    if (!name) p_PyErr_Clear();
    if (name) p_Py_DecRef(name);
    if (kind) p_Py_DecRef(kind);
}

/* The Python error that just happened, as "ValueError: math domain error" (and Python forgets it). */
static void python_error(char *into, size_t room) {
    PyObject *kind = NULL, *value = NULL, *trace = NULL;
    p_PyErr_Fetch(&kind, &value, &trace);
    p_PyErr_NormalizeException(&kind, &value, &trace);
    char name[256] = "", said[1500] = "";
    PyObject *named = kind ? p_PyObject_GetAttrString(kind, "__name__") : NULL;
    as_text(named, name, sizeof name);
    if (!named) p_PyErr_Clear();
    as_text(value, said, sizeof said);
    if (said[0]) snprintf(into, room, "%s: %s", name[0] ? name : "an error", said);
    else snprintf(into, room, "%s", name[0] ? name : "an error with no message");
    if (named) p_Py_DecRef(named);
    if (kind) p_Py_DecRef(kind);
    if (value) p_Py_DecRef(value);
    if (trace) p_Py_DecRef(trace);
}

/* --- starting Python ---------------------------------------------------------------------------- */

#ifdef _WIN32
static int load_python(const char *home) {
    wchar_t wide_home[MAX_PATH], dll[MAX_PATH + 32];
    if (!MultiByteToWideChar(CP_UTF8, 0, home, -1, wide_home, MAX_PATH)) return 0;
    _snwprintf(dll, MAX_PATH + 32, L"%ls\\python3.dll", wide_home);
    /* python3.dll passes each call on to python3XX.dll next to it; LOAD_WITH_ALTERED_SEARCH_PATH looks
       for that (and the C library it uses) in Python's own folder, not the program's. */
    HMODULE python = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!python) return 0;
#define FIND(ret, name, params) \
    p_##name = (ret (*) params)GetProcAddress(python, #name); \
    if (!p_##name) { snprintf(start_problem, sizeof start_problem, \
        "the Python at %s is too old: Alankar needs Python 3.10 or newer (it has no %s).", home, #name); \
        return -1; }
    PY_FUNCTIONS(FIND)
#undef FIND
    return 1;
}

/* PYTHONPATH's folders, at the front of sys.path in their order, unless Python put them there itself. A Python with
   a ._pth file beside it (Python's embeddable package: the one inside a self-contained Alankar) ignores PYTHONPATH,
   but a program's own Python libraries are found through it, as with any other Python. */
static void add_python_path(void) {
    const wchar_t *wide = _wgetenv(L"PYTHONPATH");
    char setting[8192];
    if (!wide || !*wide || !WideCharToMultiByte(CP_UTF8, 0, wide, -1, setting, sizeof setting, NULL, NULL)) return;
    PyObject *path = p_PySys_GetObject("path");  /* (borrowed) */
    PyObject *insert = path ? p_PyObject_GetAttrString(path, "insert") : NULL;
    PyObject *has = path ? p_PyObject_GetAttrString(path, "__contains__") : NULL;
    long long at = 0;
    for (char *folder = setting; insert && has && folder;) {
        char *next = strchr(folder, ';');
        if (next) *next++ = 0;
        if (*folder) {
            PyObject *text = p_PyUnicode_FromString(folder), *one = p_PyTuple_New(1);
            p_Py_IncRef(text);
            p_PyTuple_SetItem(one, 0, text);
            PyObject *there = p_PyObject_CallObject(has, one);
            if (there && !p_PyObject_IsTrue(there)) {
                PyObject *two = p_PyTuple_New(2);
                p_PyTuple_SetItem(two, 0, p_PyLong_FromLongLong(at++));
                p_Py_IncRef(text);
                p_PyTuple_SetItem(two, 1, text);
                PyObject *done = p_PyObject_CallObject(insert, two);
                if (done) p_Py_DecRef(done);
                p_Py_DecRef(two);
            }
            if (there) p_Py_DecRef(there);
            p_Py_DecRef(one);
            p_Py_DecRef(text);
            p_PyErr_Clear();  /* (a folder Python couldn't take is left out; the others still count) */
        }
        folder = next;
    }
    if (insert) p_Py_DecRef(insert);
    if (has) p_Py_DecRef(has);
    p_PyErr_Clear();
}

static BOOL CALLBACK start_python(PINIT_ONCE once, void *config_text, void **unused) {
    (void)once; (void)unused;
    /* config: Python's folder on the first line, then the folders its libraries are in, one a line */
    char config[8192];
    snprintf(config, sizeof config, "%s", (const char *)config_text);
    char *home = config, *sites = strchr(config, '\n');
    if (sites) *sites++ = 0;
    const char *override = getenv("ALANKAR_PYTHON_HOME");  /* another Python, chosen when the program runs */
    if (override && *override) { home = (char *)override; sites = NULL; }
    int loaded = load_python(home);
    if (loaded == 0) {
        if (override && *override)
            snprintf(start_problem, sizeof start_problem,
                     "this program uses Python, but ALANKAR_PYTHON_HOME says Python is at %s, and there is no Python "
                     "there (no python3.dll in that folder). Set ALANKAR_PYTHON_HOME to the folder Python 3.10 or "
                     "newer is installed in (the one with python.exe in it), or remove the setting to use the Python "
                     "this program was built with.", home);
        else
            snprintf(start_problem, sizeof start_problem,
                     "this program uses Python, but I can't find Python at %s. Install Python 3.10 or newer there, "
                     "or set ALANKAR_PYTHON_HOME to the folder Python is in.", home);
        return TRUE;
    }
    if (loaded < 0) return TRUE;
    if (!p_Py_IsInitialized()) p_Py_InitializeEx(0);  /* 0: Ctrl+C still stops the program, as it always does */
    add_python_path();
    PyObject *site = p_PyImport_ImportModule("site");
    PyObject *add = site ? p_PyObject_GetAttrString(site, "addsitedir") : NULL;
    for (char *folder = sites; add && folder && *folder;) {
        char *next = strchr(folder, '\n');
        if (next) *next++ = 0;
        PyObject *arguments = p_PyTuple_New(1);
        p_PyTuple_SetItem(arguments, 0, p_PyUnicode_FromString(folder));
        PyObject *done = p_PyObject_CallObject(add, arguments);
        if (done) p_Py_DecRef(done); else p_PyErr_Clear();
        p_Py_DecRef(arguments);
        folder = next;
    }
    if (add) p_Py_DecRef(add);
    if (site) p_Py_DecRef(site); else p_PyErr_Clear();
    PyObject *builtins = p_PyImport_ImportModule("builtins");
    str_type = p_PyObject_GetAttrString(builtins, "str");
    bool_type = p_PyObject_GetAttrString(builtins, "bool");
    float_type = p_PyObject_GetAttrString(builtins, "float");
    p_Py_DecRef(builtins);
    p_PyEval_SaveThread();  /* let go of Python's lock: each call takes it while it runs */
    return TRUE;
}
#else
/* Linux. The config's first line is Python's library, a tab, then Python's home (its sys.base_prefix); then
   the folders its libraries are in, one a line (alankar/bridges/python.py: PythonSetup.config). */
static void *python_library;

static int load_python(const char *library, const char *home) {
    python_library = dlopen(library, RTLD_NOW | RTLD_GLOBAL);  /* (GLOBAL: Python's own modules, such as
                                                                   _ctypes or numpy's, find its functions) */
    if (!python_library) return 0;
#define FIND(ret, name, params) \
    p_##name = (ret (*) params)dlsym(python_library, #name); \
    if (!p_##name) { snprintf(start_problem, sizeof start_problem, \
        "the Python at %s is too old: Alankar needs Python 3.10 or newer (it has no %s).", home, #name); \
        return -1; }
    PY_FUNCTIONS(FIND)
#undef FIND
    return 1;
}

/* Python's library in this folder (Python's home, such as /usr or /opt/python3.13), or 0 */
static int library_in(const char *folder, char *into, size_t room) {
    static const char *const places[] = {"%s/lib/x86_64-linux-gnu/libpython3.*.so.1.0", "%s/lib64/libpython3.*.so.1.0",
                                         "%s/lib/libpython3.*.so.1.0", "%s/lib/libpython3.*.so", "%s/libpython3.*.so*"};
    for (size_t i = 0; i < sizeof places / sizeof *places; i++) {
        char pattern[4200];
        glob_t found;
        snprintf(pattern, sizeof pattern, places[i], folder);
        if (glob(pattern, 0, NULL, &found) == 0 && found.gl_pathc > 0) {
            snprintf(into, room, "%s", found.gl_pathv[found.gl_pathc - 1]);
            globfree(&found);
            return 1;
        }
        globfree(&found);
    }
    return 0;
}

/* The Ubuntu (Debian) package a Python library comes in: libpython3.14.so.1.0 -> libpython3.14 */
static void package_of(const char *library, char *into, size_t room) {
    const char *name = strrchr(library, '/');
    snprintf(into, room, "%s", name ? name + 1 : library);
    char *so = strstr(into, ".so");
    if (so) *so = 0;
    if (strncmp(into, "libpython3", 10) != 0) snprintf(into, room, "libpython3-dev");
}

typedef struct PyInitConfig PyInitConfig;

/* Start Python with its home set: through PyInitConfig (Python 3.14 and newer), which says what went wrong rather
   than stopping the program; or, before 3.14, Py_SetPythonHome and Py_InitializeEx. 0 (and why, in start_problem)
   if Python couldn't start. */
static int initialize(const char *home) {
    PyInitConfig *(*create)(void) = (PyInitConfig *(*)(void))dlsym(python_library, "PyInitConfig_Create");
    int (*set_int)(PyInitConfig *, const char *, int64_t) =
        (int (*)(PyInitConfig *, const char *, int64_t))dlsym(python_library, "PyInitConfig_SetInt");
    int (*set_text)(PyInitConfig *, const char *, const char *) =
        (int (*)(PyInitConfig *, const char *, const char *))dlsym(python_library, "PyInitConfig_SetStr");
    int (*start)(PyInitConfig *) = (int (*)(PyInitConfig *))dlsym(python_library, "Py_InitializeFromInitConfig");
    int (*error)(PyInitConfig *, const char **) =
        (int (*)(PyInitConfig *, const char **))dlsym(python_library, "PyInitConfig_GetError");
    void (*done)(PyInitConfig *) = (void (*)(PyInitConfig *))dlsym(python_library, "PyInitConfig_Free");
    /* Python's idea of the program it runs in: this one, as on Windows (otherwise it looks for python3 on the PATH,
       and would take an active virtual environment's libraries, which the program wasn't built with) */
    char program[4096];
    ssize_t got = readlink("/proc/self/exe", program, sizeof program - 1);
    program[got > 0 ? got : 0] = 0;
    if (create && set_int && set_text && start && error && done) {
        PyInitConfig *config = create();
        if (!config) {
            snprintf(start_problem, sizeof start_problem, "Python couldn't start: there wasn't enough memory.");
            return 0;
        }
        /* as Py_InitializeEx(0) does on Windows: PYTHONPATH and the user's own libraries count; Ctrl+C still
           stops the program, as it always does */
        int failed = set_int(config, "isolated", 0) < 0 || set_int(config, "use_environment", 1) < 0
                     || set_int(config, "user_site_directory", 1) < 0 || set_int(config, "safe_path", 0) < 0
                     || set_int(config, "install_signal_handlers", 0) < 0
                     || (program[0] && set_text(config, "program_name", program) < 0)
                     || (home && *home && set_text(config, "home", home) < 0) || start(config) < 0;
        if (failed) {
            const char *said = NULL;
            error(config, &said);
            snprintf(start_problem, sizeof start_problem, "Python (at %s) couldn't start: %s.", home && *home ? home : "?",
                     said && *said ? said : "it didn't say why");
            done(config);
            return 0;
        }
        done(config);
        return 1;
    }
    void (*set_home)(const wchar_t *) = (void (*)(const wchar_t *))dlsym(python_library, "Py_SetPythonHome");
    wchar_t *(*decode)(const char *, size_t *) = (wchar_t *(*)(const char *, size_t *))dlsym(python_library, "Py_DecodeLocale");
    void (*set_name)(const wchar_t *) = (void (*)(const wchar_t *))dlsym(python_library, "Py_SetProgramName");
    if (home && *home && set_home && decode) {
        wchar_t *wide = decode(home, NULL);  /* (kept: Python goes on using it) */
        if (wide) set_home(wide);
    }
    if (program[0] && set_name && decode) {
        wchar_t *wide = decode(program, NULL);  /* (kept too) */
        if (wide) set_name(wide);
    }
    p_Py_InitializeEx(0);  /* 0: Ctrl+C still stops the program, as it always does */
    return 1;
}

static void start_python(void) {
    char config[8192], library_found[4200], package[256];
    snprintf(config, sizeof config, "%s", start_config);
    char *library = config, *sites = strchr(config, '\n');
    if (sites) *sites++ = 0;
    char *home = strchr(library, '\t');
    if (home) *home++ = 0;
    const char *override = getenv("ALANKAR_PYTHON_HOME");  /* another Python, chosen when the program runs: the
                                                              folder it is in (or its library itself) */
    if (override && *override) {
        sites = NULL;
        home = (char *)override;
        if (library_in(override, library_found, sizeof library_found)) {
            library = library_found;
        } else {
            snprintf(library_found, sizeof library_found, "%s", override);
            library = library_found;
            static char derived[4200];  /* its home: the folder before its lib folder (/usr for /usr/lib/...) */
            snprintf(derived, sizeof derived, "%s", override);
            char *lib = strstr(derived, "/lib/");
            home = lib ? (*lib = 0, derived) : NULL;
            if (home && !*home) home = (char *)"/";
        }
    }
    int loaded = load_python(library, home ? home : library);
    if (loaded == 0) {
        package_of(library, package, sizeof package);
        if (override && *override)
            snprintf(start_problem, sizeof start_problem,
                     "this program uses Python, but ALANKAR_PYTHON_HOME says Python is at %s, and there is no Python "
                     "there (no libpython3 library in that folder). Set ALANKAR_PYTHON_HOME to the folder Python 3.10 "
                     "or newer is installed in, or to its libpython3 library, or remove the setting to use the "
                     "Python this program was built with.", override);
        else
            snprintf(start_problem, sizeof start_problem,
                     "this program uses Python, but I can't find Python's library %s. Install Python 3.10 or newer "
                     "with its library (on Ubuntu and Debian: sudo apt install %s), or set ALANKAR_PYTHON_HOME to "
                     "the folder Python is in.", library, package);
        return;
    }
    if (loaded < 0) return;
    if (!p_Py_IsInitialized() && !initialize(home)) return;
    PyObject *site = p_PyImport_ImportModule("site");
    PyObject *add = site ? p_PyObject_GetAttrString(site, "addsitedir") : NULL;
    for (char *folder = sites; add && folder && *folder;) {
        char *next = strchr(folder, '\n');
        if (next) *next++ = 0;
        PyObject *arguments = p_PyTuple_New(1);
        p_PyTuple_SetItem(arguments, 0, p_PyUnicode_FromString(folder));
        PyObject *done = p_PyObject_CallObject(add, arguments);
        if (done) p_Py_DecRef(done); else p_PyErr_Clear();
        p_Py_DecRef(arguments);
        folder = next;
    }
    if (add) p_Py_DecRef(add);
    if (site) p_Py_DecRef(site); else p_PyErr_Clear();
    PyObject *builtins = p_PyImport_ImportModule("builtins");
    str_type = p_PyObject_GetAttrString(builtins, "str");
    bool_type = p_PyObject_GetAttrString(builtins, "bool");
    float_type = p_PyObject_GetAttrString(builtins, "float");
    p_Py_DecRef(builtins);
    p_PyEval_SaveThread();  /* let go of Python's lock: each call takes it while it runs */
}
#endif

/* Python's own output (print inside a library), written out now so it appears where it was made. */
static void flush_python_output(void) {
    static const char *streams[] = {"stdout", "stderr"};
    for (int i = 0; i < 2; i++) {
        PyObject *stream = p_PySys_GetObject(streams[i]);  /* (borrowed) */
        PyObject *flush = stream ? p_PyObject_GetAttrString(stream, "flush") : NULL;
        PyObject *done = flush ? p_PyObject_CallObject(flush, NULL) : NULL;
        if (done) p_Py_DecRef(done);
        if (flush) p_Py_DecRef(flush);
        p_PyErr_Clear();
    }
}

/* --- Alankar values to Python ------------------------------------------------------------------- */

static PyObject *to_python(int64_t slot, int kind) {
    if (kind >= K_LIST) {
        AlkList *list = (AlkList *)(intptr_t)slot;
        PyObject *made = p_PyList_New((Py_ssize_t)list->length);
        for (int64_t i = 0; i < list->length; i++) {
            PyObject *item = to_python(list->items[i], kind - K_LIST);
            if (!item) { p_Py_DecRef(made); return NULL; }
            p_PyList_SetItem(made, (Py_ssize_t)i, item);  /* (takes the item) */
        }
        return made;
    }
    switch (kind) {
    case K_WHOLE: return p_PyLong_FromLongLong(slot);
    case K_DECIMAL: { double d; memcpy(&d, &slot, 8); return p_PyFloat_FromDouble(d); }
    case K_TEXT: return p_PyUnicode_FromString((const char *)(intptr_t)slot);
    case K_YES_NO: return p_PyBool_FromLong(slot != 0);
    case K_PYTHON: { PyObject *o = (PyObject *)(intptr_t)slot; p_Py_IncRef(o); return o; }
    }
    return NULL;
}

/* --- Python values to Alankar ------------------------------------------------------------------- */

static const char *kind_words(int kind) {
    switch (kind) {
    case K_WHOLE: return "a whole number";
    case K_DECIMAL: return "a decimal number";
    case K_TEXT: return "text";
    case K_YES_NO: return "yes or no";
    case K_WHOLE + K_LIST: return "a list of whole numbers";
    case K_DECIMAL + K_LIST: return "a list of decimal numbers";
    case K_TEXT + K_LIST: return "a list of text";
    case K_YES_NO + K_LIST: return "a list of yes-or-no values";
    }
    return "a Python value";
}

/* The Python value as the Alankar kind wanted; 0 and a reason if it isn't one. */
static int from_python(PyObject *value, int kind, int64_t *slot, Alloc alloc, char *why, size_t room) {
    char seen[200], shown[200];
    if (kind == K_PYTHON) { p_Py_IncRef(value); *slot = (int64_t)(intptr_t)value; return 1; }
    if (kind == K_NOTHING) { *slot = 0; return 1; }
    if (kind >= K_LIST) {
        Py_ssize_t length = (str_type && is_instance(value, str_type)) ? -1 : p_PySequence_Size(value);
        if (length < 0) {
            p_PyErr_Clear();
            kind_name(value, seen, sizeof seen);
            snprintf(why, room, "it gave back a %s, not %s", seen, kind_words(kind));
            return 0;
        }
        AlkList *list = (AlkList *)alloc(sizeof(AlkList));
        list->capacity = length < 4 ? 4 : length;
        list->items = (int64_t *)alloc(list->capacity * 8);
        list->length = length;
        for (Py_ssize_t i = 0; i < length; i++) {
            PyObject *item = p_PySequence_GetItem(value, i);
            char inner[600];
            int ok = item && from_python(item, kind - K_LIST, &list->items[i], alloc, inner, sizeof inner);
            if (item) p_Py_DecRef(item); else p_PyErr_Clear();
            if (!ok) { snprintf(why, room, "item %lld of what it gave back isn't right: %s", (long long)i + 1, inner); return 0; }
        }
        *slot = (int64_t)(intptr_t)list;
        return 1;
    }
    switch (kind) {
    case K_WHOLE: {
        int is_bool = bool_type && is_instance(value, bool_type);
        PyObject *whole = is_bool ? NULL : p_PyNumber_Index(value);  /* int, or numpy's int64, ... (not 2.5) */
        if (!whole) {
            p_PyErr_Clear();
            kind_name(value, seen, sizeof seen);
            as_text(value, shown, sizeof shown);
            snprintf(why, room, "it gave back %s (a %s), not a whole number", shown, seen);
            return 0;
        }
        long long n = p_PyLong_AsLongLong(whole);
        p_Py_DecRef(whole);
        if (n == -1 && p_PyErr_Occurred()) {
            p_PyErr_Clear();
            as_text(value, shown, sizeof shown);
            snprintf(why, room, "it gave back %s, which is too big for a whole number (they go up to "
                                "9223372036854775807)", shown);
            return 0;
        }
        *slot = n;
        return 1;
    }
    case K_DECIMAL: {
        int is_text = str_type && is_instance(value, str_type);
        PyObject *number = is_text ? NULL : p_PyNumber_Float(value);
        if (!number) {
            p_PyErr_Clear();
            kind_name(value, seen, sizeof seen);
            as_text(value, shown, sizeof shown);
            snprintf(why, room, "it gave back %s (a %s), not a decimal number", shown, seen);
            return 0;
        }
        double d = p_PyFloat_AsDouble(number);
        p_Py_DecRef(number);
        memcpy(slot, &d, 8);
        return 1;
    }
    case K_TEXT: {
        Py_ssize_t length = 0;
        const char *utf8 = (str_type && is_instance(value, str_type))
                           ? p_PyUnicode_AsUTF8AndSize(value, &length) : NULL;
        if (!utf8) {
            p_PyErr_Clear();
            kind_name(value, seen, sizeof seen);
            as_text(value, shown, sizeof shown);
            snprintf(why, room, "it gave back %s (a %s), not text", shown, seen);
            return 0;
        }
        *slot = (int64_t)(intptr_t)copy_text(alloc, utf8, (size_t)length);
        return 1;
    }
    case K_YES_NO: {
        if (!(bool_type && is_instance(value, bool_type))) {
            kind_name(value, seen, sizeof seen);
            as_text(value, shown, sizeof shown);
            snprintf(why, room, "it gave back %s (a %s), not True or False", shown, seen);
            return 0;
        }
        *slot = p_PyObject_IsTrue(value) == 1;
        return 1;
    }
    }
    snprintf(why, room, "Alankar can't take that kind of value from Python");
    return 0;
}

/* --- the calls the program makes ----------------------------------------------------------------- */

/* A library ('statistics', 'os.path'), or something inside one ('datetime.date': the class date in the
   library datetime): the longest part that can be imported, then each name after it looked up in turn. */
static PyObject *find_library(const char *module) {
    char path[512];
    snprintf(path, sizeof path, "%s", module);
    PyObject *found = p_PyImport_ImportModule(path);
    if (found) return found;
    char *dot;
    while ((dot = strrchr(path, '.')) != NULL) {
        *dot = 0;
        p_PyErr_Clear();  /* (Python mustn't be asked anything while an error is waiting) */
        PyObject *outer = p_PyImport_ImportModule(path);
        if (!outer) continue;
        const char *rest = module + (dot - path) + 1;
        while (outer && *rest) {
            char part[256];
            const char *end = strchr(rest, '.');
            size_t n = end ? (size_t)(end - rest) : strlen(rest);
            snprintf(part, sizeof part, "%.*s", (int)n, rest);
            PyObject *inner = p_PyObject_GetAttrString(outer, part);
            p_Py_DecRef(outer);
            outer = inner;
            rest = end ? end + 1 : rest + n;
        }
        return outer;  /* (NULL, with Python's error, if a name wasn't there) */
    }
    if (strchr(module, '.')) {  /* nothing could be found: Python's error about the whole name */
        p_PyErr_Clear();
        found = p_PyImport_ImportModule(module);
    }
    return found;
}

/* Call a Python function (module's name) or method (name, on the first value) with these values.
   slot: where this function, once found, is kept for the next call. Gives back 0 with the answer in
   *answer, or 1 with what went wrong in *problem (made with alloc). */
int alk_py_call(PyObject **slot, const char *module, const char *name, int method,
                                      int count, const int *kinds, const int64_t *values, int answer_kind,
                                      int64_t *answer, char **problem, Alloc alloc, const char *config) {
    char why[2048] = "";
#ifdef _WIN32
    InitOnceExecuteOnce(&started, start_python, (void *)config, NULL);
#else
    start_config = config;  /* (the same text in every call) */
    pthread_once(&started, start_python);
#endif
    if (start_problem[0]) { *problem = made_text(alloc, start_problem); return 1; }
    int lock = p_PyGILState_Ensure();
    int failed = 1;
    PyObject *function = NULL, *arguments = NULL, *result = NULL;
    if (method) {
        PyObject *self = to_python(values[0], kinds[0]);
        function = self ? p_PyObject_GetAttrString(self, name) : NULL;
        if (self) p_Py_DecRef(self);
        if (!function) {
            char seen[200], error[1500];
            kind_name((PyObject *)(intptr_t)values[0], seen, sizeof seen);
            python_error(error, sizeof error);
            snprintf(why, sizeof why, "A Python %s has no method '%s' (%s).", seen, name, error);
            goto done;
        }
    } else {
        if (!*slot) {
            PyObject *library = find_library(module);
            if (!library) {
                char error[1500];
                python_error(error, sizeof error);
                const char *dot = strchr(module, '.');
                int top = dot ? (int)(dot - module) : (int)strlen(module);
                snprintf(why, sizeof why, "I couldn't load Python's '%s' library (%s). If it isn't installed, "
                         "install it with: python -m pip install %.*s", module, error, top, module);
                goto done;
            }
            *slot = p_PyObject_GetAttrString(library, name);
            p_Py_DecRef(library);
            if (!*slot) {
                char error[1500];
                python_error(error, sizeof error);
                snprintf(why, sizeof why, "Python's '%s' library has no '%s' (%s).", module, name, error);
                goto done;
            }
        }
        function = *slot;
        p_Py_IncRef(function);
    }
    int first = method ? 1 : 0;
    arguments = p_PyTuple_New(count - first);
    for (int i = first; i < count; i++) {
        PyObject *given = to_python(values[i], kinds[i]);
        if (!given) {
            char error[1500];
            python_error(error, sizeof error);
            snprintf(why, sizeof why, "Value %d couldn't be given to Python (%s).", i + 1, error);
            goto done;
        }
        p_PyTuple_SetItem(arguments, i - first, given);
    }
    result = p_PyObject_CallObject(function, arguments);
    if (!result) {
        char error[1500];
        python_error(error, sizeof error);  /* (before anything else is asked of Python, which would forget it) */
        flush_python_output();
        snprintf(why, sizeof why, "Python's %s%s%s failed: %s", method ? "" : module, method ? "" : ".", name, error);
        goto done;
    }
    flush_python_output();
    char wrong[1500];
    if (!from_python(result, answer_kind, answer, alloc, wrong, sizeof wrong)) {
        snprintf(why, sizeof why, "Python's %s%s%s didn't give back what this program said it would (%s): %s.",
                 method ? "" : module, method ? "" : ".", name, kind_words(answer_kind), wrong);
        goto done;
    }
    failed = 0;
done:
    if (result) p_Py_DecRef(result);
    if (arguments) p_Py_DecRef(arguments);
    if (function) p_Py_DecRef(function);
    p_PyGILState_Release(lock);
    if (failed) *problem = made_text(alloc, why);
    return failed;
}

/* A Python value written as text: what str() gives. */
char *alk_py_text(PyObject *value, Alloc alloc) {
    char shown[8192];
    if (start_problem[0] || !p_PyGILState_Ensure) return made_text(alloc, "a Python value");
    int lock = p_PyGILState_Ensure();
    as_text(value, shown, sizeof shown);
    p_PyGILState_Release(lock);
    return made_text(alloc, shown);
}
