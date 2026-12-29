from app.api import labels as labels_api
from tests.conftest import NoopVoice, bearer, start_tx

API = "/api/v1"


class FakeMayura(NoopVoice):
    def __init__(self):
        self.calls = 0

    async def translate(self, text, *, source, target):
        self.calls += 1
        return {"Deep cleaning": "ডিপ ক্লিনিং", "Battery": "Battery"}.get(text, "garbled 123")


async def test_labels_are_translated_in_script_and_cached(api):
    labels_api._CACHE.clear()
    fake = FakeMayura()
    api._transport.app.state.sarvam = fake
    owner = await start_tx(api)
    url, h = f"{API}/transactions/{owner['transaction_id']}/labels", bearer(owner["owner_token"])
    body = {"lang": "bn-IN", "labels": ["Deep cleaning", "Battery", "Odd thing"]}
    r = (await api.post(url, json=body, headers=h)).json()["labels"]
    # Only an answer in Bengali script is used; anything else keeps the original wording.
    assert r == {"Deep cleaning": "ডিপ ক্লিনিং", "Battery": None, "Odd thing": None}
    calls = fake.calls
    again = (await api.post(url, json=body, headers=h)).json()["labels"]
    assert again == r and fake.calls == calls  # cached: no new Sarvam calls


async def test_labels_need_the_transaction(api):
    a, b = await start_tx(api), await start_tx(api)
    r = await api.post(
        f"{API}/transactions/{a['transaction_id']}/labels",
        json={"lang": "hi-IN", "labels": ["x"]},
        headers=bearer(b["owner_token"]),
    )
    assert r.status_code == 404
