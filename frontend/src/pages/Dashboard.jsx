import { useMemo, useState } from "react";
import ReportRecordDetails from "../components/ReportRecordDetails";

const QUEUE_TABS = [
  { id: "all", label: "All" },
  { id: "pending_review", label: "Pending" },
  { id: "approved", label: "Approved" },
  { id: "rejected", label: "Rejected" },
];

function Dashboard({
  reports,
  wardSummaries,
  backendOnline,
  loadingData,
  onNewReport,
  onReviewReport,
}) {
  const [activeTab, setActiveTab] = useState("all");
  const [selectedSignalId, setSelectedSignalId] = useState(null);
  const [reviewerName, setReviewerName] = useState("PHC-Reviewer-01");
  const [notesById, setNotesById] = useState({});
  const [noteErrorId, setNoteErrorId] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [reviewError, setReviewError] = useState("");

  const total = reports.length;
  const approvedCount = reports.filter(
    (r) => r.audit_trail?.review_status === "approved"
  ).length;
  const pendingCount = reports.filter(
    (r) => r.audit_trail?.review_status === "pending_review"
  ).length;
  const rejectedCount = reports.filter(
    (r) => r.audit_trail?.review_status === "rejected"
  ).length;

  const reviewedPct =
    total > 0 ? Math.round(((approvedCount + rejectedCount) / total) * 100) : 0;
  const denom = total || 1;

  const filteredReports = useMemo(() => {
    return reports.filter((r) => {
      if (activeTab === "all") return true;
      return r.audit_trail?.review_status === activeTab;
    });
  }, [reports, activeTab]);

  const activeRecord = useMemo(() => {
    if (filteredReports.length === 0) return null;
    const match = filteredReports.find(
      (r) => r.visit_context?.signal_id === selectedSignalId
    );
    return match || filteredReports[0];
  }, [filteredReports, selectedSignalId]);

  const approvedWardRows = useMemo(() => {
    return (wardSummaries || []).filter((w) => w.approved_reports > 0);
  }, [wardSummaries]);

  async function handleDecision(signalId, status) {
    const reviewer = reviewerName.trim() || "PHC-Reviewer-01";
    const note = (notesById[signalId] || "").trim();
    if (status === "rejected" && note.length < 4) {
      setNoteErrorId(signalId);
      setReviewError("Please write a brief rationale (at least 4 characters) before rejecting.");
      return;
    }

    setBusyId(signalId);
    setReviewError("");
    setNoteErrorId("");
    try {
      await onReviewReport(signalId, {
        review_status: status,
        reviewed_by: reviewer,
        review_notes: note || null,
      });
    } catch (err) {
      setReviewError(err?.message || "Failed to update review status.");
    } finally {
      setBusyId(null);
    }
  }

  const activeSignalId = activeRecord?.visit_context?.signal_id || "";
  const activeNoteValue = activeSignalId
    ? notesById[activeSignalId] ?? activeRecord?.review_notes ?? ""
    : "";
  const isNoteInvalid = noteErrorId === activeSignalId;
  const isNoteValid = activeNoteValue.trim().length >= 4;

  return (
    <div className="scene">
      <div className="verify-header-row">
        <div>
          <p className="eyebrow-label">Step 3 · Human Review &amp; Ward Analytics</p>
          <h2>Surveillance review queue</h2>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "16px", flexWrap: "wrap" }}>
          <p style={{ margin: 0, fontSize: "14px", color: "var(--ink-secondary)", maxWidth: "400px" }}>
            AI outputs wait in Pending Review until verified against the Kannada quote. Approving updates ward analytics immediately.
          </p>
          <button
            type="button"
            className="btn-editorial-primary btn-editorial-small"
            onClick={onNewReport}
          >
            Log a Field Report
          </button>
        </div>
      </div>

      {/* Clean Box-Free Two-Band Header */}
      <section className="verify-strip" aria-label="Review Progress and Ward Analytics">
        <div className="verify-band-block">
          <div className="verify-band-header">
            <span className="verify-band-title">Human Review Progress</span>
            <div className="verify-inline-group">
              <strong className="tabular">{reviewedPct}% Reviewed</strong>
              <span className="legend-item">
                <span className="legend-swatch" style={{ background: "#28cd41" }}></span>
                <strong className="tabular">{approvedCount}</strong> Approved
              </span>
              <span className="legend-item">
                <span className="legend-swatch" style={{ background: "#ff9f0a" }}></span>
                <strong className="tabular">{pendingCount}</strong> Pending
              </span>
              <span className="legend-item">
                <span className="legend-swatch" style={{ background: "#ff3b30" }}></span>
                <strong className="tabular">{rejectedCount}</strong> Rejected
              </span>
            </div>
          </div>
          <div className="verify-progress-track">
            <div
              className="vp-seg-approved"
              style={{ width: `${(approvedCount / denom) * 100}%` }}
            ></div>
            <div
              className="vp-seg-pending"
              style={{ width: `${(pendingCount / denom) * 100}%` }}
            ></div>
            <div
              className="vp-seg-rejected"
              style={{ width: `${(rejectedCount / denom) * 100}%` }}
            ></div>
          </div>
        </div>

        <div className="verify-band-block">
          <div className="verify-band-header">
            <span className="verify-band-title">Approved Misuse Signal Rate by Ward</span>
            <span style={{ fontSize: "12px", color: "var(--ink-muted)" }}>
              Calculated strictly from human-approved records
            </span>
          </div>

          {approvedWardRows.length === 0 ? (
            <span style={{ fontSize: "13px", color: "var(--ink-muted)" }}>
              {loadingData
                ? "Loading ward surveillance data..."
                : "Approve a report below to populate ward signal rates."}
            </span>
          ) : (
            <div className="verify-ward-grid">
              {approvedWardRows.map((row) => {
                const pct =
                  row.approved_reports > 0
                    ? Math.round((row.flagged_count / row.approved_reports) * 100)
                    : 0;
                const drugClasses = Object.entries(row.drug_class_counts || {})
                  .map(([cls, cnt]) => `${cls}: ${cnt}`)
                  .join(", ");
                return (
                  <div className="bar-item" key={row.ward}>
                    <div className="bar-meta" style={{ fontSize: "13px" }}>
                      <span className="bar-label">
                        {row.ward} ({row.flagged_count}/{row.approved_reports} flagged)
                      </span>
                      <span
                        className="bar-value tabular"
                        style={{ color: pct > 0 ? "var(--blue)" : "var(--green)" }}
                      >
                        {pct}%
                      </span>
                    </div>
                    <div className="bar-track" style={{ height: "6px" }}>
                      <div
                        className={`bar-fill ${pct > 0 ? "accent" : "green"}`}
                        style={{ width: `${Math.max(6, pct)}%` }}
                      ></div>
                    </div>
                    {drugClasses && <div className="bar-sub">{drugClasses}</div>}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* Filter & Reviewer ID Bar */}
      <div className="verify-filter-row">
        <div className="nav-pills" role="tablist" aria-label="Review queue filter">
          {QUEUE_TABS.map((tab) => {
            const count =
              tab.id === "all"
                ? reports.length
                : reports.filter((r) => r.audit_trail?.review_status === tab.id).length;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                className={`nav-pill ${activeTab === tab.id ? "active" : ""}`}
                onClick={() => setActiveTab(tab.id)}
              >
                {tab.label} ({count})
              </button>
            );
          })}
        </div>

        <label
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "10px",
            fontSize: "13px",
            fontWeight: 600,
            color: "var(--ink-secondary)",
          }}
        >
          <span>Reviewer ID</span>
          <input
            type="text"
            className="alive-input"
            style={{ width: "180px", padding: "7px 12px", fontSize: "13px" }}
            value={reviewerName}
            onChange={(e) => setReviewerName(e.target.value)}
            placeholder="PHC-Reviewer-01"
          />
        </label>
      </div>

      {/* Split Master-Detail Reviewer */}
      {filteredReports.length === 0 ? (
        <div
          style={{
            padding: "40px 0",
            borderTop: "1px solid var(--line)",
            fontSize: "14px",
            color: "var(--ink-secondary)",
          }}
        >
          No reports in this queue view. Log a new report or switch filter tabs.
        </div>
      ) : (
        <section className="verify-split">
          <aside className="queue-rail" aria-label="Logged reports list">
            {filteredReports.map((r) => {
              const vc = r.visit_context || {};
              const ev = r.reported_evidence || {};
              const status = r.audit_trail?.review_status || "pending_review";
              const dotClass =
                status === "approved"
                  ? "dot-approved"
                  : status === "rejected"
                    ? "dot-rejected"
                    : "dot-pending";
              const statusText =
                status === "approved"
                  ? "Approved"
                  : status === "rejected"
                    ? "Rejected"
                    : "Pending";
              const isSelected = vc.signal_id === activeSignalId;
              return (
                <button
                  key={vc.signal_id}
                  type="button"
                  className={`queue-item ${isSelected ? "selected" : ""}`}
                  onClick={() => {
                    setSelectedSignalId(vc.signal_id);
                    setReviewError("");
                    setNoteErrorId("");
                  }}
                >
                  <div className="queue-item-top">
                    <span className="tabular">{vc.signal_id}</span>
                    <span className="queue-status-dot">
                      <span className={dotClass}></span>
                      {statusText}
                    </span>
                  </div>
                  <span className="queue-item-sub">
                    {ev.drug_name || "unspecified"} · {vc.ward} · {ev.assertion_status || "unmentioned"}
                  </span>
                </button>
              );
            })}
          </aside>

          <div className="review-canvas">
            {activeRecord && (
              <>
                <ReportRecordDetails
                  key={activeSignalId}
                  record={activeRecord}
                  backendOnline={backendOnline}
                />

                <div className="review-decision-bar">
                  <div
                    className={`field-row ${
                      isNoteInvalid ? "is-invalid" : isNoteValid ? "is-valid" : ""
                    }`}
                  >
                    <div className="field-label-bar">
                      <label htmlFor="reviewNoteInput">Reviewer Verification Note</label>
                      <span className="field-state-badge">
                        {isNoteInvalid ? "Note required" : isNoteValid ? "Recorded" : ""}
                      </span>
                    </div>
                    <input
                      id="reviewNoteInput"
                      className="alive-input"
                      type="text"
                      value={activeNoteValue}
                      onChange={(e) => {
                        setNotesById((prev) => ({
                          ...prev,
                          [activeSignalId]: e.target.value,
                        }));
                        setNoteErrorId("");
                        setReviewError("");
                      }}
                      placeholder="Optional for approval; required if rejecting extraction..."
                    />
                    <div className="field-help">
                      {isNoteInvalid
                        ? "Please write a brief reason before rejecting this record."
                        : "Enter a concise rationale if overriding or rejecting the AI extraction."}
                    </div>
                  </div>

                  {reviewError && <p className="inline-error">{reviewError}</p>}

                  <div className="review-btn-row">
                    <button
                      type="button"
                      className="btn-approve"
                      disabled={busyId === activeSignalId}
                      onClick={() => handleDecision(activeSignalId, "approved")}
                    >
                      {busyId === activeSignalId
                        ? "Saving..."
                        : "Approve & Include in Ward Analytics"}
                    </button>
                    <button
                      type="button"
                      className="btn-reject"
                      disabled={busyId === activeSignalId}
                      onClick={() => handleDecision(activeSignalId, "rejected")}
                    >
                      {busyId === activeSignalId ? "Saving..." : "Reject Extraction"}
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

export default Dashboard;
