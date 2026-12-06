/* The maps and location pillar's bridge: places on the Earth (latitude and longitude), distances over the globe,
   routes by road from one place to another, places and routes read from and written to GPX and GeoJSON files, and
   maps of them, drawn in a window or saved as a PNG picture. Each is one bridge call:
       int alk_map_...(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
   Records are made with alloc, a field in each 8 bytes (text as char *, decimals as double bits, records and lists
   as pointers), and lists as {length, capacity, items}.

       a place     latitude, longitude (degrees, north and east), height (metres), name
                   (the science pillar's place, with its name: alankar/bridges/science/pillar.py)
       a route     start and end (places), kilometres, description ("about 420 km by major roads"), and the points
                   along it (places, from the start to the end)

   Finding a place by its name, finding a route, and the map drawn under places come from the map data: a folder
   called map-data next to the program (alankar/bridges/maps/__init__.py puts it there; it is made by 'alankar
   install maps', alankar/bridges/maps/data.py). It says in about.txt what its roads are ("major roads") and how to
   credit it, so a program's sentences never name the data: more detailed data, such as an OpenStreetMap extract of
   a region, can take its place without any program changing. Nothing here uses the network: no place, and no
   location, is ever sent anywhere.

   Distances are over the WGS-84 ellipsoid (Vincenty's formulas; the great circle for the rare pairs of nearly
   opposite places where they don't settle). A route is found by A* over the road network, from the road points
   nearest each place (joined to them in a straight line), and is always described as approximate. */

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include <windows.h>
#include <windowsx.h>
#include <wincodec.h>
#define SLASH L"\\"
#else  /* (on Linux: maps drawn with cairo, and shown with GTK 4, in a program that does so: see "drawing a map") */
#include <sys/stat.h>
#include <unistd.h>
#define SLASH L"/"
#endif

#include <ctype.h>
#include <errno.h>
#include <float.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *(*Alloc)(int64_t);
typedef struct { int64_t length, capacity; int64_t *items; } List;

#define PI 3.14159265358979323846
#define RADIANS (PI / 180.0)
#define EARTH_KM 6371.0088                 /* the mean radius, for the great circle */
#define WGS84_A 6378137.0
#define WGS84_F (1 / 298.257223563)

enum { P_LATITUDE, P_LONGITUDE, P_HEIGHT, P_NAME, PLACE_FIELDS };
enum { R_START, R_END, R_KILOMETRES, R_DESCRIPTION, R_POINTS, ROUTE_FIELDS };

/* --- giving answers ------------------------------------------------------------------------------------------- */

static int64_t bits(double d) {
    int64_t b;
    memcpy(&b, &d, 8);
    return b;
}

static double decimal(int64_t b) {
    double d;
    memcpy(&d, &b, 8);
    return d;
}

static char *text(const char *s, Alloc alloc) {
    size_t n = strlen(s);
    char *t = (char *)alloc((int64_t)n + 1);
    memcpy(t, s, n + 1);
    return t;
}

static int64_t *record(int fields, Alloc alloc) {
    int64_t *r = (int64_t *)alloc(fields * 8);
    memset(r, 0, fields * 8);
    return r;
}

static List *list(int64_t capacity, Alloc alloc) {
    List *l = (List *)alloc(sizeof(List));
    l->length = 0;
    l->capacity = capacity > 0 ? capacity : 1;
    l->items = (int64_t *)alloc(l->capacity * 8);
    return l;
}

static void push(List *l, int64_t item, Alloc alloc) {
    if (l->length == l->capacity) {
        int64_t *more = (int64_t *)alloc(l->capacity * 2 * 8);
        memcpy(more, l->items, l->length * 8);
        l->items = more;
        l->capacity *= 2;
    }
    l->items[l->length++] = item;
}

static int fail(char **problem, Alloc alloc, const char *format, ...) {
    char said[900];
    va_list args;
    va_start(args, format);
    vsnprintf(said, sizeof said, format, args);
    va_end(args);
    *problem = text(said, alloc);
    return 1;
}

static const char *text_of(int64_t value) { return value ? (const char *)(intptr_t)value : ""; }

static int64_t *place(double latitude, double longitude, double height, const char *name, Alloc alloc) {
    int64_t *p = record(PLACE_FIELDS, alloc);
    p[P_LATITUDE] = bits(latitude);
    p[P_LONGITUDE] = bits(longitude);
    p[P_HEIGHT] = bits(height);
    p[P_NAME] = (int64_t)(intptr_t)text(name ? name : "", alloc);
    return p;
}

typedef struct { double latitude, longitude, height; const char *name; } Point;

static Point point_of(int64_t value) {
    const int64_t *p = (const int64_t *)(intptr_t)value;
    Point q = {decimal(p[P_LATITUDE]), decimal(p[P_LONGITUDE]), decimal(p[P_HEIGHT]), text_of(p[P_NAME])};
    return q;
}

static int check_point(double latitude, double longitude, char **problem, Alloc alloc) {
    if (!isfinite(latitude) || latitude < -90 || latitude > 90)
        return fail(problem, alloc, "A latitude is from -90 (the South Pole) to 90 (the North Pole), not %g.", latitude);
    if (!isfinite(longitude) || longitude < -180 || longitude > 180)
        return fail(problem, alloc, "A longitude is from -180 to 180 (west is minus), not %g.", longitude);
    return 0;
}

static wchar_t *wide(const char *utf8) {
    int n = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, NULL, 0);
    wchar_t *w = (wchar_t *)malloc((size_t)(n > 0 ? n : 1) * sizeof(wchar_t));
    if (n <= 0 || !MultiByteToWideChar(CP_UTF8, 0, utf8, -1, w, n)) w[0] = 0;
    return w;
}

/* --- distances on the Earth ----------------------------------------------------------------------------------- */

static double great_circle_km(double lat1, double lon1, double lat2, double lon2) {
    double p1 = lat1 * RADIANS, p2 = lat2 * RADIANS, dp = p2 - p1, dl = (lon2 - lon1) * RADIANS;
    double h = sin(dp / 2) * sin(dp / 2) + cos(p1) * cos(p2) * sin(dl / 2) * sin(dl / 2);
    return 2 * EARTH_KM * asin(sqrt(h < 1 ? h : 1));
}

/* Vincenty's inverse formula on WGS-84, in kilometres (the great circle if it doesn't settle) */
static double distance_km(double lat1, double lon1, double lat2, double lon2) {
    const double a = WGS84_A, f = WGS84_F, b = a * (1 - f);
    double L = (lon2 - lon1) * RADIANS;
    double U1 = atan((1 - f) * tan(lat1 * RADIANS)), U2 = atan((1 - f) * tan(lat2 * RADIANS));
    double sinU1 = sin(U1), cosU1 = cos(U1), sinU2 = sin(U2), cosU2 = cos(U2);
    double lambda = L, previous;
    double sinSigma = 0, cosSigma = 0, sigma = 0, cosSqAlpha = 0, cos2SigmaM = 0;
    for (int tries = 0; tries < 200; tries++) {
        double sinLambda = sin(lambda), cosLambda = cos(lambda);
        double x = cosU2 * sinLambda, y = cosU1 * sinU2 - sinU1 * cosU2 * cosLambda;
        sinSigma = sqrt(x * x + y * y);
        if (sinSigma == 0) return 0;  /* (the same place) */
        cosSigma = sinU1 * sinU2 + cosU1 * cosU2 * cosLambda;
        sigma = atan2(sinSigma, cosSigma);
        double sinAlpha = cosU1 * cosU2 * sinLambda / sinSigma;
        cosSqAlpha = 1 - sinAlpha * sinAlpha;
        cos2SigmaM = cosSqAlpha != 0 ? cosSigma - 2 * sinU1 * sinU2 / cosSqAlpha : 0;
        double C = f / 16 * cosSqAlpha * (4 + f * (4 - 3 * cosSqAlpha));
        previous = lambda;
        lambda = L + (1 - C) * f * sinAlpha *
                 (sigma + C * sinSigma * (cos2SigmaM + C * cosSigma * (-1 + 2 * cos2SigmaM * cos2SigmaM)));
        if (fabs(lambda - previous) < 1e-12) {
            double uSq = cosSqAlpha * (a * a - b * b) / (b * b);
            double A = 1 + uSq / 16384 * (4096 + uSq * (-768 + uSq * (320 - 175 * uSq)));
            double B = uSq / 1024 * (256 + uSq * (-128 + uSq * (74 - 47 * uSq)));
            double deltaSigma = B * sinSigma * (cos2SigmaM + B / 4 * (cosSigma * (-1 + 2 * cos2SigmaM * cos2SigmaM) -
                                B / 6 * cos2SigmaM * (-3 + 4 * sinSigma * sinSigma) *
                                (-3 + 4 * cos2SigmaM * cos2SigmaM)));
            return b * A * (sigma - deltaSigma) / 1000.0;
        }
    }
    return great_circle_km(lat1, lon1, lat2, lon2);  /* (nearly opposite sides of the Earth) */
}

/* --- the map data --------------------------------------------------------------------------------------------- */

typedef struct { char *name, *plain, *country, *code; double latitude, longitude, population; } Town;
typedef struct { int32_t a, b, first, count; double km; } Road;
typedef struct { uint8_t kind; int32_t count; float *xy; float west, south, east, north; } Ring;  /* xy: lon, lat */

static struct {
    int tried, found;
    wchar_t folder[MAX_PATH];
    char roads_are[120], credit[200], name[200];
    Town *towns;
    int towns_count;
    int nodes, roads_count, points;
    double *node;          /* latitude, longitude */
    Road *road;
    float *point;          /* latitude, longitude */
    int *first_out, *out;  /* each node's roads: out[first_out[n] .. first_out[n + 1]) (road numbers) */
    int *part;             /* the piece of the network each node is in */
    Ring *rings;
    int rings_count;
} data;

