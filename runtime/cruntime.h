/* Cerulean native runtime (bring-up C backend).
 *
 * Values are dynamically tagged. The generated program uses this runtime for
 * text, sequences, user-defined structs/enums, Option/Result, contracts, and
 * the builtin prelude. Allocation is intentionally arena-free: an executable
 * process owns its values until exit, matching the bring-up backend's scope.
 */
#ifndef CERULEAN_CRUNTIME_H
#define CERULEAN_CRUNTIME_H

#include <stddef.h>
#include <stdint.h>

typedef enum {
    CR_UNIT = 0,
    CR_BOOL,
    CR_INT,
    CR_FLOAT,
    CR_CHAR,
    CR_TEXT,
    CR_BYTES,
    CR_TUPLE,
    CR_SEQ,
    CR_SLICE,
    CR_OBJ,
    CR_UNKNOWN,
    CR_RANGE,
    CR_CLOSURE,
    CR_MAP,
    CR_SET,
    CR_TASK
} CrTag;

typedef struct CrValue CrValue;
typedef struct CrStr CrStr;
typedef struct CrBytes CrBytes;
typedef struct CrSeq CrSeq;
typedef struct CrSlice CrSlice;
typedef struct CrTuple CrTuple;
typedef struct CrObj CrObj;
typedef struct CrRange CrRange;
typedef struct CrClosure CrClosure;
typedef struct CrMap CrMap;
typedef struct CrSet CrSet;
typedef struct CrTask CrTask;

struct CrStr {
    size_t len;
    char *data;
    CrValue *bytes_cache;
    uint64_t hash_cache;
};

struct CrBytes {
    size_t len;
    unsigned char *data; /* offset 8 is part of the LLVM handle ABI */
    size_t cap;
    int growable;
    unsigned char small[16];
};

struct CrSeq {
    size_t len;
    size_t cap;
    CrValue *items;
    long long *i64_items; /* active when mode == 1 or 2 */
    int mode;
    size_t native_fields;
    const unsigned char *native_kinds;
    const char *native_type;
    const char **native_names;
};

struct CrSlice {
    size_t len;
    CrValue *items;
};

struct CrTuple {
    size_t len;
    CrValue *items;
};

struct CrMap {
    size_t len;       /* live entries */
    size_t cap;       /* power-of-two slot count */
    CrValue *keys;
    CrValue *values;
    unsigned char *states; /* 0 empty, 1 used, 2 tombstone */
    size_t used;      /* occupied slots including tombstones */
    int mode;         /* 1 when the fast int64 key/value representation is active */
    size_t icap;
    size_t iused;
    long long *ikeys;
    long long *ivalues;
    unsigned char *istates;
    size_t *order;      /* slot indices in insertion order */
    size_t order_len;
    long long *tvalues; /* mode 2: Text keys with i64 values */
};

struct CrSet {
    size_t len;
    size_t cap;
    CrValue *items;
};

struct CrObj {
    const char *type;
    const char *variant;
    size_t len;
    const char **names; /* NULL means positional fields */
    CrValue *fields;
};

struct CrRange {
    CrValue *start;
    CrValue *end;
    int inclusive;
};

struct CrValue {
    CrTag tag;
    union {
        int b;
        long long i;
        double f;
        unsigned int c;
        CrStr *str;
        CrBytes *bytes;
        CrSeq *seq;
        CrSlice slice;
        CrTuple *tuple;
        CrObj *obj;
        struct {
            const char *tag;
            CrValue *payload;
        } unknown;
        CrRange *range;
        CrClosure *closure;
        CrMap *map;
        CrSet *set;
        CrTask *task;
    } u;
};

typedef CrValue (*CrClosureFn)(CrValue *args, size_t argc, CrValue env);

struct CrClosure {
    CrClosureFn fn;
    CrValue env;
};

#define CR_IS_TAG(v, t) ((v).tag == (t))

void cr_fail(const char *code, const char *fmt, ...);

