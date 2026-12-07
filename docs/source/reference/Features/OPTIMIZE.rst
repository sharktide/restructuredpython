Optimization directives
=======================

All optimization directives are explicit source-level opt-ins.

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

Use a recognized module-level synchronous function without additional
decorators. Unsupported source shapes fail compilation; unsupported
runtime inputs fall back to the Python body. The REPY runtime is
required. See :doc:`../../guides/native-runtime` for the kernel catalog.

Loop unrolling
--------------

.. code-block:: repy

   values = []
   <OPTIMIZE unroll=4>
   for value in range(10) {
       if value == 3:
           continue
       values.append(value)
   }
   assert values == [i for i in range(10) if i != 3]

Factors greater than 1 expand synchronous for/while loops in their
original scope. The literal factor limit defaults to 128 and can
explicitly be raised to 4096. Separate expansion budgets apply.
Generated locals, formatting, tracing and timing can differ. Factors
0 or 1 use the legacy wrapper path, not this expansion. profile and
gct can be boolean literals; caching and parallel execution cannot
be enabled with unroll greater than 1.

Legacy wrappers
---------------

Profile, trace, cache, garbage-collection and parallel options are
explicit runtime effects. Legacy loop wrapping can change scope and
iteration behavior. Parallel execution is thread-based, not transactional
or guaranteed to accelerate CPU work. Prefer dedicated native, unrolling,
profiling and concurrency facilities for new code.
See :doc:`../../guides/security`.
