import { useEffect, useState } from "react";
import { useAuth } from "@clerk/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { profileService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { PROFILE_SECTIONS, fromForm, toForm } from "@/pages/profileFields";

const inputCls = "h-10 w-full rounded-md border bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary";

const Field = ({ f, value, onChange }) => (
  <label className="block text-sm">
    <span className="mb-1.5 block font-medium">{f.label}{f.required && <span className="text-red-700"> *</span>}</span>
    {f.options ? (
      <select data-testid={`profile-${f.name}-input`} className={inputCls} value={value} onChange={(e) => onChange(f.name, e.target.value)}>
        <option value="">Not specified</option>
        {f.options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    ) : (
      <input data-testid={`profile-${f.name}-input`} className={inputCls} type={f.type || "text"} value={value}
        placeholder={f.placeholder} onChange={(e) => onChange(f.name, e.target.value)} step={f.step} />
    )}
    {f.hint && <span className="mt-1 block text-xs text-muted-foreground">{f.hint}</span>}
  </label>
);

export default function ProfilePage() {
  const qc = useQueryClient();
  const { userId } = useAuth();
  const query = useQuery({ queryKey: ["profile", userId], queryFn: profileService.get, retry: false });
  const notFound = query.isError && query.error?.response?.status === 404;
  const exists = !!query.data;
  const [form, setForm] = useState(toForm(null));
  useEffect(() => { setForm(toForm(query.data || null)); }, [query.data, userId]);

  const save = useMutation({
    mutationFn: () => (exists ? profileService.update(fromForm(form, true)) : profileService.create(fromForm(form, false))),
    onSuccess: (data) => {
      qc.setQueryData(["profile", userId], data);
      qc.invalidateQueries({ queryKey: ["me"] });
      toast.success(exists ? "Profile updated" : "Profile created");
    },
  });
  const onChange = (name, v) => setForm((s) => ({ ...s, [name]: v }));

  if (query.isLoading) return <LoadingState label="Loading your profile…" />;
  if (query.isError && !notFound) return <ErrorState title="Could not load profile" message={normalizeError(query.error).message} onRetry={query.refetch} />;

  return (
    <div data-testid="profile-page">
      <PageHeader title={exists ? "My profile" : "Create your profile"}
        description="Only your name is required. Leave anything you're unsure of as “Not specified” — it will be treated as unknown, never guessed." />
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-6" noValidate>
        {PROFILE_SECTIONS.map((sec) => (
          <fieldset key={sec.title} className="rounded-lg border bg-white p-5">
            <legend className="px-1 text-base font-semibold">{sec.title}</legend>
            <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {sec.fields.map((f) => <Field key={f.name} f={f} value={form[f.name]} onChange={onChange} />)}
            </div>
          </fieldset>
        ))}
        {save.isError && <ErrorState title="Profile not saved" message={normalizeError(save.error).message} testId="profile-save-error" />}
        <Button type="submit" className="h-11 px-6" disabled={save.isPending} data-testid="profile-save-button">
          {save.isPending ? "Saving…" : exists ? "Save changes" : "Create profile"}
        </Button>
      </form>
    </div>
  );
}
