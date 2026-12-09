# AMR Pulse

AMR Pulse is a local-first community antimicrobial resistance (AMR) surveillance prototype for capturing Kannada and Kannada-English code-mixed field reports, extracting structured evidence on-device, resolving standardized clinical codes, and exporting HL7 FHIR R4 bundles behind a mandatory human review gate.

## Important Clinical Limitation

AMR Pulse is a public-health surveillance and awareness-support prototype. It does not diagnose patients or prescribe medicines. All automated extractions and terminology mappings start in `pending_review` status and require verification by a trained reviewer before entering approved ward analytics.

---

## System Overview & 100% Local Route A Architecture

AMR Pulse runs end-to-end on local hardware without calling external cloud APIs.

```text
Audio Upload (.wav/.mp3/.webm/.m4a/.ogg)
  -> ffmpeg 16 kHz mono PCM WAV normalization + Silero VAD silence trimming
  -> Local Kannada/Code-Mixed ASR (indic-transcribe-core or SraVaani-1.0)
  -> GPUPipelineManager VRAM handoff (unloads ASR before LLM on 6 GB GPUs)
  -> Local llama-server (Gemma 4 E4B UD-Q4_K_XL) with JSON Schema constrained decoding
  -> Verbatim Quote Grounding (Unicode NFC substring check) + deterministic safety flags
  -> C4M Terminology Resolver (RxNorm, SNOMED CT, ICD-10-CM, UCUM)
  -> SQLite persistence (pending_review) + HL7 FHIR R4 collection Bundle export
```

### Key Design Properties

- **18-Field Surveillance Schema (`backend/app/schemas.py`)**:
  - `VisitContext` (6 fields): `signal_id`, `household_code`, `ward`, `visit_week`, `domain` (`Human` | `Animal` | `Environment`), `subject_or_setting`.
  - `ReportedEvidence` (8 fields): `drug_name`, `drug_class` (`Antibacterial` | `Antifungal` | `Antiviral` | `Antiparasitic` | `Non-antimicrobial` | `Unknown`), `access_source`, `risk_behaviour`, `stated_belief`, `exposure_or_disposal_route`, `event_timing`, `assertion_status` (`reported` | `denied` | `uncertain` | `unmentioned`).
  - `AuditTrail` (4 fields): `supporting_quote`, `uncertainty_flag`, `review_status` (`pending_review` | `approved` | `rejected`), `model_schema_version` (`amr-pulse-v1`).
  - Additional extracted metadata: `symptoms`, `categories`, `dose_unit`, `duration_days`, `terminology`, and `safety_flags`.
- **Constrained JSON Schema Decoding (`backend/app/llm.py`)**: `LlamaServerClient` enforces `response_format.type = "json_schema"` with `strict: true` against `LLMExtractionOutput` at `temperature = 0.0` and thinking disabled (`--reasoning off --chat-template-kwargs '{"enable_thinking":false}'`).
- **Verbatim Quote Grounding & Safety Audit (`backend/app/pipeline.py`)**: `verify_quote_grounding` checks that the NFC-normalized `supporting_quote` appears verbatim in the transcript. Missing or paraphrased quotes raise `ungrounded_quote` and set `uncertainty_flag = true`. Additional deterministic flags include `negated_or_denied`, `uncertain_claim`, and `unverified_human_review_required`.
- **C4M Terminology Standards Only (`backend/app/ontology.py`)**: Resolves canonical drug names, symptoms, dose units, and course durations exclusively to **RxNorm**, **SNOMED CT**, **ICD-10-CM**, and **UCUM** (per C4M Lectures 07-11). **Zero WHO ATC or WHO AWaRe codes are used anywhere in the codebase.**
- **HL7 FHIR R4 Export (`backend/app/fhir.py`)**: Maps persisted records to an HL7 FHIR R4 `collection` Bundle containing `MedicationStatement`, `Condition`, and `Observation` resources with de-identified household/ward subject references and quote annotations.

---

## Privacy Guarantee

- **Zero external APIs**: Speech recognition, LLM extraction, ontology binding, and analytics run 100% on-device (`$0.00` cloud API cost).
- **Ephemeral audio files**: Uploaded audio files are written only to scoped temporary directories during `/api/transcribe` or `/api/intake-audio` preprocessing and removed immediately after inference.
- **Local persistence**: Structured surveillance records are stored locally in SQLite (`backend/data/amr_pulse.db` by default, gitignored).

---

## 6 GB VRAM Sequential Handoff & Environment Variables

`GPUPipelineManager` (`backend/app/gpu_manager.py`) coordinates ASR and `llama-server` under a thread lock so the full audio-to-FHIR pipeline runs reliably on 6 GB VRAM GPUs (tested on an NVIDIA GeForce RTX 3050 6GB Laptop GPU):

