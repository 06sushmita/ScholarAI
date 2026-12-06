import { useI18n } from "@/i18n/I18nContext";

const VARIANT_CLASSES = {
  ELIGIBLE: "border-emerald-200 bg-emerald-50 text-emerald-800",
  ACTIVE: "border-emerald-200 bg-emerald-50 text-emerald-800",
  ADMIN_APPROVED: "border-emerald-200 bg-emerald-50 text-emerald-800",
  NEEDS_MORE_INFORMATION: "border-amber-200 bg-amber-50 text-amber-800",
  NOT_ELIGIBLE: "border-red-200 bg-red-50 text-red-800",
  REJECTED: "border-red-200 bg-red-50 text-red-800",
  QUARANTINED: "border-slate-300 bg-slate-100 text-slate-700",
  CONFLICT_DETECTED: "border-slate-300 bg-slate-100 text-slate-700",
  VERIFICATION_FAILED: "border-slate-300 bg-slate-100 text-slate-700",
  PENDING_REVIEW: "border-blue-200 bg-blue-50 text-blue-800",
  AI_DRAFT: "border-blue-200 bg-blue-50 text-blue-800",
  VERIFICATION_PENDING: "border-blue-200 bg-blue-50 text-blue-800",
  NEEDS_MANUAL_REVIEW: "border-blue-200 bg-blue-50 text-blue-800",
  VERIFIED: "border-blue-200 bg-blue-50 text-blue-800",
};

const LABEL_KEY = {
  ELIGIBLE: "status.ELIGIBLE",
  NEEDS_MORE_INFORMATION: "status.NEEDS_MORE_INFORMATION",
  NOT_ELIGIBLE: "status.NOT_ELIGIBLE",
  QUARANTINED: "status.QUARANTINED",
  CONFLICT_DETECTED: "status.QUARANTINED",
  VERIFICATION_FAILED: "status.QUARANTINED",
  PENDING_REVIEW: "status.PENDING_REVIEW",
  AI_DRAFT: "status.PENDING_REVIEW",
  VERIFICATION_PENDING: "status.PENDING_REVIEW",
  NEEDS_MANUAL_REVIEW: "status.PENDING_REVIEW",
  VERIFIED: "status.PENDING_REVIEW",
  ACTIVE: "status.ACTIVE",
  ADMIN_APPROVED: "status.ACTIVE",
  REJECTED: "status.REJECTED",
};

export function StatusChip({ status, label, testId }) {
  const { t } = useI18n();
  const normalized = String(status || "").toUpperCase();
  const cls = VARIANT_CLASSES[normalized] || "border-slate-200 bg-slate-100 text-slate-700";
  const text = label || t(LABEL_KEY[normalized] || "", normalized.replace(/_/g, " "));
  return (
    <span
      data-testid={testId || `status-chip-${normalized.toLowerCase()}`}
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}
    >
      {text}
    </span>
  );
}
