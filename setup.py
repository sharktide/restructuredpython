"""Optional native compiler acceleration; source-only installs still work."""
import os

from setuptools import Extension, setup

extensions = []
if os.environ.get("REPY_PURE_PYTHON") != "1":
    extensions.append(
        Extension(
            "restructuredpython._native",
            ["restructuredpython/lib/compiler.c"],
            optional=True,
        )
    )

setup(ext_modules=extensions)
