/* The science and mathematics pillar's astronomy: satellites from their two-line elements, where they are, where
   they are in the sky from a place on the Earth, and when they pass over it; and where the Sun is.

       iss is a satellite from tle                     the elements as text: two lines, or three with a name first
       here is a place at latitude 51.48 and longitude 0 and height 46     (degrees north and east; metres)
       show where iss is at "2026-12-02 18:00:00"        its latitude, longitude and height (km) over the Earth
       show where iss is in the sky from here at "2026-12-02 18:00:00"    azimuth, elevation, distance, sunlit
       for each pass in the passes of iss over here from "2026-12-02" to "2026-12-04":
           show pass's rises joined with ", up to " joined with pass's elevation

   Orbits come from SGP4 (sgp4/SGP4.cpp: David Vallado's reference code, unchanged), with the WGS-72 constants the
   elements are made for and its improved mode ('i'), as in Vallado's own verification. Its positions (TEME, the
   frame of the elements) are turned with the Earth by Greenwich mean sidereal time (IAU 1982, UT1 taken as UTC),
   and seen from a place on the WGS-84 ellipsoid. No refraction: an elevation is geometric. The Sun's position
   is the Astronomical Almanac's low-precision one (good to about a hundredth of a degree from 1950 to 2050).

   Times are text, in UTC: "2026-12-02 18:04:31" (also with a T, fractions of a second, and a Z or " UTC" at the
   end; "2026-12-02" is midnight; "now" is the time now), and are given back the same way, to the second.

   Every function has the shape of a bridge call: int f(values, &answer, &problem, alloc).
*/

#define _CRT_SECURE_NO_WARNINGS
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <string>

#include "sgp4/SGP4.cpp"

typedef void *(*Alloc)(int64_t size);

#define EXPORT extern "C"

static const double DEGREES = 180.0 / 3.14159265358979323846;
static const double WGS84_A = 6378.137;               /* km */
static const double WGS84_F = 1 / 298.257223563;
static const double UNIX_EPOCH_JD = 2440587.5;        /* 1970-01-01 00:00 UTC */

struct Mistake {
    std::string said;
};

[[noreturn]] static void stop(const char *form, ...) {
    char text[2048];
    va_list args;
    va_start(args, form);
    vsnprintf(text, sizeof text, form, args);
    va_end(args);
    throw Mistake{ text };
}

static char *copy_text(const char *text, Alloc alloc) {
    size_t n = strlen(text);
    char *made = (char *)alloc((int64_t)n + 1);
    memcpy(made, text, n + 1);
    return made;
}

#define BEGIN try {
#define END                                                 \
    }                                                       \
    catch (const Mistake &m) {                              \
        *problem = copy_text(m.said.c_str(), alloc);        \
        return 1;                                           \
    }                                                       \
    return 0;

static double as_double(int64_t bits) {
    double d;
    memcpy(&d, &bits, sizeof d);
    return d;
}

static int64_t as_bits(double d) {
    int64_t bits;
    memcpy(&bits, &d, sizeof bits);
    return bits;
}

/* --- times: seconds since 1970-01-01 00:00 UTC (no leap seconds, as UTC is written) --------------------------- */

static int64_t days_from_civil(int64_t y, int64_t m, int64_t d) {  /* (Howard Hinnant's) */
    y -= m <= 2;
    int64_t era = (y >= 0 ? y : y - 399) / 400;
    int64_t yoe = y - era * 400;
    int64_t doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    int64_t doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

static double read_time(const char *text) {
    while (*text == ' ') text++;
    if (strcmp(text, "now") == 0) {
        struct timespec now;
        timespec_get(&now, TIME_UTC);
        return (double)now.tv_sec + now.tv_nsec / 1e9;
    }
    int year, month, day, hour = 0, minute = 0, used = 0;
    double second = 0;
    if (sscanf(text, "%4d-%2d-%2d%n", &year, &month, &day, &used) != 3) goto wrong;
    {
        const char *rest = text + used;
        if (*rest == 'T' || *rest == ' ') {
            int more = 0;
            if (sscanf(rest + 1, "%2d:%2d%n", &hour, &minute, &more) == 2) {
                rest += 1 + more;
                if (*rest == ':') {
                    char *after;
                    second = strtod(rest + 1, &after);
                    if (after == rest + 1) goto wrong;
                    rest = after;
                }
            } else if (rest[1] != '\0' && strcmp(rest, " UTC") != 0) goto wrong;
        }
        while (*rest == ' ') rest++;
        if (*rest == 'Z') rest++;
        else if (strncmp(rest, "UTC", 3) == 0) rest += 3;
        if (*rest != '\0') goto wrong;
        if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23 || minute > 59 || second >= 61)
            goto wrong;
        return (double)days_from_civil(year, month, day) * 86400.0 + hour * 3600.0 + minute * 60.0 + second;
    }
wrong:
    stop("'%s' isn't a time I can read. Write a time in UTC like \"2026-12-02 18:04:31\" (or \"2026-12-02\" for "
         "midnight, or \"now\").", text);
}

