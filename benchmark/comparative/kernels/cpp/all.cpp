// Comparative benchmark kernels: C++ baseline.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <regex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace {
constexpr int64_t MOD = 1000000007LL;
constexpr int64_t N_INT = 2000000;
constexpr double N_FLOAT = 1000000.0;
constexpr size_t N_MEM = 100000;
constexpr size_t N_SORT = 20000;
constexpr size_t N_TEXT = 1024;
constexpr int32_t N_PAR = 400000;
constexpr const char *IO_PATH = "build/comparative/io.txt";
constexpr const char *PATTERN = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
constexpr int64_t IM = 139968, IA = 3877, IC = 29573;
constexpr size_t DNA_LENGTH = 500000, KMER_LENGTH = 100000, REGEX_LENGTH = 100000;
constexpr int TREE_DEPTH = 14, TREE_ROUNDS = 8, TREE_NODES = 32767;
constexpr int MANDEL_SIZE = 400, MANDEL_LIMIT = 50;
constexpr int NBODY_STEPS = 100000, PI_DIGITS = 500, SPECTRAL_N = 100;

int64_t gen_dna(std::vector<unsigned char> &out, size_t length, int64_t seed) {
    out.resize(length);
    for (size_t i = 0; i < length; i += 1) {
        seed = (seed * IA + IC) % IM;
        double value = static_cast<double>(seed) / static_cast<double>(IM);
        out[i] = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
    }
    return seed;
}

int64_t binary_trees() {
    std::array<int64_t, TREE_NODES> left{}, right{};
    int64_t used = 0;
    auto make = [&](auto &&self, int depth) -> int64_t {
        if (depth == 0) {
            int64_t index = used++;
            left[index] = right[index] = -1;
            return index;
        }
        int64_t l = self(self, depth - 1);
        int64_t r = self(self, depth - 1);
        int64_t index = used++;
        left[index] = l;
        right[index] = r;
        return index;
    };
    auto check = [&](auto &&self, int64_t index) -> int64_t {
        if (left[index] < 0) return 1;
        return 1 + self(self, left[index]) + self(self, right[index]);
    };
    int64_t checksum = 0;
    for (int round = 0; round < TREE_ROUNDS; round += 1) {
        used = 0;
        checksum = (checksum * 31 + check(check, make(make, TREE_DEPTH))) % MOD;
    }
    return checksum;
}

int64_t fannkuch(int n) {
    std::array<int, 16> perm1{}, perm{}, count{};
    for (int i = 0; i < n; i += 1) perm1[i] = i;
    int64_t checksum = 0, perm_count = 0;
    int r = n;
    for (;;) {
        while (r != 1) { count[r - 1] = r; r -= 1; }
        std::copy_n(perm1.begin(), n, perm.begin());
        int flips = 0;
        while (perm[0] != 0) {
            int k = perm[0];
            for (int i = 0; i < (k + 1) / 2; i += 1) std::swap(perm[i], perm[k - i]);
            flips += 1;
        }
        checksum += perm_count % 2 == 0 ? flips : -flips;
        perm_count += 1;
        for (;;) {
            if (r == n) return checksum;
            int first = perm1[0];
            for (int i = 0; i < r; i += 1) perm1[i] = perm1[i + 1];
            perm1[r] = first;
            count[r] -= 1;
            if (count[r] > 0) break;
            r += 1;
        }
    }
}

int64_t fasta() {
    int64_t seed = 42, hash = 5381;
    for (size_t i = 0; i < DNA_LENGTH; i += 1) {
        seed = (seed * IA + IC) % IM;
        double value = static_cast<double>(seed) / static_cast<double>(IM);
        int byte = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
        hash = (hash * 33 + byte) % MOD;
    }
    return hash;
}

int base_index(unsigned char byte) {
    return byte == 97 ? 0 : byte == 99 ? 1 : byte == 103 ? 2 : 3;
}

