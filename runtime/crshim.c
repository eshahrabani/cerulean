/* Handle ABI for the LLVM backend.
 *
 * The LLVM code generator emits functions whose values are pointers to
 * reference-runtime `CrValue` objects. Keeping the runtime representation in
 * C gives LLVM code a small, stable ABI without reproducing the tagged union,
 * allocator, or libc calls in IR. Every function in this file is an ordinary C
 * entry point that LLVM can declare and call.
 */
#include "cruntime.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef CrValue *CrH;

/* The LLVM backend reads these layouts directly in its inline container
 * fast paths. Fail at compile time rather than silently corrupting values. */
_Static_assert(sizeof(CrValue) == 24, "LLVM backend assumes 24-byte CrValue");
_Static_assert(offsetof(CrValue, u) == 8, "LLVM backend assumes CrValue.u at offset 8");
_Static_assert(offsetof(CrSeq, items) == 16, "LLVM backend assumes CrSeq.items at offset 16");
_Static_assert(offsetof(CrBytes, data) == 8, "LLVM backend assumes CrBytes.data at offset 8");
_Static_assert(CR_INT == 2, "LLVM backend assumes CR_INT tag 2");
_Static_assert(sizeof(CrStr) == 32, "LLVM backend assumes 32-byte CrStr globals");
_Static_assert(offsetof(CrStr, bytes_cache) == 16, "LLVM backend assumes CrStr.bytes_cache at offset 16");
_Static_assert(offsetof(CrStr, hash_cache) == 24, "runtime assumes CrStr.hash_cache at offset 24");

static _Thread_local struct {
    unsigned char *base;
    size_t used;
    size_t cap;
} crh_arena;

static CrH crh_box(CrValue value) {
    const size_t block = 1u << 20;
    if (crh_arena.base == NULL || crh_arena.cap - crh_arena.used < sizeof(CrValue)) {
        size_t cap = sizeof(CrValue) > block ? sizeof(CrValue) : block;
        unsigned char *base = (unsigned char *)malloc(cap);
        if (!base) cr_fail("R0007", "out of memory");
        crh_arena.base = base;
        crh_arena.used = 0;
        crh_arena.cap = cap;
    }
    CrH out = (CrH)(void *)(crh_arena.base + crh_arena.used);
    crh_arena.used += sizeof(CrValue);
    *out = value;
    return out;
}

static CrValue *crh_values(CrH *args, size_t argc) {
    CrValue *out = (CrValue *)malloc(sizeof(CrValue) * (argc ? argc : 1));
    if (!out) cr_fail("R0007", "out of memory");
    for (size_t i = 0; i < argc; i++) out[i] = args[i] ? *args[i] : cr_unit();
    return out;
}

CrValue ceru_unit_value = { .tag = CR_UNIT };
static CrValue crh_true_storage = { .tag = CR_BOOL, .u.b = 1 };
static CrValue crh_false_storage = { .tag = CR_BOOL, .u.b = 0 };
CrH crh_unit(void) { return &ceru_unit_value; }
CrH crh_bool(int value) { return (value ? &crh_true_storage : &crh_false_storage); }
CrH crh_int(int64_t value) { return crh_box(cr_int((long long)value)); }
CrH crh_uint(uint64_t value) { return crh_box(cr_int((long long)value)); }
CrH crh_float(double value) { return crh_box(cr_float(value)); }
CrH crh_char(unsigned int value) { return crh_box(cr_char(value)); }
CrH crh_text(const char *value, size_t len) { return crh_box(cr_text_len(value, len)); }
CrH crh_text_cstr(const char *value) { return crh_box(cr_text(value)); }
CrH crh_bytes(const unsigned char *value, size_t len) { return crh_box(cr_bytes(value, len)); }
void crh_bytes_grow(CrH handle) {
    if (!handle || handle->tag != CR_BYTES) return;
    CrBytes *b = handle->u.bytes;
    if (b->growable && b->len < b->cap) return;
    size_t cap = b->cap ? b->cap * 2 : 64;
    if (cap <= b->len) cap = b->len + 1;
    if (!b->growable || b->data == b->small) {
        unsigned char *data = (unsigned char *)malloc(cap);
        if (!data) cr_fail("R0007", "out of memory");
        if (b->len) memcpy(data, b->data, b->len);
        b->data = data;
        b->cap = cap;
        b->growable = 1;
    } else {
        unsigned char *data = (unsigned char *)realloc(b->data, cap);
        if (!data) cr_fail("R0007", "out of memory");
        b->data = data;
        b->cap = cap;
    }
}
CrH crh_none(void) { return crh_box(cr_none()); }
CrH crh_some(CrH value) { return crh_box(cr_some(value ? *value : cr_unit())); }
CrH crh_ok(CrH value) { return crh_box(cr_ok(value ? *value : cr_unit())); }
CrH crh_err(CrH value) { return crh_box(cr_err(value ? *value : cr_unit())); }
CrH crh_unknown(const char *tag, CrH value) {
    return crh_box(cr_unknown(tag, value ? *value : cr_unit()));
}
CrH crh_null(void) { return crh_box(cr_null()); }
CrH crh_caps(void) { return crh_box(cr_caps()); }

