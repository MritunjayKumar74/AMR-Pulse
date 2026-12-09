"""HL7 FHIR R4 Bundle mapper for AMR Pulse surveillance records."""

from __future__ import annotations

from typing import Any

from app.schemas import AMRReportRecord, SymptomBinding

_COMPLETED_TIMING_KEYWORDS = (
    "completed",
    "finished",
    "stopped",
    "discontinued",
    "past",
    "ago",
    "previous",
    "last week",
    "earlier",
)


def _map_medication_status(record: AMRReportRecord) -> str:
    """Map AMR assertion_status and timing/risk cues to FHIR R4 MedicationStatement.status."""
    assertion = record.reported_evidence.assertion_status
    if assertion == "denied":
        return "not-taken"
    if assertion in ("uncertain", "unmentioned"):
        return "unknown"

    timing_text = " ".join(
        part
        for part in (
            record.reported_evidence.event_timing or "",
            record.reported_evidence.risk_behaviour or "",
        )
    ).lower()
    if any(kw in timing_text for kw in _COMPLETED_TIMING_KEYWORDS):
        return "completed"
    return "active"


def _subject_reference(record: AMRReportRecord) -> dict[str, str]:
    """Build a de-identified FHIR subject display reference."""
    vc = record.visit_context
    return {
        "display": f"{vc.domain} ({vc.subject_or_setting}) - Household {vc.household_code}, Ward {vc.ward}"
    }


def _quote_note(record: AMRReportRecord) -> list[dict[str, str]]:
    """Return a FHIR Annotation list containing the supporting quote if present."""
    quote = record.audit_trail.supporting_quote.strip()
    if not quote:
        return []
    return [{"text": quote}]


def _build_medication_statement(record: AMRReportRecord) -> dict[str, Any] | None:
    """Construct a FHIR R4 MedicationStatement resource when a drug is referenced."""
    drug_name = record.reported_evidence.drug_name
    rxnorm = record.terminology.rxnorm
    if not drug_name and rxnorm is None:
        return None

    coding: list[dict[str, str]] = []
    if rxnorm is not None:
        coding.append(
            {
                "system": rxnorm.system,
                "code": rxnorm.code,
                "display": rxnorm.display,
            }
        )

    med_concept: dict[str, Any] = {"text": drug_name or (rxnorm.display if rxnorm else "")}
    if coding:
        med_concept["coding"] = coding

    resource: dict[str, Any] = {
        "resourceType": "MedicationStatement",
        "id": f"med-{record.visit_context.signal_id}",
        "status": _map_medication_status(record),
        "medicationCodeableConcept": med_concept,
        "subject": _subject_reference(record),
    }

    if record.reported_evidence.event_timing:
        resource["effectiveString"] = record.reported_evidence.event_timing

    dose_ucum = record.terminology.dose_unit_ucum
    if dose_ucum is not None or record.dose_unit:
        dose_entry: dict[str, Any] = {"text": record.dose_unit or (dose_ucum.display if dose_ucum else "")}
        if dose_ucum is not None:
            dose_entry["doseAndRate"] = [
                {
                    "doseQuantity": {
                        "unit": dose_ucum.display,
                        "system": dose_ucum.system,
                        "code": dose_ucum.code,
                    }
                }
            ]
        resource["dosage"] = [dose_entry]

    note = _quote_note(record)
    if note:
        resource["note"] = note

    return resource


def _build_condition(
    record: AMRReportRecord,
    symptom: SymptomBinding,
    index: int,
) -> dict[str, Any]:
    """Construct a FHIR R4 Condition resource with SNOMED CT and ICD-10-CM codings."""
    coding: list[dict[str, str]] = []
    if symptom.snomed is not None:
        coding.append(
            {
                "system": symptom.snomed.system,
                "code": symptom.snomed.code,
                "display": symptom.snomed.display,
            }
        )
    if symptom.icd10cm is not None:
        coding.append(
            {
                "system": symptom.icd10cm.system,
                "code": symptom.icd10cm.code,
                "display": symptom.icd10cm.display,
            }
        )

    ver_code = "refuted" if record.reported_evidence.assertion_status == "denied" else "unconfirmed"
    code_obj: dict[str, Any] = {"text": symptom.term}
    if coding:
        code_obj["coding"] = coding

    resource: dict[str, Any] = {
        "resourceType": "Condition",
        "id": f"cond-{record.visit_context.signal_id}-{index}",
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "code": "active",
                }
            ]
        },
        "verificationStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                    "code": ver_code,
                }
            ]
        },
        "code": code_obj,
        "subject": _subject_reference(record),
    }

    note = _quote_note(record)
    if note:
        resource["note"] = note

    return resource


def _build_observation(record: AMRReportRecord) -> dict[str, Any]:
    """Construct a FHIR R4 Observation resource capturing the surveillance signal."""
    review_status = record.audit_trail.review_status
    obs_status = {
        "pending_review": "preliminary",
        "approved": "final",
        "rejected": "entered-in-error",
    }[review_status]

    resource: dict[str, Any] = {
        "resourceType": "Observation",
        "id": f"obs-{record.visit_context.signal_id}",
        "status": obs_status,
        "code": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": "418799008",
                    "display": "Finding reported by subject or history provider",
                }
            ],
            "text": "Community AMR Surveillance Signal",
        },
        "subject": _subject_reference(record),
        "component": [
            {"code": {"text": "domain"}, "valueString": record.visit_context.domain},
            {"code": {"text": "ward"}, "valueString": record.visit_context.ward},
            {"code": {"text": "drug_class"}, "valueString": record.reported_evidence.drug_class},
            {"code": {"text": "access_source"}, "valueString": record.reported_evidence.access_source},
            {"code": {"text": "risk_behaviour"}, "valueString": record.reported_evidence.risk_behaviour},
            {"code": {"text": "review_status"}, "valueString": review_status},
        ],
    }

    if record.duration_days is not None:
        duration_ucum = record.terminology.duration_ucum
        resource["valueQuantity"] = {
            "value": record.duration_days,
            "unit": duration_ucum.display if duration_ucum else "day",
            "system": duration_ucum.system if duration_ucum else "http://unitsofmeasure.org",
            "code": duration_ucum.code if duration_ucum else "d",
        }
    else:
        resource["valueString"] = record.reported_evidence.risk_behaviour

    note = _quote_note(record)
    if note:
        resource["note"] = note

    return resource


def to_fhir_bundle(record: AMRReportRecord) -> dict[str, Any]:
    """Convert an AMRReportRecord into an HL7 FHIR R4 collection Bundle."""
    entries: list[dict[str, Any]] = []

    med_resource = _build_medication_statement(record)
    if med_resource is not None:
        entries.append(
            {
                "fullUrl": f"urn:uuid:{med_resource['id']}",
                "resource": med_resource,
            }
        )

    symptoms = record.terminology.symptoms or [
        SymptomBinding(term=term) for term in record.symptoms if term.strip()
    ]
    for idx, symptom in enumerate(symptoms, start=1):
        cond_resource = _build_condition(record, symptom, idx)
        entries.append(
            {
                "fullUrl": f"urn:uuid:{cond_resource['id']}",
                "resource": cond_resource,
            }
        )

    obs_resource = _build_observation(record)
    entries.append(
        {
            "fullUrl": f"urn:uuid:{obs_resource['id']}",
            "resource": obs_resource,
        }
    )

    return {
        "resourceType": "Bundle",
        "id": f"bundle-{record.visit_context.signal_id}",
        "type": "collection",
        "timestamp": record.created_at,
        "entry": entries,
    }
