import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { profileService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { PROFILE_SECTIONS, fromForm, toForm } from "@/pages/profileFields";
import { useAppAuth } from "@/components/auth/ClerkAuthProvider";
import { useI18n } from "@/i18n/I18nContext";

const inputCls = "h-10 w-full rounded-md border bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary";

const Field = ({ f, value, error, onChange, t }) => {
  const labelText = t(`profile.fields.${f.name}`, f.label);
  return (
    <label className="block text-sm">
      <span className="mb-1.5 flex items-center justify-between gap-2 font-medium">
        <span>
          {labelText}
          {f.required ? <span className="text-red-700"> *</span> : null}
        </span>
        {!f.required && (
          <span className="text-[11px] font-normal text-muted-foreground">{t("common.optional")}</span>
        )}
      </span>
      {f.options ? (
        <select
          data-testid={`profile-${f.name}-input`}
          className={inputCls}
          value={value}
          onChange={(e) => onChange(f.name, e.target.value)}
        >
          <option value="">{t("common.notSpecified")}</option>
          {f.options.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      ) : (
        <input
          data-testid={`profile-${f.name}-input`}
          className={inputCls}
          type={f.type || "text"}
          value={value}
          placeholder={f.placeholder}
          onChange={(e) => onChange(f.name, e.target.value)}
          step={f.step}
        />
      )}
      {error ? <span className="mt-1 block text-xs text-red-700" data-testid={`profile-${f.name}-error`}>{error}</span> : null}
      {!error && f.hint ? <span className="mt-1 block text-xs text-muted-foreground">{f.hint}</span> : null}
    </label>
  );
};

function validateForm(form) {
  const errs = {};
  const name = (form.full_name || "").trim();
  if (!name || name.length < 2) errs.full_name = "Full name must be at least 2 characters.";
  if (form.annual_family_income !== "" && Number(form.annual_family_income) < 0) {
    errs.annual_family_income = "Income cannot be negative.";
  }
  if (form.current_year_of_study !== "") {
    const yr = Number(form.current_year_of_study);
    if (!Number.isInteger(yr) || yr < 1 || yr > 8) errs.current_year_of_study = "Year of study must be between 1 and 8.";
  }
  if (form.previous_exam_percentage !== "") {
    const pct = Number(form.previous_exam_percentage);
    if (Number.isNaN(pct) || pct < 0 || pct > 100) errs.previous_exam_percentage = "Percentage must be between 0 and 100.";
  }
  if (form.disability_percentage !== "") {
    const dp = Number(form.disability_percentage);
    if (Number.isNaN(dp) || dp < 0 || dp > 100) errs.disability_percentage = "Disability percentage must be between 0 and 100.";
    else if (form.disability === "false" && dp > 0) errs.disability_percentage = "Disability percentage requires disability = Yes.";
  }
  if (form.date_of_birth) {
    const dob = new Date(form.date_of_birth);
    const today = new Date();
    let age = today.getFullYear() - dob.getFullYear();
    const m = today.getMonth() - dob.getMonth();
    if (m < 0 || (m === 0 && today.getDate() < dob.getDate())) age -= 1;
    if (dob > today || age < 5 || age > 100) errs.date_of_birth = "Enter a valid date of birth (age 5–100).";
  }
  return errs;
}

export default function ProfilePage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { userId } = useAppAuth();
  const { lang, t } = useI18n();

  const query = useQuery({ queryKey: ["profile", userId], queryFn: profileService.get, retry: false });
  const notFound = query.isError && query.error?.response?.status === 404;
  const exists = !!query.data;

  const [form, setForm] = useState(toForm(null));
  const [errors, setErrors] = useState({});

  useEffect(() => {
    setForm(toForm(query.data || null));
  }, [query.data, userId]);

  const save = useMutation({
    mutationFn: () => profileService.update(fromForm(form, exists)),
    onSuccess: (data) => {
      const { eligibility, ...profileOnly } = data;
      qc.setQueryData(["profile", userId], profileOnly);
      if (eligibility) {
        qc.setQueryData(["student", "suggestions", lang], eligibility);
      }
      qc.invalidateQueries({ queryKey: ["me"] });
      qc.invalidateQueries({ queryKey: ["student", "suggestions"] });
      toast.success(exists ? "Profile updated" : "Profile saved");
      navigate("/suggestions");
    },
  });

  const onChange = (name, v) => {
    setForm((s) => ({ ...s, [name]: v }));
    setErrors((e) => ({ ...e, [name]: undefined }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const errs = validateForm(form);
    setErrors(errs);
    if (Object.keys(errs).length > 0) return;
    save.mutate();
  };

  if (query.isLoading) return <LoadingState label={t("common.loading")} />;
  if (query.isError && !notFound) {
    return <ErrorState title="Could not load profile" message={normalizeError(query.error).message} onRetry={query.refetch} />;
  }

  return (
    <div data-testid="profile-page">
      <PageHeader title={t("profile.title")} description={t("profile.subtitle")} />
      <form onSubmit={handleSubmit} className="space-y-6" noValidate>
        {PROFILE_SECTIONS.map((sec) => (
          <fieldset key={sec.title} className="rounded-lg border bg-white p-5">
            <legend className="px-1 text-base font-semibold">{sec.title}</legend>
            <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {sec.fields.map((f) => (
                <Field key={f.name} f={f} value={form[f.name]} error={errors[f.name]} onChange={onChange} t={t} />
              ))}
            </div>
          </fieldset>
        ))}
        {save.isError && (
          <ErrorState title="Profile not saved" message={normalizeError(save.error).message} testId="profile-save-error" />
        )}
        <Button type="submit" className="h-11 px-6" disabled={save.isPending} data-testid="profile-save-button">
          {save.isPending ? t("common.saving") : t("profile.saveAndCheck")}
        </Button>
      </form>
    </div>
  );
}
