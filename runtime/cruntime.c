#define _GNU_SOURCE
#include "cruntime.h"

static CrValue cr_float_trunc_method(double x, const char *name);
static CrValue io_error_value(const char *message);
static int map_get(CrMap *m, CrValue key, CrValue *out);
static CrValue seq_item(CrSeq *seq, size_t index);
static void i64map_alloc(CrMap *m, size_t cap);
static void cr_pool_init(void);

#include <ctype.h>
#include <math.h>
#include <unistd.h>
#include <time.h>
#include <errno.h>
#include <sys/wait.h>
#include <pthread.h>
#include <stdint.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/time.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <fcntl.h>
#include <sys/types.h>
#include <netdb.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef CR_FREESTANDING
#include <setjmp.h>
static _Thread_local jmp_buf cr_task_jmp;
static _Thread_local int cr_task_active = 0;
static _Thread_local char cr_task_error[256];
#endif


typedef void *(*CrHandleClosureFn)(void **args, size_t argc, void *env);

/* ---------------------------------------------------------------- basics */

static void *cr_alloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) cr_fail("R0005", "out of memory");
    return p;
}

#define CR_I64_BUFFER_POOL 16
typedef struct {
    long long *items;
    size_t cap;
} CrI64Buffer;
static _Thread_local CrI64Buffer cr_i64_buffer_pool[CR_I64_BUFFER_POOL];
static _Thread_local size_t cr_i64_buffer_count = 0;

static long long *cr_i64_buffer_acquire(size_t want, size_t *cap_out) {
    for (size_t i = 0; i < cr_i64_buffer_count; i++) {
        if (cr_i64_buffer_pool[i].cap >= want) {
            long long *items = cr_i64_buffer_pool[i].items;
            size_t cap = cr_i64_buffer_pool[i].cap;
            cr_i64_buffer_count--;
            cr_i64_buffer_pool[i] = cr_i64_buffer_pool[cr_i64_buffer_count];
            *cap_out = cap;
            return items;
        }
    }
    *cap_out = want;
    return (long long *)cr_alloc(sizeof(long long) * (want ? want : 1));
}

static void cr_i64_buffer_release(long long *items, size_t cap) {
    if (!items) return;
    if (cr_i64_buffer_count < CR_I64_BUFFER_POOL) {
        cr_i64_buffer_pool[cr_i64_buffer_count].items = items;
        cr_i64_buffer_pool[cr_i64_buffer_count].cap = cap;
        cr_i64_buffer_count++;
    } else {
        free(items);
    }
}

static _Thread_local struct {
    unsigned char *base;
    size_t used;
    size_t cap;
} cr_obj_arena;

static void *cr_obj_alloc(size_t n) {
    const size_t block = 4u << 20;
    n = (n + 7) & ~(size_t)7;
    if (n > block) {
        void *large = malloc(n);
        if (!large) cr_fail("R0005", "out of memory");
        return large;
    }
    if (cr_obj_arena.base == NULL || cr_obj_arena.cap - cr_obj_arena.used < n) {
        unsigned char *base = (unsigned char *)malloc(block);
        if (!base) cr_fail("R0005", "out of memory");
        cr_obj_arena.base = base;
        cr_obj_arena.used = 0;
        cr_obj_arena.cap = block;
    }
    void *p = cr_obj_arena.base + cr_obj_arena.used;
    cr_obj_arena.used += n;
    return p;
}

#ifdef CERU_TESTING
jmp_buf cr_test_jmp;
int cr_test_active = 0;
char cr_test_error[512];
#endif

void cr_fail(const char *code, const char *fmt, ...) {
    va_list ap;
#ifndef CR_FREESTANDING
    if (cr_task_active) {
        int n = snprintf(cr_task_error, sizeof(cr_task_error), "runtime error [%s]: ", code);
        va_start(ap, fmt);
        vsnprintf(cr_task_error + (n < 0 ? 0 : (size_t)n), sizeof(cr_task_error) - (n < 0 ? 0 : (size_t)n), fmt, ap);
        va_end(ap);
        cr_task_active = 0;
        longjmp(cr_task_jmp, 1);
    }
#endif
#ifdef CERU_TESTING
    if (cr_test_active) {
        int n = snprintf(cr_test_error, sizeof(cr_test_error), "runtime error [%s]: ", code);
        va_start(ap, fmt);
        vsnprintf(cr_test_error + (n < 0 ? 0 : (size_t)n), sizeof(cr_test_error) - (n < 0 ? 0 : (size_t)n), fmt, ap);
        va_end(ap);
        cr_test_active = 0;
        longjmp(cr_test_jmp, 1);
    }
#endif
    fflush(stdout);
    fprintf(stderr, "runtime error [%s]: ", code);
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fputc('\n', stderr);
    exit(1);
}

typedef struct {
    char *data;
    size_t len;
    size_t cap;
} CrBuf;

static void buf_init(CrBuf *b) {
    b->cap = 32;
    b->len = 0;
    b->data = (char *)cr_alloc(b->cap);
    b->data[0] = '\0';
}

static void buf_reserve(CrBuf *b, size_t extra) {
    size_t need = b->len + extra + 1;
    if (need <= b->cap) return;
    while (b->cap < need) b->cap *= 2;
    b->data = (char *)realloc(b->data, b->cap);
    if (!b->data) cr_fail("R0005", "out of memory");
}

static void buf_putn(CrBuf *b, const char *s, size_t n) {
    buf_reserve(b, n);
    memcpy(b->data + b->len, s, n);
    b->len += n;
    b->data[b->len] = '\0';
}

static void buf_puts(CrBuf *b, const char *s) { buf_putn(b, s, strlen(s)); }

static void buf_putc(CrBuf *b, char c) { buf_putn(b, &c, 1); }

static void buf_printf(CrBuf *b, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    va_list cp;
    va_copy(cp, ap);
    int n = vsnprintf(NULL, 0, fmt, cp);
    va_end(cp);
    if (n < 0) {
        va_end(ap);
        return;
    }
    buf_reserve(b, (size_t)n);
    vsnprintf(b->data + b->len, b->cap - b->len, fmt, ap);
    b->len += (size_t)n;
    va_end(ap);
}

#define CR_INTERN_MAX_LEN 8
#define CR_INTERN_BUCKETS 2048

typedef struct CrInternEntry {
    CrStr *str;
    struct CrInternEntry *next;
} CrInternEntry;

static _Thread_local CrInternEntry *cr_intern_table[CR_INTERN_BUCKETS];

#define CR_TEXT_CACHE_SIZE 1024
typedef struct {
    CrStr *key;
    uint64_t hash;
    CrValue *value;
} CrTextCacheEntry;
static _Thread_local CrTextCacheEntry cr_text_handle_cache[CR_TEXT_CACHE_SIZE];

typedef struct {
    uint64_t key;
    size_t len;
    CrStr *str;
    CrValue *handle;
} CrShortTextEntry;
#define CR_SHORT_TEXT_CACHE_SIZE 4096
static _Thread_local CrShortTextEntry cr_short_text_cache[CR_SHORT_TEXT_CACHE_SIZE];

static uint64_t short_text_key(const unsigned char *data, size_t len) {
    uint64_t key = 0;
    for (size_t i = 0; i < len; i++) key |= (uint64_t)data[i] << (8 * i);
    return key;
}

static size_t short_text_slot(uint64_t key) {
    return (size_t)((key * UINT64_C(0x9e3779b97f4a7c15)) >> 52);
}

static size_t text_cache_slot(CrStr *str) {
    uintptr_t bits = (uintptr_t)str;
    return (size_t)((bits >> 4) ^ (bits >> 13)) & (CR_TEXT_CACHE_SIZE - 1);
}

static uint64_t cr_intern_hash(const char *data, size_t len) {
    uint64_t h = UINT64_C(1469598103934665603);
    for (size_t i = 0; i < len; i++) {
        h ^= (unsigned char)data[i];
        h *= UINT64_C(1099511628211);
    }
    return h;
}

static CrStr *cr_intern_lookup(const char *data, size_t len) {
    if (len > CR_INTERN_MAX_LEN) return NULL;
    size_t bucket = (size_t)cr_intern_hash(data, len) & (CR_INTERN_BUCKETS - 1);
    for (CrInternEntry *e = cr_intern_table[bucket]; e; e = e->next) {
        if (e->str->len == len && memcmp(e->str->data, data, len) == 0) return e->str;
    }
    return NULL;
}

static CrStr *cr_intern_insert(CrStr *s);

void cr_intern_register(CrStr *s) {
    if (s && s->len <= CR_INTERN_MAX_LEN) (void)cr_intern_insert(s);
}

static CrStr *cr_intern_insert(CrStr *s) {
    if (s->len > CR_INTERN_MAX_LEN) return s;
    size_t bucket = (size_t)cr_intern_hash(s->data, s->len) & (CR_INTERN_BUCKETS - 1);
    CrInternEntry *e = (CrInternEntry *)cr_obj_alloc(sizeof(CrInternEntry));
    e->str = s;
    e->next = cr_intern_table[bucket];
    cr_intern_table[bucket] = e;
    return s;
}

static CrStr *cr_str_alloc(const char *data, size_t len) {
    CrStr *existing = cr_intern_lookup(data, len);
    if (existing) return existing;
    CrStr *s = (CrStr *)cr_obj_alloc(sizeof(CrStr));
    s->len = len;
    s->data = (char *)cr_obj_alloc(len + 1);
    if (len) memcpy(s->data, data, len);
    s->data[len] = '\0';
    s->bytes_cache = NULL;
    s->hash_cache = 0;
    return cr_intern_insert(s);
}

CrValue cr_unit(void) {
    CrValue v;
    memset(&v, 0, sizeof(v));
    v.tag = CR_UNIT;
    return v;
}

CrValue cr_bool(int value) {
    CrValue v = cr_unit();
    v.tag = CR_BOOL;
    v.u.b = value != 0;
    return v;
}

CrValue cr_int(long long value) {
    CrValue v = cr_unit();
    v.tag = CR_INT;
    v.u.i = value;
    return v;
}

CrValue cr_float(double value) {
    CrValue v = cr_unit();
    v.tag = CR_FLOAT;
    v.u.f = value;
    return v;
}

CrValue cr_char(unsigned int codepoint) {
    CrValue v = cr_unit();
    v.tag = CR_CHAR;
    v.u.c = codepoint;
    return v;
}

CrValue cr_text(const char *text) {
    return cr_text_len(text ? text : "", text ? strlen(text) : 0);
}

CrValue cr_text_len(const char *text, size_t len) {
    CrValue v = cr_unit();
    v.tag = CR_TEXT;
    v.u.str = cr_str_alloc(text ? text : "", len);
    return v;
}

CrValue cr_text_str(CrStr *text) {
    CrValue v = cr_unit();
    v.tag = CR_TEXT;
    v.u.str = text;
    return v;
}

static int valid_utf8(const unsigned char *data, size_t len);

static int cr_text_range_utf8(const unsigned char *data, size_t len, CrValue *out) {
    if (len <= CR_INTERN_MAX_LEN) {
        int ascii = 1;
        for (size_t i = 0; i < len; i++) {
            if (data[i] & 0x80) { ascii = 0; break; }
        }
        if (ascii) {
            uint64_t key = short_text_key(data, len);
            CrShortTextEntry *cached = &cr_short_text_cache[short_text_slot(key)];
            if (cached->str && cached->len == len && cached->key == key) {
                *out = cr_text_str(cached->str);
                return 1;
            }
            CrStr *hit = cr_intern_lookup((const char *)data, len);
            if (hit) {
                cached->str = hit;
                cached->len = len;
                cached->key = key;
                cached->handle = NULL;
                *out = cr_text_str(hit);
                return 1;
            }
        }
    }
    if (!valid_utf8(data, len)) return 0;
    *out = cr_text_len((const char *)data, len);
    return 1;
}

int cr_text_from_utf8(CrValue v, CrValue *out) {
    if (v.tag != CR_BYTES) return 0;
    return cr_text_range_utf8(v.u.bytes->data, v.u.bytes->len, out);
}

int cr_text_from_utf8_range(CrValue v, long long start, long long count, CrValue *out) {
    if (v.tag != CR_BYTES) return 0;
    CrBytes *bytes = v.u.bytes;
    if (start < 0 || count < 0) return 0;
    size_t begin = (size_t)start;
    size_t length = (size_t)count;
    if (begin > bytes->len || length > bytes->len - begin) return 0;
    return cr_text_range_utf8(bytes->data + begin, length, out);
}

CrValue cr_text_owned(char *data, size_t len) {
    CrStr *s = (CrStr *)cr_obj_alloc(sizeof(CrStr));
    s->len = len;
    s->data = data;
    s->bytes_cache = NULL;
    s->hash_cache = 0;
    return cr_text_str(s);
}

CrValue cr_bytes(const unsigned char *data, size_t len) {
    CrValue v = cr_unit();
    v.tag = CR_BYTES;
    v.u.bytes = (CrBytes *)cr_alloc(sizeof(CrBytes));
    v.u.bytes->len = len;
    v.u.bytes->cap = len;
    v.u.bytes->growable = 1;
    v.u.bytes->data = (unsigned char *)cr_alloc(len ? len : 1);
    if (len) memcpy(v.u.bytes->data, data, len);
    return v;
}

CrValue cr_bytes_new(void) {
    CrValue v = cr_unit();
    v.tag = CR_BYTES;
    v.u.bytes = (CrBytes *)cr_obj_alloc(sizeof(CrBytes));
    v.u.bytes->len = 0;
    v.u.bytes->cap = sizeof(v.u.bytes->small);
    v.u.bytes->growable = 1;
    v.u.bytes->data = v.u.bytes->small;
    return v;
}

CrValue cr_bytes_view(const unsigned char *data, size_t len) {
    CrValue v = cr_unit();
    v.tag = CR_BYTES;
    v.u.bytes = (CrBytes *)cr_alloc(sizeof(CrBytes));
    v.u.bytes->len = len;
    v.u.bytes->cap = len;
    v.u.bytes->growable = 0;
    v.u.bytes->data = (unsigned char *)(uintptr_t)data;
    return v;
}

CrValue *cr_text_handle_cached(CrStr *str) {
    size_t slot = text_cache_slot(str);
    CrTextCacheEntry *entry = &cr_text_handle_cache[slot];
    if (entry->key == str) return entry->value;
    CrValue *handle = (CrValue *)cr_obj_alloc(sizeof(CrValue));
    *handle = cr_text_str(str);
    entry->value = handle;
    entry->key = str;
    return handle;
}

CrValue *cr_text_handle_from_utf8_range(CrValue value, long long start, long long count) {
    if (value.tag == CR_BYTES && start >= 0 && count >= 0) {
        CrBytes *bytes = value.u.bytes;
        size_t begin = (size_t)start;
        size_t len = (size_t)count;
        if (begin <= bytes->len && len <= bytes->len - begin && len <= CR_INTERN_MAX_LEN) {
            const unsigned char *data = bytes->data + begin;
            int ascii = 1;
            for (size_t i = 0; i < len; i++) {
                if (data[i] & 0x80) { ascii = 0; break; }
            }
            if (ascii) {
                uint64_t key = short_text_key(data, len);
                CrShortTextEntry *cached = &cr_short_text_cache[short_text_slot(key)];
                if (cached->str && cached->len == len && cached->key == key) {
                    if (!cached->handle) cached->handle = cr_text_handle_cached(cached->str);
                    return cached->handle;
                }
            }
        }
    }
    CrValue out;
    if (!cr_text_from_utf8_range(value, start, count, &out)) return NULL;
    return cr_text_handle_cached(out.u.str);
}

CrValue *cr_text_bytes_cached(CrValue value) {
    if (value.tag != CR_TEXT) return NULL;
    CrStr *str = value.u.str;
    if (str->bytes_cache == NULL) {
        CrValue *view = (CrValue *)cr_obj_alloc(sizeof(CrValue));
        *view = cr_bytes_view((const unsigned char *)str->data, str->len);
        str->bytes_cache = view;
    }
    return str->bytes_cache;
}

CrValue cr_seq_new(void) {
    CrValue v = cr_unit();
    v.tag = CR_SEQ;
    v.u.seq = (CrSeq *)cr_obj_alloc(sizeof(CrSeq));
    v.u.seq->len = 0;
    v.u.seq->cap = 0;
    v.u.seq->items = NULL;
    v.u.seq->i64_items = NULL;
    v.u.seq->mode = 0;
    v.u.seq->native_fields = 0;
    v.u.seq->native_kinds = NULL;
    v.u.seq->native_type = NULL;
    v.u.seq->native_names = NULL;
    return v;
}

CrValue cr_i64seq_new(void) {
    CrValue v = cr_seq_new();
    v.u.seq->mode = 1;
    return v;
}

CrValue cr_i64seq_with_capacity(size_t count) {
    CrValue v = cr_i64seq_new();
    if (count) {
        size_t cap = 0;
        v.u.seq->i64_items = cr_i64_buffer_acquire(count, &cap);
        v.u.seq->cap = cap;
    }
    return v;
}

CrValue cr_i64seq_filled(size_t count, long long value) {
    CrValue v = cr_i64seq_with_capacity(count);
    if (value == 0) {
        memset(v.u.seq->i64_items, 0, sizeof(long long) * count);
    } else {
        for (size_t i = 0; i < count; i++) v.u.seq->i64_items[i] = value;
    }
    v.u.seq->len = count;
    return v;
}

void cr_i64seq_grow(CrSeq *seq) {
    size_t cap = seq->cap ? seq->cap * 2 : 8;
    if (seq->mode == 1) {
        if (seq->i64_items == NULL) {
            size_t got = 0;
            long long *items = cr_i64_buffer_acquire(cap, &got);
            seq->i64_items = items;
            seq->cap = got;
            return;
        }
        long long *items = (long long *)realloc(seq->i64_items, sizeof(long long) * cap);
        if (!items) cr_fail("R0005", "out of memory");
        seq->i64_items = items;
    } else {
        CrValue *items = (CrValue *)realloc(seq->items, sizeof(CrValue) * cap);
        if (!items) cr_fail("R0005", "out of memory");
        seq->items = items;
    }
    seq->cap = cap;
}

CrValue cr_native_seq_new(size_t fields, const unsigned char *kinds, const char *type, const char **names) {
    CrValue v = cr_seq_new();
    v.u.seq->mode = 3;
    v.u.seq->native_fields = fields;
    v.u.seq->native_kinds = kinds;
    v.u.seq->native_type = type;
    v.u.seq->native_names = names;
    return v;
}

CrValue cr_native_seq_with_capacity(size_t fields, const unsigned char *kinds, const char *type, const char **names, size_t count) {
    CrValue v = cr_native_seq_new(fields, kinds, type, names);
    if (count) {
        size_t cap = 0;
        v.u.seq->i64_items = cr_i64_buffer_acquire(count * (fields ? fields : 1), &cap);
        v.u.seq->cap = cap / (fields ? fields : 1);
    }
    return v;
}

void cr_native_seq_grow(CrSeq *seq) {
    size_t fields = seq->native_fields ? seq->native_fields : 1;
    size_t cap = seq->cap ? seq->cap * 2 : 8;
    long long *items = (long long *)realloc(seq->i64_items, sizeof(long long) * cap * fields);
    if (!items) cr_fail("R0005", "out of memory");
    seq->i64_items = items;
    seq->cap = cap;
}

static CrValue native_seq_item(CrSeq *seq, size_t index) {
    size_t n = seq->native_fields;
    CrValue *vals = (CrValue *)cr_alloc(sizeof(CrValue) * (n ? n : 1));
    long long *base = seq->i64_items + index * n;
    for (size_t i = 0; i < n; i++) {
        unsigned char k = seq->native_kinds ? seq->native_kinds[i] : 2;
        long long raw = base[i];
        if (k == 3) {
            double d;
            memcpy(&d, &raw, sizeof(d));
            vals[i] = cr_float(d);
        } else if (k == 1) {
            vals[i] = cr_bool(raw != 0);
        } else if (k == 4) {
            vals[i] = cr_char((unsigned int)raw);
        } else {
            vals[i] = cr_int(raw);
        }
    }
    CrValue out = cr_obj_new(seq->native_type ? seq->native_type : "Native", "", n, seq->native_names, vals);
    free(vals);
    return out;
}

static void native_seq_store(CrSeq *seq, size_t index, CrValue value) {
    size_t n = seq->native_fields;
    if (value.tag != CR_OBJ || value.u.obj->len < n) cr_fail("R0003", "native list requires a matching struct value");
    long long *base = seq->i64_items + index * n;
    for (size_t i = 0; i < n; i++) {
        unsigned char k = seq->native_kinds ? seq->native_kinds[i] : 2;
        CrValue f = value.u.obj->fields[i];
        if (k == 3) {
            double d = f.tag == CR_FLOAT ? f.u.f : (f.tag == CR_INT ? (double)f.u.i : 0.0);
            long long raw;
            memcpy(&raw, &d, sizeof(raw));
            base[i] = raw;
        } else if (k == 1) {
            base[i] = cr_truth(f) ? 1 : 0;
        } else {
            base[i] = cr_to_i64(f);
        }
    }
}

CrValue cr_seq_from(size_t len, CrValue *items) {
    CrValue v = cr_seq_new();
    if (len) {
        v.u.seq->len = len;
        v.u.seq->cap = len;
        v.u.seq->items = (CrValue *)cr_alloc(sizeof(CrValue) * len);
        memcpy(v.u.seq->items, items, sizeof(CrValue) * len);
    }
    return v;
}

CrValue cr_tuple_new(size_t len, CrValue *items) {
    CrValue v = cr_unit();
    v.tag = CR_TUPLE;
    v.u.tuple = (CrTuple *)cr_obj_alloc(sizeof(CrTuple));
    v.u.tuple->len = len;
    v.u.tuple->items = (CrValue *)cr_obj_alloc(sizeof(CrValue) * (len ? len : 1));
    if (len) memcpy(v.u.tuple->items, items, sizeof(CrValue) * len);
    return v;
}

CrValue cr_slice(CrValue value, size_t start, size_t end) {
    CrValue *items = NULL;
    size_t len = 0;
    if (value.tag == CR_SEQ) {
        items = value.u.seq->items;
        len = value.u.seq->len;
    } else if (value.tag == CR_SLICE) {
        items = value.u.slice.items;
        len = value.u.slice.len;
    } else if (value.tag == CR_TUPLE) {
        items = value.u.tuple->items;
        len = value.u.tuple->len;
    } else {
        cr_fail("R0007", "value is not sliceable");
    }
    if (start > len) start = len;
    if (end > len) end = len;
    if (end < start) end = start;
    CrValue v = cr_unit();
    v.tag = CR_SLICE;
    v.u.slice.items = items + start;
    v.u.slice.len = end - start;
    return v;
}

static CrValue cr_obj_new_impl(const char *type, const char *variant, size_t len,
                              const char **names, CrValue *fields, int copy_names) {
    CrValue v = cr_unit();
    v.tag = CR_OBJ;
    CrObj *obj = (CrObj *)cr_obj_alloc(sizeof(CrObj) + sizeof(CrValue) * len);
    v.u.obj = obj;
    obj->type = type;
    obj->variant = variant ? variant : "";
    obj->len = len;
    if (names != NULL) {
        if (copy_names) {
            obj->names = (const char **)cr_obj_alloc(sizeof(const char *) * (len ? len : 1));
            if (len) memcpy(obj->names, names, sizeof(const char *) * len);
        } else {
            obj->names = names;
        }
    } else {
        obj->names = NULL;
    }
    obj->fields = (CrValue *)(obj + 1);
    obj->dropped = 0;
    if (len) memcpy(obj->fields, fields, sizeof(CrValue) * len);
    return v;
}

CrValue cr_obj_new(const char *type, const char *variant, size_t len,
                   const char **names, CrValue *fields) {
    return cr_obj_new_impl(type, variant, len, names, fields, 1);
}

CrValue cr_obj_new_static(const char *type, const char *variant, size_t len,
                          const char **names, CrValue *fields) {
    return cr_obj_new_impl(type, variant, len, names, fields, 0);
}

CrValue cr_enum_new(const char *type, const char *variant, size_t len,
                    const char **names, CrValue *fields) {
    return cr_obj_new(type, variant, len, names, fields);
}

CrValue cr_enum_new_static(const char *type, const char *variant, size_t len,
                           const char **names, CrValue *fields) {
    return cr_obj_new_static(type, variant, len, names, fields);
}

static CrValue cr_option_new(const char *variant, CrValue *payload) {
    if (payload == NULL) return cr_obj_new("Option", variant, 0, NULL, NULL);
    return cr_obj_new("Option", variant, 1, NULL, payload);
}

CrValue cr_none(void) { return cr_option_new("None", NULL); }

CrValue cr_some(CrValue value) { return cr_option_new("Some", &value); }

static CrValue cr_result_new(const char *variant, CrValue value) {
    return cr_obj_new("Result", variant, 1, NULL, &value);
}

CrValue cr_ok(CrValue value) { return cr_result_new("Ok", value); }
CrValue cr_err(CrValue value) { return cr_result_new("Err", value); }

CrValue cr_unknown(const char *tag, CrValue payload) {
    CrValue v = cr_unit();
    v.tag = CR_UNKNOWN;
    v.u.unknown.tag = tag ? tag : "Null";
    v.u.unknown.payload = (CrValue *)cr_alloc(sizeof(CrValue));
    *v.u.unknown.payload = payload;
    return v;
}

CrValue cr_null(void) {
    CrValue v = cr_unit();
    v.tag = CR_UNKNOWN;
    v.u.unknown.tag = "Null";
    v.u.unknown.payload = NULL;
    return v;
}

CrValue cr_range(CrValue start, CrValue end, int inclusive) {
    CrValue v = cr_unit();
    v.tag = CR_RANGE;
    v.u.range = (CrRange *)cr_obj_alloc(sizeof(CrRange));
    v.u.range->start = (CrValue *)cr_obj_alloc(sizeof(CrValue));
    v.u.range->end = (CrValue *)cr_obj_alloc(sizeof(CrValue));
    *v.u.range->start = start;
    *v.u.range->end = end;
    v.u.range->inclusive = inclusive;
    return v;
}

