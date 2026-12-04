/* Comparative benchmark kernels: C baseline.
 *
 * One executable implements the ten Computer Language Benchmarks Game tasks
 * and the nine systems workloads. Every domain prints RESULT <checksum> <ns>
 * so the harness can validate the algorithm before timing it.
 */
#define _POSIX_C_SOURCE 200809L

#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MOD 1000000007LL
#define N_INT 2000000LL
#define N_FLOAT 1000000.0
#define N_MEM 100000
#define N_SORT 20000
#define N_TEXT 1024
#define N_PAR 400000
#define IO_PATH "build/comparative/io.txt"
#define PATTERN "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
#define IM 139968LL
#define IA 3877LL
#define IC 29573LL
#define DNA_LENGTH 500000
#define KMER_LENGTH 100000
#define REGEX_LENGTH 100000
#define TREE_DEPTH 14
#define TREE_ROUNDS 8
#define TREE_NODES 32767
#define MANDEL_SIZE 400
#define MANDEL_LIMIT 50
#define NBODY_STEPS 100000
#define PI_DIGITS 500
#define SPECTRAL_N 100

static int64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

static int64_t gen_dna(unsigned char *out, size_t length, int64_t seed) {
    for (size_t i = 0; i < length; i += 1) {
        seed = (seed * IA + IC) % IM;
        double value = (double)seed / (double)IM;
        out[i] = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
    }
    return seed;
}

/* binary-trees */
static int64_t tree_left[TREE_NODES];
static int64_t tree_right[TREE_NODES];
static int64_t tree_count;

static int64_t make_tree(int depth) {
    if (depth == 0) {
        int64_t index = tree_count++;
        tree_left[index] = -1;
        tree_right[index] = -1;
        return index;
    }
    int64_t l = make_tree(depth - 1);
    int64_t r = make_tree(depth - 1);
    int64_t index = tree_count++;
    tree_left[index] = l;
    tree_right[index] = r;
    return index;
}

static int64_t check_tree(int64_t index) {
    int64_t l = tree_left[index];
    if (l < 0) {
        return 1;
    }
    return 1 + check_tree(l) + check_tree(tree_right[index]);
}

static int64_t binary_trees(void) {
    int64_t checksum = 0;
    for (int round = 0; round < TREE_ROUNDS; round += 1) {
        tree_count = 0;
        int64_t root = make_tree(TREE_DEPTH);
        checksum = (checksum * 31 + check_tree(root)) % MOD;
    }
    return checksum;
}

/* fannkuch-redux */
static int64_t fannkuch(int n) {
    int perm1[16];
    int perm[16];
    int count[16];
    for (int i = 0; i < n; i += 1) {
        perm1[i] = i;
    }
    memset(count, 0, sizeof(count));
    int64_t checksum = 0;
    int64_t perm_count = 0;
    int r = n;
    for (;;) {
        while (r != 1) {
            count[r - 1] = r;
            r -= 1;
        }
        memcpy(perm, perm1, (size_t)n * sizeof(int));
        int flips = 0;
        while (perm[0] != 0) {
            int k = perm[0];
            for (int i = 0; i < (k + 1) / 2; i += 1) {
                int tmp = perm[i];
                perm[i] = perm[k - i];
                perm[k - i] = tmp;
            }
            flips += 1;
        }
        if (perm_count % 2 == 0) {
            checksum += flips;
        } else {
            checksum -= flips;
        }
        perm_count += 1;
        for (;;) {
            if (r == n) {
                return checksum;
            }
            int first = perm1[0];
            for (int i = 0; i < r; i += 1) {
                perm1[i] = perm1[i + 1];
            }
            perm1[r] = first;
            count[r] -= 1;
            if (count[r] > 0) {
                break;
            }
            r += 1;
        }
    }
}

/* fasta */
static int64_t fasta(void) {
    int64_t seed = 42;
    int64_t hash = 5381;
    for (size_t i = 0; i < DNA_LENGTH; i += 1) {
        seed = (seed * IA + IC) % IM;
        double value = (double)seed / (double)IM;
        int byte = value < 0.25 ? 97 : value < 0.5 ? 99 : value < 0.75 ? 103 : 116;
        hash = (hash * 33 + byte) % MOD;
    }
    return hash;
}

/* k-nucleotide: open-addressed integer map */
typedef struct {
    int64_t *keys;
    int64_t *values;
    unsigned char *used;
    size_t capacity;
} IntMap;

