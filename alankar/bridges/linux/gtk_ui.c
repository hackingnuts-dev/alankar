/* Windows, buttons, text boxes, labels, lists and menus for programs built for Linux: GTK 4.

   The same steps as alankar/runtime/ui.py's alk_ui_... for Windows (and alankar/bridges/page/page_web.js's for a
   page), on GTK 4's own widgets: each window lays its controls out in rows, top to bottom, stretched across the
   window; the rows with a list (or, if there are none, the rows of buttons) take the height left over. GTK looks
   after the screen's scaling, Tab between controls, and the desktop's theme and fonts.

   A click doesn't run any steps by itself: it is put in a queue, and alkgtk_next_event hands it to the program,
   whose own loop runs the steps for it (alankar/translator/windows.py), so the steps run in the program itself,
   never inside GTK's own code. A message on a live connection wakes that loop too (alkgtk_post, from the web
   bridge's thread).

   Alankar's own code (MIT, like Alankar). GTK 4 is the LGPL 2.1 (or later), linked dynamically: it comes with
   Linux. */

#include <fcntl.h>
#include <gtk/gtk.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { BUTTON = 1, TEXT_BOX = 2, LABEL = 3, LIST = 4, WINDOW = 5, MENU = 6, MENU_ITEM = 7 };
enum { MOST = 4001, MARGIN = 12, GAP = 8, DEFAULT_WIDTH = 340, SMALLEST_LIST = 48, SMALLEST_WIDTH = 160 };
static const int HEIGHT[] = {0, 34, 30, 24, 120};  /* by kind: button, text box, label, list (as it starts) */

typedef struct {
    int kind;                 /* 0: nothing (or a window that has been closed) */
    GtkWidget *widget;        /* the window, button, entry, label or list box */
    GtkWidget *outer;         /* what is put in the row: the widget, or a list's scrolled window */
    int64_t window, row;
    char *text;               /* menus and menu items: their text */
    int64_t items;            /* lists: how many items */
    /* windows: */
    GtkWidget *body, *box, *bar;
    int64_t width, height;
    GtkWidget *items_box, *popover;  /* menus: their items, and what opens to show them */
} Control;

static Control controls[MOST];
static int64_t highest;
static int started, setting, open_windows;

/* What has happened, waiting to be handed to the program (each control's number; or LIVE_EVENT). */
static pthread_mutex_t queue_lock = PTHREAD_MUTEX_INITIALIZER;
static int64_t *queue;
static size_t queue_start, queue_end, queue_room;

static void post(int64_t number) {
    pthread_mutex_lock(&queue_lock);
    if (queue_end == queue_room) {
        if (queue_start > 0) {
            memmove(queue, queue + queue_start, (queue_end - queue_start) * sizeof *queue);
            queue_end -= queue_start;
            queue_start = 0;
        }
        if (queue_end == queue_room) {
            size_t room = queue_room ? queue_room * 2 : 64;
            int64_t *bigger = realloc(queue, room * sizeof *queue);
            if (!bigger) { pthread_mutex_unlock(&queue_lock); return; }
            queue = bigger;
            queue_room = room;
        }
    }
    queue[queue_end++] = number;
    pthread_mutex_unlock(&queue_lock);
    g_main_context_wakeup(NULL);
}

static int take(int64_t *number) {
    pthread_mutex_lock(&queue_lock);
    int found = queue_start < queue_end;
    if (found) *number = queue[queue_start++];
    if (queue_start == queue_end) queue_start = queue_end = 0;
    pthread_mutex_unlock(&queue_lock);
    return found;
}

/* From the web bridge's thread: a message arrived on a live connection (LIVE_EVENT). */
void alkgtk_post(int64_t number) { post(number); }

static void stop(const char *message) {
    fprintf(stderr, "%s\n", message);
    exit(1);
}

static void start(void) {
    if (started) return;
    started = 1;
    if (!gtk_init_check())
        stop("There is no screen to show a window on: this program needs a desktop (Wayland or X11), and neither "
             "WAYLAND_DISPLAY nor DISPLAY leads to one.");
}

static int known(int64_t number) { return number > 0 && number < MOST; }

static char *copied(const char *text) {
    char *made = strdup(text ? text : "");
    if (!made) stop("There wasn't enough memory for a control's text.");
    return made;
}

/* --- what happens ---------------------------------------------------------------------------------------------- */

static void clicked(GtkButton *button, gpointer number) { (void)button; post(GPOINTER_TO_INT(number)); }

