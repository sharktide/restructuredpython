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

"""reStructuredPython compiler and runtime API."""
from .check_syntax import check_syntax
from .parser import parse_repython
from .optimizer import optimize_python
from .restructuredpython import (
    __version__, compile_file, compile_header_file, compile_project,
    launch, main, parse, parse_with_source_map, process_includes, run_file,
)

__all__ = [
    "__version__", "check_syntax", "compile_file", "compile_header_file",
    "compile_project", "launch", "main", "parse", "parse_repython",
    "process_includes", "run_file", "optimize_python", "parse_with_source_map",
]
