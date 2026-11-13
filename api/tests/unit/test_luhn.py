import pytest

from app.shield.validators import luhn_valid


@pytest.mark.parametrize("number", ["4111111111111111", "5555555555554444", "378282246310005",
                                    "6011111111111117", "4111 1111 1111 1111", "79927398713"])
def test_valid(number):
    assert luhn_valid(number)


@pytest.mark.parametrize("number", ["4111111111111112", "5555555555554443", "79927398710", "1", ""])
def test_invalid(number):
    assert not luhn_valid(number)