static size_t map_slot(const IntMap *map, int64_t key) {
    uint64_t h = (uint64_t)key;
    h ^= h >> 33;
    h *= 0xff51afd7ed558ccdULL;
    h ^= h >> 33;
    size_t slot = (size_t)h & (map->capacity - 1);
    while (map->used[slot] && map->keys[slot] != key) {
        slot = (slot + 1) & (map->capacity - 1);
    }
    return slot;
}

static void map_add(IntMap *map, int64_t key, int64_t delta) {
    size_t slot = map_slot(map, key);
    if (!map->used[slot]) {
        map->used[slot] = 1;
        map->keys[slot] = key;
        map->values[slot] = 0;
    }
    map->values[slot] += delta;
}

static int64_t map_get(const IntMap *map, int64_t key) {
    size_t slot = map_slot(map, key);
    return map->used[slot] ? map->values[slot] : 0;
}

static int base_index(unsigned char byte) {
    return byte == 97 ? 0 : byte == 99 ? 1 : byte == 103 ? 2 : 3;
}

static int64_t k_nucleotide(void) {
    unsigned char dna[KMER_LENGTH];
    gen_dna(dna, sizeof(dna), 42);
    IntMap two = {0};
    IntMap four = {0};
    two.capacity = 1024;
    four.capacity = 4096;
    two.keys = calloc(two.capacity, sizeof(int64_t));
    two.values = calloc(two.capacity, sizeof(int64_t));
    two.used = calloc(two.capacity, sizeof(unsigned char));
    four.keys = calloc(four.capacity, sizeof(int64_t));
    four.values = calloc(four.capacity, sizeof(int64_t));
    four.used = calloc(four.capacity, sizeof(unsigned char));
    if (!two.keys || !two.values || !two.used || !four.keys || !four.values || !four.used) {
        return -1;
    }
    for (size_t i = 0; i + 1 < sizeof(dna); i += 1) {
        map_add(&two, base_index(dna[i]) * 4 + base_index(dna[i + 1]), 1);
    }
    for (size_t i = 0; i + 3 < sizeof(dna); i += 1) {
        int64_t key = ((base_index(dna[i]) * 4 + base_index(dna[i + 1])) * 4
                       + base_index(dna[i + 2])) * 4 + base_index(dna[i + 3]);
        map_add(&four, key, 1);
    }
    int64_t checksum = 0;
    for (int a = 0; a < 4; a += 1) {
        for (int b = 0; b < 4; b += 1) {
            checksum = (checksum * 31 + map_get(&two, a * 4 + b)) % MOD;
        }
    }
    for (int a = 0; a < 4; a += 1) {
        for (int b = 0; b < 4; b += 1) {
            for (int c = 0; c < 4; c += 1) {
                for (int d = 0; d < 4; d += 1) {
                    int64_t key = ((a * 4 + b) * 4 + c) * 4 + d;
                    checksum = (checksum * 31 + map_get(&four, key)) % MOD;
                }
            }
        }
    }
    free(two.keys); free(two.values); free(two.used);
    free(four.keys); free(four.values); free(four.used);
    return checksum;
}

/* mandelbrot */
static int64_t mandelbrot(void) {
    int64_t checksum = 0;
    for (int y = 0; y < MANDEL_SIZE; y += 1) {
        double ci = 2.0 * (double)y / (double)MANDEL_SIZE - 1.0;
        int64_t row = 0;
        for (int x = 0; x < MANDEL_SIZE; x += 1) {
            double cr = 2.0 * (double)x / (double)MANDEL_SIZE - 1.5;
            double zr = 0.0;
            double zi = 0.0;
            int inside = 1;
            for (int i = 0; i < MANDEL_LIMIT; i += 1) {
                double zr2 = zr * zr;
                double zi2 = zi * zi;
                if (zr2 + zi2 > 4.0) {
                    inside = 0;
                    break;
                }
                zi = 2.0 * zr * zi + ci;
                zr = zr2 - zi2 + cr;
            }
            row = (row * 31 + inside) % MOD;
        }
        checksum = (checksum * 31 + row) % MOD;
    }
    return checksum;
}

/* n-body */
typedef struct {
    double x, y, z;
    double vx, vy, vz;
    double mass;
} Body;

static const double PI = 3.141592653589793;
static const double SOLAR_MASS = 4.0 * 3.141592653589793 * 3.141592653589793;
static const double DAYS_PER_YEAR = 365.24;

