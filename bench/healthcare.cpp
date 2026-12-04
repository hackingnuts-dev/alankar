// The healthcare speed test in C++: the same work as bench/healthcare.alk, written as a C++ programmer would
// (std::vector, std::string, RAII), with the same methods as Alankar's bridge, so the two find the same beats:
// a WFDB record read (format 212, its first lead, and the beats marked in its .atr file); a made up heart signal of
// P, Q, R, S and T waves; and the beats found in half an hour of it (Pan and Tompkins: a zero-phase band-pass,
// the slope squared and averaged, adaptive thresholds, a search back after a long gap), with which look irregular
// (early, after a long pause, an unusual shape, wide). It prints each kind's time for one, in milliseconds, then
// what the work found, as the Alankar version does.
//
// An educational tool, not a medical device: the beats found are estimates for learning, never a diagnosis.

#define _CRT_SECURE_NO_WARNINGS
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

static const double PI = 3.14159265358979323846;

struct Beat {
    double time = 0, interval = 0, width = 0, shape = 1;
    bool irregular = false;
    std::string why;
};

struct Mark {
    double time;
    std::string label;
};

struct Heart {
    std::vector<float> mv;
    double rate = 360;
    std::string lead;
    std::vector<Mark> marks;
};

static std::vector<unsigned char> read_bytes(const std::string &path) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    if (!file) throw std::runtime_error("There is no file " + path);
    std::vector<unsigned char> data((size_t)file.tellg());
    file.seekg(0);
    file.read(reinterpret_cast<char *>(data.data()), (std::streamsize)data.size());
    return data;
}

// --- reading a WFDB record (format 212) ----------------------------------------------------------------------

static const char *CODES[] = {"", "N", "L", "R", "a", "V", "F", "J", "A", "S", "E", "j", "/", "Q", "~", "", "|", "",
                              "s", "T", "*", "D", "\"", "=", "p", "B", "^", "t", "+", "u", "?", "!", "[", "]", "e",
                              "n", "@", "x", "f", "(", ")", "r"};
static const std::string BEAT_LABELS = "NLRaVFJASEj/Qenf";

static std::vector<Mark> read_marks(const std::string &path, double rate) {
    std::vector<Mark> marks;
    std::vector<unsigned char> data;
    try {
        data = read_bytes(path);
    } catch (const std::runtime_error &) {
        return marks;
    }
    int64_t at = 0;
    for (size_t i = 0; i + 1 < data.size();) {
        unsigned word = data[i] | (data[i + 1] << 8);
        i += 2;
        unsigned code = word >> 10, gap = word & 0x3FF;
        if (code == 0 && gap == 0) break;
        if (code == 59) {
            if (i + 4 > data.size()) break;
            at += (int32_t)(((uint32_t)(data[i] | (data[i + 1] << 8)) << 16) | (data[i + 2] | (data[i + 3] << 8)));
            i += 4;
            continue;
        }
        if (code == 63) {
            i += gap + (gap & 1);
            continue;
        }
        if (code >= 60) continue;
        at += gap;
        std::string label = code < std::size(CODES) ? CODES[code] : "";
        if (label.empty() || BEAT_LABELS.find(label[0]) == std::string::npos) continue;
        marks.push_back({at / rate, label});
    }
    return marks;
}

static Heart read_record(const std::string &name) {
    std::ifstream header(name + ".hea");
    if (!header) throw std::runtime_error("There is no record " + name);
    std::string line, record, file, gain;
    int leads = 0, format = 0, bits = 12, zero = 0;
    int64_t samples = 0;
    Heart heart;
    std::vector<std::string> lines;
    while (std::getline(header, line))
        if (!line.empty() && line[0] != '#') lines.push_back(line);
    std::istringstream(lines.at(0)) >> record >> leads >> heart.rate >> samples;
    std::istringstream first(lines.at(1));
    first >> file >> format >> gain >> bits >> zero;
    int ignored;
    first >> ignored >> ignored >> ignored >> heart.lead;
    if (format != 212) throw std::runtime_error("only format 212");
    double g = std::atof(gain.c_str()), b = zero;
    if (g == 0) g = 200;
    size_t slash = name.find_last_of("/\\");
    std::vector<unsigned char> data = read_bytes((slash == std::string::npos ? "" : name.substr(0, slash + 1)) + file);
    int64_t frames = (int64_t)data.size() * 2 / 3 / leads;
    if (samples > 0 && samples < frames) frames = samples;
    heart.mv.resize((size_t)frames);
    int64_t index = 0;
    for (size_t i = 0; i + 2 < data.size() && index < frames * leads; i += 3) {
        int v0 = data[i] | ((data[i + 1] & 0x0F) << 8), v1 = data[i + 2] | ((data[i + 1] & 0xF0) << 4);
        if (v0 > 2047) v0 -= 4096;
        if (v1 > 2047) v1 -= 4096;
        for (int v : {v0, v1}) {
            if (index >= frames * leads) break;
            if (index % leads == 0) heart.mv[(size_t)(index / leads)] = (float)((v - b) / g);
            index++;
        }
    }
    heart.marks = read_marks(name + ".atr", heart.rate);
    return heart;
}

