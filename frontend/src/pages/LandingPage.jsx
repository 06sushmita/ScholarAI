import { Link } from "react-router-dom";
import { Database, FileSearch, LogIn, Scale, ShieldCheck, UserPlus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { HOME } from "@/constants/testIds";
import { PipelineStepCard } from "@/components/landing/PipelineStepCard";
import { NoticeBanner } from "@/components/common/NoticeBanner";
import { useAppAuth } from "@/components/auth/ClerkAuthProvider";
import { useMe } from "@/hooks/useMe";
import { LANGUAGE_OPTIONS, useI18n } from "@/i18n/I18nContext";

const STEPS = [
  { title: "Official source", icon: Database, description: "Each scheme is read from its own Details page on MahaDBT 2.0, and the source URL is preserved." },
  { title: "Information extraction", icon: FileSearch, description: "Conditions are extracted with exact page, clause, and verbatim source quotes." },
  { title: "Verification & approval", icon: ShieldCheck, description: "Rules pass 7 automated verification gates and administrator review before activation." },
  { title: "Deterministic eligibility", icon: Scale, description: "Your profile is evaluated with fixed three-valued logic. Missing data is never guessed." },
];

export default function LandingPage() {
  const { isSignedIn } = useAppAuth();
  const me = useMe();
  const { lang, setLang, t } = useI18n();

  return (
    <div data-testid={HOME.page} className="space-y-12">
      <section className="fade-up max-w-3xl">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p data-testid={HOME.phaseNotice} className="inline-flex rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-800">
            {t("landing.badge")}
          </p>
          <div className="inline-flex items-center gap-1 rounded-md border bg-white p-1" role="group" aria-label={t("common.language")}>
            {LANGUAGE_OPTIONS.map((opt) => (
              <button
                key={opt.code}
                type="button"
                onClick={() => setLang(opt.code)}
                data-testid={`landing-lang-${opt.code}`}
                className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  lang === opt.code ? "bg-primary text-white" : "text-muted-foreground hover:bg-secondary"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <h1 data-testid={HOME.heroTitle} className="mt-5 text-3xl font-bold leading-tight tracking-tight sm:text-5xl">
          {t("landing.headline")}
        </h1>
        <p className="mt-4 max-w-2xl text-base leading-relaxed text-muted-foreground md:text-lg">
          {t("landing.description")}
        </p>

        <div className="mt-7 flex flex-wrap gap-3">
          {!isSignedIn ? (
            <>
              <Button asChild className="h-11 px-5" data-testid="landing-login-button">
                <Link to="/login"><LogIn className="mr-2 h-4 w-4" aria-hidden="true" />{t("landing.loginCta")}</Link>
              </Button>
              <Button asChild variant="outline" className="h-11 px-5" data-testid="landing-register-button">
                <Link to="/register"><UserPlus className="mr-2 h-4 w-4" aria-hidden="true" />{t("landing.registerCta")}</Link>
              </Button>
            </>
          ) : me.data?.role === "admin" ? (
            <Button asChild className="h-11 px-5" data-testid="landing-admin-button">
              <Link to="/admin">{t("landing.goToAdmin")}</Link>
            </Button>
          ) : (
            <Button asChild className="h-11 px-5" data-testid="landing-student-button">
              <Link to={me.data?.profile_complete ? "/suggestions" : "/profile"}>
                {me.data?.profile_complete ? t("landing.goToSuggestions") : t("landing.goToProfile")}
              </Link>
            </Button>
          )}
        </div>
      </section>

      <NoticeBanner />

      <section aria-labelledby="pipeline-title">
        <h2 id="pipeline-title" className="text-base font-semibold md:text-lg">{t("landing.howItWorks")}</h2>
        <ol data-testid={HOME.pipeline} className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => <PipelineStepCard key={s.title} step={i + 1} delay={i * 80} {...s} />)}
        </ol>
      </section>
    </div>
  );
}
