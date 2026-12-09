Compiler plugins (API v1)
=========================

Plugins are explicitly enabled installed Python packages. Ordinary REPY builds
are unchanged; installed entry points are not imported automatically.

A plugin package declares a metadata entry point under
restructuredpython.plugins. The entry point refers to an object with
api_version = 1 and a register(registry) method. Example:

.. code-block:: toml

   [project.entry-points."restructuredpython.plugins"]
   example = "example_plugin:plugin"

.. code-block:: python

   import ast
   from restructuredpython.plugins import API_VERSION, Target

   class Plugin:
       api_version = API_VERSION

       def register(self, registry):
           registry.register_target(Target(
               "example", ".txt",
               lambda unit, context: ast.dump(unit.tree),
           ))

   plugin = Plugin()

Activate explicitly:

.. code-block:: console

   repy model.repy --plugin example --target example --output model.txt
   repy model.repy --plugin example --target example --check

A target has an emitter, optional validators, AST passes and artifact validators.
Validators run before and after passes. A target can register type and intrinsic
descriptors in its own namespace; the target interprets them. Duplicate names
and ambiguous entry points fail. The compilation unit exposes the lowered AST
and line provenance; use unit.error(node, message) for diagnostics.
Passes conservatively invalidate source provenance.

The frontend performs syntax-only lowering, including brace blocks and
pipelines, without reading project config, expanding includes, evaluating
constexpr declarations or lowering native directives. It does not execute
source. A target must still reject unsupported AST forms and never evaluate
untrusted source. Plugins themselves are arbitrary trusted Python code:
pin approved distributions and isolate compiler processes when accepting
untrusted input. The size and AST limits are not an OS sandbox. There is
no arbitrary grammar extension hook, project-level plugin activation or
automatic package installation in API v1. Output files are created exclusively.
