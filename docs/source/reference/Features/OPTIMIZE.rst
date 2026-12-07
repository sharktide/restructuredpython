Optimization directives
=======================

All optimization directives are explicit opt-ins. Ordinary Python is
unchanged without them.

Native functions
----------------

.. code-block:: repy

    <OPTIMIZE native=True>
    def count(values) {
        total = 0
        for value in values {
            total += len(value)
        }
        return total
    }

See :doc:`../../guides/native-runtime` for supported shapes and fallback rules.

Loop unrolling
--------------

.. code-block:: repy

    <OPTIMIZE unroll=4>
    for value in values {
        consume(value)
    }

The default maximum unroll factor is 128. Set max_unroll in the project
configuration or --max-unroll on the CLI, up to 4096; a separate expansion
budget prevents excessive generated code. Unrolling preserves ordinary
loop control, while generated code may be reformatted.

Legacy runtime wrappers
-----------------------

Profile, trace, cache, garbage-collection and parallel options are
explicit runtime features. Legacy loop wrapping can change local scope
and iteration semantics; do not use it where those properties matter.
Parallel execution is thread-based, not a transactional or CPU-native
execution mechanism. Caching must be limited to suitable pure functions.
The runtime package may be needed by the generated code.

See :doc:`../../guides/performance` before deploying optimized code.