CrH crh_copy(CrH value) {
    if (!value || value->tag == CR_UNIT) return &ceru_unit_value;
    if (value->tag == CR_BOOL) return value->u.b ? &crh_true_storage : &crh_false_storage;
    if (value->tag == CR_TEXT) return cr_text_handle_cached(value->u.str);
    return crh_box(*value);
}
void crh_field_into(CrH base, const char *name, CrH out) {
    *out = cr_field(base ? *base : cr_unit(), name);
}
void crh_optional_field_into(CrH base, const char *name, CrH out) {
    *out = cr_optional_field(base ? *base : cr_unit(), name);
}
void crh_item_into(CrH value, size_t index, CrH out) {
    *out = cr_item(value ? *value : cr_unit(), index);
}
void crh_iter_get_into(CrH value, size_t index, CrH out) {
    *out = cr_iter_get(value ? *value : cr_unit(), index);
}
void crh_unary_into(const char *op, CrH value, CrH out) {
    CrValue input = value ? *value : cr_unit();
    if (strcmp(op, "!") == 0) {
        *out = cr_not(input);
    } else if (strcmp(op, "-") == 0) {
        *out = cr_neg(input);
    } else {
        *out = cr_unit();
    }
}
void crh_concat_into(CrH left, CrH right, CrH out) {
    *out = cr_concat(left ? *left : cr_unit(), right ? *right : cr_unit());
}

CrH crh_concat_parts(CrH *parts, size_t count) {
    CrValue buf[16];
    CrValue *values = count <= 16 ? buf : (CrValue *)malloc(sizeof(CrValue) * count);
    if (!values) cr_fail("R0007", "out of memory");
    for (size_t i = 0; i < count; i++) values[i] = parts[i] ? *parts[i] : cr_unit();
    CrValue out = cr_concat_parts(count, values);
    if (values != buf) free(values);
    return cr_text_handle_cached(out.u.str);
}

CrH crh_cell_new(CrH value) { return crh_box(value ? *value : cr_unit()); }
CrH crh_cell_get(CrH cell) { return crh_box(cell ? *cell : cr_unit()); }
void crh_cell_get_into(CrH cell, CrH out) { *out = cell ? *cell : cr_unit(); }
void crh_cell_set(CrH cell, CrH value) {
    if (cell && value) *cell = *value;
}
void crh_assign(CrH cell, CrH value) {
    if (cell && value) *cell = *value;
}