CrValue cr_unit(void);
CrValue cr_bool(int value);
CrValue cr_int(long long value);
CrValue cr_float(double value);
CrValue cr_char(unsigned int codepoint);
CrValue cr_text(const char *text);
CrValue cr_text_len(const char *text, size_t len);
CrValue cr_text_str(CrStr *text);
CrValue cr_text_owned(char *data, size_t len);
int cr_text_from_utf8(CrValue v, CrValue *out);
int cr_text_from_utf8_range(CrValue v, long long start, long long count, CrValue *out);
CrValue *cr_text_handle_from_utf8_range(CrValue value, long long start, long long count);
void cr_intern_register(CrStr *s);
CrValue cr_bytes(const unsigned char *data, size_t len);
CrValue cr_bytes_new(void);
CrValue cr_bytes_view(const unsigned char *data, size_t len);
CrValue *cr_text_bytes_cached(CrValue value);
CrValue *cr_text_handle_cached(CrStr *str);
CrValue cr_seq_new(void);
CrValue cr_i64seq_new(void);
CrValue cr_i64seq_with_capacity(size_t count);
CrValue cr_i64seq_filled(size_t count, long long value);
void cr_i64seq_grow(CrSeq *seq);
CrValue cr_native_seq_new(size_t fields, const unsigned char *kinds, const char *type, const char **names);
CrValue cr_native_seq_with_capacity(size_t fields, const unsigned char *kinds, const char *type, const char **names, size_t count);
void cr_native_seq_grow(CrSeq *seq);
CrValue cr_seq_from(size_t len, CrValue *items);
CrValue cr_map_new(void);
CrValue cr_i64map_new(void);
CrValue cr_text_i64map_new(void);
CrValue cr_text_i64map_with_capacity(size_t count);
CrValue cr_i64map_with_capacity(size_t count);
int cr_map_i64_get(CrMap *map, long long key, long long *out);
int cr_map_get_value(CrValue map, CrValue key, CrValue *out);
int cr_get_try(CrValue recv, CrValue index, CrValue *out);
long long cr_i64map_add_value(CrMap *m, long long key, long long base, long long delta);
long long cr_map_add_text_i64(CrMap *m, CrValue key, long long base, long long delta);
int cr_map_insert_value(CrValue map, CrValue key, CrValue value, CrValue *old);
void cr_map_i64_insert(CrMap *map, long long key, long long value);
CrValue cr_tuple_new(size_t len, CrValue *items);
CrValue cr_slice(CrValue value, size_t start, size_t end);
CrValue cr_obj_new(const char *type, const char *variant, size_t len,
                   const char **names, CrValue *fields);
CrValue cr_obj_new_static(const char *type, const char *variant, size_t len,
                          const char **names, CrValue *fields);
CrValue cr_enum_new(const char *type, const char *variant, size_t len,
                    const char **names, CrValue *fields);
CrValue cr_enum_new_static(const char *type, const char *variant, size_t len,
                           const char **names, CrValue *fields);
CrValue cr_none(void);
CrValue cr_some(CrValue value);
CrValue cr_ok(CrValue value);
CrValue cr_err(CrValue value);
CrValue cr_unknown(const char *tag, CrValue payload);
CrValue cr_null(void);
CrValue cr_range(CrValue start, CrValue end, int inclusive);
CrValue cr_caps(void);
CrValue cr_closure_new(CrClosureFn fn, CrValue env);
typedef CrValue (*CrMethodFn)(CrValue recv, CrValue *args, size_t argc);
void cr_register_method(const char *type, const char *name, CrMethodFn fn);
CrValue cr_call_value(CrValue fn, CrValue *args, size_t argc);
void cr_set_args(int argc, char **argv);

CrStr *cr_render(CrValue value);
CrValue cr_concat(CrValue left, CrValue right);
CrValue cr_concat_parts(size_t count, CrValue *parts);
void cr_print(CrValue value, int to_stderr);
void cr_assert(CrValue cond, CrValue message);
void cr_assume(CrValue cond);
void cr_panic(CrValue message);

CrValue cr_field(CrValue base, const char *name);
CrValue cr_optional_field(CrValue base, const char *name);
CrValue *cr_field_ptr(CrValue *base, const char *name);
void cr_field_assign(CrValue *base, const char *name, CrValue value);
CrValue cr_index(CrValue base, CrValue index);
CrValue *cr_index_ptr(CrValue *base, CrValue index);
void cr_index_assign(CrValue *base, CrValue index, CrValue value);
size_t cr_len(CrValue value);
CrValue cr_item(CrValue value, size_t index);

size_t cr_iter_len(CrValue value);
CrValue cr_iter_get(CrValue value, size_t index);
CrValue *cr_iter_ptr(CrValue value, size_t index);

