"""Unit tests for Phase 1: schemas, C4M ontology resolver, FHIR mapper, and SQLite store."""

from __future__ import annotations

import json
import sys
import unicodedata
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import (
    create_report,
    get_report,
    get_ward_summaries,
    init_db,
    list_reports,
    update_review,
)
from app.fhir import to_fhir_bundle
from app.ontology import resolve_terminology
from app.schemas import (
    AMRReportRecord,
    AuditTrail,
    LLMExtractionOutput,
    ReportedEvidence,
    ReviewUpdateRequest,
    VisitContext,
    WardSummary,
    verify_quote_grounding,
)


def _make_sample_record(
    signal_id: str = "SIG-001",
    ward: str = "WARD-3",
    drug_name: str | None = "amoxicillin",
    symptoms: list[str] | None = None,
    dose_unit: str | None = "mg",
    duration_days: float | None = 3.0,
    assertion_status: str = "reported",
    event_timing: str | None = "started 2 days ago",
    risk_behaviour: str = "medicine_obtained_without_prescription",
    review_status: str = "pending_review",
    categories: list[str] | None = None,
    supporting_quote: str = "took amoxicillin without prescription for cough",
    transcript: str = "Patient took amoxicillin without prescription for cough for 3 days.",
) -> AMRReportRecord:
    sym_list = symptoms if symptoms is not None else ["cough", "fever"]
    bindings, resolved_class = resolve_terminology(
        drug_name=drug_name,
        symptoms=sym_list,
        dose_unit=dose_unit,
        duration_days=duration_days,
    )
    return AMRReportRecord(
        visit_context=VisitContext(
            signal_id=signal_id,
            household_code="HH-104",
            ward=ward,
            visit_week="2026-W49",
            domain="Human",
            subject_or_setting="Adult household member",
        ),
        reported_evidence=ReportedEvidence(
            drug_name=drug_name,
            drug_class=resolved_class or "Unknown",
            access_source="local_pharmacy_no_rx",
            risk_behaviour=risk_behaviour,
            stated_belief="Thought it cures throat cough fast",
            exposure_or_disposal_route=None,
            event_timing=event_timing,
            assertion_status=assertion_status,
        ),
        audit_trail=AuditTrail(
            supporting_quote=supporting_quote,
            uncertainty_flag=False,
            review_status=review_status,
            model_schema_version="amr-pulse-v1",
        ),
        worker_id="ASHA-12",
        language="en",
        transcript=transcript,
        symptoms=sym_list,
        categories=categories if categories is not None else ["Medicine obtained without prescription"],
        dose_unit=dose_unit,
        duration_days=duration_days,
        terminology=bindings,
        safety_flags=[],
    )


def test_18_field_schema_and_llm_json_schema() -> None:
    record = _make_sample_record()
    assert len(VisitContext.model_fields) == 6
    assert len(ReportedEvidence.model_fields) == 8
    assert len(AuditTrail.model_fields) == 4

    assert record.visit_context.signal_id == "SIG-001"
    assert record.visit_context.domain == "Human"
    assert record.reported_evidence.drug_class == "Antibacterial"
    assert record.audit_trail.review_status == "pending_review"
    assert record.audit_trail.model_schema_version == "amr-pulse-v1"

    json_schema = LLMExtractionOutput.model_json_schema()
    assert "properties" in json_schema
    expected_llm_fields = {
        "reasoning",
        "domain",
        "drug_name",
        "drug_class",
        "access_source",
        "risk_behaviour",
        "stated_belief",
        "exposure_or_disposal_route",
        "event_timing",
        "assertion_status",
        "symptoms",
        "dose_unit",
        "duration_days",
        "supporting_quote",
        "uncertainty_flag",
        "categories",
    }
    assert expected_llm_fields == set(json_schema["properties"].keys())

    req = ReviewUpdateRequest(review_status="approved", reviewed_by="MO-01", review_notes="Verified")
    assert req.review_status == "approved"
    ws = WardSummary(ward="WARD-1")
    assert ws.flagged_count == 0


def test_verify_quote_grounding_edge_cases() -> None:
    transcript = "Patient bought ಅಮೋಕ್ಸಿಸಿಲಿನ್ 500mg without a prescription."
    assert verify_quote_grounding("bought ಅಮೋಕ್ಸಿಸಿಲಿನ್ 500mg", transcript) is True
    assert verify_quote_grounding('  "without a prescription."  ', transcript) is True

    # NFD vs NFC normalization equivalence
    nfd_quote = unicodedata.normalize("NFD", "bought ಅಮೋಕ್ಸಿಸಿಲಿನ್")
    nfc_transcript = unicodedata.normalize("NFC", transcript)
    assert verify_quote_grounding(nfd_quote, nfc_transcript) is True

    # Empty, whitespace, punctuation-only, or hallucinated quotes must fail
    assert verify_quote_grounding("", transcript) is False
    assert verify_quote_grounding("   ", transcript) is False
    assert verify_quote_grounding('..."', transcript) is False
    assert verify_quote_grounding("completed full 7 day course", transcript) is False
    assert verify_quote_grounding("bought", "") is False


