"""End-to-end AMR signal extraction, normalization, grounding, and persistence pipeline."""

from __future__ import annotations

import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from app import db
from app.gpu_manager import GPUPipelineManager
from app.ontology import resolve_terminology
from app.schemas import (
    AMRReportRecord,
    AuditTrail,
    DomainType,
    LLMExtractionOutput,
    ReportedEvidence,
    VisitContext,
    verify_quote_grounding,
)

_GENERIC_DRUG_TOKENS = frozenset(
    {
        "",
        "none",
        "null",
        "n/a",
        "na",
        "unknown",
        "unspecified",
        "antibiotic",
        "antibiotics",
        "antimicrobial",
        "antimicrobials",
        "medicine",
        "tablet",
        "tablets",
        "syrup",
        "ಆಂಟಿಬಯೋಟಿಕ್",
        "ಆಂಟಿಬಯೋಟಿಕ್ಸ್",
        "ಔಷಧಿ",
        "ಮಾತ್ರೆ",
        "ಮಾತ್ರೆಗಳು",
    }
)


def normalize_drug_name(raw_drug: str | None) -> str | None:
    """Return None for empty/generic antibiotic placeholders, else cleaned drug string."""
    if raw_drug is None:
        return None
    cleaned = unicodedata.normalize("NFC", raw_drug).strip()
    if cleaned.casefold() in _GENERIC_DRUG_TOKENS:
        return None
    return cleaned


def _generate_signal_id(db_path: str | Path | None = None) -> str:
    """Generate a sequential unique signal ID in AMP-YYYYMMDD-XXXX format."""
    date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    prefix = f"AMP-{date_tag}-"
    with db.get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT signal_id FROM amr_reports WHERE signal_id LIKE ?",
            (f"{prefix}%",),
        ).fetchall()

    max_seq = 0
    existing = {row["signal_id"] for row in rows}
    for sid in existing:
        tail = sid[len(prefix) :]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))

    seq = max_seq + 1
    candidate = f"{prefix}{seq:04d}"
    while candidate in existing:
        seq += 1
        candidate = f"{prefix}{seq:04d}"
    return candidate


def _collect_safety_flags(llm_out: LLMExtractionOutput, quote_grounded: bool) -> list[str]:
    """Build deterministic audit safety flags for human reviewers."""
    flags: list[str] = []
    if not quote_grounded:
        flags.append("ungrounded_quote")
    if llm_out.assertion_status == "denied":
        flags.append("negated_or_denied")
    if llm_out.assertion_status == "uncertain" or llm_out.uncertainty_flag:
        flags.append("uncertain_claim")
    flags.append("unverified_human_review_required")
    return flags


def analyze_and_store(
    *,
    worker_id: str,
    household_code: str,
    ward: str,
    visit_week: str,
    domain: DomainType,
    subject_or_setting: str,
    language: str,
    report_text: str,
    gpu_manager: GPUPipelineManager,
    llm_output: LLMExtractionOutput | None = None,
    db_path: str | Path | None = None,
) -> AMRReportRecord:
    """Extract structured AMR evidence, bind C4M ontology codes, check grounding, and store."""
    transcript = unicodedata.normalize("NFC", report_text).strip()
    if not transcript:
        raise ValueError("report_text must not be empty")

    extracted = llm_output or gpu_manager.extract_signal(
        transcript=transcript,
        domain_hint=domain,
        language=language,
    )

    normalized_drug = normalize_drug_name(extracted.drug_name)
    bindings, resolved_class = resolve_terminology(
        drug_name=normalized_drug,
        symptoms=extracted.symptoms,
        dose_unit=extracted.dose_unit,
        duration_days=extracted.duration_days,
    )

    quote_ok = verify_quote_grounding(extracted.supporting_quote, transcript)
    safety_flags = _collect_safety_flags(extracted, quote_ok)
    signal_id = _generate_signal_id(db_path=db_path)

    record = AMRReportRecord(
        visit_context=VisitContext(
            signal_id=signal_id,
            household_code=household_code.strip(),
            ward=ward.strip(),
            visit_week=visit_week.strip(),
            domain=domain,
            subject_or_setting=subject_or_setting.strip(),
        ),
        reported_evidence=ReportedEvidence(
            drug_name=bindings.canonical_drug_name or normalized_drug,
            drug_class=resolved_class or extracted.drug_class,
            access_source=extracted.access_source.strip() or "unmentioned",
            risk_behaviour=extracted.risk_behaviour.strip() or "none_reported",
            stated_belief=extracted.stated_belief,
            exposure_or_disposal_route=extracted.exposure_or_disposal_route,
            event_timing=extracted.event_timing,
            assertion_status=extracted.assertion_status,
        ),
        audit_trail=AuditTrail(
            supporting_quote=extracted.supporting_quote.strip(),
            uncertainty_flag=bool(extracted.uncertainty_flag or not quote_ok),
            review_status="pending_review",
            model_schema_version="amr-pulse-v1",
        ),
        worker_id=worker_id.strip(),
        language=language.strip(),
        transcript=transcript,
        symptoms=[s.strip() for s in extracted.symptoms if s.strip()],
        categories=[c.strip() for c in extracted.categories if c.strip()],
        dose_unit=extracted.dose_unit,
        duration_days=extracted.duration_days,
        terminology=bindings,
        safety_flags=safety_flags,
    )

    return db.create_report(record, db_path=db_path)
