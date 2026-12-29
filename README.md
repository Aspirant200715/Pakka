<div align="center">

<img src="frontend/public/favicon.svg" alt="" width="64" height="64" />

# Pakka

**The price you heard. The price you pay.**

A spoken repair quote, read back to both people in their own language, confirmed by both on their own phones,
and checked against the final bill.

[![Live app](https://img.shields.io/badge/Live_app-pakka--sarvam.vercel.app-f45d48?style=for-the-badge)](https://pakka-sarvam.vercel.app)
[![CI](https://img.shields.io/github/actions/workflow/status/Aspirant200715/Pakka/ci.yml?branch=main&style=for-the-badge&label=CI)](https://github.com/Aspirant200715/Pakka/actions/workflows/ci.yml)
[![Built with Sarvam AI](https://img.shields.io/badge/Built_with-Sarvam_AI-111111?style=for-the-badge)](https://www.sarvam.ai)

**[Open the app](https://pakka-sarvam.vercel.app)** ·
**[Watch the demo](#demo-video)** ·
**[Try it with samples](#try-it-in-two-minutes)** ·
**[How it works](#how-it-works)** ·
**[See it in action](#see-it-in-action)** ·
**[Architecture](#architecture)** ·
**[Sarvam evaluation](docs/evaluation/README.md)**

Built by **Soham Gangopadhyay** for the **Sarvam year-end hackathon** (December 2026).

</div>

<br />

<p align="center">
  <img src="docs/screenshots/landing-desktop.png" alt="Pakka home page: a technician and a customer on either side of a phone recording a quote, with the Bengali line 'keyboard replacement ₹1,500' above it" width="900" />
</p>

---

## Demo video

<!-- DEMO VIDEO: replace this block with the final video link or an embedded thumbnail, e.g.
[![Pakka demo](docs/screenshots/demo-thumbnail.png)](https://youtu.be/VIDEO_ID)
-->

> **Coming soon.** A short video of the whole journey: a technician speaks a quote, the customer hears it in
> their own language, both confirm, and the final bill is checked against what was agreed.

---

## The problem

Across India, most repair work is agreed by voice. A technician at a laptop counter, a plumber at the door or a
mechanic at the garage says a price out loud. Nothing is written down, and often the two people do not share a
first language. The trouble starts later, when the bill arrives.

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>🗣️ The quote is only spoken</h3>
      “Keyboard ₹1,500, service ₹300, ready by Friday.” Once said, it exists only in two memories. There is
      nothing either side can point to later.
    </td>
    <td width="33%" valign="top">
      <h3>🌐 Two people, two languages</h3>
      The technician speaks Kannada, the customer reads Bengali. Each one nods, and each one may have understood a
      different price, scope or warranty.
    </td>
    <td width="33%" valign="top">
      <h3>🧾 The bill comes later</h3>
      The final bill says ₹2,200 with a “deep cleaning” line nobody remembers agreeing to. Now it is one memory
      against another, and someone loses trust, money or a customer.
    </td>
  </tr>
</table>

**Meet Meera and Ravi.** Meera drops her laptop at Ravi's shop in Jayanagar. Ravi quotes ₹1,500 for a keyboard
and ₹300 for service, in Kannada. Meera, who is more comfortable in Bengali, agrees. Three days later the bill
says ₹2,200. Neither of them is lying; there was simply no shared record of what was agreed.

Pakka gives them that record, in both languages, with both people's confirmation on the exact same version.

<p align="center">
  <img src="docs/gifs/problem.gif" alt="The home page tells the problem in four scenes: Ravi quotes in Kannada and Meera agrees in Bengali with nothing on paper; three days later a ₹2,200 bill arrives; both remember differently; with Pakka the bill is checked against the confirmed quote and the extra ₹400 is flagged" width="760" /><br />
  The home page tells this story in four short scenes. Captions follow the page language, and an optional voice
  (off by default) narrates each scene in that language with Sarvam Bulbul. It plays only while on screen, can be
  paused or stepped through, and stays still for people who turn off motion.
</p>

---

## How it works

```mermaid
flowchart LR
    A["🎙️ Record<br/>Ravi speaks the quote"] --> B["🔍 Check<br/>every line shows the words it came from"]
    B --> C["🔒 Freeze and share<br/>one link for the other person"]
    C --> D["🔊 Read back<br/>each person hears it in their language"]
    D --> T["🗣️ Say it back<br/>the customer says the total in their own words"]
    T --> E["✅ Both confirm<br/>the same frozen version"]
    E --> F["📷 Bill photo<br/>compared line by line"]
    F -->|matches| G["🟢 Pay with confidence"]
    G --> R["🧾 Signed receipt<br/>with a QR code anyone can check"]
    F -->|different| H["🟠 Ask about the change<br/>or update the quote together"]
```

| Step | What happens | What the person sees |
|---|---|---|
| **1. Record** | The technician taps the microphone and says each part and its price (up to 30 seconds). Typing works too. | A “What to say” card: each part and its price, whether tax is included, when it will be ready, any warranty. |
| **2. Check** | Speech becomes text, and text becomes priced lines. Every line is underlined in the transcript where it was heard. | Editable lines with their evidence. Anything unclear is flagged before it can be shared. |
| **3. Share** | The quote is frozen with a SHA-256 digest and a one-time invite link is created. | A link to send on WhatsApp or SMS. No app to install, no account. |
| **4. Read back** | Each person reads or listens to the quote in their own language. Amounts are inserted from the frozen quote, never retyped by a translator. | Six languages: English, हिन्दी, বাংলা, ಕನ್ನಡ, తెలుగు, ગુજરાતી. |
| **5. Say it back** | Before confirming, the customer is asked “What total did you agree to pay?” in their language (read aloud by Bulbul) and answers by voice or typing. The amount is checked against the frozen total; a wrong or vague answer is shown and asked again. | Confirm stays locked until the answer matches, or both go through the quote together after two misses (recorded as a manual review, not a pass). |
| **6. Confirm** | Each person confirms on their own phone. Confirmation is tied to the exact digest they saw. | “Confirmed by both”, with both faces and both languages. |
| **7. Bill check** | A photo of the final bill is read into lines and matched against the frozen quote. | Each line marked *Same as agreed*, *Changed*, *Not in the agreed quote* or *Agreed, but not on the bill*. |
| **8. Receipt** | Once both confirmed, either person can get a receipt: “quote confirmed by both”, or “bill matched” once the bill check is resolved. It is signed on the server (SHA-256 + HMAC-SHA256) and carries a QR code. | A printable receipt in their language (save as PDF from the browser). Scanning the QR opens a public check page that shows only status, scope, version, date and a digest prefix. |

---

## See it in action

Recorded on the live site.

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <img src="docs/gifs/record.gif" alt="The technician starts a quote, uses a sample recording, checks the extracted lines and creates a share link" width="300" /><br />
      <b>Record, check and share</b><br />
      A spoken quote becomes priced lines with their evidence, then a link for the customer.
    </td>
    <td width="50%" align="center" valign="top">
      <img src="docs/gifs/bill.gif" alt="The technician adds a bill photo, matches its lines and sees an extra ₹400 charge flagged" width="300" /><br />
      <b>Check the final bill</b><br />
      The bill photo is read and compared. The extra ₹400 line is flagged.
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/gifs/teachback.gif" alt="The customer is asked what total they agreed to, types ₹2,200 and sees that the agreed total is ₹1,800, then says the right amount aloud and Confirm unlocks" width="300" /><br />
      <b>Say it back</b><br />
      A typed ₹2,200 is caught as different from the agreed ₹1,800. The customer then says the total aloud
      (Saaras hears “₹1800”), it matches, and Confirm unlocks.
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/gifs/confirm.gif" alt="Two phones side by side: the customer opens the link, switches to Kannada and confirms; the technician confirms and both see Confirmed by both" width="612" /><br />
      <b>Two phones, two languages, one version</b><br />
      Left: the technician in English. Right: the customer switches to Kannada and confirms. Both screens update
      the moment the second person confirms.
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/gifs/home.gif" alt="The Pakka home page: the hero, then scrolling through the story of a quote" width="640" /><br />
      <b>The home page</b><br />
      The story of one repair, told as you scroll.
    </td>
  </tr>
</table>

---

## Screenshots

<table>
  <tr>
    <td width="33%" align="center"><img src="docs/screenshots/capture-what-to-say.png" alt="Record screen" /><br /><b>Record the quote</b><br />One big button and a short guide to what to say.</td>
    <td width="33%" align="center"><img src="docs/screenshots/tour-capture.png" alt="First-visit tour" /><br /><b>First-visit tour</b><br />Shown once per screen, replayable from the help button.</td>
    <td width="33%" align="center"><img src="docs/screenshots/draft-evidence.png" alt="Check the quote with evidence" /><br /><b>Every line has evidence</b><br />The words each price came from are underlined.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/share-link.png" alt="Share link" /><br /><b>Freeze and share</b><br />One link for the other person, no account needed.</td>
    <td align="center"><img src="docs/screenshots/confirmed-both.png" alt="Confirmed by both" /><br /><b>Confirmed by both</b><br />Same version, same digest, two languages.</td>
    <td align="center"><img src="docs/screenshots/bill-match-lines.png" alt="Match the lines" /><br /><b>Match the bill</b><br />Suggested pairs from exact names and Sarvam Prism.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/bill-result-extra.png" alt="The bill is different" /><br /><b>The bill is different</b><br />An extra ₹400 line is flagged as a question, not an accusation.</td>
    <td align="center"><img src="docs/screenshots/bill-result-matches.png" alt="The bill matches" /><br /><b>The bill matches</b><br />₹1,800 agreed, ₹1,800 billed.</td>
    <td align="center"><img src="docs/screenshots/landing-mobile-dark.png" alt="Home page in dark mode" /><br /><b>Dark mode</b><br />Follows the phone, or switch by hand.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/teachback-wrong.png" alt="Teach-back: a different amount" /><br /><b>Say it back: a different amount</b><br />The answer and the agreed total, side by side.</td>
    <td align="center"><img src="docs/screenshots/teachback-match.png" alt="Teach-back: that matches" /><br /><b>Say it back: that matches</b><br />Confirm unlocks only now.</td>
    <td></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/receipt.png" alt="A signed receipt with a QR code" /><br /><b>Signed receipt</b><br />Scope, lines, digest, check code and QR. Prints on its own.</td>
    <td align="center"><img src="docs/screenshots/receipt-check.png" alt="Public receipt check page" /><br /><b>Public check</b><br />What the QR opens: status only, no names or amounts.</td>
    <td></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/readback-kannada-desktop.png" alt="Read-back in Kannada on desktop, with the step list and both people in a side panel" width="900" /><br />
  <b>Read-back in Kannada on a laptop.</b> The customer's phone shows the quote in Kannada while the technician uses English. The side panel shows the five steps and who has confirmed.
</p>

<p align="center">
  <img src="docs/screenshots/start-desktop.png" alt="Start a quote on desktop" width="440" />
  <img src="docs/screenshots/landing-samples-desktop.png" alt="Samples section of the home page" width="440" /><br />
  <b>Start a quote</b> (left) and <b>the samples section</b> (right): six spoken quotes and two bill photos to test the full flow.
</p>

---

## Try it in two minutes

You do not need a real repair or a second person. The home page has samples you can use inside the app or
download.

1. Open **[pakka-sarvam.vercel.app](https://pakka-sarvam.vercel.app)** and tap **Start a quote**.
2. Choose **I am the technician**, agree, and on the record screen tap **Use a sample recording**.
3. Check the lines, tap **Freeze and share this quote**, then **Create link**.
4. Open the link in a second browser or a private window (that is the customer). Pick a language and listen.
5. On the customer side, answer “What total did you agree to pay?” (say or type ₹1,800), then confirm on both sides.
6. On the technician side, tap **Bill with an extra charge** or **Bill that matches**.

<details>
<summary><b>What is in the samples</b></summary>

| Sample | Content | Expected result |
|---|---|---|
| `quote-en.mp3`, `quote-hi.mp3`, `quote-bn.mp3`, `quote-kn.mp3`, `quote-te.mp3`, `quote-gu.mp3` | “Keyboard replacement ₹1,500, service charge ₹300, tax included, ready by Friday, three months warranty”, spoken in each language | Two lines, total ₹1,800, tax included, 3-month warranty |
| `bill-extra-charge.jpg` | Handwritten bill: keyboard ₹1,500, service ₹300, deep cleaning ₹400, total ₹2,200 | **The bill is different**: +₹400, one line not in the agreed quote |
| `bill-matches.jpg` | Handwritten bill: keyboard ₹1,500, service ₹300, total ₹1,800 | **The bill matches** |

All files are in [`frontend/public/samples`](frontend/public/samples). The voices are synthetic (Sarvam Bulbul)
and the bills are made up; no real person or shop is involved.

</details>

---

## How Sarvam powers it

Every AI step runs on Sarvam's APIs, called only from the server. The browser never sees the API key.

| Sarvam model | Used for | Where in the app | Guard rails |
|---|---|---|---|
| **Saaras v4** (speech to text) | Transcribing the spoken quote, including Hindi–English code-mixing; hearing the customer's spoken teach-back answer | Step 1, Record; Step 5, Say it back | Audio type is detected from the bytes, not the file name; 30-second limit |
| **Sarvam 105B** (chat, strict JSON schema) | Turning the transcript into priced lines, tax, delivery and warranty, each with the exact words it came from; pointing at the amount in a teach-back answer | Step 2, Check; Step 5, Say it back | Temperature 0, strict schema, evidence spans verified against the transcript, one retry on truncated output. Amounts are re-read by a deterministic parser (digits and English/Hindi number words); tax is never kept as a line; “each” and “around” are recognised from the words said in all six languages |
| **Mayura** (translation) | Translating line labels for the read-back | Step 4, Read back | Output must be in the target script; amounts and dates are inserted from the frozen quote, never translated |
| **Bulbul v4** (text to speech) | Reading the quote aloud in each person's language; asking the teach-back question; narrating the home page story in six languages | Step 4, Read back; Step 5; home page | Amounts are spoken with the local word for rupees (ರೂಪಾಯಿ, रुपये, টাকা…). Every story clip is transcribed back with Saaras to check the amounts are heard ([`render_story_voice.py`](backend/scripts/render_story_voice.py)) |
| **Document AI** | Reading a photo of the final bill into lines and a total | Step 6, Bill check | The person reviews the lines before anything is compared |
| **Prism** | Deciding whether a bill line and a quote line mean the same thing when the words differ | Step 6, Match | Only answers at 0.9 confidence or more are pre-filled; below that a person chooses. In the evaluation no wrong answer reached 0.9 |

---

## Architecture

```mermaid
flowchart TB
    subgraph Phones["Two phones, two languages"]
        P1["Technician<br/>React app"]
        P2["Customer<br/>React app"]
    end

    subgraph Vercel["Vercel"]
        FE["Static site<br/>CSP, no third-party scripts"]
    end

    subgraph Render["Render (Singapore)"]
        API["FastAPI<br/>capability tokens, rate limits"]
        RUN["Job runner<br/>STT, extraction, OCR"]
        WS["WebSocket hub<br/>Postgres LISTEN/NOTIFY"]
        DB[("PostgreSQL<br/>frozen versions, audit log")]
    end

    SV["Sarvam AI<br/>Saaras · 105B · Mayura · Bulbul · Document AI · Prism"]

    P1 & P2 --> FE
    P1 & P2 -- "HTTPS + bearer token" --> API
    P1 & P2 -- "WSS events" --> WS
    API --> DB
    RUN --> DB
    DB -- "NOTIFY" --> WS
    RUN -- "server-side key" --> SV
    API -- "server-side key" --> SV
```

<details>
<summary><b>How two phones stay in sync (no polling)</b></summary>

```mermaid
sequenceDiagram
    participant T as Technician phone
    participant API as Pakka API
    participant DB as PostgreSQL
    participant C as Customer phone

    T->>API: POST /versions/{id}/approvals (digest, shown hash)
    API->>DB: insert approval, state PARTIALLY_CONFIRMED
    API->>DB: NOTIFY tx channel
    DB-->>API: LISTEN wakes the WebSocket hub
    API-->>C: event approval_changed
    C->>API: GET /transactions/{id}
    API-->>C: fresh state
    Note over T,C: Events are hints only. Every screen re-reads the truth over HTTP.
```

</details>

<details>
<summary><b>Quote version states</b></summary>

```mermaid
stateDiagram-v2
    [*] --> PROPOSED: freeze (SHA-256 digest)
    PROPOSED --> PARTIALLY_CONFIRMED: first confirmation
    PARTIALLY_CONFIRMED --> CONFIRMED: second confirmation
    PROPOSED --> SUPERSEDED: a newer version is frozen
    PARTIALLY_CONFIRMED --> SUPERSEDED: a newer version is frozen
    CONFIRMED --> [*]
```

A frozen version cannot be edited: a database trigger rejects any change to its terms. Changes (a requested
correction, or a bill difference both people accept) always create a new version that both confirm again. A
confirmed version keeps its state, so the history of what was agreed is never rewritten.

</details>

### Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router, GSAP, lucide icons |
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async) with asyncpg, Alembic |
| Database | PostgreSQL 16 (append-only audit log, frozen-version trigger) |
| Realtime | WebSocket, driven by Postgres LISTEN/NOTIFY |
| AI | Sarvam only: Saaras v4, Sarvam 105B, Mayura, Bulbul v4, Document AI, Prism |
| Hosting | Vercel (frontend), Render (API and database), GitHub Actions (CI and a keep-awake ping) |

---

## Trust, privacy and safety

<table>
  <tr>
    <td width="50%" valign="top">
      <h4>🔒 Same version, provably</h4>
      Each quote version is serialised canonically and hashed with SHA-256. A confirmation stores the digest and
      a hash of what was on screen, so nobody can confirm one thing and be shown another.
    </td>
    <td width="50%" valign="top">
      <h4>🔑 No accounts, no passwords</h4>
      Each person gets a random capability token for one transaction. Invite links are single-use and the token
      travels after the <code>#</code>, so it never reaches server logs.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>🗑️ Short retention</h4>
      Recordings and bill photos are deleted after 7 days, whole transactions after 30. Either person can delete
      the transaction at any time, which revokes both links.
    </td>
    <td valign="top">
      <h4>🛡️ Locked-down web app</h4>
      Strict Content-Security-Policy, CORS limited to the production site, no third-party scripts, microphone
      only on this site, rate limits on every costly action.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>🧾 Evidence, not accusations</h4>
      Every extracted price points to the words it came from. A bill difference is shown as “a question, not
      proof of wrongdoing”.
    </td>
    <td valign="top">
      <h4>🤐 Nothing private in logs</h4>
      Logs carry request ids, paths, status and timing. Transcripts, amounts, names and keys are never logged.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>🧾 Receipts anyone can check</h4>
      The signed part of a receipt holds no names or amounts, only scope, version, digests and time, signed with
      a separate key and key id. The public check uses an opaque id, compares in constant time and says VALID,
      MISMATCH, REVOKED or UNKNOWN. Deleting the transaction revokes it.
    </td>
    <td valign="top">
      <h4>🗣️ Understanding, not just a tap</h4>
      The customer says the total back before confirming. A vague or different answer is never accepted; after
      two misses a joint review is recorded as exactly that, not as a pass.
    </td>
  </tr>
</table>

<details>
<summary><b>Rate limits (per hour)</b></summary>

| Action | Limit |
|---|---|
| New transactions | 30 per network address |
| Recordings | 30 per person |
| Extractions | 30 per person |
| Read-back audio | 40 per person |
| Bill photos | 20 per person |
| Invites | 20 per person |
| Teach-back answers | 30 per person (and at most 4 tries per question) |
| Public receipt checks | 120 per network address |
| Confirmations | 60 per person |

</details>

---

## Testing

Results below are copied from real runs on 29 December 2026.

| Suite | What it covers | Result |
|---|---|---|
| Backend unit and integration tests (real PostgreSQL) | State machine, digests, frozen-version trigger, idempotency, permissions, rate limits, realtime events, compare logic, error handling | **264 passed** |
| Frontend unit tests (Vitest) | Line suggestions (including Indian-language names), bill-to-quote matching defaults | **18 passed** |
| Browser security and tour tests (Playwright) | Production CSP without violations, text never rendered as HTML, expired sessions, tour shown once | **6 passed** |
| Two-browser voice test against production | Fake microphone, Bengali and Kannada, both confirm the same version | **Passed** |
| Sample bill flows against production | Extra-charge bill and matching bill, end to end in the browser | **Both passed** |
| Live API flow against production (real Sarvam calls) | Full journey through every Sarvam model | **Passed**, output below |
| [Sarvam evaluation](docs/evaluation/README.md) (real Sarvam calls, synthetic labelled cases) | 25 spoken quotes in six languages through Bulbul, Saaras and Sarvam 105B; 25 Mayura label translations; 3 bills through Document AI; 12 Prism line matches | Quotes fully correct: **25/25** from text, **23/25** from speech (both misses are Saaras mishearing a Kannada amount). Translations in script **25/25**. Bills **3/3** with every line and total right. Prism **10/12** correct, **0** wrong answers pre-filled |

<details>
<summary><b>Live API flow on production (verbatim)</b></summary>

```text
[   0.7s] transaction created (customer, Bengali)
[   4.0s] Sarvam 105B draft: [('keyboard replacement', 150000), ('service charge', 30000)] total 180000
[   4.2s] version 1 frozen 61ac0290dc1a
[   4.5s] technician joined (Kannada)
[   8.7s] bn-IN read-back (804428 B audio) -> PARTIALLY_CONFIRMED
[  12.7s] kn-IN read-back (770244 B audio) -> CONFIRMED
[  21.5s] Document AI bill: [('Keyboard replacement', 150000), ('Service charge', 30000), ('Deep cleaning', 40000)] total 220000
[  21.9s] mapping: b1->l1 (exact 1.0), b2->l2 (exact 1.0), b3->None (prism 0.679, review)
[  22.0s] compare v1: ['MATCHED', 'MATCHED', 'EXTRA'] delta 40000
[  27.2s] version 2 CONFIRMED
[  27.4s] compare v2: ['MATCHED', 'MATCHED', 'MATCHED'] resolved=True
[  27.6s] verification 5/5 RESOLVED
[  27.8s] deleted; both tokens now rejected
LIVE FLOW PASSED
```

Amounts are in paise. Script: [`backend/scripts/live_flow.py`](backend/scripts/live_flow.py).

</details>

<details>
<summary><b>Run the tests yourself</b></summary>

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

</details>

---

## Run it locally

<details open>
<summary><b>Setup</b></summary>

You need Docker, Python 3.12, Node 22+ and a Sarvam API key.

```bash
# 1. PostgreSQL (set PAKKA_DB_PORT if 5432 is taken, e.g. 54329)
docker compose up -d db

# 2. Backend
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env        # fill in real values; never commit .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3. Frontend (second terminal)
cd frontend
npm ci
VITE_API_BASE_URL=http://localhost:8000/api/v1 npm run dev
```

Open <http://localhost:5173>.

</details>

<details>
<summary><b>Environment variables</b></summary>

| Name | Where | Purpose |
|---|---|---|
| `SARVAM_API_KEY` | backend | Sarvam API key (server only) |
| `DATABASE_URL` | backend | PostgreSQL URL (`postgres://` and `postgresql://` both work) |
| `APP_SECRET` | backend | Server secret for tokens |
| `RECEIPT_HMAC_KEY` | backend | Signs receipts (HMAC-SHA256); must differ from `APP_SECRET` |
| `RECEIPT_KEY_ID` | backend | Optional, default `k1`; change it when rotating the key (older receipts then check as UNKNOWN) |
| `FRONTEND_URL` | backend | Public site address (required in production) |
| `ALLOWED_ORIGINS` | backend | Comma-separated exact origins for CORS (required in production) |
| `APP_ENV` | backend | `development`, `test` or `production` |
| `VITE_API_BASE_URL` | frontend | API base, e.g. `https://…onrender.com/api/v1` |

Health checks: `GET /health/live` (process up) and `GET /health/ready` (settings present and database reachable;
returns 503 with the names of missing settings, never their values).

</details>

<details>
<summary><b>Deploy</b></summary>

- **API and database:** [`render.yaml`](render.yaml) is a Render Blueprint (free PostgreSQL and web service in
  Singapore). Migrations run on start; Render generates `APP_SECRET` and `RECEIPT_HMAC_KEY`; the Sarvam key and
  site address are entered in the Render dashboard.
- **Frontend:** import the repo on Vercel with root directory `frontend` and set `VITE_API_BASE_URL`.
  [`frontend/vercel.json`](frontend/vercel.json) adds the SPA rewrite and security headers.
- **Keep awake:** [`.github/workflows/keep-awake.yml`](.github/workflows/keep-awake.yml) pings `/health/live`
  every 10 minutes once the `API_URL` repository variable is set.

</details>

<details>
<summary><b>API reference</b></summary>

All routes are under `/api/v1` and take `Authorization: Bearer <capability token>`, except creating a
transaction and exchanging an invite.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/transactions` | Start a transaction (returns the owner token) |
| `GET` | `/transactions/{tx_id}` | Current state, participants and versions |
| `DELETE` | `/transactions/{tx_id}` | Delete everything and revoke all links |
| `POST` | `/transactions/{tx_id}/participants/me` | Set my language |
| `POST` | `/transactions/{tx_id}/invites` | Create a one-time invite link |
| `POST` | `/invites/exchange` | Turn an invite into a participant token |
| `POST` | `/transactions/{tx_id}/evidence` | Upload a recording or typed quote |
| `GET` | `/transactions/{tx_id}/evidence` | Transcripts with evidence spans |
| `POST` | `/transactions/{tx_id}/extractions` | Extract priced lines (Sarvam 105B) |
| `GET`, `POST` | `/transactions/{tx_id}/draft` | Read or save the editable draft |
| `POST` | `/transactions/{tx_id}/versions` | Freeze the draft into a version |
| `GET` | `/transactions/{tx_id}/versions`, `/versions/{version_id}` | Frozen versions |
| `GET` | `/versions/{version_id}/readback` | Read-back text in my language |
| `GET` | `/versions/{version_id}/readback/audio` | Read-back audio (Bulbul) |
| `POST` | `/versions/{version_id}/approvals` | Confirm a version by digest |
| `POST` | `/versions/{version_id}/clarifications` | Ask for a change |
| `GET` | `/transactions/{tx_id}/clarifications` | Change requests |
| `POST` | `/transactions/{tx_id}/bills` | Upload a bill photo (Document AI) |
| `GET` | `/transactions/{tx_id}/bills`, `/bills/{bill_id}` | Bills and their lines |
| `POST` | `/bills/{bill_id}/review` | Accept or correct the read lines |
| `GET` | `/bills/{bill_id}/mapping` | Suggested bill-to-quote pairs (Prism) |
| `POST` | `/bills/{bill_id}/compare` | Compare the bill with the confirmed version |
| `GET` | `/transactions/{tx_id}/comparisons`, `/comparisons/{comparison_id}` | Comparison results |
| `POST` | `/comparisons/{comparison_id}/revise` | Turn accepted differences into a new version |
| `GET` | `/transactions/{tx_id}/verification` | The five-step checklist |
| `POST` | `/versions/{version_id}/teachback` | Start or resume the customer's teach-back question for this version |
| `GET` | `/teachback/{id}`, `/teachback/{id}/audio` | Question status, and the question read aloud (Bulbul) |
| `POST` | `/teachback/{id}/attempts` | Answer by voice (Saaras) or typing; checked against the frozen total |
| `POST` | `/teachback/{id}/review-together` | After two wrong answers, record that both went through the quote together |
| `POST` | `/transactions/{tx_id}/receipts` | Issue (or return) the signed receipt for the confirmed version |
| `GET` | `/transactions/{tx_id}/receipts` | Receipts for this transaction, with QR code and check code |
| `POST` | `/verify/{public_id}` | **Public.** Status only: VALID, MISMATCH, REVOKED or UNKNOWN, plus scope, version, date and digest prefix |
| `GET`, `POST` | `/jobs/{job_id}`, `/jobs/{job_id}/retry` | Background job status and retry |
| `WS` | `/ws` | Realtime events (token sent in the first message, never in the URL) |

</details>

---

## Project layout

```
backend/    FastAPI app (app/api, app/domain, app/services), Alembic migrations, tests/{unit,integration}, scripts/
frontend/   React app (src/pages, src/features, src/components), e2e tests, public/samples
docs/       screenshots, Sarvam smoke test
render.yaml Render Blueprint for the API and database
```

---

## Limitations and what is next

Being honest about what is and is not done:

- **The receipt PDF is made by the browser.** “Print or save as PDF” prints only the receipt. A server-made PDF
  (ReportLab) was dropped because it cannot shape Indian scripts, and quote labels can be in any of the six.
- **A receipt is not a legal document.** SHA-256 plus HMAC detects changes relative to this server's records;
  it is not an independent digital signature, proof of payment or identity, or legal advice.
- **Teach-back asks one question, the total.** Warranty and scope are shown in the read-back but not asked back.
  Amounts said in English or Hindi words are understood, and digits in any script; number words typed in
  Bengali, Kannada, Telugu or Gujarati are not read yet (Saaras writes spoken amounts in those languages as
  digits). A correct answer shows the term was understood; it is not proof of consent in a legal sense.
- **Speech recognition can mishear an amount.** In the evaluation Saaras heard a Kannada ₹250 as ₹200 and
  ₹810 as ₹800. The app shows the words each price came from and both people check the lines before
  anything is frozen; that review is the safeguard.
- **Translations of longer interface text** were drafted with machine help and short strings were written by
  hand; they should be reviewed by native speakers.
- **Tested in Chrome and Chromium-based browsers.** Recording on iPhone Safari has not been tested on a real
  device yet.
- **Free hosting:** the API can take about a minute to wake if it has been idle; a scheduled ping keeps it awake
  most of the time. The free database expires after 30 days.
- **No market interviews were run.** The problem description comes from everyday experience, not from a study.

---

## Author

**Soham Gangopadhyay** ([@Aspirant200715](https://github.com/Aspirant200715))

Built for the Sarvam year-end hackathon, December 2026. Illustrations of people are based on
[Open Peeps](https://www.openpeeps.com) (CC0). Handwriting in the background uses the Kalam typeface (SIL Open
Font License).
