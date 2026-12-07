"""Compatibility gate: real CPython source must survive O0 byte-for-byte (LF)."""
import ast
import importlib.util
from pathlib import Path
import tokenize
import unittest

import restructuredpython as repy


MODULES = (
    "argparse", "ast", "asyncio.base_events", "collections", "concurrent.futures",
    "contextlib", "dataclasses", "decimal", "difflib", "enum", "fnmatch",
    "functools", "graphlib", "heapq", "inspect", "ipaddress", "json.decoder",
    "json.encoder", "logging", "pathlib", "pprint", "queue", "random",
    "re", "shlex", "statistics", "string", "tempfile", "textwrap",
    "threading", "tokenize", "tomllib", "traceback", "types", "typing",
    "unittest.case", "urllib.parse", "uuid", "warnings", "weakref",
)


class CPythonCompatibilityTests(unittest.TestCase):
    def test_standard_library_source_is_preserved(self):
        checked = 0
        for module in MODULES:
            spec = importlib.util.find_spec(module)
            if spec is None or not spec.origin or not spec.origin.endswith(".py"):
                continue
            source_path = Path(spec.origin)
            if source_path.stat().st_size > 2 * 1024 * 1024:
                continue
            with self.subTest(module=module), tokenize.open(source_path) as file:
                source = file.read()
                generated = repy.parse(source, optimization=0)
                self.assertEqual(generated, source)
                self.assertEqual(ast.dump(ast.parse(source)), ast.dump(ast.parse(generated)))
                compile(generated, str(source_path), "exec")
                checked += 1
        self.assertGreaterEqual(checked, 25)

    def test_new_keywords_are_not_reserved_in_python(self):
        source = """
const = 1
constexpr = lambda x: x * 2
unless = {"?": "??=", "|>": "<OPTIMIZE native=True>"}
include = [const, constexpr(const)]
match unless:
    case {"?": value}:
        result = value
"""
        self.assertEqual(repy.parse(source, optimization=0), source)

    def test_modern_python_constructs(self):
        sources = [
            "async def f(x):\n    async with x as y:\n        return await y()\n",
            "def f(x, /, *args, y=1, **kwargs):\n    return (x, args, y, kwargs)\n",
            "def f():\n    try:\n        raise ExceptionGroup('x', [ValueError()])\n    except* ValueError:\n        pass\n",
            "text = f'{dict(x=1)} |> ??'\n",
            "def f():\n    x = yield from ()\n    return x\n",
        ]
        import sys
        if sys.version_info >= (3, 12):
            sources.append("type Alias[T] = list[T]\ndef f[T](x: T) -> T:\n    return x\n")
        if sys.version_info >= (3, 14):
            sources.append('text = t"hello {1+2} |> ??"\n')
        for source in sources:
            with self.subTest(source=source):
                self.assertEqual(repy.parse(source, optimization=0), source)
                compile(source, "<compatibility>", "exec")
