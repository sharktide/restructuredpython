Brace blocks
============

Optional braces replace the terminal colon on a supported compound
header. Indentation remains mandatory and each closing brace occupies
its own line (trailing comments are permitted).

.. code-block:: repy

   def describe(value) {
       if value < 0 {
           return "negative"
       }
       elif value == 0 {
           return "zero"
       }
       else {
           return "positive"
       }
   }

Ordinary colon suites may be mixed with brace suites. Supported forms
include functions, classes, if/elif/else, for/while, try/except/finally,
with, async def/for/with and match/case. Optional unless/until are
described in :doc:`convenience-syntax`.

Dictionary and set literals retain Python syntax. Do not put a closing
brace and else/elif on the same line. Use elif, not else if.
Use ordinary Python for headers outside the supported brace grammar.
