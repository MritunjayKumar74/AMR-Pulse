const RAW_BASE_URL =
  import.meta.env.VITE_API_URL !== undefined
    ? import.meta.env.VITE_API_URL
    : import.meta.env.DEV
      ? ""
      : "http://127.0.0.1:8000";

export const API_BASE_URL = String(RAW_BASE_URL).replace(/\/+$/, "");

/**
 * Structured API error distinguishing offline/network failures from HTTP responses.
 */
export class ApiError extends Error {
  constructor(message, { status = null, detail = null, isNetworkError = false } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.isNetworkError = isNetworkError;
  }
}

function buildUrl(path, params) {
  const base = API_BASE_URL ? `${API_BASE_URL}${path}` : path;
  if (!params) return base;
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  });
  const qs = search.toString();
  return qs ? `${base}?${qs}` : base;
}

async function request(path, { method = "GET", body, headers, params, signal } = {}) {
  const url = buildUrl(path, params);
  let response;
  try {
    response = await fetch(url, {
      method,
      body,
      headers,
      signal,
    });
  } catch (err) {
    throw new ApiError(
      err?.message || "Unable to reach local AMR Pulse API server.",
      { isNetworkError: true }
    );
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      // ignore invalid JSON body
    }
  } else {
    try {
      const text = await response.text();
      if (text) data = { detail: text };
    } catch {
      // ignore unreadable text body
    }
  }

  if (!response.ok) {
    const detail =
      (data && (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail))) ||
      `HTTP ${response.status} ${response.statusText}`;
    throw new ApiError(detail, {
      status: response.status,
      detail,
      isNetworkError: false,
    });
  }

  return data;
}

function appendAudioFile(formData, blobOrFile) {
  const fallbackName =
    blobOrFile?.type?.includes("wav")
      ? "recording.wav"
      : blobOrFile?.type?.includes("ogg")
        ? "recording.ogg"
        : blobOrFile?.type?.includes("mp4") || blobOrFile?.type?.includes("m4a")
          ? "recording.m4a"
          : blobOrFile?.type?.includes("mpeg") || blobOrFile?.type?.includes("mp3")
            ? "recording.mp3"
            : "recording.webm";
  const filename = blobOrFile?.name || fallbackName;
  formData.append("audio", blobOrFile, filename);
}

/** Check local backend health, active ASR/LLM configuration, and GPU status. */
export function checkHealth(signal) {
  return request("/api/health", { signal });
}

/** Transcribe audio via local ASR (POST /api/transcribe). */
export function transcribeAudio(blobOrFile, language = "Kannada-English (Code-mixed)") {
  const formData = new FormData();
  appendAudioFile(formData, blobOrFile);
  formData.append("language", language);
  return request("/api/transcribe", {
    method: "POST",
    body: formData,
  });
}

/** Analyse text report and persist as pending_review (POST /api/analyze). */
export function analyzeReport(payload) {
  return request("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

/** Transcribe audio and run constrained AMR signal extraction in one call (POST /api/intake-audio). */
export function intakeAudio(blobOrFile, metadata) {
  const formData = new FormData();
  appendAudioFile(formData, blobOrFile);
  formData.append("worker_id", metadata.worker_id);
  formData.append("household_code", metadata.household_code);
  formData.append("ward", metadata.ward);
  formData.append("visit_week", metadata.visit_week);
  formData.append("domain", metadata.domain);
  formData.append("subject_or_setting", metadata.subject_or_setting);
  formData.append("language", metadata.language || "Kannada-English (Code-mixed)");
  formData.append("consent", String(metadata.consent ?? true));
  return request("/api/intake-audio", {
    method: "POST",
    body: formData,
  });
}

/** Fetch persisted AMR reports with optional review_status and ward filters. */
export function fetchReports(params = {}) {
  return request("/api/reports", { params });
}

/** Submit human review decision (approve / reject) and optional overrides. */
export function submitReview(signalId, reviewPayload) {
  return request(`/api/reports/${encodeURIComponent(signalId)}/review`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(reviewPayload),
  });
}

/** Fetch ward-level surveillance summary counts (approved-gated by default). */
export function fetchWardAnalytics(approvedOnly = true) {
  return request("/api/analytics/wards", {
    params: { approved_only: approvedOnly },
  });
}

/** Fetch HL7 FHIR R4 collection Bundle JSON for a persisted signal. */
export function fetchFhirBundle(signalId) {
  return request(`/api/reports/${encodeURIComponent(signalId)}/fhir`);
}
