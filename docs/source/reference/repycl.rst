repycl command
==============

Transpile and run a REPY file directly, without publishing a generated
Python file. Only execute trusted programs.

.. code-block:: shell

   repycl main.repy
   repycl main.repy argument --flag
   repycl -O2 --max-unroll 256 main.repy argument

Compiler options must precede the filename. Arguments after the
filename are forwarded to the script through sys.argv, including
strings that resemble compiler flags. -O selects AST level 0–3;
--max-unroll overrides the explicit unroll limit. Otherwise the
nearest project configuration supplies these settings. -v/--version
shows the installed version.

The script runs in a fresh main namespace and can import modules
next to the source file. Unicode source and input are supported.
Redirected Windows streams default to UTF-8 unless PYTHONIOENCODING
is explicitly set.

The API is ``run_file(filename, args=(), *, max_unroll=None, optimization=None)``. Runs execute in the current interpreter and
are serialized, but unrelated threads share process-global state.
This is not a sandbox. For compile-only validation use
:doc:`repy` with --check.
