# Testing

Back to the [README](../README.md). The Sarvam evaluation is in [evaluation/README.md](evaluation/README.md).


Results below are copied from real runs on 29 December 2026. The live flow ran against production after receipts shipped.

| Suite | What it covers | Result |
|---|---|---|
| Backend unit and integration tests (real PostgreSQL) | State machine, digests, frozen-version trigger, idempotency, permissions, rate limits, realtime events, compare logic, error handling | **264 passed** |
| Frontend unit tests (Vitest) | Line suggestions (including Indian-language names), bill-to-quote matching defaults | **18 passed** |
| Browser security and tour tests (Playwright) | Production CSP without violations, text never rendered as HTML, expired sessions, tour shown once | **6 passed** |
| Two-browser voice test against production | Fake microphone, Bengali and Kannada, both confirm the same version | **Passed** |
| Sample bill flows against production | Extra-charge bill and matching bill, end to end in the browser | **Both passed** |
| Live API flow against production (real Sarvam calls) | Full journey through every Sarvam model | **Passed**, output below |
| [Sarvam evaluation](evaluation/README.md) (real Sarvam calls, synthetic labelled cases) | 25 spoken quotes in six languages through Bulbul, Saaras and Sarvam 105B; 25 Mayura label translations; 3 bills through Document AI; 12 Prism line matches | Quotes fully correct: **25/25** from text, **23/25** from speech (both misses are Saaras mishearing a Kannada amount). Translations in script **25/25**. Bills **3/3** with every line and total right. Prism **10/12** correct, **0** wrong answers pre-filled |

### Live API flow on production (verbatim)

```text
[   8.5s] transaction created (customer, Bengali)
[  11.5s] Sarvam 105B draft: [('keyboard replacement', 150000), ('service charge', 30000)] total 180000
[  11.7s] version 1 frozen 61ac0290dc1a
[  12.0s] technician joined (Kannada)
[  15.5s] teach-back: Bulbul asked “এই মেরামতের জন্য আপনি মোট কত টাকা দিতে রাজি হয়েছেন?”; typed ₹2,200 -> CONFLICT
[  16.3s] teach-back: spoken Bengali answer, Saaras heard 'আমরা মোট ₹1800 ঠিক করেছি।' -> PASSED
[  19.5s] bn-IN read-back (811484 B audio) -> PARTIALLY_CONFIRMED
[  23.9s] kn-IN read-back (733108 B audio) -> CONFIRMED
[  33.1s] Document AI bill: [('Keyboard replacement', 150000), ('Service charge', 30000), ('Deep cleaning', 40000)] total 220000
[  33.9s] mapping: b1->l1 (exact 1.0), b2->l2 (exact 1.0), b3->None (prism 0.701, review)
[  34.0s] compare v1: ['MATCHED', 'MATCHED', 'EXTRA'] delta 40000
[  39.4s] version 2 CONFIRMED
[  39.7s] compare v2: ['MATCHED', 'MATCHED', 'MATCHED'] resolved=True
[  39.9s] verification 5/5 RESOLVED
[  40.4s] receipt bill_matched v2, public check -> VALID ['issued_on', 'kind', 'scope', 'status', 'version_digest_prefix', 'version_no']
[  40.7s] deleted; both tokens now rejected
[  40.9s] receipt after deletion -> REVOKED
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

