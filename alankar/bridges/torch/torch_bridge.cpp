// Alankar's AI pillar: networks, built directly on LibTorch (PyTorch's C++ core), with no Python anywhere.
//
// Every function the program calls has the same shape:
//
//     int alk_ai_NAME(const int64_t *values, int64_t *answer, char **problem, Alloc alloc)
//
// values are the program's values in 8-byte slots (as Alankar keeps list items: whole numbers, a decimal's
// bits, pointers to text, lists and outside values); the answer goes in *answer. It gives back 0, or 1 with
// what went wrong, in plain English, in *problem. Anything made for the program (text, lists) is made with
// the program's own memory function, alloc. Networks and data sets stay here, and the program holds them.
//
// Networks run on the graphics card when there is an NVIDIA one LibTorch can use, and otherwise on the
// processor, with a note saying so the first time (ALANKAR_AI_DEVICE=processor chooses the processor).

#include <torch/torch.h>
#ifdef _WIN32
#include <windows.h>
#include <wincodec.h>
#else
#include <sys/stat.h>
#endif
#include "card.h"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif

typedef void *(*Alloc)(int64_t);
struct AlkList { int64_t length, capacity; int64_t *items; };

// --- what the program holds ---------------------------------------------------------------------------

struct Network {
    std::vector<int64_t> sizes;  // the layers: inputs, then each layer's size; the last is how many answers
    torch::nn::Sequential model;
    std::unique_ptr<torch::optim::Adam> optimiser;
};

struct DataSet {
    torch::Tensor inputs;   // one row of numbers per example (on the device networks use)
    torch::Tensor answers;  // the right answer for each (a whole number from 0)
    std::string described;
};

// --- small helpers ------------------------------------------------------------------------------------

static char *made_text(Alloc alloc, const std::string &text) {
    char *made = (char *)alloc((int64_t)text.size() + 1);
    std::memcpy(made, text.c_str(), text.size() + 1);
    return made;
}

static int fail(char **problem, Alloc alloc, const std::string &why) {
    *problem = made_text(alloc, why);
    return 1;
}

static double as_decimal(int64_t slot) { double d; std::memcpy(&d, &slot, 8); return d; }
static int64_t decimal_slot(double d) { int64_t s; std::memcpy(&s, &d, 8); return s; }
static const char *text_of(int64_t slot) { return (const char *)(intptr_t)slot; }
static AlkList *list_of(int64_t slot) { return (AlkList *)(intptr_t)slot; }

// LibTorch's own message, without the C++ details after it
static std::string torch_said(const std::exception &e) {
    const c10::Error *error = dynamic_cast<const c10::Error *>(&e);
    std::string said = error ? error->what_without_backtrace() : e.what();
    size_t end = said.find('\n');
    if (end != std::string::npos) said = said.substr(0, end);
    return said;
}

static std::string listed(const std::vector<int64_t> &numbers) {
    std::string out;
    for (size_t i = 0; i < numbers.size(); i++) {
        if (i) out += i + 1 == numbers.size() ? " and " : ", ";
        out += std::to_string(numbers[i]);
    }
    return out;
}

// --- the device networks run on -------------------------------------------------------------------------

static std::once_flag chosen;
static torch::Device device_used(torch::kCPU);
static std::string device_words = "the processor";

static torch::Device device() {
    std::call_once(chosen, [] {
        torch::manual_seed(1);  // the same starting weights every run, so a program gives the same answers
        const char *wanted = std::getenv("ALANKAR_AI_DEVICE");
        bool processor = wanted && std::string(wanted) == "processor";
        if (!processor && torch::cuda::is_available()) {
            device_used = torch::Device(torch::kCUDA, 0);
            torch::cuda::manual_seed_all(1);
            Card card = ask_the_card(0);
            device_words = card.name.empty() ? "the graphics card" : "the graphics card (" + card.name + ")";
        } else {
            std::fprintf(stderr, processor
                ? "Note: networks are running on the processor, because ALANKAR_AI_DEVICE says so.\n"
#ifndef _WIN32
                : !at::hasCUDA()  // (LibTorch for Linux, for now: the one built for the processor only)
                ? "Note: this LibTorch is the one built for the processor only, so networks run on the processor, "
                  "not on a graphics card. They work the same, just more slowly.\n"
#endif
                : "Note: there is no NVIDIA graphics card here that LibTorch can use, so networks run on the "
                  "processor. They work the same, just more slowly.\n");
            std::fflush(stderr);
        }
    });
    return device_used;
}

