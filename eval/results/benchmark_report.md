# AMR Pulse — Reproducible Evaluation Report (Phase 4)

- **Dataset**: `eval/data/amr_eval_cases.json` (**30** stratified synthetic Kannada/code-mixed AMR reports)
- **Hardware**: `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (True CUDA) | Local `llama-server` (`Gemma 4 E4B Q4_K_XL`) + `indic-transcribe-core`
- **Cloud API Cost**: **$0.00** (100% local on-device execution)

## 1. Main Comparison: Regex Baseline vs Local Route A (n = 30)

| Metric | Regex (`classifier.js`, Kannada `text_kn`) | Regex (`classifier.js`, English `text_en`) | Local Route A (`Gemma 4 E4B` + C4M Ontology, `text_kn`) |
| --- | ---: | ---: | ---: |
| **Behaviour-Flagged F1** | 0.0% | 74.4% | **97.8%** |
| Precision | 0.0% | 76.2% | 95.7% |
| Recall | 0.0% | 72.7% | 100.0% |
| **Negation / Safety FP Rate** (`denied` + `unmentioned`, n=8) | 0.0% (0/8) | 62.5% (5/8) | **12.5%** (1/8) |
| Domain Accuracy (`Human`/`Animal`/`Environment`) | N/A | N/A | 90.0% |
| Drug Class Accuracy (5-way) | N/A | N/A | 100.0% |
| 4-Way Assertion Accuracy | N/A | N/A | 83.3% |
| Drug / RxNorm Resolution Accuracy | N/A | N/A | 100.0% |
| Verbatim Quote Grounding Rate | N/A | N/A | 100.0% |
| p50 Latency (s) | 0.000s | 0.000s | 8.823s |
| p95 Latency (s) | 0.001s | 0.001s | 9.543s |
| Peak GPU VRAM (MiB) | 0.0 | 0.0 | 4197.0 |
| Cloud API Cost | $0.00 | $0.00 | **$0.00** |

## 2. Audio End-to-End Speech Fidelity (`Gold Text` vs `ASR -> LLM`, n = 10 `indic-parler-tts` WAVs)

- **ASR Engine**: `indic-transcribe-core` | **WER**: `16.13%` | **CER**: `16.49%` | **RTF**: `0.2791` | **Peak PyTorch VRAM**: `2359.8 MiB` (nvidia-smi `2823.0 MiB`)
- **VRAM Handoff**: ASR unloaded cleanly before `llama-server` started (`LLM Peak nvidia-smi = 4197.0 MiB`).

| Metric (Matched 10 `AMR-CM` Clips) | Gold Kannada `text_kn` -> LLM | `indic-parler-tts` -> ASR -> LLM | Degradation (`Δ = Gold - ASR`) |
| --- | ---: | ---: | ---: |
| **Behaviour-Flagged F1** | 100.0% | 100.0% | **+0.0 pp** (+0.0000) |
| Negation / Safety FP Rate | 0.0% | 0.0% | +0.0000 |
| Domain Accuracy | 90.0% | 90.0% | +0.0000 |
| Drug Class Accuracy | 100.0% | 100.0% | +0.0000 |
| 4-Way Assertion Accuracy | 90.0% | 90.0% | +0.0000 |
| Drug / RxNorm Accuracy | 100.0% | 100.0% | +0.0000 |
| Verbatim Quote Grounding Rate | 100.0% | 100.0% | +0.0000 |

## 3. Kannada ASR Benchmark on Google FLEURS (`kn_in`, n = 30 clips)

Source: `/home/prtyksh/tmp/amr-pulse-eval/fleurs_results.json`

| Model | WER (%) | CER (%) | RTF | Load (s) | Infer (s) | Peak VRAM (MB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| bodhan-ai/indic-transcribe-core (kn) | 14.59% | 4.23% | 0.2142 | 7.95 | 92.89 | 2406.9 |
| SraVaani-1.0 | 18.68% | 4.09% | 0.0488 | 1.09 | 21.17 | 1870.2 |
| faster-whisper-large-v3-turbo-ct2 (int8_float16, kn) | 70.62% | 25.95% | 0.1476 | 6.60 | 64.00 | 995.0 |

## 4. Observed Mismatch & Error Analysis

- **regex_kannada** (22 cases with at least one field mismatch):
  - `AMR-EVAL-01` (Leftover reuse + viral belief): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-02` (OTC pharmacy without prescription): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-03` (Incomplete course (stopped early)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-04` (Antifungal sharing / given vs prescribed): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-05` (Animal antibiotic without vet): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-06` (Environment improper disposal): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-08` (UNCERTAIN antibiotic mention): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-10` (Pure Kannada generic antibiotic (no English drug)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-11` (Brand name OTC antibiotic (Augmentin)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-12` (Brand name incomplete course (Azithral)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-13` (Kannada phonetic drug sharing (Metronidazole)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-14` (Antiviral leftover self-medication (Acyclovir)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-15` (Antiviral shared without prescription (Oseltamivir)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-16` (Antifungal leftover + stopped early (Clotrimazole)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-18` (UNCERTAIN antiviral mention (Acyclovir)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-19` (Antiparasitic OTC without prescription (Albendazole)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-23` (Animal phonetic antibacterial without vet (Ceftriaxone)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-24` (Animal antiparasitic without vet (Ivermectin)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-26` (Animal UNCERTAIN human antibiotic given to pet): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-27` (Environment disposal into pond (Ciprofloxacin)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-28` (Environment disposal into soil (Ofloxacin)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-30` (Environment UNCERTAIN disposal near canal (Ivermectin)): FN: flagged=False (exp True), matched=[]
- **regex_english** (11 cases with at least one field mismatch):
  - `AMR-EVAL-04` (Antifungal sharing / given vs prescribed): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-05` (Animal antibiotic without vet): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-07` (NEGATION / DENIED antibiotic use): FP: flagged=True (exp False), matched=['Antibiotic used for possible viral symptoms']
  - `AMR-EVAL-08` (UNCERTAIN antibiotic mention): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-09` (NEGATIVE CONTROL (Non-antibiotic only)): FP: flagged=True (exp False), matched=['Unsafe environmental disposal or contamination']
  - `AMR-EVAL-13` (Kannada phonetic drug sharing (Metronidazole)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-17` (NEGATION / DENIED antifungal use (Itraconazole)): FP: flagged=True (exp False), matched=['Medicine obtained without prescription']
  - `AMR-EVAL-21` (NEGATIVE CONTROL non-antimicrobial (Cetirizine)): FP: flagged=True (exp False), matched=['Antibiotic used for possible viral symptoms']
  - `AMR-EVAL-23` (Animal phonetic antibacterial without vet (Ceftriaxone)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-24` (Animal antiparasitic without vet (Ivermectin)): FN: flagged=False (exp True), matched=[]
  - `AMR-EVAL-29` (Environment NEGATION / DENIED disposal (Levofloxacin)): FP: flagged=True (exp False), matched=['Unsafe environmental disposal or contamination']
- **llm_route_a_gold_kn** (7 cases with at least one field mismatch):
  - `AMR-EVAL-06` (Environment improper disposal): domain=Human (exp Environment)
  - `AMR-EVAL-09` (NEGATIVE CONTROL (Non-antibiotic only)): assertion=reported (exp unmentioned)
  - `AMR-EVAL-20` (NEGATIVE CONTROL brand non-antimicrobial (Dolo 650)): assertion=reported (exp unmentioned)
  - `AMR-EVAL-21` (NEGATIVE CONTROL non-antimicrobial (Cetirizine)): assertion=reported (exp unmentioned)
  - `AMR-EVAL-22` (NEGATIVE CONTROL non-antimicrobial (Ibuprofen)): assertion=reported (exp unmentioned)
  - `AMR-EVAL-28` (Environment disposal into soil (Ofloxacin)): domain=Human (exp Environment)
  - `AMR-EVAL-29` (Environment NEGATION / DENIED disposal (Levofloxacin)): flagged=True (exp False); domain=Human (exp Environment); assertion=reported (exp denied)
- **llm_route_a_asr_10** (2 cases with at least one field mismatch):
  - `AMR-EVAL-06` (Environment improper disposal): domain=Human (exp Environment)
  - `AMR-EVAL-09` (NEGATIVE CONTROL (Non-antibiotic only)): assertion=reported (exp unmentioned)

## 5. Dataset Boundary & Synthetic-Audio Limitations

1. **Synthetic Evaluation Corpus**: All 30 records in `eval/data/amr_eval_cases.json` are synthetic, reference-labeled community AMR scenarios (explicitly non-patient data) designed to stress-test code-mixed Kannada, One Health domains, negation traps, and brand/phonetic drug spellings.
2. **Synthetic Speech Fidelity Proxy**: The 10 audio clips (`AMR-CM-01..10`) were generated via `indic-parler-tts` rather than collected from noisy rural households, veterinary clinics, or primary health centres; real-world field acoustics, background noise, and regional Karnataka dialects may increase ASR WER and downstream `ΔF1`.
3. **FLEURS General-Domain Boundary**: Google FLEURS `kn_in` (n = 30) measures read-speech general Kannada transcription accuracy and does not include code-mixed English antimicrobial brand names.
4. **Human-in-the-Loop Governance**: Automated LLM extraction and C4M ontology bindings remain decision-support drafts gated behind `review_status = pending_review` and deterministic audit flags (`ungrounded_quote`, `negated_or_denied`, `uncertain_claim`).
