import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronRight, Pencil } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusChip } from "@/components/common/StatusChip";
import { NoticeBanner } from "@/components/common/NoticeBanner";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { EmptyState } from "@/components/states/EmptyState";
import { profileService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { useI18n } from "@/i18n/I18nContext";

function InlineMissingForm({ scheme, onUpdated, lang }) {
  const { t } = useI18n();
  const [values, setValues] = useState({});
  const qc = useQueryClient();

  const update = useMutation({
    mutationFn: (payload) => profileService.update(payload),
    onSuccess: (data) => {
      if (data?.eligibility) {
        qc.setQueryData(["student", "suggestions", lang], data.eligibility);
      }
      qc.invalidateQueries({ queryKey: ["student", "suggestions"] });
      qc.invalidateQueries({ queryKey: ["profile"] });
      toast.success("Profile updated and eligibility refreshed");
      if (onUpdated) onUpdated(data);
    },
    onError: (err) => toast.error(normalizeError(err).message),
  });

  const fields = scheme.missing_fields || [];
  if (fields.length === 0) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const payload = {};
    for (const f of fields) {
      const raw = values[f.attribute];
      if (raw === undefined || raw === "") continue;
      if (f.type === "number") payload[f.attribute] = Number(raw);
      else if (f.type === "bool") payload[f.attribute] = raw === "true";
      else payload[f.attribute] = raw;
    }
    if (Object.keys(payload).length === 0) return;
    update.mutate(payload);
  };

  return (
    <form onSubmit={handleSubmit} className="mt-3 rounded-md border border-amber-200 bg-amber-50/50 p-3" data-testid={`inline-missing-form-${scheme.scheme_id}`}>
      <p className="text-xs font-medium text-amber-900">{t("suggestions.missingFieldsPrompt")}</p>
      <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {fields.map((f) => (
          <label key={f.attribute} className="block text-xs">
            <span className="mb-1 block font-medium text-slate-700">{f.label}</span>
            {f.type === "bool" ? (
              <select
                value={values[f.attribute] ?? ""}
                onChange={(e) => setValues((p) => ({ ...p, [f.attribute]: e.target.value }))}
                data-testid={`inline-input-${scheme.scheme_id}-${f.attribute}`}
                className="h-9 w-full rounded-md border bg-white px-2 text-xs"
              >
                <option value="">{t("common.notSpecified")}</option>
                <option value="true">{t("common.yes")}</option>
                <option value="false">{t("common.no")}</option>
              </select>
            ) : f.values?.length ? (
              <select
                value={values[f.attribute] ?? ""}
                onChange={(e) => setValues((p) => ({ ...p, [f.attribute]: e.target.value }))}
                data-testid={`inline-input-${scheme.scheme_id}-${f.attribute}`}
                className="h-9 w-full rounded-md border bg-white px-2 text-xs"
              >
                <option value="">{t("common.notSpecified")}</option>
                {f.values.map((v) => (
                  <option key={v} value={v}>{v.replace(/_/g, " ")}</option>
                ))}
              </select>
            ) : (
              <input
                type={f.type === "number" ? "number" : f.type === "date" ? "date" : "text"}
                value={values[f.attribute] ?? ""}
                onChange={(e) => setValues((p) => ({ ...p, [f.attribute]: e.target.value }))}
                data-testid={`inline-input-${scheme.scheme_id}-${f.attribute}`}
                className="h-9 w-full rounded-md border bg-white px-2 text-xs"
              />
            )}
          </label>
        ))}
      </div>
      <div className="mt-2.5 flex justify-end">
        <Button type="submit" size="sm" className="h-8 text-xs" disabled={update.isPending} data-testid={`inline-save-${scheme.scheme_id}`}>
          {update.isPending ? t("common.saving") : t("suggestions.saveAndRefresh")}
        </Button>
      </div>
    </form>
  );
}

function SchemeResultCard({ scheme, showInline, lang }) {
  const { t } = useI18n();
  return (
    <li className="rounded-lg border bg-white p-4" data-testid={`suggestion-card-${scheme.scheme_id}`}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <Link to={`/schemes/${scheme.scheme_id}`} className="text-base font-semibold text-primary hover:underline">
            {scheme.scheme_name}
          </Link>
          <p className="text-xs text-muted-foreground">{scheme.department || "Maharashtra Government"}</p>
        </div>
        <StatusChip status={scheme.status} />
      </div>
      <p className="mt-2 text-sm text-slate-700" data-testid={`suggestion-reason-${scheme.scheme_id}`}>
        {scheme.explanation}
      </p>
      {showInline && <InlineMissingForm scheme={scheme} lang={lang} />}
      <div className="mt-3">
        <Link to={`/schemes/${scheme.scheme_id}`} className="text-xs font-medium text-primary hover:underline">
          {t("suggestions.viewDetails")} →
        </Link>
      </div>
    </li>
  );
}