static char *time_text(double t, Alloc alloc) {
    time_t whole = (time_t)floor(t + 0.5);
    struct tm parts;
    gmtime_s(&parts, &whole);
    char text[32];
    strftime(text, sizeof text, "%Y-%m-%d %H:%M:%S", &parts);
    return copy_text(text, alloc);
}

static double julian(double t) { return t / 86400.0 + UNIX_EPOCH_JD; }

/* --- satellites ------------------------------------------------------------------------------------------------- */

struct Satellite {
    elsetrec orbit;
    char name[80];
    double epoch;   /* the elements' time, as seconds since 1970 */
};

static void trim(char *s) {
    size_t n = strlen(s);
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\r' || s[n - 1] == '\n' || s[n - 1] == '\t')) s[--n] = '\0';
}

static int checksum_right(const char *line) {
    int sum = 0;
    for (int i = 0; i < 68; i++) {
        char c = line[i];
        if (c >= '0' && c <= '9') sum += c - '0';
        else if (c == '-') sum += 1;
    }
    return line[68] >= '0' && line[68] <= '9' && sum % 10 == line[68] - '0';
}

static Satellite *make_satellite(const char *name, const char *first, const char *second) {
    char one[130] = { 0 }, two[130] = { 0 };
    snprintf(one, sizeof one, "%s", first);
    snprintf(two, sizeof two, "%s", second);
    trim(one);
    trim(two);
    if (strlen(one) < 69 || one[0] != '1' || one[1] != ' ')
        stop("The first line of a satellite's elements starts with \"1 \" and is 69 characters long, but this one is "
             "\"%s\".", one);
    if (strlen(two) < 69 || two[0] != '2' || two[1] != ' ')
        stop("The second line of a satellite's elements starts with \"2 \" and is 69 characters long, but this one is "
             "\"%s\".", two);
    if (!checksum_right(one) || !checksum_right(two))
        stop("A line of these elements has the wrong check digit at its end, so it was changed or copied wrongly: "
             "\"%s\".", checksum_right(one) ? two : one);
    if (strncmp(one + 2, two + 2, 5) != 0)
        stop("These two lines are for different satellites (%.5s and %.5s).", one + 2, two + 2);
    Satellite *s = (Satellite *)calloc(1, sizeof *s);
    if (!s) stop("There was no memory left for a satellite.");
    double start, end, step;
    SGP4Funcs::twoline2rv(one, two, 'c', 'e', 'i', wgs72, start, end, step, s->orbit);
    if (s->orbit.error)
        stop("These elements don't make an orbit SGP4 can follow (error %d).", s->orbit.error);
    s->epoch = ((s->orbit.jdsatepoch - UNIX_EPOCH_JD) + s->orbit.jdsatepochF) * 86400.0;
    snprintf(s->name, sizeof s->name, "%s", name && *name ? name : "");
    if (!s->name[0]) snprintf(s->name, sizeof s->name, "satellite %s", s->orbit.satnum);
    return s;
}

