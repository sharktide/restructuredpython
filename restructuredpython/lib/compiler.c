/* Copyright 2025 Rihaan Meher
 * Licensed under the Apache License, Version 2.0.
 * https://www.apache.org/licenses/LICENSE-2.0
 *
 * CPython accelerator for REPY's Unicode-aware lexical and structural scans.
 * All offsets are Unicode code-point offsets, not UTF-8 byte offsets.
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <math.h>
#include <string.h>
#include <limits.h>
#include <stdint.h>

/* Only baseline instructions on the selected 64-bit target. No AVX or
 * runtime CPU assumptions beyond the compiler's target architecture. */
#if !defined(REPY_DISABLE_SIMD) && (defined(__x86_64__) || defined(_M_X64)) && (defined(__SSE2__) || defined(_M_X64))
#include <emmintrin.h>
#define REPY_BYTE_SSE2 1
#elif !defined(REPY_DISABLE_SIMD) && defined(__aarch64__) && (defined(__ARM_NEON) || defined(__ARM_NEON__))
#include <arm_neon.h>
#define REPY_BYTE_NEON 1
#endif

static int is_open(Py_UCS4 c) {
    return c == '(' || c == '[' || c == '{';
}

static int is_close(Py_UCS4 c) {
    return c == ')' || c == ']' || c == '}';
}

static int assignment_prefix(Py_UCS4 c) {
    switch (c) {
        case '=': case '!': case '<': case '>': case ':':
        case '+': case '-': case '*': case '/': case '%':
        case '@': case '&': case '|': case '^':
            return 1;
        default:
            return 0;
    }
}

/* Allocate a mutable code-unit buffer lazily. Do not mutate Python strings:
 * PyUnicode_FromKindAndData canonicalizes the result when masked text no
 * longer needs the original Unicode storage width. */
static int mask_range(void **mask, PyObject *line, Py_ssize_t n,
                      Py_ssize_t start, Py_ssize_t end) {
    int kind = PyUnicode_KIND(line);
    if (*mask == NULL) {
        if ((size_t)n > (size_t)PY_SSIZE_T_MAX / (size_t)kind) {
            PyErr_NoMemory();
            return -1;
        }
        size_t bytes = (size_t)n * (size_t)kind;
        *mask = PyMem_Malloc(bytes);
        if (*mask == NULL) {
            PyErr_NoMemory();
            return -1;
        }
        memcpy(*mask, PyUnicode_DATA(line), bytes);
    }
    if (kind == PyUnicode_1BYTE_KIND) {
        memset((unsigned char *)*mask + start, ' ', (size_t)(end - start));
    } else {
        for (Py_ssize_t i = start; i < end; ++i) {
            PyUnicode_WRITE(kind, *mask, i, ' ');
        }
    }
    return 0;
}

static int quote_at(int kind, const void *data, Py_ssize_t n,
                    Py_ssize_t i, Py_UCS4 quote, Py_ssize_t count) {
    if (count > n - i) {
        return 0;
    }
    for (Py_ssize_t j = 0; j < count; ++j) {
        if (PyUnicode_READ(kind, data, i + j) != quote) {
            return 0;
        }
    }
    return 1;
}

static int lex_line_parts(PyObject *line, PyObject *state, PyObject **mask_out,
                          PyObject **state_out, Py_ssize_t *comment_out) {
    Py_ssize_t n = PyUnicode_GetLength(line);
    if (n < 0) {
        return -1;
    }
    int kind = PyUnicode_KIND(line);
    const void *data = PyUnicode_DATA(line);
    Py_UCS4 quote = 0;
    Py_ssize_t quote_len = 0;
    if (state != Py_None) {
        if (!PyUnicode_Check(state)) {
            PyErr_SetString(PyExc_TypeError, "quote must be a string or None");
            return -1;
        }
        quote_len = PyUnicode_GetLength(state);
        if (quote_len != 1 && quote_len != 3) {
            PyErr_SetString(PyExc_ValueError, "invalid quote state");
            return -1;
        }
        quote = PyUnicode_ReadChar(state, 0);
        if ((quote != '\'' && quote != '"') ||
            !quote_at(PyUnicode_KIND(state), PyUnicode_DATA(state),
                      quote_len, 0, quote, quote_len)) {
            PyErr_SetString(PyExc_ValueError, "invalid quote state");
            return -1;
        }
    }

    void *mask = NULL;
    Py_ssize_t comment = n;
    Py_ssize_t i = 0;
    while (i < n) {
        Py_UCS4 c = PyUnicode_READ(kind, data, i);
        if (quote_len) {
            if (c == '\\') {
                Py_ssize_t end = i + (n - i > 1 ? 2 : 1);
                if (mask_range(&mask, line, n, i, end) < 0) {
                    goto error;
                }
                i = end;
            } else if (c == quote &&
                       quote_at(kind, data, n, i, quote, quote_len)) {
                if (mask_range(&mask, line, n, i, i + quote_len) < 0) {
                    goto error;
                }
                i += quote_len;
                quote_len = 0;
            } else {
                /* Skip an entire run of literal characters at once. */
                Py_ssize_t end = i + 1;
                while (end < n) {
                    Py_UCS4 next = PyUnicode_READ(kind, data, end);
                    if (next == '\\' || next == quote) {
                        break;
                    }
                    ++end;
                }
                if (mask_range(&mask, line, n, i, end) < 0) {
                    goto error;
                }
                i = end;
            }
        } else if (c == '#') {
            comment = i;
            if (mask_range(&mask, line, n, i, n) < 0) {
                goto error;
            }
            break;
        } else if (c == '\'' || c == '"') {
            quote = c;
            quote_len = quote_at(kind, data, n, i, quote, 3) ? 3 : 1;
            if (mask_range(&mask, line, n, i, i + quote_len) < 0) {
                goto error;
            }
            i += quote_len;
        } else {
            ++i;
        }
    }
    if (quote_len == 1 && (n == 0 || PyUnicode_READ(kind, data, n - 1) != '\\')) {
        quote_len = 0;
    }
    PyObject *next_state;
    if (quote_len) {
        char text[4] = {0, 0, 0, 0};
        for (Py_ssize_t j = 0; j < quote_len; ++j) {
            text[j] = (char)quote;
        }
        next_state = PyUnicode_FromStringAndSize(text, quote_len);
    } else {
        next_state = Py_NewRef(Py_None);
    }
    if (next_state == NULL) {
        goto error;
    }
    PyObject *result = mask ? PyUnicode_FromKindAndData(kind, mask, n) : Py_NewRef(line);
    PyMem_Free(mask);
    if (result == NULL) {
        Py_DECREF(next_state);
        return -1;
    }
    *mask_out = result;
    *state_out = next_state;
    *comment_out = comment;
    return 0;
error:
    PyMem_Free(mask);
    return -1;
}

/* Preserve the single-line public tuple API; batch callers consume the
 * owned parts directly and avoid allocating an intermediate tuple. */
static PyObject *lex_line_impl(PyObject *line, PyObject *state) {
    PyObject *mask, *next_state;
    Py_ssize_t comment;
    if (lex_line_parts(line, state, &mask, &next_state, &comment) < 0) return NULL;
    return Py_BuildValue("NNn", mask, next_state, comment);
}

static PyObject *native_lex_line(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *line;
    PyObject *state = Py_None;
    if (!PyArg_ParseTuple(args, "U|O:lex_line", &line, &state)) {
        return NULL;
    }
    return lex_line_impl(line, state);
}

static PyObject *native_depth_after(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *mask;
    Py_ssize_t depth = 0;
    if (!PyArg_ParseTuple(args, "U|n:depth_after", &mask, &depth)) {
        return NULL;
    }
    Py_ssize_t n = PyUnicode_GetLength(mask);
    if (n < 0) {
        return NULL;
    }
    int kind = PyUnicode_KIND(mask);
    const void *data = PyUnicode_DATA(mask);
    for (Py_ssize_t i = 0; i < n; ++i) {
        Py_UCS4 c = PyUnicode_READ(kind, data, i);
        if (is_open(c)) {
            if (depth == PY_SSIZE_T_MAX) {
                PyErr_SetString(PyExc_OverflowError, "nesting depth overflow");
                return NULL;
            }
            ++depth;
        } else if (is_close(c)) {
            depth = depth > 0 ? depth - 1 : 0;
        }
    }
    return PyLong_FromSsize_t(depth);
}

