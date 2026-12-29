<div align="center">

<img src="frontend/public/favicon.svg" alt="" width="64" height="64" />

# Pakka

**Baat Pakki. Bharosa Pakka.**

From spoken promises to shared trust. Turn everyday conversations into mutually confirmed agreements, in the
language you speak.

Powered by Sarvam AI. Built for Bharat.

[![Live app](https://img.shields.io/badge/Live_app-pakka--sarvam.vercel.app-f45d48?style=for-the-badge)](https://pakka-sarvam.vercel.app)
[![CI](https://img.shields.io/github/actions/workflow/status/Aspirant200715/Pakka/ci.yml?branch=main&style=for-the-badge&label=CI)](https://github.com/Aspirant200715/Pakka/actions/workflows/ci.yml)
[![Built with Sarvam AI](https://img.shields.io/badge/Built_with-Sarvam_AI-111111?style=for-the-badge)](https://www.sarvam.ai)

[Open the app](https://pakka-sarvam.vercel.app) &nbsp;|&nbsp; [Demo video](#demo-video) &nbsp;|&nbsp;
[Try it](#try-it-in-two-minutes) &nbsp;|&nbsp; [Architecture](docs/architecture.md) &nbsp;|&nbsp;
[Testing](docs/testing.md) &nbsp;|&nbsp; [Sarvam evaluation](docs/evaluation/README.md)

Built by **Soham Gangopadhyay** for the **Sarvam year-end hackathon** (December 2026).

</div>

<p align="center">
  <img src="docs/screenshots/landing-desktop.png" alt="Pakka home page: a technician and a customer on either side of a phone recording a quote" width="900" />
</p>

## Demo video

<p align="center">
  <a href="https://youtu.be/5EUm-URRAPg"><img src="docs/screenshots/demo-thumbnail.jpg" alt="Watch the Pakka demo on YouTube: Ravi quotes ₹1,500 + ₹300 = ₹1,800 at his repair counter" width="760" /></a>
</p>

**[Watch the demo on YouTube](https://youtu.be/5EUm-URRAPg)** (4 minutes). A short story of a repair-bill dispute in Bengaluru, then the
whole flow on the live app on two phones, one in Kannada and one in Bengali: spoken quote, evidence, suggested date, read-back,
say it back, bill check, version 2 and the QR receipt check. The story scenes use AI-generated images and Sarvam Bulbul voices; the
app demo is a real screen recording of the live site.

## At a glance

| | |
|---|---|
| **Track** | Open Initiative, Sarvam Year-End Hackathon 2026 |
| **Who it is for** | Independent repair technicians and their customers, starting in Bengaluru |
| **Languages** | English, Hindi, Bengali, Kannada, Telugu, Gujarati (interface, read-back and voice) |
| **Sarvam models** | Saaras v4, Sarvam 105B, Mayura, Bulbul v4, Document AI, Prism. No other AI provider |
| **Live** | [pakka-sarvam.vercel.app](https://pakka-sarvam.vercel.app) on Vercel, API and PostgreSQL on Render |
| **Measured** | Quotes 25/25 from text and 23/25 from speech, bills 3/3, Prism 10/12 with no wrong pre-fill ([report](docs/evaluation/README.md)) |
| **Tested** | 275 backend, 22 frontend and 6 browser tests, plus full flows against production |

**What to look for:** AI only proposes. Every price points to the words it came from, a date like “by Friday” stays a
suggestion until a person confirms it, amounts are parsed and compared in paise by plain code, and both people confirm the
same SHA-256 version after the customer says the total back. Nothing is final until both agree.

## The problem

Most repair work in India is agreed by voice, often between people who do not share a first language. Nothing is
written down, and the trouble starts when the bill arrives.

<table>
  <tr>
    <td width="33%" valign="top"><b>The quote is only spoken</b><br />“Keyboard ₹1,500, service ₹300.” Once said, it exists only in two memories.</td>
    <td width="33%" valign="top"><b>Two people, two languages</b><br />The technician speaks Kannada, the customer reads Bengali. Each may understand a different price.</td>
    <td width="33%" valign="top"><b>The bill comes later</b><br />It says ₹2,200 with a “deep cleaning” line nobody remembers agreeing to. Memory against memory.</td>
  </tr>
</table>

<p align="center">
  <img src="docs/gifs/problem.gif" alt="Ravi quotes in Kannada, Meera agrees in Bengali, a ₹2,200 bill arrives, both remember differently; with Pakka the extra ₹400 is flagged" width="760" />
</p>

## How it works

```mermaid
flowchart LR
    A["Record"] --> B["Check<br/>lines with their evidence"]
    B --> C["Freeze and share"]
    C --> D["Read back<br/>in each language"]
    D --> T["Say it back<br/>the customer states the total"]
    T --> E["Both confirm"]
    E --> F["Bill check"]
    F --> R["Signed receipt<br/>with a QR check"]
```

1. **Record.** The technician says each part and its price, or types it.
2. **Check.** Speech becomes priced lines; each line is underlined in the transcript where it was heard. A date worked out from words like “ready by Friday” stays marked as suggested until someone confirms it.
3. **Freeze and share.** The quote is frozen with a SHA-256 digest and shared by a one-time link. No app, no account.
4. **Read back.** Each person reads or hears it in their language. Amounts come from the frozen quote, never a translator.
5. **Say it back.** The customer is asked the agreed total and answers by voice or typing. Confirm unlocks only when it matches.
6. **Confirm.** Each person confirms the exact digest they saw, on their own phone.
7. **Bill check.** A bill photo is read into lines and matched against the quote; differences are questions, not accusations. Bill lines and changes are shown in each person's language, with the original wording beside them. Accepting a difference creates a new version that shows exactly what changed, keeps the source of every unchanged line, and needs both confirmations again.
8. **Receipt.** A signed receipt with a QR code. The public check shows only status, scope, version and date.

## See it in action

Recorded on the live site.

<table>
  <tr>
    <td width="33%" align="center" valign="top"><img src="docs/gifs/record.gif" alt="Record, check and share" width="260" /><br /><b>Record, check, share</b></td>
    <td width="33%" align="center" valign="top"><img src="docs/gifs/teachback.gif" alt="Say it back: a wrong total is caught, the right one unlocks Confirm" width="260" /><br /><b>Say it back</b></td>
    <td width="33%" align="center" valign="top"><img src="docs/gifs/bill.gif" alt="A bill photo is checked and an extra ₹400 is flagged" width="260" /><br /><b>Check the bill</b></td>
  </tr>
  <tr>
    <td colspan="3" align="center"><img src="docs/gifs/confirm.gif" alt="Two phones: the customer switches to Kannada and both confirm the same version" width="560" /><br /><b>Two phones, two languages, one version</b></td>
  </tr>
</table>

<table>
  <tr>
    <td width="33%" align="center"><img src="docs/screenshots/draft-evidence.png" alt="Every line has evidence" /><br />Every price shows the words it came from</td>
    <td width="33%" align="center"><img src="docs/screenshots/bill-result-extra.png" alt="The bill is different" /><br />The extra ₹400 is flagged</td>
    <td width="33%" align="center"><img src="docs/screenshots/receipt.png" alt="Signed receipt with QR code" /><br />Signed receipt with a QR check</td>
  </tr>
</table>

More screens are in [docs/screenshots](docs/screenshots).

## Try it in two minutes

1. Open **[pakka-sarvam.vercel.app](https://pakka-sarvam.vercel.app)** and tap **Start a quote** as the technician.
2. Tap **Use a sample recording**, check the lines, then **Freeze and share** and **Create link**.
3. Open the link in a private window (the customer), pick a language and listen.
4. As the customer, answer “What total did you agree to pay?” (₹1,800), then confirm on both sides.
5. As the technician, tap **Bill with an extra charge** or **Bill that matches**, then **Get receipt**.

Sample recordings (six languages) and bill photos are in [`frontend/public/samples`](frontend/public/samples). They are synthetic.

## How Sarvam powers it

Every AI step runs on Sarvam, called only from the server.

| Model | Used for |
|---|---|
| **Saaras v4** | Transcribing the spoken quote (with code-mixing) and the customer's spoken answer |
| **Sarvam 105B** | Turning the transcript into priced lines with evidence; finding the amount in a teach-back answer |
| **Mayura** | Translating line labels for the read-back |
| **Bulbul v4** | Reading the quote and the teach-back question aloud; narrating the home page story |
| **Document AI** | Reading the bill photo into lines and a total |
| **Prism** | Matching bill lines to quote lines when the words differ |

Models only suggest. Amounts are read by a deterministic parser, compared in paise, and checked by a person.

**Evaluation** on 25 labelled spoken quotes in six languages, through the production code: **25/25** correct from
text, **23/25** from speech (both misses are Saaras mishearing a Kannada amount). Bills **3/3**, label
translations **25/25**, Prism **10/12** with no wrong answer filled in automatically. The first run found real
bugs, now fixed. [Full report](docs/evaluation/README.md).

## Trust and privacy

- **Same version, provably:** confirmations are tied to a SHA-256 digest and a hash of what was on screen.
- **No accounts:** one random token per person per transaction. Invite links are single-use.
- **Short retention:** recordings and photos are deleted after 7 days, transactions after 30. Either person can delete earlier.
- **Locked-down app:** strict CSP, CORS limited to the site, no third-party scripts, rate limits on costly actions.
- **Nothing private in logs** or in the public receipt check.

Details: [docs/architecture.md](docs/architecture.md).

## Where to look in the code

| What | File |
|---|---|
| Every Sarvam call (Saaras, 105B, Mayura, Bulbul, Document AI, Prism) | [`backend/app/services/sarvam.py`](backend/app/services/sarvam.py) |
| Speech to priced lines, with evidence spans | [`backend/app/services/extraction.py`](backend/app/services/extraction.py) |
| Canonical quote and SHA-256 digest | [`backend/app/domain/canonical.py`](backend/app/domain/canonical.py) |
| Read-back in six languages (amounts never translated) | [`backend/app/domain/readback.py`](backend/app/domain/readback.py) |
| Say it back (teach-back) | [`backend/app/domain/teachback.py`](backend/app/domain/teachback.py) |
| Bill matching and comparison in paise | [`backend/app/domain/compare.py`](backend/app/domain/compare.py) |
| Signed receipt and public check | [`backend/app/domain/receipt.py`](backend/app/domain/receipt.py) |

## Run it locally

```bash
docker compose up -d db                      # PostgreSQL
cd backend && python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && cp ../.env.example .env   # add your Sarvam key
alembic upgrade head && uvicorn app.main:app --port 8000
cd ../frontend && npm ci && VITE_API_BASE_URL=http://localhost:8000/api/v1 npm run dev
```

Environment variables, deploy, API reference and test commands: [docs/architecture.md](docs/architecture.md),
[docs/testing.md](docs/testing.md). Tests: **275** backend, **22** frontend unit, **6** browser security, plus
two-browser and live-API flows, all passing on 29 December 2026.

## Limitations

- Teach-back asks one question, the total. Number words typed in Bengali, Kannada, Telugu or Gujarati are not read yet (digits are).
- Speech recognition can mishear an amount, and Prism can be confidently wrong about which bill line is which; the evidence highlight, the match review (two bill lines claiming one item are always flagged) and both confirmations are the safeguard.
- Mayura translates line names literally (“Deep cleaning” becomes “গভীর পরিষ্কার”), so the original is always shown beside it.
- The receipt PDF is made by the browser (Save as PDF); server-side PDF tools cannot shape Indian scripts.
- A receipt detects changes to Pakka's records. It is not proof of payment, identity or a legal document.
- Tested in Chrome. Recording on iPhone Safari has not been tested on a real device.
- Free hosting: the API may take a minute to wake (the site wakes it when opened, and dropped requests are retried); the free database expires after 30 days.
- Interface translations were drafted with machine help and should be reviewed by native speakers.

## Author

**Soham Gangopadhyay** ([@Aspirant200715](https://github.com/Aspirant200715)), for the Sarvam year-end hackathon,
December 2026. People illustrations are based on [Open Peeps](https://www.openpeeps.com) (CC0); background
handwriting uses Kalam, Galada, Mallanna and Mogra (SIL Open Font License).

## License

[MIT](LICENSE) for the code. The people illustrations (Open Peeps, CC0) and fonts (SIL Open Font License) keep their own
licenses.
