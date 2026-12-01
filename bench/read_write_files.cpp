// Benchmark: write a hundred thousand lines to a file, read them back, add up the numbers
// (the same work as read_write_files.alk, written the way C++ usually does it: the file is opened once).
#include <cstdio>
#include <fstream>
#include <string>
#include <vector>

int main() {
    {
        std::ofstream out("numbers.txt");
        out << "0\n";
        for (long long n = 1; n <= 100000; n++) out << n * 3 << "\n";
    }
    std::ifstream in("numbers.txt");
    std::vector<std::string> lines;
    std::string line;
    while (std::getline(in, line)) lines.push_back(line);
    in.close();
    double total = 0;
    for (const auto &l : lines) total += std::stod(l);
    std::printf("%zu\n%.15g\n", lines.size(), total);
    std::remove("numbers.txt");
}
