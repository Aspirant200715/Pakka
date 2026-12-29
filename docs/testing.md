# Testing

Back to the [README](../README.md). The Sarvam evaluation is in [evaluation/README.md](evaluation/README.md).


Results below are copied from real runs on 29 December 2026, against the current production build (teach-back, receipts, the live-testing fixes and the network retries included).

| Suite | What it covers | Result |
|---|---|---|
| Backend unit and integration tests (real PostgreSQL) | State machine, digests, frozen-version trigger, idempotency, permissions, rate limits, realtime events, compare logic, error handling | **275 passed** |
| Frontend unit tests (Vitest) | Line suggestions (including Indian-language names), bill-to-quote matching defaults, request retries | **22 passed** |
| Browser security and tour tests (Playwright) | Production CSP without violations, text never rendered as HTML, expired sessions, tour shown once | **6 passed** |
| Two-browser voice test against production | Fake microphone, Bengali and Kannada, both confirm the same version | **Passed** |
| Sample bill flows against production | Extra-charge bill and matching bill, end to end in the browser | **Both passed** |
| Live-testing fixes against production (one browser, two tabs) | “Ready by Friday” becomes a suggested date that the technician confirms with one tap; each tab keeps its own language across reloads; teach-back refuses ২২০০ and accepts ১৮০০; a revision keeps source words and shows what changed; the Bengali customer sees bill lines and changes in Bengali with the original beside them | **Passed** |
| Teach-back, receipt and story narration against production | Spoken answer through Saaras; receipt, QR check page and a wrong code; narration play, pause, language switch and stop on scroll | **Passed** |
| New inputs, not the samples (production, real Sarvam) | A Telugu mixer-repair quote spoken by Bulbul and a newly drawn bill from another shop: Saaras heard it, Sarvam 105B gave ₹1,200 + ₹650 + ₹200 = ₹2,050 with “in 3 days” as a suggested date and a 6-month warranty, Mayura and Bulbul read it back in Gujarati, teach-back refused “આશરે 2050” and accepted “કુલ 2050 રૂપિયા”, Document AI read all four bill lines (₹2,200), a reused invite was refused (401), the extra ₹150 carbon brush was found, bill lines came back in Gujarati | **Passed** (found and fixed: two bill lines claiming one item were not always flagged) |
| Page sweep against production | Every page in six languages, light and dark, phone and desktop: no page errors, failed requests, CSP violations or sideways scrolling; all sample, story and image files load | **94 pages, 37 files, no problems** |
| Live API flow against production (real Sarvam calls) | Full journey through every Sarvam model | **Passed**, output below |
| [Sarvam evaluation](evaluation/README.md) (real Sarvam calls, synthetic labelled cases) | 25 spoken quotes in six languages through Bulbul, Saaras and Sarvam 105B; 25 Mayura label translations; 3 bills through Document AI; 12 Prism line matches | Quotes fully correct: **25/25** from text, **23/25** from speech (both misses are Saaras mishearing a Kannada amount). Translations in script **25/25**. Bills **3/3** with every line and total right. Prism **10/12** correct, **0** wrong answers pre-filled |

### Live API flow on production (verbatim)

```text
[   0.3s] transaction created (customer, Bengali)
[   3.1s] Sarvam 105B draft: [('keyboard replacement', 150000), ('service charge', 30000)] total 180000
[   3.3s] delivery date 2026-12-30 confirmed by the technician
[   3.4s] version 1 frozen 61ac0290dc1a
[   3.8s] technician joined (Kannada)
[   7.5s] teach-back: Bulbul asked “এই মেরামতের জন্য আপনি মোট কত টাকা দিতে রাজি হয়েছেন?”; typed ₹2,200 -> CONFLICT
[   8.3s] teach-back: spoken Bengali answer, Saaras heard 'আমরা মোট ₹1800 ঠিক করেছি।' -> PASSED
[  11.2s] bn-IN read-back (815012 B audio) -> PARTIALLY_CONFIRMED
[  16.2s] kn-IN read-back (705964 B audio) -> CONFIRMED
[  21.2s] Document AI bill: [('Keyboard replacement', 150000), ('Service charge', 30000), ('Deep cleaning', 40000)] total 220000
[  21.7s] mapping: b1->l1 (exact 1.0), b2->l2 (exact 1.0), b3->None (prism 0.679, review)
[  21.8s] compare v1: ['MATCHED', 'MATCHED', 'EXTRA'] delta 40000
[  27.3s] version 2 CONFIRMED
[  27.5s] version 1 receipt after version 2: VALID, superseded=True
[  27.7s] compare v2: ['MATCHED', 'MATCHED', 'MATCHED'] resolved=True
[  27.9s] verification 5/5 RESOLVED
[  28.2s] receipt bill_matched v2, public check -> VALID ['issued_on', 'kind', 'scope', 'status', 'superseded', 'version_digest_prefix', 'version_no']
[  28.4s] deleted; both tokens now rejected
[  28.5s] receipt after deletion -> REVOKED
LIVE FLOW PASSED
```

Amounts are in paise. Script: [`backend/scripts/live_flow.py`](../backend/scripts/live_flow.py).


### Run the tests yourself

```bash
# Backend (needs PostgreSQL; see "Run it locally")
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://pakka:pakka@localhost:5432/pakka_test python -m pytest -q

# Frontend
cd frontend
npx tsc -b && npm run lint && npx vitest run && npm run build
npx playwright test e2e/security.spec.ts e2e/tour.spec.ts

# Full journey against a running API, with real Sarvam calls
cd backend && python scripts/live_flow.py http://localhost:8000

# Sarvam evaluation: labelled cases through the production code, writes docs/evaluation/
cd backend && python -m scripts.evaluate
```

Tests always run against real PostgreSQL, never SQLite.


---

