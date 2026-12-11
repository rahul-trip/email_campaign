/**
 * How one lead's parts connect: each person with the email and the LinkedIn message written for
 * them, and the lead's open roles (a job seeker's) or buying signals (a seller's). Every page that
 * shows a person or a message links on from here, so an email leads to the same person's LinkedIn
 * message and back, and both lead to the person on the company's page.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { ago, campaignName, shortDay } from "../lib/format";
import { planLabel } from "../lib/plan";
import { poll } from "../lib/poll";
import { useKind } from "../lib/words";
import { count } from "../mode/dictionary";
import { useMode } from "../mode/ModeContext";
import { cx } from "../lib/cx";

type Connections = Schemas["ConnectionsOut"];
type Person = Schemas["PersonConnectionOut"];
/** Where the links are shown: that page's own link is left out. */
export type Here = "email" | "linkedin" | "record" | "other";

export const useConnections = (companyId: string, enabled = true) =>
  useQuery({
    queryKey: ["connections", companyId],
    queryFn: () => ok(client.GET("/api/companies/{company_id}/connections", { params: { path: { company_id: companyId } } })),
    enabled: enabled && Boolean(companyId),
    staleTime: 15_000,
    ...poll.lists,
  });

const LINK = "inline-flex min-h-8 items-center rounded text-small font-semibold text-primary-on-soft underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary";
const QUIET = "inline-flex min-h-8 items-center text-small text-muted";

/** The person's place on the company's page. */
export const personHash = (contactId: string) => `person-${contactId}`;

function emailLink(p: Person, companyId: string, emailWord: string): ReactNode {
  const e = p.email;
  if (!e) return null;
  if (e.state === "generated")
    return (
      <Link to="/review" search={{ message: e.message_id } as never} className={LINK}>
        {emailWord}: waiting for you
      </Link>
    );
  const said: Record<string, string> = {
    approved: "approved",
    drafted: "in your drafts",
    sent: e.sent_at ? `sent ${ago(e.sent_at)}` : "sent",
    bounced: "bounced",
    rejected: "not sent",
    cancelled: "not sent",
  };
  return (
    <Link to="/leads/$companyId" params={{ companyId }} hash={personHash(p.contact_id)} className={LINK}>
      {emailWord}: {said[e.state] ?? e.state}
    </Link>
  );
}

function linkedinLink(p: Person): ReactNode {
  const l = p.linkedin;
  if (!l) return null;
  const said = l.state === "sent" ? (l.sent_at ? `sent ${ago(l.sent_at)}` : "sent") : l.state === "skipped" ? "skipped" : "ready to send";
  return (
    <Link to="/linkedin" search={{ state: l.state === "drafted" ? undefined : l.state, draft: l.draft_id, person: p.contact_id } as never} className={LINK}>
      LinkedIn: {said}
    </Link>
  );
}

/** The roles or signals link: a job seeker's open roles at the company, a seller's buying signals. */
function extrasLink(c: Connections, job: boolean, words: ReturnType<typeof useMode>["words"]): ReactNode {
  const n = job ? c.roles_total : c.signals_total;
  if (!n) return null;
  const label = job ? count(n, "open role", "open roles") : count(n, "buying signal", "buying signals");
  return (
    <Link to={job ? "/jobs" : "/signals"} search={{ q: c.company_name } as never} className={LINK} title={`${words.jobs} at ${c.company_name}`}>
      {label}
    </Link>
  );
}

function Row({ items, className, label }: { items: ReactNode[]; className?: string; label: string }) {
  const shown = items.filter(Boolean);
  if (!shown.length) return null;
  return (
    <nav aria-label={label} className={cx("flex flex-wrap items-center gap-x-1.5 gap-y-0", className)}>
      {shown.map((item, i) => (
        <span key={i} className="inline-flex items-center gap-x-1.5">
          {i > 0 && (
            <span aria-hidden className="text-faint">
              ·
            </span>
          )}
          {item}
        </span>
      ))}
    </nav>
  );
}

/**
 * One person's links: their company, their email, their LinkedIn message and the company's roles
 * or signals. The page it sits on (`here`) is not linked to itself; a channel with nothing written
 * says so quietly, so a person can see at a glance which way they were reached.
 */