static PyObject *native_pipeline_positions(PyObject *self, PyObject *mask) {
    (void)self;
    if (!PyUnicode_Check(mask)) {
        PyErr_SetString(PyExc_TypeError, "mask must be a string");
        return NULL;
    }
    Py_ssize_t n = PyUnicode_GetLength(mask);
    if (n < 0) {
        return NULL;
    }
    int kind = PyUnicode_KIND(mask);
    const void *data = PyUnicode_DATA(mask);
    Py_ssize_t depth = 0;
    Py_ssize_t assignment = -1;
    PyObject *pipes = PyList_New(0);
    if (pipes == NULL) {
        return NULL;
    }
    for (Py_ssize_t i = 0; i < n; ++i) {
        Py_UCS4 c = PyUnicode_READ(kind, data, i);
        Py_UCS4 next = i + 1 < n ? PyUnicode_READ(kind, data, i + 1) : 0;
        if (is_open(c)) {
            ++depth;
        } else if (is_close(c)) {
            --depth;
        } else if (depth == 0 && c == '|' && next == '>') {
            PyObject *position = PyLong_FromSsize_t(i);
            if (position == NULL || PyList_Append(pipes, position) < 0) {
                Py_XDECREF(position);
                Py_DECREF(pipes);
                return NULL;
            }
            Py_DECREF(position);
        } else if (depth == 0 && c == '=' && PyList_GET_SIZE(pipes) == 0 &&
                   i > 0 && !assignment_prefix(PyUnicode_READ(kind, data, i - 1)) &&
                   next != '=') {
            assignment = i;
        }
    }
    PyObject *position = assignment < 0 ? Py_NewRef(Py_None) : PyLong_FromSsize_t(assignment);
    if (position == NULL) {
        Py_DECREF(pipes);
        return NULL;
    }
    return Py_BuildValue("NN", pipes, position);
}


/* These kernels operate only on exact built-in objects under the GIL.
 * No user callbacks run on the fast path. NotImplemented means retry the
 * original Python function, including arbitrary-precision arithmetic. */
#define MAX_KERNEL_ITEMS 32768
#define MAX_SEARCH_CODEPOINTS (8 * 1024 * 1024)

static Py_ssize_t sequence_size(PyObject *value) {
    if (PyList_CheckExact(value)) {
        return PyList_GET_SIZE(value);
    }
    if (PyTuple_CheckExact(value)) {
        return PyTuple_GET_SIZE(value);
    }
    return -1;
}

static PyObject *sequence_item(PyObject *value, Py_ssize_t i) {
    return PyList_CheckExact(value) ? PyList_GET_ITEM(value, i) : PyTuple_GET_ITEM(value, i);
}

static PyObject *native_sum_lengths(PyObject *self, PyObject *value) {
    (void)self;
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    Py_ssize_t n = sequence_size(value);
    if (n < 0 || n > MAX_KERNEL_ITEMS) {
        Py_RETURN_NOTIMPLEMENTED;
    }
    Py_ssize_t total = 0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = sequence_item(value, i);
        if (!PyUnicode_CheckExact(item)) {
            Py_RETURN_NOTIMPLEMENTED;
        }
        Py_ssize_t length = PyUnicode_GET_LENGTH(item);
        if (length > PY_SSIZE_T_MAX - total) {
            Py_RETURN_NOTIMPLEMENTED;
        }
        total += length;
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    return PyLong_FromSsize_t(total);
}


/* Immutable exact bytes can be safely scanned without the GIL. The caller
 * owns a reference throughout; never release it for bytearray or memoryview.
 * Bounded chunks allow signal checks between long scans. */
#define MAX_BYTE_KERNEL_SIZE (64 * 1024 * 1024)
#define BYTE_KERNEL_CHUNK (256 * 1024)
#define BYTE_KERNEL_GIL_THRESHOLD (64 * 1024)


/* The caller passes a bounded chunk of immutable bytes. Count and sum
 * share the vector loop. Use only full 16-byte loads, then scalar tails.
 * memcpy avoids alignment and pointer-aliasing assumptions. */
static unsigned long long byte_chunk(const unsigned char *data, Py_ssize_t count,
                                      int counting, unsigned char target) {
    Py_ssize_t i = 0;
    unsigned long long total = 0;
#if defined(REPY_BYTE_SSE2)
    __m128i accum = _mm_setzero_si128();
    const __m128i zero = _mm_setzero_si128();
    const __m128i one = _mm_set1_epi8(1);
    const __m128i needle = _mm_set1_epi8((char)target);
    for (; count - i >= 16; i += 16) {
        __m128i v;
        memcpy(&v, data + i, sizeof(v));
        if (counting) v = _mm_and_si128(_mm_cmpeq_epi8(v, needle), one);
        accum = _mm_add_epi64(accum, _mm_sad_epu8(v, zero));
    }
    uint64_t lanes[2];
    memcpy(lanes, &accum, sizeof(lanes));
    total = lanes[0] + lanes[1];
#elif defined(REPY_BYTE_NEON)
    uint32x4_t accum = vdupq_n_u32(0);
    const uint8x16_t needle = vdupq_n_u8(target);
    const uint8x16_t one = vdupq_n_u8(1);
    /* Maximum chunk is 256 KiB; even all-255 inputs fit uint32 lanes. */
    for (; count - i >= 16; i += 16) {
        uint8x16_t v = vld1q_u8(data + i);
        if (counting) v = vandq_u8(vceqq_u8(v, needle), one);
        accum = vpadalq_u16(accum, vpaddlq_u8(v));
    }
    total = vaddvq_u32(accum);
#endif
    if (counting) {
        for (; i < count; ++i) total += data[i] == target;
    } else {
        for (; i < count; ++i) total += data[i];
    }
    return total;
}

static PyObject *native_byte_kernel_backend(PyObject *self, PyObject *ignored) {
    (void)self;
    (void)ignored;
#if defined(REPY_BYTE_SSE2)
    return PyUnicode_FromString("sse2");
#elif defined(REPY_BYTE_NEON)
    return PyUnicode_FromString("neon");
#else
    return PyUnicode_FromString("scalar");
#endif
}

static PyObject *sum_bytes(PyObject *value) {
    Py_ssize_t n = PyBytes_GET_SIZE(value);
    if (n > MAX_BYTE_KERNEL_SIZE) Py_RETURN_NOTIMPLEMENTED;
    const unsigned char *data = (const unsigned char *)PyBytes_AS_STRING(value);
    unsigned long long total = 0;
    for (Py_ssize_t offset = 0; offset < n;) {
        Py_ssize_t count = n - offset;
        if (count > BYTE_KERNEL_CHUNK) count = BYTE_KERNEL_CHUNK;
        unsigned long long part = 0;
        if (count >= BYTE_KERNEL_GIL_THRESHOLD) {
            Py_BEGIN_ALLOW_THREADS
            part = byte_chunk(data + offset, count, 0, 0);
            Py_END_ALLOW_THREADS
        } else {
            part = byte_chunk(data + offset, count, 0, 0);
        }
        total += part;
        offset += count;
        if (PyErr_CheckSignals() < 0) return NULL;
    }
    return PyLong_FromUnsignedLongLong(total);
}

/* Reuse the explicit equality-count shape for homogeneous integer sequences.
 * Borrowed items are inspected with the GIL held and no Python callbacks. */
