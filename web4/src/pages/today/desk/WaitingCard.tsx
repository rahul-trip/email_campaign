import { Link } from "@tanstack/react-router";
import { isViewing, useCurrent } from "../../../app/session";
import { useMailboxState } from "../../../lib/mailboxState";
import { Button, buttonClass, Card } from "../../../ui/core";
import { useApprovePassing, type ReviewItem } from "./api";

/** A note passes my checks when nothing is flagged, no check was skipped and it has no page still to look at (the server checks again). */
export const passes = (i: ReviewItem) => !i.flagged && (i.skips?.length ?? 0) === 0 && (!i.proof_page || i.proof_page.state === "withdrawn");

const labelOf = (i: ReviewItem) => [i.company.name ?? i.company.domain, i.best_role?.title].filter(Boolean).join(" · ");

/**
 * The one soft card of what waits on the person: the best few notes with the reason each fits, and the
 * view's one filled button. Approving saves drafts in the mailbox; nothing is sent.
 */
export function WaitingCard({ items }: { items: ReviewItem[] }) {
  const readOnly = isViewing(useCurrent().workspace);
  const mailbox = useMailboxState();
  const names = Object.fromEntries(items.map((i) => [i.message.id, labelOf(i)]));
  const approve = useApprovePassing(names);
  const passing = items.filter(passes);
  const n = passing.length;
  const blocked = readOnly ? "You are viewing this workspace read-only." : mailbox === "none" || mailbox === "broken" ? "Connect your mailbox first so approved notes can be saved as drafts." : null;
  const result = approve.data;
  return (
    <Card data-testid="desk-waiting" className="overflow-hidden">
      <ul className="divide-y divide-line">
        {items.map((i) => (
          <li key={i.message.id}>
            <Link to="/review" className="flex items-start gap-3 px-4 py-3 hover:bg-surface-2 sm:px-5">
              <span className="min-w-0 flex-1">
                <span className="block text-body font-semibold break-words text-ink">{labelOf(i)}</span>
                {i.reason && <span className="mt-0.5 block text-small text-ink-2">{i.reason}</span>}
                {!passes(i) && <span className="mt-0.5 block text-small text-attention">{i.flagged ? "Flagged: look at it first" : (i.skips?.length ?? 0) ? "Relies on a skipped check" : "Has a page to look at first"}</span>}
              </span>
              {i.company.fit_score != null && (
                <span className="tnum shrink-0 text-body-lg text-ink-2">
                  <span className="sr-only">Fit </span>
                  {i.company.fit_score}
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
      {items.length === 0 && !result && (
        <p className="p-5 text-body text-ink-2">
          No notes are waiting. When I finish one it appears here first.{" "}
          <Link to="/runs" className="font-semibold text-primary hover:underline">
            See searches
          </Link>
        </p>
      )}
      {(items.length > 0 || result) && (
      <div className={items.length ? "space-y-2 border-t border-line p-4 text-center sm:px-5" : "space-y-2 p-4 text-center sm:px-5"}>
        {items.length > 0 && (n > 0 ? (
          <Button variant="primary" className="w-full sm:w-auto" busy={approve.isPending} disabled={Boolean(blocked)} onClick={() => approve.mutate(passing.map((i) => i.message.id))}>
            Approve the {n} that pass my checks
          </Button>
        ) : (
          <Link to="/review" className={buttonClass("primary", "md", "w-full sm:w-auto")}>
            Look at {items.length === 1 ? "it" : `the ${items.length}`} in Approve
          </Link>
        ))}
        {n > 0 && blocked && <p className="text-small text-ink-2">{blocked}</p>}
        {items.length > 0 && n === 0 && <p className="text-small text-ink-2">None passes every check yet, so I will not approve any for you.</p>}
        <p className="text-small text-muted">Nothing is sent until you do. Drafts land in your mailbox.</p>
        {approve.isError && (
          <p role="alert" className="text-small text-error">
            That did not go through. Nothing was approved. Try again, or open Approve.
          </p>
        )}
        {result && (
          <div role="status" data-testid="desk-approved" className="text-small text-ink-2">
            <p>{result.approved ? `Saved ${result.approved} as ${result.approved === 1 ? "a draft" : "drafts"} in your mailbox.` : "Nothing was approved."}</p>
            {result.left.map((l) => (
              <p key={l.name + l.why}>
                Left for you: {l.name}. {l.why}.
              </p>
            ))}
          </div>
        )}
      </div>
      )}
    </Card>
  );
}
