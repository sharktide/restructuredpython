Installation
============

Python 3.11 or newer is required. The wheel build matrix targets
CPython 3.11 through 3.14 on supported platforms. Source installations
can fall back to Python if the optional C extension cannot be built.
The base package has no third-party runtime dependencies.

Isolated environment
--------------------

.. code-block:: shell

   python -m venv .venv

On Linux/macOS:

.. code-block:: shell

   source .venv/bin/activate

On Windows PowerShell:

.. code-block:: powershell

   .\.venv\Scripts\Activate.ps1

Install and verify:

.. code-block:: shell

   python -m pip install --upgrade restructuredpython
   repy --version
   repy --help
   repycl --help
   python -c "from restructuredpython.parser import NATIVE_AVAILABLE; print(NATIVE_AVAILABLE)"

False means the compiler is using the reference backend; it does not
mean the installation is broken.

First program
-------------

Compile a source file:

.. code-block:: shell

   repy example.repy
   python example.py

Alternatively, compile and run without writing a Python file:

.. code-block:: shell

   repycl example.repy

The source language supports ordinary Python and optional extensions.
For example, save the following as ``example.repy``:

.. code-block:: repy

   def greet(name) {
       return f"Hello, {name}"
   }

   "Ada" |> greet |> print

See :doc:`../reference/compiler_plugins` for optional compilation targets.

Optional AOT toolchain
----------------------

.. code-block:: shell

   python -m pip install "restructuredpython[aot]"
   repy-aot --help

Native builds require a compatible C toolchain. Build only trusted source.
See :doc:`aot` and :doc:`direct-c`.

Development version
-------------------

To test an unreleased feature, clone the repository, select a reviewed
commit and install it into a separate environment:

.. code-block:: shell

   git clone https://github.com/sharktide/restructuredpython.git
   cd restructuredpython
   python -m pip install -e .
   python -m unittest discover -s tests -v

Pin a reviewed commit or release for deployment. See :doc:`editor`
for the independently versioned editor extension and :doc:`troubleshooting`
for command-path issues.
