import { useEffect } from "react";
import { useAuth } from "@clerk/react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, setAuthTokenGetter } from "@/services/apiClient";

// Lets the shared axios client attach the current session token to every request.
export const AuthBridge = () => {
  const { getToken, isSignedIn } = useAuth();
  const qc = useQueryClient();
  useEffect(() => {
    setAuthTokenGetter(isSignedIn ? getToken : null);
    qc.invalidateQueries({ queryKey: ["me"] });
  }, [getToken, isSignedIn, qc]);
  return null;
};

export const useMe = () => {
  const { isSignedIn, isLoaded } = useAuth();
  return useQuery({
    queryKey: ["me", isSignedIn],
    queryFn: async () => (await apiClient.get("/auth/me")).data,
    enabled: isLoaded && !!isSignedIn,
    retry: 1,
  });
};
