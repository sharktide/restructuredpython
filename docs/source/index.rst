reStructuredPython
==================

reStructuredPython (REPY) is a source-to-source compiler for Python 3.11
and later. It supports ordinary Python, optional language extensions,
and explicitly enabled compiler and runtime optimizations.

Installation
------------

.. code-block:: shell

   python -m pip install restructuredpython

See :doc:`guides/Install` for development builds and optional native
dependencies.

Example
-------

Save the following as hello.repy:

.. code-block:: repy

   def greet(name) {
       return f"Hello, {name}!"
   }

   "  Python  " |> str.strip |> greet |> print

.. code-block:: shell

   repy hello.repy
   python hello.py

Alternatively, run the source directly with repycl hello.repy.
Use repy hello.repy --check to validate without generating a file.

About this reference
--------------------

Existing valid Python is preserved by default. Language extensions and
runtime optimizations are opt-in. See :doc:`reference/compatibility`
for the exact contract and :doc:`guides/performance` for optimization
options and limitations.

This documentation tracks the development branch. Some features may not
yet be available in the published package.

.. toctree::
   :maxdepth: 1
   :caption: Getting started

   guides/Install
   guides/Getting_Started
   guides/editor
   tutorials/Example_Programs

.. toctree::
   :maxdepth: 2
   :caption: Reference

   reference/index
   error_index/index
   guides/troubleshooting

.. toctree::
   :maxdepth: 1
   :caption: Performance and deployment

   guides/performance
   guides/production
   guides/security

.. toctree::
   :maxdepth: 1
   :caption: Project

   changelog
   roadmap
