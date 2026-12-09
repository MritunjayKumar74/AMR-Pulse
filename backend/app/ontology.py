"""C4M ontology resolver mapping community terms to RxNorm, SNOMED CT, ICD-10-CM, and UCUM."""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.schemas import (
    CodingEntry,
    DrugClassType,
    SymptomBinding,
    TerminologyBindings,
)

_TERMINOLOGY_PATH = Path(__file__).resolve().parent / "data" / "terminology.json"
_STRENGTH_SUFFIX_RE = re.compile(
    r"\s*(?:\d+(?:\.\d+)?\s*(?:mg|ml|g|gm|%)?|tablet|tablets|tab|tabs|capsule|capsules|cap|syrup|cream|ointment)\s*$",
    re.IGNORECASE,
)


def _normalize_key(value: str) -> str:
    """Normalize text with Unicode NFC, stripped outer space, and casefold."""
    return unicodedata.normalize("NFC", value).strip().casefold()


@lru_cache(maxsize=1)
def _load_terminology() -> dict[str, Any]:
    """Load and index terminology.json for fast deterministic lookup."""
    with _TERMINOLOGY_PATH.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    standards = raw["standards"]
    drug_index: dict[str, dict[str, Any]] = {}
    for entry in raw["drugs"]:
        drug_index[_normalize_key(entry["canonical_name"])] = entry
        for alias in entry.get("aliases", []):
            drug_index[_normalize_key(alias)] = entry

    symptom_index: dict[str, dict[str, Any]] = {}
    for entry in raw["symptoms"]:
        symptom_index[_normalize_key(entry["canonical_term"])] = entry
        for alias in entry.get("aliases", []):
            symptom_index[_normalize_key(alias)] = entry

    ucum_index: dict[str, dict[str, Any]] = {}
    for entry in raw["ucum_units"]:
        ucum_index[_normalize_key(entry["code"])] = entry
        for alias in entry.get("aliases", []):
            ucum_index[_normalize_key(alias)] = entry

    return {
        "standards": standards,
        "drug_index": drug_index,
        "symptom_index": symptom_index,
        "ucum_index": ucum_index,
    }


def _lookup_drug(drug_name: str | None, drug_index: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Look up a drug entry by exact alias or base name without trailing dosage tokens."""
    if not drug_name:
        return None
    norm = _normalize_key(drug_name)
    if norm in drug_index:
        return drug_index[norm]

    stripped = norm
    for _ in range(3):
        candidate = _STRENGTH_SUFFIX_RE.sub("", stripped).strip()
        if candidate == stripped:
            break
        stripped = candidate
        if stripped in drug_index:
            return drug_index[stripped]
    return None


def resolve_terminology(
    drug_name: str | None,
    symptoms: list[str] | None = None,
    dose_unit: str | None = None,
    duration_days: float | None = None,
) -> tuple[TerminologyBindings, DrugClassType | None]:
    """Resolve drug, symptoms, and units to C4M standards (RxNorm, SNOMED CT, ICD-10-CM, UCUM).

    Returns a tuple of ``(TerminologyBindings, normalized_drug_class)`` where
    ``normalized_drug_class`` is ``None`` if the drug cannot be mapped to a known entry.
    """
    vocab = _load_terminology()
    standards = vocab["standards"]

    drug_entry = _lookup_drug(drug_name, vocab["drug_index"])
    canonical_drug_name: str | None = None
    drug_class: DrugClassType | None = None
    rxnorm_coding: CodingEntry | None = None

    if drug_entry is not None:
        canonical_drug_name = drug_entry["canonical_name"]
        drug_class = drug_entry["drug_class"]
        rxnorm_coding = CodingEntry(
            system=standards["rxnorm"],
            code=drug_entry["rxcui"],
            display=drug_entry["rxnorm_display"],
        )

    symptom_bindings: list[SymptomBinding] = []
    for raw_symptom in symptoms or []:
        cleaned = unicodedata.normalize("NFC", raw_symptom).strip()
        if not cleaned:
            continue
        sym_entry = vocab["symptom_index"].get(_normalize_key(cleaned))
        if sym_entry is None:
            symptom_bindings.append(SymptomBinding(term=cleaned))
            continue
        symptom_bindings.append(
            SymptomBinding(
                term=sym_entry["canonical_term"],
                snomed=CodingEntry(
                    system=standards["snomed_ct"],
                    code=sym_entry["snomed_ct"]["code"],
                    display=sym_entry["snomed_ct"]["display"],
                ),
                icd10cm=CodingEntry(
                    system=standards["icd10cm"],
                    code=sym_entry["icd10cm"]["code"],
                    display=sym_entry["icd10cm"]["display"],
                ),
            )
        )

    dose_unit_ucum: CodingEntry | None = None
    if dose_unit:
        unit_entry = vocab["ucum_index"].get(_normalize_key(dose_unit))
        if unit_entry is not None:
            dose_unit_ucum = CodingEntry(
                system=standards["ucum"],
                code=unit_entry["code"],
                display=unit_entry["display"],
            )

    duration_ucum: CodingEntry | None = None
    if duration_days is not None:
        day_entry = vocab["ucum_index"]["d"]
        duration_ucum = CodingEntry(
            system=standards["ucum"],
            code=day_entry["code"],
            display=day_entry["display"],
        )

    bindings = TerminologyBindings(
        canonical_drug_name=canonical_drug_name,
        drug_class=drug_class,
        rxnorm=rxnorm_coding,
        symptoms=symptom_bindings,
        dose_unit_ucum=dose_unit_ucum,
        duration_ucum=duration_ucum,
        duration_days=duration_days,
    )
    return bindings, drug_class