static void init_bodies(Body b[5]) {
    double sm = SOLAR_MASS;
    b[0] = (Body){0.0, 0.0, 0.0, 0.0, 0.0, 0.0, sm};
    b[1] = (Body){4.84143144246472090e+00, -1.16032004402742839e+00,
                  -1.03622044471123109e-01, 1.66007664274403694e-03 * DAYS_PER_YEAR,
                  7.69901118419740425e-03 * DAYS_PER_YEAR,
                  -6.90460016972063023e-05 * DAYS_PER_YEAR,
                  9.54791938424326609e-04 * sm};
    b[2] = (Body){8.34336671824457987e+00, 4.12479856412430479e+00,
                  -4.03523417114321381e-01, -2.76742510726862411e-03 * DAYS_PER_YEAR,
                  4.99852801234917238e-03 * DAYS_PER_YEAR,
                  2.30417297573763929e-05 * DAYS_PER_YEAR,
                  2.85885980666130812e-04 * sm};
    b[3] = (Body){1.28943695621391310e+01, -1.51111514016986312e+01,
                  -2.23307578892655734e-01, 2.96460137564761618e-03 * DAYS_PER_YEAR,
                  2.37847173959480950e-03 * DAYS_PER_YEAR,
                  -2.96589568540237556e-05 * DAYS_PER_YEAR,
                  4.36624404335156298e-05 * sm};
    b[4] = (Body){1.53796971148509165e+01, -2.59193146099879641e+01,
                  1.79258772950371181e-01, 2.68067772490389322e-03 * DAYS_PER_YEAR,
                  1.62824170038242295e-03 * DAYS_PER_YEAR,
                  -9.51592254519715870e-05 * DAYS_PER_YEAR,
                  5.15138902046611451e-05 * sm};
}

static int64_t nbody(void) {
    Body b[5];
    init_bodies(b);
    double px = 0.0, py = 0.0, pz = 0.0;
    for (int i = 0; i < 5; i += 1) {
        px += b[i].vx * b[i].mass;
        py += b[i].vy * b[i].mass;
        pz += b[i].vz * b[i].mass;
    }
    double sun_mass = b[0].mass;
    b[0].vx = -px / sun_mass;
    b[0].vy = -py / sun_mass;
    b[0].vz = -pz / sun_mass;
    for (int step = 0; step < NBODY_STEPS; step += 1) {
        for (int i = 0; i < 5; i += 1) {
            Body *bi = &b[i];
            for (int j = i + 1; j < 5; j += 1) {
                Body *bj = &b[j];
                double dx = bi->x - bj->x;
                double dy = bi->y - bj->y;
                double dz = bi->z - bj->z;
                double d2 = dx * dx + dy * dy + dz * dz;
                double distance = sqrt(d2);
                double mag = 0.01 / (d2 * distance);
                double bj_mass = bj->mass * mag;
                bi->vx -= dx * bj_mass;
                bi->vy -= dy * bj_mass;
                bi->vz -= dz * bj_mass;
                double bi_mass = bi->mass * mag;
                bj->vx += dx * bi_mass;
                bj->vy += dy * bi_mass;
                bj->vz += dz * bi_mass;
            }
            bi->x += 0.01 * bi->vx;
            bi->y += 0.01 * bi->vy;
            bi->z += 0.01 * bi->vz;
        }
    }
    double energy = 0.0;
    for (int i = 0; i < 5; i += 1) {
        Body *bi = &b[i];
        energy += 0.5 * bi->mass * (bi->vx * bi->vx + bi->vy * bi->vy + bi->vz * bi->vz);
        for (int j = i + 1; j < 5; j += 1) {
            Body *bj = &b[j];
            double dx = bi->x - bj->x;
            double dy = bi->y - bj->y;
            double dz = bi->z - bj->z;
            energy -= (bi->mass * bj->mass) / sqrt(dx * dx + dy * dy + dz * dz);
        }
    }
    return (int64_t)(energy * 1000000000.0);
}

