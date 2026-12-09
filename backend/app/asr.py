"""Audio preprocessing (ffmpeg + Silero VAD) and local Kannada ASR engine."""

from __future__ import annotations

import gc
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import soundfile as sf
import torch
from faster_whisper.vad import get_speech_timestamps

DEFAULT_INDIC_TRANSCRIBE_DIR = Path("/home/prtyksh/models/indic-transcribe-core")
DEFAULT_SRAVAANI_DIR = Path("/home/prtyksh/models/sravaani-1.0")
TARGET_SAMPLE_RATE = 16000
MIN_TRIM_TOTAL_S = 2.0
MIN_SPEECH_DURATION_S = 0.3
LONG_AUDIO_THRESHOLD_S = 30.0

_LANGUAGE_MAP: dict[str, str | None] = {
    "kannada": "kn",
    "kannada-english (code-mixed)": "kn",
    "kannada-english": "kn",
    "code-mixed": "kn",
    "kn": "kn",
    "english": "en",
    "en": "en",
    "auto": None,
}


def map_asr_language(language: str | None) -> str | None:
    """Map UI/API language labels to IndicTranscribe language codes or None for auto-LID."""
    if not language:
        return None
    normalized = language.strip().lower()
    if normalized in _LANGUAGE_MAP:
        return _LANGUAGE_MAP[normalized]
    if "kannada" in normalized:
        return "kn"
    if "english" in normalized:
        return "en"
    return None


def preprocess_audio(input_path: Path, out_wav: Path) -> tuple[float, float]:
    """Convert any audio clip to 16 kHz mono PCM WAV, measure VAD speech, and trim outer silence.

    Keeps the original audio intact if the clip is short (<= 2.0s) or if VAD detects
    less than 0.3s of speech. Returns ``(total_duration_s, speech_duration_s)``.
    """
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(input_path),
        "-ac",
        "1",
        "-ar",
        str(TARGET_SAMPLE_RATE),
        "-c:a",
        "pcm_s16le",
        str(out_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg conversion failed: {proc.stderr.strip() or 'unknown error'}")

    audio, sr = sf.read(str(out_wav), dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)

    total_samples = len(audio)
    if total_samples == 0:
        return 0.0, 0.0

    total_duration_s = total_samples / float(sr)
    timestamps = get_speech_timestamps(audio, sampling_rate=sr)
    speech_samples = sum(max(0, ts["end"] - ts["start"]) for ts in timestamps)
    speech_duration_s = speech_samples / float(sr)

    if timestamps and total_duration_s > MIN_TRIM_TOTAL_S and speech_duration_s >= MIN_SPEECH_DURATION_S:
        start_sample = max(0, int(timestamps[0]["start"]))
        end_sample = min(total_samples, int(timestamps[-1]["end"]))
        if start_sample > 0 or end_sample < total_samples:
            trimmed = audio[start_sample:end_sample]
            if len(trimmed) >= int(MIN_SPEECH_DURATION_S * sr):
                sf.write(str(out_wav), trimmed, sr, subtype="PCM_16")

    return round(total_duration_s, 3), round(speech_duration_s, 3)


class ASREngine:
    """Lazy-loading local Kannada/code-mixed ASR engine with explicit VRAM unload."""

    def __init__(
        self,
        backend: str | None = None,
        model_dir: str | Path | None = None,
    ) -> None:
        raw_backend = (backend or os.getenv("AMR_ASR_BACKEND", "indic-transcribe-core")).strip().lower()
        self.backend = "sravaani" if raw_backend == "sravaani" else "indic-transcribe-core"

        env_dir = os.getenv("AMR_ASR_MODEL_DIR")
        if model_dir is not None:
            self.model_dir = Path(model_dir)
        elif env_dir:
            self.model_dir = Path(env_dir)
        elif self.backend == "sravaani":
            self.model_dir = DEFAULT_SRAVAANI_DIR
        else:
            self.model_dir = DEFAULT_INDIC_TRANSCRIBE_DIR

        self._model: Any = None
        self._long_form: Any = None

    @property
    def is_loaded(self) -> bool:
        """Return True if the ASR model is currently loaded in memory."""
        return self._model is not None

    def load(self) -> None:
        """Load the configured ASR model onto GPU (or CPU fallback) if not already loaded."""
        if self._model is not None:
            return
        if not self.model_dir.exists():
            raise FileNotFoundError(f"ASR model directory not found: {self.model_dir}")

        if self.backend == "sravaani":
            from transformers import AutoModel

            device = "cuda" if torch.cuda.is_available() else "cpu"
            self._model = (
                AutoModel.from_pretrained(
                    str(self.model_dir),
                    trust_remote_code=True,
                    local_files_only=True,
                )
                .to(device)
                .eval()
            )
            self._long_form = None
            return

        model_dir_str = str(self.model_dir)
        if model_dir_str not in sys.path:
            sys.path.insert(0, model_dir_str)
        from indic_transcribe import IndicTranscribe
        import long_form

        self._model = IndicTranscribe.from_pretrained(model_dir_str)
        self._long_form = long_form

    def unload(self) -> None:
        """Release model weights and clear CUDA cache to free VRAM."""
        if self._model is not None:
            del self._model
            self._model = None
        self._long_form = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def transcribe(
        self,
        wav_path: Path,
        language: str = "Kannada-English (Code-mixed)",
    ) -> dict[str, Any]:
        """Transcribe a preprocessed 16 kHz mono WAV file and return text + metadata."""
        self.load()
        lang_code = map_asr_language(language)
        info = sf.info(str(wav_path))
        duration_s = info.frames / float(info.samplerate or TARGET_SAMPLE_RATE)

        t0 = time.perf_counter()
        if self.backend == "sravaani":
            hyps = self._model.transcribe([str(wav_path)], return_hypotheses=True)
            hyp = hyps[0]
            text = (hyp.text if hasattr(hyp, "text") else str(hyp)).strip()
            detected_lang = lang_code or "kn"
        elif duration_s > LONG_AUDIO_THRESHOLD_S:
            if lang_code is None:
                wav_data, _ = sf.read(str(wav_path), dtype="float32")
                detected_lang = self._long_form.identify_long(self._model, torch.as_tensor(wav_data))
            else:
                detected_lang = lang_code
            text = self._long_form.transcribe_long(
                self._model,
                str(wav_path),
                lang=detected_lang,
            ).strip()
        else:
            if lang_code is None:
                text, lid = self._model.transcribe(str(wav_path), lang=None, return_lid=True)
                detected_lang = str(lid["lang"])
                text = text.strip()
            else:
                text = self._model.transcribe(str(wav_path), lang=lang_code).strip()
                detected_lang = lang_code

        latency_s = round(time.perf_counter() - t0, 3)
        return {
            "transcript": text,
            "detected_language": detected_lang,
            "model": self.backend,
            "latency_s": latency_s,
        }
