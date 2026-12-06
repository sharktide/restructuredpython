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

"""Transpile REPY syntax without changing ordinary Python literals."""
import ast
import os
import re
from .check_syntax import check_syntax

def wrap_loops_for_optimization(code):
    """
    Rewrites for/while loops with <OPTIMIZE ...> annotations into runtime functions
    with decorators. Supports loop unrolling via `unroll=N` and parallel execution.
    """
    lines = code.split("\n")
    modified_lines = []
    i = 0
    loop_counter = 0

    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("@optimize_loop("):
            decorator_line = lines[i]

            unroll_match = re.search(r'unroll\s*=\s*(\d+)', decorator_line)
            unroll_factor = int(unroll_match.group(1)) if unroll_match else 1
            parallel = "parallel=True" in decorator_line.replace(" ", "")

            loop_line = lines[i + 1].strip()
            loop_indent = len(lines[i + 1]) - len(loop_line)
            func_name = f"_repy_optimized_loop_{loop_counter}"
            loop_counter += 1

            if parallel and loop_line.startswith("for "):
                loop_match = re.match(r'for\s+(.*?)\s+in\s+(.*):?', loop_line)
                loop_vars = loop_match.group(1).strip()  # type: ignore
                iter_expr = loop_match.group(
                    2).strip().rstrip(':')  # type: ignore
                is_tuple_unpack = ',' in loop_vars

                body_func_name = f"_repy_loop_body_{loop_counter}"
                i += 2
                loop_body = []
                while i < len(lines):
                    body_line = lines[i]
                    if body_line.strip() == "":
                        loop_body.append(body_line)
                        i += 1
                        continue
                    body_indent = len(body_line) - len(body_line.lstrip())
                    if body_indent <= loop_indent:
                        break
                    relative_indent = body_indent - loop_indent
                    new_indent = loop_indent + 4 + relative_indent
                    loop_body.append(" " * new_indent + body_line.lstrip())
                    i += 1

                body_func_lines = [f"def {body_func_name}({loop_vars}):"]
                body_func_lines.extend(loop_body)

                func_name = f"_repy_optimized_loop_{loop_counter}"
                loop_counter += 1

                modified_lines.append(" " * loop_indent + decorator_line.lstrip())
                modified_lines.append(
                    " " * loop_indent + f"def {body_func_name}({loop_vars}):")
                modified_lines.extend(loop_body)

                # Emit executor function
                modified_lines.append(
                    " " * loop_indent + f"def {func_name}():")
                executor_type = "ThreadPoolExecutor"
                modified_lines.append(
                    " " * (loop_indent + 4) + f"from concurrent.futures import {executor_type}")

                if is_tuple_unpack:
                    modified_lines.append(
                        " " * (loop_indent + 4) + "def starmap_pool(fn, iterable):")
                    modified_lines.append(
                        " " * (loop_indent + 8) + f"with {executor_type}() as pool:")
                    modified_lines.append(
                        " " * (loop_indent + 12) + "futures = [pool.submit(fn, *args) for args in iterable]")
                    modified_lines.append(
                        " " * (loop_indent + 12) + "return [f.result() for f in futures]")
                    modified_lines.append(
                        " " * (loop_indent + 4) + f"starmap_pool({body_func_name}, {iter_expr})")
                else:
                    modified_lines.append(
                        " " * (loop_indent + 4) + f"with {executor_type}() as pool:")
                    modified_lines.append(
                        " " * (loop_indent + 8) + f"list(pool.map({body_func_name}, {iter_expr}))")

                # Call the executor function
                modified_lines.append(" " * loop_indent + f"{func_name}()")

            else:
                # Non-parallel loop: wrap as usual
                modified_lines.append(" " * loop_indent + decorator_line.lstrip())
                modified_lines.append(
                    " " * loop_indent + f"def {func_name}():")
                modified_lines.append(" " * (loop_indent + 4) + loop_line)
                i += 2
                loop_body = []
                while i < len(lines):
                    body_line = lines[i]
                    if body_line.strip() == "":
                        loop_body.append(body_line)
                        i += 1
                        continue
                    body_indent = len(body_line) - len(body_line.lstrip())
                    if body_indent <= loop_indent:
                        break
                    relative_indent = body_indent - loop_indent
                    new_indent = loop_indent + 4 + relative_indent
                    loop_body.append(" " * new_indent + body_line.lstrip())
                    i += 1

                if unroll_factor > 1 and loop_line.startswith(
                        "for ") and "range(" in loop_line:
                    range_match = re.search(r'range\(([^)]+)\)', loop_line)
                    if range_match:
                        range_args = range_match.group(1).split(',')
                        if len(range_args) == 1:
                            start, end, step = "0", range_args[0].strip(), str(
                                unroll_factor)
                        elif len(range_args) == 2:
                            start, end = range_args[0].strip(
                            ), range_args[1].strip()
                            step = str(unroll_factor)
                        elif len(range_args) == 3:
                            start, end, step = [arg.strip()
                                                for arg in range_args]
                            step = f"({step}) * {unroll_factor}"

                        var_match = re.match(
                            r'for\s+(\w+)\s+in\s+range', loop_line)
                        loop_var = var_match.group(1) if var_match else "i"

                        new_loop_line = f"for {loop_var} in range({start}, {end}, {step}):"
                        modified_lines[-1] = " " * \
                            (loop_indent + 4) + new_loop_line

                        for offset in range(unroll_factor):
                            for body in loop_body:
                                if offset == 0:
                                    unrolled_line = body
                                else:
                                    unrolled_line = re.sub(
                                        rf'\b{loop_var}\b', f"{loop_var}+{offset}", body)
                                modified_lines.append(unrolled_line)
                    else:
                        modified_lines.extend(loop_body)
                else:
                    modified_lines.extend(loop_body)

                modified_lines.append(" " * loop_indent + f"{func_name}()")
        else:
            modified_lines.append(lines[i])
            i += 1

    return "\n".join(modified_lines)



