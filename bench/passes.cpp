// The science pillar's speed test in C++: the same work as passes.alk (every pass over Greenwich, in the week after
// their elements, of the satellites in visual.tle), calling the same SGP4 and pass search (astronomy.cpp, with
// David Vallado's SGP4.cpp) directly.

#include "../alankar/bridges/science/astronomy.cpp"

#include <fstream>
#include <sstream>
#include <vector>

static void *allocate(int64_t size) { return malloc((size_t)size); }

int main() {
    std::ifstream file("visual.tle");
    std::vector<std::string> lines;
    for (std::string line; std::getline(file, line);) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back(line);
    }
    char *problem = nullptr;
    int64_t place, answer;
    int64_t where[3] = { as_bits(51.4769), as_bits(-0.0005), as_bits(46.0) };
    alk_sat_place(where, &place, &problem, allocate);
    std::string out;
    int total = 0;
    for (size_t number = 1; number <= lines.size() / 3; number++) {
        int64_t given[2] = { (int64_t)(intptr_t)lines[number * 3 - 2].c_str(), (int64_t)(intptr_t)lines[number * 3 - 1].c_str() };
        if (alk_sat_from_lines(given, &answer, &problem, allocate)) {
            fprintf(stderr, "%s\n", problem);
            return 1;
        }
        int64_t search[5] = { answer, place, (int64_t)(intptr_t)"2026-12-02 20:00", (int64_t)(intptr_t)"2026-12-09 20:00",
                              as_bits(10.0) };
        if (alk_sat_passes(search, &answer, &problem, allocate)) {
            fprintf(stderr, "%s\n", problem);
            return 1;
        }
        List *passes = (List *)(intptr_t)answer;
        for (int64_t i = 0; i < passes->length; i++) {
            PassRecord *p = (PassRecord *)(intptr_t)passes->items[i];
            char line[160];
            snprintf(line, sizeof line, "%zu %s %s %s %.2f\n", number, p->rises, p->highest, p->sets, p->elevation);
            out += line;
            total++;
        }
    }
    fputs(out.c_str(), stdout);
    printf("%d passes\n", total);
}
