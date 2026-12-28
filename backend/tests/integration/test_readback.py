from app.services.sarvam import SarvamError, Speech
from tests.conftest import bearer, join, make_draft, propose, start_tx

API = "/api/v1"


class FakeVoice:
    def __init__(self, fail_translate=False):
        self.translations = 0
        self.speeches = 0
        self.fail_translate = fail_translate

    async def aclose(self):
        pass

    async def translate(self, text, *, source, target):
        self.translations += 1
        if self.fail_translate:
            raise SarvamError("SARVAM_UNAVAILABLE", "down", retryable=True)
        return {"keyboard replacement": "কীবোর্ড প্রতিস্থাপন"}.get(text, text)

    async def speak(self, text, *, language, speaker=None):
        self.speeches += 1
        assert "1800" in text and "₹" not in text
        return Speech(audio=b"RIFFfakeWAVE", mime="audio/wav", request_id=None)


async def setup(api, fake):
    api._transport.app.state.sarvam = fake
    owner = await start_tx(api)
    provider = await join(api, owner, lang="bn-IN")
    await make_draft(api, owner)
    v = (await propose(api, owner)).json()
    return owner, provider, v


async def test_readback_uses_canonical_numbers_in_viewer_language(api):
    fake = FakeVoice()
    owner, provider, v = await setup(api, fake)
    r = await api.get(f"{API}/versions/{v['id']}/readback", headers=bearer(provider["session_token"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["lang"] == "bn-IN" and body["version_sha256"] == v["sha256"]
    assert "কীবোর্ড প্রতিস্থাপন (keyboard replacement): ₹1,500" in body["text"]
    assert "মোট: ₹1,800" in body["text"] and "৩" not in body["text"]
    assert len(body["sha256"]) == 64


async def test_readback_is_cached_per_version_and_language(api):
    fake = FakeVoice()
    owner, provider, v = await setup(api, fake)
    h = bearer(provider["session_token"])
    a = (await api.get(f"{API}/versions/{v['id']}/readback", headers=h)).json()
    calls = fake.translations
    b = (await api.get(f"{API}/versions/{v['id']}/readback", headers=h)).json()
    assert a["sha256"] == b["sha256"] and fake.translations == calls


async def test_translation_failure_falls_back_to_original_labels(api):
    fake = FakeVoice(fail_translate=True)
    owner, provider, v = await setup(api, fake)
    body = (
        await api.get(f"{API}/versions/{v['id']}/readback", headers=bearer(provider["session_token"]))
    ).json()
    assert "keyboard replacement: ₹1,500" in body["text"] and body["translated_labels"] is False


async def test_audio_is_generated_once_and_cached(api):
    fake = FakeVoice()
    owner, provider, v = await setup(api, fake)
    h = bearer(provider["session_token"])
    for _ in range(2):
        r = await api.get(f"{API}/versions/{v['id']}/readback/audio", headers=h)
        assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert fake.speeches == 1


async def test_readback_requires_participant_of_same_transaction(api):
    fake = FakeVoice()
    owner, provider, v = await setup(api, fake)
    other = await start_tx(api)
    r = await api.get(f"{API}/versions/{v['id']}/readback", headers=bearer(other["owner_token"]))
    assert r.status_code == 404


async def test_unsupported_language_query_is_422(api):
    fake = FakeVoice()
    owner, provider, v = await setup(api, fake)
    r = await api.get(f"{API}/versions/{v['id']}/readback?lang=ta-IN", headers=bearer(owner["owner_token"]))
    assert r.status_code == 422


def test_script_guard_rejects_mixed_script_translations():
    from app.domain.readback import in_script

    assert in_script("કીબોર્ડ બદલવું", "gu-IN") and in_script("కీబోర్డ్ మార్చడం", "te-IN")
    assert not in_script("કીબોર્ડ ਬਦਲ", "gu-IN")  # Gurmukhi inside Gujarati, seen live
    assert in_script("কীবোর্ড (keyboard)", "bn-IN")
    assert in_script("বিলটি আলাদা। দয়া করে বলুন।", "bn-IN")  # Bengali full stop is the shared danda


async def test_telugu_and_gujarati_read_backs_use_canonical_numbers(api):
    fake = FakeVoice()
    owner, provider, v = await setup(api, fake)
    for lang, total in (("te-IN", "మొత్తం: ₹1,800"), ("gu-IN", "કુલ: ₹1,800")):
        body = (
            await api.get(
                f"{API}/versions/{v['id']}/readback?lang={lang}", headers=bearer(owner["owner_token"])
            )
        ).json()
        assert total in body["text"]
