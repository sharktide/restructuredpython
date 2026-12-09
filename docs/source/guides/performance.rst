Performance guide
=================

Choose the right optimization
-----------------------------

Compilation speed and application speed are different measurements.
Start at O0 with representative tests, then select a technique for
a measured bottleneck.

.. list-table::
   :header-rows: 1
   :widths: 26 28 46

   * - Technique
     - Enable
     - Purpose
   * - Compiler scanners
     - Automatic optional C extension
     - Faster lexical/structural lowering, not application execution.
   * - Parallel project builds
     - -j N
     - Compile independent files in spawned processes.
   * - Header reuse / incremental output
     - --cache-headers / --incremental
     - Avoid repeated header work or identical writes.
   * - AST optimizer
     - -O1 to -O3
     - Bounded source transformations.
   * - Loop unrolling
     - <OPTIMIZE unroll=4>
     - Explicit expansion of synchronous loops.
   * - Native kernels
     - <OPTIMIZE native=True>
     - Guarded C implementations of recognized functions.
   * - Direct C AOT
     - repy-aot --backend c
     - Restricted integer programs in a companion extension.
   * - Cython AOT
     - repy-aot
     - Native extension from a broader Python module.
   * - Async concurrency
     - bounded_map
     - Bounded independent I/O, not CPU acceleration.

Optimization levels
-------------------

.. list-table::
   :header-rows: 1

   * - Level
     - Contract
   * - O0 (default)
     - No AST optimization.
   * - O1
     - Bounded literal folding and conditional expressions.
   * - O2
     - Also immutable literal membership lowering.
   * - O3
     - Also bounded local integer propagation in straight-line functions.

.. code-block:: shell

   repy main.repy -O2
   repy-inspect main.repy -O2

AST transformations may change formatting, comments, line numbers,
introspection and immutable identity. CPython may already perform
similar optimizations. No speedup is assumed.

Measure in three stages
-----------------------

1. Profile trusted representative code to find CPU hotspots.
2. Inspect pass counts and native sites; compare outputs, exceptions and types.
3. Benchmark the actual deployment workload: wall time, CPU, memory,
   throughput, tail latency and fallback frequency.

.. code-block:: shell

   repy-profile record --output profile.json workload.repy
   repy-profile plan profile.json --min-calls 100
   python benchmarks/runtime.py --repeat 7 --number 200

The profiler measures the calling-thread Python baseline; native wrappers
fall back while profiling. Microbenchmarks do not predict network latency.

Fallback
--------

Native kernels guard exact built-ins and checked arithmetic. Unsupported
source shapes fail compilation; unsupported runtime values and active
tracing/profiling fall back. Set REPY_PURE_PYTHON=1 before importing REPY
to compare guarded native and Python paths. This does not undo AST passes,
unrolling or Cython extension imports. Use original source or Python-only
artifacts for AOT comparison. See :doc:`production`.

.. toctree::
   :maxdepth: 1
   :caption: Build performance

   compiler-internals
   parallel-builds
   header-cache
   incremental-output

.. toctree::
   :maxdepth: 1
   :caption: Runtime optimization

   optimizer
   native-runtime
   loop-fusion
   aot
   direct-c
   typed-aot
   concurrency

.. toctree::
   :maxdepth: 1
   :caption: Analysis and debugging

   inspection
   profiling
   source-maps
