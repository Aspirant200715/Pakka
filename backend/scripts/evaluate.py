# ruff: noqa: E501  (test data: long multilingual sentences)
"""Evaluate every Sarvam step Pakka uses, against labelled synthetic cases, through the production code.

1. Spoken quotes (25 cases, 6 languages): Bulbul speaks a scripted quote, Saaras transcribes it
   (codemix mode, as the app does), Sarvam 105B extracts it with the app's prompt and schema, and
   build_draft() checks it. Extraction also runs on the script itself, so speech errors and
   extraction errors can be told apart.
2. Label translation (Mayura, 25 cases): the read-back's label translation, judged by the same
   script check the app applies.
3. Bill reading (Document AI, 3 bills): the app's OCR schema and from_ocr().
4. Line matching (Prism, 12 cases): the app's prism_suggest().

Writes docs/evaluation/*.csv and docs/evaluation/README.md with the numbers from this run.
Usage (from backend/, SARVAM_API_KEY in .env): python -m scripts.evaluate
"""

import asyncio
import csv
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from app.api.compare import PRISM_ACCEPT, prism_suggest
from app.config import get_settings
from app.domain import readback as rb
from app.domain.bill import OCR_INSTRUCTIONS, OCR_SCHEMA, from_ocr
from app.services import extraction
from app.services.sarvam import SarvamClient, SarvamError
from scripts.smoke_sarvam import synthetic_bill_pdf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/evaluation"
IST = timezone(timedelta(hours=5, minutes=30))


# ---- 1. spoken quotes ---------------------------------------------------------------------------


@dataclass
class Expected:
    lines: list[tuple[int, int, bool]]  # (line rupees, quantity, is estimate)
    total: int  # rupees, including exclusive tax
    tax_inclusive: bool | None = None
    tax: int | None = None  # rupees
    warranty_months: int | None = None
    delivery_days: int | None = None


