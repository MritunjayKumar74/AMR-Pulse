"""FastAPI endpoint and pipeline tests using isolated temp SQLite and mocked GPU workers."""

from __future__ import annotations

import io
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.asr import preprocess_audio
from app.gpu_manager import GPUPipelineManager
from app.main import app
from app.schemas import LLMExtractionOutput


def _make_wav_bytes(duration_s: float = 0.6, sample_rate: int = 16000) -> bytes:
    """Generate a deterministic PCM16 mono sine-wave WAV in memory."""
    buf = io.BytesIO()
    n_samples = int(duration_s * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            val = int(8000 * math.sin(2 * math.pi * 440.0 * i / sample_rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class FakeGPUPipelineManager:
    """Deterministic in-memory stand-in for GPUPipelineManager."""

    def __init__(self) -> None:
        self.asr_result: dict[str, Any] = {
            "transcript": "ಕೆಮ್ಮು ಬಂದಾಗ ಅಮೋಕ್ಸಿಸಿಲಿನ್ 500mg ಡಾಕ್ಟರ್ ಕೇಳದೆ ತಗೊಂಡೆ",
            "detected_language": "kn",
            "model": "indic-transcribe-core",
            "latency_s": 0.42,
        }
        self.llm_output = LLMExtractionOutput(
            reasoning="Patient took leftover amoxicillin without prescription for cough.",
            domain="Human",
            drug_name="amoxicillin",
            drug_class="Antibacterial",
            access_source="local_pharmacy_no_rx",
            risk_behaviour="medicine_obtained_without_prescription",
            stated_belief="Thought it stops cough fast",
            exposure_or_disposal_route="oral_ingestion",
            event_timing="started 2 days ago",
            assertion_status="reported",
            symptoms=["cough"],
            dose_unit="mg",
            duration_days=3.0,
            supporting_quote="ಅಮೋಕ್ಸಿಸಿಲಿನ್ 500mg ಡಾಕ್ಟರ್ ಕೇಳದೆ ತಗೊಂಡೆ",
            uncertainty_flag=False,
            categories=["Medicine obtained without prescription"],
        )

    def transcribe_audio(self, wav_path: Path, language: str = "Kannada-English (Code-mixed)") -> dict[str, Any]:
        assert wav_path.exists()
        return dict(self.asr_result)

    def extract_signal(
        self,
        transcript: str,
        domain_hint: str | None = None,
        language: str | None = None,
    ) -> LLMExtractionOutput:
        return self.llm_output.model_copy(deep=True)

    def intake_audio(
        self,
        wav_path: Path,
        language: str = "Kannada-English (Code-mixed)",
        domain_hint: str | None = None,
    ) -> tuple[dict[str, Any], LLMExtractionOutput]:
        return self.transcribe_audio(wav_path, language), self.extract_signal(
            self.asr_result["transcript"],
            domain_hint=domain_hint,
            language=language,
        )

    def shutdown(self) -> None:
        return None

    def status(self) -> dict[str, Any]:
        return {
            "asr_backend": "indic-transcribe-core",
            "asr_model_dir": "/mock/indic-transcribe-core",
            "asr_loaded": False,
            "llm_model": "gemma-4-E4B-it-UD-Q4_K_XL.gguf",
            "llm_url": None,
            "llm_running": False,
            "keep_both_loaded": False,
            "cuda_available": False,
            "gpu_name": None,
        }


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, FakeGPUPipelineManager]:
    db_file = tmp_path / "api_test.db"
    monkeypatch.setenv("AMR_DB_PATH", str(db_file))
    fake_gpu = FakeGPUPipelineManager()
    app.state.gpu_manager = fake_gpu
    with TestClient(app) as client:
        yield client, fake_gpu


def test_health_endpoint(api_client: tuple[TestClient, FakeGPUPipelineManager]) -> None:
    client, _ = api_client
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["asr_backend"] == "indic-transcribe-core"
    assert body["keep_both_loaded"] is False


def test_transcribe_endpoint_and_validation(api_client: tuple[TestClient, FakeGPUPipelineManager]) -> None:
    client, _ = api_client
    wav_bytes = _make_wav_bytes(duration_s=0.8)
    resp = client.post(
        "/api/transcribe",
        files={"audio": ("sample.wav", wav_bytes, "audio/wav")},
        data={"language": "Kannada-English (Code-mixed)"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["detected_language"] == "kn"
    assert body["duration_s"] == pytest.approx(0.8, abs=0.05)
    assert body["model"] == "indic-transcribe-core"
    assert "ಅಮೋಕ್ಸಿಸಿಲಿನ್" in body["transcript"]

    bad_ext = client.post(
        "/api/transcribe",
        files={"audio": ("bad.txt", b"not audio", "text/plain")},
    )
    assert bad_ext.status_code == 400

    empty_file = client.post(
        "/api/transcribe",
        files={"audio": ("empty.wav", b"", "audio/wav")},
    )
    assert empty_file.status_code == 400


def test_analyze_generic_drug_and_safety_flags(api_client: tuple[TestClient, FakeGPUPipelineManager]) -> None:
    client, fake_gpu = api_client

    # Consent false -> 400
    no_consent = client.post(
        "/api/analyze",
        json={
            "worker_id": "ASHA-01",
            "household_code": "HH-11",
            "ward": "WARD-2",
            "visit_week": "2026-W49",
            "domain": "Human",
            "subject_or_setting": "Adult",
            "language": "kn",
            "report_text": "ಆಂಟಿಬಯೋಟಿಕ್ ತಗೊಂಡಿಲ್ಲ",
            "consent": False,
        },
    )
    assert no_consent.status_code == 400

    # Generic antibiotic + denied + ungrounded quote
    fake_gpu.llm_output = LLMExtractionOutput(
        reasoning="Speaker denied taking an unspecified antibiotic.",
        domain="Human",
        drug_name="ಆಂಟಿಬಯೋಟಿಕ್",
        drug_class="Antibacterial",
        access_source="unmentioned",
        risk_behaviour="none_reported",
        stated_belief=None,
        exposure_or_disposal_route=None,
        event_timing=None,
        assertion_status="denied",
        symptoms=["fever"],
        dose_unit=None,
        duration_days=None,
        supporting_quote="hallucinated quote not in text",
        uncertainty_flag=False,
        categories=[],
    )
    resp = client.post(
        "/api/analyze",
        json={
            "worker_id": "ASHA-01",
            "household_code": "HH-11",
            "ward": "WARD-2",
            "visit_week": "2026-W49",
            "domain": "Human",
            "subject_or_setting": "Adult",
            "language": "kn",
            "report_text": "ಜ್ವರ ಇತ್ತು ಆದರೆ ಆಂಟಿಬಯೋಟಿಕ್ ತಗೊಂಡಿಲ್ಲ",
            "consent": True,
        },
    )
    assert resp.status_code == 200
    rec = resp.json()
    assert rec["visit_context"]["signal_id"].startswith("AMP-")
    assert rec["reported_evidence"]["drug_name"] is None
    assert rec["terminology"]["rxnorm"] is None
    assert rec["audit_trail"]["review_status"] == "pending_review"
    assert rec["audit_trail"]["uncertainty_flag"] is True
    assert "ungrounded_quote" in rec["safety_flags"]
    assert "negated_or_denied" in rec["safety_flags"]
    assert "unverified_human_review_required" in rec["safety_flags"]


def test_intake_audio_review_gate_and_fhir_export(
    api_client: tuple[TestClient, FakeGPUPipelineManager],
) -> None:
    client, _ = api_client
    wav_bytes = _make_wav_bytes(duration_s=0.7)

    intake_resp = client.post(
        "/api/intake-audio",
        files={"audio": ("visit.wav", wav_bytes, "audio/wav")},
        data={
            "worker_id": "ASHA-09",
            "household_code": "HH-208",
            "ward": "WARD-5",
            "visit_week": "2026-W49",
            "domain": "Human",
            "subject_or_setting": "Adult male",
            "language": "Kannada-English (Code-mixed)",
            "consent": "true",
        },
    )
    assert intake_resp.status_code == 200
    intake = intake_resp.json()
    signal_id = intake["visit_context"]["signal_id"]
    assert intake["reported_evidence"]["drug_name"] == "amoxicillin"
    assert intake["terminology"]["rxnorm"]["code"] == "723"
    assert intake["audit_trail"]["review_status"] == "pending_review"
    assert "ungrounded_quote" not in intake["safety_flags"]
    assert intake["asr_meta"]["detected_language"] == "kn"

    # Ward analytics gated before review approval
    wards_before = client.get("/api/analytics/wards").json()
    assert len(wards_before) == 1
    assert wards_before[0]["pending_reports"] == 1
    assert wards_before[0]["approved_reports"] == 0
    assert wards_before[0]["flagged_count"] == 0

    wards_unapproved = client.get("/api/analytics/wards?approved_only=false").json()
    assert wards_unapproved[0]["flagged_count"] == 1

    # List & get reports
    listed = client.get("/api/reports?review_status=pending_review&ward=WARD-5").json()
    assert len(listed) == 1
    assert listed[0]["visit_context"]["signal_id"] == signal_id

    fetched = client.get(f"/api/reports/{signal_id}")
    assert fetched.status_code == 200
    assert client.get("/api/reports/DOES-NOT-EXIST").status_code == 404

    # Invalid override field -> 400
    bad_review = client.patch(
        f"/api/reports/{signal_id}/review",
        json={
            "review_status": "approved",
            "reviewed_by": "MO-01",
            "overrides": {"nonexistent_field": "x"},
        },
    )
    assert bad_review.status_code == 400

    # Approve with drug override -> re-resolves RxNorm to azithromycin (18631)
    review_resp = client.patch(
        f"/api/reports/{signal_id}/review",
        json={
            "review_status": "approved",
            "reviewed_by": "MO-01",
            "review_notes": "Corrected drug to azithromycin",
            "overrides": {"drug_name": "azithromycin"},
        },
    )
    assert review_resp.status_code == 200
    reviewed = review_resp.json()
    assert reviewed["audit_trail"]["review_status"] == "approved"
    assert reviewed["terminology"]["rxnorm"]["code"] == "18631"

    # Approved report now counted in ward analytics
    wards_after = client.get("/api/analytics/wards").json()
    assert wards_after[0]["approved_reports"] == 1
    assert wards_after[0]["flagged_count"] == 1
    assert wards_after[0]["drug_class_counts"] == {"Antibacterial": 1}

    # FHIR R4 bundle export
    fhir_resp = client.get(f"/api/reports/{signal_id}/fhir")
    assert fhir_resp.status_code == 200
    bundle = fhir_resp.json()
    assert bundle["resourceType"] == "Bundle"
    resources = {e["resource"]["resourceType"]: e["resource"] for e in bundle["entry"]}
    assert resources["MedicationStatement"]["medicationCodeableConcept"]["coding"][0]["code"] == "18631"
    assert resources["Observation"]["status"] == "final"
    assert client.get("/api/reports/NOPE/fhir").status_code == 404


def test_gpu_manager_vram_handoff_and_preprocess_audio(tmp_path: Path) -> None:
    events: list[str] = []

    class DummyASR:
        backend = "indic-transcribe-core"
        model_dir = Path("/mock")
        is_loaded = False

        def transcribe(self, wav_path: Path, language: str = "kn") -> dict[str, Any]:
            self.is_loaded = True
            events.append("asr.transcribe")
            return {"transcript": "test", "detected_language": "kn", "model": self.backend, "latency_s": 0.1}

        def unload(self) -> None:
            self.is_loaded = False
            events.append("asr.unload")

    class DummyLLM:
        model_path = "/mock/gemma.gguf"
        base_url = None
        is_running = False

        def stop(self) -> None:
            self.is_running = False
            events.append("llm.stop")

        def extract_structured_signal(self, **kwargs: Any) -> LLMExtractionOutput:
            self.is_running = True
            events.append("llm.extract")
            return FakeGPUPipelineManager().llm_output

    manager = GPUPipelineManager(asr_engine=DummyASR(), llm_client=DummyLLM(), keep_both_loaded=False)
    wav_in = tmp_path / "in.wav"
    wav_out = tmp_path / "out.wav"
    wav_in.write_bytes(_make_wav_bytes(duration_s=0.6))
    total_s, speech_s = preprocess_audio(wav_in, wav_out)
    assert total_s == pytest.approx(0.6, abs=0.05)
    assert speech_s >= 0.0
    assert wav_out.exists()

    manager.intake_audio(wav_out, language="kn", domain_hint="Human")
    assert events == ["llm.stop", "asr.transcribe", "asr.unload", "llm.extract"]
