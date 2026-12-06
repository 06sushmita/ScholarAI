import { Link, NavLink, useNavigate } from "react-router-dom";
import { GraduationCap, LogOut, User } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { NAV } from "@/constants/testIds";
import { ApiIndicator } from "@/components/layout/ApiIndicator";
import { useMe } from "@/hooks/useMe";
import { useAppAuth } from "@/components/auth/ClerkAuthProvider";
import { LANGUAGE_OPTIONS, useI18n } from "@/i18n/I18nContext";

export const useNavItems = () => {
  const me = useMe();
  const { isSignedIn } = useAppAuth();
  const { t } = useI18n();

  const base = [
    { to: "/", label: t("nav.overview"), end: true, key: "overview" },
    { to: "/schemes", label: t("nav.schemes"), key: "schemes" },
  ];

  if (!isSignedIn || !me.data) return base;

  if (me.data.role === "admin") {
    return [
      ...base,
      { to: "/admin", label: t("nav.adminOverview"), end: true, key: "admin-overview" },
      { to: "/admin/discovery", label: t("nav.adminDiscovery"), key: "admin-discovery" },
      { to: "/admin/schemes", label: t("nav.adminSchemes"), key: "admin-schemes" },
      { to: "/admin/rules", label: t("nav.adminRules"), key: "admin-rules" },
    ];
  }

  return [
    ...base,
    { to: "/suggestions", label: t("nav.suggestions"), key: "suggestions" },
    { to: "/profile", label: t("nav.profile"), key: "profile" },
    { to: "/documents-checklist", label: t("nav.checklist"), key: "checklist" },
  ];
};

const linkClass = ({ isActive }) =>
  `whitespace-nowrap rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors duration-150 ${
    isActive ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-secondary hover:text-foreground"
  }`;

export const SiteHeader = () => {
  const items = useNavItems();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { isSignedIn, signOut } = useAppAuth();
  const me = useMe();
  const { lang, setLang, t } = useI18n();

  const handleLogout = async () => {
    await signOut();
    qc.clear();
    navigate("/", { replace: true });
  };

  return (
    <header className="sticky top-0 z-40 border-b bg-white">
      <div className="tricolor-bar" aria-hidden="true" />
      <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between gap-3 px-4 md:px-6">
        <Link to="/" data-testid={NAV.brandLink} className="flex shrink-0 items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-white">
            <GraduationCap className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="hidden leading-tight sm:block">
            <span className="block text-sm font-semibold">{t("app.title")}</span>
            <span className="block text-xs text-muted-foreground">{t("app.subtitle")}</span>
          </span>
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-0.5 overflow-x-auto lg:flex">
          {items.map((item) => (
            <NavLink key={item.key} to={item.to} end={item.end} className={linkClass} data-testid={`nav-${item.key}-link`}>
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="flex items-center gap-2 sm:gap-3">
          <span className="hidden md:block"><ApiIndicator /></span>

          <label className="sr-only" htmlFor="header-lang-select">{t("common.language")}</label>
          <select
            id="header-lang-select"
            data-testid="header-language-select"
            value={lang}
            onChange={(e) => setLang(e.target.value)}
            aria-label={t("common.language")}
            className="h-9 rounded-md border bg-white px-2 text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-primary"
          >
            {LANGUAGE_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                {opt.label}
              </option>
            ))}
          </select>

          {!isSignedIn ? (
            <div className="flex items-center gap-2">
              <Button asChild variant="outline" size="sm" className="h-9" data-testid="header-login-button">
                <Link to="/sign-in">{t("nav.login")}</Link>
              </Button>
              <Button asChild size="sm" className="hidden h-9 sm:inline-flex" data-testid="header-register-button">
                <Link to="/sign-up">{t("nav.register")}</Link>
              </Button>
            </div>
          ) : (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="sm" className="h-9 gap-2" data-testid="header-user-menu-button">
                  <User className="h-4 w-4" aria-hidden="true" />
                  <span className="hidden max-w-[140px] truncate sm:inline">{me.data?.email || "Account"}</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-48">
                {me.data?.role === "admin" ? (
                  <DropdownMenuItem asChild>
                    <Link to="/admin" data-testid="menu-admin-link">{t("nav.admin")}</Link>
                  </DropdownMenuItem>
                ) : (
                  <>
                    <DropdownMenuItem asChild>
                      <Link to="/profile" data-testid="menu-profile-link">{t("nav.profile")}</Link>
                    </DropdownMenuItem>
                    <DropdownMenuItem asChild>
                      <Link to="/suggestions" data-testid="menu-suggestions-link">{t("nav.suggestions")}</Link>
                    </DropdownMenuItem>
                    <DropdownMenuItem asChild>
                      <Link to="/documents-checklist" data-testid="menu-checklist-link">{t("nav.checklist")}</Link>
                    </DropdownMenuItem>
                  </>
                )}
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={handleLogout} data-testid="menu-logout-button" className="text-red-700">
                  <LogOut className="mr-2 h-4 w-4" aria-hidden="true" />
                  {t("nav.logout")}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
      </div>
    </header>
  );
};
