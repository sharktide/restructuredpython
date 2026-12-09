import ast
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from restructuredpython.plugins import (
    API_VERSION, PluginError, Registry, Target, compile_file, compile_source, parse_ast,
)


class Example:
    api_version = API_VERSION

    @staticmethod
    def register(registry):
        registry.register_target(Target("example", ".txt", lambda unit, ctx: ast.dump(unit.tree)))
        registry.register_type("example", "Tensor", "opaque")
        registry.register_intrinsic("example", "infer", "operation")


class Entry:
    name = "example"

    def load(self):
        return Example


class PluginTests(unittest.TestCase):
    def test_pipeline_and_braces(self):
        unit = parse_ast("def f(x) {\n    return x |> abs\n}\n")
        self.assertIsInstance(unit.tree.body[0].body[0].value, ast.Call)
        self.assertEqual(unit.line_origins[1], 2)

    def test_restricted_directives(self):
        for source in ["include 'secret'\n", "const x = 1\n",
                       "<OPTIMIZE native=True>\ndef f():\n    pass\n"]:
            with self.subTest(source=source), self.assertRaises((SyntaxError, PluginError)):
                parse_ast(source)

    def test_no_execution(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "marker"
            parse_ast(f"open({str(path)!r}, 'w').write('bad')\n")
            self.assertFalse(path.exists())

    def test_registry_and_conflicts(self):
        registry = Registry()
        Example.register(registry)
        self.assertIn("Tensor", registry.context("example").types)
        self.assertIn("Call", compile_source("x = f(1)", target="example", registry=registry))
        with self.assertRaises(PluginError):
            Example.register(registry)

    def test_explicit_discovery_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d, patch(
                "restructuredpython.plugins.metadata.entry_points", return_value=[Entry()]):
            source = Path(d) / "sample.repy"
            source.write_text("x = 1", encoding="utf-8")
            result = compile_file(source, target="example", plugins=["example"], check=True)
            self.assertFalse(result.exists())
            compile_file(source, target="example", plugins=["example"])
            with self.assertRaises(FileExistsError):
                compile_file(source, target="example", plugins=["example"])

    def test_duplicate_entry_points(self):
        with patch("restructuredpython.plugins.metadata.entry_points", return_value=[Entry(), Entry()]):
            with self.assertRaises(PluginError):
                Registry().activate(["example"])

    def test_lifecycle(self):
        events = []
        registry = Registry()
        registry.register_target(Target("other", ".txt",
            lambda unit, ctx: events.append("emit") or "ok",
            validators=(lambda unit, ctx: events.append("validate"),),
            passes=(lambda unit, ctx: events.append("pass") or unit.tree,),
            artifact_validators=(lambda artifact, ctx: events.append("artifact"),)))
        self.assertEqual(compile_source("x = 1", target="other", registry=registry), "ok")
        self.assertEqual(events, ["validate", "pass", "validate", "emit", "artifact"])

    def test_non_regular_source_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "folder.repy"
            source.mkdir()
            with self.assertRaises(PluginError):
                compile_file(source, target="example", plugins=["example"])

    def test_incompatible_plugin_version(self):
        class Wrong(Example):
            api_version = True
        entry = Entry()
        with patch.object(entry, "load", return_value=Wrong), patch(
                "restructuredpython.plugins.metadata.entry_points", return_value=[entry]):
            with self.assertRaises(PluginError):
                Registry().activate(["example"])