static char *read_whole(const wchar_t *path, size_t *size) {
    FILE *f = _wfopen(path, L"rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    char *buffer = (char *)malloc((size_t)(n > 0 ? n : 0) + 1);
    size_t got = n > 0 ? fread(buffer, 1, (size_t)n, f) : 0;
    fclose(f);
    buffer[got] = 0;
    if (size) *size = got;
    return buffer;
}

static void data_path(const wchar_t *name, wchar_t *out) {
    _snwprintf(out, MAX_PATH, L"%ls" SLASH L"%ls", data.folder, name);
    out[MAX_PATH - 1] = 0;
}

static char *dup_text(const char *s, size_t n) {
    char *t = (char *)malloc(n + 1);
    memcpy(t, s, n);
    t[n] = 0;
    return t;
}

static void read_about(void) {
    wchar_t path[MAX_PATH];
    data_path(L"about.txt", path);
    char *about = read_whole(path, NULL);
    snprintf(data.roads_are, sizeof data.roads_are, "roads");
    if (!about) return;
    for (char *line = strtok(about, "\r\n"); line; line = strtok(NULL, "\r\n")) {
        char *equals = strchr(line, '=');
        if (!equals || line[0] == '#') continue;
        char *key = line, *value = equals + 1;
        char *end = equals;
        while (end > key && isspace((unsigned char)end[-1])) end--;
        *end = 0;
        while (isspace((unsigned char)*value)) value++;
        if (!strcmp(key, "roads")) snprintf(data.roads_are, sizeof data.roads_are, "%s", value);
        else if (!strcmp(key, "credit")) snprintf(data.credit, sizeof data.credit, "%s", value);
        else if (!strcmp(key, "name")) snprintf(data.name, sizeof data.name, "%s", value);
    }
    free(about);
}

static void read_towns(void) {
    wchar_t path[MAX_PATH];
    data_path(L"places.txt", path);
    char *all = read_whole(path, NULL);
    if (!all) return;
    int room = 1024;
    data.towns = (Town *)malloc(room * sizeof(Town));
    char *line = all;
    while (*line) {
        char *next = strchr(line, '\n');
        if (next) *next = 0;
        char *field[7] = {0};
        int count = 0;
        for (char *f = line; count < 7;) {
            field[count++] = f;
            char *tab = strchr(f, '\t');
            if (!tab) break;
            *tab = 0;
            f = tab + 1;
        }
        if (count >= 6 && line[0] != '#') {
            if (data.towns_count == room) data.towns = (Town *)realloc(data.towns, (room *= 2) * sizeof(Town));
            Town *t = &data.towns[data.towns_count++];
            for (int i = 0; i < 4; i++) {
                size_t n = strlen(field[i]);
                while (n && (field[i][n - 1] == '\r')) n--;
                (&t->name)[i] = dup_text(field[i], n);
            }
            t->latitude = atof(field[4]);
            t->longitude = atof(field[5]);
            t->population = count > 6 ? atof(field[6]) : 0;
        }
        if (!next) break;
        line = next + 1;
    }
    free(all);
}

static int read_roads(void) {
    wchar_t path[MAX_PATH];
    data_path(L"roads.bin", path);
    size_t size = 0;
    char *all = read_whole(path, &size);
    if (!all) return 0;
    int32_t head[3];
    if (size < 20 || memcmp(all, "ALKRD001", 8)) { free(all); return 0; }
    memcpy(head, all + 8, 12);
    size_t need = 20 + (size_t)head[0] * 16 + (size_t)head[1] * 24 + (size_t)head[2] * 8;
    if (head[0] < 0 || head[1] < 0 || head[2] < 0 || size < need) { free(all); return 0; }
    data.nodes = head[0], data.roads_count = head[1], data.points = head[2];
    const char *at = all + 20;
    data.node = (double *)malloc((size_t)data.nodes * 16 + 16);
    memcpy(data.node, at, (size_t)data.nodes * 16);
    at += (size_t)data.nodes * 16;
    data.road = (Road *)malloc((size_t)data.roads_count * sizeof(Road) + sizeof(Road));
    for (int i = 0; i < data.roads_count; i++, at += 24) {
        Road *r = &data.road[i];
        memcpy(&r->a, at, 4), memcpy(&r->b, at + 4, 4), memcpy(&r->km, at + 8, 8);
        memcpy(&r->first, at + 16, 4), memcpy(&r->count, at + 20, 4);
        if (r->a < 0 || r->a >= data.nodes || r->b < 0 || r->b >= data.nodes || r->first < 0 || r->count < 2 ||
            (int64_t)r->first + r->count > data.points) {
            free(all);
            data.nodes = data.roads_count = 0;
            return 0;
        }
    }
    data.point = (float *)malloc((size_t)data.points * 8 + 8);
    memcpy(data.point, at, (size_t)data.points * 8);
    free(all);
    /* each node's roads */
    data.first_out = (int *)calloc((size_t)data.nodes + 1, sizeof(int));
    for (int i = 0; i < data.roads_count; i++) data.first_out[data.road[i].a + 1]++, data.first_out[data.road[i].b + 1]++;
    for (int n = 0; n < data.nodes; n++) data.first_out[n + 1] += data.first_out[n];
    data.out = (int *)malloc((size_t)data.first_out[data.nodes] * sizeof(int) + sizeof(int));
    int *filled = (int *)calloc((size_t)data.nodes + 1, sizeof(int));
    for (int i = 0; i < data.roads_count; i++) {
        data.out[data.first_out[data.road[i].a] + filled[data.road[i].a]++] = i;
        data.out[data.first_out[data.road[i].b] + filled[data.road[i].b]++] = i;
    }
    free(filled);
    /* the pieces of the network (roads on an island are a piece of their own) */
    data.part = (int *)malloc((size_t)data.nodes * sizeof(int) + sizeof(int));
    for (int n = 0; n < data.nodes; n++) data.part[n] = -1;
    int *stack = (int *)malloc((size_t)data.nodes * sizeof(int) + sizeof(int));
    for (int n = 0, parts = 0; n < data.nodes; n++) {
        if (data.part[n] >= 0) continue;
        int top = 0;
        stack[top++] = n;
        data.part[n] = parts;
        while (top) {
            int at_node = stack[--top];
            for (int k = data.first_out[at_node]; k < data.first_out[at_node + 1]; k++) {
                const Road *r = &data.road[data.out[k]];
                int other = r->a == at_node ? r->b : r->a;
                if (data.part[other] < 0) data.part[other] = parts, stack[top++] = other;
            }
        }
        parts++;
    }
    free(stack);
    return 1;
}

static void read_shapes(void) {
    wchar_t path[MAX_PATH];
    data_path(L"shapes.bin", path);
    size_t size = 0;
    char *all = read_whole(path, &size);
    if (!all) return;
    if (size < 12 || memcmp(all, "ALKSH001", 8)) { free(all); return; }
    int32_t rings;
    memcpy(&rings, all + 8, 4);
    data.rings = (Ring *)calloc((size_t)(rings > 0 ? rings : 1), sizeof(Ring));
    const char *at = all + 12, *end = all + size;
    for (int i = 0; i < rings && at + 5 <= end; i++) {
        Ring *r = &data.rings[data.rings_count];
        r->kind = (uint8_t)at[0];
        memcpy(&r->count, at + 1, 4);
        at += 5;
        if (r->count < 2 || at + (size_t)r->count * 8 > end) break;
        r->xy = (float *)malloc((size_t)r->count * 8);
        memcpy(r->xy, at, (size_t)r->count * 8);
        at += (size_t)r->count * 8;
        r->west = r->south = FLT_MAX, r->east = r->north = -FLT_MAX;
        for (int k = 0; k < r->count; k++) {
            float x = r->xy[2 * k], y = r->xy[2 * k + 1];
            if (x < r->west) r->west = x;
            if (x > r->east) r->east = x;
            if (y < r->south) r->south = y;
            if (y > r->north) r->north = y;
        }
        data.rings_count++;
    }
    free(all);
}

/* the map data next to the program (map-data), read the first time it is needed; 0 if there is none */
static int map_data(void) {
    if (data.tried) return data.found;
    data.tried = 1;
#ifdef _WIN32
    wchar_t exe[MAX_PATH];
    DWORD n = GetModuleFileNameW(NULL, exe, MAX_PATH);
    if (!n || n >= MAX_PATH) return 0;
    wchar_t *slash = wcsrchr(exe, L'\\');
    if (slash) *slash = 0;
    _snwprintf(data.folder, MAX_PATH, L"%ls\\map-data", exe);
    data.folder[MAX_PATH - 1] = 0;
    DWORD kind = GetFileAttributesW(data.folder);
    if (kind == INVALID_FILE_ATTRIBUTES || !(kind & FILE_ATTRIBUTE_DIRECTORY)) return 0;
#else
    char exe[MAX_PATH];
    ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1);
    if (n <= 0) return 0;
    exe[n] = 0;
    char *slash = strrchr(exe, '/');
    if (slash) *slash = 0;
    char folder[MAX_PATH + 16];
    snprintf(folder, sizeof folder, "%s/map-data", exe);
    struct stat kind;
    if (stat(folder, &kind) || !S_ISDIR(kind.st_mode)) return 0;
    MultiByteToWideChar(CP_UTF8, 0, folder, -1, data.folder, MAX_PATH);
#endif
    data.found = 1;
    read_about();
    read_towns();
    read_roads();
    read_shapes();
    return 1;
}

static const char NO_DATA[] = "This needs the map data, which isn't next to the program (a folder called map-data). "
                              "Run 'alankar install maps', then build the program again.";

/* --- places --------------------------------------------------------------------------------------------------- */

/* a place "Home" at latitude 51.5 and longitude -0.12 */
__declspec(dllexport) int alk_map_place(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    double latitude = decimal(values[1]), longitude = decimal(values[2]);
    if (check_point(latitude, longitude, problem, alloc)) return 1;
    *answer = (int64_t)(intptr_t)place(latitude, longitude, 0, text_of(values[0]), alloc);
    return 0;
}

/* the same, ignoring case and spaces at either end */
static int same_words(const char *a, const char *b) {
    while (isspace((unsigned char)*a)) a++;
    while (isspace((unsigned char)*b)) b++;
    size_t na = strlen(a), nb = strlen(b);
    while (na && isspace((unsigned char)a[na - 1])) na--;
    while (nb && isspace((unsigned char)b[nb - 1])) nb--;
    if (na != nb) return 0;
    for (size_t i = 0; i < na; i++)
        if (tolower((unsigned char)a[i]) != tolower((unsigned char)b[i])) return 0;
    return 1;
}

/* 12,345: a whole number with its thousands marked */
static void grouped(long long number, char *out) {
    char digits[32];
    snprintf(digits, sizeof digits, "%lld", number);
    int n = (int)strlen(digits), o = 0;
    for (int i = 0; i < n; i++) {
        out[o++] = digits[i];
        if ((n - i - 1) % 3 == 0 && i != n - 1 && digits[i] != '-') out[o++] = ',';
    }
    out[o] = 0;
}

/* the place "Paris" (or "Paris, France"): the town or city with that name in the map data, the biggest if there are
   several */
__declspec(dllexport) int alk_map_find(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *asked = text_of(values[0]);
    if (!map_data()) return fail(problem, alloc, "%s", NO_DATA);
    char name[300], country[300] = "";
    snprintf(name, sizeof name, "%s", asked);
    char *comma = strrchr(name, ',');
    if (comma) {
        snprintf(country, sizeof country, "%s", comma + 1);
        *comma = 0;
    }
    const Town *best = NULL;
    for (int i = 0; i < data.towns_count; i++) {
        const Town *t = &data.towns[i];
        if (!same_words(t->name, name) && !same_words(t->plain, name)) continue;
        if (country[0] && !same_words(t->country, country) && !same_words(t->code, country)) continue;
        if (!best || t->population > best->population) best = t;
    }
    if (!best) {
        char count[48];
        grouped(data.towns_count, count);
        return fail(problem, alloc, "The map data (%s%s%s towns and cities) has no place called \"%s\". Check the "
                    "spelling, or give the place by its latitude and longitude: 'a place \"%s\" at latitude ... and "
                    "longitude ...'.", data.name, data.name[0] ? ": " : "", count, asked, name);
    }
    *answer = (int64_t)(intptr_t)place(best->latitude, best->longitude, 0, best->name, alloc);
    return 0;
}

/* the distance from a to b: kilometres over the Earth (values[2]: 1 for miles) */
__declspec(dllexport) int alk_map_distance(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)problem; (void)alloc;
    Point a = point_of(values[0]), b = point_of(values[1]);
    double km = distance_km(a.latitude, a.longitude, b.latitude, b.longitude);
    if (decimal(values[2]) != 0) km /= 1.609344;
    *answer = bits(km);
    return 0;
}

/* --- routes --------------------------------------------------------------------------------------------------- */

/* how far it is along points, over the Earth */
static double along_km(const List *points) {
    double km = 0;
    for (int64_t i = 1; i < points->length; i++) {
        Point p = point_of(points->items[i - 1]), q = point_of(points->items[i]);
        km += distance_km(p.latitude, p.longitude, q.latitude, q.longitude);
    }
    return km;
}

/* "about 420 km": rounded as a person would say it */
static void about_km(double km, char *out, size_t room) {
    double step = km < 20 ? 1 : km < 100 ? 5 : km < 1000 ? 10 : 50;
    if (km < 1) { snprintf(out, room, "less than 1 km"); return; }
    char number[48];
    grouped(llround(km / step) * (long long)step, number);
    snprintf(out, room, "about %s km", number);
}

static double node_km(int n, double latitude, double longitude) {
    return great_circle_km(latitude, longitude, data.node[2 * n], data.node[2 * n + 1]);
}

#define NEAREST 12

