import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

export const PROVENANCE = {
  live: { label: "Live", className: "bg-green-50 text-green-800 border-green-200", help: "Fetched from the MahaDBT 2.0 Details page; shown with its source URL and fetch time." },
  verified: { label: "Manually verified", className: "bg-sky-50 text-sky-800 border-sky-200", help: "Checked by an administrator against the official source and approved." },
  sample: { label: "Sample development data", className: "bg-amber-50 text-amber-800 border-amber-200", help: "Placeholder for development only. Never real scheme information." },
};

export const ProvenanceBadge = ({ kind, testId }) => {
  const p = PROVENANCE[kind];
  if (!p || kind === "sample") return null;
  return (
    <TooltipProvider delayDuration={150}>
      <Tooltip>
        <TooltipTrigger asChild>
          <span tabIndex={0} data-testid={testId} className={`inline-flex whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${p.className}`}>
            {p.label}
          </span>
        </TooltipTrigger>
        <TooltipContent className="max-w-xs">{p.help}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
};
