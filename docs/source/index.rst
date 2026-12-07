reStructuredPython
==================

.. container:: repy-eyebrow

   LANGUAGE / COMPILER / RUNTIME

.. container:: repy-lead

   Python, with room to go further.

REPY is a Python-first compiler with optional modern syntax and explicit
native acceleration. Keep the Python you already know, and choose the
features that work for your code.

.. container:: repy-actions

   .. container:: repy-primary

      :doc:`Get started <guides/Getting_Started>`

   .. container:: repy-secondary

      :doc:`Explore the language <reference/Syntax_Guide>`

.. container:: repy-install

   .. code-block:: shell

      python -m pip install restructuredpython

.. container:: repy-showcase

   .. container:: repy-code-pane

      .. container:: repy-file-label

         hello.repy

      .. code-block:: repy

         def greet(name) {
             return f"Hello, {name}!"
         }

         name = "  Python  " |> str.strip
         name |> greet |> print

   .. container:: repy-code-pane

      .. container:: repy-file-label

         hello.py

      .. code-block:: python

         def greet(name):
             return f"Hello, {name}!"

         name = str.strip("  Python  ")
         print(greet(name))

   .. container:: repy-code-caption

      Run **repy hello.repy** to generate Python, or **repycl hello.repy** to run directly.
      Syntax-only programs normally need no REPY runtime dependency.

Explore the docs
----------------

.. container:: repy-card-grid

   .. container:: repy-card

      .. rubric:: Language

      Optional brace blocks, pipelines, compile-time constants and
      None-only expressions.

      :doc:`Syntax reference <reference/Syntax_Guide>`

   .. container:: repy-card

      .. rubric:: Performance

      Choose AST passes, guarded native kernels or ahead-of-time
      builds for measured hotspots.

      :doc:`Performance guide <guides/performance>`

   .. container:: repy-card

      .. rubric:: Tooling

      Build, check, run and inspect code from your terminal or
      integrate the compiler through Python APIs.

      :doc:`Command reference <reference/cli>`

   .. container:: repy-card

      .. rubric:: Production

      Adopt REPY incrementally, test fallback behavior and deploy
      verified artifacts.

      :doc:`Deployment guide <guides/production>`

   .. container:: repy-card

      .. rubric:: Examples

      Complete runnable programs, from language features to native
      and asynchronous processing.

      :doc:`Example programs <tutorials/Example_Programs>`

   .. container:: repy-card

      .. rubric:: Editor

      Set up the VS Code extension and work with your existing
      Python tooling.

      :doc:`Editor support <guides/editor>`

.. container:: repy-contract

   .. rubric:: Python semantics come first.

   Ordinary Python remains the default. Static typing, native execution,
   caching and concurrency are not enabled implicitly. Read the
   :doc:`compatibility contract <reference/compatibility>` and
   :doc:`security guidance <guides/security>` before deploying.

.. note::

   This is development documentation. Check your installed compiler and
   extension versions; published packages may not include every feature
   described here.

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Start here

   guides/Install
   guides/Getting_Started
   guides/editor
   tutorials/Example_Programs

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Language and tools

   reference/index
   error_index/index
   guides/troubleshooting

.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Performance and deployment

   guides/performance
   guides/production
   guides/security

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Project

   changelog
   roadmap
