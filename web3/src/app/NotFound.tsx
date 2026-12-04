/** What an unknown address shows, and what a page for the other kind of workspace shows instead. */
export function NotFound() {
  return (
    <div className="card mx-auto mt-10 max-w-lg p-8 text-center">
      <div className="text-heading font-semibold text-ink">This page does not exist</div>
      <p className="mt-1 text-body text-muted">The address may be old or mistyped. Use the menu, or press ⌘K to find what you need.</p>
    </div>
  );
}
