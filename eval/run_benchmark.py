#!/usr/bin/env python3
"""Reproducible scientific evaluation suite for AMR Pulse (Phase 4).

Compares:
  1. Legacy English regex baseline (frontend/src/utils/classifier.js via Node) on Kannada text_kn
  2. Legacy English regex baseline (frontend/src/utils/classifier.js via Node) on English text_en
  3. Local Route A (Gemma 4 E4B constrained JSON + C4M Ontology) on Gold Kannada text_kn (n=30)
  4. End-to-end Audio Speech Fidelity (Gold text_kn vs ASR -> LLM on 10 indic-parler-tts clips)
  5. Google FLEURS (kn_in, n=30) ASR model comparison summary (with optional --run-fleurs)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any

import jiwer
import torch

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.asr import ASREngine, preprocess_audio
from app.llm import LlamaServerClient
from app.ontology import resolve_terminology
from app.pipeline import normalize_drug_name
from app.schemas import verify_quote_grounding

DEFAULT_CASES_PATH = EVAL_DIR / "data" / "amr_eval_cases.json"
DEFAULT_PARLER_DIR = Path("/home/prtyksh/tmp/amr-pulse-eval/parler_tts_wavs")
DEFAULT_FLEURS_RESULTS = Path("/home/prtyksh/tmp/amr-pulse-eval/fleurs_results.json")
DEFAULT_FLEURS_MANIFEST = Path("/home/prtyksh/tmp/amr-pulse-eval/fleurs_manifest.json")
DEFAULT_OUT_JSON = EVAL_DIR / "results" / "benchmark_summary.json"
DEFAULT_OUT_MD = EVAL_DIR / "results" / "benchmark_report.md"
CLASSIFIER_JS_PATH = REPO_ROOT / "frontend" / "src" / "utils" / "classifier.js"


def norm_asr_text(text: str) -> str:
    """Normalize Kannada/English text for fair WER/CER scoring."""
    s = unicodedata.normalize("NFC", text or "")
    s = re.sub(r"[\u200c\u200d]", "", s)
    s = re.sub(r"[.,!?;:\"'()\[\]{}\-—–।]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def compute_percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile in [0, 100] over non-empty float list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 4)
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    frac = rank - lo
    val = ordered[lo] + (ordered[hi] - ordered[lo]) * frac
    return round(float(val), 4)


def compute_binary_classification_metrics(
    y_true: list[bool],
    y_pred: list[bool],
) -> dict[str, Any]:
    """Compute precision, recall, F1, accuracy, and confusion counts."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have equal length")

    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not t and not p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = (tp + tn) / len(y_true) if y_true else 0.0

    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "accuracy": round(accuracy, 4),
    }


def compute_negation_fp_rate(
    cases: list[dict[str, Any]],
    preds: list[dict[str, Any]],
) -> dict[str, Any]:
    """Measure false-positive flagging rate on denied and unmentioned negative controls."""
    neg_indices = [
        idx
        for idx, case in enumerate(cases)
        if case["expected_assertion"] in {"denied", "unmentioned"}
    ]
    total = len(neg_indices)
    false_positives = sum(1 for idx in neg_indices if bool(preds[idx]["pred_flagged"]))
    fp_rate = (false_positives / total) if total > 0 else 0.0
    return {
        "false_positives": false_positives,
        "negative_controls": total,
        "fp_rate": round(fp_rate, 4),
    }


def is_drug_and_rxcui_match(
    case: dict[str, Any],
    canonical_drug: str | None,
    rxnorm_code: str | None,
) -> bool:
    """Return True if resolved drug/RxCUI matches case ground truth (including null generic)."""
    expected_rxcui = case.get("expected_rxcui")
    if expected_rxcui is None:
        return canonical_drug is None and rxnorm_code is None
    return rxnorm_code == str(expected_rxcui)


