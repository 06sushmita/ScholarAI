import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ProcBadge } from "@/components/admin/ProcBadge";
import { ProcessingActions } from "@/components/admin/ProcessingActions";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";

const docSummary = (d) => Object.entries(d || {}).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${k.replace(/_/g, " ")}`).join(" · ") || "No documents";

const Row = ({ s }) => {
  const busy = (s.recent_runs || []).some((r) => r.status === "running");
  return (
    <tr className="border-t align-top" data-testid={`processing-row-${s.id}`}>
      <td className="p-3"><Link to={`/admin/processing/${s.id}`} className="font-medium text-primary hover:underline" data-testid={`processing-open-${s.id}`}>{s.name}</Link></td>
      <td className="p-3"><ProcBadge status={s.content_processing?.status} testId={`processing-content-status-${s.id}`} /></td>
      <td className="p-3 text-xs">{docSummary(s.documents)}</td>
      <td className="p-3 text-xs">{s.latest_rule_draft ? `v${s.latest_rule_draft.version} draft` : "None"}</td>
      <td className="tnum p-3 text-right text-xs" data-testid={`processing-unmapped-${s.id}`}>{s.open_unmapped}</td>
      <td className="p-3">{busy ? <ProcBadge status="running" /> : <ProcessingActions schemeId={s.id} busy={busy} />}</td>
    </tr>
  );
};

export default function AdminProcessingPage() {
  const q = useQuery({ queryKey: ["admin", "processing"], queryFn: adminService.processingStatus, refetchInterval: 5000 });
  return (
    <div data-testid="admin-processing-page">
      <PageHeader title="Content processing & rule drafts"
        description="Process Details content and linked PDFs, then let AI draft candidate rules with evidence. Drafts are not used for eligibility until approved in a later phase." />
      {q.data && !q.data.llm?.configured && <p className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" data-testid="processing-llm-warning">AI is not configured; rule drafting is unavailable.</p>}
      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState title="Could not load processing status" message={normalizeError(q.error).message} onRetry={q.refetch} />}
      {q.data && q.data.items.length === 0 && <p data-testid="processing-empty" className="rounded-lg border bg-white p-6 text-sm text-muted-foreground">No schemes recorded yet. Schemes appear here after a successful MahaDBT discovery run.</p>}
      {q.data && q.data.items.length > 0 && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full min-w-[900px] text-sm">
            <thead className="bg-slate-50 text-left text-xs text-muted-foreground"><tr>
              <th className="p-3">Scheme</th><th className="p-3">Content</th><th className="p-3">Documents</th>
              <th className="p-3">Rule draft</th><th className="p-3 text-right">Unresolved</th><th className="p-3">Actions</th></tr></thead>
            <tbody>{q.data.items.map((s) => <Row key={s.id} s={s} />)}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
