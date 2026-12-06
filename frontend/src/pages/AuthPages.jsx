import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { SignIn, SignUp } from "@clerk/react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { apiClient, normalizeError } from "@/services/apiClient";
import { useAppAuth } from "@/components/auth/ClerkAuthProvider";
import { LANGUAGE_OPTIONS, useI18n } from "@/i18n/I18nContext";

const Wrap = ({ children, testId }) => (
  <div data-testid={testId} className="flex min-h-[60vh] items-center justify-center py-6">
    {children}
  </div>
);

export const SignInPage = () => (
  <Wrap testId="sign-in-page">
    <SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" withSignUp />
  </Wrap>
);

export const SignUpPage = () => (
  <Wrap testId="sign-up-page">
    <SignUp routing="path" path="/sign-up" signInUrl="/sign-in" />
  </Wrap>
);

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function AuthForm({ mode }) {
  const isRegister = mode === "register";
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { setLocalSession } = useAppAuth();
  const { lang, setLang, t } = useI18n();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState(lang || "en");
  const [fieldErrors, setFieldErrors] = useState({});
  const [serverError, setServerError] = useState("");
  const [pending, setPending] = useState(false);

  const validate = () => {
    const errs = {};
    const trimmed = email.trim();
    if (!trimmed) errs.email = t("auth.emailRequired");
    else if (!EMAIL_RE.test(trimmed)) errs.email = t("auth.emailInvalid");

    if (!password) errs.password = t("auth.passwordRequired");
    else if (isRegister && password.length < 8) errs.password = t("auth.passwordMin");

    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError("");
    if (!validate()) return;

    setPending(true);
    try {
      const endpoint = isRegister ? "/auth/register" : "/auth/login";
      const { data } = await apiClient.post(endpoint, {
        email: email.trim(),
        password,
        preferred_language: preferredLanguage,
      });
      setLocalSession(data.token);
      setLang(data.user?.preferred_language || preferredLanguage, false);
      qc.setQueryData(["me", data.user.user_id], data.user);
      if (data.user?.role === "admin") {
        navigate("/admin", { replace: true });
      } else if (!data.user?.profile_complete) {
        navigate("/profile", { replace: true });
      } else {
        navigate("/suggestions", { replace: true });
      }
    } catch (err) {
      setServerError(normalizeError(err).message);
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="w-full max-w-md rounded-lg border bg-white p-6" data-testid={isRegister ? "register-page" : "login-page"}>
      <h1 className="text-xl font-semibold text-foreground">
        {isRegister ? t("auth.registerTitle") : t("auth.loginTitle")}
      </h1>
      <p className="mt-1 text-sm text-muted-foreground">
        {isRegister ? t("auth.registerSubtitle") : t("auth.loginSubtitle")}
      </p>

      <form onSubmit={handleSubmit} noValidate className="mt-5 space-y-4">
        <div>
          <label className="block text-sm font-medium text-foreground">
            {t("auth.email")}
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              data-testid="auth-email-input"
              autoComplete="email"
              className="mt-1.5 h-10 w-full rounded-md border bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </label>
          {fieldErrors.email && (
            <p className="mt-1 text-xs text-red-700" data-testid="auth-email-error">{fieldErrors.email}</p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-foreground">
            {t("auth.password")}
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              data-testid="auth-password-input"
              autoComplete={isRegister ? "new-password" : "current-password"}
              className="mt-1.5 h-10 w-full rounded-md border bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </label>
          {fieldErrors.password && (
            <p className="mt-1 text-xs text-red-700" data-testid="auth-password-error">{fieldErrors.password}</p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-foreground">
            {t("auth.preferredLanguage")}
            <select
              value={preferredLanguage}
              onChange={(e) => setPreferredLanguage(e.target.value)}
              data-testid="auth-language-select"
              className="mt-1.5 h-10 w-full rounded-md border bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            >
              {LANGUAGE_OPTIONS.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {serverError && (
          <div role="alert" data-testid="auth-server-error" className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
            {serverError}
          </div>
        )}

        <Button type="submit" className="h-10 w-full" disabled={pending} data-testid="auth-submit-button">
          {pending ? t("common.loading") : isRegister ? t("auth.registerButton") : t("auth.loginButton")}
        </Button>
      </form>

      <p className="mt-4 text-center text-sm text-muted-foreground">
        {isRegister ? t("auth.hasAccount") : t("auth.noAccount")}{" "}
        <Link to={isRegister ? "/login" : "/register"} className="font-medium text-primary hover:underline">
          {isRegister ? t("nav.login") : t("nav.register")}
        </Link>
      </p>
    </div>
  );
}

export const LoginPage = () => (
  <Wrap testId="login-wrap">
    <AuthForm mode="login" />
  </Wrap>
);

export const RegisterPage = () => (
  <Wrap testId="register-wrap">
    <AuthForm mode="register" />
  </Wrap>
);