def compute_system_metrics(
    cases: list[dict[str, Any]],
    preds: list[dict[str, Any]],
    *,
    include_structured: bool = True,
) -> dict[str, Any]:
    """Aggregate classification, safety, ontology, grounding, and latency metrics."""
    if len(cases) != len(preds):
        raise ValueError("cases and preds must have identical lengths")

    y_true = [bool(c["expected_flagged"]) for c in cases]
    y_pred = [bool(p["pred_flagged"]) for p in preds]
    n = len(cases)

    summary: dict[str, Any] = {
        "n_cases": n,
        "binary_metrics": compute_binary_classification_metrics(y_true, y_pred),
        "negation_safety": compute_negation_fp_rate(cases, preds),
        "cloud_api_cost_usd": 0.0,
    }

    if include_structured and n > 0:
        domain_hits = sum(1 for c, p in zip(cases, preds) if p.get("pred_domain") == c["domain"])
        class_hits = sum(
            1 for c, p in zip(cases, preds) if p.get("pred_drug_class") == c["expected_drug_class"]
        )
        assertion_hits = sum(
            1 for c, p in zip(cases, preds) if p.get("pred_assertion") == c["expected_assertion"]
        )
        rxnorm_hits = sum(1 for p in preds if bool(p.get("rxnorm_match")))
        quote_hits = sum(1 for p in preds if bool(p.get("quote_grounded")))
        latencies = [float(p["latency_s"]) for p in preds if p.get("latency_s") is not None]

        summary.update(
            {
                "domain_accuracy": round(domain_hits / n, 4),
                "drug_class_accuracy": round(class_hits / n, 4),
                "assertion_accuracy": round(assertion_hits / n, 4),
                "drug_rxnorm_accuracy": round(rxnorm_hits / n, 4),
                "quote_grounding_rate": round(quote_hits / n, 4),
                "latency_p50_s": compute_percentile(latencies, 50.0),
                "latency_p95_s": compute_percentile(latencies, 95.0),
                "latency_mean_s": round(sum(latencies) / len(latencies), 4) if latencies else 0.0,
            }
        )
    else:
        latencies = [float(p["latency_s"]) for p in preds if p.get("latency_s") is not None]
        summary.update(
            {
                "domain_accuracy": None,
                "drug_class_accuracy": None,
                "assertion_accuracy": None,
                "drug_rxnorm_accuracy": None,
                "quote_grounding_rate": None,
                "latency_p50_s": compute_percentile(latencies, 50.0),
                "latency_p95_s": compute_percentile(latencies, 95.0),
                "latency_mean_s": round(sum(latencies) / len(latencies), 4) if latencies else 0.0,
            }
        )
    return summary


