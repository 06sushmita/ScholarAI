import { Info } from "lucide-react";
import { useI18n } from "@/i18n/I18nContext";

export function NoticeBanner({ className = "", testId = "notice-banner" }) {
  const { t } = useI18n();
  return (
    <div
      role="note"
      data-testid={testId}
      className={`flex items-start gap-2.5 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900 sm:text-sm ${className}`}
    >
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-700" aria-hidden="true" />
      <span>{t("common.noticeBanner")}</span>
    </div>
  );
}
