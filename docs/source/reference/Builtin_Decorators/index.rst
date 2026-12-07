Bundled decorators
==================

These legacy helpers are explicit runtime opt-ins. They do not provide
native compilation, production authentication or general typing.
Use ordinary Python library alternatives when they better fit the task.

.. code-block:: repy

   include 'decorators.timer'

   @timer
   def task() {
       return 42
   }

A bundled aggregate header is also available:

.. code-block:: repy

   include 'decorators'

   @decorators.timer
   def task() {
       return 42
   }

Includes insert source in the same namespace. These wrappers generally
target synchronous functions; do not assume async-aware behavior.

.. toctree::
   :maxdepth: 1

   access_control
   logging
   memoization
   retry
   strict_types
   timer
