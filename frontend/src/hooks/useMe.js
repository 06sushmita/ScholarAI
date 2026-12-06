import { useEffect, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/services/apiClient";
import { useAppAuth } from "@/components/auth/ClerkAuthProvider";
import { useI18n } from "@/i18n/I18nContext";

const PUBLIC_KEYS = new Set(["health", "schemes", "scheme", "scheme-sources"]);

// Drops every cached private query when the signed-in user changes and syncs preferred_language.
export const AuthBridge = () => {
  const { userId, isLoaded } = useAppAuth();
  const qc = useQueryClient();
  const prevUser = useRef(undefined);
  useEffect(() => {
    if (!isLoaded) return;
    const current = userId || null;
    if (prevUser.current !== undefined && prevUser.current !== current) {
      qc.removeQueries({ predicate: (q) => !PUBLIC_KEYS.has(q.queryKey[0]) });
    }
    prevUser.current = current;
  }, [userId, isLoaded, qc]);
  return null;
};

export const useMe = () => {
  const { isSignedIn, isLoaded, userId, setLocalSession } = useAppAuth();
  const { setLang } = useI18n();
  const query = useQuery({
    queryKey: ["me", userId],
    queryFn: async () => (await apiClient.get("/auth/me")).data,
    enabled: isLoaded && !!isSignedIn,
    retry: false,
  });

  useEffect(() => {
    if (query.data?.preferred_language) {
      setLang(query.data.preferred_language, false);
    }
  }, [query.data?.preferred_language, setLang]);

  useEffect(() => {
    if (query.isError && query.error?.response?.status === 401) {
      setLocalSession(null);
    }
  }, [query.isError, query.error, setLocalSession]);

  return query;
};
