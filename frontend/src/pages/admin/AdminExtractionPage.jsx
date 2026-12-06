import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime, humanizeStatus } from "@/utils/format";

const RUN_TONE = { completed: "good", completed_with_errors: "warn", failed: "bad", running: "neutral" };

const Counts = ({ data }) => (
  <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-slate-200 sm:grid-cols-4 lg:grid-cols-8" data-testid="extraction-counts">
    {[["Total", data.total_schemes], ...Object.entries(data.by_status).map(([k, v]) => [humanizeStatus(k), v]), ["Needs review", data.pending_review], ["Documents", data.documents_registered]]
      .slice(0, 8).map(([k, v]) => (
        <div key={k} className="bg-white p-3"><dt className="text-xs text-muted-foreground">{k}</dt><dd className="tnum text-xl font-semibold">{v}</dd></div>
      ))}
  </dl>
);

const RunLog = ({ run }) => (
  <li className="p-4" data-testid={`discovery-run-${run.id}`}>
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <StatusBadge status={run.status} tone={RUN_TONE[run.status]} />
      <span className="font-medium">{humanizeStatus(run.trigger)} run</span>
      <span className="tnum text-xs text-muted-foreground">{formatDateTime(run.started_at)}</span>
    </div>
    {run.error && <p className="mt-2 text-sm text-red-800">{run.error}</p>}
    {run.summary && <p className="mt-1 text-xs text-muted-foreground">{Object.entries(run.summary).map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`).join(" · ")}</p>}
    {run.events?.length > 0 && (
      <details className="mt-2 text-xs"><summary className="cursor-pointer text-primary">{run.events.length} events</summary>
        <ul className="mt-2 max-h-60 space-y-1 overflow-y-auto">
          {run.events.map((e, i) => <li key={i} className="break-all"><span className="tnum text-muted-foreground">{formatDateTime(e.at)}</span> [{e.level}] {e.event}{e.error ? ` — ${e.error}` : ""}{e.url ? ` (${e.url})` : ""}</li>)}
        </ul></details>
    )}
  </li>
);

export default function AdminExtractionPage() {
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ["admin", "status"], queryFn: adminService.status, refetchInterval: 5000 });
  const logs = useQuery({ queryKey: ["admin", "logs"], queryFn: adminService.logs, refetchInterval: 5000 });
  const running = status.data?.latest_run?.status === "running";
  const run = useMutation({
    mutationFn: adminService.runDiscovery,
    onSuccess: () => { toast.success("Discovery run started"); qc.invalidateQueries({ queryKey: ["admin"] }); },
    onError: (e) => toast.error(normalizeError(e).message),
  });
  return (
    <div data-testid="admin-extraction-page" className="space-y-6">
      <PageHeader title="Extraction status" description={`Discovery of schemes and their Details pages on ${status.data?.portal || "MahaDBT 2.0"}. GR documents are never used.`}
        actions={<Button className="h-10" onClick={() => run.mutate()} disabled={run.isPending || running} data-testid="admin-run-discovery-button">
          <Play className="mr-2 h-4 w-4" aria-hidden="true" />{running ? "Run in progress…" : "Run discovery"}</Button>} />
      {status.isLoading && <LoadingState />}
      {status.isError && <ErrorState title="Could not load status" message={normalizeError(status.error).message} onRetry={status.refetch} />}
      {status.data && <Counts data={status.data} />}
      <section className="rounded-lg border bg-white">
        <h2 className="border-b p-4 text-base font-semibold">Discovery logs</h2>
        {logs.isLoading && <div className="p-4"><LoadingState /></div>}
        {logs.data?.items.length === 0 && <p className="p-4 text-sm text-muted-foreground" data-testid="discovery-logs-empty">No discovery runs yet.</p>}
        <ul className="divide-y" data-testid="discovery-logs-list">{logs.data?.items.map((r) => <RunLog key={r.id} run={r} />)}</ul>
      </section>
    </div>
  );
}
