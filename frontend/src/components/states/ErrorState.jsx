import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { STATES } from "@/constants/testIds";

export const ErrorState = ({ title = "Something went wrong", message, onRetry, testId = STATES.error, retryTestId = STATES.errorRetryButton }) => (
  <div role="alert" data-testid={testId} className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
    <div className="flex items-start gap-2">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="flex-1">
        <p className="font-medium">{title}</p>
        {message && <p className="mt-0.5 break-words">{message}</p>}
      </div>
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry} data-testid={retryTestId} className="h-8 bg-white">
          Retry
        </Button>
      )}
    </div>
  </div>
);
