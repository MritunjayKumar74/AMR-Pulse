function Header({ activePage, onNavigate, backendOnline, healthInfo }) {
  let statusText = "Checking local AI...";
  let statusClass = "status-checking";

  if (backendOnline === true) {
    statusText = "RTX 3050 Local · $0 Cloud APIs";
    statusClass = "status-online";
  } else if (backendOnline === false) {
    statusText = "Offline Fallback";
    statusClass = "status-offline";
  }

  const titleHint =
    backendOnline && healthInfo
      ? `ASR: ${healthInfo.asr_backend || "local"} | LLM: ${healthInfo.llm_model || "local"}`
      : statusText;

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <button
          type="button"
          className="brand"
          onClick={() => onNavigate("overview")}
        >
          <span className="brand-name">AMR Pulse</span>
          <span className="brand-tag">IIIT Delhi · Group 5</span>
        </button>

        <nav className="nav-pills" aria-label="Primary Navigation">
          <button
            type="button"
            className={`nav-pill ${activePage === "overview" ? "active" : ""}`}
            onClick={() => onNavigate("overview")}
          >
            1. Overview
          </button>
          <button
            type="button"
            className={`nav-pill ${activePage === "intake" ? "active" : ""}`}
            onClick={() => onNavigate("intake")}
          >
            2. Log a Report
          </button>
          <button
            type="button"
            className={`nav-pill ${activePage === "verify" ? "active" : ""}`}
            onClick={() => onNavigate("verify")}
          >
            3. Verify &amp; Analytics
          </button>
        </nav>

        <div className="top-status">
          <div className={`status-pill ${statusClass}`} title={titleHint}>
            <span className="status-dot"></span>
            <span>{statusText}</span>
          </div>
        </div>
      </div>
    </header>
  );
}

export default Header;
