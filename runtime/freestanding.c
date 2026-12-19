/* Freestanding process/runtime support for Cerulean native builds.
 *
 * This translation unit replaces the host C runtime (crt0 + libc) for
 * executables linked with the freestanding driver:
 *
 *   - `_start` decodes argc/argv/envp from the initial process stack, calls
 *     the generated `main`, and terminates through `exit_group`;
 *   - allocation is an mmap-backed arena (free is a no-op, realloc copies);
 *   - stdio is a small unbuffered layer over raw read/write/openat syscalls;
 *   - formatting implements the printf subset the Cerulean runtime uses;
 *   - environment, time, and directory services use raw syscalls.
 *
 * No libc symbol is used or linked. Services that require a real thread
 * runtime or the host network stack (pthreads, sockets, popen) terminate with
 * a diagnostic instead of silently degrading; programs using them must be
 * linked with the C runtime (`--link-c`).
 */

#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdarg.h>

#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <netdb.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

/* ---------------------------------------------------------------- syscalls */

static int crt_errno_value = 0;

int *__errno_location(void) { return &crt_errno_value; }

static long crt_syscall6(long n, long a, long b, long c, long d, long e, long f) {
    register long r10 __asm__("r10") = d;
    register long r8 __asm__("r8") = e;
    register long r9 __asm__("r9") = f;
    long result;
    __asm__ volatile("syscall"
                     : "=a"(result)
                     : "a"(n), "D"(a), "S"(b), "d"(c), "r"(r10), "r"(r8), "r"(r9)
                     : "rcx", "r11", "memory");
    if (result < 0 && result > -4096) {
        crt_errno_value = (int)-result;
        return -1;
    }
    return result;
}

static long crt_syscall3(long n, long a, long b, long c) {
    return crt_syscall6(n, a, b, c, 0, 0, 0);
}

#define CRT_SYS_READ 0
#define CRT_SYS_WRITE 1
#define CRT_SYS_OPENAT 257
#define CRT_SYS_CLOSE 3
#define CRT_SYS_LSEEK 8
#define CRT_SYS_MMAP 9
#define CRT_SYS_CLOCK_GETTIME 228
#define CRT_SYS_NANOSLEEP 35
#define CRT_SYS_EXIT_GROUP 231
#define CRT_SYS_GETPID 39
#define CRT_SYS_GETCWD 79
#define CRT_SYS_RT_SIGACTION 13

#define CRT_AT_FDCWD (-100)
#define CRT_O_RDONLY 0
#define CRT_O_WRONLY 1
#define CRT_O_RDWR 2
#define CRT_O_CREAT 64
#define CRT_O_TRUNC 512
#define CRT_O_APPEND 1024

static int crt_open_flags(const char *mode) {
    int flags = CRT_O_RDONLY;
    if (mode == NULL || mode[0] == 'r') {
        flags = (mode != NULL && mode[1] == '+') ? CRT_O_RDWR : CRT_O_RDONLY;
    } else if (mode[0] == 'w') {
        flags = (mode[1] == '+') ? CRT_O_RDWR : CRT_O_WRONLY;
        flags |= CRT_O_CREAT | CRT_O_TRUNC;
    } else if (mode[0] == 'a') {
        flags = (mode[1] == '+') ? CRT_O_RDWR : CRT_O_WRONLY;
        flags |= CRT_O_CREAT | CRT_O_APPEND;
    }
    return flags;
}

static void crt_write_all(int fd, const void *data, size_t len) {
    const unsigned char *p = (const unsigned char *)data;
    while (len > 0) {
        long n = crt_syscall3(CRT_SYS_WRITE, fd, (long)p, (long)len);
        if (n <= 0) return;
        p += (size_t)n;
        len -= (size_t)n;
    }
}

__attribute__((noreturn)) static void crt_unsupported(const char *what) {
    const char *prefix = "cerulean freestanding runtime: unsupported service: ";
    const char *suffix = "; rebuild with --link-c\n";
    crt_write_all(2, prefix, strlen(prefix));
    crt_write_all(2, what, strlen(what));
    crt_write_all(2, suffix, strlen(suffix));
    crt_syscall3(CRT_SYS_EXIT_GROUP, 70, 0, 0);
    for (;;) {
    }
}

void exit(int status) {
    crt_syscall3(CRT_SYS_EXIT_GROUP, status, 0, 0);
    for (;;) {
    }
}

void _exit(int status) { exit(status); }

void abort(void) {
    crt_write_all(2, "abort\n", 6);
    exit(134);
}

/* ------------------------------------------------------------------- memory */

typedef struct crt_heap_chunk {
    struct crt_heap_chunk *next;
    size_t used;
    size_t cap;
} crt_heap_chunk;

static crt_heap_chunk *crt_heap = NULL;

static void *crt_map(size_t len) {
    long result = crt_syscall6(CRT_SYS_MMAP, 0, (long)len, 3 /* RW */, 0x22 /* private|anon */, -1, 0);
    if (result < 0) return NULL;
    return (void *)result;
}