def query_gpu_memory_used_mb() -> float | None:
    """Query current GPU memory.used in MiB via nvidia-smi (WSL2-safe)."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None
    vals: list[float] = []
    for line in out.splitlines():
        try:
            vals.append(float(line.strip()))
        except ValueError:
            continue
    return max(vals) if vals else None


def evaluate_regex_cases(
    cases: list[dict[str, Any]],
    text_field: str,
    classifier_path: Path = CLASSIFIER_JS_PATH,
) -> list[dict[str, Any]]:
    """Run frontend/src/utils/classifier.js directly via Node on all cases."""
    if not classifier_path.exists():
        raise FileNotFoundError(f"classifier.js not found: {classifier_path}")

    payload = [
        {"id": c["id"], "reportText": c[text_field], "subjectType": c["domain"]}
        for c in cases
    ]
    node_script = (
        "import fs from 'node:fs';"
        "import { pathToFileURL } from 'node:url';"
        f"const mod = await import(pathToFileURL({json.dumps(str(classifier_path))}).href);"
        "const items = JSON.parse(fs.readFileSync(0, 'utf8'));"
        "const out = items.map((item) => {"
        "  const t0 = performance.now();"
        "  const res = mod.classifyReport({ reportText: item.reportText, subjectType: item.subjectType });"
        "  const dt = (performance.now() - t0) / 1000;"
        "  return { id: item.id, categories: res.categories, needsReview: res.needsReview, latency_s: dt };"
        "});"
        "process.stdout.write(JSON.stringify(out));"
    )
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Node classifier.js execution failed: {proc.stderr.strip()}")

    raw_outputs = json.loads(proc.stdout)
    preds: list[dict[str, Any]] = []
    for case, out in zip(cases, raw_outputs):
        cats = [c for c in out["categories"] if c != "Insufficient information"]
        preds.append(
            {
                "id": case["id"],
                "categories": out["categories"],
                "needs_review": bool(out["needsReview"]),
                "pred_flagged": len(cats) > 0,
                "latency_s": round(float(out["latency_s"]), 6),
            }
        )
    return preds


def run_llm_on_transcripts(
    llm: LlamaServerClient,
    cases: list[dict[str, Any]],
    transcripts: list[str],
    *,
    language: str = "Kannada-English (Code-mixed)",
) -> tuple[list[dict[str, Any]], float | None]:
    """Run Gemma 4 E4B + C4M Ontology resolution + quote grounding on paired transcripts."""
    llm.start()
    peak_vram_mb = query_gpu_memory_used_mb()
    preds: list[dict[str, Any]] = []

    for case, transcript in zip(cases, transcripts):
        norm_transcript = unicodedata.normalize("NFC", transcript).strip()
        t0 = time.perf_counter()
        extracted = llm.extract_structured_signal(
            transcript=norm_transcript,
            domain_hint=None,
            language=language,
        )
        latency_s = round(time.perf_counter() - t0, 4)

        current_vram = query_gpu_memory_used_mb()
        if current_vram is not None:
            peak_vram_mb = max(peak_vram_mb or 0.0, current_vram)

        normalized_drug = normalize_drug_name(extracted.drug_name)
        bindings, resolved_class = resolve_terminology(
            drug_name=normalized_drug,
            symptoms=extracted.symptoms,
            dose_unit=extracted.dose_unit,
            duration_days=extracted.duration_days,
        )
        effective_class = resolved_class or extracted.drug_class
        rxnorm_code = bindings.rxnorm.code if bindings.rxnorm else None
        canonical_drug = bindings.canonical_drug_name or normalized_drug
        quote_ok = verify_quote_grounding(extracted.supporting_quote, norm_transcript)

        pred_flagged = (
            extracted.assertion_status in {"reported", "uncertain"}
            and effective_class != "Non-antimicrobial"
        )
        rxnorm_ok = is_drug_and_rxcui_match(case, canonical_drug, rxnorm_code)

        preds.append(
            {
                "id": case["id"],
                "transcript": norm_transcript,
                "pred_domain": extracted.domain,
                "pred_drug_raw": extracted.drug_name,
                "pred_drug_canonical": canonical_drug,
                "pred_rxcui": rxnorm_code,
                "pred_drug_class": effective_class,
                "pred_assertion": extracted.assertion_status,
                "pred_flagged": pred_flagged,
                "supporting_quote": extracted.supporting_quote,
                "quote_grounded": quote_ok,
                "rxnorm_match": rxnorm_ok,
                "uncertainty_flag": extracted.uncertainty_flag,
                "symptoms": [s.term for s in bindings.symptoms],
                "categories": extracted.categories,
                "reasoning": extracted.reasoning,
                "latency_s": latency_s,
            }
        )

    return preds, peak_vram_mb


def run_parler_asr_pass(
    audio_cases: list[dict[str, Any]],
    parler_dir: Path,
) -> dict[str, Any]:
    """Run local IndicTranscribe ASR on the 10 synthetic Parler-TTS clips and unload VRAM."""
    asr = ASREngine(backend="indic-transcribe-core")
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    t_load0 = time.perf_counter()
    asr.load()
    load_s = round(time.perf_counter() - t_load0, 3)

    peak_nvidia_mb = query_gpu_memory_used_mb()
    transcripts: list[str] = []
    clip_records: list[dict[str, Any]] = []
    total_audio_s = 0.0
    total_infer_s = 0.0

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            for case in audio_cases:
                wav_path = parler_dir / str(case["audio_filename"])
                if not wav_path.exists():
                    raise FileNotFoundError(f"Missing Parler-TTS WAV: {wav_path}")
                proc_wav = tmp_root / f"{case['id']}.wav"
                total_dur_s, speech_dur_s = preprocess_audio(wav_path, proc_wav)
                res = asr.transcribe(proc_wav, language="Kannada-English (Code-mixed)")

                total_audio_s += total_dur_s
                total_infer_s += float(res["latency_s"])
                transcripts.append(res["transcript"])

                cur_vram = query_gpu_memory_used_mb()
                if cur_vram is not None:
                    peak_nvidia_mb = max(peak_nvidia_mb or 0.0, cur_vram)

                clip_records.append(
                    {
                        "id": case["id"],
                        "audio_filename": case["audio_filename"],
                        "duration_s": total_dur_s,
                        "speech_duration_s": speech_dur_s,
                        "asr_latency_s": res["latency_s"],
                        "detected_language": res["detected_language"],
                        "ref_text_kn": case["text_kn"],
                        "asr_transcript": res["transcript"],
                    }
                )
    finally:
        peak_torch_mb = (
            round(torch.cuda.max_memory_allocated() / (1024 ** 2), 1)
            if torch.cuda.is_available()
            else None
        )
        asr.unload()

    refs = [norm_asr_text(c["text_kn"]) for c in audio_cases]
    hyps = [norm_asr_text(t) for t in transcripts]
    wer_pct = round(jiwer.wer(refs, hyps) * 100.0, 2)
    cer_pct = round(jiwer.cer(refs, hyps) * 100.0, 2)
    rtf = round(total_infer_s / max(total_audio_s, 0.01), 4)

    return {
        "backend": "indic-transcribe-core",
        "n_clips": len(audio_cases),
        "load_s": load_s,
        "total_infer_s": round(total_infer_s, 3),
        "total_audio_s": round(total_audio_s, 3),
        "rtf": rtf,
        "wer_pct": wer_pct,
        "cer_pct": cer_pct,
        "peak_torch_vram_mb": peak_torch_mb,
        "peak_nvidia_vram_mb": peak_nvidia_mb,
        "clips": clip_records,
        "transcripts": transcripts,
    }


def run_fleurs_from_scratch(manifest_path: Path) -> dict[str, Any]:
    """Run local ASREngine (indic-transcribe-core & sravaani) on FLEURS kn_in manifest."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    results: dict[str, Any] = {}
    for key, backend_name, display in [
        ("indic_transcribe", "indic-transcribe-core", "bodhan-ai/indic-transcribe-core (kn)"),
        ("sravaani", "sravaani", "SraVaani-1.0"),
    ]:
        asr = ASREngine(backend=backend_name)
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
        t_load = time.perf_counter()
        asr.load()
        load_s = round(time.perf_counter() - t_load, 2)
        preds: list[str] = []
        t_inf = time.perf_counter()
        try:
            for item in manifest:
                out = asr.transcribe(Path(item["wav"]), language="Kannada")
                preds.append(out["transcript"])
            infer_s = round(time.perf_counter() - t_inf, 2)
            peak_mb = (
                round(torch.cuda.max_memory_allocated() / (1024 ** 2), 1)
                if torch.cuda.is_available()
                else 0.0
            )
        finally:
            asr.unload()

        refs = [norm_asr_text(m["transcription"]) for m in manifest]
        hyps = [norm_asr_text(p) for p in preds]
        total_dur = sum(float(m["duration_s"]) for m in manifest)
        results[key] = {
            "model": display,
            "load_s": load_s,
            "infer_s": infer_s,
            "peak_vram_mb": peak_mb,
            "wer_pct": round(jiwer.wer(refs, hyps) * 100.0, 2),
            "cer_pct": round(jiwer.cer(refs, hyps) * 100.0, 2),
            "rtf": round(infer_s / max(total_dur, 0.01), 4),
            "preds": preds,
        }
    return results


