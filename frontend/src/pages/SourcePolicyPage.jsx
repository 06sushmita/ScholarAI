import { PageHeader } from "@/components/common/PageHeader";
import { POLICY } from "@/constants/testIds";

const RULES = [
  "For every scholarship scheme, information is taken only from its “Details” option on MahaDBT 2.0 (mahadbt2.maharashtra.gov.in).",
  "The original Details page URL is saved with every scheme, and each scheme has its own record.",
  "Government Resolutions (GRs) are never used for scheme extraction, including as a fallback.",
  "Public documents linked from a Details page may be used as extra evidence, with document name and page number.",
  "If a Details page is unavailable, inaccessible or fails, the failure is recorded. Nothing is guessed.",
  "Login walls, CAPTCHA, robots rules and rate limits are respected. Requests are spaced out.",
  "AI only extracts and organises text. An administrator approves rules before use, and eligibility is decided by fixed backend rules.",
];

const FINDINGS = [
  ["Official portal", "https://mahadbt2.maharashtra.gov.in (MahaDBT 2.0). The older portal mahadbt.maharashtra.gov.in is MahaDBT 1.0 and is not used."],
  ["Public listing page", "/college-student is reported (by search results) to list schemes department-wise. Not yet confirmed from this server."],
  ["Details option", "The official citizen user manual describes Details, GR, Tentative Benefit and Apply buttons per scheme in “Find Eligible Schemes”, which appears after login."],
  ["Access from our server", "Connection attempts to mahadbt2.maharashtra.gov.in timed out (direct and via a crawler). Recorded as BLOCKED, not bypassed."],
];

export default function SourcePolicyPage() {
  return (
    <div data-testid={POLICY.page} className="space-y-8">
      <PageHeader title="Source and verification policy" description="The rules this assistant follows for every scholarship scheme, and what we know so far about the MahaDBT 2.0 portal." />
      <section className="rounded-lg border bg-white p-6">
        <h2 className="text-base font-semibold md:text-lg">Rules</h2>
        <ol className="mt-4 list-decimal space-y-2.5 pl-5 text-sm leading-relaxed">
          {RULES.map((r) => <li key={r}>{r}</li>)}
        </ol>
      </section>
      <section data-testid={POLICY.reconStatus} className="rounded-lg border bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold md:text-lg">Initial portal reconnaissance</h2>
          <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800">Partially blocked</span>
        </div>
        <dl className="mt-4 divide-y text-sm">
          {FINDINGS.map(([k, v]) => (
            <div key={k} className="grid gap-1 py-3 md:grid-cols-[220px_1fr] md:gap-4">
              <dt className="font-medium">{k}</dt>
              <dd className="break-words text-muted-foreground">{v}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
