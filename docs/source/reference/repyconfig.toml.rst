Project configuration
=====================

Create repyconfig.toml at the root of a source tree. A project build
finds .repy files recursively under that directory, regardless of the
current working directory. Individual files use the nearest ancestor
configuration unless an API caller supplies an explicit include root.

.. code-block:: toml

   [config]
   compile = "all"
   exclude = ["./tests/*", "./docs/*"]
   max_unroll = 128
   optimization = 0
   incremental = false
   workers = 1
   cache_headers = false

   [modes.optimized]
   optimization = 3
   workers = 4
   incremental = true
   cache_headers = true

.. code-block:: shell

   repy repyconfig.toml --check
   repy repyconfig.toml --mode optimized
   repy repyconfig.toml --mode optimized -O0 -j 1

Settings reference
------------------

.. list-table::
   :header-rows: 1
   :widths: 24 21 55

   * - Setting
     - Default
     - Meaning
   * - compile
     - Required: "all"
     - Only supported project compile strategy.
   * - exclude
     - []
     - List of root-relative glob patterns; trailing slash also matches
       directory prefixes.
   * - max_unroll
     - 128
     - Maximum explicit unroll factor, 1 through 4096.
   * - optimization
     - 0
     - AST level 0 through 3.
   * - incremental
     - false
     - Skip publication of identical generated files.
   * - workers
     - 1
     - Project compilation processes, 1 through 16.
   * - cache_headers
     - false
     - Bounded build-local reuse of shared header transpilation.

Named modes
-----------

The selected modes.NAME table overrides the base config table.
Explicit CLI or API overrides then take precedence. Unknown modes
and invalid settings fail. For single-file compilation the project
worker count, named mode and header cache options are not applicable.

For example, selecting optimized with -O0 -j 1 keeps the incremental
and header-cache choices but explicitly disables AST passes and
parallel compilation. O0 does not disable source-authored directives.

Paths and publication
---------------------

Project paths and exclusions are relative to the config directory.
Source symlinks escaping the root, output aliases and case-folded
collisions are rejected. Generated .py files are siblings of their
.repy sources. Exclusions do not provide a sandbox for untrusted
includes. All generated Python is validated before publication;
check mode writes nothing. Keep the tree stable throughout the build.

See :doc:`../guides/parallel-builds`, :doc:`../guides/header-cache`
and :doc:`../guides/incremental-output` for performance and limits.
