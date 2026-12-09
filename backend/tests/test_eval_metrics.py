"""Unit tests for Phase 4 evaluation dataset schema and metric calculation helpers."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
EVAL_DIR = REPO_ROOT / "eval"
for path_entry in (str(BACKEND_DIR), str(EVAL_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from app.ontology import resolve_terminology
from run_benchmark import (
    compute_binary_classification_metrics,
    compute_negation_fp_rate,
    compute_percentile,
    compute_system_metrics,
    evaluate_regex_cases,
    is_drug_and_rxcui_match,
)

CASES_PATH = EVAL_DIR / "data" / "amr_eval_cases.json"
REQUIRED_FIELDS = {
    "id",
    "category",
    "domain",
    "expected_drug",
    "expected_rxcui",
    "expected_drug_class",
    "expected_assertion",
    "expected_flagged",
    "text_kn",
    "text_en",
}


def test_eval_cases_schema_and_terminology_integrity() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    assert len(cases) == 30

    seen_ids: set[str] = set()
    domains: set[str] = set()
    classes: set[str] = set()
    assertions: set[str] = set()
    audio_cases = []

    for idx, case in enumerate(cases, start=1):
        assert REQUIRED_FIELDS.issubset(case.keys())
        assert case["id"] == f"AMR-EVAL-{idx:02d}"
        assert case["id"] not in seen_ids
        seen_ids.add(case["id"])

        assert case.get("synthetic") is True
        assert case["text_kn"].strip()
        assert case["text_en"].strip()
        assert case["domain"] in {"Human", "Animal", "Environment"}
        assert case["expected_drug_class"] in {
            "Antibacterial",
            "Antifungal",
            "Antiviral",
            "Antiparasitic",
            "Non-antimicrobial",
        }
        assert case["expected_assertion"] in {"reported", "denied", "uncertain", "unmentioned"}

        expected_flagged = (
            case["expected_assertion"] in {"reported", "uncertain"}
            and case["expected_drug_class"] != "Non-antimicrobial"
        )
        assert case["expected_flagged"] is expected_flagged

        if case["expected_drug"] is None:
            assert case["expected_rxcui"] is None
        else:
            bindings, resolved_class = resolve_terminology(case["expected_drug"])
            assert bindings.rxnorm is not None, f"Missing RxNorm entry for {case['expected_drug']}"
            assert bindings.canonical_drug_name == case["expected_drug"]
            assert bindings.rxnorm.code == case["expected_rxcui"]
            assert resolved_class == case["expected_drug_class"]

        if case.get("audio_filename"):
            audio_cases.append(case)

        domains.add(case["domain"])
        classes.add(case["expected_drug_class"])
        assertions.add(case["expected_assertion"])

    assert domains == {"Human", "Animal", "Environment"}
    assert classes == {"Antibacterial", "Antifungal", "Antiviral", "Antiparasitic", "Non-antimicrobial"}
    assert assertions == {"reported", "denied", "uncertain", "unmentioned"}
    assert len(audio_cases) == 10
    assert [c["audio_filename"] for c in audio_cases] == [f"AMR-CM-{i:02d}.wav" for i in range(1, 11)]


def test_binary_and_negation_metric_helpers() -> None:
    metrics = compute_binary_classification_metrics(
        y_true=[True, True, False, False],
        y_pred=[True, False, True, False],
    )
    assert metrics == {
        "tp": 1,
        "fp": 1,
        "tn": 1,
        "fn": 1,
        "precision": 0.5,
        "recall": 0.5,
        "f1": 0.5,
        "accuracy": 0.5,
    }

    zero_metrics = compute_binary_classification_metrics([True, False], [False, False])
    assert zero_metrics["precision"] == 0.0
    assert zero_metrics["recall"] == 0.0
    assert zero_metrics["f1"] == 0.0

    with pytest.raises(ValueError):
        compute_binary_classification_metrics([True], [True, False])

    cases = [
        {"id": "1", "domain": "Human", "expected_drug_class": "Antibacterial", "expected_assertion": "reported", "expected_flagged": True, "expected_rxcui": "723"},
        {"id": "2", "domain": "Human", "expected_drug_class": "Antibacterial", "expected_assertion": "denied", "expected_flagged": False, "expected_rxcui": "723"},
        {"id": "3", "domain": "Human", "expected_drug_class": "Non-antimicrobial", "expected_assertion": "unmentioned", "expected_flagged": False, "expected_rxcui": "161"},
    ]
    preds = [
        {"pred_flagged": True, "pred_domain": "Human", "pred_drug_class": "Antibacterial", "pred_assertion": "reported", "rxnorm_match": True, "quote_grounded": True, "latency_s": 1.0},
        {"pred_flagged": True, "pred_domain": "Human", "pred_drug_class": "Antibacterial", "pred_assertion": "reported", "rxnorm_match": True, "quote_grounded": True, "latency_s": 2.0},
        {"pred_flagged": False, "pred_domain": "Human", "pred_drug_class": "Non-antimicrobial", "pred_assertion": "unmentioned", "rxnorm_match": True, "quote_grounded": False, "latency_s": 3.0},
    ]

    neg = compute_negation_fp_rate(cases, preds)
    assert neg == {"false_positives": 1, "negative_controls": 2, "fp_rate": 0.5}

    sys_metrics = compute_system_metrics(cases, preds, include_structured=True)
    assert sys_metrics["domain_accuracy"] == 1.0
    assert sys_metrics["assertion_accuracy"] == round(2 / 3, 4)
    assert sys_metrics["quote_grounding_rate"] == round(2 / 3, 4)
    assert sys_metrics["latency_p50_s"] == 2.0
    assert sys_metrics["latency_p95_s"] == 2.9
    assert sys_metrics["cloud_api_cost_usd"] == 0.0


def test_percentile_and_rxcui_match_helpers() -> None:
    assert compute_percentile([], 50) == 0.0
    assert compute_percentile([4.2], 95) == 4.2
    assert compute_percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.5

    assert is_drug_and_rxcui_match({"expected_rxcui": None}, None, None) is True
    assert is_drug_and_rxcui_match({"expected_rxcui": None}, "amoxicillin", "723") is False
    assert is_drug_and_rxcui_match({"expected_rxcui": "723"}, "amoxicillin", "723") is True
    assert is_drug_and_rxcui_match({"expected_rxcui": "723"}, "azithromycin", "18631") is False


def test_node_regex_runner_smoke() -> None:
    sample = [
        {
            "id": "SMOKE-1",
            "domain": "Human",
            "text_kn": "ಹಿಂದಿನ ಸಲ ಉಳಿದ ಮಾತ್ರೆ ತಗೊಂಡೆ.",
            "text_en": "I took leftover amoxicillin tablets without a prescription.",
        }
    ]
    kn_out = evaluate_regex_cases(sample, "text_kn")
    en_out = evaluate_regex_cases(sample, "text_en")
    assert kn_out[0]["pred_flagged"] is False
    assert en_out[0]["pred_flagged"] is True