def test_terminology_json_strictly_c4m_no_who_atc_aware() -> None:
    raw_text = (BACKEND_DIR / "app" / "data" / "terminology.json").read_text(encoding="utf-8")
    lowered = raw_text.lower()
    assert "atc" not in lowered
    assert "aware" not in lowered
    data = json.loads(raw_text)
    assert len(data["drugs"]) >= 24
    assert len(data["symptoms"]) == 8
    assert {u["code"] for u in data["ucum_units"]} == {"mg", "mL", "d", "%", "g"}


@pytest.mark.parametrize(
    ("drug_input", "expected_canonical", "expected_rxcui", "expected_class"),
    [
        ("amoxicillin", "amoxicillin", "723", "Antibacterial"),
        ("Augmentin", "amoxicillin", "723", "Antibacterial"),
        ("ಅಮೋಕ್ಸಿಸಿಲಿನ್", "amoxicillin", "723", "Antibacterial"),
        ("ಆಝಿಥ್ರೋಮೈಸಿನ್", "azithromycin", "18631", "Antibacterial"),
        ("Azithral", "azithromycin", "18631", "Antibacterial"),
        ("ಸಿಪ್ರೋಫ್ಲಾಕ್ಸೆಸಿನ್", "ciprofloxacin", "2551", "Antibacterial"),
        ("Ciplox", "ciprofloxacin", "2551", "Antibacterial"),
        ("ಕೆಫಿಕ್ಸೈಮ್", "cefixime", "25033", "Antibacterial"),
        ("ಡಾಕ್ಸಿಸೈಕ್ಲಿನ್", "doxycycline", "3640", "Antibacterial"),
        ("ಫ್ಲೂಕೊನಾಝೋಲ್", "fluconazole", "4450", "Antifungal"),
        ("acyclovir", "acyclovir", "281", "Antiviral"),
        ("albendazole", "albendazole", "430", "Antiparasitic"),
        ("paracetamol", "acetaminophen", "161", "Non-antimicrobial"),
        ("ಪ್ಯಾರಸೆಟಮೋಲ್", "acetaminophen", "161", "Non-antimicrobial"),
        ("Dolo 650", "acetaminophen", "161", "Non-antimicrobial"),
    ],
)
def test_ontology_drug_resolution(
    drug_input: str,
    expected_canonical: str,
    expected_rxcui: str,
    expected_class: str,
) -> None:
    bindings, drug_class = resolve_terminology(drug_input, ["cough"], "mg", 5.0)
    assert bindings.canonical_drug_name == expected_canonical
    assert bindings.rxnorm is not None
    assert bindings.rxnorm.code == expected_rxcui
    assert bindings.rxnorm.system == "http://www.nlm.nih.gov/research/umls/rxnorm"
    assert drug_class == expected_class
    assert bindings.drug_class == expected_class
    assert bindings.dose_unit_ucum is not None
    assert bindings.dose_unit_ucum.code == "mg"
    assert bindings.duration_ucum is not None
    assert bindings.duration_ucum.code == "d"


def test_ontology_unknown_generic_antibiotic_and_symptoms() -> None:
    bindings, drug_class = resolve_terminology(
        "antibiotic",
        ["cough", "fever", "sore throat", "skin infection", "diarrhea", "urinary tract infection", "wound infection", "ear pain"],
        "ml",
        None,
    )
    assert bindings.canonical_drug_name is None
    assert bindings.rxnorm is None
    assert drug_class is None
    assert len(bindings.symptoms) == 8
    for sym in bindings.symptoms:
        assert sym.snomed is not None
        assert sym.snomed.system == "http://snomed.info/sct"
        assert sym.icd10cm is not None
        assert sym.icd10cm.system == "http://hl7.org/fhir/sid/icd-10-cm"
    assert bindings.dose_unit_ucum is not None
    assert bindings.dose_unit_ucum.code == "mL"
    assert bindings.duration_ucum is None


