"""SQLite persistence and ward-level review-gated aggregation for AMR Pulse."""

from __future__ import annotations

import os
import sqlite3
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.ontology import resolve_terminology
from app.schemas import (
    AMRReportRecord,
    AuditTrail,
    ReportedEvidence,
    ReviewStatusType,
    VisitContext,
    WardSummary,
    utc_now_iso,
)

_DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "amr_pulse.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS amr_reports (
    signal_id TEXT PRIMARY KEY,
    household_code TEXT NOT NULL,
    ward TEXT NOT NULL,
    visit_week TEXT NOT NULL,
    domain TEXT NOT NULL,
    review_status TEXT NOT NULL,
    drug_name TEXT,
    drug_class TEXT NOT NULL,
    assertion_status TEXT NOT NULL,
    worker_id TEXT NOT NULL,
    language TEXT NOT NULL,
    created_at TEXT NOT NULL,
    reviewed_by TEXT,
    reviewed_at TEXT,
    record_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_amr_reports_review_status
    ON amr_reports (review_status);

CREATE INDEX IF NOT EXISTS idx_amr_reports_ward
    ON amr_reports (ward);

CREATE INDEX IF NOT EXISTS idx_amr_reports_created_at
    ON amr_reports (created_at);
"""

_NON_FLAGGED_BEHAVIOURS = {"", "none", "none_reported", "none reported", "no_misuse", "no misuse"}


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve SQLite database path from explicit argument, AMR_DB_PATH env var, or default."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("AMR_DB_PATH")
    if env_path:
        return Path(env_path)
    return _DEFAULT_DB_PATH


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a context-managed SQLite connection with row access and foreign keys enabled."""
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    """Initialize SQLite tables and indexes if they do not exist."""
    target = resolve_db_path(db_path)
    with get_connection(target) as conn:
        conn.executescript(_SCHEMA_SQL)
    return target


def _row_to_record(row: sqlite3.Row) -> AMRReportRecord:
    """Deserialize a database row into an AMRReportRecord."""
    return AMRReportRecord.model_validate_json(row["record_json"])


def _is_flagged_record(record: AMRReportRecord) -> bool:
    """Return True if the record represents a flagged AMR surveillance signal."""
    if record.reported_evidence.assertion_status == "denied":
        return False
    if record.categories:
        return True
    behaviour = record.reported_evidence.risk_behaviour.strip().lower()
    return behaviour not in _NON_FLAGGED_BEHAVIOURS


def create_report(
    record: AMRReportRecord,
    db_path: str | Path | None = None,
) -> AMRReportRecord:
    """Insert a new AMRReportRecord into SQLite and return the stored record."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO amr_reports (
                signal_id, household_code, ward, visit_week, domain,
                review_status, drug_name, drug_class, assertion_status,
                worker_id, language, created_at, reviewed_by, reviewed_at, record_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.visit_context.signal_id,
                record.visit_context.household_code,
                record.visit_context.ward,
                record.visit_context.visit_week,
                record.visit_context.domain,
                record.audit_trail.review_status,
                record.reported_evidence.drug_name,
                record.reported_evidence.drug_class,
                record.reported_evidence.assertion_status,
                record.worker_id,
                record.language,
                record.created_at,
                record.reviewed_by,
                record.reviewed_at,
                record.model_dump_json(),
            ),
        )
    return record


def get_report(
    signal_id: str,
    db_path: str | Path | None = None,
) -> AMRReportRecord | None:
    """Fetch a single AMRReportRecord by signal_id, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT record_json FROM amr_reports WHERE signal_id = ?",
            (signal_id,),
        ).fetchone()
    if row is None:
        return None
    return _row_to_record(row)


def list_reports(
    review_status: ReviewStatusType | None = None,
    ward: str | None = None,
    db_path: str | Path | None = None,
) -> list[AMRReportRecord]:
    """List AMRReportRecord entries filtered optionally by review_status and/or ward."""
    clauses: list[str] = []
    params: list[Any] = []
    if review_status is not None:
        clauses.append("review_status = ?")
        params.append(review_status)
    if ward is not None:
        clauses.append("ward = ?")
        params.append(ward)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT record_json FROM amr_reports {where_sql} ORDER BY created_at DESC"

    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_record(row) for row in rows]


