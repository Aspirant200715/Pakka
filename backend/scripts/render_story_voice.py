"""Voice the home page problem story with Sarvam Bulbul, one clip per scene and language.

Reads the captions from frontend/src/i18n.tsx (p1Title/p1Body ... p4Body), writes
frontend/public/story/{lang}-{n}.mp3, then transcribes every clip back with Saaras and checks
that the amounts in the caption are heard in the audio.

Usage (from backend/, with SARVAM_API_KEY in .env and ffmpeg on PATH):
    python -m scripts.render_story_voice
"""

import asyncio
import re
import subprocess
import sys
from pathlib import Path

from app.config import get_settings
from app.domain.readback import FRAMES
from app.services.sarvam import SarvamClient

ROOT = Path(__file__).resolve().parents[2]
I18N = ROOT / "frontend/src/i18n.tsx"
OUT = ROOT / "frontend/public/story"
LANGS = {"en": "en-IN", "hi": "hi-IN", "bn": "bn-IN", "kn": "kn-IN", "te": "te-IN", "gu": "gu-IN"}
# Sentence break between title and body, in each script.
STOP = {"hi": "। ", "bn": "। "}
NATIVE_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯౦౧౨౩౪౫౬౭౮౯૦૧૨૩૪૫૬૭૮૯", "0123456789" * 5)


def captions() -> dict[str, list[str]]:
    """Scene narration per language, taken from the same strings the page shows."""
    src = I18N.read_text(encoding="utf-8")
    blocks = re.split(r"\nconst (en|hi|bn|kn|te|gu)(?:: Partial<Dict>)? = \{", src)
    found: dict[str, list[str]] = {}
    for short, body in zip(blocks[1::2], blocks[2::2], strict=True):

        def key(k: str, body: str = body, short: str = short) -> str:
            m = re.search(rf"^  {k}: (['\"])(.*?)\1,$", body, re.M)
            if not m:
                raise SystemExit(f"{short}: {k} missing in i18n.tsx")
            # The source may hold \\uXXXX escapes (zero-width non-joiner): speak the character.
            return re.sub(r"\\u([0-9a-fA-F]{4})", lambda e: chr(int(e.group(1), 16)), m.group(2))

        found[short] = [f"{key(f'p{n}Title')}{STOP.get(short, '. ')}{key(f'p{n}Body')}" for n in range(1, 5)]
    return found


# Saaras may write a spoken amount as words; these forms count as heard.
SPOKEN = {
    "1800": ("one thousand eight hundred", "eighteen hundred", "ಸಾವಿರದ ಎಂಟುನೂರು"),
    "2200": ("two thousand two hundred", "twenty two hundred", "ಸಾವಿರದ ಇನ್ನೂರು"),
    "400": ("four hundred", "ನಾನೂರು"),
}


def amounts(text: str) -> set[str]:
    return {a.replace(",", "") for a in re.findall(r"₹([\d,]+)", text)}


def for_speech(text: str, lang: str) -> str:
    """'₹1,800' becomes '1800 ರೂಪಾಯಿ', the same spoken form the app's read-back uses."""
    word = FRAMES[lang]["rupees"]
    return re.sub(r"₹([\d,]+)", lambda m: f"{m.group(1).replace(',', '')} {word}", text)


def heard(amount: str, transcript: str) -> bool:
    digits = re.sub(r"[^\d]", "", transcript.translate(NATIVE_DIGITS))
    low = transcript.lower()
    return amount in digits or any(w in low for w in SPOKEN.get(amount, ()))


async def main() -> None:
    settings = get_settings()
    client = SarvamClient(settings)
    OUT.mkdir(parents=True, exist_ok=True)
    failures = 0
    try:
        for short, scenes in captions().items():
            lang = LANGS[short]
            for n, text in enumerate(scenes, 1):
                speech = await client.speak(for_speech(text, lang), language=lang)
                target = OUT / f"{short}-{n}.mp3"
                await asyncio.to_thread(
                    subprocess.run,
                    ["ffmpeg", "-v", "error", "-y", "-i", "pipe:0", "-ac", "1", "-b:a", "48k", str(target)],  # noqa: S607
                    input=speech.audio,
                    check=True,
                )
                back = await client.transcribe(
                    speech.audio, filename="s.wav", mime="audio/wav", language=lang
                )
                missing = [a for a in amounts(text) if not heard(a, back.text)]
                failures += bool(missing)
                status = "OK  " if not missing else f"MISS {missing}"
                size = target.stat().st_size // 1024
                print(f"{status} {target.name:9} {size:3} KB | {back.text}", flush=True)
    finally:
        await client.aclose()
    if failures:
        sys.exit(f"{failures} clip(s) did not round-trip their amounts")


if __name__ == "__main__":
    asyncio.run(main())