/* the road points nearest a place (the closest first) */
static int nearest_nodes(double latitude, double longitude, int *found, double *km) {
    int count = 0;
    for (int n = 0; n < data.nodes; n++) {
        if (data.first_out[n] == data.first_out[n + 1]) continue;
        double d = node_km(n, latitude, longitude);
        if (count == NEAREST && d >= km[count - 1]) continue;
        int at = count < NEAREST ? count++ : NEAREST - 1;
        while (at > 0 && km[at - 1] > d) found[at] = found[at - 1], km[at] = km[at - 1], at--;
        found[at] = n, km[at] = d;
    }
    return count;
}

typedef struct { double f; int node; } Waiting;

static void heap_push(Waiting *heap, int *size, Waiting w) {
    int i = (*size)++;
    while (i > 0 && heap[(i - 1) / 2].f > w.f) heap[i] = heap[(i - 1) / 2], i = (i - 1) / 2;
    heap[i] = w;
}

static Waiting heap_pop(Waiting *heap, int *size) {
    Waiting top = heap[0], last = heap[--*size];
    int i = 0;
    for (;;) {
        int c = 2 * i + 1;
        if (c >= *size) break;
        if (c + 1 < *size && heap[c + 1].f < heap[c].f) c++;
        if (heap[c].f >= last.f) break;
        heap[i] = heap[c], i = c;
    }
    heap[i] = last;
    return top;
}

/* the shortest way by road from node s to node t (A*): the roads in order, and their length; -1 if none */
static double shortest(int s, int t, int **roads_out, int *count_out) {
    double *g = (double *)malloc((size_t)data.nodes * sizeof(double));
    int *came = (int *)malloc((size_t)data.nodes * sizeof(int));
    char *done = (char *)calloc((size_t)data.nodes, 1);
    for (int n = 0; n < data.nodes; n++) g[n] = DBL_MAX, came[n] = -1;
    int room = 1024, size = 0;
    Waiting *heap = (Waiting *)malloc((size_t)room * sizeof(Waiting));
    double tlat = data.node[2 * t], tlon = data.node[2 * t + 1];
    g[s] = 0;
    Waiting first = {node_km(s, tlat, tlon), s};
    heap_push(heap, &size, first);
    double found = -1;
    while (size) {
        Waiting w = heap_pop(heap, &size);
        int n = w.node;
        if (done[n]) continue;
        done[n] = 1;
        if (n == t) { found = g[t]; break; }
        for (int k = data.first_out[n]; k < data.first_out[n + 1]; k++) {
            const Road *r = &data.road[data.out[k]];
            int other = r->a == n ? r->b : r->a;
            double through = g[n] + r->km;
            if (done[other] || through >= g[other]) continue;
            g[other] = through;
            came[other] = data.out[k];
            if (size + 1 >= room) heap = (Waiting *)realloc(heap, (size_t)(room *= 2) * sizeof(Waiting));
            Waiting next = {through + node_km(other, tlat, tlon) * 0.999, other};  /* (never more than the truth) */
            heap_push(heap, &size, next);
        }
    }
    int count = 0;
    int *roads = NULL;
    if (found >= 0) {
        for (int n = t; n != s; n = data.road[came[n]].a == n ? data.road[came[n]].b : data.road[came[n]].a) count++;
        roads = (int *)malloc((size_t)(count + 1) * sizeof(int));
        int i = count;
        for (int n = t; n != s; n = data.road[came[n]].a == n ? data.road[came[n]].b : data.road[came[n]].a)
            roads[--i] = came[n];
    }
    free(g), free(came), free(done), free(heap);
    *roads_out = roads;
    *count_out = count;
    return found;
}

static void add_point(List *points, double latitude, double longitude, const char *name, Alloc alloc) {
    if (points->length) {  /* (one point, not two, where roads meet) */
        Point last = point_of(points->items[points->length - 1]);
        if (fabs(last.latitude - latitude) < 1e-7 && fabs(last.longitude - longitude) < 1e-7) return;
    }
    push(points, (int64_t)(intptr_t)place(latitude, longitude, 0, name, alloc), alloc);
}

static int64_t *route_record(int64_t start, int64_t end, double km, const char *description, List *points,
                             Alloc alloc) {
    int64_t *r = record(ROUTE_FIELDS, alloc);
    r[R_START] = start;
    r[R_END] = end;
    r[R_KILOMETRES] = bits(km);
    r[R_DESCRIPTION] = (int64_t)(intptr_t)text(description, alloc);
    r[R_POINTS] = (int64_t)(intptr_t)points;
    return r;
}

/* the route from a to b: by road, over the map data's road network */
__declspec(dllexport) int alk_map_route(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    Point a = point_of(values[0]), b = point_of(values[1]);
    if (!map_data()) return fail(problem, alloc, "%s", NO_DATA);
    if (!data.nodes)
        return fail(problem, alloc, "The map data has no roads in it (its roads.bin is missing or damaged). Run "
                    "'alankar install maps' again.");
    const char *a_said = a.name[0] ? a.name : "the start", *b_said = b.name[0] ? b.name : "the end";
    int near_a[NEAREST], near_b[NEAREST];
    double km_a[NEAREST], km_b[NEAREST];
    int ca = nearest_nodes(a.latitude, a.longitude, near_a, km_a);
    int cb = nearest_nodes(b.latitude, b.longitude, near_b, km_b);
    int s = -1, t = -1;
    double joining = DBL_MAX;
    for (int i = 0; i < ca; i++)  /* (the nearest road points that are joined to each other by road) */
        for (int j = 0; j < cb; j++)
            if (data.part[near_a[i]] == data.part[near_b[j]] && km_a[i] + km_b[j] < joining)
                joining = km_a[i] + km_b[j], s = near_a[i], t = near_b[j];
    double straight = distance_km(a.latitude, a.longitude, b.latitude, b.longitude);
    if (s < 0 || joining > 0.5 * straight + 60) {
        char said[64];
        about_km(straight, said, sizeof said);
        return fail(problem, alloc, "No road in the map data joins %s and %s (the sea may be between them; the map "
                    "data has only %s). Over the globe they are %s apart: 'the distance from' gives that.", a_said,
                    b_said, data.roads_are, said);
    }
    int *roads = NULL, count = 0;
    if (shortest(s, t, &roads, &count) < 0) return fail(problem, alloc, "No road in the map data joins %s and %s.", a_said, b_said);
    List *points = list(64, alloc);
    add_point(points, a.latitude, a.longitude, a.name, alloc);
    int at = s;
    for (int i = 0; i < count; i++) {
        const Road *r = &data.road[roads[i]];
        int forward = r->a == at;
        for (int k = 0; k < r->count; k++) {
            int p = r->first + (forward ? k : r->count - 1 - k);
            add_point(points, data.point[2 * p], data.point[2 * p + 1], "", alloc);
        }
        at = forward ? r->b : r->a;
    }
    if (!count) add_point(points, data.node[2 * s], data.node[2 * s + 1], "", alloc);
    add_point(points, b.latitude, b.longitude, b.name, alloc);
    free(roads);
    double km = along_km(points);  /* (measured as a track read from a file is, so a route saved and read back keeps
                                       its length) */
    char said[64], description[200];
    about_km(km, said, sizeof said);
    snprintf(description, sizeof description, "%s by %s", said, data.roads_are);
    *answer = (int64_t)(intptr_t)route_record(values[0], values[1], km, description, points, alloc);
    return 0;
}

/* a route along points (a track read from a file): its length is along them */
static int64_t *route_along(List *points, Alloc alloc) {
    double km = along_km(points);
    char said[64], description[200];
    about_km(km, said, sizeof said);
    snprintf(description, sizeof description, "%s along the track", said);
    return route_record(points->items[0], points->items[points->length - 1], km, description, points, alloc);
}

/* --- GPX and GeoJSON files: reading --------------------------------------------------------------------------- */

static int ends_with(const char *name, const char *ending) {
    size_t n = strlen(name), e = strlen(ending);
    if (n < e) return 0;
    for (size_t i = 0; i < e; i++)
        if (tolower((unsigned char)name[n - e + i]) != ending[i]) return 0;
    return 1;
}

enum { GPX, GEOJSON, PNG, OTHER };

static int file_kind(const char *name) {
    if (ends_with(name, ".gpx")) return GPX;
    if (ends_with(name, ".geojson") || ends_with(name, ".json")) return GEOJSON;
    if (ends_with(name, ".png")) return PNG;
    return OTHER;
}

/* XML's few escapes, and numbered characters, written out */
static void unescape_xml(const char *s, size_t n, char *out, size_t room) {
    size_t o = 0;
    for (size_t i = 0; i < n && o + 5 < room;) {
        if (s[i] != '&') { out[o++] = s[i++]; continue; }
        static const char *names[] = {"&amp;", "&lt;", "&gt;", "&quot;", "&apos;"};
        static const char made[] = "&<>\"'";
        int done = 0;
        for (int k = 0; k < 5 && !done; k++)
            if (!strncmp(s + i, names[k], strlen(names[k]))) out[o++] = made[k], i += strlen(names[k]), done = 1;
        if (!done && s[i + 1] == '#') {
            unsigned long c = s[i + 2] == 'x' ? strtoul(s + i + 3, NULL, 16) : strtoul(s + i + 2, NULL, 10);
            const char *semi = memchr(s + i, ';', n - i);
            if (semi && c) {
                wchar_t w[2] = {(wchar_t)c, 0};
                o += (size_t)WideCharToMultiByte(CP_UTF8, 0, w, 1, out + o, (int)(room - o - 1), NULL, NULL);
                i = (size_t)(semi - s) + 1;
                done = 1;
            }
        }
        if (!done) out[o++] = s[i++];
    }
    out[o] = 0;
}

static int attribute(const char *tag, const char *tag_end, const char *name, double *value) {
    size_t n = strlen(name);
    for (const char *p = tag; p + n + 2 < tag_end; p++) {
        if (strncmp(p, name, n) || !isspace((unsigned char)p[-1])) continue;
        const char *q = p + n;
        while (isspace((unsigned char)*q)) q++;
        if (*q != '=') continue;
        q++;
        while (isspace((unsigned char)*q)) q++;
        if (*q != '"' && *q != '\'') continue;
        *value = strtod(q + 1, NULL);
        return 1;
    }
    return 0;
}

/* the points in a GPX file: waypoints, route points and track points, in the order they are written; tracks: 1 to
   give only the track (or route) points */
enum { ALL_POINTS, LINES_ONLY, POINTS_ONLY };  /* what is read from a file: lines are tracks, routes and LineStrings;
                                                 points are waypoints and Points */

static int read_gpx(const char *all, List *points, int wanted, char **problem, Alloc alloc) {
    static const char *tags[] = {"<wpt", "<rtept", "<trkpt"};
    int has_track = strstr(all, "<trkpt") || strstr(all, "<rtept");
    for (const char *p = strchr(all, '<'); p; p = strchr(p + 1, '<')) {
        int which = -1;
        for (int k = 0; k < 3; k++) {
            size_t n = strlen(tags[k]);
            if (!strncmp(p, tags[k], n) && (isspace((unsigned char)p[n]) || p[n] == '>' || p[n] == '/')) which = k;
        }
        if (which < 0 || (wanted == LINES_ONLY && has_track && which == 0) || (wanted == POINTS_ONLY && which))
            continue;
        const char *end = strchr(p, '>');
        if (!end) break;
        double latitude, longitude;
        if (!attribute(p, end, "lat", &latitude) || !attribute(p, end, "lon", &longitude))
            return fail(problem, alloc, "A point in the GPX file has no lat or lon.");
        if (check_point(latitude, longitude, problem, alloc)) return 1;
        char name[300] = "";
        double height = 0;
        if (end[-1] != '/') {
            char closing[16];
            snprintf(closing, sizeof closing, "</%s>", tags[which] + 1);
            const char *close = strstr(end, closing);
            const char *n = strstr(end, "<name>"), *e = strstr(end, "<ele>");
            if (n && close && n < close) {
                const char *n_end = strstr(n, "</name>");
                if (n_end && n_end < close) unescape_xml(n + 6, (size_t)(n_end - n - 6), name, sizeof name);
            }
            if (e && close && e < close) height = strtod(e + 5, NULL);
        }
        add_point(points, latitude, longitude, name, alloc);
        ((int64_t *)(intptr_t)points->items[points->length - 1])[P_HEIGHT] = bits(height);
    }
    return 0;
}

