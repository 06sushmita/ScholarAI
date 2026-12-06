import { Link, NavLink } from "react-router-dom";
import { GraduationCap } from "lucide-react";
import { Show, SignInButton, UserButton } from "@clerk/react";
import { Button } from "@/components/ui/button";
import { NAV } from "@/constants/testIds";
import { ApiIndicator } from "@/components/layout/ApiIndicator";
import { useMe } from "@/hooks/useMe";

const BASE_ITEMS = [
  { to: "/", label: "Overview", end: true, key: "overview" },
  { to: "/schemes", label: "Schemes", key: "schemes" },
  { to: "/policy", label: "Source policy", key: "policy" },
  { to: "/status", label: "System status", key: "status" },
];
const ROLE_ITEMS = {
  student: [{ to: "/profile", label: "My profile", key: "profile" }],
  admin: [
    { to: "/admin/schemes", label: "Scheme monitor", key: "admin-schemes" },
    { to: "/admin/extraction", label: "Extraction", key: "admin-extraction" },
    { to: "/admin/processing", label: "Rule drafts", key: "admin-processing" },
    { to: "/admin/rules", label: "Rules", key: "admin-rules" },
    { to: "/admin/eligibility", label: "Eligibility", key: "admin-eligibility" },
    { to: "/admin/users", label: "Users", key: "admin-users" },
  ],
};

export const useNavItems = () => {
  const me = useMe();
  return [...BASE_ITEMS, ...(ROLE_ITEMS[me.data?.role] || [])];
};

const linkClass = ({ isActive }) =>
  `whitespace-nowrap rounded-md px-2 py-2 text-[13px] font-medium transition-colors duration-150 ${
    isActive ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-secondary hover:text-foreground"
  }`;

export const SiteHeader = () => {
  const items = useNavItems();
  return (
    <header className="sticky top-0 z-40 border-b bg-white">
      <div className="tricolor-bar" aria-hidden="true" />
      <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between gap-4 px-4 md:px-6">
        <Link to="/" data-testid={NAV.brandLink} className="flex shrink-0 items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-white">
            <GraduationCap className="h-5 w-5" aria-hidden="true" />
          </span>
          <span className="hidden leading-tight sm:block">
            <span className="block text-sm font-semibold">Maharashtra Scholarship</span>
            <span className="block text-xs text-muted-foreground">Eligibility Assistant</span>
          </span>
        </Link>
        <nav aria-label="Primary" className="hidden items-center gap-0.5 overflow-x-auto lg:flex">
          {items.map((item) => (
            <NavLink key={item.key} to={item.to} end={item.end} className={linkClass} data-testid={`nav-${item.key}-link`}>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center gap-3">
          <span className="hidden sm:block"><ApiIndicator /></span>
          <Show when="signed-out">
            <SignInButton><Button size="sm" className="h-9" data-testid="header-sign-in-button">Sign in</Button></SignInButton>
          </Show>
          <Show when="signed-in"><span data-testid="header-user-button"><UserButton /></span></Show>
        </div>
      </div>
    </header>
  );
};
