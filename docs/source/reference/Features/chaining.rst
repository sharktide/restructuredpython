Pipelines
=========

A pipeline nests normal Python calls.

.. code-block:: repy

   result = "  hello  " |> str.strip |> str.upper

Equivalent Python:

.. code-block:: python

   result = str.upper(str.strip("  hello  "))

A bare stage is a callable expression. One unquoted question mark
may mark a direct positional or named keyword argument:

.. code-block:: repy

   result = "hello old" |> str.replace(?, "old", "new")

This becomes str.replace("hello old", "old", "new"). Normal nested
call evaluation order applies, including callable and other argument
evaluation. The piped expression appears once, but is not guaranteed
to execute before every callable lookup. Quoted operators are data.
Pipelines improve readability, not necessarily runtime performance.
See :doc:`expressions` for placement and coalescing restrictions.
