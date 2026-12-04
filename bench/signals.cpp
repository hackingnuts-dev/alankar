// The signals speed test in C++: the same work as bench/signals.alk, written as a C++ programmer would (std::vector,
// RAII, the ONNX Runtime C++ API), with the same methods as Alankar's bridge, so the two find the same things:
// a WAV file read into floats; a tone; the frequencies of a sound (a radix-2 FFT of Hann-windowed pieces of 8,192
// samples, half overlapping, averaged); its events (its loudness every 10 milliseconds, 12 decibels above its
// quietest tenth); and what is heard in it (BirdNET+ V3.0, "Powered by BirdNET", through ONNX Runtime, in pieces of
// 3 seconds). It prints each kind's time for one, in milliseconds, then what the work found (the strongest
// frequency, how many events, when the first starts, how many sounds were named and the first one), as the Alankar
// version does.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#include <onnxruntime_cxx_api.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

static const double PI = 3.14159265358979323846;
static const double QUIETEST = -120.0;
static const double SINE = 3.0102999566398120;

struct Sound {
    std::vector<float> samples;
    int rate = 32000;
};

static double hundredths(double x) { return std::round(x * 100.0) / 100.0; }

static double loudness(const float *data, size_t n) {
    double sum = 0;
    for (size_t i = 0; i < n; i++) sum += double(data[i]) * data[i];
    double db = n ? 10.0 * std::log10(sum / double(n)) : QUIETEST;
    return db > QUIETEST ? db : QUIETEST;
}

// --- WAV files --------------------------------------------------------------------------------------------------

static Sound load(const std::string &name) {
    std::ifstream in(name, std::ios::binary);
    if (!in) throw std::runtime_error("can't open " + name);
    char head[12];
    in.read(head, 12);
    if (std::memcmp(head, "RIFF", 4) || std::memcmp(head + 8, "WAVE", 4)) throw std::runtime_error("not a WAV file");
    Sound s;
    int channels = 1, bits = 16;
    char chunk[8];
    while (in.read(chunk, 8)) {
        uint32_t size;
        std::memcpy(&size, chunk + 4, 4);
        if (!std::memcmp(chunk, "fmt ", 4)) {
            std::vector<char> fmt(size);
            in.read(fmt.data(), size);
            channels = *reinterpret_cast<uint16_t *>(&fmt[2]);
            s.rate = int(*reinterpret_cast<uint32_t *>(&fmt[4]));
            bits = *reinterpret_cast<uint16_t *>(&fmt[14]);
        } else if (!std::memcmp(chunk, "data", 4)) {
            if (bits != 16) throw std::runtime_error("only 16-bit files here");
            std::vector<int16_t> raw(size / 2);
            in.read(reinterpret_cast<char *>(raw.data()), std::streamsize(raw.size() * 2));
            size_t frames = raw.size() / channels;
            s.samples.resize(frames);
            for (size_t i = 0; i < frames; i++) {
                double sum = 0;
                for (int c = 0; c < channels; c++) sum += raw[i * channels + c] / 32768.0;
                s.samples[i] = float(sum / channels);
            }
            return s;
        } else {
            in.seekg(size + (size & 1), std::ios::cur);
        }
    }
    throw std::runtime_error("no data");
}

static void save(const Sound &s, const std::string &name) {
    std::ofstream out(name, std::ios::binary);
    uint32_t bytes = uint32_t(s.samples.size() * 2), v;
    uint16_t h;
    out.write("RIFF", 4); v = 36 + bytes; out.write(reinterpret_cast<char *>(&v), 4);
    out.write("WAVEfmt ", 8); v = 16; out.write(reinterpret_cast<char *>(&v), 4);
    h = 1; out.write(reinterpret_cast<char *>(&h), 2); out.write(reinterpret_cast<char *>(&h), 2);
    v = uint32_t(s.rate); out.write(reinterpret_cast<char *>(&v), 4);
    v = uint32_t(s.rate * 2); out.write(reinterpret_cast<char *>(&v), 4);
    h = 2; out.write(reinterpret_cast<char *>(&h), 2); h = 16; out.write(reinterpret_cast<char *>(&h), 2);
    out.write("data", 4); out.write(reinterpret_cast<char *>(&bytes), 4);
    std::vector<int16_t> pcm(s.samples.size());
    for (size_t i = 0; i < pcm.size(); i++) {
        double x = s.samples[i] * 32768.0;
        pcm[i] = int16_t(x >= 32767 ? 32767 : x <= -32768 ? -32768 : std::lrint(x));
    }
    out.write(reinterpret_cast<char *>(pcm.data()), std::streamsize(pcm.size() * 2));
}

