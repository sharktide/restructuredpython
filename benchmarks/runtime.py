"""Synthetic gateway-like runtime workloads. No network or customer data."""
import argparse
import json
import random
import statistics
import struct
import timeit
import warnings

import restructuredpython as repy

REPY = """
<OPTIMIZE native=True>
def highest(values, initial):
    best = initial
    for value in values:
        if value > best:
            best = value
    return best


<OPTIMIZE native=True>
def integer_dot(left, right):
    total = 0
    for x, y in zip(left, right):
        total += x*y
    return total

<OPTIMIZE native=True>
def sum_float_values(values):
    total = 0.0
    for x in values:
        total += x
    return total

<OPTIMIZE native=True>
def mapped(values):
    out = []
    for x in values:
        out.append(x*x + 3*x - 7)
    return out

<OPTIMIZE native=True>
def filtered_list(values):
    out = []
    for x in values:
        if x % 3 == 0:
            out.append(x)
    return out

<OPTIMIZE native=True>
def count_byte(data, target):
    total = 0
    for item in data:
        if item == target:
            total += 1
    return total

<OPTIMIZE native=True>
def filtered(values):
    total = 0
    for x in values:
        if x > 8000:
            total += x // 3 + x % 3
    return total

<OPTIMIZE native=True>
def weighted(values):
    total = 0
    for x in values:
        total += x*x + 3*x - 7
    return total

<OPTIMIZE native=True>
def fused_usage(records: list[dict]):
    prompt = 0
    for row in records:
        prompt += row["prompt_tokens"]
    completion = 0
    for row in records:
        completion += row["completion_tokens"]
    return prompt, completion

<OPTIMIZE native=True>
def count_record_chars(records: list[dict]) -> int {
    total = 0
    for record in records {
        total += len(record["content"])
    }
    return total
}

<OPTIMIZE native=True>
def count_chars(messages: list[str]) -> int {
    total = 0
    for message in messages {
        total += len(message)
    }
    return total
}
<OPTIMIZE native=True>
def contains_keyword(text: str, keywords: list[str]) -> bool {
    for keyword in keywords {
        if keyword in text {
            return True
        }
    }
    return False
}
<OPTIMIZE native=True>
def total_usage(tokens: list[int]) -> int {
    total = 0
    for count in tokens {
        total += count
    }
    return total
}
"""


def baseline_highest(values, initial):
    best = initial
    for value in values:
        if value > best:
            best = value
    return best


def baseline_chars(messages):
    total = 0
    for message in messages:
        total += len(message)
    return total


def baseline_keywords(text, keywords):
    for keyword in keywords:
        if keyword in text:
            return True
    return False


def baseline_usage(tokens):
    total = 0
    for count in tokens:
        total += count
    return total


def baseline_record_chars(records):
    total = 0
    for record in records:
        total += len(record["content"])
    return total


def baseline_fused_usage(records):
    prompt = 0
    for row in records:
        prompt += row["prompt_tokens"]
    completion = 0
    for row in records:
        completion += row["completion_tokens"]
    return prompt, completion


def baseline_weighted(values):
    total = 0
    for x in values:
        total += x*x + 3*x - 7
    return total


def baseline_filtered(values):
    total = 0
    for x in values:
        if x > 8000:
            total += x // 3 + x % 3
    return total


def baseline_byte_count(data, target):
    total = 0
    for item in data:
        if item == target:
            total += 1
    return total


def baseline_mapped(values):
    out = []
    for x in values:
        out.append(x*x + 3*x - 7)
    return out


def baseline_filtered_list(values):
    out = []
    for x in values:
        if x % 3 == 0:
            out.append(x)
    return out


def baseline_floats(values):
    total = 0.0
    for x in values:
        total += x
    return total


def baseline_dot(left, right):
    total = 0
    for x, y in zip(left, right):
        total += x*y
    return total


def workloads():
    rng = random.Random(42)
    messages = ["synthetic prompt 😀 你好 " * rng.randrange(1, 20) for _ in range(4096)]
    tokens = [rng.randrange(1, 16000) for _ in messages]
    prompt = "synthetic query text " * 40 + "target"
    keywords = [f"keyword_{i}" for i in range(200)] + ["target"]
    records = [{"role": "user", "content": text} for text in messages]
    usage = [{"prompt_tokens": value, "completion_tokens": value // 2} for value in tokens]
    data = bytes(range(256)) * 256
    floats = [value / 7.0 for value in tokens]
    buffer = memoryview(struct.pack("d" * len(floats), *floats)).cast("d")
    integers = memoryview(struct.pack("i" * len(tokens), *tokens)).cast("i")
    weights = [rng.randrange(-100, 100) for _ in tokens]
    wide = [value * 2**32 for value in tokens]
    packed_weights = memoryview(struct.pack("i" * len(weights), *weights)).cast("i")
    return [
        ("seeded_integer_maximum", baseline_highest, "highest", (tokens, 0)),
        ("integer_dot_product", baseline_dot, "integer_dot", (tokens, weights)),
        ("packed_int32_dot_product", baseline_dot, "integer_dot", (integers, packed_weights)),
        ("wide_integer_dot_product", baseline_dot, "integer_dot", (wide, weights)),
        ("immutable_int32_buffer_sum", baseline_usage, "total_usage", (integers,)),
        ("float_list_sum", baseline_floats, "sum_float_values", (floats,)),
        ("immutable_float_buffer_sum", baseline_floats, "sum_float_values", (buffer,)),
        ("integer_list_mapping", baseline_mapped, "mapped", (tokens,)),
        ("integer_list_filtering", baseline_filtered_list, "filtered_list", (tokens,)),
        ("immutable_byte_count", baseline_byte_count, "count_byte", (data, 7)),
        ("integer_list_count", baseline_byte_count, "count_byte", (tokens, tokens[0])),
        ("immutable_byte_sum", baseline_usage, "total_usage", (data,)),
        ("conditional_integer_reduction", baseline_filtered, "filtered", (tokens,)),
        ("integer_expression_reduction", baseline_weighted, "weighted", (tokens,)),
        ("fused_integer_record_reductions", baseline_fused_usage, "fused_usage", (usage,)),
        ("message_record_character_reduction", baseline_record_chars, "count_record_chars", (records,)),
        ("message_character_reduction", baseline_chars, "count_chars", (messages,)),
        ("routing_keyword_scan", baseline_keywords, "contains_keyword", (prompt, keywords)),
        ("integer_usage_aggregation", baseline_usage, "total_usage", (tokens,)),
        ("small_integer_dispatch", baseline_usage, "total_usage", (tokens[:8],)),
    ]


def benchmark(*, repeat=7, number=200):
    if not 1 <= repeat <= 30 or not 1 <= number <= 100000:
        raise ValueError("repeat and number outside supported limits")
    namespace = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        exec(repy.parse(REPY), namespace)
    results = []
    for name, baseline, function, args in workloads():
        optimized = namespace[function]
        assert optimized(*args) == baseline(*args), name
        original = statistics.median(timeit.repeat(lambda: baseline(*args), repeat=repeat, number=number)) / number
        native = statistics.median(timeit.repeat(lambda: optimized(*args), repeat=repeat, number=number)) / number
        results.append({"workload": name, "python_seconds": original, "repy_seconds": native,
                        "speedup": original / native, "native_dispatch": hasattr(optimized, "__repy_native_kernel__")})
    return results


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--repeat", type=int, default=7)
    cli.add_argument("--number", type=int, default=200)
    args = cli.parse_args()
    print(json.dumps(benchmark(repeat=args.repeat, number=args.number), indent=2))


if __name__ == "__main__":
    main()