/* JSON, read just enough for GeoJSON */
typedef struct Json {
    char type;                 /* o object, a array, s text, n number, t true, f false, z null */
    double number;
    char *text;                /* a text's */
    char *name;                /* an object member's name */
    struct Json *first, *next; /* children, and the next of the same parent */
} Json;

typedef struct { const char *at; int depth; int broken; } JsonReader;

static void json_space(JsonReader *r) { while (isspace((unsigned char)*r->at)) r->at++; }

static char *json_text(JsonReader *r) {
    r->at++;  /* (the opening ") */
    size_t room = 64, n = 0;
    char *out = (char *)malloc(room);
    while (*r->at && *r->at != '"') {
        if (n + 8 >= room) out = (char *)realloc(out, room *= 2);
        if (*r->at != '\\') { out[n++] = *r->at++; continue; }
        r->at++;
        char c = *r->at++;
        if (c == 'u') {
            unsigned code = (unsigned)strtoul((char[5]){r->at[0], r->at[1], r->at[2], r->at[3], 0}, NULL, 16);
            r->at += 4;
            if (code >= 0xD800 && code < 0xDC00 && r->at[0] == '\\' && r->at[1] == 'u') {
                unsigned low = (unsigned)strtoul((char[5]){r->at[2], r->at[3], r->at[4], r->at[5], 0}, NULL, 16);
                r->at += 6;
                code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
            }
            if (code < 0x80) out[n++] = (char)code;
            else if (code < 0x800) out[n++] = (char)(0xC0 | code >> 6), out[n++] = (char)(0x80 | (code & 63));
            else if (code < 0x10000)
                out[n++] = (char)(0xE0 | code >> 12), out[n++] = (char)(0x80 | ((code >> 6) & 63)),
                out[n++] = (char)(0x80 | (code & 63));
            else
                out[n++] = (char)(0xF0 | code >> 18), out[n++] = (char)(0x80 | ((code >> 12) & 63)),
                out[n++] = (char)(0x80 | ((code >> 6) & 63)), out[n++] = (char)(0x80 | (code & 63));
        } else {
            out[n++] = c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c == 'b' ? '\b' : c == 'f' ? '\f' : c;
        }
    }
    if (*r->at == '"') r->at++;
    else r->broken = 1;
    out[n] = 0;
    return out;
}

static Json *json_value(JsonReader *r) {
    json_space(r);
    Json *j = (Json *)calloc(1, sizeof(Json));
    if (++r->depth > 200) { r->broken = 1; return j; }
    char c = *r->at;
    if (c == '{' || c == '[') {
        j->type = c == '{' ? 'o' : 'a';
        r->at++;
        Json **tail = &j->first;
        json_space(r);
        if (*r->at == (c == '{' ? '}' : ']')) r->at++;
        else
            for (;;) {
                char *name = NULL;
                if (c == '{') {
                    json_space(r);
                    if (*r->at != '"') { r->broken = 1; break; }
                    name = json_text(r);
                    json_space(r);
                    if (*r->at != ':') { free(name); r->broken = 1; break; }
                    r->at++;
                }
                Json *child = json_value(r);
                child->name = name;
                *tail = child;
                tail = &child->next;
                json_space(r);
                if (*r->at == ',') { r->at++; continue; }
                if (*r->at == (c == '{' ? '}' : ']')) { r->at++; break; }
                r->broken = 1;
                break;
            }
    } else if (c == '"') {
        j->type = 's';
        j->text = json_text(r);
    } else if (c == 't' && !strncmp(r->at, "true", 4)) {
        j->type = 't', r->at += 4;
    } else if (c == 'f' && !strncmp(r->at, "false", 5)) {
        j->type = 'f', r->at += 5;
    } else if (c == 'n' && !strncmp(r->at, "null", 4)) {
        j->type = 'z', r->at += 4;
    } else {
        char *end;
        j->type = 'n';
        j->number = strtod(r->at, &end);
        if (end == r->at) r->broken = 1;
        r->at = end;
    }
    r->depth--;
    return j;
}

static void json_free(Json *j) {
    while (j) {
        Json *next = j->next;
        json_free(j->first);
        free(j->text);
        free(j->name);
        free(j);
        j = next;
    }
}

static const Json *member(const Json *object, const char *name) {
    if (!object || object->type != 'o') return NULL;
    for (const Json *m = object->first; m; m = m->next)
        if (m->name && !strcmp(m->name, name)) return m;
    return NULL;
}

static int json_point(const Json *xy, const char *name, List *points, char **problem, Alloc alloc) {
    if (!xy || xy->type != 'a' || !xy->first || !xy->first->next || xy->first->type != 'n' ||
        xy->first->next->type != 'n')
        return fail(problem, alloc, "A point in the GeoJSON file isn't [longitude, latitude].");
    double longitude = xy->first->number, latitude = xy->first->next->number;
    if (check_point(latitude, longitude, problem, alloc)) return 1;
    add_point(points, latitude, longitude, name, alloc);
    if (xy->first->next->next && xy->first->next->next->type == 'n')
        ((int64_t *)(intptr_t)points->items[points->length - 1])[P_HEIGHT] = bits(xy->first->next->next->number);
    return 0;
}

static int json_points(const Json *array, List *points, char **problem, Alloc alloc) {
    if (!array || array->type != 'a') return fail(problem, alloc, "A line in the GeoJSON file has no points.");
    for (const Json *p = array->first; p; p = p->next)
        if (json_point(p, "", points, problem, alloc)) return 1;
    return 0;
}

/* the points of a geometry (lines' and shapes' points in order; points with the feature's name) */
static int geometry_points(const Json *g, const char *name, List *points, int wanted, char **problem,
                           Alloc alloc) {
    int lines_only = wanted == LINES_ONLY;
    const Json *type = member(g, "type"), *xy = member(g, "coordinates");
    if (!type || type->type != 's') return 0;
    const char *t = type->text;
    if (!strcmp(t, "Point")) return lines_only ? 0 : json_point(xy, name, points, problem, alloc);
    if (!strcmp(t, "MultiPoint") && !lines_only) return json_points(xy, points, problem, alloc);
    if (wanted == POINTS_ONLY && strcmp(t, "GeometryCollection")) return 0;
    if (!strcmp(t, "LineString")) return json_points(xy, points, problem, alloc);
    if ((!strcmp(t, "MultiLineString") || !strcmp(t, "Polygon")) && xy && xy->type == 'a') {
        for (const Json *line = xy->first; line; line = line->next) {
            if (json_points(line, points, problem, alloc)) return 1;
            if (!strcmp(t, "Polygon")) break;  /* (its outside only) */
        }
        return 0;
    }
    if (!strcmp(t, "GeometryCollection"))
        for (const Json *each = member(g, "geometries") ? member(g, "geometries")->first : NULL; each; each = each->next)
            if (geometry_points(each, name, points, wanted, problem, alloc)) return 1;
    return 0;
}

static int read_geojson(const char *all, List *points, int wanted, char **problem, Alloc alloc) {
    JsonReader r = {all, 0, 0};
    Json *root = json_value(&r);
    json_space(&r);
    int failed = 0;
    if (r.broken || *r.at)
        failed = fail(problem, alloc, "The file isn't GeoJSON: it isn't written as JSON (near character %d).",
                      (int)(r.at - all) + 1);
    const Json *type = member(root, "type");
    if (!failed && (!type || type->type != 's'))
        failed = fail(problem, alloc, "The file isn't GeoJSON: it has no \"type\".");
    if (!failed) {
        const Json *features = !strcmp(type->text, "FeatureCollection") ? member(root, "features") : NULL;
        const Json *one = features ? features->first : root;
        for (; one && !failed; one = features ? one->next : NULL) {
            const Json *what = member(one, "type");
            if (what && what->type == 's' && !strcmp(what->text, "Feature")) {
                const Json *properties = member(one, "properties"), *name = member(properties, "name");
                failed = geometry_points(member(one, "geometry"), name && name->type == 's' ? name->text : "",
                                         points, wanted, problem, alloc);
            } else {
                failed = geometry_points(one, "", points, wanted, problem, alloc);
            }
        }
    }
    json_free(root);
    return failed;
}

static char *read_file(const char *name, char **problem, Alloc alloc) {
    wchar_t *w = wide(name);
    char *all = read_whole(w, NULL);
    free(w);
    if (!all) fail(problem, alloc, "The file \"%s\" couldn't be opened: %s.", name, strerror(errno));
    return all;
}

/* the places in "walk.gpx" (or a GeoJSON file): its waypoints (GeoJSON: its Points), or if it has none, every point
   along its tracks and lines */
__declspec(dllexport) int alk_map_read_places(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *name = text_of(values[0]);
    int kind = file_kind(name);
    if (kind != GPX && kind != GEOJSON)
        return fail(problem, alloc, "Places are read from a GPX file (.gpx) or a GeoJSON file (.geojson), not "
                    "\"%s\".", name);
    char *all = read_file(name, problem, alloc);
    if (!all) return 1;
    List *points = list(16, alloc);
    int failed = kind == GPX ? read_gpx(all, points, POINTS_ONLY, problem, alloc)
                             : read_geojson(all, points, POINTS_ONLY, problem, alloc);
    if (!failed && !points->length)
        failed = kind == GPX ? read_gpx(all, points, ALL_POINTS, problem, alloc)
                             : read_geojson(all, points, ALL_POINTS, problem, alloc);
    free(all);
    if (failed) return 1;
    *answer = (int64_t)(intptr_t)points;
    return 0;
}

/* the route in "walk.gpx" (or a GeoJSON file): its track (or route, or line), with its length along it */
__declspec(dllexport) int alk_map_read_route(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *name = text_of(values[0]);
    int kind = file_kind(name);
    if (kind != GPX && kind != GEOJSON)
        return fail(problem, alloc, "A route is read from a GPX file (.gpx) or a GeoJSON file (.geojson), not "
                    "\"%s\".", name);
    char *all = read_file(name, problem, alloc);
    if (!all) return 1;
    List *points = list(64, alloc);
    int failed = kind == GPX ? read_gpx(all, points, LINES_ONLY, problem, alloc)
                             : read_geojson(all, points, LINES_ONLY, problem, alloc);
    free(all);
    if (failed) return 1;
    if (points->length < 2)
        return fail(problem, alloc, "\"%s\" has no track or line in it (at least two points) to make a route of.",
                    name);
    *answer = (int64_t)(intptr_t)route_along(points, alloc);
    return 0;
}

/* --- GPX and GeoJSON files: writing --------------------------------------------------------------------------- */

typedef struct { const List *points; const int64_t *route; int64_t one; } Shown;  /* what is saved or drawn */

static void xml_text(FILE *f, const char *s) {
    for (; *s; s++) {
        if (*s == '&') fputs("&amp;", f);
        else if (*s == '<') fputs("&lt;", f);
        else if (*s == '>') fputs("&gt;", f);
        else if (*s == '"') fputs("&quot;", f);
        else fputc(*s, f);
    }
}

static void json_string(FILE *f, const char *s) {
    fputc('"', f);
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') fprintf(f, "\\%c", c);
        else if (c < 0x20) fprintf(f, "\\u%04x", c);
        else fputc(c, f);
    }
    fputc('"', f);
}

static void gpx_point(FILE *f, const char *tag, int64_t value, const char *indent) {
    Point p = point_of(value);
    fprintf(f, "%s<%s lat=\"%.7f\" lon=\"%.7f\"", indent, tag, p.latitude, p.longitude);
    if (!p.name[0] && p.height == 0) { fputs("/>\n", f); return; }
    fputs(">", f);
    if (p.height != 0) fprintf(f, "<ele>%.2f</ele>", p.height);
    if (p.name[0]) fputs("<name>", f), xml_text(f, p.name), fputs("</name>", f);
    fprintf(f, "</%s>\n", tag);
}