static PyObject *count_integer_sequence(PyObject *value, PyObject *needle) {
    Py_ssize_t n = sequence_size(value);
    if (n < 0 || n > MAX_KERNEL_ITEMS || !PyLong_CheckExact(needle))
        Py_RETURN_NOTIMPLEMENTED;
    int overflow = 0;
    long long target = PyLong_AsLongLongAndOverflow(needle, &overflow);
    if (PyErr_Occurred()) return NULL;
    if (overflow) Py_RETURN_NOTIMPLEMENTED;
    Py_ssize_t total = 0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = sequence_item(value, i);
        if (!PyLong_CheckExact(item)) Py_RETURN_NOTIMPLEMENTED;
        long long number = PyLong_AsLongLongAndOverflow(item, &overflow);
        if (PyErr_Occurred()) return NULL;
        if (overflow) Py_RETURN_NOTIMPLEMENTED;
        total += (number == target);
    }
    if (PyErr_CheckSignals() < 0) return NULL;
    return PyLong_FromSsize_t(total);
}

static PyObject *native_count_byte(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *value, *needle;
    if (!PyArg_ParseTuple(args, "OO:count_byte", &value, &needle)) return NULL;
    if (!PyLong_CheckExact(needle)) Py_RETURN_NOTIMPLEMENTED;
    if (PyErr_CheckSignals() < 0) return NULL;
    if (!PyBytes_CheckExact(value)) return count_integer_sequence(value, needle);
    Py_ssize_t n = PyBytes_GET_SIZE(value);
    if (n > MAX_BYTE_KERNEL_SIZE) Py_RETURN_NOTIMPLEMENTED;
    int overflow = 0;
    long long target = PyLong_AsLongLongAndOverflow(needle, &overflow);
    if (PyErr_Occurred()) return NULL;
    if (overflow || target < 0 || target > 255) return PyLong_FromLong(0);
    const unsigned char *data = (const unsigned char *)PyBytes_AS_STRING(value);
    Py_ssize_t total = 0;
    for (Py_ssize_t offset = 0; offset < n;) {
        Py_ssize_t count = n - offset;
        if (count > BYTE_KERNEL_CHUNK) count = BYTE_KERNEL_CHUNK;
        Py_ssize_t part = 0;
        if (count >= BYTE_KERNEL_GIL_THRESHOLD) {
            Py_BEGIN_ALLOW_THREADS
            part = (Py_ssize_t)byte_chunk(data + offset, count, 1, (unsigned char)target);
            Py_END_ALLOW_THREADS
        } else {
            part = (Py_ssize_t)byte_chunk(data + offset, count, 1, (unsigned char)target);
        }
        total += part;
        offset += count;
        if (PyErr_CheckSignals() < 0) return NULL;
    }
    return PyLong_FromSsize_t(total);
}

/* Exact immutable byte-backed native-format integer views. The exported
 * buffer remains alive throughout the scan. memcpy permits unaligned data. */
static PyObject *sum_integer_view(PyObject *value) {
    Py_buffer view;
    if (PyObject_GetBuffer(value, &view, PyBUF_FORMAT | PyBUF_STRIDES) < 0) {
        if (PyErr_ExceptionMatches(PyExc_ValueError) || PyErr_ExceptionMatches(PyExc_BufferError)) {
            PyErr_Clear();
            Py_RETURN_NOTIMPLEMENTED;
        }
        return NULL;
    }
    PyObject *base = PyMemoryView_GET_BASE(value);
    int kind = 0;
    if (view.format && strcmp(view.format, "i") == 0 && view.itemsize == sizeof(int) && sizeof(int) == 4)
        kind = 1;
    else if (view.format && strcmp(view.format, "q") == 0 && view.itemsize == sizeof(long long) && sizeof(long long) == 8)
        kind = 2;
    if (!base || !PyBytes_CheckExact(base) || !kind || !view.readonly ||
            view.ndim != 1 || !PyBuffer_IsContiguous(&view, 'C') ||
            view.len < 0 || view.len % view.itemsize != 0 ||
            view.len / view.itemsize > MAX_KERNEL_ITEMS || (view.len && !view.buf)) {
        PyBuffer_Release(&view);
        Py_RETURN_NOTIMPLEMENTED;
    }
    const unsigned char *data = (const unsigned char *)view.buf;
    Py_ssize_t n = view.len / view.itemsize;
    long long total = 0;
    if (kind == 1) {
        /* At most MAX_KERNEL_ITEMS (32768) signed 32-bit terms:
         * every intermediate sum is representable in signed 64 bits. */
        for (Py_ssize_t i = 0; i < n; ++i) {
            int item;
            memcpy(&item, data + i * view.itemsize, sizeof(item));
            total += item;
        }
    } else {
        for (Py_ssize_t i = 0; i < n; ++i) {
            long long item;
            memcpy(&item, data + i * view.itemsize, sizeof(item));
            if ((item > 0 && total > LLONG_MAX - item) ||
                (item < 0 && total < LLONG_MIN - item)) {
                PyBuffer_Release(&view);
                Py_RETURN_NOTIMPLEMENTED;
            }
            total += item;
        }
    }
    PyBuffer_Release(&view);
    if (PyErr_CheckSignals() < 0) return NULL;
    return PyLong_FromLongLong(total);
}

static PyObject *native_sum_ints(PyObject *self, PyObject *value) {
    (void)self;
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    if (PyBytes_CheckExact(value)) return sum_bytes(value);
    if (PyMemoryView_Check(value)) return sum_integer_view(value);
    Py_ssize_t n = sequence_size(value);
    if (n < 0 || n > MAX_KERNEL_ITEMS) {
        Py_RETURN_NOTIMPLEMENTED;
    }
    long long total = 0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = sequence_item(value, i);
        if (!PyLong_CheckExact(item)) {
            Py_RETURN_NOTIMPLEMENTED;
        }
        int overflow = 0;
        long long number = PyLong_AsLongLongAndOverflow(item, &overflow);
        if (PyErr_Occurred()) {
            return NULL;
        }
        if (overflow || (number > 0 && total > LLONG_MAX - number)
                     || (number < 0 && total < LLONG_MIN - number)) {
            Py_RETURN_NOTIMPLEMENTED;
        }
        total += number;
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    return PyLong_FromLongLong(total);
}

/* Strict seeded extrema retain the identity of the initial object or first
 * winning element. Exact integer conversion invokes no Python callbacks. */
static PyObject *native_integer_extremum(PyObject *args, int maximum) {
    PyObject *values, *initial;
    if (!PyArg_ParseTuple(args, "OO:integer_extremum", &values, &initial)) return NULL;
    if (PyErr_CheckSignals() < 0) return NULL;
    Py_ssize_t n = sequence_size(values);
    if (n < 0 || n > MAX_KERNEL_ITEMS || !PyLong_CheckExact(initial))
        Py_RETURN_NOTIMPLEMENTED;
    int overflow = 0;
    long long best_number = PyLong_AsLongLongAndOverflow(initial, &overflow);
    if (PyErr_Occurred()) return NULL;
    if (overflow) Py_RETURN_NOTIMPLEMENTED;
    PyObject *best = initial;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = sequence_item(values, i);
        if (!PyLong_CheckExact(item)) Py_RETURN_NOTIMPLEMENTED;
        long long number = PyLong_AsLongLongAndOverflow(item, &overflow);
        if (PyErr_Occurred()) return NULL;
        if (overflow) Py_RETURN_NOTIMPLEMENTED;
        if (maximum ? number > best_number : number < best_number) {
            best_number = number;
            best = item;
        }
    }
    /* A pending signal handler can modify the list. Own the selected object
     * before invoking the handler and never borrow from the list afterwards. */
    Py_INCREF(best);
    if (PyErr_CheckSignals() < 0) {
        Py_DECREF(best);
        return NULL;
    }
    return best;
}

static PyObject *native_max_ints(PyObject *self, PyObject *args) {
    (void)self;
    return native_integer_extremum(args, 1);
}

static PyObject *native_min_ints(PyObject *self, PyObject *args) {
    (void)self;
    return native_integer_extremum(args, 0);
}

