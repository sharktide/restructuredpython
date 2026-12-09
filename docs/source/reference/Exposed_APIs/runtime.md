# Runtime and execution APIs

    from restructuredpython import run_file
    run_file("main.repy", args=["example"], optimization=0)

Signature: run_file(filename, args=(), *, max_unroll=None, optimization=None).
Runs trusted code in the current interpreter, in a fresh main namespace.
REPY runs are serialized, but unrelated threads share process state.

main(argv=None) and launch(argv=None) are command-line entrypoints.
Use the structured APIs when embedding the compiler.

## Explicit bounded concurrency

    import asyncio
    from restructuredpython.concurrency import bounded_map

    async def double(value):
        return value * 2

    async def main():
        assert await bounded_map(double, [1, 2, 3], limit=2) == [2, 4, 6]

    asyncio.run(main())

The helper preserves result order and limits workers per invocation.
It does not make side effects transactional. See
[concurrency](../../guides/concurrency.md).

## Profiling

restructuredpython.profiling.record_profile(filename, args=()) executes
a trusted script and returns baseline timings. select_hotspots(report,
limit=20, min_calls=1) ranks candidates. See [profiling](../../guides/profiling.md)
for privacy and limitations.