void *malloc(size_t size) {
    if (size == 0) size = 1;
    size = (size + 15u) & ~(size_t)15u;
    size_t need = size + 16u;
    crt_heap_chunk *chunk = crt_heap;
    if (chunk == NULL || chunk->cap - chunk->used < need) {
        size_t cap = need > (1u << 20) ? need + sizeof(crt_heap_chunk) : (1u << 20);
        chunk = (crt_heap_chunk *)crt_map(cap);
        if (chunk == NULL) exit(71);
        chunk->next = crt_heap;
        chunk->used = sizeof(crt_heap_chunk);
        chunk->cap = cap;
        crt_heap = chunk;
    }
    unsigned char *base = (unsigned char *)chunk + chunk->used;
    chunk->used += need;
    size_t *header = (size_t *)base;
    header[0] = size;
    return base + 16;
}

void free(void *ptr) { (void)ptr; }

void *calloc(size_t count, size_t size) {
    if (size != 0 && count > (size_t)-1 / size) exit(71);
    size_t total = count * size;
    unsigned char *p = (unsigned char *)malloc(total);
    if (p != NULL) memset(p, 0, total);
    return p;
}

void *realloc(void *ptr, size_t size) {
    if (ptr == NULL) return malloc(size);
    if (size == 0) return NULL;
    size_t *header = (size_t *)ptr - 2;
    size_t old = header[0];
    if (size <= old) return ptr;
    void *next = malloc(size);
    if (next == NULL) return NULL;
    memcpy(next, ptr, old);
    free(ptr);
    return next;
}

/* ------------------------------------------------------------------ strings */

size_t strlen(const char *s) {
    size_t n = 0;
    while (s != NULL && s[n] != '\0') n++;
    return n;
}

int strcmp(const char *a, const char *b) {
    while (*a != '\0' && *a == *b) {
        a++;
        b++;
    }
    return (int)(unsigned char)*a - (int)(unsigned char)*b;
}

int strncmp(const char *a, const char *b, size_t n) {
    size_t i = 0;
    while (i < n && a[i] != '\0' && a[i] == b[i]) i++;
    if (i == n) return 0;
    return (int)(unsigned char)a[i] - (int)(unsigned char)b[i];
}

char *strcpy(char *dst, const char *src) {
    char *out = dst;
    while ((*dst++ = *src++) != '\0') {
    }
    return out;
}

char *strncpy(char *dst, const char *src, size_t n) {
    size_t i = 0;
    while (i < n && src[i] != '\0') {
        dst[i] = src[i];
        i++;
    }
    while (i < n) dst[i++] = '\0';
    return dst;
}

char *strchr(const char *s, int c) {
    char target = (char)c;
    for (;; s++) {
        if (*s == target) return (char *)s;
        if (*s == '\0') return NULL;
    }
}

char *strrchr(const char *s, int c) {
    char target = (char)c;
    const char *last = NULL;
    for (;; s++) {
        if (*s == target) last = s;
        if (*s == '\0') break;
    }
    return (char *)last;
}

char *strstr(const char *haystack, const char *needle) {
    size_t n = strlen(needle);
    if (n == 0) return (char *)haystack;
    for (; *haystack != '\0'; haystack++) {
        if (strncmp(haystack, needle, n) == 0) return (char *)haystack;
    }
    return NULL;
}

void *memcpy(void *dst, const void *src, size_t n) {
    unsigned char *d = (unsigned char *)dst;
    const unsigned char *s = (const unsigned char *)src;
    while (n--) *d++ = *s++;
    return dst;
}

void *memmove(void *dst, const void *src, size_t n) {
    unsigned char *d = (unsigned char *)dst;
    const unsigned char *s = (const unsigned char *)src;
    if (d == s || n == 0) return dst;
    if (d < s) {
        while (n--) *d++ = *s++;
    } else {
        d += n;
        s += n;
        while (n--) *--d = *--s;
    }
    return dst;
}

void *memset(void *dst, int c, size_t n) {
    unsigned char *d = (unsigned char *)dst;
    while (n--) *d++ = (unsigned char)c;
    return dst;
}

int memcmp(const void *a, const void *b, size_t n) {
    const unsigned char *x = (const unsigned char *)a;
    const unsigned char *y = (const unsigned char *)b;
    while (n--) {
        if (*x != *y) return (int)*x - (int)*y;
        x++;
        y++;
    }
    return 0;
}

int tolower(int c) { return (c >= 'A' && c <= 'Z') ? c + 32 : c; }
int toupper(int c) { return (c >= 'a' && c <= 'z') ? c - 32 : c; }

double fmod(double x, double y) {
    if (y == 0.0) return 0.0;
    long long q = (long long)(x / y);
    double r = x - (double)q * y;
    while (r >= y) r -= y;
    while (r <= -y) r += y;
    return r;
}

