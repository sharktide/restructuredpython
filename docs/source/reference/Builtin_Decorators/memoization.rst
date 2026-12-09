decorators.memoization
======================

Caches return values for equal tuples of hashable positional arguments.

.. code-block:: repy

   include 'decorators.memoization'

   @memoization
   def square(value) {
       return value * value
   }

   assert square(4) == 16

The aggregate spelling is decorators.memoization after including
decorators. This legacy cache is per decorated function, unbounded,
supports positional arguments only, retains result objects and
provides no eviction, expiry, tenant partitioning or concurrency
guarantee. Unhashable inputs fail. Do not use with side effects,
mutable results, secrets or authorization decisions. Consider
functools.lru_cache for bounded general Python caching.
