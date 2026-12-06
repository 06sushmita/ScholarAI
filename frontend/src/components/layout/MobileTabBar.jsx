import { NavLink } from "react-router-dom";
import { Activity, BookOpen, Home, ListChecks, ShieldCheck, User, Users, Gauge, FileSearch, ShieldQuestion, Scale } from "lucide-react";
import { useNavItems } from "@/components/layout/SiteHeader";

const ICONS = { overview: Home, schemes: BookOpen, policy: ShieldCheck, status: Activity, profile: User,
  "admin-schemes": ListChecks, "admin-extraction": Gauge, "admin-users": Users, "admin-processing": FileSearch,
  "admin-rules": ShieldQuestion, "admin-eligibility": Scale };

export const MobileTabBar = () => {
  const items = useNavItems();
  return (
    <nav aria-label="Mobile" className="fixed inset-x-0 bottom-0 z-40 flex overflow-x-auto border-t bg-white lg:hidden">
      {items.map(({ to, label, end, key }) => {
        const Icon = ICONS[key];
        return (
          <NavLink key={key} to={to} end={end} data-testid={`nav-mobile-${key}-tab`}
            className={({ isActive }) => `flex min-h-[56px] min-w-[84px] flex-1 shrink-0 flex-col items-center justify-center gap-1 px-1 text-[11px] font-medium ${isActive ? "text-primary" : "text-muted-foreground"}`}>
            <Icon className="h-5 w-5" aria-hidden="true" />
            <span className="whitespace-nowrap">{label}</span>
          </NavLink>
        );
      })}
    </nav>
  );
};
