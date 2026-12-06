import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/common/PageHeader";
import { ProvenanceBadge } from "@/components/common/ProvenanceBadge";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { RuleStatus } from "@/components/rules/RuleBits";
import { eligibilityService, ruleService } from "@/services/ruleServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime } from "@/utils/format";

export const GROUPS_FOR = { school_student: ["common", "student"], college_student: ["common", "student"], farmer: ["common", "farmer"],
  pensioner: ["common", "pensioner"], divyang: ["common", "divyang"], woman: ["common", "welfare"], labour_worker: ["common", "welfare"] };
export const GROUP_LABEL = { common: "General", student: "Education", farmer: "Farming", pensioner: "Pension / special assistance", divyang: "Disability", welfare: "Women, labour & welfare" };
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }); // India date, YYYY-MM-DD
const cls = "h-9 rounded-md border bg-white px-2 text-sm";

export const AttrInput = ({ a, value, onChange }) => {
  const id = `attr-${a.name}`;
  if (a.type === "bool") return <select className={cls} value={value === true ? "true" : value === false ? "false" : ""} onChange={(e) => onChange(e.target.value === "" ? undefined : e.target.value === "true")} data-testid={id}><option value="">Unknown</option><option value="true">Yes</option><option value="false">No</option></select>;
  if (a.type === "enum") return <select className={cls} value={value ?? ""} onChange={(e) => onChange(e.target.value || undefined)} data-testid={id}><option value="">Unknown</option>{a.values.map((v) => <option key={v} value={v}>{v.replace(/_/g, " ")}</option>)}</select>;
  if (a.type === "number") return <Input type="number" className="h-9" value={value ?? ""} onChange={(e) => onChange(e.target.value === "" ? undefined : Number(e.target.value))} data-testid={id} placeholder={a.unit || "Unknown"} />;
  if (a.type === "date") return <Input type="date" className="h-9" value={value ?? ""} onChange={(e) => onChange(e.target.value || undefined)} data-testid={id} />;
  return <Input className="h-9" value={value ?? ""} onChange={(e) => onChange(e.target.value || undefined)} data-testid={id} placeholder="Unknown" />;
};

const ProfileBuilder = ({ registry, onSaved }) => {
  const [label, setLabel] = useState("");
  const [type, setType] = useState("farmer");
  const [all, setAll] = useState(false);
  const [attrs, setAttrs] = useState({});
  const groups = all || type === "other" ? Object.keys(GROUP_LABEL) : GROUPS_FOR[type];
  const fields = registry.attributes.filter((a) => groups.includes(a.group) && !a.derived_from);
  const save = useMutation({ mutationFn: () => eligibilityService.createProfile({ label, beneficiary_type: type, attributes: attrs }),
    onSuccess: (p) => { toast.success("Test profile saved"); onSaved(p); setAttrs({}); setLabel(""); }, onError: (e) => toast.error(normalizeError(e).message) });
  return (
    <div className="rounded-lg border bg-white p-4" data-testid="profile-builder">
      <h2 className="text-sm font-semibold">New test profile</h2>
      <p className="mt-1 text-xs text-muted-foreground">Leave a field empty when it is unknown — it is never assumed. Age is calculated from date of birth on the evaluation date.</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">Label<Input className="h-9" value={label} onChange={(e) => setLabel(e.target.value)} data-testid="profile-label" /></label>
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">Beneficiary type
          <select className={cls} value={type} onChange={(e) => setType(e.target.value)} data-testid="profile-type">{registry.beneficiary_types.map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}</select></label>
      </div>
      <label className="mt-2 flex items-center gap-2 text-xs"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} data-testid="profile-show-all" />Show all attributes</label>
      {groups.map((g) => (
        <fieldset key={g} className="mt-3">
          <legend className="text-xs font-semibold uppercase text-muted-foreground">{GROUP_LABEL[g]}</legend>
          <div className="mt-1 grid gap-2 sm:grid-cols-2">
            {fields.filter((a) => a.group === g).map((a) => (
              <label key={a.name} className="flex flex-col gap-1 text-xs text-muted-foreground">{a.label}
                <AttrInput a={a} value={attrs[a.name]} onChange={(v) => setAttrs((p) => { const n = { ...p }; if (v === undefined || Number.isNaN(v)) delete n[a.name]; else n[a.name] = v; return n; })} />
              </label>))}
          </div>
        </fieldset>
      ))}
      <Button className="mt-4" size="sm" disabled={label.trim().length < 2 || save.isPending} onClick={() => save.mutate()} data-testid="profile-save">Save profile</Button>
    </div>
  );
};

