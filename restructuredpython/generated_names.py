"""Bounded collision searches for compiler-generated numbered names."""
import re
import unicodedata


def occupied_numbers(normalized, prefix):
    """Return occupied canonical decimal suffixes <= len(normalized).

    A suffix is occupied even when it is just the prefix of a longer number:
    e.g. marker_123 occupies 1, 12 and 123. Leading zeros occupy only zero.
    Work is bounded by the input length; never convert unbounded digit runs.
    """
    limit = len(normalized)
    occupied = set()
    for match in re.finditer(re.escape(prefix) + r"(?=[0-9])", normalized):
        i = match.end()
        if normalized[i] == "0":
            occupied.add(0)
            continue
        number = 0
        while i < limit and "0" <= normalized[i] <= "9":
            number = number * 10 + ord(normalized[i]) - 48
            if number > limit:
                break
            occupied.add(number)
            i += 1
    return occupied


def numbered_marker(source, prefix):
    normalized = unicodedata.normalize("NFKC", source)
    first = prefix + "0"
    if first not in normalized:
        return first
    occupied = occupied_numbers(normalized, prefix)
    index = 0
    while index in occupied:
        index += 1
    # There cannot be more distinct occupied canonical suffixes than input
    # digit positions. Thus the first free suffix is within the scan bound.
    return prefix + str(index)
