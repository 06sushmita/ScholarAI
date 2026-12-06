import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { EmptyState } from "@/components/states/EmptyState";
import { profileService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { useI18n } from "@/i18n/I18nContext";

export default function DocumentsChecklistPage() {
  const { lang, t } = useI18n();
  const qc = useQueryClient();

  const q = useQuery({
    queryKey: ["student", "checklist", lang],
    queryFn: () => profileService.checklist(lang),
  });

  const save = useMutation({
    mutationFn: (checked) => profileService.updateChecklist(checked),
    onMutate: async (nextChecked) => {
      await qc.cancelQueries({ queryKey: ["student", "checklist", lang] });
      const prev = qc.getQueryData(["student", "checklist", lang]);
      qc.setQueryData(["student", "checklist", lang], (old) => (old ? { ...old, checked: nextChecked } : old));
      return { prev };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prev) qc.setQueryData(["student", "checklist", lang], ctx.prev);
    },
  });

  if (q.isLoading) return <LoadingState label={t("common.loading")} />;
  if (q.isError) return <ErrorState title="Could not load checklist" message={normalizeError(q.error).message} onRetry={q.refetch} />;

  const items = q.data?.items || [];
  const checkedSet = new Set(q.data?.checked || []);

  const toggle = (key) => {
    const next = new Set(checkedSet);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    save.mutate(Array.from(next));
  };

  return (
    <div data-testid="documents-checklist-page" className="space-y-6">
      <PageHeader title={t("checklist.title")} description={t("checklist.subtitle")} />

      {items.length === 0 ? (
        <EmptyState
          testId="checklist-empty"
          title={t("checklist.empty")}
          action={<Link to="/suggestions" className="text-sm font-medium text-primary hover:underline">{t("nav.suggestions")}</Link>}
        />
      ) : (
        <ul className="divide-y rounded-lg border bg-white" data-testid="checklist-items">
          {items.map((item) => {
            const isChecked = checkedSet.has(item.key);
            return (
              <li key={item.key} className="flex items-start gap-3 p-4">
                <input
                  type="checkbox"
                  checked={isChecked}
                  onChange={() => toggle(item.key)}
                  data-testid={`checklist-item-${item.key}`}
                  className="mt-1 h-4 w-4 rounded border-slate-300"
                />
                <div className="min-w-0 flex-1">
                  <p className={`text-sm font-medium ${isChecked ? "line-through text-muted-foreground" : "text-foreground"}`}>
                    {item.name}
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {t("checklist.requiredBy")}:{" "}
                    {item.schemes.map((s, idx) => (
                      <span key={s.scheme_id}>
                        {idx > 0 ? ", " : ""}
                        <Link to={`/schemes/${s.scheme_id}`} className="text-primary hover:underline">{s.scheme_name}</Link>
                      </span>
                    ))}
                  </p>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
