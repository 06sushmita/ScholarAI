export const PipelineStepCard = ({ step, title, description, icon: Icon, delay = 0 }) => (
  <li className="fade-up rounded-lg border bg-white p-5" style={{ animationDelay: `${delay}ms` }}>
    <div className="flex items-center gap-3">
      <span className="flex h-9 w-9 items-center justify-center rounded-md bg-accent text-accent-foreground">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </span>
      <span className="text-xs font-medium text-muted-foreground">Step {step}</span>
    </div>
    <h3 className="mt-4 text-base font-semibold">{title}</h3>
    <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{description}</p>
  </li>
);