char *strerror(int code) {
    static char buffer[32];
    switch (code) {
    case 0: return "success";
    case ENOENT: return "no such file or directory";
    case EACCES: return "permission denied";
    case ENOMEM: return "out of memory";
    case EINVAL: return "invalid argument";
    case EISDIR: return "is a directory";
    case ENOTDIR: return "not a directory";
    default: break;
    }
    buffer[0] = 'e';
    buffer[1] = 'r';
    buffer[2] = 'r';
    buffer[3] = 'o';
    buffer[4] = 'r';
    buffer[5] = ' ';
    int v = code < 0 ? -code : code;
    char digits[12];
    int n = 0;
    do {
        digits[n++] = (char)('0' + v % 10);
        v /= 10;
    } while (v != 0);
    int i = 6;
    while (n > 0) buffer[i++] = digits[--n];
    buffer[i] = '\0';
    return buffer;
}

/* ------------------------------------------------------------------ numbers */

static long double crt_pow10(int exponent) {
    long double result = 1.0L;
    long double base = 10.0L;
    int e = exponent < 0 ? -exponent : exponent;
    while (e > 0) {
        if (e & 1) result *= base;
        base *= base;
        e >>= 1;
    }
    if (exponent < 0 && result != 0.0L) result = 1.0L / result;
    return result;
}

double strtod(const char *text, char **end) {
    const char *p = text;
    while (*p == ' ' || *p == '\t' || *p == '\n') p++;
    int negative = 0;
    if (*p == '+' || *p == '-') {
        negative = *p == '-';
        p++;
    }
    unsigned long long mantissa = 0;
    int digits = 0;
    int exponent = 0;
    while (*p >= '0' && *p <= '9') {
        if (digits < 19) {
            mantissa = mantissa * 10u + (unsigned)(*p - '0');
            if (mantissa != 0) digits++;
        } else {
            exponent++;
        }
        p++;
    }
    if (*p == '.') {
        p++;
        while (*p >= '0' && *p <= '9') {
            if (digits < 19) {
                mantissa = mantissa * 10u + (unsigned)(*p - '0');
                if (mantissa != 0) digits++;
                exponent--;
            }
            p++;
        }
    }
    if (*p == 'e' || *p == 'E') {
        const char *mark = p;
        p++;
        int exp_negative = 0;
        if (*p == '+' || *p == '-') {
            exp_negative = *p == '-';
            p++;
        }
        int value = 0;
        int seen = 0;
        while (*p >= '0' && *p <= '9') {
            value = value * 10 + (*p - '0');
            seen = 1;
            p++;
        }
        if (!seen) p = mark;
        exponent += exp_negative ? -value : value;
    }
    long double value = (long double)mantissa;
    if (exponent != 0) value *= crt_pow10(exponent);
    if (negative) value = -value;
    if (end != NULL) *end = (char *)p;
    return (double)value;
}

/* --------------------------------------------------------------- formatting */

typedef struct crt_sink {
    char *buffer;
    size_t cap;
    size_t len;
} crt_sink;

static void sink_char(crt_sink *sink, char c) {
    if (sink->buffer != NULL && sink->len + 1 < sink->cap) sink->buffer[sink->len] = c;
    sink->len++;
}

static void sink_text(crt_sink *sink, const char *text) {
    while (*text != '\0') sink_char(sink, *text++);
}

static void sink_pad(crt_sink *sink, char c, int count) {
    while (count-- > 0) sink_char(sink, c);
}

static int decimal_digits(unsigned long long value, char *out) {
    char tmp[24];
    int n = 0;
    do {
        tmp[n++] = (char)('0' + value % 10u);
        value /= 10u;
    } while (value != 0);
    for (int i = 0; i < n; i++) out[i] = tmp[n - 1 - i];
    return n;
}

static int hex_digits(unsigned long long value, char *out, int upper) {
    const char *digits = upper ? "0123456789ABCDEF" : "0123456789abcdef";
    char tmp[24];
    int n = 0;
    do {
        tmp[n++] = digits[value & 15u];
        value >>= 4;
    } while (value != 0);
    for (int i = 0; i < n; i++) out[i] = tmp[n - 1 - i];
    return n;
}

/* Produce significant decimal digits of |x| as `count` characters.  `x` is
 * assumed finite and nonzero.  Returns the decimal exponent e with
 * |x| = 0.d1d2... * 10^e. */
static int float_digits(long double x, char *digits, int count) {
    int exponent = 0;
    if (x >= 1.0L) {
        while (x >= 10.0L) {
            x /= 10.0L;
            exponent++;
        }
        exponent++;
    } else {
        while (x < 1.0L) {
            x *= 10.0L;
            exponent--;
        }
        exponent++;
    }
    for (int i = 0; i < count; i++) {
        int d = (int)x;
        if (d < 0) d = 0;
        if (d > 9) d = 9;
        digits[i] = (char)('0' + d);
        x = (x - (long double)d) * 10.0L;
    }
    return exponent;
}