static Sound tone(double hertz, double seconds, double db) {
    Sound s;
    s.samples.resize(size_t(std::llround(seconds * s.rate)));
    double a = std::pow(10.0, db / 20.0) * std::sqrt(2.0);
    for (size_t i = 0; i < s.samples.size(); i++) s.samples[i] = float(a * std::sin(2 * PI * hertz * double(i) / s.rate));
    return s;
}

// --- frequencies ------------------------------------------------------------------------------------------------

static void fft(std::vector<std::complex<double>> &x) {
    size_t n = x.size();
    for (size_t i = 1, j = 0; i < n; i++) {
        size_t bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) std::swap(x[i], x[j]);
    }
    for (size_t len = 2; len <= n; len <<= 1) {
        std::complex<double> w(std::cos(-2 * PI / double(len)), std::sin(-2 * PI / double(len)));
        for (size_t i = 0; i < n; i += len) {
            std::complex<double> turn(1, 0);
            for (size_t k = 0; k < len / 2; k++) {
                std::complex<double> b = x[i + k + len / 2] * turn;
                x[i + k + len / 2] = x[i + k] - b;
                x[i + k] += b;
                turn *= w;
            }
        }
    }
}

struct Spectrum {
    int size;
    double hertz_each;
    std::vector<double> amplitude;
};

static Spectrum spectrum(const float *data, size_t count, int rate) {
    Spectrum s;
    s.size = 256;
    while (s.size < 8192 && size_t(s.size) < count) s.size <<= 1;
    s.hertz_each = double(rate) / s.size;
    std::vector<double> window(s.size), power(s.size / 2 + 1, 0.0);
    double window_sum = 0;
    for (int i = 0; i < s.size; i++) window_sum += window[i] = 0.5 - 0.5 * std::cos(2 * PI * i / s.size);
    std::vector<std::complex<double>> x(s.size);
    int pieces = 0;
    for (size_t start = 0; pieces == 0 || start + s.size <= count; start += s.size / 2) {
        for (int i = 0; i < s.size; i++) x[i] = (start + i < count ? data[start + i] : 0.0f) * window[i];
        fft(x);
        for (int k = 0; k <= s.size / 2; k++) power[k] += std::norm(x[k]);
        pieces++;
    }
    for (auto &p : power) p = 2 * std::sqrt(p / pieces) / window_sum;
    s.amplitude = std::move(power);
    return s;
}

static double strongest(const float *data, size_t count, int rate) {
    Spectrum s = spectrum(data, count, rate);
    int k = 1;
    for (int i = 1; i < s.size / 2; i++)
        if (s.amplitude[i] > s.amplitude[k]) k = i;
    if (s.amplitude[k] <= 1e-6) return 0;
    double a = 20 * std::log10(s.amplitude[k - 1] + 1e-12), b = 20 * std::log10(s.amplitude[k] + 1e-12),
           c = 20 * std::log10(s.amplitude[k + 1] + 1e-12);
    double bend = a - 2 * b + c, p = bend != 0 ? std::clamp(0.5 * (a - c) / bend, -0.5, 0.5) : 0;
    return (k + p) * s.hertz_each;
}

// --- events -----------------------------------------------------------------------------------------------------

struct Event {
    double start, end, loudness, frequency;
};

static std::vector<Event> events(const Sound &s) {
    std::vector<Event> found;
    size_t frame = size_t(s.rate / 100), frames = s.samples.size() / frame;
    if (!frames) return found;
    std::vector<double> level(frames);
    for (size_t i = 0; i < frames; i++) level[i] = loudness(&s.samples[i * frame], frame);
    std::vector<double> sorted = level;
    std::nth_element(sorted.begin(), sorted.begin() + frames / 10, sorted.end());
    double background = sorted[frames / 10];
    double loudest = *std::max_element(level.begin(), level.end());
    double threshold = std::max(background + 12, -70.0);
    if (loudest < -70) return found;
    for (size_t i = 0; i < frames;) {
        if (level[i] < threshold) { i++; continue; }
        size_t first = i, last = i, quiet = 0;
        for (i++; i < frames && quiet < 5; i++) {
            if (level[i] >= threshold) { last = i; quiet = 0; }
            else quiet++;
        }
        i = last + 1;
        if (last - first + 1 < 2) continue;
        size_t from = first * frame, to = (last + 1) * frame;
        found.push_back({double(from) / s.rate, double(to) / s.rate, hundredths(loudness(&s.samples[from], to - from)),
                         hundredths(strongest(&s.samples[from], to - from, s.rate))});
    }
    return found;
}

// --- what is heard ----------------------------------------------------------------------------------------------

struct Heard {
    std::string name;
    double confidence, start;
};