static void write_gpx(FILE *f, const Shown *s) {
    fputs("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<gpx version=\"1.1\" creator=\"Alankar\" "
          "xmlns=\"http://www.topografix.com/GPX/1/1\">\n", f);
    if (s->route) {
        gpx_point(f, "wpt", s->route[R_START], "  ");
        gpx_point(f, "wpt", s->route[R_END], "  ");
        Point a = point_of(s->route[R_START]), b = point_of(s->route[R_END]);
        fputs("  <trk><name>", f);
        xml_text(f, a.name[0] ? a.name : "start"), fputs(" to ", f), xml_text(f, b.name[0] ? b.name : "end");
        fputs("</name><desc>", f), xml_text(f, text_of(s->route[R_DESCRIPTION]));
        fputs("</desc>\n    <trkseg>\n", f);
        const List *points = (const List *)(intptr_t)s->route[R_POINTS];
        for (int64_t i = 0; i < points->length; i++) {
            Point p = point_of(points->items[i]);
            fprintf(f, "      <trkpt lat=\"%.7f\" lon=\"%.7f\"/>\n", p.latitude, p.longitude);
        }
        fputs("    </trkseg>\n  </trk>\n", f);
    } else if (s->points) {
        for (int64_t i = 0; i < s->points->length; i++) gpx_point(f, "wpt", s->points->items[i], "  ");
    } else {
        gpx_point(f, "wpt", s->one, "  ");
    }
    fputs("</gpx>\n", f);
}

static void geojson_point(FILE *f, int64_t value, int last) {
    Point p = point_of(value);
    fprintf(f, "    {\"type\": \"Feature\", \"properties\": {\"name\": ");
    json_string(f, p.name);
    fprintf(f, "}, \"geometry\": {\"type\": \"Point\", \"coordinates\": [%.7f, %.7f", p.longitude, p.latitude);
    if (p.height != 0) fprintf(f, ", %.2f", p.height);
    fprintf(f, "]}}%s\n", last ? "" : ",");
}

static void write_geojson(FILE *f, const Shown *s) {
    fputs("{\"type\": \"FeatureCollection\", \"features\": [\n", f);
    if (s->route) {
        const List *points = (const List *)(intptr_t)s->route[R_POINTS];
        Point a = point_of(s->route[R_START]), b = point_of(s->route[R_END]);
        fputs("    {\"type\": \"Feature\", \"properties\": {\"name\": ", f);
        char name[700];
        snprintf(name, sizeof name, "%s to %s", a.name[0] ? a.name : "start", b.name[0] ? b.name : "end");
        json_string(f, name);
        fprintf(f, ", \"kilometres\": %.3f, \"description\": ", decimal(s->route[R_KILOMETRES]));
        json_string(f, text_of(s->route[R_DESCRIPTION]));
        fputs("}, \"geometry\": {\"type\": \"LineString\", \"coordinates\": [", f);
        for (int64_t i = 0; i < points->length; i++) {
            Point p = point_of(points->items[i]);
            fprintf(f, "%s[%.7f, %.7f]", i ? ", " : "", p.longitude, p.latitude);
        }
        fputs("]}},\n", f);
        geojson_point(f, s->route[R_START], 0);
        geojson_point(f, s->route[R_END], 1);
    } else if (s->points) {
        for (int64_t i = 0; i < s->points->length; i++) geojson_point(f, s->points->items[i], i == s->points->length - 1);
    } else {
        geojson_point(f, s->one, 1);
    }
    fputs("]}\n", f);
}

static int save_picture(const Shown *s, const char *name, char **problem, Alloc alloc);

static int save(const Shown *s, const char *name, char **problem, Alloc alloc) {
    int kind = file_kind(name);
    if (kind == PNG) return save_picture(s, name, problem, alloc);
    if (kind == OTHER)
        return fail(problem, alloc, "Places and routes are saved as GPX (.gpx), GeoJSON (.geojson) or a picture of "
                    "the map (.png), not \"%s\".", name);
    wchar_t *w = wide(name);
    FILE *f = _wfopen(w, L"wb");
    free(w);
    if (!f) return fail(problem, alloc, "\"%s\" couldn't be written: %s.", name, strerror(errno));
    if (kind == GPX) write_gpx(f, s);
    else write_geojson(f, s);
    int bad = ferror(f);
    if (fclose(f) || bad) return fail(problem, alloc, "\"%s\" couldn't be written completely.", name);
    return 0;
}

/* save trip to "trip.gpx" (a route, a list of places, or a place; .gpx, .geojson or .png) */
__declspec(dllexport) int alk_map_save_route(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Shown s = {NULL, (const int64_t *)(intptr_t)values[0], 0};
    return save(&s, text_of(values[1]), problem, alloc);
}

__declspec(dllexport) int alk_map_save_places(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Shown s = {(const List *)(intptr_t)values[0], NULL, 0};
    return save(&s, text_of(values[1]), problem, alloc);
}

__declspec(dllexport) int alk_map_save_place(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Shown s = {NULL, NULL, values[0]};
    return save(&s, text_of(values[1]), problem, alloc);
}

#if defined(_WIN32) || defined(ALANKAR_MAPS_DRAW)  /* (on Linux, cairo draws: see below) */

/* --- drawing a map -------------------------------------------------------------------------------------------- */

/* Web Mercator: x from the longitude, y from the latitude (both as fractions of a turn) */
static double mercator_y(double latitude) {
    double l = latitude > 85 ? 85 : latitude < -85 ? -85 : latitude;
    return log(tan(PI / 4 + l * RADIANS / 2)) / (2 * PI);
}

typedef struct {
    double centre_x, centre_y;   /* the middle of the view, in turns */
    double scale;                /* pixels a turn */
    int width, height;
} View;

static void to_pixel(const View *v, double latitude, double longitude, double *px, double *py) {
    *px = v->width / 2.0 + (longitude / 360.0 - v->centre_x) * v->scale;
    *py = v->height / 2.0 - (mercator_y(latitude) - v->centre_y) * v->scale;
}

static void to_place(const View *v, double px, double py, double *latitude, double *longitude) {
    *longitude = ((px - v->width / 2.0) / v->scale + v->centre_x) * 360.0;
    double y = (v->height / 2.0 - py) / v->scale + v->centre_y;
    *latitude = (2 * atan(exp(y * 2 * PI)) - PI / 2) / RADIANS;
}

static int shown_count(const Shown *s) {
    if (s->route) return (int)((const List *)(intptr_t)s->route[R_POINTS])->length;
    if (s->points) return (int)s->points->length;
    return 1;
}

static Point shown_point(const Shown *s, int i) {
    if (s->route) return point_of(((const List *)(intptr_t)s->route[R_POINTS])->items[i]);
    if (s->points) return point_of(s->points->items[i]);
    return point_of(s->one);
}

/* the view that shows all of it, with a margin round it */
static View fit(const Shown *s, int width, int height) {
    double west = 1e9, east = -1e9, south = 1e9, north = -1e9;
    for (int i = 0; i < shown_count(s); i++) {
        Point p = shown_point(s, i);
        double x = p.longitude / 360.0, y = mercator_y(p.latitude);
        if (x < west) west = x;
        if (x > east) east = x;
        if (y < south) south = y;
        if (y > north) north = y;
    }
    View v = {0, 0, 1, width, height};
    if (west > east) { west = east = 0; south = north = 0; }
    v.centre_x = (west + east) / 2, v.centre_y = (south + north) / 2;
    double span_x = east - west, span_y = north - south;
    double least = 0.5 / 360.0;  /* (a single place: about half a degree round it) */
    if (span_x < least) span_x = least;
    if (span_y < least) span_y = least;
    double sx = width * 0.78 / span_x, sy = height * 0.70 / span_y;
    v.scale = sx < sy ? sx : sy;
    if (v.scale < width) v.scale = width;  /* (the whole world, at most) */
    return v;
}

#ifdef _WIN32

static const COLORREF SEA = RGB(170, 211, 223), LAND = RGB(242, 239, 233), LAKE = RGB(170, 211, 223),
                      BORDER = RGB(160, 150, 170), GRID = RGB(205, 205, 210), ROUTE = RGB(200, 40, 50),
                      HALO = RGB(255, 255, 255), INK = RGB(40, 40, 50);

static HFONT font_of(int size, int bold) {
    return CreateFontW(-size, 0, 0, 0, bold ? FW_SEMIBOLD : FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                       OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH, L"Segoe UI");
}

static void text_with_halo(HDC dc, int x, int y, const char *utf8, int halo) {
    wchar_t *w = wide(utf8);
    int n = (int)wcslen(w);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, HALO);
    for (int dx = -halo; dx <= halo; dx += halo)
        for (int dy = -halo; dy <= halo; dy += halo)
            if (dx || dy) TextOutW(dc, x + dx, y + dy, w, n);
    SetTextColor(dc, INK);
    TextOutW(dc, x, y, w, n);
    free(w);
}

static void draw_rings(HDC dc, const View *v, int kind, COLORREF fill, COLORREF edge, int edge_width) {
    double west, east, south, north;
    to_place(v, 0, v->height, &south, &west);
    to_place(v, v->width, 0, &north, &east);
    HBRUSH brush = fill != CLR_INVALID ? CreateSolidBrush(fill) : (HBRUSH)GetStockObject(NULL_BRUSH);
    HPEN pen = edge != CLR_INVALID ? CreatePen(PS_SOLID, edge_width, edge) : (HPEN)GetStockObject(NULL_PEN);
    HGDIOBJ old_brush = SelectObject(dc, brush), old_pen = SelectObject(dc, pen);
    int room = 4096;
    POINT *pts = (POINT *)malloc((size_t)room * sizeof(POINT));
    for (int i = 0; i < data.rings_count; i++) {
        const Ring *r = &data.rings[i];
        if (r->kind != kind || r->east < west || r->west > east || r->north < south || r->south > north) continue;
        if (r->count > room) pts = (POINT *)realloc(pts, (size_t)(room = r->count) * sizeof(POINT));
        for (int k = 0; k < r->count; k++) {
            double px, py;
            to_pixel(v, r->xy[2 * k + 1], r->xy[2 * k], &px, &py);
            pts[k].x = (LONG)lround(px), pts[k].y = (LONG)lround(py);
        }
        if (fill != CLR_INVALID) Polygon(dc, pts, r->count);
        else Polyline(dc, pts, r->count);
    }
    free(pts);
    SelectObject(dc, old_brush), SelectObject(dc, old_pen);
    if (fill != CLR_INVALID) DeleteObject(brush);
    if (edge != CLR_INVALID) DeleteObject(pen);
}

static void draw_grid(HDC dc, const View *v) {
    double west, east, south, north;
    to_place(v, 0, v->height, &south, &west);
    to_place(v, v->width, 0, &north, &east);
    double span = east - west, step = span > 120 ? 30 : span > 40 ? 10 : span > 15 ? 5 : span > 6 ? 2 : span > 2 ? 1
                                                                                         : 0.5;
    HPEN pen = CreatePen(PS_SOLID, 1, GRID);
    HGDIOBJ old = SelectObject(dc, pen);
    for (double lon = ceil(west / step) * step; lon <= east; lon += step) {
        double px, py;
        to_pixel(v, 0, lon, &px, &py);
        MoveToEx(dc, (int)px, 0, NULL), LineTo(dc, (int)px, v->height);
    }
    for (double lat = ceil(south / step) * step; lat <= north; lat += step) {
        double px, py;
        to_pixel(v, lat, 0, &px, &py);
        MoveToEx(dc, 0, (int)py, NULL), LineTo(dc, v->width, (int)py);
    }
    SelectObject(dc, old);
    DeleteObject(pen);
}

