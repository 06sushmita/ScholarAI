import { isHealthy } from "@/services/healthService";
import { formatMs } from "@/utils/format";
import { StatusBadge } from "@/components/common/StatusBadge";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";

const toneFor = (status) => (isHealthy(status) ? "good" : status === "not_configured" ? "warn" : "bad");

export const ServiceHealthCard = ({ title, endpoint, query, testId, details, children }) => {
  const { data: rawData, isFetching, isError, error, refetch } = query;
  const data = isError ? undefined : rawData;
  const status = data?.data?.status;
  return (
    <section data-testid={testId} aria-busy={isFetching} className="flex flex-col rounded-lg border bg-white p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          <code className="mt-1 block text-xs text-muted-foreground">GET {endpoint}</code>
        </div>
        {status && !isFetching && <StatusBadge status={status} tone={toneFor(status)} testId={`${testId}-status`} />}
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-3 border-t pt-4 text-sm">
        <div>
          <dt className="text-xs text-muted-foreground">HTTP status</dt>
          <dd className="tnum font-medium" data-testid={`${testId}-http`}>{data?.httpStatus ?? error?.httpStatus ?? "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Round trip</dt>
          <dd className="tnum font-medium" data-testid={`${testId}-latency`}>{formatMs(data?.roundTripMs)}</dd>
        </div>
        {details?.(data?.data)}
      </dl>
      <div className="mt-4 space-y-3">
        {isFetching && <LoadingState label="Checking…" testId={`${testId}-loading`} />}
        {!isFetching && isError && (
          <ErrorState title="Backend not reachable" message={error?.message} onRetry={refetch} testId={`${testId}-error`} retryTestId={`${testId}-retry`} />
        )}
        {!isFetching && data?.data?.error && (
          <ErrorState title="Service reported a problem" message={data.data.error} onRetry={refetch} testId={`${testId}-error`} retryTestId={`${testId}-retry`} />
        )}
        {children}
      </div>
    </section>
  );
};