int64_t k_nucleotide() {
    std::vector<unsigned char> dna;
    gen_dna(dna, KMER_LENGTH, 42);
    std::unordered_map<int64_t, int64_t> two, four;
    two.reserve(32);
    four.reserve(512);
    for (size_t i = 0; i + 1 < dna.size(); i += 1) {
        two[base_index(dna[i]) * 4 + base_index(dna[i + 1])] += 1;
    }
    for (size_t i = 0; i + 3 < dna.size(); i += 1) {
        four[((base_index(dna[i]) * 4 + base_index(dna[i + 1])) * 4
              + base_index(dna[i + 2])) * 4 + base_index(dna[i + 3])] += 1;
    }
    int64_t checksum = 0;
    for (int a = 0; a < 4; a += 1) for (int b = 0; b < 4; b += 1) {
        auto found = two.find(a * 4 + b);
        checksum = (checksum * 31 + (found == two.end() ? 0 : found->second)) % MOD;
    }
    for (int a = 0; a < 4; a += 1) for (int b = 0; b < 4; b += 1)
        for (int c = 0; c < 4; c += 1) for (int d = 0; d < 4; d += 1) {
            auto found = four.find(((a * 4 + b) * 4 + c) * 4 + d);
            checksum = (checksum * 31 + (found == four.end() ? 0 : found->second)) % MOD;
        }
    return checksum;
}

int64_t mandelbrot() {
    int64_t checksum = 0;
    for (int y = 0; y < MANDEL_SIZE; y += 1) {
        double ci = 2.0 * y / MANDEL_SIZE - 1.0;
        int64_t row = 0;
        for (int x = 0; x < MANDEL_SIZE; x += 1) {
            double cr = 2.0 * x / MANDEL_SIZE - 1.5;
            double zr = 0.0, zi = 0.0;
            bool inside = true;
            for (int i = 0; i < MANDEL_LIMIT; i += 1) {
                double zr2 = zr * zr, zi2 = zi * zi;
                if (zr2 + zi2 > 4.0) { inside = false; break; }
                zi = 2.0 * zr * zi + ci;
                zr = zr2 - zi2 + cr;
            }
            row = (row * 31 + (inside ? 1 : 0)) % MOD;
        }
        checksum = (checksum * 31 + row) % MOD;
    }
    return checksum;
}

struct Body { double x, y, z, vx, vy, vz, mass; };
constexpr double PI = 3.141592653589793;
constexpr double SOLAR_MASS = 4.0 * PI * PI;
constexpr double DAYS = 365.24;

int64_t nbody() {
    std::array<Body, 5> b{{
        {0, 0, 0, 0, 0, 0, SOLAR_MASS},
        {4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
         1.66007664274403694e-03 * DAYS, 7.69901118419740425e-03 * DAYS,
         -6.90460016972063023e-05 * DAYS, 9.54791938424326609e-04 * SOLAR_MASS},
        {8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
         -2.76742510726862411e-03 * DAYS, 4.99852801234917238e-03 * DAYS,
         2.30417297573763929e-05 * DAYS, 2.85885980666130812e-04 * SOLAR_MASS},
        {1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
         2.96460137564761618e-03 * DAYS, 2.37847173959480950e-03 * DAYS,
         -2.96589568540237556e-05 * DAYS, 4.36624404335156298e-05 * SOLAR_MASS},
        {1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
         2.68067772490389322e-03 * DAYS, 1.62824170038242295e-03 * DAYS,
         -9.51592254519715870e-05 * DAYS, 5.15138902046611451e-05 * SOLAR_MASS},
    }};
    double px = 0, py = 0, pz = 0;
    for (const auto &body : b) { px += body.vx * body.mass; py += body.vy * body.mass; pz += body.vz * body.mass; }
    b[0].vx = -px / b[0].mass; b[0].vy = -py / b[0].mass; b[0].vz = -pz / b[0].mass;
    for (int step = 0; step < NBODY_STEPS; step += 1) {
        for (int i = 0; i < 5; i += 1) {
            for (int j = i + 1; j < 5; j += 1) {
                double dx = b[i].x - b[j].x, dy = b[i].y - b[j].y, dz = b[i].z - b[j].z;
                double d2 = dx * dx + dy * dy + dz * dz;
                double mag = 0.01 / (d2 * std::sqrt(d2));
                double bj_mass = b[j].mass * mag;
                b[i].vx -= dx * bj_mass; b[i].vy -= dy * bj_mass; b[i].vz -= dz * bj_mass;
                double bi_mass = b[i].mass * mag;
                b[j].vx += dx * bi_mass; b[j].vy += dy * bi_mass; b[j].vz += dz * bi_mass;
            }
            b[i].x += 0.01 * b[i].vx; b[i].y += 0.01 * b[i].vy; b[i].z += 0.01 * b[i].vz;
        }
    }
    double energy = 0;
    for (int i = 0; i < 5; i += 1) {
        energy += 0.5 * b[i].mass * (b[i].vx * b[i].vx + b[i].vy * b[i].vy + b[i].vz * b[i].vz);
        for (int j = i + 1; j < 5; j += 1) {
            double dx = b[i].x - b[j].x, dy = b[i].y - b[j].y, dz = b[i].z - b[j].z;
            energy -= b[i].mass * b[j].mass / std::sqrt(dx * dx + dy * dy + dz * dz);
        }
    }
    return static_cast<int64_t>(energy * 1000000000.0);
}

