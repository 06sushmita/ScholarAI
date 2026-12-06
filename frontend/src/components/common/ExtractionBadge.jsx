import { StatusBadge } from "@/components/common/StatusBadge";

const TONE = { extracted: "good", partially_extracted: "warn", details_accessed: "neutral", discovered: "neutral",
  pending_review: "warn", failed: "bad", inaccessible: "bad" };

export const ExtractionBadge = ({ status, testId }) => <StatusBadge status={status} tone={TONE[status] || "neutral"} testId={testId} />;