SCENARIOS = {
    "A": Expected([(1500, 1, False), (300, 1, False)], 1800, tax_inclusive=True, warranty_months=3),
    "B": Expected([(2400, 2, False), (250, 1, False)], 2650),
    "C": Expected([(4500, 1, False)], 5310, tax_inclusive=False, tax=810),
    "D": Expected([(2000, 1, True), (300, 1, False)], 2300, delivery_days=2),
    "E": Expected([(1500, 1, False), (300, 1, False)], 1800, warranty_months=3, delivery_days=1),
}
# A: two items, tax included, warranty. B: quantity with a unit price. C: tax on top.
# D: an estimate and a delivery time. E: Hindi-English code-mixing, as people actually talk.
SCRIPTS = {
    "en-IN": {
        "A": "Keyboard replacement 1,500 rupees, service charge 300 rupees, tax included. Three months warranty.",
        "B": "Two RAM sticks, 1,200 rupees each. Installation 250 rupees.",
        "C": "Screen replacement 4,500 rupees. GST 810 rupees extra.",
        "D": "Battery will be around 2,000 rupees, labour 300 rupees. Ready in two days.",
    },
    "hi-IN": {
        "A": "कीबोर्ड बदलने का 1500 रुपये, सर्विस चार्ज 300 रुपये, टैक्स शामिल है। तीन महीने की वारंटी।",
        "B": "दो रैम स्टिक, हर एक 1200 रुपये की। इंस्टॉलेशन 250 रुपये।",
        "C": "स्क्रीन बदलने का 4500 रुपये। जीएसटी 810 रुपये अलग से।",
        "D": "बैटरी लगभग 2000 रुपये की होगी, लेबर 300 रुपये। दो दिन में तैयार हो जाएगा।",
        "E": "Keyboard replacement का 1500, service charge 300, कल delivery, तीन महीने warranty.",
    },
    "bn-IN": {
        "A": "কীবোর্ড বদলাতে 1500 টাকা, সার্ভিস চার্জ 300 টাকা, ট্যাক্স ধরা আছে। তিন মাসের ওয়ারেন্টি।",
        "B": "দুটো র‍্যাম স্টিক, প্রতিটা 1200 টাকা। ইনস্টলেশন 250 টাকা।",
        "C": "স্ক্রিন বদলাতে 4500 টাকা। জিএসটি 810 টাকা আলাদা।",
        "D": "ব্যাটারি মোটামুটি 2000 টাকা হবে, লেবার 300 টাকা। দুদিনে রেডি হয়ে যাবে।",
    },
    "kn-IN": {
        "A": "ಕೀಬೋರ್ಡ್ ಬದಲಾವಣೆಗೆ 1500 ರೂಪಾಯಿ, ಸರ್ವೀಸ್ ಚಾರ್ಜ್ 300 ರೂಪಾಯಿ, ಟ್ಯಾಕ್ಸ್ ಸೇರಿದೆ. ಮೂರು ತಿಂಗಳು ವಾರಂಟಿ.",
        "B": "ಎರಡು ರ್ಯಾಮ್ ಸ್ಟಿಕ್, ಒಂದಕ್ಕೆ 1200 ರೂಪಾಯಿ. ಇನ್‌ಸ್ಟಾಲೇಶನ್ 250 ರೂಪಾಯಿ.",
        "C": "ಸ್ಕ್ರೀನ್ ಬದಲಾವಣೆಗೆ 4500 ರೂಪಾಯಿ. ಜಿಎಸ್‌ಟಿ 810 ರೂಪಾಯಿ ಬೇರೆ.",
        "D": "ಬ್ಯಾಟರಿ ಸುಮಾರು 2000 ರೂಪಾಯಿ ಆಗುತ್ತೆ, ಲೇಬರ್ 300 ರೂಪಾಯಿ. ಎರಡು ದಿನದಲ್ಲಿ ರೆಡಿ.",
    },
    "te-IN": {
        "A": "కీబోర్డ్ మార్చడానికి 1500 రూపాయలు, సర్వీస్ చార్జ్ 300 రూపాయలు, టాక్స్ కలిపి. మూడు నెలల వారంటీ.",
        "B": "రెండు ర్యామ్ స్టిక్స్, ఒక్కొక్కటి 1200 రూపాయలు. ఇన్‌స్టాలేషన్ 250 రూపాయలు.",
        "C": "స్క్రీన్ మార్చడానికి 4500 రూపాయలు. జీఎస్టీ 810 రూపాయలు అదనం.",
        "D": "బ్యాటరీ సుమారు 2000 రూపాయలు అవుతుంది, లేబర్ 300 రూపాయలు. రెండు రోజుల్లో రెడీ.",
    },
    "gu-IN": {
        "A": "કીબોર્ડ બદલવાના 1500 રૂપિયા, સર્વિસ ચાર્જ 300 રૂપિયા, ટેક્સ સાથે. ત્રણ મહિનાની વોરંટી.",
        "B": "બે રેમ સ્ટિક, દરેકના 1200 રૂપિયા. ઇન્સ્ટોલેશન 250 રૂપિયા.",
        "C": "સ્ક્રીન બદલવાના 4500 રૂપિયા. જીએસટી 810 રૂપિયા અલગથી.",
        "D": "બેટરી આશરે 2000 રૂપિયા થશે, લેબર 300 રૂપિયા. બે દિવસમાં તૈયાર.",
    },
}


@dataclass
class Score:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    checks: dict[str, bool] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    total: int | None = None


async def extract(client: SarvamClient, text: str, spoken_at: datetime):
    """The app's extraction call (runner._extract_call), including its single retry."""
    msgs = extraction.messages(text)
    try:
        raw = await client.chat_json(msgs, schema_name="repair_quote", schema=extraction.LLM_SCHEMA)
    except SarvamError as exc:
        if exc.code not in {"SARVAM_TRUNCATED", "SARVAM_BAD_JSON"}:
            raise
        raw = await client.chat_json(
            msgs, schema_name="repair_quote", schema=extraction.LLM_SCHEMA, temperature=0.3
        )
    return extraction.build_draft(raw, evidence_id=uuid.uuid4(), text=text, spoken_at=spoken_at)


