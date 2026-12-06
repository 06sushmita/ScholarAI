import { Loader2 } from "lucide-react";
import { STATES } from "@/constants/testIds";

export const LoadingState = ({ label = "Loading…", testId = STATES.loading }) => (
  <div role="status" aria-live="polite" data-testid={testId} className="flex items-center gap-2 py-3 text-sm text-muted-foreground">
    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
    {label}
  </div>
);
