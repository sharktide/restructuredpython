"""Sphinx configuration."""
from pathlib import Path
import tomllib
from pygments.lexers import PythonLexer
from sphinx.highlighting import lexers

project = "reStructuredPython"
author = "Rihaan Meher"
copyright = "2025–2026, Rihaan Meher"
root = Path(__file__).resolve().parents[2]
release = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
extensions = ["myst_parser"]
exclude_patterns = []
html_theme = "furo"
html_favicon = "_static/icon.png"
html_static_path = ["_static"]
html_title = "reStructuredPython documentation"
html_theme_options = {
    "source_repository": "https://github.com/sharktide/restructuredpython/",
    "source_branch": "main",
    "source_directory": "docs/source/",
}
lexers["repy"] = PythonLexer()
