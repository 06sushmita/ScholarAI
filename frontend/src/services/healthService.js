import { apiClient, normalizeError } from "@/services/apiClient";

const HEALTHY = ["ok", "connected", "configured", "operational"];

// Health endpoints return a status body even on 503, so a 503 is a reported state, not a transport failure.
const probe = async (path, params, config) => {
  const start = performance.now();
  try {
    const res = await apiClient.get(path, { params, ...config });
    return { reachable: true, httpStatus: res.status, data: res.data, roundTripMs: performance.now() - start };
  } catch (err) {
    const n = normalizeError(err);
    if (n.data && n.data.status) {
      return { reachable: true, httpStatus: n.httpStatus, data: n.data, roundTripMs: performance.now() - start };
    }
    throw Object.assign(new Error(n.message), { httpStatus: n.httpStatus });
  }
};

export const isHealthy = (status) => HEALTHY.includes(status);

export const healthService = {
  api: () => probe("/health"),
  database: () => probe("/health/database"),
  llm: (live = false) => probe("/health/llm", live ? { live: true } : undefined, live ? { timeout: 90000 } : undefined),
};
