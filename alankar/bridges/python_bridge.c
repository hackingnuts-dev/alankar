/* Alankar's Python bridge: the piece of C built into a program that uses a Python function.

   Python is loaded the first time it is needed, from python3.dll: the "stable ABI", whose functions are the
   same for every Python from 3.10 on, so a program keeps working when Python is updated. Each call holds
   Python's lock (the GIL) only while it runs, so the program's threads can each use Python in turn.

   Values cross the bridge as 8-byte slots, the way Alankar keeps list items: a whole number, a decimal
   number's bits, a pointer to text (UTF-8, ending in 0), 0 or 1 for yes or no, a pointer to a list
   ({length, capacity, items}), or a Python object of its own ("a Python value"). Everything made for the
   program is made with the program's own memory function (alloc), so the program can keep it, grow it and
   let it go exactly as it does its own values. See alankar/bridges/python.py. */

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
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

static INIT_ONCE started = INIT_ONCE_STATIC_INIT;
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
        snprintf(start_problem, sizeof start_problem,
                 "this program uses Python, but I can't find Python at %s. Install Python 3.10 or newer there, or "
                 "set ALANKAR_PYTHON_HOME to the folder Python is in.", home);
        return TRUE;
    }
    if (loaded < 0) return TRUE;
    if (!p_Py_IsInitialized()) p_Py_InitializeEx(0);  /* 0: Ctrl+C still stops the program, as it always does */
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
    InitOnceExecuteOnce(&started, start_python, (void *)config, NULL);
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
