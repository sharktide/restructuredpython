"""Sphinx configuration."""
from pathlib import Path
import tomllib
from pygments.lexer import inherit, bygroups
from pygments.lexers import PythonLexer
from pygments.token import Comment, Keyword, Operator, Text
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
html_title = "reStructuredPython"
html_css_files = ["repy-docs.css"]
html_theme_options = {
    "sidebar_hide_name": False,
    "light_css_variables": {
        "color-brand-primary": "#345cc4",
        "color-brand-content": "#345cc4",
        "font-stack": "system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
        "font-stack--monospace": "ui-monospace, SFMono-Regular, Consolas, Liberation Mono, monospace",
    },
    "dark_css_variables": {
        "color-brand-primary": "#9cb5ff",
        "color-brand-content": "#9cb5ff",
    },
}

html_theme_options.update({
    "source_repository": "https://github.com/sharktide/restructuredpython/",
    "source_branch": "main",
    "source_directory": "docs/source/",
})


class RepyLexer(PythonLexer):
    """Documentation-only lexical highlighting; the compiler is authoritative."""

    name = "reStructuredPython"
    aliases = ["repy"]
    filenames = ["*.repy", "*.cdata"]
    tokens = {
        "root": [
            (r"^[ \t]*/\*(?s:.*?)\*/", Comment.Multiline),
            (r"^[ \t]*<OPTIMIZE\b[^>\n]*>", Comment.Preproc),
            (r"^([ \t]*)(const|constexpr)(?=[ \t]+[^\W\d]\w*[ \t]*(?:=|\())",
             bygroups(Text, Keyword.Declaration)),
            (r"^([ \t]*)(include)(?=[ \t]+['\"])", bygroups(Text, Keyword)),
            (r"^([ \t]*)(unless|until)(?=[ \t]+\S.*[:{][ \t]*(?:#.*)?$)",
             bygroups(Text, Keyword)),
            (r"\?\?=|\?\?|\|>|\?", Operator),
            inherit,
        ],
    }


lexers["repy"] = RepyLexer()