static void typed(GtkEditable *entry, gpointer number) {
    (void)entry;
    if (!setting) post(GPOINTER_TO_INT(number));
}

static void picked(GtkListBox *box, GtkListBoxRow *row, gpointer number) {
    (void)box;
    if (row && !setting) post(GPOINTER_TO_INT(number));
}

static void chosen(GtkButton *item, gpointer number) {
    GtkWidget *popover = g_object_get_data(G_OBJECT(item), "alk-popover");
    if (popover) gtk_popover_popdown(GTK_POPOVER(popover));
    post(GPOINTER_TO_INT(number));
}

static void closed(GtkWidget *window, gpointer number) {
    (void)window;
    int64_t n = GPOINTER_TO_INT(number);
    if (known(n) && controls[n].kind == WINDOW) {
        controls[n].kind = 0;  /* (closed: no longer one of the program's windows) */
        open_windows--;
    }
    g_main_context_wakeup(NULL);
}

/* --- making windows and controls ------------------------------------------------------------------------------ */

static void note(int64_t number) {
    if (number > highest) highest = number;
}

int32_t alkgtk_window(int64_t number, const char *title, int64_t width, int64_t height) {
    start();
    if (!known(number)) return 0;
    Control *w = &controls[number];
    w->widget = gtk_window_new();
    if (!w->widget) stop("GTK couldn't make a window.");
    gtk_window_set_title(GTK_WINDOW(w->widget), title);
    w->box = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    w->body = gtk_box_new(GTK_ORIENTATION_VERTICAL, GAP);
    gtk_widget_set_margin_top(w->body, MARGIN);
    gtk_widget_set_margin_bottom(w->body, MARGIN);
    gtk_widget_set_margin_start(w->body, MARGIN);
    gtk_widget_set_margin_end(w->body, MARGIN);
    gtk_widget_set_vexpand(w->body, TRUE);
    gtk_box_append(GTK_BOX(w->box), w->body);
    gtk_window_set_child(GTK_WINDOW(w->widget), w->box);
    g_signal_connect(w->widget, "destroy", G_CALLBACK(closed), GINT_TO_POINTER((int)number));
    w->kind = WINDOW;
    w->width = width;
    w->height = height;
    note(number);
    return 1;
}

static GtkWidget *row_of(Control *w, int64_t row) {
    /* the row's box: made (with any before it), in order, the first time a control is put on it */
    GtkWidget *found = NULL;
    int64_t count = 0;
    for (GtkWidget *child = gtk_widget_get_first_child(w->body); child; child = gtk_widget_get_next_sibling(child))
        if (count++ == row) found = child;
    while (!found) {
        GtkWidget *made = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, GAP);
        gtk_box_set_homogeneous(GTK_BOX(made), TRUE);
        gtk_box_append(GTK_BOX(w->body), made);
        if (count++ == row) found = made;
    }
    return found;
}

int32_t alkgtk_add(int64_t number, int64_t kind, int64_t window, int64_t row, const char *text) {
    if (!known(number) || !known(window) || controls[window].kind != WINDOW) return 0;
    Control *c = &controls[number];
    GtkWidget *made = NULL, *outer = NULL;
    int id = (int)number;
    switch (kind) {
    case BUTTON:
        made = gtk_button_new_with_label(text);
        g_signal_connect(made, "clicked", G_CALLBACK(clicked), GINT_TO_POINTER(id));
        break;
    case TEXT_BOX:
        made = gtk_entry_new();
        setting = 1;
        gtk_editable_set_text(GTK_EDITABLE(made), text);
        setting = 0;
        g_signal_connect(made, "changed", G_CALLBACK(typed), GINT_TO_POINTER(id));
        break;
    case LABEL:
        made = gtk_label_new(text);
        gtk_label_set_xalign(GTK_LABEL(made), 0);
        gtk_label_set_ellipsize(GTK_LABEL(made), PANGO_ELLIPSIZE_END);
        break;
    case LIST:
        made = gtk_list_box_new();
        gtk_list_box_set_selection_mode(GTK_LIST_BOX(made), GTK_SELECTION_SINGLE);
        g_signal_connect(made, "row-selected", G_CALLBACK(picked), GINT_TO_POINTER(id));
        outer = gtk_scrolled_window_new();
        gtk_scrolled_window_set_policy(GTK_SCROLLED_WINDOW(outer), GTK_POLICY_NEVER, GTK_POLICY_AUTOMATIC);
        gtk_scrolled_window_set_child(GTK_SCROLLED_WINDOW(outer), made);
        gtk_scrolled_window_set_has_frame(GTK_SCROLLED_WINDOW(outer), TRUE);
        gtk_widget_set_vexpand(outer, TRUE);
        break;
    default:
        return 0;
    }
    if (!made) stop("GTK couldn't make a control.");
    if (!outer) outer = made;
    gtk_widget_set_hexpand(outer, TRUE);
    gtk_widget_set_size_request(outer, -1, kind == LIST ? SMALLEST_LIST : HEIGHT[kind]);
    gtk_box_append(GTK_BOX(row_of(&controls[window], row)), outer);
    c->kind = (int)kind;
    c->widget = made;
    c->outer = outer;
    c->window = window;
    c->row = row;
    c->items = 0;
    note(number);
    return 1;
}

