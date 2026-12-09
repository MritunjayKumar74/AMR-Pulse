"""FastAPI server for AMR Pulse local Kannada ASR, extraction, review, and FHIR export."""

from __future__ import annotations

import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app import db
from app.asr import preprocess_audio
from app.fhir import to_fhir_bundle
from app.gpu_manager import GPUPipelineManager
from app.pipeline import analyze_and_store
from app.schemas import (
    AMRReportRecord,
    DomainType,
    ReviewStatusType,
    ReviewUpdateRequest,
    WardSummary,
)

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".webm", ".m4a", ".ogg"}
CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
]


class ASRMetadata(BaseModel):
    """Metadata returned from audio preprocessing and ASR inference."""

    transcript: str
    detected_language: str
    duration_s: float
    speech_s: float
    model: str
    latency_s: float


class AnalyzeRequest(BaseModel):
    """JSON request body for text-based AMR signal extraction."""

    worker_id: str = Field(..., min_length=1)
    household_code: str = Field(..., min_length=1)
    ward: str = Field(..., min_length=1)
    visit_week: str = Field(..., min_length=1)
    domain: DomainType
    subject_or_setting: str = Field(..., min_length=1)
    language: str = Field(..., min_length=1)
    report_text: str = Field(..., min_length=1)
    consent: bool = True


