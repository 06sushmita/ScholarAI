import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, FileText } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ExtractionBadge } from "@/components/common/ExtractionBadge";
import { schemeService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime, humanizeStatus } from "@/utils/format";
import { EligibilityCheck } from "@/components/eligibility/EligibilityCheck";

const Sources = ({ id }) => {
  const q = useQuery({ queryKey: ["scheme-sources", id], queryFn: () => schemeService.sources(id) });
  if (q.isLoading) return <LoadingState label="Loading source history…" />;
  if (q.isError) return <ErrorState title="Could not load sources" message={normalizeError(q.error).message} onRetry={q.refetch} />;
  return (
    <ul className="divide-y text-sm" data-testid="scheme-sources-list">
      {q.data.source_records.map((r) => (
        <li key={r.id} className="grid gap-1 py-2 md:grid-cols-[180px_120px_1fr]">
          <span className="tnum">{formatDateTime(r.retrieved_at)}</span>
          <span>{humanizeStatus(r.status)}{r.http_status ? ` · ${r.http_status}` : ""}</span>
          <span className="break-all text-muted-foreground">{r.final_url || r.url}{r.error ? ` — ${r.error}` : ""}</span>
        </li>
      ))}
    </ul>
  );
};

export default function SchemeDetailPage() {
  const { schemeId } = useParams();
  const q = useQuery({ queryKey: ["scheme", schemeId], queryFn: () => schemeService.get(schemeId), retry: false });
  if (q.isLoading) return <LoadingState label="Loading scheme…" />;
  if (q.isError) return <ErrorState title="Scheme not available" message={normalizeError(q.error).message} />;
  const { scheme, content, documents } = q.data;
  return (
    <div data-testid="scheme-detail-page" className="space-y-6">
      <Link to="/schemes" className="text-sm text-primary hover:underline" data-testid="scheme-back-link">← All schemes</Link>
      <PageHeader title={scheme.name} description={[scheme.category, scheme.department || "Department not shown on listing"].filter(Boolean).join(" · ")} actions={<ExtractionBadge status={scheme.extraction_status} testId="scheme-status" />} />
      <section className="rounded-lg border bg-white p-5 text-sm">
        <h2 className="text-base font-semibold">Source</h2>
        {scheme.details_url ? (
          <a href={scheme.details_url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 break-all text-primary hover:underline" data-testid="scheme-details-url">
            {scheme.details_url}<ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        ) : <p className="mt-2 text-muted-foreground">No Details link could be resolved for this scheme.</p>}
        {content && <p className="mt-2 text-xs text-muted-foreground">Content version {content.version}, extracted {formatDateTime(content.extracted_at)}</p>}
        {scheme.failure_reason && <p className="mt-2 text-red-800" data-testid="scheme-failure-reason">Last attempt failed: {scheme.failure_reason}</p>}
      </section>
      <EligibilityCheck schemeId={schemeId} category={scheme.category} />
      <section className="rounded-lg border bg-white p-5" data-testid="scheme-content">
        <h2 className="text-base font-semibold">Details page content (original text)</h2>
        {!content && <p className="mt-2 text-sm text-muted-foreground">No content has been extracted from the Details page yet.</p>}
        {content?.sections.map((s, i) => (
          <div key={i} className="mt-4">
            {s.heading && <h3 className="text-sm font-semibold">{s.heading}</h3>}
            <p className="mt-1 whitespace-pre-line text-sm leading-relaxed text-muted-foreground">{s.text}</p>
          </div>
        ))}
      </section>
      <section className="rounded-lg border bg-white p-5">
        <h2 className="text-base font-semibold">Linked documents</h2>
        {documents.length === 0 ? <p className="mt-2 text-sm text-muted-foreground">None found on the Details page.</p> : (
          <ul className="mt-3 space-y-2 text-sm" data-testid="scheme-documents-list">
            {documents.map((d) => (
              <li key={d.id} className="flex items-start gap-2"><FileText className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <a href={d.url} target="_blank" rel="noopener noreferrer" className="break-all text-primary hover:underline">{d.title || d.url}</a>
                <span className="text-xs text-muted-foreground">{d.document_type.toUpperCase()} · {humanizeStatus(d.retrieval_status)}</span></li>
            ))}
          </ul>
        )}
      </section>
      <section className="rounded-lg border bg-white p-5"><h2 className="mb-2 text-base font-semibold">Retrieval history</h2><Sources id={schemeId} /></section>
    </div>
  );
}