int32_t alkgtk_menu(int64_t number, int64_t window, const char *text) {
    if (!known(number) || !known(window) || controls[window].kind != WINDOW) return 0;
    Control *w = &controls[window], *m = &controls[number];
    if (!w->bar) {  /* the window's first menu: it gets a menu bar */
        w->bar = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
        gtk_widget_add_css_class(w->bar, "menubar");
        gtk_box_prepend(GTK_BOX(w->box), w->bar);
    }
    /* each menu is a button on the bar that opens its items, each a button too: GTK's own menu bar and menus
       can't be opened or read by what reads the screen for someone (a screen reader), and these can */
    GtkWidget *button = gtk_menu_button_new();
    gtk_menu_button_set_label(GTK_MENU_BUTTON(button), text);
    gtk_menu_button_set_always_show_arrow(GTK_MENU_BUTTON(button), FALSE);
    gtk_menu_button_set_has_frame(GTK_MENU_BUTTON(button), FALSE);
    GtkWidget *popover = gtk_popover_new();
    gtk_popover_set_has_arrow(GTK_POPOVER(popover), FALSE);
    gtk_widget_set_halign(popover, GTK_ALIGN_START);
    m->items_box = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_popover_set_child(GTK_POPOVER(popover), m->items_box);
    gtk_menu_button_set_popover(GTK_MENU_BUTTON(button), popover);
    /* its name, for a screen reader, is the menu's text alone (GTK would make it from everything inside it, the
       menu's items too once they have been shown): on the menu button, and on the toggle button inside it */
    gtk_accessible_update_property(GTK_ACCESSIBLE(button), GTK_ACCESSIBLE_PROPERTY_LABEL, text, -1);
    GtkWidget *toggle = gtk_widget_get_first_child(button);
    if (toggle) gtk_accessible_update_property(GTK_ACCESSIBLE(toggle), GTK_ACCESSIBLE_PROPERTY_LABEL, text, -1);
    m->popover = popover;
    gtk_box_append(GTK_BOX(w->bar), button);
    m->kind = MENU;
    m->window = window;
    free(m->text);
    m->text = copied(text);
    note(number);
    return 1;
}

int32_t alkgtk_menu_item(int64_t number, int64_t menu, const char *text) {
    if (!known(number) || !known(menu) || controls[menu].kind != MENU) return 0;
    Control *m = &controls[menu], *item = &controls[number];
    GtkWidget *made = g_object_new(GTK_TYPE_BUTTON, "accessible-role", GTK_ACCESSIBLE_ROLE_MENU_ITEM, "label", text,
                                   "has-frame", FALSE, NULL);
    gtk_widget_add_css_class(made, "flat");
    GtkWidget *label = gtk_button_get_child(GTK_BUTTON(made));
    if (GTK_IS_LABEL(label)) gtk_label_set_xalign(GTK_LABEL(label), 0);
    g_object_set_data(G_OBJECT(made), "alk-popover", m->popover);
    g_signal_connect(made, "clicked", G_CALLBACK(chosen), GINT_TO_POINTER((int)number));
    gtk_box_append(GTK_BOX(m->items_box), made);
    item->kind = MENU_ITEM;
    item->window = m->window;
    free(item->text);
    item->text = copied(text);
    note(number);
    return 1;
}

/* --- showing --------------------------------------------------------------------------------------------------- */

