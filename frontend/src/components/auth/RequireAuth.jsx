import { Navigate } from "react-router-dom";
import { Show } from "@clerk/react";
import { useMe } from "@/hooks/useMe";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { normalizeError } from "@/services/apiClient";

const RoleGate = ({ role, children }) => {
  const me = useMe();
  if (me.isLoading) return <LoadingState label="Checking your access…" />;
  if (me.isError) return <ErrorState title="Could not load your account" message={normalizeError(me.error).message} onRetry={me.refetch} />;
  if (role && me.data?.role !== role) {
    return <ErrorState title="Not allowed" message={`This page is only for ${role} accounts.`} testId="access-denied" />;
  }
  return children;
};

export const RequireAuth = ({ role, children }) => (
  <>
    <Show when="signed-in"><RoleGate role={role}>{children}</RoleGate></Show>
    <Show when="signed-out"><Navigate to="/sign-in" replace /></Show>
  </>
);
