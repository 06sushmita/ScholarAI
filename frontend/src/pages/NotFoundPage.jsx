import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { NOT_FOUND } from "@/constants/testIds";

export default function NotFoundPage() {
  return (
    <div data-testid={NOT_FOUND.page} className="py-16">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-sm text-muted-foreground">The page you’re looking for doesn’t exist.</p>
      <Button asChild className="mt-6 h-10" data-testid={NOT_FOUND.homeLink}><Link to="/">Back to overview</Link></Button>
    </div>
  );
}
