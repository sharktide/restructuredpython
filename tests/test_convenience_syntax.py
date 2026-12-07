import ast
import unittest
import restructuredpython as repy


class ConvenienceSyntaxTests(unittest.TestCase):
    def run_source(self, source):
        namespace = {}
        exec(repy.parse(source), namespace)
        return namespace

    def test_unless_evaluates_once_and_supports_else(self):
        ns = self.run_source('''
events = []
def check():
    events.append("check")
    return False
unless check() {
    events.append("unless")
}
else {
    events.append("else")
}
unless "😀":
    events.append("wrong")
unless False:
    events.append("colon")
''')
        self.assertEqual(ns["events"], ["check", "unless", "colon"])

    def test_unless_pipeline_and_header_comments(self):
        ns = self.run_source('''
unless " " |> str.strip |> bool { # hello
    result = "yes"
}
''')
        self.assertEqual(ns["result"], "yes")

    def test_null_assignment_is_lazy_and_none_only(self):
        ns = self.run_source('''
events = []
def default():
    events.append("default")
    return 12
a = None
a ??= default()
a ??= default()
b = 0
b ??= default()
c = False
c ??= default()
d = ""
d ??= default()
e = None
e ??= "  😀 " |> str.strip
''')
        self.assertEqual([ns[k] for k in "abcde"], [12, 0, False, "", "😀"])
        self.assertEqual(ns["events"], ["default"])

    def test_null_assignment_scope_and_comments(self):
        ns = self.run_source('''
def f(value) {
    value ??= ("a", "b") # default
    return value
}
result = f(None)
''')
        self.assertEqual(ns["result"], ("a", "b"))

    def test_invalid_targets_and_multi_statements(self):
        for source in ("obj.x ??= 1", "x[0] ??= 1", "x ??= 1; y = 2", "x ??= [", "x ??="):
            with self.subTest(source=source), self.assertRaises(SyntaxError):
                repy.parse(source)
        with self.assertRaises(NameError):
            self.run_source("undefined ??= 1")

    def test_plain_python_soft_names_preserved(self):
        source = 'unless = {"??=": "unless False {"}\nmatch = "unless"\n'
        self.assertEqual(repy.parse(source), source)
        ns = self.run_source('''
unless = {}
if True {
    unless ["key"] = 4
    value = "unless False { ??="
}
''')
        self.assertEqual(ns["unless"], {"key": 4})
        self.assertEqual(ns["value"], "unless False { ??=")

    def test_nested_include_inside_unless_rejected(self):
        with self.assertRaisesRegex(SyntaxError, "module level"):
            repy.parse("unless False {\n    include 'missing.cdata'\n}\n")


    def test_mixed_python_annotations_and_dictionary_literals(self):
        source = '''
unless: dict = {
    "x": 1,
}
unless True {
    raise AssertionError("unreachable")
}
unless: {
    "annotation": 1,
}
unless ["y"] = {
    "nested": 2,
}
'''
        ns = self.run_source(source)
        self.assertEqual(ns["unless"], {"x": 1, "y": {"nested": 2}})
        # Python 3.14 lazily evaluates module annotations; compare syntax,
        # not the implementation details of an exec() namespace.
        annotations = [node.annotation for node in ast.parse(repy.parse(source)).body
                       if isinstance(node, ast.AnnAssign)]
        self.assertEqual(len(annotations), 2)
        self.assertEqual(ast.literal_eval(annotations[1]), {"annotation": 1})

    def test_unindented_include_within_brace_rejected(self):
        for opener in ("unless False {", "if True {"):
            with self.subTest(opener=opener), self.assertRaisesRegex(SyntaxError, "module level"):
                repy.parse(opener + "\ninclude 'missing.cdata'\n    pass\n}\n")

    def test_until_truth_testing_and_else(self):
        ns = self.run_source("""
events = []
def done():
    events.append("check")
    return events.count("body") == 3
until done() { # loop condition
    events.append("body")
    continue
}
else {
    events.append("else")
}
until True:
    raise AssertionError("must not run")
until False:
    events.append("break")
    break
else:
    raise AssertionError("must not run")
""")
        self.assertEqual(ns["events"], ["check", "body", "check", "body",
                                        "check", "body", "check", "else", "break"])

    def test_until_pipeline_and_mixed_python(self):
        source = """
until = {}
if True {
    until ["key"] = 4
    until ["key"] |> bool {
        raise AssertionError("must not run")
    }
}
until: dict
literal = "until False {"
"""
        ns = self.run_source(source)
        self.assertEqual(ns["until"], {"key": 4})
        self.assertEqual(ns["literal"], "until False {")
        plain = "until = [1, 2]\nvalue = until[0]\n"
        self.assertEqual(repy.parse(plain), plain)

    def test_until_rejects_nested_include(self):
        for source in ("until True {\n    include 'missing.cdata'\n}\n",
                       "until True {\ninclude 'missing.cdata'\n    pass\n}\n"):
            with self.assertRaisesRegex(SyntaxError, "module level"):
                repy.parse(source)