// --- networks ---------------------------------------------------------------------------------------------

static Network *build_network(const std::vector<int64_t> &sizes) {
    auto *net = new Network();
    net->sizes = sizes;
    for (size_t i = 0; i + 1 < sizes.size(); i++) {
        net->model->push_back(torch::nn::Linear(sizes[i], sizes[i + 1]));
        if (i + 2 < sizes.size()) net->model->push_back(torch::nn::ReLU());  // (not after the answers)
    }
    net->model->to(device());
    net->optimiser = std::make_unique<torch::optim::Adam>(net->model->parameters(), torch::optim::AdamOptions(1e-3));
    return net;
}

// values: a list of whole numbers (the size of each layer, the inputs first)
EXPORT int alk_ai_network_new(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    AlkList *given = list_of(values[0]);
    std::vector<int64_t> sizes(given->items, given->items + given->length);
    if (sizes.size() < 2)
        return fail(problem, alloc, "A network needs at least two layers: how many numbers it takes in, and how many "
                                    "answers it chooses between (for example 'with layers of 784, 128 and 10').");
    for (int64_t size : sizes)
        if (size < 1 || size > 1000000)
            return fail(problem, alloc, "Each layer of a network has from 1 to 1000000 parts, but one here has " +
                                        std::to_string(size) + ".");
    try {
        *answer = (int64_t)(intptr_t)build_network(sizes);
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, "LibTorch couldn't make the network: " + torch_said(e));
    }
}

static std::string mismatch(Network *net, DataSet *data) {
    if (data->inputs.size(1) != net->sizes.front())
        return "The network takes " + std::to_string(net->sizes.front()) + " numbers, but each example here has " +
               std::to_string(data->inputs.size(1)) + ".";
    int64_t most = data->answers.numel() ? data->answers.max().item<int64_t>() : 0;
    if (most >= net->sizes.back())
        return "The network chooses between " + std::to_string(net->sizes.back()) + " answers (0 to " +
               std::to_string(net->sizes.back() - 1) + "), but an example here has the answer " +
               std::to_string(most) + ".";
    return "";
}

// values: network, data set, how many times, show progress (0 or 1)
EXPORT int alk_ai_train(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    auto *net = (Network *)(intptr_t)values[0];
    auto *data = (DataSet *)(intptr_t)values[1];
    int64_t times = values[2], at_once = 64;
    bool progress = values[3] != 0;
    *answer = 0;
    if (times < 1) return fail(problem, alloc, "A network is trained at least once, not " + std::to_string(times) + " times.");
    std::string wrong = mismatch(net, data);
    if (!wrong.empty()) return fail(problem, alloc, wrong);
    try {
        int64_t count = data->inputs.size(0);
        net->model->train();
        for (int64_t round = 1; round <= times; round++) {
            auto order = torch::randperm(count, torch::TensorOptions().dtype(torch::kLong).device(device()));
            auto total = torch::zeros({}, torch::TensorOptions().device(device()));
            int64_t batches = 0;
            for (int64_t start = 0; start < count; start += at_once, batches++) {
                auto chosen = order.slice(0, start, std::min(start + at_once, count));
                auto inputs = data->inputs.index_select(0, chosen);
                auto answers = data->answers.index_select(0, chosen);
                net->optimiser->zero_grad();
                auto loss = torch::nn::functional::cross_entropy(net->model->forward(inputs), answers);
                loss.backward();
                net->optimiser->step();
                if (progress) total += loss.detach();
            }
            if (progress) {  // (only now does the program wait for the card)
                std::printf("Round %lld of %lld: average loss %.4f\n", (long long)round, (long long)times,
                            total.item<double>() / std::max<int64_t>(batches, 1));
                std::fflush(stdout);
            }
        }
        if (device().is_cuda()) torch::cuda::synchronize();
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, "LibTorch couldn't train the network: " + torch_said(e));
    }
}

// values: network, data set -> the percentage of its examples the network answers rightly (a decimal)
EXPORT int alk_ai_accuracy(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    auto *net = (Network *)(intptr_t)values[0];
    auto *data = (DataSet *)(intptr_t)values[1];
    std::string wrong = mismatch(net, data);
    if (!wrong.empty()) return fail(problem, alloc, wrong);
    try {
        torch::NoGradGuard looking_only;
        net->model->eval();
        int64_t count = data->inputs.size(0), right = 0;
        for (int64_t start = 0; start < count; start += 10000) {
            auto inputs = data->inputs.slice(0, start, std::min(start + 10000, count));
            auto guesses = net->model->forward(inputs).argmax(1);
            right += guesses.eq(data->answers.slice(0, start, std::min(start + 10000, count))).sum().item<int64_t>();
        }
        *answer = decimal_slot(count ? 100.0 * right / count : 0.0);
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, "LibTorch couldn't test the network: " + torch_said(e));
    }
}

