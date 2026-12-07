decorators.logging
==================

Prints a synchronous function's name, positional/keyword arguments,
and returned value on success.

.. code-block:: repy

   include 'decorators.logging'

   @logging
   def double(value) {
       return value * 2
   }

   double(3)

Use only synthetic or non-sensitive data. The wrapper prints raw values
without redaction, structured log levels or retention controls.
If the function raises, no success-return line is printed. Do not enable
on request bodies, API keys, credentials or personal data.
