// The AI benchmark in C++ with LibTorch: exactly what bench/train_digits.alk does through Alankar's bridge
// (alankar/bridges/torch/torch_bridge.cpp): the same network (784, 128 and 10, ReLU between), Adam at 0.001,
// 64 examples at a time in a new random order each round, the data on the graphics card, seed 1.
// 'alankar bench --ai' builds it against the pinned LibTorch and times both.
#include <torch/torch.h>

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

static bool read_idx(const std::string &path, int dimensions, std::vector<int64_t> &shape, std::vector<uint8_t> &bytes) {
    std::ifstream file(path, std::ios::binary);
    if (!file) return false;
    auto big_endian = [&file]() {
        unsigned char b[4];
        file.read((char *)b, 4);
        return (int64_t)b[0] << 24 | (int64_t)b[1] << 16 | (int64_t)b[2] << 8 | b[3];
    };
    if (big_endian() != 0x800 + dimensions) return false;
    int64_t total = 1;
    for (int i = 0; i < dimensions; i++) shape.push_back(big_endian()), total *= shape.back();
    bytes.resize((size_t)total);
    file.read((char *)bytes.data(), total);
    return (bool)file;
}

struct Data { torch::Tensor inputs, answers; };

static Data digits(const std::string &folder, const std::string &stem, torch::Device device) {
    std::vector<int64_t> picture_shape, label_shape;
    std::vector<uint8_t> pictures, labels;
    if (!read_idx(folder + "\\" + stem + "-images-idx3-ubyte", 3, picture_shape, pictures) ||
        !read_idx(folder + "\\" + stem + "-labels-idx1-ubyte", 1, label_shape, labels)) {
        std::fprintf(stderr, "The handwritten digits aren't in %s\n", folder.c_str());
        std::exit(2);
    }
    int64_t count = picture_shape[0], numbers = picture_shape[1] * picture_shape[2];
    return {torch::from_blob(pictures.data(), {count, numbers}, torch::kUInt8).to(torch::kFloat32).div_(255.0f).to(device),
            torch::from_blob(labels.data(), {count}, torch::kUInt8).to(torch::kLong).to(device)};
}

int main(int argc, char **argv) {
    torch::manual_seed(1);
    torch::Device device = torch::cuda::is_available() ? torch::Device(torch::kCUDA, 0) : torch::Device(torch::kCPU);
    if (device.is_cuda()) torch::cuda::manual_seed_all(1);
    std::string folder = argc > 1 ? argv[1] : std::getenv("ALANKAR_MNIST");
    Data training = digits(folder, "train", device), testing = digits(folder, "t10k", device);

    // The layers are made one after another, as the bridge makes them: written as Sequential(Linear(...), ReLU(),
    // Linear(...)), C++ may make them in any order (Microsoft's compiler makes the last first), so their random
    // starting weights would differ.
    torch::nn::Sequential model;
    model->push_back(torch::nn::Linear(784, 128));
    model->push_back(torch::nn::ReLU());
    model->push_back(torch::nn::Linear(128, 10));
    model->to(device);
    torch::optim::Adam optimiser(model->parameters(), torch::optim::AdamOptions(1e-3));

    auto started = std::chrono::steady_clock::now();
    int64_t count = training.inputs.size(0), at_once = 64;
    model->train();
    for (int round = 1; round <= 5; round++) {
        auto order = torch::randperm(count, torch::TensorOptions().dtype(torch::kLong).device(device));
        for (int64_t start = 0; start < count; start += at_once) {
            auto chosen = order.slice(0, start, std::min(start + at_once, count));
            auto inputs = training.inputs.index_select(0, chosen);
            auto answers = training.answers.index_select(0, chosen);
            optimiser.zero_grad();
            auto loss = torch::nn::functional::cross_entropy(model->forward(inputs), answers);
            loss.backward();
            optimiser.step();
        }
    }
    if (device.is_cuda()) torch::cuda::synchronize();
    double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - started).count();

    model->eval();
    torch::NoGradGuard no_grad;
    auto right = model->forward(testing.inputs).argmax(1).eq(testing.answers).sum().item<int64_t>();
    std::printf("training seconds: %.3f\n", seconds);
    std::printf("accuracy: %.2f\n", 100.0 * right / testing.inputs.size(0));
    return 0;
}