/* How tall a window's inside needs to be, in points, for its rows at their own heights (lists as they start). */
static int natural_height(int64_t window) {
    int tallest[MOST] = {0};
    int64_t rows = 0;
    for (int64_t n = 1; n <= highest; n++) {
        Control *c = &controls[n];
        if (c->window != window || c->kind < BUTTON || c->kind > LIST || n == window) continue;
        if (HEIGHT[c->kind] > tallest[c->row]) tallest[c->row] = HEIGHT[c->kind];
        if (c->row + 1 > rows) rows = c->row + 1;
    }
    int total = 2 * MARGIN + (rows > 0 ? (int)(rows - 1) * GAP : 0);
    for (int64_t r = 0; r < rows; r++) total += tallest[r];
    return total;
}

int32_t alkgtk_show(void) {
    for (int64_t n = 1; n <= highest; n++) {
        Control *w = &controls[n];
        if (w->kind != WINDOW) continue;
        /* which rows grow: those with a list, if any; otherwise the rows of buttons */
        int lists = 0;
        for (int64_t k = 1; k <= highest; k++)
            if (controls[k].window == n && controls[k].kind == LIST) lists = 1;
        if (!lists)  /* (a row grows if it has only buttons) */
            for (int64_t k = 1; k <= highest; k++) {
                if (controls[k].window != n || controls[k].kind != BUTTON || k == n) continue;
                int only_buttons = 1;
                for (int64_t j = 1; j <= highest; j++)
                    if (j != n && controls[j].window == n && controls[j].row == controls[k].row &&
                        controls[j].kind >= TEXT_BOX && controls[j].kind <= LIST) only_buttons = 0;
                if (only_buttons) gtk_widget_set_vexpand(controls[k].outer, TRUE);
            }
        int width = w->width > 0 ? (int)w->width : DEFAULT_WIDTH;
        int height = w->height > 0 ? (int)w->height : natural_height(n);
        if (w->bar) {
            int bar = 0;
            gtk_widget_measure(w->bar, GTK_ORIENTATION_VERTICAL, -1, NULL, &bar, NULL, NULL);
            height += bar;
        }
        gtk_widget_set_size_request(w->box, SMALLEST_WIDTH, -1);
        gtk_window_set_default_size(GTK_WINDOW(w->widget), width, height);
        w->width = width;
        w->height = height;
        gtk_window_present(GTK_WINDOW(w->widget));
        open_windows++;
    }
    /* GTK's size for a window counts its own title bar (drawn by GTK, on most desktops): once each window is up,
       make its inside the size asked for, as on Windows. (Meanwhile, a list that is given the window's first focus
       chooses its first item: that isn't someone choosing it, and it is chosen no longer once the window is up.) */
    setting = 1;
    for (int tries = 0; tries < 2000; tries++) {
        int waiting = 0;
        for (int64_t n = 1; n <= highest; n++)
            if (controls[n].kind == WINDOW && gtk_widget_get_height(controls[n].box) == 0) waiting = 1;
        if (!waiting) break;
        while (g_main_context_iteration(NULL, FALSE)) {}
        g_usleep(1000);
    }
    for (int64_t n = 1; n <= highest; n++) {
        Control *w = &controls[n];
        if (w->kind != WINDOW || gtk_widget_get_height(w->box) == 0) continue;
        int extra_width = gtk_widget_get_width(w->widget) - gtk_widget_get_width(w->box);
        int extra_height = gtk_widget_get_height(w->widget) - gtk_widget_get_height(w->box);
        if (extra_width > 0 || extra_height > 0)
            gtk_window_set_default_size(GTK_WINDOW(w->widget), (int)w->width + (extra_width > 0 ? extra_width : 0),
                                        (int)w->height + (extra_height > 0 ? extra_height : 0));
    }
    while (g_main_context_iteration(NULL, FALSE)) {}
    for (int64_t n = 1; n <= highest; n++)
        if (controls[n].kind == LIST) gtk_list_box_unselect_all(GTK_LIST_BOX(controls[n].widget));
    setting = 0;
    return 1;
}

/* Wait for the next click (or choice, or typing): the number of the control it happened to, or 0 when the last
   window has been closed. */
int64_t alkgtk_next_event(void) {
    int64_t number;
    for (;;) {
        if (take(&number)) return number;
        if (open_windows <= 0) return 0;
        g_main_context_iteration(NULL, TRUE);
    }
}

int32_t alkgtk_is_button(int64_t number) { return known(number) && controls[number].kind == BUTTON; }

/* --- what controls show ---------------------------------------------------------------------------------------- */

static const char *row_text(GtkListBoxRow *row) {
    GtkWidget *label = row ? gtk_list_box_row_get_child(row) : NULL;
    return label ? gtk_label_get_text(GTK_LABEL(label)) : "";
}

