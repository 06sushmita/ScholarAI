import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Cpu, ExternalLink, FileText, GitCompare, Play, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ExtractionBadge } from "@/components/common/ExtractionBadge";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime } from "@/utils/format";

const STATUSES = ["discovered", "details_accessed", "extracted", "partially_extracted", "failed", "inaccessible", "pending_review"];

function SchemeDocumentsPanel({ scheme, onClose }) {
  const qc = useQueryClient();
  const docsQuery = useQuery({
    queryKey: ["admin", "scheme-documents", scheme.id],
    queryFn: () => adminService.documents(scheme.id),
  });
  const onError = (e) => toast.error(normalizeError(e).message);
  const processMut = useMutation({
    mutationFn: () => adminService.processContent(scheme.id),
    onSuccess: () => {
      toast.success("Content processing started");
      qc.invalidateQueries({ queryKey: ["admin", "scheme-documents", scheme.id] });
    },
    onError,
  });
  const extractMut = useMutation({
    mutationFn: () => adminService.extractRules(scheme.id),
    onSuccess: () => {
      toast.success("Rule extraction started");
      qc.invalidateQueries({ queryKey: ["admin"] });
    },
    onError,
  });

  const docs = docsQuery.data?.items || [];

  return (
    <section className="rounded-lg border bg-white p-5" data-testid={`scheme-documents-panel-${scheme.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3">
        <div>
          <h2 className="text-base font-semibold">{scheme.name} — Documents</h2>
          <p className="text-xs text-muted-foreground">{scheme.department || "—"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => processMut.mutate()} disabled={processMut.isPending} data-testid="process-content-button">
            <Play className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            {processMut.isPending ? "Processing…" : "Process"}
          </Button>
          <Button size="sm" onClick={() => extractMut.mutate()} disabled={extractMut.isPending} data-testid="extract-rules-button">
            <Cpu className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
            {extractMut.isPending ? "Extracting…" : "Extract"}
          </Button>
          <Button asChild size="sm" variant="outline">
            <Link to={`/admin/versions/${scheme.id}`} data-testid="compare-versions-link">
              <GitCompare className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Rule versions
            </Link>
          </Button>
          <Button asChild size="sm" variant="outline">
            <Link to="/admin/rules" data-testid="verify-rules-link">
              Verify rules
            </Link>
          </Button>
          <Button size="sm" variant="ghost" onClick={onClose}>Close</Button>
        </div>
      </div>

      {processMut.isError && <p className="mt-3 text-xs text-red-700">{normalizeError(processMut.error).message}</p>}
      {extractMut.isError && <p className="mt-3 text-xs text-red-700">{normalizeError(extractMut.error).message}</p>}

      {docsQuery.isLoading && <div className="py-4"><LoadingState label="Loading documents…" /></div>}
      {docsQuery.isError && (
        <div className="py-4">
          <ErrorState title="Could not load documents" message={normalizeError(docsQuery.error).message} onRetry={docsQuery.refetch} />
        </div>
      )}
      {docsQuery.data && docs.length === 0 && (
        <p className="py-4 text-sm text-muted-foreground">No linked documents found for this scheme.</p>
      )}
      {docs.length > 0 && (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b bg-slate-50 text-muted-foreground">
              <tr>
                <th className="p-2.5">Type</th>
                <th className="p-2.5">URL</th>
                <th className="p-2.5">Retrieval date</th>
                <th className="p-2.5">Content hash</th>
                <th className="p-2.5">Text quality</th>
                <th className="p-2.5">Fetch status</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {docs.map((d) => (
                <tr key={d.id}>
                  <td className="p-2.5 font-medium uppercase">{d.document_type || "pdf"}</td>
                  <td className="max-w-[260px] break-all p-2.5">
                    <a href={d.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
                      {d.title || d.url}
                    </a>
                  </td>
                  <td className="tnum whitespace-nowrap p-2.5">{formatDateTime(d.retrieved_at || d.discovered_at)}</td>
                  <td className="p-2.5 font-mono text-[11px]">{d.content_hash ? d.content_hash.slice(0, 12) : "—"}</td>
                  <td className="p-2.5">{d.text_quality || d.processing_status || "pending"}</td>
                  <td className="p-2.5">{d.retrieval_status || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

const Row = ({ s, selected, onSelect }) => {
  const qc = useQueryClient();
  const onError = (e) => toast.error(normalizeError(e).message);
  const retry = useMutation({
    mutationFn: () => adminService.retry(s.id),
    onSuccess: () => { toast.success("Retry started"); qc.invalidateQueries({ queryKey: ["admin"] }); },
    onError,
  });
  const review = useMutation({
    mutationFn: (note) => adminService.review(s.id, note),
    onSuccess: () => { toast.success("Marked as reviewed"); qc.invalidateQueries({ queryKey: ["admin"] }); },
    onError,
  });
  return (
    <tr
      className={`border-t align-top ${selected ? "bg-blue-50/40" : ""}`}
      data-testid={`admin-scheme-row-${s.id}`}
    >
      <td className="p-3">
        <button
          type="button"
          onClick={() => onSelect(s)}
          className="text-left font-medium text-primary hover:underline"
          data-testid={`select-scheme-${s.id}`}
        >
          {s.name}
        </button>
        <p className="text-xs text-muted-foreground">{s.category || "No category"}</p>
      </td>
      <td className="p-3 text-xs text-slate-700">{s.department || "—"}</td>
      <td className="max-w-[200px] break-all p-3 text-xs">
        {s.details_url || s.listing_url ? (
          <a href={s.details_url || s.listing_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
            Portal link <ExternalLink className="h-3 w-3" />
          </a>
        ) : "—"}
      </td>
      <td className="p-3">
        <ExtractionBadge status={s.extraction_status} />
        {s.failure_reason && (
          <p className="mt-1 text-[11px] text-muted-foreground">
            {s.failure_reason === "details_content_empty"
              ? "No Details content on MahaDBT portal"
              : s.failure_reason.replace(/_/g, " ")}
          </p>
        )}
      </td>
      <td className="tnum whitespace-nowrap p-3 text-xs">{formatDateTime(s.updated_at || s.last_successful_extraction_at)}</td>
      <td className="whitespace-nowrap p-3">
        <div className="flex flex-wrap gap-1.5">
          <Button size="sm" variant="outline" className="h-8" onClick={() => onSelect(s)} data-testid={`docs-button-${s.id}`}>
            <FileText className="mr-1 h-3.5 w-3.5" aria-hidden="true" />Docs
          </Button>
          <Button size="sm" variant="outline" className="h-8" disabled={retry.isPending} onClick={() => retry.mutate()} data-testid={`admin-retry-${s.id}`}>
            <RotateCw className="mr-1 h-3.5 w-3.5" aria-hidden="true" />Retry
          </Button>
          {s.review_status === "pending_review" && (
            <Button
              size="sm"
              variant="outline"
              className="h-8"
              disabled={review.isPending}
              data-testid={`admin-review-${s.id}`}
              onClick={() => { const note = window.prompt("Review note (what you checked):"); if (note?.trim()) review.mutate(note.trim()); }}
            >
              Mark reviewed
            </Button>
          )}
        </div>
      </td>
    </tr>
  );
};

export default function AdminSchemesPage() {
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [selectedScheme, setSelectedScheme] = useState(null);
  const params = { status: status || undefined, category: category || undefined, page_size: 200 };
  const q = useQuery({ queryKey: ["admin", "schemes", params], queryFn: () => adminService.schemes(params), refetchInterval: 10000 });
  const dash = useQuery({ queryKey: ["admin", "dashboard"], queryFn: adminService.dashboard });

  return (
    <div data-testid="admin-schemes-page" className="space-y-5">
      <PageHeader title="Scheme monitor" description="Discovered schemes, source URLs, documents, and extraction triggers." />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          <select aria-label="Filter by status" data-testid="admin-status-filter" value={status} onChange={(e) => setStatus(e.target.value)} className="h-10 rounded-md border bg-white px-3 text-sm">
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
          </select>
          <select aria-label="Filter by category" data-testid="admin-category-filter" value={category} onChange={(e) => setCategory(e.target.value)} className="h-10 rounded-md border bg-white px-3 text-sm">
            <option value="">All categories</option>
            {(dash.data?.categories || []).map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
          </select>
        </div>
        {dash.data?.totals && (
          <p className="text-xs text-muted-foreground" data-testid="admin-schemes-summary">
            Total: <strong className="text-foreground">{dash.data.totals.total}</strong>
            {" · "}Extracted: <strong className="text-emerald-700">{dash.data.totals.extracted}</strong>
            {" · "}No portal details: <strong className="text-amber-700">{dash.data.totals.failed}</strong>
          </p>
        )}
      </div>

      {selectedScheme && <SchemeDocumentsPanel scheme={selectedScheme} onClose={() => setSelectedScheme(null)} />}

      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState title="Could not load schemes" message={normalizeError(q.error).message} onRetry={q.refetch} />}
      {q.data && q.data.total === 0 && (
        <p data-testid="admin-schemes-empty" className="rounded-lg border bg-white p-6 text-sm text-muted-foreground">
          No schemes recorded. Start a discovery run from the Discovery page.
        </p>
      )}
      {q.data && q.data.total > 0 && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="bg-slate-50 text-left text-xs text-muted-foreground">
              <tr>
                <th className="p-3">Name</th>
                <th className="p-3">Department</th>
                <th className="p-3">Source URL</th>
                <th className="p-3">Status</th>
                <th className="p-3">Last seen</th>
                <th className="p-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {q.data.items.map((s) => (
                <Row key={s.id} s={s} selected={selectedScheme?.id === s.id} onSelect={setSelectedScheme} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