static void emit_decimal(crt_sink *sink, double value, int precision, char conv) {
    if (value != value) {
        sink_text(sink, "nan");
        return;
    }
    if (value > 1.0e308 || value < -1.0e308) {
        sink_text(sink, value < 0 ? "-inf" : "inf");
        return;
    }
    int negative = 0;
    if (value < 0.0) {
        negative = 1;
        value = -value;
    }
    long double x = (long double)value;
    if (conv == 'f' || conv == 'F') {
        if (precision < 0) precision = 6;
        if (precision > 17) precision = 17;
        if (negative) sink_char(sink, '-');
        unsigned long long integer = (unsigned long long)x;
        long double fraction = x - (long double)integer;
        char digits[32];
        int count = precision + 1;
        float_digits(fraction, digits, count);
        char int_text[24];
        int int_len = decimal_digits(integer, int_text);
        for (int i = 0; i < int_len; i++) sink_char(sink, int_text[i]);
        if (precision > 0) {
            sink_char(sink, '.');
            for (int i = 0; i < precision; i++) sink_char(sink, digits[i]);
        }
        return;
    }
    if (precision < 0) precision = 6;
    if (precision == 0) precision = 1;
    if (precision > 17) precision = 17;
    char digits[24];
    int exponent = float_digits(x, digits, precision + 1);
    /* Round the last significant digit. */
    if (digits[precision] >= '5') {
        int i = precision - 1;
        while (i >= 0) {
            if (digits[i] != '9') {
                digits[i]++;
                break;
            }
            digits[i] = '0';
            i--;
        }
        if (i < 0) {
            digits[0] = '1';
            exponent++;
        }
    }
    if (conv == 'g' || conv == 'G') {
        int use_exponent = exponent < -4 || exponent > precision;
        int last = precision - 1;
        while (last > 0 && digits[last] == '0') last--;
        if (negative) sink_char(sink, '-');
        if (use_exponent) {
            sink_char(sink, digits[0]);
            if (last > 0) {
                sink_char(sink, '.');
                for (int i = 1; i <= last; i++) sink_char(sink, digits[i]);
            }
            sink_char(sink, conv == 'G' ? 'E' : 'e');
            int e = exponent - 1;
            sink_char(sink, e < 0 ? '-' : '+');
            if (e < 0) e = -e;
            if (e < 10) sink_char(sink, '0');
            char text[8];
            int n = decimal_digits((unsigned long long)e, text);
            for (int i = 0; i < n; i++) sink_char(sink, text[i]);
        } else if (exponent <= 0) {
            sink_text(sink, "0.");
            sink_pad(sink, '0', -exponent);
            for (int i = 0; i <= last; i++) sink_char(sink, digits[i]);
        } else {
            for (int i = 0; i < exponent; i++) {
                sink_char(sink, i <= last ? digits[i] : '0');
            }
            if (last >= exponent) {
                sink_char(sink, '.');
                for (int i = exponent; i <= last; i++) sink_char(sink, digits[i]);
            }
        }
        return;
    }
    int decimals = precision - 1;
    /* %e */
    if (negative) sink_char(sink, '-');
    sink_char(sink, digits[0]);
    if (decimals > 0) {
        sink_char(sink, '.');
        for (int i = 1; i <= decimals; i++) sink_char(sink, digits[i]);
    }
    sink_char(sink, 'e');
    int e = exponent - 1;
    sink_char(sink, e < 0 ? '-' : '+');
    if (e < 0) e = -e;
    if (e < 10) sink_char(sink, '0');
    char text[8];
    int n = decimal_digits((unsigned long long)e, text);
    for (int i = 0; i < n; i++) sink_char(sink, text[i]);
}