/* pidigits */
static int64_t pidigits(void) {
    int a[PI_DIGITS + 1];
    char out[PI_DIGITS + 2];
    int out_len = 0;
    int nines = 0;
    int predigit = 0;
    for (int i = 0; i <= PI_DIGITS; i += 1) {
        a[i] = 2;
    }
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
        if (q == 9) {
            nines += 1;
        } else if (q == 10) {
            out[out_len++] = (char)('0' + predigit + 1);
            for (int k = 0; k < nines; k += 1) {
                out[out_len++] = '0';
            }
            predigit = 0;
            nines = 0;
        } else {
            out[out_len++] = (char)('0' + predigit);
            predigit = q;
            for (int k = 0; k < nines; k += 1) {
                out[out_len++] = '9';
            }
            nines = 0;
        }
    }
    out[out_len++] = (char)('0' + predigit);
    int64_t hash = 5381;
    for (int i = 0; i < out_len; i += 1) {
        hash = (hash * 33 + (unsigned char)out[i]) % MOD;
    }
    return hash;
}

/* regex-redux: ordered alternation with literals and character classes */
typedef struct {
    int is_class;
    unsigned char lit;
    unsigned char members[4];
    int member_count;
} Token;

typedef struct {
    Token tokens[8];
    int count;
} Branch;

typedef struct {
    Branch branches[3];
    int count;
} Pattern;

static Pattern parse_pattern(const char *text) {
    Pattern pattern = {0};
    const char *p = text;
    while (*p && pattern.count < 3) {
        Branch *branch = &pattern.branches[pattern.count++];
        while (*p && *p != '|' && branch->count < 8) {
            Token *token = &branch->tokens[branch->count++];
            if (*p == '[') {
                token->is_class = 1;
                p += 1;
                while (*p && *p != ']') {
                    token->members[token->member_count++] = (unsigned char)*p++;
                }
                if (*p == ']') {
                    p += 1;
                }
            } else {
                token->is_class = 0;
                token->lit = (unsigned char)*p++;
            }
        }
        if (*p == '|') {
            p += 1;
        }
    }
    return pattern;
}

static int match_branch(const Branch *branch, const unsigned char *data,
                        size_t length, size_t start) {
    size_t pos = start;
    for (int t = 0; t < branch->count; t += 1) {
        if (pos >= length) {
            return 0;
        }
        const Token *token = &branch->tokens[t];
        unsigned char byte = data[pos];
        if (!token->is_class) {
            if (token->lit != byte) {
                return 0;
            }
        } else {
            int found = 0;
            for (int m = 0; m < token->member_count; m += 1) {
                if (token->members[m] == byte) {
                    found = 1;
                    break;
                }
            }
            if (!found) {
                return 0;
            }
        }
        pos += 1;
    }
    return (int)(pos - start);
}

static int match_at(const Pattern *pattern, const unsigned char *data,
                    size_t length, size_t start) {
    for (int b = 0; b < pattern->count; b += 1) {
        int n = match_branch(&pattern->branches[b], data, length, start);
        if (n > 0) {
            return n;
        }
    }
    return 0;
}

static int64_t regex_redux(void) {
    unsigned char data[REGEX_LENGTH];
    gen_dna(data, sizeof(data), 42);
    static const char *texts[9] = {
        "agggtaaa|tttaccct",
        "[cgt]gggtaaa|tttaccc[acg]",
        "a[act]ggtaaa|tttacc[agt]t",
        "ag[act]gtaaa|tttac[agt]ct",
        "agg[act]taaa|ttta[agt]cct",
        "aggg[acg]aaa|ttt[cgt]ccct",
        "agggt[cgt]aa|tt[acg]accct",
        "agggta[cgt]a|t[acg]taccct",
        "agggtaa[cgt]|[acg]ttaccct",
    };
    Pattern patterns[9];
    for (int i = 0; i < 9; i += 1) {
        patterns[i] = parse_pattern(texts[i]);
    }
    int64_t checksum = 0;
    for (int p = 0; p < 9; p += 1) {
        int64_t count = 0;
        size_t pos = 0;
        while (pos < sizeof(data)) {
            int n = match_at(&patterns[p], data, sizeof(data), pos);
            if (n > 0) {
                count += 1;
                pos += (size_t)n;
            } else {
                pos += 1;
            }
        }
        checksum = (checksum * 31 + count) % MOD;
    }
    unsigned char replaced[REGEX_LENGTH];
    size_t pos = 0;
    size_t out_len = 0;
    while (pos < sizeof(data)) {
        int n = match_at(&patterns[8], data, sizeof(data), pos);
        if (n > 0) {
            replaced[out_len++] = '-';
            pos += (size_t)n;
        } else {
            replaced[out_len++] = data[pos++];
        }
    }
    int64_t hash = 5381;
    for (size_t i = 0; i < out_len; i += 1) {
        hash = (hash * 33 + replaced[i]) % MOD;
    }
    return checksum * MOD + hash;
}

