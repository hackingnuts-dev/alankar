/* The time and scheduling pillar, on Linux: 'show a notification "Time for a walk"'.

   The desktop shows it (GNOME, KDE, and any other with a notification service): the program asks over the session's
   D-Bus, as org.freedesktop.Notifications's Notify (the Desktop Notifications Specification), through libdbus-1.
   The desktop keeps it, in the corner of the screen and its list of notifications, after the program ends, so the
   program doesn't wait for it to be seen (on Windows it does: there it is shown from an icon of the program's own).

   Linked (with libdbus-1, so the program is linked with glibc) only into a program that shows a notification. */

#include <dbus/dbus.h>

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "scheduling.h"

/* the program's name, as its file is called ("daily_reminder") */
static void program_name(char *out, size_t size) {
    char path[4096];
    ssize_t n = readlink("/proc/self/exe", path, sizeof path - 1);
    path[n > 0 ? n : 0] = 0;
    const char *base = strrchr(path, '/') ? strrchr(path, '/') + 1 : path;
    snprintf(out, size, "%s", *base ? base : "Alankar program");
    char *dot = strrchr(out, '.');
    if (dot && dot != out) *dot = 0;
}

/* Text for the notification's body, which a desktop may read as simple markup: &, < and > written as such. */
static char *plain(const char *text) {
    size_t n = 0;
    for (const char *c = text; *c; c++) n += *c == '&' ? 5 : *c == '<' || *c == '>' ? 4 : 1;
    char *out = (char *)malloc(n + 1), *at = out;
    for (const char *c = text; *c; c++) {
        const char *put = *c == '&' ? "&amp;" : *c == '<' ? "&lt;" : *c == '>' ? "&gt;" : NULL;
        if (put) at += sprintf(at, "%s", put);
        else *at++ = *c;
    }
    *at = 0;
    return out;
}

/* show a notification "Time for a walk" (titled the program's own name, or 'titled "Reminder"') */
__declspec(dllexport) int alk_tm_notify(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const char *title = tm_text_of(values[0]), *text = tm_text_of(values[1]);
    if (!*text) return tm_fail(problem, alloc, "A notification needs something to say: it was given empty text.");
    char name[256];
    program_name(name, sizeof name);
    if (!getenv("DBUS_SESSION_BUS_ADDRESS") && !getenv("XDG_RUNTIME_DIR"))
        return tm_fail(problem, alloc, "The notification \"%s\" couldn't be shown: this program isn't running in "
                       "anyone's desktop session (there is no session D-Bus to ask the desktop through).", text);
    DBusError error;
    dbus_error_init(&error);
    DBusConnection *bus = dbus_bus_get(DBUS_BUS_SESSION, &error);
    if (!bus) {
        int failed = tm_fail(problem, alloc, "The notification \"%s\" couldn't be shown: the desktop's session D-Bus "
                             "couldn't be reached (%s).", text, error.message ? error.message : "it didn't say why");
        dbus_error_free(&error);
        return failed;
    }
    dbus_connection_set_exit_on_disconnect(bus, FALSE);
    DBusMessage *call = dbus_message_new_method_call("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                                     "org.freedesktop.Notifications", "Notify");
    const char *app = name, *icon = "", *summary = *title ? title : name;
    char *body = plain(text);
    dbus_uint32_t replaces = 0;
    dbus_int32_t expires = -1;  /* (as the desktop shows notifications) */
    DBusMessageIter args, actions, hints;
    dbus_message_iter_init_append(call, &args);
    dbus_message_iter_append_basic(&args, DBUS_TYPE_STRING, &app);
    dbus_message_iter_append_basic(&args, DBUS_TYPE_UINT32, &replaces);
    dbus_message_iter_append_basic(&args, DBUS_TYPE_STRING, &icon);
    dbus_message_iter_append_basic(&args, DBUS_TYPE_STRING, &summary);
    dbus_message_iter_append_basic(&args, DBUS_TYPE_STRING, &body);
    dbus_message_iter_open_container(&args, DBUS_TYPE_ARRAY, "s", &actions);
    dbus_message_iter_close_container(&args, &actions);
    dbus_message_iter_open_container(&args, DBUS_TYPE_ARRAY, "{sv}", &hints);
    dbus_message_iter_close_container(&args, &hints);
    dbus_message_iter_append_basic(&args, DBUS_TYPE_INT32, &expires);
    DBusMessage *reply = dbus_connection_send_with_reply_and_block(bus, call, 10000, &error);
    dbus_message_unref(call);
    free(body);
    int failed = 0;
    if (!reply) {
        int nobody = error.name && (!strcmp(error.name, DBUS_ERROR_SERVICE_UNKNOWN) ||
                                    !strcmp(error.name, DBUS_ERROR_NAME_HAS_NO_OWNER));
        if (nobody)
            failed = tm_fail(problem, alloc, "The notification \"%s\" couldn't be shown: this desktop has no "
                             "notification service (nothing answers as org.freedesktop.Notifications on its D-Bus).",
                             text);
        else
            failed = tm_fail(problem, alloc, "The notification \"%s\" couldn't be shown: the desktop's notification "
                             "service said: %s", text, error.message ? error.message : "no");
        dbus_error_free(&error);
    } else {
        dbus_message_unref(reply);
    }
    dbus_connection_unref(bus);  /* (the bus is shared, and kept by libdbus until the program ends) */
    return failed;
}
