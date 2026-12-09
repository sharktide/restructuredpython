decorators.timer
================

Measures a synchronous function using time.time() and prints elapsed
wall-clock time on successful return.

.. code-block:: repy

   include 'decorators.timer'

   @timer
   def task() {
       return 42
   }

   assert task() == 42

The result is returned unchanged. This legacy helper prints two decimal
places, is not monotonic and does not print a completion timing if the
call raises. It does not await coroutine results. For reliable
benchmarks use time.perf_counter or timeit and the
:doc:`../../guides/performance` workflow.