/* reverse-complement */
static int64_t reverse_complement(void) {
    unsigned char data[DNA_LENGTH];
    gen_dna(data, sizeof(data), 42);
    int64_t hash = 5381;
    for (size_t i = 0; i < sizeof(data); i += 1) {
        unsigned char byte = data[sizeof(data) - 1 - i];
        unsigned char comp = byte == 97 ? 116 : byte == 99 ? 103 : byte == 103 ? 99 : 97;
        hash = (hash * 33 + comp) % MOD;
    }
    return hash;
}

/* spectral-norm */
static double eval_a(int i, int j) {
    double fi = (double)i;
    double fj = (double)j;
    return 1.0 / (((fi + fj) * (fi + fj + 1.0) / 2.0) + fi + 1.0);
}

static int64_t spectral_norm(void) {
    double u[SPECTRAL_N];
    double v[SPECTRAL_N];
    for (int i = 0; i < SPECTRAL_N; i += 1) {
        u[i] = 1.0;
        v[i] = 0.0;
    }
    for (int iteration = 0; iteration < 10; iteration += 1) {
        for (int i = 0; i < SPECTRAL_N; i += 1) {
            double total = 0.0;
            for (int j = 0; j < SPECTRAL_N; j += 1) {
                total += eval_a(i, j) * u[j];
            }
            v[i] = total;
        }
        for (int i = 0; i < SPECTRAL_N; i += 1) {
            double total = 0.0;
            for (int j = 0; j < SPECTRAL_N; j += 1) {
                total += eval_a(j, i) * v[j];
            }
            u[i] = total;
        }
    }
    double vbv = 0.0;
    double vv = 0.0;
    for (int i = 0; i < SPECTRAL_N; i += 1) {
        vbv += u[i] * v[i];
        vv += v[i] * v[i];
    }
    return (int64_t)(sqrt(vbv / vv) * 1000000000.0);
}

/* systems workloads */
static int64_t integer_work(void) {
    int64_t total = 0;
    for (int64_t i = 0; i < N_INT; i += 1) {
        total += (i * 3 + 1) % 1000003;
    }
    return total;
}

static int64_t float_work(void) {
    double x = 0.0;
    for (double i = 0.0; i < N_FLOAT; i += 1.0) {
        x = x + (i / 1000000.0 + 1.0) * 0.999;
    }
    return (int64_t)(x * 1000.0);
}

static int64_t memory_work(void) {
    int64_t *xs = calloc(N_MEM, sizeof(int64_t));
    if (!xs) return -1;
    int64_t value = 3;
    for (size_t i = 0; i < N_MEM; i += 1) {
        xs[i] = value;
        value += 17;
        if (value >= 1000003) value -= 1000003;
    }
    int64_t total = 0;
    for (size_t i = 0; i < N_MEM; i += 1) total += xs[i];
    free(xs);
    return total;
}

static void sift_down(int64_t *xs, size_t start, size_t end) {
    size_t root = start;
    while (root * 2 + 1 <= end) {
        size_t child = root * 2 + 1;
        if (child + 1 <= end && xs[child] < xs[child + 1]) child += 1;
        if (xs[root] < xs[child]) {
            int64_t tmp = xs[root];
            xs[root] = xs[child];
            xs[child] = tmp;
            root = child;
        } else return;
    }
}

static int64_t sort_work(void) {
    int64_t *xs = malloc((size_t)N_SORT * sizeof(int64_t));
    if (!xs) return -1;
    int64_t x = 1;
    for (size_t i = 0; i < N_SORT; i += 1) {
        x = (x * 1103515245 + 12345) % 2147483647;
        xs[i] = x;
    }
    size_t start = N_SORT / 2;
    while (start > 0) {
        start -= 1;
        sift_down(xs, start, N_SORT - 1);
    }
    size_t end = N_SORT - 1;
    while (end > 0) {
        int64_t tmp = xs[0];
        xs[0] = xs[end];
        xs[end] = tmp;
        end -= 1;
        if (end > 0) sift_down(xs, 0, end);
    }
    int64_t total = 0;
    for (size_t i = 0; i < N_SORT; i += 1) total = (total * 31 + xs[i]) % MOD;
    free(xs);
    return total;
}

