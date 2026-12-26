import pytest

from normalize.roman import from_roman, to_roman


@pytest.mark.parametrize("n, numeral", [
    (1, "I"), (4, "IV"), (9, "IX"), (14, "XIV"), (35, "XXXV"), (40, "XL"), (44, "XLIV"),
    (49, "XLIX"), (50, "L"), (86, "LXXXVI"), (90, "XC"), (150, "CL"), (1999, "MCMXCIX")])
def test_numerals_read_and_write(n, numeral):
    assert to_roman(n) == numeral
    assert from_roman(numeral) == from_roman(numeral.lower()) == n


def test_every_number_reads_back():
    assert all(from_roman(to_roman(n)) == n for n in range(1, 400))


def test_a_letter_that_is_no_numeral_is_refused():
    with pytest.raises(KeyError):
        from_roman("XA")