CrH crh_bytes_new(void) { return crh_box(cr_bytes_new()); }
CrH crh_map_new(void) { return crh_box(cr_map_new()); }
CrH crh_seq_new(void) { return crh_box(cr_seq_new()); }
CrH crh_i64seq_new(void) { return crh_box(cr_i64seq_new()); }
CrH crh_i64seq_with_capacity(int64_t count) { return crh_box(cr_i64seq_with_capacity((size_t)count)); }
CrH crh_i64seq_filled(int64_t count, int64_t value) { return crh_box(cr_i64seq_filled((size_t)count, (long long)value)); }
CrH crh_i64map_new(void) { return crh_box(cr_i64map_new()); }
CrH crh_text_i64map_new(void) { return crh_box(cr_text_i64map_new()); }
CrH crh_text_i64map_with_capacity(int64_t count) { return crh_box(cr_text_i64map_with_capacity((size_t)count)); }
CrH crh_i64map_with_capacity(int64_t count) { return crh_box(cr_i64map_with_capacity((size_t)count)); }
int crh_i64map_get(CrMap *map, int64_t key, int64_t *out) {
    long long value = 0;
    if (!map || !cr_map_i64_get(map, (long long)key, &value)) return 0;
    *out = (int64_t)value;
    return 1;
}
void crh_i64map_insert(CrMap *map, int64_t key, int64_t value) {
    if (!map) cr_fail("R0007", "map is null");
    cr_map_i64_insert(map, (long long)key, (long long)value);
}
void crh_i64seq_grow(CrSeq *seq) { cr_i64seq_grow(seq); }
CrH crh_native_seq_new(int64_t fields, const unsigned char *kinds, const char *type, const char **names) { return crh_box(cr_native_seq_new((size_t)fields, kinds, type, names)); }
CrH crh_native_seq_with_capacity(int64_t fields, const unsigned char *kinds, const char *type, const char **names, int64_t count) { return crh_box(cr_native_seq_with_capacity((size_t)fields, kinds, type, names, (size_t)count)); }
void crh_native_seq_grow(CrSeq *seq) { cr_native_seq_grow(seq); }
CrH crh_seq_from(size_t len, CrH *items) {
    CrValue *values = crh_values(items, len);
    CrValue out = cr_seq_from(len, values);
    free(values);
    return crh_box(out);
}
CrH crh_tuple_from(size_t len, CrH *items) {
    CrValue *values = crh_values(items, len);
    CrValue out = len ? cr_tuple_new(len, values) : cr_unit();
    free(values);
    return crh_box(out);
}
CrH crh_range(CrH start, CrH end, int inclusive) {
    return crh_box(cr_range(start ? *start : cr_unit(), end ? *end : cr_unit(), inclusive));
}
CrH crh_obj_new(const char *type, const char *variant, size_t len,
                const char **names, CrH *fields) {
    CrValue small[16];
    CrValue *values = small;
    if (len > 16) values = (CrValue *)malloc(sizeof(CrValue) * len);
    if (!values) cr_fail("R0007", "out of memory");
    for (size_t i = 0; i < len; i++) values[i] = fields[i] ? *fields[i] : cr_unit();
    CrValue out = cr_obj_new(type, variant, len, names, values);
    if (values != small) free(values);
    return crh_box(out);
}
CrH crh_enum_new(const char *type, const char *variant, size_t len,
                 const char **names, CrH *fields) {
    CrValue small[16];
    CrValue *values = small;
    if (len > 16) values = (CrValue *)malloc(sizeof(CrValue) * len);
    if (!values) cr_fail("R0007", "out of memory");
    for (size_t i = 0; i < len; i++) values[i] = fields[i] ? *fields[i] : cr_unit();
    CrValue out = cr_enum_new(type, variant, len, names, values);
    if (values != small) free(values);
    return crh_box(out);
}

CrH crh_obj_new_values(const char *type, const char *variant, size_t len,
                       const char **names, CrValue *values) {
    return crh_box(cr_obj_new(type, variant, len, names, values));
}
CrH crh_enum_new_values(const char *type, const char *variant, size_t len,
                        const char **names, CrValue *values) {
    return crh_box(cr_enum_new(type, variant, len, names, values));
}

void crh_intern_static(CrStr *s) { cr_intern_register(s); }

CrH crh_text_from_bytes(CrH value) {
    CrValue out;
    if (!value || !cr_text_from_utf8(*value, &out)) return NULL;
    return cr_text_handle_cached(out.u.str);
}

CrH crh_text_from_bytes_range(CrH value, int64_t start, int64_t count) {
    if (!value) return NULL;
    return cr_text_handle_from_utf8_range(*value, (long long)start, (long long)count);
}

CrH crh_text_from_bytes_raw(CrH value) {
    CrValue out;
    if (!value || !cr_text_from_utf8(*value, &out)) return NULL;
    return cr_text_handle_cached(out.u.str);
}

CrH crh_text_bytes(CrH value) {
    if (!value) return NULL;
    return cr_text_bytes_cached(*value);
}

