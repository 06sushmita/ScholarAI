import { RefreshCw, Zap } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { STATUS } from "@/constants/testIds";
import { useServiceHealth } from "@/hooks/useServiceHealth";
import { isHealthy } from "@/services/healthService";
import { formatDateTime, formatMs, formatUptime } from "@/utils/format";
import { PageHeader } from "@/components/common/PageHeader";
import { ServiceHealthCard } from "@/components/status/ServiceHealthCard";
import { SuccessState } from "@/components/states/SuccessState";

const Item = ({ label, value, testId }) => (
  <div>
    <dt className="text-xs text-muted-foreground">{label}</dt>
    <dd className="tnum break-words font-medium" data-testid={testId}>{value ?? "—"}</dd>
  </div>
);

const LlmCard = () => {
  const [live, setLive] = useState(false);
  const query = useServiceHealth("llm", { live });
  const check = query.isError ? undefined : query.data?.data?.live_check;
  return (
    <ServiceHealthCard
      title="AI extraction service"
      endpoint={live ? "/api/health/llm?live=true" : "/api/health/llm"}
      query={query}
      testId={STATUS.llmCard}
      details={(d) => (
        <>
          <Item label="Provider" value={d?.provider} testId={`${STATUS.llmCard}-provider`} />
          <Item label="Model" value={d?.model} testId={`${STATUS.llmCard}-model`} />
          {check && <Item label="Live call time" value={`${formatMs(check.latency_ms)}${check.cached ? " (cached)" : ""}`} testId={`${STATUS.llmCard}-live-latency`} />}
        </>
      )}
    >
      {check?.ok && !query.isFetching && <SuccessState title="Live check passed" message="A minimal test request was answered correctly." testId={`${STATUS.llmCard}-live-success`} />}
      <Button variant="outline" size="sm" className="h-9" disabled={query.isFetching}
        onClick={() => (live ? query.refetch() : setLive(true))} data-testid={STATUS.llmLiveCheckButton}>
        <Zap className="mr-2 h-4 w-4" aria-hidden="true" />Run live AI check
      </Button>
      <p className="text-xs text-muted-foreground">The default check only confirms configuration. A live check makes one small real request and is cached for 5 minutes.</p>
    </ServiceHealthCard>
  );
};

export default function SystemStatusPage() {
  const qc = useQueryClient();
  const api = useServiceHealth("api");
  const db = useServiceHealth("database");
  const states = [api, db].map((q) => (q.isError ? "error" : q.data?.data?.status));
  const fetching = api.isFetching || db.isFetching;
  const allGood = !fetching && states.every(isHealthy);
  return (
    <div data-testid={STATUS.page}>
      <PageHeader
        title="System status"
        description="Live checks of the backend API, the database and the AI extraction service. No secrets are ever shown here."
        actions={
          <Button onClick={() => qc.invalidateQueries({ queryKey: ["health"], predicate: (q) => q.queryKey[2] !== true })} disabled={fetching} className="h-10" data-testid={STATUS.runDiagnosticsButton}>
            <RefreshCw className={`mr-2 h-4 w-4 ${fetching ? "animate-spin" : ""}`} aria-hidden="true" />Run diagnostics
          </Button>
        }
      />
      <p data-testid={STATUS.summary} data-state={fetching ? "checking" : allGood ? "healthy" : "degraded"} className="mb-6 text-sm font-medium">
        {fetching ? "Checking services…" : allGood ? "Core services are operational." : "One or more core services need attention."}
      </p>
      <div className="grid gap-4 lg:grid-cols-3">
        <ServiceHealthCard title="Backend API" endpoint="/api/health" query={api} testId={STATUS.apiCard}
          details={(d) => (<><Item label="Version" value={d?.version} testId={`${STATUS.apiCard}-version`} /><Item label="Uptime" value={formatUptime(d?.uptime_seconds)} /><Item label="Server time" value={formatDateTime(d?.timestamp)} /></>)} />
        <ServiceHealthCard title="Database" endpoint="/api/health/database" query={db} testId={STATUS.databaseCard}
          details={(d) => (<><Item label="Server ping" value={formatMs(d?.latency_ms)} testId={`${STATUS.databaseCard}-ping`} /><Item label="Checked at" value={formatDateTime(d?.timestamp)} /></>)} />
        <LlmCard />
      </div>
    </div>
  );
}