static PyObject *native_contains_any(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *text, *needles;
    if (!PyArg_ParseTuple(args, "OO:contains_any", &text, &needles)) {
        return NULL;
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    Py_ssize_t n = sequence_size(needles);
    if (!PyUnicode_CheckExact(text) || n < 0 || n > MAX_KERNEL_ITEMS) {
        Py_RETURN_NOTIMPLEMENTED;
    }
    Py_ssize_t text_length = PyUnicode_GET_LENGTH(text);
    if (text_length > MAX_SEARCH_CODEPOINTS ||
        (text_length > 0 && n > MAX_SEARCH_CODEPOINTS / text_length)) {
        Py_RETURN_NOTIMPLEMENTED;
    }
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *needle = sequence_item(needles, i);
        if (!PyUnicode_CheckExact(needle)) {
            Py_RETURN_NOTIMPLEMENTED;
        }
        int contains = PyUnicode_Contains(text, needle);
        if (contains < 0) {
            return NULL;
        }
        if (contains) {
            if (PyErr_CheckSignals() < 0) {
                return NULL;
            }
            Py_RETURN_TRUE;
        }
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    Py_RETURN_FALSE;
}


/* Record fields: validate every dictionary key before looking up the literal.
 * Even an exact dict can contain custom key objects whose __eq__ is arbitrary
 * Python code. Never call them on the speculative fast path. */
#define MAX_RECORD_FIELDS 32
#define MAX_RECORDS 8192

static PyObject *native_sum_fields(PyObject *args, int lengths) {
    PyObject *values, *field;
    if (!PyArg_ParseTuple(args, "OO:sum_fields", &values, &field)) {
        return NULL;
    }
    PyObject *fields[4];
    Py_ssize_t depth = 1;
    if (PyTuple_CheckExact(field)) {
        depth = PyTuple_GET_SIZE(field);
        if (depth < 2 || depth > 4) {
            Py_RETURN_NOTIMPLEMENTED;
        }
        for (Py_ssize_t j = 0; j < depth; ++j) {
            fields[j] = PyTuple_GET_ITEM(field, j);
        }
    } else {
        fields[0] = field;
    }
    for (Py_ssize_t j = 0; j < depth; ++j) {
        if (fields[j] == NULL || !PyUnicode_CheckExact(fields[j])
            || PyUnicode_GET_LENGTH(fields[j]) > 128) {
            Py_RETURN_NOTIMPLEMENTED;
        }
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    Py_ssize_t n = sequence_size(values);
    if (n < 0 || n > MAX_RECORDS) {
        Py_RETURN_NOTIMPLEMENTED;
    }
    Py_ssize_t length_total = 0;
    long long integer_total = 0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *record = sequence_item(values, i);
        if (record == NULL) {
            if (!PyErr_Occurred()) {
                PyErr_SetString(PyExc_SystemError, "uninitialized sequence item");
            }
            return NULL;
        }
        PyObject *value = record;
        for (Py_ssize_t j = 0; j < depth; ++j) {
            if (!PyDict_CheckExact(value) || PyDict_Size(value) > MAX_RECORD_FIELDS) {
                Py_RETURN_NOTIMPLEMENTED;
            }
            Py_ssize_t position = 0;
            PyObject *key, *ignored;
            while (PyDict_Next(value, &position, &key, &ignored)) {
                if (!PyUnicode_CheckExact(key)) {
                    Py_RETURN_NOTIMPLEMENTED;
                }
            }
            value = PyDict_GetItemWithError(value, fields[j]);
            if (value == NULL) {
                if (PyErr_Occurred()) {
                    return NULL;
                }
                /* Preserve the original KeyError and traceback via fallback. */
                Py_RETURN_NOTIMPLEMENTED;
            }
        }
        if (lengths) {
            if (!PyUnicode_CheckExact(value)) {
                Py_RETURN_NOTIMPLEMENTED;
            }
            Py_ssize_t length = PyUnicode_GET_LENGTH(value);
            if (length > PY_SSIZE_T_MAX - length_total) {
                Py_RETURN_NOTIMPLEMENTED;
            }
            length_total += length;
        } else {
            if (!PyLong_CheckExact(value)) {
                Py_RETURN_NOTIMPLEMENTED;
            }
            int overflow = 0;
            long long number = PyLong_AsLongLongAndOverflow(value, &overflow);
            if (PyErr_Occurred()) {
                return NULL;
            }
            if (overflow || (number > 0 && integer_total > LLONG_MAX - number)
                         || (number < 0 && integer_total < LLONG_MIN - number)) {
                Py_RETURN_NOTIMPLEMENTED;
            }
            integer_total += number;
        }
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    return lengths ? PyLong_FromSsize_t(length_total) : PyLong_FromLongLong(integer_total);
}

static PyObject *native_sum_field_lengths(PyObject *self, PyObject *args) {
    (void)self;
    return native_sum_fields(args, 1);
}

static PyObject *native_sum_field_ints(PyObject *self, PyObject *args) {
    (void)self;
    return native_sum_fields(args, 0);
}


/* Fuse independent reductions only on exact JSON-like records. No user
 * callbacks run before fallback; integer overflow cannot change semantics. */
static PyObject *native_sum_field_pair_ints(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *values, *fields;
    if (!PyArg_ParseTuple(args, "OO:sum_field_pair_ints", &values, &fields)) {
        return NULL;
    }
    if (!PyTuple_CheckExact(fields) || PyTuple_GET_SIZE(fields) != 2) {
        Py_RETURN_NOTIMPLEMENTED;
    }
    PyObject *keys[2] = {PyTuple_GET_ITEM(fields, 0), PyTuple_GET_ITEM(fields, 1)};
    for (int j = 0; j < 2; ++j) {
        if (keys[j] == NULL || !PyUnicode_CheckExact(keys[j]) ||
            PyUnicode_GET_LENGTH(keys[j]) > 128) {
            Py_RETURN_NOTIMPLEMENTED;
        }
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    Py_ssize_t n = sequence_size(values);
    if (n < 0 || n > MAX_RECORDS) {
        Py_RETURN_NOTIMPLEMENTED;
    }
    long long totals[2] = {0, 0};
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *record = sequence_item(values, i);
        if (record == NULL || !PyDict_CheckExact(record) || PyDict_Size(record) > MAX_RECORD_FIELDS) {
            Py_RETURN_NOTIMPLEMENTED;
        }
        Py_ssize_t pos = 0;
        PyObject *key, *ignored;
        while (PyDict_Next(record, &pos, &key, &ignored)) {
            if (!PyUnicode_CheckExact(key)) {
                Py_RETURN_NOTIMPLEMENTED;
            }
        }
        for (int j = 0; j < 2; ++j) {
            PyObject *value = PyDict_GetItemWithError(record, keys[j]);
            if (value == NULL) {
                if (PyErr_Occurred()) {
                    return NULL;
                }
                Py_RETURN_NOTIMPLEMENTED;
            }
            if (!PyLong_CheckExact(value)) {
                Py_RETURN_NOTIMPLEMENTED;
            }
            int overflow = 0;
            long long number = PyLong_AsLongLongAndOverflow(value, &overflow);
            if (PyErr_Occurred()) {
                return NULL;
            }
            if (overflow || (number > 0 && totals[j] > LLONG_MAX - number)
                         || (number < 0 && totals[j] < LLONG_MIN - number)) {
                Py_RETURN_NOTIMPLEMENTED;
            }
            totals[j] += number;
        }
    }
    if (PyErr_CheckSignals() < 0) {
        return NULL;
    }
    return Py_BuildValue("(LL)", totals[0], totals[1]);
}


/* A validated, bounded postfix integer expression. The native path never
 * coerces user objects, and all arithmetic is checked before evaluation. */
static int checked_add(long long a, long long b, long long *out) {
    if ((b > 0 && a > LLONG_MAX - b) || (b < 0 && a < LLONG_MIN - b)) return 0;
    *out = a + b;
    return 1;
}
static int checked_sub(long long a, long long b, long long *out) {
    if ((b > 0 && a < LLONG_MIN + b) || (b < 0 && a > LLONG_MAX + b)) return 0;
    *out = a - b;
    return 1;
}

/* Keep the inexpensive small-operand path. For larger exact integers,
 * use sign-aware division bounds before performing signed multiplication.
 * In particular, never divide LLONG_MIN by -1 or negate LLONG_MIN. */
static int checked_mul(long long a, long long b, long long *out) {
    if (a >= -2147483648LL && a <= 2147483647LL &&
        b >= -2147483648LL && b <= 2147483647LL) {
        *out = a * b;
        return 1;
    }
    if (a > 0) {
        if (b > LLONG_MAX / a || b < LLONG_MIN / a) return 0;
    } else if (a < 0) {
        if ((b > 0 && a < LLONG_MIN / b) ||
            (b < 0 && a < LLONG_MAX / b)) return 0;
    }
    *out = a * b;
    return 1;
}

static PyObject *native_integer_expression(PyObject *args, int mode) {
    PyObject *values, *program;
    if (!PyArg_ParseTuple(args, "OO:sum_integer_expression", &values, &program)) return NULL;
    if (!PyTuple_CheckExact(program)) Py_RETURN_NOTIMPLEMENTED;
    Py_ssize_t size = PyTuple_GET_SIZE(program);
    if (size < 2 || size > 64 || size % 2) Py_RETURN_NOTIMPLEMENTED;
    int ops[32], height = 0, seen_item = 0;
    long long operands[32];
    for (Py_ssize_t i = 0; i < size / 2; ++i) {
        PyObject *op = PyTuple_GET_ITEM(program, 2*i);
        PyObject *arg = PyTuple_GET_ITEM(program, 2*i+1);
        if (!op || !arg || !PyLong_CheckExact(op) || !PyLong_CheckExact(arg)) Py_RETURN_NOTIMPLEMENTED;
        int overflow = 0;
        long long opcode = PyLong_AsLongLongAndOverflow(op, &overflow);
        if (PyErr_Occurred()) return NULL;
        if (overflow || opcode < 0 || opcode > 14 || (mode == 1 && opcode >= 8)) Py_RETURN_NOTIMPLEMENTED;
        long long operand = PyLong_AsLongLongAndOverflow(arg, &overflow);
        if (PyErr_Occurred()) return NULL;
        if (overflow || (opcode != 1 && operand != 0) ||
            operand < -2147483648LL || operand > 2147483647LL) Py_RETURN_NOTIMPLEMENTED;
        if (opcode < 2) {
            ++height;
            if (opcode == 0) seen_item = 1;
        } else if (opcode == 14) {
            if (height < 3) Py_RETURN_NOTIMPLEMENTED;
            height -= 2;
        } else if (opcode == 5) {
            if (height < 1) Py_RETURN_NOTIMPLEMENTED;
        } else {
            if (height < 2) Py_RETURN_NOTIMPLEMENTED;
            --height;
        }
        ops[i] = (int)opcode;
        operands[i] = operand;
    }
    if (height != 1 || !seen_item) Py_RETURN_NOTIMPLEMENTED;
    if (PyErr_CheckSignals() < 0) return NULL;
    Py_ssize_t n = sequence_size(values);
    if (n < 0 || n > MAX_KERNEL_ITEMS || n > 262144 / (size / 2)) Py_RETURN_NOTIMPLEMENTED;
    long long total = 0;
    /* List allocation may run GC. Do it before borrowing input items,
     * then re-check the sequence size. All subsequent allocations are
     * untracked integers or list storage, under the GIL. */
    PyObject *output = mode == 0 ? NULL : PyList_New(0);
    if (mode != 0 && output == NULL) return NULL;
    if (sequence_size(values) != n) goto fallback;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = sequence_item(values, i);
        if (!item || !PyLong_CheckExact(item)) goto fallback;
        int overflow = 0;
        long long value = PyLong_AsLongLongAndOverflow(item, &overflow);
        if (PyErr_Occurred()) goto error;
        if (overflow) goto fallback;
        long long stack[32];
        int sp = 0;
        for (Py_ssize_t j = 0; j < size / 2; ++j) {
            int op = ops[j];
            if (op < 2) {
                stack[sp++] = op == 0 ? value : operands[j];
            } else if (op == 14) {
                long long no = stack[--sp], yes = stack[--sp];
                stack[sp-1] = stack[sp-1] ? yes : no;
            } else if (op == 5) {
                if (stack[sp-1] == LLONG_MIN) goto fallback;
                stack[sp-1] = -stack[sp-1];
            } else {
                long long b = stack[--sp], a = stack[sp-1], result;
                if (op == 2) {
                    if (!checked_add(a, b, &result)) goto fallback;
                } else if (op == 3) {
                    if (!checked_sub(a, b, &result)) goto fallback;
                } else if (op == 6 || op == 7) {
                    if (b == 0 || (a == LLONG_MIN && b == -1)) goto fallback;
                    long long quotient = a / b, remainder = a % b;
                    /* C truncates toward zero, while Python floors. */
                    if (remainder != 0 && ((remainder < 0) != (b < 0))) {
                        --quotient;
                        remainder += b;
                    }
                    result = op == 6 ? quotient : remainder;
                } else if (op >= 8 && op <= 13) {
                    switch (op) {
                        case 8: result = a == b; break;
                        case 9: result = a != b; break;
                        case 10: result = a < b; break;
                        case 11: result = a <= b; break;
                        case 12: result = a > b; break;
                        default: result = a >= b; break;
                    }
                } else {
                    if (!checked_mul(a, b, &result)) goto fallback;
                }
                stack[sp-1] = result;
            }
        }
        if (mode == 0) {
            if (!checked_add(total, stack[0], &total)) goto fallback;
        } else if (mode == 1) {
            PyObject *mapped = PyLong_FromLongLong(stack[0]);
            if (mapped == NULL) goto error;
            int status = PyList_Append(output, mapped);
            Py_DECREF(mapped);
            if (status < 0) goto error;
        } else if (stack[0] && PyList_Append(output, item) < 0) {
            goto error;
        }
    }
    if (PyErr_CheckSignals() < 0) goto error;
    return mode == 0 ? PyLong_FromLongLong(total) : output;

fallback:
    Py_XDECREF(output);
    Py_RETURN_NOTIMPLEMENTED;
error:
    Py_XDECREF(output);
    return NULL;
}


static PyObject *native_sum_integer_expression(PyObject *self, PyObject *args) {
    (void)self;
    return native_integer_expression(args, 0);
}

static PyObject *native_map_integer_expression(PyObject *self, PyObject *args) {
    (void)self;
    return native_integer_expression(args, 1);
}

static PyObject *native_filter_integer_expression(PyObject *self, PyObject *args) {
    (void)self;
    return native_integer_expression(args, 2);
}


/* Explicit float accumulation in the original left-to-right order. No
 * reassociation, compensated sum, narrowing, or fused multiply-add.
 * Nonfinite inputs/results use the original Python implementation. */
static int add_float_value(double value, double *total) {
    if (!isfinite(value)) return 0;
    /* Force binary64 rounding at each step even on targets with excess
     * floating-point evaluation precision. */
    volatile double next = *total + value;
    if (!isfinite(next)) return 0;
    *total = next;
    return 1;
}

static PyObject *sum_immutable_float_view(PyObject *value) {
    /* Exact memoryviews backed by exact immutable bytes only. Keep the
     * GIL and an exported buffer for the lifetime of this scan. */
    Py_buffer view;
    if (PyObject_GetBuffer(value, &view, PyBUF_FORMAT | PyBUF_STRIDES) < 0) {
        if (PyErr_ExceptionMatches(PyExc_ValueError) || PyErr_ExceptionMatches(PyExc_BufferError)) {
            PyErr_Clear();
            Py_RETURN_NOTIMPLEMENTED;
        }
        return NULL;
    }
    PyObject *base = PyMemoryView_GET_BASE(value);
    if (base == NULL || !PyBytes_CheckExact(base)) {
        PyBuffer_Release(&view);
        Py_RETURN_NOTIMPLEMENTED;
    }
    int kind = 0;
    if (view.format != NULL && strcmp(view.format, "d") == 0 && view.itemsize == sizeof(double))
        kind = 2;
    else if (view.format != NULL && strcmp(view.format, "f") == 0 && view.itemsize == sizeof(float))
        kind = 1;
    if (!kind || view.ndim != 1 || !PyBuffer_IsContiguous(&view, 'C') ||
            view.len < 0 || view.len % view.itemsize != 0 ||
            view.len / view.itemsize > MAX_KERNEL_ITEMS || (view.len && view.buf == NULL)) {
        PyBuffer_Release(&view);
        Py_RETURN_NOTIMPLEMENTED;
    }
    double total = 0.0;
    const unsigned char *data = (const unsigned char *)view.buf;
    Py_ssize_t n = view.len / view.itemsize;
    for (Py_ssize_t i = 0; i < n; ++i) {
        double number;
        /* Buffer alignment is not guaranteed. memcpy is safe for unaligned
         * data and the native format uses the platform's float representation. */
        if (kind == 2) {
            memcpy(&number, data + i * view.itemsize, sizeof(number));
        } else {
            float small;
            memcpy(&small, data + i * view.itemsize, sizeof(small));
            number = (double)small;
        }
        if (!add_float_value(number, &total)) {
            PyBuffer_Release(&view);
            Py_RETURN_NOTIMPLEMENTED;
        }
    }
    PyBuffer_Release(&view);
    if (PyErr_CheckSignals() < 0) return NULL;
    return PyFloat_FromDouble(total);
}

static PyObject *native_sum_floats(PyObject *self, PyObject *value) {
    (void)self;
    if (PyErr_CheckSignals() < 0) return NULL;
    if (PyMemoryView_Check(value)) return sum_immutable_float_view(value);
    Py_ssize_t n = sequence_size(value);
    if (n < 0 || n > MAX_KERNEL_ITEMS) Py_RETURN_NOTIMPLEMENTED;
    double total = 0.0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = sequence_item(value, i);
        if (item == NULL || !PyFloat_CheckExact(item)) Py_RETURN_NOTIMPLEMENTED;
        if (!add_float_value(PyFloat_AS_DOUBLE(item), &total)) Py_RETURN_NOTIMPLEMENTED;
    }
    if (PyErr_CheckSignals() < 0) return NULL;
    return PyFloat_FromDouble(total);
}


