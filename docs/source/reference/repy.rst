repy Command
============

Compile a REPY source into ordinary Python.

.. code-block:: shell

    repy main.repy
    repy main.repy --output app.py
    repy main.repy --check
    repy repyconfig.toml --mode full
    repy main.repy --launch
    python -m restructuredpython --help

Options:

* ``-o / --output``: specify the output path for one source.
* ``--max-unroll N``: override the explicit loop unroll factor limit (default 128, ceiling 4096).
* ``-O / --optimization``: select optimization level 0–3 (default 0).
* ``--incremental / --no-incremental``: skip writes to byte-identical generated files (opt-in).
* ``-j / --workers``: opt-in project compilation process count (1–16).
* ``--cache-headers / --no-cache-headers``: reuse identical header bodies during a project build.
* ``--check``: validate generated Python without writing files.
* ``-q / --quiet``: suppress success output.
* ``-m / --mode``: select a named project configuration.
* ``-l / --launch``: run a script instead of generating a Python file.
* ``-v / --version``: show the installed version.

The compiler reads UTF-8 source and headers (including UTF-8 BOM and
CRLF line endings), validates generated Python, and reports failures
using a nonzero exit status.

See :doc:`repycl` for passing command-line arguments to scripts.