static int crt_vformat(crt_sink *sink, const char *fmt, va_list ap) {
    for (const char *p = fmt; *p != '\0'; p++) {
        if (*p != '%') {
            sink_char(sink, *p);
            continue;
        }
        p++;
        if (*p == '%') {
            sink_char(sink, '%');
            continue;
        }
        int left = 0;
        int zero = 0;
        for (;; p++) {
            if (*p == '-') {
                left = 1;
            } else if (*p == '0') {
                zero = 1;
            } else if (*p == '+' || *p == ' ' || *p == '#') {
                /* accepted, ignored */
            } else {
                break;
            }
        }
        int width = 0;
        if (*p == '*') {
            width = va_arg(ap, int);
            p++;
        } else {
            while (*p >= '0' && *p <= '9') {
                width = width * 10 + (*p - '0');
                p++;
            }
        }
        int precision = -1;
        if (*p == '.') {
            p++;
            precision = 0;
            if (*p == '*') {
                precision = va_arg(ap, int);
                p++;
            } else {
                while (*p >= '0' && *p <= '9') {
                    precision = precision * 10 + (*p - '0');
                    p++;
                }
            }
        }
        int length = 0;
        if (*p == 'l') {
            length = 1;
            p++;
            if (*p == 'l') {
                length = 2;
                p++;
            }
        } else if (*p == 'h') {
            length = -1;
            p++;
            if (*p == 'h') {
                length = -2;
                p++;
            }
        } else if (*p == 'z' || *p == 'j' || *p == 't') {
            length = 3;
            p++;
        }
        char conv = *p;
        if (conv == '\0') break;
        char text[64];
        int text_len = 0;
        int numeric = 0;
        if (conv == 's') {
            const char *s = va_arg(ap, const char *);
            if (s == NULL) s = "(null)";
            int n = (int)strlen(s);
            if (precision >= 0 && precision < n) n = precision;
            if (!left) sink_pad(sink, ' ', width - n);
            for (int i = 0; i < n; i++) sink_char(sink, s[i]);
            if (left) sink_pad(sink, ' ', width - n);
            continue;
        }
        if (conv == 'c') {
            char c = (char)va_arg(ap, int);
            if (!left) sink_pad(sink, ' ', width - 1);
            sink_char(sink, c);
            if (left) sink_pad(sink, ' ', width - 1);
            continue;
        }
        if (conv == 'd' || conv == 'i' || conv == 'u' || conv == 'x' || conv == 'X' || conv == 'o') {
            long long signed_value = 0;
            unsigned long long value = 0;
            if (conv == 'd' || conv == 'i') {
                if (length == 2 || length == 1 || length == 3) {
                    signed_value = va_arg(ap, long long);
                } else if (length == -1 || length == -2) {
                    signed_value = (short)va_arg(ap, int);
                } else {
                    signed_value = va_arg(ap, int);
                }
                value = signed_value < 0 ? (unsigned long long)(-(signed_value + 1)) + 1u
                                         : (unsigned long long)signed_value;
                if (signed_value < 0) text[text_len++] = '-';
            } else {
                if (length == 2 || length == 1 || length == 3) {
                    value = va_arg(ap, unsigned long long);
                } else if (length == -1 || length == -2) {
                    value = (unsigned short)va_arg(ap, unsigned int);
                } else {
                    value = va_arg(ap, unsigned int);
                }
            }
            numeric = 1;
            char digits[24];
            int n;
            if (conv == 'x' || conv == 'X') {
                n = hex_digits(value, digits, conv == 'X');
            } else if (conv == 'o') {
                char reversed[24];
                int r = 0;
                do {
                    reversed[r++] = (char)('0' + (value & 7u));
                    value >>= 3u;
                } while (value != 0);
                n = 0;
                while (r > 0) digits[n++] = reversed[--r];
            } else {
                n = decimal_digits(value, digits);
            }
            while (precision > n) digits[--precision] = '0';
            (void)precision;
            for (int i = 0; i < n; i++) text[text_len++] = digits[i];
            if (left) {
                for (int i = 0; i < text_len; i++) sink_char(sink, text[i]);
                sink_pad(sink, ' ', width - text_len);
            } else if (zero) {
                int pad = width - text_len;
                if (text[0] == '-') {
                    sink_char(sink, '-');
                    for (int i = 1; i < text_len; i++) sink_char(sink, text[i]);
                    sink_pad(sink, '0', pad);
                } else {
                    sink_pad(sink, '0', pad);
                    for (int i = 0; i < text_len; i++) sink_char(sink, text[i]);
                }
            } else {
                sink_pad(sink, ' ', width - text_len);
                for (int i = 0; i < text_len; i++) sink_char(sink, text[i]);
            }
            continue;
        }
        if (conv == 'p') {
            unsigned long long value = (unsigned long long)(uintptr_t)va_arg(ap, void *);
            char digits[24];
            int n = hex_digits(value, digits, 0);
            int total = n + 2;
            sink_text(sink, "0x");
            for (int i = 0; i < n; i++) sink_char(sink, digits[i]);
            (void)total;
            continue;
        }
        if (conv == 'f' || conv == 'F' || conv == 'e' || conv == 'E' || conv == 'g' || conv == 'G') {
            double value = va_arg(ap, double);
            emit_decimal(sink, value, precision, conv);
            continue;
        }
        sink_char(sink, '%');
        sink_char(sink, conv);
    }
    if (sink->buffer != NULL && sink->cap > 0) {
        size_t at = sink->len < sink->cap ? sink->len : sink->cap - 1;
        sink->buffer[at] = '\0';
    }
    return (int)sink->len;
}

int vsnprintf(char *buffer, size_t cap, const char *fmt, va_list ap) {
    crt_sink sink;
    sink.buffer = buffer;
    sink.cap = cap;
    sink.len = 0;
    return crt_vformat(&sink, fmt, ap);
}

int snprintf(char *buffer, size_t cap, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buffer, cap, fmt, ap);
    va_end(ap);
    return n;
}

/* -------------------------------------------------------------------- stdio */

