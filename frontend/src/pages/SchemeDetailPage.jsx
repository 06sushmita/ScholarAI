import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink, HelpCircle, Volume2, VolumeX, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/common/PageHeader";
import { StatusChip } from "@/components/common/StatusChip";
import { EvidenceBlock } from "@/components/common/EvidenceBlock";
import { NoticeBanner } from "@/components/common/NoticeBanner";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { profileService, schemeService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { useMe } from "@/hooks/useMe";
import { LANGUAGE_OPTIONS, useI18n } from "@/i18n/I18nContext";

function StudentSchemeView({ schemeId }) {
  const { lang, t } = useI18n();
  const [speaking, setSpeaking] = useState(false);
  const [checkedDocs, setCheckedDocs] = useState({});
  const speechSupported = typeof window !== "undefined" && "speechSynthesis" in window;

  const q = useQuery({
    queryKey: ["student", "scheme-detail", schemeId, lang],
    queryFn: () => profileService.schemeDetail(schemeId, lang),
    retry: false,
  });

  useEffect(() => () => {
    if (speechSupported) window.speechSynthesis.cancel();
  }, [speechSupported]);

  if (q.isLoading) return <LoadingState label={t("common.loading")} />;
  if (q.isError) {
    return <ErrorState title="Scheme not available" message={normalizeError(q.error).message} onRetry={q.refetch} />;
  }

  const { scheme, evaluation, required_documents: reqDocs = [], documents = [], content } = q.data;
  const conditions = evaluation?.conditions || [];
  const satisfied = conditions.filter((c) => c.result === "TRUE");
  const failed = conditions.filter((c) => c.result === "FALSE");
  const missing = conditions.filter((c) => c.result === "UNKNOWN");

  const handleReadAloud = () => {
    if (!speechSupported) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const speechLang = LANGUAGE_OPTIONS.find((o) => o.code === lang)?.speechLang || "en-IN";
    const text = `${scheme.name}. ${evaluation?.explanation || ""}`;
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = speechLang;
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  return (
    <div data-testid="scheme-detail-page" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link to="/suggestions" className="text-sm text-primary hover:underline" data-testid="scheme-back-link">
          ← {t("schemeDetail.backToSuggestions")}
        </Link>
        {speechSupported && (
          <Button variant="outline" size="sm" onClick={handleReadAloud} data-testid="read-aloud-button" className="h-9">
            {speaking ? <VolumeX className="mr-2 h-4 w-4" /> : <Volume2 className="mr-2 h-4 w-4" />}
            {speaking ? t("schemeDetail.stopReading") : t("schemeDetail.readAloud")}
          </Button>
        )}
      </div>

      <PageHeader
        title={scheme.name}
        description={[scheme.category, scheme.department || "Maharashtra Government"].filter(Boolean).join(" · ")}
        actions={<StatusChip status={evaluation?.status} />}
      />

      <NoticeBanner />

      {evaluation?.explanation && (
        <div className="rounded-lg border bg-white p-4 text-sm text-slate-800" data-testid="scheme-explanation">
          {evaluation.explanation}
        </div>
      )}

      <div className={failed.length > 0 ? "grid gap-6 lg:grid-cols-2" : "grid gap-6"}>
        <section className="rounded-lg border bg-white p-5" data-testid="conditions-satisfied-section">
          <h2 className="flex items-center gap-2 text-base font-semibold text-emerald-900">
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            {t("schemeDetail.conditionsSatisfied")} ({satisfied.length})
          </h2>
          {satisfied.length === 0 ? (
            <p className="mt-3 text-sm text-muted-foreground">{t("schemeDetail.none")}</p>
          ) : (
            <ul className="mt-3 space-y-3">
              {satisfied.map((c) => (
                <li key={c.rule_id} className="space-y-2 border-b pb-3 last:border-b-0 last:pb-0">
                  <p className="text-sm font-medium text-slate-800">{c.condition_text}</p>
                  <EvidenceBlock evidence={c.evidence} />
                </li>
              ))}
            </ul>
          )}
        </section>

        {failed.length > 0 && (
          <section className="rounded-lg border bg-white p-5" data-testid="conditions-failed-section">
            <h2 className="flex items-center gap-2 text-base font-semibold text-red-900">
              <XCircle className="h-4 w-4" aria-hidden="true" />
              {t("schemeDetail.conditionsFailed")} ({failed.length})
            </h2>
            <ul className="mt-3 space-y-3">
              {failed.map((c) => (
                <li key={c.rule_id} className="space-y-2 border-b pb-3 last:border-b-0 last:pb-0">
                  <p className="text-sm font-medium text-slate-800">{c.condition_text}</p>
                  <EvidenceBlock evidence={c.evidence} />
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>

      <section className="rounded-lg border bg-white p-5" data-testid="missing-info-section">
        <h2 className="flex items-center gap-2 text-base font-semibold text-amber-900">
          <HelpCircle className="h-4 w-4" aria-hidden="true" />
          {t("schemeDetail.missingInfo")} ({missing.length})
        </h2>
        {missing.length === 0 ? (
          <p className="mt-3 text-sm text-muted-foreground">{t("schemeDetail.none")}</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {missing.map((c) => (
              <li key={c.rule_id} className="space-y-2 border-b pb-3 last:border-b-0 last:pb-0">
                <p className="text-sm font-medium text-slate-800">{c.condition_text}</p>
                <EvidenceBlock evidence={c.evidence} />
              </li>
            ))}
          </ul>
        )}
      </section>

      {reqDocs.length > 0 && (
        <section className="rounded-lg border bg-white p-5" data-testid="required-documents-section">
          <h2 className="text-base font-semibold">{t("schemeDetail.requiredDocuments")}</h2>
          <ul className="mt-3 space-y-2">
            {reqDocs.map((doc) => (
              <li key={doc.id} className="flex items-center gap-2.5 text-sm">
                <input
                  type="checkbox"
                  checked={Boolean(checkedDocs[doc.id])}
                  onChange={() => setCheckedDocs((p) => ({ ...p, [doc.id]: !p[doc.id] }))}
                  className="h-4 w-4 rounded border-slate-300"
                />
                <span className={checkedDocs[doc.id] ? "line-through text-muted-foreground" : "text-slate-800"}>{doc.name}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="rounded-lg border bg-white p-5" data-testid="scheme-full-details-section">
        <h2 className="text-base font-semibold">Full Scheme Details</h2>
        {!content?.sections?.length ? (
          <p className="mt-3 text-sm text-muted-foreground">No additional details have been extracted for this scheme yet.</p>
        ) : (
          <div className="mt-4 space-y-5">
            {content.sections.map((s, i) => (
              <div key={i} className="border-b pb-4 last:border-b-0 last:pb-0">
                {s.heading && <h3 className="text-sm font-semibold text-slate-900">{s.heading}</h3>}
                <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed text-slate-700">{s.text}</p>
              </div>
            ))}
          </div>
        )}
      </section>

      {documents.length > 0 && (
        <section className="rounded-lg border bg-white p-5" data-testid="scheme-documents-section">
          <h2 className="text-base font-semibold">Official Linked Documents ({documents.length})</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {documents.map((doc) => (
              <li key={doc.id || doc.url} className="flex items-center justify-between gap-2 border-b pb-2 last:border-b-0 last:pb-0">
                <span className="text-slate-800">{doc.title || doc.url}</span>
                {doc.url && (
                  <a
                    href={doc.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex shrink-0 items-center gap-1 text-primary hover:underline"
                  >
                    Open
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                  </a>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {scheme.details_url && (
        <section className="rounded-lg border bg-white p-5 text-sm">
          <h2 className="text-base font-semibold">{t("schemeDetail.sourceEvidence")}</h2>
          <a
            href={scheme.details_url}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-2 inline-flex items-center gap-1 break-all text-primary hover:underline"
          >
            {scheme.details_url}
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        </section>
      )}
    </div>
  );
}

function PublicSchemeView({ schemeId }) {
  const q = useQuery({ queryKey: ["scheme", schemeId], queryFn: () => schemeService.get(schemeId), retry: false });
  if (q.isLoading) return <LoadingState label="Loading scheme…" />;
  if (q.isError) return <ErrorState title="Scheme not available" message={normalizeError(q.error).message} />;
  const { scheme, content } = q.data;
  return (
    <div data-testid="scheme-detail-page" className="space-y-6">
      <Link to="/schemes" className="text-sm text-primary hover:underline" data-testid="scheme-back-link">← All schemes</Link>
      <PageHeader title={scheme.name} description={[scheme.category, scheme.department].filter(Boolean).join(" · ")} />
      <NoticeBanner />
      <section className="rounded-lg border bg-white p-5">
        <h2 className="text-base font-semibold">Details page content</h2>
        {!content && <p className="mt-2 text-sm text-muted-foreground">No content has been extracted yet.</p>}
        {content?.sections?.map((s, i) => (
          <div key={i} className="mt-4">
            {s.heading && <h3 className="text-sm font-semibold">{s.heading}</h3>}
            <p className="mt-1 whitespace-pre-line text-sm leading-relaxed text-muted-foreground">{s.text}</p>
          </div>
        ))}
      </section>
    </div>
  );
}

export default function SchemeDetailPage() {
  const { schemeId } = useParams();
  const me = useMe();
  if (me.data?.role === "student") {
    return <StudentSchemeView schemeId={schemeId} />;
  }
  return <PublicSchemeView schemeId={schemeId} />;
}
