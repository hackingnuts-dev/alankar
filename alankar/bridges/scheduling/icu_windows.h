/* The part of ICU's C interface the calendar bridge uses, as Windows 10 and 11's own icu.dll gives it.

   Microsoft's compiler finds these in the Windows SDK's icu.h. Zig's compiler (MinGW-w64) has the library to link
   with (-licu) but not the header, so the few declarations needed are here, as ICU's own headers declare them
   (unicode/ucal.h, unicode/utypes.h). ICU's C interface keeps these the same from version to version, and
   Windows' icu.dll exports them under these plain names. ICU is under the Unicode licence; these are
   declarations of its interface, not its code. */

#ifndef ALANKAR_ICU_WINDOWS_H
#define ALANKAR_ICU_WINDOWS_H

#include <stdint.h>
#include <wchar.h>

typedef wchar_t UChar;          /* (UTF-16: on Windows, ICU's UChar is the same size as wchar_t) */
typedef int8_t UBool;
typedef double UDate;
typedef int UErrorCode;
typedef void UCalendar;
typedef enum UCalendarType { UCAL_TRADITIONAL = 0, UCAL_DEFAULT = 0, UCAL_GREGORIAN = 1 } UCalendarType;

#define U_ZERO_ERROR 0
#define U_FAILURE(status) ((status) > U_ZERO_ERROR)

UCalendar *ucal_open(const UChar *zone_id, int32_t length, const char *locale, UCalendarType type,
                     UErrorCode *status);
void ucal_close(UCalendar *calendar);
void ucal_clear(UCalendar *calendar);
UDate ucal_getMillis(const UCalendar *calendar, UErrorCode *status);
void ucal_setDateTime(UCalendar *calendar, int32_t year, int32_t month, int32_t day, int32_t hour, int32_t minute,
                      int32_t second, UErrorCode *status);
int32_t ucal_getCanonicalTimeZoneID(const UChar *id, int32_t length, UChar *result, int32_t capacity,
                                    UBool *is_system_id, UErrorCode *status);
int32_t ucal_getTimeZoneIDForWindowsID(const UChar *windows_id, int32_t length, const char *region, UChar *id,
                                       int32_t capacity, UErrorCode *status);

#endif
