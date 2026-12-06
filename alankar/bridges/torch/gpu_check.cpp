// The check 'alankar install ai' runs: is there a graphics card LibTorch can use, and does it work?
// It multiplies two 4096 by 4096 matrices on the card, and checks the answer against the processor's.
// It says what it found as name=value lines.
#include <torch/torch.h>
#include "card.h"
#include <chrono>
#include <cstdio>

int main() {
    try {
        bool cuda = torch::cuda::is_available();
        std::printf("cuda=%s\n", cuda ? "yes" : "no");
        std::printf("libtorch=%s\n", TORCH_VERSION);
#ifndef _WIN32
        if (!at::hasCUDA()) {  // LibTorch built for the processor only (on Linux, for now): it is checked there
            std::printf("build=processor\n");
            torch::manual_seed(1);
            auto a = torch::rand({1024, 1024}), b = torch::rand({1024, 1024});
            torch::matmul(a, b);
            auto start = std::chrono::steady_clock::now();
            auto made = torch::matmul(a, b);
            double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
            double worst = (made.to(torch::kFloat64) - torch::matmul(a.to(torch::kFloat64), b.to(torch::kFloat64)))
                               .abs().max().item<double>();
            std::printf("seconds=%.6f\n", seconds);
            std::printf("largest_difference=%.6g\n", worst);
            std::printf("right=%s\n", worst < 0.5 ? "yes" : "no");
            return 0;
        }
#endif
        if (!cuda) return 0;
        std::printf("devices=%d\n", (int)torch::cuda::device_count());
        Card card = ask_the_card(0);
        std::printf("device=%s\n", card.name.empty() ? "an NVIDIA graphics card" : card.name.c_str());
        std::printf("capability=%d.%d\n", card.major, card.minor);
        std::printf("memory_gb=%.1f\n", card.memory_gb);
        torch::manual_seed(1);
        auto a = torch::rand({4096, 4096}), b = torch::rand({4096, 4096});
        auto on_card_a = a.to(torch::kCUDA), on_card_b = b.to(torch::kCUDA);
        torch::matmul(on_card_a, on_card_b);  // the first one also starts the card's maths library
        torch::cuda::synchronize();
        auto start = std::chrono::steady_clock::now();
        auto on_card = torch::matmul(on_card_a, on_card_b);
        torch::cuda::synchronize();
        double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        auto on_processor = torch::matmul(a.to(torch::kFloat64), b.to(torch::kFloat64));
        double worst = (on_card.to(torch::kCPU).to(torch::kFloat64) - on_processor).abs().max().item<double>();
        std::printf("seconds=%.6f\n", seconds);
        std::printf("largest_difference=%.6g\n", worst);
        // Each answer adds up 4096 products of numbers below 1 (about 1024); TF32 or float32 rounding is far below 1.
        std::printf("right=%s\n", worst < 0.5 ? "yes" : "no");
    } catch (const std::exception &e) {
        std::printf("problem=%s\n", e.what());
        return 1;
    }
    return 0;
}