/* Only exact immutable byte-backed, contiguous native signed int32
 * memoryviews. Export both buffers before borrowing their addresses. */
static int get_dot_view(PyObject *value, Py_buffer *view) {
    if (!PyMemoryView_Check(value)) return 0;
    if (PyObject_GetBuffer(value, view, PyBUF_FORMAT | PyBUF_STRIDES) < 0) {
        if (PyErr_ExceptionMatches(PyExc_ValueError) || PyErr_ExceptionMatches(PyExc_BufferError)) {
            PyErr_Clear();
            return 0;
        }
        return -1;
    }
    PyObject *base = PyMemoryView_GET_BASE(value);
    if (!base || !PyBytes_CheckExact(base) || !view->readonly ||
        !view->format || strcmp(view->format, "i") != 0 ||
        sizeof(int) != 4 || view->itemsize != sizeof(int) ||
        view->ndim != 1 || !PyBuffer_IsContiguous(view, 'C') ||
        view->len < 0 || view->len % sizeof(int) || (view->len && !view->buf)) {
        PyBuffer_Release(view);
        return 0;
    }
    return 1;
}

static PyObject *dot_int_views(PyObject *a, PyObject *b) {
    Py_buffer av, bv;
    int status = get_dot_view(a, &av);
    if (status < 0) return NULL;
    if (!status) Py_RETURN_NOTIMPLEMENTED;
    status = get_dot_view(b, &bv);
    if (status <= 0) {
        PyBuffer_Release(&av);
        if (status < 0) return NULL;
        Py_RETURN_NOTIMPLEMENTED;
    }
    Py_ssize_t n = av.len / sizeof(int), m = bv.len / sizeof(int);
    if (m < n) n = m;
    const unsigned char *left = (const unsigned char *)av.buf;
    const unsigned char *right = (const unsigned char *)bv.buf;
    long long total = 0;
    int supported = n <= MAX_KERNEL_ITEMS;
    if (supported) {
        for (Py_ssize_t i = 0; i < n; ++i) {
            int x, y;
            memcpy(&x, left + i * sizeof(int), sizeof(int));
            memcpy(&y, right + i * sizeof(int), sizeof(int));
            long long product = (long long)x * (long long)y;
            if (!checked_add(total, product, &total)) {
                supported = 0;
                break;
            }
        }
    }
    PyBuffer_Release(&bv);
    PyBuffer_Release(&av);
    if (!supported) Py_RETURN_NOTIMPLEMENTED;
    if (PyErr_CheckSignals() < 0) return NULL;
    return PyLong_FromLongLong(total);
}

