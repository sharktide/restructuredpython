Changelog
=========

3.0.0
-----

Version 3 introduces an extensible compiler architecture, native optimization
paths and expanded language and tooling support. The default compilation target
remains Python.

**Compatibility**

- Python 3.11 or later is required (previously 3.10 or later).
  The supported native wheel targets are CPython 3.11–3.14; a source
  installation can use the Python fallback when the C extension is unavailable.
- Ordinary Python compilation remains the default. Optimizations, native
  specialization, AOT compilation and plugin targets are opt-in. Consult the
  relevant reference before enabling them.
- Includes are confined to the configured project root. Output validation
  rejects unsafe paths and symbolic links.

**Language and compiler**

- Unicode-aware native C scanner, reference Python frontend, improved
  diagnostics and source maps.
- Pipeline argument placeholders, convenience syntax, compile-time constants,
  bounded loop unrolling and opt-in AST optimization.
- Guarded native runtime kernels, typed/direct C paths, optional Cython AOT
  compilation and Python fallback for unsupported specialization.
- Project-level parallel compilation, header caching, incremental output and
  compiler inspection/profiling tools.
- Compiler plugin API v1: explicit target and plugin activation, restricted
  syntax-only AST frontend, target-local type/intrinsic descriptors, validators,
  AST passes and artifact validation. Installed plugins are trusted executable
  build dependencies; the restricted frontend is not a sandbox.
- Native and fallback regression tests, cross-platform packaging, sanitizer
  checks and security analysis.

See the :doc:`language reference <reference/index>`,
:doc:`compiler plugin reference <reference/compiler_plugins>` and
:doc:`performance guide <guides/performance>` for supported behavior and
limitations. No general runtime speedup is guaranteed.


Historical releases
-------------------

These are summaries of the earlier release notes. Historical feature
claims do not override the current language reference.

* 2.6.0: explicit function optimization, indentation fixes for directives,
  and legacy multithreaded loop support.
* 2.5.0–2.5.1: initial OPTIMIZE markers, CLI version flags, syntax guide
  restoration and clarification of then-supported function behavior.
* 2.4.0: public parse and check_syntax APIs.
* 2.3.0: compiler fixes and license updates.
* 2.2.0–2.2.1: colored errors and importlib fixes.
* 2.1.0–2.1.1: legacy strict_types decorator and bug fixes.
* 2.0.0: native C compiler acceleration work.
* 1.1.0: direct script launcher (repycl).
* 1.0.0: bundled decorators.
* 0.8.0: multiline comments.
* 0.7.0: function pipelines.
* 0.6.0: with, match and case support.
* 0.5.0: reusable header files.
* 0.4.0: class statements.
* 0.3.0: fixes for Python constructs including formatted strings.
* 0.2.0: exception-handling syntax support.
* 0.1.0: initial compiler.

See the `repository history <https://github.com/sharktide/restructuredpython/commits/main/>`_
for the original implementation history and issue references.