def _apply_overrides(record: AMRReportRecord, overrides: dict[str, Any]) -> AMRReportRecord:
    """Apply reviewer field overrides to nested signal sections and re-resolve terminology."""
    data = record.model_dump()
    visit_fields = set(VisitContext.model_fields) - {"signal_id"}
    evidence_fields = set(ReportedEvidence.model_fields)
    audit_fields = set(AuditTrail.model_fields) - {"review_status"}
    top_fields = {"symptoms", "categories", "dose_unit", "duration_days", "safety_flags"}

    terminology_dirty = False
    for key, value in overrides.items():
        if key in visit_fields:
            data["visit_context"][key] = value
        elif key in evidence_fields:
            data["reported_evidence"][key] = value
            if key == "drug_name":
                terminology_dirty = True
        elif key in audit_fields:
            data["audit_trail"][key] = value
        elif key in top_fields:
            data[key] = value
            if key in {"symptoms", "dose_unit", "duration_days"}:
                terminology_dirty = True
        else:
            raise ValueError(f"Unsupported override field: {key}")

    updated = AMRReportRecord.model_validate(data)
    if terminology_dirty:
        bindings, resolved_class = resolve_terminology(
            updated.reported_evidence.drug_name,
            updated.symptoms,
            updated.dose_unit,
            updated.duration_days,
        )
        updated.terminology = bindings
        if "drug_class" not in overrides and resolved_class is not None:
            updated.reported_evidence.drug_class = resolved_class
    return updated


def update_review(
    signal_id: str,
    status: ReviewStatusType,
    reviewer: str,
    notes: str | None = None,
    overrides: dict[str, Any] | None = None,
    db_path: str | Path | None = None,
) -> AMRReportRecord | None:
    """Update human review status, metadata, and optional overrides for a report."""
    existing = get_report(signal_id, db_path=db_path)
    if existing is None:
        return None

    updated = _apply_overrides(existing, overrides) if overrides else existing.model_copy(deep=True)
    updated.audit_trail.review_status = status
    updated.reviewed_by = reviewer
    updated.reviewed_at = utc_now_iso()
    updated.review_notes = notes

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE amr_reports
               SET household_code = ?,
                   ward = ?,
                   visit_week = ?,
                   domain = ?,
                   review_status = ?,
                   drug_name = ?,
                   drug_class = ?,
                   assertion_status = ?,
                   reviewed_by = ?,
                   reviewed_at = ?,
                   record_json = ?
             WHERE signal_id = ?
            """,
            (
                updated.visit_context.household_code,
                updated.visit_context.ward,
                updated.visit_context.visit_week,
                updated.visit_context.domain,
                updated.audit_trail.review_status,
                updated.reported_evidence.drug_name,
                updated.reported_evidence.drug_class,
                updated.reported_evidence.assertion_status,
                updated.reviewed_by,
                updated.reviewed_at,
                updated.model_dump_json(),
                signal_id,
            ),
        )
    return updated


def get_ward_summaries(
    approved_only: bool = True,
    db_path: str | Path | None = None,
) -> list[WardSummary]:
    """Aggregate ward-level surveillance counts, enforcing human approval gating by default."""
    reports = list_reports(db_path=db_path)
    by_ward: dict[str, list[AMRReportRecord]] = {}
    for report in reports:
        by_ward.setdefault(report.visit_context.ward, []).append(report)

    summaries: list[WardSummary] = []
    for ward in sorted(by_ward):
        ward_reports = by_ward[ward]
        approved_count = sum(1 for r in ward_reports if r.audit_trail.review_status == "approved")
        pending_count = sum(1 for r in ward_reports if r.audit_trail.review_status == "pending_review")
        rejected_count = sum(1 for r in ward_reports if r.audit_trail.review_status == "rejected")

        eligible = [
            r
            for r in ward_reports
            if (
                r.audit_trail.review_status == "approved"
                if approved_only
                else r.audit_trail.review_status != "rejected"
            )
        ]

        flagged_count = sum(1 for r in eligible if _is_flagged_record(r))
        drug_class_counts = Counter(r.reported_evidence.drug_class for r in eligible)
        category_counts: Counter[str] = Counter()
        for r in eligible:
            category_counts.update(r.categories)

        summaries.append(
            WardSummary(
                ward=ward,
                total_reports=len(ward_reports),
                approved_reports=approved_count,
                pending_reports=pending_count,
                rejected_reports=rejected_count,
                flagged_count=flagged_count,
                drug_class_counts=dict(drug_class_counts),
                category_counts=dict(category_counts),
            )
        )
    return summaries
