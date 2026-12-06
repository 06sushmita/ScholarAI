import { CheckCircle2 } from "lucide-react";
import { STATES } from "@/constants/testIds";

export const SuccessState = ({ title, message, testId = STATES.success }) => (
  <div role="status" data-testid={testId} className="flex items-start gap-2 rounded-md border border-green-200 bg-green-50 p-3 text-sm text-green-800">
    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
    <div>
      <p className="font-medium">{title}</p>
      {message && <p className="mt-0.5">{message}</p>}
    </div>
  </div>
);
