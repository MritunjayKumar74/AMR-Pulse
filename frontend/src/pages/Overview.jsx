const TEAM_MEMBERS = [
  { name: "Sukhmani Kaur", role: "Project Lead & Research Direction", roll: "Group 5" },
  { name: "Prerak Tanwar", role: "Data Schema & Annotation", roll: "Group 5" },
  { name: "Mritunjay Kumar", role: "AMR & One Health Research", roll: "Group 5" },
  { name: "Aman Sachdeva", role: "Baseline Metrics & F1 Analysis", roll: "Group 5" },
  { name: "Pratyaksh Kumar", role: "Local ASR, Gemma 4 & Full-Stack", roll: "2024431" },
  { name: "Krish Kumar", role: "LLM Extraction & Error Testing", roll: "Group 5" },
  { name: "Sourabh", role: "Evaluation Design & Methodology", roll: "Group 5" },
  { name: "Arjun Kumar", role: "References & Documentation", roll: "Group 5" },
  { name: "Sandeep", role: "Research & Case Organization", roll: "Group 5" },
  { name: "Lakshya Verma", role: "Presentation Support", roll: "Group 5" },
];

function Overview({ pendingCount = 0, onLogReport, onVerifyReports }) {
  return (
    <div className="scene">
      <section className="hero-block">
        <div className="hero-pill">
          <span className="status-dot"></span>
          <span>100% On-Device Local AI · Zero Cloud API Egress</span>
        </div>
        <h1 className="hero-title">
          Kannada voice to <span className="accent-word">verified AMR</span> surveillance.
        </h1>
        <p className="hero-subtitle">
          Community health workers record everyday antibiotic habits in Kannada. Two local AI models run sequentially on a single 6 GB laptop GPU, bind clinical terms to CM (Computing for Medicine) standards, and hold every output for human review.
        </p>

        <div className="hero-actions">
          <button
            type="button"
            className="btn-editorial-primary"
            onClick={onLogReport}
          >
            Log a Field Report
          </button>
          <button
            type="button"
            className="btn-editorial-secondary"
            onClick={onVerifyReports}
          >
            Verify Logged Reports
            <span className="queue-count-pill tabular">
              {pendingCount} pending
            </span>
          </button>
        </div>
      </section>

      <hr className="section-divider" />

      <section>
        <div className="cornerstone-header">
          <p className="eyebrow-label">Core Local AI Architecture</p>
          <h2>Two specialized models sharing one 6 GB laptop GPU</h2>
          <p>
            Patient audio never leaves the device. To run comfortably inside an RTX 3050 (6,144 MiB VRAM), our coordinator automatically unloads Speech Recognition before spawning the Language Model.
          </p>
        </div>

        <div className="cornerstone-grid">
          <div className="model-card asr-card">
            <div>
              <span className="model-badge badge-asr">Model 1 · Listen (ASR)</span>
              <h3>indic-transcribe-core</h3>
              <p>
                Preprocesses field audio with Silero VAD and converts Kannada and code-mixed speech to text.
              </p>
            </div>

            <div className="model-visual-box">
              <svg viewBox="0 0 300 44" width="100%" aria-label="Waveform to Kannada Text">
                <defs>
                  <marker id="blueArrowCard1" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                    <path d="M0,0 L6,3 L0,6 Z" fill="#0071e3" />
                  </marker>
                </defs>
                <rect x="0" y="14" width="3.5" height="16" rx="1.7" fill="#1d1d1f" opacity="0.35" />
                <rect x="7" y="8" width="3.5" height="28" rx="1.7" fill="#1d1d1f" opacity="0.6" />
                <rect x="14" y="4" width="3.5" height="36" rx="1.7" fill="#0071e3" />
                <rect x="21" y="11" width="3.5" height="22" rx="1.7" fill="#0071e3" />
                <rect x="28" y="6" width="3.5" height="32" rx="1.7" fill="#1d1d1f" />
                <rect x="35" y="13" width="3.5" height="18" rx="1.7" fill="#1d1d1f" opacity="0.5" />
                <rect x="42" y="9" width="3.5" height="26" rx="1.7" fill="#0071e3" />
                <rect x="49" y="16" width="3.5" height="12" rx="1.7" fill="#1d1d1f" opacity="0.4" />
                <path d="M64 22 L96 22" stroke="#0071e3" strokeWidth="1.8" markerEnd="url(#blueArrowCard1)" />
                <rect x="106" y="6" width="194" height="32" rx="8" fill="#f5f5f7" />
                <text x="203" y="26" fontSize="12" fontWeight="600" fill="#1d1d1f" textAnchor="middle">
                  Kannada / Code-Mixed Text
                </text>
              </svg>
              <div className="bar-item">
                <div className="bar-meta" style={{ fontSize: "12px", flexWrap: "nowrap" }}>
                  <span className="bar-label" style={{ whiteSpace: "nowrap" }}>14.59% WER (FLEURS)</span>
                  <span className="bar-value tabular" style={{ color: "var(--green)", whiteSpace: "nowrap" }}>
                    Whisper: 70.62%
                  </span>
                </div>
                <div className="bar-track" style={{ height: "6px" }}>
                  <div className="bar-fill green" style={{ width: "85.4%" }}></div>
                </div>
              </div>
            </div>

            <div className="model-spec-line tabular">
              2,823 MiB VRAM · Silero VAD · 0.214 RTF
            </div>
          </div>

          <div className="model-card llm-card">
            <div>
              <span className="model-badge badge-llm">Model 2 · Reason (LLM)</span>
              <h3>Gemma 4 E4B (Q4_K_XL)</h3>
              <p>
                Runs via local llama-server with strict JSON Schema decoding to extract 18 fields, quote proof, and CM codes.
              </p>
            </div>

            <div className="model-visual-box">
              <svg viewBox="0 0 320 44" width="100%" aria-label="Transcript to Structured CM JSON">
                <defs>
                  <marker id="blueArrowCard2" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                    <path d="M0,0 L6,3 L0,6 Z" fill="#0071e3" />
                  </marker>
                  <marker id="greenArrowCard2" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                    <path d="M0,0 L6,3 L0,6 Z" fill="#28cd41" />
                  </marker>
                </defs>
                <rect x="0" y="6" width="84" height="32" rx="8" fill="#f5f5f7" />
                <text x="42" y="26" fontSize="11.5" fontWeight="600" fill="#1d1d1f" textAnchor="middle">
                  Transcript
                </text>
                <path d="M88 22 L106 22" stroke="#0071e3" strokeWidth="1.8" markerEnd="url(#blueArrowCard2)" />
                <rect x="110" y="6" width="114" height="32" rx="8" fill="#f0f6ff" stroke="rgba(0,113,227,0.35)" />
                <text x="167" y="26" fontSize="11.5" fontWeight="600" fill="#0071e3" textAnchor="middle">
                  18-Field JSON
                </text>
                <path d="M228 22 L246 22" stroke="#28cd41" strokeWidth="1.8" markerEnd="url(#greenArrowCard2)" />
                <rect x="250" y="6" width="70" height="32" rx="8" fill="rgba(40,205,65,0.12)" />
                <text x="285" y="26" fontSize="11.5" fontWeight="600" fill="#1d8f3a" textAnchor="middle">
                  RxNorm
                </text>
              </svg>
              <div className="bar-item">
                <div className="bar-meta" style={{ fontSize: "12px", flexWrap: "nowrap" }}>
                  <span className="bar-label" style={{ whiteSpace: "nowrap" }}>97.8% F1 (Kannada)</span>
                  <span className="bar-value tabular" style={{ color: "var(--green)", whiteSpace: "nowrap" }}>
                    100% Quote Grounded
                  </span>
                </div>
                <div className="bar-track" style={{ height: "6px" }}>
                  <div className="bar-fill accent" style={{ width: "97.8%" }}></div>
                </div>
              </div>
            </div>

            <div className="model-spec-line tabular">
              4,197 MiB VRAM · 4.8 GiB GGUF · Temp 0.0
            </div>
          </div>

          <div
            className="editorial-panel"
            style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}
          >
            <div>
              <h3>Sequential VRAM Handoff</h3>
              <p className="panel-caption">
                GPUPipelineManager guarantees total VRAM stays well under 6,144 MiB.
              </p>
            </div>
            <svg viewBox="0 0 420 185" width="100%" aria-label="6 GB VRAM Sequential Handoff Diagram">
              <defs>
                <marker id="blueArrowHandoff" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
                  <path d="M0,0 L6,3 L0,6 Z" fill="#0071e3" />
                </marker>
              </defs>
              <text x="0" y="16" fontSize="12" fontWeight="600" fill="#d70015">
                RTX 3050 Hardware Limit (6,144 MiB)
              </text>
              <line x1="0" y1="25" x2="420" y2="25" stroke="#d70015" strokeWidth="1.5" strokeDasharray="4 3" />

              <rect x="2" y="72" width="168" height="72" rx="10" fill="#1d1d1f" />
              <text x="86" y="96" fontSize="11.5" fontWeight="600" fill="#ffffff" textAnchor="middle">
                1. indic-transcribe-core
              </text>
              <text x="86" y="114" fontSize="10.5" fill="#a1a1a6" textAnchor="middle">
                Kannada Speech to Text
              </text>
              <text x="86" y="132" fontSize="11.5" fontWeight="600" fill="#28cd41" textAnchor="middle">
                2,823 MiB Peak
              </text>

              <path d="M176 108 L216 108" stroke="#0071e3" strokeWidth="1.8" markerEnd="url(#blueArrowHandoff)" />
              <text x="196" y="95" fontSize="10.5" fontWeight="600" fill="#0071e3" textAnchor="middle">
                Unload
              </text>

              <rect x="224" y="44" width="194" height="100" rx="10" fill="#0071e3" />
              <text x="321" y="72" fontSize="11.5" fontWeight="600" fill="#ffffff" textAnchor="middle">
                2. Gemma 4 E4B (llama.cpp)
              </text>
              <text x="321" y="91" fontSize="10.5" fill="#d6e9ff" textAnchor="middle">
                18-Field JSON + Quote Proof
              </text>
              <text x="321" y="109" fontSize="10.5" fill="#d6e9ff" textAnchor="middle">
                + RxNorm / SNOMED / ICD-10
              </text>
              <text x="321" y="130" fontSize="11.5" fontWeight="600" fill="#ffffff" textAnchor="middle">
                4,197 MiB Peak
              </text>

              <text x="0" y="170" fontSize="11.5" fill="#515154">
                Zero cloud API calls · LLM median latency 8.82s
              </text>
            </svg>
          </div>
        </div>
      </section>

      <hr className="section-divider" />

      <section>
        <div className="cm-header-single">
          <p className="eyebrow-label">LLM Constraints &amp; Computing for Medicine (CM)</p>
          <h2>Constrained Gemma 4 extraction with CM clinical standards</h2>
          <p>
            Every extraction passes through schema-locked decoding, verbatim transcript verification, and Computing for Medicine (CM) interoperability standards.
          </p>
        </div>

        <div className="cm-funnel-strip">
          <div className="cm-funnel-stage">
            <span className="cm-funnel-kicker">1. Constrained Decoding</span>
            <span className="cm-funnel-title">JSON Schema strict: true · Temp 0.0</span>
            <span className="cm-funnel-desc">Locks all 18 surveillance fields with thinking disabled and 0 hallucinated keys.</span>
          </div>

          <svg className="flow-arrow-svg" width="22" height="14" viewBox="0 0 24 14" aria-hidden="true">
            <path d="M1 7h20m0 0l-5-5m5 5l-5 5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>

          <div className="cm-funnel-stage stage-green">
            <span className="cm-funnel-kicker">2. Evidence Proof</span>
            <span className="cm-funnel-title">Unicode NFC Quote Grounding</span>
            <span className="cm-funnel-desc">Verifies supporting_quote exists word-for-word in the Kannada transcript (100% match).</span>
          </div>

          <svg className="flow-arrow-svg" width="22" height="14" viewBox="0 0 24 14" aria-hidden="true">
            <path d="M1 7h20m0 0l-5-5m5 5l-5 5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>

          <div className="cm-funnel-stage stage-amber">
            <span className="cm-funnel-kicker">3. Clinical Coding &amp; Gate</span>
            <span className="cm-funnel-title">CM Ontologies + Human Sign-Off</span>
            <span className="cm-funnel-desc">Maps terms deterministically, exports HL7 FHIR R4, and waits in Pending Review.</span>
          </div>
        </div>

        <div className="cm-split-grid">
          <div className="editorial-panel">
            <h3>CM Clinical Ontology Bindings</h3>
            <p className="panel-caption">
              Deterministic local tables normalize Kannada phonetics and brand names strictly to CM course standards (zero WHO ATC or WHO AWaRe codes).
            </p>

            <div className="cm-ontology-list">
              <div className="cm-ontology-item">
                <div className="cm-ontology-top">
                  <span className="cm-ontology-name">RxNorm (NLM Normalized Drugs)</span>
                  <span className="cm-ontology-count tabular" style={{ color: "var(--green)" }}>24 Drugs</span>
                </div>
                <div className="bar-track" style={{ height: "7px" }}>
                  <div className="bar-fill green" style={{ width: "100%" }}></div>
                </div>
                <span className="cm-ontology-example">Example: Augmentin / ಅಮೋಕ್ಸಿಸಿಲಿನ್ resolves to amoxicillin (RxCUI 723)</span>
              </div>

              <div className="cm-ontology-item">
                <div className="cm-ontology-top">
                  <span className="cm-ontology-name">SNOMED CT &amp; ICD-10-CM (Symptoms)</span>
                  <span className="cm-ontology-count tabular" style={{ color: "var(--blue)" }}>8 Concepts</span>
                </div>
                <div className="bar-track" style={{ height: "7px" }}>
                  <div className="bar-fill accent" style={{ width: "68%" }}></div>
                </div>
                <span className="cm-ontology-example">Example: Fever resolves to SNOMED CT 386661006 + ICD-10-CM R50.9</span>
              </div>

              <div className="cm-ontology-item">
                <div className="cm-ontology-top">
                  <span className="cm-ontology-name">UCUM (Dose &amp; Duration Units)</span>
                  <span className="cm-ontology-count tabular" style={{ color: "var(--ink)" }}>5 Units</span>
                </div>
                <div className="bar-track" style={{ height: "7px" }}>
                  <div className="bar-fill" style={{ width: "44%" }}></div>
                </div>
                <span className="cm-ontology-example">Standardized units across mg, mL, tablets, and course days (d)</span>
              </div>
            </div>
          </div>

          <div className="editorial-panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
            <div>
              <h3>HL7 FHIR R4 Bundle Export</h3>
              <p className="panel-caption">
                Each approved signal exports as a de-identified collection Bundle ready for public-health interoperability.
              </p>
            </div>

            <svg viewBox="0 0 360 170" width="100%" aria-label="HL7 FHIR R4 Bundle Resource Tree">
              <rect x="4" y="58" width="114" height="54" rx="10" fill="#1d1d1f" />
              <text x="61" y="81" fontSize="11.5" fontWeight="600" fill="#ffffff" textAnchor="middle">HL7 FHIR R4</text>
              <text x="61" y="98" fontSize="10" fill="#a1a1a6" textAnchor="middle">collection Bundle</text>

              <path d="M118 85 L154 30" stroke="#28cd41" strokeWidth="1.6" />
              <path d="M118 85 L154 85" stroke="#0071e3" strokeWidth="1.6" />
              <path d="M118 85 L154 140" stroke="#ff9f0a" strokeWidth="1.6" />

              <rect x="156" y="8" width="198" height="42" rx="9" fill="rgba(40, 205, 65, 0.1)" stroke="rgba(40, 205, 65, 0.4)" />
              <text x="170" y="26" fontSize="11.5" fontWeight="700" fill="#1d8f3a">MedicationStatement</text>
              <text x="170" y="41" fontSize="10" fill="#515154">RxNorm RxCUI + active / not-taken</text>

              <rect x="156" y="64" width="198" height="42" rx="9" fill="#f0f6ff" stroke="rgba(0, 113, 227, 0.35)" />
              <text x="170" y="82" fontSize="11.5" fontWeight="700" fill="#0071e3">Condition</text>
              <text x="170" y="97" fontSize="10" fill="#515154">SNOMED CT + ICD-10-CM symptoms</text>

              <rect x="156" y="120" width="198" height="42" rx="9" fill="rgba(255, 159, 10, 0.12)" stroke="rgba(255, 159, 10, 0.45)" />
              <text x="170" y="138" fontSize="11.5" fontWeight="700" fill="#a85a00">Observation</text>
              <text x="170" y="153" fontSize="10" fill="#515154">Verbatim quote + One Health domain</text>
            </svg>
          </div>
        </div>
      </section>

      <hr className="section-divider" />

      <section>
        <p className="eyebrow-label">Continuous Pipeline Flow</p>
        <h2 style={{ fontSize: "26px", fontWeight: 700, letterSpacing: "-0.02em", marginBottom: "6px" }}>
          How a single voice clip turns into an approved public-health record
        </h2>
        <p style={{ margin: 0, fontSize: "15px", color: "var(--ink-secondary)" }}>
          Every stage produces a verified artifact handed directly to the next stage.
        </p>

        <div className="continuity-track">
          <div className="flow-node">
            <span className="flow-node-tag">Stage 1 · Capture</span>
            <h4>Voice Input &amp; VAD</h4>
            <p>ASHA records field speech or selects a synthetic Kannada clip. Silero VAD removes dead air.</p>
          </div>

          <div className="flow-connector">
            <span className="flow-artifact-label">16 kHz WAV</span>
            <svg className="flow-arrow-svg" width="24" height="14" viewBox="0 0 24 14">
              <path d="M1 7h20m0 0l-5-5m5 5l-5 5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>

          <div className="flow-node">
            <span className="flow-node-tag">Stage 2 · Listen</span>
            <h4>indic-transcribe-core</h4>
            <p>Converts Kannada and code-mixed speech locally into editable text, then clears VRAM.</p>
          </div>

          <div className="flow-connector">
            <span className="flow-artifact-label">Kannada Text</span>
            <svg className="flow-arrow-svg" width="24" height="14" viewBox="0 0 24 14">
              <path d="M1 7h20m0 0l-5-5m5 5l-5 5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>

          <div className="flow-node">
            <span className="flow-node-tag">Stage 3 · Reason</span>
            <h4>Gemma 4 + CM</h4>
            <p>Fills 18 JSON fields, verifies an exact transcript quote, and attaches RxNorm / SNOMED codes.</p>
          </div>

          <div className="flow-connector">
            <span className="flow-artifact-label">Draft + Quote</span>
            <svg className="flow-arrow-svg" width="24" height="14" viewBox="0 0 24 14">
              <path d="M1 7h20m0 0l-5-5m5 5l-5 5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>

          <div className="flow-node">
            <span className="flow-node-tag">Stage 4 · Verify</span>
            <h4>Human Gate &amp; FHIR</h4>
            <p>Reviewer checks the quote, approves or rejects the draft, and unlocks ward analytics &amp; FHIR R4 export.</p>
          </div>
        </div>
      </section>

      <hr className="section-divider" />

      <section className="benchmark-grid">
        <div className="editorial-panel">
          <h3>Why Constrained Gemma 4 Replaced Keyword Rules</h3>
          <p className="panel-caption">
            Both systems were benchmarked using <strong>eval/run_benchmark.py</strong> on the same <strong>n = 30</strong> Kannada/English AMR cases. Legacy Baseline refers to the original JavaScript keyword/regex engine (<strong>classifier.js</strong>).
          </p>

          <div className="bar-chart">
            <div className="bar-item">
              <div className="bar-meta">
                <span className="bar-label">Local Route A: Gemma 4 E4B on Kannada text (F1 Score)</span>
                <span className="bar-value tabular" style={{ color: "var(--green)" }}>97.8%</span>
              </div>
              <div className="bar-track">
                <div className="bar-fill green" style={{ width: "97.8%" }}></div>
              </div>
              <div className="bar-sub">
                Precision 95.7%, Recall 100.0%, RxNorm match 100.0%, Quote Grounding 100.0%.
              </div>
            </div>

            <div className="bar-item">
              <div className="bar-meta">
                <span className="bar-label">Legacy Regex Baseline on English translations (classifier.js)</span>
                <span className="bar-value tabular">74.4%</span>
              </div>
              <div className="bar-track">
                <div className="bar-fill muted" style={{ width: "74.4%" }}></div>
              </div>
              <div className="bar-sub">
                Works only after manual English translation; cannot separate human vs animal vs environment domains.
              </div>
            </div>

            <div className="bar-item">
              <div className="bar-meta">
                <span className="bar-label">Legacy Regex Baseline on raw Kannada text (classifier.js)</span>
                <span className="bar-value tabular" style={{ color: "var(--red)" }}>0.0%</span>
              </div>
              <div className="bar-track">
                <div className="bar-fill red" style={{ width: "2%" }}></div>
              </div>
              <div className="bar-sub">
                Measured 0/22 true Kannada cases recalled because regex patterns only match hardcoded English keywords.
              </div>
            </div>
          </div>
        </div>

        <div
          className="editorial-panel"
          style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "16px" }}
        >
          <div>
            <h3>Negation &amp; Negative-Control Trap Accuracy (n = 8)</h3>
            <p className="panel-caption">
              Eight test cases explicitly say antibiotics were <strong>not taken</strong> (e.g., &quot;I had old amoxicillin at home, I did NOT take it&quot;) or mention only non-antibiotics like paracetamol. Lower false-positive rate is better.
            </p>

            <div className="paired-negation-box">
              <div className="bar-item">
                <div className="bar-meta">
                  <span className="bar-label">Legacy Regex False-Positive Rate (English)</span>
                  <span className="bar-value tabular" style={{ color: "var(--red)" }}>
                    62.5% (5 / 8 wrong flags)
                  </span>
                </div>
                <div className="bar-track">
                  <div className="bar-fill red" style={{ width: "62.5%" }}></div>
                </div>
              </div>

              <div className="bar-item">
                <div className="bar-meta">
                  <span className="bar-label">Local Gemma 4 E4B False-Positive Rate (Kannada)</span>
                  <span className="bar-value tabular" style={{ color: "var(--green)" }}>
                    12.5% (1 / 8 · 5x fewer errors)
                  </span>
                </div>
                <div className="bar-track">
                  <div className="bar-fill green" style={{ width: "12.5%" }}></div>
                </div>
              </div>
            </div>
          </div>

          <div className="paired-negation-box">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
              <strong style={{ fontSize: "14px", color: "var(--blue)" }}>
                Speech-to-Extraction Fidelity (n = 10 Audio Clips)
              </strong>
              <span className="tabular" style={{ fontSize: "14px", fontWeight: 700, color: "var(--green)" }}>
                +0.0 pp F1 loss
              </span>
            </div>
            <p style={{ margin: 0, fontSize: "13px", color: "var(--ink-secondary)", lineHeight: 1.45 }}>
              Running live <strong>indic-parler-tts -&gt; indic-transcribe-core -&gt; Gemma 4</strong> matched Gold text <strong>100.0% vs 100.0% F1</strong> and <strong>100.0% Drug/RxNorm match</strong> across all 10 matched clips.
            </p>
          </div>
        </div>
      </section>

      <hr className="section-divider" />

      <section>
        <p className="eyebrow-label">Observed Evaluation Ledger (RTX 3050 · $0.00 Cloud API)</p>
        <h2 style={{ fontSize: "24px", fontWeight: 700, letterSpacing: "-0.02em", marginBottom: "16px" }}>
          All measured benchmark numbers in one reference table
        </h2>

        <div className="raw-table-wrap" style={{ marginBottom: "24px" }}>
          <table className="eval-table">
            <thead>
              <tr>
                <th>System Evaluated (n = 30 Corpus)</th>
                <th>Flagged F1</th>
                <th>Precision</th>
                <th>Recall</th>
                <th>Negation FP (n=8)</th>
                <th>Domain Acc</th>
                <th>Drug / RxNorm Acc</th>
                <th>Quote Grounded</th>
                <th>p50 Latency</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Legacy Regex (classifier.js · Kannada)</td>
                <td className="tabular">0.0%</td>
                <td className="tabular">0.0%</td>
                <td className="tabular">0.0%</td>
                <td className="tabular">0.0% (0/8)</td>
                <td>N/A</td>
                <td>N/A</td>
                <td>N/A</td>
                <td className="tabular">0.000s</td>
              </tr>
              <tr>
                <td>Legacy Regex (classifier.js · English)</td>
                <td className="tabular">74.4%</td>
                <td className="tabular">76.2%</td>
                <td className="tabular">72.7%</td>
                <td className="tabular">62.5% (5/8)</td>
                <td>N/A</td>
                <td>N/A</td>
                <td>N/A</td>
                <td className="tabular">0.000s</td>
              </tr>
              <tr className="highlight-row">
                <td>Local Route A (Gemma 4 E4B + CM · Kannada)</td>
                <td className="tabular">97.8%</td>
                <td className="tabular">95.7%</td>
                <td className="tabular">100.0%</td>
                <td className="tabular">12.5% (1/8)</td>
                <td className="tabular">90.0%</td>
                <td className="tabular">100.0%</td>
                <td className="tabular">100.0%</td>
                <td className="tabular">8.823s</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="raw-table-wrap">
          <table className="eval-table">
            <thead>
              <tr>
                <th>Kannada ASR Model Selection (Google FLEURS kn_in, n = 30 clips)</th>
                <th>WER</th>
                <th>CER</th>
                <th>RTF</th>
                <th>Load Time</th>
                <th>Infer Total (30 clips)</th>
                <th>Peak VRAM</th>
              </tr>
            </thead>
            <tbody>
              <tr className="highlight-row">
                <td>bodhan-ai/indic-transcribe-core (Selected Primary)</td>
                <td className="tabular">14.59%</td>
                <td className="tabular">4.23%</td>
                <td className="tabular">0.2142</td>
                <td className="tabular">7.95s</td>
                <td className="tabular">92.89s</td>
                <td className="tabular">2,406.9 MB</td>
              </tr>
              <tr>
                <td>ARTPARK-IISc/SraVaani-1.0 (Optional Env Fallback)</td>
                <td className="tabular">18.68%</td>
                <td className="tabular">4.09%</td>
                <td className="tabular">0.0488</td>
                <td className="tabular">1.09s</td>
                <td className="tabular">21.17s</td>
                <td className="tabular">1,870.2 MB</td>
              </tr>
              <tr>
                <td>faster-whisper-large-v3-turbo-ct2 (int8_float16 Baseline)</td>
                <td className="tabular">70.62%</td>
                <td className="tabular">25.95%</td>
                <td className="tabular">0.1476</td>
                <td className="tabular">6.60s</td>
                <td className="tabular">64.00s</td>
                <td className="tabular">995.0 MB</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <hr className="section-divider" />

      <section>
        <p className="eyebrow-label">IIIT Delhi · CM Group 5 Team</p>
        <div className="team-grid">
          {TEAM_MEMBERS.map((member) => (
            <div className="team-row" key={member.name}>
              <div>
                <span className="team-name">{member.name}</span>{" "}
                <span className="team-role">· {member.role}</span>
              </div>
              <span className="team-roll tabular">{member.roll}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

export default Overview;
