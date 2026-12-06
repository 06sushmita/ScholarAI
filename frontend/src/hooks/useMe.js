import { useEffect, useRef } from "react";
import { useAuth } from "@clerk/react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, setAuthTokenGetter } from "@/services/apiClient";

const PUBLIC_KEYS = new Set(["health", "schemes", "scheme", "scheme-sources"]);

// Attaches the session token to API calls and drops every cached private query when the signed-in user changes.
export const AuthBridge = () => {
  const { getToken, isSignedIn, userId, isLoaded } = useAuth();
  const qc = useQueryClient();
  const prevUser = useRef(undefined);
  useEffect(() => {
    if (!isLoaded) return;
    setAuthTokenGetter(isSignedIn ? getToken : null);
    const current = userId || null;
    if (prevUser.current !== undefined && prevUser.current !== current) {
      qc.removeQueries({ predicate: (q) => !PUBLIC_KEYS.has(q.queryKey[0]) });
    }
    prevUser.current = current;
  }, [getToken, isSignedIn, userId, isLoaded, qc]);
  return null;
};

export const useMe = () => {
  const { isSignedIn, isLoaded, userId } = useAuth();
  return useQuery({
    queryKey: ["me", userId],
    queryFn: async () => (await apiClient.get("/auth/me")).data,
    enabled: isLoaded && !!isSignedIn,
    retry: 1,
  });
};