static void draw_scale(HDC dc, const View *v, int unit) {
    double lat, lon, lat2, lon2;
    to_place(v, v->width / 2.0 - 50 * unit, v->height / 2.0, &lat, &lon);
    to_place(v, v->width / 2.0 + 50 * unit, v->height / 2.0, &lat2, &lon2);
    double km_per_pixel = great_circle_km(lat, lon, lat, lon2) / (100.0 * unit);
    double want = km_per_pixel * 120 * unit, nice = 1;
    while (nice * 10 <= want) nice *= 10;
    if (nice * 5 <= want) nice *= 5;
    else if (nice * 2 <= want) nice *= 2;
    int length = (int)(nice / km_per_pixel);
    int x = 16 * unit, y = v->height - 22 * unit;
    HPEN pen = CreatePen(PS_SOLID, 2 * unit, INK);
    HGDIOBJ old = SelectObject(dc, pen);
    MoveToEx(dc, x, y - 5 * unit, NULL), LineTo(dc, x, y), LineTo(dc, x + length, y), LineTo(dc, x + length, y - 5 * unit);
    SelectObject(dc, old);
    DeleteObject(pen);
    char said[40];
    snprintf(said, sizeof said, nice >= 1 ? "%.0f km" : "%.1f km", nice);
    HFONT font = font_of(12 * unit, 0);
    HGDIOBJ old_font = SelectObject(dc, font);
    text_with_halo(dc, x + 4 * unit, y - 20 * unit, said, unit);
    SelectObject(dc, old_font);
    DeleteObject(font);
}

static void draw_place(HDC dc, const View *v, Point p, int unit, COLORREF colour) {
    double px, py;
    to_pixel(v, p.latitude, p.longitude, &px, &py);
    HBRUSH brush = CreateSolidBrush(colour);
    HPEN pen = CreatePen(PS_SOLID, 2 * unit, HALO);
    HGDIOBJ old_brush = SelectObject(dc, brush), old_pen = SelectObject(dc, pen);
    int r = 6 * unit;
    Ellipse(dc, (int)px - r, (int)py - r, (int)px + r, (int)py + r);
    SelectObject(dc, old_brush), SelectObject(dc, old_pen);
    DeleteObject(brush), DeleteObject(pen);
    if (p.name[0]) {
        HFONT font = font_of(14 * unit, 1);
        HGDIOBJ old_font = SelectObject(dc, font);
        text_with_halo(dc, (int)px + r + 3 * unit, (int)py - 10 * unit, p.name, unit);
        SelectObject(dc, old_font);
        DeleteObject(font);
    }
}

/* the map, drawn into dc at this size (unit: 2 when drawn twice as big, to be made smaller and smooth) */
static void draw_map(HDC dc, const Shown *s, const View *v, int unit) {
    RECT all = {0, 0, v->width, v->height};
    HBRUSH sea = CreateSolidBrush(data.rings_count ? SEA : LAND);
    FillRect(dc, &all, sea);
    DeleteObject(sea);
    if (data.rings_count) {
        draw_rings(dc, v, 1, LAND, CLR_INVALID, 1);
        draw_rings(dc, v, 2, LAKE, CLR_INVALID, 1);
        draw_rings(dc, v, 3, CLR_INVALID, BORDER, unit);
    }
    draw_grid(dc, v);
    int count = shown_count(s);
    if (s->route && count >= 2) {
        POINT *pts = (POINT *)malloc((size_t)count * sizeof(POINT));
        for (int i = 0; i < count; i++) {
            Point p = shown_point(s, i);
            double px, py;
            to_pixel(v, p.latitude, p.longitude, &px, &py);
            pts[i].x = (LONG)lround(px), pts[i].y = (LONG)lround(py);
        }
        for (int pass = 0; pass < 2; pass++) {
            LOGBRUSH line = {BS_SOLID, pass ? ROUTE : HALO, 0};
            HPEN pen = ExtCreatePen(PS_GEOMETRIC | PS_SOLID | PS_ENDCAP_ROUND | PS_JOIN_ROUND,
                                    (pass ? 4 : 8) * unit, &line, 0, NULL);
            HGDIOBJ old = SelectObject(dc, pen);
            Polyline(dc, pts, count);
            SelectObject(dc, old);
            DeleteObject(pen);
        }
        free(pts);
        draw_place(dc, v, point_of(s->route[R_START]), unit, RGB(40, 140, 70));
        draw_place(dc, v, point_of(s->route[R_END]), unit, ROUTE);
    } else {
        for (int i = 0; i < count; i++) draw_place(dc, v, shown_point(s, i), unit, RGB(50, 90, 180));
    }
    /* what it is, at the top; the scale and the data's credit at the bottom */
    char title[600];
    if (s->route) {
        Point a = point_of(s->route[R_START]), b = point_of(s->route[R_END]);
        snprintf(title, sizeof title, "%s to %s: %s", a.name[0] ? a.name : "Start", b.name[0] ? b.name : "End",
                 text_of(s->route[R_DESCRIPTION]));
    } else if (s->points) {
        snprintf(title, sizeof title, "%d place%s", count, count == 1 ? "" : "s");
    } else {
        Point p = point_of(s->one);
        snprintf(title, sizeof title, "%s%s%.4f, %.4f", p.name, p.name[0] ? ": " : "", p.latitude, p.longitude);
    }
    HFONT big = font_of(18 * unit, 1), little = font_of(11 * unit, 0);
    HGDIOBJ old_font = SelectObject(dc, big);
    text_with_halo(dc, 14 * unit, 10 * unit, title, unit);
    SelectObject(dc, little);
    if (data.credit[0]) {
        wchar_t *w = wide(data.credit);
        SIZE size;
        GetTextExtentPoint32W(dc, w, (int)wcslen(w), &size);
        free(w);
        text_with_halo(dc, v->width - size.cx - 10 * unit, v->height - size.cy - 6 * unit, data.credit, unit);
    }
    SelectObject(dc, old_font);
    DeleteObject(big), DeleteObject(little);
    draw_scale(dc, v, unit);
}

typedef struct { HDC dc; HBITMAP bitmap; HGDIOBJ old; uint32_t *pixels; int width, height; } Canvas;

static int canvas(Canvas *c, HDC like, int width, int height) {
    BITMAPINFO info = {{sizeof(BITMAPINFOHEADER), width, -height, 1, 32, BI_RGB}};
    c->dc = CreateCompatibleDC(like);
    c->bitmap = CreateDIBSection(like, &info, DIB_RGB_COLORS, (void **)&c->pixels, NULL, 0);
    if (!c->dc || !c->bitmap) return 0;
    c->old = SelectObject(c->dc, c->bitmap);
    c->width = width, c->height = height;
    return 1;
}

static void canvas_done(Canvas *c) {
    if (c->dc) SelectObject(c->dc, c->old), DeleteDC(c->dc);
    if (c->bitmap) DeleteObject(c->bitmap);
    memset(c, 0, sizeof *c);
}

/* the map at this size, smooth (drawn twice as big, then made smaller), into out */
static int render(const Shown *s, const View *v, Canvas *out, HDC like) {
    Canvas big = {0};
    View twice = *v;
    twice.width *= 2, twice.height *= 2, twice.scale *= 2;
    if (!canvas(&big, like, twice.width, twice.height)) return 0;
    draw_map(big.dc, s, &twice, 2);
    GdiFlush();
    SetStretchBltMode(out->dc, HALFTONE);
    SetBrushOrgEx(out->dc, 0, 0, NULL);
    StretchBlt(out->dc, 0, 0, v->width, v->height, big.dc, 0, 0, twice.width, twice.height, SRCCOPY);
    GdiFlush();
    canvas_done(&big);
    return 1;
}

static int save_picture(const Shown *s, const char *name, char **problem, Alloc alloc) {
    map_data();
    const int width = 1200, height = 800;
    HDC screen = GetDC(NULL);
    Canvas c = {0};
    View v = fit(s, width, height);
    int drawn = canvas(&c, screen, width, height) && render(s, &v, &c, screen);
    ReleaseDC(NULL, screen);
    if (!drawn) { canvas_done(&c); return fail(problem, alloc, "The map couldn't be drawn (Windows' drawing failed)."); }
    for (int i = 0; i < width * height; i++) c.pixels[i] |= 0xFF000000u;  /* (no see-through pixels) */
    HRESULT com = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    IWICImagingFactory *factory = NULL;
    IWICStream *stream = NULL;
    IWICBitmapEncoder *encoder = NULL;
    IWICBitmapFrameEncode *frame = NULL;
    IPropertyBag2 *options = NULL;
    wchar_t *w = wide(name);
    WICPixelFormatGUID format = GUID_WICPixelFormat32bppBGRA;
    HRESULT hr = CoCreateInstance(&CLSID_WICImagingFactory, NULL, CLSCTX_INPROC_SERVER, &IID_IWICImagingFactory,
                                  (void **)&factory);
    if (SUCCEEDED(hr)) hr = IWICImagingFactory_CreateStream(factory, &stream);
    if (SUCCEEDED(hr)) hr = IWICStream_InitializeFromFilename(stream, w, GENERIC_WRITE);
    if (SUCCEEDED(hr)) hr = IWICImagingFactory_CreateEncoder(factory, &GUID_ContainerFormatPng, NULL, &encoder);
    if (SUCCEEDED(hr)) hr = IWICBitmapEncoder_Initialize(encoder, (IStream *)stream, WICBitmapEncoderNoCache);
    if (SUCCEEDED(hr)) hr = IWICBitmapEncoder_CreateNewFrame(encoder, &frame, &options);
    if (SUCCEEDED(hr)) hr = IWICBitmapFrameEncode_Initialize(frame, options);
    if (SUCCEEDED(hr)) hr = IWICBitmapFrameEncode_SetSize(frame, width, height);
    if (SUCCEEDED(hr)) hr = IWICBitmapFrameEncode_SetPixelFormat(frame, &format);
    if (SUCCEEDED(hr)) hr = IWICBitmapFrameEncode_WritePixels(frame, height, width * 4, width * height * 4,
                                                              (BYTE *)c.pixels);
    if (SUCCEEDED(hr)) hr = IWICBitmapFrameEncode_Commit(frame);
    if (SUCCEEDED(hr)) hr = IWICBitmapEncoder_Commit(encoder);
    if (options) IPropertyBag2_Release(options);
    if (frame) IWICBitmapFrameEncode_Release(frame);
    if (encoder) IWICBitmapEncoder_Release(encoder);
    if (stream) IWICStream_Release(stream);
    if (factory) IWICImagingFactory_Release(factory);
    if (SUCCEEDED(com)) CoUninitialize();
    free(w);
    canvas_done(&c);
    if (FAILED(hr)) return fail(problem, alloc, "The map couldn't be saved to \"%s\" (Windows' picture writer said "
                                "0x%08lX).", name, (unsigned long)hr);
    return 0;
}

/* --- the map in a window -------------------------------------------------------------------------------------- */

typedef struct {
    const Shown *s;
    View view;
    Canvas drawn;
    int dragging, from_x, from_y;
    double from_cx, from_cy;
} Window;

static void redraw(HWND hwnd, Window *w) {
    RECT r;
    GetClientRect(hwnd, &r);
    int width = r.right > 1 ? r.right : 1, height = r.bottom > 1 ? r.bottom : 1;
    if (w->drawn.width != width || w->drawn.height != height) {
        canvas_done(&w->drawn);
        HDC dc = GetDC(hwnd);
        canvas(&w->drawn, dc, width, height);
        ReleaseDC(hwnd, dc);
    }
    w->view.width = width, w->view.height = height;
    if (w->drawn.dc) render(w->s, &w->view, &w->drawn, w->drawn.dc);
    InvalidateRect(hwnd, NULL, FALSE);
}

