// Standardized Cerulean cross-language benchmark kernels.
// Keep constants and algorithms aligned with the C, Rust, and Cerulean kernels.
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace {

constexpr int64_t N_INT = 2000000;
constexpr double N_FLOAT = 1000000.0;
constexpr size_t N_MEM = 100000;
constexpr size_t N_SORT = 20000;
constexpr size_t N_TEXT = 1024;
constexpr int32_t N_PAR = 400000;
constexpr const char *IO_PATH = "build/bench/io.txt";
constexpr const char *PATTERN =
    "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

int64_t integer_work() {
    int64_t total = 0;
    for (int64_t i = 0; i < N_INT; i += 1) {
        total = total + (i * 3 + 1) % 1000003;
    }
    return total;
}

int64_t float_work() {
    double x = 0.0;
    for (double i = 0.0; i < N_FLOAT; i += 1.0) {
        x = x + (i / 1000000.0 + 1.0) * 0.999;
    }
    return static_cast<int64_t>(x * 1000.0);
}

int64_t memory_work() {
    std::vector<int64_t> xs(N_MEM, 0);
    int64_t value = 3;
    for (size_t i = 0; i < N_MEM; i += 1) {
        xs[i] = value;
        value += 17;
        if (value >= 1000003) {
            value -= 1000003;
        }
    }
    int64_t total = 0;
    for (size_t i = 0; i < N_MEM; i += 1) {
        total += xs[i];
    }
    return total;
}

void sift_down(std::vector<int64_t> &xs, size_t start, size_t end) {
    size_t root = start;
    while (root * 2 + 1 <= end) {
        size_t child = root * 2 + 1;
        if (child + 1 <= end && xs[child] < xs[child + 1]) {
            child += 1;
        }
        if (xs[root] < xs[child]) {
            std::swap(xs[root], xs[child]);
            root = child;
        } else {
            return;
        }
    }
}

void heap_sort(std::vector<int64_t> &xs) {
    if (xs.size() < 2) {
        return;
    }
    size_t start = xs.size() / 2;
    while (start > 0) {
        start -= 1;
        sift_down(xs, start, xs.size() - 1);
    }
    size_t end = xs.size() - 1;
    while (end > 0) {
        std::swap(xs[0], xs[end]);
        end -= 1;
        if (end > 0) {
            sift_down(xs, 0, end);
        }
    }
}

int64_t sort_work() {
    std::vector<int64_t> xs;
    xs.reserve(N_SORT);
    int64_t x = 1;
    for (size_t i = 0; i < N_SORT; i += 1) {
        x = (x * 1103515245 + 12345) % 2147483647;
        xs.push_back(x);
    }
    heap_sort(xs);
    int64_t total = 0;
    for (size_t i = 0; i < N_SORT; i += 1) {
        total = (total * 31 + xs[i]) % 1000000007;
    }
    return total;
}

int64_t text_work() {
    const size_t length = std::strlen(PATTERN);
    int64_t hash = 5381;
    for (size_t round = 0; round < N_TEXT; round += 1) {
        for (size_t i = 0; i < length; i += 1) {
            hash = (hash * 33 + static_cast<int64_t>(static_cast<unsigned char>(PATTERN[i]))) % 1000000007;
        }
    }
    return hash;
}

int64_t map_work() {
    std::unordered_map<int64_t, int64_t> values;
    values.reserve(16384);
    for (int64_t i = 0; i < 10000; i += 1) {
        int64_t key = (i * 7919) % 100003;
        values[key] += i;
    }
    int64_t total = 0;
    for (int64_t i = 0; i < 10000; i += 1) {
        int64_t key = (i * 7919) % 100003;
        auto found = values.find(key);
        if (found != values.end()) {
            total += found->second;
        }
    }
    return total;
}

int32_t chunk_sum(int32_t start, int32_t count) {
    int32_t total = 0;
    for (int32_t i = 0; i < count; i += 1) {
        total += (start + i) % 97;
    }
    return total;
}

int64_t parallel_work() {
    std::array<int64_t, 4> results{};
    std::array<std::thread, 4> threads;
    const int32_t quarter = N_PAR / 4;
    for (int i = 0; i < 4; i += 1) {
        threads[i] = std::thread([&results, quarter, i]() {
            results[i] = chunk_sum(quarter * i, quarter);
        });
    }
    for (auto &thread : threads) {
        thread.join();
    }
    return results[0] + results[1] + results[2] + results[3];
}

int64_t io_read() {
    std::ifstream file(IO_PATH, std::ios::binary | std::ios::ate);
    if (!file) {
        return -1;
    }
    std::streamsize length = file.tellg();
    if (length < 0) {
        return -1;
    }
    file.seekg(0, std::ios::beg);
    std::vector<unsigned char> data(static_cast<size_t>(length));
    if (!file.read(reinterpret_cast<char *>(data.data()), length)) {
        return -1;
    }
    int64_t total = 0;
    for (unsigned char byte : data) {
        total = (total * 31 + static_cast<int64_t>(byte)) % 1000000007;
    }
    return total;
}

int64_t dispatch(const std::string &which) {
    if (which == "integer") return integer_work();
    if (which == "float") return float_work();
    if (which == "memory") return memory_work();
    if (which == "sort") return sort_work();
    if (which == "text") return text_work();
    if (which == "map") return map_work();
    if (which == "concurrency") return parallel_work();
    if (which == "io") return io_read();
    return 0;
}

}  // namespace

int main(int argc, char **argv) {
    const std::string which = argc > 1 ? argv[1] : "startup";
    const auto start = std::chrono::steady_clock::now();
    const int64_t result = dispatch(which);
    const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now() - start);
    std::printf("RESULT %lld %lld\n", static_cast<long long>(result),
                static_cast<long long>(elapsed.count()));
    return 0;
}
