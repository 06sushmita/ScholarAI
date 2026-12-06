import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Compass, FileText, ListChecks, ShieldQuestion } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusChip } from "@/components/common/StatusChip";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime } from "@/utils/format";
import { useI18n } from "@/i18n/I18nContext";

function StatCard({ label, value, testId }) {
  return (
    <div className="rounded-lg border bg-white p-4" data-testid={testId}>
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className="tnum mt-1 text-2xl font-semibold text-foreground">{value ?? 0}</p>
    </div>
  );
}

export default function AdminOverviewPage() {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["admin", "stats"], queryFn: adminService.stats });

  if (q.isLoading) return <LoadingState label={t("common.loading")} />;
  if (q.isError) return <ErrorState title="Could not load admin stats" message={normalizeError(q.error).message} onRetry={q.refetch} />;

  const s = q.data;
  const run = s?.last_discovery_run;

  return (
    <div data-testid="admin-overview-page" className="space-y-6">
      <PageHeader title={t("admin.overviewTitle")} description="Live operational metrics from MongoDB." />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <StatCard label={t("admin.schemesDiscovered")} value={s.schemes_discovered} testId="stat-schemes-discovered" />
        <StatCard label={t("admin.documentsFetched")} value={s.documents_fetched} testId="stat-documents-fetched" />
        <StatCard label={t("admin.documentsFlagged")} value={s.documents_flagged} testId="stat-documents-flagged" />
        <StatCard label={t("admin.rulesQuarantined")} value={s.rules_by_status?.quarantined} testId="stat-rules-quarantined" />
        <StatCard label={t("admin.rulesPending")} value={s.rules_by_status?.pending_review} testId="stat-rules-pending" />
        <StatCard label={t("admin.rulesActive")} value={s.rules_by_status?.active} testId="stat-rules-active" />
      </div>

      <section className="rounded-lg border bg-white p-5" data-testid="last-discovery-card">
        <h2 className="text-base font-semibold">{t("admin.lastDiscoveryRun")}</h2>
        {!run ? (
          <p className="mt-2 text-sm text-muted-foreground">No discovery runs recorded yet.</p>
        ) : (
          <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
            <StatusChip status={run.status === "completed" ? "ACTIVE" : run.status === "running" ? "PENDING_REVIEW" : "QUARANTINED"} label={run.status} />
            <span className="tnum text-xs text-muted-foreground">{formatDateTime(run.started_at)}</span>
            {run.error && <span className="text-xs text-red-700">{run.error}</span>}
          </div>
        )}
      </section>

      <div className="grid gap-4 sm:grid-cols-3">
        <Link to="/admin/discovery" className="flex items-center gap-3 rounded-lg border bg-white p-4 hover:border-primary">
          <Compass className="h-5 w-5 text-primary" />
          <div>
            <p className="text-sm font-semibold">{t("nav.adminDiscovery")}</p>
            <p className="text-xs text-muted-foreground">Run & monitor MahaDBT discovery</p>
          </div>
        </Link>
        <Link to="/admin/schemes" className="flex items-center gap-3 rounded-lg border bg-white p-4 hover:border-primary">
          <ListChecks className="h-5 w-5 text-primary" />
          <div>
            <p className="text-sm font-semibold">{t("nav.adminSchemes")}</p>
            <p className="text-xs text-muted-foreground">Inspect schemes, documents & extraction</p>
          </div>
        </Link>
        <Link to="/admin/rules" className="flex items-center gap-3 rounded-lg border bg-white p-4 hover:border-primary">
          <ShieldQuestion className="h-5 w-5 text-primary" />
          <div>
            <p className="text-sm font-semibold">{t("nav.adminRules")}</p>
            <p className="text-xs text-muted-foreground">Review gates G1–G7 & approve rules</p>
          </div>
        </Link>
      </div>
    </div>
  );
}