CrValue cr_map_new(void) {
    CrValue v = cr_unit();
    v.tag = CR_MAP;
    v.u.map = (CrMap *)cr_obj_alloc(sizeof(CrMap));
    v.u.map->len = 0;
    v.u.map->cap = 0;
    v.u.map->keys = NULL;
    v.u.map->values = NULL;
    v.u.map->tvalues = NULL;
    v.u.map->states = NULL;
    v.u.map->used = 0;
    v.u.map->mode = 0;
    v.u.map->icap = 0;
    v.u.map->iused = 0;
    v.u.map->ikeys = NULL;
    v.u.map->ivalues = NULL;
    v.u.map->istates = NULL;
    v.u.map->order = NULL;
    v.u.map->order_len = 0;
    return v;
}

CrValue cr_set_new(void) {
    CrValue v = cr_unit();
    v.tag = CR_SET;
    v.u.set = (CrSet *)cr_obj_alloc(sizeof(CrSet));
    v.u.set->len = 0;
    v.u.set->cap = 0;
    v.u.set->items = NULL;
    return v;
}

void cr_set_insert_value(CrValue set, CrValue key) {
    if (set.tag != CR_SET || set.u.set == NULL) return;
    CrSet *s = set.u.set;
    for (size_t i = 0; i < s->len; i++) {
        if (cr_equal(s->items[i], key)) return;
    }
    if (s->len == s->cap) {
        s->cap = s->cap ? s->cap * 2 : 4;
        s->items = (CrValue *)realloc(s->items, sizeof(CrValue) * s->cap);
        if (!s->items) cr_fail("R0005", "out of memory");
    }
    s->items[s->len++] = key;
}

CrValue cr_closure_new_c(CrClosureFn fn, CrValue env, void *cptr) {
    CrValue v = cr_unit();
    v.tag = CR_CLOSURE;
    v.u.closure = (CrClosure *)cr_obj_alloc(sizeof(CrClosure));
    v.u.closure->fn = fn;
    v.u.closure->env = env;
    v.u.closure->cptr = cptr;
    return v;
}

CrValue cr_closure_new(CrClosureFn fn, CrValue env) {
    return cr_closure_new_c(fn, env, NULL);
}

static CrValue cr_call_handle_closure(CrValue fn, CrValue *args, size_t argc) {
    void *env = &fn.u.obj->fields[1];
    CrHandleClosureFn call = (CrHandleClosureFn)(intptr_t)fn.u.obj->fields[0].u.i;
    if (argc == 0) {
        void *result = call(NULL, 0, env);
        return result ? *(CrValue *)result : cr_unit();
    }
    CrValue **argv = (CrValue **)malloc(sizeof(CrValue *) * argc);
    if (!argv) cr_fail("R0005", "out of memory");
    for (size_t i = 0; i < argc; i++) {
        argv[i] = (CrValue *)malloc(sizeof(CrValue));
        if (!argv[i]) cr_fail("R0005", "out of memory");
        *argv[i] = args[i];
    }
    void *result = call((void **)argv, argc, env);
    for (size_t i = 0; i < argc; i++) free(argv[i]);
    free(argv);
    return result ? *(CrValue *)result : cr_unit();
}

CrValue cr_call_value(CrValue fn, CrValue *args, size_t argc) {
    if (fn.tag == CR_OBJ && strcmp(fn.u.obj->type, "__Closure") == 0)
        return cr_call_handle_closure(fn, args, argc);
    if (fn.tag != CR_CLOSURE) cr_fail("R0007", "value is not callable");
    return fn.u.closure->fn(args, argc, fn.u.closure->env);
}

/* The native capability bundle is intentionally small: real Fs plus the
 * argument/environment-free handles. Capability methods are implemented in
 * cr_call_method below. */
static CrValue cr_fs_value(const char *root) {
    const char *names[] = {"__root"};
    CrValue fields[] = {cr_text(root)};
    return cr_obj_new("Fs", "", 1, names, fields);
}

static int cr_argc = 0;
static char **cr_argv = NULL;

void cr_set_args(int argc, char **argv) {
    cr_argc = argc;
    cr_argv = argv;
    cr_pool_init();
}

static CrValue cr_args_value(void) {
    CrValue seq = cr_seq_new();
    for (int i = 0; i < cr_argc; i++) {
        CrValue item = cr_text(cr_argv[i]);
        CrSeq *s = seq.u.seq;
        if (s->len == s->cap) {
            s->cap = s->cap ? s->cap * 2 : 4;
            s->items = (CrValue *)realloc(s->items, sizeof(CrValue) * s->cap);
            if (!s->items) cr_fail("R0005", "out of memory");
        }
        s->items[s->len++] = item;
    }
    return seq;
}

static CrValue cr_rng_value_seeded(unsigned long long seed) {
    const char *names[] = {"state"};
    CrValue fields[] = {cr_int((long long)seed)};
    return cr_obj_new("Rng", "", 1, names, fields);
}

static CrValue cr_rng_value(void) {
    unsigned long long seed = (unsigned long long)time(NULL) ^ ((unsigned long long)getpid() << 32);
    return cr_rng_value_seeded(seed ? seed : 0x9e3779b97f4a7c15ULL);
}

static CrValue cr_clock_value(void) {
    return cr_obj_new("Clock", "", 0, NULL, NULL);
}

static CrValue cr_env_value(void) {
    return cr_obj_new("Env", "", 0, NULL, NULL);
}

static CrValue cr_stdin_value(void) {
    return cr_obj_new("Stdin", "", 0, NULL, NULL);
}

static CrValue cr_proc_value(void) {
    return cr_obj_new("Proc", "", 0, NULL, NULL);
}

static CrValue cr_instant_value(unsigned long long nanos) {
    const char *names[] = {"nanos"};
    CrValue fields[] = {cr_int((long long)nanos)};
    return cr_obj_new("Instant", "", 1, names, fields);
}

CrValue cr_caps(void) {
    char cwd[4096];
    if (!getcwd(cwd, sizeof(cwd))) cwd[0] = '\0';
    const char *names[] = {"fs", "net", "clock", "rng", "env", "proc", "spawn", "args", "stdin", "gpu"};
    CrValue fields[] = {
        cr_fs_value(""),
        cr_obj_new("Net", "", 0, NULL, NULL),
        cr_clock_value(),
        cr_rng_value(),
        cr_env_value(),
        cr_proc_value(),
        cr_obj_new("Spawn", "", 0, NULL, NULL),
        ({ const char *names[] = {"values"}; CrValue values[] = {cr_args_value()}; cr_obj_new("Args", "", 1, names, values); }),
        cr_stdin_value(),
        cr_obj_new("Gpu", "", 0, NULL, NULL),
    };
    return cr_obj_new("Caps", "", 10, names, fields);
}

/* ---------------------------------------------------------------- render */

static void buf_put_utf8(CrBuf *b, unsigned int cp) {
    char tmp[4];
    if (cp <= 0x7f) {
        tmp[0] = (char)cp;
        buf_putn(b, tmp, 1);
    } else if (cp <= 0x7ff) {
        tmp[0] = (char)(0xc0 | (cp >> 6));
        tmp[1] = (char)(0x80 | (cp & 0x3f));
        buf_putn(b, tmp, 2);
    } else if (cp <= 0xffff) {
        tmp[0] = (char)(0xe0 | (cp >> 12));
        tmp[1] = (char)(0x80 | ((cp >> 6) & 0x3f));
        tmp[2] = (char)(0x80 | (cp & 0x3f));
        buf_putn(b, tmp, 3);
    } else {
        tmp[0] = (char)(0xf0 | (cp >> 18));
        tmp[1] = (char)(0x80 | ((cp >> 12) & 0x3f));
        tmp[2] = (char)(0x80 | ((cp >> 6) & 0x3f));
        tmp[3] = (char)(0x80 | (cp & 0x3f));
        buf_putn(b, tmp, 4);
    }
}

static void buf_float(CrBuf *b, double x) {
    char tmp[80];
    if (x != x) {
        buf_puts(b, "nan");
        return;
    }
    if (x > 1e300 || x < -1e300) {
        buf_puts(b, x < 0 ? "-inf" : "inf");
        return;
    }
    if (x == 0.0) {
        buf_puts(b, signbit(x) ? "-0.0" : "0.0");
        return;
    }
    /* Choose the shortest decimal that round-trips, approximating Python's
     * repr for the common float values used by the reference examples. */
    for (int precision = 1; precision <= 17; precision++) {
        snprintf(tmp, sizeof(tmp), "%.*g", precision, x);
        char *end = NULL;
        double parsed = strtod(tmp, &end);
        if (end != tmp && *end == '\0' && parsed == x) break;
    }
    buf_puts(b, tmp);
    if (strchr(tmp, '.') == NULL && strchr(tmp, 'e') == NULL && strchr(tmp, 'E') == NULL) {
        buf_puts(b, ".0");
    }
}

static void cr_render_buf(CrBuf *b, CrValue v);

static void render_obj(CrBuf *b, CrObj *o) {
    if (strcmp(o->type, "__Closure") == 0) {
        buf_puts(b, "<closure>");
        return;
    }
    if (strcmp(o->type, "Option") == 0) {
        if (strcmp(o->variant, "None") == 0) {
            buf_puts(b, "None");
        } else {
            buf_puts(b, "Some(");
            if (o->len) cr_render_buf(b, o->fields[0]);
            buf_putc(b, ')');
        }
        return;
    }
    if (strcmp(o->type, "Result") == 0) {
        buf_puts(b, o->variant);
        buf_putc(b, '(');
        if (o->len) cr_render_buf(b, o->fields[0]);
        buf_putc(b, ')');
        return;
    }
    if (o->variant && o->variant[0]) {
        buf_puts(b, o->variant);
    } else {
        buf_puts(b, o->type);
    }
    if (o->names != NULL) {
        buf_puts(b, " { ");
        for (size_t i = 0; i < o->len; i++) {
            if (i) buf_puts(b, ", ");
            buf_puts(b, o->names[i]);
            buf_puts(b, ": ");
            cr_render_buf(b, o->fields[i]);
        }
        buf_puts(b, " }");
    } else if (o->len) {
        buf_putc(b, '(');
        for (size_t i = 0; i < o->len; i++) {
            if (i) buf_puts(b, ", ");
            cr_render_buf(b, o->fields[i]);
        }
        buf_putc(b, ')');
    }
}

static void cr_render_buf(CrBuf *b, CrValue v) {
    switch (v.tag) {
        case CR_UNIT:
            buf_puts(b, "()");
            break;
        case CR_BOOL:
            buf_puts(b, v.u.b ? "true" : "false");
            break;
        case CR_INT:
            buf_printf(b, "%lld", v.u.i);
            break;
        case CR_FLOAT:
            buf_float(b, v.u.f);
            break;
        case CR_CHAR:
            buf_put_utf8(b, v.u.c);
            break;
        case CR_TEXT:
            if (v.u.str) buf_putn(b, v.u.str->data, v.u.str->len);
            break;
        case CR_BYTES:
            for (size_t i = 0; i < v.u.bytes->len; i++) buf_putc(b, (char)v.u.bytes->data[i]);
            break;
        case CR_TUPLE:
            buf_putc(b, '(');
            for (size_t i = 0; i < v.u.tuple->len; i++) {
                if (i) buf_puts(b, ", ");
                cr_render_buf(b, v.u.tuple->items[i]);
            }
            if (v.u.tuple->len == 1) buf_putc(b, ',');
            buf_putc(b, ')');
            break;
        case CR_SEQ:
            buf_putc(b, '[');
            for (size_t i = 0; i < v.u.seq->len; i++) {
                if (i) buf_puts(b, ", ");
                if (v.u.seq->mode == 1) {
                    buf_printf(b, "%lld", v.u.seq->i64_items[i]);
                } else if (v.u.seq->mode == 3) {
                    CrValue boxed = native_seq_item(v.u.seq, i);
                    cr_render_buf(b, boxed);
                } else {
                    cr_render_buf(b, v.u.seq->items[i]);
                }
            }
            buf_putc(b, ']');
            break;
        case CR_SLICE:
            buf_putc(b, '[');
            for (size_t i = 0; i < v.u.slice.len; i++) {
                if (i) buf_puts(b, ", ");
                cr_render_buf(b, v.u.slice.items[i]);
            }
            buf_putc(b, ']');
            break;
        case CR_OBJ:
            render_obj(b, v.u.obj);
            break;
        case CR_UNKNOWN:
            if (!v.u.unknown.payload) {
                buf_puts(b, strcmp(v.u.unknown.tag, "Null") == 0 ? "null" : v.u.unknown.tag);
            } else {
                cr_render_buf(b, *v.u.unknown.payload);
            }
            break;
        case CR_RANGE:
            cr_render_buf(b, *v.u.range->start);
            buf_puts(b, "..");
            cr_render_buf(b, *v.u.range->end);
            break;
        case CR_CLOSURE:
            buf_puts(b, "<closure>");
            break;
        case CR_MAP: {
            CrMap *m = v.u.map;
            buf_putc(b, '{');
            int first = 1;
            if (m->mode == 1) {
                for (size_t i = 0; i < m->icap; i++) {
                    if (m->istates[i] != 1) continue;
                    if (!first) buf_puts(b, ", ");
                    first = 0;
                    buf_printf(b, "%lld: %lld", m->ikeys[i], m->ivalues[i]);
                }
            } else if (m->mode == 2) {
                for (size_t k = 0; k < m->order_len; k++) {
                    size_t i = m->order[k];
                    if (!first) buf_puts(b, ", ");
                    first = 0;
                    cr_render_buf(b, m->keys[i]);
                    buf_printf(b, ": %lld", m->tvalues[i]);
                }
            } else {
                for (size_t k = 0; k < m->order_len; k++) {
                    size_t i = m->order[k];
                    if (!first) buf_puts(b, ", ");
                    first = 0;
                    cr_render_buf(b, m->keys[i]);
                    buf_puts(b, ": ");
                    cr_render_buf(b, m->values[i]);
                }
            }
            buf_putc(b, '}');
            break;
        }
        case CR_SET:
            buf_putc(b, '{');
            for (size_t i = 0; i < v.u.set->len; i++) {
                if (i) buf_puts(b, ", ");
                cr_render_buf(b, v.u.set->items[i]);
            }
            buf_putc(b, '}');
            break;
        default:
            buf_puts(b, "<value>");
            break;
    }
}

CrStr *cr_render(CrValue value) {
    CrBuf b;
    buf_init(&b);
    cr_render_buf(&b, value);
    CrStr *s = cr_str_alloc(b.data, b.len);
    free(b.data);
    return s;
}

CrValue cr_concat(CrValue left, CrValue right) {
    CrBuf b;
    buf_init(&b);
    cr_render_buf(&b, left);
    cr_render_buf(&b, right);
    CrValue v = cr_text_len(b.data, b.len);
    free(b.data);
    return v;
}

CrValue cr_concat_parts(size_t count, CrValue *parts) {
    CrBuf b;
    buf_init(&b);
    for (size_t i = 0; i < count; i++) {
        cr_render_buf(&b, parts[i]);
    }
    CrValue v = cr_text_len(b.data, b.len);
    free(b.data);
    return v;
}

void cr_print(CrValue value, int to_stderr) {
    CrStr *s = cr_render(value);
    FILE *out = to_stderr ? stderr : stdout;
    if (s->len) fwrite(s->data, 1, s->len, out);
    fputc('\n', out);
    fflush(out);
}

CrValue cr_text_u64(CrValue value) {
    char buf[32];
    snprintf(buf, sizeof(buf), "%llu", (unsigned long long)cr_to_u64(value));
    return cr_text(buf);
}

void cr_assert(CrValue cond, CrValue message) {
    if (!cr_truth(cond)) {
        CrStr *s = cr_render(message);
        cr_fail("R0008", "%s", s->data);
    }
}

void cr_assume(CrValue cond) {
    if (!cr_truth(cond)) cr_fail("R0001", "assumption failed");
}

void cr_panic(CrValue message) {
    CrStr *s = cr_render(message);
    cr_fail("R0002", "%s", s->data);
}

/* ------------------------------------------------------------ places/seqs */

static CrValue *obj_field_ptr(CrValue *base, const char *name) {
    if (!base || base->tag != CR_OBJ) cr_fail("R0007", "field access on a non-object value");
    CrObj *o = base->u.obj;
    if (strcmp(o->type, "Result") == 0) {
        if (strcmp(name, "value") == 0 || strcmp(name, "error") == 0) {
            if (o->len == 0) cr_fail("R0007", "Result has no payload");
            return &o->fields[0];
        }
    }
    if (o->names != NULL) {
        for (size_t i = 0; i < o->len; i++) {
            if (o->names[i] == name || strcmp(o->names[i], name) == 0) return &o->fields[i];
        }
    }
    cr_fail("R0007", "object `%s` has no field `%s`", o->type, name);
    return NULL;
}

CrValue *cr_field_ptr(CrValue *base, const char *name) {
    return obj_field_ptr(base, name);
}

CrValue cr_field(CrValue base, const char *name) {
    CrValue *p = obj_field_ptr(&base, name);
    return *p;
}

CrValue cr_optional_field(CrValue base, const char *name) {
    if (base.tag == CR_OBJ && strcmp(base.u.obj->type, "Option") == 0) {
        if (strcmp(base.u.obj->variant, "None") == 0) return cr_none();
        base = base.u.obj->fields[0];
    }
    return cr_some(cr_field(base, name));
}

void cr_field_assign(CrValue *base, const char *name, CrValue value) {
    *obj_field_ptr(base, name) = value;
}

static int cr_index_value(CrValue index, size_t *out) {
    if (index.tag != CR_INT || index.u.i < 0) return 0;
    *out = (size_t)index.u.i;
    return 1;
}

static _Thread_local CrValue cr_index_box_value;

CrValue *cr_index_ptr(CrValue *base, CrValue index) {
    size_t i = 0;
    if (!base || !cr_index_value(index, &i)) cr_fail("R0004", "index is not a non-negative integer");
    CrValue *items = NULL;
    size_t len = 0;
    if (base->tag == CR_SEQ) {
        if (i >= base->u.seq->len) cr_fail("R0004", "index out of bounds");
        if (base->u.seq->mode == 3) {
            cr_index_box_value = native_seq_item(base->u.seq, i);
            return &cr_index_box_value;
        }
        if (base->u.seq->mode == 1) {
            cr_index_box_value = cr_int(base->u.seq->i64_items[i]);
            return &cr_index_box_value;
        }
        return &base->u.seq->items[i];
    } else if (base->tag == CR_SLICE) {
        items = base->u.slice.items;
        len = base->u.slice.len;
    } else if (base->tag == CR_TUPLE) {
        items = base->u.tuple->items;
        len = base->u.tuple->len;
    } else {
        cr_fail("R0004", "value is not indexable");
    }
    if (i >= len) cr_fail("R0004", "index out of bounds");
    return &items[i];
}

CrValue cr_index(CrValue base, CrValue index) {
    if (base.tag == CR_TEXT) {
        size_t i = 0;
        if (!cr_index_value(index, &i) || i >= base.u.str->len)
            cr_fail("R0004", "index out of bounds");
        return cr_char((unsigned char)base.u.str->data[i]);
    }
    if (base.tag == CR_BYTES) {
        size_t i = 0;
        if (!cr_index_value(index, &i) || i >= base.u.bytes->len)
            cr_fail("R0004", "index out of bounds");
        return cr_int((unsigned char)base.u.bytes->data[i]);
    }
    if (base.tag == CR_SEQ && base.u.seq->mode) {
        size_t i = 0;
        if (!cr_index_value(index, &i)) cr_fail("R0004", "index is not a non-negative integer");
        return seq_item(base.u.seq, i);
    }
    return *cr_index_ptr(&base, index);
}

void cr_index_assign(CrValue *base, CrValue index, CrValue value) {
    if (base && base->tag == CR_SEQ && base->u.seq->mode) {
        size_t i = 0;
        if (!cr_index_value(index, &i) || i >= base->u.seq->len)
            cr_fail("R0004", "index out of bounds");
        if (base->u.seq->mode == 1) {
            if (value.tag != CR_INT) cr_fail("R0003", "int64 list requires an integer value");
            base->u.seq->i64_items[i] = value.u.i;
        } else {
            native_seq_store(base->u.seq, i, value);
        }
        return;
    }
    *cr_index_ptr(base, index) = value;
}

size_t cr_len(CrValue value) {
    switch (value.tag) {
        case CR_SEQ: return value.u.seq->len;
        case CR_SLICE: return value.u.slice.len;
        case CR_TUPLE: return value.u.tuple->len;
        case CR_TEXT: return value.u.str->len;
        case CR_BYTES: return value.u.bytes->len;
        case CR_MAP: return value.u.map->len;
        case CR_SET: return value.u.set->len;
        default: cr_fail("R0007", "value has no length");
    }
    return 0;
}

static CrValue seq_item(CrSeq *seq, size_t index) {
    if (index >= seq->len) cr_fail("R0004", "index out of bounds");
    if (seq->mode == 1) return cr_int(seq->i64_items[index]);
    if (seq->mode == 3) return native_seq_item(seq, index);
    return seq->items[index];
}

CrValue cr_item(CrValue value, size_t index) {
    if (value.tag == CR_SEQ) {
        return seq_item(value.u.seq, index);
    }
    if (value.tag == CR_SLICE) {
        if (index >= value.u.slice.len) cr_fail("R0004", "index out of bounds");
        return value.u.slice.items[index];
    }
    if (value.tag == CR_TUPLE) {
        if (index >= value.u.tuple->len) cr_fail("R0004", "index out of bounds");
        return value.u.tuple->items[index];
    }
    if (value.tag == CR_OBJ) {
        if (index >= value.u.obj->len) cr_fail("R0004", "index out of bounds");
        return value.u.obj->fields[index];
    }
    cr_fail("R0004", "value is not a sequence");
    return cr_unit();
}

static long long cr_range_count(CrRange *r) {
    if (r->start->tag != CR_INT || r->end->tag != CR_INT)
        cr_fail("R0007", "range bounds are not integers");
    long long start = r->start->u.i;
    long long end = r->end->u.i;
    if (r->inclusive) {
        if (end < start) return 0;
        return end - start + 1;
    }
    if (end <= start) return 0;
    return end - start;
}

size_t cr_iter_len(CrValue value) {
    if (value.tag == CR_RANGE) {
        long long n = cr_range_count(value.u.range);
        return n < 0 ? 0 : (size_t)n;
    }
    if (value.tag == CR_SEQ) return value.u.seq->len;
    if (value.tag == CR_SLICE) return value.u.slice.len;
    if (value.tag == CR_TUPLE) return value.u.tuple->len;
    if (value.tag == CR_SET) return value.u.set->len;
    cr_fail("R0007", "value is not iterable");
    return 0;
}

CrValue cr_iter_get(CrValue value, size_t index) {
    if (value.tag == CR_RANGE) {
        if (value.u.range->start->tag != CR_INT) cr_fail("R0007", "range start is not an integer");
        return cr_int(value.u.range->start->u.i + (long long)index);
    }
    if (value.tag == CR_SET) {
        if (index >= value.u.set->len) cr_fail("R0004", "index out of bounds");
        return value.u.set->items[index];
    }
    return cr_item(value, index);
}

static _Thread_local CrValue cr_iter_box_value;

CrValue *cr_iter_ptr(CrValue value, size_t index) {
    if (value.tag == CR_SEQ) {
        CrSeq *seq = value.u.seq;
        if (index >= seq->len) cr_fail("R0004", "index out of bounds");
        if (seq->mode == 3) {
            cr_iter_box_value = native_seq_item(seq, index);
            return &cr_iter_box_value;
        }
        if (seq->mode == 1) {
            cr_iter_box_value = cr_int(seq->i64_items[index]);
            return &cr_iter_box_value;
        }
        return &seq->items[index];
    }
    if (value.tag == CR_SLICE) {
        if (index >= value.u.slice.len) cr_fail("R0004", "index out of bounds");
        return &value.u.slice.items[index];
    }
    cr_fail("R0007", "value does not support inout iteration");
    return NULL;
}

/* --------------------------------------------------------- truth/operators */

int cr_truth(CrValue value) {
    if (value.tag == CR_BOOL) return value.u.b;
    cr_fail("R0007", "condition is not a bool");
    return 0;
}

CrValue cr_not(CrValue value) { return cr_bool(!cr_truth(value)); }

CrValue cr_neg(CrValue value) {
    if (value.tag == CR_INT) return cr_int(-value.u.i);
    if (value.tag == CR_FLOAT) return cr_float(-value.u.f);
    cr_fail("R0003", "unary `-` is not defined for this value");
    return cr_unit();
}

static int text_cmp(CrStr *a, CrStr *b) {
    size_t n = a->len < b->len ? a->len : b->len;
    int c = n ? memcmp(a->data, b->data, n) : 0;
    if (c) return c;
    if (a->len < b->len) return -1;
    if (a->len > b->len) return 1;
    return 0;
}