// --- a made up heart signal --------------------------------------------------------------------------------------

struct Wave {
    double at, height, width;
};

static Heart made_up(double bpm, double seconds, int64_t every) {
    const double rate = 360;
    Heart heart;
    heart.lead = "made up";
    heart.mv.assign((size_t)(seconds * rate), 0.0f);
    const int64_t count = (int64_t)heart.mv.size();
    uint64_t state = 88172645463325252ULL;
    auto chance = [&state] {
        state ^= state >> 12;
        state ^= state << 25;
        state ^= state >> 27;
        return (double)((state * 2685821657736338717ULL) >> 11) / 9007199254740992.0;
    };
    static const std::vector<Wave> normal = {{-0.20, 0.15, 0.025}, {-0.035, -0.10, 0.010}, {0, 1.20, 0.012},
                                             {0.035, -0.25, 0.012}, {0.26, 0.30, 0.045}};
    static const std::vector<Wave> early = {{-0.02, -0.25, 0.025}, {0.025, 1.40, 0.030}, {0.09, -0.40, 0.030},
                                            {0.30, -0.45, 0.060}};
    double period = 60.0 / bpm, t = 0.4;
    for (int64_t beat = 1; t < seconds + 1; beat++, t += period) {
        bool is_early = every > 0 && beat % every == 0;
        double at = is_early ? t - 0.35 * period : t;
        for (const Wave &w : is_early ? early : normal) {
            double centre = at + w.at, spread = w.width;
            int64_t from = std::max<int64_t>(0, (int64_t)((centre - 5 * spread) * rate));
            int64_t to = std::min<int64_t>(count, (int64_t)((centre + 5 * spread) * rate));
            for (int64_t i = from; i < to; i++) {
                double x = (i / rate - centre) / spread;
                heart.mv[(size_t)i] += (float)(w.height * std::exp(-0.5 * x * x));
            }
        }
    }
    for (int64_t i = 0; i < count; i++)
        heart.mv[(size_t)i] += (float)(0.08 * std::sin(2 * PI * 0.25 * (i / rate)) + 0.015 * (chance() * 2 - 1));
    return heart;
}

// --- finding beats -----------------------------------------------------------------------------------------------

struct Biquad {
    double b0, b1, b2, a1, a2;
};

static Biquad butterworth(double cutoff, double rate, bool high) {
    double w = std::tan(PI * cutoff / rate), q = std::sqrt(2.0), n = 1 / (1 + q * w + w * w);
    Biquad f;
    if (high) {
        f.b0 = n, f.b1 = -2 * n, f.b2 = n;
    } else {
        f.b0 = w * w * n, f.b1 = 2 * f.b0, f.b2 = f.b0;
    }
    f.a1 = 2 * (w * w - 1) * n;
    f.a2 = (1 - q * w + w * w) * n;
    return f;
}

template <typename Order>
static void run_filter(const Biquad &f, std::vector<double> &x, Order order) {
    const size_t n = x.size();
    double x1 = x[order(0)], x2 = x1, y1 = (f.b0 + f.b1 + f.b2) / (1 + f.a1 + f.a2) * x1, y2 = y1;
    for (size_t k = 0; k < n; k++) {
        size_t i = order(k);
        double y = f.b0 * x[i] + f.b1 * x1 + f.b2 * x2 - f.a1 * y1 - f.a2 * y2;
        x2 = x1, x1 = x[i], y2 = y1, y1 = y;
        x[i] = y;
    }
}

static void zero_phase(const Biquad &f, std::vector<double> &x) {
    const size_t n = x.size();
    run_filter(f, x, [](size_t k) { return k; });
    run_filter(f, x, [n](size_t k) { return n - 1 - k; });
}

