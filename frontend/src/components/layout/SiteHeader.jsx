import { Link, NavLink } from "react-router-dom";
import { GraduationCap } from "lucide-react";
import { NAV } from "@/constants/testIds";
import { ApiIndicator } from "@/components/layout/ApiIndicator";

export const NAV_ITEMS = [
  { to: "/", label: "Overview", end: true, testId: NAV.overviewLink, mobileTestId: NAV.mobileOverviewTab },
  { to: "/policy", label: "Source policy", testId: NAV.policyLink, mobileTestId: NAV.mobilePolicyTab },
  { to: "/status", label: "System status", testId: NAV.statusLink, mobileTestId: NAV.mobileStatusTab },
];

const linkClass = ({ isActive }) =>
  `rounded-md px-3 py-2 text-sm font-medium transition-colors duration-150 ${
    isActive ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-secondary hover:text-foreground"
  }`;

export const SiteHeader = () => (
  <header className="sticky top-0 z-40 border-b bg-white">
    <div className="tricolor-bar" aria-hidden="true" />
    <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between gap-4 px-4 md:px-6">
      <Link to="/" data-testid={NAV.brandLink} className="flex items-center gap-2.5">
        <span className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-white">
          <GraduationCap className="h-5 w-5" aria-hidden="true" />
        </span>
        <span className="leading-tight">
          <span className="block text-sm font-semibold">Maharashtra Scholarship</span>
          <span className="block text-xs text-muted-foreground">Eligibility Assistant</span>
        </span>
      </Link>
      <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
        {NAV_ITEMS.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={linkClass} data-testid={item.testId}>
            {item.label}
          </NavLink>
        ))}
      </nav>
      <ApiIndicator />
    </div>
  </header>
);