int cr_equal(CrValue a, CrValue b) {
    if (a.tag != b.tag) return 0;
    if (a.tag == CR_TEXT && a.u.str == b.u.str) return 1;
    switch (a.tag) {
        case CR_UNIT: return 1;
        case CR_BOOL: return a.u.b == b.u.b;
        case CR_INT: return a.u.i == b.u.i;
        case CR_FLOAT: return a.u.f == b.u.f;
        case CR_CHAR: return a.u.c == b.u.c;
        case CR_TEXT: return text_cmp(a.u.str, b.u.str) == 0;
        case CR_BYTES:
            return a.u.bytes->len == b.u.bytes->len &&
                   (a.u.bytes->len == 0 || memcmp(a.u.bytes->data, b.u.bytes->data, a.u.bytes->len) == 0);
        case CR_TUPLE:
            if (a.u.tuple->len != b.u.tuple->len) return 0;
            for (size_t i = 0; i < a.u.tuple->len; i++)
                if (!cr_equal(a.u.tuple->items[i], b.u.tuple->items[i])) return 0;
            return 1;
        case CR_SEQ:
            if (a.u.seq->len != b.u.seq->len) return 0;
            for (size_t i = 0; i < a.u.seq->len; i++) {
                CrValue av = seq_item(a.u.seq, i);
                CrValue bv = seq_item(b.u.seq, i);
                if (!cr_equal(av, bv)) return 0;
            }
            return 1;
        case CR_SLICE:
            if (a.u.slice.len != b.u.slice.len) return 0;
            for (size_t i = 0; i < a.u.slice.len; i++)
                if (!cr_equal(a.u.slice.items[i], b.u.slice.items[i])) return 0;
            return 1;
        case CR_OBJ: {
            CrObj *x = a.u.obj;
            CrObj *y = b.u.obj;
            if (strcmp(x->type, y->type) != 0 || strcmp(x->variant, y->variant) != 0) return 0;
            if (x->len != y->len) return 0;
            for (size_t i = 0; i < x->len; i++) {
                if (x->names && y->names && strcmp(x->names[i], y->names[i]) != 0) return 0;
                if (!cr_equal(x->fields[i], y->fields[i])) return 0;
            }
            return 1;
        }
        case CR_UNKNOWN:
            if (strcmp(a.u.unknown.tag, b.u.unknown.tag) != 0) return 0;
            if (!a.u.unknown.payload || !b.u.unknown.payload) return a.u.unknown.payload == b.u.unknown.payload;
            return cr_equal(*a.u.unknown.payload, *b.u.unknown.payload);
        case CR_RANGE:
            return a.u.range->inclusive == b.u.range->inclusive &&
                   cr_equal(*a.u.range->start, *b.u.range->start) &&
                   cr_equal(*a.u.range->end, *b.u.range->end);
        case CR_CLOSURE:
            return a.u.closure == b.u.closure;
        case CR_MAP:
            if (a.u.map->len != b.u.map->len) return 0;
            if (a.u.map->mode == 1) {
                for (size_t i = 0; i < a.u.map->icap; i++) {
                    if (a.u.map->istates[i] != 1) continue;
                    CrValue other;
                    if (!cr_map_get_value(b, cr_int(a.u.map->ikeys[i]), &other)) return 0;
                    if (!cr_equal(cr_int(a.u.map->ivalues[i]), other)) return 0;
                }
                return 1;
            }
            if (a.u.map->mode == 2) {
                for (size_t i = 0; i < a.u.map->cap; i++) {
                    if (a.u.map->states[i] != 1) continue;
                    CrValue other;
                    if (!cr_map_get_value(b, a.u.map->keys[i], &other)) return 0;
                    if (!cr_equal(cr_int(a.u.map->tvalues[i]), other)) return 0;
                }
                return 1;
            }
            for (size_t i = 0; i < a.u.map->cap; i++) {
                if (a.u.map->states[i] != 1) continue;
                CrValue other;
                if (!cr_map_get_value(b, a.u.map->keys[i], &other)) return 0;
                if (!cr_equal(a.u.map->values[i], other)) return 0;
            }
            return 1;
        case CR_SET:
            if (a.u.set->len != b.u.set->len) return 0;
            for (size_t i = 0; i < a.u.set->len; i++) {
                int found = 0;
                for (size_t j = 0; j < b.u.set->len; j++)
                    if (cr_equal(a.u.set->items[i], b.u.set->items[j])) { found = 1; break; }
                if (!found) return 0;
            }
            return 1;
        default: return 0;
    }
}

int cr_compare(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) return (a.u.i > b.u.i) - (a.u.i < b.u.i);
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return (a.u.f > b.u.f) - (a.u.f < b.u.f);
    if (a.tag == CR_CHAR && b.tag == CR_CHAR) return (a.u.c > b.u.c) - (a.u.c < b.u.c);
    if (a.tag == CR_BOOL && b.tag == CR_BOOL) return (a.u.b > b.u.b) - (a.u.b < b.u.b);
    if (a.tag == CR_TEXT && b.tag == CR_TEXT) return text_cmp(a.u.str, b.u.str);
    if (a.tag == CR_OBJ && b.tag == CR_OBJ) {
        CrObj *x = a.u.obj;
        CrObj *y = b.u.obj;
        int tc = strcmp(x->type, y->type);
        if (tc) return tc;
        size_t n = x->len < y->len ? x->len : y->len;
        for (size_t i = 0; i < n; i++) {
            int c = cr_compare(x->fields[i], y->fields[i]);
            if (c) return c;
        }
        return (x->len > y->len) - (x->len < y->len);
    }
    if (a.tag == CR_SEQ && b.tag == CR_SEQ) {
        size_t n = a.u.seq->len < b.u.seq->len ? a.u.seq->len : b.u.seq->len;
        for (size_t i = 0; i < n; i++) {
            int c = cr_compare(seq_item(a.u.seq, i), seq_item(b.u.seq, i));
            if (c) return c;
        }
        return (a.u.seq->len > b.u.seq->len) - (a.u.seq->len < b.u.seq->len);
    }
    cr_fail("R0003", "values are not ordered");
    return 0;
}

static uint64_t cr_hash_value(CrValue value) {
    uint64_t h = UINT64_C(1469598103934665603);
    switch (value.tag) {
        case CR_UNIT: return h;
        case CR_BOOL: return h ^ (uint64_t)value.u.b;
        case CR_INT: return h ^ (uint64_t)value.u.i;
        case CR_FLOAT: { uint64_t bits = 0; memcpy(&bits, &value.u.f, sizeof(bits)); return h ^ bits; }
        case CR_CHAR: return h ^ (uint64_t)value.u.c;
        case CR_TEXT: return h ^ cr_intern_hash(value.u.str->data, value.u.str->len);
        case CR_BYTES:
            for (size_t i = 0; i < value.u.bytes->len; i++) {
                h ^= value.u.bytes->data[i];
                h *= UINT64_C(1099511628211);
            }
            return h;
        case CR_OBJ: {
            CrObj *obj = value.u.obj;
            for (size_t i = 0; i < obj->len; i++) {
                h ^= cr_hash_value(obj->fields[i]);
                h *= UINT64_C(1099511628211);
            }
            return h;
        }
        default:
            return h ^ (uint64_t)value.tag;
    }
}

static CrValue cr_clone_value(CrValue value) {
    if (value.tag == CR_BYTES) return cr_bytes(value.u.bytes->data, value.u.bytes->len);
    if (value.tag == CR_SEQ) {
        size_t len = value.u.seq->len;
        CrValue *items = (CrValue *)cr_alloc(sizeof(CrValue) * (len ? len : 1));
        for (size_t i = 0; i < len; i++) items[i] = cr_clone_value(seq_item(value.u.seq, i));
        return cr_seq_from(len, items);
    }
    if (value.tag == CR_TUPLE) {
        CrValue *items = (CrValue *)cr_alloc(sizeof(CrValue) * (value.u.tuple->len ? value.u.tuple->len : 1));
        for (size_t i = 0; i < value.u.tuple->len; i++) items[i] = cr_clone_value(value.u.tuple->items[i]);
        return cr_tuple_new(value.u.tuple->len, items);
    }
    if (value.tag == CR_OBJ) {
        CrObj *obj = value.u.obj;
        if (obj == NULL) return value;
        if (strcmp(obj->type, "Fs") == 0 || strcmp(obj->type, "Net") == 0 || strcmp(obj->type, "Proc") == 0 ||
            strcmp(obj->type, "Env") == 0 || strcmp(obj->type, "Clock") == 0 || strcmp(obj->type, "Rng") == 0 ||
            strcmp(obj->type, "Spawn") == 0 || strcmp(obj->type, "Gpu") == 0 || strcmp(obj->type, "Caps") == 0) {
            return value;
        }
        CrValue *fields = (CrValue *)cr_alloc(sizeof(CrValue) * (obj->len ? obj->len : 1));
        for (size_t i = 0; i < obj->len; i++) fields[i] = cr_clone_value(obj->fields[i]);
        return cr_obj_new(obj->type, obj->variant, obj->len, obj->names, fields);
    }
    return value;
}

static long long int_checked(long long value) { return value; }

CrValue cr_binary(const char *op, CrValue a, CrValue b) {
    if (strcmp(op, "==") == 0) return cr_bool(cr_equal(a, b));
    if (strcmp(op, "!=") == 0) return cr_bool(!cr_equal(a, b));
    if ((a.tag == CR_FLOAT && a.u.f != a.u.f) || (b.tag == CR_FLOAT && b.u.f != b.u.f)) {
        if (strcmp(op, "<") == 0 || strcmp(op, "<=") == 0 || strcmp(op, ">") == 0 || strcmp(op, ">=") == 0) return cr_bool(0);
    }
    if (strcmp(op, "<") == 0) return cr_bool(cr_compare(a, b) < 0);
    if (strcmp(op, "<=") == 0) return cr_bool(cr_compare(a, b) <= 0);
    if (strcmp(op, ">") == 0) return cr_bool(cr_compare(a, b) > 0);
    if (strcmp(op, ">=") == 0) return cr_bool(cr_compare(a, b) >= 0);
    if (a.tag == CR_INT && b.tag == CR_INT) {
        long long x = a.u.i, y = b.u.i;
        if (strcmp(op, "+") == 0) {
            long long r;
            if (__builtin_add_overflow(x, y, &r)) cr_fail("R0003", "integer overflow");
            return cr_int(int_checked(r));
        }
        if (strcmp(op, "-") == 0) {
            long long r;
            if (__builtin_sub_overflow(x, y, &r)) cr_fail("R0003", "integer overflow");
            return cr_int(int_checked(r));
        }
        if (strcmp(op, "*") == 0) {
            long long r;
            if (__builtin_mul_overflow(x, y, &r)) cr_fail("R0003", "integer overflow");
            return cr_int(int_checked(r));
        }
        if (strcmp(op, "/") == 0 || strcmp(op, "%") == 0) {
            if (y == 0) cr_fail("R0003", "division by zero");
            if (x == (-9223372036854775807LL - 1) && y == -1) cr_fail("R0003", "integer overflow");
            return cr_int(strcmp(op, "/") == 0 ? x / y : x % y);
        }
        if (strcmp(op, "&") == 0) return cr_int(x & y);
        if (strcmp(op, "|") == 0) return cr_int(x | y);
        if (strcmp(op, "^") == 0) return cr_int(x ^ y);
        if (strcmp(op, "<<") == 0 || strcmp(op, ">>") == 0) {
            if (y < 0 || y >= 64) cr_fail("R0003", "invalid shift count");
            return cr_int(strcmp(op, "<<") == 0 ? (long long)((unsigned long long)x << y) : (x >> y));
        }
    }
    if (a.tag == CR_TEXT && b.tag == CR_TEXT && strcmp(op, "+") == 0) {
        return cr_concat(a, b);
    }
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) {
        double x = a.u.f, y = b.u.f;
        if (strcmp(op, "+") == 0) return cr_float(x + y);
        if (strcmp(op, "-") == 0) return cr_float(x - y);
        if (strcmp(op, "*") == 0) return cr_float(x * y);
        if (strcmp(op, "/") == 0) return cr_float(x / y);
        if (strcmp(op, "%") == 0) return cr_float(fmod(x, y));
    }
    cr_fail("R0003", "operator `%s` is not defined for these values", op);
    return cr_unit();
}

/* ---------------------------------------------------------------- casts */

static int target_int_bits(const char *target, int *signed_out) {
    struct { const char *name; int bits; int is_signed; } table[] = {
        {"i8", 8, 1}, {"i16", 16, 1}, {"i32", 32, 1}, {"i64", 64, 1},
        {"isize", 64, 1}, {"u8", 8, 0}, {"u16", 16, 0}, {"u32", 32, 0},
        {"u64", 64, 0}, {"usize", 64, 0},
    };
    for (size_t i = 0; i < sizeof(table) / sizeof(table[0]); i++) {
        if (strcmp(target, table[i].name) == 0) {
            *signed_out = table[i].is_signed;
            return table[i].bits;
        }
    }
    return 0;
}

static int int_fits_target(long long value, const char *target) {
    int is_signed = 0;
    int bits = target_int_bits(target, &is_signed);
    if (!bits) return 1;
    if (bits >= 64) {
        if (is_signed) return 1;
        return value >= 0;
    }
    if (is_signed) {
        long long lo = -(1LL << (bits - 1));
        long long hi = (1LL << (bits - 1)) - 1;
        return value >= lo && value <= hi;
    }
    if (value < 0) return 0;
    unsigned long long hi = (1ULL << bits) - 1;
    return (unsigned long long)value <= hi;
}

static long long wrap_target(long long value, const char *target) {
    int is_signed = 0;
    int bits = target_int_bits(target, &is_signed);
    if (!bits || bits >= 64) return value;
    unsigned long long mask = (1ULL << bits) - 1;
    unsigned long long v = (unsigned long long)value & mask;
    if (is_signed && (v & (1ULL << (bits - 1)))) return (long long)v - (long long)(1ULL << bits);
    return (long long)v;
}

static int target_is_int(const char *target) {
    int s = 0;
    return target_int_bits(target, &s) != 0;
}

static int target_is_float(const char *target) {
    return strcmp(target, "f32") == 0 || strcmp(target, "f64") == 0;
}

static int target_matches_unknown(CrValue value, const char *target) {
    const char *tag = value.u.unknown.tag;
    if (target_is_int(target) || strcmp(target, "Int") == 0) return strcmp(tag, "Int") == 0;
    if (target_is_float(target) || strcmp(target, "Float") == 0) return strcmp(tag, "Float") == 0;
    if (strcmp(target, "bool") == 0 || strcmp(target, "Bool") == 0) return strcmp(tag, "Bool") == 0;
    if (strcmp(target, "Null") == 0) return strcmp(tag, "Null") == 0;
    if (strcmp(target, "Text") == 0) return strcmp(tag, "Text") == 0;
    if (strcmp(target, "Bytes") == 0) return strcmp(tag, "Bytes") == 0;
    if (strncmp(target, "List", 4) == 0) return strcmp(tag, "List") == 0;
    if (strncmp(target, "Map", 3) == 0) return strcmp(tag, "Map") == 0;
    if (strncmp(target, "Set", 3) == 0) return strcmp(tag, "Set") == 0;
    return 0;
}

static CrValue cast_numeric(CrValue value, const char *target, int *ok, int force) {
    *ok = 1;
    if (value.tag == CR_INT) {
        long long x = value.u.i;
        if (target_is_int(target)) {
            if (!force && !int_fits_target(x, target)) {
                *ok = 0;
                return cr_unit();
            }
            return cr_int(force ? wrap_target(x, target) : x);
        }
        if (target_is_float(target)) return cr_float((double)x);
    }
    if (value.tag == CR_FLOAT) {
        double x = value.u.f;
        if (target_is_float(target)) return cr_float(target[1] == '3' ? (double)(float)x : x);
        if (target_is_int(target)) {
            if (!force) {
                int is_signed_t = 0;
                int bits_t = target_int_bits(target, &is_signed_t);
                if (x != x || x > 1.7976931348623157e308 || x < -1.7976931348623157e308) {
                    *ok = 0;
                    return cr_unit();
                }
                if (bits_t > 0) {
                    double lo = 0.0;
                    double hi = 18446744073709551616.0;
                    if (is_signed_t) {
                        if (bits_t < 64) {
                            lo = -(double)(1ULL << (bits_t - 1));
                            hi = (double)(1ULL << (bits_t - 1));
                        } else {
                            lo = -9223372036854775808.0;
                            hi = 9223372036854775808.0;
                        }
                    } else if (bits_t < 64) {
                        hi = (double)(1ULL << bits_t);
                    }
                    if (x < lo || x >= hi) {
                        *ok = 0;
                        return cr_unit();
                    }
                    if (!is_signed_t && bits_t == 64) {
                        unsigned long long uv = (unsigned long long)x;
                        return cr_int((long long)uv);
                    }
                    long long v = (long long)x;
                    return cr_int(force ? wrap_target(v, target) : v);
                }
            }
            if (x != x || x > 1.7976931348623157e308 || x < -1.7976931348623157e308) return cr_int(0);
            long long v = (long long)x;
            if (!force && !int_fits_target(v, target)) {
                *ok = 0;
                return cr_unit();
            }
            return cr_int(force ? wrap_target(v, target) : v);
        }
    }
    *ok = 0;
    return cr_unit();
}

CrValue cr_cast(CrValue value, const char *target) {
    if (strcmp(target, "unknown") == 0) return value;
    if (value.tag == CR_UNKNOWN) {
        if (target_matches_unknown(value, target)) {
            if (!value.u.unknown.payload) {
                if (strcmp(target, "bool") == 0) return cr_bool(0);
                if (strcmp(target, "Text") == 0) return cr_text("");
                if (target_is_int(target)) return cr_int(0);
                if (target_is_float(target)) return cr_float(0.0);
            }
            return *value.u.unknown.payload;
        }
        return value;
    }
    if (target_is_int(target) || target_is_float(target)) {
        int ok = 0;
        CrValue out = cast_numeric(value, target, &ok, 0);
        return ok ? out : value;
    }
    return value;
}

CrValue cr_cast_checked(CrValue value, const char *target) {
    if (value.tag == CR_UNKNOWN) {
        if (!target_matches_unknown(value, target)) return cr_none();
        CrValue payload = value.u.unknown.payload ? *value.u.unknown.payload : cr_unit();
        if (target_is_int(target)) {
            if (payload.tag != CR_INT || !int_fits_target(payload.u.i, target)) return cr_none();
            return cr_some(payload);
        }
        if (target_is_float(target)) {
            if (payload.tag != CR_FLOAT) return cr_none();
            return cr_some(payload);
        }
        if (strcmp(target, "bool") == 0 && payload.tag == CR_BOOL) return cr_some(payload);
        if (strcmp(target, "Text") == 0 && payload.tag == CR_TEXT) return cr_some(payload);
        if (strcmp(target, "Bytes") == 0 && payload.tag == CR_BYTES) return cr_some(payload);
        if (strncmp(target, "List", 4) == 0 && payload.tag == CR_SEQ) return cr_some(payload);
        if (strncmp(target, "Map", 3) == 0 && payload.tag == CR_MAP) return cr_some(payload);
        if (strncmp(target, "Set", 3) == 0 && payload.tag == CR_SET) return cr_some(payload);
        return cr_none();
    }
    if (target_is_int(target) || target_is_float(target)) {
        int ok = 0;
        CrValue out = cast_numeric(value, target, &ok, 0);
        return ok ? cr_some(out) : cr_none();
    }
    return cr_some(value);
}

CrValue cr_cast_checked_typed(CrValue value, const char *target, const char *source) {
    if (value.tag == CR_INT &&
        (strcmp(source, "u64") == 0 || strcmp(source, "usize") == 0) &&
        (strcmp(target, "i64") == 0 || strcmp(target, "isize") == 0)) {
        if (value.u.i < 0) return cr_none();
    }
    return cr_cast_checked(value, target);
}

CrValue cr_cast_force(CrValue value, const char *target) {
    if (strcmp(target, "unknown") == 0) return value;
    if (value.tag == CR_UNKNOWN) {
        if (!target_matches_unknown(value, target)) return cr_null();
        return value.u.unknown.payload ? *value.u.unknown.payload : cr_unit();
    }
    if (target_is_int(target) || target_is_float(target)) {
        int ok = 0;
        CrValue out = cast_numeric(value, target, &ok, 1);
        return ok ? out : value;
    }
    return value;
}

CrValue cr_is(CrValue value, const char *target) {
    if (value.tag != CR_UNKNOWN) return cr_bool(0);
    return cr_bool(target_matches_unknown(value, target));
}

int cr_is_variant(CrValue value, const char *variant) {
    return value.tag == CR_OBJ && strcmp(value.u.obj->variant, variant) == 0;
}

int cr_is_builtin(CrValue value, const char *name) {
    if (value.tag == CR_UNKNOWN) return strcmp(value.u.unknown.tag, name) == 0;
    if (strcmp(name, "Bool") == 0) return value.tag == CR_BOOL;
    if (strcmp(name, "Int") == 0) return value.tag == CR_INT;
    if (strcmp(name, "Float") == 0) return value.tag == CR_FLOAT;
    if (strcmp(name, "Text") == 0) return value.tag == CR_TEXT;
    if (strcmp(name, "Bytes") == 0) return value.tag == CR_BYTES;
    if (strcmp(name, "Unit") == 0) return value.tag == CR_UNIT;
    return 0;
}

CrValue cr_builtin_payload(CrValue value) {
    if (value.tag == CR_UNKNOWN) return *value.u.unknown.payload;
    return value;
}

CrValue cr_unknown_payload(CrValue value) {
    if (value.tag != CR_UNKNOWN) cr_fail("R0007", "value is not an unknown");
    return value.u.unknown.payload ? *value.u.unknown.payload : cr_unit();
}

CrValue cr_coalesce(CrValue value, CrValue fallback) {
    if (value.tag == CR_OBJ && strcmp(value.u.obj->type, "Option") == 0) {
        if (strcmp(value.u.obj->variant, "Some") == 0 && value.u.obj->len) return value.u.obj->fields[0];
        return fallback;
    }
    return value;
}

/* --------------------------------------------------------------- methods */

static CrValue arg_at(CrValue *args, size_t argc, size_t i) {
    return i < argc ? args[i] : cr_unit();
}

static CrValue option_payload(CrValue v) {
    if (v.tag != CR_OBJ || strcmp(v.u.obj->type, "Option") != 0)
        cr_fail("R0007", "value is not an Option");
    if (strcmp(v.u.obj->variant, "None") == 0 || v.u.obj->len == 0)
        cr_fail("R0002", "unwrap on None");
    return v.u.obj->fields[0];
}

static CrValue result_payload(CrValue v) {
    if (v.tag != CR_OBJ || strcmp(v.u.obj->type, "Result") != 0)
        cr_fail("R0007", "value is not a Result");
    return v.u.obj->fields[0];
}

static int is_option(CrValue v) {
    return v.tag == CR_OBJ && strcmp(v.u.obj->type, "Option") == 0;
}

static int is_result(CrValue v) {
    return v.tag == CR_OBJ && strcmp(v.u.obj->type, "Result") == 0;
}

static int is_some(CrValue v) {
    return is_option(v) && strcmp(v.u.obj->variant, "Some") == 0;
}

static int is_ok(CrValue v) {
    return is_result(v) && strcmp(v.u.obj->variant, "Ok") == 0;
}

static size_t utf8_count(const char *s, size_t len) {
    size_t n = 0;
    for (size_t i = 0; i < len; i++) {
        if (((unsigned char)s[i] & 0xc0) != 0x80) n++;
    }
    return n;
}

static unsigned int utf8_decode_one(const char *s, size_t len, size_t *advance) {
    const unsigned char *p = (const unsigned char *)s;
    if (len == 0) {
        *advance = 0;
        return 0;
    }
    if (p[0] < 0x80) {
        *advance = 1;
        return p[0];
    }
    unsigned int cp = 0;
    size_t need = 0;
    if ((p[0] & 0xe0) == 0xc0) { need = 2; cp = p[0] & 0x1f; }
    else if ((p[0] & 0xf0) == 0xe0) { need = 3; cp = p[0] & 0x0f; }
    else if ((p[0] & 0xf8) == 0xf0) { need = 4; cp = p[0] & 0x07; }
    else { *advance = 1; return p[0]; }
    if (need > len) { *advance = 1; return p[0]; }
    for (size_t i = 1; i < need; i++) {
        if ((p[i] & 0xc0) != 0x80) { *advance = 1; return p[0]; }
        cp = (cp << 6) | (p[i] & 0x3f);
    }
    *advance = need;
    return cp;
}

static int is_grapheme_extend(unsigned int cp) {
    if (cp >= 0x0300 && cp <= 0x036f) return 1;
    if (cp >= 0x0483 && cp <= 0x0489) return 1;
    if (cp >= 0x0591 && cp <= 0x05bd) return 1;
    if (cp >= 0x0610 && cp <= 0x061a) return 1;
    if (cp >= 0x064b && cp <= 0x065f) return 1;
    if (cp >= 0x1ab0 && cp <= 0x1aff) return 1;
    if (cp >= 0x1dc0 && cp <= 0x1dff) return 1;
    if (cp >= 0x20d0 && cp <= 0x20ff) return 1;
    if (cp >= 0xfe00 && cp <= 0xfe0f) return 1;
    if (cp >= 0xfe20 && cp <= 0xfe2f) return 1;
    if (cp >= 0x1f3fb && cp <= 0x1f3ff) return 1;
    return 0;
}

static int text_contains(CrStr *hay, CrStr *needle) {
    if (needle->len == 0) return 1;
    if (needle->len > hay->len) return 0;
    for (size_t i = 0; i + needle->len <= hay->len; i++) {
        if (memcmp(hay->data + i, needle->data, needle->len) == 0) return 1;
    }
    return 0;
}

static int text_starts(CrStr *s, CrStr *p) {
    return p->len <= s->len && memcmp(s->data, p->data, p->len) == 0;
}

static int text_ends(CrStr *s, CrStr *p) {
    return p->len <= s->len && memcmp(s->data + s->len - p->len, p->data, p->len) == 0;
}

static CrValue text_case(CrValue recv, int upper) {
    CrStr *s = recv.u.str;
    CrStr *out = cr_str_alloc(s->data, s->len);
    for (size_t i = 0; i < out->len; i++) {
        unsigned char c = (unsigned char)out->data[i];
        out->data[i] = (char)(upper ? toupper(c) : tolower(c));
    }
    return cr_text_str(out);
}

