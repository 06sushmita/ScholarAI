import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ProvenanceBadge } from "@/components/common/ProvenanceBadge";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { ConditionText, GateList, Highlight, RuleStatus } from "@/components/rules/RuleBits";
import { ruleService } from "@/services/ruleServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime } from "@/utils/format";

const REVIEWABLE = ["AI_DRAFT", "VERIFICATION_PENDING", "VERIFIED", "NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED", "ADMIN_APPROVED"];
const OPERATORS = ["eq", "neq", "in", "not_in", "lt", "lte", "gt", "gte", "between", "is_true", "is_false", "exists"];

const parseValue = (raw) => {
  const t = raw.trim();
  if (t === "") return null;
  if (t === "true" || t === "false") return t === "true";
  if (t.includes(",")) return t.split(",").map((x) => x.trim()).filter(Boolean).map((x) => (x !== "" && !Number.isNaN(Number(x)) ? Number(x) : x));
  return !Number.isNaN(Number(t)) ? Number(t) : t;
};

const NoteDialog = ({ open, onClose, title, confirm, onSubmit, pending, minLength = 3, blocked = false, children, testId }) => {
  const [note, setNote] = useState("");
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid={testId}>
        <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription>Your note is saved in the rule’s audit trail.</DialogDescription></DialogHeader>
        {children}
        <Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note for the audit trail" data-testid={`${testId}-note`} />
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={pending || blocked || note.trim().length < minLength} onClick={() => onSubmit(note)} data-testid={`${testId}-confirm`}>{confirm}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

const EditDialog = ({ rule, open, onClose, onSubmit, pending }) => {
  const c = rule.condition, ev = rule.evidence;
  const [f, setF] = useState({ attribute: c.attribute || "", operator: c.operator || "", value: Array.isArray(c.value) ? c.value.join(", ") : c.value ?? "",
    unit: c.unit || "", mandatory: c.mandatory === true ? "true" : c.mandatory === false ? "false" : "", quotation: ev.quotation || "",
    section_heading: ev.section_heading || "", page_number: ev.page_number ?? "", applicability: c.applicability || "", note: "" });
  const set = (k) => (e) => setF((p) => ({ ...p, [k]: e.target.value }));
  const submit = () => {
    const body = { note: f.note };
    if (f.attribute !== (c.attribute || "")) body.attribute = f.attribute;
    if (f.operator !== (c.operator || "")) body.operator = f.operator;
    const v = parseValue(String(f.value));
    if (JSON.stringify(v) !== JSON.stringify(c.value ?? null)) body.value = v;
    if (f.unit !== (c.unit || "")) body.unit = f.unit || null;
    const m = f.mandatory === "" ? null : f.mandatory === "true";
    if (m !== (c.mandatory ?? null)) body.mandatory = m;
    if (f.applicability !== (c.applicability || "")) body.applicability = f.applicability || null;
    if (f.quotation !== (ev.quotation || "")) body.quotation = f.quotation;
    if (f.section_heading !== (ev.section_heading || "")) body.section_heading = f.section_heading;
    if (String(f.page_number) !== String(ev.page_number ?? "")) body.page_number = f.page_number === "" ? null : Number(f.page_number);
    onSubmit(body);
  };
  const field = (label, el) => <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">{label}{el}</label>;
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl" data-testid="edit-dialog">
        <DialogHeader><DialogTitle>Correct rule (creates a new version)</DialogTitle><DialogDescription>The current version is kept in history. The new version re-runs all six checks and needs approval again.</DialogDescription></DialogHeader>
        <div className="grid gap-3 sm:grid-cols-2">
          {field("Attribute", <Input value={f.attribute} onChange={set("attribute")} data-testid="edit-attribute" />)}
          {field("Operator", <select className="h-9 rounded-md border bg-white px-2 text-sm" value={f.operator} onChange={set("operator")} data-testid="edit-operator">
            {OPERATORS.map((o) => <option key={o} value={o}>{o}</option>)}</select>)}
          {field("Value (comma-separated for lists/ranges)", <Input value={f.value} onChange={set("value")} data-testid="edit-value" />)}
          {field("Unit", <Input value={f.unit} onChange={set("unit")} data-testid="edit-unit" />)}
          {field("Mandatory", <select className="h-9 rounded-md border bg-white px-2 text-sm" value={f.mandatory} onChange={set("mandatory")} data-testid="edit-mandatory">
            <option value="">Unclear</option><option value="true">Mandatory</option><option value="false">Optional</option></select>)}
          {ev.source_type === "pdf"
            ? field("PDF page number", <Input type="number" value={f.page_number} onChange={set("page_number")} data-testid="edit-page" />)
            : field("Section heading", <Input value={f.section_heading} onChange={set("section_heading")} data-testid="edit-section" />)}
        </div>
        {field("Applies to (scheme component, optional)", <Input value={f.applicability} onChange={set("applicability")} placeholder="e.g. special component" data-testid="edit-applicability" />)}
        {field("Exact quotation from the source", <Textarea value={f.quotation} onChange={set("quotation")} data-testid="edit-quotation" />)}
        {field("Reason for the correction", <Textarea value={f.note} onChange={set("note")} data-testid="edit-note" />)}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={pending || f.note.trim().length < 3} onClick={submit} data-testid="edit-confirm">Save as new version</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

const Actions = ({ rule }) => {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [dlg, setDlg] = useState(null);
  const [manual, setManual] = useState(false);
  const m = useMutation({
    mutationFn: ({ fn }) => fn(),
    onSuccess: (r, { msg }) => {
      toast.success(msg); setDlg(null); qc.invalidateQueries({ queryKey: ["rules"] }); qc.invalidateQueries({ queryKey: ["admin"] });
      if (r?.id && r.id !== rule.id) nav(`/admin/rules/${r.id}`);
    },
    onError: (e) => toast.error(normalizeError(e).message),
  });
  const s = rule.status, head = rule.is_head;
  const go = (fn, msg) => m.mutate({ fn, msg });
  const g5 = (rule.gates || []).find((g) => g.gate === 5);
  const notEvaluable = (g5?.issues || []).some((i) => ["attribute_not_deterministically_evaluable", "operator_unclear"].includes(i));
  const correctionOpen = !!rule.correction_request?.open;
  const blockReason = notEvaluable ? "This condition cannot be checked automatically. Use “Correct rule” to turn it into a structured condition."
    : correctionOpen ? "A correction was requested. Use “Correct rule” to create a corrected version." : null;
  const isQuarantined =
    ["QUARANTINED", "CONFLICT_DETECTED", "VERIFICATION_FAILED"].includes(s) ||
    (rule.gates || []).some((g) => g.result === "fail");
  const canApprove = head && (s === "VERIFIED" || s === "NEEDS_MANUAL_REVIEW") && !blockReason && !isQuarantined;
  return (
    <div className="flex max-w-xl flex-wrap gap-2" data-testid="rule-actions">
      {isQuarantined && (
        <p className="w-full rounded-md bg-slate-100 p-2 text-xs text-slate-700" data-testid="quarantined-warning">
          This rule set is quarantined and cannot be approved.
        </p>
      )}
      {blockReason && head && ["VERIFIED", "NEEDS_MANUAL_REVIEW"].includes(s) && <p className="w-full rounded-md bg-amber-50 p-2 text-xs text-amber-900" data-testid="approve-blocked-reason">{blockReason}</p>}
      <Button
        size="sm"
        onClick={() => setDlg("approve")}
        disabled={!canApprove || m.isPending}
        data-testid="action-approve"
      >
        Approve
      </Button>
      {(s === "ADMIN_APPROVED" || (s === "INACTIVE" && !rule.paused_reason)) && <Button size="sm" onClick={() => go(() => ruleService.activate(rule.id), "Rule is now active")} disabled={m.isPending} data-testid="action-activate">Activate</Button>}
      {s === "ACTIVE" && <Button size="sm" variant="outline" onClick={() => setDlg("deactivate")} data-testid="action-deactivate">Deactivate</Button>}
      {head && [...REVIEWABLE, "REJECTED"].includes(s) && <Button size="sm" variant="outline" onClick={() => go(() => ruleService.verify(rule.id), "Checks re-run")} disabled={m.isPending || (s === "REJECTED" && rule.rejected_by !== "verification_gates") || s === "ADMIN_APPROVED"} data-testid="action-verify">Re-run checks</Button>}
      {head && s !== "SUPERSEDED" && <Button size="sm" variant="outline" onClick={() => setDlg("edit")} data-testid="action-edit">Correct rule</Button>}
      {head && [...REVIEWABLE, "REJECTED"].includes(s) && <Button size="sm" variant="outline" onClick={() => setDlg("correction")} data-testid="action-request-correction">Request correction</Button>}
      {correctionOpen && <Button size="sm" variant="outline" onClick={() => setDlg("close-correction")} data-testid="action-close-correction">Close correction request</Button>}
      {head && REVIEWABLE.includes(s) && s !== "NEEDS_MANUAL_REVIEW" && <Button size="sm" variant="outline" onClick={() => setDlg("manual")} data-testid="action-manual-review">Mark for manual review</Button>}
      {REVIEWABLE.includes(s) && <Button size="sm" variant="destructive" onClick={() => setDlg("reject")} data-testid="action-reject">Reject</Button>}

      <NoteDialog open={dlg === "approve"} onClose={() => { setDlg(null); setManual(false); }} title="Approve this rule" confirm="Approve" testId="approve-dialog" pending={m.isPending}
        minLength={s === "NEEDS_MANUAL_REVIEW" ? 10 : 0} blocked={s === "NEEDS_MANUAL_REVIEW" && !manual}
        onSubmit={(note) => go(() => ruleService.approve(rule.id, { note: note || null, manual_verification: manual }), "Rule approved")}>
        {s === "NEEDS_MANUAL_REVIEW" && (
          <label className="flex items-start gap-2 rounded-md bg-amber-50 p-3 text-sm text-amber-900">
            <Checkbox checked={manual} onCheckedChange={(v) => setManual(!!v)} data-testid="approve-manual-checkbox" />
            I checked this rule against the original source myself and confirm it is correct. A note of at least 10 characters is required.
          </label>)}
      </NoteDialog>
      <NoteDialog open={dlg === "reject"} onClose={() => setDlg(null)} title="Reject this rule" confirm="Reject" testId="reject-dialog" pending={m.isPending}
        onSubmit={(note) => go(() => ruleService.reject(rule.id, note), "Rule rejected")} />
      <NoteDialog open={dlg === "correction"} onClose={() => setDlg(null)} title="Request a correction" confirm="Request" testId="correction-dialog" pending={m.isPending}
        onSubmit={(note) => go(() => ruleService.requestCorrection(rule.id, note), "Correction requested")} />
      <NoteDialog open={dlg === "close-correction"} onClose={() => setDlg(null)} title="Close the correction request (no change needed)" confirm="Close request" testId="close-correction-dialog" pending={m.isPending}
        onSubmit={(note) => go(() => ruleService.closeCorrection(rule.id, note), "Correction request closed")} />
      <NoteDialog open={dlg === "manual"} onClose={() => setDlg(null)} title="Mark for manual review" confirm="Mark" testId="manual-dialog" pending={m.isPending}
        onSubmit={(note) => go(() => ruleService.manualReview(rule.id, note), "Marked for manual review")} />
      <NoteDialog open={dlg === "deactivate"} onClose={() => setDlg(null)} title="Deactivate this rule" confirm="Deactivate" testId="deactivate-dialog" pending={m.isPending}
        onSubmit={(note) => go(() => ruleService.deactivate(rule.id, note), "Rule deactivated")} />
      {dlg === "edit" && <EditDialog rule={rule} open onClose={() => setDlg(null)} pending={m.isPending}
        onSubmit={(body) => go(() => ruleService.edit(rule.id, body), "New version created and checked")} />}
    </div>
  );
};

const DetailsCompare = ({ rule, evidence }) => {
  const content = evidence.details_content;
  const latest = evidence.latest_details_content;
  if (rule.evidence.source_type !== "details_page") return <p className="text-sm text-muted-foreground">This rule’s evidence is a supplementary PDF; see the Documents tab. Details content (primary source) is shown for context.</p>;
  if (!content) return <p className="rounded-md bg-red-50 p-3 text-sm text-red-800" data-testid="details-missing">The cited Details content version (v{rule.evidence.source_content_version ?? "?"}) is not available.</p>;
  return (
    <div className="grid gap-4 lg:grid-cols-2" data-testid="details-compare">
      <div className="rounded-lg border bg-white p-4">
        <p className="text-xs font-medium uppercase text-muted-foreground">Rule evidence</p>
        <blockquote className="mt-2 border-l-4 border-primary/60 pl-3 text-sm italic">“{rule.evidence.quotation}”</blockquote>
        <p className="mt-2 text-xs text-muted-foreground">Section: {rule.evidence.section_heading || "—"} · Details v{rule.evidence.source_content_version}</p>
        {rule.condition.original_wording && <p className="mt-2 text-xs">AI wording: {rule.condition.original_wording}</p>}
      </div>
      <div className="rounded-lg border bg-white p-4">
        <p className="text-xs font-medium uppercase text-muted-foreground">Original Details page · v{content.version} · {formatDateTime(content.extracted_at)}</p>
        <a href={content.source_url} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 break-all text-xs text-primary hover:underline">{content.source_url}<ExternalLink className="h-3 w-3" /></a>
        <div className="mt-3 space-y-3">
          {(content.sections || []).map((s, i) => {
            const cited = (s.heading || "").trim().toLowerCase() === (rule.evidence.section_heading || "").trim().toLowerCase();
            return (
              <section key={i} className={`rounded-md p-3 ${cited ? "border-2 border-primary/50 bg-sky-50" : "border"}`} data-testid={`details-section-${i}`}>
                <h4 className="text-sm font-semibold">{s.heading || "Untitled section"} {cited && <span className="ml-1 text-xs font-normal text-primary">(cited)</span>}</h4>
                <p className="mt-1 whitespace-pre-wrap text-sm"><Highlight text={s.text} quote={rule.evidence.quotation} /></p>
              </section>
            );
          })}
        </div>
        {latest && <p className="mt-3 rounded-md bg-amber-50 p-2 text-xs text-amber-900" data-testid="newer-version-note">A newer Details version (v{latest.version}) exists. This rule must be re-verified against it.</p>}
      </div>
    </div>
  );
};

const DocumentsEvidence = ({ rule, evidence }) => (
  <div className="space-y-3" data-testid="documents-evidence">
    {evidence.document ? (
      <div className="rounded-lg border bg-white p-4">
        <p className="text-sm font-medium">{evidence.document.title || "Document"} · extraction v{rule.evidence.document_extraction_version} {evidence.document.linked === false && <span className="text-red-700">(no longer linked)</span>}</p>
        <a href={evidence.document.url} target="_blank" rel="noreferrer" className="break-all text-xs text-primary hover:underline">{evidence.document.url}</a>
        <div className="mt-3 space-y-2">
          {evidence.document_pages.map((p) => (
            <div key={p.page_number} className={`rounded-md p-3 ${p.page_number === rule.evidence.page_number ? "border-2 border-primary/50 bg-sky-50" : "border"}`} data-testid={`doc-page-${p.page_number}`}>
              <p className="text-xs font-semibold">Page {p.page_number} {p.page_number === rule.evidence.page_number && <span className="font-normal text-primary">(cited)</span>}</p>
              <p className="mt-1 whitespace-pre-wrap text-sm"><Highlight text={p.text} quote={rule.evidence.quotation} /></p>
            </div>
          ))}
        </div>
      </div>
    ) : <p className="text-sm text-muted-foreground">This rule’s evidence is the Details page (no PDF required).</p>}
    <div className="rounded-lg border bg-white p-4">
      <p className="text-xs font-medium uppercase text-muted-foreground">Documents linked from this scheme’s Details page</p>
      {evidence.supplementary_documents.length === 0 ? <p className="mt-1 text-sm" data-testid="no-linked-docs">None — the Details page is the complete source for this scheme.</p> :
        <ul className="mt-2 space-y-1 text-sm">{evidence.supplementary_documents.map((d) => <li key={d.id}>{d.title || d.url} · {d.processing_status || "pending"} {d.linked === false && "· unlinked"}</li>)}</ul>}
    </div>
  </div>
);

const Versions = ({ versions, current }) => (
  <div className="overflow-x-auto rounded-lg border bg-white" data-testid="versions-table">
    <table className="w-full min-w-[720px] text-sm">
      <thead className="bg-slate-50 text-left text-xs text-muted-foreground"><tr><th className="p-2">Version</th><th className="p-2">Status</th><th className="p-2">Condition</th><th className="p-2">Source ver.</th><th className="p-2">Origin</th><th className="p-2">Approved</th></tr></thead>
      <tbody>{versions.map((v) => (
        <tr key={v.id} className={`border-t ${v.id === current ? "bg-sky-50" : ""}`}>
          <td className="p-2"><Link className="text-primary hover:underline" to={`/admin/rules/${v.id}`}>v{v.version}</Link>{v.is_head && <span className="ml-1 text-xs text-muted-foreground">latest</span>}</td>
          <td className="p-2"><RuleStatus status={v.status} /></td><td className="p-2"><ConditionText c={v.condition} /></td>
          <td className="p-2 text-xs">{v.evidence?.source_content_version ? `v${v.evidence.source_content_version}` : "PDF"}</td>
          <td className="p-2 text-xs">{v.origin?.created_from?.replace(/_/g, " ")}</td>
          <td className="p-2 text-xs">{v.approval?.approved_at ? `${v.approval.approved_by_email || v.approval.approved_by} · ${formatDateTime(v.approval.approved_at)}` : "—"}</td>
        </tr>))}</tbody>
    </table>
  </div>
);

const History = ({ items }) => (
  <ol className="space-y-2" data-testid="audit-trail">
    {items.map((h) => (
      <li key={h.id} className="rounded-md border bg-white p-3 text-sm">
        <p><span className="font-medium">{h.action.replace(/_/g, " ")}</span> · v{h.version} {h.from_status && `· ${h.from_status} → ${h.to_status}`}</p>
        <p className="text-xs text-muted-foreground">{formatDateTime(h.at)} · {h.actor_email || h.actor}</p>
        {h.note && <p className="mt-1 text-xs">“{h.note}”</p>}
      </li>))}
  </ol>
);

const s_ = (rule) => rule.status === "NEEDS_MANUAL_REVIEW";

export default function AdminRuleDetailPage() {
  const { ruleId } = useParams();
  const q = useQuery({ queryKey: ["rules", "detail", ruleId], queryFn: () => ruleService.detail(ruleId) });
  if (q.isLoading) return <LoadingState />;
  if (q.isError) return <ErrorState title="Could not load rule" message={normalizeError(q.error).message} onRetry={q.refetch} />;
  const { rule, scheme, evidence, versions, history, conflicts } = q.data;
  const openConflicts = conflicts.filter((c) => c.status === "open");
  return (
    <div data-testid="admin-rule-detail-page">
      <Link to="/admin/rules" className="mb-3 inline-flex items-center text-sm text-primary hover:underline" data-testid="rule-back-link"><ArrowLeft className="mr-1 h-4 w-4" />All rules</Link>
      <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight" data-testid="rule-title">{rule.rule_name || "Untitled rule"} <span className="text-base font-normal text-muted-foreground">v{rule.version}</span></h1>
          <p className="mt-1 text-sm text-muted-foreground">{scheme.name} · {scheme.category} · {scheme.department}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <RuleStatus status={rule.status} testId="rule-detail-status" />
            {scheme.data_provenance === "sample" && <ProvenanceBadge kind="sample" testId="rule-sample-badge" />}
            {!rule.is_head && <span className="text-xs text-amber-800">Older version — a newer version exists</span>}
            {rule.paused_reason && <span className="text-xs text-amber-800" data-testid="rule-paused">Paused: {rule.paused_reason.replace(/_/g, " ")}</span>}
          </div>
          <div className="mt-2"><ConditionText c={rule.condition} className="text-sm" /></div>
          {rule.admin_review_flag?.note && s_(rule) && <p className="mt-2 rounded-md bg-amber-50 p-2 text-xs text-amber-900" data-testid="rule-review-flag">Marked for manual review: {rule.admin_review_flag.note}</p>}
          {rule.correction_request?.open && <p className="mt-2 rounded-md bg-amber-50 p-2 text-xs text-amber-900">Correction requested: {rule.correction_request.note}</p>}
          {openConflicts.length > 0 && <p className="mt-2 rounded-md bg-red-50 p-2 text-xs text-red-800" data-testid="rule-open-conflict">Open conflict: {openConflicts.map((c) => c.kind.replace(/_/g, " ")).join(", ")} — resolve it on the Conflicts tab of the rules page.</p>}
          {rule.approval?.approved_at && <p className="mt-2 text-xs text-muted-foreground" data-testid="rule-approval">Approved by {rule.approval.approved_by_email || rule.approval.approved_by} on {formatDateTime(rule.approval.approved_at)}{rule.approval.manual_verification && " (manual verification)"}</p>}
        </div>
        <Actions rule={rule} />
      </div>
      <div className="mb-6 grid gap-4 lg:grid-cols-2" data-testid="rule-tree-evidence-split">
        <section className="rounded-lg border bg-white p-4" data-testid="rule-tree-panel">
          <h2 className="text-sm font-semibold">Rule tree (AND / OR / NOT)</h2>
          <div className="mt-3 rounded-md border bg-slate-50 p-3 text-xs">
            <span className="inline-block rounded bg-blue-100 px-2 py-0.5 font-semibold text-blue-900">
              {rule.condition?.logic || "AND"}
            </span>
            <ul className="mt-2 space-y-1.5 border-l-2 border-blue-200 pl-3">
              <li className="rounded border border-primary/40 bg-white p-2">
                <ConditionText c={rule.condition} />
              </li>
            </ul>
          </div>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            <span className="rounded border bg-slate-50 px-2 py-0.5" data-testid="flag-coverage">
              Coverage: {(rule.gates || []).find((g) => g.gate === 2)?.result === "pass" ? "verified" : "needs check"}
            </span>
            <span className="rounded border bg-slate-50 px-2 py-0.5" data-testid="flag-ab-disagreement">
              A/B disagreement: {rule.origin?.ab_disagreement || (rule.gates || []).some((g) => (g.issues || []).includes("ab_disagreement")) ? "yes" : "none"}
            </span>
          </div>
        </section>

        <section className="rounded-lg border bg-white p-4" data-testid="selected-condition-evidence-panel">
          <h2 className="text-sm font-semibold">Selected condition evidence</h2>
          <div className="mt-3">
            {rule.evidence ? (
              <div className="space-y-2 text-xs">
                <blockquote className="border-l-2 border-primary/50 pl-3 italic text-slate-700">
                  “{rule.evidence.quotation || "No quote recorded"}”
                </blockquote>
                <p className="text-muted-foreground">
                  Page: {rule.evidence.page_number ?? "—"} · Clause: {rule.evidence.section_heading || "—"}
                </p>
                {rule.evidence.source_url && (
                  <a href={rule.evidence.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
                    Official source <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">No source evidence attached.</p>
            )}
          </div>
        </section>
      </div>

      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <div><h2 className="mb-2 text-sm font-semibold">Verification checks</h2><GateList gates={rule.gates} /></div>
        <Tabs defaultValue="details">
          <TabsList className="mb-3 flex h-auto flex-wrap justify-start">
            <TabsTrigger value="details" data-testid="tab-details">Details page</TabsTrigger>
            <TabsTrigger value="documents" data-testid="tab-documents">Documents</TabsTrigger>
            <TabsTrigger value="versions" data-testid="tab-versions">Versions ({versions.length})</TabsTrigger>
            <TabsTrigger value="history" data-testid="tab-history">Audit trail</TabsTrigger>
          </TabsList>
          <TabsContent value="details"><DetailsCompare rule={rule} evidence={evidence} /></TabsContent>
          <TabsContent value="documents"><DocumentsEvidence rule={rule} evidence={evidence} /></TabsContent>
          <TabsContent value="versions"><Versions versions={versions} current={rule.id} /></TabsContent>
          <TabsContent value="history"><History items={history} /></TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
