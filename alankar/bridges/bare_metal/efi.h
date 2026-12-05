/* The parts of the UEFI specification (2.10) that Alankar OS uses, written out from the specification: the tables
   the firmware hands a program when it starts it, and the services in them. Every function the firmware gives
   uses Microsoft's way of calling functions on x86-64, which is the only way this compiler target calls them.

   What Alankar OS never uses, on purpose: anything that writes to a disk (block I/O, file systems) and anything
   that changes the computer's boot settings (SetVariable). Those services are left out of this file altogether
   (as unnamed slots), so the kernel can't reach them by mistake. */

#ifndef ALANKAR_EFI_H
#define ALANKAR_EFI_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef signed short i16;
typedef signed int i32;
typedef signed long long i64;
typedef u64 usize;
typedef u16 char16;
typedef u64 efi_status;
typedef void *efi_handle;
typedef void *efi_event;

#define EFI_SUCCESS 0ULL
#define EFI_ERROR_BIT (1ULL << 63)
#define EFI_NOT_READY (EFI_ERROR_BIT | 6)

typedef struct {
    u64 signature;
    u32 revision;
    u32 header_size;
    u32 crc32;
    u32 reserved;
} efi_table_header;

typedef struct {
    u16 scan_code;     /* a key with no letter: the arrows, Escape, the function keys */
    char16 letter;     /* the letter the key typed (0 for a key with none) */
} efi_input_key;

typedef struct efi_text_input {
    efi_status (*reset)(struct efi_text_input *self, u8 extended);
    efi_status (*read_key_stroke)(struct efi_text_input *self, efi_input_key *key);
    efi_event wait_for_key;
} efi_text_input;

typedef struct {
    i32 max_mode;
    i32 mode;
    i32 attribute;
    i32 cursor_column;
    i32 cursor_row;
    u8 cursor_visible;
} efi_text_mode;

typedef struct efi_text_output {
    efi_status (*reset)(struct efi_text_output *self, u8 extended);
    efi_status (*output_string)(struct efi_text_output *self, const char16 *text);
    efi_status (*test_string)(struct efi_text_output *self, const char16 *text);
    efi_status (*query_mode)(struct efi_text_output *self, usize mode, usize *columns, usize *rows);
    efi_status (*set_mode)(struct efi_text_output *self, usize mode);
    efi_status (*set_attribute)(struct efi_text_output *self, usize attribute);
    efi_status (*clear_screen)(struct efi_text_output *self);
    efi_status (*set_cursor_position)(struct efi_text_output *self, usize column, usize row);
    efi_status (*enable_cursor)(struct efi_text_output *self, u8 visible);
    efi_text_mode *mode;
} efi_text_output;

/* colours (foreground | background << 4) */
#define EFI_LIGHTGRAY 0x07
#define EFI_WHITE 0x0F
#define EFI_LIGHTRED 0x0C
#define EFI_YELLOW 0x0E
#define EFI_LIGHTCYAN 0x0B

typedef struct {
    u16 year;          /* 1900 - 9999 */
    u8 month;          /* 1 - 12 */
    u8 day;            /* 1 - 31 */
    u8 hour;
    u8 minute;
    u8 second;
    u8 pad1;
    u32 nanosecond;
    i16 time_zone;     /* minutes from UTC, or 2047: not known */
    u8 daylight;
    u8 pad2;
} efi_time;

typedef enum { EFI_RESET_COLD = 0, EFI_RESET_WARM = 1, EFI_RESET_SHUTDOWN = 2 } efi_reset_type;

typedef struct {
    efi_table_header header;
    efi_status (*get_time)(efi_time *time, void *capabilities);
    void *set_time;
    void *get_wakeup_time;
    void *set_wakeup_time;
    void *set_virtual_address_map;
    void *convert_pointer;
    void *get_variable;
    void *get_next_variable_name;
    void *not_used_set_variable;          /* (changes boot settings: never used) */
    void *get_next_high_monotonic_count;
    void (*reset_system)(efi_reset_type type, efi_status status, usize data_size, void *data);
} efi_runtime_services;

typedef enum { EFI_ALLOCATE_ANY_PAGES = 0 } efi_allocate_type;
typedef enum { EFI_LOADER_DATA = 2 } efi_memory_type;

#define EFI_EVT_TIMER 0x80000000u
typedef enum { EFI_TIMER_CANCEL = 0, EFI_TIMER_PERIODIC = 1, EFI_TIMER_RELATIVE = 2 } efi_timer_delay;

typedef struct {
    efi_table_header header;
    void *raise_tpl;
    void *restore_tpl;
    efi_status (*allocate_pages)(efi_allocate_type type, efi_memory_type memory_type, usize pages, u64 *address);
    efi_status (*free_pages)(u64 address, usize pages);
    void *get_memory_map;
    void *allocate_pool;
    void *free_pool;
    efi_status (*create_event)(u32 type, usize notify_tpl, void *notify, void *context, efi_event *event);
    efi_status (*set_timer)(efi_event event, efi_timer_delay type, u64 trigger_time);
    efi_status (*wait_for_event)(usize count, efi_event *events, usize *index);
    void *signal_event;
    efi_status (*close_event)(efi_event event);
    efi_status (*check_event)(efi_event event);
    void *install_protocol_interface;
    void *reinstall_protocol_interface;
    void *uninstall_protocol_interface;
    void *handle_protocol;
    void *reserved;
    void *register_protocol_notify;
    void *locate_handle;
    void *locate_device_path;
    void *install_configuration_table;
    void *load_image;
    void *start_image;
    void *exit;
    void *unload_image;
    void *exit_boot_services;
    void *get_next_monotonic_count;
    efi_status (*stall)(usize microseconds);
    efi_status (*set_watchdog_timer)(usize timeout, u64 code, usize data_size, char16 *data);
} efi_boot_services;

typedef struct {
    efi_table_header header;
    char16 *firmware_vendor;
    u32 firmware_revision;
    efi_handle console_in_handle;
    efi_text_input *con_in;
    efi_handle console_out_handle;
    efi_text_output *con_out;
    efi_handle standard_error_handle;
    efi_text_output *std_err;
    efi_runtime_services *runtime_services;
    efi_boot_services *boot_services;
    usize number_of_table_entries;
    void *configuration_table;
} efi_system_table;

#endif
