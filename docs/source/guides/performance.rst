Performance guide
=================

Measure before changing code
----------------------------

The C lexer and expression structural scanners speed up compilation, not the resulting application. AST passes
transform generated Python. Guarded native runtime kernels and AOT builds
may reduce application CPU time. Measure representative workloads, verify
output and exception equivalence, and compare CPU time, memory, latency and
throughput. Network-bound programs may see little benefit.

The native expression scanners locate balanced outer groups, top-level separators
and coalescing operators using Unicode code-point offsets. Python retains
syntax lowering and contextual decisions. Source-only builds retain equivalent
reference scanners. The compiler benchmark reports full transpilation and the
incremental benefit of the new scans; no application speedup is implied.

Pipeline chains are assembled once from validated prefix/suffix fragments.
Disjoint nested expressions are rewritten in a single output assembly pass,
retaining the prior right-to-left diagnostic order. This avoids repeated
copying of growing expressions. A report-only 5,000-stage rendering benchmark
isolates assembly; it does not imply that CPython can parse 5,000 nested calls.

On Python 3.12 and newer, the C scanner finds visible formatted-string
prefixes using the same Unicode word-boundary rules as the reference regular
expressions. Python's tokenizer still processes the full literal, including
nested replacement fields and template strings where supported. This
reduces regex work without changing formatted-string syntax.

The front end also avoids lexical masks on quote/comment-free lines outside
continued literals, allocates collision-resistant marker names only when the
corresponding directive is used, and skips unrelated diagnostic dispatch.
Source-map line counts avoid constructing temporary lists of all lines.
These fast paths retain the ordinary Python passthrough and existing errors.

The native front end processes up to 128 independent complete lines per C
call. It stops before a formatted literal, continued quote or C-style comment
and resumes through the existing stateful Python path. The bounded batch
retains identical code-point masks, comment offsets and line order. The
benchmark isolates batch dispatch from the pre-existing native scanner.

A successful Python grammar check during include discovery is reused by the
lowering stage. The public compiler resolves the source path/root and normalizes
newlines once per top-level parse; public include splitting, root confinement,
mode validation and source-map provenance remain intact.

Simple single-line ASCII f-strings and template strings with only plain
text and identifier replacement fields can bypass tokenizer setup in native
builds. Escapes, non-ASCII content, triple quotes, format specs, conversions,
nested expressions and other forms retain the authoritative CPython tokenizer.
The same source masks and literal end offsets are retained, and the benchmark
isolates the effect of the restricted native fast path.

Large tuple-unpacking `for` targets use one word-boundary scan instead of
repeated regular expression searches over growing prefixes. Pipeline placeholder
lookup uses bounded string searches instead of allocating a list of every
placeholder. Nested-only rewrites skip the outer separator pass when no
operators remain. The report-only benchmark isolates the target filter.

The native batch lexer constructs final line records directly rather than
allocating a temporary result tuple for each line. One-byte Unicode mask
runs use bulk memory fills, and unchanged masks need no formatted-prefix
scan. Batches take a bounded snapshot of input line references so allocation
and garbage-collection callbacks cannot invalidate borrowed input pointers.
The compiler benchmark reports complete source-line iteration with the
batch path enabled and disabled.

Repeated pipeline call stages containing placeholders or quoted text reuse
successful validation within one source parse. The cache is bounded to 256
stages of at most 1,024 characters each, does not cache errors, and is never
shared between sources, threads or builds. Plain stages bypass the cache.
The report-only benchmark compares identical repeated-placeholder source
with caching enabled and disabled.

Native batches also accept complete simple formatted-string literals on
Python 3.12+ (and template strings on 3.14+), using the same restricted
literal-end scanner. The ordinary quote mask must agree with the entire
literal, and only the visible prefix needs additional masking. If any
formatted literal is complex or ambiguous, the entire line falls back to
stateful CPython tokenization. The benchmark measures simple formatted
source-line iteration independently.

Large expressions containing many ordinary collection elements or call
arguments and only a few REPY operators now discover affected segments in
one scan. Untouched segments are copied as contiguous source ranges, with
no per-element lowering call. Short expressions use a small direct scan.
The existing delimiter rules, diagnostic order and exact output are retained.
A report-only 20,000-element fixture measures sparse lowering.

The source-only reference scanners now use precompiled structural-token
patterns to skip ordinary characters in long masks. Bracket depth,
matching groups, separators, overlapping question marks and Unicode
character offsets retain the previous behavior. Formatted-prefix discovery
streams the earliest visible match rather than collecting and sorting every
candidate. Dense punctuation may offer less benefit; the native extension
remains the preferred path. A report-only sparse-mask benchmark compares
against the previous character-by-character depth algorithm.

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
   repy repyconfig.toml --optimization 2

Native functions
----------------

.. code-block:: repy

   <OPTIMIZE native=True>
   def count_content(messages) {
       total = 0
       for message in messages {
           total += len(message["content"])
       }
       return total
   }

This is a compiler-recognized kernel, not unrestricted C code generation.
Exact-type guards and overflow checks keep the original Python fallback
available. Unsupported shapes fail compilation. Native execution needs
REPY on the target; set REPY_PURE_PYTHON=1 before importing to force fallback.

Ahead-of-time builds
--------------------

.. code-block:: shell

   python -m pip install "restructuredpython[aot]"
   repy-aot processing.py --output-dir build-processing
   repy-aot kernels.repy --output-dir build-kernels --typed

Cython is an optional build dependency. Compiled modules are platform and
Python ABI specific. Typed mode may change semantics and requires explicit
selection. Never build untrusted code.

Profiling
---------

.. code-block:: shell

   repy-profile record --output profile.json workload.repy
   repy-profile plan profile.json --min-calls 100

The profiler measures the calling thread, using Python fallback for guarded
native kernels. It ranks hotspots rather than automatically rewriting them.
Reports contain relative filenames, function names and timings, not arguments.

.. toctree::
   :maxdepth: 1

   optimizer
   native-runtime
   aot
   profiling
   concurrency
   incremental-output
   source-maps
   loop-fusion
   typed-aot
   parallel-builds
   header-cache
   inspection
   direct-c
