export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="error" role="alert">
      <strong>Could not read the run.</strong> {msg}
    </div>
  );
}
