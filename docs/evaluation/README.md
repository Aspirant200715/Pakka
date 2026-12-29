# Sarvam evaluation

Run on 29 December 2026, 14:02 IST against the live Sarvam API by `python -m scripts.evaluate`, through Pakka's
production code (prompt, schema, `build_draft`, OCR schema, `from_ocr`, `prism_suggest`).
All cases are synthetic and written for this evaluation; speech is synthetic (Bulbul).
No real customer data is used. Numbers below are copied by the script from this run.

Models: `saaras:v4`, `sarvam-105b`, `mayura:v1`,
`bulbul:v4-flash`, Document AI, `sarvam-prism`.

## 1. Spoken quotes: Bulbul → Saaras → Sarvam 105B

A case passes only if every expected line is found with the right amount, no extra lines appear,
and every field check passes (quantity, estimate, total, tax, warranty, delivery, evidence).

| Measure | From the script text | From speech (Bulbul → Saaras) |
|---|---|---|
| Cases fully correct | 25/25 (100%) | 23/25 (92%) |
| Line items | precision 1.00, recall 1.00 (TP 44, FP 0, FN 0) | precision 0.98, recall 0.98 (TP 43, FP 1, FN 1) |
| Field checks passed | 170/170 (100%) | 165/168 (98%) |
| Transcript wrote every amount in digits (else in words) | n/a | 17/25 (68%) |

| Language | Cases | Fully correct from speech | Amounts in digits |
|---|---|---|---|
| en-IN | 4 | 4/4 (100%) | 2/4 (50%) |
| hi-IN | 5 | 5/5 (100%) | 2/5 (40%) |
| bn-IN | 4 | 4/4 (100%) | 4/4 (100%) |
| kn-IN | 4 | 2/4 (50%) | 2/4 (50%) |
| te-IN | 4 | 4/4 (100%) | 3/4 (75%) |
| gu-IN | 4 | 4/4 (100%) | 4/4 (100%) |

Failures, as recorded:

- `B-kn`: text pass; speech FAIL (total; missing ₹250; extra ₹200). Transcript: “2 RAM stick, 1-ಕ್ಕೆ ₹1200, installation ₹200.”
- `C-kn`: text pass; speech FAIL (total; tax amount). Transcript: “screen ಬದಲಾವಣೆಗೆ 4500 ರೂಪಾಯಿ, GST 800 ರೂಪಾಯಿ ಬೇರೆ.”

### What the first run found, and what changed

The first run on 29 December (before any fix) passed 14/25 cases from text and 8/25 from speech.
Every failure was traced to a deterministic gap, fixed in the production code with a unit test:

- Saaras often writes amounts as words (“one thousand five hundred rupees”, “एक हज़ार दो सौ”). The
  amount parser now reads English and Hindi number words, and the number inside “लगभग 2000”.
- The model listed “GST 810 extra” as both a line and the tax, counting it twice (₹6,120 for ₹5,310).
  Told not to, it relabelled the line “service charge”. A line whose own words name the tax and whose
  amount equals the tax is now treated as the tax.
- “Ready in two days” left the date empty. The prompt now covers “in N days” in all six languages, and
  the server reads N from the phrase when the model does not.
- “Each” (প্রতিটা, દરેકના, ಒಂದಕ್ಕೆ…) and “around” (মোটামুটি, ಸುಮಾರು…) are now recognised from the words
  said, so a unit price is not halved and an estimate is not shown as a fixed price.

What remains is speech recognition itself: in Kannada, Saaras heard 250 as 200 and 810 as 800. The app
shows the words each price came from and asks both people to check the lines, which is where such a
slip is caught.

Median latency per case: Bulbul 762 ms, Saaras 358 ms, Sarvam 105B 1061 ms.

## 2. Read-back label translation: Mayura

Translations in the target script (the app's own check; others fall back to the original label): 25/25 (100%). Median 570 ms. Outputs are in `translation.csv` for review by
native speakers; script correctness is not the same as a good translation.

## 3. Bill photos: Document AI

| Bill | Lines read correctly | Total | Time |
|---|---|---|---|
| `bill-extra-charge.jpg` | 3/3 (extra: 0) | correct (read ₹2200, expected ₹2200) | 3.4 s |
| `bill-matches.jpg` | 2/2 (extra: 0) | correct (read ₹1800, expected ₹1800) | 3.4 s |
| `synthetic-printed.pdf` | 3/3 (extra: 0) | correct (read ₹2200, expected ₹2200) | 3.3 s |

## 4. Bill-to-quote line matching: Prism

Lines worded differently from the quote (abbreviations, other scripts, new work).
Correct choice: 10/12 (83%). Wrong choices the app would pre-fill (confidence ≥ 0.9): 0. Median 67 ms.
Below the threshold the app leaves the pair for a person to choose, and a person confirms every
pair before anything is compared.

| Bill line | Quote | Expected | Prism | Confidence | Pre-filled |
|---|---|---|---|---|---|
| KB replace (Dell 5490) | keyboard replacement / service charge | l1 | l1 | 0.97 | yes |
| Labour / service | keyboard replacement / service charge | l2 | l2 | 0.95 | yes |
| Deep cleaning | keyboard replacement / service charge | none | none | 0.68 | no |
| कीबोर्ड बदलना | keyboard replacement / service charge | l1 | l1 | 0.96 | yes |
| ಸರ್ವೀಸ್ ಚಾರ್ಜ್ | keyboard replacement / service charge | l2 | l2 | 0.95 | yes |
| Thermal paste | keyboard replacement / service charge | none | none | 0.89 | no |
| Display combo | screen replacement / battery replacement | l1 | l1 | 0.57 | no |
| Batt. replacement | screen replacement / battery replacement | l2 | l2 | 0.94 | yes |
| Tempered glass | screen replacement / battery replacement | none | l1 | 0.55 | no |
| ಸ್ಕ್ರೀನ್ ಬದಲಾವಣೆ | screen replacement / battery replacement | l1 | l1 | 0.97 | yes |
| ব্যাটারি বদল | screen replacement / battery replacement | l2 | l2 | 0.95 | yes |
| Back cover | screen replacement / battery replacement | none | l1 | 0.47 | no |

## Files

- `quotes.csv`: every spoken-quote case with script, transcript, scores, failed checks and latency.
- `translation.csv`, `bills.csv`, `matching.csv`: the other three sections, row by row.