static double median(std::vector<double> x) {
    if (x.empty()) return 0;
    std::sort(x.begin(), x.end());
    size_t n = x.size();
    return n % 2 ? x[n / 2] : (x[n / 2 - 1] + x[n / 2]) / 2;
}

static double rate_of(const std::vector<Beat> &beats) {
    if (beats.size() < 2) return 0;
    std::vector<double> gaps;
    for (size_t i = 1; i < beats.size(); i++) gaps.push_back(beats[i].time - beats[i - 1].time);
    double m = median(std::move(gaps));
    return m > 0 ? 60.0 / m : 0;
}

static std::vector<Beat> find_beats(const Heart &heart) {
    const int64_t n = (int64_t)heart.mv.size();
    const double fs = heart.rate;
    std::vector<Beat> beats;
    if (n < fs) return beats;
    std::vector<double> band(heart.mv.begin(), heart.mv.end()), flat = band, energy(n), slope(n);
    zero_phase(butterworth(5, fs, true), band);
    zero_phase(butterworth(15, fs, false), band);
    zero_phase(butterworth(0.5, fs, true), flat);
    for (int64_t i = 0; i < n; i++) {
        double d = (i + 1 < n ? band[i + 1] : band[i]) - (i > 0 ? band[i - 1] : band[i]);
        slope[i] = d * d;
    }
    const int64_t half = (int64_t)(0.075 * fs);
    double sum = 0;
    for (int64_t i = 0; i < n + half; i++) {
        if (i < n) sum += slope[i];
        if (i - 2 * half - 1 >= 0) sum -= slope[i - 2 * half - 1];
        if (i - half >= 0) energy[i - half] = sum / (2 * half + 1);
    }
    const int64_t refractory = (int64_t)(0.2 * fs);
    std::vector<int64_t> peak;
    for (int64_t i = 1; i + 1 < n; i++) {
        if (energy[i] <= energy[i - 1] || energy[i] < energy[i + 1]) continue;
        if (!peak.empty() && i - peak.back() < refractory) {
            if (energy[i] > energy[peak.back()]) peak.back() = i;
            continue;
        }
        peak.push_back(i);
    }
    double top = 0, mean = 0;
    const int64_t learn = std::min<int64_t>((int64_t)(2 * fs), n);
    for (int64_t i = 0; i < learn; i++) {
        top = std::max(top, energy[i]);
        mean += energy[i];
    }
    double spk = 0.25 * top, npk = 0.5 * mean / learn;
    std::vector<int64_t> qrs;
    std::vector<double> slopes;
    double rr[8] = {0};
    int rr_count = 0;
    int64_t searched_to = -1;
    for (size_t k = 0; k < peak.size(); k++) {
        int64_t i = peak[k];
        double thr = npk + 0.25 * (spk - npk), steepest = 0;
        for (int64_t j = std::max<int64_t>(i - half, 0); j < i + half && j < n; j++) steepest = std::max(steepest, slope[j]);
        bool beat = energy[i] > thr;
        if (beat && !qrs.empty() && i - qrs.back() < (int64_t)(0.36 * fs) && steepest < 0.5 * slopes.back()) beat = false;
        if (!beat) {
            npk = 0.125 * energy[i] + 0.875 * npk;
            continue;
        }
        if (!qrs.empty() && rr_count) {
            double usual = 0;
            for (int r = 0; r < rr_count; r++) usual += rr[r];
            usual /= rr_count;
            if (i - qrs.back() > 1.66 * usual * fs) {
                int64_t best = -1;
                for (size_t m = 0; m < k; m++) {
                    int64_t c = peak[m];
                    if (c <= qrs.back() + refractory || c >= i - refractory || c <= searched_to) continue;
                    if (energy[c] > thr / 2 && (best < 0 || energy[c] > energy[best])) best = c;
                }
                if (best >= 0) {
                    slopes.push_back(steepest);
                    qrs.push_back(best);
                    spk = 0.25 * energy[best] + 0.75 * spk;
                }
            }
        }
        if (!qrs.empty()) {
            std::memmove(rr + 1, rr, 7 * sizeof(double));
            rr[0] = (i - qrs.back()) / fs;
            if (rr_count < 8) rr_count++;
        }
        slopes.push_back(steepest);
        qrs.push_back(i);
        spk = 0.125 * energy[i] + 0.875 * spk;
        searched_to = i;
    }
    const int64_t reach_r = (int64_t)(0.1 * fs), w = (int64_t)(0.08 * fs), reach = (int64_t)(0.15 * fs),
                  quiet = (int64_t)(0.02 * fs);
    int64_t last_off = -1;
    for (int64_t c : qrs) {
        int64_t best = c;
        for (int64_t j = c - reach_r; j <= c + reach_r; j++)
            if (j >= 0 && j < n && std::fabs(band[j]) > std::fabs(band[best])) best = j;
        int64_t r = best;
        for (int64_t j = best - w / 2; j <= best + w / 2; j++)
            if (j >= 0 && j < n && std::fabs(flat[j]) > std::fabs(flat[r])) r = j;
        double edge = 0.2 * std::fabs(band[best]);
        int64_t on = best, off = best;
        while (on > 0 && best - on < reach && std::fabs(band[on]) > edge) on--;
        while (off + 1 < n && off - best < reach && std::fabs(band[off]) > edge) off++;
        for (bool again = true; again;) {
            again = false;
            for (int64_t j = on - 1; j >= on - quiet && j > 0 && best - j < reach; j--)
                if (std::fabs(band[j]) > edge) { on = j, again = true; break; }
            for (int64_t j = off + 1; j <= off + quiet && j < n && j - best < reach; j++)
                if (std::fabs(band[j]) > edge) { off = j, again = true; break; }
            while (again && on > 0 && best - on < reach && std::fabs(band[on]) > edge) on--;
            while (again && off + 1 < n && off - best < reach && std::fabs(band[off]) > edge) off++;
        }
        if (!beats.empty()) {
            int64_t before_r = (int64_t)(beats.back().time * fs + 0.5);
            double apart = std::max(0.24, beats.back().width / 1000 + 0.1);
            if (r - before_r < (int64_t)(apart * fs) || on <= last_off) {
                if (std::fabs(flat[r]) <= std::fabs(flat[before_r])) continue;
                beats.pop_back();
            }
        }
        last_off = off;
        Beat beat;
        beat.time = r / fs;
        beat.width = (off - on) * 1000.0 / fs;
        beats.push_back(beat);
    }
    const int64_t count = (int64_t)beats.size();
    for (int64_t b = 1; b < count; b++) beats[b].interval = beats[b].time - beats[b - 1].time;
    std::vector<double> usual(count);
    for (int64_t b = 1; b < count; b++) {
        std::vector<double> around;
        for (int64_t j = b - 8; j <= b + 8; j++)
            if (j >= 1 && j < count) around.push_back(beats[j].interval);
        usual[b] = median(std::move(around));
    }
    std::vector<bool> early(count);
    for (int64_t b = 1; b < count; b++) early[b] = beats[b].interval < 0.85 * usual[b];
    const int64_t before = (int64_t)(0.25 * fs), after = (int64_t)(0.4 * fs), span = before + after;
    auto r_of = [&](const Beat &beat) { return (int64_t)(beat.time * fs + 0.5); };
    std::vector<int64_t> chosen;
    for (int64_t b = 0; b < count; b++)
        if (!early[b] && r_of(beats[b]) - before >= 0 && r_of(beats[b]) + after < n) chosen.push_back(b);
    const int64_t picked = (int64_t)chosen.size(), stride = picked > 400 ? picked / 400 : 1;
    std::vector<double> shape(span);
    for (int64_t j = 0; j < span; j++) {
        std::vector<double> column;
        for (int64_t c = 0; c < picked; c += stride) column.push_back(flat[r_of(beats[chosen[c]]) - before + j]);
        shape[j] = median(std::move(column));
    }
    double shape_mean = 0, shape_size = 0;
    for (double v : shape) shape_mean += v;
    shape_mean /= span ? span : 1;
    for (double v : shape) shape_size += (v - shape_mean) * (v - shape_mean);
    std::vector<double> widths;
    for (int64_t c : chosen) widths.push_back(beats[c].width);
    const double usual_width = median(std::move(widths));
    for (int64_t b = 0; b < count; b++) {
        Beat &beat = beats[b];
        int64_t r = r_of(beat);
        beat.shape = 1;
        if (picked >= 3 && r - before >= 0 && r + after < n && shape_size > 0) {
            double m = 0, size = 0, both = 0;
            for (int64_t j = 0; j < span; j++) m += flat[r - before + j];
            m /= span;
            for (int64_t j = 0; j < span; j++) {
                double x = flat[r - before + j] - m, y = shape[j] - shape_mean;
                size += x * x, both += x * y;
            }
            beat.shape = size > 0 ? both / std::sqrt(size * shape_size) : 0;
        }
        std::vector<std::string> parts;
        if (early[b]) parts.push_back("early");
        if (b >= 1 && beat.interval > 1.6 * usual[b]) parts.push_back("after a long pause");
        if (beat.shape < 0.8) parts.push_back("an unusual shape");
        if (picked >= 3 && beat.width > 1.3 * usual_width && beat.width > 100) parts.push_back("wide");
        for (size_t p = 0; p < parts.size(); p++)
            beat.why += (p == 0 ? "" : p == parts.size() - 1 ? " and " : ", ") + parts[p];
        beat.irregular = !parts.empty();
    }
    return beats;
}