class IntakeAudioResponse(AMRReportRecord):
    """Persisted AMRReportRecord augmented with ASR execution metadata."""

    asr_meta: ASRMetadata


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize SQLite schema and manage GPU worker lifecycle."""
    db.init_db()
    if not hasattr(app.state, "gpu_manager") or app.state.gpu_manager is None:
        app.state.gpu_manager = GPUPipelineManager()
    try:
        yield
    finally:
        manager: GPUPipelineManager | None = getattr(app.state, "gpu_manager", None)
        if manager is not None:
            manager.shutdown()


app = FastAPI(
    title="AMR Pulse API",
    version="0.2.0",
    description="Local-first Kannada ASR, constrained Gemma 4 E4B extraction, and FHIR R4 export.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_gpu_manager(request: Request) -> GPUPipelineManager:
    """Return app-scoped GPUPipelineManager, initializing lazily if needed."""
    manager = getattr(request.app.state, "gpu_manager", None)
    if manager is None:
        manager = GPUPipelineManager()
        request.app.state.gpu_manager = manager
    return manager


async def _save_and_preprocess_audio(upload: UploadFile, tmp_dir: Path) -> tuple[Path, float, float]:
    """Validate uploaded audio, persist to temp storage, and normalize to 16 kHz mono WAV."""
    suffix = Path(upload.filename or "audio.wav").suffix.lower() or ".wav"
    if suffix not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format '{suffix}'. Allowed: {sorted(ALLOWED_AUDIO_EXTENSIONS)}",
        )

    raw_bytes = await upload.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

    raw_path = tmp_dir / f"input{suffix}"
    wav_path = tmp_dir / "preprocessed_16k.wav"
    raw_path.write_bytes(raw_bytes)

    try:
        duration_s, speech_s = await run_in_threadpool(preprocess_audio, raw_path, wav_path)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return wav_path, duration_s, speech_s


@app.get("/api/health")
def health_check(request: Request) -> dict[str, Any]:
    """Return service health, active ASR/LLM configuration, and GPU status."""
    manager = _get_gpu_manager(request)
    return {"status": "ok", **manager.status()}


@app.post("/api/transcribe", response_model=ASRMetadata)
async def transcribe_audio_endpoint(
    request: Request,
    audio: UploadFile = File(...),
    language: str = Form("Kannada-English (Code-mixed)"),
) -> ASRMetadata:
    """Convert uploaded audio to 16 kHz mono WAV, run VAD, and transcribe locally."""
    manager = _get_gpu_manager(request)
    with tempfile.TemporaryDirectory(prefix="amr_transcribe_") as tmp:
        wav_path, duration_s, speech_s = await _save_and_preprocess_audio(audio, Path(tmp))
        asr_res = await run_in_threadpool(manager.transcribe_audio, wav_path, language)

    return ASRMetadata(
        transcript=asr_res["transcript"],
        detected_language=asr_res["detected_language"],
        duration_s=duration_s,
        speech_s=speech_s,
        model=asr_res["model"],
        latency_s=asr_res["latency_s"],
    )


@app.post("/api/analyze", response_model=AMRReportRecord)
async def analyze_text_endpoint(request: Request, payload: AnalyzeRequest) -> AMRReportRecord:
    """Extract structured AMR evidence from text and store as pending_review."""
    if not payload.consent:
        raise HTTPException(status_code=400, detail="Participant consent is required before analysis.")
    if not payload.report_text.strip():
        raise HTTPException(status_code=400, detail="report_text must not be empty.")

    manager = _get_gpu_manager(request)
    return await run_in_threadpool(
        analyze_and_store,
        worker_id=payload.worker_id,
        household_code=payload.household_code,
        ward=payload.ward,
        visit_week=payload.visit_week,
        domain=payload.domain,
        subject_or_setting=payload.subject_or_setting,
        language=payload.language,
        report_text=payload.report_text,
        gpu_manager=manager,
    )


@app.post("/api/intake-audio", response_model=IntakeAudioResponse)
async def intake_audio_endpoint(
    request: Request,
    audio: UploadFile = File(...),
    worker_id: str = Form(...),
    household_code: str = Form(...),
    ward: str = Form(...),
    visit_week: str = Form(...),
    domain: DomainType = Form(...),
    subject_or_setting: str = Form(...),
    language: str = Form("Kannada-English (Code-mixed)"),
    consent: bool = Form(True),
) -> IntakeAudioResponse:
    """Transcribe uploaded audio, run constrained LLM extraction, and store pending report."""
    if not consent:
        raise HTTPException(status_code=400, detail="Participant consent is required before intake.")

    manager = _get_gpu_manager(request)
    with tempfile.TemporaryDirectory(prefix="amr_intake_") as tmp:
        wav_path, duration_s, speech_s = await _save_and_preprocess_audio(audio, Path(tmp))
        asr_res, llm_out = await run_in_threadpool(
            manager.intake_audio,
            wav_path,
            language,
            domain,
        )

    transcript = asr_res["transcript"].strip()
    if not transcript:
        raise HTTPException(status_code=422, detail="ASR produced an empty transcript from audio.")

    record = await run_in_threadpool(
        analyze_and_store,
        worker_id=worker_id,
        household_code=household_code,
        ward=ward,
        visit_week=visit_week,
        domain=domain,
        subject_or_setting=subject_or_setting,
        language=language,
        report_text=transcript,
        gpu_manager=manager,
        llm_output=llm_out,
    )
    asr_meta = ASRMetadata(
        transcript=transcript,
        detected_language=asr_res["detected_language"],
        duration_s=duration_s,
        speech_s=speech_s,
        model=asr_res["model"],
        latency_s=asr_res["latency_s"],
    )
    return IntakeAudioResponse(**record.model_dump(), asr_meta=asr_meta)


@app.get("/api/reports", response_model=list[AMRReportRecord])
def list_reports_endpoint(
    review_status: ReviewStatusType | None = None,
    ward: str | None = None,
) -> list[AMRReportRecord]:
    """List persisted AMR reports optionally filtered by review_status and ward."""
    return db.list_reports(review_status=review_status, ward=ward)


@app.get("/api/reports/{signal_id}", response_model=AMRReportRecord)
def get_report_endpoint(signal_id: str) -> AMRReportRecord:
    """Fetch a single AMR report by signal_id."""
    record = db.get_report(signal_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Report '{signal_id}' not found.")
    return record


@app.patch("/api/reports/{signal_id}/review", response_model=AMRReportRecord)
def review_report_endpoint(signal_id: str, payload: ReviewUpdateRequest) -> AMRReportRecord:
    """Approve or reject a report and optionally apply reviewer field overrides."""
    try:
        updated = db.update_review(
            signal_id=signal_id,
            status=payload.review_status,
            reviewer=payload.reviewed_by,
            notes=payload.review_notes,
            overrides=payload.overrides,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if updated is None:
        raise HTTPException(status_code=404, detail=f"Report '{signal_id}' not found.")
    return updated


@app.get("/api/reports/{signal_id}/fhir")
def export_fhir_endpoint(signal_id: str) -> dict[str, Any]:
    """Export an AMR report as an HL7 FHIR R4 collection Bundle."""
    record = db.get_report(signal_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Report '{signal_id}' not found.")
    return to_fhir_bundle(record)


@app.get("/api/analytics/wards", response_model=list[WardSummary])
def ward_analytics_endpoint(approved_only: bool = True) -> list[WardSummary]:
    """Return ward-level surveillance counts, gated to approved reports by default."""
    return db.get_ward_summaries(approved_only=approved_only)
