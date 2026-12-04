// The speech and language speed test in C++: the same work as bench/speech.alk, with the same methods, libraries and
// models (whisper.cpp and Whisper; Opus-MT through ONNX Runtime, split into pieces by the same unigram vocabulary
// and written with the same beam search; a Windows voice through SAPI; the same command matching). It prints each
// kind's time for one, in milliseconds, then what the work found. ALANKAR_SPEECH_DEVICE=processor hears on the
// processor. Built by `alankar bench --speech` with cl /O2 /EHsc /std:c++17.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <sapi.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

#include <onnxruntime_cxx_api.h>

#include "ggml-backend.h"
#include "whisper.h"

using namespace std;
using Clock = chrono::steady_clock;

static double ms_since(Clock::time_point t) { return chrono::duration<double, milli>(Clock::now() - t).count(); }

static string folder() {
    char path[MAX_PATH];
    DWORD n = GetModuleFileNameA(nullptr, path, MAX_PATH);
    while (n && path[n - 1] != '\\') n--;
    return string(path, n);
}

static string read_all(const string &path) {
    ifstream f(path, ios::binary);
    stringstream s;
    s << f.rdbuf();
    return s.str();
}

// --- hearing ---------------------------------------------------------------------------------------------------

struct Sound { vector<float> samples; int rate = 16000; };

static Sound read_wav(const string &path) {
    string d = read_all(path);
    Sound s;
    for (size_t at = 12; at + 8 <= d.size();) {
        uint32_t size;
        memcpy(&size, d.data() + at + 4, 4);
        if (!memcmp(d.data() + at, "fmt ", 4)) memcpy(&s.rate, d.data() + at + 12, 4);
        if (!memcmp(d.data() + at, "data", 4)) {
            const int16_t *pcm = (const int16_t *)(d.data() + at + 8);
            for (uint32_t i = 0; i < size / 2; i++) s.samples.push_back(pcm[i] / 32768.0f);
        }
        at += 8 + size;
    }
    return s;
}

static vector<float> at_16000(const Sound &s) {
    if (s.rate == 16000) return s.samples;
    double step = (double)s.rate / 16000;
    vector<float> out((size_t)floor(s.samples.size() / step));
    for (size_t i = 0; i < out.size(); i++) {
        double from = i * step, to = from + step, sum = 0, weight = 0;
        for (size_t k = (size_t)from; k < (size_t)ceil(to) && k < s.samples.size(); k++) {
            double lo = max((double)k, from), hi = min((double)k + 1, to);
            sum += s.samples[k] * (hi - lo), weight += hi - lo;
        }
        out[i] = (float)(weight > 0 ? sum / weight : 0);
    }
    return out;
}

static whisper_context *whisper;
static bool on_card;
static string vad_path;  // (Silero VAD, as the Alankar program uses it when it is there)

static void quiet(ggml_log_level, const char *, void *) {}

static void load_whisper() {
    whisper_log_set(quiet, nullptr);
    ggml_log_set(quiet, nullptr);
    ggml_backend_load_all_from_path(folder().c_str());
    int card = -1, counted = 0;
    const char *device = getenv("ALANKAR_SPEECH_DEVICE");
    if (!(device && _stricmp(device, "processor") == 0))
        for (size_t i = 0; i < ggml_backend_dev_count() && card < 0; i++) {
            auto type = ggml_backend_dev_type(ggml_backend_dev_get(i));
            if (type == GGML_BACKEND_DEVICE_TYPE_GPU) card = counted;
            else if (type == GGML_BACKEND_DEVICE_TYPE_IGPU) counted++;
        }
    whisper_context_params params = whisper_context_default_params();
    params.use_gpu = card >= 0;
    params.gpu_device = max(card, 0);
    params.flash_attn = card >= 0;
    on_card = card >= 0;
    string vad = folder() + "speech-models\\vad.bin";
    if (GetFileAttributesA(vad.c_str()) != INVALID_FILE_ATTRIBUTES) vad_path = vad;
    whisper = whisper_init_from_file_with_params((folder() + "speech-models\\whisper.bin").c_str(), params);
}