CrH crh_field(CrH base, const char *name) {
    return crh_box(cr_field(base ? *base : cr_unit(), name));
}
int crh_map_get_into(CrH handle, CrH key, CrH out) {
    if (!handle || !key || !out) return 0;
    return cr_map_get_value(*handle, *key, out);
}
int crh_map_get_text_i64(CrH handle, CrH key, int64_t *out) {
    CrValue value;
    if (!handle || !key || !out) return 0;
    if (!cr_map_get_value(*handle, *key, &value) || value.tag != CR_INT) return 0;
    *out = value.u.i;
    return 1;
}

void crh_map_insert_text_i64(CrH handle, CrH key, int64_t value) {
    CrValue old;
    if (!handle || !key) return;
    (void)cr_map_insert_value(*handle, *key, cr_int(value), &old);
}

int64_t crh_map_add_text_i64(CrH handle, CrH key, int64_t base, int64_t delta) {
    if (!handle || !key || handle->tag != CR_MAP) return base;
    return cr_map_add_text_i64(handle->u.map, *key, base, delta);
}

int64_t crh_i64map_add(CrH handle, int64_t key, int64_t base, int64_t delta) {
    if (!handle || handle->tag != CR_MAP) return base;
    return cr_i64map_add_value(handle->u.map, key, base, delta);
}

CrH crh_map_insert(CrH handle, CrH key, CrH value) {
    CrValue old;
    if (handle && key && value && cr_map_insert_value(*handle, *key, *value, &old)) {
        return crh_box(cr_some(old));
    }
    return crh_none();
}
CrH crh_optional_field(CrH base, const char *name) {
    return crh_box(cr_optional_field(base ? *base : cr_unit(), name));
}
CrH crh_field_ptr(CrH base, const char *name) {
    return (CrH)cr_field_ptr(base, name);
}
CrH crh_index(CrH base, CrH index) {
    return crh_box(cr_index(base ? *base : cr_unit(), index ? *index : cr_unit()));
}
void crh_index_into(CrH base, CrH index, CrH out) {
    *out = cr_index(base ? *base : cr_unit(), index ? *index : cr_unit());
}
CrH crh_index_ptr(CrH base, CrH index) {
    return (CrH)cr_index_ptr(base, index ? *index : cr_unit());
}
CrH crh_item(CrH value, size_t index) {
    return crh_box(cr_item(value ? *value : cr_unit(), index));
}
int crh_tag(CrH value) { return value ? (int)value->tag : 0; }
int crh_type_is(CrH value, const char *name) {
    if (!value || value->tag != CR_OBJ || !value->u.obj->type) return 0;
    return strcmp(value->u.obj->type, name) == 0;
}
int crh_is_tag(CrH value, int tag) { return value && (int)value->tag == tag; }
CrH crh_arg(CrH *args, size_t argc, size_t index) {
    return index < argc && args && args[index] ? crh_box(*args[index]) : crh_unit();
}
size_t crh_len(CrH value) { return cr_len(value ? *value : cr_unit()); }
size_t crh_iter_len(CrH value) { return cr_iter_len(value ? *value : cr_unit()); }
CrH crh_iter_get(CrH value, size_t index) {
    return crh_box(cr_iter_get(value ? *value : cr_unit(), index));
}
CrH crh_iter_ptr(CrH value, size_t index) {
    return (CrH)cr_iter_ptr(value ? *value : cr_unit(), index);
}

CrH crh_unary(const char *op, CrH value) {
    if (strcmp(op, "!") == 0) return crh_box(cr_not(value ? *value : cr_unit()));
    if (strcmp(op, "-") == 0) return crh_box(cr_neg(value ? *value : cr_unit()));
    return crh_box(cr_unit());
}
void crh_binary_into(const char *op, CrH left, CrH right, CrH out) {
    *out = cr_binary(op, left ? *left : cr_unit(), right ? *right : cr_unit());
}
CrH crh_binary(const char *op, CrH left, CrH right) {
    CrH out = crh_box(cr_unit());
    crh_binary_into(op, left, right, out);
    return out;
}
int crh_truth(CrH value) { return cr_truth(value ? *value : cr_unit()); }
int crh_equal(CrH left, CrH right) {
    return cr_equal(left ? *left : cr_unit(), right ? *right : cr_unit());
}
int crh_compare(CrH left, CrH right) {
    return cr_compare(left ? *left : cr_unit(), right ? *right : cr_unit());
}
CrH crh_concat(CrH left, CrH right) {
    return crh_box(cr_concat(left ? *left : cr_unit(), right ? *right : cr_unit()));
}