static int choose(Network *net, torch::Tensor inputs, int64_t *answer, char **problem, Alloc alloc) {
    try {
        torch::NoGradGuard looking_only;
        net->model->eval();
        *answer = net->model->forward(inputs.to(device()).unsqueeze(0)).argmax(1).item<int64_t>();
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, "LibTorch couldn't ask the network: " + torch_said(e));
    }
}

// values: network, a list of numbers, whether they are decimals (1) or whole numbers (0) -> its answer
EXPORT int alk_ai_ask(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    auto *net = (Network *)(intptr_t)values[0];
    AlkList *numbers = list_of(values[1]);
    if (numbers->length != net->sizes.front())
        return fail(problem, alloc, "The network takes " + std::to_string(net->sizes.front()) + " numbers, but it was "
                                    "given " + std::to_string(numbers->length) + ".");
    std::vector<float> row(numbers->length);
    for (int64_t i = 0; i < numbers->length; i++)
        row[i] = values[2] ? (float)as_decimal(numbers->items[i]) : (float)numbers->items[i];
    return choose(net, torch::from_blob(row.data(), {(int64_t)row.size()}).clone(), answer, problem, alloc);
}

// --- pictures (read with Windows' own imaging, WIC; on Linux, with stb_image: torch_pictures.c) ------------

#ifdef _WIN32
static std::wstring wide(const char *utf8) {
    int n = MultiByteToWideChar(CP_UTF8, 0, utf8, -1, nullptr, 0);
    std::wstring out(n > 0 ? n - 1 : 0, L'\0');
    if (n > 0) MultiByteToWideChar(CP_UTF8, 0, utf8, -1, out.data(), n);
    return out;
}

// The picture as side by side grey numbers from 0 (dark) to 1 (light); "" or what went wrong
static std::string read_picture(const char *path, int side, std::vector<float> &out) {
    HRESULT started = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    IWICImagingFactory *factory = nullptr;
    IWICBitmapDecoder *decoder = nullptr;
    IWICBitmapFrameDecode *frame = nullptr;
    IWICFormatConverter *grey = nullptr;
    IWICBitmapScaler *scaled = nullptr;
    std::string why;
    HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory));
    if (SUCCEEDED(hr)) hr = factory->CreateDecoderFromFilename(wide(path).c_str(), nullptr, GENERIC_READ,
                                                               WICDecodeMetadataCacheOnDemand, &decoder);
    if (FAILED(hr)) why = std::string("I can't open the picture '") + path + "' (is it there, and a PNG, JPEG, BMP or GIF?).";
    if (SUCCEEDED(hr)) hr = decoder->GetFrame(0, &frame);
    if (SUCCEEDED(hr)) hr = factory->CreateBitmapScaler(&scaled);
    if (SUCCEEDED(hr)) hr = scaled->Initialize(frame, side, side, WICBitmapInterpolationModeFant);
    if (SUCCEEDED(hr)) hr = factory->CreateFormatConverter(&grey);
    if (SUCCEEDED(hr)) hr = grey->Initialize(scaled, GUID_WICPixelFormat8bppGray, WICBitmapDitherTypeNone, nullptr,
                                             0.0, WICBitmapPaletteTypeCustom);
    std::vector<BYTE> pixels((size_t)side * side);
    if (SUCCEEDED(hr)) hr = grey->CopyPixels(nullptr, side, (UINT)pixels.size(), pixels.data());
    if (FAILED(hr) && why.empty()) why = std::string("I can't read the picture '") + path + "'.";
    for (IUnknown *made : {(IUnknown *)scaled, (IUnknown *)grey, (IUnknown *)frame, (IUnknown *)decoder, (IUnknown *)factory})
        if (made) made->Release();
    if (SUCCEEDED(started)) CoUninitialize();
    if (!why.empty()) return why;
    out.resize(pixels.size());
    double total = 0;
    for (size_t i = 0; i < pixels.size(); i++) total += out[i] = pixels[i] / 255.0f;
    if (total / out.size() > 0.5)  // dark writing on light paper: turned round, to light on dark, as MNIST is
        for (float &p : out) p = 1.0f - p;
    return "";
}
#else
// On Linux the picture is read by torch_pictures.c (stb_image and stb_image_resize2, from raylib's source, as the
// vision pillar's pictures are), which is built into a program that asks about a picture, and which the program
// lends this library (it exports it): a program that doesn't ask about pictures has none, and is never asked to.
extern "C" __attribute__((weak)) int alk_ai_read_picture(const char *path, int side, float *grey, char *why, int room);

