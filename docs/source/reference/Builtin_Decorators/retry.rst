decorators.retry
================

Retries a synchronous callable when it raises Exception.

.. code-block:: repy

   include 'decorators.retry'

   @retry(retries=3, delay=0)
   def task() {
       return 42
   }

Defaults are three total attempts and a one-second delay. The legacy
wrapper prints each caught exception, sleeps after each failure
(including the final one), and raises a generic Exception if all
attempts fail. It does not preserve the final exception type.
It does not catch BaseException or implement async scheduling,
backoff, jitter or retry classifications. Never retry non-idempotent
side effects without an explicit idempotency strategy.
