import { Link } from "@tanstack/react-router";

/**
 * How much I do alone. Two real positions only: "Ask first" (every note waits for the person) and
 * "Auto for routine" (the workspace setting that approves cold notes). A job seeker's notes link a
 * public page that only an approval publishes, so the second is never available here and says why.
 * Nothing is ever sent for the person: approving saves a draft in the mailbox.
 */
export function Ruler() {
  return (
    <section aria-labelledby="desk-ruler" data-testid="desk-ruler">
      <h2 id="desk-ruler" className="mb-3 text-label font-semibold tracking-wide text-muted uppercase">
        How much I do alone
      </h2>
      <div role="radiogroup" aria-labelledby="desk-ruler" className="relative grid grid-cols-2 items-start">
        <span aria-hidden className="absolute top-[9px] right-2 left-2 h-px bg-line-strong" />
        <button type="button" role="radio" aria-checked="true" className="relative flex flex-col items-start gap-2 text-left">
          <span aria-hidden className="size-[18px] rounded-full border-2 border-primary bg-primary" />
          <span className="text-small font-semibold text-primary">Ask first</span>
        </button>
        <button type="button" role="radio" aria-checked="false" aria-disabled="true" aria-describedby="desk-ruler-why" className="relative flex cursor-not-allowed flex-col items-end gap-2 text-right opacity-60">
          <span aria-hidden className="size-[18px] rounded-full border-2 border-line-strong bg-surface" />
          <span className="text-small text-ink-2">Auto for routine</span>
        </button>
      </div>
      <p id="desk-ruler-why" className="mt-2 text-small text-muted">
        Your notes always wait for you: each links a public page, and only your approval publishes it. Hot matches wait for you in any case.{" "}
        <Link to="/settings" search={{ tab: "limits" } as never} className="font-medium text-primary underline underline-offset-2">
          Limits
        </Link>
      </p>
    </section>
  );
}