int64_t pidigits() {
    std::vector<int> a(PI_DIGITS + 1, 2);
    std::string out;
    out.reserve(PI_DIGITS + 1);
    int nines = 0, predigit = 0;
    for (int j = 1; j <= PI_DIGITS; j += 1) {
        int q = 0;
        for (int i = PI_DIGITS; i >= 1; i -= 1) {
            int x = 10 * a[i - 1] + q * i;
            int den = 2 * i - 1;
            a[i - 1] = x % den;
            q = x / den;
        }
        a[0] = q % 10;
        q /= 10;
        if (q == 9) nines += 1;
        else if (q == 10) {
            out.push_back(static_cast<char>('0' + predigit + 1));
            out.append(nines, '0');
            predigit = 0; nines = 0;
        } else {
            out.push_back(static_cast<char>('0' + predigit));
            predigit = q;
            out.append(nines, '9');
            nines = 0;
        }
    }
    out.push_back(static_cast<char>('0' + predigit));
    int64_t hash = 5381;
    for (unsigned char byte : out) hash = (hash * 33 + byte) % MOD;
    return hash;
}

int64_t regex_redux() {
    std::vector<unsigned char> data;
    gen_dna(data, REGEX_LENGTH, 42);
    const std::string dna(data.begin(), data.end());
    const std::array<std::string, 9> texts{{
        "agggtaaa|tttaccct", "[cgt]gggtaaa|tttaccc[acg]",
        "a[act]ggtaaa|tttacc[agt]t", "ag[act]gtaaa|tttac[agt]ct",
        "agg[act]taaa|ttta[agt]cct", "aggg[acg]aaa|ttt[cgt]ccct",
        "agggt[cgt]aa|tt[acg]accct", "agggta[cgt]a|t[acg]taccct",
        "agggtaa[cgt]|[acg]ttaccct",
    }};
    int64_t checksum = 0;
    std::regex last;
    for (size_t p = 0; p < texts.size(); p += 1) {
        std::regex pattern("(?:" + texts[p] + ")");
        if (p == texts.size() - 1) last = pattern;
        int64_t count = 0;
        for (std::sregex_iterator it(dna.begin(), dna.end(), pattern), end; it != end; ++it) count += 1;
        checksum = (checksum * 31 + count) % MOD;
    }
    std::string replaced = std::regex_replace(dna, last, "-");
    int64_t hash = 5381;
    for (unsigned char byte : replaced) hash = (hash * 33 + byte) % MOD;
    return checksum * MOD + hash;
}

int64_t reverse_complement() {
    std::vector<unsigned char> data;
    gen_dna(data, DNA_LENGTH, 42);
    int64_t hash = 5381;
    for (auto it = data.rbegin(); it != data.rend(); ++it) {
        unsigned char byte = *it;
        unsigned char comp = byte == 97 ? 116 : byte == 99 ? 103 : byte == 103 ? 99 : 97;
        hash = (hash * 33 + comp) % MOD;
    }
    return hash;
}

double eval_a(int i, int j) {
    double fi = i, fj = j;
    return 1.0 / (((fi + fj) * (fi + fj + 1.0) / 2.0) + fi + 1.0);
}

int64_t spectral_norm() {
    std::array<double, SPECTRAL_N> u{}, v{};
    u.fill(1.0);
    for (int iteration = 0; iteration < 10; iteration += 1) {
        for (int i = 0; i < SPECTRAL_N; i += 1) {
            double total = 0;
            for (int j = 0; j < SPECTRAL_N; j += 1) total += eval_a(i, j) * u[j];
            v[i] = total;
        }
        for (int i = 0; i < SPECTRAL_N; i += 1) {
            double total = 0;
            for (int j = 0; j < SPECTRAL_N; j += 1) total += eval_a(j, i) * v[j];
            u[i] = total;
        }
    }
    double vbv = 0, vv = 0;
    for (int i = 0; i < SPECTRAL_N; i += 1) { vbv += u[i] * v[i]; vv += v[i] * v[i]; }
    return static_cast<int64_t>(std::sqrt(vbv / vv) * 1000000000.0);
}

