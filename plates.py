"""German license plate validation and normalization."""

import re

# District (1-3 letters, umlauts allowed), separator (hyphen and/or spaces),
# 1-2 letters, 1-4 digits without leading zero, optional E (electric) or
# H (historic) suffix. Input is upper-cased before matching.
PLATE_PATTERN = re.compile(
    r"^([A-ZÄÖÜ]{1,3})(?:\s*-\s*|\s+)([A-Z]{1,2})\s*([1-9][0-9]{0,3})\s*([EH]?)$"
)

# A German plate has at most 8 letters and digits (not counting the suffix).
MAX_CHARACTERS = 8

# Longer input is rejected before running the pattern.
MAX_INPUT_LENGTH = 20


def normalize_plate(text):
    """Return the plate in standard form (e.g. "M-AB 123"), or None if invalid.

    Accepts lower case, extra spaces, and a space instead of the hyphen:
    " m ab 123 " -> "M-AB 123", "m-ab 123e" -> "M-AB 123E".
    Input without any separator (e.g. "MAB123") is rejected, because it is
    unclear where the district ends (M-AB 123 or MA-B 123).
    """
    if text is None:
        return None
    text = text.strip().upper()
    if not text or len(text) > MAX_INPUT_LENGTH:
        return None
    match = PLATE_PATTERN.match(text)
    if match is None:
        return None
    district, letters, digits, suffix = match.groups()
    if len(district) + len(letters) + len(digits) > MAX_CHARACTERS:
        return None
    return f"{district}-{letters} {digits}{suffix}"
