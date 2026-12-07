Header files
============

Includes reuse source text, not independent Python modules.

Save shared.cdata:

.. code-block:: repy

   def decorate(value) {
       return "[" + value + "]"
   }

Save main.repy in the same directory:

.. code-block:: repy

   include 'shared.cdata'
   print(decorate("hello"))

The transpiled header is prepended. Top-level definitions and statements
share the generated module namespace. Runtime execution executes those
statements normally. Use Python imports for independent namespaces.

Resolution and limits
---------------------

* Includes are module-level, UTF-8 and restricted to .cdata, .repy and .py.
* Nested includes resolve relative to the including file.
* The nearest repyconfig.toml or source directory defines the root.
* Escaping paths and symlinks are rejected; resolved paths are
  deduplicated, cycles rejected, and depth bounded to 64.
* Bundled dotted names resolve within the bundled header tree.
* Compile-time declaration contexts are independent per source unit.

Python callers may explicitly pass include_root. Projects use the
config directory. Header caching is optional, build-local and does not
bypass path checks. See :doc:`../../guides/header-cache` and
:doc:`../../guides/security`.
