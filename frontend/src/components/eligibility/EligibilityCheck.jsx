import { useState } from "react";
import { useAuth, SignInButton } from "@clerk/react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/states/LoadingState";
import { AttrInput, GROUPS_FOR, GROUP_LABEL, ResultCard } from "@/pages/admin/AdminEligibilityPage";
import { userEligibilityService } from "@/services/ruleServices";
import { normalizeError } from "@/services/apiClient";

const TYPE_FOR = { "School Student": "school_student", "College Student": "college_student", Farmer: "farmer",
  "Pensioner / Special Assistance": "pensioner", Divyang: "divyang", "Women Empowerment, Labour and Other Welfare": "woman" };

const Form = ({ schemeId, category }) => {
  const reg = useQuery({ queryKey: ["user-elig-attrs"], queryFn: userEligibilityService.attributes });
  const [type, setType] = useState(TYPE_FOR[category] || "other");
  const [attrs, setAttrs] = useState({});
  const check = useMutation({ mutationFn: () => userEligibilityService.check({ scheme_id: schemeId, beneficiary_type: type, attributes: attrs }),
    onError: (e) => toast.error(normalizeError(e).message) });
  if (reg.isLoading) return <LoadingState label="Loading form…" />;
  if (reg.isError) return <p className="text-sm text-red-800">Could not load the form: {normalizeError(reg.error).message}</p>;
  const groups = type === "other" ? Object.keys(GROUP_LABEL) : GROUPS_FOR[type];
  const fields = reg.data.attributes.filter((a) => groups.includes(a.group) && !a.derived_from);
  const set = (name, v) => { setAttrs((p) => { const n = { ...p }; if (v === undefined || Number.isNaN(v)) delete n[name]; else n[name] = v; return n; }); check.reset(); };
  return (
    <div className="mt-3 space-y-4">
      <label className="flex max-w-xs flex-col gap-1 text-xs font-medium text-muted-foreground">I am applying as
        <select className="h-10 rounded-md border bg-white px-2 text-sm" value={type} onChange={(e) => { setType(e.target.value); setAttrs({}); check.reset(); }} data-testid="elig-type">
          {reg.data.beneficiary_types.map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}</select></label>
      {groups.map((g) => (
        <fieldset key={g}>
          <legend className="text-xs font-semibold uppercase text-muted-foreground">{GROUP_LABEL[g]}</legend>
          <div className="mt-1 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {fields.filter((a) => a.group === g).map((a) => (
              <label key={a.name} className="flex flex-col gap-1 text-xs text-muted-foreground">{a.label}
                <AttrInput a={a} value={attrs[a.name]} onChange={(v) => set(a.name, v)} /></label>))}
          </div>
        </fieldset>))}
      <Button onClick={() => check.mutate()} disabled={check.isPending} data-testid="elig-submit">{check.isPending ? "Checking…" : "Check my eligibility"}</Button>
      {check.data && (check.data.result ? <ResultCard r={check.data.result} /> : <p className="text-sm" data-testid="elig-no-result">No result is available for this scheme.</p>)}
    </div>
  );
};

export const EligibilityCheck = ({ schemeId, category }) => {
  const { isLoaded, isSignedIn } = useAuth();
  return (
    <section className="rounded-lg border border-primary/30 bg-white p-5" data-testid="eligibility-check">
      <h2 className="text-base font-semibold">Check your eligibility</h2>
      <p className="mt-1 text-sm text-muted-foreground">Fill in what you know and leave the rest empty; nothing is assumed. The result is worked out by fixed rules that an administrator has approved, never by AI.</p>
      {isLoaded && !isSignedIn && (
        <div className="mt-3"><SignInButton><Button size="sm" data-testid="elig-sign-in">Sign in to check eligibility</Button></SignInButton></div>)}
      {isLoaded && isSignedIn && <Form schemeId={schemeId} category={category} />}
    </section>
  );
};