typedef struct crt_file {
    int fd;
    int in_use;
} crt_file;

static crt_file crt_stdin_file = {0, 1};
static crt_file crt_stderr_file = {2, 1};
static crt_file crt_stdout_file = {1, 1};

FILE *stdin = (FILE *)&crt_stdin_file;
FILE *stderr = (FILE *)&crt_stderr_file;
FILE *stdout = (FILE *)&crt_stdout_file;

static crt_file *crt_file_of(FILE *file) { return (crt_file *)file; }

FILE *fopen(const char *path, const char *mode) {
    int flags = crt_open_flags(mode);
    long fd = crt_syscall6(CRT_SYS_OPENAT, CRT_AT_FDCWD, (long)path, flags, 438 /* 0666 */, 0, 0);
    if (fd < 0) return NULL;
    crt_file *file = (crt_file *)malloc(sizeof(crt_file));
    if (file == NULL) {
        crt_syscall3(CRT_SYS_CLOSE, fd, 0, 0);
        return NULL;
    }
    file->fd = (int)fd;
    file->in_use = 1;
    return (FILE *)file;
}

int fclose(FILE *file) {
    crt_file *handle = crt_file_of(file);
    if (handle == NULL) return -1;
    if (handle->in_use) crt_syscall3(CRT_SYS_CLOSE, handle->fd, 0, 0);
    if (file != stdin && file != stdout && file != stderr) free(handle);
    return 0;
}

int fflush(FILE *file) {
    (void)file;
    return 0;
}

size_t fwrite(const void *data, size_t size, size_t count, FILE *file) {
    crt_file *handle = crt_file_of(file);
    if (handle == NULL || size == 0 || count == 0) return 0;
    if (size != 0 && count > (size_t)-1 / size) return 0;
    size_t total = size * count;
    crt_write_all(handle->fd, data, total);
    return count;
}

size_t fread(void *data, size_t size, size_t count, FILE *file) {
    crt_file *handle = crt_file_of(file);
    if (handle == NULL || size == 0 || count == 0) return 0;
    size_t total = size * count;
    unsigned char *p = (unsigned char *)data;
    size_t got = 0;
    while (got < total) {
        long n = crt_syscall3(CRT_SYS_READ, handle->fd, (long)(p + got), (long)(total - got));
        if (n <= 0) break;
        got += (size_t)n;
    }
    return got / size;
}

int fputc(int c, FILE *file) {
    crt_file *handle = crt_file_of(file);
    if (handle == NULL) return -1;
    unsigned char byte = (unsigned char)c;
    crt_write_all(handle->fd, &byte, 1);
    return byte;
}

int fputc_unlocked(int c, FILE *file) { return fputc(c, file); }

int close(int fd) { return crt_syscall3(CRT_SYS_CLOSE, fd, 0, 0) < 0 ? -1 : 0; }
ssize_t read(int fd, void *buffer, size_t count) {
    return (ssize_t)crt_syscall3(CRT_SYS_READ, fd, (long)buffer, (long)count);
}

ssize_t write(int fd, const void *buffer, size_t count) {
    return (ssize_t)crt_syscall3(CRT_SYS_WRITE, fd, (long)buffer, (long)count);
}


int fseek(FILE *file, long offset, int whence) {
    crt_file *handle = crt_file_of(file);
    if (handle == NULL) return -1;
    int base = whence == 1 ? 1 : (whence == 2 ? 2 : 0);
    long result = crt_syscall3(CRT_SYS_LSEEK, handle->fd, offset, base);
    return result < 0 ? -1 : 0;
}

long ftell(FILE *file) {
    crt_file *handle = crt_file_of(file);
    if (handle == NULL) return -1;
    return crt_syscall3(CRT_SYS_LSEEK, handle->fd, 0, 1);
}

ssize_t __getdelim(char **line, size_t *cap, int delim, FILE *file) {
    crt_file *handle = crt_file_of(file);
    if (handle == NULL || line == NULL || cap == NULL) return -1;
    if (*line == NULL || *cap == 0) {
        *cap = 128;
        *line = (char *)malloc(*cap);
        if (*line == NULL) return -1;
    }
    size_t used = 0;
    for (;;) {
        char c;
        long n = crt_syscall3(CRT_SYS_READ, handle->fd, (long)&c, 1);
        if (n <= 0) break;
        if (used + 2 > *cap) {
            size_t next = *cap * 2;
            char *grown = (char *)realloc(*line, next);
            if (grown == NULL) return -1;
            *line = grown;
            *cap = next;
        }
        (*line)[used++] = c;
        if (c == (char)delim) break;
    }
    if (used == 0) return -1;
    (*line)[used] = '\0';
    return (ssize_t)used;
}

ssize_t getline(char **line, size_t *cap, FILE *file) {
    return __getdelim(line, cap, '\n', file);
}

int printf(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    int n = vfprintf(stdout, fmt, ap);
    va_end(ap);
    return n;
}

