import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ProcessingActions } from "@/components/admin/ProcessingActions";
import { CandidatesPanel, ContentPanel, DocumentsPanel, DraftsPanel, UnmappedPanel } from "@/components/admin/ReviewPanels";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";

const TABS = [
  { key: "content", label: "Details content", fn: adminService.extractedContent, Panel: ContentPanel },
  { key: "documents", label: "Documents & pages", fn: adminService.documents, Panel: DocumentsPanel },
  { key: "candidates", label: "Candidates", fn: adminService.ruleDrafts, Panel: CandidatesPanel, qk: "drafts" },
  { key: "drafts", label: "Rule drafts", fn: adminService.ruleDrafts, Panel: DraftsPanel },
  { key: "unmapped", label: "Unresolved", fn: adminService.unmapped, Panel: UnmappedPanel },
];

const TabBody = ({ id, t }) => {
  const q = useQuery({ queryKey: ["admin", "review", t.qk || t.key, id], queryFn: () => t.fn(id), refetchInterval: 5000 });
  if (q.isLoading) return <LoadingState />;
  if (q.isError) return <ErrorState title="Could not load" message={normalizeError(q.error).message} onRetry={q.refetch} />;
  return <t.Panel data={q.data} />;
};

export default function AdminSchemeReviewPage() {
  const { schemeId } = useParams();
  const c = useQuery({ queryKey: ["admin", "review", "content", schemeId], queryFn: () => adminService.extractedContent(schemeId) });
  return (
    <div data-testid="admin-scheme-review-page">
      <Link to="/admin/processing" className="mb-3 inline-flex items-center text-sm text-primary hover:underline" data-testid="review-back-link">
        <ArrowLeft className="mr-1 h-4 w-4" aria-hidden="true" />All schemes</Link>
      <PageHeader title={c.data?.scheme?.name || "Scheme review"} description="Evidence-backed drafts for admin inspection. Nothing here decides eligibility." />
      <div className="mb-5"><ProcessingActions schemeId={schemeId} /></div>
      <Tabs defaultValue="content">
        <TabsList className="mb-4 flex h-auto flex-wrap justify-start">
          {TABS.map((t) => <TabsTrigger key={t.key} value={t.key} data-testid={`review-tab-${t.key}`}>{t.label}</TabsTrigger>)}
        </TabsList>
        {TABS.map((t) => <TabsContent key={t.key} value={t.key}><TabBody id={schemeId} t={t} /></TabsContent>)}
      </Tabs>
    </div>
  );
}