// --- reading a DICOM series ------------------------------------------------------------------------------------
// (uncompressed, little endian, explicit or implicit VR, as Alankar's bridge reads: every file in a folder that has
// DICM at byte 128, put in order by position along the normal of its orientation, rescaled into int16 values)

struct DicomSlice {
    std::string path;
    int rows = 0, columns = 0, bits = 16;
    bool is_signed = false;
    double slope = 1, intercept = 0, spacing_x = 1, spacing_y = 1, position[3] = {0, 0, 0}, orientation[6] = {0};
    bool has_position = false, has_orientation = false;
    size_t pixels_at = 0;
    double along() const {
        if (!has_position) return 0;
        if (!has_orientation) return position[2];
        const double *o = orientation;
        double n[3] = {o[1] * o[5] - o[2] * o[4], o[2] * o[3] - o[0] * o[5], o[0] * o[4] - o[1] * o[3]};
        return n[0] * position[0] + n[1] * position[1] + n[2] * position[2];
    }
};

struct Scan {
    int columns = 0, rows = 0, slices = 0;
    double spacing_x = 1, spacing_y = 1, spacing_z = 1;
    std::vector<int16_t> values;
    int16_t at(int x, int y, int slice) const {
        return values[((size_t)(slice - 1) * rows + (y - 1)) * columns + (x - 1)];
    }
};

