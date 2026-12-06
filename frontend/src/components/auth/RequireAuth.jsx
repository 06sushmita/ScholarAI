import { Navigate } from "react-router-dom";
import { useAppAuth } from "@/components/auth/ClerkAuthProvider";
import { useMe } from "@/hooks/useMe";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { normalizeError } from "@/services/apiClient";

export const RequireAuth = ({ role, children }) => {
  const { isLoaded, isSignedIn } = useAppAuth();
  const me = useMe();

  if (!isLoaded) return <LoadingState label="Checking your session…" />;
  if (!isSignedIn) return <Navigate to="/login" replace />;
  if (me.isLoading) return <LoadingState label="Checking your access…" />;
  if (me.isError) {
    return <ErrorState title="Could not load your account" message={normalizeError(me.error).message} onRetry={me.refetch} />;
  }
  if (role && me.data?.role !== role) {
    return (
      <ErrorState
        title="Not allowed"
        message={`This page is only for ${role} accounts.`}
        testId="access-denied"
      />
    );
  }
  return children;
};
