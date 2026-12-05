"""Tests for German license plate validation."""

import pytest

from plates import normalize_plate


@pytest.mark.parametrize(
    "entered, expected",
    [
        ("M-AB 123", "M-AB 123"),
        ("m-ab 123", "M-AB 123"),  # lower case
        ("  M-AB 123  ", "M-AB 123"),  # spaces around
        ("M AB 123", "M-AB 123"),  # space instead of hyphen
        ("M - AB 123", "M-AB 123"),  # spaces around the hyphen
        ("M-AB123", "M-AB 123"),  # no space before the digits
        ("M-AB 123E", "M-AB 123E"),  # electric vehicle
        ("m-ab 123 e", "M-AB 123E"),
        ("M-AB 12H", "M-AB 12H"),  # historic vehicle
        ("B-X 1", "B-X 1"),  # shortest form
        ("HH-AB 1234", "HH-AB 1234"),
        ("KÖN-AB 12", "KÖN-AB 12"),  # umlaut in the district
        ("kön-ab 12", "KÖN-AB 12"),
    ],
)
def test_valid_plates_are_normalized(entered, expected):
    assert normalize_plate(entered) == expected


@pytest.mark.parametrize(
    "entered",
    [
        None,
        "",
        "   ",
        "123",
        "MAB123",  # no separator: unclear where the district ends
        "M-ABC 123",  # three letters after the district
        "M-AB 0123",  # number must not start with 0
        "M-AB 12345",  # more than four digits
        "MUCH-AB 1",  # district longer than three letters
        "HHH-AB 1234",  # nine characters, maximum is eight
        "M-AB 123X",  # only E and H are allowed as suffix
        "M-ÄB 123",  # umlauts only in the district
        "M-AB 123; DROP TABLE permits",
    ],
)
def test_invalid_plates_are_rejected(entered):
    assert normalize_plate(entered) is None


def test_overlong_input_is_rejected():
    assert normalize_plate("M-AB 1" + "2" * 30) is None
