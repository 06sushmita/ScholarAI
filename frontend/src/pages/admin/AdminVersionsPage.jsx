import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { useI18n } from "@/i18n/I18nContext";

function conditionSummary(c) {
  if (!c) return "—";
  return `${c.attribute} ${c.operator} ${c.value ?? ""} ${c.unit || ""}`.trim();
}

export default function AdminVersionsPage() {
  const { schemeId } = useParams();
  const { t } = useI18n();
  const q = useQuery({
    queryKey: ["admin", "rule-versions", schemeId],
    queryFn: () => adminService.ruleVersions(schemeId),
  });

  const versions = useMemo(() => q.data?.versions || [], [q.data?.versions]);
  const [vA, setVA] = useState("");
  const [vB, setVB] = useState("");

  useEffect(() => {
    if (versions.length >= 2) {
      setVA(String(versions[0]));
      setVB(String(versions[versions.length - 1]));
    } else if (versions.length === 1) {
      setVA(String(versions[0]));
      setVB(String(versions[0]));
    }
  }, [versions]);

  if (q.isLoading) return <LoadingState label={t("common.loading")} />;
  if (q.isError) return <ErrorState title="Could not load versions" message={normalizeError(q.error).message} onRetry={q.refetch} />;

  const rules = q.data?.rules || [];
  const mapA = Object.fromEntries(rules.filter((r) => String(r.version) === vA).map((r) => [r.rule_key, r]));
  const mapB = Object.fromEntries(rules.filter((r) => String(r.version) === vB).map((r) => [r.rule_key, r]));
  const allKeys = Array.from(new Set([...Object.keys(mapA), ...Object.keys(mapB)])).sort();

  const added = allKeys.filter((k) => !mapA[k] && mapB[k]);
  const removed = allKeys.filter((k) => mapA[k] && !mapB[k]);
  const changed = allKeys.filter((k) => mapA[k] && mapB[k] && JSON.stringify(mapA[k].condition) !== JSON.stringify(mapB[k].condition));

  return (
    <div data-testid="admin-versions-page" className="space-y-6">
      <Link to="/admin/schemes" className="text-sm text-primary hover:underline">← Back to schemes</Link>
      <PageHeader title={t("admin.versionsTitle")} description={q.data?.scheme?.name || schemeId} />

      <div className="flex flex-wrap gap-4 rounded-lg border bg-white p-4">
        <label className="text-sm font-medium">
          Base version
          <select value={vA} onChange={(e) => setVA(e.target.value)} data-testid="version-a-select" className="ml-2 h-9 rounded-md border bg-white px-2 text-sm">
            {versions.map((v) => <option key={v} value={String(v)}>v{v}</option>)}
          </select>
        </label>
        <label className="text-sm font-medium">
          Compare version
          <select value={vB} onChange={(e) => setVB(e.target.value)} data-testid="version-b-select" className="ml-2 h-9 rounded-md border bg-white px-2 text-sm">
            {versions.map((v) => <option key={v} value={String(v)}>v{v}</option>)}
          </select>
        </label>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="rounded-lg border bg-white p-4" data-testid="versions-added">
          <h2 className="text-sm font-semibold text-emerald-900">Added ({added.length})</h2>
          <ul className="mt-2 space-y-2 text-xs">
            {added.map((k) => <li key={k} className="rounded border border-emerald-200 bg-emerald-50 p-2">{conditionSummary(mapB[k].condition)}</li>)}
          </ul>
        </section>

        <section className="rounded-lg border bg-white p-4" data-testid="versions-removed">
          <h2 className="text-sm font-semibold text-red-900">Removed ({removed.length})</h2>
          <ul className="mt-2 space-y-2 text-xs">
            {removed.map((k) => <li key={k} className="rounded border border-red-200 bg-red-50 p-2">{conditionSummary(mapA[k].condition)}</li>)}
          </ul>
        </section>

        <section className="rounded-lg border bg-white p-4" data-testid="versions-changed">
          <h2 className="text-sm font-semibold text-amber-900">Changed ({changed.length})</h2>
          <ul className="mt-2 space-y-2 text-xs">
            {changed.map((k) => (
              <li key={k} className="rounded border border-amber-200 bg-amber-50 p-2">
                <p className="text-red-800 line-through">v{vA}: {conditionSummary(mapA[k].condition)}</p>
                <p className="mt-1 text-emerald-900">v{vB}: {conditionSummary(mapB[k].condition)}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