int64_t integer_work() {
    int64_t total = 0;
    for (int64_t i = 0; i < N_INT; i += 1) total += (i * 3 + 1) % 1000003;
    return total;
}
int64_t float_work() {
    double x = 0;
    for (double i = 0; i < N_FLOAT; i += 1.0) x = x + (i / 1000000.0 + 1.0) * 0.999;
    return static_cast<int64_t>(x * 1000.0);
}
int64_t memory_work() {
    std::vector<int64_t> xs(N_MEM, 0);
    int64_t value = 3;
    for (auto &slot : xs) { slot = value; value += 17; if (value >= 1000003) value -= 1000003; }
    int64_t total = 0;
    for (int64_t value2 : xs) total += value2;
    return total;
}
void sift_down(std::vector<int64_t> &xs, size_t start, size_t end) {
    size_t root = start;
    while (root * 2 + 1 <= end) {
        size_t child = root * 2 + 1;
        if (child + 1 <= end && xs[child] < xs[child + 1]) child += 1;
        if (xs[root] < xs[child]) { std::swap(xs[root], xs[child]); root = child; }
        else return;
    }
}
int64_t sort_work() {
    std::vector<int64_t> xs(N_SORT);
    int64_t x = 1;
    for (auto &slot : xs) { x = (x * 1103515245 + 12345) % 2147483647; slot = x; }
    size_t start = std::size(xs) / 2;
    while (start > 0) { start -= 1; sift_down(xs, start, xs.size() - 1); }
    size_t end = xs.size() - 1;
    while (end > 0) { std::swap(xs[0], xs[end]); end -= 1; if (end > 0) sift_down(xs, 0, end); }
    int64_t total = 0;
    for (int64_t value : xs) total = (total * 31 + value) % MOD;
    return total;
}
int64_t text_work() {
    size_t length = std::strlen(PATTERN);
    int64_t hash = 5381;
    for (size_t round = 0; round < N_TEXT; round += 1) for (size_t i = 0; i < length; i += 1) {
        hash = (hash * 33 + static_cast<unsigned char>(PATTERN[i])) % MOD;
    }
    return hash;
}
int64_t map_work() {
    std::unordered_map<int64_t, int64_t> values;
    values.reserve(16384);
    for (int64_t i = 0; i < 10000; i += 1) values[(i * 7919) % 100003] += i;
    int64_t total = 0;
    for (int64_t i = 0; i < 10000; i += 1) {
        auto found = values.find((i * 7919) % 100003);
        if (found != values.end()) total += found->second;
    }
    return total;
}
int32_t chunk_sum(int32_t start, int32_t count) {
    int32_t total = 0;
    for (int32_t i = 0; i < count; i += 1) total += (start + i) % 97;
    return total;
}
int64_t parallel_work() {
    std::array<int64_t, 4> results{};
    std::array<std::thread, 4> threads;
    int32_t quarter = N_PAR / 4;
    for (int i = 0; i < 4; i += 1) threads[i] = std::thread([&, i] { results[i] = chunk_sum(quarter * i, quarter); });
    for (auto &thread : threads) thread.join();
    return results[0] + results[1] + results[2] + results[3];
}
int64_t io_read() {
    std::ifstream file(IO_PATH, std::ios::binary | std::ios::ate);
    if (!file) return -1;
    std::streamsize length = file.tellg();
    if (length < 0) return -1;
    file.seekg(0, std::ios::beg);
    std::vector<unsigned char> data(static_cast<size_t>(length));
    if (!file.read(reinterpret_cast<char *>(data.data()), length)) return -1;
    int64_t total = 0;
    for (unsigned char byte : data) total = (total * 31 + byte) % MOD;
    return total;
}

int64_t dispatch(const std::string &which) {
    if (which == "binary_trees") return binary_trees();
    if (which == "fannkuch_redux") return fannkuch(8);
    if (which == "fasta") return fasta();
    if (which == "k_nucleotide") return k_nucleotide();
    if (which == "mandelbrot") return mandelbrot();
    if (which == "nbody") return nbody();
    if (which == "pidigits") return pidigits();
    if (which == "regex_redux") return regex_redux();
    if (which == "reverse_complement") return reverse_complement();
    if (which == "spectral_norm") return spectral_norm();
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
    auto start = std::chrono::steady_clock::now();
    int64_t result = dispatch(which);
    auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now() - start);
    std::printf("RESULT %lld %lld\n", static_cast<long long>(result),
                static_cast<long long>(elapsed.count()));
    return 0;
}
