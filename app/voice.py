"""Voice, fully local.

- Speaking (text-to-speech): the Mac's built-in voices through the `say` command, cached as WAV files.
  On other systems this returns None and the web page falls back to the browser's own speech.
- Listening (speech-to-text): Whisper (faster-whisper, model base.en) running on this machine, so the
  candidate's voice never leaves the computer. The model loads once (about 13 s), then stays in memory.
"""
import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

CACHE = Path(__file__).resolve().parents[1] / "data" / "tts"
VOICE = os.environ.get("VOICE", "Isha (Premium)")
WHISPER_SIZE = os.environ.get("WHISPER_MODEL", "base.en")

_model = None
_model_lock = threading.Lock()


def tts_available() -> bool:
    return platform.system() == "Darwin" and shutil.which("say") is not None


def speak_to_file(text: str) -> Path | None:
    if not tts_available():
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{VOICE}|{text}".encode()).hexdigest()[:16]
    out = CACHE / f"{key}.wav"
    if not out.exists():
        tmp = out.with_suffix(".tmp.wav")
        r = subprocess.run(
            ["say", "-v", VOICE, "-r", "185", "-o", str(tmp), "--data-format=LEI16@22050", text],
            capture_output=True,
            timeout=60,
        )
        if r.returncode != 0:  # voice not installed: use the default system voice
            subprocess.run(["say", "-o", str(tmp), "--data-format=LEI16@22050", text], check=True, timeout=60)
        tmp.rename(out)
    return out


def _whisper():
    global _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel

            _model = WhisperModel(WHISPER_SIZE, device="cpu", compute_type="int8")
    return _model


def warm_up() -> None:
    threading.Thread(target=_whisper, daemon=True).start()


def _decode(path: str):
    """Any audio file (browser WebM/Opus, WAV, ...) -> 16 kHz mono float32 samples for Whisper.

    Done here instead of inside faster-whisper because its own decoder passes an option that PyAV 19
    no longer accepts (TypeError: unexpected keyword 'metadata_errors')."""
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    with av.open(path) as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # flush
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def transcribe(audio: bytes, suffix: str = ".webm") -> str:
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as f:
        f.write(audio)
        f.flush()
        samples = _decode(f.name)
    if samples.size < 1600:  # under 0.1 s: nothing was said
        return ""
    segments, _ = _whisper().transcribe(samples, language="en", vad_filter=True, beam_size=1)
    return " ".join(s.text.strip() for s in segments).strip()
