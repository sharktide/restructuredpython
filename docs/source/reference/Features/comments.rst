Multiline comments
==================

A standalone C-style block comment becomes ordinary Python comments.

.. code-block:: repy

    /* This is a multiline
       comment. */
    print("Hello")

The comment must occupy its own lines. Strings containing these characters
are ordinary Python strings and are not rewritten.
