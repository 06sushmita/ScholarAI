import { ProcBadge } from "@/components/admin/ProcBadge";
import { Evidence } from "@/components/admin/Evidence";
import { formatDateTime } from "@/utils/format";

const Empty = ({ children, testId }) => <p className="rounded-lg border bg-white p-6 text-sm text-muted-foreground" data-testid={testId}>{children}</p>;
const fmt = (v) => (v === null || v === undefined ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v));

export const ContentPanel = ({ data }) => {
  const p = data?.processed;
  if (!p) return <Empty testId="review-content-empty">Content has not been processed yet.</Empty>;
  return (
    <div className="space-y-3" data-testid="review-content-panel">
      <p className="text-xs text-muted-foreground">Source version {p.source_content_version} · processed {formatDateTime(p.processed_at)} · <ProcBadge status={p.status} /></p>
      {(p.quality?.issues || []).length > 0 && <p className="rounded-md bg-amber-50 p-2 text-xs text-amber-900" data-testid="review-quality-issues">Quality issues: {p.quality.issues.join(", ")}</p>}
      {(p.sections || []).map((s, i) => (
        <section key={i} className="rounded-lg border bg-white p-4" data-testid={`review-section-${i}`}>
          <h3 className="text-sm font-semibold">{s.heading || "Untitled section"} <span className="ml-2 text-xs font-normal text-muted-foreground">{s.group}</span></h3>
          <p className="mt-2 whitespace-pre-wrap text-sm">{s.normalized_text || <em className="text-muted-foreground">empty</em>}</p>
        </section>
      ))}
    </div>
  );
};

const Page = ({ pg }) => (
  <details className="rounded-md border p-2" data-testid={`review-page-${pg.document_id}-${pg.page_number}`}>
    <summary className="cursor-pointer text-xs font-medium">Page {pg.page_number} {pg.has_text ? `· ${pg.text.length} chars` : "· no extractable text"}</summary>
    <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap text-xs">{pg.text}</pre>
  </details>
);

export const DocumentsPanel = ({ data }) => {
  if (!data?.items?.length) return <Empty testId="review-documents-empty">No linked documents were found on the Details page.</Empty>;
  return (
    <div className="space-y-3" data-testid="review-documents-panel">
      {data.items.map((d) => (
        <div key={d.id} className="rounded-lg border bg-white p-4" data-testid={`review-document-${d.id}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium">{d.title || d.pdf_title || "Untitled document"}</p>
            <ProcBadge status={d.processing_status} testId={`review-document-status-${d.id}`} />
          </div>
          <p className="mt-1 break-all text-xs text-muted-foreground">{d.url} {d.page_count != null && `· ${d.page_count} pages, ${d.pages_with_text ?? 0} with text`}</p>
          {d.processing_error && <p className="mt-1 text-xs text-red-700">{d.processing_error}</p>}
          <div className="mt-2 space-y-1">{(d.pages || []).map((pg) => <Page key={pg.id} pg={pg} />)}</div>
        </div>
      ))}
    </div>
  );
};

export const CandidatesPanel = ({ data }) => {
  if (!data?.candidates?.length) return <Empty testId="review-candidates-empty">No candidate conditions yet. Run “Draft rules”.</Empty>;
  return (
    <div className="space-y-3" data-testid="review-candidates-panel">
      {data.candidates.map((c) => (
        <div key={c.id} className="rounded-lg border bg-white p-4" data-testid={`review-candidate-${c.index}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium">{c.condition_name} <span className="text-xs text-muted-foreground">({c.category})</span></p>
            <ProcBadge status={c.quotation_verified ? "verified" : "unsupported_by_source"} />
          </div>
          <p className="mt-1 text-xs">{c.normalized_interpretation} · confidence {c.confidence}</p>
          <Evidence item={c} testId={`review-candidate-evidence-${c.index}`} />
        </div>
      ))}
    </div>
  );
};

export const DraftsPanel = ({ data }) => {
  const d = data?.latest;
  if (!d) return <Empty testId="review-drafts-empty">No rule drafts yet.{data?.last_run?.status === "failed" && ` Last attempt failed: ${data.last_run.error}`}</Empty>;
  return (
    <div className="space-y-3" data-testid="review-drafts-panel">
      <p className="text-xs text-muted-foreground">Version {d.version} · {formatDateTime(d.created_at)} · status draft (not approved, not used for eligibility)</p>
      {d.conditions.map((r) => (
        <div key={r.id} className="rounded-lg border bg-white p-4" data-testid={`review-rule-${r.id}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium">{r.rule_name}</p>
            <ProcBadge status={r.verification_status} testId={`review-rule-status-${r.id}`} />
          </div>
          <p className="tnum mt-1 font-mono text-xs">{r.student_attribute} {r.operator} {fmt(r.expected_value)} {r.unit || ""} · {r.mandatory}</p>
          {r.issues?.length > 0 && <p className="mt-1 text-xs text-amber-800">Issues: {r.issues.join(", ")}</p>}
          <Evidence item={r} testId={`review-rule-evidence-${r.id}`} />
        </div>
      ))}
    </div>
  );
};

export const UnmappedPanel = ({ data }) => {
  if (!data?.items?.length) return <Empty testId="review-unmapped-empty">No unresolved conditions.</Empty>;
  return (
    <div className="space-y-3" data-testid="review-unmapped-panel">
      {data.items.map((u) => (
        <div key={u.id} className="rounded-lg border bg-white p-4" data-testid={`review-unmapped-${u.id}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium">{u.description || "Condition"}</p>
            <span className="text-xs text-muted-foreground">v{u.extraction_version} · {u.reason?.replace(/_/g, " ")}</span>
          </div>
          {u.details && <p className="mt-1 text-xs">{u.details}</p>}
          <Evidence item={u} testId={`review-unmapped-evidence-${u.id}`} />
        </div>
      ))}
    </div>
  );
};