static std::vector<double> decimals_of(const unsigned char *p, uint32_t n) {
    std::stringstream parts(std::string(reinterpret_cast<const char *>(p), n));
    std::vector<double> out;
    std::string part;
    while (std::getline(parts, part, '\\')) out.push_back(std::atof(part.c_str()));
    return out;
}

static bool read_header(const std::vector<unsigned char> &d, DicomSlice &s) {
    if (d.size() < 132 || std::memcmp(d.data() + 128, "DICM", 4) != 0) return false;
    static const char *LONG[] = {"OB", "OD", "OF", "OL", "OV", "OW", "SQ", "UC", "UN", "UR", "UT"};
    auto u16 = [&](size_t i) { return (unsigned)(d[i] | (d[i + 1] << 8)); };
    auto u32 = [&](size_t i) {
        return (uint32_t)(d[i] | (d[i + 1] << 8) | (d[i + 2] << 16) | ((uint32_t)d[i + 3] << 24));
    };
    size_t i = 132;
    bool explicit_vr = true;
    std::string syntax;
    while (i + 8 <= d.size()) {
        unsigned group = u16(i), number = u16(i + 2);
        uint32_t length;
        if (group == 0x0002 || explicit_vr) {
            char vr[2] = {(char)d[i + 4], (char)d[i + 5]};
            bool is_long = std::any_of(std::begin(LONG), std::end(LONG),
                                       [&](const char *l) { return l[0] == vr[0] && l[1] == vr[1]; });
            if (is_long) length = u32(i + 8), i += 12;
            else length = u16(i + 6), i += 8;
        } else {
            length = u32(i + 4), i += 8;
        }
        if (length == 0xFFFFFFFF || i + length > d.size()) return false;
        const unsigned char *v = d.data() + i;
        switch ((group << 16) | number) {
            case 0x00020010: syntax.assign(reinterpret_cast<const char *>(v), length); break;
            case 0x00200032: {
                auto p = decimals_of(v, length);
                if (p.size() == 3) std::copy(p.begin(), p.end(), s.position), s.has_position = true;
            } break;
            case 0x00200037: {
                auto o = decimals_of(v, length);
                if (o.size() == 6) std::copy(o.begin(), o.end(), s.orientation), s.has_orientation = true;
            } break;
            case 0x00280010: s.rows = (int)u16(i); break;
            case 0x00280011: s.columns = (int)u16(i); break;
            case 0x00280030: {
                auto p = decimals_of(v, length);
                if (p.size() == 2) s.spacing_y = p[0], s.spacing_x = p[1];
            } break;
            case 0x00280100: s.bits = (int)u16(i); break;
            case 0x00280103: s.is_signed = u16(i) != 0; break;
            case 0x00281052: s.intercept = decimals_of(v, length).at(0); break;
            case 0x00281053: s.slope = decimals_of(v, length).at(0); break;
            case 0x7FE00010: s.pixels_at = i; return true;
        }
        i += length;
        if (group == 0x0002 && i + 2 <= d.size() && u16(i) != 0x0002) {
            while (!syntax.empty() && (syntax.back() == '\0' || syntax.back() == ' ')) syntax.pop_back();
            explicit_vr = syntax != "1.2.840.10008.1.2";
        }
    }
    return false;
}

