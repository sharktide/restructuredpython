# Shared-header compilation cache

Opt in with `repy repyconfig.toml --cache-headers`, `cache_headers = true` in the project configuration, or `compile_project(path, cache_headers=True)`. This works with parallel compilation: each worker owns its own bounded cache.

The cache lives only for the current build. Each include is still resolved, read and checked for cycles, root confinement and deduplication. Successful include scans of identical header contents and identical header-body transpilation results (including compiler mode and unroll limit) are reused. The full generated module is still validated and optimized normally. No persistent cache files, timestamps or deserialized executable data are trusted. A cached header may emit its scan or compilation warning only once per worker; errors are never cached.

Each worker has two independent LRU caches, one for successful include scans and one for transpilation. Each holds at most 64 entries and one million combined source/output code points. Source-map generation does not use these caches. Oversized bodies are compiled normally. Memory use in bytes varies with Unicode representation and Python object overhead. As with other project builds, do not edit the source tree concurrently. This optimization is most useful for projects sharing expensive REPY headers across multiple entrypoints; no runtime speedup is implied.
