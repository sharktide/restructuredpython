Syntax guide
============

All extensions are optional; ordinary Python remains the default.

.. list-table::
   :header-rows: 1
   :widths: 30 38 32

   * - Syntax
     - Equivalent or purpose
     - Reference
   * - ``if ready { ... }``
     - Indented Python compound suite
     - :doc:`Features/control`
   * - ``value |> fn``
     - fn(value)
     - :doc:`Features/chaining`
   * - ``value |> f(?, 2)``
     - f(value, 2)
     - :doc:`Features/expressions`
   * - ``(x ?? 5)``
     - x if x is not None else 5
     - :doc:`Features/expressions`
   * - ``x ??= 5``
     - if x is None: x = 5
     - :doc:`Features/convenience-syntax`
   * - ``unless ready:``
     - if not (ready):
     - :doc:`Features/convenience-syntax`
   * - ``until ready:``
     - while not (ready):
     - :doc:`Features/convenience-syntax`
   * - ``const LIMIT = 2 ** 8``
     - Build-time immutable value, ordinary binding
     - :doc:`Features/constexpr`
   * - ``constexpr f(x) = x * 2``
     - Bounded expression function, also emitted at runtime
     - :doc:`Features/constexpr`
   * - ``include 'shared.cdata'``
     - Root-confined textual header
     - :doc:`Features/headers`
   * - ``/* comment */``
     - Standalone comment
     - :doc:`Features/comments`
   * - ``<OPTIMIZE native=True>``
     - Explicit guarded runtime kernel
     - :doc:`Features/OPTIMIZE`

Example
-------

.. code-block:: repy

   constexpr capacity(workers, batch) = workers * batch
   const LIMIT = capacity(4, 32)
   value = None
   value ??= LIMIT
   until value <= 0 {
       value -= 32
   }
   assert value == 0
   print("  done  " |> str.strip |> str.upper)

Indentation remains mandatory. Closing braces go on separate lines.
None coalescing is single-line, parenthesized and uses a simple name
on the left. Compile-time declarations are single-line and module-level.
Pipelines retain normal nested-call evaluation order. Native
acceleration is not inferred from annotations.

See :doc:`compatibility` and :doc:`../guides/performance`.
