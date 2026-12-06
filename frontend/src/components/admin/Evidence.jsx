export const Evidence = ({ item, testId }) => (
  <div className="mt-2 rounded-md border-l-4 border-primary/60 bg-slate-50 p-3" data-testid={testId}>
    {item.quotation ? <blockquote className="text-sm italic">“{item.quotation}”</blockquote> : <p className="text-sm text-muted-foreground">No quotation</p>}
    <p className="mt-1 text-xs text-muted-foreground">
      {item.source_type === "pdf" ? `PDF page ${item.page_number ?? "?"}` : `Details: ${item.section_heading || "section"}`}
      {item.source_ref && ` · ref ${item.source_ref}`}
      {item.source_url && <> · <a href={item.source_url} target="_blank" rel="noreferrer" className="text-primary hover:underline">source</a></>}
    </p>
  </div>
);
