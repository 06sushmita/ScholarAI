import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PageHeader } from "@/components/common/PageHeader";
import { ProvenanceBadge } from "@/components/common/ProvenanceBadge";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ConditionText, RuleStatus } from "@/components/rules/RuleBits";
import { ruleService } from "@/services/ruleServices";
import { normalizeError } from "@/services/apiClient";

const Sel = ({ label, value, onChange, options, testId }) => (
  <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
    {label}
    <select className="h-9 rounded-md border bg-white px-2 text-sm text-foreground" value={value} onChange={(e) => onChange(e.target.value)} data-testid={testId}>
      <option value="">All</option>
      {options.map((o) => <option key={o.value ?? o} value={o.value ?? o}>{o.label ?? String(o).replace(/_/g, " ")}</option>)}
    </select>
  </label>
);

const EMPTY = { category: "", department: "", scheme_id: "", status: "", verification_status: "", source_type: "", content_version: "", q: "" };

const SchemeActions = ({ schemeId }) => {
  const qc = useQueryClient();
  const run = (fn, label) => ({ mutationFn: () => fn(schemeId), onSuccess: (d) => { toast.success(label(d)); qc.invalidateQueries({ queryKey: ["rules"] }); },
    onError: (e) => toast.error(normalizeError(e).message) });
  const imp = useMutation(run(ruleService.importDrafts, (d) => `Imported ${d.imported} AI draft rule(s) and ran all checks`));
  const ver = useMutation(run(ruleService.verifyScheme, (d) => `Re-ran checks on ${d.verified} rule(s)`));
  const rec = useMutation(run(ruleService.reconcile, (d) => `${d.paused.length} paused, ${d.reverification_versions.length} re-verification version(s) created`));
  return (
    <div className="flex flex-wrap gap-2" data-testid="scheme-rule-actions">
      <Button size="sm" onClick={() => imp.mutate()} disabled={imp.isPending} data-testid="import-drafts-button">Import AI drafts</Button>
      <Button size="sm" variant="outline" onClick={() => ver.mutate()} disabled={ver.isPending} data-testid="verify-scheme-button">Re-run checks</Button>
      <Button size="sm" variant="outline" onClick={() => rec.mutate()} disabled={rec.isPending} data-testid="reconcile-button">Check for source changes</Button>
    </div>
  );
};

