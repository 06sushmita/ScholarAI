import { Link } from "react-router-dom";
import { useServiceHealth } from "@/hooks/useServiceHealth";
import { NAV } from "@/constants/testIds";

export const ApiIndicator = () => {
  const { data, isLoading, isError } = useServiceHealth("api");
  const ok = !isError && data?.data?.status === "ok";
  const label = isLoading ? "Connecting…" : ok ? "API online" : "API offline";
  const dot = isLoading ? "bg-slate-400" : ok ? "bg-green-600" : "bg-red-600";
  return (
    <Link
      to="/status"
      data-testid={NAV.apiIndicator}
      data-state={isLoading ? "loading" : ok ? "online" : isError || !ok ? "offline" : "unknown"}
      className="flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium text-muted-foreground transition-colors duration-150 hover:bg-secondary"
    >
      <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden="true" />
      {label}
    </Link>
  );
};
