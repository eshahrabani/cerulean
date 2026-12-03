/* Standardized Cerulean cross-language benchmark kernels.
 *
 * This file intentionally uses one executable with a domain argument so that
 * every language is measured through the same process-level harness. Keep the
 * constants and algorithms aligned with the C++, Rust, and Cerulean kernels.
 */
#define _POSIX_C_SOURCE 200809L

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <pthread.h>

#define N_INT 2000000LL
#define N_FLOAT 1000000.0
#define N_MEM 100000
#define N_SORT 20000
#define N_TEXT 1024
#define N_PAR 400000
#define IO_PATH "build/bench/io.txt"
#define PATTERN "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"

static int64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000000LL + (int64_t)ts.tv_nsec;
}

static int64_t integer_work(void) {
    int64_t total = 0;
    for (int64_t i = 0; i < N_INT; i += 1) {
        total = total + (i * 3 + 1) % 1000003;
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
    int64_t *xs = calloc((size_t)N_MEM, sizeof(int64_t));
    if (!xs) {
        return -1;
    }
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
    free(xs);
    return total;
}

static void sift_down(int64_t *xs, size_t start, size_t end) {
    size_t root = start;
    while (root * 2 + 1 <= end) {
        size_t child = root * 2 + 1;
        if (child + 1 <= end && xs[child] < xs[child + 1]) {
            child += 1;
        }
        if (xs[root] < xs[child]) {
            int64_t tmp = xs[root];
            xs[root] = xs[child];
            xs[child] = tmp;
            root = child;
        } else {
            return;
        }
    }
}

static void heap_sort(int64_t *xs, size_t count) {
    if (count < 2) {
        return;
    }
    size_t start = count / 2;
    while (start > 0) {
        start -= 1;
        sift_down(xs, start, count - 1);
    }
    size_t end = count - 1;
    while (end > 0) {
        int64_t tmp = xs[0];
        xs[0] = xs[end];
        xs[end] = tmp;
        end -= 1;
        if (end > 0) {
            sift_down(xs, 0, end);
        }
    }
}

static int64_t sort_work(void) {
    int64_t *xs = malloc((size_t)N_SORT * sizeof(int64_t));
    if (!xs) {
        return -1;
    }
    int64_t x = 1;
    for (size_t i = 0; i < N_SORT; i += 1) {
        x = (x * 1103515245 + 12345) % 2147483647;
        xs[i] = x;
    }
    heap_sort(xs, N_SORT);
    int64_t total = 0;
    for (size_t i = 0; i < N_SORT; i += 1) {
        total = (total * 31 + xs[i]) % 1000000007;
    }
    free(xs);
    return total;
}

static int64_t text_work(void) {
    size_t length = strlen(PATTERN);
    int64_t hash = 5381;
    for (size_t round = 0; round < N_TEXT; round += 1) {
        for (size_t i = 0; i < length; i += 1) {
            hash = (hash * 33 + (int64_t)(unsigned char)PATTERN[i]) % 1000000007;
        }
    }
    return hash;
}

typedef struct {
    int64_t *keys;
    int64_t *values;
    unsigned char *used;
    size_t cap;
} Map;

static size_t map_slot(const Map *map, int64_t key) {
    uint64_t h = (uint64_t)key;
    h ^= h >> 33;
    h *= 0xff51afd7ed558ccdULL;
    h ^= h >> 33;
    size_t slot = (size_t)h & (map->cap - 1);
    while (map->used[slot] && map->keys[slot] != key) {
        slot = (slot + 1) & (map->cap - 1);
    }
    return slot;
}

static int64_t map_work(void) {
    Map map;
    map.cap = 262144;
    map.keys = calloc(map.cap, sizeof(int64_t));
    map.values = calloc(map.cap, sizeof(int64_t));
    map.used = calloc(map.cap, sizeof(unsigned char));
    if (!map.keys || !map.values || !map.used) {
        free(map.keys);
        free(map.values);
        free(map.used);
        return -1;
    }
    for (int64_t i = 0; i < 10000; i += 1) {
        int64_t key = (i * 7919) % 100003;
        size_t slot = map_slot(&map, key);
        int64_t previous = map.used[slot] ? map.values[slot] : 0;
        map.keys[slot] = key;
        map.values[slot] = previous + i;
        map.used[slot] = 1;
    }
    int64_t total = 0;
    for (int64_t i = 0; i < 10000; i += 1) {
        int64_t key = (i * 7919) % 100003;
        size_t slot = map_slot(&map, key);
        if (map.used[slot]) {
            total += map.values[slot];
        }
    }
    free(map.keys);
    free(map.values);
    free(map.used);
    return total;
}

static int32_t chunk_sum(int32_t start, int32_t count) {
    int32_t total = 0;
    for (int32_t i = 0; i < count; i += 1) {
        total += (start + i) % 97;
    }
    return total;
}

typedef struct {
    int32_t start;
    int32_t count;
    int64_t result;
} Work;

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
        work[i].result = 0;
        if (pthread_create(&threads[i], NULL, thread_main, &work[i]) != 0) {
            return -1;
        }
    }
    for (int i = 0; i < 4; i += 1) {
        pthread_join(threads[i], NULL);
    }
    return work[0].result + work[1].result + work[2].result + work[3].result;
}

static int64_t io_read(void) {
    FILE *file = fopen(IO_PATH, "rb");
    if (!file) {
        return -1;
    }
    if (fseek(file, 0, SEEK_END) != 0) {
        fclose(file);
        return -1;
    }
    long length = ftell(file);
    if (length < 0 || fseek(file, 0, SEEK_SET) != 0) {
        fclose(file);
        return -1;
    }
    unsigned char *data = malloc((size_t)length);
    if (!data) {
        fclose(file);
        return -1;
    }
    size_t got = fread(data, 1, (size_t)length, file);
    fclose(file);
    if (got != (size_t)length) {
        free(data);
        return -1;
    }
    int64_t total = 0;
    for (size_t i = 0; i < got; i += 1) {
        total = (total * 31 + (int64_t)data[i]) % 1000000007;
    }
    free(data);
    return total;
}

static int64_t dispatch(const char *which) {
    if (strcmp(which, "integer") == 0) return integer_work();
    if (strcmp(which, "float") == 0) return float_work();
    if (strcmp(which, "memory") == 0) return memory_work();
    if (strcmp(which, "sort") == 0) return sort_work();
    if (strcmp(which, "text") == 0) return text_work();
    if (strcmp(which, "map") == 0) return map_work();
    if (strcmp(which, "concurrency") == 0) return parallel_work();
    if (strcmp(which, "io") == 0) return io_read();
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