static CrValue text_method(CrValue recv, const char *name, CrValue *args, size_t argc) {
    CrStr *s = recv.u.str;
    if (strcmp(name, "ptr") == 0) return cr_int((long long)(intptr_t)s->data);
    if (strcmp(name, "byte_len") == 0) return cr_int((long long)s->len);
    if (strcmp(name, "len") == 0) return cr_int((long long)utf8_count(s->data, s->len));
    if (strcmp(name, "is_empty") == 0) return cr_bool(s->len == 0);
    if (strcmp(name, "clone") == 0) return cr_text_len(s->data, s->len);
    if (strcmp(name, "contains") == 0) return cr_bool(text_contains(s, arg_at(args, argc, 0).u.str));
    if (strcmp(name, "starts_with") == 0) return cr_bool(text_starts(s, arg_at(args, argc, 0).u.str));
    if (strcmp(name, "ends_with") == 0) return cr_bool(text_ends(s, arg_at(args, argc, 0).u.str));
    if (strcmp(name, "to_upper") == 0) return text_case(recv, 1);
    if (strcmp(name, "to_lower") == 0) return text_case(recv, 0);
    if (strcmp(name, "bytes") == 0 || strcmp(name, "as_bytes") == 0)
        return cr_bytes_view((const unsigned char *)s->data, s->len);
    if (strcmp(name, "as_cstr") == 0) return recv;
    if (strcmp(name, "chars") == 0) {
        CrValue out = cr_seq_new();
        size_t i = 0;
        while (i < s->len) {
            size_t start = i++;
            while (i < s->len && ((unsigned char)s->data[i] & 0xc0) == 0x80) i++;
            CrValue ch = cr_text_len(s->data + start, i - start);
            CrSeq *seq = out.u.seq;
            if (seq->len == seq->cap) {
                seq->cap = seq->cap ? seq->cap * 2 : 4;
                seq->items = (CrValue *)realloc(seq->items, sizeof(CrValue) * seq->cap);
                if (!seq->items) cr_fail("R0005", "out of memory");
            }
            seq->items[seq->len++] = ch;
        }
        return out;
    }
    if (strcmp(name, "split") == 0) {
        CrStr *sep = arg_at(args, argc, 0).u.str;
        CrValue out = cr_seq_new();
        if (sep->len == 0) return text_method(recv, "chars", NULL, 0);
        size_t start = 0;
        for (size_t i = 0; i + sep->len <= s->len;) {
            if (memcmp(s->data + i, sep->data, sep->len) == 0) {
                CrValue piece = cr_text_len(s->data + start, i - start);
                CrSeq *seq = out.u.seq;
                if (seq->len == seq->cap) {
                    seq->cap = seq->cap ? seq->cap * 2 : 4;
                    seq->items = (CrValue *)realloc(seq->items, sizeof(CrValue) * seq->cap);
                    if (!seq->items) cr_fail("R0005", "out of memory");
                }
                seq->items[seq->len++] = piece;
                i += sep->len;
                start = i;
            } else {
                i++;
            }
        }
        CrValue piece = cr_text_len(s->data + start, s->len - start);
        CrSeq *seq = out.u.seq;
        if (seq->len == seq->cap) {
            seq->cap = seq->cap ? seq->cap * 2 : 4;
            seq->items = (CrValue *)realloc(seq->items, sizeof(CrValue) * seq->cap);
            if (!seq->items) cr_fail("R0005", "out of memory");
        }
        seq->items[seq->len++] = piece;
        return out;
    }
    if (strcmp(name, "lines") == 0) {
        return text_method(recv, "split", (CrValue[]){cr_text_len("\n", 1)}, 1);
    }
    if (strcmp(name, "graphemes") == 0) {
        CrValue out = cr_seq_new();
        size_t i = 0;
        while (i < s->len) {
            size_t start = i;
            size_t adv = 0;
            unsigned int cp = utf8_decode_one(s->data + i, s->len - i, &adv);
            i += adv;
            while (i < s->len) {
                size_t next_adv = 0;
                unsigned int next_cp = utf8_decode_one(s->data + i, s->len - i, &next_adv);
                if (is_grapheme_extend(next_cp)) {
                    i += next_adv;
                    continue;
                }
                if (cp == 0x200d) {
                    cp = next_cp;
                    i += next_adv;
                    continue;
                }
                break;
            }
            if (cp == 0x200d && i < s->len) {
                i += 1;
            }
            CrValue cluster = cr_text_len(s->data + start, i - start);
            CrSeq *seq = out.u.seq;
            if (seq->len == seq->cap) {
                seq->cap = seq->cap ? seq->cap * 2 : 4;
                seq->items = (CrValue *)realloc(seq->items, sizeof(CrValue) * seq->cap);
                if (!seq->items) cr_fail("R0005", "out of memory");
            }
            seq->items[seq->len++] = cluster;
        }
        return out;
    }
    if (strcmp(name, "trim") == 0 || strcmp(name, "trim_start") == 0 || strcmp(name, "trim_end") == 0) {
        size_t start = 0;
        size_t end = s->len;
        if (strcmp(name, "trim_end") != 0) {
            while (start < end && (s->data[start] == ' ' || s->data[start] == '\t' || s->data[start] == '\n' || s->data[start] == '\r' || s->data[start] == '\v' || s->data[start] == '\f')) start++;
        }
        if (strcmp(name, "trim_start") != 0) {
            while (end > start && (s->data[end - 1] == ' ' || s->data[end - 1] == '\t' || s->data[end - 1] == '\n' || s->data[end - 1] == '\r' || s->data[end - 1] == '\v' || s->data[end - 1] == '\f')) end--;
        }
        return cr_text_len(s->data + start, end - start);
    }
    if (strcmp(name, "replace") == 0) {
        CrStr *needle = arg_at(args, argc, 0).u.str;
        CrStr *repl = arg_at(args, argc, 1).u.str;
        if (needle->len == 0) return cr_text_len(s->data, s->len);
        size_t cap = s->len + 16;
        size_t len = 0;
        char *buf = (char *)cr_alloc(cap);
        size_t i = 0;
        while (i < s->len) {
            int hit = i + needle->len <= s->len && memcmp(s->data + i, needle->data, needle->len) == 0;
            size_t add = hit ? repl->len : 1;
            if (len + add + 1 > cap) {
                while (len + add + 1 > cap) cap *= 2;
                char *nb = (char *)cr_alloc(cap);
                memcpy(nb, buf, len);
                free(buf);
                buf = nb;
            }
            if (hit) {
                memcpy(buf + len, repl->data, repl->len);
                len += repl->len;
                i += needle->len;
            } else {
                buf[len++] = s->data[i++];
            }
        }
        CrValue out = cr_text_len(buf, len);
        free(buf);
        return out;
    }
    if (strcmp(name, "slice") == 0 || strcmp(name, "substring") == 0) {
        long long start = (long long)cr_to_i64(arg_at(args, argc, 0));
        long long end = argc > 1 ? (long long)cr_to_i64(arg_at(args, argc, 1)) : (long long)s->len;
        if (start < 0) start = 0;
        if (end < start) end = start;
        if ((size_t)start > s->len) start = (long long)s->len;
        if ((size_t)end > s->len) end = (long long)s->len;
        return cr_text_len(s->data + start, (size_t)(end - start));
    }
    if (strcmp(name, "find") == 0) {
        CrValue needle_v = arg_at(args, argc, 0);
        if (needle_v.tag != CR_TEXT || needle_v.u.str == NULL) return cr_none();
        CrStr *needle = needle_v.u.str;
        if (needle->len == 0) return cr_some(cr_int(0));
        if (needle->len <= s->len) {
            for (size_t i = 0; i + needle->len <= s->len; i++) {
                if (memcmp(s->data + i, needle->data, needle->len) == 0) return cr_some(cr_int((long long)i));
            }
        }
        return cr_none();
    }
    if (strcmp(name, "parse_i64") == 0 || strcmp(name, "parse_u64") == 0 || strcmp(name, "parse_f64") == 0) {
        if (s->len == 0) {
            return cr_err(io_error_value("invalid numeric literal"));
        }
        if (strcmp(name, "parse_f64") == 0) {
            size_t i = 0;
            int neg = 0;
            if (s->data[i] == '+' || s->data[i] == '-') {
                neg = s->data[i] == '-';
                i++;
            }
            int any = 0;
            double value = 0.0;
            while (i < s->len && s->data[i] >= '0' && s->data[i] <= '9') {
                value = value * 10.0 + (double)(s->data[i] - '0');
                any = 1;
                i++;
            }
            if (i < s->len && s->data[i] == '.') {
                i++;
                double scale = 0.1;
                while (i < s->len && s->data[i] >= '0' && s->data[i] <= '9') {
                    value += (double)(s->data[i] - '0') * scale;
                    scale *= 0.1;
                    any = 1;
                    i++;
                }
            }
            if (!any) {
                return cr_err(io_error_value("invalid float"));
            }
            if (i < s->len && (s->data[i] == 'e' || s->data[i] == 'E')) {
                i++;
                int eneg = 0;
                if (i < s->len && (s->data[i] == '+' || s->data[i] == '-')) {
                    eneg = s->data[i] == '-';
                    i++;
                }
                int exp = 0;
                int edigits = 0;
                while (i < s->len && s->data[i] >= '0' && s->data[i] <= '9') {
                    if (exp < 10000) exp = exp * 10 + (s->data[i] - '0');
                    edigits = 1;
                    i++;
                }
                if (!edigits) {
                    return cr_err(io_error_value("invalid float exponent"));
                }
                if (eneg) exp = -exp;
                for (int k = 0; k < exp; k++) value *= 10.0;
                for (int k = 0; k > exp; k--) value /= 10.0;
            }
            if (i != s->len) {
                return cr_err(io_error_value("invalid float"));
            }
            if (neg) value = -value;
            return cr_ok(cr_float(value));
        }
        size_t i = 0;
        int neg = 0;
        if (s->data[i] == '+' || s->data[i] == '-') {
            neg = s->data[i] == '-';
            i++;
        }
        if (strcmp(name, "parse_u64") == 0 && neg) {
            return cr_err(io_error_value("invalid unsigned integer"));
        }
        if (i >= s->len) {
            return cr_err(io_error_value("invalid integer"));
        }
        unsigned long long value = 0;
        while (i < s->len) {
            if (s->data[i] < '0' || s->data[i] > '9') {
                return cr_err(io_error_value("invalid integer"));
            }
            unsigned long long digit = (unsigned long long)(s->data[i] - '0');
            if (value > (18446744073709551615ULL - digit) / 10ULL) {
                return cr_err(io_error_value("integer out of range"));
            }
            value = value * 10ULL + digit;
            i++;
        }
        if (strcmp(name, "parse_u64") == 0) {
            return cr_ok(cr_int((long long)value));
        }
        if (neg) {
            if (value > 9223372036854775808ULL) {
                return cr_err(io_error_value("integer out of range"));
            }
            if (value == 9223372036854775808ULL) {
                return cr_ok(cr_int((long long)(-9223372036854775807LL - 1)));
            }
            return cr_ok(cr_int(-(long long)value));
        }
        if (value > 9223372036854775807ULL) {
            return cr_err(io_error_value("integer out of range"));
        }
        return cr_ok(cr_int((long long)value));
    }
    cr_fail("R0007", "Text.%s is not implemented", name);
    return cr_unit();
}

static int valid_utf8(const unsigned char *s, size_t len) {
    for (size_t i = 0; i < len;) {
        unsigned char c = s[i];
        if (c < 0x80) { i++; continue; }
        size_t n = 0;
        unsigned int cp = 0;
        if ((c & 0xe0) == 0xc0) { n = 2; cp = c & 0x1f; }
        else if ((c & 0xf0) == 0xe0) { n = 3; cp = c & 0x0f; }
        else if ((c & 0xf8) == 0xf0) { n = 4; cp = c & 0x07; }
        else return 0;
        if (i + n > len) return 0;
        for (size_t k = 1; k < n; k++) {
            if ((s[i + k] & 0xc0) != 0x80) return 0;
            cp = (cp << 6) | (s[i + k] & 0x3f);
        }
        if (n == 2 && cp < 0x80) return 0;
        if (n == 3 && cp < 0x800) return 0;
        if (n == 4 && cp < 0x10000) return 0;
        i += n;
    }
    return 1;
}

static CrValue bytes_method(CrValue recv, const char *name, CrValue *args, size_t argc) {
    CrBytes *b = recv.u.bytes;
    if (strcmp(name, "ptr") == 0) return cr_int((long long)(intptr_t)b->data);
    if (strcmp(name, "len") == 0) return cr_int((long long)b->len);
    if (strcmp(name, "byte_len") == 0) return cr_int((long long)b->len);
    if (strcmp(name, "is_empty") == 0) return cr_bool(b->len == 0);
    if (strcmp(name, "view") == 0) return cr_bytes_view(b->data, b->len);
    if (strcmp(name, "as_cstr") == 0) return cr_text_len((const char *)b->data, b->len);
    if (strcmp(name, "to_text") == 0) {
        if (!valid_utf8(b->data, b->len)) return cr_err(io_error_value("invalid UTF-8"));
        return cr_ok(cr_text_len((const char *)b->data, b->len));
    }
    if (strcmp(name, "push") == 0) {
        CrValue v = arg_at(args, argc, 0);
        if (v.tag != CR_INT) cr_fail("R0007", "Bytes.push expects an integer");
        if (!b->growable) {
            size_t cap = b->cap ? b->cap * 2 : 64;
            if (cap <= b->len) cap = b->len + 1;
            unsigned char *data = (unsigned char *)cr_alloc(cap);
            if (b->len) memcpy(data, b->data, b->len);
            b->data = data;
            b->cap = cap;
            b->growable = 1;
        } else if (b->len == b->cap) {
            size_t cap = b->cap ? b->cap * 2 : 64;
            if (cap <= b->len) cap = b->len + 1;
            if (b->data == b->small) {
                unsigned char *data = (unsigned char *)cr_alloc(cap);
                if (b->len) memcpy(data, b->data, b->len);
                b->data = data;
            } else {
                unsigned char *data = (unsigned char *)realloc(b->data, cap);
                if (!data) cr_fail("R0005", "out of memory");
                b->data = data;
            }
            b->cap = cap;
        }
        b->data[b->len++] = (unsigned char)(v.u.i & 0xff);
        return cr_unit();
    }
    if (strcmp(name, "get") == 0) {
        CrValue idx = arg_at(args, argc, 0);
        if (idx.tag == CR_INT && idx.u.i >= 0 && (size_t)idx.u.i < b->len)
            return cr_some(cr_int(b->data[idx.u.i]));
        return cr_none();
    }
    if (strcmp(name, "clone") == 0) return cr_bytes(b->data, b->len);
    if (strcmp(name, "to_text") == 0) {
        if (valid_utf8(b->data, b->len)) return cr_ok(cr_text_len((const char *)b->data, b->len));
        CrValue msg = cr_text("invalid UTF-8");
        const char *names[] = {"message"};
        CrValue fields[] = {msg};
        return cr_err(cr_obj_new("IoError", "", 1, names, fields));
    }
    cr_fail("R0007", "Bytes.%s is not implemented", name);
    return cr_unit();
}

static CrValue seq_load_item(CrSeq *seq, size_t index) {
    return seq->mode ? seq_item(seq, index) : seq->items[index];
}

static void seq_store_item(CrSeq *seq, size_t index, CrValue value) {
    if (seq->mode == 1) {
        if (value.tag != CR_INT) cr_fail("R0003", "int64 list requires an integer value");
        seq->i64_items[index] = value.u.i;
    } else if (seq->mode == 3) {
        native_seq_store(seq, index, value);
    } else {
        seq->items[index] = value;
    }
}

static void seq_push_item(CrSeq *seq, CrValue value) {
    if (seq->len == seq->cap) {
        if (seq->mode == 3) cr_native_seq_grow(seq);
        else cr_i64seq_grow(seq);
    }
    seq_store_item(seq, seq->len, value);
    seq->len++;
}

static CrValue seq_method(CrValue recv, const char *name, CrValue *args, size_t argc) {
    size_t len = recv.tag == CR_SEQ ? recv.u.seq->len : recv.tag == CR_SLICE ? recv.u.slice.len : recv.u.tuple->len;
    if (strcmp(name, "len") == 0) return cr_int((long long)len);
    if (strcmp(name, "is_empty") == 0) return cr_bool(len == 0);
    if (strcmp(name, "get") == 0) {
        CrValue idx = arg_at(args, argc, 0);
        if (idx.tag == CR_INT && idx.u.i >= 0 && (size_t)idx.u.i < len)
            return cr_some(cr_item(recv, (size_t)idx.u.i));
        return cr_none();
    }
    if (strcmp(name, "split_at") == 0) {
        CrValue idx = arg_at(args, argc, 0);
        if (idx.tag != CR_INT || idx.u.i < 0 || (size_t)idx.u.i > len)
            cr_fail("R0004", "split_at index out of bounds");
        CrValue left = cr_slice(recv, 0, (size_t)idx.u.i);
        CrValue right = cr_slice(recv, (size_t)idx.u.i, len);
        CrValue pair[] = {left, right};
        return cr_tuple_new(2, pair);
    }
    if (recv.tag != CR_SEQ) {
        cr_fail("R0007", "sequence.%s is not implemented", name);
    }
    CrSeq *seq = recv.u.seq;
    if (strcmp(name, "push") == 0) {
        CrValue item = arg_at(args, argc, 0);
        if (seq->len == seq->cap) {
            if (seq->mode == 3) cr_native_seq_grow(seq);
            else cr_i64seq_grow(seq);
        }
        if (seq->mode == 1) {
            if (item.tag != CR_INT) cr_fail("R0003", "int64 list requires an integer value");
            seq->i64_items[seq->len++] = item.u.i;
        } else if (seq->mode == 3) {
            native_seq_store(seq, seq->len++, item);
        } else {
            seq->items[seq->len++] = item;
        }
        return cr_unit();
    }
    if (strcmp(name, "pop") == 0) {
        if (!seq->len) return cr_none();
        size_t last = seq->len - 1;
        CrValue out = seq->mode ? seq_item(seq, last) : seq->items[last];
        seq->len = last;
        return cr_some(out);
    }
    if (strcmp(name, "set") == 0) {
        CrValue idx = arg_at(args, argc, 0);
        if (idx.tag != CR_INT || idx.u.i < 0 || (size_t)idx.u.i >= seq->len)
            cr_fail("R0004", "index out of bounds");
        CrValue item = arg_at(args, argc, 1);
        if (seq->mode == 1) {
            if (item.tag != CR_INT) cr_fail("R0003", "int64 list requires an integer value");
            seq->i64_items[idx.u.i] = item.u.i;
        } else if (seq->mode == 3) {
            native_seq_store(seq, (size_t)idx.u.i, item);
        } else {
            seq->items[idx.u.i] = item;
        }
        return cr_unit();
    }
    if (strcmp(name, "insert") == 0) {
        CrValue idx = arg_at(args, argc, 0);
        if (idx.tag != CR_INT || idx.u.i < 0) cr_fail("R0004", "index out of bounds");
        size_t pos = (size_t)idx.u.i;
        if (pos > seq->len) pos = seq->len;
        if (seq->len == seq->cap) {
            if (seq->mode == 3) cr_native_seq_grow(seq);
            else cr_i64seq_grow(seq);
        }
        CrValue item = arg_at(args, argc, 1);
        if (seq->mode == 1) {
            if (item.tag != CR_INT) cr_fail("R0003", "int64 list requires an integer value");
            memmove(&seq->i64_items[pos + 1], &seq->i64_items[pos], sizeof(long long) * (seq->len - pos));
            seq->i64_items[pos] = item.u.i;
        } else if (seq->mode == 3) {
            size_t stride = seq->native_fields;
            memmove(seq->i64_items + (pos + 1) * stride, seq->i64_items + pos * stride, sizeof(long long) * stride * (seq->len - pos));
            native_seq_store(seq, pos, item);
        } else {
            memmove(&seq->items[pos + 1], &seq->items[pos], sizeof(CrValue) * (seq->len - pos));
            seq->items[pos] = item;
        }
        seq->len++;
        return cr_unit();
    }
    if (strcmp(name, "remove") == 0) {
        CrValue idx = arg_at(args, argc, 0);
        if (idx.tag != CR_INT || idx.u.i < 0 || (size_t)idx.u.i >= seq->len)
            cr_fail("R0004", "index out of bounds");
        size_t at = (size_t)idx.u.i;
        CrValue out = seq->mode ? seq_item(seq, at) : seq->items[at];
        if (seq->mode == 3) {
            size_t stride = seq->native_fields;
            memmove(seq->i64_items + at * stride, seq->i64_items + (at + 1) * stride, sizeof(long long) * stride * (seq->len - at - 1));
        } else if (seq->mode == 1) memmove(&seq->i64_items[at], &seq->i64_items[at + 1], sizeof(long long) * (seq->len - at - 1));
        else memmove(&seq->items[at], &seq->items[at + 1], sizeof(CrValue) * (seq->len - at - 1));
        seq->len--;
        return out;
    }
    if (strcmp(name, "clear") == 0) {
        if (seq->mode && seq->i64_items) {
            cr_i64_buffer_release(seq->i64_items, seq->cap);
            seq->i64_items = NULL;
            seq->cap = 0;
        }
        seq->len = 0;
        return cr_unit();
    }
    if (strcmp(name, "append") == 0) {
        CrValue other = arg_at(args, argc, 0);
        size_t count = 0;
        if (other.tag == CR_SEQ) count = other.u.seq->len;
        else if (other.tag == CR_SLICE) count = other.u.slice.len;
        else cr_fail("R0007", "append expects a List or slice");
        for (size_t k = 0; k < count; k++) {
            CrValue item = other.tag == CR_SEQ && other.u.seq == seq ? seq_item(seq, k) : cr_item(other, k);
            seq_push_item(seq, item);
        }
        return cr_unit();
    }
    if (strcmp(name, "reverse") == 0) {
        for (size_t k = 0; k < seq->len / 2; k++) {
            size_t other = seq->len - 1 - k;
            CrValue a = seq_load_item(seq, k);
            CrValue b = seq_load_item(seq, other);
            seq_store_item(seq, k, b);
            seq_store_item(seq, other, a);
        }
        return cr_unit();
    }
    if (strcmp(name, "sort") == 0) {
        for (size_t k = 1; k < seq->len; k++) {
            CrValue key = seq_load_item(seq, k);
            size_t j = k;
            while (j > 0) {
                CrValue prev = seq_load_item(seq, j - 1);
                if (cr_compare(prev, key) <= 0) break;
                seq_store_item(seq, j, prev);
                j--;
            }
            seq_store_item(seq, j, key);
        }
        return cr_unit();
    }
    if (strcmp(name, "clone") == 0) {
        if (seq->mode == 1) {
            CrValue out = cr_i64seq_with_capacity(seq->len);
            memcpy(out.u.seq->i64_items, seq->i64_items, sizeof(long long) * seq->len);
            out.u.seq->len = seq->len;
            return out;
        }
        if (seq->mode == 3) {
            CrValue out = cr_native_seq_with_capacity(seq->native_fields, seq->native_kinds, seq->native_type, seq->native_names, seq->len);
            memcpy(out.u.seq->i64_items, seq->i64_items, sizeof(long long) * seq->native_fields * seq->len);
            out.u.seq->len = seq->len;
            return out;
        }
        return cr_seq_from(seq->len, seq->items);
    }
    if (strcmp(name, "contains") == 0) {
        CrValue needle = arg_at(args, argc, 0);
        for (size_t i = 0; i < seq->len; i++) {
            CrValue item = seq->mode ? seq_item(seq, i) : seq->items[i];
            if (cr_equal(item, needle)) return cr_bool(1);
        }
        return cr_bool(0);
    }
    cr_fail("R0007", "List.%s is not implemented", name);
    return cr_unit();
}

static CrValue io_error_value(const char *message);

static int utf8_valid_c(const unsigned char *s, size_t n) {
    size_t i = 0;
    while (i < n) {
        unsigned c = s[i++];
        if (c < 0x80) continue;
        unsigned need = 0;
        unsigned cp = 0;
        if ((c & 0xE0) == 0xC0) {
            if (c < 0xC2) return 0;
            need = 1;
            cp = c & 0x1F;
        } else if ((c & 0xF0) == 0xE0) {
            need = 2;
            cp = c & 0x0F;
        } else if ((c & 0xF8) == 0xF0) {
            if (c > 0xF4) return 0;
            need = 3;
            cp = c & 0x07;
        } else {
            return 0;
        }
        if (i + need > n) return 0;
        for (unsigned k = 0; k < need; k++) {
            unsigned b = s[i++];
            if ((b & 0xC0) != 0x80) return 0;
            cp = (cp << 6) | (b & 0x3F);
        }
        if (need == 2 && (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF))) return 0;
        if (need == 3 && (cp < 0x10000 || cp > 0x10FFFF)) return 0;
    }
    return 1;
}

static int has_symlink_component(const char *path) {
#ifdef CR_FREESTANDING
    (void)path;
    return 0;
#else
    char buf[4096];
    size_t n = strlen(path);
    if (n == 0 || n >= sizeof(buf)) return 1;
    memcpy(buf, path, n + 1);
    for (char *p = buf + 1; *p; p++) {
        if (*p != '/') continue;
        *p = '\0';
        struct stat st;
        int rc = lstat(buf, &st);
        if (rc == 0 && S_ISLNK(st.st_mode)) return 1;
        if (rc != 0) {
            *p = '/';
            break;
        }
        *p = '/';
    }
    struct stat st;
    if (lstat(buf, &st) == 0 && S_ISLNK(st.st_mode)) return 1;
    return 0;
#endif
}

static int fs_join(char *out, size_t cap, const char *root, const char *path) {
    if (root == NULL || root[0] == '\0') {
        if (path[0] == '/') return 0;
        const char *p0 = path;
        while (*p0) {
            if (p0[0] == '.' && p0[1] == '.' && (p0[2] == '/' || p0[2] == '\0')) return 0;
            p0++;
        }
        if (snprintf(out, cap, "%s", path) < 0) return 0;
        return !has_symlink_component(out);
    }
    if (path[0] == '/') return 0;
    /* Conservative scope check for paths that do not exist yet. */
    const char *p = path;
    while (*p) {
        if (p[0] == '.' && p[1] == '.' && (p[2] == '/' || p[2] == '\0')) return 0;
        p++;
    }
    int n = snprintf(out, cap, "%s/%s", root, path);
    if (n < 0 || (size_t)n >= cap) return 0;
    if (has_symlink_component(out)) return 0;
    /* Reject `..` components that escape the capability root. */
    char check[4096];
    if (!realpath(out, check)) return 1; /* missing files are reported by I/O */
    char base[4096];
    if (!realpath(root, base)) return 0;
    size_t blen = strlen(base);
    if (strncmp(check, base, blen) != 0 || (check[blen] != '\0' && check[blen] != '/')) return 0;
    return 1;
}

static int cr_obj_has_field(CrValue value, const char *name) {
    if (value.tag != CR_OBJ || value.u.obj->names == NULL) return 0;
    for (size_t i = 0; i < value.u.obj->len; i++) {
        if (value.u.obj->names[i] != NULL && strcmp(value.u.obj->names[i], name) == 0) return 1;
    }
    return 0;
}

static int env_key_allowed(CrValue env, const char *key) {
    if (env.tag != CR_OBJ || strcmp(env.u.obj->type, "Env") != 0) return 0;
    if (cr_obj_has_field(env, "__parent")) {
        CrValue parent = cr_field(env, "__parent");
        if (parent.tag == CR_OBJ && strcmp(parent.u.obj->type, "Env") == 0) {
            if (!env_key_allowed(parent, key)) return 0;
        }
    }
    if (!cr_obj_has_field(env, "__allow")) return 1;
    CrValue allow = cr_field(env, "__allow");
    if (allow.tag != CR_SEQ) return 1;
    for (size_t i = 0; i < allow.u.seq->len; i++) {
        CrValue entry = seq_item(allow.u.seq, i);
        if (entry.tag != CR_TEXT) continue;
        size_t n = strlen(entry.u.str->data);
        if (n > 0 && strncmp(key, entry.u.str->data, n) == 0) return 1;
    }
    return 0;
}

