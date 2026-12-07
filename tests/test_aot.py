import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from restructuredpython.aot import build_module

SOURCE = """
def count(values) {
    total = 0
    for value in values {
        total += len(value)
    }
    return total
}
"""


class AOTTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "demo.repy"
        self.source.write_text(SOURCE, encoding="utf-8")

    def run_module(self, path):
        program = (
            "import demo, json; "
            "print(json.dumps([demo.count(['😀','你好']), demo.count([b'abc']), demo.__file__]))"
        )
        result = subprocess.run([sys.executable, "-c", program], cwd=path,
                                capture_output=True, text=True, encoding="utf-8",
                                env={**os.environ, "PYTHONUTF8": "1"}, check=True)
        import json
        return json.loads(result.stdout)

    def test_python_only_and_no_clobber(self):
        dest = self.root / "out"
        self.assertEqual(build_module(self.source, dest, python_only=True), [dest / "demo.py"])
        self.assertEqual(self.run_module(dest)[:2], [3, 3])
        with self.assertRaises(FileExistsError):
            build_module(self.source, dest, python_only=True)
        for name in ("../bad", "a/b", "class", "pkg.__init__", "a..b", "con", "pkg.NUL", "COM1"):
            with self.assertRaises(ValueError):
                build_module(self.source, self.root / "bad", module=name, python_only=True)

    def test_invalid_source_leaves_no_output(self):
        self.source.write_text("if True {", encoding="utf-8")
        with self.assertRaises(SyntaxError):
            build_module(self.source, self.root / "out", python_only=True)
        self.assertFalse((self.root / "out").exists())

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_native_and_fallback_import(self):
        dest = self.root / "native"
        paths = build_module(self.source, dest)
        self.assertEqual(len(paths), 2)
        native = self.run_module(dest)
        self.assertEqual(native[:2], [3, 3])
        self.assertNotEqual(Path(native[2]).suffix, ".py")
        paths[1].unlink()
        fallback = self.run_module(dest)
        self.assertEqual(fallback[:2], native[:2])
        self.assertEqual(Path(fallback[2]).suffix, ".py")

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_typed_numeric_module(self):
        self.source.write_text(
            "import cython\n"
            "def sum_squares(n: cython.int) -> cython.longlong {\n"
            "    i: cython.int = 0\n"
            "    total: cython.longlong = 0\n"
            "    for i in range(n) {\n"
            "        total += i * i\n"
            "    }\n"
            "    return total\n"
            "}\n", encoding="utf-8")
        dest = self.root / "typed"
        artifacts = build_module(self.source, dest, typed=True)
        result = subprocess.run([sys.executable, "-c",
            "import demo; assert demo.sum_squares(1000) == sum(i*i for i in range(1000))"],
            cwd=dest, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(artifacts), 2)

    def test_dotted_artifact_tree(self):
        dest = self.root / "dotted"
        with self.assertRaisesRegex(ValueError, "overlay"):
            build_module(self.source, dest, module="pkg.demo", python_only=True)
        paths = build_module(self.source, dest, module="pkg.demo", python_only=True, overlay=True)
        self.assertEqual(paths, [dest / "pkg" / "demo.py"])
        self.assertFalse((dest / "pkg" / "__init__.py").exists())


    def test_python_input_preserved_byte_for_byte(self):
        source = self.root / "plain.py"
        payload = b"# coding: latin-1\r\nvalue = 'caf\xe9'\r\nanswer = 2 + 3\r\n"
        source.write_bytes(payload)
        # Existing REPY config does not silently optimize a Python input.
        (self.root / "repyconfig.toml").write_text("[config]\noptimization = 3\n", encoding="utf-8")
        paths = build_module(source, self.root / "plain-out", python_only=True)
        self.assertEqual(paths[0].read_bytes(), payload)
        self.assertEqual(source.read_bytes(), payload)
        paths = build_module(source, self.root / "optimized-out", python_only=True, optimization=2)
        data = paths[0].read_bytes()
        self.assertIn(b"answer = 5", data)
        ns = {}
        exec(compile(data, str(source), "exec"), ns)
        self.assertEqual(ns["value"], "caf\u00e9")
        self.assertEqual(source.read_bytes(), payload)

    def test_python_input_does_not_accept_repy_syntax(self):
        source = self.root / "plain.py"
        source.write_text("if True {\n    pass\n}\n", encoding="utf-8")
        with self.assertRaises(SyntaxError):
            build_module(source, self.root / "out", python_only=True)
        self.assertFalse((self.root / "out").exists())

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_compile_existing_python_without_renaming(self):
        source = self.root / "demo.py"
        payload = b"# coding: utf-8\n\ndef count(values):\n    return sum(map(len, values))\n"
        source.write_bytes(payload)
        dest = self.root / "python-native"
        artifacts = build_module(source, dest)
        imported = self.run_module(dest)
        self.assertEqual(imported[:2], [3, 3])
        self.assertNotEqual(Path(imported[2]).suffix, ".py")
        self.assertEqual(Path(imported[2]).resolve(), artifacts[1].resolve())
        self.assertEqual(artifacts[0].read_bytes(), payload)
        self.assertEqual(source.read_bytes(), payload)


    def test_directive_comments_not_silently_dropped(self):
        source = self.root / "directives.py"
        payload = b"# cython: boundscheck=True\nanswer = 2 + 3\n"
        source.write_bytes(payload)
        output = self.root / "out"
        with self.assertRaisesRegex(ValueError, "directives"):
            build_module(source, output, python_only=True, optimization=2)
        self.assertFalse(output.exists())
        paths = build_module(source, output, python_only=True, optimization=0)
        self.assertEqual(paths[0].read_bytes(), payload)


    def test_direct_c_validation_and_source_only(self):
        from restructuredpython.direct_c import plan_direct_c
        source = b"def weighted(values, scale):\n    total = 0\n    for x in values:\n        total += x*x + scale*x - 7\n    return total\n"
        plan = plan_direct_c(source, "demo")
        self.assertIn("mul_i(", plan.c_source)
        self.assertNotIn("scale", plan.c_source)
        self.source.write_bytes(source)
        output = self.root / "direct-python"
        self.assertEqual(build_module(self.source, output, backend="c", python_only=True)[0].read_bytes(), source)
        for invalid in (
            b"import os\n", b"def f(x): return other(x)\n",
            b"def f(x): return x.attr\n", b"def f(x): return x**2\n",
            b"def f(x=1): return x+1\n", b"def f(x): return x\n",
            b"def globals(x): return x+1\n", b"def f(x): return x+1\ndef f(x): return x+2\n",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                plan_direct_c(invalid, "demo")

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_binary_and_python_fallback(self):
        self.source.write_text(
            "def weighted(values, scale):\n"
            "    total = 0\n"
            "    for x in values:\n        total += x*x + scale*x - 7\n"
            "    return total\n"
            "def scalar(a, b):\n    return a//b + a%b\n", encoding="utf-8")
        dest = self.root / "direct"
        paths = build_module(self.source, dest, backend="c")
        program = r"""
import demo, os, random, sys
enabled = os.environ.get('EXPECT_NATIVE') == '1'
assert hasattr(demo.weighted, '__repy_native_kernel__') == enabled
rng = random.Random(5)
for data in ([], [True, False], [2**80], [-2**63], [1.5], [rng.randrange(-3000, 3000) for _ in range(4096)]):
    for scale in (3, -7, 2**80):
        assert demo.weighted(data, scale) == sum(x*x+scale*x-7 for x in data)
assert demo.weighted(iter([1, 2]), 3) == 0
assert demo.weighted([1, 2], scale=3) == 0
for a, b in [(-13, 7), (13, -7), (-2**63, -1), (2**90, 3)]:
    assert demo.scalar(a,b) == a//b+a%b
try:
    demo.scalar(1,0)
except ZeroDivisionError:
    pass
else:
    raise AssertionError('expected ZeroDivisionError')
if enabled:
    import importlib
    module = importlib.import_module(next(n for n in sys.modules if n.startswith('_repy_c_')))
    assert module.weighted([1,2], 3) == 0
    assert module.scalar(1,0) is NotImplemented
    assert module.scalar(1) is NotImplemented
    assert module.scalar(True, 2) is NotImplemented
"""
        def run(expect, pure):
            result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                env={**os.environ, "EXPECT_NATIVE": str(int(expect)), "REPY_PURE_PYTHON": str(int(pure))},
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        run(True, False)
        run(False, True)
        paths[1].unlink()
        run(False, False)


    def test_direct_c_control_flow_validation(self):
        from restructuredpython.direct_c import plan_direct_c
        source = b"def f(x,y):\n    if x > 0:\n        local = x+y\n    else:\n        local = y-x\n    return local*2\n"
        plan = plan_direct_c(source, "demo")
        self.assertIn("if ((a0 > (0LL)))", plan.c_source)
        for invalid in (
            b"def f(x):\n    if x:\n        y = 1\n    return y+1\n",
            b"def f(x):\n    if x:\n        x = 2\n    return x+1\n",
            b"def f(x):\n    y = other(x)\n    return y+1\n",
            b"def f(x):\n    while x:\n        x <<= 1\n    return x+1\n",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                plan_direct_c(invalid, "demo")

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_control_flow_native_parity(self):
        self.source.write_text(
            "def branch(x,y):\n"
            "    if x > 0:\n        local = x+y\n"
            "    else:\n        local = y-x\n"
            "    local = local*2\n"
            "    return local + (10//x if x != 0 else 0)\n"
            "def reduce(values, scale):\n"
            "    total = 0\n    for x in values:\n"
            "        total += (x*scale if x > 0 else 0)\n"
            "    return total\n", encoding="utf-8")
        dest = self.root / "direct-flow"
        build_module(self.source, dest, backend="c")
        program = r"""
import demo, importlib, random, sys
native = importlib.import_module(next(n for n in sys.modules if n.startswith('_repy_c_')))
rng = random.Random(29)
for x,y in [(0,2), (2**90,3), (-2**63,1), (True, 1), (2.5,3)] + [(rng.randrange(-10000,10000),rng.randrange(-10000,10000)) for _ in range(200)]:
    expected = (x+y if x>0 else y-x)*2 + (10//x if x!=0 else 0)
    assert demo.branch(x,y) == expected
assert native.branch(0,2) == 4
assert native.branch(3,2) == 13
assert native.branch(2**90,3) is NotImplemented
assert native.reduce([-2,0,1,4],3) == 15
assert demo.reduce([2**90],3) == 3*2**90
"""
        result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                                capture_output=True, text=True,
                                env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_direct_c_loop_validation(self):
        from restructuredpython.direct_c import plan_direct_c
        source = b"def f(n):\n    i = n\n    total = 0\n    while i > 0:\n        total = total + i\n        i = i-1\n    return total+0\n"
        plan = plan_direct_c(source, "demo")
        self.assertIn("--loop_budget;", plan.c_source)
        self.assertIn("if (!((", plan.c_source)
        for invalid in (
            b"def f(n):\n    while n:\n        n = n-1\n    return n+1\n",
            b"def f(n):\n    while n:\n        x = 2\n    return x+1\n",
            b"def f(n):\n    while n:\n        break\n    return n+1\n",
            b"def f(n):\n    while n:\n        pass\n    else:\n        n = 0\n    return n+1\n",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                plan_direct_c(invalid, "demo")

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_bounded_loop_parity(self):
        self.source.write_text(
            "def triangular(n):\n"
            "    i = n\n    total = 0\n"
            "    while i > 0:\n        total = total+i\n        i = i-1\n"
            "    return total+0\n"
            "def nested(n,m):\n"
            "    i = n\n    total = 0\n"
            "    while i>0:\n        j = m\n        while j>0:\n"
            "            total = total+i*j\n            j = j-1\n"
            "        i = i-1\n    return total+0\n", encoding="utf-8")
        dest = self.root / "direct-loops"
        build_module(self.source, dest, backend="c")
        program = r"""
import demo, importlib, sys
native = importlib.import_module(next(n for n in sys.modules if n.startswith('_repy_c_')))
for n in (-3,0,1,29,32768,32769,True,3.5):
    assert demo.triangular(n) == demo.triangular.__wrapped__(n)
assert native.triangular(32768) == 32768*32769//2
assert native.triangular(32769) is NotImplemented
for n,m in [(0,5),(5,0),(4,7),(180,180),(181,181)]:
    assert demo.nested(n,m) == demo.nested.__wrapped__(n,m)
assert native.nested(4,7) == 280
assert native.nested(181,181) is NotImplemented
"""
        result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                                capture_output=True, text=True,
                                env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_direct_c_common_expression_elimination(self):
        from restructuredpython.direct_c import plan_direct_c
        from unittest.mock import patch
        import restructuredpython.direct_c as direct
        source = b"def f(x,y):\n    return (x*y)+(x*y)+(x*y)\n"
        plan = plan_direct_c(source, "demo")
        self.assertEqual(plan.c_source.count("if (!mul_i("), 1)
        self.assertEqual(plan.companion, plan_direct_c(source, "demo").companion)
        with patch.object(direct, "_PREAMBLE", direct._PREAMBLE + "\n/* changed */\n"):
            self.assertNotEqual(plan.companion, plan_direct_c(source, "demo").companion)
        # Reassignments and separate branch scopes must not share temporaries.
        source = b"def f(x,y):\n    v=x*y\n    x=x+1\n    return v+x*y\n"
        self.assertEqual(plan_direct_c(source, "demo").c_source.count("if (!mul_i("), 2)
        source = b"def f(x,y):\n    return 1+(x*y if x>0 else x*y)\n"
        self.assertEqual(plan_direct_c(source, "demo").c_source.count("if (!mul_i("), 2)

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_repeated_expression_parity(self):
        self.source.write_text(
            "def repeated(x,y):\n    return (x*y)+(x*y)+(x*y)\n"
            "def changed(x,y):\n    v=x*y\n    x=x+1\n    return v+x*y\n"
            "def branch(x,y):\n    return (x*y if x>0 else 10//y)+(x*y)\n",
            encoding="utf-8")
        dest = self.root / "direct-cse"
        build_module(self.source, dest, backend="c")
        program = r"""
import demo
for fn in (demo.repeated,demo.changed,demo.branch):
    for x,y in ((1,2),(-3,4),(0,0),(5,0),(2**80,3),(True,4),(2.5,1)):
        try:
            expected=fn.__wrapped__(x,y)
        except ZeroDivisionError:
            try:
                fn(x,y)
            except ZeroDivisionError:
                continue
            raise AssertionError("missing division error")
        assert fn(x,y)==expected
"""
        result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                                capture_output=True, text=True,
                                env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)


    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_expression_reuse_inside_loop(self):
        self.source.write_text("def f(n):\n    i=n\n    total=0\n    while i>0:\n        total=total+(i*i)+(i*i)\n        i=i-1\n    return total+0\n", encoding="utf-8")
        dest = self.root / "direct-cse-loop"
        build_module(self.source, dest, backend="c")
        program = "import demo; assert demo.f(50)==demo.f.__wrapped__(50)==85850"
        result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                                capture_output=True, text=True,
                                env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)


    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_short_circuit_and_wide_products(self):
        self.source.write_text(
            "def choose(x,y):\n"
            "    v = 0\n"
            "    if (x != 0 and y//x > 1) or not y:\n"
            "        v += 1\n"
            "    return v+0\n"
            "def loop(n):\n"
            "    total = 0\n"
            "    while n > 0 and n < 100:\n"
            "        total += n\n        n -= 1\n"
            "    return total+0\n"
            "def product(x,y):\n    return x*y\n", encoding="utf-8")
        dest = self.root / "direct-short"
        build_module(self.source, dest, backend="c")
        program = r"""
import demo, importlib, sys
native = importlib.import_module(next(n for n in sys.modules if n.startswith('_repy_c_')))
for x,y in [(0,0),(0,2),(2,10),(-2,10),(2**90,3),(True,0),(2.5,10)]:
    assert demo.choose(x,y) == demo.choose.__wrapped__(x,y)
assert native.choose(0,0)==1
assert native.choose(0,2)==0
assert native.loop(10)==55
assert native.loop(100)==0
for n in (-5,0,1,99,100,2**80,True):
    assert demo.loop(n)==demo.loop.__wrapped__(n)
bounds = [-2**63,-2**63+1,-2**32,-2,-1,0,1,2,2**32,2**63-1]
for x in bounds:
    for y in bounds:
        expected=x*y
        actual=native.product(x,y)
        if -2**63 <= expected < 2**63:
            assert actual==expected
        else:
            assert actual is NotImplemented
        assert demo.product(x,y)==expected
"""
        result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                                capture_output=True, text=True,
                                env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_batch_aot_preflight_and_publication(self):
        from restructuredpython.aot import build_modules
        first = self.root / "alpha.py"
        second = self.root / "beta.py"
        first.write_text("def first(x): return x+1\n", encoding="utf-8")
        second.write_text("def second(x): return x*2\n", encoding="utf-8")
        output = self.root / "batch"
        result = build_modules([first, second], output, python_only=True, backend="c")
        self.assertEqual([p.name for p in result], ["alpha.py", "beta.py"])
        self.assertEqual(result[0].read_bytes(), first.read_bytes())
        self.assertEqual(result[1].read_bytes(), second.read_bytes())
        with self.assertRaises(FileExistsError):
            build_modules([first, second], output, python_only=True)
        failure = self.root / "failed-batch"
        second.write_text("def invalid(x): return arbitrary(x)\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            build_modules([first, second], failure, python_only=True, backend="c")
        self.assertFalse(failure.exists())
        other = self.root / "other"
        other.mkdir()
        duplicate = other / "ALPHA.py"
        duplicate.write_bytes(first.read_bytes())
        with self.assertRaises(ValueError):
            build_modules([first, duplicate], failure, python_only=True)
        self.assertFalse(failure.exists())

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_batch_direct_c_native_modules(self):
        from restructuredpython.aot import build_modules
        first = self.root / "alpha.py"
        second = self.root / "beta.py"
        first.write_text("def calculate(x): return x+1\n", encoding="utf-8")
        second.write_text("def calculate(x): return x*2\n", encoding="utf-8")
        output = self.root / "batch-native"
        paths = build_modules([first, second], output, backend="c")
        self.assertEqual(len(paths), 4)
        result = subprocess.run([sys.executable, "-c",
            "import alpha,beta; assert alpha.calculate(5)==6 and beta.calculate(5)==10; "
            "assert alpha.calculate.__repy_native_kernel__==beta.calculate.__repy_native_kernel__=='direct_c'"],
            cwd=output, capture_output=True, text=True,
            env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_direct_c_range_validation(self):
        from restructuredpython.direct_c import plan_direct_c
        plan = plan_direct_c(b"def f(n):\n    total=0\n    for i in range(n):\n        total+=i\n    return total+0\n", "demo")
        self.assertEqual(plan.range_functions, ("f",))
        self.assertIn("_range_is_builtin", plan.c_source)
        for source in (
            b"def f(n):\n    total=0\n    for i in range(n):\n        total+=i\n    return i+0\n",
            b"def f(n):\n    total=0\n    for n in range(n):\n        total+=n\n    return total+0\n",
            b"def f(n,range):\n    total=0\n    for i in range(n):\n        total+=i\n    return total+0\n",
            b"def f(n):\n    total=0\n    for i in range(n):\n        range=2\n        total+=i\n    return total+0\n",
        ):
            with self.subTest(source=source), self.assertRaises(ValueError):
                plan_direct_c(source, "demo")

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_range_native_parity(self):
        self.source.write_text(
            "def total(start,stop,step):\n"
            "    result=0\n    for i in range(start,stop,step):\n"
            "        result+=i\n        stop-=1\n"
            "    return result+0\n"
            "def nested(n,m):\n    total=0\n"
            "    for i in range(n):\n        for j in range(m):\n"
            "            total+=i*j\n    return total+0\n", encoding="utf-8")
        dest = self.root / "direct-range"
        build_module(self.source, dest, backend="c")
        program = r"""
import demo, importlib, sys
native = importlib.import_module(next(n for n in sys.modules if n.startswith('_repy_c_')))
for args in [(0,10,1),(10,0,-2),(0,0,1),(5,-5,3),(2**63-2,2**63-1,2),
             (2**90,2**90+3,1),(0,32769,1),(True,4,1)]:
    assert demo.total(*args)==demo.total.__wrapped__(*args)
assert native.total(0,10,1)==45
assert native.total(10,0,-2)==30
assert native.total(0,32769,1) is NotImplemented
assert native.total(0,10,0) is NotImplemented
try:
    demo.total(0,10,0)
except ValueError:
    pass
else:
    raise AssertionError('missing step error')
assert native.nested(4,7)==126
assert demo.nested(181,181)==demo.nested.__wrapped__(181,181)
seen=[]
def fake(*args):
    seen.append(args)
    return [7,8]
demo.range=fake
assert demo.total(0,10,1)==15
assert seen==[(0,10,1)]
del demo.range
assert demo.total(0,10,1)==45
"""
        result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                                capture_output=True, text=True,
                                env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_direct_c_inline_plan(self):
        from restructuredpython.direct_c import plan_direct_c
        plan = plan_direct_c(b"def square(x): return x*x\ndef f(x): return square(x)+1\n", "demo")
        self.assertEqual(plan.dependencies, (("f", ("square",)),))
        self.assertIn("long long inline", plan.c_source)
        for source in (
            b"def f(x): return f(x)+1\n",
            b"def square(x): return x*x\ndef f(square): return square(1)+1\n",
            b"def square(x): return x*x\ndef f(x): return square(x=x)+1\n",
        ):
            with self.subTest(source=source), self.assertRaises(ValueError):
                plan_direct_c(source, "demo")

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_direct_c_guarded_inlining_parity(self):
        self.source.write_text(
            "def square(x): return x*x\n"
            "def weighted(values,scale):\n"
            "    total=0\n    for x in values:\n"
            "        total+=square(x)*scale\n    return total\n"
            "def divide(x,y): return x//y\n"
            "def scalar(x,y): return divide(x,y)+1\n",
            encoding="utf-8")
        dest = self.root / "direct-inline"
        build_module(self.source, dest, backend="c")
        program = r"""
import demo, importlib, sys
native = importlib.import_module(next(n for n in sys.modules if n.startswith('_repy_c_')))
assert native.weighted([2,3],2)==26
for values in ([],[1,2,3],[-1,-3],[2**90],[True,3],[2.5,3]):
    assert demo.weighted(values,3)==demo.weighted.__wrapped__(values,3)
assert native.scalar(-7,3)==-2
try:
    demo.scalar(1,0)
except ZeroDivisionError:
    pass
else:
    raise AssertionError('missing error')
square=demo.square
seen=[]
def replacement(x):
    seen.append(x)
    return 7
demo.square=replacement
assert demo.weighted([2,3],2)==28
assert seen==[2,3]
demo.square=square
assert demo.weighted([2,3],2)==26
square.__wrapped__.__code__=(lambda x: x+10).__code__
assert square(2)==12
assert demo.weighted([2,3],2)==50
"""
        result = subprocess.run([sys.executable, "-c", program], cwd=dest,
                                capture_output=True, text=True,
                                env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_parallel_batch_aot_python_only(self):
        from restructuredpython.aot import build_modules
        paths = []
        for i in range(4):
            source = self.root / f"module{i}.py"
            source.write_text(f"def f(x): return x+{i}\n", encoding="utf-8")
            paths.append(source)
        sequential = build_modules(paths, self.root / "serial", python_only=True, backend="c")
        parallel = build_modules(paths, self.root / "parallel", python_only=True,
                                 backend="c", workers=2)
        self.assertEqual([p.name for p in sequential], [p.name for p in parallel])
        self.assertEqual([p.read_bytes() for p in sequential], [p.read_bytes() for p in parallel])
        paths[-1].write_text("def bad(x): return arbitrary(x)\n", encoding="utf-8")
        failed = self.root / "failed"
        with self.assertRaises(ValueError):
            build_modules(paths, failed, python_only=True, backend="c", workers=2)
        self.assertFalse(failed.exists())
        for workers in (True, 0, 9, 1.5):
            with self.assertRaises(ValueError):
                build_modules(paths, failed, python_only=True, workers=workers)

    @unittest.skipUnless(os.getenv("REPY_TEST_AOT") == "1", "AOT compiler CI only")
    def test_parallel_batch_direct_c_native(self):
        from restructuredpython.aot import build_modules
        paths = []
        for i in range(2):
            source = self.root / f"m{i}.py"
            source.write_text(f"def f(x): return x+{i}\n", encoding="utf-8")
            paths.append(source)
        output = self.root / "parallel-native"
        artifacts = build_modules(paths, output, backend="c", workers=2)
        self.assertEqual(len(artifacts), 4)
        result = subprocess.run([sys.executable, "-c",
            "import m0,m1; assert m0.f(10)==10 and m1.f(10)==11; "
            "assert m0.f.__repy_native_kernel__==m1.f.__repy_native_kernel__=='direct_c'"],
            cwd=output, capture_output=True, text=True,
            env={**os.environ, "REPY_PURE_PYTHON": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)