int cr_truth(CrValue value);
CrValue cr_not(CrValue value);
CrValue cr_neg(CrValue value);
CrValue cr_binary(const char *op, CrValue left, CrValue right);
int cr_equal(CrValue left, CrValue right);
int cr_compare(CrValue left, CrValue right); /* -1, 0, 1 */

CrValue cr_cast(CrValue value, const char *target);
CrValue cr_cast_checked(CrValue value, const char *target);
CrValue cr_cast_force(CrValue value, const char *target);
CrValue cr_is(CrValue value, const char *target);
int cr_is_variant(CrValue value, const char *variant);
int cr_is_builtin(CrValue value, const char *name);
CrValue cr_builtin_payload(CrValue value);
CrValue cr_unknown_payload(CrValue value);
CrValue cr_coalesce(CrValue value, CrValue fallback);

CrValue cr_call_builtin(const char *name, CrValue *args, size_t argc);
CrValue cr_call_method(CrValue receiver, const char *name, CrValue *args, size_t argc);
CrValue cr_optional_method(CrValue receiver, const char *name, CrValue *args, size_t argc);
CrValue cr_call_static(const char *type, const char *name, CrValue *args, size_t argc);

/* FFI marshaling (C ABI subset). */
long long cr_to_i64(CrValue value);
uint64_t cr_to_u64(CrValue value);
double cr_to_f64(CrValue value);
float cr_to_f32(CrValue value);
int cr_to_bool(CrValue value);
const char *cr_to_cstr(CrValue value);
CrValue cr_from_i64(long long value);
CrValue cr_from_u64(uint64_t value);
CrValue cr_from_f64(double value);
CrValue cr_from_f32(float value);
CrValue cr_from_bool(int value);
CrValue cr_from_cstr(const char *value);

/* Fast numeric paths used by generated code.  Dynamic values remain possible;
 * these inline checks avoid the generic operator dispatch for the common
 * primitive cases. */
static inline CrValue cr_add(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) {
        long long r;
        if (__builtin_add_overflow(a.u.i, b.u.i, &r)) cr_fail("R0003", "integer overflow");
        return cr_int(r);
    }
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_float(a.u.f + b.u.f);
    return cr_binary("+", a, b);
}
static inline CrValue cr_sub(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) {
        long long r;
        if (__builtin_sub_overflow(a.u.i, b.u.i, &r)) cr_fail("R0003", "integer overflow");
        return cr_int(r);
    }
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_float(a.u.f - b.u.f);
    return cr_binary("-", a, b);
}
static inline CrValue cr_mul(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) {
        long long r;
        if (__builtin_mul_overflow(a.u.i, b.u.i, &r)) cr_fail("R0003", "integer overflow");
        return cr_int(r);
    }
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_float(a.u.f * b.u.f);
    return cr_binary("*", a, b);
}
static inline CrValue cr_div(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) {
        if (b.u.i == 0) cr_fail("R0003", "division by zero");
        if (a.u.i == (-9223372036854775807LL - 1) && b.u.i == -1) cr_fail("R0003", "integer overflow");
        return cr_int(a.u.i / b.u.i);
    }
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_float(a.u.f / b.u.f);
    return cr_binary("/", a, b);
}
static inline CrValue cr_mod(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) {
        if (b.u.i == 0) cr_fail("R0003", "division by zero");
        if (a.u.i == (-9223372036854775807LL - 1) && b.u.i == -1) cr_fail("R0003", "integer overflow");
        return cr_int(a.u.i % b.u.i);
    }
    return cr_binary("%", a, b);
}
static inline CrValue cr_lt(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) return cr_bool(a.u.i < b.u.i);
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_bool(a.u.f < b.u.f);
    return cr_bool(cr_compare(a, b) < 0);
}
static inline CrValue cr_le(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) return cr_bool(a.u.i <= b.u.i);
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_bool(a.u.f <= b.u.f);
    return cr_bool(cr_compare(a, b) <= 0);
}
static inline CrValue cr_gt(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) return cr_bool(a.u.i > b.u.i);
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_bool(a.u.f > b.u.f);
    return cr_bool(cr_compare(a, b) > 0);
}
static inline CrValue cr_ge(CrValue a, CrValue b) {
    if (a.tag == CR_INT && b.tag == CR_INT) return cr_bool(a.u.i >= b.u.i);
    if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) return cr_bool(a.u.f >= b.u.f);
    return cr_bool(cr_compare(a, b) >= 0);
}

#endif