static std::string read_picture(const char *path, int side, std::vector<float> &out) {
    if (!alk_ai_read_picture) return "This program can't read pictures: it was built without them.";
    out.resize((size_t)side * side);
    char why[1024] = "";
    if (alk_ai_read_picture(path, side, out.data(), why, (int)sizeof why) != 0) return why;
    double total = 0;
    for (float p : out) total += p;
    if (total / out.size() > 0.5)  // dark writing on light paper: turned round, to light on dark, as MNIST is
        for (float &p : out) p = 1.0f - p;
    return "";
}
#endif

// values: network, a picture file's name -> its answer
EXPORT int alk_ai_ask_picture(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    auto *net = (Network *)(intptr_t)values[0];
    int64_t inputs = net->sizes.front();
    int side = (int)std::lround(std::sqrt((double)inputs));
    if ((int64_t)side * side != inputs)
        return fail(problem, alloc, "A picture is given to a network as a square of grey numbers, but this network "
                                    "takes " + std::to_string(inputs) + " numbers, which isn't a square (784 is 28 by 28).");
    std::vector<float> grey;
    std::string why = read_picture(text_of(values[1]), side, grey);
    if (!why.empty()) return fail(problem, alloc, why);
    return choose(net, torch::from_blob(grey.data(), {inputs}).clone(), answer, problem, alloc);
}

// --- saving and loading -------------------------------------------------------------------------------------

// values: network, file name
EXPORT int alk_ai_save(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    auto *net = (Network *)(intptr_t)values[0];
    *answer = 0;
    try {
        torch::serialize::OutputArchive archive;
        archive.write("alankar_layers", torch::tensor(net->sizes, torch::kLong));
        net->model->save(archive);
        archive.save_to(text_of(values[1]));
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, std::string("I couldn't save the network to '") + text_of(values[1]) + "': " +
                                    torch_said(e));
    }
}

// values: file name -> the network saved in it
EXPORT int alk_ai_load(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    const char *path = text_of(values[0]);
#ifdef _WIN32
    if (GetFileAttributesW(wide(path).c_str()) == INVALID_FILE_ATTRIBUTES)
#else
    struct stat found;
    if (stat(path, &found) != 0)
#endif
        return fail(problem, alloc, std::string("There is no file '") + path + "' to load a network from.");
    try {
        torch::serialize::InputArchive archive;
        archive.load_from(path, device());
        torch::Tensor layers;
        if (!archive.try_read("alankar_layers", layers))
            return fail(problem, alloc, std::string("'") + path + "' isn't a network saved by an Alankar program.");
        layers = layers.to(torch::kCPU);
        std::vector<int64_t> sizes(layers.data_ptr<int64_t>(), layers.data_ptr<int64_t>() + layers.numel());
        Network *net = build_network(sizes);
        net->model->load(archive);
        net->model->to(device());
        *answer = (int64_t)(intptr_t)net;
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, std::string("I couldn't load a network from '") + path + "': " + torch_said(e));
    }
}

// --- data sets ------------------------------------------------------------------------------------------------

static bool read_idx(const std::string &path, int dimensions, std::vector<int64_t> &shape, std::vector<uint8_t> &bytes) {
#ifdef _WIN32
    std::ifstream file(std::filesystem::path(wide(path.c_str())), std::ios::binary);
#else
    std::ifstream file(path, std::ios::binary);
#endif
    if (!file) return false;
    auto big_endian = [&file]() {
        unsigned char b[4];
        file.read((char *)b, 4);
        return (int64_t)b[0] << 24 | (int64_t)b[1] << 16 | (int64_t)b[2] << 8 | b[3];
    };
    int64_t magic = big_endian();
    if (magic != 0x800 + dimensions) return false;
    int64_t total = 1;
    shape.clear();
    for (int i = 0; i < dimensions; i++) shape.push_back(big_endian()), total *= shape.back();
    bytes.resize((size_t)total);
    file.read((char *)bytes.data(), total);
    return (bool)file;
}

