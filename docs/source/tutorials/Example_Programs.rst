Example programs
================

These examples target the development compiler. Run commands from a
repository checkout with the package installed. All data is synthetic.

Complete syntax walkthrough
---------------------------

.. literalinclude:: ../../../examples/modern/syntax.repy
   :language: repy

The shared header is included from the same directory:

.. literalinclude:: ../../../examples/modern/shared.cdata
   :language: repy

.. code-block:: shell

   repycl examples/modern/syntax.repy

Expected output: HELLO REPY 1024 30. The constants are compile-time
snapshots; the None-only assignment preserves zero; until is a
pre-test loop. Pipelines are ordinary nested calls.

Native processing
-----------------

.. literalinclude:: ../../../examples/modern/native.repy
   :language: repy

.. code-block:: shell

   repycl examples/modern/native.repy

The script checks equality counts, nested Unicode string lengths,
fused field sums, integer/float buffers, dot products, mapping,
filtering, conditional expressions, substring membership and
arbitrary-precision fallback. Set REPY_PURE_PYTHON=1 before import
to compare fallback execution. These are correctness examples, not
measured speedup claims or billing/authorization implementations.

Unrolling
---------

.. literalinclude:: ../../../examples/modern/unroll.repy
   :language: repy

.. code-block:: shell

   repycl examples/modern/unroll.repy

Explicit expansion preserves the demonstrated continue behavior.
Read :doc:`../reference/Features/OPTIMIZE` for expansion limits.

AST optimization and inspection
-------------------------------

.. literalinclude:: ../../../examples/modern/optimizer.repy
   :language: python

.. code-block:: shell

   repycl -O0 examples/modern/optimizer.repy
   repycl -O3 examples/modern/optimizer.repy
   repy-inspect examples/modern/optimizer.repy -O3

Both executions must satisfy the same assertions. Inspection reports
applied transformations, not runtime timing.

Bounded asynchronous work
--------------------------

.. literalinclude:: ../../../examples/modern/concurrency.repy
   :language: python

.. code-block:: shell

   repycl examples/modern/concurrency.repy

Results remain in input order. The worker limit is per call.

Project configuration
---------------------

.. literalinclude:: ../../../examples/modern/project/repyconfig.toml
   :language: toml

.. code-block:: shell

   repy examples/modern/project/repyconfig.toml --check
   repy examples/modern/project/repyconfig.toml --mode optimized

Check-only mode writes nothing. The second command explicitly selects
O3 and publishes generated Python.

Direct C ahead-of-time compilation
----------------------------------

.. literalinclude:: ../../../examples/modern/direct_c.py
   :language: python

.. code-block:: shell

   repy-inspect examples/modern/direct_c.py --direct-c
   repy-aot examples/modern/direct_c.py --backend c --output-dir build-direct

The first command plans a native build without executing a C compiler.
The second builds a companion extension in a new directory. Read
:doc:`../guides/direct-c` for the restricted grammar and fallback rules.

Typed Cython AOT
----------------

.. literalinclude:: ../../../examples/modern/typed.repy
   :language: repy

.. code-block:: shell

   python -m pip install "restructuredpython[aot]"
   repy-aot examples/modern/typed.repy --typed --output-dir build-typed

This explicitly chooses Cython types, which may change accepted values
and arithmetic behavior. Build only trusted code. See
:doc:`../guides/typed-aot` and :doc:`../guides/production`.

Source maps and profiling
-------------------------

.. code-block:: python

   from restructuredpython import parse_with_source_map

   result = parse_with_source_map("if True {\n    value = 1 |> str\n}\n")
   print(result.source)
   print(result.lookup(2))

.. code-block:: shell

   repy-profile record --output profile.json examples/modern/native.repy
   repy-profile plan profile.json --min-calls 1

The profiler measures Python fallback, not native execution. It writes
a local report and requires a new report path. See
:doc:`../guides/profiling` and :doc:`../guides/source-maps`.
