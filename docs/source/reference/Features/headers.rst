Header Files
============

    reStructuredPython offers a new and exciting feature not present in regular python. The addition of header files, written in a ``.cdata`` or ``.repy`` file extension are regular ``.repy`` files written in reStructuredPython that are compiled and automatically prepended in the final compilation of a ``.repy`` file.

    Example usage:

    .. code-block:: repy

        include 'path/to/my/file.repy'

        afunctiondefinedintheheaderfile()

    ``file.cdata``:

    .. code-block:: repy

        def afunctiondefinedintheheaderfile() {
            print('This function was made in a header file')
        }
    
    Result:

    .. code-block:: python

        def afunctiondefinedintheheaderfile() :
            print('This function was made in a header file')

        afunctiondefinedintheheaderfile()

Security and path resolution
----------------------------

Includes are limited to regular source files (``.cdata``, ``.repy`` or
``.py``) inside the nearest configured project root, or the source directory when no config exists. Nested
includes resolve relative to the including file. Project compilation uses
the directory containing repyconfig.toml as the root; Python callers may explicitly pass
``include_root`` to ``parse`` or ``compile_file``. Bundled dotted headers
remain available. Paths and symbolic links outside these roots are rejected.
This is file-path confinement, not a sandbox for executing untrusted code.