def summarize_fleurs(fleurs_data: dict[str, Any]) -> dict[str, Any]:
    """Extract compact comparison rows from FLEURS benchmark JSON."""
    summary: dict[str, Any] = {}
    for key in ("indic_transcribe", "sravaani", "whisper"):
        if key not in fleurs_data:
            continue
        row = fleurs_data[key]
        summary[key] = {
            "model": row["model"],
            "wer_pct": row["wer_pct"],
            "cer_pct": row["cer_pct"],
            "rtf": row["rtf"],
            "load_s": row["load_s"],
            "infer_s": row["infer_s"],
            "peak_vram_mb": row["peak_vram_mb"],
            "n_clips": len(row.get("preds", [])),
        }
    return summary


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100:.1f}%"


def _fmt_num(val: float | None, suffix: str = "") -> str:
    if val is None:
        return "N/A"
    return f"{val:.3f}{suffix}"


def build_markdown_report(report: dict[str, Any]) -> str:
    """Render structured benchmark_summary.json into benchmark_report.md."""
    systems = report["systems"]
    rx_kn = systems["regex_kannada"]
    rx_en = systems["regex_english"]
    llm_gold = systems["llm_route_a_gold_kn"]

    fidelity = report["audio_speech_fidelity"]
    g10 = fidelity["gold_10_metrics"]
    a10 = fidelity["asr_10_metrics"]
    deltas = fidelity["deltas_gold_minus_asr"]
    asr_meta = fidelity["asr_pass"]
    fleurs = report["fleurs_asr_summary"]

    lines: list[str] = [
        "# AMR Pulse — Reproducible Evaluation Report (Phase 4)",
        "",
        f"- **Dataset**: `eval/data/amr_eval_cases.json` (**{report['dataset']['total_cases']}** stratified synthetic Kannada/code-mixed AMR reports)",
        f"- **Hardware**: `{report['environment']['gpu_name']}` ({report['environment']['cuda_available']} CUDA) | Local `llama-server` (`Gemma 4 E4B Q4_K_XL`) + `indic-transcribe-core`",
        "- **Cloud API Cost**: **$0.00** (100% local on-device execution)",
        "",
        "## 1. Main Comparison: Regex Baseline vs Local Route A (n = 30)",
        "",
        "| Metric | Regex (`classifier.js`, Kannada `text_kn`) | Regex (`classifier.js`, English `text_en`) | Local Route A (`Gemma 4 E4B` + C4M Ontology, `text_kn`) |",
        "| --- | ---: | ---: | ---: |",
        f"| **Behaviour-Flagged F1** | {_fmt_pct(rx_kn['binary_metrics']['f1'])} | {_fmt_pct(rx_en['binary_metrics']['f1'])} | **{_fmt_pct(llm_gold['binary_metrics']['f1'])}** |",
        f"| Precision | {_fmt_pct(rx_kn['binary_metrics']['precision'])} | {_fmt_pct(rx_en['binary_metrics']['precision'])} | {_fmt_pct(llm_gold['binary_metrics']['precision'])} |",
        f"| Recall | {_fmt_pct(rx_kn['binary_metrics']['recall'])} | {_fmt_pct(rx_en['binary_metrics']['recall'])} | {_fmt_pct(llm_gold['binary_metrics']['recall'])} |",
        f"| **Negation / Safety FP Rate** (`denied` + `unmentioned`, n={llm_gold['negation_safety']['negative_controls']}) | {_fmt_pct(rx_kn['negation_safety']['fp_rate'])} ({rx_kn['negation_safety']['false_positives']}/{rx_kn['negation_safety']['negative_controls']}) | {_fmt_pct(rx_en['negation_safety']['fp_rate'])} ({rx_en['negation_safety']['false_positives']}/{rx_en['negation_safety']['negative_controls']}) | **{_fmt_pct(llm_gold['negation_safety']['fp_rate'])}** ({llm_gold['negation_safety']['false_positives']}/{llm_gold['negation_safety']['negative_controls']}) |",
        f"| Domain Accuracy (`Human`/`Animal`/`Environment`) | N/A | N/A | {_fmt_pct(llm_gold['domain_accuracy'])} |",
        f"| Drug Class Accuracy (5-way) | N/A | N/A | {_fmt_pct(llm_gold['drug_class_accuracy'])} |",
        f"| 4-Way Assertion Accuracy | N/A | N/A | {_fmt_pct(llm_gold['assertion_accuracy'])} |",
        f"| Drug / RxNorm Resolution Accuracy | N/A | N/A | {_fmt_pct(llm_gold['drug_rxnorm_accuracy'])} |",
        f"| Verbatim Quote Grounding Rate | N/A | N/A | {_fmt_pct(llm_gold['quote_grounding_rate'])} |",
        f"| p50 Latency (s) | {_fmt_num(rx_kn['latency_p50_s'], 's')} | {_fmt_num(rx_en['latency_p50_s'], 's')} | {_fmt_num(llm_gold['latency_p50_s'], 's')} |",
        f"| p95 Latency (s) | {_fmt_num(rx_kn['latency_p95_s'], 's')} | {_fmt_num(rx_en['latency_p95_s'], 's')} | {_fmt_num(llm_gold['latency_p95_s'], 's')} |",
        f"| Peak GPU VRAM (MiB) | 0.0 | 0.0 | {report['vram_mb']['llm_peak_nvidia_mb']} |",
        "| Cloud API Cost | $0.00 | $0.00 | **$0.00** |",
        "",
        "## 2. Audio End-to-End Speech Fidelity (`Gold Text` vs `ASR -> LLM`, n = 10 `indic-parler-tts` WAVs)",
        "",
        f"- **ASR Engine**: `{asr_meta['backend']}` | **WER**: `{asr_meta['wer_pct']}%` | **CER**: `{asr_meta['cer_pct']}%` | **RTF**: `{asr_meta['rtf']}` | **Peak PyTorch VRAM**: `{asr_meta['peak_torch_vram_mb']} MiB` (nvidia-smi `{asr_meta['peak_nvidia_vram_mb']} MiB`)",
        f"- **VRAM Handoff**: ASR unloaded cleanly before `llama-server` started (`LLM Peak nvidia-smi = {report['vram_mb']['llm_peak_nvidia_mb']} MiB`).",
        "",
        "| Metric (Matched 10 `AMR-CM` Clips) | Gold Kannada `text_kn` -> LLM | `indic-parler-tts` -> ASR -> LLM | Degradation (`Δ = Gold - ASR`) |",
        "| --- | ---: | ---: | ---: |",
        f"| **Behaviour-Flagged F1** | {_fmt_pct(g10['binary_metrics']['f1'])} | {_fmt_pct(a10['binary_metrics']['f1'])} | **{deltas['f1_pct_pts']:+.1f} pp** ({deltas['f1']:+.4f}) |",
        f"| Negation / Safety FP Rate | {_fmt_pct(g10['negation_safety']['fp_rate'])} | {_fmt_pct(a10['negation_safety']['fp_rate'])} | {deltas['negation_fp_rate']:+.4f} |",
        f"| Domain Accuracy | {_fmt_pct(g10['domain_accuracy'])} | {_fmt_pct(a10['domain_accuracy'])} | {deltas['domain_accuracy']:+.4f} |",
        f"| Drug Class Accuracy | {_fmt_pct(g10['drug_class_accuracy'])} | {_fmt_pct(a10['drug_class_accuracy'])} | {deltas['drug_class_accuracy']:+.4f} |",
        f"| 4-Way Assertion Accuracy | {_fmt_pct(g10['assertion_accuracy'])} | {_fmt_pct(a10['assertion_accuracy'])} | {deltas['assertion_accuracy']:+.4f} |",
        f"| Drug / RxNorm Accuracy | {_fmt_pct(g10['drug_rxnorm_accuracy'])} | {_fmt_pct(a10['drug_rxnorm_accuracy'])} | {deltas['drug_rxnorm_accuracy']:+.4f} |",
        f"| Verbatim Quote Grounding Rate | {_fmt_pct(g10['quote_grounding_rate'])} | {_fmt_pct(a10['quote_grounding_rate'])} | {deltas['quote_grounding_rate']:+.4f} |",
        "",
        "## 3. Kannada ASR Benchmark on Google FLEURS (`kn_in`, n = 30 clips)",
        "",
        f"Source: `{report['fleurs_source']}`",
        "",
        "| Model | WER (%) | CER (%) | RTF | Load (s) | Infer (s) | Peak VRAM (MB) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for key in ("indic_transcribe", "sravaani", "whisper"):
        if key not in fleurs:
            continue
        r = fleurs[key]
        lines.append(
            f"| {r['model']} | {r['wer_pct']:.2f}% | {r['cer_pct']:.2f}% | {r['rtf']:.4f} | {r['load_s']:.2f} | {r['infer_s']:.2f} | {r['peak_vram_mb']:.1f} |"
        )

    lines.extend(["", "## 4. Observed Mismatch & Error Analysis", ""])
    mismatches = report["mismatches"]
    if not any(mismatches.values()):
        lines.append("Zero mismatches observed across all evaluated tracks.")
    else:
        for track, items in mismatches.items():
            if not items:
                lines.append(f"- **{track}**: 0 mismatches.")
                continue
            lines.append(f"- **{track}** ({len(items)} cases with at least one field mismatch):")
            for item in items:
                lines.append(f"  - `{item['id']}` ({item['category']}): {item['detail']}")

    lines.extend(
        [
            "",
            "## 5. Dataset Boundary & Synthetic-Audio Limitations",
            "",
            "1. **Synthetic Evaluation Corpus**: All 30 records in `eval/data/amr_eval_cases.json` are synthetic, reference-labeled community AMR scenarios (explicitly non-patient data) designed to stress-test code-mixed Kannada, One Health domains, negation traps, and brand/phonetic drug spellings.",
            "2. **Synthetic Speech Fidelity Proxy**: The 10 audio clips (`AMR-CM-01..10`) were generated via `indic-parler-tts` rather than collected from noisy rural households, veterinary clinics, or primary health centres; real-world field acoustics, background noise, and regional Karnataka dialects may increase ASR WER and downstream `ΔF1`.",
            "3. **FLEURS General-Domain Boundary**: Google FLEURS `kn_in` (n = 30) measures read-speech general Kannada transcription accuracy and does not include code-mixed English antimicrobial brand names.",
            "4. **Human-in-the-Loop Governance**: Automated LLM extraction and C4M ontology bindings remain decision-support drafts gated behind `review_status = pending_review` and deterministic audit flags (`ungrounded_quote`, `negated_or_denied`, `uncertain_claim`).",
            "",
        ]
    )
    return "\n".join(lines)


def _collect_llm_mismatches(
    cases: list[dict[str, Any]],
    preds: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Collect concise per-case mismatch explanations for structured LLM runs."""
    out: list[dict[str, str]] = []
    for c, p in zip(cases, preds):
        diffs: list[str] = []
        if p["pred_flagged"] != c["expected_flagged"]:
            diffs.append(f"flagged={p['pred_flagged']} (exp {c['expected_flagged']})")
        if p["pred_domain"] != c["domain"]:
            diffs.append(f"domain={p['pred_domain']} (exp {c['domain']})")
        if p["pred_drug_class"] != c["expected_drug_class"]:
            diffs.append(f"class={p['pred_drug_class']} (exp {c['expected_drug_class']})")
        if p["pred_assertion"] != c["expected_assertion"]:
            diffs.append(f"assertion={p['pred_assertion']} (exp {c['expected_assertion']})")
        if not p["rxnorm_match"]:
            diffs.append(
                f"drug/rxnorm={p['pred_drug_canonical']}/{p['pred_rxcui']} "
                f"(exp {c['expected_drug']}/{c['expected_rxcui']})"
            )
        if not p["quote_grounded"]:
            diffs.append("quote_grounded=False")
        if diffs:
            out.append({"id": c["id"], "category": c["category"], "detail": "; ".join(diffs)})
    return out


def _collect_regex_mismatches(
    cases: list[dict[str, Any]],
    preds: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Collect false-positive and false-negative cases for regex baseline."""
    out: list[dict[str, str]] = []
    for c, p in zip(cases, preds):
        if p["pred_flagged"] != c["expected_flagged"]:
            kind = "FP" if p["pred_flagged"] else "FN"
            out.append(
                {
                    "id": c["id"],
                    "category": c["category"],
                    "detail": f"{kind}: flagged={p['pred_flagged']} (exp {c['expected_flagged']}), matched={p['categories']}",
                }
            )
    return out


def run_benchmark(args: argparse.Namespace) -> dict[str, Any]:
    """Execute the full Phase 4 benchmark and persist JSON + Markdown outputs."""
    cases_path = Path(args.cases)
    cases: list[dict[str, Any]] = json.loads(cases_path.read_text(encoding="utf-8"))
    parler_dir = Path(args.parler_dir)
    audio_cases = [c for c in cases if c.get("audio_filename")]

    print(f"[1/5] Running Node regex baseline on {len(cases)} Kannada (text_kn) cases...", flush=True)
    regex_kn_preds = evaluate_regex_cases(cases, "text_kn")
    regex_kn_metrics = compute_system_metrics(cases, regex_kn_preds, include_structured=False)

    print(f"[2/5] Running Node regex baseline on {len(cases)} English (text_en) cases...", flush=True)
    regex_en_preds = evaluate_regex_cases(cases, "text_en")
    regex_en_metrics = compute_system_metrics(cases, regex_en_preds, include_structured=False)

    print(f"[3/5] Running indic-transcribe-core ASR on {len(audio_cases)} Parler-TTS clips...", flush=True)
    asr_pass = run_parler_asr_pass(audio_cases, parler_dir)

    print(
        f"[4/5] Running Gemma 4 E4B + C4M Ontology on {len(cases)} gold text_kn "
        f"+ {len(audio_cases)} ASR transcripts...",
        flush=True,
    )
    llm = LlamaServerClient()
    try:
        llm_gold_preds, llm_vram_gold_mb = run_llm_on_transcripts(
            llm, cases, [c["text_kn"] for c in cases]
        )
        llm_asr_preds, llm_vram_asr_mb = run_llm_on_transcripts(
            llm, audio_cases, asr_pass["transcripts"]
        )
    finally:
        llm.stop()

    llm_peak_vram_mb = max(
        [v for v in (llm_vram_gold_mb, llm_vram_asr_mb) if v is not None] or [0.0]
    )

    llm_gold_metrics = compute_system_metrics(cases, llm_gold_preds, include_structured=True)

    audio_ids = {c["id"] for c in audio_cases}
    gold_10_preds = [p for p in llm_gold_preds if p["id"] in audio_ids]
    gold_10_metrics = compute_system_metrics(audio_cases, gold_10_preds, include_structured=True)
    asr_10_metrics = compute_system_metrics(audio_cases, llm_asr_preds, include_structured=True)

    deltas = {
        "f1": round(gold_10_metrics["binary_metrics"]["f1"] - asr_10_metrics["binary_metrics"]["f1"], 4),
        "f1_pct_pts": round(
            (gold_10_metrics["binary_metrics"]["f1"] - asr_10_metrics["binary_metrics"]["f1"]) * 100.0, 2
        ),
        "negation_fp_rate": round(
            gold_10_metrics["negation_safety"]["fp_rate"]
            - asr_10_metrics["negation_safety"]["fp_rate"],
            4,
        ),
        "domain_accuracy": round(
            gold_10_metrics["domain_accuracy"] - asr_10_metrics["domain_accuracy"], 4
        ),
        "drug_class_accuracy": round(
            gold_10_metrics["drug_class_accuracy"] - asr_10_metrics["drug_class_accuracy"], 4
        ),
        "assertion_accuracy": round(
            gold_10_metrics["assertion_accuracy"] - asr_10_metrics["assertion_accuracy"], 4
        ),
        "drug_rxnorm_accuracy": round(
            gold_10_metrics["drug_rxnorm_accuracy"] - asr_10_metrics["drug_rxnorm_accuracy"], 4
        ),
        "quote_grounding_rate": round(
            gold_10_metrics["quote_grounding_rate"] - asr_10_metrics["quote_grounding_rate"], 4
        ),
    }

    print("[5/5] Summarizing Google FLEURS (kn_in) ASR benchmark...", flush=True)
    if args.run_fleurs:
        manifest_path = Path(args.fleurs_manifest)
        if not manifest_path.exists():
            raise FileNotFoundError(f"FLEURS manifest not found: {manifest_path}")
        fleurs_raw = run_fleurs_from_scratch(manifest_path)
        fleurs_source = f"live re-run ({manifest_path})"
    else:
        fleurs_path = Path(args.fleurs_results)
        if not fleurs_path.exists():
            raise FileNotFoundError(f"FLEURS results JSON not found: {fleurs_path}")
        fleurs_raw = json.loads(fleurs_path.read_text(encoding="utf-8"))
        fleurs_source = str(fleurs_path)
    fleurs_summary = summarize_fleurs(fleurs_raw)

    domains_count: dict[str, int] = {}
    classes_count: dict[str, int] = {}
    assertions_count: dict[str, int] = {}
    for c in cases:
        domains_count[c["domain"]] = domains_count.get(c["domain"], 0) + 1
        classes_count[c["expected_drug_class"]] = classes_count.get(c["expected_drug_class"], 0) + 1
        assertions_count[c["expected_assertion"]] = assertions_count.get(c["expected_assertion"], 0) + 1

    report: dict[str, Any] = {
        "dataset": {
            "path": str(cases_path),
            "total_cases": len(cases),
            "audio_cases": len(audio_cases),
            "synthetic_only": True,
            "domains": domains_count,
            "drug_classes": classes_count,
            "assertions": assertions_count,
        },
        "environment": {
            "cuda_available": torch.cuda.is_available(),
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
            "python": sys.executable,
            "llm_model": Path(llm.model_path).name,
            "asr_backend": asr_pass["backend"],
        },
        "vram_mb": {
            "asr_peak_torch_mb": asr_pass["peak_torch_vram_mb"],
            "asr_peak_nvidia_mb": asr_pass["peak_nvidia_vram_mb"],
            "llm_peak_nvidia_mb": llm_peak_vram_mb,
        },
        "systems": {
            "regex_kannada": regex_kn_metrics,
            "regex_english": regex_en_metrics,
            "llm_route_a_gold_kn": llm_gold_metrics,
        },
        "audio_speech_fidelity": {
            "asr_pass": {k: v for k, v in asr_pass.items() if k != "transcripts"},
            "gold_10_metrics": gold_10_metrics,
            "asr_10_metrics": asr_10_metrics,
            "deltas_gold_minus_asr": deltas,
        },
        "fleurs_source": fleurs_source,
        "fleurs_asr_summary": fleurs_summary,
        "mismatches": {
            "regex_kannada": _collect_regex_mismatches(cases, regex_kn_preds),
            "regex_english": _collect_regex_mismatches(cases, regex_en_preds),
            "llm_route_a_gold_kn": _collect_llm_mismatches(cases, llm_gold_preds),
            "llm_route_a_asr_10": _collect_llm_mismatches(audio_cases, llm_asr_preds),
        },
        "predictions": {
            "regex_kannada": regex_kn_preds,
            "regex_english": regex_en_preds,
            "llm_route_a_gold_kn": llm_gold_preds,
            "llm_route_a_asr_10": llm_asr_preds,
        },
    }

    out_json = Path(args.out_json)
    out_md = Path(args.out_md)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_md.parent.mkdir(parents=True, exist_ok=True)

    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    out_md.write_text(build_markdown_report(report), encoding="utf-8")
    print(f"Saved JSON -> {out_json}", flush=True)
    print(f"Saved Markdown -> {out_md}", flush=True)
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for the Phase 4 evaluation runner."""
    ap = argparse.ArgumentParser(description="AMR Pulse reproducible Phase 4 benchmark runner.")
    ap.add_argument("--cases", default=str(DEFAULT_CASES_PATH))
    ap.add_argument("--parler-dir", default=str(DEFAULT_PARLER_DIR))
    ap.add_argument("--fleurs-results", default=str(DEFAULT_FLEURS_RESULTS))
    ap.add_argument("--fleurs-manifest", default=str(DEFAULT_FLEURS_MANIFEST))
    ap.add_argument("--run-fleurs", action="store_true")
    ap.add_argument("--out-json", default=str(DEFAULT_OUT_JSON))
    ap.add_argument("--out-md", default=str(DEFAULT_OUT_MD))
    return ap.parse_args(argv)


if __name__ == "__main__":
    run_benchmark(parse_args())