int fputs(const char *text, FILE *file) {
    if (text == NULL) return -1;
    crt_file *handle = crt_file_of(file);
    if (handle == NULL) return -1;
    crt_write_all(handle->fd, text, strlen(text));
    return 0;
}

int puts(const char *text) {
    if (text == NULL) return -1;
    crt_write_all(1, text, strlen(text));
    crt_write_all(1, "\n", 1);
    return 0;
}

int putchar(int c) { return fputc(c, stdout); }

int fprintf(FILE *file, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    va_list copy;
    va_copy(copy, ap);
    int needed = crt_vformat(&(crt_sink){NULL, 0, 0}, fmt, copy);
    va_end(copy);
    char *text = (char *)malloc((size_t)needed + 1);
    if (text == NULL) {
        va_end(ap);
        return -1;
    }
    crt_sink sink;
    sink.buffer = text;
    sink.cap = (size_t)needed + 1;
    sink.len = 0;
    crt_vformat(&sink, fmt, ap);
    va_end(ap);
    crt_file *handle = crt_file_of(file);
    if (handle != NULL) crt_write_all(handle->fd, text, (size_t)needed);
    free(text);
    return needed;
}

int vfprintf(FILE *file, const char *fmt, va_list ap) {
    va_list copy;
    va_copy(copy, ap);
    int needed = crt_vformat(&(crt_sink){NULL, 0, 0}, fmt, copy);
    va_end(copy);
    char *text = (char *)malloc((size_t)needed + 1);
    if (text == NULL) return -1;
    crt_sink sink;
    sink.buffer = text;
    sink.cap = (size_t)needed + 1;
    sink.len = 0;
    crt_vformat(&sink, fmt, ap);
    crt_file *handle = crt_file_of(file);
    if (handle != NULL) crt_write_all(handle->fd, text, (size_t)needed);
    free(text);
    return needed;
}

int vfprintf(FILE *file, const char *fmt, va_list ap);

FILE *popen(const char *command, const char *mode) {
    (void)command;
    (void)mode;
    crt_unsupported("process pipes (popen)");
    return NULL;
}

int pclose(FILE *file) {
    (void)file;
    crt_unsupported("process pipes (pclose)");
    return -1;
}

/* ------------------------------------------------------------ environment */

extern char **environ;
char **environ = NULL;

char *getenv(const char *name) {
    if (environ == NULL || name == NULL) return NULL;
    size_t n = strlen(name);
    for (int i = 0; environ[i] != NULL; i++) {
        if (strncmp(environ[i], name, n) == 0 && environ[i][n] == '=') return environ[i] + n + 1;
    }
    return NULL;
}

int getpid(void) { return (int)crt_syscall3(CRT_SYS_GETPID, 0, 0, 0); }

char *getcwd(char *buffer, size_t size) {
    long result = crt_syscall3(CRT_SYS_GETCWD, (long)buffer, (long)size, 0);
    if (result < 0) return NULL;
    return buffer;
}

static int crt_absolute(const char *path) { return path != NULL && path[0] == '/'; }

char *realpath(const char *path, char *resolved) {
    if (path == NULL) return NULL;
    char *out = resolved;
    if (out == NULL) out = (char *)malloc(4096);
    if (out == NULL) return NULL;
    if (crt_absolute(path)) {
        strncpy(out, path, 4095);
        out[4095] = '\0';
        return out;
    }
    char cwd[2048];
    if (getcwd(cwd, sizeof(cwd)) == NULL) return NULL;
    size_t cwd_len = strlen(cwd);
    size_t path_len = strlen(path);
    if (cwd_len + path_len + 2 > 4096) return NULL;
    memcpy(out, cwd, cwd_len);
    out[cwd_len] = '/';
    memcpy(out + cwd_len + 1, path, path_len + 1);
    return out;
}

time_t time(time_t *out) {
    struct timespec ts;
    long result = crt_syscall3(CRT_SYS_CLOCK_GETTIME, 0 /* REALTIME */, (long)&ts, 0);
    if (result < 0) {
        if (out != NULL) *out = 0;
        return 0;
    }
    if (out != NULL) *out = ts.tv_sec;
    return ts.tv_sec;
}

int clock_gettime(int clock_id, struct timespec *ts) {
    long result = crt_syscall3(CRT_SYS_CLOCK_GETTIME, clock_id, (long)ts, 0);
    return result < 0 ? -1 : 0;
}

int nanosleep(const struct timespec *request, struct timespec *remaining) {
    long result = crt_syscall6(CRT_SYS_NANOSLEEP, (long)request, (long)remaining, 0, 0, 0, 0);
    return result < 0 ? -1 : 0;
}

/* --------------------------------------------- services requiring libc/libpthread */

int pthread_create(pthread_t *thread, const pthread_attr_t *attr,
                   void *(*start)(void *), void *arg) {
    (void)thread;
    (void)attr;
    (void)start;
    (void)arg;
    crt_unsupported("native task scopes (pthread_create)");
    return -1;
}

