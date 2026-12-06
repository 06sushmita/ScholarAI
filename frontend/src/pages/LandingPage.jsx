import { Link } from "react-router-dom";
import { Activity, Database, FileSearch, ScrollText, ShieldCheck, Scale } from "lucide-react";
import { Button } from "@/components/ui/button";
import { HOME } from "@/constants/testIds";
import { PipelineStepCard } from "@/components/landing/PipelineStepCard";
import { ProvenanceBadge, PROVENANCE } from "@/components/common/ProvenanceBadge";

const STEPS = [
  { title: "Official source", icon: Database, description: "Each scheme is read from its own “Details” page on MahaDBT 2.0, and the page URL is kept with it." },
  { title: "Information extraction", icon: FileSearch, description: "AI helps organise the Details text into draft eligibility conditions, quoting the exact source lines." },
  { title: "Verification & approval", icon: ShieldCheck, description: "Drafts pass automated checks, then an administrator approves them before they can be used." },
  { title: "Deterministic eligibility", icon: Scale, description: "Your profile is compared with approved rules by fixed backend logic. AI never makes the final decision." },
];

export default function LandingPage() {
  return (
    <div data-testid={HOME.page} className="space-y-16">
      <section className="fade-up max-w-3xl">
        <p data-testid={HOME.phaseNotice} className="inline-flex rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800">
          Development preview — no scheme data has been loaded yet
        </p>
        <h1 data-testid={HOME.heroTitle} className="mt-5 text-4xl font-bold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
          Find the Maharashtra scholarships you may qualify for.
        </h1>
        <p className="mt-5 max-w-2xl text-base leading-relaxed text-muted-foreground md:text-lg">
          Every condition comes from the scheme’s own page on the official MahaDBT 2.0 portal, is checked by a person, and is applied to your profile by clear, repeatable rules.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Button asChild className="h-11 px-5" data-testid={HOME.checkHealthButton}>
            <Link to="/status"><Activity className="mr-2 h-4 w-4" aria-hidden="true" />Check system health</Link>
          </Button>
          <Button asChild variant="outline" className="h-11 px-5" data-testid={HOME.policyLink}>
            <Link to="/policy"><ScrollText className="mr-2 h-4 w-4" aria-hidden="true" />Read the source policy</Link>
          </Button>
        </div>
      </section>

      <section aria-labelledby="pipeline-title">
        <h2 id="pipeline-title" className="text-base font-semibold md:text-lg">How eligibility is worked out</h2>
        <ol data-testid={HOME.pipeline} className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => <PipelineStepCard key={s.title} step={i + 1} delay={i * 80} {...s} />)}
        </ol>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div data-testid={HOME.provenanceGuide} className="rounded-lg border bg-white p-6">
          <h2 className="text-base font-semibold md:text-lg">Where each piece of data comes from</h2>
          <p className="mt-1 text-sm text-muted-foreground">Every scheme record will carry one of these labels.</p>
          <ul className="mt-5 space-y-4">
            {Object.entries(PROVENANCE).map(([kind, p]) => (
              <li key={kind} className="flex flex-col gap-1.5 sm:flex-row sm:items-start sm:gap-4">
                <span className="sm:w-48 sm:shrink-0"><ProvenanceBadge kind={kind} testId={`home-provenance-${kind}`} /></span>
                <span className="text-sm text-muted-foreground">{p.help}</span>
              </li>
            ))}
          </ul>
        </div>
        <div data-testid={HOME.sourcePolicy} className="rounded-lg border bg-white p-6">
          <h2 className="text-base font-semibold md:text-lg">Source policy in short</h2>
          <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-muted-foreground">
            <li>Only the “Details” page of each scheme on MahaDBT 2.0 is used.</li>
            <li>Government Resolutions (GRs) are never used, not even as a fallback.</li>
            <li>If a Details page can’t be opened, the failure is recorded, not guessed.</li>
            <li>No scheme names, amounts or deadlines are ever invented.</li>
          </ul>
          <Link to="/policy" className="mt-5 inline-block text-sm font-medium text-primary hover:underline">Full policy and portal findings →</Link>
        </div>
      </section>
    </div>
  );
}
