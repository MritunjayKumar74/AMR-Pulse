"""Pydantic schemas and deterministic verification helpers for AMR Pulse."""

from __future__ import annotations

import string
import unicodedata
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

DomainType = Literal["Human", "Animal", "Environment"]
DrugClassType = Literal[
    "Antibacterial",
    "Antifungal",
    "Antiviral",
    "Antiparasitic",
    "Non-antimicrobial",
    "Unknown",
]
AssertionStatusType = Literal["reported", "denied", "uncertain", "unmentioned"]
ReviewStatusType = Literal["pending_review", "approved", "rejected"]

_OUTER_STRIP_CHARS = (
    string.whitespace
    + string.punctuation
    + "\u201c\u201d\u2018\u2019\u0964\u0965\u2026"
)


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def verify_quote_grounding(quote: str, transcript: str) -> bool:
    """Return True iff the non-empty, NFC-normalized quote appears in transcript."""
    if not quote or not transcript:
        return False
    norm_transcript = unicodedata.normalize("NFC", transcript)
    norm_quote = unicodedata.normalize("NFC", quote).strip(_OUTER_STRIP_CHARS)
    if not norm_quote:
        return False
    return norm_quote in norm_transcript


class VisitContext(BaseModel):
    """Six-field surveillance visit context for an AMR signal."""

    signal_id: str = Field(..., min_length=1)
    household_code: str = Field(..., min_length=1)
    ward: str = Field(..., min_length=1)
    visit_week: str = Field(..., min_length=1)
    domain: DomainType
    subject_or_setting: str = Field(..., min_length=1)


class ReportedEvidence(BaseModel):
    """Eight-field reported antimicrobial evidence extracted from a visit."""

    drug_name: str | None = None
    drug_class: DrugClassType = "Unknown"
    access_source: str = "unmentioned"
    risk_behaviour: str = "none_reported"
    stated_belief: str | None = None
    exposure_or_disposal_route: str | None = None
    event_timing: str | None = None
    assertion_status: AssertionStatusType = "unmentioned"


class AuditTrail(BaseModel):
    """Four-field audit trail enforcing quote grounding and human review."""

    supporting_quote: str = ""
    uncertainty_flag: bool = False
    review_status: ReviewStatusType = "pending_review"
    model_schema_version: str = "amr-pulse-v1"


class LLMExtractionOutput(BaseModel):
    """Strict JSON Schema target for constrained decoding via llama-server."""

    reasoning: str
    domain: DomainType
    drug_name: str | None = None
    drug_class: DrugClassType
    access_source: str
    risk_behaviour: str
    stated_belief: str | None = None
    exposure_or_disposal_route: str | None = None
    event_timing: str | None = None
    assertion_status: AssertionStatusType
    symptoms: list[str] = Field(default_factory=list)
    dose_unit: str | None = None
    duration_days: float | None = None
    supporting_quote: str
    uncertainty_flag: bool
    categories: list[str] = Field(default_factory=list)


class CodingEntry(BaseModel):
    """Standardized clinical coding entry (RxNorm, SNOMED CT, ICD-10-CM, UCUM)."""

    system: str
    code: str
    display: str


class SymptomBinding(BaseModel):
    """Resolved SNOMED CT and ICD-10-CM bindings for a reported symptom."""

    term: str
    snomed: CodingEntry | None = None
    icd10cm: CodingEntry | None = None


class TerminologyBindings(BaseModel):
    """Structured C4M terminology bindings resolved from reported entities."""

    canonical_drug_name: str | None = None
    drug_class: DrugClassType | None = None
    rxnorm: CodingEntry | None = None
    symptoms: list[SymptomBinding] = Field(default_factory=list)
    dose_unit_ucum: CodingEntry | None = None
    duration_ucum: CodingEntry | None = None
    duration_days: float | None = None


class AMRReportRecord(BaseModel):
    """Full persisted AMR Pulse report combining the 18-field signal and metadata."""

    visit_context: VisitContext
    reported_evidence: ReportedEvidence
    audit_trail: AuditTrail
    worker_id: str = Field(..., min_length=1)
    language: str = Field(..., min_length=1)
    transcript: str = Field(..., min_length=1)
    symptoms: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    dose_unit: str | None = None
    duration_days: float | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    review_notes: str | None = None
    terminology: TerminologyBindings = Field(default_factory=TerminologyBindings)
    safety_flags: list[str] = Field(default_factory=list)


class ReviewUpdateRequest(BaseModel):
    """Human-in-the-loop review decision and optional field overrides."""

    review_status: ReviewStatusType
    reviewed_by: str = Field(..., min_length=1)
    review_notes: str | None = None
    overrides: dict[str, Any] | None = None


class WardSummary(BaseModel):
    """Aggregated ward-level surveillance metrics gated by human approval."""

    ward: str
    total_reports: int = 0
    approved_reports: int = 0
    pending_reports: int = 0
    rejected_reports: int = 0
    flagged_count: int = 0
    drug_class_counts: dict[str, int] = Field(default_factory=dict)
    category_counts: dict[str, int] = Field(default_factory=dict)