static double loudest_tenth(const vector<float> &pcm) {
    size_t step = 1600;
    double most = 0;
    for (size_t at = 0; at < pcm.size(); at += step / 2) {
        double sum = 0;
        size_t n = min(step, pcm.size() - at);
        for (size_t i = 0; i < n; i++) sum += (double)pcm[at + i] * pcm[at + i];
        if (n && sum / n > most) most = sum / n;
    }
    return most > 0 ? 10.0 * log10(most) : -120.0;
}

static string hear(const vector<float> &pcm, const char *language) {
    if (pcm.size() < 1600 || loudest_tenth(pcm) < -50.0) return "";
    whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_BEAM_SEARCH);
    params.beam_search.beam_size = 5;
    params.language = language;
    params.print_progress = params.print_realtime = params.print_timestamps = params.print_special = false;
    params.no_context = true;
    params.suppress_nst = true;
    if (!vad_path.empty()) {
        params.vad = true;
        params.vad_model_path = vad_path.c_str();
    }
    SYSTEM_INFO info;
    GetSystemInfo(&info);
    params.n_threads = on_card ? 4 : (int)max<DWORD>(info.dwNumberOfProcessors / 2, 1);
    whisper_full(whisper, params, pcm.data(), (int)pcm.size());
    string out;
    for (int i = 0; i < whisper_full_n_segments(whisper); i++) {
        if (whisper_full_get_segment_no_speech_prob(whisper, i) > 0.6f) continue;
        string piece = whisper_full_get_segment_text(whisper, i);
        piece.erase(0, piece.find_first_not_of(' '));
        if (piece.empty()) continue;
        if (!out.empty()) out += ' ';
        out += piece;
    }
    while (!out.empty() && out.back() == ' ') out.pop_back();
    return out;
}

// --- translating -----------------------------------------------------------------------------------------------

struct Translator {
    int start, pad, end, unknown, layers, heads, head_size, vocabulary, beams, longest = 0;
    vector<string> pieces;
    vector<float> scores;
    unordered_map<string, int> ids;
    Ort::Session *encoder, *decoder;
    vector<string> past, present;
};

static Ort::Env *env;

static int setting(const string &toml, const string &key) {
    size_t at = toml.find("\n" + key + " = ");
    return atoi(toml.c_str() + at + key.size() + 4);
}

static string json_string(const string &s, size_t &i) {  // (i just after the opening quote)
    string out;
    while (s[i] != '"') {
        if (s[i] != '\\') { out += s[i++]; continue; }
        char c = s[++i];
        if (c == 'u') {
            unsigned code = stoul(s.substr(i + 1, 4), nullptr, 16);
            i += 5;
            if (code >= 0xD800 && code < 0xDC00) {
                unsigned low = stoul(s.substr(i + 2, 4), nullptr, 16);
                code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                i += 6;
            }
            if (code < 0x80) out += (char)code;
            else if (code < 0x800) out += (char)(0xC0 | code >> 6), out += (char)(0x80 | (code & 63));
            else if (code < 0x10000)
                out += (char)(0xE0 | code >> 12), out += (char)(0x80 | (code >> 6 & 63)), out += (char)(0x80 | (code & 63));
            else
                out += (char)(0xF0 | code >> 18), out += (char)(0x80 | (code >> 12 & 63)),
                    out += (char)(0x80 | (code >> 6 & 63)), out += (char)(0x80 | (code & 63));
            continue;
        }
        out += c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c;
        i++;
    }
    i++;
    return out;
}

