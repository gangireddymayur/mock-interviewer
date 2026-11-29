"""Voice, fully local.

- Speaking (text-to-speech): the Kokoro neural voice (82M parameters, ONNX) when its model files are in
  data/models/, which sounds far more natural than the Mac's built-in `say`; otherwise `say` (macOS only);
  otherwise the web page uses the browser's own voice. Output is cached as WAV files. Sentences get short
  natural pauses between them.
- Listening (speech-to-text): Whisper (faster-whisper, model base.en) running on this machine, so the
  candidate's voice never leaves the computer. The model loads once, then stays in memory.
"""
import hashlib
import os
import re
import platform
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "tts"
KOKORO_MODEL = ROOT / "data" / "models" / "kokoro-v1.0.int8.onnx"
KOKORO_VOICES = ROOT / "data" / "models" / "voices-v1.0.bin"
VOICE = os.environ.get("VOICE", "af_heart")  # a Kokoro voice id; or any `say` voice name when Kokoro isn't installed
MAC_VOICE = os.environ.get("MAC_VOICE", "Isha (Premium)")

# the English voices worth offering: id -> (name, description). More than 50 exist; these are the clear ones.
VOICES = {
    "af_heart": ("Heart", "American, female, warm"),
    "af_bella": ("Bella", "American, female, expressive"),
    "af_nicole": ("Nicole", "American, female, calm"),
    "af_sarah": ("Sarah", "American, female, clear"),
    "af_sky": ("Sky", "American, female, light"),
    "am_adam": ("Adam", "American, male, deep"),
    "am_michael": ("Michael", "American, male, friendly"),
    "am_eric": ("Eric", "American, male, steady"),
    "am_liam": ("Liam", "American, male, young"),
    "bf_emma": ("Emma", "British, female, professional"),
    "bf_isabella": ("Isabella", "British, female, soft"),
    "bf_alice": ("Alice", "British, female, bright"),
    "bm_george": ("George", "British, male, authoritative"),
    "bm_daniel": ("Daniel", "British, male, calm"),
    "bm_lewis": ("Lewis", "British, male, relaxed"),
}
WHISPER_SIZE = os.environ.get("WHISPER_MODEL", "base.en")

_model = None
_model_lock = threading.Lock()


_kokoro = None
_kokoro_lock = threading.Lock()


def kokoro_available() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
    except ImportError:
        return False
    return KOKORO_MODEL.exists() and KOKORO_VOICES.exists()


def mac_available() -> bool:
    return platform.system() == "Darwin" and shutil.which("say") is not None


def tts_available() -> bool:
    return kokoro_available() or mac_available()


def engine() -> str:
    return "kokoro" if kokoro_available() else "say" if mac_available() else "browser"


def _kokoro_model():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro

        _kokoro = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
    return _kokoro


def _sentences(text: str) -> list[str]:
    parts = re.findall(r"[^.!?]+[.!?]+[\"')]*|[^.!?]+$", text.replace("\n", " "))
    return [p.strip() for p in parts if p.strip()] or [text.strip()]


def _speak_kokoro(text: str, voice: str, out: Path) -> None:
    import numpy as np
    import soundfile as sf

    voice = voice if voice in VOICES else "af_heart"
    lang = "en-gb" if voice.startswith("b") else "en-us"
    chunks, sr = [], 24000
    with _kokoro_lock:  # one request at a time: the model object isn't thread-safe
        model = _kokoro_model()
        for i, sentence in enumerate(_sentences(text)):
            audio, sr = model.create(sentence, voice=voice, speed=0.98, lang=lang)
            if i:  # a short breath between sentences, like a person
                chunks.append(np.zeros(int(sr * 0.22), dtype=np.float32))
            chunks.append(audio)
    tmp = out.with_suffix(".tmp.wav")
    sf.write(tmp, np.concatenate(chunks), sr, subtype="PCM_16")
    tmp.rename(out)


def _speak_say(text: str, out: Path) -> None:
    tmp = out.with_suffix(".tmp.wav")
    r = subprocess.run(["say", "-v", MAC_VOICE, "-r", "185", "-o", str(tmp), "--data-format=LEI16@22050", text], capture_output=True, timeout=60)
    if r.returncode != 0:  # voice not installed: use the default system voice
        subprocess.run(["say", "-o", str(tmp), "--data-format=LEI16@22050", text], check=True, timeout=60)
    tmp.rename(out)


def speak_to_file(text: str, voice: str | None = None) -> Path | None:
    eng = engine()
    if eng == "browser":
        return None
    voice = voice or VOICE
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{eng}|{voice if eng == 'kokoro' else MAC_VOICE}|{text}".encode()).hexdigest()[:16]
    out = CACHE / f"{key}.wav"
    if not out.exists():
        _speak_kokoro(text, voice, out) if eng == "kokoro" else _speak_say(text, out)
    return out


def warm_up_voice() -> None:
    if kokoro_available():
        threading.Thread(target=lambda: _kokoro_model(), daemon=True).start()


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
