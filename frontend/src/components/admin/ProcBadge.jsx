import { StatusBadge } from "@/components/common/StatusBadge";

const TONE = { completed: "good", verified: "good", extracted: "good", running: "neutral", pending: "neutral", draft: "neutral",
  completed_with_issues: "warn", requires_manual_review: "warn", needs_manual_verification: "warn", partially_extracted: "warn", open: "warn",
  failed: "bad", unsupported_by_source: "bad" };

export const ProcBadge = ({ status, testId }) => <StatusBadge status={status || "pending"} tone={TONE[status] || "neutral"} testId={testId} />;
