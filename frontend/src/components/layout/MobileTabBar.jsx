import { NavLink } from "react-router-dom";
import { Activity, Home, ShieldCheck } from "lucide-react";
import { NAV_ITEMS } from "@/components/layout/SiteHeader";

const ICONS = { "/": Home, "/policy": ShieldCheck, "/status": Activity };

export const MobileTabBar = () => (
  <nav aria-label="Mobile" className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-3 border-t bg-white md:hidden">
    {NAV_ITEMS.map(({ to, label, end, mobileTestId }) => {
      const Icon = ICONS[to];
      return (
        <NavLink
          key={to}
          to={to}
          end={end}
          data-testid={mobileTestId}
          className={({ isActive }) =>
            `flex min-h-[56px] flex-col items-center justify-center gap-1 text-xs font-medium ${isActive ? "text-primary" : "text-muted-foreground"}`
          }
        >
          <Icon className="h-5 w-5" aria-hidden="true" />
          {label}
        </NavLink>
      );
    })}
  </nav>
);