static int proc_program_allowed(CrValue proc, const char *program) {
    if (proc.tag != CR_OBJ || strcmp(proc.u.obj->type, "Proc") != 0) return 0;
    if (cr_obj_has_field(proc, "__parent")) {
        CrValue parent = cr_field(proc, "__parent");
        if (parent.tag == CR_OBJ && strcmp(parent.u.obj->type, "Proc") == 0) {
            if (!proc_program_allowed(parent, program)) return 0;
        }
    }
    if (!cr_obj_has_field(proc, "__allow")) return 1;
    CrValue allow = cr_field(proc, "__allow");
    if (allow.tag != CR_SEQ) return 1;
    const char *base = strrchr(program, '/');
    base = base ? base + 1 : program;
    for (size_t i = 0; i < allow.u.seq->len; i++) {
        CrValue entry = seq_item(allow.u.seq, i);
        if (entry.tag != CR_TEXT) continue;
        if (strcmp(entry.u.str->data, program) == 0 || strcmp(entry.u.str->data, base) == 0) return 1;
    }
    return 0;
}

static CrValue proc_error_value(const char *message) {
    const char *names[] = {"message"};
    CrValue values[] = {cr_text(message ? message : "process error")};
    return cr_obj_new("ProcError", "", 1, names, values);
}

static CrValue proc_run_value(CrValue receiver, CrValue program, CrValue list) {
    const char *prog = program.tag == CR_TEXT ? program.u.str->data : "";
    if (prog[0] == '\0') return cr_err(proc_error_value("empty program"));
    if (!proc_program_allowed(receiver, prog)) return cr_err(proc_error_value("program is outside the process capability scope"));
#ifdef CR_FREESTANDING
    (void)list;
    return cr_err(proc_error_value("process execution requires the host runtime (--link-c)"));
#else
    size_t count = list.tag == CR_SEQ ? list.u.seq->len : 0;
    if (count > 4096) return cr_err(proc_error_value("too many process arguments"));
    char **argv = (char **)calloc(count + 2, sizeof(char *));
    if (!argv) return cr_err(proc_error_value("out of memory"));
    argv[0] = (char *)prog;
    for (size_t i = 0; i < count; i++) {
        CrValue arg = seq_item(list.u.seq, i);
        argv[i + 1] = arg.tag == CR_TEXT ? arg.u.str->data : (char *)"";
    }
    argv[count + 1] = NULL;
    int fds[2];
    if (pipe(fds) != 0) {
        free(argv);
        return cr_err(proc_error_value("cannot create process pipe"));
    }
    pid_t pid = fork();
    if (pid < 0) {
        close(fds[0]);
        close(fds[1]);
        free(argv);
        return cr_err(proc_error_value("cannot start process"));
    }
    if (pid == 0) {
        close(fds[0]);
        if (dup2(fds[1], STDOUT_FILENO) < 0) _exit(127);
        close(fds[1]);
        execvp(argv[0], argv);
        _exit(127);
    }
    close(fds[1]);
    CrBuf output;
    buf_init(&output);
    unsigned char buffer[4096];
    ssize_t got;
    while ((got = read(fds[0], buffer, sizeof(buffer))) > 0) {
        buf_putn(&output, buffer, (size_t)got);
    }
    close(fds[0]);
    int status = 0;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR) {
            status = -1;
            break;
        }
    }
    long long status_code = -1;
    if (status != -1) {
        if (WIFEXITED(status)) status_code = WEXITSTATUS(status);
        else if (WIFSIGNALED(status)) status_code = 128 + WTERMSIG(status);
        else status_code = status;
    }
    const char *names[] = {"status", "stdout", "stderr"};
    CrValue values[] = {
        cr_int(status_code),
        cr_text_len(output.data ? (char *)output.data : "", output.len),
        cr_text(""),
    };
    free(output.data);
    free(argv);
    return cr_ok(cr_obj_new("Output", "", 3, names, values));
#endif
}
static CrValue net_error_value(const char *message) {
    const char *names[] = {"message"};
    CrValue values[] = {cr_text(message ? message : "network error")};
    return cr_obj_new("NetError", "", 1, names, values);
}

static CrValue net_conn_value(int fd) {
    const char *names[] = {"fd"};
    CrValue values[] = {cr_int((long long)fd)};
    return cr_obj_new("Conn", "", 1, names, values);
}

static CrValue net_listener_value(int fd) {
    const char *names[] = {"fd"};
    CrValue values[] = {cr_int((long long)fd)};
    return cr_obj_new("Listener", "", 1, names, values);
}

static int net_split_endpoint(const char *address, char *host, size_t host_cap,
                              char *port, size_t port_cap) {
    if (!address || !*address) return 0;
    const char *colon = strrchr(address, ':');
    if (!colon || colon == address || !colon[1]) return 0;
    size_t hlen = (size_t)(colon - address);
    size_t plen = strlen(colon + 1);
    if (hlen + 1 > host_cap || plen + 1 > port_cap) return 0;
    memcpy(host, address, hlen);
    host[hlen] = '\0';
    memcpy(port, colon + 1, plen + 1);
    return 1;
}

int64_t platform_host_alloc(int64_t size) {
    size_t n = size > 0 ? (size_t)size : 1;
    void *p = calloc(1, n);
    return p ? (int64_t)(intptr_t)p : -1;
}

void platform_host_store_u8(int64_t addr, int64_t value) {
    *(uint8_t *)(uintptr_t)addr = (uint8_t)value;
}

int64_t platform_host_load_u8(int64_t addr) {
    return (int64_t)*(const uint8_t *)(uintptr_t)addr;
}

void platform_host_store_u32(int64_t addr, int64_t value) {
    uint32_t v = (uint32_t)value;
    memcpy((void *)(uintptr_t)addr, &v, 4);
}

int64_t platform_host_load_u32(int64_t addr) {
    uint32_t v = 0;
    memcpy(&v, (const void *)(uintptr_t)addr, 4);
    return (int64_t)v;
}

int64_t platform_host_read(int64_t fd, int64_t addr, int64_t count) {
    ssize_t n;
    do {
        n = read((int)fd, (void *)(uintptr_t)addr, (size_t)count);
    } while (n < 0 && errno == EINTR);
    if (n < 0) return -(int64_t)errno;
    return (int64_t)n;
}

int64_t platform_host_write(int64_t fd, int64_t addr, int64_t count) {
    const unsigned char *p = (const unsigned char *)(uintptr_t)addr;
    size_t total = 0;
    while (total < (size_t)count) {
        ssize_t n = write((int)fd, p + total, (size_t)count - total);
        if (n < 0) {
            if (errno == EINTR) continue;
            return -(int64_t)errno;
        }
        if (n == 0) break;
        total += (size_t)n;
    }
    return (int64_t)total;
}

void platform_host_store_u64(int64_t addr, int64_t value) {
    uint64_t v = (uint64_t)value;
    memcpy((void *)(uintptr_t)addr, &v, 8);
}

int64_t platform_host_load_u64(int64_t addr) {
    uint64_t v = 0;
    memcpy(&v, (const void *)(uintptr_t)addr, 8);
    return (int64_t)v;
}

void platform_host_store_f64(int64_t addr, double value) {
    memcpy((void *)(uintptr_t)addr, &value, 8);
}

double platform_host_load_f64(int64_t addr) {
    double value = 0.0;
    memcpy(&value, (const void *)(uintptr_t)addr, 8);
    return value;
}

void platform_host_fill_u32(int64_t addr, int64_t count, int64_t value) {
    uint32_t *dst = (uint32_t *)(uintptr_t)addr;
    uint32_t v = (uint32_t)value;
    for (int64_t i = 0; i < count; i++) dst[i] = v;
}

int64_t platform_host_send_fd(int64_t fd, int64_t addr, int64_t count, int64_t pass_fd) {
    if (count <= 0) return 0;
    struct iovec iov;
    iov.iov_base = (void *)(uintptr_t)addr;
    iov.iov_len = (size_t)count;
    struct msghdr msg;
    memset(&msg, 0, sizeof(msg));
    msg.msg_iov = &iov;
    msg.msg_iovlen = 1;
    union {
        struct cmsghdr align;
        unsigned char buf[CMSG_SPACE(sizeof(int))];
    } control;
    memset(&control, 0, sizeof(control));
    if (pass_fd >= 0) {
        msg.msg_control = control.buf;
        msg.msg_controllen = sizeof(control.buf);
        struct cmsghdr *cmsg = CMSG_FIRSTHDR(&msg);
        cmsg->cmsg_level = SOL_SOCKET;
        cmsg->cmsg_type = SCM_RIGHTS;
        cmsg->cmsg_len = CMSG_LEN(sizeof(int));
        int descriptor = (int)pass_fd;
        memcpy(CMSG_DATA(cmsg), &descriptor, sizeof(int));
    }
    ssize_t n;
    do {
        n = sendmsg((int)fd, &msg, MSG_NOSIGNAL);
    } while (n < 0 && errno == EINTR);
    if (n < 0) return -(int64_t)errno;
    return (int64_t)n;
}

int64_t platform_host_recv_fd(int64_t fd, int64_t addr, int64_t count, int64_t fd_out_addr) {
    if (fd_out_addr) *(int64_t *)(uintptr_t)fd_out_addr = -1;
    struct iovec iov;
    iov.iov_base = (void *)(uintptr_t)addr;
    iov.iov_len = (size_t)count;
    struct msghdr msg;
    memset(&msg, 0, sizeof(msg));
    msg.msg_iov = &iov;
    msg.msg_iovlen = 1;
    union {
        struct cmsghdr align;
        unsigned char buf[128];
    } control;
    memset(&control, 0, sizeof(control));
    msg.msg_control = control.buf;
    msg.msg_controllen = sizeof(control.buf);
    ssize_t n;
    do {
        n = recvmsg((int)fd, &msg, MSG_CMSG_CLOEXEC);
    } while (n < 0 && errno == EINTR);
    if (n < 0) return -(int64_t)errno;
    if (fd_out_addr && msg.msg_controllen >= sizeof(struct cmsghdr)) {
        for (struct cmsghdr *cmsg = CMSG_FIRSTHDR(&msg); cmsg; cmsg = CMSG_NXTHDR(&msg, cmsg)) {
            if (cmsg->cmsg_level == SOL_SOCKET && cmsg->cmsg_type == SCM_RIGHTS) {
                size_t payload = cmsg->cmsg_len - CMSG_LEN(0);
                size_t nfds = payload / sizeof(int);
                if (nfds > 0) {
                    int received[8];
                    if (nfds > 8) nfds = 8;
                    memcpy(received, CMSG_DATA(cmsg), nfds * sizeof(int));
                    *(int64_t *)(uintptr_t)fd_out_addr = (int64_t)received[0];
                    for (size_t i = 1; i < nfds; i++) close(received[i]);
                    break;
                }
            }
        }
    }
    return (int64_t)n;
}

int64_t platform_host_memfd(int64_t size) {
    if (size <= 0) return -(int64_t)EINVAL;
    const char *name = "cerulean-shm";
    long result;
    __asm__ volatile("syscall"
                     : "=a"(result)
                     : "a"(319L), "D"(name), "S"(1L)
                     : "rcx", "r11", "memory");
    if (result < 0) return (int64_t)result;
    int fd = (int)result;
    if (ftruncate(fd, (off_t)size) != 0) {
        int saved = errno;
        close(fd);
        return -(int64_t)saved;
    }
    return (int64_t)fd;
}

int64_t platform_host_mmap(int64_t fd, int64_t length) {
    if (length <= 0) return -(int64_t)EINVAL;
    void *mapped = mmap(NULL, (size_t)length, PROT_READ | PROT_WRITE, MAP_SHARED, (int)fd, 0);
    if (mapped == MAP_FAILED) return -(int64_t)errno;
    return (int64_t)(intptr_t)mapped;
}

void platform_host_munmap(int64_t addr, int64_t length) {
    if (addr && length > 0) munmap((void *)(uintptr_t)addr, (size_t)length);
}

void platform_host_close(int64_t fd) {
    if (fd >= 0) close((int)fd);
}

int64_t platform_host_set_nonblocking(int64_t fd) {
    int flags = fcntl((int)fd, F_GETFL, 0);
    if (flags < 0) return -(int64_t)errno;
    if (fcntl((int)fd, F_SETFL, flags | O_NONBLOCK) < 0) return -(int64_t)errno;
    return 0;
}

void platform_host_sleep_ms(int64_t milliseconds) {
    if (milliseconds <= 0) return;
    struct timespec ts;
    ts.tv_sec = (time_t)(milliseconds / 1000);
    ts.tv_nsec = (long)((milliseconds % 1000) * 1000000);
    while (nanosleep(&ts, &ts) != 0 && errno == EINTR) {}
}

static CrValue net_connect_value(const char *address) {
    if (address && strncmp(address, "unix:", 5) == 0) {
        const char *path = address + 5;
        size_t plen = strlen(path);
        if (plen == 0 || plen >= sizeof(((struct sockaddr_un *)0)->sun_path))
            return cr_err(net_error_value("invalid unix socket path"));
        int fd = socket(AF_UNIX, SOCK_STREAM, 0);
        if (fd < 0) return cr_err(net_error_value("connection failed"));
        struct sockaddr_un addr;
        memset(&addr, 0, sizeof(addr));
        addr.sun_family = AF_UNIX;
        memcpy(addr.sun_path, path, plen + 1);
        if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
            close(fd);
            return cr_err(net_error_value("connection failed"));
        }
        struct timeval tv;
        tv.tv_sec = 0;
        tv.tv_usec = 10000;
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        return cr_ok(net_conn_value(fd));
    }
    char host[1024];
    char port[32];
    if (!net_split_endpoint(address, host, sizeof(host), port, sizeof(port)))
        return cr_err(net_error_value("endpoint must be host:port"));
    struct addrinfo hints;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    struct addrinfo *results = NULL;
    int lookup = getaddrinfo(host, port, &hints, &results);
    if (lookup != 0) return cr_err(net_error_value(gai_strerror(lookup)));
    int fd = -1;
    for (struct addrinfo *it = results; it; it = it->ai_next) {
        fd = socket(it->ai_family, it->ai_socktype, it->ai_protocol);
        if (fd < 0) continue;
        if (connect(fd, it->ai_addr, it->ai_addrlen) == 0) break;
        close(fd);
        fd = -1;
    }
    freeaddrinfo(results);
    if (fd < 0) return cr_err(net_error_value("connection failed"));
    return cr_ok(net_conn_value(fd));
}

static CrValue net_listen_value(const char *address) {
    char host[1024];
    char port[32];
    if (!net_split_endpoint(address, host, sizeof(host), port, sizeof(port)))
        return cr_err(net_error_value("endpoint must be host:port"));
    struct addrinfo hints;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_flags = AI_PASSIVE;
    struct addrinfo *results = NULL;
    int lookup = getaddrinfo(host, port, &hints, &results);
    if (lookup != 0) return cr_err(net_error_value(gai_strerror(lookup)));
    int fd = -1;
    for (struct addrinfo *it = results; it; it = it->ai_next) {
        fd = socket(it->ai_family, it->ai_socktype, it->ai_protocol);
        if (fd < 0) continue;
        int yes = 1;
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));
        if (bind(fd, it->ai_addr, it->ai_addrlen) == 0 && listen(fd, 16) == 0) break;
        close(fd);
        fd = -1;
    }
    freeaddrinfo(results);
    if (fd < 0) return cr_err(net_error_value("listen failed"));
    return cr_ok(net_listener_value(fd));
}

static int net_scope_allows(CrValue net, const char *host, const char *port) {
    if (net.tag != CR_OBJ || strcmp(net.u.obj->type, "Net") != 0) return 0;
    if (cr_obj_has_field(net, "__parent")) {
        CrValue parent = cr_field(net, "__parent");
        if (parent.tag == CR_OBJ && strcmp(parent.u.obj->type, "Net") == 0) {
            if (!net_scope_allows(parent, host, port)) return 0;
        }
    }
    if (!cr_obj_has_field(net, "__host")) return 1;
    CrValue exact_host = cr_field(net, "__host");
    if (exact_host.tag != CR_TEXT) return 1;
    CrValue exact_port = cr_field(net, "__port");
    if (strcmp(exact_host.u.str->data, host) != 0) return 0;
    long long want_port = exact_port.tag == CR_INT ? exact_port.u.i : -1;
    if (port == NULL || port[0] == '\0') return 0;
    long long got_port = 0;
    for (const char *p = port; *p; p++) {
        if (*p < '0' || *p > '9') return 0;
        if (got_port > 922337203685477580LL) return 0;
        got_port = got_port * 10 + (*p - '0');
    }
    return got_port == want_port;
}

static int net_endpoint_allowed(CrValue net, const char *address) {
    if (address && strncmp(address, "unix:", 5) == 0) {
        if (net.tag != CR_OBJ || strcmp(net.u.obj->type, "Net") != 0) return 0;
        if (cr_obj_has_field(net, "__parent")) {
            CrValue parent = cr_field(net, "__parent");
            if (parent.tag == CR_OBJ && strcmp(parent.u.obj->type, "Net") == 0) return 0;
        }
        return !cr_obj_has_field(net, "__host");
    }
    char host[1024];
    char port[32];
    if (!net_split_endpoint(address, host, sizeof(host), port, sizeof(port))) return 0;
    return net_scope_allows(net, host, port);
}
static int net_fd(CrValue receiver) {
    CrValue fd = cr_field(receiver, "fd");
    return fd.tag == CR_INT ? (int)fd.u.i : -1;
}

static CrValue net_conn_method(CrValue receiver, const char *name, CrValue *args, size_t argc) {
    int fd = net_fd(receiver);
    if (fd < 0) return cr_err(net_error_value("connection is closed"));
    if (strcmp(name, "close") == 0) {
        close(fd);
        CrValue *field = cr_field_ptr(&receiver, "fd");
        if (field) *field = cr_int(-1);
        return cr_unit();
    }
    if (strcmp(name, "write") == 0 || strcmp(name, "write_text") == 0) {
        CrValue data = arg_at(args, argc, 0);
        const unsigned char *bytes = NULL;
        size_t len = 0;
        if (data.tag == CR_BYTES) {
            bytes = data.u.bytes->data;
            len = data.u.bytes->len;
        } else if (data.tag == CR_TEXT) {
            bytes = (const unsigned char *)data.u.str->data;
            len = data.u.str->len;
        }
        if (!bytes) return cr_err(net_error_value("expected Text or Bytes"));
        size_t sent = 0;
        while (sent < len) {
            ssize_t n = send(fd, bytes + sent, len - sent, 0);
            if (n < 0) {
                if (errno == EINTR) continue;
                return cr_err(net_error_value(strerror(errno)));
            }
            sent += (size_t)n;
        }
        return cr_ok(cr_int((long long)sent));
    }
    if (strcmp(name, "read") == 0) {
        CrValue size_value = arg_at(args, argc, 0);
        size_t want = size_value.tag == CR_INT && size_value.u.i > 0
            ? (size_t)size_value.u.i : 4096;
        unsigned char *data = (unsigned char *)cr_alloc(want);
        ssize_t got;
        do {
            got = recv(fd, data, want, 0);
        } while (got < 0 && errno == EINTR);
        if (got < 0) {
            free(data);
            return cr_err(net_error_value(strerror(errno)));
        }
        CrValue out = cr_bytes(data, (size_t)got);
        free(data);
        return cr_ok(out);
    }
    if (strcmp(name, "read_text") == 0) {
        CrBuf buffer;
        buf_init(&buffer);
        char chunk[4096];
        for (;;) {
            ssize_t got = recv(fd, chunk, sizeof(chunk), 0);
            if (got < 0) {
                if (errno == EINTR) continue;
                free(buffer.data);
                return cr_err(net_error_value(strerror(errno)));
            }
            if (got == 0) break;
            buf_putn(&buffer, chunk, (size_t)got);
        }
        if (!utf8_valid_c((const unsigned char *)(buffer.data ? buffer.data : ""), buffer.len)) {
            free(buffer.data);
            return cr_err(net_error_value("invalid UTF-8"));
        }
        CrValue out = cr_text_len(buffer.data, buffer.len);
        free(buffer.data);
        return cr_ok(out);
    }
    return cr_err(net_error_value("connection method is not implemented"));
}

static CrValue net_listener_method(CrValue receiver, const char *name, CrValue *args, size_t argc) {
    (void)args;
    (void)argc;
    int fd = net_fd(receiver);
    if (strcmp(name, "close") == 0) {
        if (fd >= 0) close(fd);
        CrValue *field = cr_field_ptr(&receiver, "fd");
        if (field) *field = cr_int(-1);
        return cr_unit();
    }
    if (strcmp(name, "accept") == 0) {
        if (fd < 0) return cr_err(net_error_value("listener is closed"));
        int conn = accept(fd, NULL, NULL);
        if (conn < 0) return cr_err(net_error_value(strerror(errno)));
        return cr_ok(net_conn_value(conn));
    }
    return cr_err(net_error_value("listener method is not implemented"));
}

#define CR_TASK_POOL_WORKERS 4

typedef struct CrTask {
    pthread_t thread;
    CrValue closure;
    CrValue result;
    int started;
    int joined;
    int cancelled;
    int failed;
    int pooled;
    int done;
    struct CrTask *next;
} CrTask;

typedef struct CrTaskPool {
    pthread_mutex_t lock;
    pthread_cond_t work;
    pthread_cond_t done;
    CrTask *head;
    CrTask *tail;
    int workers;
    int idle;
    int stopping;
    int initialized;
} CrTaskPool;

static CrTaskPool cr_task_pool = {
    PTHREAD_MUTEX_INITIALIZER,
    PTHREAD_COND_INITIALIZER,
    PTHREAD_COND_INITIALIZER,
    NULL, NULL, 0, 0, 0, 0,
};

typedef struct CrScope {
    CrTask **tasks;
    size_t len;
    size_t cap;
} CrScope;


static CrValue task_error_value(const char *message) {
    const char *names[] = {"message"};
    CrValue values[] = {cr_text(message ? message : "task failed")};
    return cr_obj_new("TaskError", "Panic", 1, names, values);
}

static void cr_task_done(CrTask *task) {
    pthread_mutex_lock(&cr_task_pool.lock);
    task->done = 1;
    pthread_cond_broadcast(&cr_task_pool.done);
    pthread_mutex_unlock(&cr_task_pool.lock);
}

static void cr_execute_task(CrTask *task) {
#ifndef CR_FREESTANDING
    cr_task_error[0] = '\0';
    if (setjmp(cr_task_jmp) == 0) {
        cr_task_active = 1;
        task->result = cr_call_value(task->closure, NULL, 0);
        cr_task_active = 0;
    } else {
        task->failed = 1;
        task->result = task_error_value(cr_task_error[0] ? cr_task_error : "task panicked");
    }
#else
    task->result = cr_call_value(task->closure, NULL, 0);
#endif
}

static void *cr_task_thread(void *opaque) {
    CrTask *task = (CrTask *)opaque;
    cr_execute_task(task);
    cr_task_done(task);
    return NULL;
}

static void *cr_pool_worker(void *opaque) {
    (void)opaque;
    CrTaskPool *pool = &cr_task_pool;
    pthread_mutex_lock(&pool->lock);
    for (;;) {
        while (pool->head == NULL && !pool->stopping) {
            pthread_cond_wait(&pool->work, &pool->lock);
        }
        if (pool->stopping) break;
        CrTask *task = pool->head;
        pool->head = task->next;
        if (pool->head == NULL) pool->tail = NULL;
        pool->idle--;
        pthread_mutex_unlock(&pool->lock);
        cr_execute_task(task);
        cr_task_done(task);
        pthread_mutex_lock(&pool->lock);
        pool->idle++;
    }
    pthread_mutex_unlock(&pool->lock);
    return NULL;
}

static void cr_pool_init(void) {
    CrTaskPool *pool = &cr_task_pool;
    pthread_mutex_lock(&pool->lock);
    if (pool->initialized) {
        pthread_mutex_unlock(&pool->lock);
        return;
    }
    pool->initialized = 1;
#ifndef CR_FREESTANDING
    for (int i = 0; i < CR_TASK_POOL_WORKERS; i++) {
        pthread_t worker;
        if (pthread_create(&worker, NULL, cr_pool_worker, NULL) == 0) {
            pool->workers++;
            pool->idle++;
        }
    }
#endif
    pthread_mutex_unlock(&pool->lock);
}

static CrTask *cr_task_start(CrValue closure) {
    CrTask *task = (CrTask *)calloc(1, sizeof(CrTask));
    if (!task) cr_fail("R0005", "out of memory");
    task->closure = closure;
    task->result = cr_unit();
    CrTaskPool *pool = &cr_task_pool;
    pthread_mutex_lock(&pool->lock);
    if (pool->workers > 0 && pool->idle > 0) {
        task->started = 1;
        task->pooled = 1;
        pool->idle--;
        if (pool->tail == NULL) {
            pool->head = task;
        } else {
            pool->tail->next = task;
        }
        pool->tail = task;
        pthread_cond_signal(&pool->work);
        pthread_mutex_unlock(&pool->lock);
        return task;
    }
    pthread_mutex_unlock(&pool->lock);
    if (pthread_create(&task->thread, NULL, cr_task_thread, task) != 0) {
        task->failed = 1;
        task->result = task_error_value("cannot start task thread");
        task->done = 1;
    } else {
        task->started = 1;
    }
    return task;
}

static CrValue cr_task_value(CrTask *task) {
    CrValue v = cr_unit();
    v.tag = CR_TASK;
    v.u.task = task;
    return v;
}

static CrValue cr_task_join(CrTask *task) {
    if (!task) return cr_err(task_error_value("task is missing"));
    if (task->started && !task->joined) {
        if (task->pooled) {
            pthread_mutex_lock(&cr_task_pool.lock);
            while (!task->done) pthread_cond_wait(&cr_task_pool.done, &cr_task_pool.lock);
            pthread_mutex_unlock(&cr_task_pool.lock);
        } else {
            pthread_join(task->thread, NULL);
        }
        task->joined = 1;
    }
    if (task->failed) return cr_err(task_error_value("task thread failed"));
    return cr_ok(task->result);
}

static CrScope *cr_scope_new(void) {
    CrScope *scope = (CrScope *)calloc(1, sizeof(CrScope));
    if (!scope) cr_fail("R0005", "out of memory");
    return scope;
}

