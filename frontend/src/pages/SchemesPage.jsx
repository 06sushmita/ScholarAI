import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ExtractionBadge } from "@/components/common/ExtractionBadge";
import { ProvenanceBadge } from "@/components/common/ProvenanceBadge";
import { schemeService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";

export default function SchemesPage() {
  const [q, setQ] = useState("");
  const [department, setDepartment] = useState("");
  const [category, setCategory] = useState("");
  const params = { q: q || undefined, department: department || undefined, category: category || undefined, extracted_only: true, page_size: 100 };
  const query = useQuery({ queryKey: ["schemes", params], queryFn: () => schemeService.list(params) });
  const data = query.data;
  return (
    <div data-testid="schemes-page">
      <PageHeader title="Scholarship schemes" description="Schemes discovered on MahaDBT 2.0. Each record links to the Details page it was read from." />
      <div className="mb-5 flex flex-col gap-3 sm:flex-row">
        <label className="relative flex-1">
          <span className="sr-only">Search schemes</span>
          <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" aria-hidden="true" />
          <input data-testid="schemes-search-input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by scheme name"
            className="h-10 w-full rounded-md border bg-white pl-9 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
        </label>
        <select data-testid="schemes-category-select" aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)}
          className="h-10 rounded-md border bg-white px-3 text-sm sm:w-64">
          <option value="">All categories</option>
          {(data?.categories || []).map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select data-testid="schemes-department-select" aria-label="Department" value={department} onChange={(e) => setDepartment(e.target.value)}
          className="h-10 rounded-md border bg-white px-3 text-sm sm:w-72">
          <option value="">All departments</option>
          {(data?.departments || []).map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
      </div>
      {query.isLoading && <LoadingState label="Loading schemes…" />}
      {query.isError && <ErrorState title="Could not load schemes" message={normalizeError(query.error).message} onRetry={query.refetch} />}
      {data && data.total === 0 && (
        <div data-testid="schemes-empty" className="rounded-lg border bg-white p-8 text-sm text-muted-foreground">
          {q || department || category ? "No schemes match these filters." : "No schemes have been collected yet. Discovery runs only within what MahaDBT 2.0 allows; see the admin extraction status for the latest attempt."}
        </div>
      )}
      {data?.items?.some((s) => s.data_provenance === "sample") && (
        <p className="mb-3 text-xs text-muted-foreground" data-testid="demo-data-notice">These schemes are demo data while the official MahaDBT 2.0 site can't be reached.</p>)}
      {data && data.total > 0 && (
        <ul className="divide-y rounded-lg border bg-white" data-testid="schemes-list">
          {data.items.map((s) => (
            <li key={s.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <Link to={`/schemes/${s.id}`} className="font-medium text-primary hover:underline" data-testid={`scheme-link-${s.id}`}>{s.name}</Link>
                <p className="text-xs text-muted-foreground">{s.category ? `${s.category} · ` : ""}{s.department || "Department not shown on listing"}</p>
              </div>
              <div className="flex gap-2"><ProvenanceBadge kind={s.data_provenance || "live"} /><ExtractionBadge status={s.extraction_status} /></div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