static Translator *load_translator(const string &name) {
    auto *t = new Translator;
    string here = folder() + "speech-models\\" + name + "\\";
    string toml = "\n" + read_all(here + "translator.toml");
    t->beams = setting(toml, "beams"), t->start = setting(toml, "start"), t->pad = setting(toml, "pad");
    t->end = setting(toml, "end"), t->unknown = setting(toml, "unknown"), t->layers = setting(toml, "layers");
    t->heads = setting(toml, "heads"), t->head_size = setting(toml, "head_size");
    t->vocabulary = setting(toml, "vocabulary");
    string json = read_all(here + "tokenizer.json");
    size_t i = json.find('[', json.find("\"vocab\"", json.find("\"model\"")));
    for (i++;;) {
        while (json[i] != '[' && json[i] != ']') i++;
        if (json[i] == ']') break;
        i = json.find('"', i) + 1;
        string piece = json_string(json, i);
        while (json[i] == ',' || json[i] == ' ' || json[i] == '\n') i++;
        char *after;
        float score = strtof(json.c_str() + i, &after);
        i = json.find(']', after - json.c_str()) + 1;
        int id = (int)t->pieces.size();
        bool special = piece.size() > 2 && piece.front() == '<' && piece.back() == '>';
        if (!special) t->ids.emplace(piece, id);
        t->longest = max(t->longest, (int)piece.size());
        t->pieces.push_back(piece);
        t->scores.push_back(score);
    }
    Ort::SessionOptions options;
    options.DisablePerSessionThreads();
    options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    wstring w(here.begin(), here.end());
    t->encoder = new Ort::Session(*env, (w + L"encoder.onnx").c_str(), options);
    t->decoder = new Ort::Session(*env, (w + L"decoder.onnx").c_str(), options);
    const char *parts[4] = {"decoder.key", "decoder.value", "encoder.key", "encoder.value"};
    for (int layer = 0; layer < t->layers; layer++)
        for (auto part : parts) {
            t->past.push_back("past_key_values." + to_string(layer) + "." + part);
            t->present.push_back("present." + to_string(layer) + "." + part);
        }
    return t;
}

static int utf8_length(unsigned char c) { return c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4; }

static void split_word(const Translator &t, const string &word, vector<int64_t> &ids) {
    string w = "\xE2\x96\x81" + word;
    size_t n = w.size();
    vector<double> best(n + 1, -INFINITY);
    vector<int> from(n + 1, -1), piece(n + 1, -1);
    best[0] = 0;
    for (size_t s = 0; s < n; s += utf8_length((unsigned char)w[s])) {
        if (best[s] == -INFINITY) continue;
        bool any = false;
        for (size_t e = s + utf8_length((unsigned char)w[s]); e <= n && (int)(e - s) <= t.longest;
             e += utf8_length((unsigned char)w[min(e, n - 1)])) {
            auto found = t.ids.find(w.substr(s, e - s));
            if (found != t.ids.end()) {
                any = true;
                double score = best[s] + t.scores[found->second];
                if (score > best[e]) best[e] = score, from[e] = (int)s, piece[e] = found->second;
            }
            if (e == n) break;
        }
        size_t next = s + utf8_length((unsigned char)w[s]);
        if (!any || best[next] == -INFINITY) {
            double score = best[s] - 100;
            if (score > best[next]) best[next] = score, from[next] = (int)s, piece[next] = t.unknown;
        }
    }
    vector<int> found;
    for (int e = (int)n; e > 0; e = from[e]) found.push_back(piece[e]);
    for (auto it = found.rbegin(); it != found.rend(); ++it) ids.push_back(*it);
}

struct Beam { double score; vector<int> tokens; shared_ptr<vector<Ort::Value>> cache; bool ended; };