static void cr_scope_add(CrScope *scope, CrTask *task) {
    if (!scope || !task) return;
    if (scope->len == scope->cap) {
        scope->cap = scope->cap ? scope->cap * 2 : 8;
        scope->tasks = (CrTask **)realloc(scope->tasks, sizeof(CrTask *) * scope->cap);
        if (!scope->tasks) cr_fail("R0005", "out of memory");
    }
    scope->tasks[scope->len++] = task;
}

static void cr_scope_join(CrScope *scope) {
    if (!scope) return;
    for (size_t i = 0; i < scope->len; i++) {
        CrValue ignored = cr_task_join(scope->tasks[i]);
        (void)ignored;
    }
}

static CrScope *cr_scope_from(CrValue value) {
    CrValue field = cr_field(value, "__scope");
    return field.tag == CR_INT ? (CrScope *)(intptr_t)field.u.i : NULL;
}

static CrTask *cr_task_from(CrValue value) {
    if (value.tag == CR_TASK) return value.u.task;
    CrValue field = cr_field(value, "__task");
    return field.tag == CR_INT ? (CrTask *)(intptr_t)field.u.i : NULL;
}


/* ------------------------------------------------------------- hash maps */

static uint64_t map_mix(uint64_t x) {
    x ^= x >> 30;
    x *= UINT64_C(0xbf58476d1ce4e5b9);
    x ^= x >> 27;
    x *= UINT64_C(0x94d049bb133111eb);
    x ^= x >> 31;
    return x;
}

static uint64_t map_hash_text(CrStr *str) {
    if (str->hash_cache) return str->hash_cache;
    uint64_t h = UINT64_C(1469598103934665603);
    for (size_t i = 0; i < str->len; i++) {
        h ^= (unsigned char)str->data[i];
        h *= UINT64_C(1099511628211);
    }
    uint64_t mixed = map_mix(h ^ str->len);
    str->hash_cache = mixed ? mixed : 1;
    return mixed;
}

static uint64_t map_hash_value(CrValue v) {
    switch (v.tag) {
        case CR_UNIT: return UINT64_C(0x9e3779b97f4a7c15);
        case CR_BOOL: return map_mix((uint64_t)v.u.b + 1);
        case CR_INT: return map_mix((uint64_t)v.u.i);
        case CR_CHAR: return map_mix((uint64_t)v.u.c);
        case CR_FLOAT: {
            double f = v.u.f == 0.0 ? 0.0 : v.u.f;
            uint64_t bits;
            memcpy(&bits, &f, sizeof(bits));
            return map_mix(bits);
        }
        case CR_TEXT: return map_hash_text(v.u.str);
        case CR_BYTES: {
            uint64_t h = UINT64_C(1469598103934665603);
            for (size_t i = 0; i < v.u.bytes->len; i++) {
                h ^= v.u.bytes->data[i];
                h *= UINT64_C(1099511628211);
            }
            return map_mix(h ^ v.u.bytes->len);
        }
        case CR_TUPLE: {
            uint64_t h = UINT64_C(0x517cc1b727220a95) ^ v.u.tuple->len;
            for (size_t i = 0; i < v.u.tuple->len; i++) h = map_mix(h ^ map_hash_value(v.u.tuple->items[i]));
            return h;
        }
        case CR_SEQ: {
            uint64_t h = UINT64_C(0x517cc1b727220a95) ^ v.u.seq->len;
            for (size_t i = 0; i < v.u.seq->len; i++) h = map_mix(h ^ map_hash_value(v.u.seq->items[i]));
            return h;
        }
        case CR_OBJ: {
            uint64_t h = UINT64_C(1469598103934665603) ^ v.u.obj->len;
            for (const unsigned char *p = (const unsigned char *)v.u.obj->type; *p; p++) h = (h ^ *p) * UINT64_C(1099511628211);
            for (const unsigned char *p = (const unsigned char *)v.u.obj->variant; *p; p++) h = (h ^ *p) * UINT64_C(1099511628211);
            for (size_t i = 0; i < v.u.obj->len; i++) h = map_mix(h ^ map_hash_value(v.u.obj->fields[i]));
            return h;
        }
        default:
            return map_mix((uint64_t)v.tag);
    }
}

static size_t map_slot(CrMap *m, CrValue key, int *found) {
    size_t mask = m->cap - 1;
    int text_mode = m->mode == 2 && key.tag == CR_TEXT;
    size_t i = (size_t)(text_mode ? map_hash_text(key.u.str) : map_hash_value(key)) & mask;
    size_t first_tomb = SIZE_MAX;
    for (;;) {
        unsigned char state = m->states[i];
        if (state == 0) {
            *found = 0;
            return first_tomb != SIZE_MAX ? first_tomb : i;
        }
        if (state == 1) {
            int equal = 0;
            if (text_mode) {
                CrValue other = m->keys[i];
                equal = other.tag == CR_TEXT && (other.u.str == key.u.str || text_cmp(other.u.str, key.u.str) == 0);
            } else {
                equal = cr_equal(m->keys[i], key);
            }
            if (equal) {
                *found = 1;
                return i;
            }
        }
        if (state == 2 && first_tomb == SIZE_MAX) first_tomb = i;
        i = (i + 1) & mask;
    }
}

static void map_alloc(CrMap *m, size_t cap) {
    m->cap = cap;
    m->keys = (CrValue *)cr_alloc(sizeof(CrValue) * cap);
    m->values = m->mode == 2 ? NULL : (CrValue *)cr_alloc(sizeof(CrValue) * cap);
    m->tvalues = m->mode == 2 ? (long long *)cr_alloc(sizeof(long long) * cap) : NULL;
    m->states = (unsigned char *)cr_alloc(cap);
    m->order = (size_t *)cr_alloc(sizeof(size_t) * cap);
    memset(m->states, 0, cap);
    m->used = 0;
    m->order_len = 0;
}

static void map_grow(CrMap *m, size_t cap) {
    CrMap old = *m;
    map_alloc(m, cap);
    m->len = 0;
    for (size_t k = 0; k < old.order_len; k++) {
        size_t i = old.order[k];
        if (i >= old.cap || old.states[i] != 1) continue;
        int found = 0;
        size_t slot = map_slot(m, old.keys[i], &found);
        m->keys[slot] = old.keys[i];
        if (m->mode == 2) m->tvalues[slot] = old.tvalues[i];
        else m->values[slot] = old.values[i];
        m->states[slot] = 1;
        m->order[m->order_len++] = slot;
        m->used++;
        m->len++;
    }
    free(old.keys);
    free(old.values);
    free(old.tvalues);
    free(old.states);
    free(old.order);
}

static void map_ensure(CrMap *m, size_t extra) {
    if (m->cap == 0) map_grow(m, 8);
    if ((m->used + extra) * 4 >= m->cap * 3) {
        size_t cap = m->cap;
        while ((m->len + extra) * 10 >= cap * 7) cap *= 2;
        map_grow(m, cap);
    }
}

static int map_put(CrMap *m, CrValue key, CrValue value, CrValue *old) {
    map_ensure(m, 1);
    int found = 0;
    size_t slot = map_slot(m, key, &found);
    if (found) {
        if (old) *old = m->values[slot];
        m->values[slot] = value;
        return 1;
    }
    if (m->states[slot] != 2) m->used++;
    m->keys[slot] = key;
    m->values[slot] = value;
    m->states[slot] = 1;
    m->order[m->order_len++] = slot;
    m->len++;
    return 0;
}

static int map_get(CrMap *m, CrValue key, CrValue *out) {
    if (m->cap == 0) return 0;
    int found = 0;
    size_t slot = map_slot(m, key, &found);
    if (!found) return 0;
    if (out) *out = m->values[slot];
    return 1;
}

static int map_remove(CrMap *m, CrValue key, CrValue *old) {
    if (m->cap == 0) return 0;
    int found = 0;
    size_t slot = map_slot(m, key, &found);
    if (!found) return 0;
    if (old) *old = m->values[slot];
    m->states[slot] = 2;
    for (size_t k = 0; k < m->order_len; k++) {
        if (m->order[k] == slot) {
            memmove(&m->order[k], &m->order[k + 1], sizeof(size_t) * (m->order_len - k - 1));
            m->order_len--;
            break;
        }
    }
    m->len--;
    return 1;
}

CrValue cr_i64map_new(void) {
    CrValue v = cr_map_new();
    v.u.map->mode = 1;
    return v;
}

CrValue cr_i64map_with_capacity(size_t count) {
    CrValue v = cr_i64map_new();
    size_t cap = 16;
    while (cap < count * 2) cap *= 2;
    i64map_alloc(v.u.map, cap);
    return v;
}

CrValue cr_text_i64map_new(void) {
    CrValue v = cr_map_new();
    v.u.map->mode = 2;
    map_alloc(v.u.map, 1024);
    return v;
}

CrValue cr_text_i64map_with_capacity(size_t count) {
    CrValue v = cr_text_i64map_new();
    size_t cap = 16;
    while (cap < count * 2) cap *= 2;
    map_alloc(v.u.map, cap);
    return v;
}

static size_t i64map_hash(long long key) {
    return (size_t)((uint64_t)key * UINT64_C(0x9e3779b97f4a7c15));
}

static size_t i64map_slot(CrMap *m, long long key, int *found) {
    size_t mask = m->icap - 1;
    size_t i = i64map_hash(key) & mask;
    size_t first_tomb = SIZE_MAX;
    for (;;) {
        unsigned char state = m->istates[i];
        if (state == 0) {
            *found = 0;
            return first_tomb != SIZE_MAX ? first_tomb : i;
        }
        if (state == 1 && m->ikeys[i] == key) {
            *found = 1;
            return i;
        }
        if (state == 2 && first_tomb == SIZE_MAX) first_tomb = i;
        i = (i + 1) & mask;
    }
}

static void i64map_alloc(CrMap *m, size_t cap) {
    m->icap = cap;
    m->iused = 0;
    m->ikeys = (long long *)cr_alloc(sizeof(long long) * cap);
    m->ivalues = (long long *)cr_alloc(sizeof(long long) * cap);
    m->istates = (unsigned char *)cr_alloc(cap);
    memset(m->istates, 0, cap);
}

static void i64map_grow(CrMap *m, size_t cap) {
    CrMap old = *m;
    i64map_alloc(m, cap);
    m->len = 0;
    for (size_t i = 0; i < old.icap; i++) {
        if (old.istates[i] != 1) continue;
        int found = 0;
        size_t slot = i64map_slot(m, old.ikeys[i], &found);
        m->ikeys[slot] = old.ikeys[i];
        m->ivalues[slot] = old.ivalues[i];
        m->istates[slot] = 1;
        m->iused++;
        m->len++;
    }
    free(old.ikeys);
    free(old.ivalues);
    free(old.istates);
}

static void i64map_ensure(CrMap *m) {
    if (m->icap == 0) i64map_grow(m, 16);
    if ((m->iused + 1) * 4 >= m->icap * 3) i64map_grow(m, m->icap * 2);
}

static int i64map_put(CrMap *m, long long key, long long value, long long *old) {
    i64map_ensure(m);
    int found = 0;
    size_t slot = i64map_slot(m, key, &found);
    if (found) {
        if (old) *old = m->ivalues[slot];
        m->ivalues[slot] = value;
        return 1;
    }
    if (m->istates[slot] != 2) m->iused++;
    m->ikeys[slot] = key;
    m->ivalues[slot] = value;
    m->istates[slot] = 1;
    m->len++;
    return 0;
}

static int i64map_get(CrMap *m, long long key, long long *out) {
    if (m->icap == 0) return 0;
    int found = 0;
    size_t slot = i64map_slot(m, key, &found);
    if (!found) return 0;
    if (out) *out = m->ivalues[slot];
    return 1;
}

int cr_get_try(CrValue recv, CrValue index, CrValue *out) {
    if (recv.tag == CR_MAP) {
        return cr_map_get_value(recv, index, out);
    }
    if (index.tag != CR_INT || index.u.i < 0) return 0;
    size_t at = (size_t)index.u.i;
    if (recv.tag == CR_SEQ) {
        CrSeq *seq = recv.u.seq;
        if (at >= seq->len) return 0;
        *out = seq->mode ? seq_item(seq, at) : seq->items[at];
        return 1;
    }
    if (recv.tag == CR_SLICE) {
        if (at >= recv.u.slice.len) return 0;
        *out = recv.u.slice.items[at];
        return 1;
    }
    if (recv.tag == CR_BYTES) {
        if (at >= recv.u.bytes->len) return 0;
        *out = cr_int(recv.u.bytes->data[at]);
        return 1;
    }
    if (recv.tag == CR_TUPLE) {
        if (at >= recv.u.tuple->len) return 0;
        *out = recv.u.tuple->items[at];
        return 1;
    }
    return 0;
}

int cr_map_get_value(CrValue map, CrValue key, CrValue *out) {
    if (map.tag != CR_MAP) return 0;
    CrMap *m = map.u.map;
    if (m->mode == 1) {
        if (key.tag != CR_INT) return 0;
        long long value = 0;
        if (!i64map_get(m, key.u.i, &value)) return 0;
        *out = cr_int(value);
        return 1;
    }
    if (m->mode == 2) {
        if (key.tag != CR_TEXT || m->cap == 0) return 0;
        int found = 0;
        size_t slot = map_slot(m, key, &found);
        if (!found) return 0;
        *out = cr_int(m->tvalues[slot]);
        return 1;
    }
    return map_get(m, key, out);
}

int cr_map_insert_value(CrValue map, CrValue key, CrValue value, CrValue *old) {
    if (map.tag != CR_MAP) return 0;
    CrMap *m = map.u.map;
    if (m->mode == 1) return 0;
    if (m->mode == 2) {
        if (key.tag != CR_TEXT || value.tag != CR_INT) return 0;
        map_ensure(m, 1);
        int found = 0;
        size_t slot = map_slot(m, key, &found);
        if (found) {
            if (old) *old = cr_int(m->tvalues[slot]);
            m->tvalues[slot] = value.u.i;
            return 1;
        }
        if (m->states[slot] != 2) m->used++;
        m->keys[slot] = key;
        m->tvalues[slot] = value.u.i;
        m->states[slot] = 1;
        m->order[m->order_len++] = slot;
        m->len++;
        return 0;
    }
    return map_put(m, key, value, old);
}

int cr_map_i64_get(CrMap *map, long long key, long long *out) {
    if (map->mode) return i64map_get(map, key, out);
    CrValue value;
    if (!map_get(map, cr_int(key), &value) || value.tag != CR_INT) return 0;
    *out = value.u.i;
    return 1;
}

void cr_map_i64_insert(CrMap *map, long long key, long long value) {
    if (map->mode) {
        i64map_put(map, key, value, NULL);
        return;
    }
    map_put(map, cr_int(key), cr_int(value), NULL);
}

long long cr_i64map_add_value(CrMap *m, long long key, long long base, long long delta) {
    if (!m->mode) return cr_map_add_text_i64(m, cr_int(key), base, delta);
    i64map_ensure(m);
    int found = 0;
    size_t slot = i64map_slot(m, key, &found);
    if (found) {
        long long old = m->ivalues[slot];
        m->ivalues[slot] = old + delta;
        return old;
    }
    if (m->istates[slot] != 2) m->iused++;
    m->ikeys[slot] = key;
    m->ivalues[slot] = base + delta;
    m->istates[slot] = 1;
    m->len++;
    return base;
}

long long cr_map_add_text_i64(CrMap *m, CrValue key, long long base, long long delta) {
    if (m->mode == 1) {
        if (key.tag != CR_INT) return base;
        return cr_i64map_add_value(m, key.u.i, base, delta);
    }
    if (m->mode == 2) {
        if (key.tag != CR_TEXT) return base;
        map_ensure(m, 1);
        int found = 0;
        size_t slot = map_slot(m, key, &found);
        if (found) {
            long long old = m->tvalues[slot];
            m->tvalues[slot] = old + delta;
            return old;
        }
        if (m->states[slot] != 2) m->used++;
        m->keys[slot] = key;
        m->tvalues[slot] = base + delta;
        m->states[slot] = 1;
        m->order[m->order_len++] = slot;
        m->len++;
        return base;
    }
    map_ensure(m, 1);
    int found = 0;
    size_t slot = map_slot(m, key, &found);
    if (found) {
        long long old = m->values[slot].tag == CR_INT ? m->values[slot].u.i : base;
        m->values[slot] = cr_int(old + delta);
        return old;
    }
    if (m->states[slot] != 2) m->used++;
    m->keys[slot] = key;
    m->values[slot] = cr_int(base + delta);
    m->states[slot] = 1;
    m->order[m->order_len++] = slot;
    m->len++;
    return base;
}

typedef struct {
    const char *type;
    const char *name;
    CrMethodFn fn;
} CrMethodEntry;

static CrMethodEntry cr_methods[256];
static size_t cr_method_count = 0;

void cr_register_method(const char *type, const char *name, CrMethodFn fn) {
    if (cr_method_count < sizeof(cr_methods) / sizeof(cr_methods[0])) {
        cr_methods[cr_method_count].type = type;
        cr_methods[cr_method_count].name = name;
        cr_methods[cr_method_count].fn = fn;
        cr_method_count++;
    }
}

static int cr_int_type_bounds(const char *type, int *is_signed, int *bits) {
    struct { const char *name; int bits; int is_signed; } table[] = {
        {"i8", 8, 1}, {"i16", 16, 1}, {"i32", 32, 1}, {"i64", 64, 1},
        {"isize", 64, 1}, {"u8", 8, 0}, {"u16", 16, 0}, {"u32", 32, 0},
        {"u64", 64, 0}, {"usize", 64, 0}, {"char", 32, 0},
    };
    for (size_t i = 0; i < sizeof(table) / sizeof(table[0]); i++) {
        if (strcmp(type, table[i].name) == 0) {
            *is_signed = table[i].is_signed;
            *bits = table[i].bits;
            return 1;
        }
    }
    return 0;
}

static unsigned long long cr_int_width_mask(int bits) {
    if (bits >= 64) return ~0ULL;
    return (1ULL << bits) - 1ULL;
}

static CrValue cr_int_from_bits(unsigned long long bitsval, int is_signed, int bits) {
    unsigned long long mask = cr_int_width_mask(bits);
    bitsval &= mask;
    if (is_signed && bits < 64 && (bitsval & (1ULL << (bits - 1)))) bitsval |= ~mask;
    return cr_int((long long)bitsval);
}

CrValue cr_int_arith_typed(CrValue receiver, const char *name, CrValue rhs, const char *type) {
    if (receiver.tag != CR_INT || rhs.tag != CR_INT) cr_fail("R0007", "integer arithmetic method requires two integers");
    int is_signed = 1;
    int bits = 64;
    if (!cr_int_type_bounds(type, &is_signed, &bits)) cr_fail("R0007", "unknown integer type for arithmetic method");
    int is_checked = strncmp(name, "checked_", 8) == 0;
    int is_wrapping = strncmp(name, "wrapping_", 9) == 0;
    int is_saturating = strncmp(name, "saturating_", 11) == 0;
    unsigned long long mask = cr_int_width_mask(bits);
    unsigned long long ua = ((unsigned long long)receiver.u.i) & mask;
    unsigned long long ub = ((unsigned long long)rhs.u.i) & mask;
    if (is_signed && bits < 64) {
        if (ua & (1ULL << (bits - 1))) ua |= ~mask;
        if (ub & (1ULL << (bits - 1))) ub |= ~mask;
    }
    long long lo = 0;
    long long hi = 0;
    unsigned long long uhi = mask;
    if (is_signed) {
        lo = bits >= 64 ? (-9223372036854775807LL - 1) : -(1LL << (bits - 1));
        hi = bits >= 64 ? 9223372036854775807LL : ((1LL << (bits - 1)) - 1);
    }
    int is_add = strstr(name, "_add") != NULL;
    int is_sub = strstr(name, "_sub") != NULL;
    int is_mul = strstr(name, "_mul") != NULL;
    int is_div = strstr(name, "_div") != NULL;
    long long sres = 0;
    unsigned long long ures = 0;
    int overflow = 0;
    int div_zero = 0;
    int div_min_overflow = 0;
    if (is_signed) {
        long long a = (long long)ua;
        long long b = (long long)ub;
        if (is_add) {
            if (__builtin_add_overflow(a, b, &sres)) overflow = 1;
        } else if (is_sub) {
            if (__builtin_sub_overflow(a, b, &sres)) overflow = 1;
        } else if (is_mul) {
            if (__builtin_mul_overflow(a, b, &sres)) overflow = 1;
        } else if (is_div) {
            if (b == 0) {
                div_zero = 1;
            } else if (a == (-9223372036854775807LL - 1) && b == -1) {
                div_min_overflow = 1;
                sres = a;
            } else {
                sres = a / b;
            }
        } else {
            cr_fail("R0007", "unknown integer arithmetic method");
        }
    } else {
        unsigned long long a = ua;
        unsigned long long b = ub;
        if (is_add) {
            ures = a + b;
            if (ures < a) overflow = 1;
        } else if (is_sub) {
            if (a < b) overflow = 1;
            ures = a - b;
        } else if (is_mul) {
            if (__builtin_mul_overflow(a, b, &ures)) overflow = 1;
        } else if (is_div) {
            if (b == 0) {
                div_zero = 1;
            } else {
                ures = a / b;
            }
        } else {
            cr_fail("R0007", "unknown integer arithmetic method");
        }
    }
    if (div_zero) {
        if (is_checked) return cr_none();
        cr_fail("R0003", "division by zero");
    }
    int fits = 1;
    if (is_signed) {
        if (overflow || div_min_overflow || sres < lo || sres > hi) fits = 0;
    } else if (overflow || ures > uhi) {
        fits = 0;
    }
    if (is_checked) {
        if (!fits) return cr_none();
        if (is_signed) return cr_some(cr_int_from_bits((unsigned long long)sres, 1, bits));
        return cr_some(cr_int_from_bits(ures, 0, bits));
    }
    if (is_wrapping) {
        if (is_signed) {
            if (is_div && div_min_overflow) return cr_int_from_bits((unsigned long long)lo, 1, bits);
            return cr_int_from_bits((unsigned long long)sres, 1, bits);
        }
        return cr_int_from_bits(ures, 0, bits);
    }
    if (is_saturating) {
        if (is_signed) {
            if (is_div && div_min_overflow) return cr_int(hi);
            if (overflow) {
                if (is_add) sres = ((long long)ub >= 0) ? hi : lo;
                else if (is_sub) sres = ((long long)ub < 0) ? hi : lo;
                else if (is_mul) sres = (((long long)ua < 0) == ((long long)ub < 0)) ? hi : lo;
                else sres = hi;
            }
            if (sres < lo) sres = lo;
            if (sres > hi) sres = hi;
            return cr_int_from_bits((unsigned long long)sres, 1, bits);
        }
        if (is_sub && ua < ub) return cr_int_from_bits(0, 0, bits);
        if (overflow || ures > uhi) ures = uhi;
        return cr_int_from_bits(ures, 0, bits);
    }
    cr_fail("R0007", "unsupported integer arithmetic method");
    return cr_unit();
}

