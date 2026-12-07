Syntax guide
============

REPY accepts normal Python. All syntax below is optional.

Brace blocks
------------

.. code-block:: repy

   if ready {
       process()
   }
   else {
       wait()
   }

Braces replace the terminal colon and mark the end of an indented suite.
Python indentation remains mandatory. Closing braces occupy their own lines.

Pipelines
---------

.. code-block:: repy

   result = "  hello " |> str.strip |> str.upper

This lowers to str.upper(str.strip("  hello ")). Bare stages are callables;
normal Python call evaluation order applies.

Headers and comments
--------------------

.. code-block:: repy

   include 'shared.cdata'
   /* A standalone multiline comment.
      Its contents are not executable. */
   result = shared_function()

Includes are module-level, deduplicated, root-confined and UTF-8.

Conditional conveniences
------------------------

.. code-block:: repy

   unless ready {
       wait()
   }
   until ready {
       wait()
   }
   timeout = None
   timeout ??= 30

An until loop lowers to ``while not (condition)``. None-only assignment preserves falsey values and evaluates the right side
lazily. Its left side must be an existing simple name.

See the language feature reference and performance guide for details.

Expression conveniences
-----------------------

.. code-block:: repy

   timeout = (configured_timeout ?? 30)
   text |> str.replace(?, "old", "new")

See :doc:`Features/expressions` for evaluation order and supported contexts.

Compile-time declarations
-------------------------

.. code-block:: repy

   constexpr capacity(workers, batch) = workers * batch
   const MAX_ITEMS = capacity(8, 128)

See :doc:`Features/constexpr` for the bounded expression grammar and build-time snapshot semantics.
