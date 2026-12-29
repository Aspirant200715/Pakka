"""Read-back rendering of frozen terms in a participant's language.

Translation is a display artifact, never the agreement. Sentence frames below are fixed per
language and every number comes from canonical integer paise, so Mayura can never change an
amount, a date or a duration (it rendered "3 months" as a number word in Bengali during the smoke
test). Only free-text item labels are machine-translated, and the original label is always shown.
"""

import hashlib
from datetime import date

from app.domain.money import format_inr

FRAMES: dict[str, dict] = {
    "en-IN": {
        "title": "Quote version {n}",
        "item": "{label}: ₹{amount}",
        "item_qty": "{label} × {qty}: ₹{amount}",
        "estimate": " (estimate)",
        "discount": "Discount: ₹{amount}",
        "total": "Total: ₹{amount}",
        "tax_in": "Tax: included",
        "tax_out": "Tax: extra, ₹{amount}",
        "tax_out_unknown": "Tax: extra, amount not stated",
        "tax_unknown": "Tax: not clear whether included",
        "delivery": "Delivery: {date}",
        "delivery_unknown": "Delivery: not agreed",
        "delivery_said": "Delivery: said “{phrase}”, date not fixed",
        "delivery_suggested": "Delivery: {date}, suggested from “{phrase}”, not confirmed",
        "warranty": "Warranty: {value} {unit}",
        "warranty_unknown": "Warranty: not agreed",
        "units": {"days": "days", "weeks": "weeks", "months": "months", "years": "years"},
        "months": [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ],
        "date": "{d} {m} {y}",
        "rupees": "rupees",
    },
    "hi-IN": {
        "title": "कोटेशन संस्करण {n}",
        "item": "{label}: ₹{amount}",
        "item_qty": "{label} × {qty}: ₹{amount}",
        "estimate": " (अनुमानित)",
        "discount": "छूट: ₹{amount}",
        "total": "कुल: ₹{amount}",
        "tax_in": "टैक्स: शामिल है",
        "tax_out": "टैक्स: अलग से, ₹{amount}",
        "tax_out_unknown": "टैक्स: अलग से, राशि नहीं बताई गई",
        "tax_unknown": "टैक्स: साफ़ नहीं कि शामिल है या नहीं",
        "delivery": "डिलीवरी: {date}",
        "delivery_unknown": "डिलीवरी: तय नहीं हुई",
        "delivery_said": "डिलीवरी: “{phrase}” कहा गया, तारीख तय नहीं",
        "delivery_suggested": "डिलीवरी: {date}, “{phrase}” से अनुमान, पक्का नहीं",
        "warranty": "वारंटी: {value} {unit}",
        "warranty_unknown": "वारंटी: तय नहीं हुई",
        "units": {"days": "दिन", "weeks": "हफ़्ते", "months": "महीने", "years": "साल"},
        "months": [
            "जनवरी",
            "फ़रवरी",
            "मार्च",
            "अप्रैल",
            "मई",
            "जून",
            "जुलाई",
            "अगस्त",
            "सितंबर",
            "अक्टूबर",
            "नवंबर",
            "दिसंबर",
        ],
        "date": "{d} {m} {y}",
        "rupees": "रुपये",
    },
    "bn-IN": {
        "title": "কোটেশন সংস্করণ {n}",
        "item": "{label}: ₹{amount}",
        "item_qty": "{label} × {qty}: ₹{amount}",
        "estimate": " (আনুমানিক)",
        "discount": "ছাড়: ₹{amount}",
        "total": "মোট: ₹{amount}",
        "tax_in": "কর: অন্তর্ভুক্ত",
        "tax_out": "কর: আলাদা, ₹{amount}",
        "tax_out_unknown": "কর: আলাদা, পরিমাণ বলা হয়নি",
        "tax_unknown": "কর: অন্তর্ভুক্ত কিনা স্পষ্ট নয়",
        "delivery": "ডেলিভারি: {date}",
        "delivery_unknown": "ডেলিভারি: ঠিক হয়নি",
        "delivery_said": "ডেলিভারি: “{phrase}” বলা হয়েছে, তারিখ ঠিক হয়নি",
        "delivery_suggested": "ডেলিভারি: {date}, “{phrase}” থেকে অনুমান, নিশ্চিত নয়",
        "warranty": "ওয়ারেন্টি: {value} {unit}",
        "warranty_unknown": "ওয়ারেন্টি: ঠিক হয়নি",
        "units": {"days": "দিন", "weeks": "সপ্তাহ", "months": "মাস", "years": "বছর"},
        "months": [
            "জানুয়ারি",
            "ফেব্রুয়ারি",
            "মার্চ",
            "এপ্রিল",
            "মে",
            "জুন",
            "জুলাই",
            "আগস্ট",
            "সেপ্টেম্বর",
            "অক্টোবর",
            "নভেম্বর",
            "ডিসেম্বর",
        ],
        "date": "{d} {m} {y}",
        "rupees": "টাকা",
    },
    "kn-IN": {
        "title": "ಕೊಟೇಶನ್ ಆವೃತ್ತಿ {n}",
        "item": "{label}: ₹{amount}",
        "item_qty": "{label} × {qty}: ₹{amount}",
        "estimate": " (ಅಂದಾಜು)",
        "discount": "ರಿಯಾಯಿತಿ: ₹{amount}",
        "total": "ಒಟ್ಟು: ₹{amount}",
        "tax_in": "ತೆರಿಗೆ: ಸೇರಿದೆ",
        "tax_out": "ತೆರಿಗೆ: ಪ್ರತ್ಯೇಕ, ₹{amount}",
        "tax_out_unknown": "ತೆರಿಗೆ: ಪ್ರತ್ಯೇಕ, ಮೊತ್ತ ಹೇಳಿಲ್ಲ",
        "tax_unknown": "ತೆರಿಗೆ: ಸೇರಿದೆಯೇ ಎಂಬುದು ಸ್ಪಷ್ಟವಿಲ್ಲ",
        "delivery": "ಡೆಲಿವರಿ: {date}",
        "delivery_unknown": "ಡೆಲಿವರಿ: ನಿರ್ಧಾರವಾಗಿಲ್ಲ",
        "delivery_said": "ಡೆಲಿವರಿ: “{phrase}” ಎಂದು ಹೇಳಲಾಗಿದೆ, ದಿನಾಂಕ ನಿರ್ಧಾರವಾಗಿಲ್ಲ",
        "delivery_suggested": "ಡೆಲಿವರಿ: {date}, “{phrase}” ಆಧರಿಸಿ ಸೂಚಿಸಲಾಗಿದೆ, ದೃಢೀಕರಿಸಿಲ್ಲ",
        "warranty": "ವಾರಂಟಿ: {value} {unit}",
        "warranty_unknown": "ವಾರಂಟಿ: ನಿರ್ಧಾರವಾಗಿಲ್ಲ",
        "units": {"days": "ದಿನಗಳು", "weeks": "ವಾರಗಳು", "months": "ತಿಂಗಳುಗಳು", "years": "ವರ್ಷಗಳು"},
        "months": [
            "ಜನವರಿ",
            "ಫೆಬ್ರವರಿ",
            "ಮಾರ್ಚ್",
            "ಏಪ್ರಿಲ್",
            "ಮೇ",
            "ಜೂನ್",
            "ಜುಲೈ",
            "ಆಗಸ್ಟ್",
            "ಸೆಪ್ಟೆಂಬರ್",
            "ಅಕ್ಟೋಬರ್",
            "ನವೆಂಬರ್",
            "ಡಿಸೆಂಬರ್",
        ],
        "date": "{d} {m} {y}",
        "rupees": "ರೂಪಾಯಿ",
    },
    "te-IN": {
        "title": "కొటేషన్ వెర్షన్ {n}",
        "item": "{label}: ₹{amount}",
        "item_qty": "{label} × {qty}: ₹{amount}",
        "estimate": " (అంచనా)",
        "discount": "తగ్గింపు: ₹{amount}",
        "total": "మొత్తం: ₹{amount}",
        "tax_in": "పన్ను: కలిపి ఉంది",
        "tax_out": "పన్ను: అదనం, ₹{amount}",
        "tax_out_unknown": "పన్ను: అదనం, మొత్తం చెప్పలేదు",
        "tax_unknown": "పన్ను: కలిపి ఉందో లేదో స్పష్టంగా లేదు",
        "delivery": "డెలివరీ: {date}",
        "delivery_unknown": "డెలివరీ: నిర్ణయించలేదు",
        "delivery_said": "డెలివరీ: “{phrase}” అని చెప్పారు, తేదీ నిర్ణయించలేదు",
        "delivery_suggested": "డెలివరీ: {date}, “{phrase}” ఆధారంగా సూచించారు, నిర్ధారించలేదు",
        "warranty": "వారంటీ: {value} {unit}",
        "warranty_unknown": "వారంటీ: నిర్ణయించలేదు",
        "units": {"days": "రోజులు", "weeks": "వారాలు", "months": "నెలలు", "years": "సంవత్సరాలు"},
        "months": [
            "జనవరి",
            "ఫిబ్రవరి",
            "మార్చి",
            "ఏప్రిల్",
            "మే",
            "జూన్",
            "జూలై",
            "ఆగస్టు",
            "సెప్టెంబర్",
            "అక్టోబర్",
            "నవంబర్",
            "డిసెంబర్",
        ],
        "date": "{d} {m} {y}",
        "rupees": "రూపాయలు",
    },
    "gu-IN": {
        "title": "ક્વોટેશન આવૃત્તિ {n}",
        "item": "{label}: ₹{amount}",
        "item_qty": "{label} × {qty}: ₹{amount}",
        "estimate": " (અંદાજિત)",
        "discount": "ડિસ્કાઉન્ટ: ₹{amount}",
        "total": "કુલ: ₹{amount}",
        "tax_in": "ટેક્સ: સામેલ છે",
        "tax_out": "ટેક્સ: અલગથી, ₹{amount}",
        "tax_out_unknown": "ટેક્સ: અલગથી, રકમ જણાવી નથી",
        "tax_unknown": "ટેક્સ: સામેલ છે કે નહીં તે સ્પષ્ટ નથી",
        "delivery": "ડિલિવરી: {date}",
        "delivery_unknown": "ડિલિવરી: નક્કી નથી",
        "delivery_said": "ડિલિવરી: “{phrase}” કહ્યું, તારીખ નક્કી નથી",
        "delivery_suggested": "ડિલિવરી: {date}, “{phrase}” પરથી અંદાજ, નક્કી નથી",
        "warranty": "વોરંટી: {value} {unit}",
        "warranty_unknown": "વોરંટી: નક્કી નથી",
        "units": {"days": "દિવસ", "weeks": "અઠવાડિયા", "months": "મહિના", "years": "વર્ષ"},
        "months": [
            "જાન્યુઆરી",
            "ફેબ્રુઆરી",
            "માર્ચ",
            "એપ્રિલ",
            "મે",
            "જૂન",
            "જુલાઈ",
            "ઑગસ્ટ",
            "સપ્ટેમ્બર",
            "ઑક્ટોબર",
            "નવેમ્બર",
            "ડિસેમ્બર",
        ],
        "date": "{d} {m} {y}",
        "rupees": "રૂપિયા",
    },
}


