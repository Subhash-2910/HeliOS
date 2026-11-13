import pytest

from app.shield.validators import verhoeff_check_digit, verhoeff_valid


@pytest.mark.parametrize("number", ["2363", "123451", "1428570"])
def test_valid_vectors(number):
    assert verhoeff_valid(number)


@pytest.mark.parametrize("number", ["2364", "123456", "1428571", ""])
def test_invalid_vectors(number):
    assert not verhoeff_valid(number)


def test_check_digit_round_trip():
    for base in ("236", "12345", "234123412341", "98765432101"):
        assert verhoeff_valid(base + verhoeff_check_digit(base))


def test_detects_single_digit_errors_and_adjacent_swaps():
    good = "23412341234" + verhoeff_check_digit("23412341234")
    for i in range(len(good)):
        for d in "0123456789":
            if d != good[i]:
                assert not verhoeff_valid(good[:i] + d + good[i + 1:])
    for i in range(len(good) - 1):
        if good[i] != good[i + 1]:
            assert not verhoeff_valid(good[:i] + good[i + 1] + good[i] + good[i + 2:])


def test_separators_ignored():
    good = "23412341234" + verhoeff_check_digit("23412341234")
    assert verhoeff_valid(f"{good[:4]} {good[4:8]}-{good[8:]}")
