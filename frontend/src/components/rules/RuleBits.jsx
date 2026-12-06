import { CheckCircle2, Clock, AlertTriangle, XCircle, GitMerge } from "lucide-react";
import { Link } from "react-router-dom";
import { StatusBadge } from "@/components/common/StatusBadge";

export const RULE_TONE = {
  AI_DRAFT: "neutral", VERIFICATION_PENDING: "neutral", VERIFIED: "good", REJECTED: "bad", NEEDS_MANUAL_REVIEW: "warn",
  CONFLICT_DETECTED: "bad", ADMIN_APPROVED: "good", ACTIVE: "good", INACTIVE: "neutral", SUPERSEDED: "neutral",
  ELIGIBLE: "good", NOT_ELIGIBLE: "bad", NEEDS_MORE_INFORMATION: "warn", UNDER_REVIEW: "warn", NO_ACTIVE_RULES: "neutral",
  TRUE: "good", FALSE: "bad", UNKNOWN: "warn",
};

export const RuleStatus = ({ status, testId }) => <StatusBadge status={status} tone={RULE_TONE[status] || "neutral"} testId={testId} />;

const OPS = { eq: "=", neq: "≠", lt: "<", lte: "≤", gt: ">", gte: "≥", between: "between", in: "in", not_in: "not in", is_true: "is yes", is_false: "is no", exists: "is provided" };
const fmtVal = (v) => (v === null || v === undefined ? "" : Array.isArray(v) ? v.join(", ") : String(v));

export const ConditionText = ({ c, className = "" }) => (
  <span className={`tnum font-mono text-xs ${className}`}>
    {c?.attribute} {OPS[c?.operator] || c?.operator} {fmtVal(c?.value)} {c?.unit || ""}
    <span className="ml-2 font-sans text-muted-foreground">· {c?.mandatory === true ? "mandatory" : c?.mandatory === false ? "optional" : "mandatory?"}</span>
  </span>
);

const GATE_ICON = { pass: CheckCircle2, fail: XCircle, review: AlertTriangle, conflict: GitMerge, pending: Clock };
const GATE_COLOR = { pass: "text-green-700", fail: "text-red-700", review: "text-amber-700", conflict: "text-red-700", pending: "text-slate-500" };

export const GateList = ({ gates }) => {
  if (!gates?.length) return <p className="text-sm text-muted-foreground" data-testid="gates-not-run">Checks have not run yet.</p>;
  return (
    <ol className="space-y-2" data-testid="gate-list">
      {gates.map((g) => {
        const Icon = GATE_ICON[g.result] || Clock;
        return (
          <li key={g.gate} className="flex gap-3 rounded-md border bg-white p-3" data-testid={`gate-${g.gate}`}>
            <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${GATE_COLOR[g.result]}`} aria-hidden="true" />
            <div className="min-w-0">
              <p className="text-sm font-medium">Gate {g.gate} · {g.name} <span className={`ml-1 text-xs uppercase ${GATE_COLOR[g.result]}`} data-testid={`gate-${g.gate}-result`}>{g.result}</span></p>
              {g.issues?.length > 0 && <p className="mt-1 text-xs text-slate-700">{g.issues.map((i) => i.replace(/_/g, " ")).join(" · ")}</p>}
              {g.gate === 6 && g.details?.related_rules?.length > 0 && (
                <p className="mt-1 text-xs text-muted-foreground">Related: {g.details.related_rules.map((r, i) => (
                  <span key={r.rule_id}>{i > 0 && ", "}<Link to={`/admin/rules/${r.rule_id}`} className="text-primary hover:underline" data-testid={`gate6-related-${r.rule_id}`}>{r.rule_name || "rule"}</Link> ({r.kind.replace(/_/g, " ")})</span>))}</p>)}
            </div>
          </li>
        );
      })}
    </ol>
  );
};

/** Highlights an exact (whitespace/case-insensitive) occurrence of quote inside text. */
export const Highlight = ({ text, quote }) => {
  if (!text) return <em className="text-muted-foreground">empty</em>;
  if (!quote) return text;
  const norm = (s) => s.replace(/\s+/g, " ").toLowerCase();
  const flat = text.replace(/\s+/g, " ");
  const i = norm(flat).indexOf(norm(quote.trim()));
  if (i < 0) return flat;
  const len = norm(quote.trim()).length;
  return (<>{flat.slice(0, i)}<mark className="rounded bg-yellow-200 px-0.5" data-testid="quote-highlight">{flat.slice(i, i + len)}</mark>{flat.slice(i + len)}</>);
};
