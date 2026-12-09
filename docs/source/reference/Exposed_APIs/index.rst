Python API
==========

Import with import restructuredpython as repy. Compilation APIs do not
execute application source; execution APIs do. Use trusted input.

.. code-block:: python

   import restructuredpython as repy
   generated = repy.parse('result = " hello " |> str.strip')
   compile(generated, "<generated>", "exec")

.. toctree::
   :maxdepth: 1

   .parse()
   .check_syntax()
   compilation
   analysis
   runtime

Internal native entry points and private helpers are not stable
application interfaces.
