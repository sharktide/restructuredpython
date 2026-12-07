"""Report-only direct C benchmark against the existing IR and Python loops."""
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import timeit
import warnings

from restructuredpython.aot import build_module

SOURCE = """def weighted(values):
    total = 0
    for x in values:
        total += x*x + 3*x - 7
    return total
"""

INLINE_SOURCE = """def square(x):
    return x*x

def weighted(values):
    total = 0
    for x in values:
        total += square(x)
    return total
"""

PROGRAM = r"""
import json, random, statistics, timeit, warnings
import kernels
import inlined
import restructuredpython as repy

def baseline(values):
    total = 0
    for x in values:
        total += x*x + 3*x - 7
    return total

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    ns = {}
    exec(repy.parse("<OPTIMIZE native=True>\n" + SOURCE), ns)

rng = random.Random(42)
values = [rng.randrange(1, 16000) for _ in range(4096)]
assert kernels.weighted.__repy_native_kernel__ == "direct_c"
assert ns["weighted"].__repy_native_kernel__ == "sum_integer_expression"
assert kernels.weighted(values) == ns["weighted"](values) == baseline(values)
results = {}
for name, fn in (("python", baseline), ("native_ir", ns["weighted"]), ("direct_c", kernels.weighted)):
    results[name] = statistics.median(timeit.repeat(lambda: fn(values), number=200, repeat=7)) / 200
print(json.dumps({
    "workload": "integer_expression_reduction",
    "items": len(values),
    "python_seconds": results["python"],
    "ir_seconds": results["native_ir"],
    "direct_c_seconds": results["direct_c"],
    "speedup_vs_python": results["python"] / results["direct_c"],
    "speedup_vs_ir": results["native_ir"] / results["direct_c"],
}, indent=2))
plain = {}
exec(INLINE_SOURCE, plain)
assert inlined.weighted.__repy_native_kernel__ == "direct_c"
assert inlined.weighted(values) == plain["weighted"](values)
python_time = statistics.median(timeit.repeat(lambda: plain["weighted"](values), number=200, repeat=7)) / 200
native_time = statistics.median(timeit.repeat(lambda: inlined.weighted(values), number=200, repeat=7)) / 200
print(json.dumps({"workload": "inlined_integer_helper_reduction", "items": len(values),
                  "python_seconds": python_time, "direct_c_seconds": native_time,
                  "speedup_vs_python": python_time/native_time}, indent=2))
"""


def main():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        path = root / "kernels.py"
        path.write_text(SOURCE, encoding="utf-8")
        inline_path = root / "inlined.py"
        inline_path.write_text(INLINE_SOURCE, encoding="utf-8")
        output = root / "build"
        from restructuredpython.aot import build_modules
        build_modules([path, inline_path], output, backend="c")
        result = subprocess.run([sys.executable, "-c", "SOURCE = " + repr(SOURCE) + "\nINLINE_SOURCE = " + repr(INLINE_SOURCE) + "\n" + PROGRAM],
                                cwd=output, check=True, text=True, capture_output=True)
        print(result.stdout, end="")


if __name__ == "__main__":
    main()
