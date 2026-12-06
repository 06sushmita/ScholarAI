import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { FileText, RotateCw, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";

const ACTIONS = [
  { key: "process", label: "Process content", icon: FileText, fn: adminService.processContent, ok: "Content processing started" },
  { key: "retry", label: "Retry failed", icon: RotateCw, fn: adminService.retryProcessing, ok: "Retry of failed documents started" },
  { key: "extract", label: "Draft rules", icon: Sparkles, fn: adminService.extractRules, ok: "Rule drafting started" },
];

const ActionButton = ({ schemeId, a, disabled }) => {
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () => a.fn(schemeId),
    onSuccess: () => { toast.success(a.ok); qc.invalidateQueries({ queryKey: ["admin"] }); },
    onError: (e) => toast.error(normalizeError(e).message),
  });
  const Icon = a.icon;
  return (
    <Button size="sm" variant={a.key === "extract" ? "default" : "outline"} className="h-8" disabled={disabled || m.isPending}
      onClick={() => m.mutate()} data-testid={`processing-${a.key}-${schemeId}`}>
      <Icon className="mr-1 h-3.5 w-3.5" aria-hidden="true" />{a.label}
    </Button>
  );
};

export const ProcessingActions = ({ schemeId, busy }) => (
  <div className="flex flex-wrap gap-2">
    {ACTIONS.map((a) => <ActionButton key={a.key} schemeId={schemeId} a={a} disabled={busy} />)}
  </div>
);
