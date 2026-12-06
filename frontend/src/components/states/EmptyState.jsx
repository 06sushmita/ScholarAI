import { Inbox } from "lucide-react";

export function EmptyState({ title, description, action, testId = "empty-state" }) {
  return (
    <div data-testid={testId} className="rounded-lg border bg-white p-8 text-center">
      <Inbox className="mx-auto h-7 w-7 text-muted-foreground" aria-hidden="true" />
      <p className="mt-3 text-sm font-semibold text-foreground">{title}</p>
      {description ? <p className="mt-1 text-sm text-muted-foreground">{description}</p> : null}
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </div>
  );
}
