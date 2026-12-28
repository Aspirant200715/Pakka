"""Deterministic money parsing. Amounts never come from model arithmetic."""

import re
from decimal import Decimal, InvalidOperation

MAX_PAISE = 10**12  # INR 1 crore x 1000: far above any repair quote, well inside BIGINT

# Devanagari, Bengali, Kannada, Telugu and Gujarati digits -> ASCII.
_DIGITS = str.maketrans(
    "०१२३४५६७८९০১২৩৪৫৬৭৮৯೦೧೨೩೪೫೬೭೮೯౦౧౨౩౪౫౬౭౮౯૦૧૨૩૪૫૬૭૮૯",
    "0123456789" * 5,
)
_AMOUNT = re.compile(r"^\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d+)?$|^\d{1,3}(?:,\d{3})+(?:\.\d+)?$|^\d+(?:\.\d+)?$")
_NOISE = re.compile(
    r"(?i)^(?:rs\.?|inr|₹|రూ\.?|રૂ\.?)\s*|\s*(?:/-|rupees?|rupaye|rupaiya|rs\.?|inr|₹|টাকা|ರೂಪಾಯಿ\S*|रुपये|रुपए|రూపాయ\S*|రూ\.?|રૂપિયા\S*|રૂ\.?)$"
)


class MoneyError(ValueError):
    pass


def parse_inr(text: str) -> int:
    """'₹1,500', '1,50,000.50', '१५००', 'Rs 300/-' -> integer paise. Rejects negatives and > 2 decimals."""
    s = text.strip().translate(_DIGITS)
    prev = None
    while prev != s:  # strip currency words/symbols on either side
        prev, s = s, _NOISE.sub("", s).strip()
    if not s or s.startswith("-"):
        raise MoneyError(f"Not a non-negative amount: {text!r}")
    if not _AMOUNT.match(s):
        raise MoneyError(f"Not an amount: {text!r}")
    try:
        value = Decimal(s.replace(",", ""))
    except InvalidOperation as exc:
        raise MoneyError(f"Not an amount: {text!r}") from exc
    if value.as_tuple().exponent < -2:
        raise MoneyError(f"More than 2 decimal places: {text!r}")
    paise = int(value * 100)
    if paise > MAX_PAISE:
        raise MoneyError(f"Amount too large: {text!r}")
    return paise


def rupees_to_paise(value: int | float | str) -> int:
    """Model-suggested numeric amount -> paise, via the same validation as text."""
    if isinstance(value, bool):
        raise MoneyError("Not an amount")
    return parse_inr(str(Decimal(str(value))))


def format_inr(paise: int) -> str:
    """Indian digit grouping: 150000 paise -> '1,500', 15000050 -> '1,50,000.50'."""
    rupees, rem = divmod(paise, 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        head = ",".join([head[max(0, i - 2) : i] for i in range(len(head), 0, -2)][::-1])
        digits = f"{head},{tail}"
    return f"{digits}.{rem:02d}" if rem else digits