// values: "training" or "testing", the folder the digits are in -> MNIST, as a data set
EXPORT int alk_ai_digits(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    std::string which = text_of(values[0]);
    const char *moved = std::getenv("ALANKAR_MNIST");  // (where they are on the computer the program runs on)
    std::string folder = moved && *moved ? moved : text_of(values[1]);
    std::string stem = which == "training" ? "train" : "t10k";
    std::vector<int64_t> picture_shape, label_shape;
    std::vector<uint8_t> pictures, labels;
#ifdef _WIN32
    const std::string between = "\\";
#else
    const std::string between = "/";
#endif
    if (!read_idx(folder + between + stem + "-images-idx3-ubyte", 3, picture_shape, pictures) ||
        !read_idx(folder + between + stem + "-labels-idx1-ubyte", 1, label_shape, labels))
        return fail(problem, alloc, "The handwritten digits aren't in " + folder + ". Run 'alankar install ai' to "
                                    "get them (or set ALANKAR_MNIST to the folder they are in).");
    try {
        auto *data = new DataSet();
        int64_t count = picture_shape[0], numbers = picture_shape[1] * picture_shape[2];
        data->inputs = torch::from_blob(pictures.data(), {count, numbers}, torch::kUInt8)
                           .to(torch::kFloat32).div_(255.0f).to(device());
        data->answers = torch::from_blob(labels.data(), {count}, torch::kUInt8).to(torch::kLong).to(device());
        data->described = std::to_string(count) + " handwritten digits for " + which + " (pictures of " +
                          std::to_string(picture_shape[1]) + " by " + std::to_string(picture_shape[2]) + ")";
        *answer = (int64_t)(intptr_t)data;
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, "LibTorch couldn't load the handwritten digits: " + torch_said(e));
    }
}

// values: a list of lists of numbers (one list per example), whether they are decimals (1), the answers
// (a list of whole numbers) -> a data set
EXPORT int alk_ai_data_from_lists(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    AlkList *examples = list_of(values[0]), *answers = list_of(values[2]);
    bool decimals = values[1] != 0;
    if (examples->length != answers->length)
        return fail(problem, alloc, "There are " + std::to_string(examples->length) + " examples but " +
                                    std::to_string(answers->length) + " answers: each example needs one answer.");
    if (examples->length == 0) return fail(problem, alloc, "A data set needs at least one example.");
    int64_t numbers = list_of(examples->items[0])->length;
    std::vector<float> flat;
    flat.reserve((size_t)(examples->length * numbers));
    std::vector<int64_t> right(answers->items, answers->items + answers->length);
    for (int64_t i = 0; i < examples->length; i++) {
        AlkList *example = list_of(examples->items[i]);
        if (example->length != numbers)
            return fail(problem, alloc, "Example " + std::to_string(i + 1) + " has " + std::to_string(example->length) +
                                        " numbers, but the first has " + std::to_string(numbers) + ": every example "
                                        "needs the same number.");
        for (int64_t j = 0; j < numbers; j++)
            flat.push_back(decimals ? (float)as_decimal(example->items[j]) : (float)example->items[j]);
        if (right[i] < 0)
            return fail(problem, alloc, "Answer " + std::to_string(i + 1) + " is " + std::to_string(right[i]) +
                                        ", but answers are counted from 0.");
    }
    try {
        auto *data = new DataSet();
        data->inputs = torch::from_blob(flat.data(), {examples->length, numbers}).clone().to(device());
        data->answers = torch::tensor(right, torch::kLong).to(device());
        data->described = std::to_string(examples->length) + " examples of " + std::to_string(numbers) + " numbers each";
        *answer = (int64_t)(intptr_t)data;
        return 0;
    } catch (const std::exception &e) {
        return fail(problem, alloc, "LibTorch couldn't make the data set: " + torch_said(e));
    }
}

// --- words ----------------------------------------------------------------------------------------------------

// -> where networks run, in words
EXPORT int alk_ai_device(const int64_t *values, int64_t *answer, char **problem, Alloc alloc) {
    (void)values; (void)problem;
    try {
        device();
    } catch (const std::exception &e) {
        return fail(problem, alloc, "LibTorch couldn't start: " + torch_said(e));
    }
    *answer = (int64_t)(intptr_t)made_text(alloc, device_words);
    return 0;
}

EXPORT char *alk_ai_network_text(void *value, Alloc alloc) {
    auto *net = (Network *)value;
    return made_text(alloc, "a network with layers of " + listed(net->sizes) + ", on " + device_words);
}

EXPORT char *alk_ai_data_text(void *value, Alloc alloc) {
    return made_text(alloc, ((DataSet *)value)->described);
}
