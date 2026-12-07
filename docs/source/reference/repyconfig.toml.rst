repyconfig.toml Configuration Guide
===================================

Run ``repy path/to/repyconfig.toml`` to compile every matching REPY source
under the directory containing that configuration file, regardless of
the current working directory. Exclusions are relative to that directory.

.. code-block:: toml

    [config]
    compile = "all"
    exclude = ["./tests/*", "./docs/*"]
    max_unroll = 128
    optimization = 0
    incremental = false
    workers = 1
    cache_headers = false

    [modes.full]
    exclude = []
    max_unroll = 512

Use ``--mode full`` (or ``-m full``) to override the base configuration.
Unknown modes and malformed configurations fail with a nonzero status.
Only ``compile = "all"`` is currently supported.

``max_unroll`` defaults to 128 and can be raised to 4096. An explicit
``--max-unroll N`` overrides the selected configuration. The compiler also
enforces a separate expansion budget, so large or nested loop bodies can
be rejected before the requested factor is reached.

For individual source files, the nearest ancestor repyconfig.toml
defines the include root and default unroll limit; without one, the
source's directory is the include root. An API caller may choose a
different include root explicitly.

Use ``--check`` to validate all matching files without writing output.