const RulesTab = ({ facets }) => {
  const qc = useQueryClient();
  const [f, setF] = useState(EMPTY);
  const [page, setPage] = useState(1);
  const set = (k) => (v) => { setF((p) => ({ ...p, [k]: v })); setPage(1); };
  const q = useQuery({ queryKey: ["rules", "list", f, page], queryFn: () => ruleService.list({ ...f, page, page_size: 50 }), placeholderData: (p) => p, refetchOnMount: "always" });
  const importAll = useMutation({
    mutationFn: () => ruleService.importAllDrafts(),
    onSuccess: (d) => {
      toast.success(`Imported ${d.imported} AI draft rule(s) across ${d.schemes_processed} scheme(s)`);
      qc.invalidateQueries({ queryKey: ["rules"] });
      qc.invalidateQueries({ queryKey: ["admin"] });
    },
    onError: (e) => toast.error(normalizeError(e).message),
  });
  const unimportedCount = facets?.unimported_draft_schemes || 0;
  const schemes = (facets?.schemes || []).filter((s) => (!f.category || s.category === f.category) && (!f.department || s.department === f.department));
  return (
    <div>
      {unimportedCount > 0 && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" data-testid="unimported-drafts-banner">
          <span>{unimportedCount} scheme(s) have extracted AI rule drafts ready to import for verification.</span>
          <Button size="sm" onClick={() => importAll.mutate()} disabled={importAll.isPending} data-testid="import-all-drafts-banner-button">
            {importAll.isPending ? "Importing…" : "Import all AI drafts"}
          </Button>
        </div>
      )}
      <div className="mb-4 grid grid-cols-2 gap-3 rounded-lg border bg-white p-4 md:grid-cols-4 xl:grid-cols-8" data-testid="rule-filters">
        <Sel label="Category" value={f.category} onChange={set("category")} options={facets?.categories || []} testId="filter-category" />
        <Sel label="Department" value={f.department} onChange={set("department")} options={facets?.departments || []} testId="filter-department" />
        <Sel label="Scheme" value={f.scheme_id} onChange={set("scheme_id")} options={schemes.map((s) => ({ value: s.id, label: s.name }))} testId="filter-scheme" />
        <Sel label="Rule status" value={f.status} onChange={set("status")} options={facets?.statuses || []} testId="filter-status" />
        <Sel label="Verification" value={f.verification_status} onChange={set("verification_status")} options={facets?.verification_statuses || []} testId="filter-verification" />
        <Sel label="Source type" value={f.source_type} onChange={set("source_type")} options={[{ value: "details_page", label: "Details page" }, { value: "pdf", label: "PDF document" }]} testId="filter-source-type" />
        <Sel label="Content version" value={f.content_version} onChange={set("content_version")} options={(facets?.content_versions || []).map((v) => ({ value: v, label: `v${v}` }))} testId="filter-content-version" />
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">Search
          <Input className="h-9" value={f.q} onChange={(e) => set("q")(e.target.value)} placeholder="Rule or scheme" data-testid="filter-search" /></label>
      </div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground" data-testid="rules-total">{q.data ? `${q.data.total} rule(s)` : ""}</p>
        <div className="flex flex-wrap gap-2">
          {!f.scheme_id && (
            <Button size="sm" variant={unimportedCount > 0 ? "default" : "outline"} onClick={() => importAll.mutate()} disabled={importAll.isPending} data-testid="import-all-drafts-button">
              {importAll.isPending ? "Importing…" : "Import all AI drafts"}
            </Button>
          )}
          {f.scheme_id && <SchemeActions schemeId={f.scheme_id} />}
          {JSON.stringify(f) !== JSON.stringify(EMPTY) && <Button size="sm" variant="ghost" onClick={() => setF(EMPTY)} data-testid="clear-filters">Clear filters</Button>}
        </div>
      </div>
      {!f.scheme_id && <p className="mb-3 text-xs text-muted-foreground">Choose a scheme to import its AI drafts, re-run checks or check for Details page changes.</p>}
      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState title="Could not load rules" message={normalizeError(q.error).message} onRetry={q.refetch} />}
      {q.data && q.data.items.length === 0 && <p className="rounded-lg border bg-white p-6 text-sm text-muted-foreground" data-testid="rules-empty">No rules match. Rules appear after AI drafts are imported for a scheme.</p>}
      {q.data && q.data.items.length > 0 && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full min-w-[980px] text-sm" data-testid="rules-table">
            <thead className="bg-slate-50 text-left text-xs text-muted-foreground"><tr>
              <th className="p-3">Rule</th><th className="p-3">Scheme</th><th className="p-3">Condition</th><th className="p-3">Source</th>
              <th className="p-3">Ver.</th><th className="p-3">Checks</th><th className="p-3">Status</th></tr></thead>
            <tbody>
              {q.data.items.map((r) => (
                <tr key={r.id} className="border-t align-top hover:bg-slate-50" data-testid={`rule-row-${r.id}`}>
                  <td className="p-3"><Link to={`/admin/rules/${r.id}`} className="font-medium text-primary hover:underline" data-testid={`rule-open-${r.id}`}>{r.rule_name || "Untitled rule"}</Link></td>
                  <td className="p-3 text-xs"><p className="font-medium">{r.scheme_snapshot?.name}</p><p className="text-muted-foreground">{r.scheme_snapshot?.category}</p>
                    {r.data_provenance === "sample" && <span className="mt-1 inline-block"><ProvenanceBadge kind="sample" /></span>}</td>
                  <td className="p-3"><ConditionText c={r.condition} /></td>
                  <td className="p-3 text-xs">{r.evidence?.source_type === "pdf" ? `PDF p.${r.evidence.page_number ?? "?"}` : `Details v${r.evidence?.source_content_version ?? "?"}`}</td>
                  <td className="tnum p-3 text-xs">v{r.version}</td>
                  <td className="tnum p-3 text-xs" data-testid={`rule-gates-${r.id}`}>
                    {r.gate_summary ? `${r.gate_summary.pass}/6 pass${r.gate_summary.fail ? ` · ${r.gate_summary.fail} fail` : ""}${r.gate_summary.review ? ` · ${r.gate_summary.review} review` : ""}${r.gate_summary.conflict ? " · conflict" : ""}` : "not run"}
                    {(r.gates || []).filter((g) => g.result === "fail").map((g) => (
                      <span key={g.gate} className="mt-1 block font-medium text-red-700" data-testid={`rule-failing-gate-${r.id}`}>
                        Failing gate: G{g.gate}
                      </span>
                    ))}
                  </td>
                  <td className="p-3"><RuleStatus status={r.status} testId={`rule-status-${r.id}`} />{r.paused_reason && <p className="mt-1 text-xs text-amber-800">paused: {r.paused_reason.replace(/_/g, " ")}</p>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {q.data && q.data.total > 50 && (
        <div className="mt-3 flex justify-end gap-2">
          <Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)} data-testid="rules-prev">Previous</Button>
          <Button size="sm" variant="outline" disabled={page * 50 >= q.data.total} onClick={() => setPage(page + 1)} data-testid="rules-next">Next</Button>
        </div>
      )}
    </div>
  );
};

const ConflictCard = ({ c }) => {
  const qc = useQueryClient();
  const [note, setNote] = useState("");
  const m = useMutation({ mutationFn: (body) => ruleService.resolveConflict(c.id, { ...body, note }),
    onSuccess: () => { toast.success("Conflict resolved"); qc.invalidateQueries({ queryKey: ["rules"] }); },
    onError: (e) => toast.error(normalizeError(e).message) });
  return (
    <div className="rounded-lg border bg-white p-4" data-testid={`conflict-${c.id}`}>
      <p className="text-sm font-medium">{c.rules?.[0]?.scheme_snapshot?.name} · <span className="text-red-700">{c.kind?.replace(/_/g, " ")}</span></p>
      <p className="text-xs text-muted-foreground">Attribute {c.attribute} · sources: {c.source_types?.join(" vs ")} · {c.status}</p>
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        {(c.rules || []).map((r) => (
          <div key={r.id} className="rounded-md border-l-4 border-red-300 bg-slate-50 p-3">
            <Link to={`/admin/rules/${r.id}`} className="text-sm font-medium text-primary hover:underline">{r.rule_name} (v{r.version})</Link>
            <div><ConditionText c={r.condition} /></div>
            <blockquote className="mt-1 text-xs italic">“{r.evidence?.quotation}”</blockquote>
            <p className="mt-1 text-xs text-muted-foreground">{r.evidence?.source_type === "pdf" ? `PDF page ${r.evidence.page_number}` : `Details: ${r.evidence?.section_heading} (v${r.evidence?.source_content_version})`}</p>
            {c.status === "open" && <Button size="sm" variant="outline" className="mt-2" disabled={note.trim().length < 10 || m.isPending}
              onClick={() => m.mutate({ action: "keep_one", keep_rule_id: r.id })} data-testid={`conflict-keep-${r.id}`}>Keep this, reject the other</Button>}
          </div>
        ))}
      </div>
      {c.status === "open" && (
        <div className="mt-3 flex flex-col gap-2 md:flex-row md:items-end">
          <Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Reason (at least 10 characters). Both sources stay on record." className="min-h-[60px]" data-testid={`conflict-note-${c.id}`} />
          <Button size="sm" variant="secondary" disabled={note.trim().length < 10 || m.isPending} onClick={() => m.mutate({ action: "dismiss" })} data-testid={`conflict-dismiss-${c.id}`}>Not a conflict</Button>
        </div>
      )}
      {c.resolution?.note && <p className="mt-2 text-xs text-muted-foreground">Resolution: {c.resolution.action || c.resolution.reason} — {c.resolution.note}</p>}
    </div>
  );
};

const ConflictsTab = () => {
  const [status, setStatus] = useState("open");
  const q = useQuery({ queryKey: ["rules", "conflicts", status], queryFn: () => ruleService.conflicts(status) });
  return (
    <div>
      <div className="mb-3 w-48"><Sel label="Conflict status" value={status} onChange={(v) => setStatus(v || "all")} options={["open", "resolved", "dismissed", "stale"]} testId="conflict-status-filter" /></div>
      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState title="Could not load conflicts" message={normalizeError(q.error).message} onRetry={q.refetch} />}
      {q.data?.items?.length === 0 && <p className="rounded-lg border bg-white p-6 text-sm text-muted-foreground" data-testid="conflicts-empty">No conflicts with this status.</p>}
      <div className="space-y-3">{(q.data?.items || []).map((c) => <ConflictCard key={c.id} c={c} />)}</div>
    </div>
  );
};

