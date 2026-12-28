"""Read-back rendering of frozen terms in a participant's language (blueprint p.5, p.12).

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
}


def render(terms: dict, version_no: int, lang: str, labels: dict[str, str] | None = None) -> list[dict]:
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
        lines.append({"key": "delivery", "text": f["delivery"].format(date=when)})
    else:
        lines.append({"key": "delivery", "text": f["delivery_unknown"]})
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