CrValue cr_call_method(CrValue receiver, const char *name, CrValue *args, size_t argc) {
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Fs") == 0) {
        CrValue root_value = cr_field(receiver, "__root");
        const char *root = root_value.tag == CR_TEXT ? root_value.u.str->data : ".";
        if (strcmp(name, "scope") == 0) {
            CrValue path_value = arg_at(args, argc, 0);
            const char *path = path_value.tag == CR_TEXT ? path_value.u.str->data : "";
            char joined[4096];
            if (!fs_join(joined, sizeof(joined), root, path)) return cr_err(io_error_value("scope escapes parent capability"));
            return cr_ok(cr_fs_value(joined));
        }
        if (strcmp(name, "read_text") == 0) {
            CrValue path_value = arg_at(args, argc, 0);
            const char *path = path_value.tag == CR_TEXT ? path_value.u.str->data : "";
            char joined[4096];
            if (!fs_join(joined, sizeof(joined), root, path)) return cr_err(io_error_value("path escapes the filesystem capability scope"));
            FILE *f = fopen(joined, "rb");
            if (!f) {
                char msg[512];
                snprintf(msg, sizeof(msg), "no such file: %s", path);
                return cr_err(io_error_value(msg));
            }
            fseek(f, 0, SEEK_END);
            long size = ftell(f);
            if (size < 0) size = 0;
            fseek(f, 0, SEEK_SET);
            char *data = (char *)cr_alloc((size_t)size + 1);
            size_t got = fread(data, 1, (size_t)size, f);
            fclose(f);
            data[got] = '\0';
            if (!utf8_valid_c((const unsigned char *)data, got)) return cr_err(io_error_value("invalid UTF-8"));
            return cr_ok(cr_text_owned(data, got));
        }
        if (strcmp(name, "read_bytes") == 0) {
            CrValue path_value = arg_at(args, argc, 0);
            const char *path = path_value.tag == CR_TEXT ? path_value.u.str->data : "";
            char joined[4096];
            if (!fs_join(joined, sizeof(joined), root, path)) return cr_err(io_error_value("path escapes the filesystem capability scope"));
            FILE *f = fopen(joined, "rb");
            if (!f) {
                char msg[512];
                snprintf(msg, sizeof(msg), "no such file: %s", path);
                return cr_err(io_error_value(msg));
            }
            fseek(f, 0, SEEK_END);
            long size = ftell(f);
            if (size < 0) size = 0;
            fseek(f, 0, SEEK_SET);
            unsigned char *data = (unsigned char *)cr_alloc((size_t)size + 1);
            size_t got = fread(data, 1, (size_t)size, f);
            fclose(f);
            return cr_ok(cr_bytes(data, got));
        }
        if (strcmp(name, "open") == 0) {
            CrValue path_value = arg_at(args, argc, 0);
            const char *path = path_value.tag == CR_TEXT ? path_value.u.str->data : "";
            char joined[4096];
            if (!fs_join(joined, sizeof(joined), root, path)) return cr_err(io_error_value("path escapes the filesystem capability scope"));
            const char *fnames[] = {"__path"};
            CrValue ffields[] = {cr_text(joined)};
            return cr_ok(cr_obj_new("File", "", 1, fnames, ffields));
        }
        if (strcmp(name, "append_text") == 0) {
            CrValue path_value = arg_at(args, argc, 0);
            CrValue data_value = arg_at(args, argc, 1);
            const char *path = path_value.tag == CR_TEXT ? path_value.u.str->data : "";
            char joined[4096];
            if (!fs_join(joined, sizeof(joined), root, path)) return cr_err(io_error_value("path escapes the filesystem capability scope"));
            FILE *f = fopen(joined, "ab");
            if (!f) return cr_err(io_error_value("cannot append file"));
            if (data_value.tag == CR_TEXT) {
                fwrite(data_value.u.str->data, 1, data_value.u.str->len, f);
            } else if (data_value.tag == CR_BYTES) {
                fwrite(data_value.u.bytes->data, 1, data_value.u.bytes->len, f);
            }
            fclose(f);
            return cr_ok(cr_unit());
        }
        if (strcmp(name, "write_text") == 0) {
            CrValue path_value = arg_at(args, argc, 0);
            CrValue data_value = arg_at(args, argc, 1);
            const char *path = path_value.tag == CR_TEXT ? path_value.u.str->data : "";
            char joined[4096];
            if (!fs_join(joined, sizeof(joined), root, path)) return cr_err(io_error_value("path escapes the filesystem capability scope"));
            FILE *f = fopen(joined, "wb");
            if (!f) return cr_err(io_error_value("cannot write file"));
            if (data_value.tag == CR_TEXT) {
                fwrite(data_value.u.str->data, 1, data_value.u.str->len, f);
            } else if (data_value.tag == CR_BYTES) {
                fwrite(data_value.u.bytes->data, 1, data_value.u.bytes->len, f);
            } else {
                fclose(f);
                return cr_err(io_error_value("expected Text or Bytes"));
            }
            fclose(f);
            return cr_ok(cr_unit());
        }
        return cr_err(io_error_value("filesystem method is not implemented"));
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "File") == 0) {
        CrValue path_value = cr_field(receiver, "__path");
        const char *path = path_value.tag == CR_TEXT ? path_value.u.str->data : "";
        int has_fake = 0;
        if (receiver.u.obj->names != NULL) {
            for (size_t fi = 0; fi < receiver.u.obj->len; fi++) {
                if (receiver.u.obj->names[fi] != NULL && strcmp(receiver.u.obj->names[fi], "__fake") == 0) {
                    has_fake = 1;
                    break;
                }
            }
        }
        CrValue fake_flag = has_fake ? cr_field(receiver, "__fake") : cr_bool(0);
        if (fake_flag.tag == CR_BOOL && fake_flag.u.b) {
            CrValue fake_text = cr_field(receiver, "__fake_text");
            size_t fake_len = fake_text.tag == CR_TEXT ? fake_text.u.str->len : 0;
            if (strcmp(name, "size") == 0) return cr_ok(cr_int((long long)fake_len));
            if (strcmp(name, "map_readonly") == 0) {
                const unsigned char *bytes = fake_text.tag == CR_TEXT ? (const unsigned char *)fake_text.u.str->data : (const unsigned char *)"";
                CrValue payload = cr_bytes(bytes, fake_len);
                const char *mnames[] = {"__data", "len"};
                CrValue mfields[] = {payload, cr_int((long long)fake_len)};
                return cr_ok(cr_obj_new("Mapping", "", 2, mnames, mfields));
            }
            return cr_err(io_error_value("fake file method is not implemented"));
        }
        if (strcmp(name, "size") == 0) {
            FILE *f = fopen(path, "rb");
            if (!f) return cr_err(io_error_value("cannot open file"));
            fseek(f, 0, SEEK_END);
            long size = ftell(f);
            fclose(f);
            if (size < 0) size = 0;
            return cr_ok(cr_int((long long)size));
        }
        if (strcmp(name, "map_readonly") == 0) {
            FILE *f = fopen(path, "rb");
            if (!f) return cr_err(io_error_value("cannot map file"));
            fseek(f, 0, SEEK_END);
            long size = ftell(f);
            if (size < 0) size = 0;
            fseek(f, 0, SEEK_SET);
            unsigned char *data = (unsigned char *)cr_alloc((size_t)size + 1);
            size_t got = fread(data, 1, (size_t)size, f);
            fclose(f);
            CrValue payload = cr_bytes(data, got);
            const char *mnames[] = {"__data", "len"};
            CrValue mfields[] = {payload, cr_int((long long)got)};
            return cr_ok(cr_obj_new("Mapping", "", 2, mnames, mfields));
        }
        return cr_err(io_error_value("file method is not implemented"));
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Mapping") == 0) {
        if (strcmp(name, "len") == 0) return cr_int((long long)cr_to_i64(cr_field(receiver, "len")));
        if (strcmp(name, "view") == 0) {
            CrValue data = cr_field(receiver, "__data");
            if (data.tag == CR_BYTES) return cr_bytes_view(data.u.bytes->data, data.u.bytes->len);
            return cr_bytes_view(NULL, 0);
        }
        return cr_err(io_error_value("mapping method is not implemented"));
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Gpu") == 0) {
        if (strcmp(name, "available") == 0) return cr_bool(0);
        if (strcmp(name, "scope") == 0) return cr_ok(receiver);
        cr_fail("R0007", "Gpu.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Net") == 0) {
        if (strcmp(name, "scope") == 0) {
            CrValue host_value = arg_at(args, argc, 0);
            CrValue port_value = arg_at(args, argc, 1);
            const char *host = host_value.tag == CR_TEXT ? host_value.u.str->data : "";
            long long port = cr_to_i64(port_value);
            if (host[0] == '\0' || port <= 0 || port > 65535) return cr_err(net_error_value("invalid network scope"));
            char port_text[32];
            snprintf(port_text, sizeof(port_text), "%lld", port);
            if (!net_scope_allows(receiver, host, port_text)) return cr_err(net_error_value("network scope cannot widen parent capability"));
            CrValue parent = receiver;
            CrValue scope_host = cr_text(host);
            CrValue scope_port = cr_int(port);
            const char *names[] = {"__host", "__port", "__parent"};
            CrValue fields[] = {scope_host, scope_port, parent};
            CrValue scoped = cr_obj_new("Net", "", 3, names, fields);
            return cr_ok(scoped);
        }
        if (strcmp(name, "connect") == 0) {
            CrValue address = arg_at(args, argc, 0);
            const char *text = address.tag == CR_TEXT ? address.u.str->data : "";
            if (!net_endpoint_allowed(receiver, text)) return cr_err(net_error_value("destination outside network capability scope"));
            return net_connect_value(text);
        }
        if (strcmp(name, "listen") == 0) {
            CrValue address = arg_at(args, argc, 0);
            const char *text = address.tag == CR_TEXT ? address.u.str->data : "";
            if (!net_endpoint_allowed(receiver, text)) return cr_err(net_error_value("destination outside network capability scope"));
            return net_listen_value(text);
        }
        return cr_err(net_error_value("network method is not implemented"));
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Conn") == 0)
        return net_conn_method(receiver, name, args, argc);
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Listener") == 0)
        return net_listener_method(receiver, name, args, argc);
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Clock") == 0) {
        struct timespec ts;
        if (strcmp(name, "now") == 0) {
            if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) cr_fail("R0007", "clock unavailable");
            unsigned long long nanos = (unsigned long long)ts.tv_sec * 1000000000ULL + (unsigned long long)ts.tv_nsec;
            return cr_instant_value(nanos);
        }
        if (strcmp(name, "sleep") == 0) {
            CrValue duration = arg_at(args, argc, 0);
            if (duration.tag == CR_OBJ && duration.u.obj->len) {
                CrValue nanos_value = duration.u.obj->fields[0];
                if (nanos_value.tag == CR_INT && nanos_value.u.i > 0) {
                    ts.tv_sec = (time_t)(nanos_value.u.i / 1000000000LL);
                    ts.tv_nsec = (long)(nanos_value.u.i % 1000000000LL);
                    nanosleep(&ts, NULL);
                }
            }
            return cr_unit();
        }
        cr_fail("R0007", "Clock.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Rng") == 0) {
        CrValue *state = cr_field_ptr(&receiver, "state");
        unsigned long long value = (unsigned long long)(state ? state->u.i : 1);
        value ^= value << 13;
        value ^= value >> 7;
        value ^= value << 17;
        if (state) state->u.i = (long long)value;
        if (strcmp(name, "next_u64") == 0) return cr_int((long long)value);
        if (strcmp(name, "fill") == 0) {
            CrValue buffer = arg_at(args, argc, 0);
            size_t count = 0;
            if (buffer.tag == CR_SEQ) count = buffer.u.seq->len;
            else if (buffer.tag == CR_SLICE) count = buffer.u.slice.len;
            else cr_fail("R0007", "Rng.fill expects a byte slice");
            for (size_t i = 0; i < count; i++) {
                value ^= value << 13;
                value ^= value >> 7;
                value ^= value << 17;
                CrValue byte = cr_int((long long)(value & 255ULL));
                if (buffer.tag == CR_SEQ) buffer.u.seq->items[i] = byte;
                else buffer.u.slice.items[i] = byte;
            }
            if (state) state->u.i = (long long)value;
            return cr_unit();
        }
        cr_fail("R0007", "Rng.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Env") == 0) {
        if (strcmp(name, "get") == 0) {
            CrValue key = arg_at(args, argc, 0);
            const char *text = key.tag == CR_TEXT ? key.u.str->data : "";
            if (!env_key_allowed(receiver, text)) return cr_none();
            const char *value = getenv(text);
            return value ? cr_some(cr_text(value)) : cr_none();
        }
        if (strcmp(name, "scope") == 0) {
            CrValue allow = arg_at(args, argc, 0);
            if (allow.tag != CR_SEQ) return cr_err(io_error_value("Env.scope expects a key list"));
            const char *names[] = {"__allow", "__parent"};
            CrValue fields[] = {allow, receiver};
            return cr_obj_new("Env", "", 2, names, fields);
        }
        cr_fail("R0007", "Env.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Stdin") == 0) {
        if (strcmp(name, "read_line") == 0) {
            char *line = NULL;
            size_t cap = 0;
            ssize_t got = getline(&line, &cap, stdin);
            if (got < 0) {
                free(line);
                return cr_err(io_error_value("stdin is closed"));
            }
            while (got > 0 && (line[got - 1] == '\n' || line[got - 1] == '\r')) got--;
            CrValue out = cr_text_len(line, (size_t)got);
            free(line);
            return cr_ok(out);
        }
        if (strcmp(name, "read_all") == 0) {
            unsigned char *data = NULL;
            size_t len = 0, cap = 0;
            unsigned char chunk[4096];
            size_t got;
            while ((got = fread(chunk, 1, sizeof(chunk), stdin)) > 0) {
                if (len + got > cap) {
                    cap = cap ? cap * 2 : 8192;
                    while (cap < len + got) cap *= 2;
                    data = (unsigned char *)realloc(data, cap);
                    if (!data) cr_fail("R0005", "out of memory");
                }
                memcpy(data + len, chunk, got);
                len += got;
            }
            CrValue out = cr_bytes(data, len);
            free(data);
            return cr_ok(out);
        }
        cr_fail("R0007", "Stdin.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Proc") == 0) {
        if (strcmp(name, "scope") == 0) {
            CrValue allow = arg_at(args, argc, 0);
            if (allow.tag != CR_SEQ) return cr_err(proc_error_value("Proc.scope expects a list of program names"));
            const char *names[] = {"__allow", "__parent"};
            CrValue fields[] = {allow, receiver};
            return cr_obj_new("Proc", "", 2, names, fields);
        }
        if (strcmp(name, "run") == 0) {
            return proc_run_value(receiver, arg_at(args, argc, 0), arg_at(args, argc, 1));
        }
        cr_fail("R0007", "Proc.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Args") == 0) {
        if (strcmp(name, "values") == 0) return cr_field(receiver, "values");
        return cr_err(io_error_value("args method is not implemented"));
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Spawn") == 0) {
        if (strcmp(name, "limited") == 0) return receiver;
        if (strcmp(name, "task") == 0) {
            return cr_task_value(cr_task_start(arg_at(args, argc, 0)));
        }
        if (strcmp(name, "scope") == 0) {
            CrScope *scope = cr_scope_new();
            const char *names[] = {"__scope"};
            CrValue values[] = {cr_int((long long)(intptr_t)scope)};
            CrValue scope_value = cr_obj_new("Scope", "", 1, names, values);
            CrValue result = cr_call_value(arg_at(args, argc, 0), &scope_value, 1);
            cr_scope_join(scope);
            free(scope->tasks);
            free(scope);
            return result;
        }
        return cr_err(io_error_value("spawn method is not implemented"));
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Scope") == 0) {
        if (strcmp(name, "task") == 0) {
            CrTask *task = cr_task_start(arg_at(args, argc, 0));
            cr_scope_add(cr_scope_from(receiver), task);
            return cr_task_value(task);
        }
        cr_fail("R0007", "Scope.%s is not implemented", name);
    }
    if (receiver.tag == CR_TASK || (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "Task") == 0)) {
        if (strcmp(name, "join") == 0) return cr_task_join(cr_task_from(receiver));
        if (strcmp(name, "cancel") == 0) {
            CrTask *task = cr_task_from(receiver);
            if (task) task->cancelled = 1;
            return cr_unit();
        }
        cr_fail("R0007", "Task.%s is not implemented", name);
    }
    if (receiver.tag == CR_MAP) {
        CrMap *m = receiver.u.map;
        if (strcmp(name, "len") == 0) return cr_int((long long)m->len);
        if (strcmp(name, "is_empty") == 0) return cr_bool(m->len == 0);
        if (strcmp(name, "clear") == 0) { m->len = 0; m->order_len = 0; return cr_unit(); }
        if (strcmp(name, "insert") == 0) {
            CrValue key = arg_at(args, argc, 0);
            CrValue value = arg_at(args, argc, 1);
            CrValue old;
            if (cr_map_insert_value(receiver, key, value, &old)) return cr_some(old);
            return cr_none();
        }
        if (strcmp(name, "get") == 0) {
            CrValue value;
            if (cr_map_get_value(receiver, arg_at(args, argc, 0), &value)) return cr_some(value);
            return cr_none();
        }
        if (strcmp(name, "remove") == 0) {
            CrValue key = arg_at(args, argc, 0);
            CrValue old;
            if (m->mode == 2) {
                if (key.tag != CR_TEXT || m->cap == 0) return cr_none();
                int found = 0;
                size_t slot = map_slot(m, key, &found);
                if (!found) return cr_none();
                old = cr_int(m->tvalues[slot]);
                m->states[slot] = 2;
                for (size_t k = 0; k < m->order_len; k++) {
                    if (m->order[k] == slot) {
                        memmove(&m->order[k], &m->order[k + 1], sizeof(size_t) * (m->order_len - k - 1));
                        m->order_len--;
                        break;
                    }
                }
                m->len--;
                return cr_some(old);
            }
            if (map_remove(m, key, &old)) return cr_some(old);
            return cr_none();
        }
        if (strcmp(name, "contains_key") == 0) {
            CrValue value;
            return cr_bool(cr_map_get_value(receiver, arg_at(args, argc, 0), &value));
        }
        if (strcmp(name, "keys") == 0 || strcmp(name, "values") == 0) {
            int want_keys = strcmp(name, "keys") == 0;
            if (m->mode == 1) {
                CrValue out = cr_i64seq_with_capacity(m->len);
                size_t n = 0;
                for (size_t i = 0; i < m->icap; i++) {
                    if (m->istates[i] != 1) continue;
                    out.u.seq->i64_items[n++] = want_keys ? m->ikeys[i] : m->ivalues[i];
                }
                out.u.seq->len = n;
                return out;
            }
            CrValue *items = (CrValue *)cr_alloc(sizeof(CrValue) * (m->len ? m->len : 1));
            size_t n = 0;
            for (size_t k = 0; k < m->order_len; k++) {
                size_t i = m->order[k];
                items[n++] = want_keys ? m->keys[i] : (m->mode == 2 ? cr_int(m->tvalues[i]) : m->values[i]);
            }
            CrValue out = cr_seq_from(n, items);
            free(items);
            return out;
        }
        if (strcmp(name, "clone") == 0) {
            CrValue out = cr_map_new();
            CrMap *copy = out.u.map;
            copy->mode = m->mode;
            if (m->cap) {
                copy->cap = m->cap;
                copy->len = m->len;
                copy->used = m->used;
                copy->keys = (CrValue *)cr_alloc(sizeof(CrValue) * m->cap);
                copy->values = m->mode == 2 ? NULL : (CrValue *)cr_alloc(sizeof(CrValue) * m->cap);
                copy->tvalues = m->mode == 2 ? (long long *)cr_alloc(sizeof(long long) * m->cap) : NULL;
                copy->states = (unsigned char *)cr_alloc(m->cap);
                copy->order = (size_t *)cr_alloc(sizeof(size_t) * m->cap);
                copy->order_len = m->order_len;
                memcpy(copy->keys, m->keys, sizeof(CrValue) * m->cap);
                if (m->mode == 2) memcpy(copy->tvalues, m->tvalues, sizeof(long long) * m->cap);
                else memcpy(copy->values, m->values, sizeof(CrValue) * m->cap);
                memcpy(copy->states, m->states, m->cap);
                memcpy(copy->order, m->order, sizeof(size_t) * m->order_len);
            }
            return out;
        }
        cr_fail("R0007", "Map.%s is not implemented", name);
    }
    if (receiver.tag == CR_SET) {
        CrSet *set = receiver.u.set;
        if (strcmp(name, "len") == 0) return cr_int((long long)set->len);
        if (strcmp(name, "is_empty") == 0) return cr_bool(set->len == 0);
        if (strcmp(name, "clear") == 0) { set->len = 0; return cr_unit(); }
        if (strcmp(name, "insert") == 0) {
            CrValue key = arg_at(args, argc, 0);
            for (size_t i = 0; i < set->len; i++)
                if (cr_equal(set->items[i], key)) return cr_bool(0);
            if (set->len == set->cap) {
                set->cap = set->cap ? set->cap * 2 : 4;
                set->items = (CrValue *)realloc(set->items, sizeof(CrValue) * set->cap);
                if (!set->items) cr_fail("R0005", "out of memory");
            }
            set->items[set->len++] = key;
            return cr_bool(1);
        }
        if (strcmp(name, "remove") == 0) {
            CrValue key = arg_at(args, argc, 0);
            for (size_t i = 0; i < set->len; i++) {
                if (cr_equal(set->items[i], key)) {
                    memmove(&set->items[i], &set->items[i + 1], sizeof(CrValue) * (set->len - i - 1));
                    set->len--;
                    return cr_bool(1);
                }
            }
            return cr_bool(0);
        }
        if (strcmp(name, "contains") == 0) {
            CrValue key = arg_at(args, argc, 0);
            for (size_t i = 0; i < set->len; i++) if (cr_equal(set->items[i], key)) return cr_bool(1);
            return cr_bool(0);
        }
        if (strcmp(name, "clone") == 0) {
            CrValue out = cr_set_new();
            out.u.set->len = set->len;
            out.u.set->cap = set->len;
            out.u.set->items = (CrValue *)cr_alloc(sizeof(CrValue) * (set->len ? set->len : 1));
            if (set->len) memcpy(out.u.set->items, set->items, sizeof(CrValue) * set->len);
            return out;
        }
        cr_fail("R0007", "Set.%s is not implemented", name);
    }
    if (receiver.tag == CR_TEXT) return text_method(receiver, name, args, argc);
    if (receiver.tag == CR_BYTES) return bytes_method(receiver, name, args, argc);
    if (receiver.tag == CR_SEQ || receiver.tag == CR_SLICE || receiver.tag == CR_TUPLE)
        return seq_method(receiver, name, args, argc);
    if (receiver.tag == CR_FLOAT) {
        double x = receiver.u.f;
        if (strcmp(name, "is_nan") == 0) return cr_bool(x != x);
        if (strcmp(name, "is_infinite") == 0) return cr_bool(x > 1.7976931348623157e308 || x < -1.7976931348623157e308);
        if (strcmp(name, "is_finite") == 0) return cr_bool(!(x != x) && !(x > 1.7976931348623157e308 || x < -1.7976931348623157e308));
        if (strcmp(name, "to_f32") == 0) return cr_from_f32((float)x);
        if (strcmp(name, "to_f64") == 0 || strcmp(name, "clone") == 0) return receiver;
        if (strcmp(name, "to_bits") == 0) return cr_f64_to_bits(receiver);
        if (strcmp(name, "abs") == 0) {
            uint64_t raw = 0;
            memcpy(&raw, &x, sizeof(raw));
            raw &= 0x7FFFFFFFFFFFFFFFULL;
            double out = 0.0;
            memcpy(&out, &raw, sizeof(out));
            return cr_float(out);
        }
        if (strcmp(name, "floor") == 0 || strcmp(name, "ceil") == 0 || strcmp(name, "round") == 0 || strcmp(name, "trunc") == 0) {
            if (x != x || x > 1.0e18 || x < -1.0e18) return cr_float(x);
            long long iv = (long long)x;
            double out = (double)iv;
            if (strcmp(name, "floor") == 0 && out > x) out -= 1.0;
            if (strcmp(name, "ceil") == 0 && out < x) out += 1.0;
            if (strcmp(name, "round") == 0 && x >= 0 && x - out >= 0.5) out += 1.0;
            if (strcmp(name, "round") == 0 && x < 0 && out - x >= 0.5) out -= 1.0;
            return cr_float(out);
        }
        if (strncmp(name, "trunc_", 6) == 0) return cr_float_trunc_method(x, name);
        cr_fail("R0007", "float method `%s` is not implemented", name);
    }
    if (receiver.tag == CR_INT || receiver.tag == CR_FLOAT || receiver.tag == CR_CHAR) {
        if (strcmp(name, "checked_add") == 0 || strcmp(name, "checked_sub") == 0 || strcmp(name, "checked_mul") == 0 || strcmp(name, "checked_div") == 0 ||
            strcmp(name, "wrapping_add") == 0 || strcmp(name, "wrapping_sub") == 0 || strcmp(name, "wrapping_mul") == 0 || strcmp(name, "wrapping_div") == 0 ||
            strcmp(name, "saturating_add") == 0 || strcmp(name, "saturating_sub") == 0 || strcmp(name, "saturating_mul") == 0 || strcmp(name, "saturating_div") == 0) {
            CrValue rhs = arg_at(args, argc, 0);
            if (receiver.tag == CR_INT && rhs.tag == CR_INT) {
                long long a = receiver.u.i;
                long long b = rhs.u.i;
                long long out = 0;
                int overflow = 0;
                unsigned long long ua = (unsigned long long)a;
                unsigned long long ub = (unsigned long long)b;
                if (strstr(name, "_add")) {
                    overflow = __builtin_add_overflow(a, b, &out);
                    if (strncmp(name, "wrapping_", 9) == 0) out = (long long)(ua + ub);
                    if (strncmp(name, "saturating_", 11) == 0 && overflow)
                        out = b > 0 ? 9223372036854775807LL : (-9223372036854775807LL - 1);
                } else if (strstr(name, "_sub")) {
                    overflow = __builtin_sub_overflow(a, b, &out);
                    if (strncmp(name, "wrapping_", 9) == 0) out = (long long)(ua - ub);
                    if (strncmp(name, "saturating_", 11) == 0 && overflow)
                        out = b < 0 ? 9223372036854775807LL : (-9223372036854775807LL - 1);
                } else if (strstr(name, "_mul")) {
                    overflow = __builtin_mul_overflow(a, b, &out);
                    if (strncmp(name, "wrapping_", 9) == 0) out = (long long)(ua * ub);
                    if (strncmp(name, "saturating_", 11) == 0 && overflow) {
                        int a_neg = a < 0;
                        int b_neg = b < 0;
                        int positive = a_neg == b_neg;
                        if (a == 0 || b == 0) out = 0;
                        else out = positive ? 9223372036854775807LL : (-9223372036854775807LL - 1);
                    }
                } else {
                    overflow = b == 0 || (a == (-9223372036854775807LL - 1) && b == -1);
                    if (!overflow) out = a / b;
                    else if (b == 0) out = strncmp(name, "saturating_", 11) == 0 ? 0 : 0;
                    else out = strncmp(name, "wrapping_", 9) == 0 || strncmp(name, "saturating_", 11) == 0 ? a : 0;
                }
                if (strncmp(name, "checked_", 8) == 0) {
                    if (overflow) return cr_none();
                    return cr_some(cr_int(out));
                }
                if ((strstr(name, "wrapping_div") != NULL || strstr(name, "saturating_div") != NULL) && overflow) {
                    if (b == 0) cr_fail("R0003", "division by zero");
                    if (strncmp(name, "saturating_div", 14) == 0)
                        return cr_int(a < 0 ? (-9223372036854775807LL - 1) : 9223372036854775807LL);
                    return cr_int(a);
                }
                return cr_int(out);
            }
        }
        if (strcmp(name, "to_f32") == 0) return cr_from_f32((float)receiver.u.i);
        if (strcmp(name, "to_f64") == 0) return cr_float((double)receiver.u.i);
        cr_fail("R0007", "scalar method `%s` is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "FakeFs") == 0) {
        if (strcmp(name, "read_bytes") == 0) {
            CrValue arg = arg_at(args, argc, 0);
            CrValue has = cr_field(receiver, "__has");
            if (has.tag == CR_BOOL && has.u.b) {
                CrValue path = cr_field(receiver, "__path");
                if (path.tag == CR_TEXT && arg.tag == CR_TEXT && strcmp(path.u.str->data, arg.u.str->data) == 0) {
                    CrValue text_value = cr_field(receiver, "__text");
                    if (text_value.tag == CR_BYTES) return cr_ok(text_value);
                    if (text_value.tag == CR_TEXT) return cr_ok(cr_bytes((const unsigned char *)text_value.u.str->data, text_value.u.str->len));
                }
            }
            CrValue values[] = {cr_text("fake filesystem: path not found")};
            return cr_err(cr_obj_new("IoError", "", 1, NULL, values));
        }
        if (strcmp(name, "read_text") == 0) {
            CrValue arg = arg_at(args, argc, 0);
            CrValue has = cr_field(receiver, "__has");
            if (has.tag == CR_BOOL && has.u.b) {
                CrValue path = cr_field(receiver, "__path");
                if (path.tag == CR_TEXT && arg.tag == CR_TEXT && strcmp(path.u.str->data, arg.u.str->data) == 0) {
                    return cr_ok(cr_field(receiver, "__text"));
                }
            }
            CrValue values[] = {cr_text("fake filesystem: path not found")};
            return cr_err(cr_obj_new("IoError", "", 1, NULL, values));
        }
        if (strcmp(name, "open") == 0) {
            CrValue arg = arg_at(args, argc, 0);
            CrValue has = cr_field(receiver, "__has");
            if (has.tag == CR_BOOL && has.u.b) {
                CrValue path = cr_field(receiver, "__path");
                if (path.tag == CR_TEXT && arg.tag == CR_TEXT && strcmp(path.u.str->data, arg.u.str->data) == 0) {
                    const char *fnames[] = {"__path", "__fake", "__fake_text"};
                    CrValue ffields[] = {path, cr_bool(1), cr_field(receiver, "__text")};
                    return cr_ok(cr_obj_new("File", "", 3, fnames, ffields));
                }
            }
            CrValue values[] = {cr_text("fake filesystem: path not found")};
            return cr_err(cr_obj_new("IoError", "", 1, NULL, values));
        }
        if (strcmp(name, "write_text") == 0) {
            cr_field_assign(&receiver, "__has", cr_bool(1));
            cr_field_assign(&receiver, "__path", arg_at(args, argc, 0));
            cr_field_assign(&receiver, "__text", arg_at(args, argc, 1));
            return cr_ok(cr_unit());
        }
        if (strcmp(name, "scope") == 0) return cr_ok(receiver);
        if (strcmp(name, "append_text") == 0) {
            CrValue arg = arg_at(args, argc, 0);
            CrValue data = arg_at(args, argc, 1);
            CrValue has = cr_field(receiver, "__has");
            CrValue existing = cr_text("");
            if (has.tag == CR_BOOL && has.u.b) {
                CrValue path = cr_field(receiver, "__path");
                if (path.tag == CR_TEXT && arg.tag == CR_TEXT && strcmp(path.u.str->data, arg.u.str->data) == 0) {
                    existing = cr_field(receiver, "__text");
                }
            }
            CrValue combined = existing;
            if (existing.tag == CR_TEXT && data.tag == CR_TEXT) {
                combined = cr_concat(existing, data);
            } else if (existing.tag == CR_TEXT && data.tag == CR_BYTES) {
                CrStr *es = existing.u.str;
                size_t n = es->len + data.u.bytes->len;
                char *buf = (char *)cr_alloc(n + 1);
                if (es->len) memcpy(buf, es->data, es->len);
                if (data.u.bytes->len) memcpy(buf + es->len, data.u.bytes->data, data.u.bytes->len);
                buf[n] = '\0';
                combined = cr_text_owned(buf, n);
            }
            cr_field_assign(&receiver, "__has", cr_bool(1));
            cr_field_assign(&receiver, "__path", arg);
            cr_field_assign(&receiver, "__text", combined);
            return cr_ok(cr_unit());
        }
        if (strcmp(name, "exists") == 0) {
            CrValue arg = arg_at(args, argc, 0);
            CrValue has = cr_field(receiver, "__has");
            if (has.tag == CR_BOOL && has.u.b) {
                CrValue path = cr_field(receiver, "__path");
                if (path.tag == CR_TEXT && arg.tag == CR_TEXT && strcmp(path.u.str->data, arg.u.str->data) == 0) return cr_bool(1);
            }
            return cr_bool(0);
        }
        cr_fail("R0007", "FakeFs.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "FakeClock") == 0) {
        if (strcmp(name, "now") == 0) {
            return cr_instant_value((unsigned long long)cr_to_i64(cr_field(receiver, "__nanos")));
        }
        if (strcmp(name, "sleep") == 0 || strcmp(name, "advance") == 0) {
            CrValue duration = arg_at(args, argc, 0);
            long long add = 0;
            if (duration.tag == CR_OBJ && duration.u.obj->len > 0) {
                add = cr_to_i64(duration.u.obj->fields[0]);
            }
            long long cur = cr_to_i64(cr_field(receiver, "__nanos"));
            cr_field_assign(&receiver, "__nanos", cr_int(cur + add));
            return cr_unit();
        }
        cr_fail("R0007", "FakeClock.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "FakeRng") == 0) {
        if (strcmp(name, "next_u64") == 0) {
            unsigned long long state = (unsigned long long)cr_to_i64(cr_field(receiver, "__state"));
            state ^= state >> 12;
            state ^= state << 25;
            state ^= state >> 27;
            if (state == 0) state = 0x9e3779b97f4a7c15ULL;
            cr_field_assign(&receiver, "__state", cr_int((long long)state));
            return cr_int((long long)(state * 2685821657736338717ULL));
        }
        if (strcmp(name, "fill") == 0) {
            CrValue target = arg_at(args, argc, 0);
            if (target.tag == CR_BYTES) {
                CrBytes *b = target.u.bytes;
                unsigned long long state = (unsigned long long)cr_to_i64(cr_field(receiver, "__state"));
                for (size_t i = 0; i < b->len; i++) {
                    state ^= state >> 12;
                    state ^= state << 25;
                    state ^= state >> 27;
                    if (state == 0) state = 0x9e3779b97f4a7c15ULL;
                    b->data[i] = (unsigned char)((state * 2685821657736338717ULL) & 0xFF);
                }
                cr_field_assign(&receiver, "__state", cr_int((long long)state));
            }
            return cr_unit();
        }
        cr_fail("R0007", "FakeRng.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "FakeEnv") == 0) {
        if (strcmp(name, "get") == 0) return cr_none();
        if (strcmp(name, "scope") == 0) return receiver;
        cr_fail("R0007", "FakeEnv.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "FakeArgs") == 0) {
        if (strcmp(name, "values") == 0) return cr_seq_new();
        cr_fail("R0007", "FakeArgs.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "FakeStdin") == 0) {
        if (strcmp(name, "read_line") == 0) return cr_ok(cr_text(""));
        if (strcmp(name, "read_all") == 0) return cr_ok(cr_bytes(NULL, 0));
        cr_fail("R0007", "FakeStdin.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && (strcmp(receiver.u.obj->type, "FakeNet") == 0)) {
        if (strcmp(name, "connect") == 0 || strcmp(name, "listen") == 0) return cr_err(net_error_value("fake network unavailable"));
        if (strcmp(name, "scope") == 0) return cr_ok(receiver);
        cr_fail("R0007", "FakeNet.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && strcmp(receiver.u.obj->type, "FakeProc") == 0) {
        if (strcmp(name, "run") == 0) {
            CrValue values[] = {cr_text("fake process unavailable")};
            return cr_err(cr_obj_new("ProcError", "", 1, NULL, values));
        }
        if (strcmp(name, "scope") == 0) return receiver;
        cr_fail("R0007", "FakeProc.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && (strcmp(receiver.u.obj->type, "FakeGpu") == 0 || strcmp(receiver.u.obj->type, "Gpu") == 0)) {
        if (strcmp(name, "available") == 0) return cr_bool(0);
        if (strcmp(name, "scope") == 0) return cr_ok(receiver);
        cr_fail("R0007", "FakeGpu.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && is_option(receiver)) {
        if (strcmp(name, "is_some") == 0) return cr_bool(is_some(receiver));
        if (strcmp(name, "is_none") == 0) return cr_bool(!is_some(receiver));
        if (strcmp(name, "unwrap") == 0) return option_payload(receiver);
        if (strcmp(name, "expect") == 0) {
            if (!is_some(receiver)) {
                CrStr *s = cr_render(arg_at(args, argc, 0));
                cr_fail("R0002", "%s", s->data);
            }
            return option_payload(receiver);
        }
        if (strcmp(name, "unwrap_or") == 0)
            return is_some(receiver) ? option_payload(receiver) : arg_at(args, argc, 0);
        if (strcmp(name, "map") == 0) {
            if (!is_some(receiver)) return cr_none();
            CrValue payload = option_payload(receiver);
            return cr_some(cr_call_value(arg_at(args, argc, 0), &payload, 1));
        }
        if (strcmp(name, "and_then") == 0) {
            if (!is_some(receiver)) return cr_none();
            CrValue payload = option_payload(receiver);
            return cr_call_value(arg_at(args, argc, 0), &payload, 1);
        }
        if (strcmp(name, "unwrap_or_else") == 0) {
            if (is_some(receiver)) return option_payload(receiver);
            return cr_call_value(arg_at(args, argc, 0), NULL, 0);
        }
        cr_fail("R0007", "Option.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ && is_result(receiver)) {
        if (strcmp(name, "is_ok") == 0) return cr_bool(is_ok(receiver));
        if (strcmp(name, "is_err") == 0) return cr_bool(!is_ok(receiver));
        if (strcmp(name, "unwrap") == 0) {
            if (!is_ok(receiver)) cr_fail("R0002", "unwrap on Err");
            return result_payload(receiver);
        }
        if (strcmp(name, "expect") == 0) {
            if (!is_ok(receiver)) {
                CrStr *s = cr_render(arg_at(args, argc, 0));
                cr_fail("R0002", "%s", s->data);
            }
            return result_payload(receiver);
        }
        if (strcmp(name, "unwrap_err") == 0) {
            if (is_ok(receiver)) cr_fail("R0002", "unwrap_err on Ok");
            return result_payload(receiver);
        }
        if (strcmp(name, "ok") == 0) return is_ok(receiver) ? cr_some(result_payload(receiver)) : cr_none();
        if (strcmp(name, "err") == 0) return !is_ok(receiver) ? cr_some(result_payload(receiver)) : cr_none();
        if (strcmp(name, "map") == 0) {
            if (!is_ok(receiver)) return receiver;
            CrValue payload = result_payload(receiver);
            return cr_ok(cr_call_value(arg_at(args, argc, 0), &payload, 1));
        }
        if (strcmp(name, "map_err") == 0) {
            if (is_ok(receiver)) return receiver;
            CrValue payload = result_payload(receiver);
            return cr_err(cr_call_value(arg_at(args, argc, 0), &payload, 1));
        }
        if (strcmp(name, "and_then") == 0) {
            if (!is_ok(receiver)) return receiver;
            CrValue payload = result_payload(receiver);
            return cr_call_value(arg_at(args, argc, 0), &payload, 1);
        }
        if (strcmp(name, "unwrap_or") == 0) {
            if (is_ok(receiver)) return result_payload(receiver);
            return arg_at(args, argc, 0);
        }
        if (strcmp(name, "unwrap_or_else") == 0) {
            if (is_ok(receiver)) return result_payload(receiver);
            CrValue payload = result_payload(receiver);
            return cr_call_value(arg_at(args, argc, 0), &payload, 1);
        }
        cr_fail("R0007", "Result.%s is not implemented", name);
    }
    if (receiver.tag == CR_OBJ) {
        if (strcmp(name, "drop") == 0) {
            for (size_t i = 0; i < cr_method_count; i++) {
                if (strcmp(cr_methods[i].type, receiver.u.obj->type) == 0 && strcmp(cr_methods[i].name, "drop") == 0) {
                    cr_drop_value(receiver);
                    return cr_unit();
                }
            }
        }
        for (size_t i = 0; i < cr_method_count; i++) {
            if (strcmp(cr_methods[i].type, receiver.u.obj->type) == 0 && strcmp(cr_methods[i].name, name) == 0) {
                return cr_methods[i].fn(receiver, args, argc);
            }
        }
        if (strcmp(name, "eq") == 0 && argc == 1) return cr_bool(cr_equal(receiver, args[0]));
        if (strcmp(name, "cmp") == 0 && argc == 1) return cr_int((long long)cr_compare(receiver, args[0]));
        if (strcmp(name, "clone") == 0) return cr_clone_value(receiver);
        if (strcmp(name, "hash") == 0) return cr_int((long long)cr_hash_value(receiver));
        if (strcmp(name, "debug") == 0) return cr_text_owned(cr_render(receiver)->data, cr_render(receiver)->len);
    }
    cr_fail("R0007", "method `%s` is not implemented for this value", name);
    return cr_unit();
}

void cr_drop_value(CrValue value) {
    if (value.tag != CR_OBJ || value.u.obj == NULL) {
        return;
    }
    CrObj *obj = value.u.obj;
    if (obj->dropped) {
        return;
    }
    obj->dropped = 1;
    for (size_t i = 0; i < cr_method_count; i++) {
        if (strcmp(cr_methods[i].name, "drop") == 0 &&
            strcmp(cr_methods[i].type, obj->type) == 0) {
            (void)cr_methods[i].fn(value, NULL, 0);
            break;
        }
    }
    for (size_t i = 0; i < obj->len; i++) {
        cr_drop_value(obj->fields[i]);
    }
}

CrValue cr_optional_method(CrValue receiver, const char *name, CrValue *args, size_t argc) {
    if (is_option(receiver)) {
        if (!is_some(receiver)) return cr_none();
        return cr_some(cr_call_method(option_payload(receiver), name, args, argc));
    }
    return cr_some(cr_call_method(receiver, name, args, argc));
}

/* --------------------------------------------------------------- builtins */

static CrValue io_error_value(const char *message) {
    const char *names[] = {"message"};
    CrValue fields[] = {cr_text(message)};
    return cr_obj_new("IoError", "", 1, names, fields);
}

CrValue cr_call_static(const char *type, const char *name, CrValue *args, size_t argc) {
    if (strcmp(type, "List") == 0) {
        if (strcmp(name, "new") == 0) return cr_seq_new();
        if (strcmp(name, "with_capacity") == 0) {
            CrValue count = arg_at(args, argc, 0);
            if (count.tag != CR_INT || count.u.i < 0) cr_fail("R0004", "List.with_capacity expects a non-negative usize");
            CrValue out = cr_seq_new();
            size_t cap = (size_t)count.u.i;
            if (cap) {
                out.u.seq->items = (CrValue *)cr_alloc(sizeof(CrValue) * cap);
                out.u.seq->cap = cap;
            }
            return out;
        }
        if (strcmp(name, "filled") == 0) {
            CrValue count = arg_at(args, argc, 0);
            if (count.tag != CR_INT || count.u.i < 0) cr_fail("R0004", "List.filled expects a non-negative usize");
            size_t n = (size_t)count.u.i;
            CrValue item = arg_at(args, argc, 1);
            CrValue out = cr_seq_new();
            if (n) {
                out.u.seq->items = (CrValue *)cr_alloc(sizeof(CrValue) * n);
                out.u.seq->cap = n;
                for (size_t i = 0; i < n; i++) out.u.seq->items[i] = item;
                out.u.seq->len = n;
            }
            return out;
        }
    }
    if (strcmp(type, "Set") == 0 && strcmp(name, "new") == 0) return cr_set_new();
    if (strcmp(type, "Map") == 0) {
        if (strcmp(name, "new") == 0) return cr_map_new();
        if (strcmp(name, "with_capacity") == 0) {
            CrValue count = arg_at(args, argc, 0);
            if (count.tag != CR_INT || count.u.i < 0) cr_fail("R0004", "Map.with_capacity expects a non-negative usize");
            CrValue out = cr_map_new();
            size_t cap = 16;
            while (cap < (size_t)count.u.i * 2) cap *= 2;
            map_alloc(out.u.map, cap);
            return out;
        }
    }
    if (strcmp(type, "Bytes") == 0) {
        if (strcmp(name, "new") == 0) return cr_bytes_new();
        if (strcmp(name, "from_utf8") == 0) {
            CrValue v = arg_at(args, argc, 0);
            if (v.tag != CR_TEXT) cr_fail("R0007", "Bytes.from_utf8 expects Text");
            return cr_bytes((const unsigned char *)v.u.str->data, v.u.str->len);
        }
    }
    if (strcmp(type, "Text") == 0 && strcmp(name, "from_utf8") == 0) {
        CrValue v = arg_at(args, argc, 0);
        if (v.tag == CR_BYTES) {
            if (!valid_utf8(v.u.bytes->data, v.u.bytes->len)) return cr_err(io_error_value("invalid UTF-8"));
            return cr_ok(cr_text_len((const char *)v.u.bytes->data, v.u.bytes->len));
        }
        CrStr *rendered = cr_render(v);
        return cr_ok(cr_text_len(rendered->data, rendered->len));
    }
    if (strcmp(type, "Text") == 0 && strcmp(name, "from_bytes_range") == 0) {
        CrValue v = arg_at(args, argc, 0);
        CrValue start = arg_at(args, argc, 1);
        CrValue count = arg_at(args, argc, 2);
        if (v.tag != CR_BYTES || start.tag != CR_INT || count.tag != CR_INT) {
            return cr_err(io_error_value("invalid range"));
        }
        CrValue out;
        if (!cr_text_from_utf8_range(v, start.u.i, count.u.i, &out)) {
            return cr_err(io_error_value("invalid UTF-8 or range"));
        }
        return cr_ok(out);
    }
    if (strcmp(type, "FakeFs") == 0 && strcmp(name, "new") == 0) {
        const char *names[] = {"__has", "__path", "__text"};
        CrValue fields[] = {cr_bool(0), cr_text(""), cr_text("")};
        return cr_obj_new("FakeFs", "", 3, names, fields);
    }
    if (strcmp(type, "FakeFs") == 0 && strcmp(name, "with_file") == 0) {
        const char *names[] = {"__has", "__path", "__text"};
        CrValue fields[] = {cr_bool(1), arg_at(args, argc, 0), arg_at(args, argc, 1)};
        return cr_obj_new("FakeFs", "", 3, names, fields);
    }
    if (strcmp(type, "FakeClock") == 0 && strcmp(name, "new") == 0) {
        const char *names[] = {"__nanos"};
        CrValue fields[] = {cr_int(0)};
        return cr_obj_new("FakeClock", "", 1, names, fields);
    }
    if (strcmp(type, "FakeRng") == 0 && (strcmp(name, "new") == 0 || strcmp(name, "_seeded") == 0)) {
        unsigned long long seed = 0;
        if (strcmp(name, "_seeded") == 0) seed = (unsigned long long)cr_to_i64(arg_at(args, argc, 0));
        const char *names[] = {"__state"};
        CrValue fields[] = {cr_int((long long)seed)};
        return cr_obj_new("FakeRng", "", 1, names, fields);
    }
    if (strcmp(type, "FakeEnv") == 0 && strcmp(name, "new") == 0) {
        return cr_obj_new("FakeEnv", "", 0, NULL, NULL);
    }
    if (strcmp(type, "FakeArgs") == 0 && strcmp(name, "new") == 0) {
        return cr_obj_new("FakeArgs", "", 0, NULL, NULL);
    }
    if (strcmp(type, "FakeStdin") == 0 && strcmp(name, "new") == 0) {
        return cr_obj_new("FakeStdin", "", 0, NULL, NULL);
    }
    if (strcmp(type, "FakeNet") == 0 && strcmp(name, "new") == 0) {
        return cr_obj_new("FakeNet", "", 0, NULL, NULL);
    }
    if (strcmp(type, "FakeProc") == 0 && strcmp(name, "new") == 0) {
        return cr_obj_new("FakeProc", "", 0, NULL, NULL);
    }
    if (strcmp(type, "FakeGpu") == 0 && strcmp(name, "new") == 0) {
        return cr_obj_new("FakeGpu", "", 0, NULL, NULL);
    }
    if (strcmp(type, "CString") == 0 && (strcmp(name, "new") == 0 || strcmp(name, "from_text") == 0)) {
        CrValue text_value = arg_at(args, argc, 0);
        if (text_value.tag == CR_TEXT) return cr_ok(text_value);
        return cr_err(io_error_value("expected Text"));
    }
    if (strcmp(type, "CStr") == 0 && (strcmp(name, "from_text") == 0 || strcmp(name, "new") == 0)) {
        return arg_at(args, argc, 0);
    }
    if (strncmp(type, "Fake", 4) == 0) {
        cr_fail("R0007", "fake capability `%s` is not available in a native executable", type);
    }
    cr_fail("R0007", "static `%s.%s` is not implemented by the native runtime", type, name);
    return cr_unit();
}

CrValue cr_call_builtin(const char *name, CrValue *args, size_t argc) {
    if (strcmp(name, "print") == 0) {
        cr_print(argc ? args[0] : cr_unit(), 0);
        return cr_unit();
    }
    if (strcmp(name, "eprint") == 0) {
        cr_print(argc ? args[0] : cr_unit(), 1);
        return cr_unit();
    }
    if (strcmp(name, "assert") == 0) {
        cr_assert(arg_at(args, argc, 0), argc > 1 ? args[1] : cr_text("assertion failed"));
        return cr_unit();
    }
    if (strcmp(name, "panic") == 0) {
        cr_panic(argc ? args[0] : cr_text("panic"));
        return cr_unit();
    }
    if (strcmp(name, "assume") == 0) {
        cr_assume(arg_at(args, argc, 0));
        return cr_unit();
    }
    if (strcmp(name, "Some") == 0) return cr_some(arg_at(args, argc, 0));
    if (strcmp(name, "Ok") == 0) return cr_ok(arg_at(args, argc, 0));
    if (strcmp(name, "Err") == 0) return cr_err(arg_at(args, argc, 0));
    if (strcmp(name, "Null") == 0) return cr_null();
    if (strcmp(name, "Bool") == 0) return cr_unknown("Bool", cr_bool(cr_truth(arg_at(args, argc, 0))));
    if (strcmp(name, "Int") == 0) {
        CrValue v = arg_at(args, argc, 0);
        if (v.tag == CR_INT) return cr_unknown("Int", v);
        if (v.tag == CR_FLOAT) return cr_unknown("Int", cr_int((long long)v.u.f));
        cr_fail("R0007", "Int() expects a numeric value");
    }
    if (strcmp(name, "Float") == 0) {
        CrValue v = arg_at(args, argc, 0);
        if (v.tag == CR_FLOAT) return cr_unknown("Float", v);
        if (v.tag == CR_INT) return cr_unknown("Float", cr_float((double)v.u.i));
        cr_fail("R0007", "Float() expects a numeric value");
    }
    if (strcmp(name, "Text") == 0) return cr_unknown("Text", arg_at(args, argc, 0));
    if (strcmp(name, "Bytes") == 0) return cr_unknown("Bytes", arg_at(args, argc, 0));
    if (strcmp(name, "List") == 0) return cr_unknown("List", arg_at(args, argc, 0));
    if (strcmp(name, "Map") == 0) return cr_unknown("Map", arg_at(args, argc, 0));
    if (strcmp(name, "Set") == 0) return cr_unknown("Set", arg_at(args, argc, 0));
    cr_fail("R0007", "unknown builtin `%s`", name);
    return cr_unit();
}

/* ------------------------------------------------------------------- ffi */

long long cr_to_i64(CrValue value) {
    if (value.tag == CR_INT) return value.u.i;
    if (value.tag == CR_FLOAT) return (long long)value.u.f;
    if (value.tag == CR_BOOL) return value.u.b;
    if (value.tag == CR_CLOSURE) return (long long)(intptr_t)value.u.closure->cptr;
    cr_fail("R0007", "FFI integer argument has the wrong type");
    return 0;
}

uint64_t cr_to_u64(CrValue value) { return (uint64_t)cr_to_i64(value); }
double cr_to_f64(CrValue value) {
    if (value.tag == CR_FLOAT) return value.u.f;
    if (value.tag == CR_INT) return (double)value.u.i;
    cr_fail("R0007", "FFI float argument has the wrong type");
    return 0;
}
float cr_to_f32(CrValue value) { return (float)cr_to_f64(value); }
int cr_to_bool(CrValue value) { return cr_truth(value); }
const char *cr_to_cstr(CrValue value) {
    if (value.tag != CR_TEXT) cr_fail("R0007", "FFI string argument has the wrong type");
    return value.u.str->data;
}
void *cr_to_ptr(CrValue value) {
    if (value.tag == CR_INT) return (void *)(intptr_t)value.u.i;
    if (value.tag == CR_BYTES) return value.u.bytes->data;
    if (value.tag == CR_TEXT) return value.u.str->data;
    if (value.tag == CR_CLOSURE) return value.u.closure->cptr;
    cr_fail("R0007", "FFI pointer argument has the wrong type");
    return NULL;
}
CrValue cr_from_ptr(void *value) { return cr_int((long long)(intptr_t)value); }
CrValue cr_from_i64(long long value) { return cr_int(value); }
CrValue cr_from_u64(uint64_t value) { return cr_int((long long)value); }
CrValue cr_from_f64(double value) { return cr_float(value); }
CrValue cr_from_f32(float value) { return cr_float((double)value); }

CrValue cr_f32_from_bits(CrValue bits) {
    unsigned int raw = (unsigned int)cr_to_u64(bits);
    float value = 0.0f;
    memcpy(&value, &raw, sizeof(raw));
    return cr_from_f32(value);
}

CrValue cr_f64_from_bits(CrValue bits) {
    uint64_t raw = cr_to_u64(bits);
    double value = 0.0;
    memcpy(&value, &raw, sizeof(raw));
    return cr_float(value);
}

CrValue cr_f32_to_bits(CrValue value) {
    float f = cr_to_f32(value);
    unsigned int raw = 0;
    memcpy(&raw, &f, sizeof(raw));
    return cr_from_u64((uint64_t)raw);
}

CrValue cr_f64_to_bits(CrValue value) {
    double d = cr_to_f64(value);
    uint64_t raw = 0;
    memcpy(&raw, &d, sizeof(raw));
    return cr_from_u64(raw);
}

static CrValue cr_float_trunc_method(double x, const char *name) {
    if (x != x) cr_fail("R0003", "float conversion from NaN");
    if (x > 1.7976931348623157e308 || x < -1.7976931348623157e308) cr_fail("R0003", "float conversion from infinity");
    if (name[0] == 't' && name[1] == 'r' && name[2] == 'u' && name[3] == 'n' && name[4] == 'c' && name[5] == '_') {
        const char *target = name + 6;
        int bits = 0;
        int is_signed = 0;
        if (!cr_int_type_info(target, &bits, &is_signed)) cr_fail("R0007", "unknown truncation target `%s`", target);
        if (is_signed) {
            double hi = bits < 64 ? (double)(1ULL << (bits - 1)) : 9223372036854775808.0;
            double lo = bits < 64 ? -(double)(1ULL << (bits - 1)) : -9223372036854775808.0;
            if (x < lo || x >= hi) cr_fail("R0003", "float conversion out of range for `%s`", target);
            long long iv = (long long)x;
            return cr_int(cr_width_normalize((unsigned long long)iv, bits, 1));
        }
        double uhi = bits < 64 ? (double)(1ULL << bits) : 18446744073709551616.0;
        if (x < 0.0 || x >= uhi) cr_fail("R0003", "float conversion out of range for `%s`", target);
        unsigned long long uv = (unsigned long long)x;
        return cr_int(cr_width_normalize(uv, bits, 0));
    }
    return cr_float(x);
}
CrValue cr_from_bool(int value) { return cr_bool(value); }
CrValue cr_from_cstr(const char *value) { return cr_text(value ? value : ""); }
