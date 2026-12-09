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
from bisect import bisect_right
import keyword
import os
import re
import token
import tokenize
from .check_syntax import check_syntax
from .constexpr import CompileTimeContext
from .native_compiler import native_options, native_marker, lower_native
from .unroll import DEFAULT_MAX_UNROLL, validate_max_unroll, directive_unroll, marker_name, expand_unroll

def wrap_loops_for_optimization(code, loop_lines):
    """
    Rewrites for/while loops with <OPTIMIZE ...> annotations into runtime functions
    with decorators. Explicit unrolling is handled separately on the AST.
    """
    lines = code.split("\n")
    modified_lines = []
    i = 0
    loop_counter = 0

    while i < len(lines):
        line = lines[i].strip()
        if i in loop_lines:
            decorator_line = lines[i]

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

                modified_lines.extend(loop_body)

                modified_lines.append(" " * loop_indent + f"{func_name}()")
        else:
            modified_lines.append(lines[i])
            i += 1

    return "\n".join(modified_lines)



# Only a terminal brace on a compound statement opens a REPY block.
_COMPOUND = re.compile(
    r"^\s*(?:async\s+(?:def|for|with)\b|(?:if|unless|until|elif|else|for|while|def|"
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


_BRACKET_TOKEN = re.compile(r"[()\[\]{}]")
_SEPARATOR_TOKEN = re.compile(r"[()\[\]{},;:]")
_COALESCE_TOKEN = re.compile(r"[()\[\]{}?]")


def _depth_after_python(mask, depth=0):
    for match in _BRACKET_TOKEN.finditer(mask):
        char = match.group()
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
    return depth


def _is_block_open(mask, line):
    text = mask.rstrip()
    if not text.endswith("{") or not _COMPOUND.match(text):
        return False
    if re.match(r"^\s*(?:unless|until)\b", text):
        return _lower_negated_header(line, mask, len(mask)) is not None
    header = text[:-1].rstrip()
    if _depth_after(header) != 0:
        return False
    if re.match(r"^\s*(?:match|case)\s*(?:=|:)", header):
        return False
    raw_header = line[:mask.rfind("{")].rstrip()
    # A brace after an operator belongs to a Python set/dict expression.
    if re.search(r"(?:\b(?:in|is|and|or|not)|[=,+*/%&|^~-])$", raw_header):
        return False
    return True


def _is_python(code):
    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return True


_FSTRING_PREFIX = re.compile(r"(?<!\w)(?:[fF][rR]?|[rR][fF])(?=['\"])")
_FSTRING_START = getattr(token, "FSTRING_START", None)
_FSTRING_END = getattr(token, "FSTRING_END", None)
_TSTRING_START = getattr(token, "TSTRING_START", None)
_TSTRING_END = getattr(token, "TSTRING_END", None)
_TSTRING_PREFIX = re.compile(r"(?<!\w)(?:[tT][rR]?|[rR][tT])(?=['\"])")


def _literal_end(lines, row, column):
    """Use CPython's tokenizer for PEP 701/750 replacement-field grammar."""
    def read_lines():
        yield lines[row][column:] + "\n"
        for index in range(row + 1, len(lines)):
            yield lines[index] + "\n"
        yield ""

    tokens = tokenize.generate_tokens(iter(read_lines()).__next__)
    starts = {_FSTRING_START, _TSTRING_START} - {None}
    ends = {_FSTRING_END, _TSTRING_END} - {None}
    depth = 0
    try:
        for item in tokens:
            if item.type in starts:
                depth += 1
            elif item.type in ends:
                depth -= 1
                if depth == 0:
                    end_row, end_col = item.end
                    return row + end_row - 1, end_col + (column if end_row == 1 else 0)
            elif depth == 0:
                break
    except (tokenize.TokenError, SyntaxError) as error:
        raise SyntaxError(f"Invalid formatted string at line {row + 1}") from error
    raise SyntaxError(f"Unterminated formatted string at line {row + 1}")


_FORMATTED_PREFIX = re.compile(r"(?<!\w)(?:[fFtT][rR]?|[rR][fFtT])(?=['\"])")


def _formatted_start_python(segment, mask, allow_template):
    pattern = _FORMATTED_PREFIX if allow_template else _FSTRING_PREFIX
    for match in pattern.finditer(segment):
        if mask[match.start():match.end()] == match.group():
            return match.start()
    return None


def _lex_source_line(lines, row, quote, literal_end):
    """Preserve complete formatted strings in mixed REPY/Python sources.

    Ordinary lines stay on the native fast path. The Python 3.12+ tokenizer
    handles nested replacement fields, same-quote strings and multiline fields.
    """
    line = lines[row]
    if _FSTRING_START is None:
        mask, quote, comment = _lex_line(line, quote)
        return mask, quote, comment, None
    offset = 0
    parts = []
    while True:
        if literal_end is not None:
            end_row, end_col = literal_end
            if row < end_row:
                parts.append(" " * (len(line) - offset))
                return "".join(parts), None, len(line), literal_end
            parts.append(" " * (end_col - offset))
            offset = end_col
            literal_end = None
            quote = None
        segment = line[offset:]
        mask, next_quote, comment = _lex_line(segment, quote)
        candidate = _formatted_start(segment, mask, _TSTRING_START is not None)
        if candidate is None:
            parts.append(mask)
            return "".join(parts), next_quote, offset + comment, None
        start = offset + candidate
        parts.append(mask[:candidate])
        # Mask the entire formatted literal, including its prefix. Continue
        # scanning ordinary code after the matching closing quote.
        fast_end = (_simple_literal_end(line, start, _TSTRING_START is not None)
                    if _simple_literal_end is not None else None)
        literal_end = (row, fast_end) if fast_end is not None else _literal_end(lines, row, start)
        offset = start


def _source_lines(code):
    """Yield lines with lexical context; convert standalone C-style comments."""
    quote = None
    in_comment = False
    literal_end = None
    lines = code.split("\n")
    row = 0
    while row < len(lines):
        if _lex_batch is not None and quote is None and literal_end is None and not in_comment:
            batch = _lex_batch(lines, row, _FSTRING_START is not None, _TSTRING_START is not None)
            if batch:
                yield from batch
                row += len(batch)
                continue
        line = lines[row]
        current = row
        row += 1
        continued = quote is not None or literal_end is not None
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
        if not continued and "'" not in line and '"' not in line and "#" not in line:
            # No lexical state can start on this line; no mask allocation or
            # formatted-prefix scan is necessary.
            yield line, line, len(line), False
        else:
            mask, quote, comment, literal_end = _lex_source_line(lines, current, quote, literal_end)
            yield line, mask, comment, continued
    if in_comment:
        raise SyntaxError("Unterminated multiline comment")


def split_includes(code):
    """Separate real include directives from strings and comments."""
    includes, body, _ = _split_includes_details(code)
    return includes, body


def _split_includes_details(code):
    """Also report whether this exact source was already accepted by ast.parse."""
    if "include" not in code:
        return [], code, False
    if _is_python(code):
        return [], code, True
    includes = []
    remaining = []
    depth = 0
    brace_blocks = 0
    for line, mask, comment, continued in _source_lines(code):
        match = _INCLUDE.fullmatch(line[:comment]) if not continued else None
        if depth == 0 and match:
            if brace_blocks or line[:len(line) - len(line.lstrip())]:
                raise SyntaxError("include directives must be at module level")
            includes.append(match.group(2))
            remaining.append("")
            continue
        remaining.append(line)
        stripped = mask.rstrip()
        if not continued:
            if depth == 0 and _is_block_open(mask, line):
                brace_blocks += 1
                continue
            if depth == 0 and stripped.strip() == "}":
                brace_blocks = max(0, brace_blocks - 1)
                continue
        depth = _depth_after(mask, depth)
    return includes, "\n".join(remaining), False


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
_lex_batch = _native.lex_batch if NATIVE_AVAILABLE else None
_simple_literal_end = _native.simple_literal_end if NATIVE_AVAILABLE else None
_lex_line = _native.lex_line if NATIVE_AVAILABLE else _lex_line_python
_formatted_start = _native.formatted_start if NATIVE_AVAILABLE else _formatted_start_python
_depth_after = _native.depth_after if NATIVE_AVAILABLE else _depth_after_python
_pipeline_positions = (
    _native.pipeline_positions if NATIVE_AVAILABLE else _pipeline_positions_python
)


_PAIRS = {"(": ")", "[": "]", "{": "}"}
_STATEMENT_PREFIX = re.compile(r"\s*(?:return|yield(?:\s+from)?|assert|raise|if|elif|while|match|case|(?:async\s+)?with)\s+")
_FOR_PREFIX = re.compile(r"\s*(?:async\s+)?for\b")


def _group_bounds_python(mask):
    stack = []
    groups = []
    for match in _BRACKET_TOKEN.finditer(mask):
        index, char = match.start(), match.group()
        if char in _PAIRS:
            stack.append((index, _PAIRS[char]))
        elif stack and char == stack[-1][1]:
            opening, _ = stack.pop()
            if not stack:
                groups.append((opening, index))
    return groups


def _expression_separators_python(mask):
    depth = 0
    separators = []
    for match in _SEPARATOR_TOKEN.finditer(mask):
        index, char = match.start(), match.group()
        if char in _PAIRS:
            depth += 1
        elif char in _PAIRS.values():
            depth = max(0, depth - 1)
        elif depth == 0 and char in ",;:":
            if char == ":" and mask[index + 1:index + 2] == "=":
                continue
            separators.append(index)
    return separators


def _coalesce_positions_python(mask):
    depth = 0
    positions = []
    for match in _COALESCE_TOKEN.finditer(mask):
        i, char = match.start(), match.group()
        if char in _PAIRS:
            depth += 1
        elif char in _PAIRS.values():
            depth -= 1
        elif depth == 0 and mask[i:i + 2] == "??" and mask[i + 2:i + 3] != "=":
            positions.append(i)
    return positions


_group_bounds = _native.group_bounds if NATIVE_AVAILABLE else _group_bounds_python
_expression_separators = _native.expression_separators if NATIVE_AVAILABLE else _expression_separators_python
_coalesce_positions = _native.coalesce_positions if NATIVE_AVAILABLE else _coalesce_positions_python


def _pipeline_parts(callable_expr):
    """Return prefix/suffix around a single pipeline input, validating placeholders."""
    if "?" not in callable_expr and "'" not in callable_expr and '"' not in callable_expr:
        return callable_expr + "(", ")"
    # Use the source lexer, not raw replacement: ? in strings is data.
    mask, _, _, _ = _lex_source_line([callable_expr], 0, None, None)
    position = mask.find("?")
    if position < 0:
        return callable_expr + "(", ")"
    if mask.find("?", position + 1) >= 0:
        raise SyntaxError("A pipeline call requires exactly one ? placeholder")
    marker = marker_name(callable_expr)
    marked = callable_expr[:position] + marker + callable_expr[position + 1:]
    try:
        call = ast.parse(marked, mode="eval").body
    except SyntaxError as error:
        raise SyntaxError("Invalid pipeline placeholder call") from error
    if isinstance(call, ast.Await):
        call = call.value
    if not isinstance(call, ast.Call):
        raise SyntaxError("Pipeline placeholder must be a direct call argument")
    candidates = [*call.args, *(kw.value for kw in call.keywords if kw.arg is not None)]
    if not any(isinstance(arg, ast.Name) and arg.id == marker for arg in candidates):
        raise SyntaxError("Pipeline placeholder must be a direct positional or keyword argument")
    return callable_expr[:position] + "(", ")" + callable_expr[position + 1:]


def _apply_pipeline(value, callable_expr):
    prefix, suffix = _pipeline_parts(callable_expr)
    return prefix + value + suffix


def _new_pipeline_cache(code):
    # Build-local only. No source, AST or generated text survives the call.
    return {} if "|>" in code and any(ch in code for ch in ("?", "'", '"')) else None


def _cached_pipeline_parts(stage, cache):
    if cache is None or len(stage) > 1024 or not any(ch in stage for ch in ("?", "'", '"')):
        return _pipeline_parts(stage)
    result = cache.get(stage)
    if result is None:
        result = _pipeline_parts(stage)
        if len(cache) < 256:
            cache[stage] = result
    return result


def _render_pipeline(parts, *, pipeline_cache=None):
    prefixes, suffixes = [], []
    for stage in parts[1:]:
        prefix, suffix = (_pipeline_parts(stage) if pipeline_cache is None
                          else _cached_pipeline_parts(stage, pipeline_cache))
        prefixes.append(prefix)
        suffixes.append(suffix)
    # Every stage wraps the preceding value exactly once. Assemble once,
    # rather than copying the growing nested expression at every stage.
    return "".join([*reversed(prefixes), parts[0], *suffixes])


def _coalesce_segment(text, mask):
    """Lower a None-only expression with a simple-name left operand."""
    positions = _coalesce_positions(mask)
    if not positions:
        return text
    if len(positions) > 1:
        raise SyntaxError("Chain ?? expressions using parentheses")
    p = positions[0]
    left = text[:p].strip()
    right = text[p + 2:].strip()
    # A deliberately narrow grammar avoids generated temporary bindings and
    # lambda scope changes (notably in classes, comprehensions and async code).
    if not left.isidentifier() or keyword.iskeyword(left) or not right:
        raise SyntaxError("?? requires a simple name on the left and an expression on the right")
    ast.parse(right, mode="eval")
    lead = text[:len(text) - len(text.lstrip())]
    tail = text[len(text.rstrip()):]
    return f"{lead}({left} if {left} is not None else ({right})){tail}"


def _lower_segment(text, mask, *, statement=False, pipeline_cache=None):
    """Lower a pipeline in one expression or statement segment."""
    if "|>" not in mask:
        return text
    pipes, assignment = _pipeline_positions(mask)
    if not pipes:
        return text
    start = len(text) - len(text.lstrip())
    end = len(text.rstrip())
    if assignment is not None:
        start = assignment + 1
    elif statement:
        prefix = _STATEMENT_PREFIX.match(text)
        if prefix:
            start = prefix.end()
        elif _FOR_PREFIX.match(text):
            # The target may be tuple-unpacked; only the iterable is piped.
            target = re.search(r"\bin\b", mask[:pipes[0]])
            if target:
                start = target.end()
                while start < len(text) and text[start].isspace():
                    start += 1
        if re.match(r"\s*(?:async\s+)?with\b", text):
            alias = re.search(r"\s+as\s+", mask[pipes[-1] + 2:])
            if alias:
                end = pipes[-1] + 2 + alias.start()
    positions = [start] + [p + 2 for p in pipes]
    ends = pipes + [end]
    parts = [text[a:b].strip() for a, b in zip(positions, ends)]
    if any(not part for part in parts):
        raise SyntaxError("A pipeline requires a value and a callable on each side of |>.")
    value = _render_pipeline(parts, pipeline_cache=pipeline_cache)
    prefix = text[:start]
    if assignment is not None:
        prefix = prefix.rstrip() + " "
    return prefix + value + text[end:]


def _filter_for_separators(mask, separators):
    """Keep tuple target commas out of the expression separator list."""
    # Every candidate separator is punctuation. A word-boundary match in
    # mask[:index] therefore exists exactly when the first full match ends
    # at or before index. Scan once rather than rescan growing prefixes.
    target = re.search(r"\bin\b", mask)
    end = target.end() if target is not None else len(mask) + 1
    return [index for index in separators if mask[index] != "," or index >= end]


_EXPRESSION_OPERATOR = re.compile(r"\|>|\?\?")


def _affected_segments(mask, separators):
    """Find disjoint segments containing at least one REPY expression token."""
    if len(separators) < 16:
        # On short lines, avoid an extra regex scan and binary searches.
        start = 0
        for stop in [*separators, len(mask)]:
            if "|>" in mask[start:stop] or "??" in mask[start:stop]:
                yield start, stop
            start = stop + 1
        return

    # Separators are punctuation, never part of either operator. Discover
    # operators in source order, visit each affected segment once, and
    # skip unrelated collection elements, call arguments and statements.
    last_stop = -1
    for match in _EXPRESSION_OPERATOR.finditer(mask):
        position = match.start()
        if position < last_stop:
            continue
        index = bisect_right(separators, position)
        start = separators[index-1] + 1 if index else 0
        stop = separators[index] if index < len(separators) else len(mask)
        yield start, stop
        last_stop = stop


def _lower_group(text, mask, *, statement=False, nesting=0, coalesce=False,
                 pipeline_cache=None):
    """Lower pipelines inside balanced bracket groups before their parent.

    Separators outside bracket groups delimit independent expressions:
    call arguments, collection elements, dict values, slices and statements.
    Strings and comments are already masked by the lexical scanner.
    """
    if "|>" not in mask and "??" not in mask:
        return text
    if nesting >= 200:
        raise SyntaxError("Pipeline nesting exceeds maximum depth (200)")
    # All positions refer to original code points.
    groups = _group_bounds(mask)
    # Rewrite child groups and hide their interiors in the parent mask.
    # Preserve their opening/closing delimiters and the outer source text.
    edits = []
    for opening, closing in reversed(groups):
        inner_mask = mask[opening + 1:closing]
        if "|>" not in inner_mask and "??" not in inner_mask:
            continue
        inner = _lower_group(text[opening + 1:closing], inner_mask, nesting=nesting + 1,
                             coalesce=mask[opening] == "(", pipeline_cache=pipeline_cache)
        edits.append((opening + 1, closing, inner))
    if edits:
        # Preserve the previous right-to-left validation order, but assemble
        # disjoint group replacements in one pass over the original strings.
        text_parts, mask_parts = [], []
        start = 0
        for opening, closing, inner in reversed(edits):
            text_parts.extend((text[start:opening], inner))
            mask_parts.extend((mask[start:opening], " " * len(inner)))
            start = closing
        text_parts.append(text[start:])
        mask_parts.append(mask[start:])
        text = "".join(text_parts)
        mask = "".join(mask_parts)
        if "|>" not in mask and "??" not in mask:
            return text

    # Separate expressions only at depth zero. Do not split a walrus operator.
    separators = _expression_separators(mask)
    if statement and _FOR_PREFIX.match(mask):
        separators = _filter_for_separators(mask, separators)
    result = []
    previous = 0
    for start, stop in _affected_segments(mask, separators):
        result.append(text[previous:start])
        segment, segment_mask = text[start:stop], mask[start:stop]
        if "??" in segment_mask and "??=" not in segment_mask:
            if not coalesce or "|>" in segment_mask:
                raise SyntaxError("?? requires a single-line parenthesized expression; parenthesize pipelines separately")
            result.append(_coalesce_segment(segment, segment_mask))
        else:
            result.append(_lower_segment(segment, segment_mask, statement=statement,
                                         pipeline_cache=pipeline_cache))
        previous = stop
    result.append(text[previous:])
    return "".join(result)


def _chain_pipeline(line, mask, comment, *, pipeline_cache=None):
    """Lower pipelines in headers, expressions and nested bracket groups."""
    if "|>" not in mask and "??" not in mask:
        return line
    result = _lower_group(line[:comment], mask[:comment], statement=True,
                          pipeline_cache=pipeline_cache)
    return result + line[comment:]



_NEGATED_HEADER = re.compile(r"^(\s*)(unless|until)[ \t]+")
_NULL_ASSIGN = re.compile(r"^(\s*)([^\s]+?)[ \t]*\?\?=")


def _lower_negated_header(line, mask, comment, *, pipeline_cache=None):
    """Lower explicit negated if/while headers without introducing bindings."""
    match = _NEGATED_HEADER.match(line)
    if not match or mask[match.start(2):match.end(2)] != match.group(2):
        return None
    header = mask[:comment].rstrip()
    if not header.endswith(("{", ":")) or not header[match.end():-1].strip():
        # A literal-only condition may be masked entirely; inspect raw source.
        if not header.endswith(("{", ":")) or not line[match.end():len(header)-1].strip():
            return None
    stop = len(header) - 1
    # Do not reinterpret valid Python subscript annotations/assignments
    # in mixed source. The explicit header must contain an expression.
    condition_mask = mask[match.end():stop]
    raw_condition = line[match.end():stop]
    if _depth_after(condition_mask) != 0:
        return None
    condition = _lower_group(raw_condition, condition_mask, pipeline_cache=pipeline_cache).strip()
    try:
        ast.parse(condition, mode="eval")
    except SyntaxError:
        return None
    suffix = line[stop + 1:]
    keyword_text = "if" if match.group(2) == "unless" else "while"
    return match.group(1) + keyword_text + " not (" + condition + ")" + line[stop] + suffix


def _lower_null_assignment(line, mask, comment, *, pipeline_cache=None):
    """Lower a simple-name None-only assignment with a lazy RHS."""
    if "??=" not in mask:
        return None
    match = _NULL_ASSIGN.match(mask)
    if not match or not match.group(2).isidentifier() or keyword.iskeyword(match.group(2)):
        raise SyntaxError("??= requires a simple variable name on its left")
    target = match.group(2)
    # Reject multiple statements and continuations rather than accidentally
    # making a following statement conditional.
    stack = []
    for char in mask[match.end():comment]:
        if char in _PAIRS:
            stack.append(_PAIRS[char])
        elif char in _PAIRS.values():
            if not stack or stack.pop() != char:
                raise SyntaxError("??= requires a balanced single-line expression")
        elif char == ";" and not stack:
            raise SyntaxError("??= must be the only statement on its line")
    if stack or line[:comment].rstrip().endswith("\\"):
        raise SyntaxError("??= requires a balanced single-line expression")
    rhs = _lower_group(line[match.end():comment], mask[match.end():comment],
                       pipeline_cache=pipeline_cache).strip()
    if not rhs:
        raise SyntaxError("??= requires a right-hand expression")
    # Parse the assignment, rather than eval mode, to allow tuple RHSs.
    ast.parse(f"{target} = {rhs}")
    suffix = " " + line[comment:] if comment < len(line) else ""
    return f"{match.group(1)}if {target} is None: {target} = {rhs}{suffix}"


def parse_repython(code, mode="classic", *, max_unroll=DEFAULT_MAX_UNROLL, _line_origins=None):
    """Convert REPY source to Python, preserving UTF-8 text and normal Python."""
    return _parse_repython(code, mode, max_unroll=max_unroll, _line_origins=_line_origins)


def _parse_repython(code, mode="classic", *, max_unroll=DEFAULT_MAX_UNROLL,
                    _line_origins=None, known_python=False, restricted=False):
    """Convert REPY source to Python, preserving UTF-8 text and normal Python."""
    if not isinstance(code, str):
        raise TypeError("source code must be a string")
    if mode not in {"classic", "launch"}:
        raise ValueError(f"Unknown compiler mode: {mode}")
    validate_max_unroll(max_unroll)
    code = code.replace("\r\n", "\n").replace("\r", "\n")
    if known_python or _is_python(code):
        if _line_origins is not None:
            _line_origins.extend(range(1, (code.count("\n") + 1) + 1))
        return code
    pipeline_cache = _new_pipeline_cache(code)
    modified = []
    blocks = []
    depth = 0
    pending = None
    imports = set()
    loop_lines = set()
    unroll_marker = None
    has_unroll = False
    native_tag = None
    has_native = False
    compile_time = CompileTimeContext() if not restricted and ('const ' in code or 'constexpr ' in code or 'const\t' in code or 'constexpr\t' in code) else None
    for number, (line, mask, comment, continued) in enumerate(_source_lines(code), 1):
        stripped = mask.strip()
        if not continued and depth == 0:
            if restricted and (stripped.startswith("<OPTIMIZE") or
                               re.match(r"^(const|constexpr|include)\s+", stripped)):
                raise SyntaxError(f"Directive is not supported in restricted frontend at line {number}")
            # The diagnostic checker only recognizes these two prefixes.
            if stripped.startswith(("}", "<OPTIMIZE")):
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
                if native_options(pending):
                    if decorator != "optimize_function":
                        raise SyntaxError("native=True applies only to functions")
                    if native_tag is None:
                        native_tag = native_marker(code)
                    modified.append(f"{indent}@{native_tag}")
                    has_native = True
                    pending = None
                else:
                    factor, profile, gct = directive_unroll(pending, max_unroll)
                    if factor > 1:
                        if decorator != "optimize_loop":
                            raise SyntaxError("unroll applies only to loops")
                        if unroll_marker is None:
                            unroll_marker = marker_name(code)
                        modified.append(f"{indent}{unroll_marker}({factor}, {profile}, {gct})")
                        has_unroll = True
                    else:
                        imports.add(decorator)
                        if decorator == "optimize_loop":
                            loop_lines.add(len(modified))
                        modified.append(f"{indent}@{decorator}({pending})")
                    pending = None
            if compile_time is not None:
                declaration = compile_time.lower(line, mask, comment, bool(blocks))
                if declaration is not None:
                    modified.append(declaration)
                    continue
            negated = (_lower_negated_header(line, mask, comment, pipeline_cache=pipeline_cache)
                       if stripped.startswith(("unless", "until")) else None)
            if negated is not None:
                if mask[:comment].rstrip().endswith("{"):
                    # Only the last unmasked character is the block delimiter.
                    delimiter = len(negated) - len(line[len(mask[:comment].rstrip()):]) - 1
                    negated = negated[:delimiter] + ":" + negated[delimiter + 1:]
                    blocks.append(number)
                modified.append(negated)
                continue
            nullable = (_lower_null_assignment(line, mask, comment, pipeline_cache=pipeline_cache)
                        if "??=" in mask else None)
            if nullable is not None:
                modified.append(nullable)
                continue
            if stripped.endswith("{") and _is_block_open(mask, line):
                brace = mask.rfind("{")
                header = line[:brace] + ":" + line[brace + 1:]
                header_mask = mask[:brace] + ":" + mask[brace + 1:]
                modified.append(_chain_pipeline(header, header_mask, comment,
                                                pipeline_cache=pipeline_cache).rstrip())
                blocks.append(number)
                continue
            if stripped == "}":
                if not blocks:
                    raise SyntaxError(f"Unexpected closing brace at line {number}")
                blocks.pop()
                modified.append(line[comment:] if comment < len(line) else "")
                continue
        if not continued and ("|>" in mask or "??" in mask):
            line = _chain_pipeline(line, mask, comment, pipeline_cache=pipeline_cache)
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
        raw = wrap_loops_for_optimization(raw, loop_lines)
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
        result = "\n".join(lines)
    else:
        result = "\n".join(modified)
    if has_unroll:
        result = expand_unroll(result, unroll_marker)
    result = lower_native(result, native_tag) if has_native else result
    if _line_origins is not None:
        line_count = (result.count("\n") + 1)
        # Every syntax-only emission occupies exactly one original line.
        # Runtime directives can restructure an entire module; mark such
        # positions unknown until a transformation-aware map exists.
        if not (imports or has_unroll or has_native) and line_count == (code.count("\n") + 1):
            _line_origins.extend(range(1, line_count + 1))
        else:
            _line_origins.extend([None] * line_count)
    return result