char *alkgtk_text(int64_t number) {
    if (!known(number)) return copied("");
    Control *c = &controls[number];
    switch (c->kind) {
    case WINDOW: return copied(gtk_window_get_title(GTK_WINDOW(c->widget)));
    case BUTTON: return copied(gtk_button_get_label(GTK_BUTTON(c->widget)));
    case TEXT_BOX: return copied(gtk_editable_get_text(GTK_EDITABLE(c->widget)));
    case LABEL: return copied(gtk_label_get_text(GTK_LABEL(c->widget)));
    case MENU: case MENU_ITEM: return copied(c->text);
    default: return copied("");
    }
}

int32_t alkgtk_set_text(int64_t number, const char *text) {
    if (!known(number)) return 0;
    Control *c = &controls[number];
    setting = 1;  /* (not counted as typing) */
    switch (c->kind) {
    case WINDOW: gtk_window_set_title(GTK_WINDOW(c->widget), text); break;
    case BUTTON: gtk_button_set_label(GTK_BUTTON(c->widget), text); break;
    case TEXT_BOX: gtk_editable_set_text(GTK_EDITABLE(c->widget), text); break;
    case LABEL: gtk_label_set_text(GTK_LABEL(c->widget), text); break;
    default: break;
    }
    setting = 0;
    return 1;
}

int32_t alkgtk_list_add(int64_t number, const char *text, int64_t at_start) {
    if (!known(number) || controls[number].kind != LIST) return 0;
    GtkWidget *label = gtk_label_new(text);
    gtk_label_set_xalign(GTK_LABEL(label), 0);
    gtk_widget_set_margin_start(label, 4);
    if (at_start) gtk_list_box_prepend(GTK_LIST_BOX(controls[number].widget), label);
    else gtk_list_box_append(GTK_LIST_BOX(controls[number].widget), label);
    controls[number].items++;
    return 1;
}

char *alkgtk_choice(int64_t number) {
    if (!known(number) || controls[number].kind != LIST) return copied("");
    GtkListBoxRow *row = gtk_list_box_get_selected_row(GTK_LIST_BOX(controls[number].widget));
    return copied(row_text(row));
}

int64_t alkgtk_item_count(int64_t number) {
    return known(number) && controls[number].kind == LIST ? controls[number].items : 0;
}

char *alkgtk_item(int64_t number, int64_t at) {
    if (!known(number) || controls[number].kind != LIST || at < 0 || at > INT32_MAX) return copied("");
    return copied(row_text(gtk_list_box_get_row_at_index(GTK_LIST_BOX(controls[number].widget), (int)at)));
}

int32_t alkgtk_clear(int64_t number) {
    if (!known(number)) return 0;
    if (controls[number].kind == LIST) {
        setting = 1;
        gtk_list_box_remove_all(GTK_LIST_BOX(controls[number].widget));
        setting = 0;
        controls[number].items = 0;
        return 1;
    }
    return alkgtk_set_text(number, "");
}

int32_t alkgtk_close(int64_t number) {
    if (known(number) && controls[number].kind == WINDOW) gtk_window_destroy(GTK_WINDOW(controls[number].widget));
    return 1;
}

/* A program with a window stopped with a message: show it in a box too, when its messages go nowhere (no error
   output at all), since then nobody would see them. */
static void dismissed(GObject *dialog, GAsyncResult *result, gpointer done) {
    gtk_alert_dialog_choose_finish(GTK_ALERT_DIALOG(dialog), result, NULL);
    *(int *)done = 1;
}

void alkgtk_stop_box(const char *message) {
    if (fcntl(2, F_GETFD) != -1 || !started) return;
    GtkAlertDialog *dialog = gtk_alert_dialog_new("The program stopped");
    gtk_alert_dialog_set_detail(dialog, message);
    int done = 0;
    gtk_alert_dialog_choose(dialog, NULL, NULL, dismissed, &done);
    while (!done) g_main_context_iteration(NULL, TRUE);
    g_object_unref(dialog);
}

/* --- what 'alankar outline' reads (outline_names.h) ----------------------------------------------------------- */

#include "outline_names.h"
ALANKAR_NAME(alkgtk_window)
ALANKAR_NAME(alkgtk_add)
ALANKAR_NAME(alkgtk_menu)
ALANKAR_NAME(alkgtk_menu_item)
ALANKAR_NAME(alkgtk_show)
ALANKAR_NAME(alkgtk_next_event)
ALANKAR_NAME(alkgtk_stop_box)
