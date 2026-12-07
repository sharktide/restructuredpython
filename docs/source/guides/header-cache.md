# Shared-header compilation cache

Opt in with `repy repyconfig.toml --cache-headers`, `cache_headers = true` in the project configuration, or `compile_project(path, cache_headers=True)`. This works with parallel compilation: each worker owns its own bounded cache.

The cache lives only for the current build. Each include is still resolved, read, split and checked for cycles, root confinement and deduplication. Only identical header-body transpilation results (including compiler mode and unroll limit) are reused. The full generated module is still validated and optimized normally. No persistent cache files, timestamps or deserialized executable data are trusted. A cached header may emit its compilation warning only once per worker; errors are never cached.

Each cache holds at most 64 entries and one million combined source/output code points, with LRU eviction. Oversized bodies are compiled normally. Memory use in bytes varies with Unicode representation and Python object overhead. As with other project builds, do not edit the source tree concurrently. This optimization is most useful for projects sharing expensive REPY headers across multiple entrypoints; no runtime speedup is implied.