- **`AMR_KEEP_BOTH_LOADED=0` (default)**: Before running ASR, any managed `llama-server` subprocess is terminated. After ASR completes, model weights are deleted and `torch.cuda.empty_cache()` is called before launching `llama-server` for Gemma 4 E4B. Measured peak VRAM stays at `2823.0 MiB` during ASR and `4197.0 MiB` during LLM inference.
- **`AMR_KEEP_BOTH_LOADED=1`**: Keeps both ASR weights and `llama-server` resident in VRAM to avoid reload latency on 16+ GB GPUs.

### Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `AMR_ASR_BACKEND` | `indic-transcribe-core` | ASR backend (`indic-transcribe-core` or `sravaani`) |
| `AMR_ASR_MODEL_DIR` | `/home/prtyksh/models/indic-transcribe-core` | Local ASR weights directory (defaults to `/home/prtyksh/models/sravaani-1.0` when `AMR_ASR_BACKEND=sravaani`) |
| `AMR_LLAMA_SERVER_BIN` | `/home/prtyksh/llama.cpp/build/bin/llama-server` | Path to CUDA-enabled `llama-server` binary |
| `AMR_LLM_MODEL` | `/home/prtyksh/models/gemma-4-E4B-it-UD-Q4_K_XL.gguf` | Path to local Gemma 4 E4B GGUF model |
| `AMR_LLM_URL` | *(unset)* | Optional external OpenAI-compatible `llama-server` URL; bypasses managed subprocess lifecycle |
| `AMR_KEEP_BOTH_LOADED` | `0` | Set to `1`/`true`/`yes`/`on` on 16+ GB GPUs to keep ASR and LLM resident simultaneously |
| `AMR_DB_PATH` | `backend/data/amr_pulse.db` | Override SQLite database file path |
| `AMR_PYTHON` | *(unset)* | Override Python interpreter used by `scripts/dev.sh` |

---

## Prerequisites & Setup

1. **System dependencies**:
   - `ffmpeg` on `PATH` (required by `preprocess_audio` for normalizing browser/field audio to 16 kHz mono WAV).
   - Node.js + `npm` for the React/Vite frontend.
   - CUDA-built `llama.cpp` (`llama-server`).
2. **Backend Python environment (`uv`)**:
   ```bash
   cd backend
   uv venv .venv
   uv pip install --python .venv/bin/python -r requirements.txt
   ```
3. **Local ASR weights**:
   - **Default (`bodhan-ai/indic-transcribe-core`)**: Requires accepting gated HuggingFace terms for `bodhan-ai/indic-transcribe-core` and placing the local snapshot in `/home/prtyksh/models/indic-transcribe-core` (or setting `AMR_ASR_MODEL_DIR`).
   - **Optional fallback (`ARTPARK-IISc/SraVaani-1.0`)**: Place local snapshot in `/home/prtyksh/models/sravaani-1.0` and set `AMR_ASR_BACKEND=sravaani`.
4. **Local LLM GGUF & CUDA 12 shared libraries note**:
   - Download `gemma-4-E4B-it-UD-Q4_K_XL.gguf` into `/home/prtyksh/models/` (or set `AMR_LLM_MODEL`).
   - If your Python `torch` wheel uses CUDA 13 while `llama-server` was compiled against CUDA 12, `LlamaServerClient.start()` automatically prepends `/home/prtyksh/llama.cpp/build/bin:/usr/local/lib/ollama/cuda_v12` to `LD_LIBRARY_PATH` when spawning `llama-server`. Ensure compatible CUDA 12 runtime libraries are present if running `llama-server` externally.
5. **Frontend dependencies**:
   ```bash
   cd frontend
   npm install
   ```

---

## Running Locally

### One-Command Launcher (`scripts/dev.sh`)

Start both the FastAPI backend (`127.0.0.1:8000`) and Vite frontend (`127.0.0.1:5173`, proxying `/api` to port `8000`):

```bash
./scripts/dev.sh
```

Supported launcher flags:

- `--backend-only` / `--frontend-only`
- `--host <ip>` (default: `127.0.0.1`)
- `--backend-port <port>` (default: `8000`)
- `--frontend-port <port>` (default: `5173`)
- `-h` / `--help`

### Manual Startup (`bash` and `fish`)

**bash:**
```bash
# Terminal 1 (Backend)
cd backend
AMR_KEEP_BOTH_LOADED=0 /home/prtyksh/tools/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 (Frontend)
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

**fish:**
```fish
# Terminal 1 (Backend)
cd backend
set -gx AMR_KEEP_BOTH_LOADED 0
/home/prtyksh/tools/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 (Frontend)
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

### Tests, Linting, Build & Benchmark

```bash
# Backend unit & API tests
/home/prtyksh/tools/.venv/bin/pytest backend/tests/ -v

# Frontend lint & production build
cd frontend && npm run lint && npm run build

# Reproducible evaluation benchmark (from repo root)
/home/prtyksh/tools/.venv/bin/python eval/run_benchmark.py
```

---

