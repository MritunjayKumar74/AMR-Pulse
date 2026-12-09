import { useEffect, useRef, useState } from "react";
import { ApiError, fetchFhirBundle, intakeAudio } from "../api";
import { DEMO_AUDIO_SAMPLES } from "../utils/demoAudioSamples";
import {
  DOMAIN_DEFAULT_SETTINGS,
  DOMAIN_OPTIONS,
  LANGUAGE_OPTIONS,
  downloadJsonFile,
  getCurrentIsoWeek,
  splitQuoteParts,
} from "../utils/recordHelpers";
import "./NewReport.css";

function createInitialForm() {
  return {
    workerId: "ASHA-04",
    ward: "WARD-07",
    householdCode: "HH-104",
    visitWeek: getCurrentIsoWeek(),
    domain: "Human",
    subjectOrSetting: DOMAIN_DEFAULT_SETTINGS.Human,
    language: "Kannada-English (Code-mixed)",
    reportText: "",
    consent: false,
  };
}

function formatTimer(seconds) {
  const mins = String(Math.floor(seconds / 60)).padStart(2, "0");
  const secs = String(seconds % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

function pickSupportedMimeType() {
  if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) {
    return "";
  }
  const candidates = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) || "";
}

function formatFieldValue(val) {
  if (val === null || val === undefined || val === "") return "None";
  if (typeof val === "boolean") return val ? "Yes" : "No";
  return String(val);
}

const ASSERTION_HEADLINES = {
  reported: "Antimicrobial Event Reported",
  denied: "Explicitly Denied (Not Taken)",
  uncertain: "Uncertain Mention",
  unmentioned: "No Antimicrobial Mentioned",
};

const SAFETY_FLAG_LABELS = {
  unverified_human_review_required: "Pending Human Sign-Off",
  ungrounded_quote: "Quote Needs Manual Check",
  negated_or_denied: "Negation Detected (Not Taken)",
  uncertain_claim: "Uncertain Claim",
};

