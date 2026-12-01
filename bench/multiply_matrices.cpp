// Benchmark: multiply two 500 by 500 matrices of decimal numbers (the same steps as multiply_matrices.alk).
#include <cstdio>
#include <vector>

int main() {
    const int size = 500;
    std::vector<std::vector<double>> a, b;
    for (long long i = 1; i <= size; i++) {
        std::vector<double> row_a, row_b;
        for (long long j = 1; j <= size; j++) {
            row_a.push_back((double)((i * j) % 7) / 7);
            row_b.push_back((double)((i + j) % 5) / 5);
        }
        a.push_back(row_a);
        b.push_back(row_b);
    }
    std::vector<std::vector<double>> product;
    for (int i = 0; i < size; i++) {
        const std::vector<double> &row = a[i];
        std::vector<double> answers;
        for (int j = 0; j < size; j++) {
            double total = 0.0;
            for (int k = 0; k < size; k++) total = total + row[k] * b[k][j];
            answers.push_back(total);
        }
        product.push_back(answers);
    }
    double check = 0.0;
    for (const auto &answers : product)
        for (double value : answers) check = check + value;
    std::printf("%.15g\n%.15g\n", check, product[2][6]);
}
