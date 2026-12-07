Roadmap
=======

Priorities, not release commitments
-----------------------------------

The primary invariant is ordinary Python compatibility at O0.
Future features should use explicit syntax or options and document
lowering, evaluation order and limitations.

* Compiler throughput: reduce redundant scans and parsing, measure
  large builds and maintain native/reference parity.
* Runtime performance: extend guarded kernels and restricted AOT
  where benchmarks demonstrate value, preserving arithmetic and callbacks.
* Developer experience: better diagnostics, source maps, editor support
  and tested examples.
* Reliability: differential tests, cross-version coverage, sanitizers,
  reproducible benchmarks and complete docs.

A proposal is not a shipped feature. No release date or performance
multiplier is promised. See the changelog and repository pull requests.