static int64_t text_work(void) {
    size_t length = strlen(PATTERN);
    int64_t hash = 5381;
    for (size_t round = 0; round < N_TEXT; round += 1) {
        for (size_t i = 0; i < length; i += 1) {
            hash = (hash * 33 + (unsigned char)PATTERN[i]) % MOD;
        }
    }
    return hash;
}

static int64_t map_work(void) {
    IntMap map = {0};
    map.capacity = 262144;
    map.keys = calloc(map.capacity, sizeof(int64_t));
    map.values = calloc(map.capacity, sizeof(int64_t));
    map.used = calloc(map.capacity, sizeof(unsigned char));
    if (!map.keys || !map.values || !map.used) return -1;
    for (int64_t i = 0; i < 10000; i += 1) {
        int64_t key = (i * 7919) % 100003;
        size_t slot = map_slot(&map, key);
        if (!map.used[slot]) {
            map.used[slot] = 1;
            map.keys[slot] = key;
            map.values[slot] = 0;
        }
        map.values[slot] += i;
    }
    int64_t total = 0;
    for (int64_t i = 0; i < 10000; i += 1) {
        int64_t key = (i * 7919) % 100003;
        total += map_get(&map, key);
    }
    free(map.keys); free(map.values); free(map.used);
    return total;
}

static int32_t chunk_sum(int32_t start, int32_t count) {
    int32_t total = 0;
    for (int32_t i = 0; i < count; i += 1) total += (start + i) % 97;
    return total;
}

typedef struct { int32_t start; int32_t count; int64_t result; } Work;

static void *thread_main(void *arg) {
    Work *work = (Work *)arg;
    work->result = chunk_sum(work->start, work->count);
    return NULL;
}

static int64_t parallel_work(void) {
    Work work[4];
    pthread_t threads[4];
    int32_t quarter = N_PAR / 4;
    for (int i = 0; i < 4; i += 1) {
        work[i].start = quarter * i;
        work[i].count = quarter;
        if (pthread_create(&threads[i], NULL, thread_main, &work[i]) != 0) return -1;
    }
    for (int i = 0; i < 4; i += 1) pthread_join(threads[i], NULL);
    return work[0].result + work[1].result + work[2].result + work[3].result;
}

static int64_t io_read(void) {
    FILE *file = fopen(IO_PATH, "rb");
    if (!file) return -1;
    if (fseek(file, 0, SEEK_END) != 0) { fclose(file); return -1; }
    long length = ftell(file);
    if (length < 0 || fseek(file, 0, SEEK_SET) != 0) { fclose(file); return -1; }
    unsigned char *data = malloc((size_t)length);
    if (!data) { fclose(file); return -1; }
    size_t got = fread(data, 1, (size_t)length, file);
    fclose(file);
    if (got != (size_t)length) { free(data); return -1; }
    int64_t total = 0;
    for (size_t i = 0; i < got; i += 1) total = (total * 31 + data[i]) % MOD;
    free(data);
    return total;
}

static int64_t dispatch(const char *which) {
    if (!strcmp(which, "binary_trees")) return binary_trees();
    if (!strcmp(which, "fannkuch_redux")) return fannkuch(8);
    if (!strcmp(which, "fasta")) return fasta();
    if (!strcmp(which, "k_nucleotide")) return k_nucleotide();
    if (!strcmp(which, "mandelbrot")) return mandelbrot();
    if (!strcmp(which, "nbody")) return nbody();
    if (!strcmp(which, "pidigits")) return pidigits();
    if (!strcmp(which, "regex_redux")) return regex_redux();
    if (!strcmp(which, "reverse_complement")) return reverse_complement();
    if (!strcmp(which, "spectral_norm")) return spectral_norm();
    if (!strcmp(which, "integer")) return integer_work();
    if (!strcmp(which, "float")) return float_work();
    if (!strcmp(which, "memory")) return memory_work();
    if (!strcmp(which, "sort")) return sort_work();
    if (!strcmp(which, "text")) return text_work();
    if (!strcmp(which, "map")) return map_work();
    if (!strcmp(which, "concurrency")) return parallel_work();
    if (!strcmp(which, "io")) return io_read();
    return 0;
}

int main(int argc, char **argv) {
    const char *which = argc > 1 ? argv[1] : "startup";
    int64_t start = now_ns();
    int64_t result = dispatch(which);
    int64_t elapsed = now_ns() - start;
    printf("RESULT %lld %lld\n", (long long)result, (long long)elapsed);
    return 0;
}
