const METRICS = [
  ["categories", "Categories"], ["total", "Schemes discovered"], ["extracted", "Extracted"], ["partially_extracted", "Partially extracted"],
  ["failed", "Failed / inaccessible"], ["awaiting_retry", "Awaiting retry"], ["awaiting_review", "Awaiting manual review"], ["no_linked_documents", "No linked documents"],
];
const COLS = METRICS.slice(1);

export const DashboardTotals = ({ totals }) => (
  <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-slate-200 sm:grid-cols-4" data-testid="extraction-totals">
    {METRICS.map(([k, label]) => (
      <div key={k} className="bg-white p-3"><dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="tnum text-xl font-semibold" data-testid={`extraction-total-${k}`}>{totals[k] ?? 0}</dd></div>
    ))}
  </dl>
);

export const CategoryTable = ({ categories }) => {
  if (!categories.length) {
    return <p className="p-4 text-sm text-muted-foreground" data-testid="category-table-empty">No categories discovered yet. Run discovery to read the categories from the MahaDBT homepage.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[960px] text-sm" data-testid="category-table">
        <thead className="bg-slate-50 text-left text-xs text-muted-foreground"><tr>
          <th className="p-3">Category</th><th className="p-3">Pages</th>
          {COLS.map(([k, label]) => <th key={k} className="p-3 text-right">{label}</th>)}</tr></thead>
        <tbody>
          {categories.map((c) => (
            <tr key={c.id || c.name} className="border-t" data-testid={`category-row-${c.id || c.name}`}>
              <td className="p-3"><p className="font-medium">{c.name}</p>
                <p className="text-xs text-muted-foreground">{c.source === "configured" ? "configured seed" : c.source ? "from homepage" : ""}{c.extraction_method === "browser" ? " · browser rendered" : ""}{c.status === "unavailable" ? " · listing unavailable" : ""}</p></td>
              <td className="tnum p-3 text-xs">{c.page_count ?? "—"}</td>
              {COLS.map(([k]) => <td key={k} className="tnum p-3 text-right">{c.counts[k]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
