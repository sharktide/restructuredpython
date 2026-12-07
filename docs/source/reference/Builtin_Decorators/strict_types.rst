decorators.strict_types
=======================

An explicit legacy runtime check based on inspect.signature,
typing.get_type_hints and isinstance.

.. code-block:: repy

   include 'decorators.strict_types'

   @strict_types
   def add(a: int, b: int) -> int {
       return a + b
   }

   assert add(2, 3) == 5

Arguments are bound to the signature and defaults applied; annotated
values and the returned value are checked. This is not static typing
or native code generation. Subclasses follow isinstance semantics
(including bool as an int). Parameterized generics and other annotations
not valid for isinstance may raise TypeError. Type hints are resolved
when the function is decorated and can involve application code.
Do not use on untrusted annotations. Use a real type checker for
general typing and ordinary Python validation for application inputs.
