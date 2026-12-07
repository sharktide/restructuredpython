"""Linear validation of combined native header imports."""
import ast
import unittest
from unittest.mock import patch

from restructuredpython.native_compiler import validate_native_bindings


ALIAS = "_repy_native_dispatch_example"
IMPORT = f"from restructuredpython.native_runtime import native_function as {ALIAS}\n"


class NativeBindingValidationTests(unittest.TestCase):
    def test_many_duplicate_imports_require_only_two_tree_walks(self):
        source = "".join(IMPORT + f"@{ALIAS}('sum_ints')\ndef f{i}(x):\n    return x\n"
                         for i in range(256))
        with patch.object(ast, "walk", wraps=ast.walk) as walk:
            self.assertEqual(validate_native_bindings(source), source)
            self.assertEqual(walk.call_count, 2)

    def test_import_alias_collisions_still_rejected(self):
        for collision in (
            f"from .restructuredpython.native_runtime import native_function as {ALIAS}\n",
            f"from other import native_function as {ALIAS}\n",
            f"import other as {ALIAS}\n",
            f"{ALIAS} = 3\n",
            f"def f({ALIAS}): pass\n",
            f"@{ALIAS}('unsupported')\ndef f(x): pass\n",
        ):
            with self.subTest(collision=collision), self.assertRaisesRegex(SyntaxError, "collision"):
                validate_native_bindings(IMPORT + collision)
