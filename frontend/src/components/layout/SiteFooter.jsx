import { NAV } from "@/constants/testIds";

export const SiteFooter = () => (
  <footer data-testid={NAV.footer} className="hidden border-t bg-white md:block">
    <div className="mx-auto flex max-w-[1280px] flex-col gap-2 px-6 py-6 text-xs text-muted-foreground md:flex-row md:justify-between">
      <p>Independent assistant. Not an official Government of Maharashtra service. Always confirm on MahaDBT 2.0 before applying.</p>
      <p>Source: mahadbt2.maharashtra.gov.in — scheme “Details” pages only.</p>
    </div>
  </footer>
);