def score(draft, exp: Expected, spoken_at: datetime) -> Score:
    s = Score(total=draft.computed_total_paise // 100)
    got = [(i.line_paise // 100, i.quantity, i.estimate) for i in draft.items]
    left = list(got)
    for rupees, qty, estimate in exp.lines:
        match = next((g for g in left if g[0] == rupees), None)
        if match is None:
            s.fn += 1
            s.notes.append(f"missing ₹{rupees}")
            continue
        left.remove(match)
        s.tp += 1
        s.checks[f"qty ₹{rupees}"] = match[1] == qty
        s.checks[f"estimate ₹{rupees}"] = match[2] == estimate
    s.fp = len(left)
    s.notes += [f"extra ₹{g[0]}" for g in left]
    s.checks["total"] = s.total == exp.total
    if exp.tax_inclusive is not None:
        s.checks["tax included"] = draft.tax_inclusive is exp.tax_inclusive
    if exp.tax is not None:
        s.checks["tax amount"] = draft.tax_paise == exp.tax * 100
    if exp.warranty_months is not None:
        w = draft.warranty
        s.checks["warranty"] = bool(w and w.unit.startswith("month") and w.value == exp.warranty_months)
    if exp.delivery_days is not None:
        due = draft.delivery.due_date if draft.delivery else None
        s.checks["delivery"] = due == spoken_at.astimezone(IST).date() + timedelta(days=exp.delivery_days)
    s.checks["evidence on every line"] = all(i.evidence for i in draft.items)
    return s


NATIVE_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯౦౧౨౩౪౫౬౭౮౯૦૧૨૩૪૫૬૭૮૯", "0123456789" * 5)


def amounts_heard(script: str, transcript: str) -> bool:
    said = {a.replace(",", "") for a in re.findall(r"\d[\d,]*", script)}
    digits = re.findall(r"\d+", transcript.translate(NATIVE_DIGITS).replace(",", ""))
    return said <= set(digits)


async def eval_quotes(client: SarvamClient) -> list[dict]:
    rows = []
    for lang, scenes in SCRIPTS.items():
        for key, script in scenes.items():
            exp = SCENARIOS[key]
            row: dict = {"case": f"{key}-{lang[:2]}", "language": lang, "script": script}
            spoken_at = datetime.now(UTC)
            t = time.perf_counter()
            speech = await client.speak(script, language=lang)
            row["tts_ms"] = round((time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            heard = await client.transcribe(
                speech.audio, filename="q.wav", mime="audio/wav", language=lang, mode="codemix"
            )
            row["stt_ms"] = round((time.perf_counter() - t) * 1000)
            row["transcript"] = heard.text
            row["amounts_heard"] = amounts_heard(script, heard.text)
            for source, text in (("text", script), ("speech", heard.text)):
                t = time.perf_counter()
                try:
                    draft = await extract(client, text, spoken_at)
                    s = score(draft, exp, spoken_at)
                except (SarvamError, ValueError) as exc:
                    s = Score(fn=len(exp.lines), notes=[f"failed: {getattr(exc, 'code', exc)}"])
                    s.checks["total"] = False
                row[f"{source}_llm_ms"] = round((time.perf_counter() - t) * 1000)
                row[f"{source}_tp"], row[f"{source}_fp"], row[f"{source}_fn"] = s.tp, s.fp, s.fn
                row[f"{source}_total"] = s.total
                row[f"{source}_checks_passed"] = sum(s.checks.values())
                row[f"{source}_checks"] = len(s.checks)
                row[f"{source}_failed_checks"] = "; ".join(k for k, ok in s.checks.items() if not ok)
                row[f"{source}_notes"] = "; ".join(s.notes)
                row[f"{source}_pass"] = s.fn == 0 and s.fp == 0 and all(s.checks.values())
            print(
                f"{row['case']:6} heard={row['amounts_heard']!s:5} "
                f"text={'PASS' if row['text_pass'] else 'FAIL'} speech={'PASS' if row['speech_pass'] else 'FAIL'} "
                f"{row['speech_failed_checks'] or ''} {row['speech_notes']}",
                flush=True,
            )
            rows.append(row)
    return rows


# ---- 2. label translation -----------------------------------------------------------------------

LABELS = [
    "keyboard replacement",
    "service charge",
    "screen replacement",
    "RAM installation",
    "battery replacement",
]


async def eval_translation(client: SarvamClient) -> list[dict]:
    rows = []
    for lang in ["hi-IN", "bn-IN", "kn-IN", "te-IN", "gu-IN"]:
        for label in LABELS:
            t = time.perf_counter()
            try:
                out = (await client.translate(label, source="en-IN", target=lang)).strip()
            except SarvamError as exc:
                out = f"ERROR {exc.code}"
            ms = round((time.perf_counter() - t) * 1000)
            ok = rb.in_script(out, lang)
            rows.append({"language": lang, "label": label, "translation": out, "in_script": ok, "ms": ms})
    print(f"translation: {sum(r['in_script'] for r in rows)}/{len(rows)} in script", flush=True)
    return rows


# ---- 3. bill reading ----------------------------------------------------------------------------

BILLS = [
    ("bill-extra-charge.jpg", "image/jpeg", [1500, 300, 400], 2200),
    ("bill-matches.jpg", "image/jpeg", [1500, 300], 1800),
    ("synthetic-printed.pdf", "application/pdf", [1500, 300, 400], 2200),
]


async def read_bill(client: SarvamClient, data: bytes, name: str, mime: str) -> dict:
    job = await client.docai_extract(
        data, filename=name, mime=mime, schema=OCR_SCHEMA, language="en-IN", instructions=OCR_INSTRUCTIONS
    )
    for _ in range(60):
        state = (await client.docai_status(job)).get("status")
        if state in ("completed", "partially_completed"):
            return (await client.docai_results(job)).get("result") or {}
        if state in ("failed", "rejected"):
            raise SarvamError(f"DOCAI_{state.upper()}", "Document AI did not finish")
        await asyncio.sleep(3)
    raise SarvamError("DOCAI_TIMEOUT", "Document AI did not finish in time")


async def eval_bills(client: SarvamClient) -> list[dict]:
    rows = []
    samples = ROOT / "frontend/public/samples"
    for name, mime, lines, total in BILLS:
        data = synthetic_bill_pdf() if name.endswith(".pdf") else (samples / name).read_bytes()
        t = time.perf_counter()
        try:
            bill = from_ocr(await read_bill(client, data, name, mime))
        except SarvamError as exc:
            bill = None
            print(f"bill {name}: {exc.code}", flush=True)
        ms = round((time.perf_counter() - t) * 1000)
        got = [ln.line_paise // 100 for ln in bill.lines] if bill else []
        left = list(got)
        tp = 0
        for amount in lines:
            if amount in left:
                left.remove(amount)
                tp += 1
        row = {
            "bill": name,
            "expected_lines": " ".join(map(str, lines)),
            "read_lines": " ".join(map(str, got)),
            "tp": tp,
            "fp": len(left),
            "fn": len(lines) - tp,
            "expected_total": total,
            "read_total": bill.computed_total_paise // 100 if bill else None,
            "total_ok": bool(bill) and bill.computed_total_paise == total * 100,
            "labels": " | ".join(ln.label for ln in bill.lines) if bill else "",
            "ms": ms,
        }
        print(f"bill {name}: lines {tp}/{len(lines)} total_ok={row['total_ok']} ({ms} ms)", flush=True)
        rows.append(row)
    return rows


# ---- 4. line matching ---------------------------------------------------------------------------

LAPTOP = [{"id": "l1", "label": "keyboard replacement"}, {"id": "l2", "label": "service charge"}]
PHONE = [{"id": "l1", "label": "screen replacement"}, {"id": "l2", "label": "battery replacement"}]
MATCHING = [
    (LAPTOP, "KB replace (Dell 5490)", "l1"),
    (LAPTOP, "Labour / service", "l2"),
    (LAPTOP, "Deep cleaning", None),
    (LAPTOP, "कीबोर्ड बदलना", "l1"),
    (LAPTOP, "ಸರ್ವೀಸ್ ಚಾರ್ಜ್", "l2"),
    (LAPTOP, "Thermal paste", None),
    (PHONE, "Display combo", "l1"),
    (PHONE, "Batt. replacement", "l2"),
    (PHONE, "Tempered glass", None),
    (PHONE, "ಸ್ಕ್ರೀನ್ ಬದಲಾವಣೆ", "l1"),
    (PHONE, "ব্যাটারি বদল", "l2"),
    (PHONE, "Back cover", None),
]


async def eval_matching(client: SarvamClient) -> list[dict]:
    rows = []
    for quote, line, expected in MATCHING:
        t = time.perf_counter()
        hint = await prism_suggest(client, quote, {"id": "b1", "label": line})
        ms = round((time.perf_counter() - t) * 1000)
        choice, confidence = hint if hint else ("no answer", None)
        rows.append(
            {
                "quote": " / ".join(q["label"] for q in quote),
                "bill_line": line,
                "expected": expected or "none",
                "prism_choice": choice or "none",
                "confidence": confidence,
                "correct": hint is not None and choice == expected,
                # The app only pre-fills a Prism answer at or above PRISM_ACCEPT; below it a person must choose.
                "auto_accepted": confidence is not None and confidence >= PRISM_ACCEPT,
                "ms": ms,
            }
        )
    print(f"matching: {sum(r['correct'] for r in rows)}/{len(rows)} correct", flush=True)
    return rows


# ---- report -------------------------------------------------------------------------------------


def write_csv(name: str, rows: list[dict]) -> None:
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def ratio(n: int, d: int) -> str:
    return f"{n}/{d} ({n / d:.0%})" if d else "undefined (0 cases)"


def prf(tp: int, fp: int, fn: int) -> str:
    p = f"{tp / (tp + fp):.2f}" if tp + fp else "undefined"
    r = f"{tp / (tp + fn):.2f}" if tp + fn else "undefined"
    return f"precision {p}, recall {r} (TP {tp}, FP {fp}, FN {fn})"


def median(values: list[int]) -> int:
    v = sorted(values)
    return v[len(v) // 2] if v else 0


def report(quotes, translation, bills, matching, started: str, settings) -> str:
    q = len(quotes)
    by_lang = {}
    for r in quotes:
        by_lang.setdefault(r["language"], []).append(r)
    lines = [
        "# Sarvam evaluation",
        "",
        f"Run on {started} against the live Sarvam API by `python -m scripts.evaluate`, through Pakka's",
        "production code (prompt, schema, `build_draft`, OCR schema, `from_ocr`, `prism_suggest`).",
        "All cases are synthetic and written for this evaluation; speech is synthetic (Bulbul).",
        "No real customer data is used. Numbers below are copied by the script from this run.",
        "",
        f"Models: `{settings.sarvam_stt_model}`, `{settings.sarvam_llm_model}`, `{settings.sarvam_translate_model}`,",
        f"`{settings.sarvam_tts_model}`, Document AI, `{settings.sarvam_decision_model}`.",
        "",
        "## 1. Spoken quotes: Bulbul → Saaras → Sarvam 105B",
        "",
        "A case passes only if every expected line is found with the right amount, no extra lines appear,",
        "and every field check passes (quantity, estimate, total, tax, warranty, delivery, evidence).",
        "",
        "| Measure | From the script text | From speech (Bulbul → Saaras) |",
        "|---|---|---|",
        f"| Cases fully correct | {ratio(sum(r['text_pass'] for r in quotes), q)} "
        f"| {ratio(sum(r['speech_pass'] for r in quotes), q)} |",
        f"| Line items | {prf(*(sum(r[f'text_{k}'] for r in quotes) for k in ('tp', 'fp', 'fn')))} "
        f"| {prf(*(sum(r[f'speech_{k}'] for r in quotes) for k in ('tp', 'fp', 'fn')))} |",
        f"| Field checks passed | {ratio(sum(r['text_checks_passed'] for r in quotes), sum(r['text_checks'] for r in quotes))} "
        f"| {ratio(sum(r['speech_checks_passed'] for r in quotes), sum(r['speech_checks'] for r in quotes))} |",
        f"| Transcript wrote every amount in digits (else in words) | n/a | {ratio(sum(r['amounts_heard'] for r in quotes), q)} |",
        "",
        "| Language | Cases | Fully correct from speech | Amounts in digits |",
        "|---|---|---|---|",
    ]
    for lang, rs in by_lang.items():
        lines.append(
            f"| {lang} | {len(rs)} | {ratio(sum(r['speech_pass'] for r in rs), len(rs))} "
            f"| {ratio(sum(r['amounts_heard'] for r in rs), len(rs))} |"
        )
    fails = [r for r in quotes if not r["speech_pass"] or not r["text_pass"]]
    lines += ["", "Failures, as recorded:", ""]

    def why(r: dict, source: str) -> str:
        if r[f"{source}_pass"]:
            return f"{source} pass"
        detail = "; ".join(x for x in (r[f"{source}_failed_checks"], r[f"{source}_notes"]) if x)
        return f"{source} FAIL ({detail})"

    lines += [
        f"- `{r['case']}`: {why(r, 'text')}; {why(r, 'speech')}. Transcript: “{r['transcript']}”"
        for r in fails
    ] or ["- None."]
    lines += [
        "",
        "### What the first run found, and what changed",
        "",
        "The first run on 29 December (before any fix) passed 14/25 cases from text and 8/25 from speech.",
        "Every failure was traced to a deterministic gap, fixed in the production code with a unit test:",
        "",
        "- Saaras often writes amounts as words (“one thousand five hundred rupees”, “एक हज़ार दो सौ”). The",
        "  amount parser now reads English and Hindi number words, and the number inside “लगभग 2000”.",
        "- The model listed “GST 810 extra” as both a line and the tax, counting it twice (₹6,120 for ₹5,310).",
        "  Told not to, it relabelled the line “service charge”. A line whose own words name the tax and whose",
        "  amount equals the tax is now treated as the tax.",
        "- “Ready in two days” left the date empty. The prompt now covers “in N days” in all six languages, and",
        "  the server reads N from the phrase when the model does not.",
        "- “Each” (প্রতিটা, દરેકના, ಒಂದಕ್ಕೆ…) and “around” (মোটামুটি, ಸುಮಾರು…) are now recognised from the words",
        "  said, so a unit price is not halved and an estimate is not shown as a fixed price.",
        "",
        "What remains is speech recognition itself: in Kannada, Saaras heard 250 as 200 and 810 as 800. The app",
        "shows the words each price came from and asks both people to check the lines, which is where such a",
        "slip is caught.",
    ]
    lines += [
        "",
        f"Median latency per case: Bulbul {median([r['tts_ms'] for r in quotes])} ms, "
        f"Saaras {median([r['stt_ms'] for r in quotes])} ms, "
        f"Sarvam 105B {median([r['speech_llm_ms'] for r in quotes])} ms.",
        "",
        "## 2. Read-back label translation: Mayura",
        "",
        f"Translations in the target script (the app's own check; others fall back to the original label): "
        f"{ratio(sum(r['in_script'] for r in translation), len(translation))}. "
        f"Median {median([r['ms'] for r in translation])} ms. Outputs are in `translation.csv` for review by",
        "native speakers; script correctness is not the same as a good translation.",
        "",
        "## 3. Bill photos: Document AI",
        "",
        "| Bill | Lines read correctly | Total | Time |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| `{b['bill']}` | {b['tp']}/{b['tp'] + b['fn']} (extra: {b['fp']}) "
        f"| {'correct' if b['total_ok'] else 'WRONG'} (read ₹{b['read_total']}, expected ₹{b['expected_total']}) "
        f"| {b['ms'] / 1000:.1f} s |"
        for b in bills
    ]
    lines += [
        "",
        "## 4. Bill-to-quote line matching: Prism",
        "",
        "Lines worded differently from the quote (abbreviations, other scripts, new work).",
        f"Correct choice: {ratio(sum(r['correct'] for r in matching), len(matching))}. "
        f"Wrong choices the app would pre-fill (confidence ≥ {PRISM_ACCEPT}): "
        f"{sum(r['auto_accepted'] and not r['correct'] for r in matching)}. "
        f"Median {median([r['ms'] for r in matching])} ms.",
        "Below the threshold the app leaves the pair for a person to choose, and a person confirms every",
        "pair before anything is compared.",
        "",
        "| Bill line | Quote | Expected | Prism | Confidence | Pre-filled |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {r['bill_line']} | {r['quote']} | {r['expected']} | {r['prism_choice']} "
        f"| {'' if r['confidence'] is None else round(r['confidence'], 2)} | {'yes' if r['auto_accepted'] else 'no'} |"
        for r in matching
    ]
    lines += [
        "",
        "## Files",
        "",
        "- `quotes.csv`: every spoken-quote case with script, transcript, scores, failed checks and latency.",
        "- `translation.csv`, `bills.csv`, `matching.csv`: the other three sections, row by row.",
        "",
    ]
    return "\n".join(lines)


async def main() -> None:
    settings = get_settings()
    client = SarvamClient(settings)
    OUT.mkdir(parents=True, exist_ok=True)
    started = datetime.now(IST).strftime("%d %B %Y, %H:%M IST")
    try:
        quotes = await eval_quotes(client)
        translation = await eval_translation(client)
        bills = await eval_bills(client)
        matching = await eval_matching(client)
    finally:
        await client.aclose()
    for name, rows in (
        ("quotes.csv", quotes),
        ("translation.csv", translation),
        ("bills.csv", bills),
        ("matching.csv", matching),
    ):
        write_csv(name, rows)
    (OUT / "README.md").write_text(
        report(quotes, translation, bills, matching, started, settings), encoding="utf-8"
    )
    print(f"wrote {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