static LRESULT CALLBACK map_window(HWND hwnd, UINT message, WPARAM wp, LPARAM lp) {
    Window *w = (Window *)GetWindowLongPtrW(hwnd, GWLP_USERDATA);
    switch (message) {
        case WM_CREATE: {
            CREATESTRUCTW *made = (CREATESTRUCTW *)lp;
            SetWindowLongPtrW(hwnd, GWLP_USERDATA, (LONG_PTR)made->lpCreateParams);
            return 0;
        }
        case WM_SIZE:
            if (w && LOWORD(lp) && HIWORD(lp)) {
                double scale = w->view.scale;
                View fitted = fit(w->s, LOWORD(lp), HIWORD(lp));
                if (!w->drawn.dc) w->view = fitted;  /* (the first time: all of it) */
                else w->view.scale = scale;
                redraw(hwnd, w);
            }
            return 0;
        case WM_PAINT: {
            PAINTSTRUCT ps;
            HDC dc = BeginPaint(hwnd, &ps);
            if (w && w->drawn.dc) BitBlt(dc, 0, 0, w->drawn.width, w->drawn.height, w->drawn.dc, 0, 0, SRCCOPY);
            EndPaint(hwnd, &ps);
            return 0;
        }
        case WM_ERASEBKGND:
            return 1;
        case WM_MOUSEWHEEL: {  /* (closer or further, round the point under the mouse) */
            POINT at = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
            ScreenToClient(hwnd, &at);
            double lat, lon;
            to_place(&w->view, at.x, at.y, &lat, &lon);
            double factor = GET_WHEEL_DELTA_WPARAM(wp) > 0 ? 1.5 : 1 / 1.5;
            double scale = w->view.scale * factor;
            if (scale < w->view.width * 0.8) scale = w->view.width * 0.8;
            if (scale > 1 << 24) scale = 1 << 24;
            w->view.scale = scale;
            double px, py;
            to_pixel(&w->view, lat, lon, &px, &py);  /* (keep that place under the mouse) */
            w->view.centre_x += (px - at.x) / scale;
            w->view.centre_y -= (py - at.y) / scale;
            redraw(hwnd, w);
            return 0;
        }
        case WM_LBUTTONDOWN:
            w->dragging = 1, w->from_x = GET_X_LPARAM(lp), w->from_y = GET_Y_LPARAM(lp);
            w->from_cx = w->view.centre_x, w->from_cy = w->view.centre_y;
            SetCapture(hwnd);
            return 0;
        case WM_MOUSEMOVE:
            if (w && w->dragging) {
                w->view.centre_x = w->from_cx - (GET_X_LPARAM(lp) - w->from_x) / w->view.scale;
                w->view.centre_y = w->from_cy + (GET_Y_LPARAM(lp) - w->from_y) / w->view.scale;
                redraw(hwnd, w);
            }
            return 0;
        case WM_LBUTTONUP:
            if (w) w->dragging = 0;
            ReleaseCapture();
            return 0;
        case WM_KEYDOWN:
            if (wp == VK_ESCAPE) DestroyWindow(hwnd);
            else if (wp == 'R') {  /* (back to all of it) */
                RECT r;
                GetClientRect(hwnd, &r);
                w->view = fit(w->s, r.right, r.bottom);
                redraw(hwnd, w);
            }
            return 0;
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcW(hwnd, message, wp, lp);
}

static int show(const Shown *s, char **problem, Alloc alloc) {
    map_data();
    SetProcessDPIAware();
    WNDCLASSW kind = {0};
    kind.lpfnWndProc = map_window;
    kind.hInstance = GetModuleHandleW(NULL);
    kind.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_HAND);
    kind.lpszClassName = L"AlankarMap";
    RegisterClassW(&kind);
    char title[600];
    if (s->route) {
        Point a = point_of(s->route[R_START]), b = point_of(s->route[R_END]);
        snprintf(title, sizeof title, "Map: %s to %s", a.name[0] ? a.name : "start", b.name[0] ? b.name : "end");
    } else {
        snprintf(title, sizeof title, "Map");
    }
    Window w = {s};
    wchar_t *t = wide(title);
    HWND hwnd = CreateWindowExW(0, L"AlankarMap", t, WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, 1000, 700,
                                NULL, NULL, kind.hInstance, &w);
    free(t);
    if (!hwnd) return fail(problem, alloc, "The map's window couldn't be made.");
    ShowWindow(hwnd, SW_SHOWNORMAL);
    SetForegroundWindow(hwnd);
    MSG m;
    while (GetMessageW(&m, NULL, 0, 0) > 0) {
        TranslateMessage(&m);
        DispatchMessageW(&m);
    }
    canvas_done(&w.drawn);
    return 0;
}

#else

/* --- drawing a map on Linux: cairo ------------------------------------------------------------------------------
   The same map as Windows draws with GDI: the sea, the land, lakes and borders, the grid, the route (white under red)
   or the places, the title, the scale and the data's credit, in the same colours, sizes and places. cairo smooths
   its edges itself, so the map is drawn once, at its own size (Windows draws it twice as big and makes it smaller).
   Its text is in the desktop's sans-serif font (fontconfig's choice), where Windows uses Segoe UI. */

#include <cairo.h>
#ifdef ALANKAR_MAPS_WINDOW
#include <gtk/gtk.h>
#endif

typedef struct { double r, g, b; } Colour;
#define COLOUR(r, g, b) {(r) / 255.0, (g) / 255.0, (b) / 255.0}
static const Colour SEA = COLOUR(170, 211, 223), LAND = COLOUR(242, 239, 233), LAKE = COLOUR(170, 211, 223),
                    BORDER = COLOUR(160, 150, 170), GRID = COLOUR(205, 205, 210), ROUTE = COLOUR(200, 40, 50),
                    HALO = COLOUR(255, 255, 255), INK = COLOUR(40, 40, 50), START = COLOUR(40, 140, 70),
                    PLACE = COLOUR(50, 90, 180);

static void use(cairo_t *cr, Colour c) { cairo_set_source_rgb(cr, c.r, c.g, c.b); }

static void font_of(cairo_t *cr, double size, int bold) {
    cairo_select_font_face(cr, "sans-serif", CAIRO_FONT_SLANT_NORMAL,
                           bold ? CAIRO_FONT_WEIGHT_BOLD : CAIRO_FONT_WEIGHT_NORMAL);
    cairo_set_font_size(cr, size);
}

static int good_utf8(const char *s) {  /* (cairo stops drawing altogether if given text that isn't UTF-8) */
    const unsigned char *u = (const unsigned char *)s;
    while (*u) {
        int more = *u < 0x80 ? 0 : (*u & 0xE0) == 0xC0 ? 1 : (*u & 0xF0) == 0xE0 ? 2 : (*u & 0xF8) == 0xF0 ? 3 : -1;
        if (more < 0) return 0;
        u++;
        for (int k = 0; k < more; k++, u++)
            if ((*u & 0xC0) != 0x80) return 0;
    }
    return 1;
}

/* text whose top left is at (x, y), as Windows' TextOut places it, with a white halo round it */
static void text_with_halo(cairo_t *cr, double x, double y, const char *utf8, double halo) {
    if (!utf8[0] || !good_utf8(utf8)) return;
    cairo_font_extents_t font;
    cairo_font_extents(cr, &font);
    cairo_new_path(cr);
    cairo_move_to(cr, x, y + font.ascent);
    cairo_text_path(cr, utf8);
    use(cr, HALO);
    cairo_set_line_width(cr, 2 * halo);
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
    cairo_stroke_preserve(cr);
    use(cr, INK);
    cairo_fill(cr);
}

static void draw_rings(cairo_t *cr, const View *v, int kind, const Colour *fill, const Colour *edge, double width) {
    double west, east, south, north;
    to_place(v, 0, v->height, &south, &west);
    to_place(v, v->width, 0, &north, &east);
    cairo_set_fill_rule(cr, CAIRO_FILL_RULE_EVEN_ODD);  /* (as Windows' Polygon fills) */
    cairo_set_line_width(cr, width);
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_MITER);
    for (int i = 0; i < data.rings_count; i++) {
        const Ring *r = &data.rings[i];
        if (r->kind != kind || r->east < west || r->west > east || r->north < south || r->south > north) continue;
        cairo_new_path(cr);
        for (int k = 0; k < r->count; k++) {
            double px, py;
            to_pixel(v, r->xy[2 * k + 1], r->xy[2 * k], &px, &py);
            if (k) cairo_line_to(cr, px, py);
            else cairo_move_to(cr, px, py);
        }
        if (fill) {
            cairo_close_path(cr);
            use(cr, *fill);
            cairo_fill(cr);
        } else {
            use(cr, *edge);
            cairo_stroke(cr);
        }
    }
}

static void draw_grid(cairo_t *cr, const View *v) {
    double west, east, south, north;
    to_place(v, 0, v->height, &south, &west);
    to_place(v, v->width, 0, &north, &east);
    double span = east - west, step = span > 120 ? 30 : span > 40 ? 10 : span > 15 ? 5 : span > 6 ? 2 : span > 2 ? 1
                                                                                         : 0.5;
    use(cr, GRID);
    cairo_set_line_width(cr, 1);
    cairo_new_path(cr);
    for (double lon = ceil(west / step) * step; lon <= east; lon += step) {
        double px, py;
        to_pixel(v, 0, lon, &px, &py);
        cairo_move_to(cr, (int)px + 0.5, 0), cairo_line_to(cr, (int)px + 0.5, v->height);
    }
    for (double lat = ceil(south / step) * step; lat <= north; lat += step) {
        double px, py;
        to_pixel(v, lat, 0, &px, &py);
        cairo_move_to(cr, 0, (int)py + 0.5), cairo_line_to(cr, v->width, (int)py + 0.5);
    }
    cairo_stroke(cr);
}

static void draw_scale(cairo_t *cr, const View *v, int unit) {
    double lat, lon, lat2, lon2;
    to_place(v, v->width / 2.0 - 50 * unit, v->height / 2.0, &lat, &lon);
    to_place(v, v->width / 2.0 + 50 * unit, v->height / 2.0, &lat2, &lon2);
    double km_per_pixel = great_circle_km(lat, lon, lat, lon2) / (100.0 * unit);
    double want = km_per_pixel * 120 * unit, nice = 1;
    while (nice * 10 <= want) nice *= 10;
    if (nice * 5 <= want) nice *= 5;
    else if (nice * 2 <= want) nice *= 2;
    int length = (int)(nice / km_per_pixel);
    int x = 16 * unit, y = v->height - 22 * unit;
    use(cr, INK);
    cairo_set_line_width(cr, 2 * unit);
    cairo_set_line_join(cr, CAIRO_LINE_JOIN_MITER);
    cairo_new_path(cr);
    cairo_move_to(cr, x, y - 5 * unit), cairo_line_to(cr, x, y), cairo_line_to(cr, x + length, y);
    cairo_line_to(cr, x + length, y - 5 * unit);
    cairo_stroke(cr);
    char said[40];
    snprintf(said, sizeof said, nice >= 1 ? "%.0f km" : "%.1f km", nice);
    font_of(cr, 12 * unit, 0);
    text_with_halo(cr, x + 4 * unit, y - 20 * unit, said, unit);
}

static void draw_place(cairo_t *cr, const View *v, Point p, int unit, Colour colour) {
    double px, py;
    to_pixel(v, p.latitude, p.longitude, &px, &py);
    int r = 6 * unit;
    cairo_new_path(cr);
    cairo_arc(cr, (int)px, (int)py, r - 0.5, 0, 2 * PI);
    use(cr, colour);
    cairo_fill_preserve(cr);
    use(cr, HALO);
    cairo_set_line_width(cr, 2 * unit);
    cairo_stroke(cr);
    if (p.name[0]) {
        font_of(cr, 14 * unit, 1);
        text_with_halo(cr, (int)px + r + 3 * unit, (int)py - 10 * unit, p.name, unit);
    }
}

