"""Live end-to-end run of the whole API against a running server and the real Sarvam APIs.

Usage (from backend/, server running):  python -m scripts.live_flow [http://localhost:8000]

Customer starts, types a Kannada quote, Sarvam 105B extracts it, both parties confirm with
read-backs, a bill photo is read by Document AI, Prism helps map lines, the extra charge is found,
a revision is confirmed, the bill is compared again, verification reaches 5/5, then everything is
deleted. Prints each step with timing; exits non-zero on the first failure. Synthetic data only.
"""

import asyncio
import io
import sys
import time
import uuid
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/") + "/api/v1"
ANSWER = Path(__file__).parent / "assets/teachback-answer-bn.mp3"  # Bulbul: "we agreed ₹1,800 in total"
QUOTE = "ಕೀಬೋರ್ಡ್ ರಿಪ್ಲೇಸ್ಮೆಂಟ್ 1500 ರೂಪಾಯಿ, ಸರ್ವೀಸ್ ಚಾರ್ಜ್ 300 ರೂಪಾಯಿ, ನಾಳೆ ಡೆಲಿವರಿ, ಮೂರು ತಿಂಗಳು ವಾರಂಟಿ, ಜಿಎಸ್‌ಟಿ ಸೇರಿದೆ."


def bill_png() -> bytes:
    img = Image.new("RGB", (720, 520), "white")
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("/usr/share/fonts/TTF/DejaVuSans.ttf", 26)
        fb = ImageFont.truetype("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", 30)
    except OSError:
        f = fb = ImageFont.load_default()
    d.text((40, 30), "Sri Laptop Care, Jayanagar (TEST BILL)", font=fb, fill="black")
    y = 120
    for label, amount in (
        ("Keyboard replacement", "1,500.00"),
        ("Service charge", "300.00"),
        ("Deep cleaning", "400.00"),
    ):
        d.text((40, y), label, font=f, fill="black")
        d.text((540, y), amount, font=f, fill="black")
        y += 60
    d.line((40, y, 680, y), fill="black", width=2)
    d.text((40, y + 20), "Total", font=fb, fill="black")
    d.text((520, y + 20), "2,200.00", font=fb, fill="black")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class Flow:
    def __init__(self, client: httpx.AsyncClient):
        self.c = client
        self.t0 = time.perf_counter()

    def step(self, msg: str) -> None:
        print(f"[{time.perf_counter() - self.t0:6.1f}s] {msg}", flush=True)

    async def call(self, method: str, path: str, token: str | None = None, ok=(200, 201, 202), **kw) -> dict:
        headers = kw.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        r = await self.c.request(method, BASE + path, headers=headers, **kw)
        if r.status_code not in ok:
            raise SystemExit(f"FAIL {method} {path} -> {r.status_code} {r.text[:300]}")
        return r.json() if r.content else {}

    async def wait_job(self, token: str, job_id: str, limit_s: float = 120) -> dict:
        deadline = time.monotonic() + limit_s
        while time.monotonic() < deadline:
            j = await self.call("GET", f"/jobs/{job_id}", token)
            if j["state"] not in ("QUEUED", "RUNNING", "SUBMITTED"):
                if j["state"] != "SUCCEEDED":
                    raise SystemExit(f"FAIL job {j['kind']} ended {j['state']} {j['error_code']}")
                return j
            await asyncio.sleep(2)
        raise SystemExit(f"FAIL job {job_id} timed out")