const SUMMARY = [["TRUE", "Conditions satisfied", "text-green-800"], ["FALSE", "Conditions not satisfied", "text-red-800"], ["UNKNOWN", "Missing information", "text-amber-800"]];
const ConditionSummary = ({ r }) => (
  <div className="mt-3 grid gap-3 sm:grid-cols-3" data-testid={`result-summary-${r.scheme_id}`}>
    {SUMMARY.map(([k, title, color]) => {
      const items = r.conditions.filter((c) => c.result === k);
      return (
        <div key={k} className="rounded-md bg-slate-50 p-3" data-testid={`result-${k.toLowerCase()}-${r.scheme_id}`}>
          <p className={`text-xs font-semibold ${color}`}>{title} ({items.length})</p>
          <ul className="mt-1 space-y-0.5 text-xs text-muted-foreground">{items.length ? items.map((c) => <li key={c.rule_id}>{c.condition_text}</li>) : <li>None</li>}</ul>
        </div>);
    })}
  </div>
);

export const ResultCard = ({ r }) => (
  <div className="rounded-lg border bg-white p-4" data-testid={`result-${r.scheme_id}`}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div><p className="text-sm font-semibold">{r.scheme_name}</p><p className="text-xs text-muted-foreground">{r.category} · {r.department}</p></div>
      <div className="flex flex-wrap items-center gap-2">{r.data_provenance === "sample" && <ProvenanceBadge kind="sample" />}<RuleStatus status={r.status} testId={`result-status-${r.scheme_id}`} /></div>
    </div>
    <p className="mt-2 text-sm" data-testid={`result-explanation-${r.scheme_id}`}>{r.explanation}</p>
    <ConditionSummary r={r} />
    {r.components && <p className="mt-1 text-xs text-muted-foreground" data-testid={`result-components-${r.scheme_id}`}>Components: {Object.entries(r.components).map(([k, v]) => `${k} — ${v.replace(/_/g, " ").toLowerCase()}`).join(" · ")}</p>}
    {r.conditions.length > 0 && (
      <details className="mt-2">
        <summary className="cursor-pointer text-xs font-medium text-primary">Conditions and evidence ({r.conditions.length}) · rules {r.conditions.map((c) => `${c.rule_name || c.attribute} v${c.rule_version}`).join(", ")}</summary>
        <ul className="mt-2 space-y-2">
          {r.conditions.map((c) => (
            <li key={c.rule_id} className="rounded-md border-l-4 border-primary/50 bg-slate-50 p-3 text-xs" data-testid={`condition-${c.rule_id}`}>
              <div className="flex flex-wrap items-center gap-2"><RuleStatus status={c.result} /><span className="font-medium">{c.condition_text}</span>
                <span className="text-muted-foreground">{c.mandatory ? "mandatory" : "optional"} · rule v{c.rule_version} · profile value: {c.profile_value === null ? "missing" : String(c.profile_value)}</span></div>
              <blockquote className="mt-1 italic">“{c.evidence.quotation}”</blockquote>
              <p className="mt-1 text-muted-foreground">{c.evidence.source_type === "pdf" ? `PDF page ${c.evidence.page_number}` : `Details: ${c.evidence.section_heading} (v${c.evidence.source_content_version})`} · <a className="text-primary hover:underline" href={c.evidence.source_url} target="_blank" rel="noreferrer">source</a></p>
            </li>))}
        </ul>
      </details>)}
  </div>
);