/* The elements, two lines (or three, a name first, as Celestrak gives them) in one text. */
static Satellite *satellite_from(const char *text) {
    char lines[3][160];
    int count = 0;
    const char *at = text;
    while (*at && count < 4) {
        const char *end = strchr(at, '\n');
        size_t n = end ? (size_t)(end - at) : strlen(at);
        char line[160];
        snprintf(line, sizeof line, "%.*s", (int)(n < 159 ? n : 159), at);
        trim(line);
        if (line[0]) {
            if (count == 3) stop("A satellite's elements are two lines, or three with its name first, but this text "
                                 "has more lines than that.");
            snprintf(lines[count++], 160, "%s", line);
        }
        if (!end) break;
        at = end + 1;
    }
    if (count < 2)
        stop("A satellite's elements are two lines (or three, with its name first), but this text has %d.", count);
    if (count == 2) return make_satellite("", lines[0], lines[1]);
    char *name = lines[0];
    if (name[0] == '0' && name[1] == ' ') name += 2;  /* (the "0 " some lists put before a name) */
    return make_satellite(name, lines[1], lines[2]);
}

EXPORT int alk_sat_from(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    *answer = (int64_t)(intptr_t)satellite_from((const char *)(intptr_t)values[0]);
    END
}

EXPORT int alk_sat_from_lines(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    *answer = (int64_t)(intptr_t)make_satellite("", (const char *)(intptr_t)values[0],
                                                (const char *)(intptr_t)values[1]);
    END
}

EXPORT char *alk_sat_text(void *value, Alloc alloc) {
    Satellite *s = (Satellite *)value;
    if (!s) return copy_text("nothing", alloc);
    char text[256];
    time_t whole = (time_t)floor(s->epoch + 0.5);
    struct tm parts;
    gmtime_s(&parts, &whole);
    char when[32];
    strftime(when, sizeof when, "%Y-%m-%d %H:%M:%S", &parts);
    snprintf(text, sizeof text, "%s (number %s, elements of %s UTC)", s->name, s->orbit.satnum, when);
    return copy_text(text, alloc);
}

/* Where it is at time t, in the frame of the elements (TEME), km and km/s. */
static void propagate(Satellite *s, double t, double r[3], double v[3]) {
    double minutes = (t - s->epoch) / 60.0;
    if (!SGP4Funcs::sgp4(s->orbit, minutes, r, v) || s->orbit.error) {
        int e = s->orbit.error;
        s->orbit.error = 0;
        stop("SGP4 can't say where %s is %.1f days from its elements' time: %s.", s->name, minutes / 1440.0,
             e == 6 ? "it will have come down by then" : e == 1 || e == 3 ? "its orbit has become impossible"
                                                                           : "its orbit can't be worked out");
    }
}

/* From the frame of the elements to the Earth's own (turned by Greenwich mean sidereal time). */
static void to_earth(double t, const double in[3], double out[3]) {
    double g = SGP4Funcs::gstime_SGP4(julian(t));
    out[0] = cos(g) * in[0] + sin(g) * in[1];
    out[1] = -sin(g) * in[0] + cos(g) * in[1];
    out[2] = in[2];
}

/* --- places on the Earth (WGS-84) ----------------------------------------------------------------------------- */

struct Place {   /* a record of the program's: 8 bytes a field (the maps pillar's place too, with its name) */
    double latitude, longitude, height;
    const char *name;
};

static void place_xyz(const Place *p, double out[3]) {
    double lat = p->latitude / DEGREES, lon = p->longitude / DEGREES, h = p->height / 1000.0;
    double e2 = WGS84_F * (2 - WGS84_F);
    double n = WGS84_A / sqrt(1 - e2 * sin(lat) * sin(lat));
    out[0] = (n + h) * cos(lat) * cos(lon);
    out[1] = (n + h) * cos(lat) * sin(lon);
    out[2] = (n * (1 - e2) + h) * sin(lat);
}

static void check_place(const Place *p) {
    if (!p) stop("This place is nothing.");
    if (!(p->latitude >= -90 && p->latitude <= 90))
        stop("A latitude is between -90 and 90 degrees, but this one is %g.", p->latitude);
    if (!(p->longitude >= -360 && p->longitude <= 360))
        stop("A longitude is between -180 and 180 degrees, but this one is %g.", p->longitude);
}

