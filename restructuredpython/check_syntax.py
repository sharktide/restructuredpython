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

"""Diagnostics for reStructuredPython-specific constructs."""
import warnings


def check_syntax(input_lines, mode="classic", *, line_offset=0):
    """Check known invalid REPY constructs without terminal control codes."""
    errors = (
        (("} else", "} elif"), "Misplaced conditional statement", "REPY-0001"),
        (("} except",), "Misplaced except statement", "REPY-0002"),
        (("} def",), "Misplaced def statement", "REPY-0003"),
        (("} class",), "Misplaced class statement", "REPY-0004"),
        (("} case",), "Misplaced case statement", "REPY-0005"),
    )
    for number, line in enumerate(input_lines, line_offset + 1):
        line = line.strip()
        for prefixes, message, code in errors:
            if line.startswith(prefixes):
                raise SyntaxError(f"{message} at line {number}. ({code})")
        if mode == "classic" and line.startswith("<OPTIMIZE"):
            warnings.warn(
                "Optimized programs require restructuredpython at runtime. (REPY-0006)",
                stacklevel=2,
            )