static PyObject *native_dot_ints(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *a, *b, *zip_object;
    if (!PyArg_ParseTuple(args, "OOO:dot_ints", &a, &b, &zip_object)) return NULL;
    if (zip_object != (PyObject *)&PyZip_Type) Py_RETURN_NOTIMPLEMENTED;
    if (PyErr_CheckSignals() < 0) return NULL;
    if (PyMemoryView_Check(a) && PyMemoryView_Check(b)) return dot_int_views(a, b);
    Py_ssize_t n = sequence_size(a), m = sequence_size(b);
    if (n < 0 || m < 0) Py_RETURN_NOTIMPLEMENTED;
    if (m < n) n = m;
    if (n > MAX_KERNEL_ITEMS) Py_RETURN_NOTIMPLEMENTED;
    long long total = 0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *x = sequence_item(a, i), *y = sequence_item(b, i);
        if (!x || !y || !PyLong_CheckExact(x) || !PyLong_CheckExact(y)) Py_RETURN_NOTIMPLEMENTED;
        int overflow = 0;
        long long left = PyLong_AsLongLongAndOverflow(x, &overflow);
        if (PyErr_Occurred()) return NULL;
        if (overflow) Py_RETURN_NOTIMPLEMENTED;
        long long right = PyLong_AsLongLongAndOverflow(y, &overflow);
        if (PyErr_Occurred()) return NULL;
        if (overflow) Py_RETURN_NOTIMPLEMENTED;
        long long product;
        if (!checked_mul(left, right, &product)) Py_RETURN_NOTIMPLEMENTED;
        if ((product > 0 && total > LLONG_MAX - product) ||
            (product < 0 && total < LLONG_MIN - product)) Py_RETURN_NOTIMPLEMENTED;
        total += product;
    }
    if (PyErr_CheckSignals() < 0) return NULL;
    return PyLong_FromLongLong(total);
}


/* The reference scanner matches only the topmost expected closer. Keep
 * exact code-point positions and its behavior on malformed delimiters.
 * Small expressions need no heap stack; large ones allocate at most n bytes. */
static PyObject *native_group_bounds(PyObject *self, PyObject *mask) {
    (void)self;
    if (!PyUnicode_Check(mask)) {
        PyErr_SetString(PyExc_TypeError, "mask must be a string");
        return NULL;
    }
    Py_ssize_t n = PyUnicode_GET_LENGTH(mask), depth = 0, opening = 0;
    int kind = PyUnicode_KIND(mask);
    const void *data = PyUnicode_DATA(mask);
    unsigned char local[256];
    unsigned char *stack = n <= (Py_ssize_t)sizeof(local) ? local : PyMem_Malloc((size_t)n);
    if (!stack) return PyErr_NoMemory();
    PyObject *groups = PyList_New(0);
    if (!groups) goto error;
    for (Py_ssize_t i = 0; i < n; ++i) {
        Py_UCS4 ch = PyUnicode_READ(kind, data, i);
        if (is_open(ch)) {
            if (depth == 0) opening = i;
            stack[depth++] = ch == '(' ? ')' : ch == '[' ? ']' : '}';
        } else if (depth && ch == stack[depth-1]) {
            if (--depth == 0) {
                PyObject *pair = Py_BuildValue("(nn)", opening, i);
                if (!pair) goto error;
                int status = PyList_Append(groups, pair);
                Py_DECREF(pair);
                if (status < 0) goto error;
            }
        }
    }
    if (stack != local) PyMem_Free(stack);
    return groups;
error:
    if (stack != local) PyMem_Free(stack);
    Py_XDECREF(groups);
    return NULL;
}

