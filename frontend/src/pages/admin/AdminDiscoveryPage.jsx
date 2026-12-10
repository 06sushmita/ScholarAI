import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusChip } from "@/components/common/StatusChip";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime } from "@/utils/format";
import { useI18n } from "@/i18n/I18nContext";

export default function AdminDiscoveryPage() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [maxPages, setMaxPages] = useState("20");
  const [seedText, setSeedText] = useState("https://mahadbt2.maharashtra.gov.in/");
  const [failuresOnly, setFailuresOnly] = useState(false);

  const logsQuery = useQuery({
    queryKey: ["admin", "discovery-logs"],
    queryFn: adminService.logs,
    refetchInterval: (q) => (q.state.data?.items?.[0]?.status === "running" ? 2500 : false),
  });

  const latest = logsQuery.data?.items?.[0];
  const running = latest?.status === "running";

  const runMutation = useMutation({
    mutationFn: () => {
      const seeds = seedText
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      const parsedPages = Number(maxPages);
      return adminService.runDiscovery({
        max_pages: Number.isFinite(parsedPages) && parsedPages > 0 ? parsedPages : undefined,
        seed_urls: seeds.length > 0 ? seeds : undefined,
      });
    },
    onSuccess: () => {
      toast.success("Discovery run started");
      qc.invalidateQueries({ queryKey: ["admin", "discovery-logs"] });
    },
    onError: (err) => toast.error(normalizeError(err).message),
  });

  const events = (logsQuery.data?.items || []).flatMap((run) =>
    (run.events || []).map((ev) => {
      const eventError = ev.error || (Array.isArray(ev.notes) ? ev.notes.join(", ") : "");
      const eventStatus =
        ev.level === "error" || ev.error
          ? "failed"
          : ev.level === "warning"
            ? "warning"
            : ev.status || "completed";
      return {
        url: ev.url || ev.scheme || ev.category || ev.scheme_id || "—",
        action: ev.event || run.trigger || "crawl",
        status: eventStatus,
        error: eventError,
        at: ev.at || run.started_at,
      };
    })
  );
  const filteredEvents = failuresOnly
    ? events.filter((e) => e.status === "failed" || e.status === "warning" || Boolean(e.error))
    : events;
  const wasBlocked =
    latest &&
    (latest.status === "blocked" ||
      String(latest.error || "").toLowerCase().includes("block") ||
      (latest.summary?.blocked ?? 0) > 0);

  return (
    <div data-testid="admin-discovery-page" className="space-y-6">
      <PageHeader
        title={t("admin.discoveryTitle")}
        description="Trigger MahaDBT 2.0 discovery, configure operator seed URLs, and inspect crawl logs."
        actions={
          <Button
            onClick={() => runMutation.mutate()}
            disabled={runMutation.isPending || running}
            data-testid="run-discovery-button"
            className="h-10"
          >
            <Play className="mr-2 h-4 w-4" aria-hidden="true" />
            {running ? t("admin.running") : t("admin.runDiscovery")}
          </Button>
        }
      />

      <div className="grid gap-4 rounded-lg border bg-white p-5 sm:grid-cols-[180px_1fr]">
        <label className="block text-sm font-medium">
          {t("admin.maxPages")}
          <input
            type="number"
            min={1}
            max={500}
            value={maxPages}
            onChange={(e) => setMaxPages(e.target.value)}
            data-testid="discovery-max-pages-input"
            className="mt-1.5 h-10 w-full rounded-md border bg-white px-3 text-sm"
          />
        </label>

        <label className="block text-sm font-medium">
          {t("admin.seedUrls")}
          <textarea
            rows={2}
            value={seedText}
            onChange={(e) => setSeedText(e.target.value)}
            placeholder="https://mahadbt2.maharashtra.gov.in/..."
            data-testid="discovery-seed-urls-input"
            className="mt-1.5 w-full rounded-md border bg-white p-2.5 text-sm"
          />
        </label>
      </div>

      {wasBlocked && (
        <div role="alert" data-testid="discovery-blocked-banner" className="flex items-center gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{t("admin.blockedNotice")} (blocked)</span>
        </div>
      )}

      {latest && (
        <section className="rounded-lg border bg-white p-4 text-sm" data-testid="discovery-summary-card">
          <div className="flex flex-wrap items-center gap-3">
            <StatusChip
              status={
                latest.status === "completed"
                  ? "ACTIVE"
                  : latest.status === "running"
                    ? "PENDING_REVIEW"
                    : latest.status === "completed_with_errors"
                      ? "NEEDS_MORE_INFORMATION"
                      : "REJECTED"
              }
              label={latest.status}
            />
            <span className="tnum text-xs text-muted-foreground">{formatDateTime(latest.started_at)}</span>
            {latest.summary && (
              <span className="text-xs text-slate-700">
                {Object.entries(latest.summary)
                  .map(([k, v]) => `${k.replace(/_/g, " ")}: ${v}`)
                  .join(" · ")}
              </span>
            )}
          </div>
          {latest.error && <p className="mt-2 text-xs text-red-700">{latest.error}</p>}
        </section>
      )}

      <section className="rounded-lg border bg-white">
        <div className="flex items-center justify-between border-b p-4">
          <h2 className="text-base font-semibold">Discovery log</h2>
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={failuresOnly}
              onChange={(e) => setFailuresOnly(e.target.checked)}
              data-testid="discovery-failures-only-checkbox"
              className="h-4 w-4 rounded border-slate-300"
            />
            {t("admin.failuresOnly")}
          </label>
        </div>

        {logsQuery.isLoading && <div className="p-4"><LoadingState /></div>}
        {logsQuery.isError && (
          <div className="p-4">
            <ErrorState title="Could not load discovery logs" message={normalizeError(logsQuery.error).message} onRetry={logsQuery.refetch} />
          </div>
        )}
        {logsQuery.data && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm" data-testid="discovery-log-table">
              <thead className="border-b bg-slate-50 text-xs text-muted-foreground">
                <tr>
                  <th className="p-3 font-medium">URL</th>
                  <th className="p-3 font-medium">Action</th>
                  <th className="p-3 font-medium">Status</th>
                  <th className="p-3 font-medium">Error</th>
                  <th className="p-3 font-medium">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {filteredEvents.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="p-6 text-center text-sm text-muted-foreground">
                      No matching log entries.
                    </td>
                  </tr>
                ) : (
                  filteredEvents.slice(0, 500).map((row, idx) => (
                    <tr key={idx}>
                      <td className="max-w-[260px] break-all p-3 text-xs">{row.url}</td>
                      <td className="p-3 text-xs">{row.action}</td>
                      <td className="p-3 text-xs">
                        <span
                          className={
                            row.status === "failed"
                              ? "font-medium text-red-700"
                              : row.status === "warning"
                                ? "font-medium text-amber-700"
                                : "text-emerald-700"
                          }
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="p-3 text-xs text-red-700">{row.error || "—"}</td>
                      <td className="tnum whitespace-nowrap p-3 text-xs text-muted-foreground">{formatDateTime(row.at)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
