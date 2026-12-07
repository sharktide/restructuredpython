"""Compare generated-name searches on an adversarial collision fixture."""
import statistics
import timeit
from restructuredpython.generated_names import numbered_marker


def main():
    prefix = "_repy_unroll_marker_"
    source = " ".join(prefix+str(i) for i in range(5000))
    def previous():
        index = 0
        while prefix+str(index) in source:
            index += 1
        return prefix+str(index)
    def current():
        return numbered_marker(source, prefix)
    assert previous() == current()
    before = statistics.median(timeit.repeat(previous, number=1, repeat=3))
    after = statistics.median(timeit.repeat(current, number=1, repeat=3))
    print(f"Generated names (5000 collisions): {before:.6f}s -> {after:.6f}s ({before/after:.2f}x)")


if __name__ == "__main__":
    main()