static PyObject *expression_offsets(PyObject *mask, int coalesce) {
    if (!PyUnicode_Check(mask)) {
        PyErr_SetString(PyExc_TypeError, "mask must be a string");
        return NULL;
    }
    Py_ssize_t n = PyUnicode_GET_LENGTH(mask), depth = 0;
    int kind = PyUnicode_KIND(mask);
    const void *data = PyUnicode_DATA(mask);
    PyObject *positions = PyList_New(0);
    if (!positions) return NULL;
    for (Py_ssize_t i = 0; i < n; ++i) {
        Py_UCS4 ch = PyUnicode_READ(kind, data, i);
        if (is_open(ch)) ++depth;
        else if (is_close(ch)) {
            if (coalesce || depth > 0) --depth;
        } else if (depth == 0) {
            Py_UCS4 next = n-i > 1 ? PyUnicode_READ(kind, data, i+1) : 0;
            int match = coalesce
                ? ch == '?' && next == '?' && (n-i <= 2 || PyUnicode_READ(kind, data, i+2) != '=')
                : ch == ',' || ch == ';' || (ch == ':' && next != '=');
            if (match) {
                PyObject *position = PyLong_FromSsize_t(i);
                if (!position) goto error;
                int status = PyList_Append(positions, position);
                Py_DECREF(position);
                if (status < 0) goto error;
            }
        }
    }
    return positions;
error:
    Py_DECREF(positions);
    return NULL;
}

static PyObject *native_expression_separators(PyObject *self, PyObject *mask) {
    (void)self;
    return expression_offsets(mask, 0);
}

static PyObject *native_coalesce_positions(PyObject *self, PyObject *mask) {
    (void)self;
    return expression_offsets(mask, 1);
}


static int format_letter(Py_UCS4 ch, int allow_template) {
    return ch == 'f' || ch == 'F' || (allow_template && (ch == 't' || ch == 'T'));
}

static int raw_letter(Py_UCS4 ch) {
    return ch == 'r' || ch == 'R';
}

/* Match (?<!\\w)(?:[fF][rR]?|[rR][fF])(?=['"])
 * and, optionally, the corresponding template-string prefix. The masked
 * segment must contain the same prefix outside comments and literals.
 * Only prefix discovery is native; CPython tokenizes the actual literal. */
static Py_ssize_t formatted_prefix_at(int kind, const void *data, int mk,
                                         const void *md, Py_ssize_t i, int allow_template) {
    Py_UCS4 quote = PyUnicode_READ(kind, data, i);
    if (quote != '\'' && quote != '"') return -1;
    Py_UCS4 prev = PyUnicode_READ(kind, data, i-1);
    Py_ssize_t start = i-1;
    if (format_letter(prev, allow_template)) {
        if (i >= 2 && raw_letter(PyUnicode_READ(kind, data, i-2))) --start;
    } else if (raw_letter(prev) && i >= 2 &&
               format_letter(PyUnicode_READ(kind, data, i-2), allow_template)) {
        --start;
    } else return -1;
    if (start > 0) {
        Py_UCS4 before = PyUnicode_READ(kind, data, start-1);
        if (before == '_' || Py_UNICODE_ISALNUM(before)) return -1;
    }
    for (Py_ssize_t j = start; j < i; ++j) {
        if (PyUnicode_READ(kind, data, j) != PyUnicode_READ(mk, md, j)) return -1;
    }
    return start;
}

static PyObject *formatted_start_impl(PyObject *segment, PyObject *mask, int allow_template) {
    Py_ssize_t n = PyUnicode_GET_LENGTH(segment);
    if (PyUnicode_GET_LENGTH(mask) != n) {
        PyErr_SetString(PyExc_ValueError, "segment and mask lengths must match");
        return NULL;
    }
    int kind = PyUnicode_KIND(segment), mk = PyUnicode_KIND(mask);
    const void *data = PyUnicode_DATA(segment), *md = PyUnicode_DATA(mask);
    for (Py_ssize_t i = 1; i < n; ++i) {
        Py_ssize_t start = formatted_prefix_at(kind, data, mk, md, i, allow_template);
        if (start >= 0) return PyLong_FromSsize_t(start);
    }
    Py_RETURN_NONE;
}

static PyObject *native_formatted_start(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *segment, *mask;
    int allow_template;
    if (!PyArg_ParseTuple(args, "UUp:formatted_start", &segment, &mask, &allow_template)) return NULL;
    return formatted_start_impl(segment, mask, allow_template);
}

