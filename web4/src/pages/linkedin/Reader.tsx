import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight, ExternalLink, Flame } from "lucide-react";
import type { ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { ago, shortDay } from "../../lib/format";
import { isSafeToSend } from "../../lib/status";
import { useTrack } from "../../lib/track";
import { A } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { CompanyLinks, PersonLinks } from "../../ui/Connections";
import { Block, Button, ErrorState } from "../../ui/core";
import { Notice } from "../../ui/Notice";
import { countryLabel, hasNoEmail, type Row } from "./data";
import { PersonDraft } from "./Draft";

type Lead = Schemas["LeadOut"];

/** Why this person is on LinkedIn: what the record really holds about an email address for them. */
function EmailReason({ lead, row, readOnly }: { lead: Lead; row: Row; readOnly: boolean }) {
  const { words } = useMode();
  const { corporate } = useTrack();
  const queryClient = useQueryClient();
  const again = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/retry-email", { params: { path: { contact_id: row.item.contact_id } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["lead", row.item.company_id] }),
  });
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
      {corporate && !readOnly && emails.some((e) => e.status === "catch_all_unverified") && !emails.some((e) => e.email && isSafeToSend(e.status, e.verification_skipped)) &&
        (again.isSuccess ? (
          <p role="status" className="text-small text-ink-2">Looking for the address again.</p>
        ) : (
          <Button size="sm" variant="tertiary" busy={again.isPending} onClick={() => again.mutate()}>
            Find address again
          </Button>
        ))}
      {again.isError && <p role="alert" className="text-small text-error">That did not start. Try again.</p>}
    </div>
  );
}

/** A person the search did not place at the company, or who has left: say so before anything is sent. */
function Placement({ lead, row }: { lead: Lead; row: Row }) {
  const { words } = useMode();
  const contact = lead.contacts.find((c) => c.id === row.item.contact_id);
  if (!contact || (contact.status !== "unconfirmed" && contact.status !== "not_here")) return null;
  const away = contact.status === "not_here";
  return (
    <Notice tone="warn" title={away ? "No longer here" : "Unconfirmed: check they work here"}>
      {contact.placement_note || (away ? `You marked them as no longer at this ${words.record.toLowerCase()}.` : `The search found them, but could not confirm they work at this ${words.record.toLowerCase()}. Check their LinkedIn profile first.`)}
    </Notice>
  );
}

