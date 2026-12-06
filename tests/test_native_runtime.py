import random
import unittest
import warnings
from unittest.mock import patch

import restructuredpython as repy
from restructuredpython.parser import NATIVE_AVAILABLE

SOURCE = """
<OPTIMIZE native=True>
def count_chars(values: list[str]) -> int {
    total = 0
    for item in values {
        total += len(item)
    }
    return total
}
<OPTIMIZE native=True>
def sum_ints(values: list[int]) -> int {
    total = 0
    for value in values {
        total += value
    }
    return total
}
<OPTIMIZE native=True>
def contains_any(text: str, needles: list[str]) -> bool {
    for needle in needles {
        if needle in text {
            return True
        }
    }
    return False
}
"""


class NativeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.namespace = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(SOURCE), self.namespace)

    def test_runtime_dispatch_and_unicode(self):
        fn = self.namespace["count_chars"]
        if NATIVE_AVAILABLE:
            self.assertEqual(fn.__repy_native_kernel__, "sum_lengths")
        self.assertEqual(fn(["😀", "你好", "e\u0301", "\ud800"]), 6)
        self.assertEqual(fn(values=["hello"]), 5)
        self.assertEqual(fn(iter(["one", "two"])), 6)
        self.assertEqual(fn([b"abc"]), 3)

    def test_integer_overflow_and_subclasses(self):
        fn = self.namespace["sum_ints"]
        for values in ([], [1, -2, 3], [2**63-1, 1], [-2**63, -1], [10**100, 1], [True, 2], [1.5, 3]):
            self.assertEqual(fn(values), sum(values))
        class Custom(int):
            def __radd__(self, other):
                return 42
        self.assertEqual(fn([Custom(1)]), 42)

    def test_dynamic_len_binding(self):
        fn = self.namespace["count_chars"]
        self.namespace["len"] = lambda x: 99
        self.assertEqual(fn(["a", "b"]), 198)
        del self.namespace["len"]
        self.assertEqual(fn(["a"]), 1)

    def test_ordered_matching(self):
        fn = self.namespace["contains_any"]
        self.assertTrue(fn("你好😀", ["no", "😀"]))
        self.assertFalse(fn("abc", ["z", "q"]))
        self.assertTrue(fn("abc", ["a", object()]))
        with self.assertRaises(TypeError):
            fn("abc", [object()])

    def test_randomized_equivalence(self):
        rng = random.Random(17)
        for _ in range(200):
            data = [rng.choice(["hello", "😀", "你好", "", "\0"]) for _ in range(rng.randrange(100))]
            ints = [rng.randint(-10**12, 10**12) for _ in data]
            self.assertEqual(self.namespace["count_chars"](data), sum(map(len, data)))
            self.assertEqual(self.namespace["sum_ints"](ints), sum(ints))
            self.assertEqual(self.namespace["contains_any"]("你好", data), any(x in "你好" for x in data))

    def test_unsupported_patterns_fail(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with self.assertRaisesRegex(SyntaxError, "Unsupported native function"):
                repy.parse("<OPTIMIZE native=True>\ndef f(x) {\n    return x * 2\n}\n")
            with self.assertRaisesRegex(SyntaxError, "on its own"):
                repy.parse(SOURCE.replace("native=True", "native=True, cache=True"))


    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_kernels_handle_supported_inputs_directly(self):
        from restructuredpython import _native
        self.assertEqual(_native.sum_lengths(["😀", "你好"]), 3)
        self.assertEqual(_native.sum_ints([2, -3, 4]), 3)
        self.assertIs(_native.contains_any("hello", ["lo"]), True)
        self.assertIs(_native.sum_ints([2**63-1, 1]), NotImplemented)
        self.assertIs(_native.sum_lengths(["a"] * 32769), NotImplemented)

    def test_compatibility_unicode_marker(self):
        from restructuredpython.native_compiler import native_marker
        import unicodedata
        source = "_ｒｅｐｙ_ｎａｔｉｖｅ_ｍａｒｋｅｒ_０"
        self.assertNotIn(native_marker(source), unicodedata.normalize("NFKC", source))

    def test_combined_header_alias_collision_rejected(self):
        import ast
        import tempfile
        from pathlib import Path
        from restructuredpython.native_compiler import validate_native_bindings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            code = repy.parse(SOURCE)
        alias = next(node.names[0].asname for node in ast.walk(ast.parse(code))
                     if isinstance(node, ast.ImportFrom) and node.module == "restructuredpython.native_runtime")
        with self.assertRaisesRegex(SyntaxError, "collision"):
            validate_native_bindings(f"{alias} = 3\n" + code)


    def test_plain_python_internal_looking_names_are_not_reserved(self):
        source = ("from restructuredpython.native_runtime import native_function as _repy_native_dispatch_example\n"
                  "def f(x):\n    return x\n"
                  "alias = _repy_native_dispatch_example\n")
        self.assertEqual(repy.parse(source), source)


    def test_record_reductions(self):
        source = '''
<OPTIMIZE native=True>
def count_content(messages) {
    total = 0
    for message in messages {
        total += len(message["content"])
    }
    return total
}
<OPTIMIZE native=True>
def sum_usage(records) {
    total = 0
    for record in records {
        total += record["tokens"]
    }
    return total
}
'''
        namespace = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(source), namespace)
        count = namespace["count_content"]
        usage = namespace["sum_usage"]
        if NATIVE_AVAILABLE:
            self.assertEqual(count.__repy_native_kernel__, "sum_field_lengths")
            self.assertEqual(usage.__repy_native_kernel__, "sum_field_ints")
        self.assertEqual(count([{"content": "😀"}, {"content": "你好"}]), 3)
        self.assertEqual(count([{"content": b"abc"}]), 3)
        self.assertEqual(usage([{"tokens": 2**63 - 1}, {"tokens": 1}]), 2**63)
        self.assertEqual(usage([{"tokens": True}, {"tokens": 2}]), 3)
        with self.assertRaises(KeyError):
            count([{"content": "ok"}, {}])
        class Record(dict):
            def __getitem__(self, key):
                return "custom"
        self.assertEqual(count([Record(content="wrong")]), 6)
        namespace["len"] = lambda value: 10
        self.assertEqual(count([{"content": "a"}, {"content": "b"}]), 20)

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_record_kernels_guard_custom_keys_and_large_values(self):
        from restructuredpython import _native
        self.assertEqual(_native.sum_field_lengths([{"content": "😀"}], "content"), 1)
        self.assertEqual(_native.sum_field_ints([{"tokens": 2}, {"tokens": -1}], "tokens"), 1)
        self.assertIs(_native.sum_field_ints([{"tokens": 2**63}], "tokens"), NotImplemented)
        self.assertIs(_native.sum_field_lengths([{}], "content"), NotImplemented)
        events = []
        class Key(str):
            def __hash__(self):
                return str.__hash__(self)
            def __eq__(self, other):
                events.append(other)
                return str.__eq__(self, other)
        record = {Key("content"): "😀"}
        events.clear()
        self.assertIs(_native.sum_field_lengths([record], "content"), NotImplemented)
        self.assertEqual(events, [])
        self.assertEqual(len(record["content"]), 1)
        self.assertTrue(events)

    def test_random_record_differential(self):
        rng = random.Random(19)
        source = '''
<OPTIMIZE native=True>
def total(values) {
    result = 0
    for item in values {
        result += item["tokens"]
    }
    return result
}
'''
        namespace = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(source), namespace)
        for _ in range(200):
            values = [{"tokens": rng.randint(-10**18, 10**18), "other": "😀"}
                      for _ in range(rng.randrange(100))]
            self.assertEqual(namespace["total"](values), sum(v["tokens"] for v in values))


    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_record_wrapper_dispatches_to_c(self):
        from restructuredpython import _native
        source = '''
<OPTIMIZE native=True>
def chars(records) {
    total = 0
    for item in records {
        total += len(item["content"])
    }
    return total
}
<OPTIMIZE native=True>
def ints(records) {
    total = 0
    for item in records {
        total += item["tokens"]
    }
    return total
}
'''
        namespace = {}
        with patch.object(_native, "sum_field_lengths", wraps=_native.sum_field_lengths) as length_kernel:
            with patch.object(_native, "sum_field_ints", wraps=_native.sum_field_ints) as int_kernel:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    exec(repy.parse(source), namespace)
                values = [{"content": "😀", "tokens": 2}]
                self.assertEqual(namespace["chars"](values), 1)
                self.assertEqual(namespace["ints"](values), 2)
                length_kernel.assert_called_once_with(values, "content")
                int_kernel.assert_called_once_with(values, "tokens")


    def test_nested_record_fields(self):
        source = '''
<OPTIMIZE native=True>
def total(records) {
    result = 0
    for record in records {
        result += record["usage"]["tokens"]
    }
    return result
}
<OPTIMIZE native=True>
def chars(records) {
    result = 0
    for record in records {
        result += len(record["message"]["content"]["text"])
    }
    return result
}
'''
        namespace = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            generated = repy.parse(source)
            exec(generated, namespace)
        self.assertEqual(namespace["total"]([{"usage": {"tokens": 3}}, {"usage": {"tokens": 4}}]), 7)
        self.assertEqual(namespace["chars"]([{"message": {"content": {"text": "😀你好"}}}]), 3)
        with self.assertRaises(KeyError):
            namespace["total"]([{"usage": {}}])
        self.assertEqual(namespace["total"]([{"usage": {"tokens": 2**63}}, {"usage": {"tokens": 1}}]), 2**63 + 1)
        class Custom(dict):
            def __getitem__(self, key):
                return 99
        self.assertEqual(namespace["total"]([{"usage": Custom(tokens=1)}]), 99)

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_nested_native_kernel_direct_dispatch(self):
        from restructuredpython import _native
        values = [{"usage": {"tokens": 3}}, {"usage": {"tokens": 4}}]
        self.assertEqual(_native.sum_field_ints(values, ("usage", "tokens")), 7)
        self.assertIs(_native.sum_field_ints(values, ("a",) * 5), NotImplemented)
        self.assertIs(_native.sum_field_ints(values, ("usage", 1)), NotImplemented)
        self.assertIs(_native.sum_field_ints([{"usage": None}], ("usage", "tokens")), NotImplemented)
        events = []
        class Key(str):
            def __hash__(self):
                return str.__hash__(self)
            def __eq__(self, other):
                events.append(other)
                return str.__eq__(self, other)
        record = {"usage": {Key("tokens"): 1}}
        events.clear()
        self.assertIs(_native.sum_field_ints([record], ("usage", "tokens")), NotImplemented)
        self.assertEqual(events, [])
        source = "<OPTIMIZE native=True>\ndef total(records) {\n    n = 0\n    for record in records {\n        n += record['usage']['tokens']\n    }\n    return n\n}\n"
        namespace = {}
        with patch.object(_native, "sum_field_ints", wraps=_native.sum_field_ints) as kernel:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                exec(repy.parse(source), namespace)
            self.assertEqual(namespace["total"](values), 7)
            kernel.assert_called_once_with(values, ("usage", "tokens"))


    def test_fused_independent_reductions(self):
        source = '''
<OPTIMIZE native=True>
def usage(records) {
    prompt = 0
    for row in records {
        prompt += row["prompt_tokens"]
    }
    completion = 0
    for row in records {
        completion += row["completion_tokens"]
    }
    return prompt, completion
}
'''
        namespace = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            exec(repy.parse(source), namespace)
        fn = namespace["usage"]
        self.assertEqual(fn([{"prompt_tokens": 2, "completion_tokens": 5}]), (2, 5))
        self.assertEqual(fn([]), (0, 0))
        self.assertEqual(fn([{"prompt_tokens": 2**63, "completion_tokens": 1}]), (2**63, 1))
        with self.assertRaises(KeyError) as error:
            fn([{"prompt_tokens": 1}, {"completion_tokens": 1}])
        self.assertEqual(error.exception.args, ("prompt_tokens",))
        events = []
        class Custom(dict):
            def __getitem__(self, key):
                events.append(key)
                return 1
        self.assertEqual(fn([Custom(), Custom()]), (2, 2))
        self.assertEqual(events, ["prompt_tokens", "prompt_tokens", "completion_tokens", "completion_tokens"])
        if NATIVE_AVAILABLE:
            self.assertEqual(fn.__repy_native_kernel__, "sum_field_pair_ints")

    @unittest.skipUnless(NATIVE_AVAILABLE, "native extension required")
    def test_fused_native_kernel(self):
        from restructuredpython import _native
        rng = random.Random(37)
        for _ in range(200):
            rows = [{"x": rng.randint(-10000, 10000), "y": rng.randint(-10000, 10000)}
                    for _ in range(rng.randrange(100))]
            expected = sum(row["x"] for row in rows), sum(row["y"] for row in rows)
            self.assertEqual(_native.sum_field_pair_ints(rows, ("x", "y")), expected)
        self.assertIs(_native.sum_field_pair_ints([{"x": 1}], ("x", "y")), NotImplemented)
        self.assertIs(_native.sum_field_pair_ints([{"x": 2**63, "y": 1}], ("x", "y")), NotImplemented)
        self.assertIs(_native.sum_field_pair_ints([{"x": 1, "y": True}], ("x", "y")), NotImplemented)