async def main() -> None:
    async with httpx.AsyncClient(timeout=90) as client:
        f = Flow(client)
        key = lambda: uuid.uuid4().hex  # noqa: E731

        own = await f.call(
            "POST",
            "/transactions",
            json={
                "owner_role": "customer",
                "owner_lang": "bn-IN",
                "consent": {"accepted": True, "version": "v1"},
                "teachback": True,
            },
        )
        tx, ot = own["transaction_id"], own["owner_token"]
        f.step(f"transaction created (customer, Bengali) {tx}")

        ev = await f.call("POST", f"/transactions/{tx}/evidence", ot, data={"kind": "text", "text": QUOTE})
        ex = await f.call(
            "POST", f"/transactions/{tx}/extractions", ot, json={"evidence_id": ev["evidence_id"]}
        )
        await f.wait_job(ot, ex["job_id"])
        draft = await f.call("GET", f"/transactions/{tx}/draft", ot)
        d = draft["draft"]
        f.step(
            f"Sarvam 105B draft: {[(i['label'], i['line_paise']) for i in d['items']]} "
            f"total {d['computed_total_paise']}"
        )
        assert d["computed_total_paise"] == 180000, "extraction total"
        # A person confirms the delivery date the app suggested from "kal" (the editor's "Confirm this date").
        if d.get("delivery") and d["delivery"].get("needs_confirmation"):
            d["delivery"]["needs_confirmation"] = False
            await f.call(
                "POST",
                f"/transactions/{tx}/draft",
                ot,
                json={"draft": d, "expected_lock_version": draft["lock_version"]},
            )
            f.step(f"delivery date {d['delivery']['due_date']} confirmed by the technician")

        v1 = await f.call(
            "POST",
            f"/transactions/{tx}/versions",
            ot,
            headers={"Idempotency-Key": key()},
            json={"expected_current_version_id": None, "acknowledge_issues": True},
        )
        f.step(f"version 1 frozen {v1['sha256'][:12]}")

        inv = await f.call("POST", f"/transactions/{tx}/invites", ot, json={"role": "provider"})
        prov = await f.call(
            "POST", "/invites/exchange", json={"token": inv["invite_token"], "preferred_lang": "kn-IN"}
        )
        pt = prov["session_token"]
        f.step("technician joined (Kannada)")

        # Teach-back: the customer must say the total back before confirming.
        rb = await f.call("GET", f"/versions/{v1['id']}/readback?lang=bn-IN", ot)
        early = await client.post(
            f"{BASE}/versions/{v1['id']}/approvals",
            headers={"Authorization": f"Bearer {ot}", "Idempotency-Key": key()},
            json={
                "digest": v1["sha256"],
                "shown_content_hash": rb["sha256"],
                "confirm": True,
                "consent_version": "v1",
            },
        )
        assert early.status_code == 409 and early.json()["code"] == "TEACHBACK_REQUIRED", early.text
        q = (await f.call("POST", f"/versions/{v1['id']}/teachback", ot, json={"lang": "bn-IN"}))[
            "challenges"
        ][0]
        spoken_q = await client.get(
            f"{BASE}/teachback/{q['id']}/audio", headers={"Authorization": f"Bearer {ot}"}
        )
        assert spoken_q.status_code == 200 and spoken_q.headers["content-type"] == "audio/wav"
        wrong = await f.call(
            "POST",
            f"/teachback/{q['id']}/attempts",
            ot,
            headers={"Idempotency-Key": key()},
            data={"answer_text": "আমি ২২০০ টাকা দেব"},
        )
        f.step(f"teach-back: Bulbul asked “{q['prompt']}”; typed ₹2,200 -> {wrong['last']['result']}")
        assert wrong["last"]["result"] == "CONFLICT" and wrong["status"] == "RETRY"
        right = await f.call(
            "POST",
            f"/teachback/{q['id']}/attempts",
            ot,
            headers={"Idempotency-Key": key()},
            data={"consent": "true", "consent_version": "v1"},
            files={"file": ("answer.mp3", ANSWER.read_bytes(), "audio/mpeg")},
        )
        heard = right["last"]["answer_text"]
        f.step(f"teach-back: spoken Bengali answer, Saaras heard {heard!r} -> {right['status']}")
        assert right["status"] == "PASSED"

        for token, lang in ((ot, "bn-IN"), (pt, "kn-IN")):
            rb = await f.call("GET", f"/versions/{v1['id']}/readback?lang={lang}", token)
            audio = await client.get(
                f"{BASE}/versions/{v1['id']}/readback/audio?lang={lang}",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert audio.status_code == 200 and audio.headers["content-type"] == "audio/wav"
            ap = await f.call(
                "POST",
                f"/versions/{v1['id']}/approvals",
                token,
                headers={"Idempotency-Key": key()},
                json={
                    "digest": v1["sha256"],
                    "shown_content_hash": rb["sha256"],
                    "confirm": True,
                    "consent_version": "v1",
                },
            )
            f.step(f"{lang} read-back ({len(audio.content)} B audio) -> {ap['version_state']}")
        assert ap["version_state"] == "CONFIRMED"
        first = await f.call("POST", f"/transactions/{tx}/receipts", ot)
        first_id, first_code = first["verify_url"].split("/verify/")[1].split("#")

        bill = await f.call(
            "POST",
            f"/transactions/{tx}/bills",
            pt,
            data={"approved_version_id": v1["id"], "consent": "true", "consent_version": "v1"},
            files={"file": ("bill.png", bill_png(), "image/png")},
        )
        await f.wait_job(pt, bill["job_id"])
        b = await f.call("GET", f"/bills/{bill['bill_id']}", pt)
        cand = b["candidate"]
        f.step(
            f"Document AI bill: {[(line['label'], line['line_paise']) for line in cand['lines']]} "
            f"total {b['total_paise']}"
        )
        await f.call(
            "POST",
            f"/bills/{bill['bill_id']}/review",
            pt,
            json={"bill": {"lines": cand["lines"], "printed_total_paise": cand["printed_total_paise"]}},
        )

        m = await f.call("GET", f"/bills/{bill['bill_id']}/mapping", pt)
        f.step(
            "mapping: "
            + ", ".join(
                f"{p['bill_line_id']}->{p['quote_line_id']} ({p['method']} {p['confidence']}"
                f"{', review' if p['needs_review'] else ''})"
                for p in m["proposals"]
            )
        )
        accepted = [
            {"bill_line_id": p["bill_line_id"], "quote_line_id": p["quote_line_id"]}
            for p in m["proposals"]
            if not p["needs_review"] and p["method"] != "none"
        ]
        c1 = await f.call("POST", f"/bills/{bill['bill_id']}/compare", pt, json={"mappings": accepted})
        f.step(f"compare v1: {[r['status'] for r in c1['rows']]} delta {c1['delta_paise']}")
        assert c1["delta_paise"] == 40000 and not c1["resolved"]

        await f.call("POST", f"/comparisons/{c1['id']}/revise", ot)
        v2 = await f.call(
            "POST",
            f"/transactions/{tx}/versions",
            ot,
            headers={"Idempotency-Key": key()},
            json={
                "expected_current_version_id": v1["id"],
                "acknowledge_issues": True,
                "reason": "Deep cleaning added after inspection",
            },
        )
        # The revised quote needs its own teach-back; the earlier pass never carries over.
        q2 = (await f.call("POST", f"/versions/{v2['id']}/teachback", ot, json={"lang": "bn-IN"}))[
            "challenges"
        ][0]
        r2 = await f.call(
            "POST",
            f"/teachback/{q2['id']}/attempts",
            ot,
            headers={"Idempotency-Key": key()},
            data={"answer_text": "২২০০ টাকা"},
        )
        assert r2["status"] == "PASSED", r2
        for token, lang in ((ot, "bn-IN"), (pt, "kn-IN")):
            rb = await f.call("GET", f"/versions/{v2['id']}/readback?lang={lang}", token)
            ap = await f.call(
                "POST",
                f"/versions/{v2['id']}/approvals",
                token,
                headers={"Idempotency-Key": key()},
                json={
                    "digest": v2["sha256"],
                    "shown_content_hash": rb["sha256"],
                    "confirm": True,
                    "consent_version": "v1",
                },
            )
        f.step(f"version 2 {ap['version_state']}")
        old = await f.call("POST", f"/verify/{first_id}", json={"check": first_code})
        f.step(f"version 1 receipt after version 2: {old['status']}, superseded={old['superseded']}")
        assert old["status"] == "VALID" and old["superseded"] is True

        m2 = await f.call("GET", f"/bills/{bill['bill_id']}/mapping?approved_version_id={v2['id']}", pt)
        mapping = [
            {"bill_line_id": p["bill_line_id"], "quote_line_id": p["quote_line_id"]}
            for p in m2["proposals"]
            if p["quote_line_id"]
        ]
        c2 = await f.call(
            "POST",
            f"/bills/{bill['bill_id']}/compare",
            pt,
            json={"approved_version_id": v2["id"], "mappings": mapping},
        )
        f.step(f"compare v2: {[r['status'] for r in c2['rows']]} resolved={c2['resolved']}")

        ver = await f.call("GET", f"/transactions/{tx}/verification", pt)
        f.step(f"verification {ver['complete_count']}/5 {ver['overall_status']}")

        rec = await f.call("POST", f"/transactions/{tx}/receipts", ot)
        public_id, code = rec["verify_url"].split("/verify/")[1].split("#")
        pub = await f.call("POST", f"/verify/{public_id}", json={"check": code})
        f.step(f"receipt {rec['kind']} v{rec['version_no']}, public check -> {pub['status']} {sorted(pub)}")
        assert rec["kind"] == "bill_matched" and pub["status"] == "VALID"
        assert ver["complete_count"] == 5, [c["status"] for c in ver["checkpoints"]]

        await f.call("DELETE", f"/transactions/{tx}", ot)
        gone = await client.get(f"{BASE}/transactions/{tx}", headers={"Authorization": f"Bearer {pt}"})
        assert gone.status_code == 401
        f.step("deleted; both tokens now rejected")
        gone = await f.call("POST", f"/verify/{public_id}", json={"check": code})
        f.step(f"receipt after deletion -> {gone['status']}")
        assert gone == {"status": "REVOKED"}
        print("LIVE FLOW PASSED")


if __name__ == "__main__":
    asyncio.run(main())
