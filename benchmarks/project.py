"""Report project compilation throughput, excluding output publication."""
import argparse
from pathlib import Path
import statistics
import tempfile
import timeit
from unittest.mock import patch

from restructuredpython import compile_project
from restructuredpython.restructuredpython import _generate, parse


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--files", type=int, default=1000)
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--repeat", type=int, default=3)
    args = cli.parse_args()
    if not 1 <= args.files <= 10000 or not 2 <= args.workers <= 16 or args.repeat < 1:
        cli.error("files must be 1–10000, workers 2–16, repeat positive")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        config = root / "repyconfig.toml"
        config.write_text('[config]\ncompile="all"\n', encoding="utf-8")
        for i in range(args.files):
            (root / f"module_{i:05}.repy").write_text(
                f'if True {{\n    value = {i} |> str\n}}\n', encoding="utf-8")
        def run():
            return compile_project(config, check=True, workers=args.workers)
        with patch("restructuredpython.restructuredpython._project_chunksize", return_value=1):
            original = run()
            individual = statistics.median(timeit.repeat(run, number=1, repeat=args.repeat))
        assert run() == original
        batched = statistics.median(timeit.repeat(run, number=1, repeat=args.repeat))
        print(f"Project: {args.files:,} modules, {args.workers} workers; check-only")
        print(f"Individual tasks: {individual:.6f}s")
        print(f"Batched tasks: {batched:.6f}s")
        print(f"Project scheduling speedup: {individual/batched:.2f}x")

        # Compare identical ordinary-Python input, excluding publication.
        source = root / "ordinary.repy"
        text = "\n".join(f"v{i} = {i} + 1" for i in range(25000)) + "\n"
        source.write_text(text, encoding="utf-8")
        def reference():
            generated = parse(source.read_text(encoding="utf-8"), filename=source,
                              include_root=root, max_unroll=128, optimization=0)
            return generated, compile(generated, str(source), "exec")
        def fast():
            return _generate(source, include_root=root, max_unroll=128, optimization=0)
        assert reference() == fast()
        reference_time = statistics.median(timeit.repeat(reference, number=1, repeat=args.repeat))
        fast_time = statistics.median(timeit.repeat(fast, number=1, repeat=args.repeat))
        print(f"Ordinary Python validation: {reference_time:.6f}s -> {fast_time:.6f}s")
        print(f"Ordinary Python speedup: {reference_time/fast_time:.2f}x")


if __name__ == "__main__":
    main()
