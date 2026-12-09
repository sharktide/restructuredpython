decorators.access_control
=========================

A legacy predicate on the wrapper's caller-provided first role argument.

.. code-block:: repy

   include 'decorators.access_control'

   @access_control(allowed_roles=["reader"])
   def sample(value) {
       return value
   }

   assert sample("reader", 42) == 42

The wrapper checks membership and raises PermissionError("Access Denied")
when the role is not allowed. It consumes the role argument and forwards
only the remaining positional and keyword arguments to the wrapped
function. It does not authenticate a caller, verify a token, enforce
tenant isolation or integrate with an identity provider.

Do not use this example as an application authorization boundary.
