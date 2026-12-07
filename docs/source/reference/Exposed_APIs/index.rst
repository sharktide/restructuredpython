Exposed APIs
============

This subsection includes details about exposed APIs of this package.

To start off, use
.. code-block:: python

    import restructuredpython as repy

Public APIs include parse, compile_file, compile_project, run_file, check_syntax, and optimize_python. Compilation does not execute source. run_file executes trusted code in the current interpreter.

.. toctree::
   :maxdepth: 2

   .parse()
   .check_syntax()