import { humanizeStatus } from "@/utils/format";

const TONES = {
  good: "bg-green-50 text-green-800 border-green-200",
  bad: "bg-red-50 text-red-800 border-red-200",
  warn: "bg-amber-50 text-amber-800 border-amber-200",
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
};

export const StatusBadge = ({ status, tone = "neutral", testId }) => (
  <span data-testid={testId} data-status={status} className={`inline-flex whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
    {humanizeStatus(status)}
  </span>
);
