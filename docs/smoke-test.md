# Sarvam smoke test

Run at 2026-12-28T18:20:21+00:00 with `python -m scripts.smoke_sarvam`.
Real API calls, synthetic inputs. Output copied verbatim from the run (truncated to 220 chars).

| Capability | Result | Latency | Output |
|---|---|---|---|
| TTS bulbul:v4-flash hi-IN | PASS | 1179 ms | 317564 bytes WAV, speaker ishita_hi_numbers |
| STT saaras:v4 WAV hi-IN transcribe | PASS | 392 ms | 'कीबोर्ड रिप्लेसमेंट का 1500 रुपये और सर्विस चार्ज 300 रुपये। कल डिलीवरी, 3 महीने वारंटी।' (hi-IN) |
| STT saaras:v4 WebM/Opus auto-detect codemix | PASS | 427 ms | 'Keyboard replacement का ₹1500 और service charge ₹300, कल delivery, 3 महीने warranty.' (auto-detected hi-IN) |
| LLM sarvam-105b json_schema extraction | PASS | 417 ms | {'items': [{'label': 'keyboard replacement', 'amount_inr': 1500}, {'label': 'service charge', 'amount_inr': 300}, {'label': 'delivery', 'amount_inr': 0}, {'label': 'warranty', 'amount_inr': 3}]} |
| Translate mayura:v1 en-IN -> bn-IN | PASS | 720 ms | মোট সম্মত পরিমাণ: 1800 টাকা। ওয়ারান্টি: তিন মাস। |
| Translate mayura:v1 en-IN -> kn-IN | PASS | 691 ms | ಒಟ್ಟು ಒಪ್ಪಿತ ಮೊತ್ತ: 1800 ರೂಪಾಯಿಗಳು. ಖಾತರಿ: 3 ತಿಂಗಳುಗಳು. |
| TTS bulbul:v4-flash bn-IN | PASS | 662 ms | 215252 bytes WAV, speaker roopa_bn_conversational |
| TTS bulbul:v4-flash kn-IN | PASS | 721 ms | 232978 bytes WAV, speaker sahana_kn_customer |
| Decisions sarvam-prism noul | PASS | 81 ms | {'same': {'type': 'noul', 'noul': 0.9506491422653198}} |
| Document AI extract (synthetic bill PDF) | PASS | 4396 ms | {'result': {'total_amount': 2200, 'line_items': [{'description': 'Keyboard replacement', 'amount': 1500}, {'description': 'Service charge', 'amount': 300}, {'description': 'Cleaning', 'amount': 400}]}} |
## Observations that shape later issues

- **Extraction needs strict validation (#6).** With a loose schema, `sarvam-105b` turned "kal delivery" and
  "teen mahine warranty" into line items with amounts 0 and 3. The production schema must model delivery and
  warranty as separate fields, require evidence spans, and reject zero-amount pseudo-items.
- **Translations can rewrite numerals (#8).** Mayura kept `1800` as digits but rendered "3 months" as the Bengali
  word for three. Read-back must insert canonical numbers from the frozen quote into translated templates instead
  of trusting translated text.
- **Browser audio works.** WebM/Opus (what Chrome's MediaRecorder produces) transcribes with auto language
  detection and `codemix` mode, so no server-side transcoding is needed for Chrome.
- Document AI extract on a one-page synthetic PDF completed in about 4.4 s end to end.
