"""Thread-safe GPU VRAM orchestrator for sequential ASR and LLM execution."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import torch

from app.asr import ASREngine
from app.llm import LlamaServerClient
from app.schemas import LLMExtractionOutput


def _env_truthy(name: str, default: str = "0") -> bool:
    """Parse boolean environment flags ('1', 'true', 'yes', 'on')."""
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


class GPUPipelineManager:
    """Coordinates ASR and llama-server lifecycles to fit safely in 6 GB VRAM."""

    def __init__(
        self,
        asr_engine: ASREngine | None = None,
        llm_client: LlamaServerClient | None = None,
        keep_both_loaded: bool | None = None,
    ) -> None:
        self.asr = asr_engine or ASREngine()
        self.llm = llm_client or LlamaServerClient()
        self.keep_both_loaded = (
            _env_truthy("AMR_KEEP_BOTH_LOADED", "0")
            if keep_both_loaded is None
            else keep_both_loaded
        )
        self._lock = threading.Lock()

    def transcribe_audio(
        self,
        wav_path: Path,
        language: str = "Kannada-English (Code-mixed)",
    ) -> dict[str, Any]:
        """Stop managed LLM if needed, load ASR, and transcribe wav_path."""
        with self._lock:
            if not self.keep_both_loaded:
                self.llm.stop()
            return self.asr.transcribe(wav_path, language=language)

    def extract_signal(
        self,
        transcript: str,
        domain_hint: str | None = None,
        language: str | None = None,
    ) -> LLMExtractionOutput:
        """Unload ASR if needed, then run constrained LLM extraction."""
        with self._lock:
            if not self.keep_both_loaded:
                self.asr.unload()
            return self.llm.extract_structured_signal(
                transcript=transcript,
                domain_hint=domain_hint,
                language=language,
            )

    def intake_audio(
        self,
        wav_path: Path,
        language: str = "Kannada-English (Code-mixed)",
        domain_hint: str | None = None,
    ) -> tuple[dict[str, Any], LLMExtractionOutput]:
        """Run end-to-end ASR -> VRAM handoff -> LLM extraction under one lock."""
        with self._lock:
            if not self.keep_both_loaded:
                self.llm.stop()
            asr_result = self.asr.transcribe(wav_path, language=language)
            if not self.keep_both_loaded:
                self.asr.unload()
            llm_output = self.llm.extract_structured_signal(
                transcript=asr_result["transcript"],
                domain_hint=domain_hint,
                language=language,
            )
            return asr_result, llm_output

    def shutdown(self) -> None:
        """Release both ASR weights and managed llama-server."""
        with self._lock:
            self.asr.unload()
            self.llm.stop()

    def status(self) -> dict[str, Any]:
        """Return runtime status for /api/health."""
        cuda_available = torch.cuda.is_available()
        gpu_name = torch.cuda.get_device_name(0) if cuda_available else None
        return {
            "asr_backend": self.asr.backend,
            "asr_model_dir": str(self.asr.model_dir),
            "asr_loaded": self.asr.is_loaded,
            "llm_model": Path(self.llm.model_path).name,
            "llm_url": self.llm.base_url,
            "llm_running": self.llm.is_running,
            "keep_both_loaded": self.keep_both_loaded,
            "cuda_available": cuda_available,
            "gpu_name": gpu_name,
        }
