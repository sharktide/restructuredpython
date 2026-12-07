Production adoption
===================

Compatibility contract
----------------------

REPY is a Python superset. Default compilation must preserve the logical
behavior of valid Python. Syntax extensions and behavior-changing features
require explicit source syntax, directives, config or CLI/API options.
REPY is not a security sandbox.

Incremental migration
---------------------

1. Establish a Python baseline with regression tests.
2. Select a CPU-heavy module outside authorization and financial settlement.
3. Explicitly enable a compiler optimization or build the existing Python
   module with repy-aot. Keep source and fallback artifacts.
4. Compare outputs, exceptions, concurrency behavior and performance on
   representative inputs. Microbenchmarks do not predict service latency.
5. Pin dependencies, build in CI and deploy tested artifacts for the target ABI.

.. code-block:: toml

   [config]
   compile = "all"
   optimization = 0
   max_unroll = 128
   exclude = ["./tests/*", "./docs/*"]

Build and runtime safety
------------------------

- Use repy --check to validate generated Python.
- Includes must stay inside the project root.
- Never execute or build untrusted source.
- Do not assume annotations enforce runtime types.
- Avoid legacy loop wrapping when iteration order, scope or side effects matter.
- Do not cache tenant-specific or security-sensitive functions without
  correctly scoped keys and invalidation.
- Verify native and fallback paths, not just import success.
- Build native artifacts into a new directory and deploy only tested outputs.

Debugging
---------

Debug generated Python. AST transformations can reformat code and change
line numbers. Profiling locations refer to generated Python, including
flattened headers. Use -O0 and remove explicit directives to isolate issues.

Compatibility verification
--------------------------

The regression suite compiles a corpus of actual CPython standard-library
source on each supported Python version, without executing the corpus.
It checks exact O0 text preservation (with normalized line endings), AST
parity and successful Python compilation. It also covers version-specific
syntax and identifiers resembling REPY keywords. This is a regression gate,
not a proof of compatibility with every possible program or mixed-syntax file.

Native differential verification
--------------------------------

The native test suite also generates reproducible integer-expression
programs and compares their outputs with ordinary Python, including large
integers, negative inputs, booleans, floating-point inputs and iterators.
Malformed intermediate representations are tested directly against the C
validator. These tests run under the native sanitizer workflow as well as
normal CI. Generated test programs are bounded and use a fixed grammar;
this is differential regression coverage, not exhaustive fuzzing or a proof
of native safety.


A staged rollout for existing Python services
---------------------------------------------

Keep the original Python deployment working. Establish a baseline
for representative synthetic and production-shaped inputs, including
malformed input and exception behavior. Select a pure CPU-heavy
helper first, not an authentication, quota or settlement path.

.. list-table::
   :header-rows: 1

   * - Stage
     - Acceptance criteria
   * - O0 and syntax-only migration
     - Equivalent output, exceptions and dependency behavior.
   * - Build optimizations
     - Identical generated Python and repeatable check-only results.
   * - Guarded native pilot
     - Native and fallback differential tests; no precision loss.
   * - Optional AOT deployment
     - Verified import, matching ABI, tested fallback and rollback artifacts.
   * - Service rollout
     - Stable error rates, latency percentiles, memory and throughput.

Separate compile-time benchmarks from service performance. For a
network-bound inference gateway, optimize CPU-heavy parsing or
aggregation only after profiling; network latency may dominate.
Never infer token usage from character counts or replace financial
accounting with an approximate kernel.

Build and rollback example
--------------------------

.. code-block:: shell

   repy repyconfig.toml --check -O0
   repy-inspect kernels.py --direct-c
   repy-aot kernels.py --backend c --output-dir build-kernels

Pin the reviewed compiler revision, build dependencies, Python ABI
and platform. Test the generated module and companion together.
Keep original source and a verified Python-only deployment artifact.
Use REPY_PURE_PYTHON=1 before process startup for guarded REPY
native fallback testing. It does not undo AST rewriting or prevent
importing a compiled Cython module. Roll back by redeploying the
known-good artifact rather than editing a live build tree.

Operational checklist
---------------------

* Keep compiler/toolchain work in a trusted build environment.
* Use representative correctness tests, including unsupported types,
  integer overflow, custom objects, malformed records and exceptions.
* Measure CPU and wall time, memory, request throughput and tail latency.
* Preserve authorization, rate limits, billing and audit controls.
* Test worker cancellation and shutdown for asynchronous workloads.
* Keep a reproducible fallback and release rollback procedure.

See :doc:`security`, :doc:`performance` and
:doc:`../reference/compatibility` for specific contracts.