static int ascii_identifier_start(Py_UCS4 ch) {
    return ch == '_' || (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z');
}

/* A deliberately tiny subset of PEP 701/750: single-quoted ASCII text
 * with optional {ASCII_identifier} fields. No escapes, triple quotes,
 * conversions, format specs, debug syntax or nested expressions.
 * Return None for everything else; CPython remains authoritative. */
static Py_ssize_t simple_literal_end_at(int kind, const void *data, Py_ssize_t n,
                                       Py_ssize_t start, int templates) {
    Py_ssize_t i = start;
    Py_UCS4 first = PyUnicode_READ(kind, data, i++);
    if (format_letter(first, templates)) {
        if (i < n && raw_letter(PyUnicode_READ(kind, data, i))) ++i;
    } else if (raw_letter(first) && i < n && format_letter(PyUnicode_READ(kind, data, i), templates)) {
        ++i;
    } else return -1;
    if (i >= n) return -1;
    Py_UCS4 quote = PyUnicode_READ(kind, data, i++);
    if (quote != '\'' && quote != '"') return -1;
    if (n-i >= 2 && PyUnicode_READ(kind, data, i) == quote &&
                    PyUnicode_READ(kind, data, i+1) == quote) return -1;
    while (i < n) {
        Py_UCS4 ch = PyUnicode_READ(kind, data, i++);
        if (ch == quote) return i;
        if (ch < 32 || ch > 126 || ch == '\\' || ch == '}') return -1;
        if (ch == '{') {
            if (i >= n || !ascii_identifier_start(PyUnicode_READ(kind, data, i))) return -1;
            ++i;
            while (i < n) {
                ch = PyUnicode_READ(kind, data, i);
                if (!(ascii_identifier_start(ch) || (ch >= '0' && ch <= '9'))) break;
                ++i;
            }
            if (i >= n || PyUnicode_READ(kind, data, i++) != '}') return -1;
        }
    }
    return -1;
}

static PyObject *native_simple_literal_end(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *line;
    Py_ssize_t start;
    int templates;
    if (!PyArg_ParseTuple(args, "Unp:simple_literal_end", &line, &start, &templates)) return NULL;
    Py_ssize_t n = PyUnicode_GET_LENGTH(line);
    if (start < 0 || start >= n) {
        PyErr_SetString(PyExc_ValueError, "literal start outside line");
        return NULL;
    }
    Py_ssize_t end = simple_literal_end_at(PyUnicode_KIND(line), PyUnicode_DATA(line),
                                           n, start, templates);
    if (end < 0) Py_RETURN_NONE;
    return PyLong_FromSsize_t(end);
}

/* A complete simple formatted literal is already masked by the ordinary
 * quote scanner, except for its prefix. Validate that correspondence before
 * masking it. Any complex or ambiguous literal leaves the whole line for
 * the authoritative stateful Python path. Never change a partially accepted
 * mask on failure. */
static int mask_simple_formatted(PyObject *line, PyObject **mask_ptr, int templates) {
    PyObject *mask = *mask_ptr;
    Py_ssize_t n = PyUnicode_GET_LENGTH(line);
    int kind = PyUnicode_KIND(line), mk = PyUnicode_KIND(mask);
    const void *data = PyUnicode_DATA(line), *md = PyUnicode_DATA(mask);
    void *changed = NULL;
    for (Py_ssize_t i = 1; i < n; ++i) {
        Py_ssize_t start = formatted_prefix_at(kind, data, mk, md, i, templates);
        if (start < 0) continue;
        Py_ssize_t end = simple_literal_end_at(kind, data, n, start, templates);
        if (end < 0) goto unsupported;
        /* The original ordinary mask must agree on every literal code unit.
         * This excludes overlapping/malformed quote boundaries. */
        for (Py_ssize_t j = i; j < end; ++j) {
            if (PyUnicode_READ(mk, md, j) != ' ') goto unsupported;
        }
        if (mask_range(&changed, mask, n, start, i) < 0) {
            PyMem_Free(changed);
            return -1;
        }
        i = end - 1;
    }
    if (changed) {
        PyObject *updated = PyUnicode_FromKindAndData(mk, changed, n);
        PyMem_Free(changed);
        if (!updated) return -1;
        Py_DECREF(mask);
        *mask_ptr = updated;
    }
    return 0;
unsupported:
    PyMem_Free(changed);
    return 1;
}

/* Process independent complete lines in bounded batches. Stop BEFORE a
 * line requiring stateful handling; the Python caller owns that state.
 * Exact list/str inputs, no callbacks or GIL release during borrowed reads. */
static PyObject *native_lex_batch(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *lines;
    Py_ssize_t start;
    int formatted, templates;
    if (!PyArg_ParseTuple(args, "Onpp:lex_batch", &lines, &start, &formatted, &templates)) return NULL;
    if (!PyList_CheckExact(lines) || start < 0 || start > PyList_GET_SIZE(lines)) {
        PyErr_SetString(PyExc_ValueError, "expected exact line list and valid start");
        return NULL;
    }
    Py_ssize_t count = PyList_GET_SIZE(lines) - start;
    if (count > 128) count = 128;
    /* Snapshot only this bounded slice. Allocations in the scanner can
     * trigger GC callbacks that mutate the caller's original list. */
    PyObject *snapshot = PyList_GetSlice(lines, start, start + count);
    if (!snapshot) return NULL;
    PyObject *result = PyList_New(0);
    if (!result) {
        Py_DECREF(snapshot);
        return NULL;
    }
    count = PyList_GET_SIZE(snapshot);
    for (Py_ssize_t j = 0; j < count; ++j) {
        PyObject *line = PyList_GetItem(snapshot, j);
        if (!line) goto error;
        if (!PyUnicode_CheckExact(line)) break;
        Py_INCREF(line);
        Py_ssize_t n = PyUnicode_GET_LENGTH(line), i = 0;
        int kind = PyUnicode_KIND(line);
        const void *data = PyUnicode_DATA(line);
        while (i < n && Py_UNICODE_ISSPACE(PyUnicode_READ(kind, data, i))) ++i;
        if (n-i >= 2 && PyUnicode_READ(kind, data, i) == '/' &&
                        PyUnicode_READ(kind, data, i+1) == '*') {
            Py_DECREF(line);
            break;
        }
        PyObject *mask, *state;
        Py_ssize_t comment;
        if (lex_line_parts(line, Py_None, &mask, &state, &comment) < 0) {
            Py_DECREF(line);
            goto error;
        }
        int special = state != Py_None;
        Py_DECREF(state);
        /* An unchanged mask means no quote or comment was encountered.
         * There cannot be a formatted string prefix in such a line. */
        if (!special && formatted && mask != line) {
            int status = mask_simple_formatted(line, &mask, templates);
            if (status < 0) {
                Py_DECREF(mask);
                Py_DECREF(line);
                goto error;
            }
            special = status;
        }
        if (special) {
            Py_DECREF(mask);
            Py_DECREF(line);
            break;
        }
        PyObject *position = PyLong_FromSsize_t(comment);
        if (!position) {
            Py_DECREF(mask);
            Py_DECREF(line);
            goto error;
        }
        PyObject *item = PyTuple_New(4);
        if (!item) {
            Py_DECREF(position);
            Py_DECREF(mask);
            Py_DECREF(line);
            goto error;
        }
        PyTuple_SET_ITEM(item, 0, line);
        PyTuple_SET_ITEM(item, 1, mask);
        PyTuple_SET_ITEM(item, 2, position);
        PyTuple_SET_ITEM(item, 3, Py_NewRef(Py_False));
        int status = PyList_Append(result, item);
        Py_DECREF(item);
        if (status < 0) goto error;
    }
    Py_DECREF(snapshot);
    return result;
error:
    Py_DECREF(snapshot);
    Py_DECREF(result);
    return NULL;
}


static PyMethodDef methods[] = {
    {"simple_literal_end", native_simple_literal_end, METH_VARARGS, "Find end of a restricted simple formatted literal."},
    {"lex_batch", native_lex_batch, METH_VARARGS, "Scan up to 128 independent complete lines."},
    {"formatted_start", native_formatted_start, METH_VARARGS, "Find the first visible formatted-string prefix."},
    {"group_bounds", native_group_bounds, METH_O, "Locate outer balanced groups."},
    {"expression_separators", native_expression_separators, METH_O, "Locate top-level expression separators."},
    {"coalesce_positions", native_coalesce_positions, METH_O, "Locate top-level coalesce operators."},
    {"dot_ints", native_dot_ints, METH_VARARGS, "Guarded integer dot product over built-in zip."},
    {"sum_floats", native_sum_floats, METH_O, "Sum exact finite floats in original order."},
    {"map_integer_expression", native_map_integer_expression, METH_VARARGS, "Map a bounded integer expression."},
    {"filter_integer_expression", native_filter_integer_expression, METH_VARARGS, "Filter exact integers with bounded IR."},
    {"sum_integer_expression", native_sum_integer_expression, METH_VARARGS, "Reduce a bounded integer expression IR."},
    {"sum_field_pair_ints", native_sum_field_pair_ints, METH_VARARGS, "Fuse two guarded integer record reductions."},
    {"sum_field_lengths", native_sum_field_lengths, METH_VARARGS, "Sum exact string field lengths."},
    {"sum_field_ints", native_sum_field_ints, METH_VARARGS, "Sum exact integer fields with overflow fallback."},
    {"sum_lengths", native_sum_lengths, METH_O, "Sum lengths of exact Unicode strings."},
    {"byte_kernel_backend", native_byte_kernel_backend, METH_NOARGS, "Report the compiled byte kernel backend."},
    {"count_byte", native_count_byte, METH_VARARGS, "Count exact integers in bytes, lists or tuples."},
    {"sum_ints", native_sum_ints, METH_O, "Guarded signed integer reduction."},
    {"contains_any", native_contains_any, METH_VARARGS, "Ordered Unicode substring search."},
    {"max_ints", native_max_ints, METH_VARARGS, "Guarded strict seeded integer maximum."},
    {"min_ints", native_min_ints, METH_VARARGS, "Guarded strict seeded integer minimum."},
    {"lex_line", native_lex_line, METH_VARARGS, "Mask strings and comments with code-point offsets."},
    {"depth_after", native_depth_after, METH_VARARGS, "Scan delimiter nesting."},
    {"pipeline_positions", native_pipeline_positions, METH_O, "Find top-level pipeline and assignment offsets."},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT,
    "_native",
    "Native REPY compiler scanning primitives.",
    -1,
    methods,
    NULL, NULL, NULL, NULL
};

PyMODINIT_FUNC PyInit__native(void) {
    return PyModule_Create(&module);
}
