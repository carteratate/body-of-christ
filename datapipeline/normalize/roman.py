"""Roman numerals, read and written. The independent checker keeps its own copy
(`checks/structure.py`)."""
from __future__ import annotations

_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_NUMERALS = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
             (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))


def from_roman(numeral: str) -> int:
    """The number a numeral of either case writes; KeyError on any other letter."""
    values = [_VALUES[ch] for ch in numeral.upper()]
    return sum(-v if v < after else v for v, after in zip(values, values[1:] + [0]))


def to_roman(n: int) -> str:
    """The number in capitals."""
    out = ""
    for value, letters in _NUMERALS:
        while n >= value:
            out, n = out + letters, n - value
    return out