/* Azimuth (degrees from north, through east), elevation (degrees) and distance (km) of a point in the Earth's frame. */
static void look(const Place *p, const double at[3], double *azimuth, double *elevation, double *distance) {
    double here[3], d[3];
    place_xyz(p, here);
    for (int i = 0; i < 3; i++) d[i] = at[i] - here[i];
    double lat = p->latitude / DEGREES, lon = p->longitude / DEGREES;
    double east = -sin(lon) * d[0] + cos(lon) * d[1];
    double north = -sin(lat) * cos(lon) * d[0] - sin(lat) * sin(lon) * d[1] + cos(lat) * d[2];
    double up = cos(lat) * cos(lon) * d[0] + cos(lat) * sin(lon) * d[1] + sin(lat) * d[2];
    double range = sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    double az = atan2(east, north) * DEGREES;
    *azimuth = az < 0 ? az + 360 : az;
    *elevation = asin(up / range) * DEGREES;
    *distance = range;
}

/* --- the Sun --------------------------------------------------------------------------------------------------- */

/* Where the Sun is (in the frame of the elements, km), by the Astronomical Almanac's low-precision formulae. */
static void sun_position(double t, double out[3]) {
    double n = julian(t) - 2451545.0;
    double L = fmod(280.460 + 0.9856474 * n, 360.0) / DEGREES;
    double g = fmod(357.528 + 0.9856003 * n, 360.0) / DEGREES;
    double lambda = L + (1.915 * sin(g) + 0.020 * sin(2 * g)) / DEGREES;
    double epsilon = (23.439 - 0.0000004 * n) / DEGREES;
    double r = (1.00014 - 0.01671 * cos(g) - 0.00014 * cos(2 * g)) * 149597870.7;
    out[0] = r * cos(lambda);
    out[1] = r * cos(epsilon) * sin(lambda);
    out[2] = r * sin(epsilon) * sin(lambda);
}

/* Is a satellite at r (in the frame of the elements) in sunlight? (Outside the Earth's shadow, taken as a
   cylinder.) */
static int sunlit(double t, const double r[3]) {
    double sun[3];
    sun_position(t, sun);
    double length = sqrt(sun[0] * sun[0] + sun[1] * sun[1] + sun[2] * sun[2]);
    double along = (r[0] * sun[0] + r[1] * sun[1] + r[2] * sun[2]) / length;
    if (along >= 0) return 1;
    double across2 = r[0] * r[0] + r[1] * r[1] + r[2] * r[2] - along * along;
    return across2 > WGS84_A * WGS84_A;
}

static double sun_elevation(const Place *p, double t) {
    double sun[3], earth[3], az, el, d;
    sun_position(t, sun);
    to_earth(t, sun, earth);
    look(p, earth, &az, &el, &d);
    return el;
}

/* --- records given back ---------------------------------------------------------------------------------------- */

struct GroundRecord { double latitude, longitude, height; };
struct SkyRecord { double azimuth, elevation, distance; int64_t sunlit; };
struct PassRecord {
    char *rises, *highest, *sets;
    double elevation, azimuth, rise_azimuth, set_azimuth;
    int64_t visible;
};
struct List { int64_t length, capacity; int64_t *items; };

static void *made(size_t size, Alloc alloc) {
    void *m = alloc((int64_t)size);
    memset(m, 0, size);
    return m;
}

EXPORT int alk_sat_place(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Place *p = (Place *)made(sizeof(Place), alloc);
    p->latitude = as_double(values[0]);
    p->longitude = as_double(values[1]);
    p->height = as_double(values[2]);
    p->name = (const char *)made(1, alloc);  /* (no name: "") */
    check_place(p);
    if (p->longitude > 180) p->longitude -= 360;
    if (p->longitude < -180) p->longitude += 360;
    *answer = (int64_t)(intptr_t)p;
    END
}

/* Latitude, longitude (geodetic, WGS-84) and height (km) of a point in the Earth's frame. */
static void ground(const double at[3], GroundRecord *g) {
    double e2 = WGS84_F * (2 - WGS84_F);
    double p = sqrt(at[0] * at[0] + at[1] * at[1]);
    double lat = atan2(at[2], p * (1 - e2)), h = 0;
    for (int i = 0; i < 10; i++) {
        double n = WGS84_A / sqrt(1 - e2 * sin(lat) * sin(lat));
        h = p / cos(lat) - n;
        lat = atan2(at[2], p * (1 - e2 * n / (n + h)));
    }
    g->latitude = lat * DEGREES;
    g->longitude = atan2(at[1], at[0]) * DEGREES;
    g->height = h;
}

