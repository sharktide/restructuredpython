# Runtime profiling and benchmarks

Profile trusted REPY code locally:

```bash
repy-profile record --output profile.json server_workload.repy
repy-profile plan profile.json --min-calls 100 --limit 20
```

The report excludes compilation and records project-relative function names,
call counts and timings (not arguments, request payloads or source text).
Function names/paths themselves can be sensitive; keep the file private.
The report is capped at 1,000 rows and 2 MiB, never uploaded and never
overwrites an existing file. Generated-code line numbers may differ from REPY
source. cProfile reports timing rather than pure CPU samples and can affect
performance; don't use it for production request profiling without review.

The plan ranks optimization candidates by self time and call count.
It is a profile-guided selection tool, not automatic PGO or automatic
native compilation. Review the function's types, side effects, correctness
and benchmarks before opting into native compilation.

```bash
python benchmarks/runtime.py --repeat 7 --number 200
REPY_PURE_PYTHON=1 python benchmarks/runtime.py
```

The synthetic workload models message length estimation, routing keyword
search and integer usage aggregation. It uses no customer data, no network,
and checks results before timing. CI prints report-only benchmark results
with native dispatch status. Benchmark ratios vary by platform and workload;
they do not predict gateway end-to-end latency or financial correctness.
