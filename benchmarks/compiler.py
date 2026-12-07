"""Compare C and reference scans and full compiler throughput on identical input.

Run after installing a native build:
    python benchmarks/compiler.py --blocks 5000
No absolute performance threshold: machine and Python version affect results.
"""
import argparse
import re
import statistics
import timeit
from unittest.mock import patch

from restructuredpython import parser


def median_seconds(fn, repeat):
    return statistics.median(timeit.repeat(fn, repeat=repeat, number=1))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--blocks", type=int, default=5000)
    cli.add_argument("--repeat", type=int, default=5)
    args = cli.parse_args()
    if args.blocks < 1 or args.repeat < 1:
        cli.error("blocks and repeat must be positive")
    if not parser.NATIVE_AVAILABLE:
        cli.error("native extension unavailable; install a native build first")
    block = '''if True {
    message = "你好 👋" |> str.strip |> str.upper
    data = {"key": message, "numbers": [1, 2, 3]}
    result = f"{data}"  # keep |> unchanged
}
'''
    code = block * args.blocks
    lines = code.split("\n")

    def scan(lex, depth, pipeline):
        for line in lines:
            mask, _, _ = lex(line)
            depth(mask)
            if "|>" in mask:
                pipeline(mask)

    native = parser.parse_repython(code)
    compile(native, "<benchmark>", "exec")
    native_scan = median_seconds(
        lambda: scan(parser._lex_line, parser._depth_after, parser._pipeline_positions),
        args.repeat,
    )
    native_compile = median_seconds(lambda: parser.parse_repython(code), args.repeat)

    with patch.object(parser, "_simple_literal_end", None):
        assert parser.parse_repython(code) == native
        old_literal_compile = median_seconds(lambda: parser.parse_repython(code), args.repeat)

    with patch.object(parser, "_lex_batch", None):
        assert parser.parse_repython(code) == native
        old_batch_compile = median_seconds(lambda: parser.parse_repython(code), args.repeat)

    with patch.multiple(parser, _lex_batch=None, _formatted_start=parser._formatted_start_python):
        assert parser.parse_repython(code) == native
        old_prefix_compile = median_seconds(lambda: parser.parse_repython(code), args.repeat)

    with patch.multiple(parser, _lex_batch=None, _group_bounds=parser._group_bounds_python,
                        _expression_separators=parser._expression_separators_python,
                        _coalesce_positions=parser._coalesce_positions_python):
        assert parser.parse_repython(code) == native
        old_native_compile = median_seconds(lambda: parser.parse_repython(code), args.repeat)

    with patch.multiple(parser, _lex_line=parser._lex_line_python,
                        _depth_after=parser._depth_after_python,
                        _pipeline_positions=parser._pipeline_positions_python,
                        _group_bounds=parser._group_bounds_python,
                        _expression_separators=parser._expression_separators_python,
                        _coalesce_positions=parser._coalesce_positions_python,
                        _formatted_start=parser._formatted_start_python, _lex_batch=None,
                        _simple_literal_end=None):
        reference = parser.parse_repython(code)
        if native != reference:
            raise AssertionError("native and Python outputs differ")
        python_scan = median_seconds(
            lambda: scan(parser._lex_line, parser._depth_after, parser._pipeline_positions),
            args.repeat,
        )
        python_compile = median_seconds(lambda: parser.parse_repython(code), args.repeat)

    # Isolate assembly from parser nesting limits using the rendering helper.
    stages = ["value"] + ["stage_" + str(i) for i in range(5000)]
    def iterative():
        value = stages[0]
        for stage in stages[1:]:
            value = parser._apply_pipeline(value, stage)
        return value
    assert iterative() == parser._render_pipeline(stages)
    iterative_time = median_seconds(iterative, args.repeat)
    linear_time = median_seconds(lambda: parser._render_pipeline(stages), args.repeat)

    mask = "for " + ",".join(f"x{i}" for i in range(5000)) + " in values |> tuple"
    separators = [i for i, ch in enumerate(mask) if ch == ","]
    def prefix_scan():
        return [i for i in separators if mask[i] != "," or re.search(r"\bin\b", mask[:i])]
    assert prefix_scan() == parser._filter_for_separators(mask, separators)
    prefix_time = median_seconds(prefix_scan, args.repeat)
    filter_time = median_seconds(lambda: parser._filter_for_separators(mask, separators), args.repeat)

    source_lines = list(parser._source_lines(code))
    batch_lines_time = median_seconds(lambda: list(parser._source_lines(code)), args.repeat)
    with patch.object(parser, "_lex_batch", None):
        assert list(parser._source_lines(code)) == source_lines
        individual_lines_time = median_seconds(lambda: list(parser._source_lines(code)), args.repeat)

    placeholder_source = "value = 1 |> combine(?, 2)\n" * args.blocks
    placeholder_output = parser.parse_repython(placeholder_source)
    cached_placeholders = median_seconds(lambda: parser.parse_repython(placeholder_source), args.repeat)
    with patch.object(parser, "_new_pipeline_cache", return_value=None):
        assert parser.parse_repython(placeholder_source) == placeholder_output
        uncached_placeholders = median_seconds(lambda: parser.parse_repython(placeholder_source), args.repeat)

    formatted_lines = ("value = f'plain {name}' + rf'{other}' + F\"{x}\"\n" * args.blocks)
    expected_lines = list(parser._source_lines(formatted_lines))
    formatted_batch = median_seconds(lambda: list(parser._source_lines(formatted_lines)), args.repeat)
    with patch.object(parser, "_lex_batch", None):
        assert list(parser._source_lines(formatted_lines)) == expected_lines
        formatted_single = median_seconds(lambda: list(parser._source_lines(formatted_lines)), args.repeat)

    elements = [str(i) for i in range(20000)]
    elements[123] = "123 |> str"
    elements[-2] = "19998 |> str"
    sparse = ", ".join(elements)
    def all_segments(mask, separators):
        start = 0
        for stop in [*separators, len(mask)]:
            yield start, stop
            start = stop + 1
    sparse_output = parser._lower_group(sparse, sparse)
    sparse_time = median_seconds(lambda: parser._lower_group(sparse, sparse), args.repeat)
    with patch.object(parser, "_affected_segments", all_segments):
        assert parser._lower_group(sparse, sparse) == sparse_output
        dense_time = median_seconds(lambda: parser._lower_group(sparse, sparse), args.repeat)

    sparse_mask = ("variable_name_" * 80 + "(value)") * 2000
    def previous_depth():
        depth = 0
        for char in sparse_mask:
            if char in "([{":
                depth += 1
            elif char in ")]}":
                depth = max(0, depth - 1)
        return depth
    assert previous_depth() == parser._depth_after_python(sparse_mask)
    previous_depth_time = median_seconds(previous_depth, args.repeat)
    sparse_depth_time = median_seconds(lambda: parser._depth_after_python(sparse_mask), args.repeat)

    print(f"Input: {len(lines):,} lines; {len(code.encode('utf-8')):,} UTF-8 bytes")
    print(f"{'Operation':<24} {'Python (s)':>12} {'C (s)':>12} {'Speedup':>10}")
    for label, reference_time, native_time in (
        ("Lexical/structural scan", python_scan, native_scan),
        ("Full transpilation", python_compile, native_compile),
        ("New expression scans", old_native_compile, native_compile),
        ("Pipeline rendering", iterative_time, linear_time),
        ("Native format prefixes", old_prefix_compile, old_batch_compile),
        ("Native batch lexer", old_batch_compile, native_compile),
        ("Source line iteration", individual_lines_time, batch_lines_time),
        ("Simple formatted batches", formatted_single, formatted_batch),
        ("Sparse expression lowering", dense_time, sparse_time),
        ("Sparse Python depth scan", previous_depth_time, sparse_depth_time),
        ("Repeated placeholders", uncached_placeholders, cached_placeholders),
        ("For-target separators", prefix_time, filter_time),
        ("Simple formatted literals", old_literal_compile, native_compile),
    ):
        print(f"{label:<24} {reference_time:>12.6f} {native_time:>12.6f} "
              f"{reference_time / native_time:>9.2f}x")


if __name__ == "__main__":
    main()
