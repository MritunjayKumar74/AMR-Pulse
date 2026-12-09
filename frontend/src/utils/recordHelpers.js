import { classifyReport } from "./classifier.js";

export const DOMAIN_OPTIONS = ["Human", "Animal", "Environment"];

export const DOMAIN_DEFAULT_SETTINGS = {
  Human: "Adult patient",
  Animal: "Livestock",
  Environment: "Household disposal",
};

export const LANGUAGE_OPTIONS = [
  "Kannada-English (Code-mixed)",
  "Kannada",
  "English",
  "Hindi",
  "Marathi",
  "Other",
];

/** Compute ISO-8601 week tag such as "2026-W49". */
export function getCurrentIsoWeek(date = new Date()) {
  const target = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNum = target.getUTCDay() || 7;
  target.setUTCDate(target.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(target.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil(((target - yearStart) / 86400000 + 1) / 7);
  return `${target.getUTCFullYear()}-W${String(weekNo).padStart(2, "0")}`;
}

/**
 * Split transcript into before/match/after segments for highlighting supporting_quote.
 */
export function splitQuoteParts(transcript, quote) {
  const rawTranscript = (transcript || "").normalize("NFC");
  const rawQuote = (quote || "").normalize("NFC").trim();
  if (!rawTranscript || !rawQuote) {
    return { before: rawTranscript, match: "", after: "", grounded: false };
  }

  let index = rawTranscript.indexOf(rawQuote);
  let matchLen = rawQuote.length;

  if (index === -1) {
    const lowerTranscript = rawTranscript.toLowerCase();
    const lowerQuote = rawQuote.toLowerCase();
    index = lowerTranscript.indexOf(lowerQuote);
  }

  if (index === -1) {
    const strippedQuote = rawQuote.replace(/^[\s"'“”‘’.,;:!?()-]+|[\s"'“”‘’.,;:!?()-]+$/g, "");
    if (strippedQuote) {
      index = rawTranscript.toLowerCase().indexOf(strippedQuote.toLowerCase());
      matchLen = strippedQuote.length;
    }
  }

  if (index === -1) {
    return { before: rawTranscript, match: "", after: "", grounded: false };
  }

  return {
    before: rawTranscript.slice(0, index),
    match: rawTranscript.slice(index, index + matchLen),
    after: rawTranscript.slice(index + matchLen),
    grounded: true,
  };
}

function detectOfflineDrugName(text) {
  const knownDrugs = [
    "Amoxicillin",
    "Azithromycin",
    "Ciprofloxacin",
    "Metronidazole",
    "Doxycycline",
    "Cefixime",
    "Ceftriaxone",
    "Fluconazole",
    "Albendazole",
    "Ivermectin",
    "Paracetamol",
  ];
  const lower = text.toLowerCase();
  const found = knownDrugs.find((drug) => lower.includes(drug.toLowerCase()));
  return found || null;
}

/** Build a schema-compatible AMRReportRecord during offline fallback mode. */
export function buildOfflineReportRecord(formData, existingCount = 0) {
  const text = (formData.reportText || "").trim();
  const domain = DOMAIN_OPTIONS.includes(formData.domain) ? formData.domain : "Human";
  const { categories, needsReview } = classifyReport({
    reportText: text,
    subjectType: domain,
  });

  const dateTag = new Date().toISOString().slice(0, 10).replace(/-/g, "");
  const signalId = `AMP-${dateTag}-OFF-${String(existingCount + 1).padStart(3, "0")}`;
  const drugName = detectOfflineDrugName(text);
  const quote = text.split(/(?<=[.!?।])\s+/)[0]?.slice(0, 180) || text.slice(0, 180);

  return {
    visit_context: {
      signal_id: signalId,
      household_code: (formData.householdCode || "").trim() || "HH-001",
      ward: (formData.ward || "").trim() || "WARD-01",
      visit_week: (formData.visitWeek || "").trim() || getCurrentIsoWeek(),
      domain,
      subject_or_setting:
        (formData.subjectOrSetting || "").trim() || DOMAIN_DEFAULT_SETTINGS[domain],
    },
    reported_evidence: {
      drug_name: drugName,
      drug_class: drugName ? "Antibacterial" : "Unknown",
      access_source: /shop|pharmacy|chemist|store/i.test(text)
        ? "pharmacy_without_prescription"
        : /left ?over|old/i.test(text)
          ? "leftover_household_stock"
          : "unmentioned",
      risk_behaviour: categories[0] || "none_reported",
      stated_belief: null,
      exposure_or_disposal_route:
        domain === "Environment" ? "household_disposal" : null,
      event_timing: null,
      assertion_status: /\b(denied|never|did not take|didn't take|no medicine)\b/i.test(text)
        ? "denied"
        : categories.length > 0 || drugName
          ? "reported"
          : "uncertain",
    },
    audit_trail: {
      supporting_quote: quote,
      uncertainty_flag: needsReview,
      review_status: "pending_review",
      model_schema_version: "offline-rules-v1",
    },
    worker_id: (formData.workerId || "").trim() || "ASHA-OFFLINE",
    language: formData.language || "Kannada-English (Code-mixed)",
    transcript: text,
    symptoms: [],
    categories,
    dose_unit: null,
    duration_days: null,
    created_at: new Date().toISOString(),
    reviewed_by: null,
    reviewed_at: null,
    review_notes: null,
    terminology: {
      canonical_drug_name: drugName,
      drug_class: drugName ? "Antibacterial" : null,
      rxnorm: null,
      symptoms: [],
      dose_unit_ucum: null,
      duration_ucum: null,
      duration_days: null,
    },
    safety_flags: ["offline_rule_fallback", "unverified_human_review_required"],
    _offline: true,
  };
}

/** Normalize legacy localStorage flat report objects into AMRReportRecord shape. */
export function normalizeStoredReport(raw) {
  if (raw && raw.visit_context && raw.reported_evidence && raw.audit_trail) {
    return raw;
  }
  const domain = DOMAIN_OPTIONS.includes(raw?.subjectType) ? raw.subjectType : "Human";
  const text = raw?.reportText || "";
  return {
    visit_context: {
      signal_id: raw?.id || "AMP-LEGACY-001",
      household_code: raw?.householdCode || "HH-001",
      ward: raw?.location || "WARD-01",
      visit_week: raw?.visitWeek || getCurrentIsoWeek(),
      domain,
      subject_or_setting: raw?.subjectOrSetting || DOMAIN_DEFAULT_SETTINGS[domain],
    },
    reported_evidence: {
      drug_name: detectOfflineDrugName(text),
      drug_class: "Unknown",
      access_source: "unmentioned",
      risk_behaviour: raw?.categories?.[0] || "none_reported",
      stated_belief: null,
      exposure_or_disposal_route: null,
      event_timing: null,
      assertion_status: text ? "reported" : "unmentioned",
    },
    audit_trail: {
      supporting_quote: text.slice(0, 160),
      uncertainty_flag: Boolean(raw?.needsReview),
      review_status: "pending_review",
      model_schema_version: "legacy-local-v0",
    },
    worker_id: raw?.workerId || "ASHA-001",
    language: raw?.language || "English",
    transcript: text,
    symptoms: [],
    categories: Array.isArray(raw?.categories) ? raw.categories : [],
    dose_unit: null,
    duration_days: null,
    created_at: raw?.createdAt || new Date().toISOString(),
    reviewed_by: null,
    reviewed_at: null,
    review_notes: null,
    terminology: {
      canonical_drug_name: null,
      drug_class: null,
      rxnorm: null,
      symptoms: [],
      dose_unit_ucum: null,
      duration_ucum: null,
      duration_days: null,
    },
    safety_flags: ["offline_rule_fallback", "unverified_human_review_required"],
    _offline: true,
  };
}

const NON_FLAGGED_BEHAVIOURS = new Set([
  "",
  "none",
  "none_reported",
  "none reported",
  "no_misuse",
  "no misuse",
]);

function isFlaggedRecord(record) {
  if (record.reported_evidence?.assertion_status === "denied") return false;
  if (Array.isArray(record.categories) && record.categories.length > 0) return true;
  const behaviour = (record.reported_evidence?.risk_behaviour || "").trim().toLowerCase();
  return !NON_FLAGGED_BEHAVIOURS.has(behaviour);
}

/** Mirror backend ward summary aggregation for offline fallback mode. */
export function computeOfflineWardSummaries(reports, approvedOnly = true) {
  const byWard = new Map();
  reports.forEach((report) => {
    const ward = report.visit_context?.ward || "UNASSIGNED";
    if (!byWard.has(ward)) byWard.set(ward, []);
    byWard.get(ward).push(report);
  });

  return Array.from(byWard.keys())
    .sort()
    .map((ward) => {
      const list = byWard.get(ward);
      const approved = list.filter((r) => r.audit_trail?.review_status === "approved");
      const pending = list.filter((r) => r.audit_trail?.review_status === "pending_review");
      const rejected = list.filter((r) => r.audit_trail?.review_status === "rejected");
      const eligible = approvedOnly
        ? approved
        : list.filter((r) => r.audit_trail?.review_status !== "rejected");

      const drugClassCounts = {};
      const categoryCounts = {};
      let flaggedCount = 0;

      eligible.forEach((r) => {
        if (isFlaggedRecord(r)) flaggedCount += 1;
        const dc = r.reported_evidence?.drug_class || "Unknown";
        drugClassCounts[dc] = (drugClassCounts[dc] || 0) + 1;
        (r.categories || []).forEach((cat) => {
          categoryCounts[cat] = (categoryCounts[cat] || 0) + 1;
        });
      });

      return {
        ward,
        total_reports: list.length,
        approved_reports: approved.length,
        pending_reports: pending.length,
        rejected_reports: rejected.length,
        flagged_count: flaggedCount,
        drug_class_counts: drugClassCounts,
        category_counts: categoryCounts,
      };
    });
}

/** Trigger browser download of a JSON object. */
export function downloadJsonFile(data, filename) {
  const blob = new Blob([JSON.stringify(data, null, 2)], {
    type: "application/json;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
