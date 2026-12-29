# Architecture and operations

How Pakka is built, secured, run and deployed. Back to the [README](../README.md).

## Overview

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

### How two phones stay in sync (no polling)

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


### Quote version states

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
      <h4>Same version, provably</h4>
      Each quote version is serialised canonically and hashed with SHA-256. A confirmation stores the digest and
      a hash of what was on screen, so nobody can confirm one thing and be shown another.
    </td>
    <td width="50%" valign="top">
      <h4>No accounts, no passwords</h4>
      Each person gets a random capability token for one transaction. Invite links are single-use and the token
      travels after the <code>#</code>, so it never reaches server logs.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>Short retention</h4>
      Recordings and bill photos are deleted after 7 days, whole transactions after 30. Either person can delete
      the transaction at any time, which revokes both links.
    </td>
    <td valign="top">
      <h4>Locked-down web app</h4>
      Strict Content-Security-Policy, CORS limited to the production site, no third-party scripts, microphone
      only on this site, rate limits on every costly action.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>Evidence, not accusations</h4>
      Every extracted price points to the words it came from. A bill difference is shown as “a question, not
      proof of wrongdoing”.
    </td>
    <td valign="top">
      <h4>Nothing private in logs</h4>
      Logs carry request ids, paths, status and timing. Transcripts, amounts, names and keys are never logged.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>Receipts anyone can check</h4>
      The signed part of a receipt holds no names or amounts, only scope, version, digests and time, signed with
      a separate key and key id. The public check uses an opaque id, compares in constant time and says VALID,
      MISMATCH, REVOKED or UNKNOWN. Deleting the transaction revokes it.
    </td>
    <td valign="top">
      <h4>Understanding, not just a tap</h4>
      The customer says the total back before confirming. A vague or different answer is never accepted; after
      two misses a joint review is recorded as exactly that, not as a pass.
    </td>
  </tr>
</table>

### Rate limits (per hour)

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


---

## Run it locally

### Setup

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


### Environment variables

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


### Deploy

- **API and database:** [`render.yaml`](../render.yaml) is a Render Blueprint (free PostgreSQL and web service in
  Singapore). Migrations run on start; Render generates `APP_SECRET` and `RECEIPT_HMAC_KEY`; the Sarvam key and
  site address are entered in the Render dashboard.
- **Frontend:** import the repo on Vercel with root directory `frontend` and set `VITE_API_BASE_URL`.
  [`frontend/vercel.json`](../frontend/vercel.json) adds the SPA rewrite and security headers.
- **Keep awake:** [`.github/workflows/keep-awake.yml`](../.github/workflows/keep-awake.yml) pings `/health/live`
  every 10 minutes once the `API_URL` repository variable is set.


### API reference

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
| `POST` | `/transactions/{tx_id}/labels` | Line names (bill lines, changes) in a language with Mayura; kept only when in that script; cached |
| `POST` | `/transactions/{tx_id}/receipts` | Issue (or return) the signed receipt for the confirmed version |
| `GET` | `/transactions/{tx_id}/receipts` | Receipts for this transaction, with QR code and check code |
| `POST` | `/verify/{public_id}` | **Public.** Status only: VALID, MISMATCH, REVOKED or UNKNOWN, plus scope, version, date, digest prefix and whether a newer confirmed version replaced it |
| `GET`, `POST` | `/jobs/{job_id}`, `/jobs/{job_id}/retry` | Background job status and retry |
| `WS` | `/ws` | Realtime events (token sent in the first message, never in the URL) |


---

## Project layout

```
backend/    FastAPI app (app/api, app/domain, app/services), Alembic migrations, tests/{unit,integration}, scripts/
frontend/   React app (src/pages, src/features, src/components), e2e tests, public/samples
docs/       screenshots, Sarvam smoke test
render.yaml Render Blueprint for the API and database
```

---