static string translate_sentence(Translator &t, const string &sentence) {
    vector<int64_t> ids;
    istringstream words(sentence);
    for (string word; words >> word;) split_word(t, word, ids);
    if (ids.empty()) return "";
    ids.push_back(t.end);
    vector<int64_t> mask(ids.size(), 1), shape{1, (int64_t)ids.size()};
    auto memory = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    Ort::Value enc_in[2] = {Ort::Value::CreateTensor<int64_t>(memory, ids.data(), ids.size(), shape.data(), 2),
                            Ort::Value::CreateTensor<int64_t>(memory, mask.data(), mask.size(), shape.data(), 2)};
    const char *enc_names[2] = {"input_ids", "attention_mask"}, *enc_out[1] = {"last_hidden_state"};
    auto hidden = t.encoder->Run(Ort::RunOptions{}, enc_names, enc_in, 2, enc_out, 1);
    vector<const char *> in_names{"input_ids", "encoder_attention_mask", "encoder_hidden_states", "use_cache_branch"};
    vector<const char *> out_names{"logits"};
    for (int i = 0; i < t.layers * 4; i++) in_names.push_back(t.past[i].c_str()), out_names.push_back(t.present[i].c_str());
    float nothing = 0;
    int64_t empty_shape[4] = {1, t.heads, 0, t.head_size};
    vector<Ort::Value> encoder_cache;
    int limit = min((int)ids.size() * 3 + 10, 512);
    vector<Beam> beams{{0, {t.start}, nullptr, false}}, finished;
    vector<float> logp(t.vocabulary);
    for (int step = 0; step < limit && !beams.empty() && (int)finished.size() < t.beams; step++) {
        vector<Beam> next;
        for (auto &beam : beams) {
            int64_t last = beam.tokens.back(), one[2] = {1, 1}, scalar[1] = {1};
            bool cached = step > 0;
            vector<Ort::Value> values;
            values.push_back(Ort::Value::CreateTensor<int64_t>(memory, &last, 1, one, 2));
            values.push_back(Ort::Value::CreateTensor<int64_t>(memory, mask.data(), mask.size(), shape.data(), 2));
            values.push_back(Ort::Value::CreateTensor(memory, hidden[0].GetTensorMutableData<float>(),
                                                      hidden[0].GetTensorTypeAndShapeInfo().GetElementCount() * 4,
                                                      hidden[0].GetTensorTypeAndShapeInfo().GetShape().data(), 3,
                                                      ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT));
            values.push_back(Ort::Value::CreateTensor<bool>(memory, &cached, 1, scalar, 1));
            vector<OrtValue *> raw;
            for (auto &v : values) raw.push_back(v);
            for (int layer = 0; layer < t.layers; layer++)
                for (int k = 0; k < 4; k++) {
                    if (step == 0) {
                        values.push_back(Ort::Value::CreateTensor(memory, &nothing, 0, empty_shape, 4,
                                                                  ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT));
                        raw.push_back(values.back());
                    } else {
                        raw.push_back(k < 2 ? (OrtValue *)(*beam.cache)[1 + layer * 4 + k]
                                            : (OrtValue *)encoder_cache[layer * 2 + k - 2]);
                    }
                }
            vector<OrtValue *> outputs(out_names.size(), nullptr);
            Ort::ThrowOnError(Ort::GetApi().Run(*t.decoder, nullptr, in_names.data(), raw.data(), raw.size(),
                                                out_names.data(), out_names.size(), outputs.data()));
            auto run = make_shared<vector<Ort::Value>>();
            for (auto *o : outputs) run->emplace_back(o);
            if (step == 0 && encoder_cache.empty())
                for (int layer = 0; layer < t.layers; layer++)
                    for (int k = 2; k < 4; k++) encoder_cache.push_back(move((*run)[1 + layer * 4 + k]));
            const float *logits = (*run)[0].GetTensorData<float>();
            double most = -INFINITY, sum = 0;
            for (int v = 0; v < t.vocabulary; v++)
                if (v != t.pad) most = max(most, (double)logits[v]);
            for (int v = 0; v < t.vocabulary; v++)
                if (v != t.pad) sum += exp(logits[v] - most);
            double norm = most + log(sum);
            for (int v = 0; v < t.vocabulary; v++) logp[v] = v == t.pad ? -INFINITY : (float)(logits[v] - norm);
            vector<int> picked;
            for (int k = 0; k < t.beams; k++) {
                int best = -1;
                for (int v = 0; v < t.vocabulary; v++)
                    if (find(picked.begin(), picked.end(), v) == picked.end() && (best < 0 || logp[v] > logp[best]))
                        best = v;
                picked.push_back(best);
                Beam c{beam.score + logp[best], beam.tokens, run, best == t.end};
                c.tokens.push_back(best);
                next.push_back(move(c));
            }
        }
        stable_sort(next.begin(), next.end(), [](const Beam &a, const Beam &b) { return a.score > b.score; });
        beams.clear();
        for (auto &x : next) {
            if (x.ended && (int)finished.size() < t.beams && (int)beams.size() < t.beams) {
                x.score /= (x.tokens.size() - 1);
                x.cache.reset();
                finished.push_back(move(x));
            } else if (!x.ended && (int)beams.size() < t.beams) {
                beams.push_back(move(x));
            }
        }
    }
    const Beam *best = nullptr;
    for (auto &f : finished)
        if (!best || f.score > best->score) best = &f;
    if (!best && !beams.empty()) best = &beams[0];
    string out;
    for (size_t i = 1; best && i < best->tokens.size(); i++) {
        int id = best->tokens[i];
        if (id == t.end || id == t.pad || id == t.unknown) continue;
        string p = t.pieces[id];
        if (p.rfind("\xE2\x96\x81", 0) == 0) {
            if (!out.empty()) out += ' ';
            p = p.substr(3);
        }
        out += p;
    }
    return out;
}

