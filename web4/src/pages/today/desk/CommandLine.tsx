/** "Tell me what to do": not built yet, so it is visible and off, with no pretend replies. */
export function CommandLine() {
  return (
    <div>
      <label htmlFor="desk-command" className="sr-only">
        Tell me what to do
      </label>
      <input id="desk-command" disabled placeholder="Tell me what to do… (coming soon)" className="min-h-11 w-full rounded-control border border-line-strong bg-surface px-4 text-body text-ink placeholder:text-faint disabled:cursor-not-allowed disabled:opacity-70" />
    </div>
  );
}
