"""Upload validation by content, not by client-declared type (blueprint p.13-14)."""

import struct

MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_AUDIO_SECONDS = 30
MAX_TEXT_CHARS = 4000

# Saaras accepts these containers; mime sent upstream is derived from the sniffed type.
AUDIO_TYPES = {
    "webm": ("audio/webm", "webm"),
    "ogg": ("audio/ogg", "ogg"),
    "wav": ("audio/wav", "wav"),
    "mp3": ("audio/mpeg", "mp3"),
    "mp4": ("audio/mp4", "m4a"),
}


def sniff_audio(data: bytes) -> str | None:
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if data.startswith(b"OggS"):
        return "ogg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return "mp3"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "mp4"
    return None


def wav_seconds(data: bytes) -> float | None:
    """Duration of a PCM WAV from its fmt/data chunks; None if the header cannot be read."""
    try:
        return _wav_seconds(data)
    except struct.error:
        return None  # truncated or corrupt header: caller rejects it as unreadable


def _wav_seconds(data: bytes) -> float | None:
    pos, byte_rate, data_len = 12, None, None
    while pos + 8 <= len(data):
        cid, size = data[pos : pos + 4], struct.unpack("<I", data[pos + 4 : pos + 8])[0]
        if cid == b"fmt " and size >= 12:
            byte_rate = struct.unpack("<I", data[pos + 16 : pos + 20])[0]
        elif cid == b"data":
            data_len = min(size, len(data) - pos - 8)
            break
        pos += 8 + size + (size & 1)
    if not byte_rate or data_len is None:
        return None
    return data_len / byte_rate
