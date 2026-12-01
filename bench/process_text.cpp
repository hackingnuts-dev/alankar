// Benchmark: process text (the same steps as process_text.alk).
#include <cctype>
#include <cstdio>
#include <string>
#include <unordered_map>
#include <vector>

static std::vector<std::string> split_by_spaces(const std::string &text) {
    std::vector<std::string> pieces;
    size_t start = 0;
    while (true) {
        size_t space = text.find(' ', start);
        pieces.push_back(text.substr(start, space - start));
        if (space == std::string::npos) return pieces;
        start = space + 1;
    }
}

int main() {
    const std::vector<std::string> words = {"the", "quick", "brown", "fox", "jumps", "over", "lazy", "dog",
                                            "alankar", "speed"};
    long long seed = 7;
    std::vector<std::string> picked;
    for (int i = 0; i < 500000; i++) {
        seed = (seed * 1103515245 + 12345) % 2147483648LL;
        picked.push_back(words[seed % 10]);
    }

    std::unordered_map<std::string, long long> counts;
    for (const auto &word : picked) counts[word]++;
    std::printf("%lld\n", counts["fox"]);

    long long long_words = 0, starting_with_s = 0;
    for (const auto &word : picked) {
        if (word.size() > 4) long_words++;
        std::string shouted = word;
        for (char &c : shouted) c = (char)std::toupper((unsigned char)c);
        if (shouted.rfind("S", 0) == 0) starting_with_s++;
    }
    std::printf("%lld\n%lld\n", long_words, starting_with_s);

    const std::string sentence = "the quick brown fox jumps over the lazy dog";
    long long pieces_seen = 0;
    for (int i = 0; i < 100000; i++) pieces_seen += (long long)split_by_spaces(sentence).size();
    std::printf("%lld\n", pieces_seen);
}