int pthread_join(pthread_t thread, void **result) {
    (void)thread;
    (void)result;
    crt_unsupported("native task scopes (pthread_join)");
    return -1;
}

int pthread_mutex_lock(pthread_mutex_t *mutex) {
    (void)mutex;
    return 0;
}

int pthread_mutex_unlock(pthread_mutex_t *mutex) {
    (void)mutex;
    return 0;
}

int pthread_cond_wait(pthread_cond_t *cond, pthread_mutex_t *mutex) {
    (void)cond;
    (void)mutex;
    return 0;
}

int pthread_cond_signal(pthread_cond_t *cond) {
    (void)cond;
    return 0;
}

int pthread_cond_broadcast(pthread_cond_t *cond) {
    (void)cond;
    return 0;
}

void *mmap(void *addr, size_t length, int prot, int flags, int fd, off_t offset) {
    long result = crt_syscall6(9, (long)addr, (long)length, (long)prot, (long)flags, (long)fd, (long)offset);
    return result < 0 ? (void *)-1 : (void *)result;
}

int munmap(void *addr, size_t length) {
    return crt_syscall3(11, (long)addr, (long)length, 0) < 0 ? -1 : 0;
}

int ftruncate(int fd, off_t length) {
    return crt_syscall3(77, (long)fd, (long)length, 0) < 0 ? -1 : 0;
}

int fcntl(int fd, int cmd, ...) {
    va_list args;
    va_start(args, cmd);
    long arg = va_arg(args, long);
    va_end(args);
    long result = crt_syscall3(72, (long)fd, (long)cmd, arg);
    return (int)result;
}

ssize_t sendmsg(int fd, const struct msghdr *msg, int flags) {
    return (ssize_t)crt_syscall3(46, (long)fd, (long)msg, (long)flags);
}

ssize_t recvmsg(int fd, struct msghdr *msg, int flags) {
    return (ssize_t)crt_syscall3(47, (long)fd, (long)msg, (long)flags);
}

int socket(int domain, int type, int protocol) {
    (void)domain;
    (void)type;
    (void)protocol;
    crt_unsupported("network sockets");
    return -1;
}

int bind(int fd, const struct sockaddr *address, socklen_t length) {
    (void)fd;
    (void)address;
    (void)length;
    crt_unsupported("network sockets");
    return -1;
}

int listen(int fd, int backlog) {
    (void)fd;
    (void)backlog;
    crt_unsupported("network sockets");
    return -1;
}

int accept(int fd, struct sockaddr *address, socklen_t *length) {
    (void)fd;
    (void)address;
    (void)length;
    crt_unsupported("network sockets");
    return -1;
}

int connect(int fd, const struct sockaddr *address, socklen_t length) {
    (void)fd;
    (void)address;
    (void)length;
    crt_unsupported("network sockets");
    return -1;
}

ssize_t send(int fd, const void *data, size_t length, int flags) {
    (void)fd;
    (void)data;
    (void)length;
    (void)flags;
    crt_unsupported("network sockets");
    return -1;
}

ssize_t recv(int fd, void *data, size_t length, int flags) {
    (void)fd;
    (void)data;
    (void)length;
    (void)flags;
    crt_unsupported("network sockets");
    return -1;
}

int setsockopt(int fd, int level, int option, const void *value, socklen_t length) {
    (void)fd;
    (void)level;
    (void)option;
    (void)value;
    (void)length;
    crt_unsupported("network sockets");
    return -1;
}

int getaddrinfo(const char *node, const char *service, const struct addrinfo *hints,
                struct addrinfo **result) {
    (void)node;
    (void)service;
    (void)hints;
    (void)result;
    crt_unsupported("DNS resolution");
    return -1;
}

void freeaddrinfo(struct addrinfo *info) { (void)info; }

const char *gai_strerror(int code) {
    (void)code;
    return "name resolution unavailable in freestanding builds";
}

/* ------------------------------------------------------------------- startup */

/* _start is the ELF entry point.  The kernel leaves argc at (%rsp), argv at
 * %rsp+8, and envp after the NULL argv terminator. */
__asm__(
    ".text\n"
    ".globl _start\n"
    ".type _start,@function\n"
    "_start:\n"
    "xorl %ebp, %ebp\n"
    "movq (%rsp), %rdi\n"
    "leaq 8(%rsp), %rsi\n"
    "leaq 16(%rsp,%rdi,8), %rdx\n"
    "andq $-16, %rsp\n"
    "call crt_start\n"
    "movl %eax, %edi\n"
    "movl $231, %eax\n"
    "syscall\n"
    "hlt\n"
    ".size _start, .-_start\n"
    ".section .note.GNU-stack,\"\",@progbits\n");

extern int main(int argc, char **argv);

__attribute__((used)) int crt_start(long argc, char **argv, char **envp) {
    environ = envp;
    return main((int)argc, argv);
}