## FastAPI API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Service health, active ASR/LLM config, VRAM mode, and CUDA availability |
| `POST` | `/api/transcribe` | Multipart audio upload -> 16 kHz mono WAV + Silero VAD -> local Kannada ASR |
| `POST` | `/api/analyze` | JSON text intake -> constrained LLM extraction, quote grounding, C4M resolution -> `pending_review` record |
| `POST` | `/api/intake-audio` | End-to-end multipart audio upload -> ASR -> VRAM handoff -> LLM extraction -> persisted record + `asr_meta` |
| `GET` | `/api/reports` | List stored reports with optional `review_status` and `ward` query filters |
| `GET` | `/api/reports/{signal_id}` | Fetch a single persisted `AMRReportRecord` |
| `PATCH` | `/api/reports/{signal_id}/review` | Approve or reject a report and optionally apply field overrides (re-resolves C4M bindings) |
| `GET` | `/api/reports/{signal_id}/fhir` | Export an `AMRReportRecord` as an HL7 FHIR R4 `collection` Bundle |
| `GET` | `/api/analytics/wards` | Aggregated ward-level surveillance counts (`approved_only=true` by default) |

---

## Benchmark Results

All metrics below are reproduced from `eval/results/benchmark_report.md` on an `NVIDIA GeForce RTX 3050 6GB Laptop GPU` (True CUDA) with local `llama-server` (`Gemma 4 E4B Q4_K_XL`) and `indic-transcribe-core` at **$0.00** cloud API cost.

### 1. Main Comparison: Regex Baseline vs Local Route A (n = 30)

Dataset: `eval/data/amr_eval_cases.json` (30 stratified synthetic Kannada/code-mixed AMR reports).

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

### 2. Audio End-to-End Speech Fidelity (`Gold Text` vs `ASR -> LLM`, n = 10 `indic-parler-tts` WAVs)

- **ASR Engine**: `indic-transcribe-core` | **WER**: `16.13%` | **CER**: `16.49%` | **RTF**: `0.2791` | **Peak PyTorch VRAM**: `2359.8 MiB` (nvidia-smi `2823.0 MiB`)
- **VRAM Handoff**: ASR unloaded cleanly before `llama-server` started (`LLM Peak nvidia-smi = 4197.0 MiB`).

| Metric (Matched 10 `AMR-CM` Clips) | Gold Kannada `text_kn` -> LLM | `indic-parler-tts` -> ASR -> LLM | Degradation (`Delta = Gold - ASR`) |
| --- | ---: | ---: | ---: |
| **Behaviour-Flagged F1** | 100.0% | 100.0% | **+0.0 pp** (+0.0000) |
| Negation / Safety FP Rate | 0.0% | 0.0% | +0.0000 |
| Domain Accuracy | 90.0% | 90.0% | +0.0000 |
| Drug Class Accuracy | 100.0% | 100.0% | +0.0000 |
| 4-Way Assertion Accuracy | 90.0% | 90.0% | +0.0000 |
| Drug / RxNorm Accuracy | 100.0% | 100.0% | +0.0000 |
| Verbatim Quote Grounding Rate | 100.0% | 100.0% | +0.0000 |

### 3. Kannada ASR Benchmark on Google FLEURS (`kn_in`, n = 30 clips)

| Model | WER (%) | CER (%) | RTF | Load (s) | Infer (s) | Peak VRAM (MB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| bodhan-ai/indic-transcribe-core (kn) | 14.59% | 4.23% | 0.2142 | 7.95 | 92.89 | 2406.9 |
| SraVaani-1.0 | 18.68% | 4.09% | 0.0488 | 1.09 | 21.17 | 1870.2 |
| faster-whisper-large-v3-turbo-ct2 (int8_float16, kn) | 70.62% | 25.95% | 0.1476 | 6.60 | 64.00 | 995.0 |

---

## Limitations

1. **Synthetic `n = 30` Evaluation Corpus**: All 30 records in `eval/data/amr_eval_cases.json` are synthetic, non-patient reference scenarios created to evaluate code-mixed Kannada, One Health domains, negation handling, and brand/phonetic drug spellings.
2. **Synthetic Speech Fidelity Proxy (`n = 10`)**: The 10 audio clips (`AMR-CM-01..10`) were synthesized with `indic-parler-tts` rather than recorded in noisy households, veterinary clinics, or primary health centres. Real field acoustics and regional dialects may increase WER and downstream extraction errors.
3. **Google FLEURS General-Domain Boundary**: Google FLEURS `kn_in` (`n = 30`) measures general read-speech Kannada accuracy and does not include code-mixed English antimicrobial brand names.
4. **Mandatory Human Review Gate**: All records enter SQLite with `review_status = pending_review`, deterministic safety flags (`ungrounded_quote`, `negated_or_denied`, `uncertain_claim`, `unverified_human_review_required`), and ward analytics gated to `approved_only=true` by default.