function NewReport({ onSubmit, onIntakeResult, onBack, backendOnline }) {
  const [formData, setFormData] = useState(createInitialForm);
  const [settingEdited, setSettingEdited] = useState(false);
  const [touched, setTouched] = useState({});

  const [audioBlob, setAudioBlob] = useState(null);
  const [audioName, setAudioName] = useState("");
  const [audioUrl, setAudioUrl] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);

  const [asrMeta, setAsrMeta] = useState(null);
  const [selectedSample, setSelectedSample] = useState(null);
  const [loadingSampleId, setLoadingSampleId] = useState("");
  const [transcribing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [pipelineStage, setPipelineStage] = useState("");
  const [elapsedSec, setElapsedSec] = useState(0);
  const [errorMessage, setErrorMessage] = useState("");

  const [submittedRecord, setSubmittedRecord] = useState(null);
  const [fhirBundle, setFhirBundle] = useState(null);
  const [fhirLoading, setFhirLoading] = useState(false);
  const [fhirError, setFhirError] = useState("");

  const mediaRecorderRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);
  const fileInputRef = useRef(null);
  const extractionRef = useRef(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, []);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  useEffect(() => {
    if (!transcribing && !submitting) {
      return;
    }
    const start = performance.now();
    const id = setInterval(() => {
      setElapsedSec((performance.now() - start) / 1000);
    }, 200);
    return () => clearInterval(id);
  }, [transcribing, submitting]);

  function attachAudio(blobOrFile, displayName) {
    setAudioUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return URL.createObjectURL(blobOrFile);
    });
    setAudioBlob(blobOrFile);
    setAudioName(displayName);
    setAsrMeta(null);
    setErrorMessage("");
  }

  function clearAudio() {
    setAudioBlob(null);
    setAudioName("");
    setAsrMeta(null);
    setSelectedSample(null);
    setAudioUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return "";
    });
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  function handleChange(event) {
    const { name, value, type, checked } = event.target;
    setErrorMessage("");
    setTouched((prev) => ({ ...prev, [name]: true }));

    if (name === "domain") {
      setFormData((prev) => ({
        ...prev,
        domain: value,
        subjectOrSetting: settingEdited
          ? prev.subjectOrSetting
          : DOMAIN_DEFAULT_SETTINGS[value] || prev.subjectOrSetting,
      }));
      return;
    }

    if (name === "subjectOrSetting") {
      setSettingEdited(true);
    }

    setFormData((prev) => ({
      ...prev,
      [name]: type === "checkbox" ? checked : value,
    }));
  }

  function handleBlur(name) {
    setTouched((prev) => ({ ...prev, [name]: true }));
  }

  async function startRecording() {
    setErrorMessage("");
    setSelectedSample(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setErrorMessage("Browser audio recording is unavailable. Please upload an audio file instead.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      chunksRef.current = [];

      const mimeType = pickSupportedMimeType();
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      recorder.ondataavailable = (evt) => {
        if (evt.data && evt.data.size > 0) {
          chunksRef.current.push(evt.data);
        }
      };

      recorder.onstop = () => {
        const finalType = recorder.mimeType || "audio/webm";
        const recordedBlob = new Blob(chunksRef.current, { type: finalType });
        const stampedName = `asha-voice-${new Date().toISOString().slice(11, 19).replace(/:/g, "")}.webm`;
        attachAudio(recordedBlob, stampedName);
        if (mediaStreamRef.current) {
          mediaStreamRef.current.getTracks().forEach((track) => track.stop());
          mediaStreamRef.current = null;
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setIsRecording(true);
      setRecordSeconds(0);
      if (timerRef.current) clearInterval(timerRef.current);
      timerRef.current = setInterval(() => {
        setRecordSeconds((sec) => sec + 1);
      }, 1000);
    } catch (err) {
      setErrorMessage(
        err?.name === "NotAllowedError"
          ? "Microphone permission was denied. Allow mic access or upload an audio file."
          : `Could not start recording: ${err?.message || "Unknown error"}`
      );
    }
  }

  function stopRecording() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
    setIsRecording(false);
  }

  function handleFileUpload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setSelectedSample(null);
    attachAudio(file, file.name);
  }

  async function handleSelectDemoSample(sample) {
    setErrorMessage("");
    setLoadingSampleId(sample.id);
    try {
      const response = await fetch(sample.url);
      if (!response.ok) {
        throw new Error(`Could not load demo audio ${sample.filename} (HTTP ${response.status}).`);
      }
      const wavBlob = await response.blob();
      const wavFile = new File([wavBlob], sample.filename, { type: "audio/wav" });
      setSelectedSample(sample);
      attachAudio(wavFile, sample.filename);
      setFormData((prev) => ({
        ...prev,
        domain: sample.domain,
        language: sample.language,
        subjectOrSetting: settingEdited
          ? prev.subjectOrSetting
          : DOMAIN_DEFAULT_SETTINGS[sample.domain] || prev.subjectOrSetting,
      }));
    } catch (err) {
      setErrorMessage(err?.message || "Failed to load demo TTS sample.");
    } finally {
      setLoadingSampleId("");
    }
  }

  function validateMetadataFields() {
    setTouched({
      workerId: true,
      ward: true,
      visitWeek: true,
      consent: true,
    });
    if (!formData.workerId.trim()) return "ASHA Worker ID is required.";
    if (!formData.ward.trim()) return "Ward / Location Code is required.";
    if (!formData.visitWeek.trim()) return "Visit Week is required.";
    if (!formData.consent) return "Participant consent confirmation is required before analysis.";
    return "";
  }

  function buildNormalizedPayload() {
    const domain = formData.domain;
    return {
      worker_id: formData.workerId.trim(),
      household_code: formData.householdCode.trim() || "HH-001",
      ward: formData.ward.trim(),
      visit_week: formData.visitWeek.trim() || getCurrentIsoWeek(),
      domain,
      subject_or_setting:
        formData.subjectOrSetting.trim() || DOMAIN_DEFAULT_SETTINGS[domain],
      language: formData.language,
      report_text: formData.reportText.trim(),
      consent: Boolean(formData.consent),
    };
  }

  async function handleRecordAndAnalyse() {
    if (!audioBlob) return;
    const validationError = validateMetadataFields();
    if (validationError) {
      setErrorMessage(validationError);
      return;
    }
    if (!backendOnline) {
      setErrorMessage("Local AI backend is offline. Type the observation text below to run offline rule classification.");
      return;
    }

    setElapsedSec(0);
    setSubmitting(true);
    setPipelineStage("full");
    setErrorMessage("");
    setFhirBundle(null);
    setFhirError("");
    try {
      const metadata = buildNormalizedPayload();
      const response = await intakeAudio(audioBlob, metadata);
      const { asr_meta: returnedAsr, ...record } = response;
      setAsrMeta(returnedAsr || null);
      setFormData((prev) => ({
        ...prev,
        reportText: record.transcript || prev.reportText,
      }));
      if (onIntakeResult) {
        await onIntakeResult(record);
      }
      setSubmittedRecord(record);
      setTimeout(() => {
        extractionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 60);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiError && err.isNetworkError
          ? "Local AI server unreachable during audio intake."
          : err?.message || "Audio intake and analysis failed."
      );
    } finally {
      setSubmitting(false);
      setPipelineStage("");
    }
  }

  async function handleAnalyzeText(event) {
    if (event) event.preventDefault();
    const validationError = validateMetadataFields();
    if (validationError) {
      setErrorMessage(validationError);
      return;
    }
    if (!formData.reportText.trim()) {
      setErrorMessage("Please transcribe an audio clip or enter a medicine-use observation first.");
      return;
    }

    setElapsedSec(0);
    setSubmitting(true);
    setPipelineStage("llm");
    setErrorMessage("");
    setFhirBundle(null);
    setFhirError("");
    try {
      const saved = await onSubmit({
        ...formData,
        householdCode: formData.householdCode.trim() || "HH-001",
        visitWeek: formData.visitWeek.trim() || getCurrentIsoWeek(),
        subjectOrSetting:
          formData.subjectOrSetting.trim() || DOMAIN_DEFAULT_SETTINGS[formData.domain],
      });
      setSubmittedRecord(saved);
      setTimeout(() => {
        extractionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 60);
    } catch (err) {
      setErrorMessage(err?.message || "Failed to analyse report.");
    } finally {
      setSubmitting(false);
      setPipelineStage("");
    }
  }

  async function handleLoadFhir() {
    const signalId = submittedRecord?.visit_context?.signal_id;
    if (!signalId) return;
    if (submittedRecord._offline || !backendOnline) {
      setFhirError("HL7 FHIR R4 export requires the local AI backend server to be online.");
      return;
    }
    if (fhirBundle) return;
    setFhirLoading(true);
    setFhirError("");
    try {
      const bundle = await fetchFhirBundle(signalId);
      setFhirBundle(bundle);
    } catch (err) {
      setFhirError(err?.message || "Failed to export HL7 FHIR R4 bundle.");
    } finally {
      setFhirLoading(false);
    }
  }

  function handleResetForAnother() {
    clearAudio();
    setSubmittedRecord(null);
    setFhirBundle(null);
    setFhirError("");
    setSettingEdited(false);
    setErrorMessage("");
    setTouched({});
    setFormData((prev) => ({
      ...createInitialForm(),
      workerId: prev.workerId,
      ward: prev.ward,
      language: prev.language,
    }));
  }

  const workerValid = /^[A-Za-z0-9_-]{2,24}$/.test(formData.workerId.trim());
  const wardValid = /^[A-Za-z0-9_-]{2,24}$/.test(formData.ward.trim());
  const householdValid = formData.householdCode.trim().length >= 2;
  const weekValid = formData.visitWeek.trim().length >= 4;

  const hasAudio = Boolean(audioBlob);
  const hasTranscript = Boolean(formData.reportText.trim() || asrMeta);
  const hasExtraction = Boolean(submittedRecord);

  const step1State = hasAudio || hasTranscript || hasExtraction ? "done" : "active";
  const step2State =
    hasExtraction || hasTranscript
      ? "done"
      : workerValid && wardValid && formData.consent
        ? "done"
        : hasAudio
          ? "active"
          : "";
  const step3State = hasExtraction ? "done" : hasTranscript ? "active" : "";
  const step4State = hasExtraction ? "active" : "";

  const vc = submittedRecord?.visit_context || {};
  const ev = submittedRecord?.reported_evidence || {};
  const audit = submittedRecord?.audit_trail || {};
  const term = submittedRecord?.terminology || {};
  const quoteParts = splitQuoteParts(
    submittedRecord?.transcript || formData.reportText,
    audit.supporting_quote
  );

  const kvPairs18 = submittedRecord
    ? [
        ["Signal ID", vc.signal_id],
        ["Household Code", vc.household_code],
        ["Ward", vc.ward],
        ["Visit Week", vc.visit_week],
        ["Domain", vc.domain],
        ["Subject / Setting", vc.subject_or_setting],
        ["Drug Name", ev.drug_name],
        ["Drug Class", ev.drug_class],
        ["Access Source", ev.access_source],
        ["Risk Behaviour", ev.risk_behaviour],
        ["Stated Belief", ev.stated_belief],
        ["Exposure / Disposal", ev.exposure_or_disposal_route],
        ["Event Timing", ev.event_timing],
        ["Assertion Status", ev.assertion_status],
        ["Supporting Quote", audit.supporting_quote],
        ["Uncertainty Flag", audit.uncertainty_flag],
        ["Review Status", audit.review_status],
        ["Schema Version", audit.model_schema_version],
      ]
    : [];

  return (
    <div className="scene">
      <div className="narrow-story">
        <div className="linear-stepper" aria-label="Intake progress">
          <div className={`stepper-item ${step1State}`}>
            <div className="stepper-bar"></div>
            <div className="stepper-label">
              <span className="stepper-num tabular">1</span>Voice Capture
            </div>
          </div>
          <div className={`stepper-item ${step2State}`}>
            <div className="stepper-bar"></div>
            <div className="stepper-label">
              <span className="stepper-num tabular">2</span>Field Context
            </div>
          </div>
          <div className={`stepper-item ${step3State}`}>
            <div className="stepper-bar"></div>
            <div className="stepper-label">
              <span className="stepper-num tabular">3</span>Kannada ASR
            </div>
          </div>
          <div className={`stepper-item ${step4State}`}>
            <div className="stepper-bar"></div>
            <div className="stepper-label">
              <span className="stepper-num tabular">4</span>Clinical Signal
            </div>
          </div>
        </div>

        {/* STEP 1: VOICE CAPTURE + DEMO CLIPS */}
        <section className="beat-section">
          <div className="beat-header">
            <p className="eyebrow-label">Step 1 · Voice Capture</p>
            <h2>Capture or load a Kannada field observation</h2>
            <p className="beat-explain">
              Record directly with your microphone or upload an audio file. Every clip is normalized to 16 kHz mono WAV with Silero VAD before transcription.
            </p>
          </div>

          <div className="live-capture-row">
            <div className="capture-card mic-card">
              <div>
                <h4>Record from Microphone</h4>
                <p>
                  Browser MediaRecorder captures live community speech locally in WebM without sending data externally.
                </p>
              </div>
              {!isRecording ? (
                <button
                  type="button"
                  className="btn-editorial-primary btn-editorial-small"
                  onClick={startRecording}
                  disabled={transcribing || submitting}
                  style={{ width: "fit-content" }}
                >
                  Start Live Recording
                </button>
              ) : (
                <button
                  type="button"
                  className="btn-editorial-danger"
                  onClick={stopRecording}
                  style={{ width: "fit-content" }}
                >
                  Stop Recording ({formatTimer(recordSeconds)})
                </button>
              )}
            </div>

            <div className="capture-card">
              <div>
                <h4>Upload Recorded Audio</h4>
                <p>
                  Select an existing .wav, .mp3, .webm, .m4a, or .ogg field recording directly from disk.
                </p>
              </div>
              <label className="upload-trigger">
                <span>Choose Audio File</span>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".wav,.mp3,.webm,.m4a,.ogg,audio/*"
                  style={{ display: "none" }}
                  onChange={handleFileUpload}
                  disabled={isRecording || transcribing || submitting}
                />
              </label>
            </div>
          </div>

          <div className="demo-zone">
            <div className="demo-zone-header">
              <span className="demo-zone-title">
                Or test right now with synthetic Kannada demo clips (indic-parler-tts)
              </span>
              <span style={{ fontSize: "12px", color: "var(--ink-secondary)" }}>
                4 pre-verified ground-truth cases
              </span>
            </div>
            <p className="demo-zone-explain">
              <strong>How these clips were created:</strong> Generated locally using <strong>indic-parler-tts</strong> to avoid noisy microphones during live demos while testing real One Health domains and negation traps.
            </p>

            <div className="sample-list">
              {DEMO_AUDIO_SAMPLES.map((sample) => {
                const isSelected = selectedSample?.id === sample.id;
                const isBusy = loadingSampleId === sample.id;
                return (
                  <button
                    key={sample.id}
                    type="button"
                    className={`sample-option ${isSelected ? "selected" : ""}`}
                    onClick={() => handleSelectDemoSample(sample)}
                    disabled={isRecording || transcribing || submitting || Boolean(loadingSampleId)}
                  >
                    <div className="sample-option-top">
                      <span className="sample-option-title">{sample.shortLabel}</span>
                      <span style={{ fontSize: "12px", color: "var(--ink-muted)" }} className="tabular">
                        {isBusy ? "Loading..." : sample.id}
                      </span>
                    </div>
                    <div className="sample-tag-row">
                      <span className={`mini-tag ${sample.domain === "Animal" ? "tag-amber" : "tag-blue"}`}>
                        {sample.domain === "Animal" ? "Animal · Livestock" : sample.domain}
                      </span>
                      <span className="mini-tag tag-green">RxCUI {sample.expectedRxCui}</span>
                      <span
                        className={`mini-tag ${
                          sample.expectedAssertion === "denied" ? "tag-green" : "tag-red"
                        }`}
                      >
                        {sample.expectedAssertion === "denied" ? "Denied (Safe)" : "Reported Misuse"}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            {audioUrl && (
              <div className="audio-stage-bar">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "12px", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "14px", color: "var(--blue)" }}>
                    {audioName} ({Math.max(1, Math.round((audioBlob?.size || 0) / 1024))} KB)
                  </strong>
                  <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                    {selectedSample && (
                      <span style={{ fontSize: "13px", color: "var(--ink-secondary)" }}>
                        {selectedSample.scenario}
                      </span>
                    )}
                    <button
                      type="button"
                      className="btn-editorial-secondary btn-editorial-small"
                      onClick={clearAudio}
                      disabled={transcribing || submitting}
                    >
                      Clear
                    </button>
                  </div>
                </div>
                <audio key={audioUrl} controls preload="auto" src={audioUrl} />
                {selectedSample ? (
                  <div className="expected-pill-row">
                    <span className="expected-chip">
                      Expected Drug: {selectedSample.expectedDrug} (RxCUI {selectedSample.expectedRxCui})
                    </span>
                    <span className="expected-chip">Class: {selectedSample.expectedDrugClass}</span>
                    <span className="expected-chip">Domain: {selectedSample.domain}</span>
                    <span className="expected-chip">Assertion: {selectedSample.expectedAssertion}</span>
                  </div>
                ) : (
                  <div className="expected-pill-row">
                    <span className="expected-chip">
                      {backendOnline
                        ? "Audio ready for local indic-transcribe-core ASR"
                        : "Local backend offline; type text observation below to test offline rules"}
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        {/* STEP 2: ALIVE FIELD CONTEXT */}
        <section className="beat-section">
          <div className="beat-header">
            <p className="eyebrow-label">Step 2 · Field Context</p>
            <h2>Attach visit metadata</h2>
            <p className="beat-explain">
              Focus any field for inline format guidance. Inputs confirm green when complete.
            </p>
          </div>

          <form onSubmit={handleAnalyzeText} className="context-fields">
            <div className="compact-meta-pair">
              <div
                className={`field-row ${
                  workerValid ? "is-valid" : touched.workerId ? "is-invalid" : ""
                }`}
              >
                <div className="field-label-bar">
                  <label htmlFor="inputWorker">ASHA Worker ID</label>
                  <span className="field-state-badge">
                    {workerValid ? "Valid" : "Required"}
                  </span>
                </div>
                <input
                  id="inputWorker"
                  name="workerId"
                  className="alive-input"
                  type="text"
                  value={formData.workerId}
                  onChange={handleChange}
                  onBlur={() => handleBlur("workerId")}
                  placeholder="ASHA-04"
                />
                <div className="field-help">
                  Short worker identifier, e.g. ASHA-04. Used only for review audit logs.
                </div>
              </div>

              <div
                className={`field-row ${
                  wardValid ? "is-valid" : touched.ward ? "is-invalid" : ""
                }`}
              >
                <div className="field-label-bar">
                  <label htmlFor="inputWard">Ward Code</label>
                  <span className="field-state-badge">
                    {wardValid ? "Valid" : "Required"}
                  </span>
                </div>
                <input
                  id="inputWard"
                  name="ward"
                  className="alive-input"
                  type="text"
                  value={formData.ward}
                  onChange={handleChange}
                  onBlur={() => handleBlur("ward")}
                  placeholder="WARD-07"
                />
                <div className="field-help">
                  District surveillance ward, e.g. WARD-07, WARD-03, or WARD-11.
                </div>
              </div>
            </div>

            <div className="compact-meta-pair">
              <div className="field-row is-valid">
                <div className="field-label-bar">
                  <label htmlFor="selectDomain">One Health Domain</label>
                  <span className="field-state-badge">Set</span>
                </div>
                <select
                  id="selectDomain"
                  name="domain"
                  className="alive-select"
                  value={formData.domain}
                  onChange={handleChange}
                >
                  {DOMAIN_OPTIONS.map((domain) => (
                    <option key={domain} value={domain}>
                      {domain === "Human"
                        ? "Human · Household member"
                        : domain === "Animal"
                          ? "Animal · Livestock / Veterinary"
                          : "Environment · Disposal / Water"}
                    </option>
                  ))}
                </select>
                <div className="field-help">
                  Updates automatically when selecting a demo clip, or choose manually.
                </div>
              </div>

              <div className={`field-row ${householdValid ? "is-valid" : ""}`}>
                <div className="field-label-bar">
                  <label htmlFor="inputHousehold">Household Tag (De-identified)</label>
                  <span className="field-state-badge">Valid</span>
                </div>
                <input
                  id="inputHousehold"
                  name="householdCode"
                  className="alive-input"
                  type="text"
                  value={formData.householdCode}
                  onChange={handleChange}
                  placeholder="HH-104"
                />
                <div className="field-help">
                  No patient names or phone numbers are ever recorded.
                </div>
              </div>
            </div>

            <details
              className="editorial-disclosure"
              open={backendOnline === false || Boolean(formData.reportText)}
            >
              <summary>Optional visit details &amp; manual transcript</summary>
              <div className="disclosure-body" style={{ display: "grid", gap: "18px" }}>
                <div className="compact-meta-pair">
                  <div className={`field-row ${weekValid ? "is-valid" : touched.visitWeek ? "is-invalid" : ""}`}>
                    <div className="field-label-bar">
                      <label htmlFor="inputVisitWeek">Visit Week (ISO)</label>
                      <span className="field-state-badge">{weekValid ? "Valid" : "Required"}</span>
                    </div>
                    <input
                      id="inputVisitWeek"
                      name="visitWeek"
                      className="alive-input"
                      type="text"
                      value={formData.visitWeek}
                      onChange={handleChange}
                      onBlur={() => handleBlur("visitWeek")}
                      placeholder="2026-W49"
                    />
                    <div className="field-help">ISO surveillance week, e.g. 2026-W49.</div>
                  </div>

                  <div className="field-row is-valid">
                    <div className="field-label-bar">
                      <label htmlFor="selectLanguage">Report Language</label>
                      <span className="field-state-badge">Set</span>
                    </div>
                    <select
                      id="selectLanguage"
                      name="language"
                      className="alive-select"
                      value={formData.language}
                      onChange={handleChange}
                    >
                      {LANGUAGE_OPTIONS.map((lang) => (
                        <option key={lang} value={lang}>
                          {lang}
                        </option>
                      ))}
                    </select>
                    <div className="field-help">Primary language hint for local ASR and extraction.</div>
                  </div>
                </div>

                <div className="field-row">
                  <div className="field-label-bar">
                    <label htmlFor="inputSetting">Subject or Setting</label>
                    <span className="field-state-badge">Optional</span>
                  </div>
                  <input
                    id="inputSetting"
                    name="subjectOrSetting"
                    className="alive-input"
                    type="text"
                    value={formData.subjectOrSetting}
                    onChange={handleChange}
                    placeholder={DOMAIN_DEFAULT_SETTINGS[formData.domain]}
                  />
                  <div className="field-help">
                    Defaults to {DOMAIN_DEFAULT_SETTINGS[formData.domain]} for {formData.domain} domain.
                  </div>
                </div>

                <div className="field-row">
                  <div className="field-label-bar">
                    <label htmlFor="inputReportText">
                      Transcript / Direct Text Observation (optional if running audio intake)
                    </label>
                  </div>
                  <textarea
                    id="inputReportText"
                    name="reportText"
                    className="alive-textarea"
                    rows="3"
                    value={formData.reportText}
                    onChange={handleChange}
                    placeholder="Transcribed Kannada speech will appear here, or type an observation directly..."
                  />
                </div>
              </div>
            </details>

            <label
              className={`consent-card ${
                formData.consent ? "checked" : touched.consent ? "invalid" : ""
              }`}
            >
              <input
                type="checkbox"
                name="consent"
                checked={formData.consent}
                onChange={handleChange}
              />
              <div>
                <strong style={{ display: "block", fontSize: "14px", marginBottom: "2px" }}>
                  Participant consent verified
                </strong>
                <span style={{ fontSize: "13px", color: "var(--ink-secondary)" }}>
                  Spoken observation contains no personally identifying information.
                </span>
              </div>
            </label>

            <div className="pipeline-actions">
              {hasAudio ? (
                <button
                  type="button"
                  className="btn-editorial-primary"
                  onClick={handleRecordAndAnalyse}
                  disabled={!backendOnline || transcribing || submitting || isRecording}
                >
                  {submitting && pipelineStage === "full"
                    ? `Running Voice to Clinical Extraction (${elapsedSec.toFixed(1)}s)...`
                    : "Run Voice to Clinical Extraction"}
                </button>
              ) : (
                <button
                  type="submit"
                  className="btn-editorial-primary"
                  disabled={submitting || transcribing || isRecording}
                >
                  {submitting && pipelineStage === "llm"
                    ? `Extracting Clinical Evidence (${elapsedSec.toFixed(1)}s)...`
                    : "Analyse Text Observation"}
                </button>
              )}
            </div>

            {errorMessage && <p className="inline-error">{errorMessage}</p>}
          </form>

          {(transcribing || submitting) && (() => {
            const isFull = pipelineStage === "full";
            const vadDone = !isFull || elapsedSec >= 0.8;
            const asrRunning = transcribing || (isFull && elapsedSec < 6.0);
            const asrDone = !transcribing && (!isFull || elapsedSec >= 6.0);
            const swapRunning = isFull && elapsedSec >= 6.0 && elapsedSec < 10.5;
            const swapDone = !isFull || elapsedSec >= 10.5;
            const llmRunning = submitting && (!isFull || elapsedSec >= 10.5);
            const pct = transcribing
              ? Math.min(48, 12 + elapsedSec * 7)
              : isFull
                ? Math.min(92, 10 + elapsedSec * 4.5)
                : Math.min(92, 20 + elapsedSec * 6);

            let stageTitle = "Running Gemma 4 E4B constrained JSON extraction & CM coding...";
            let vramText = "4,197 / 6,144 MiB VRAM";
            if (transcribing || (isFull && elapsedSec < 6.0)) {
              stageTitle = elapsedSec < 0.8
                ? "Normalizing audio to 16 kHz WAV & trimming silence (Silero VAD)..."
                : "Running indic-transcribe-core Kannada ASR on RTX 3050...";
              vramText = "2,823 / 6,144 MiB VRAM";
            } else if (swapRunning) {
              stageTitle = "Unloading ASR from VRAM & starting local Gemma 4 E4B server...";
              vramText = "Swapping VRAM (< 6,144 MiB)";
            }

            return (
              <div className="pipeline-progress-box">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "12px", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "14px", color: "var(--blue)" }}>
                    {stageTitle}
                  </strong>
                  <span className="tabular" style={{ fontSize: "13px", color: "var(--ink-secondary)" }}>
                    {elapsedSec.toFixed(1)}s elapsed · {vramText}
                  </span>
                </div>
                <div className="bar-track" style={{ background: "rgba(0, 113, 227, 0.14)" }}>
                  <div
                    className="bar-fill accent bar-fill-animated"
                    style={{ width: `${pct}%` }}
                  ></div>
                </div>
                <div className="stage-steps-row">
                  <div className={`stage-step-item ${vadDone ? "done" : "running"}`}>1. Silero VAD</div>
                  <div className={`stage-step-item ${asrDone ? "done" : asrRunning ? "running" : ""}`}>
                    2. indic-transcribe-core
                  </div>
                  <div className={`stage-step-item ${swapDone ? "done" : swapRunning ? "running" : ""}`}>
                    3. VRAM Unload Handoff
                  </div>
                  <div className={`stage-step-item ${llmRunning ? "running" : ""}`}>
                    4. Gemma 4 + CM
                  </div>
                </div>
              </div>
            );
          })()}
        </section>

        {/* STEP 3 REVEAL: ASR TRANSCRIPT */}
        {(asrMeta || (submittedRecord && submittedRecord.transcript)) && (
          <section className="reveal-stage">
            <span className="arrival-tag">
              {asrMeta ? "Arrived · Local Kannada ASR Output" : "Transcript Recorded"}
            </span>
            <div className="beat-header">
              <h2>
                {asrMeta ? "What indic-transcribe-core heard" : "Observation transcript"}
              </h2>
              {asrMeta && (
                <p className="beat-explain tabular">
                  Model: {asrMeta.model} · Language: {asrMeta.detected_language} · Duration:{" "}
                  {Number(asrMeta.duration_s).toFixed(1)}s · Latency:{" "}
                  {Number(asrMeta.latency_s).toFixed(2)}s
                </p>
              )}
            </div>

            <div className="transcript-canvas">
              <div>
                {quoteParts.grounded ? (
                  <>
                    {quoteParts.before}
                    <span className="quote-mark">{quoteParts.match}</span>
                    {quoteParts.after}
                  </>
                ) : (
                  formData.reportText || submittedRecord?.transcript
                )}
              </div>
              {selectedSample && (
                <div className="english-gloss">
                  <strong>Demo reference meaning (from clip ground truth):</strong> {selectedSample.textEn}
                </div>
              )}
            </div>

            {!submittedRecord && (
              <div style={{ marginTop: "16px", display: "flex", gap: "12px", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn-editorial-primary"
                  onClick={handleAnalyzeText}
                  disabled={submitting}
                >
                  {submitting
                    ? "Extracting Clinical Evidence..."
                    : "Continue: Extract Clinical Evidence with Gemma 4"}
                </button>
              </div>
            )}
          </section>
        )}

        {/* STEP 4 REVEAL: CLINICAL SIGNAL */}
        {submittedRecord && (
          <section className="reveal-stage" ref={extractionRef}>
            <span className="arrival-tag">
              Arrived · {vc.signal_id} · Saved as Pending Human Review
            </span>

            <div className="verdict-hero">
              <div>
                <h2 className="verdict-headline">
                  {ev.drug_name || "Generic / Unspecified"} ·{" "}
                  {ASSERTION_HEADLINES[ev.assertion_status] || "Structured Observation"}
                </h2>
                <p className="verdict-summary">
                  {ev.risk_behaviour && ev.risk_behaviour !== "none_reported"
                    ? `${ev.risk_behaviour} (${ev.access_source || "source unmentioned"})`
                    : selectedSample?.textEn || "Structured 18-field evidence extracted and queued for verification."}
                </p>
              </div>

              <div className="ring-widget">
                <svg width="78" height="78" viewBox="0 0 78 78" aria-label="Quote Grounding Meter">
                  <circle
                    cx="39"
                    cy="39"
                    r="32"
                    fill="none"
                    stroke="rgba(0,0,0,0.08)"
                    strokeWidth="6"
                  ></circle>
                  <circle
                    cx="39"
                    cy="39"
                    r="32"
                    fill="none"
                    stroke={quoteParts.grounded ? "#28cd41" : "#ff9f0a"}
                    strokeWidth="6"
                    strokeLinecap="round"
                    strokeDasharray="201"
                    strokeDashoffset={quoteParts.grounded ? "0" : "60"}
                    transform="rotate(-90 39 39)"
                  ></circle>
                  <text
                    x="39"
                    y="43"
                    textAnchor="middle"
                    fontSize="14"
                    fontWeight="700"
                    fill="#1d1d1f"
                    className="tabular"
                  >
                    {quoteParts.grounded ? "100%" : "Check"}
                  </text>
                </svg>
                <span className={`ring-caption ${quoteParts.grounded ? "" : "ring-warn"}`}>
                  {quoteParts.grounded ? "Verbatim Quote Grounded" : "Verify Quote Match"}
                </span>
              </div>
            </div>

            <div className="coding-strip">
              {term.rxnorm ? (
                <span className="code-pill pill-green">
                  RxNorm {term.rxnorm.code}: {term.rxnorm.display}
                </span>
              ) : (
                <span className="code-pill">RxNorm: None mapped</span>
              )}
              <span className="code-pill pill-blue">Class: {ev.drug_class || "Unknown"}</span>
              <span
                className={`code-pill ${
                  ev.assertion_status === "denied"
                    ? "pill-green"
                    : ev.assertion_status === "reported"
                      ? "pill-red"
                      : "pill-amber"
                }`}
              >
                Assertion: {ev.assertion_status || "unmentioned"}
              </span>
              {term.symptoms?.map((sym) => (
                <span className="code-pill" key={sym.term}>
                  {sym.snomed
                    ? `${sym.snomed.display} · SNOMED CT ${sym.snomed.code}`
                    : sym.term}
                  {sym.icd10cm ? ` · ICD-10-CM ${sym.icd10cm.code}` : ""}
                </span>
              ))}
              {term.dose_unit_ucum && (
                <span className="code-pill">UCUM Dose: {term.dose_unit_ucum.code}</span>
              )}
              {term.duration_ucum && (
                <span className="code-pill">
                  UCUM Duration: {term.duration_days ?? ""} {term.duration_ucum.code}
                </span>
              )}
              {submittedRecord.safety_flags?.map((flag) => (
                <span className="code-pill pill-amber" key={flag}>
                  {SAFETY_FLAG_LABELS[flag] || flag.replaceAll("_", " ")}
                </span>
              ))}
            </div>

            <details className="editorial-disclosure">
              <summary>Inspect all 18 structured surveillance fields</summary>
              <div className="disclosure-body">
                <dl className="kv-list">
                  {kvPairs18.map(([label, val]) => (
                    <div className="kv-item" key={label}>
                      <dt>{label}</dt>
                      <dd className="tabular">{formatFieldValue(val)}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            </details>

            <details
              className="editorial-disclosure"
              onToggle={(e) => {
                if (e.currentTarget.open && !fhirBundle && !fhirLoading) {
                  handleLoadFhir();
                }
              }}
            >
              <summary>Inspect HL7 FHIR R4 collection Bundle</summary>
              <div className="disclosure-body">
                {fhirLoading && (
                  <p style={{ fontSize: "13px", color: "var(--ink-secondary)" }}>
                    Loading HL7 FHIR R4 bundle...
                  </p>
                )}
                {fhirError && <p className="inline-error">{fhirError}</p>}
                {fhirBundle && (
                  <div style={{ display: "grid", gap: "12px" }}>
                    <div>
                      <button
                        type="button"
                        className="btn-editorial-secondary btn-editorial-small"
                        onClick={() =>
                          downloadJsonFile(fhirBundle, `fhir-${vc.signal_id || "report"}.json`)
                        }
                      >
                        Download FHIR .json
                      </button>
                    </div>
                    <pre className="fhir-surface tabular">
                      {JSON.stringify(fhirBundle, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            </details>

            <div className="pipeline-actions" style={{ marginTop: "24px" }}>
              <button
                type="button"
                className="btn-editorial-primary"
                onClick={onBack}
              >
                Send to Verification Queue &amp; Open Step 3
              </button>
              <button
                type="button"
                className="btn-editorial-secondary"
                onClick={handleResetForAnother}
              >
                Reset for Another Clip
              </button>
            </div>
          </section>
        )}
      </div>
    </div>
  );
}

export default NewReport;
