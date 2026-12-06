# Copyright 2025 Rihaan Meher

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

#     http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Execute compiled code in a fresh main module."""
import sys
from pathlib import Path
from types import ModuleType


def execute_code_temporarily(code, filename="<repy>", args=()):
    """Execute with script argv and sibling imports; restore interpreter state.

    Like runpy, this changes process-global state and is not thread-safe.
    Runtime exceptions propagate to the caller.
    """
    filename = str(filename)
    compiled = compile(code, filename, "exec")
    module = ModuleType("__main__")
    module.__file__ = filename
    module.__package__ = None
    old_main = sys.modules.get("__main__")
    old_argv = sys.argv
    old_path = sys.path[:]
    sys.modules["__main__"] = module
    sys.argv = [filename, *args]
    sys.path.insert(0, str(Path(filename).resolve().parent))
    try:
        exec(compiled, module.__dict__)
    finally:
        sys.argv = old_argv
        sys.path[:] = old_path
        if old_main is None:
            sys.modules.pop("__main__", None)
        else:
            sys.modules["__main__"] = old_main