struct Identifier {
    Ort::Env env{ORT_LOGGING_LEVEL_ERROR, "bench"};
    Ort::Session session{nullptr};
    std::vector<std::string> names;
    explicit Identifier(const std::wstring &folder) {
        Ort::SessionOptions options;
        options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
        session = Ort::Session(env, (folder + L"model.onnx").c_str(), options);
        std::ifstream labels(folder + L"labels.txt");
        std::string line;
        while (std::getline(labels, line)) {
            size_t a = line.find('\t'), b = line.find('\t', a + 1);
            names.push_back(line.substr(a + 1, b - a - 1));
        }
    }
    std::vector<Heard> identify(const Sound &s, double least) {  // (s at 32,000 a second)
        const size_t piece = 96000;
        size_t pieces = (s.samples.size() + piece - 1) / piece;
        std::vector<float> batch;
        std::vector<size_t> kept;
        for (size_t p = 0; p < pieces; p++) {
            size_t from = p * piece, n = std::min(piece, s.samples.size() - from);
            if (loudness(&s.samples[from], n) < -70) continue;
            batch.resize((kept.size() + 1) * piece, 0.0f);
            std::copy_n(&s.samples[from], n, batch.begin() + kept.size() * piece);
            kept.push_back(p);
        }
        std::vector<Heard> found;
        if (kept.empty()) return found;
        auto memory = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
        int64_t shape[2] = {int64_t(kept.size()), int64_t(piece)};
        Ort::Value input = Ort::Value::CreateTensor<float>(memory, batch.data(), batch.size(), shape, 2);
        const char *in_names[] = {"input"}, *out_names[] = {"predictions"};
        auto output = session.Run(Ort::RunOptions{nullptr}, in_names, &input, 1, out_names, 1);
        const float *scores = output[0].GetTensorData<float>();
        for (size_t p = 0; p < kept.size(); p++) {
            std::vector<Heard> here;
            for (size_t k = 0; k < names.size(); k++) {
                float v = scores[p * names.size() + k];
                if (v >= least / 100 && v > 0) here.push_back({names[k], std::round(v * 1000.0) / 10.0, kept[p] * 3.0});
            }
            std::stable_sort(here.begin(), here.end(), [](const Heard &a, const Heard &b) {
                return a.confidence > b.confidence;
            });
            found.insert(found.end(), here.begin(), here.end());
        }
        return found;
    }
};

// --- the speed test ---------------------------------------------------------------------------------------------

template <typename Work>
static double each_ms(int times, Work work) {
    auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < times; i++) work();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count() / times;
}

static std::string shown(double x) {  // as Alankar shows a decimal: no needless zeros
    char text[64];
    std::snprintf(text, sizeof text, "%.15g", x);
    return text;
}

int main() {
    try {
        wchar_t here[MAX_PATH];
        GetModuleFileNameW(nullptr, here, MAX_PATH);
        std::wstring folder(here);
        folder = folder.substr(0, folder.rfind(L'\\') + 1) + L"sound-model\\";

        Sound clip = load("data.wav");
        double ms = each_ms(10, [&] { clip = load("data.wav"); });
        std::printf("load %s\n", shown(ms).c_str());
        Sound beep;
        ms = each_ms(10, [&] { beep = tone(440, 60, -12); });
        std::printf("tone %s\n", shown(ms).c_str());
        double top = 0;
        ms = each_ms(10, [&] { top = hundredths(strongest(clip.samples.data(), clip.samples.size(), clip.rate)); });
        std::printf("strongest %s\n", shown(ms).c_str());
        std::vector<Event> heard;
        ms = each_ms(10, [&] { heard = events(clip); });
        std::printf("events %s\n", shown(ms).c_str());
        ms = each_ms(10, [&] { save(clip, "copy.wav"); });
        std::printf("save %s\n", shown(ms).c_str());
        Identifier identifier(folder);
        Sound part;
        part.samples.assign(clip.samples.begin(), clip.samples.begin() + 30 * clip.rate);
        std::vector<Heard> named = identifier.identify(part, 10);  // (the model loaded and warmed up)
        ms = each_ms(5, [&] { named = identifier.identify(part, 10); });
        std::printf("identify %s\n", shown(ms).c_str());

        std::printf("%s\n%zu\n%s\n%zu\n%s\n", shown(top).c_str(), heard.size(),
                    shown(heard.empty() ? -1 : heard[0].start).c_str(), named.size(),
                    named.empty() ? "nothing" : named[0].name.c_str());
    } catch (const std::exception &e) {
        std::fprintf(stderr, "%s\n", e.what());
        return 1;
    }
    return 0;
}