export default function AdminEligibilityPage() {
  const qc = useQueryClient();
  const reg = useQuery({ queryKey: ["elig", "attrs"], queryFn: eligibilityService.attributes });
  const profiles = useQuery({ queryKey: ["elig", "profiles"], queryFn: eligibilityService.profiles });
  const facets = useQuery({ queryKey: ["rules", "facets"], queryFn: ruleService.facets });
  const [profileId, setProfileId] = useState("");
  const [category, setCategory] = useState("");
  const [asOf, setAsOf] = useState(today());
  const [evaluation, setEvaluation] = useState(null);
  const [repro, setRepro] = useState(null);
  const run = useMutation({ mutationFn: () => eligibilityService.evaluate({ profile_id: profileId, category: category || null, as_of: asOf }),
    onSuccess: (d) => { setEvaluation(d); setRepro(null); }, onError: (e) => toast.error(normalizeError(e).message) });
  const rep = useMutation({ mutationFn: () => eligibilityService.reproduce(evaluation.id), onSuccess: setRepro, onError: (e) => toast.error(normalizeError(e).message) });
  const archive = useMutation({ mutationFn: (id) => eligibilityService.archiveProfile(id), onSuccess: () => { setProfileId(""); setEvaluation(null); setRepro(null); toast.success("Profile archived"); qc.invalidateQueries({ queryKey: ["elig", "profiles"] }); },
    onError: (e) => toast.error(normalizeError(e).message) });
  const selected = useMemo(() => profiles.data?.items.find((p) => p.id === profileId), [profiles.data, profileId]);
  if (reg.isLoading) return <LoadingState />;
  if (reg.isError) return <ErrorState title="Could not load" message={normalizeError(reg.error).message} onRetry={reg.refetch} />;
  return (
    <div data-testid="admin-eligibility-page">
      <PageHeader title="Eligibility test" description="Check any beneficiary profile against active, administrator-approved rules. The result is calculated by fixed rules on the server — AI is never used to decide eligibility." />
      <div className="grid gap-6 lg:grid-cols-[420px_1fr]">
        <div className="space-y-4">
          <ProfileBuilder registry={reg.data} onSaved={(p) => { qc.invalidateQueries({ queryKey: ["elig", "profiles"] }); setProfileId(p.id); setEvaluation(null); setRepro(null); }} />
        </div>
        <div className="space-y-4">
          <div className="rounded-lg border bg-white p-4" data-testid="evaluate-panel">
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">Test profile
                <select className={cls} value={profileId} onChange={(e) => { setProfileId(e.target.value); setEvaluation(null); setRepro(null); }} data-testid="evaluate-profile">
                  <option value="">Choose…</option>{(profiles.data?.items || []).map((p) => <option key={p.id} value={p.id}>{p.label} ({p.beneficiary_type.replace(/_/g, " ")})</option>)}</select></label>
              <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">Category
                <select className={cls} value={category} onChange={(e) => setCategory(e.target.value)} data-testid="evaluate-category">
                  <option value="">All categories</option>{(facets.data?.categories || []).map((c) => <option key={c} value={c}>{c}</option>)}</select></label>
              <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">Evaluation date<Input type="date" className="h-9" value={asOf} onChange={(e) => setAsOf(e.target.value)} data-testid="evaluate-date" /></label>
            </div>
            {selected && <p className="mt-2 break-all font-mono text-xs text-muted-foreground" data-testid="selected-profile-attrs">{Object.keys(selected.attributes).length ? JSON.stringify(selected.attributes) : "No attributes known"}</p>}
            <div className="mt-3 flex flex-wrap gap-2">
              <Button size="sm" disabled={!profileId || run.isPending} onClick={() => run.mutate()} data-testid="evaluate-run">Check eligibility</Button>
              {selected && <Button size="sm" variant="ghost" onClick={() => window.confirm(`Archive test profile "${selected.label}"? It stays in past evaluations.`) && archive.mutate(selected.id)} data-testid="profile-archive">Archive profile</Button>}
            </div>
          </div>
          {evaluation && (
            <div className="space-y-3" data-testid="evaluation-results">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-slate-50 p-3 text-xs">
                <span>Evaluated {formatDateTime(evaluation.created_at)} · as of {evaluation.as_of} · engine {evaluation.engine_version} · {Object.entries(evaluation.counts).filter(([, n]) => n).map(([k, n]) => `${n} ${k.replace(/_/g, " ").toLowerCase()}`).join(" · ")}</span>
                <span className="flex items-center gap-2">
                  {repro && <span className={repro.identical ? "text-green-700" : "text-red-700"} data-testid="reproduce-result">{repro.identical ? "Reproduced: identical result" : "Reproduction differs"}</span>}
                  <Button size="sm" variant="outline" onClick={() => rep.mutate()} disabled={rep.isPending} data-testid="reproduce-button">Reproduce</Button>
                </span>
              </div>
              {evaluation.results.map((r) => <ResultCard key={r.scheme_id} r={r} />)}
            </div>)}
        </div>
      </div>
    </div>
  );
}
