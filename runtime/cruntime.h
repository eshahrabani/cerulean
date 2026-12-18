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
#include <string.h>
#ifdef CERU_TESTING
#include <setjmp.h>
#endif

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
    int dropped;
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
    void *cptr;
};

#define CR_IS_TAG(v, t) ((v).tag == (t))

void cr_fail(const char *code, const char *fmt, ...);
#ifdef CERU_TESTING
extern jmp_buf cr_test_jmp;
extern int cr_test_active;
extern char cr_test_error[512];
#endif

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
CrValue cr_set_new(void);
void cr_set_insert_value(CrValue set, CrValue key);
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
CrValue cr_closure_new_c(CrClosureFn fn, CrValue env, void *cptr);
typedef CrValue (*CrMethodFn)(CrValue recv, CrValue *args, size_t argc);
void cr_register_method(const char *type, const char *name, CrMethodFn fn);
CrValue cr_call_value(CrValue fn, CrValue *args, size_t argc);
void cr_set_args(int argc, char **argv);

CrStr *cr_render(CrValue value);
CrValue cr_concat(CrValue left, CrValue right);
CrValue cr_concat_parts(size_t count, CrValue *parts);
void cr_print(CrValue value, int to_stderr);
CrValue cr_text_u64(CrValue value);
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
CrValue cr_cast_checked_typed(CrValue value, const char *target, const char *source);
CrValue cr_cast_force(CrValue value, const char *target);
CrValue cr_is(CrValue value, const char *target);
int cr_is_variant(CrValue value, const char *variant);
int cr_is_builtin(CrValue value, const char *name);
CrValue cr_builtin_payload(CrValue value);
CrValue cr_unknown_payload(CrValue value);
CrValue cr_coalesce(CrValue value, CrValue fallback);

CrValue cr_call_builtin(const char *name, CrValue *args, size_t argc);
CrValue cr_call_method(CrValue receiver, const char *name, CrValue *args, size_t argc);
CrValue cr_int_arith_typed(CrValue receiver, const char *name, CrValue rhs, const char *type);
CrValue cr_optional_method(CrValue receiver, const char *name, CrValue *args, size_t argc);
CrValue cr_call_static(const char *type, const char *name, CrValue *args, size_t argc);
void cr_drop_value(CrValue value);
static inline void cr_cleanup_value(CrValue *value) { cr_drop_value(*value); }

/* FFI marshaling (C ABI subset). */
long long cr_to_i64(CrValue value);
uint64_t cr_to_u64(CrValue value);
double cr_to_f64(CrValue value);
float cr_to_f32(CrValue value);
int cr_to_bool(CrValue value);
const char *cr_to_cstr(CrValue value);
void *cr_to_ptr(CrValue value);
CrValue cr_from_ptr(void *value);
CrValue cr_from_i64(long long value);
CrValue cr_from_u64(uint64_t value);
CrValue cr_from_f64(double value);
CrValue cr_from_f32(float value);
CrValue cr_f32_from_bits(CrValue bits);
CrValue cr_f64_from_bits(CrValue bits);
CrValue cr_f32_to_bits(CrValue value);
CrValue cr_f64_to_bits(CrValue value);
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
static inline int cr_int_type_info(const char *ty, int *bits, int *is_signed) {
    if (!ty) return 0;
    if (strcmp(ty, "i8") == 0) { *bits = 8; *is_signed = 1; return 1; }
    if (strcmp(ty, "i16") == 0) { *bits = 16; *is_signed = 1; return 1; }
    if (strcmp(ty, "i32") == 0) { *bits = 32; *is_signed = 1; return 1; }
    if (strcmp(ty, "i64") == 0 || strcmp(ty, "isize") == 0) { *bits = 64; *is_signed = 1; return 1; }
    if (strcmp(ty, "u8") == 0) { *bits = 8; *is_signed = 0; return 1; }
    if (strcmp(ty, "u16") == 0) { *bits = 16; *is_signed = 0; return 1; }
    if (strcmp(ty, "u32") == 0) { *bits = 32; *is_signed = 0; return 1; }
    if (strcmp(ty, "u64") == 0 || strcmp(ty, "usize") == 0) { *bits = 64; *is_signed = 0; return 1; }
    if (strcmp(ty, "char") == 0) { *bits = 32; *is_signed = 0; return 1; }
    return 0;
}

