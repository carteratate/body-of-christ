// A tap-to-expand "What is this?" note: phones cannot hover, so nothing is only in a tooltip.
export function Explain({
  children,
  label = "What is this?",
  testid,
}: {
  children: React.ReactNode;
  label?: string;
  testid?: string;
}) {
  return (
    <details className="explain" data-testid={testid}>
      <summary>{label}</summary>
      <div className="small">{children}</div>
    </details>
  );
}
