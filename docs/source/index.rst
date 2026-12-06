reStructuredPython
==================

A Python-first source compiler with optional syntax extensions and runtime
acceleration. Ordinary Python remains the default: no static typing, native
execution, caching or parallelism is imposed on existing programs.

.. note::

   This is the development documentation. Some features are not yet available
   in the published PyPI package. Check the installed version before deployment.

.. code-block:: shell

   python -m pip install restructuredpython
   repy --version

.. code-block:: repy

   def greet(name) {
       return f"Hello, {name}!"
   }
   name = input("Your name: ")
   name |> str.strip |> greet |> print

Save as hello.repy. Run repy hello.repy to generate Python or repycl hello.repy
to run directly. Syntax-only programs need no REPY runtime dependency;
explicit runtime optimization features may require the package.

.. toctree::
   :maxdepth: 2
   :caption: Learn

   guides/Getting_Started
   guides/Install
   reference/Syntax_Guide
   guides/performance
   guides/production

.. toctree::
   :maxdepth: 2
   :caption: Reference

   reference/index
   error_index/index
   tutorials/Example_Programs

.. toctree::
   :maxdepth: 1
   :caption: Project

   changelog
   roadmap
