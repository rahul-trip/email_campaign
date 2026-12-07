import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronRight, ExternalLink, Flame } from "lucide-react";
import { client, ok, type Schemas } from "../../api/client";
import { ago } from "../../lib/format";
import { isSafeToSend } from "../../lib/status";
import { A } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Block, ErrorState } from "../../ui/core";
import { Notice } from "../../ui/Notice";
import { countryLabel, hasNoEmail, type Row } from "./data";
import { PersonDraft } from "./Draft";

type Lead = Schemas["LeadOut"];

/** Why this person is on LinkedIn: what the record really holds about an email address for them. */
function EmailReason({ lead, row }: { lead: Lead; row: Row }) {
  const { words } = useMode();
  const emails = lead.contacts.find((c) => c.id === row.item.contact_id)?.emails ?? [];
  const first = row.person?.trim().split(/\s+/)[0] ?? `this ${words.contact.toLowerCase()}`;
  const [badge, text] = emails.some((e) => e.email && isSafeToSend(e.status, e.verification_skipped))
    ? [<StatusBadge key="b" kind="verified" label="Email confirmed" />, `We have an email address for ${first} too.`]
    : emails.some((e) => e.status === "catch_all_pending")
      ? [<StatusBadge key="b" kind="working" label="Being checked" />, `An email address for ${first} is still being checked.`]
      : emails.length > 0 || hasNoEmail(row)
        ? [<StatusBadge key="b" kind="check" />, `We couldn't confirm an email address for ${first}.`]
        : [<StatusBadge key="b" kind="unknown" />, `No email address is confirmed for ${first} yet.`];
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {badge}
      <p className="text-small text-ink-2">{text}</p>
    </div>
  );
}

/** An email or note to someone here that is waiting or already sent: said above the message, because it changes what to send. */
function EmailNote({ lead }: { lead: Lead }) {
  const { mode, words } = useMode();
  const person = (id: string) => lead.contacts.find((c) => c.id === id)?.full_name ?? "someone here";
  const waiting = lead.messages.find((m) => m.state === "generated" || m.state === "approved");
  const sent = lead.messages.find((m) => m.state === "sent" || m.sent_at);
  if (!waiting && !sent) return null;
  const kind = mode === "job" ? "note" : "email";
  if (sent) {
    return (
      <Notice tone="warn" title={`Already ${mode === "job" ? "written to" : "emailed"}: ${person(sent.contact_id)}${sent.sent_at ? ` ${ago(sent.sent_at)}` : ""}`}>
        Say so in your message, or write to someone else.
      </Notice>
    );
  }
  return (
    <Notice
      tone="warn"
      title={`${mode === "job" ? "A note" : "An email"} to ${person(waiting!.contact_id)} is ${waiting!.state === "approved" ? "approved and on its way to your drafts" : "waiting for you"}`}
      action={
        waiting!.state === "generated" ? (
          <Link to="/review" search={{ message: waiting!.id } as never} className="inline-flex min-h-8 items-center text-small font-semibold text-primary-on-soft underline-offset-4 hover:underline">
            Open it in {words.toApprove}
          </Link>
        ) : undefined
      }
    >
      Marking a LinkedIn message as sent withdraws {mode === "job" ? "a note" : "an email"} still waiting for review ({words.messages.toLowerCase()} are {kind}s).
    </Notice>
  );
}

/** The company's own facts, folded away under the message. */
function About({ row, people }: { row: Row; people: number }) {
  const { mode, words } = useMode();
  const companyId = row.item.company_id;
  return (
    <details className="card group min-w-0">
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 px-5 py-3 text-small font-semibold text-ink-2 hover:text-ink [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-4 shrink-0 transition-transform duration-150 group-open:rotate-90" aria-hidden />
        About {row.company_name ?? row.domain}
      </summary>
      <div className="space-y-3 border-t border-line px-5 py-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-small text-ink-2">
          <span>
            {words.score} <span className="tnum font-semibold text-ink">{row.fit_score ?? "Not known"}</span>
          </span>
          {row.hot && (
            <span className="inline-flex min-h-6 items-center gap-1 rounded-full bg-attention-soft px-2.5 text-label font-semibold text-attention" title="A fit score above 75">
              <Flame className="size-3.5" aria-hidden /> {mode === "job" ? "Best match" : "Hot"}
            </span>
          )}
          {row.country_code && <span>{countryLabel(row.country_code)}</span>}
          <span>
            {people} {people === 1 ? "person" : "people"} in this list
          </span>
          <a href={`https://${row.domain}`} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-6 items-center gap-1 hover:text-ink hover:underline">
            {row.domain} <ExternalLink className="size-3.5" aria-hidden />
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        </div>
        {row.fit_reason && (
          <p className="text-small text-ink-2">
            <span className="font-semibold text-ink">Why it fits: </span>
            {row.fit_reason}
          </p>
        )}
        <Link to="/leads/$companyId" params={{ companyId }} className="inline-flex min-h-8 items-center text-small font-semibold text-primary-on-soft underline-offset-4 hover:underline">
          Open {words.record.toLowerCase()}
        </Link>
      </div>
    </details>
  );
}

/** The right side: the chosen person's message, then what is known about their company. */
export function Reader({ row, people, readOnly, onChanged, onRestored }: { row: Row; people: number; readOnly: boolean; onChanged: () => void; onRestored: (id: string) => void }) {
  const { words } = useMode();
  const companyId = row.item.company_id;
  // The record page's own query: opening the record afterwards shows it at once.
  const lead = useQuery({ queryKey: ["lead", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}", { params: { path: { company_id: companyId } } })) });
  return (
    <div className="flex min-w-0 flex-col gap-4" data-tour="linkedin-reader">
      <PersonDraft key={row.item.id} row={row} readOnly={readOnly} onChanged={onChanged} onRestored={onRestored}>
        {lead.isPending ? (
          <Block className="h-8" />
        ) : lead.isError ? (
          <ErrorState title={`${A(words.message.toLowerCase())} may already be waiting: we couldn't check`} onRetry={() => void lead.refetch()} />
        ) : (
          <>
            <EmailReason lead={lead.data} row={row} />
            <EmailNote lead={lead.data} />
          </>
        )}
      </PersonDraft>
      <About row={row} people={people} />
    </div>
  );
}
