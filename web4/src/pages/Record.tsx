import { useQuery } from "@tanstack/react-query";
import { A } from "../mode/dictionary";
import { Link, useParams } from "@tanstack/react-router";
import { AlertTriangle, Archive, ArchiveRestore, Clock, PauseCircle, PenLine } from "lucide-react";
import { useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { ago, plainError, shortDay, words as plainWords } from "../lib/format";
import { describeHold } from "../lib/status";
import { useKind } from "../lib/words";
import { useMode } from "../mode/ModeContext";
import { isViewing, useCurrent } from "../app/session";
import { StatusBadge } from "../ui/badges";
import { LeadIcon } from "../ui/LeadIcon";
import { Block, Button, buttonClass, Card, ErrorState } from "../ui/core";
import { ConfirmDialog } from "../ui/overlay";
import { ResumeAt } from "./needsyou/ResumeAt";
import { useAct } from "./records/act";
import { useArchive } from "./records/archive";
import { CountryRuleCard } from "./records/CountryRule";
import { FAMILY_KIND, plainStatus, type Row } from "./records/data";
import { DangerZone } from "./records/Danger";
import { DetailsFold } from "./records/Details";
import { DirectoryCard } from "./records/Directory";
import { EditDrawer } from "./records/EditDrawer";
import { JourneyCard } from "./records/Journey";
import { countryName, priorityBand } from "./records/fields";
import { bestRole, OpenRolesCard, OutcomeCard, ProofCard } from "./records/JobExtras";
import { LinkedInCard } from "./records/LinkedInCard";
import { PeopleCard } from "./records/People";
import { PlanCard } from "./records/Plan";
import { ResearchCard } from "./records/Research";
import { blockedByRule, ScoreCard } from "./records/Score";
import { RecordStepper } from "./records/Stepper";

/** One account or company: what research found, why it scored what it did, who to write to, and your own notes on it. */
export function RecordPage() {
  const { companyId } = useParams({ strict: false }) as { companyId: string };
  const { mode, words } = useMode();
  const kind = useKind();
  const { workspace } = useCurrent();
  const readOnly = isViewing(workspace);
  const act = useAct();
  const archive = useArchive();
  const path = { params: { path: { company_id: companyId } } };
  const lead = useQuery({ queryKey: ["lead", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}", path)) });
  const timeline = useQuery({ queryKey: ["timeline", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/timeline", path)) });
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  // Only to say, on an archived record, that a published page stays up.
  const page = useQuery({ queryKey: ["proof-page", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/proof-page", path)), enabled: mode === "job" && !!lead.data?.company.archived_at });
  const [editing, setEditing] = useState(false);
  const [resuming, setResuming] = useState<string | null>(null); // the record whose "Resume at" choice is open
  const [confirm, setConfirm] = useState<null | { title: string; body: string; label: string; key: string; run: () => Promise<unknown>; done: string }>(null);

  if (lead.isPending)
    return (
      <div className="space-y-4">
        <Block className="h-10 w-72" />
        <Block className="h-20" />
        <Block className="h-64" />
      </div>
    );
  // A failed re-read keeps what is on screen (a just-deleted record may still have a dialog open).
  if (!lead.data)
    return (
      <div className="space-y-3">
        <ErrorState title={`We couldn't load this ${words.record.toLowerCase()}`} onRetry={() => void lead.refetch()} />
        <Link to="/leads" className={buttonClass("secondary")}>
          Back to {words.records.toLowerCase()}
        </Link>
      </div>
    );

  const { company, contacts, messages, notes } = lead.data;
  const job = mode === "job";
  const title = company.name ?? company.domain;
  const archived = !!company.archived_at;
  // An archived record is left alone: nothing on it can be set going until it is restored.
  const locked = readOnly || archived;
  const inMailbox = messages.some((m) => m.state === "drafted");
  const events = timeline.data ?? [];
  const campaignList = campaigns.data ?? [];
  const campaign = campaignList.find((c) => c.id === company.campaign_id);
  const campaignNames = Object.fromEntries(campaignList.map((c) => [c.id, c.name]));
  const st = plainStatus(company, kind);
  const hold = company.hold_reason ? describeHold(company.hold_reason, kind) : null;
  const researchedAt = [...events].reverse().find((e) => e.entity_type === "company" && e.type === "status_changed" && (e.data as { to?: string }).to === "researched")?.at;
  const suggestion = (company.research as { country_suggestion?: { code: string; evidence: string } | null } | null)?.country_suggestion;
  const engineCountry =
    [...events].reverse().find((e) => e.entity_type === "company" && e.type === "field_changed" && e.data.applied === false && e.data.field === "country_code")?.data.new as string | undefined ?? suggestion?.code ?? null;
  const waiting = messages.find((m) => m.state === "generated");
  const liveRecipient = messages.find((m) => m.state === "generated" || m.state === "approved")?.contact_id;
  const names = Object.fromEntries(contacts.map((c) => [c.id, c.full_name ?? words.contact]));
  const role = job ? bestRole(company) : null;
  const say = (fn: () => Promise<unknown>, label: string, done: string, variant: "primary" | "secondary" | "tertiary") => (
    <Button variant={variant} busy={act.is(label)} onClick={() => void act.run(label, fn, { done })}>
      {label}
    </Button>
  );

  // What is wrong, when something is, and the one step that moves it on. With no draft waiting,
  // that step is the page's one primary; otherwise it is secondary and "Review draft" leads.
  const stripVariant = waiting ? "secondary" : "primary";
  let problem: { title: string; body: string } | null = null;
  let fix: ReactNode = null;
  let alsoFix: ReactNode = null;
  const retry = () => ok(client.POST("/api/companies/{company_id}/retry", path));
  if (company.status === "failed") {
    const noWay = company.failure_kind === "no_person" || company.failure_kind === "no_email";
    problem = { title: noWay ? (company.failure_kind === "no_person" ? "No one right to write to was found" : "Address not verified") : "A step stopped", body: plainError(company.last_error) || (noWay && company.has_linkedin ? "A LinkedIn message can still reach them." : "It will try again by itself, or you can start it now.") };
    if (noWay && company.has_linkedin) {
      fix = (
        <Link to="/linkedin" search={{ company: company.id } as never} className={buttonClass(stripVariant)}>
          Use LinkedIn instead
        </Link>
      );
      alsoFix = say(retry, "Try again", "Trying again now.", "tertiary");
    } else fix = say(retry, "Try again", "Trying again now.", stripVariant);
  } else if (company.status === "held" && hold) {
    problem = { title: hold.label, body: `${hold.why} ${hold.fix}${hold.action === "country" && suggestion?.evidence ? ` Suggested from the research: ${suggestion.evidence}. It is a suggestion, not proof.` : ""}` };
    const release = () => ok(client.POST("/api/companies/{company_id}/release-hold", { ...path, body: {} }));
    // The server refuses a release while nothing has changed, and says why.
    const releaseToo = say(release, "Release hold", "Hold released. It goes on now.", "tertiary");
    if (hold.action === "country" && suggestion) {
      fix = say(
        async () => {
          await ok(client.PATCH("/api/companies/{company_id}", { ...path, body: { row_version: company.row_version, country_code: suggestion.code } }));
          return release();
        },
        `Use ${countryName(suggestion.code)} and release`,
        "Country set and the hold released.",
        stripVariant,
      );
      alsoFix = releaseToo;
    } else if (hold.action === "person") {
      fix = (
        <a href="#add-person" className={buttonClass(stripVariant)}>
          Add a person who agreed
        </a>
      );
      alsoFix = releaseToo;
    } else if (company.hold_reason === "catch_all_unverified") {
      fix = say(() => ok(client.POST("/api/companies/find-email-again", { body: { company_ids: [company.id] } })), kind === "job_seeker" ? "Find address again" : "Find email again", "Looking for the address again.", stripVariant);
      alsoFix = releaseToo;
    } else if (company.hold_reason === "needs_operator") {
      // Where to go on has no default, so it is chosen under the strip.
      if (resuming !== company.id)
        fix = (
          <Button variant={stripVariant} onClick={() => setResuming(company.id)}>
            Resume…
          </Button>
        );
    } else if (hold.action !== "wait") fix = say(release, "Release hold", "Hold released. It goes on now.", stripVariant);
  } else if (blockedByRule(company)) {
    problem = { title: "This country's rule blocks contact", body: `To go on, skip the country rule for this ${words.record.toLowerCase()}, or change the rule under Policies & privacy.` };
  }
  const writer = contacts.find((c) => (c.status === "candidate" || c.status === "active") && c.linkedin_url);
  const primary: ReactNode = waiting ? (
    <Link to="/review" search={{ message: waiting.id } as never} className={buttonClass("primary")}>
      {job ? `Review ${words.message.toLowerCase()}` : "Review draft"}
    </Link>
  ) : !fix && writer ? (
    <Button variant="primary" busy={act.is("write")} onClick={() => void act.run("write", () => ok(client.POST("/api/contacts/{contact_id}/linkedin", { params: { path: { contact_id: writer.id } } })), { done: "LinkedIn message written." })}>
      Write LinkedIn message
    </Button>
  ) : null;
  const canResearch = !["new", "in_sequence", "replied", "completed", "rejected", "suppressed"].includes(company.status);
  const meta = [
    company.country_code ? countryName(company.country_code) : null,
    <a key="site" href={`https://${company.domain}`} target="_blank" rel="noreferrer" className="underline decoration-line-strong underline-offset-2 hover:text-primary">
      {company.domain}
    </a>,
    !job ? `Priority: ${priorityBand(company.priority)}` : null,
    !job && campaign ? `Campaign: ${campaign.name}` : null,
    company.created_at ? `Added ${ago(company.created_at)}${!job && company.source ? ` (${plainWords(company.source)})` : ""}` : null,
    !job && company.legal_entity_type && company.legal_entity_type !== "unknown" ? (
      <span key="type" className="rounded-full bg-surface-3 px-2 text-label text-ink-2">
        company type: {plainWords(company.legal_entity_type)}
      </span>
    ) : null,
  ].filter(Boolean);

  return (
    <>
      <nav aria-label="Breadcrumb" className="mb-2 text-small text-muted">
        <Link to="/leads" className="hover:text-ink hover:underline">
          {words.leads}
        </Link>{" "}
        / <span className="text-ink">{title}</span>
      </nav>
      <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-3">
          <LeadIcon domain={company.domain} name={company.name} size="lg" />
          <div className="min-w-0">
            <h1 className="flex flex-wrap items-center gap-3 text-page font-semibold text-ink">
              {title}
              <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2.5 text-label font-semibold text-ink-2">
                <Clock className="size-3.5" aria-hidden /> {researchedAt ? `Researched ${ago(researchedAt)}` : "Not researched yet"}
              </span>
            </h1>
            {role && <p className="mt-1 text-body text-ink-2">{role}</p>}
            <p className="mt-1 flex flex-wrap items-center gap-x-1.5 text-small text-ink-2">
              {meta.map((m, i) => (
                <span key={i} className="inline-flex items-center gap-1.5">
                  {i > 0 && <span aria-hidden>·</span>}
                  {m}
                </span>
              ))}
            </p>
            {company.manual_fields.length > 0 && <p className="mt-1 text-small text-muted">Set by you, kept as you set it: {company.manual_fields.map(plainWords).join(", ")}</p>}
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {!archived && <StatusBadge kind={FAMILY_KIND[st.family]} label={st.label} />}
              {company.hot && <StatusBadge kind="check" label={job ? "Best match" : "Strong match"} />}
              {company.policy_skip_from && <StatusBadge kind="check" label="Country rule skipped" />}
              {archived && <StatusBadge kind="unknown" label="Archived" />}
            </div>
          </div>
        </div>
        {!readOnly && (
          <div className="flex flex-wrap items-center gap-2">
            {archived ? (
              <Button variant="primary" busy={archive.busy.length > 0} onClick={() => void archive.run([company.id], false, title)}>
                <ArchiveRestore className="size-4" aria-hidden /> Restore
              </Button>
            ) : (
              <>
                <Button variant="tertiary" busy={archive.busy.length > 0} onClick={() => void archive.run([company.id], true, title)}>
                  <Archive className="size-4" aria-hidden /> Archive
                </Button>
                {canResearch && (
                  <Button
                    variant="tertiary"
                    onClick={() =>
                      setConfirm({
                        key: "research",
                        title: `Research ${title} again?`,
                        body: `The next run reads their site and the news again, then checks the ${words.criteria.toLowerCase()} and writes afresh. ${A(words.message.toLowerCase())} waiting for review is cancelled. What you set yourself is kept.`,
                        label: "Research again",
                        done: "Queued for research again.",
                        run: () => ok(client.POST("/api/companies/{company_id}/research-again", path)),
                      })
                    }
                  >
                    Research again
                  </Button>
                )}
                <Button variant="secondary" onClick={() => setEditing(true)}>
                  <PenLine className="size-4" aria-hidden /> Edit
                </Button>
                {primary}
              </>
            )}
          </div>
        )}
      </header>

      {archived && (
        <Strip icon={<Archive className="size-5 shrink-0 text-attention" aria-hidden />}>
          <span className="font-semibold">Archived {shortDay(company.archived_at!)}.</span> The engine will not work on this {words.record.toLowerCase()} until you restore it.
          {inMailbox && " The draft already in your mailbox stays there."}
          {page.data?.state === "published" && " Your published page stays live."}
        </Strip>
      )}
      {!archived && campaign?.status === "paused" && (
        <Strip icon={<PauseCircle className="size-5 shrink-0 text-attention" aria-hidden />} action={<Link to="/campaigns" className="min-h-6 shrink-0 text-small font-semibold text-primary hover:underline">Open campaign</Link>}>
          Campaign &lsquo;{campaign.name}&rsquo; is paused, so this {words.record.toLowerCase()} waits. Nothing new is written until you resume the campaign.
        </Strip>
      )}
      {!archived && problem && (
        <Strip
          icon={<AlertTriangle className="size-5 shrink-0 text-attention" aria-hidden />}
          action={
            !readOnly && (fix || alsoFix) ? (
              <div className="flex flex-wrap items-center gap-2">
                {fix}
                {alsoFix}
              </div>
            ) : null
          }
        >
          <span className="font-semibold">{problem.title}</span>
          {problem.body && <span className="text-ink-2"> — {problem.body}</span>}
        </Strip>
      )}

      {!locked && company.status === "held" && company.hold_reason === "needs_operator" && resuming === company.id && (
        <Card className="mb-5 px-5 pb-4">
          <ResumeAt company={company as unknown as Row} done="Released. It goes on shortly." onCancel={() => setResuming(null)} />
        </Card>
      )}

      <RecordStepper company={company} words={words} />

      <div className="flex flex-col gap-5 lg:grid lg:items-start lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="min-w-0 max-lg:contents lg:space-y-5">
          <div className="empty:hidden max-lg:order-5">{job && <OpenRolesCard company={company} readOnly={locked} ycJobsUrl={lead.data.yc_jobs_url} />}</div>
          <div className="empty:hidden max-lg:order-3">{job && <OutcomeCard companyId={company.id} outcome={lead.data.outcome} readOnly={readOnly} />}</div>
          <div className="empty:hidden max-lg:order-4"><ResearchCard company={company} /></div>
          <div className="empty:hidden max-lg:order-4"><ScoreCard company={company} minimum={campaign?.min_fit_score ?? null} readOnly={locked} canRuleOut={!readOnly} judgedAt={researchedAt ?? null} /></div>
          <div className="empty:hidden max-lg:order-6"><LinkedInCard companyId={company.id} contacts={contacts} archived={archived} /></div>
          <div className="empty:hidden max-lg:order-7"><JourneyCard key={`journey-${company.id}`} companyId={company.id} contacts={contacts} /></div>
          <div className="empty:hidden max-lg:order-8"><DetailsFold company={company} events={events} eventsState={timeline} messages={messages} names={names} campaigns={campaignNames} archived={archived} /></div>
          <div className="empty:hidden max-lg:order-20">{!readOnly && <DangerZone key={company.id} company={company} />}</div>
        </div>
        <div className="min-w-0 max-lg:contents lg:space-y-5">
          <div className="empty:hidden max-lg:order-6">{job && <ProofCard company={company} readOnly={readOnly} archived={archived} />}</div>
          <div className="empty:hidden max-lg:order-1"><Card as="section" aria-labelledby="people" className="p-5">
            <h2 id="people" className="mb-4 text-title font-semibold text-ink">
              People
            </h2>
            <PeopleCard key={company.id} company={company} contacts={contacts} readOnly={locked} liveRecipient={liveRecipient} />
          </Card></div>
          <div className="empty:hidden max-lg:order-9"><CountryRuleCard key={company.id} company={company} events={events} locked={locked} /></div>
          <div className="empty:hidden max-lg:order-9">{notes.length > 0 && <NotesCard title={job ? "Also known" : "Notes"} notes={notes} />}</div>
          <div className="empty:hidden max-lg:order-2"><PlanCard key={`plan-${company.id}`} companyId={company.id} plan={lead.data.plan} readOnly={readOnly} /></div>
          <div className="empty:hidden max-lg:order-9"><DirectoryCard companyId={company.id} contacts={contacts} readOnly={locked} /></div>
        </div>
      </div>

      {!locked && <EditDrawer open={editing} onClose={() => setEditing(false)} company={company} campaigns={campaignList} engineCountry={engineCountry} />}
      <ConfirmDialog
        open={!!confirm}
        title={confirm?.title ?? ""}
        confirmLabel={confirm?.label ?? "Confirm"}
        busy={!!confirm && act.is(confirm.key)}
        onCancel={() => setConfirm(null)}
        onConfirm={() => {
          if (!confirm) return;
          void act.run(confirm.key, confirm.run, { done: confirm.done }).then((done) => done && setConfirm(null));
        }}
      >
        {confirm?.body}
      </ConfirmDialog>
    </>
  );
}

/** What was noted about the record when it came in or was researched, each with where it came from. */
function NotesCard({ title, notes }: { title: string; notes: Schemas["NoteOut"][] }) {
  return (
    <Card as="section" aria-labelledby="notes" className="p-5">
      <h2 id="notes" className="mb-3 text-title font-semibold text-ink">
        {title}
      </h2>
      <ul className="space-y-2">
        {notes.map((note) => (
          <li key={note.id} className="rounded-lg border border-line bg-surface-2 px-3 py-2 text-body break-words text-ink">
            {note.body}
            <div className="mt-1 text-label text-muted">
              {plainWords(note.source)}
              {note.created_at && ` · ${ago(note.created_at)}`}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** An amber strip across the page: one thing that needs you, and at most one way to act on it. */
function Strip({ icon, children, action }: { icon: ReactNode; children: ReactNode; action?: ReactNode }) {
  return (
    <div role="status" className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-attention-dot/40 bg-attention-soft px-4 py-3">
      {icon}
      <p className="min-w-56 flex-1 text-body text-ink">{children}</p>
      {action}
    </div>
  );
}
