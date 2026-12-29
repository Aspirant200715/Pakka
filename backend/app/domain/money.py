"""Deterministic money parsing. Amounts never come from model arithmetic."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from fractions import Fraction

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


_EN_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split()
_EN_TENS = dict(
    zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10), strict=True)
)
# Hindi 0-99 are irregular words, so they are listed in order.
_HI_UNITS = (
    "शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस "
    "चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस "
    "इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरेपन चौवन पचपन छप्पन "
    "सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरेसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर "
    "चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी "
    "नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"
).split()
_SCALES = {
    "hundred": 100,
    "सौ": 100,
    "thousand": 1000,
    "हज़ार": 1000,
    "lakh": 100_000,
    "lac": 100_000,
    "लाख": 100_000,
}
_FILLER = set(
    "and rupees rupee rs inr rupaye around about approximately approx roughly only "
    "लगभग करीब क़रीब रुपये रुपए रुपया सिर्फ".split()
)


def _fold(word: str) -> str:
    """Spelling variants fold together: nukta dropped, chandrabindu as anusvara (हज़ार = हजार, पाँच = पांच)."""
    return unicodedata.normalize("NFC", word).replace("\u093c", "").replace("\u0901", "\u0902").lower()


_WORDS: dict[str, Fraction] = {
    **{w: Fraction(i) for i, w in enumerate(_EN_UNITS)},
    **{w: Fraction(v) for w, v in _EN_TENS.items()},
    **{_fold(w): Fraction(i) for i, w in enumerate(_HI_UNITS)},
    _fold("छः"): Fraction(6),
    _fold("डेढ़"): Fraction(3, 2),  # "डेढ़ हज़ार" = 1,500
    _fold("ढाई"): Fraction(5, 2),  # "ढाई सौ" = 250
}
_SCALE_WORDS = {_fold(w): v for w, v in _SCALES.items()}
_FILLER_WORDS = {_fold(w) for w in _FILLER}


def parse_spoken(text: str) -> int | None:
    """Amounts spoken in words, as speech-to-text often writes them, -> paise.

    English ("fifteen hundred", "one thousand two hundred and fifty") and Hindi ("एक हज़ार दो सौ",
    "डेढ़ हज़ार"). Any word it does not know makes it return None, so it never guesses.
    """
    total, current, seen = Fraction(0), Fraction(0), False
    for raw in re.split(r"[\s\-]+", re.sub(r"[,.।₹/]", " ", text.translate(_DIGITS))):
        word = _fold(raw)
        if not word or word in _FILLER_WORDS:
            continue
        if word.isdigit():
            current += int(word)
        elif word in _WORDS:
            current += _WORDS[word]
        elif word in _SCALE_WORDS:
            scale = _SCALE_WORDS[word]
            if scale == 100:
                current = (current or 1) * 100
            else:
                total += (current or 1) * scale
                current = Fraction(0)
        else:
            return None
        seen = True
    value = total + current
    if not seen or value.denominator != 1 or not 0 < value * 100 <= MAX_PAISE:
        return None
    return int(value * 100)


def parse_amount_phrase(text: str) -> int:
    """An amount phrase copied from a transcript -> paise: '₹1,500', 'around 2,000', 'लगभग 2000',
    'one thousand five hundred rupees'. Raises MoneyError when it cannot be read with certainty."""
    try:
        return parse_inr(text)
    except MoneyError:
        pass
    numbers = re.findall(r"\d[\d,]*(?:\.\d+)?", text.translate(_DIGITS))
    if len(numbers) == 1:
        return parse_inr(numbers[0])
    spoken = parse_spoken(text)
    if spoken is None:
        raise MoneyError(f"Not an amount: {text!r}")
    return spoken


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
