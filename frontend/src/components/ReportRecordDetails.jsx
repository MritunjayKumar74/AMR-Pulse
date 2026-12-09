import { useState } from "react";
import { fetchFhirBundle } from "../api";
import { downloadJsonFile, splitQuoteParts } from "../utils/recordHelpers";

const ASSERTION_LABELS = {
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

const REVIEW_LABELS = {
  pending_review: "Awaiting Human Verification",
  approved: "Approved for Analytics",
  rejected: "Rejected by Reviewer",
};

function formatValue(val) {
  if (val === null || val === undefined || val === "") return "None";
  if (typeof val === "boolean") return val ? "Yes" : "No";
  return String(val);
}

function ReportRecordDetails({ record, backendOnline = false }) {
  const [fhirBundle, setFhirBundle] = useState(null);
  const [fhirLoading, setFhirLoading] = useState(false);
  const [fhirError, setFhirError] = useState("");

  if (!record) return null;

  const vc = record.visit_context || {};
  const ev = record.reported_evidence || {};
  const audit = record.audit_trail || {};
  const term = record.terminology || {};

  const assertion = ev.assertion_status || "unmentioned";
  const reviewStatus = audit.review_status || "pending_review";
  const quoteParts = splitQuoteParts(record.transcript, audit.supporting_quote);

  async function handleFhirLoad() {
    if (record._offline || !backendOnline) {
      setFhirError("HL7 FHIR R4 export requires the local AI backend server to be online.");
      return;
    }
    if (fhirBundle) return;
    setFhirLoading(true);
    setFhirError("");
    try {
      const bundle = await fetchFhirBundle(vc.signal_id);
      setFhirBundle(bundle);
    } catch (err) {
      setFhirError(err?.message || "Failed to export HL7 FHIR R4 bundle.");
    } finally {
      setFhirLoading(false);
    }
  }

  const allFields18 = [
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
    ["Assertion Status", ASSERTION_LABELS[assertion] || assertion],
    ["Supporting Quote", audit.supporting_quote],
    ["Uncertainty Flag", audit.uncertainty_flag],
    ["Review Status", REVIEW_LABELS[reviewStatus] || reviewStatus],
    ["Schema Version", audit.model_schema_version],
  ];

  const rxnormLabel = term.rxnorm
    ? `RxNorm ${term.rxnorm.code}: ${term.rxnorm.display}`
    : "RxNorm: None mapped";

  return (
    <div style={{ display: "grid", gap: "20px" }}>
      <div>
        <p className="eyebrow-label">
          {vc.signal_id} · {vc.ward} · {record.worker_id || "ASHA"}
        </p>
        <h3
          style={{
            fontSize: "24px",
            fontWeight: 700,
            letterSpacing: "-0.02em",
            marginBottom: "6px",
          }}
        >
          {ev.drug_name || "No specific drug"} ({ev.drug_class || "Unknown"}) ·{" "}
          {REVIEW_LABELS[reviewStatus] || reviewStatus}
        </h3>
        <p style={{ margin: 0, fontSize: "15px", color: "var(--ink-secondary)" }}>
          {ev.risk_behaviour && ev.risk_behaviour !== "none_reported"
            ? `${ev.risk_behaviour} · ${ev.access_source || "source unmentioned"}`
            : "Structured community observation awaiting verification."}
        </p>
      </div>

      <div className="transcript-canvas">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            gap: "12px",
            marginBottom: "8px",
            flexWrap: "wrap",
          }}
        >
          <span
            style={{
              fontSize: "12px",
              fontWeight: 600,
              color: quoteParts.grounded ? "var(--green)" : "var(--amber)",
              textTransform: "uppercase",
              letterSpacing: "0.05em",
            }}
          >
            {quoteParts.grounded
              ? "Verbatim Evidence Quote Grounded"
              : "Transcript & Evidence Quote"}
          </span>
          {record.language && (
            <span style={{ fontSize: "12px", color: "var(--ink-muted)" }}>
              {record.language}
            </span>
          )}
        </div>
        <div>
          {quoteParts.grounded ? (
            <>
              {quoteParts.before}
              <span className="quote-mark">{quoteParts.match}</span>
              {quoteParts.after}
            </>
          ) : (
            record.transcript
          )}
        </div>
        {audit.supporting_quote && !quoteParts.grounded && (
          <div className="english-gloss">
            <strong>Supporting quote:</strong> {audit.supporting_quote}
          </div>
        )}
      </div>

      <div className="coding-strip" style={{ margin: 0 }}>
        <span className="code-pill pill-blue">Domain: {vc.domain || "Human"}</span>
        <span
          className={`code-pill ${
            assertion === "denied"
              ? "pill-green"
              : assertion === "reported"
                ? "pill-red"
                : "pill-amber"
          }`}
        >
          Assertion: {ASSERTION_LABELS[assertion] || assertion}
        </span>
        <span className={`code-pill ${term.rxnorm ? "pill-green" : ""}`}>
          {rxnormLabel}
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
          <span className="code-pill">
            UCUM Dose: {term.dose_unit_ucum.code} ({term.dose_unit_ucum.display})
          </span>
        )}
        {term.duration_ucum && (
          <span className="code-pill">
            UCUM Duration: {term.duration_days ?? ""} {term.duration_ucum.code}
          </span>
        )}
        {record.safety_flags?.map((flag) => (
          <span className="code-pill pill-amber" key={flag}>
            {SAFETY_FLAG_LABELS[flag] || flag.replaceAll("_", " ")}
          </span>
        ))}
      </div>

      {record.reviewed_by && (
        <div style={{ fontSize: "13px", color: "var(--ink-secondary)" }}>
          Reviewed by <strong>{record.reviewed_by}</strong>
          {record.reviewed_at ? ` on ${new Date(record.reviewed_at).toLocaleString()}` : ""}
          {record.review_notes ? `: "${record.review_notes}"` : ""}
        </div>
      )}

      <div>
        <details className="editorial-disclosure">
          <summary>Inspect all 18 structured surveillance fields</summary>
          <div className="disclosure-body">
            <dl className="kv-list">
              {allFields18.map(([label, val]) => (
                <div className="kv-item" key={label}>
                  <dt>{label}</dt>
                  <dd className="tabular">{formatValue(val)}</dd>
                </div>
              ))}
            </dl>
          </div>
        </details>

        <details
          className="editorial-disclosure"
          onToggle={(e) => {
            if (e.currentTarget.open && !fhirBundle && !fhirLoading) {
              handleFhirLoad();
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
      </div>
    </div>
  );
}

export default ReportRecordDetails;