# Only a terminal brace on a compound statement opens a REPY block.
_COMPOUND = re.compile(
    r"^\s*(?:async\s+(?:def|for|with)\b|(?:if|elif|else|for|while|def|"
    r"class|try|except|finally|with|match|case)\b)"
)
_INCLUDE = re.compile(r"""^\s*include\s+(['"])(.*?)\1\s*$""")


def _lex_line_python(line, quote=None):
    """Mask strings and Python comments, keeping character offsets unchanged."""
    mask = list(line)
    i = 0
    comment = len(line)
    while i < len(line):
        if quote:
            if line[i] == "\\":
                mask[i] = " "
                if i + 1 < len(line):
                    mask[i + 1] = " "
                i += 2
            elif line.startswith(quote, i):
                mask[i:i + len(quote)] = " " * len(quote)
                i += len(quote)
                quote = None
            else:
                mask[i] = " "
                i += 1
        elif line[i] == "#":
            comment = i
            mask[i:] = " " * (len(line) - i)
            break
        elif line[i] in "'\"":
            quote = line[i] * 3 if line.startswith(line[i] * 3, i) else line[i]
            mask[i:i + len(quote)] = " " * len(quote)
            i += len(quote)
        else:
            i += 1
    if quote and len(quote) == 1 and not line.endswith("\\"):
        # Invalid single-line Python strings are diagnosed by compile().
        quote = None
    return "".join(mask), quote, comment


def _depth_after_python(mask, depth=0):
    for char in mask:
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
    return depth


def _is_block_open(mask):
    text = mask.rstrip()
    if not _COMPOUND.match(text) or not text.endswith("{"):
        return False
    header = text[:-1].rstrip()
    if _depth_after(header) != 0:
        return False
    if re.match(r"^\s*(?:match|case)\s*(?:=|:)", header):
        return False
    return True


def _is_python(code):
    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return True


def _source_lines(code):
    """Yield lines with lexical context; convert standalone C-style comments."""
    quote = None
    in_comment = False
    for line in code.split("\n"):
        continued = quote is not None
        stripped = line.lstrip()
        if in_comment or (not continued and stripped.startswith("/*")):
            indent = line[:len(line) - len(stripped)]
            content = stripped if in_comment else stripped[2:]
            end = content.find("*/")
            if end >= 0:
                if content[end + 2:].strip():
                    raise SyntaxError("Code after a multiline comment is not supported")
                content = content[:end]
                in_comment = False
            else:
                in_comment = True
            line = indent + "# " + content.strip()
            yield line, " " * len(line), len(indent), True
            continue
        mask, quote, comment = _lex_line(line, quote)
        yield line, mask, comment, continued
    if in_comment:
        raise SyntaxError("Unterminated multiline comment")


def split_includes(code):
    """Separate real include directives from strings and comments."""
    if "include" not in code or _is_python(code):
        return [], code
    includes = []
    remaining = []
    depth = 0
    for line, mask, comment, continued in _source_lines(code):
        match = _INCLUDE.fullmatch(line[:comment]) if not continued else None
        if depth == 0 and match:
            if line[:len(line) - len(line.lstrip())]:
                raise SyntaxError("include directives must be at module level")
            includes.append(match.group(2))
            remaining.append("")
            continue
        remaining.append(line)
        stripped = mask.rstrip()
        if not continued:
            if depth == 0 and _is_block_open(stripped):
                continue
            if depth == 0 and stripped.strip() == "}":
                continue
        depth = _depth_after(mask, depth)
    return includes, "\n".join(remaining)


def _pipeline_positions_python(mask):
    """Return top-level pipeline and assignment character offsets."""
    depth = 0
    pipes = []
    assignment = None
    for i, char in enumerate(mask):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif depth == 0 and mask[i:i + 2] == "|>":
            pipes.append(i)
        elif depth == 0 and char == "=" and not pipes:
            before = mask[i - 1] if i else ""
            after = mask[i + 1:i + 2]
            if before not in "=!<>:+-*/%@&|^" and after != "=":
                assignment = i
    return pipes, assignment