EXPORT int alk_sat_where(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Satellite *s = (Satellite *)(intptr_t)values[0];
    double t = read_time((const char *)(intptr_t)values[1]), r[3], v[3], earth[3];
    propagate(s, t, r, v);
    to_earth(t, r, earth);
    GroundRecord *g = (GroundRecord *)made(sizeof *g, alloc);
    ground(earth, g);
    *answer = (int64_t)(intptr_t)g;
    END
}

EXPORT int alk_sat_sky(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Satellite *s = (Satellite *)(intptr_t)values[0];
    Place *p = (Place *)(intptr_t)values[1];
    check_place(p);
    double t = read_time((const char *)(intptr_t)values[2]), r[3], v[3], earth[3];
    propagate(s, t, r, v);
    to_earth(t, r, earth);
    SkyRecord *sky = (SkyRecord *)made(sizeof *sky, alloc);
    look(p, earth, &sky->azimuth, &sky->elevation, &sky->distance);
    sky->sunlit = sunlit(t, r);
    *answer = (int64_t)(intptr_t)sky;
    END
}

EXPORT int alk_sat_sun(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Place *p = (Place *)(intptr_t)values[0];
    check_place(p);
    double t = read_time((const char *)(intptr_t)values[1]), sun[3], earth[3];
    sun_position(t, sun);
    to_earth(t, sun, earth);
    SkyRecord *sky = (SkyRecord *)made(sizeof *sky, alloc);
    look(p, earth, &sky->azimuth, &sky->elevation, &sky->distance);
    sky->sunlit = 1;
    *answer = (int64_t)(intptr_t)sky;
    END
}

/* Its position and velocity in the frame of the elements (TEME), some minutes from the elements' time: x, y, z in
   km, then their speeds in km/s. (For checking against Vallado's published answers.) */
EXPORT int alk_sat_state(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Satellite *s = (Satellite *)(intptr_t)values[0];
    double minutes = as_double(values[1]), r[3], v[3];
    propagate(s, s->epoch + minutes * 60.0, r, v);
    List *list = (List *)made(sizeof *list, alloc);
    list->length = 6;
    list->capacity = 6;
    list->items = (int64_t *)alloc(6 * 8);
    for (int i = 0; i < 3; i++) {
        list->items[i] = as_bits(r[i]);
        list->items[3 + i] = as_bits(v[i]);
    }
    *answer = (int64_t)(intptr_t)list;
    END
}

/* --- passes ---------------------------------------------------------------------------------------------------- */

struct Sky {   /* a satellite seen from a place, for finding its passes */
    Satellite *s;
    const Place *p;
    double above;   /* the elevation that counts as risen */
};

static double height_over(const Sky *sky, double t, double *azimuth = nullptr) {
    double r[3], v[3], earth[3], az, el, d;
    propagate(sky->s, t, r, v);
    to_earth(t, r, earth);
    look(sky->p, earth, &az, &el, &d);
    if (azimuth) *azimuth = az;
    return el - sky->above;
}

/* The time between a and b where the elevation crosses the line (one side at a, the other at b). */
static double crossing(const Sky *sky, double a, double b) {
    double fa = height_over(sky, a);
    for (int i = 0; i < 60 && b - a > 1e-4; i++) {
        double m = (a + b) / 2, fm = height_over(sky, m);
        if ((fm < 0) == (fa < 0)) {
            a = m;
            fa = fm;
        } else b = m;
    }
    return (a + b) / 2;
}

/* The time of the highest point between a and b (golden-section search). */
static double highest(const Sky *sky, double a, double b) {
    const double g = (sqrt(5.0) - 1) / 2;
    double c = b - g * (b - a), d = a + g * (b - a), fc = height_over(sky, c), fd = height_over(sky, d);
    while (b - a > 1e-3) {
        if (fc > fd) {
            b = d;
            d = c;
            fd = fc;
            c = b - g * (b - a);
            fc = height_over(sky, c);
        } else {
            a = c;
            c = d;
            fc = fd;
            d = a + g * (b - a);
            fd = height_over(sky, d);
        }
    }
    return (a + b) / 2;
}