CrH crh_cast(CrH value, const char *target) {
    return crh_box(cr_cast(value ? *value : cr_unit(), target));
}
CrH crh_cast_checked(CrH value, const char *target) {
    return crh_box(cr_cast_checked(value ? *value : cr_unit(), target));
}
CrH crh_cast_force(CrH value, const char *target) {
    return crh_box(cr_cast_force(value ? *value : cr_unit(), target));
}
int crh_is(CrH value, const char *target) {
    return cr_truth(cr_is(value ? *value : cr_unit(), target));
}
int crh_is_variant(CrH value, const char *variant) {
    return cr_is_variant(value ? *value : cr_unit(), variant);
}
CrH crh_unknown_payload(CrH value) {
    return crh_box(cr_unknown_payload(value ? *value : cr_unit()));
}

int crh_option_some(CrH value) {
    if (!value || value->tag != CR_OBJ || strcmp(value->u.obj->type, "Option") != 0) return 0;
    return strcmp(value->u.obj->variant, "Some") == 0;
}
CrH crh_option_value(CrH value) {
    if (!value || value->tag != CR_OBJ || value->u.obj->len == 0) return crh_unit();
    return crh_box(value->u.obj->fields[0]);
}
int crh_result_ok(CrH value) {
    if (!value || value->tag != CR_OBJ || strcmp(value->u.obj->type, "Result") != 0) return 0;
    return strcmp(value->u.obj->variant, "Ok") == 0;
}
CrH crh_result_value(CrH value) {
    if (!value || value->tag != CR_OBJ || value->u.obj->len == 0) return crh_unit();
    return crh_box(value->u.obj->fields[0]);
}

CrH crh_call_builtin(const char *name, CrH *args, size_t argc) {
    CrValue *values = crh_values(args, argc);
    CrValue out = cr_call_builtin(name, values, argc);
    free(values);
    return crh_box(out);
}
typedef void *(*CrHMethodFn)(void *recv, void **args, size_t argc);
#define CRH_METHOD_CAP 512
static CrHMethodFn crh_method_fns[CRH_METHOD_CAP];
static const char *crh_method_types[CRH_METHOD_CAP];
static const char *crh_method_names[CRH_METHOD_CAP];
static size_t crh_method_count = 0;

void crh_register_method(const char *type, const char *name, void *fn) {
    if (crh_method_count < CRH_METHOD_CAP) {
        crh_method_types[crh_method_count] = type;
        crh_method_names[crh_method_count] = name;
        crh_method_fns[crh_method_count] = (CrHMethodFn)fn;
        crh_method_count++;
    }
}

static CrH crh_dispatch_handle_method(CrH receiver, const char *name, CrH *args, size_t argc) {
    if (!receiver || receiver->tag != CR_OBJ || !receiver->u.obj->type) return NULL;
    for (size_t i = 0; i < crh_method_count; i++) {
        if (strcmp(crh_method_types[i], receiver->u.obj->type) != 0) continue;
        if (strcmp(crh_method_names[i], name) != 0) continue;
        void *out = crh_method_fns[i](receiver, (void **)args, argc);
        return out ? (CrH)out : crh_unit();
    }
    return NULL;
}

CrH crh_call_method(CrH receiver, const char *name, CrH *args, size_t argc) {
    CrH handled = crh_dispatch_handle_method(receiver, name, args, argc);
    if (handled) return handled;
    CrValue *values = crh_values(args, argc);
    CrValue out = cr_call_method(receiver ? *receiver : cr_unit(), name, values, argc);
    free(values);
    return crh_box(out);
}
CrH crh_int_arith_typed(CrH receiver, const char *name, CrH *args, size_t argc, const char *type) {
    CrValue *values = crh_values(args, argc);
    CrValue rhs = (values != NULL && argc > 0) ? values[0] : cr_unit();
    CrValue out = cr_int_arith_typed(receiver ? *receiver : cr_unit(), name, rhs, type);
    free(values);
    return crh_box(out);
}