const Summary = ({ facets }) => {
  const cats = Object.entries(facets?.by_category || {});
  const cols = ["VERIFIED", "NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED", "REJECTED", "ADMIN_APPROVED", "ACTIVE", "INACTIVE", "SUPERSEDED"];
  return (
    <div className="mb-6 space-y-4" data-testid="rules-summary">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-8">
        {cols.map((s) => {
          const val = s === "ADMIN_APPROVED"
            ? (facets?.human_approved ?? facets?.by_status?.[s] ?? 0)
            : (facets?.by_status?.[s] ?? 0);
          return (
            <div key={s} className="rounded-lg border bg-white p-3" data-testid={`summary-${s}`}>
              <p className="text-xs text-muted-foreground">{s.replace(/_/g, " ").toLowerCase()}</p>
              <p className="tnum text-2xl font-semibold">{val}</p>
              {s === "ADMIN_APPROVED" && (
                <p className="mt-0.5 text-[11px] text-muted-foreground">
                  {facets?.by_status?.ADMIN_APPROVED ?? 0} awaiting activation
                </p>
              )}
            </div>
          );
        })}
      </div>
      {cats.length > 0 && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full min-w-[720px] text-xs" data-testid="category-matrix">
            <thead className="bg-slate-50 text-left text-muted-foreground"><tr><th className="p-2">Category (current versions)</th>{cols.map((c) => <th key={c} className="p-2 text-right">{c.replace(/_/g, " ").toLowerCase()}</th>)}</tr></thead>
            <tbody>{cats.map(([cat, row]) => (
              <tr key={cat} className="border-t"><td className="p-2 font-medium">{cat}</td>{cols.map((c) => (
                <td key={c} className="tnum p-2 text-right">
                  {c === "ADMIN_APPROVED" ? (facets?.human_approved_by_category?.[cat] ?? row[c] ?? 0) : (row[c] || 0)}
                </td>
              ))}</tr>))}</tbody>
          </table>
        </div>
      )}
    </div>
  );
};

export default function AdminRulesPage() {
  const facets = useQuery({ queryKey: ["rules", "facets"], queryFn: ruleService.facets, refetchOnMount: "always" });
  return (
    <div data-testid="admin-rules-page">
      <PageHeader title="Rule verification" description="Every AI-drafted rule must pass six automatic checks and an administrator's approval before it can be activated. Only active rules are used for eligibility." />
      {facets.isError && <ErrorState title="Could not load" message={normalizeError(facets.error).message} onRetry={facets.refetch} />}
      <Summary facets={facets.data} />
      <Tabs defaultValue="rules">
        <TabsList className="mb-4">
          <TabsTrigger value="rules" data-testid="tab-rules">Rules</TabsTrigger>
          <TabsTrigger value="conflicts" data-testid="tab-conflicts">Conflicts {facets.data?.open_conflicts ? `(${facets.data.open_conflicts})` : ""}</TabsTrigger>
        </TabsList>
        <TabsContent value="rules"><RulesTab facets={facets.data} /></TabsContent>
        <TabsContent value="conflicts"><ConflictsTab /></TabsContent>
      </Tabs>
    </div>
  );
}
