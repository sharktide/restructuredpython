# Security and trust boundaries

REPY is a compiler and optional runtime, not a sandbox. Use trusted
source, dependencies, output directories, binaries and build tools.
Parsing/checking do not intentionally execute application code, but
are not hardened isolation mechanisms for hostile inputs.

## Compiler and filesystem

- Includes resolve inside the configured source root or bundled headers;
  cycles, excessive depth and escaping paths are rejected.
- Outputs must be Python files; source aliases and symbolic-link
  targets are rejected. Projects detect case-folded collisions.
- Project validation precedes publication; replacement and rollback
  are best-effort, not a filesystem-wide transaction.
- Do not concurrently modify source/output trees or allow untrusted
  users to write into them during compilation.
- Incremental output uses byte comparison; header reuse is bounded
  and build-local, not a persistent executable cache.

## Explicit native execution

Compile-time constants interpret a bounded allowlist without eval/exec
of application code. Native kernels guard exact types and overflow;
unsupported inputs use the original function. Internal C entrypoints
are not a stable API. Immutable byte kernels can release the GIL in
bounded chunks; mutable-object kernels retain it. Native work is not
an application-level lock or rate limiter.

AOT builds use trusted tools and produce executable artifacts. Pin
dependencies and deploy only tested artifacts matching the Python ABI.
Typed mode explicitly changes the type/arithmetic contract.

## Application-level effects

- A caller-provided role string is not authenticated authorization.
- Legacy logging prints arguments/results. Memoization is unbounded
  and not tenant-aware. Retry can repeat side effects.
- Keep billing, quotas, permissions and validation independently tested.
- Profiling records local names/paths/timings; protect the reports.

Report bugs with synthetic minimal reproduction, compiler version,
interpreter, platform, configuration and expected/actual results.
Do not publish secrets or sensitive customer data.
