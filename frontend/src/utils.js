export const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

export function fmtMoney(n, currency) {
  if (n === null || n === undefined || n === "") return "-";
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency: currency || "USD" }).format(n);
  } catch {
    return Number(n).toFixed(2);
  }
}

export function fmtDateTime(iso) {
  if (!iso) return "-";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export const STATUS_LABELS = {
  uploaded: "Queued",
  processing: "Processing",
  needs_review: "Needs review",
  approved: "Approved",
  rejected: "Rejected",
  exported: "Exported",
  failed: "Failed",
};

export const ACTIVE_STATUSES = ["uploaded", "processing"];
