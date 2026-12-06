repyconfig.toml Configuration Guide
===================================

Run ``repy repyconfig.toml`` to compile every matching REPY source under
the current working directory. Paths and exclusions are relative to that
directory, even when the config file is stored elsewhere.

.. code-block:: toml

    [config]
    compile = "all"
    exclude = ["./tests/*", "./docs/*"]

    [modes.full]
    exclude = []

Use ``--mode full`` (or ``-m full``) to override the base configuration
with a named table. Unknown modes and malformed configurations fail
with a nonzero status. Only ``compile = "all"`` is currently supported.

Use ``--check`` to validate all matching files without writing output.