static string translate(Translator &t, const string &text) {
    string out;
    for (size_t s = 0; s < text.size();) {
        size_t e = s;
        for (; e < text.size(); e++) {
            if (text[e] == '\n') { e++; break; }
            if ((text[e] == '.' || text[e] == '?' || text[e] == '!') &&
                (e + 1 == text.size() || text[e + 1] == ' ' || text[e + 1] == '\n')) { e++; break; }
            if ((unsigned char)text[e] == 0xE0 && e + 2 < text.size() && (unsigned char)text[e + 1] == 0xA5 &&
                (unsigned char)text[e + 2] == 0xA4) { e += 3; break; }
        }
        string piece = translate_sentence(t, text.substr(s, e - s));
        if (!piece.empty()) {
            if (!out.empty()) out += ' ';
            out += piece;
        }
        s = e;
    }
    return out;
}

// --- reading aloud ---------------------------------------------------------------------------------------------

static const GUID WAVE_FORMAT_EX_ID = {0xC31ADBAE, 0x527F, 0x4FF5, {0xA2, 0x30, 0xF6, 0x2B, 0xB6, 0x1F, 0xF7, 0x0C}};

static ISpObjectToken *english_voice() {
    const wchar_t *categories[2] = {L"HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech_OneCore\\Voices",
                                    L"HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech\\Voices"};
    ISpObjectToken *best = nullptr;
    for (auto id : categories) {
        ISpObjectTokenCategory *category = nullptr;
        IEnumSpObjectTokens *tokens = nullptr;
        if (FAILED(CoCreateInstance(CLSID_SpObjectTokenCategory, nullptr, CLSCTX_ALL, IID_ISpObjectTokenCategory,
                                    (void **)&category)))
            continue;
        if (SUCCEEDED(category->SetId(id, FALSE)) && SUCCEEDED(category->EnumTokens(nullptr, nullptr, &tokens))) {
            ISpObjectToken *token;
            ULONG got;
            while (tokens->Next(1, &token, &got) == S_OK && got == 1) {
                ISpDataKey *attributes = nullptr;
                wchar_t *value = nullptr;
                bool english = false, exact = false;
                if (SUCCEEDED(token->OpenKey(L"Attributes", &attributes)) &&
                    SUCCEEDED(attributes->GetStringValue(L"Language", &value)) && value)
                    for (wchar_t *at = value; *at;) {
                        long number = wcstol(at, &at, 16);
                        if ((number & 0x3FF) == 0x09) english = true, exact = exact || number == 0x409;
                        while (*at == L';' || *at == L' ') at++;
                        if (*at && !iswxdigit(*at)) break;
                    }
                if (value) CoTaskMemFree(value);
                if (attributes) attributes->Release();
                if (english && (!best || exact)) {
                    if (best) best->Release();
                    best = token;
                    if (exact) break;
                } else {
                    token->Release();
                }
            }
            tokens->Release();
        }
        category->Release();
        if (best) break;
    }
    return best;
}

