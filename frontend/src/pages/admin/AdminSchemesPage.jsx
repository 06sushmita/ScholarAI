import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ExtractionBadge } from "@/components/common/ExtractionBadge";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime } from "@/utils/format";

const STATUSES = ["discovered", "details_accessed", "extracted", "partially_extracted", "failed", "inaccessible", "pending_review"];

const Row = ({ s }) => {
  const qc = useQueryClient();
  const onError = (e) => toast.error(normalizeError(e).message);
  const retry = useMutation({ mutationFn: () => adminService.retry(s.id), onSuccess: () => { toast.success("Retry started"); qc.invalidateQueries({ queryKey: ["admin"] }); }, onError });
  const review = useMutation({ mutationFn: (note) => adminService.review(s.id, note), onSuccess: () => { toast.success("Marked as reviewed"); qc.invalidateQueries({ queryKey: ["admin"] }); }, onError });
  return (
    <tr className="border-t align-top" data-testid={`admin-scheme-row-${s.id}`}>
      <td className="p-3"><Link to={`/schemes/${s.id}`} className="font-medium text-primary hover:underline">{s.name}</Link>
        <p className="text-xs text-muted-foreground">{s.category || "No category"} · {s.department || "—"}{s.document_status === "no_linked_documents" ? " · no linked documents" : ""}{s.extraction_method === "browser" ? " · browser rendered" : ""}</p></td>
      <td className="p-3"><ExtractionBadge status={s.extraction_status} /></td>
      <td className="p-3 text-xs">{s.failure_reason || "—"}{s.review_status === "pending_review" && <p className="mt-1 font-medium text-amber-800">Needs review</p>}</td>
      <td className="tnum p-3 text-right text-xs">{s.attempt_count}</td>
      <td className="tnum whitespace-nowrap p-3 text-xs">{formatDateTime(s.last_successful_extraction_at)}</td>
      <td className="whitespace-nowrap p-3">
        <div className="flex gap-2">
          <Button size="sm" variant="outline" className="h-8" disabled={retry.isPending} onClick={() => retry.mutate()} data-testid={`admin-retry-${s.id}`}>
            <RotateCw className="mr-1 h-3.5 w-3.5" aria-hidden="true" />Retry</Button>
          {s.review_status === "pending_review" && (
            <Button size="sm" variant="outline" className="h-8" disabled={review.isPending} data-testid={`admin-review-${s.id}`}
              onClick={() => { const note = window.prompt("Review note (what you checked):"); if (note?.trim()) review.mutate(note.trim()); }}>Mark reviewed</Button>
          )}
        </div>
      </td>
    </tr>
  );
};

export default function AdminSchemesPage() {
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const params = { status: status || undefined, category: category || undefined, page_size: 200 };
  const q = useQuery({ queryKey: ["admin", "schemes", params], queryFn: () => adminService.schemes(params), refetchInterval: 10000 });
  const dash = useQuery({ queryKey: ["admin", "dashboard"], queryFn: adminService.dashboard });
  return (
    <div data-testid="admin-schemes-page">
      <PageHeader title="Scheme monitor" description="Every discovered scheme, its Details extraction status and failure reason." />
      <div className="mb-4 flex flex-wrap gap-2">
      <select aria-label="Filter by status" data-testid="admin-status-filter" value={status} onChange={(e) => setStatus(e.target.value)} className="h-10 rounded-md border bg-white px-3 text-sm">
        <option value="">All statuses</option>
        {STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
      </select>
      <select aria-label="Filter by category" data-testid="admin-category-filter" value={category} onChange={(e) => setCategory(e.target.value)} className="h-10 rounded-md border bg-white px-3 text-sm">
        <option value="">All categories</option>
        {(dash.data?.categories || []).map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
      </select>
      </div>
      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState title="Could not load schemes" message={normalizeError(q.error).message} onRetry={q.refetch} />}
      {q.data && q.data.total === 0 && <p data-testid="admin-schemes-empty" className="rounded-lg border bg-white p-6 text-sm text-muted-foreground">No schemes recorded. Start a discovery run from the Extraction page.</p>}
      {q.data && q.data.total > 0 && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="bg-slate-50 text-left text-xs text-muted-foreground"><tr>
              <th className="p-3">Scheme</th><th className="p-3">Status</th><th className="p-3">Failure reason</th>
              <th className="p-3 text-right">Attempts</th><th className="p-3">Last success</th><th className="p-3">Actions</th></tr></thead>
            <tbody>{q.data.items.map((s) => <Row key={s.id} s={s} />)}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
