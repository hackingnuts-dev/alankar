/* The automation pillar's test window on Linux (tests/test_automation.py builds it with Zig, against GTK 4): the
   same as automation_form.c is on Windows. "Alankar test form", with boxes labelled Name, City, Password (a password
   box) and Notes (several lines), a read-only box Total holding 42.50, a tick box "Gift wrap", and buttons Send
   (writes what is in the boxes to sent.txt, then the window says "Sent") and Clear. Nothing here touches anything but
   sent.txt, in the folder it runs in. */

#include <gtk/gtk.h>
#include <stdio.h>

static GtkWidget *name, *city, *password, *notes, *total, *gift, *status;

static void labelled(GtkWidget *grid, const char *label, GtkWidget *box, int row) {
    GtkWidget *words = gtk_label_new(label);
    gtk_label_set_xalign(GTK_LABEL(words), 0);
    gtk_grid_attach(GTK_GRID(grid), words, 0, row, 1, 1);
    gtk_widget_set_hexpand(box, TRUE);
    gtk_grid_attach(GTK_GRID(grid), box, 1, row, 1, 1);
    gtk_accessible_update_relation(GTK_ACCESSIBLE(box), GTK_ACCESSIBLE_RELATION_LABELLED_BY, words, NULL, -1);
}

static void send(GtkButton *button, gpointer data) {
    (void)button, (void)data;
    GtkTextBuffer *buffer = gtk_text_view_get_buffer(GTK_TEXT_VIEW(notes));
    GtkTextIter start, end;
    gtk_text_buffer_get_bounds(buffer, &start, &end);
    char *lines = gtk_text_buffer_get_text(buffer, &start, &end, FALSE);
    FILE *f = fopen("sent.txt", "w");
    if (f) {
        fprintf(f, "%s|%s|%s|%d", gtk_editable_get_text(GTK_EDITABLE(name)), gtk_editable_get_text(GTK_EDITABLE(city)),
                lines, gtk_check_button_get_active(GTK_CHECK_BUTTON(gift)) ? 1 : 0);
        fclose(f);
    }
    g_free(lines);
    gtk_label_set_text(GTK_LABEL(status), "Sent");
}

static void clear(GtkButton *button, gpointer data) {
    (void)button, (void)data;
    gtk_editable_set_text(GTK_EDITABLE(name), "");
    gtk_editable_set_text(GTK_EDITABLE(city), "");
}

static void activate(GtkApplication *app, gpointer data) {
    (void)data;
    GtkWidget *window = gtk_application_window_new(app);
    gtk_window_set_title(GTK_WINDOW(window), "Alankar test form");
    gtk_window_set_default_size(GTK_WINDOW(window), 400, 340);
    GtkWidget *grid = gtk_grid_new();
    gtk_grid_set_row_spacing(GTK_GRID(grid), 6);
    gtk_grid_set_column_spacing(GTK_GRID(grid), 8);
    gtk_widget_set_margin_start(grid, 10), gtk_widget_set_margin_end(grid, 10);
    gtk_widget_set_margin_top(grid, 10), gtk_widget_set_margin_bottom(grid, 10);
    name = gtk_entry_new();
    city = gtk_entry_new();
    password = gtk_password_entry_new();
    notes = gtk_text_view_new();
    gtk_widget_set_size_request(notes, -1, 60);
    total = gtk_entry_new();
    gtk_editable_set_text(GTK_EDITABLE(total), "42.50");
    gtk_editable_set_editable(GTK_EDITABLE(total), FALSE);
    labelled(grid, "Name:", name, 0);
    labelled(grid, "City:", city, 1);
    labelled(grid, "Password:", password, 2);
    labelled(grid, "Notes:", notes, 3);
    labelled(grid, "Total:", total, 4);
    gift = gtk_check_button_new_with_label("Gift wrap");
    gtk_grid_attach(GTK_GRID(grid), gift, 1, 5, 1, 1);
    GtkWidget *buttons = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 8);
    GtkWidget *send_button = gtk_button_new_with_label("Send"), *clear_button = gtk_button_new_with_label("Clear");
    g_signal_connect(send_button, "clicked", G_CALLBACK(send), NULL);
    g_signal_connect(clear_button, "clicked", G_CALLBACK(clear), NULL);
    gtk_box_append(GTK_BOX(buttons), send_button);
    gtk_box_append(GTK_BOX(buttons), clear_button);
    gtk_grid_attach(GTK_GRID(grid), buttons, 1, 6, 1, 1);
    status = gtk_label_new("Not sent");
    gtk_grid_attach(GTK_GRID(grid), status, 1, 7, 1, 1);
    gtk_window_set_child(GTK_WINDOW(window), grid);
    gtk_window_present(GTK_WINDOW(window));
}

int main(int argc, char **argv) {
    GtkApplication *app = gtk_application_new(NULL, G_APPLICATION_NON_UNIQUE);
    g_signal_connect(app, "activate", G_CALLBACK(activate), NULL);
    int code = g_application_run(G_APPLICATION(app), argc, argv);
    g_object_unref(app);
    return code;
}