static vector<float> speak(const wstring &text) {
    ISpVoice *voice = nullptr;
    CoCreateInstance(CLSID_SpVoice, nullptr, CLSCTX_ALL, IID_ISpVoice, (void **)&voice);
    ISpObjectToken *token = english_voice();
    voice->SetVoice(token);
    token->Release();
    IStream *memory = nullptr;
    ISpStream *stream = nullptr;
    WAVEFORMATEX format = {WAVE_FORMAT_PCM, 1, 24000, 48000, 2, 16, 0};
    CreateStreamOnHGlobal(nullptr, TRUE, &memory);
    CoCreateInstance(CLSID_SpStream, nullptr, CLSCTX_ALL, IID_ISpStream, (void **)&stream);
    stream->SetBaseStream(memory, WAVE_FORMAT_EX_ID, &format);
    voice->SetOutput(stream, TRUE);
    voice->Speak(text.c_str(), SPF_DEFAULT | SPF_IS_NOT_XML, nullptr);
    voice->Release();
    LARGE_INTEGER zero{};
    ULARGE_INTEGER end;
    memory->Seek(zero, STREAM_SEEK_CUR, &end);
    HGLOBAL global;
    GetHGlobalFromStream(memory, &global);
    const int16_t *pcm = (const int16_t *)GlobalLock(global);
    vector<float> samples(end.QuadPart / 2);
    for (size_t i = 0; i < samples.size(); i++) samples[i] = pcm[i] / 32768.0f;
    GlobalUnlock(global);
    stream->Release();
    memory->Release();
    return samples;
}

// --- commands --------------------------------------------------------------------------------------------------

static vector<u32string> words_of(const string &text) {
    vector<u32string> words;
    u32string word;
    for (size_t i = 0; i <= text.size();) {
        char32_t c = 0;
        int bytes = 1;
        if (i < text.size()) {
            unsigned char b = (unsigned char)text[i];
            bytes = utf8_length(b);
            c = bytes == 1 ? b : bytes == 2 ? (b & 31) : bytes == 3 ? (b & 15) : (b & 7);
            for (int k = 1; k < bytes; k++) c = c << 6 | ((unsigned char)text[i + k] & 63);
        }
        bool in = c && (c < 0x80 ? (isalnum((int)c) || (c == '\'' && !word.empty()))
                                 : !(c == 0x0964 || c == 0x0965 || (c >= 0x2000 && c <= 0x206F) || c == 0xA0 ||
                                     c == 0x3000 || c == 0xBF || c == 0xA1));
        if (in) word += c < 0x80 ? (char32_t)tolower((int)c) : c;
        else if (!word.empty()) {
            while (!word.empty() && word.back() == '\'') word.pop_back();
            if (!word.empty()) words.push_back(word.substr(0, 48));
            word.clear();
        }
        if (!c) break;
        i += bytes;
    }
    return words;
}

static double alike(const u32string &a, const u32string &b) {
    vector<int> before(b.size() + 1), now(b.size() + 1);
    for (size_t j = 0; j <= b.size(); j++) before[j] = (int)j;
    for (size_t i = 1; i <= a.size(); i++) {
        now[0] = (int)i;
        for (size_t j = 1; j <= b.size(); j++)
            now[j] = min({before[j - 1] + (a[i - 1] != b[j - 1]), now[j - 1] + 1, before[j] + 1});
        swap(before, now);
    }
    size_t longer = max(a.size(), b.size());
    return longer ? 1.0 - (double)before[b.size()] / longer : 1.0;
}

