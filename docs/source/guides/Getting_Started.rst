Getting started
===============

Read :doc:`Install` first. REPY retains Python libraries, types and control
flow while adding optional syntax.

Your first program
------------------

Save as hello.repy:

.. code-block:: repy

   def greet(name) {
       return f"Hello, {name}!"
   }

   result = "  Python  " |> str.strip |> greet
   print(result)

Compile and execute:

.. code-block:: shell

   repy hello.repy
   python hello.py

Or run without publishing a generated file:

.. code-block:: shell

   repycl hello.repy

Both print Hello, Python! Generated Python uses normal functions and
nested calls.

Validate without writing
------------------------

.. code-block:: shell

   repy hello.repy --check

This validates the generated Python, not whether a runtime function will
exist or its inputs are correct. It does not run the program.
Use repy hello.repy -o output.py to choose a different output.

Mixed Python and REPY
---------------------

.. code-block:: repy

   def describe(value):
       if value < 0 {
           return "negative"
       }
       elif value == 0:
           return "zero"
       else {
           return "positive"
       }

   assert describe(2) == "positive"

Indentation remains mandatory. Closing braces go on separate lines;
use elif rather than else if.

Explicit defaults and constants
-------------------------------

.. code-block:: repy

   constexpr capacity(workers, batch) = workers * batch
   const LIMIT = capacity(4, 32)
   timeout = None
   timeout ??= 30
   print(LIMIT, timeout)

The constant is calculated at build time. None-only assignment is lazy
and preserves other falsey values.

Next: :doc:`../reference/Syntax_Guide`,
:doc:`../tutorials/Example_Programs`, :doc:`../reference/repyconfig.toml`
and :doc:`performance`.
