import { ExternalLink, FileText } from "lucide-react";
import { useI18n } from "@/i18n/I18nContext";

export function EvidenceBlock({ evidence, documentTitle, testId }) {
  const { t } = useI18n();
  if (!evidence) return null;
  const title = documentTitle || evidence.document_title || (evidence.source_type === "pdf" ? "PDF document" : "MahaDBT Details page");
  const page = evidence.page_number;
  const clause = evidence.section_heading;
  const quote = evidence.quotation;
  const url = evidence.source_url;

  return (
    <div data-testid={testId || "evidence-block"} className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-medium text-slate-800">
          <FileText className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span>{title}</span>
          {page ? <span className="text-slate-500">· {t("schemeDetail.page")} {page}</span> : null}
          {clause ? <span className="text-slate-500">· {t("schemeDetail.clause")}: {clause}</span> : null}
        </div>
        {url ? (
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
          >
            {t("common.officialPortal")}
            <ExternalLink className="h-3 w-3" aria-hidden="true" />
          </a>
        ) : null}
      </div>
      {quote ? <blockquote className="mt-2 border-l-2 border-primary/40 pl-2.5 text-slate-600">“{quote}”</blockquote> : null}
    </div>
  );
}