static string command_in(const string &heard, const vector<string> &commands) {
    auto h = words_of(heard);
    string found;
    double best_score = 0.7;
    for (auto &command : commands) {
        auto c = words_of(command);
        if (c.empty() || h.empty()) continue;
        double total = 0, letters = 0;
        size_t from = 0;
        int used = 0;
        for (auto &cw : c) {
            double best = 0;
            size_t at = 0;
            for (size_t j = from; j < h.size(); j++) {
                double score = alike(cw, h[j]);
                if (score > best) best = score, at = j;
            }
            if (best < 0.6) best = 0;
            else from = at + 1, used++;
            total += best * cw.size();
            letters += cw.size();
        }
        int extra = (int)h.size() - used;
        double score = total / letters * (1.0 - 0.05 * min(extra, 6));
        if (score > best_score + 1e-9) best_score = score, found = command;
    }
    return found;
}

// --- the test --------------------------------------------------------------------------------------------------

int main() {
    SetConsoleOutputCP(CP_UTF8);
    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    OrtThreadingOptions *threads;
    Ort::ThrowOnError(Ort::GetApi().CreateThreadingOptions(&threads));
    env = new Ort::Env(threads, ORT_LOGGING_LEVEL_ERROR, "bench");
    Ort::GetApi().ReleaseThreadingOptions(threads);

    Sound clip = read_wav("jfk.wav");
    string english = "The weather is very nice today. I will meet you at the station tomorrow morning.";
    string hindi = "\xE0\xA4\xAE\xE0\xA5\x81\xE0\xA4\x9D\xE0\xA5\x87 \xE0\xA4\xA6\xE0\xA5\x82\xE0\xA4\xA7 "
                   "\xE0\xA4\x96\xE0\xA4\xB0\xE0\xA5\x80\xE0\xA4\xA6\xE0\xA4\xA8\xE0\xA5\x87 \xE0\xA4\x95\xE0\xA5\x80 "
                   "\xE0\xA4\xAF\xE0\xA4\xBE\xE0\xA4\xA6 \xE0\xA4\xA6\xE0\xA4\xBF\xE0\xA4\xB2\xE0\xA4\xBE\xE0\xA4\xA8"
                   "\xE0\xA4\xBE\xE0\xA5\xA4";
    vector<string> commands{"lights on", "lights off", "play music", "stop music", "what time is it"};
    load_whisper();
    Translator *into_hindi = load_translator("english-hindi"), *into_english = load_translator("hindi-english");
    string heard = hear(at_16000(clip), "en");  // (each kind once first, as the Alankar program does)
    string translated = translate(*into_hindi, english), back = translate(*into_english, hindi);
    vector<float> spoken = speak(L"Your notes have been saved.");
    string command = command_in("please turn the lights off now", commands);

    auto t = Clock::now();
    for (int i = 0; i < 3; i++) heard = hear(at_16000(clip), "en");
    printf("hear %.6f\n", ms_since(t) / 3);
    t = Clock::now();
    for (int i = 0; i < 3; i++) translated = translate(*into_hindi, english);
    printf("translate %.6f\n", ms_since(t) / 3);
    t = Clock::now();
    for (int i = 0; i < 3; i++) back = translate(*into_english, hindi);
    printf("back %.6f\n", ms_since(t) / 3);
    t = Clock::now();
    for (int i = 0; i < 3; i++) spoken = speak(L"Your notes have been saved.");
    printf("speak %.6f\n", ms_since(t) / 3);
    t = Clock::now();
    for (int i = 0; i < 1000; i++) command = command_in("please turn the lights off now", commands);
    printf("command %.6f\n", ms_since(t) / 1000);

    printf("%s\n%s\n%s\n%d\n%s\n", heard.c_str(), translated.c_str(), back.c_str(),
           (int)floor(spoken.size() / 24000.0 * 10), command.c_str());
    fflush(stdout);
    _exit(0);  // (as the Alankar program ends: the models aren't taken apart one by one)
}