/* the map, drawn with cr at this size */
static void draw_map(cairo_t *cr, const Shown *s, const View *v, int unit) {
    cairo_save(cr);
    cairo_set_antialias(cr, CAIRO_ANTIALIAS_GOOD);
    use(cr, data.rings_count ? SEA : LAND);
    cairo_rectangle(cr, 0, 0, v->width, v->height);
    cairo_fill(cr);
    if (data.rings_count) {
        draw_rings(cr, v, 1, &LAND, NULL, 1);
        draw_rings(cr, v, 2, &LAKE, NULL, 1);
        draw_rings(cr, v, 3, NULL, &BORDER, unit);
    }
    draw_grid(cr, v);
    int count = shown_count(s);
    if (s->route && count >= 2) {
        cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
        cairo_set_line_join(cr, CAIRO_LINE_JOIN_ROUND);
        for (int pass = 0; pass < 2; pass++) {
            cairo_new_path(cr);
            for (int i = 0; i < count; i++) {
                Point p = shown_point(s, i);
                double px, py;
                to_pixel(v, p.latitude, p.longitude, &px, &py);
                if (i) cairo_line_to(cr, (double)lround(px), (double)lround(py));
                else cairo_move_to(cr, (double)lround(px), (double)lround(py));
            }
            use(cr, pass ? ROUTE : HALO);
            cairo_set_line_width(cr, (pass ? 4 : 8) * unit);
            cairo_stroke(cr);
        }
        cairo_set_line_cap(cr, CAIRO_LINE_CAP_BUTT);
        draw_place(cr, v, point_of(s->route[R_START]), unit, START);
        draw_place(cr, v, point_of(s->route[R_END]), unit, ROUTE);
    } else {
        for (int i = 0; i < count; i++) draw_place(cr, v, shown_point(s, i), unit, PLACE);
    }
    /* what it is, at the top; the scale and the data's credit at the bottom */
    char title[600];
    if (s->route) {
        Point a = point_of(s->route[R_START]), b = point_of(s->route[R_END]);
        snprintf(title, sizeof title, "%s to %s: %s", a.name[0] ? a.name : "Start", b.name[0] ? b.name : "End",
                 text_of(s->route[R_DESCRIPTION]));
    } else if (s->points) {
        snprintf(title, sizeof title, "%d place%s", count, count == 1 ? "" : "s");
    } else {
        Point p = point_of(s->one);
        snprintf(title, sizeof title, "%s%s%.4f, %.4f", p.name, p.name[0] ? ": " : "", p.latitude, p.longitude);
    }
    font_of(cr, 18 * unit, 1);
    text_with_halo(cr, 14 * unit, 10 * unit, title, unit);
    font_of(cr, 11 * unit, 0);
    if (data.credit[0] && good_utf8(data.credit)) {
        cairo_text_extents_t size;
        cairo_font_extents_t font;
        cairo_text_extents(cr, data.credit, &size);
        cairo_font_extents(cr, &font);
        text_with_halo(cr, v->width - size.x_advance - 10 * unit, v->height - (font.ascent + font.descent) - 6 * unit,
                       data.credit, unit);
    }
    draw_scale(cr, v, unit);
    cairo_restore(cr);
}

static int save_picture(const Shown *s, const char *name, char **problem, Alloc alloc) {
    map_data();
    const int width = 1200, height = 800;
    cairo_surface_t *picture = cairo_image_surface_create(CAIRO_FORMAT_RGB24, width, height);  /* (no see-through) */
    if (cairo_surface_status(picture) != CAIRO_STATUS_SUCCESS) {
        cairo_surface_destroy(picture);
        return fail(problem, alloc, "The map couldn't be drawn (there wasn't enough memory for it).");
    }
    cairo_t *cr = cairo_create(picture);
    View v = fit(s, width, height);
    draw_map(cr, s, &v, 1);
    cairo_status_t drawn = cairo_status(cr);
    cairo_destroy(cr);
    cairo_surface_flush(picture);
    cairo_status_t saved = drawn == CAIRO_STATUS_SUCCESS ? cairo_surface_write_to_png(picture, name) : drawn;
    cairo_surface_destroy(picture);
    if (drawn != CAIRO_STATUS_SUCCESS)
        return fail(problem, alloc, "The map couldn't be drawn (cairo said: %s).", cairo_status_to_string(drawn));
    if (saved != CAIRO_STATUS_SUCCESS) {
        struct stat about;
        char folder[1024];
        snprintf(folder, sizeof folder, "%s", name);
        char *slash = strrchr(folder, '/');
        if (slash) *slash = 0;
        int no_folder = slash && slash != folder && stat(folder, &about) != 0;
        return fail(problem, alloc, "The map couldn't be saved to \"%s\" (%s).", name,
                    no_folder ? "its folder isn't there" : saved == CAIRO_STATUS_WRITE_ERROR
                    ? "the file couldn't be written there" : cairo_status_to_string(saved));
    }
    return 0;
}

/* --- the map in a window: GTK 4 ----------------------------------------------------------------------------------
   Its own window, drawn by cairo, which works as Windows' does: drag to move, the wheel to come closer or go further
   (round the point under the mouse), R for all of it again, Escape to close; the program waits until it is closed. */

#ifdef ALANKAR_MAPS_WINDOW
typedef struct {
    const Shown *s;
    View view;
    int fitted, closed;
    double mouse_x, mouse_y, from_cx, from_cy;
    GtkWidget *window, *area;
} Window;

static void paint(GtkDrawingArea *area, cairo_t *cr, int width, int height, gpointer data) {
    (void)area;
    Window *w = (Window *)data;
    if (width < 1) width = 1;
    if (height < 1) height = 1;
    if (!w->fitted) w->view = fit(w->s, width, height), w->fitted = 1;  /* (the first time: all of it) */
    w->view.width = width, w->view.height = height;  /* (then the same scale, at the new size) */
    draw_map(cr, w->s, &w->view, 1);
}

static void moved(GtkEventControllerMotion *motion, double x, double y, gpointer data) {
    (void)motion;
    Window *w = (Window *)data;
    w->mouse_x = x, w->mouse_y = y;
}

static gboolean wheel(GtkEventControllerScroll *scroll, double dx, double dy, gpointer data) {
    (void)scroll, (void)dx;
    Window *w = (Window *)data;
    if (dy == 0) return FALSE;
    double lat, lon;
    to_place(&w->view, w->mouse_x, w->mouse_y, &lat, &lon);
    double scale = w->view.scale * (dy < 0 ? 1.5 : 1 / 1.5);
    if (scale < w->view.width * 0.8) scale = w->view.width * 0.8;
    if (scale > 1 << 24) scale = 1 << 24;
    w->view.scale = scale;
    double px, py;
    to_pixel(&w->view, lat, lon, &px, &py);  /* (keep that place under the mouse) */
    w->view.centre_x += (px - w->mouse_x) / scale;
    w->view.centre_y -= (py - w->mouse_y) / scale;
    gtk_widget_queue_draw(w->area);
    return TRUE;
}

static void drag_begin(GtkGestureDrag *drag, double x, double y, gpointer data) {
    (void)drag, (void)x, (void)y;
    Window *w = (Window *)data;
    w->from_cx = w->view.centre_x, w->from_cy = w->view.centre_y;
}

static void drag_update(GtkGestureDrag *drag, double dx, double dy, gpointer data) {
    (void)drag;
    Window *w = (Window *)data;
    w->view.centre_x = w->from_cx - dx / w->view.scale;
    w->view.centre_y = w->from_cy + dy / w->view.scale;
    gtk_widget_queue_draw(w->area);
}

static gboolean key(GtkEventControllerKey *keys, guint value, guint code, GdkModifierType state, gpointer data) {
    (void)keys, (void)code, (void)state;
    Window *w = (Window *)data;
    if (value == GDK_KEY_Escape) {
        gtk_window_destroy(GTK_WINDOW(w->window));
        return TRUE;
    }
    if (value == GDK_KEY_r || value == GDK_KEY_R) {  /* (back to all of it) */
        w->view = fit(w->s, gtk_widget_get_width(w->area), gtk_widget_get_height(w->area));
        gtk_widget_queue_draw(w->area);
        return TRUE;
    }
    return FALSE;
}

static void gone(GtkWidget *window, gpointer data) {
    (void)window;
    ((Window *)data)->closed = 1;
    g_main_context_wakeup(NULL);
}

static int show(const Shown *s, char **problem, Alloc alloc) {
    map_data();
    if (!gtk_init_check())
        return fail(problem, alloc, "There is no screen to show the map on: this program needs a desktop (Wayland or "
                    "X11), and neither WAYLAND_DISPLAY nor DISPLAY leads to one.");
    char title[600];
    if (s->route) {
        Point a = point_of(s->route[R_START]), b = point_of(s->route[R_END]);
        snprintf(title, sizeof title, "Map: %s to %s", a.name[0] ? a.name : "start", b.name[0] ? b.name : "end");
    } else {
        snprintf(title, sizeof title, "Map");
    }
    Window w = {s};
    w.window = gtk_window_new();
    if (!w.window) return fail(problem, alloc, "The map's window couldn't be made.");
    gtk_window_set_title(GTK_WINDOW(w.window), good_utf8(title) ? title : "Map");
    gtk_window_set_default_size(GTK_WINDOW(w.window), 1000, 700);
    w.area = gtk_drawing_area_new();
    gtk_drawing_area_set_draw_func(GTK_DRAWING_AREA(w.area), paint, &w, NULL);
    gtk_widget_set_cursor_from_name(w.area, "grab");
    GtkEventController *motion = gtk_event_controller_motion_new();
    g_signal_connect(motion, "motion", G_CALLBACK(moved), &w);
    gtk_widget_add_controller(w.area, motion);
    GtkEventController *scroll = gtk_event_controller_scroll_new(GTK_EVENT_CONTROLLER_SCROLL_VERTICAL);
    g_signal_connect(scroll, "scroll", G_CALLBACK(wheel), &w);
    gtk_widget_add_controller(w.area, scroll);
    GtkGesture *drag = gtk_gesture_drag_new();
    g_signal_connect(drag, "drag-begin", G_CALLBACK(drag_begin), &w);
    g_signal_connect(drag, "drag-update", G_CALLBACK(drag_update), &w);
    gtk_widget_add_controller(w.area, GTK_EVENT_CONTROLLER(drag));
    GtkEventController *keys = gtk_event_controller_key_new();
    g_signal_connect(keys, "key-pressed", G_CALLBACK(key), &w);
    gtk_widget_add_controller(w.window, keys);
    gtk_window_set_child(GTK_WINDOW(w.window), w.area);
    g_signal_connect(w.window, "destroy", G_CALLBACK(gone), &w);
    gtk_window_present(GTK_WINDOW(w.window));
    while (!w.closed) g_main_context_iteration(NULL, TRUE);
    return 0;
}
#else
static int show(const Shown *s, char **problem, Alloc alloc) {  /* (never reached: built with GTK 4 when used) */
    (void)s;
    return fail(problem, alloc, "This program was built without windows, so the map can't be shown in one.");
}
#endif

#endif  /* (_WIN32) */

#else

/* (maps.c built for Linux without cairo: in a program that neither saves a map as a picture nor shows one, so
   these are never reached) */
static int save_picture(const Shown *s, const char *name, char **problem, Alloc alloc) {
    (void)s;
    return fail(problem, alloc, "\"%s\" couldn't be saved: maps can't be drawn as pictures on Linux yet; save it as "
                "GPX (.gpx) or GeoJSON (.geojson).", name);
}

static int show(const Shown *s, char **problem, Alloc alloc) {
    (void)s;
    return fail(problem, alloc, "Maps can't be shown in a window on Linux yet.");
}

#endif

/* show trip in a window (a route, a list of places, or a place): the program waits until the window is closed */
__declspec(dllexport) int alk_map_show_route(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Shown s = {NULL, (const int64_t *)(intptr_t)values[0], 0};
    return show(&s, problem, alloc);
}

__declspec(dllexport) int alk_map_show_places(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    const List *points = (const List *)(intptr_t)values[0];
    if (!points->length) return fail(problem, alloc, "The list has no places in it to show.");
    Shown s = {points, NULL, 0};
    return show(&s, problem, alloc);
}

__declspec(dllexport) int alk_map_show_place(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)answer;
    Shown s = {NULL, NULL, values[0]};
    return show(&s, problem, alloc);
}