# Unicode block of each language's script. Live test (29 Dec): Mayura returned a Gujarati label with a
# Gurmukhi word inside, so translations that leave the expected script are rejected.
SCRIPT_RANGES = {
    "hi-IN": (0x0900, 0x097F),
    "bn-IN": (0x0980, 0x09FF),
    "gu-IN": (0x0A80, 0x0AFF),
    "te-IN": (0x0C00, 0x0C7F),
    "kn-IN": (0x0C80, 0x0CFF),
}


def in_script(text: str, lang: str) -> bool:
    """True when every letter is Latin or from the language's own script."""
    lo, hi = SCRIPT_RANGES.get(lang, (0, 0))
    for ch in text:
        cp = ord(ch)
        # The danda and double danda (U+0964/5) are shared punctuation across Indic scripts.
        if cp < 0x0250 or cp in (0x0964, 0x0965) or not ch.isalpha() and not (0x0900 <= cp <= 0x0DFF):
            continue
        if not lo <= cp <= hi:
            return False
    return True


def render(
    terms: dict,
    version_no: int,
    lang: str,
    labels: dict[str, str] | None = None,
    delivery_phrase: str | None = None,
    delivery_unconfirmed: bool = False,
) -> list[dict]:
    """Structured lines: [{key, text}] with numbers taken only from canonical terms."""
    f = FRAMES[lang]
    labels = labels or {}
    lines = [{"key": "title", "text": f["title"].format(n=version_no)}]
    for item in terms["items"]:
        original = item["label"]
        shown = labels.get(item["id"]) or original
        label = shown if shown == original else f"{shown} ({original})"
        frame = f["item_qty"] if item["quantity"] > 1 else f["item"]
        text = frame.format(label=label, qty=item["quantity"], amount=format_inr(item["line_paise"]))
        lines.append(
            {"key": f"item:{item['id']}", "text": text + (f["estimate"] if item["estimate"] else "")}
        )
    if terms["discount_paise"]:
        lines.append(
            {"key": "discount", "text": f["discount"].format(amount=format_inr(terms["discount_paise"]))}
        )
    lines.append(
        {"key": "total", "text": f["total"].format(amount=format_inr(terms["computed_total_paise"]))}
    )
    if terms["tax_inclusive"] is True:
        tax = f["tax_in"]
    elif terms["tax_inclusive"] is False:
        tax = (
            f["tax_out"].format(amount=format_inr(terms["tax_paise"]))
            if terms["tax_paise"] is not None
            else f["tax_out_unknown"]
        )
    else:
        tax = f["tax_unknown"]
    lines.append({"key": "tax", "text": tax})
    if terms["delivery_date"]:
        dt = date.fromisoformat(terms["delivery_date"])
        when = f["date"].format(d=dt.day, m=f["months"][dt.month - 1], y=dt.year)
        # A date the app suggested ("by Friday") and nobody confirmed is never read as agreed.
        said = (delivery_phrase or "").strip()[:80]
        if delivery_unconfirmed:
            text = f["delivery_suggested"].format(date=when, phrase=said or "?")
        else:
            text = f["delivery"].format(date=when)
        lines.append({"key": "delivery", "text": text})
    else:
        said = (delivery_phrase or "").strip()[:80]
        text = f["delivery_said"].format(phrase=said) if said else f["delivery_unknown"]
        lines.append({"key": "delivery", "text": text})
    w = terms["warranty"]
    if w:
        lines.append(
            {"key": "warranty", "text": f["warranty"].format(value=w["value"], unit=f["units"][w["unit"]])}
        )
    else:
        lines.append({"key": "warranty", "text": f["warranty_unknown"]})
    return lines


def as_text(lines: list[dict]) -> str:
    return "\n".join(line["text"] for line in lines)


def as_speech(lines: list[dict], lang: str) -> str:
    """Spoken form: '₹1,800' read as '1800 rupees' so TTS says the exact amount."""
    word = FRAMES[lang]["rupees"]
    out = []
    for line in lines:
        text = line["text"]
        while "₹" in text:
            i = text.index("₹")
            j = i + 1
            while j < len(text) and (text[j].isdigit() or text[j] in ",."):
                j += 1
            amount = text[i + 1 : j].rstrip(".,").replace(",", "")
            text = f"{text[:i]}{amount} {word}{text[j:]}"
        out.append(text.replace(" × ", " x "))
    return ". ".join(out) + "."


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