export default function SuggestionsPage() {
  const { lang, t } = useI18n();
  const [showNotEligible, setShowNotEligible] = useState(false);

  const query = useQuery({
    queryKey: ["student", "suggestions", lang],
    queryFn: () => profileService.suggestions(lang),
  });

  if (query.isLoading) return <LoadingState label={t("common.loading")} />;
  if (query.isError) {
    return (
      <ErrorState
        title="Could not load scheme suggestions"
        message={normalizeError(query.error).message}
        onRetry={query.refetch}
      />
    );
  }

  const data = query.data;
  const eligible = [...(data?.eligible || [])].sort((a, b) => (a.scheme_name || "").localeCompare(b.scheme_name || ""));
  const needInfo = [...(data?.need_more_info || [])].sort(
    (a, b) => (a.missing_fields?.length || 0) - (b.missing_fields?.length || 0) || (a.scheme_name || "").localeCompare(b.scheme_name || "")
  );
  const notEligible = [...(data?.not_eligible || [])].sort((a, b) => (a.scheme_name || "").localeCompare(b.scheme_name || ""));

  return (
    <div data-testid="suggestions-page" className="space-y-6">
      <PageHeader
        title={t("suggestions.title")}
        description={t("suggestions.subtitle")}
        actions={
          <Button asChild variant="outline" className="h-10" data-testid="edit-profile-button">
            <Link to="/profile">
              <Pencil className="mr-2 h-4 w-4" aria-hidden="true" />
              {t("profile.editProfile")}
            </Link>
          </Button>
        }
      />

      <NoticeBanner />

      {data?.reason === "no_verified_schemes" ? (
        <EmptyState
          testId="no-verified-schemes-empty"
          title={t("suggestions.noVerifiedSchemes")}
          description={t("suggestions.noVerifiedSchemesHint")}
        />
      ) : (
        <div className="space-y-8">
          <section aria-labelledby="eligible-heading" data-testid="eligible-group">
            <h2 id="eligible-heading" className="mb-3 text-base font-semibold text-emerald-900">
              {t("suggestions.eligibleTitle")} ({eligible.length})
            </h2>
            {eligible.length === 0 ? (
              <p className="rounded-lg border bg-white p-4 text-sm text-muted-foreground">{t("schemeDetail.none")}</p>
            ) : (
              <ul className="space-y-3">
                {eligible.map((s) => <SchemeResultCard key={s.scheme_id} scheme={s} lang={lang} />)}
              </ul>
            )}
          </section>

          <section aria-labelledby="need-info-heading" data-testid="need-info-group">
            <h2 id="need-info-heading" className="mb-3 text-base font-semibold text-amber-900">
              {t("suggestions.needInfoTitle")} ({needInfo.length})
            </h2>
            {needInfo.length === 0 ? (
              <p className="rounded-lg border bg-white p-4 text-sm text-muted-foreground">{t("schemeDetail.none")}</p>
            ) : (
              <ul className="space-y-3">
                {needInfo.map((s) => <SchemeResultCard key={s.scheme_id} scheme={s} showInline lang={lang} />)}
              </ul>
            )}
          </section>

          <section aria-labelledby="not-eligible-heading" data-testid="not-eligible-group">
            <button
              type="button"
              onClick={() => setShowNotEligible((v) => !v)}
              data-testid="toggle-not-eligible-button"
              className="flex items-center gap-2 text-base font-semibold text-slate-800 hover:text-primary"
            >
              {showNotEligible ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
              <span id="not-eligible-heading">
                {t("suggestions.notEligibleTitle")} ({notEligible.length})
              </span>
            </button>
            {showNotEligible && (
              <ul className="mt-3 space-y-3" data-testid="not-eligible-list">
                {notEligible.length === 0 ? (
                  <li className="rounded-lg border bg-white p-4 text-sm text-muted-foreground">{t("schemeDetail.none")}</li>
                ) : (
                  notEligible.map((s) => <SchemeResultCard key={s.scheme_id} scheme={s} lang={lang} />)
                )}
              </ul>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