/* Could anyone see it, somewhere in the pass? (It is in sunlight while the sky at the place is dark: the Sun more
   than 6 degrees below the horizon.) */
static int visible(const Sky *sky, double rises, double sets) {
    for (double t = rises; t <= sets; t += 10) {
        double r[3], v[3];
        propagate(sky->s, t, r, v);
        if (sunlit(t, r) && sun_elevation(sky->p, t) < -6) return 1;
    }
    return 0;
}

/* The passes of a satellite over a place that rise between two times: when it rises above the elevation given,
   is highest and sets, and where. Found by looking every so often (often enough that no pass fits between two
   looks unless it barely clears the line), then each time found to a millisecond. */
EXPORT int alk_sat_passes(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    BEGIN
    Sky sky = { (Satellite *)(intptr_t)values[0], (const Place *)(intptr_t)values[1], as_double(values[4]) };
    check_place(sky.p);
    double from = read_time((const char *)(intptr_t)values[2]), to = read_time((const char *)(intptr_t)values[3]);
    if (to < from) stop("The passes are looked for from one time to a later one, but these are the wrong way round.");
    if (to - from > 366 * 86400.0) stop("Passes are looked for over at most a year at a time.");
    if (!(sky.above > -90 && sky.above < 90)) stop("An elevation is between -90 and 90 degrees.");
    double period = 2 * 3.14159265358979323846 / sky.s->orbit.no_kozai * 60;  /* (seconds) */
    double step = fmin(60.0, period / 80);
    List *list = (List *)made(sizeof *list, alloc);
    list->capacity = 16;
    list->items = (int64_t *)alloc(list->capacity * 8);
    double t = from, before = height_over(&sky, t);
    double earlier = before;
    while (t < to) {
        double next = fmin(t + step, to), now = height_over(&sky, next);
        double rise = NAN, top = NAN;
        if (before < 0 && now >= 0) rise = crossing(&sky, t, next);
        else if (before < 0 && now < 0 && before > earlier && before > now) {
            /* (a pass that may clear the line only between two looks: its highest point decides) */
            double m = highest(&sky, t - step, next);
            if (height_over(&sky, m) >= 0) {
                top = m;
                rise = crossing(&sky, t - step, m);
            }
        }
        if (!isnan(rise) && rise >= from && rise <= to) {
            /* follow it until it sets (even after `to`) */
            double a = isnan(top) ? next : top, fa = height_over(&sky, a), best = a, fbest = fa;
            while (fa >= 0) {
                double b = a + step, fb = height_over(&sky, b);
                if (fb > fbest) {
                    best = b;
                    fbest = fb;
                }
                if (fb < 0) {
                    double set = crossing(&sky, a, b);
                    double highest_at = isnan(top) ? highest(&sky, fmax(rise, best - step), fmin(set, best + step)) : top;
                    if (list->length == list->capacity) {
                        int64_t *more = (int64_t *)alloc(list->capacity * 2 * 8);
                        memcpy(more, list->items, list->length * 8);
                        list->items = more;
                        list->capacity *= 2;
                    }
                    PassRecord *pass = (PassRecord *)made(sizeof *pass, alloc);
                    pass->rises = time_text(rise, alloc);
                    pass->highest = time_text(highest_at, alloc);
                    pass->sets = time_text(set, alloc);
                    pass->elevation = height_over(&sky, highest_at, &pass->azimuth) + sky.above;
                    height_over(&sky, rise, &pass->rise_azimuth);
                    height_over(&sky, set, &pass->set_azimuth);
                    pass->visible = visible(&sky, rise, set);
                    list->items[list->length++] = (int64_t)(intptr_t)pass;
                    t = b;
                    before = fb;
                    earlier = fb;
                    break;
                }
                a = b;
                fa = fb;
                if (a - rise > 86400) stop("%s stays above %g degrees for more than a day here, so it has no passes.",
                                           sky.s->name, sky.above);
            }
            if (t >= next) continue;
        }
        earlier = before;
        before = now;
        t = next;
    }
    *answer = (int64_t)(intptr_t)list;
    END
}
