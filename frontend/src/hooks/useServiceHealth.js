import { useQuery } from "@tanstack/react-query";
import { healthService } from "@/services/healthService";

export const useServiceHealth = (service, { live = false, enabled = true } = {}) =>
  useQuery({
    queryKey: ["health", service, live],
    queryFn: () => healthService[service](live),
    enabled,
    retry: false,
    staleTime: 0,
  });
