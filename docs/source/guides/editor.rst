Editor support
==============

VS Code
-------

The extension lives in the
`repython-vs repository <https://github.com/sharktide/repython-vs>`_.
The published version is available from the
`Visual Studio Marketplace <https://marketplace.visualstudio.com/items?itemName=RihaanMeher.restructuredpython>`_.

The extension is optional and independently versioned. Development
branches may support newer syntax, snippets and compiler tasks than
the published extension. Consult its README and changelog.

Workflow
--------

1. Edit and save a .repy file.
2. Run repy FILE --check for syntax and Python compilation validation.
3. Run repy FILE to inspect the generated Python.
4. Debug the generated Python with your usual tooling.
5. Use repycl FILE only for trusted scripts.

Highlighting is not a complete parser or type checker. Ordinary Python
language servers may not understand REPY-specific syntax. Source maps
are available through the compiler API, not a built-in debugger.

Only compile or execute trusted projects. Avoid automatic execution
on open or save in unknown workspaces. See :doc:`security`.