static inline unsigned long long cr_width_mask(int bits) {
    return bits >= 64 ? ~0ULL : ((1ULL << bits) - 1ULL);
}

static inline long long cr_width_normalize(unsigned long long raw, int bits, int is_signed) {
    unsigned long long masked = raw & cr_width_mask(bits);
    if (is_signed && bits < 64 && (masked & (1ULL << (bits - 1)))) masked |= ~cr_width_mask(bits);
    return (long long)masked;
}

static inline CrValue cr_typed_int_finish(__int128 value, int bits, int is_signed, int wrap, const char *ty, const char *op) {
    __int128 minv = is_signed ? -((__int128)1 << (bits - 1)) : 0;
    __int128 maxv = is_signed ? (((__int128)1 << (bits - 1)) - 1) : (((__int128)1 << bits) - 1);
    if (!wrap && (value < minv || value > maxv)) cr_fail("R0003", "integer overflow in `%s` for %s", op, ty);
    unsigned long long raw = (unsigned long long)((__uint128_t)value & (__uint128_t)cr_width_mask(bits));
    long long normalized = cr_width_normalize(raw, bits, is_signed);
    return cr_int(normalized);
}

static inline CrValue cr_binary_t(const char *op, CrValue a, CrValue b, const char *ty, int wrap) {
    if (ty && (strcmp(ty, "f32") == 0 || strcmp(ty, "f64") == 0)) {
        if (a.tag == CR_FLOAT && b.tag == CR_FLOAT) {
            double x = a.u.f, y = b.u.f;
            if (strcmp(op, "==") == 0) return cr_bool(x == y);
            if (strcmp(op, "!=") == 0) return cr_bool(x != y);
            if (strcmp(op, "<") == 0) return cr_bool(x < y);
            if (strcmp(op, "<=") == 0) return cr_bool(x <= y);
            if (strcmp(op, ">") == 0) return cr_bool(x > y);
            if (strcmp(op, ">=") == 0) return cr_bool(x >= y);
            double r = 0.0;
            if (strcmp(op, "+") == 0) r = x + y;
            else if (strcmp(op, "-") == 0) r = x - y;
            else if (strcmp(op, "*") == 0) r = x * y;
            else if (strcmp(op, "/") == 0) r = x / y;
            else return cr_binary(op, a, b);
            if (strcmp(ty, "f32") == 0) return cr_from_f32((float)r);
            return cr_float(r);
        }
        return cr_binary(op, a, b);
    }
    int bits = 0;
    int is_signed = 0;
    if (!cr_int_type_info(ty, &bits, &is_signed)) return cr_binary(op, a, b);
    if (a.tag != CR_INT || b.tag != CR_INT) return cr_binary(op, a, b);
    unsigned long long mask = cr_width_mask(bits);
    unsigned long long ua = ((unsigned long long)a.u.i) & mask;
    unsigned long long ub = ((unsigned long long)b.u.i) & mask;
    long long sa = cr_width_normalize(ua, bits, 1);
    long long sb = cr_width_normalize(ub, bits, 1);
    if (strcmp(op, "==") == 0) return cr_bool(is_signed ? sa == sb : ua == ub);
    if (strcmp(op, "!=") == 0) return cr_bool(is_signed ? sa != sb : ua != ub);
    if (strcmp(op, "<") == 0) return cr_bool(is_signed ? sa < sb : ua < ub);
    if (strcmp(op, "<=") == 0) return cr_bool(is_signed ? sa <= sb : ua <= ub);
    if (strcmp(op, ">") == 0) return cr_bool(is_signed ? sa > sb : ua > ub);
    if (strcmp(op, ">=") == 0) return cr_bool(is_signed ? sa >= sb : ua >= ub);
    if (strcmp(op, "&") == 0) return cr_int((long long)(cr_width_normalize(ua & ub, bits, is_signed)));
    if (strcmp(op, "|") == 0) return cr_int((long long)(cr_width_normalize(ua | ub, bits, is_signed)));
    if (strcmp(op, "^") == 0) return cr_int((long long)(cr_width_normalize(ua ^ ub, bits, is_signed)));
    if (strcmp(op, "<<") == 0 || strcmp(op, ">>") == 0) {
        unsigned long long count = (unsigned long long)b.u.i;
        if (b.u.i < 0 || count >= (unsigned long long)bits) cr_fail("R0003", "invalid shift count");
        if (strcmp(op, "<<") == 0) {
            __uint128_t shifted = ((__uint128_t)ua) << count;
            __int128 signed_result = is_signed ? (__int128)sa * (((__int128)1) << count) : (__int128)shifted;
            return cr_typed_int_finish(signed_result, bits, is_signed, 0, ty, op);
        }
        if (is_signed) return cr_int((long long)(sa >> count));
        return cr_int(cr_width_normalize(ua >> count, bits, 0));
    }
    if (is_signed) {
        __int128 x = sa;
        __int128 y = sb;
        if (strcmp(op, "/") == 0 || strcmp(op, "%") == 0) {
            long long sx = sa;
            long long sy = sb;
            if (sy == 0) cr_fail("R0003", "division by zero");
            if (sx == (-9223372036854775807LL - 1) && sy == -1 && bits == 64) cr_fail("R0003", "integer overflow");
            long long z = strcmp(op, "/") == 0 ? sx / sy : sx % sy;
            return cr_typed_int_finish((__int128)z, bits, 1, 0, ty, op);
        }
        __int128 z = 0;
        if (strcmp(op, "+") == 0) z = x + y;
        else if (strcmp(op, "-") == 0) z = x - y;
        else if (strcmp(op, "*") == 0) z = x * y;
        else return cr_binary(op, a, b);
        return cr_typed_int_finish(z, bits, 1, wrap, ty, op);
    } else {
        __uint128_t x = ua;
        __uint128_t y = ub;
        if (strcmp(op, "/") == 0 || strcmp(op, "%") == 0) {
            unsigned long long ux = ua;
            unsigned long long uy = ub;
            if (uy == 0) cr_fail("R0003", "division by zero");
            unsigned long long z = strcmp(op, "/") == 0 ? ux / uy : ux % uy;
            return cr_typed_int_finish((__int128)(__uint128_t)z, bits, 0, 0, ty, op);
        }
        __int128 z = 0;
        if (strcmp(op, "-") == 0 && x < y && !wrap) cr_fail("R0003", "integer overflow in `%s` for %s", op, ty);
        if (strcmp(op, "+") == 0) z = (__int128)(x + y);
        else if (strcmp(op, "-") == 0) z = (__int128)((__uint128_t)(x - y) & (__uint128_t)mask);
        else if (strcmp(op, "*") == 0) z = (__int128)(x * y);
        else return cr_binary(op, a, b);
        return cr_typed_int_finish(z, bits, 0, wrap, ty, op);
    }
}

static inline CrValue cr_neg_t(CrValue value, const char *ty, int wrap) {
    if (value.tag != CR_INT) return cr_neg(value);
    int bits = 0;
    int is_signed = 0;
    if (!cr_int_type_info(ty, &bits, &is_signed)) return cr_neg(value);
    unsigned long long mask = cr_width_mask(bits);
    unsigned long long ua = ((unsigned long long)value.u.i) & mask;
    if (is_signed) {
        long long x = cr_width_normalize(ua, bits, 1);
        return cr_typed_int_finish(-(__int128)x, bits, 1, wrap, ty, "-");
    }
    if (ua != 0 && !wrap) cr_fail("R0003", "integer overflow in `-` for %s", ty);
    return cr_int(cr_width_normalize((0ULL - ua) & mask, bits, 0));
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