def test_to_fhir_bundle_structure_and_assertion_mapping() -> None:
    active_rec = _make_sample_record(assertion_status="reported", event_timing="currently taking")
    bundle = to_fhir_bundle(active_rec)
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"
    resources = {e["resource"]["resourceType"]: e["resource"] for e in bundle["entry"]}
    assert "MedicationStatement" in resources
    assert "Condition" in resources
    assert "Observation" in resources

    med = resources["MedicationStatement"]
    assert med["status"] == "active"
    assert med["medicationCodeableConcept"]["coding"][0]["code"] == "723"
    assert med["dosage"][0]["doseAndRate"][0]["doseQuantity"]["code"] == "mg"
    assert med["note"][0]["text"] == active_rec.audit_trail.supporting_quote

    obs = resources["Observation"]
    assert obs["status"] == "preliminary"
    assert obs["valueQuantity"]["code"] == "d"
    assert obs["valueQuantity"]["value"] == 3.0

    # Completed timing maps reported -> completed
    completed_rec = _make_sample_record(assertion_status="reported", event_timing="stopped early 2 days ago")
    comp_med = [
        e["resource"]
        for e in to_fhir_bundle(completed_rec)["entry"]
        if e["resource"]["resourceType"] == "MedicationStatement"
    ][0]
    assert comp_med["status"] == "completed"

    # Denied -> not-taken; uncertain / unmentioned -> unknown
    for assertion, expected_fhir_status in [
        ("denied", "not-taken"),
        ("uncertain", "unknown"),
        ("unmentioned", "unknown"),
    ]:
        rec = _make_sample_record(assertion_status=assertion)
        med_res = [
            e["resource"]
            for e in to_fhir_bundle(rec)["entry"]
            if e["resource"]["resourceType"] == "MedicationStatement"
        ][0]
        assert med_res["status"] == expected_fhir_status

    # Generic unknown drug has no fabricated RxNorm coding
    generic_rec = _make_sample_record(drug_name="antibiotic")
    generic_med = [
        e["resource"]
        for e in to_fhir_bundle(generic_rec)["entry"]
        if e["resource"]["resourceType"] == "MedicationStatement"
    ][0]
    assert "coding" not in generic_med["medicationCodeableConcept"]
    assert generic_med["medicationCodeableConcept"]["text"] == "antibiotic"


def test_db_crud_env_var_and_review_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "amr_test.db"
    monkeypatch.setenv("AMR_DB_PATH", str(db_file))
    initialized = init_db()
    assert initialized == db_file
    assert db_file.exists()

    rec1 = _make_sample_record(signal_id="SIG-101", ward="WARD-A", drug_name="Augmentin")
    rec2 = _make_sample_record(signal_id="SIG-102", ward="WARD-A", drug_name="fluconazole")
    create_report(rec1)
    create_report(rec2)

    fetched = get_report("SIG-101")
    assert fetched is not None
    assert fetched.reported_evidence.drug_name == "Augmentin"
    assert fetched.terminology.rxnorm is not None
    assert fetched.terminology.rxnorm.code == "723"

    assert len(list_reports()) == 2
    assert len(list_reports(review_status="pending_review", ward="WARD-A")) == 2

    # Slide 8 review gate: pending_review reports MUST NOT enter approved ward counts
    summaries_before = get_ward_summaries(approved_only=True)
    assert len(summaries_before) == 1
    assert summaries_before[0].ward == "WARD-A"
    assert summaries_before[0].total_reports == 2
    assert summaries_before[0].pending_reports == 2
    assert summaries_before[0].approved_reports == 0
    assert summaries_before[0].flagged_count == 0
    assert summaries_before[0].drug_class_counts == {}
    assert summaries_before[0].category_counts == {}

    # Approve SIG-101 with an override and reject SIG-102
    approved = update_review(
        signal_id="SIG-101",
        status="approved",
        reviewer="MO-KARNATAKA-01",
        notes="Confirmed amoxicillin self-medication",
        overrides={"drug_name": "azithromycin"},
    )
    assert approved is not None
    assert approved.audit_trail.review_status == "approved"
    assert approved.reviewed_by == "MO-KARNATAKA-01"
    assert approved.terminology.rxnorm is not None
    assert approved.terminology.rxnorm.code == "18631"

    rejected = update_review(
        signal_id="SIG-102",
        status="rejected",
        reviewer="MO-KARNATAKA-01",
        notes="Duplicate entry",
    )
    assert rejected is not None
    assert rejected.audit_trail.review_status == "rejected"

    summaries_after = get_ward_summaries(approved_only=True)
    assert len(summaries_after) == 1
    ws = summaries_after[0]
    assert ws.total_reports == 2
    assert ws.approved_reports == 1
    assert ws.pending_reports == 0
    assert ws.rejected_reports == 1
    assert ws.flagged_count == 1
    assert ws.drug_class_counts == {"Antibacterial": 1}
    assert ws.category_counts == {"Medicine obtained without prescription": 1}