# Native wheels accelerate the character-by-character compiler hot paths.
# The reference implementation remains available for source-only installs,
# differential testing and benchmarking.

if os.environ.get("REPY_PURE_PYTHON") == "1":
    _native = None
else:
    try:
        from . import _native
    except ImportError:
        _native = None

NATIVE_AVAILABLE = _native is not None
_lex_line = _native.lex_line if NATIVE_AVAILABLE else _lex_line_python
_depth_after = _native.depth_after if NATIVE_AVAILABLE else _depth_after_python
_pipeline_positions = (
    _native.pipeline_positions if NATIVE_AVAILABLE else _pipeline_positions_python
)


def _chain_pipeline(line, mask, comment):
    """Lower top-level pipelines, preserving indentation and inline comments."""
    if "|>" not in mask:
        return line
    pipes, assignment = _pipeline_positions(mask)
    if not pipes:
        return line

    indent = line[:len(line) - len(line.lstrip())]
    start = len(indent)
    prefix = indent
    if assignment is not None:
        prefix = line[:assignment + 1].rstrip() + " "
        start = assignment + 1
    elif re.match(r"\s*return\s+", line):
        start = re.match(r"\s*return\s+", line).end()
        prefix += "return "
    positions = [start] + [p + 2 for p in pipes]
    ends = pipes + [comment]
    parts = [line[a:b].strip() for a, b in zip(positions, ends)]
    if any(not part for part in parts):
        raise SyntaxError("A pipeline requires a value and a callable on each side of |>.")
    value = parts[0]
    for callable_expr in parts[1:]:
        value = f"{callable_expr}({value})"
    suffix = ("  " + line[comment:]) if comment < len(line) else ""
    return prefix + value + suffix


def parse_repython(code, mode="classic"):
    """Convert REPY source to Python, preserving UTF-8 text and normal Python."""
    if not isinstance(code, str):
        raise TypeError("source code must be a string")
    if mode not in {"classic", "launch"}:
        raise ValueError(f"Unknown compiler mode: {mode}")
    code = code.replace("\r\n", "\n").replace("\r", "\n")
    if _is_python(code):
        return code
    modified = []
    blocks = []
    depth = 0
    pending = None
    imports = set()
    for number, (line, mask, comment, continued) in enumerate(_source_lines(code), 1):
        stripped = mask.strip()
        if not continued and depth == 0:
            check_syntax([mask], mode=mode, line_offset=number - 1)
            if stripped.startswith("<OPTIMIZE"):
                directive = re.fullmatch(r"<OPTIMIZE\s+(.+)>", line[:comment].strip())
                if not directive or pending is not None:
                    raise SyntaxError(f"Invalid OPTIMIZE directive at line {number}")
                pending = directive.group(1)
                continue
            if pending is not None and stripped:
                indent = line[:len(line) - len(line.lstrip())]
                if re.match(r"^\s*(for|while)\b", mask):
                    decorator = "optimize_loop"
                elif re.match(r"^\s*def\b", mask):
                    decorator = "optimize_function"
                else:
                    raise SyntaxError(f"OPTIMIZE must precede a loop or function at line {number}")
                imports.add(decorator)
                modified.append(f"{indent}@{decorator}({pending})")
                pending = None
            if _is_block_open(mask):
                brace = mask.rfind("{")
                modified.append(line[:brace].rstrip() + ":" + line[brace + 1:])
                blocks.append(number)
                continue
            if stripped == "}":
                if not blocks:
                    raise SyntaxError(f"Unexpected closing brace at line {number}")
                blocks.pop()
                modified.append(line[comment:] if comment < len(line) else "")
                continue
            line = _chain_pipeline(line, mask, comment)
        depth = _depth_after(mask, depth)
        modified.append(line)
    if blocks:
        raise SyntaxError(f"Unclosed REPY block opened at line {blocks[-1]}")
    if pending is not None:
        raise SyntaxError("OPTIMIZE directive has no following loop or function")
    if imports:
        # Keep the import after a module docstring and any future imports.
        raw = "\n".join(modified)
        # Decorated loops are not valid Python until rewritten.
        raw = wrap_loops_for_optimization(raw)
        tree = ast.parse(raw)
        index = 0
        for i, node in enumerate(tree.body):
            if (i == 0 and isinstance(node, ast.Expr)
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)):
                index = node.end_lineno
            elif isinstance(node, ast.ImportFrom) and node.module == "__future__":
                index = node.end_lineno
            else:
                break
        lines = raw.split("\n")
        lines.insert(index, "from restructuredpython.predefined.subinterpreter import "
                     + ", ".join(sorted(imports)))
        return "\n".join(lines)
    return "\n".join(modified)