type NewsItem = { date?: string; headline?: string; url?: string };
const text = (v: unknown): string => (typeof v === "string" ? v.trim() : "");
const list = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string" && x.trim() !== "").map((x) => x.trim()) : []);
const webLink = (url?: string) => (url && /^https?:\/\//i.test(url) ? url : null);

/** One folded part of the research: open by itself when it is short. */
function Fold({ title, count, open, children }: { title: string; count?: number; open: boolean; children: ReactNode }) {
  return (
    <details className="group border-t border-line first:border-t-0" open={open || undefined}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 px-5 py-3 text-small font-semibold text-ink-2 hover:text-ink [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-4 shrink-0 transition-transform duration-150 group-open:rotate-90" aria-hidden />
        <span className="flex-1">{title}</span>
        {count != null && <span className="tnum rounded-full bg-surface-3 px-2 text-label text-ink-2">{count}</span>}
      </summary>
      <div className="px-5 pb-4 text-small text-ink-2">{children}</div>
    </details>
  );
}

/** What research found that is worth knowing before writing: what they do, what to mention, the news. */
function Research({ lead }: { lead: Lead }) {
  const r = (lead.company.research ?? {}) as Record<string, unknown>;
  const summary = text(r.summary);
  const hiring = text(r.hiring) || list(r.hiring).join(" · ");
  const hooks = list(r.hooks).slice(0, 6);
  const whyNow = text((r.qualification as { why_now?: unknown } | undefined)?.why_now);
  const news = [...((Array.isArray(r.news_items) ? r.news_items : []) as NewsItem[]), ...((Array.isArray(r.triggers) ? r.triggers : []) as NewsItem[])].filter((n) => text(n?.headline)).slice(0, 4);
  if (!summary && !hiring && !hooks.length && !whyNow && !news.length) return null;
  const about = [summary, hiring && `Hiring: ${hiring}`].filter(Boolean).join(" ");
  const points = hooks.length + (whyNow ? 1 : 0);
  return (
    <section className="card min-w-0 overflow-hidden" aria-label="What research found">
      {about && (
        <Fold title="What they do" open={about.length <= 260}>
          {summary && <p className="whitespace-pre-line text-ink">{summary}</p>}
          {hiring && (
            <p className="mt-2">
              <span className="font-semibold text-ink">Hiring: </span>
              {hiring}
            </p>
          )}
        </Fold>
      )}
      {points > 0 && (
        <Fold title="Worth mentioning" count={points} open={points <= 3}>
          {whyNow && (
            <p className="text-ink">
              <span className="font-semibold">Why now: </span>
              {whyNow}
            </p>
          )}
          {hooks.length > 0 && (
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {hooks.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          )}
        </Fold>
      )}
      {news.length > 0 && (
        <Fold title="In the news" count={news.length} open={news.length <= 2}>
          <ul className="space-y-1.5">
            {news.map((n, i) => {
              const url = webLink(n.url);
              return (
                <li key={i} className="flex flex-wrap items-baseline gap-x-2">
                  {url ? (
                    <a href={url} target="_blank" rel="noopener noreferrer" className="text-ink underline-offset-4 hover:underline">
                      {n.headline}
                      <span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  ) : (
                    <span className="text-ink">{n.headline}</span>
                  )}
                  {n.date && <span className="tnum text-label text-muted">{/^\d{4}-\d{2}-\d{2}/.test(n.date) ? shortDay(n.date) : n.date}</span>}
                </li>
              );
            })}
          </ul>
        </Fold>
      )}
    </section>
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
export function Reader({ row, people, readOnly, onChanged, onRestored, at, of, onStep }: { row: Row; people: number; readOnly: boolean; onChanged: () => void; onRestored: (id: string) => void; at?: number; of?: number; onStep?: (by: number) => void }) {
  const { words } = useMode();
  const companyId = row.item.company_id;
  // The record page's own query: opening the record afterwards shows it at once.
  const lead = useQuery({ queryKey: ["lead", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}", { params: { path: { company_id: companyId } } })) });
  return (
    <div className="flex min-w-0 flex-col gap-4" data-tour="linkedin-reader">
      {onStep && of !== undefined && of > 1 && (
        <div className="flex items-center justify-end gap-2 text-small text-muted">
          <span className="tnum">
            {(at ?? 0) + 1} of {of}
          </span>
          <Button variant="tertiary" size="sm" className="!px-2" aria-label="Previous message (k)" title="Previous (k)" onClick={() => onStep(-1)}>
            <ChevronLeft className="size-4" aria-hidden />
          </Button>
          <Button variant="tertiary" size="sm" className="!px-2" aria-label="Next message (j)" title="Next (j)" onClick={() => onStep(1)}>
            <ChevronRight className="size-4" aria-hidden />
          </Button>
        </div>
      )}
      <div className="-mb-2">
        <PersonLinks companyId={companyId} contactId={row.item.contact_id} here="linkedin" />
        <CompanyLinks companyId={companyId} here="linkedin" />
      </div>
      <PersonDraft key={row.item.id} row={row} readOnly={readOnly} onChanged={onChanged} onRestored={onRestored}>
        {lead.isPending ? (
          <Block className="h-8" />
        ) : lead.isError ? (
          <ErrorState title={`${A(words.message.toLowerCase())} may already be waiting: we couldn't check`} onRetry={() => void lead.refetch()} />
        ) : (
          <>
            <Placement lead={lead.data} row={row} />
            <EmailReason lead={lead.data} row={row} readOnly={readOnly} />
            <EmailNote lead={lead.data} />
          </>
        )}
      </PersonDraft>
      {lead.data && <Research lead={lead.data} />}
      <About row={row} people={people} />
    </div>
  );
}