CrH crh_optional_method(CrH receiver, const char *name, CrH *args, size_t argc) {
    CrH handled = crh_dispatch_handle_method(receiver, name, args, argc);
    if (handled) return handled;
    CrValue *values = crh_values(args, argc);
    CrValue out = cr_optional_method(receiver ? *receiver : cr_unit(), name, values, argc);
    free(values);
    return crh_box(out);
}
CrH crh_call_static(const char *type, const char *name, CrH *args, size_t argc) {
    CrValue *values = crh_values(args, argc);
    CrValue out = cr_call_static(type, name, values, argc);
    free(values);
    return crh_box(out);
}

CrH crh_closure_new(void *fn, CrH env) {
    const char *names[] = {"fn", "env"};
    CrValue fields[] = {
        cr_int((long long)(intptr_t)fn),
        env ? *env : cr_unit(),
    };
    return crh_box(cr_obj_new("__Closure", "", 2, names, fields));
}
CrH crh_call_value(CrH fn, CrH *args, size_t argc) {
    CrValue *values = crh_values(args, argc);
    CrValue out = cr_call_value(fn ? *fn : cr_unit(), values, argc);
    free(values);
    return crh_box(out);
}

void crh_fail(const char *code, const char *message) {
    cr_fail(code, "%s", message);
}
void crh_assume(CrH value) { cr_assume(value ? *value : cr_unit()); }
void crh_assert(CrH value, CrH message) {
    cr_assert(value ? *value : cr_unit(), message ? *message : cr_unit());
}
void crh_print(CrH value, int stderr_mode) {
    cr_print(value ? *value : cr_unit(), stderr_mode);
}
void crh_set_args(int argc, char **argv) { cr_set_args(argc, argv); }

int crh_main_status(CrH result) {
    if (!result || result->tag != CR_OBJ || strcmp(result->u.obj->type, "Result") != 0)
        return 0;
    if (strcmp(result->u.obj->variant, "Ok") == 0) return 0;
    CrValue payload = result->u.obj->len ? result->u.obj->fields[0] : cr_unit();
    CrStr *rendered = cr_render(payload);
    fprintf(stderr, "\nerror: %s\n", rendered->data);
    return 1;
}

int crh_main_status_stdout(CrH result) {
    if (!result || result->tag != CR_OBJ || strcmp(result->u.obj->type, "Result") != 0)
        return 0;
    if (strcmp(result->u.obj->variant, "Ok") == 0) return 0;
    CrValue payload = result->u.obj->len ? result->u.obj->fields[0] : cr_unit();
    CrStr *rendered = cr_render(payload);
    printf("\nerror: %s", rendered->data);
    return 1;
}

int64_t crh_to_i64(CrH value) { return (int64_t)cr_to_i64(value ? *value : cr_unit()); }
int64_t crh_conn_fd(CrH value) {
    CrValue conn = value ? *value : cr_unit();
    return (int64_t)cr_to_i64(cr_field(conn, "fd"));
}
uint64_t crh_to_u64(CrH value) { return (uint64_t)cr_to_u64(value ? *value : cr_unit()); }
double crh_to_f64(CrH value) { return cr_to_f64(value ? *value : cr_unit()); }
float crh_to_f32(CrH value) { return cr_to_f32(value ? *value : cr_unit()); }
int crh_to_bool(CrH value) { return cr_to_bool(value ? *value : cr_unit()); }
const char *crh_to_cstr(CrH value) { return cr_to_cstr(value ? *value : cr_unit()); }
void *crh_to_ptr(CrH value) {
    return (void *)(intptr_t)cr_to_i64(value ? *value : cr_unit());
}
CrH crh_from_i64(int64_t value) { return crh_box(cr_from_i64((long long)value)); }
CrH crh_from_u64(uint64_t value) { return crh_box(cr_from_u64(value)); }
CrH crh_from_f64(double value) { return crh_box(cr_from_f64(value)); }
CrH crh_from_f32(float value) { return crh_box(cr_from_f32(value)); }
CrH crh_from_bool(int value) { return crh_box(cr_from_bool(value)); }
CrH crh_from_cstr(const char *value) { return crh_box(cr_from_cstr(value)); }
CrH crh_from_ptr(void *value) {
    return crh_box(cr_from_i64((long long)(intptr_t)value));
}
