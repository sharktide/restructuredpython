repycl Command
==============

Transpile and run a REPY file directly, without writing a generated Python file.

.. code-block:: shell

    repycl main.repy
    repycl main.repy argument --flag

Arguments after the file are forwarded to the script through
``sys.argv``. The script runs with its own main namespace and can import
modules next to the source file. Unicode source and input are supported;
redirected Windows CLI streams default to UTF-8 unless PYTHONIOENCODING
is explicitly set.

For programmatic use, call ``restructuredpython.run_file(path, args=[])``.
It executes in the current interpreter. REPY runs are serialized, but unrelated
threads share process-global state. Only execute trusted REPY scripts.
