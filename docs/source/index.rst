reStructuredPython
==================

**Python, with optional syntax and explicit native acceleration.**

REPY is a Python-first source compiler. Use ordinary Python, add
readability features where useful, and select optimizations for measured
hotspots. Existing valid Python is the default contract: no automatic
static typing, native execution, caching or parallelism.

.. note::

   These are development docs. Features may not yet be available in
   the published PyPI package or VS Code extension. Verify your installed version.

.. code-block:: shell

   python -m pip install restructuredpython
   repy --version

.. code-block:: repy

   constexpr capacity(workers, batch) = workers * batch
   const MAX_ITEMS = capacity(8, 128)

   def greet(name) {
       return f"Hello, {name}!"
   }

   "  Python  " |> str.strip |> greet |> print

Save as hello.repy and run repy hello.repy to produce Python, or
repycl hello.repy to run directly. Syntax-only generated programs
normally need no REPY runtime dependency.

Choose a path
-------------

* New users: :doc:`guides/Getting_Started` and :doc:`tutorials/Example_Programs`.
* Language users: :doc:`reference/Syntax_Guide`.
* Performance engineers: :doc:`guides/performance` and :doc:`guides/production`.
* Tool integrations: :doc:`reference/cli` and :doc:`reference/Exposed_APIs/index`.
* Compatibility and trust: :doc:`reference/compatibility` and :doc:`guides/security`.

.. toctree::
   :maxdepth: 2
   :caption: Start here

   guides/Install
   guides/Getting_Started
   guides/editor
   tutorials/Example_Programs

.. toctree::
   :maxdepth: 2
   :caption: Language and tools

   reference/index
   error_index/index
   guides/troubleshooting

.. toctree::
   :maxdepth: 2
   :caption: Performance and deployment

   guides/performance
   guides/production
   guides/security

.. toctree::
   :maxdepth: 1
   :caption: Project

   changelog
   roadmap
