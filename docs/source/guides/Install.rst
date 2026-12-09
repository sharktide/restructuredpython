Installation
============

reStructuredPython requires Python 3.11 or later. Native CPython wheels
include the C accelerator where available; the Python implementation
remains available for source installations.

Install or upgrade in your Python environment:

.. code-block:: shell

   python -m pip install --upgrade restructuredpython
   repy --version

Compile a source file:

.. code-block:: shell

   repy example.repy
   python example.py

Alternatively, compile and run without writing a Python file:

.. code-block:: shell

   repycl example.repy

The source language supports ordinary Python and optional extensions.
For example, save the following as ``example.repy``:

.. code-block:: repy

   def greet(name) {
       return f"Hello, {name}"
   }

   "Ada" |> greet |> print

For the editor extension, see the `Visual Studio Marketplace
<https://marketplace.visualstudio.com/items?itemName=RihaanMeher.restructuredpython>`_.

See :doc:`../reference/repy` for the compiler command and
:doc:`../reference/compiler_plugins` for optional compilation targets.