static Scan read_scan(const std::string &folder) {
    std::vector<DicomSlice> slices;
    for (const auto &entry : std::filesystem::directory_iterator(folder)) {
        if (!entry.is_regular_file()) continue;
        DicomSlice s;
        s.path = entry.path().string();
        if (read_header(read_bytes(s.path), s)) slices.push_back(s);
    }
    std::sort(slices.begin(), slices.end(),
              [](const DicomSlice &a, const DicomSlice &b) { return a.along() < b.along(); });
    Scan scan;
    scan.slices = (int)slices.size(), scan.rows = slices.at(0).rows, scan.columns = slices[0].columns;
    scan.spacing_x = slices[0].spacing_x, scan.spacing_y = slices[0].spacing_y;
    std::vector<double> steps;
    for (size_t k = 1; k < slices.size(); k++) steps.push_back(std::fabs(slices[k].along() - slices[k - 1].along()));
    if (!steps.empty()) {
        std::sort(steps.begin(), steps.end());
        scan.spacing_z = steps[(steps.size() - 1) / 2];
    }
    const size_t plane = (size_t)scan.rows * scan.columns;
    scan.values.resize(plane * slices.size());
    for (size_t k = 0; k < slices.size(); k++) {
        const DicomSlice &s = slices[k];
        std::vector<unsigned char> d = read_bytes(s.path);
        const unsigned char *p = d.data() + s.pixels_at;
        int16_t *out = scan.values.data() + k * plane;
        for (size_t i = 0; i < plane; i++) {
            unsigned stored = p[2 * i] | (p[2 * i + 1] << 8);
            double raw = s.is_signed ? (double)(int16_t)stored : (double)stored;
            out[i] = (int16_t)std::clamp(std::round(raw * s.slope + s.intercept), -32768.0, 32767.0);
        }
    }
    return scan;
}

// --- the speed test ------------------------------------------------------------------------------------------

template <typename Work>
static double time_ms(int times, Work work) {
    auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < times; i++) work();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count() / times;
}

static std::vector<Beat> irregular(const std::vector<Beat> &beats) {
    std::vector<Beat> odd;
    std::copy_if(beats.begin(), beats.end(), std::back_inserter(odd), [](const Beat &b) { return b.irregular; });
    return odd;
}

int main() {
    Heart ecg = read_record("119");
    double load = time_ms(10, [&] { ecg = read_record("119"); });
    Heart fake;
    double made = time_ms(5, [&] { fake = made_up(72, 1800, 6); });
    std::vector<Beat> beats;
    double finding = time_ms(5, [&] {
        Heart copy = ecg;  // (a fresh copy: beats are found once for each signal)
        beats = find_beats(copy);
    });
    std::vector<Beat> odd = irregular(beats);
    Scan scan;
    double reading = time_ms(5, [&] { scan = read_scan("study"); });
    std::printf("load %.6f\nmade %.6f\nbeats %.6f\nscan %.6f\n", load, made, finding, reading);
    std::printf("%zu\n%zu\n%.15g\n", beats.size(), odd.size(), std::round(rate_of(beats) * 10) / 10);
    std::printf("%.15g\n%s\n", odd.empty() ? -1.0 : std::round(odd[0].time * 1000) / 1000,
                odd.empty() ? "none" : odd[0].why.c_str());
    std::printf("%zu\n%zu\n", ecg.marks.size(), irregular(find_beats(fake)).size());
    std::printf("%d\n%.15g\n%d\n%d\n", scan.slices, std::round(scan.slices * scan.spacing_z * 100) / 100,
                scan.at(128, 128, 60), scan.at(10, 200, 7));
    return 0;
}