export function PersonLinks({ companyId, contactId, here, className }: { companyId: string; contactId: string; here: Here; className?: string }) {
  const { mode, words } = useMode();
  const job = mode === "job";
  const found = useConnections(companyId);
  const c = found.data;
  const p = c?.people.find((x) => x.contact_id === contactId);
  if (!c || !p) return null;
  const emailWord = job ? "Note" : "Email";
  const items: ReactNode[] = [
    here !== "record" && (
      <Link key="c" to="/leads/$companyId" params={{ companyId }} hash={personHash(contactId)} className={LINK}>
        {p.name ? `${p.name} at ${c.company_name}` : c.company_name}
      </Link>
    ),
    here !== "email" && (emailLink(p, companyId, emailWord) ?? <span className={QUIET}>No {emailWord.toLowerCase()} yet</span>),
    here !== "linkedin" && (linkedinLink(p) ?? <span className={QUIET}>No LinkedIn message</span>),
    here !== "record" && extrasLink(c, job, words),
  ];
  return <Row items={items} className={className} label={`Connected to ${p.name || words.contact.toLowerCase()}`} />;
}

/**
 * The lead's own links: the search that found it, its campaign (the brief it was found for) and
 * the person's plan for it. A lead added by hand has no search, so that link is simply absent; the
 * company's own page leaves out the plan (its card is on that page).
 */
export function CompanyLinks({ companyId, here, className }: { companyId: string; here: Here; className?: string }) {
  const { words } = useMode();
  const kind = useKind();
  const found = useConnections(companyId);
  const c = found.data;
  if (!c) return null;
  const run = c.found_by;
  const items: ReactNode[] = [
    run && (
      <Link key="run" to="/runs/$runId" params={{ runId: run.run_id }} className={LINK} title={`Open this search in ${words.searches}`}>
        Found by a search{run.started_at ? ` · ${shortDay(run.started_at)}` : ""}
      </Link>
    ),
    c.campaign && (
      <Link key="campaign" to="/campaigns" search={{ c: c.campaign.id } as never} className={LINK}>
        {words.criteriaShort}: {campaignName(c.campaign.name)}
        {c.campaign.active ? "" : " (paused)"}
      </Link>
    ),
    here !== "record" && c.plan && (
      <Link key="plan" to="/leads/$companyId" params={{ companyId }} hash="plan" className={LINK}>
        {words.next}: {planLabel(c.plan, kind)}
      </Link>
    ),
  ];
  return <Row items={items} className={className} label={`How ${c.company_name} was found and what is planned`} />;
}

/**
 * Everyone at one company with their links, folded until asked for so a long list (open roles,
 * buying signals) reads nothing it does not show.
 */
export function CompanyPeople({ companyId, companyName, className }: { companyId: string; companyName: string; className?: string }) {
  const { mode, words } = useMode();
  const [open, setOpen] = useState(false);
  const found = useConnections(companyId, open);
  const people = found.data?.people ?? [];
  const emailWord = mode === "job" ? "Note" : "Email";
  return (
    <div className={className}>
      <button type="button" aria-expanded={open} onClick={() => setOpen((v) => !v)} className={LINK}>
        {open ? "Hide people" : `People at ${companyName}`}
      </button>
      {open && (
        <div className="mt-1 space-y-1">
          {found.isPending ? (
            <p className={QUIET}>Loading…</p>
          ) : found.isError ? (
            <p role="alert" className="text-small text-error">
              We couldn't load the people. Try again.
            </p>
          ) : people.length === 0 ? (
            <p className="text-small text-ink-2">
              No {words.contact.toLowerCase()} found here yet.{" "}
              <Link to="/leads/$companyId" params={{ companyId }} hash="people" className={LINK}>
                Open {words.record.toLowerCase()}
              </Link>
            </p>
          ) : (
            people.map((p) => (
              <Row
                key={p.contact_id}
                label={`Connected to ${p.name || words.contact.toLowerCase()}`}
                items={[
                  <Link key="c" to="/leads/$companyId" params={{ companyId }} hash={personHash(p.contact_id)} className={cx(LINK, "text-ink")}>
                    {p.name || words.contact}
                  </Link>,
                  emailLink(p, companyId, emailWord),
                  linkedinLink(p),
                ]}
              />
            ))
          )}
        </div>
      )}
    </div>
  );
}
