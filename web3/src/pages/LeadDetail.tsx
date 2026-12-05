import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useRouterState, useSearch } from "@tanstack/react-router";
import { Tabs } from "../ui/overlay";
import { JourneyView } from "./LeadJourney";
import { Check, ChevronDown, ChevronRight, ChevronsDownUp, ChevronsUpDown, ExternalLink, Flame, GitFork, Globe2, Mail, MessageCircleQuestion, Newspaper, RefreshCw, ShieldOff, Sparkles, Target, Trash2, Unlock, UserPlus, X } from "lucide-react";
import { useEffect, useId, useState, type ReactNode } from "react";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { DirectoryCard } from "../components/DirectoryCard";
import { FitBadge } from "../components/FitBadge";
import { PolicySkip } from "../components/PolicySkip";
import { SkipCheck } from "../components/SkipCheck";
import { StatusBadge } from "../components/StatusBadge";
import { FindPeopleDialog } from "../ui/FindPeople";
import {
  Button,
  buttonClass,
  Callout,
  Card,
  Checkbox,
  Confirm,
  Dialog,
  Empty,
  Field,
  Input,
  Label,
  PageHeader,
  Problem,
  QueryState,
  SaveNote,
  Sections,
  Select,
  Skeleton,
  StartNow,
  Table,
  Td,
  Textarea,
  Th,
} from "../ui/compat";
import { cx } from "../lib/cx";
import { Chip } from "../ui/core";
import { LeadIcon } from "../ui/lead";
import { FitRing } from "../ui/viz";
import { ago, credits, plainError, words } from "../lib/format";
import { useNoCountryRules } from "../lib/setup";
import { useKind, useSay, useWhen } from "../lib/words";
import { activityDays } from "../lib/activity";
import { stoppedWhile } from "../lib/runs";
import { isViewing, useCurrent } from "../app/session";
import { LeadOutcome } from "../components/LeadOutcome";
import { LeadPlan } from "../components/LeadPlan";
import { ProofSection } from "../components/ProofPage";
import { OpenRoles } from "../components/OpenRoles";
import { LinkedInDraftCard } from "../components/LinkedInDraft";
import { callOutcome, companyStatus, describe, describeHold, emailStatus, leadStatus, messageState } from "../lib/status";
import { CompanyGuide } from "./SeekerGuides";

type Company = Schemas["CompanyOut"];
type Contact = Schemas["ContactOut"];
type Basis = Schemas["ConsentIn"]["basis"];

const BASES: [Basis, string][] = [
  ["express", "Express consent (they agreed)"],
  ["conspicuous_publication", "Address published conspicuously"],
  ["voluntary_disclosure", "They gave you the address"],
  ["existing_relationship", "Existing business relationship"],
];
// A lead held for the operator's decision can resume at one of these.
const RESUME_POINTS = ["researched", "contacts_found"] as const;
type Resume = (typeof RESUME_POINTS)[number];

function useRefreshLead() {
  const queryClient = useQueryClient();
  return () => {
    for (const key of ["lead", "timeline", "waterfall", "journey", "companies", "status", "review", "proof-page"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
}

export function LeadDetailPage() {
  const when = useWhen();
  const noRules = useNoCountryRules();
  const { workspace } = useCurrent();
  const kind = useKind();
  const seeker = kind === "job_seeker";
  const say = useSay();
  const { companyId } = useParams({ from: "/leads/$companyId" });
  const tab = useSearch({ from: "/leads/$companyId" }).tab ?? "overview";
  const navigate = useNavigate({ from: "/leads/$companyId" });
  const path = { params: { path: { company_id: companyId } } };
  const refresh = useRefreshLead();
  const lead = useQuery({ queryKey: ["lead", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}", path)) });
  const timeline = useQuery({ queryKey: ["timeline", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/timeline", path)) });
  const waterfall = useQuery({ queryKey: ["waterfall", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/waterfall", path)) });
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });

  const retry = useMutation({ mutationFn: () => ok(client.POST("/api/companies/{company_id}/retry", path)), onSuccess: refresh });
  const requalify = useMutation({ mutationFn: () => ok(client.POST("/api/companies/{company_id}/requalify", path)), onSuccess: refresh });
  const [researching, setResearching] = useState(false);
  const [researchQueued, setResearchQueued] = useState(false);
  const researchAgain = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/{company_id}/research-again", path)),
    onSuccess: () => {
      setResearching(false);
      setResearchQueued(true);
      refresh();
    },
  });

  // Links such as "Add a person with consent" point at a section of this page.
  const hash = useRouterState({ select: (state) => state.location.hash });
  useEffect(() => {
    // A job seeker's people are under their own tab.
    if (hash && seeker && tab === "overview") void navigate({ search: { tab: "people" }, hash, replace: true });
    if (hash && lead.isSuccess) document.getElementById(hash)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [hash, lead.isSuccess, seeker, tab, navigate]);

  if (lead.isPending) return <Skeleton rows={8} />;
  if (lead.isError)
    return (
      <Card>
        <Problem error={lead.error} />
        <Link to="/leads" className={cx(buttonClass("secondary", "sm"), "mt-3")}>
          {say("Back to leads", "Back to companies")}
        </Link>
      </Card>
    );

  const { company, contacts, messages, notes } = lead.data;
  const here = contacts.filter((c) => c.status !== "not_here");
  const away = contacts.filter((c) => c.status === "not_here");
  const hold = company.hold_reason ? describeHold(company.hold_reason, kind) : null;
  const countryBlocked = (company.policy_decision as { outcome?: string } | null)?.outcome === "block";
  // Only the times the engine tried to overwrite a value you set: yours was kept, theirs is shown.
  const changes = (timeline.data ?? []).filter((e) => e.type === "field_changed" && e.data.applied === false);
  const emailStepFailed = company.status === "failed" && company.failed_stage === "email";
  // The person the email waiting for review (or approved) is written to.
  const liveRecipient = messages.find((m) => m.state === "generated" || m.state === "approved")?.contact_id;
  // Where the page expects the operator to act on people, the card is open for them.
  const peopleNeeded = (company.status === "failed" && (company.failed_stage === "contacts" || company.failed_stage === "email")) || (company.status === "held" && hold?.action === "person");
  const recipientName = contacts.find((c) => c.id === liveRecipient)?.full_name;
  const pausedCampaign = (campaigns.data ?? []).find((c) => c.id === company.campaign_id && c.status !== "active");
  const calls = waterfall.data ?? [];
  const spent = calls.reduce((n, c) => n + c.credits_milli, 0);

  // The page's parts. A seller's page has them all in one view; a job seeker's has them under three tabs.
  const notesCard = (
    <Card
      collapsible
      defaultOpen={messages.some((m) => m.state === "generated")}
      tour="lead-emails"
      title={`${say("Emails", "Notes")} (${messages.length})`}
      subtitle={messages.length === 0 ? "Nothing written yet." : `Latest: ${describe(messageState, messages[messages.length - 1]!.state, kind).label}${messages[messages.length - 1]!.created_at ? `, written ${ago(messages[messages.length - 1]!.created_at)}` : ""}.`}
    >
      {messages.length === 0 ? (
        <p className="text-small text-muted">Nothing written yet.</p>
      ) : (
        <div className="space-y-2">
          {messages.map((m) => (
            <details key={m.id} className="group rounded-lg border border-line">
              <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-3 py-2.5 hover:bg-surface-2">
                <span className="font-mono text-small font-semibold">{say("Email", "Note")} {m.step + 1}</span>
                <span className="min-w-0 flex-1 truncate text-body">{m.subject}</span>
                <StatusBadge status={describe(messageState, m.state, kind)} />
                {m.edit_distance != null && <span className="text-label text-muted">edited {Math.round(m.edit_distance * 100)}%</span>}
                {m.created_at && (
                  <span className="text-label text-muted" title={when(m.created_at)}>
                    written {ago(m.created_at)}
                  </span>
                )}
                {m.sent_at && <span className="text-label text-muted" title={when(m.sent_at)}>sent {ago(m.sent_at)}</span>}
                {m.state === "generated" && (
                  <Link
                    data-tour="lead-open-review"
                    to="/review"
                    search={{ message: m.id }}
                    onClick={(e) => e.stopPropagation()}
                    className={buttonClass(say("primary", "secondary"), "sm")}
                  >
                    {say("Open in Review", "Open in Notes ready")}
                  </Link>
                )}
              </summary>
              <pre className="whitespace-pre-wrap border-t border-line bg-surface-2 p-3 font-sans text-body leading-relaxed">{m.final_body ?? m.generated_body}</pre>
            </details>
          ))}
        </div>
      )}
    </Card>
  );
  const peopleCard = (
    <Card
      collapsible
      forceOpen={peopleNeeded || (seeker && company.bucket !== "ready")}
      tour="lead-people"
      title={`People and addresses (${contacts.length})`}
      subtitle={`${recipientName ? `The ${say("email", "note")} is to ${recipientName}. ` : ""}In rank order: the first usable person gets the ${say("email", "note")}.`}
    >
      {contacts.length === 0 ? (
        <Empty title="No people yet">Research finds people on the company's site; or add someone you know below.</Empty>
      ) : (
        <>
          <ul className="divide-y divide-line">
            {here.map((contact) => (
              <Person
                key={contact.id}
                contact={contact}
                onChanged={refresh}
                retryAfterEdit={emailStepFailed}
                company={company}
                recipient={liveRecipient === contact.id}
                writtenTo={messages.some((m) => m.contact_id === contact.id)}
              />
            ))}
          </ul>
          {away.length > 0 && (
            <details className="mt-3 rounded-lg border border-line" data-tour="lead-people-away">
              <summary className="cursor-pointer px-3 py-2 text-small font-medium text-muted hover:bg-surface-2">
                {away.length} found who work elsewhere (set aside, never written to)
              </summary>
              <ul className="divide-y divide-line px-3">
                {away.map((contact) => (
                  <Person key={contact.id} contact={contact} onChanged={refresh} retryAfterEdit={false} company={company} recipient={false} writtenTo={false} />
                ))}
              </ul>
            </details>
          )}
        </>
      )}
      <CheckPeople company={company} contacts={contacts} onDone={refresh} />
    </Card>
  );
  const callsCard = (
    <Card collapsible title={say("Vendor and model calls", "Service and model calls")} subtitle={`${calls.length} call${calls.length === 1 ? "" : "s"}, ${credits(spent)} in all. Every call made for this ${say("lead", "company")}, in order; a cache hit reused a stored answer and used no credits.`}>
      <QueryState query={waterfall}>
        {(steps) =>
          steps.length === 0 ? (
            <p className="text-small text-muted">{say("No vendor calls yet.", "No service was used yet.")}</p>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>When</Th>
                  <Th>{say("Vendor", "Service")}</Th>
                  <Th>Call</Th>
                  <Th>What was asked</Th>
                  <Th>Result</Th>
                  <Th className="text-right">AI credits</Th>
                </tr>
              </thead>
              <tbody>
                {steps.map((step, i) => (
                  <tr key={i}>
                    <Td className="whitespace-nowrap text-small text-muted">{when(step.at)}</Td>
                    <Td className="font-medium">{step.provider}</Td>
                    <Td className="text-small">{words(step.operation)}</Td>
                    <Td className="max-w-xs break-words text-small">
                      {step.asked ? (
                        <>
                          {step.asked}
                          {step.contact_id && contacts.find((c) => c.id === step.contact_id)?.full_name && <span className="text-muted"> · for {contacts.find((c) => c.id === step.contact_id)?.full_name}</span>}
                        </>
                      ) : (
                        <span className="text-muted">not recorded</span>
                      )}
                    </Td>
                    <Td>
                      <StatusBadge status={describe(callOutcome, step.outcome)} />
                      {step.got && <div className="mt-0.5 text-label text-muted">{step.got}</div>}
                    </Td>
                    <Td className="tnum text-right text-small">{credits(step.credits_milli)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )
        }
      </QueryState>
    </Card>
  );
  const changesCard = changes.length > 0 && (
      <Card collapsible title="Your values kept" subtitle="The engine found a different value for something you set. Yours was kept; this is what it found.">
        <Table>
          <thead>
            <tr>
              <Th>Field</Th>
              <Th>Engine's value, not applied</Th>
              <Th>When</Th>
            </tr>
          </thead>
          <tbody>
            {changes.map((e, i) => (
              <tr key={i}>
                <Td>{words(String(e.data.field ?? ""))}</Td>
                <Td className="max-w-md truncate font-mono text-small">{JSON.stringify(e.data.new ?? e.data.attempted)}</Td>
                <Td className="whitespace-nowrap text-small text-muted">{when(e.at)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>
    );
  const activity = (
    <Activity
      events={timeline.data ?? []}
      pending={timeline.isPending}
      error={timeline.error}
      names={Object.fromEntries(contacts.map((c) => [c.id, c.full_name ?? "A person"]))}
      fit={company.fit_score ?? null}
    />
  );
  const ruleCard = !noRules && (
      <Card tour="lead-policy" title="Country rule" subtitle={`Rule for ${company.country_code ?? "an unknown country"}. You can skip it for this ${say("lead", "company")}.`}>
        <PolicySkip key={`${company.row_version}`} company={company} heldAt={lead.data.held_at} />
      </Card>
    );
  const alsoCard = notes.length > 0 && (
      <Card title={say("Notes", "Also known")}>
        <ul className="space-y-2">
          {notes.map((note) => (
            <li key={note.id} className="rounded-lg bg-surface-2 p-2.5 text-body [overflow-wrap:anywhere]">
              {note.body}
              <div className="mt-1 text-label text-muted">
                {words(note.source)}
                {note.created_at && ` · ${ago(note.created_at)}`}
              </div>
            </li>
          ))}
        </ul>
      </Card>
    );

  return (
    <Sections>
        <PageHeader
          crumbs={
            <>
              <Link to="/leads" className="hover:text-ink hover:underline">
                {say("Leads", "Companies")}
              </Link>{" "}
              / <span className="text-ink">{company.name ?? company.domain}</span>
            </>
          }
          title={
            <span className="flex min-w-0 items-center gap-3">
              <LeadIcon domain={company.domain} name={company.name ?? company.domain} size="lg" />
              <span className="min-w-0 break-words">{company.name ?? company.domain}</span>
            </span>
          }
          subtitle={
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <a href={`https://${company.domain}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-mono text-small hover:text-primary">
                {company.domain} <ExternalLink className="size-3" aria-hidden />
              </a>
              <span className="text-small">Country {company.country_code ?? "unknown"}</span>
              <span className="inline-flex items-center gap-1 text-small">
                Fit <FitBadge score={company.fit_score} hot={company.hot} />
                {company.fit_score == null && "?"}
              </span>
              {!seeker && <span className="text-small">Priority {company.priority}</span>}
              <span className="text-small">Added {ago(company.created_at)}</span>
            </span>
          }
          actions={
            <>
              {!seeker && (
                <Link to="/leads/$companyId" params={{ companyId }} search={{ tab: "journey" }} className={buttonClass("secondary")}>
                  <GitFork className="size-3.5" aria-hidden /> Journey
                </Link>
              )}
              {!NOT_RESEARCHABLE.has(company.status) && (
                <Button data-tour="lead-research-again" variant="secondary" onClick={() => setResearching(true)}>
                  <RefreshCw className="size-3.5" aria-hidden /> Research again
                </Button>
              )}
              {company.status === "failed" && (
                <Button variant={seeker && company.bucket !== "decision" ? "secondary" : "primary"} busy={retry.isPending} onClick={() => retry.mutate()}>
                  <RefreshCw className="size-3.5" aria-hidden /> Retry
                </Button>
              )}
              {company.status === "disqualified" && !countryBlocked && (
                <Button variant="secondary" busy={requalify.isPending} onClick={() => requalify.mutate()}>
                  Override and qualify
                </Button>
              )}
            </>
          }
        />
        <CompanyGuide lead={lead.data} tab={tab} />

        {researching && (
          <Confirm
            title={`Research ${company.name ?? company.domain} again?`}
            confirmLabel="Research again"
            busy={researchAgain.isPending}
            error={researchAgain.error}
            onClose={() => setResearching(false)}
            onConfirm={() => researchAgain.mutate()}
          >
            <p>The next run, within 15 minutes or when you start one, reads their site and searches the news again (a few cents), then checks the fit, the people, the address and writes the {say("email", "note")} afresh.</p>
            <p className="mt-2">
              {say("An email", "A note")} waiting for review or approved but not yet in your mailbox is cancelled. What you set yourself is kept: the name, country, people, addresses and consent. Addresses already found are reused without using AI credits.
            </p>
          </Confirm>
        )}

        {/* A job seeker's guide already says where it stands. */}
        {(!seeker || hold || company.manual_fields.length > 0) && (
          <div data-tour="lead-header" className="mb-5 seeker:mb-3 flex flex-wrap items-center gap-2">
            <StatusBadge status={companyStatus(company, kind)} />
            {hold && <span className="rounded-full bg-attention-soft px-2 py-0.5 text-small font-medium text-attention">{hold.label}</span>}
            {kind !== "job_seeker" && <span className="rounded-full bg-surface-3 px-2 py-0.5 text-small">company type: {words(company.legal_entity_type)}</span>}
            {company.created_at && !seeker && (
              <span className="text-small text-muted" title={when(company.created_at)}>
                Added {ago(company.created_at)} ({words(company.source)})
              </span>
            )}
            {company.updated_at && (
              <span className="text-small text-muted" title={when(company.updated_at)}>
                {seeker ? <>last changed {ago(company.updated_at)}</> : <>· last changed {ago(company.updated_at)}</>}
              </span>
            )}
            {company.manual_fields.length > 0 && <span className="text-small text-muted">Set by you, kept as you set it: {company.manual_fields.map(words).join(", ")}</span>}
          </div>
        )}

        <LeadPlan companyId={companyId} plan={lead.data.plan} />
        {seeker && <LeadOutcome companyId={companyId} outcome={lead.data.outcome} />}

        <div className="mb-5 space-y-3">
          {researchQueued && company.status === "new" && (
            <p className="flex flex-wrap items-center gap-2 text-small text-muted">
              Queued for research again, within 15 minutes, or now: <StartNow />
            </p>
          )}
          <Problem error={retry.error ?? requalify.error} />
          {company.status === "failed" && (
            <Callout tone={say("error", company.bucket === "decision" ? "error" : "info")} title={say(`The ${company.failed_stage ? words(company.failed_stage) : ""} step failed`, stoppedWhile(company.failed_stage))}>
              {say(plainError(company.last_error), emailStepFailed ? plainError(company.last_error).replace(/\.$/, "") : plainError(company.last_error))}
              {emailStepFailed &&
                say(" Edit a person below to complete", ". Under People, complete") + " their name or give their work email, and the step is retried. If you know an address works even though the check could not prove it, press Skip the check next to it."}
            </Callout>
          )}
          {company.status === "disqualified" && countryBlocked && (
            <Callout tone="attention" title="This country's rule blocks contact">
              To go ahead, add a person who has given consent, skip the country rule for this {say("lead", "company")} under <em>Country rule</em>, or change the rule under Policies and privacy.
            </Callout>
          )}
          {company.status === "disqualified" && !countryBlocked && company.fit_reason && (
            <Callout tone="info" title={say("Fit too low for the campaign", "Does not fit your job search well enough")}>
              {company.fit_reason}
            </Callout>
          )}
          {company.status === "held" && <HoldPanel company={company} onDone={refresh} />}
          {pausedCampaign && (
            <Callout tone="attention" title={`Its ${say("campaign", "job search")}, ${pausedCampaign.name}, is paused`}>
              {say("This lead waits where it is until that campaign is switched on again under Campaigns.", "This company waits where it is until that job search is switched on again under Job search.")}
            </Callout>
          )}
        </div>

        <div className="mb-5">
          <Tabs
            label={say("Lead views", "Company views")}
            value={tab}
            onChange={(t) => void navigate({ search: { tab: t === "overview" ? undefined : t }, replace: true })}
            tabs={[
              { key: "overview", label: say("Overview", "Fit") },
              ...(seeker ? [{ key: "people" as const, label: "People", count: contacts.length }] : []),
              ...(seeker && tab !== "journey" ? [] : [{ key: "journey" as const, label: "Journey" }]),
              { key: "activity", label: "Activity", count: timeline.data?.length },
            ]}
          />
        </div>
        {tab === "journey" && <JourneyView companyId={companyId} />}
        {tab === "activity" && (
          <Activity
            events={timeline.data ?? []}
            pending={timeline.isPending}
            error={timeline.error}
            names={Object.fromEntries(contacts.map((c) => [c.id, c.full_name ?? "A person"]))}
            fit={company.fit_score ?? null}
            open={seeker}
          />
        )}
        {seeker && tab === "people" && (
          <div className="flex min-w-0 flex-col gap-3">
            {peopleCard}
            <AddPerson company={company} onAdded={refresh} />
            <LinkedInCard company={company} contacts={contacts} liveNote={messages.some((m) => m.state === "generated")} onChanged={refresh} />
          </div>
        )}
        {seeker && tab === "activity" && (
          <div className="mt-3 flex min-w-0 flex-col gap-3">
            {callsCard}
            {changesCard}
            <Link to="/leads/$companyId" params={{ companyId }} search={{ tab: "journey" }} className="w-fit text-small font-semibold text-primary hover:underline">
              See the journey step by step
            </Link>
          </div>
        )}
        {seeker ? (
          <div hidden={tab !== "overview"} className="space-y-3">
            <div className="grid grid-cols-1 items-start gap-3 lg:grid-cols-[minmax(0,1fr)_320px]">
              <div className="flex min-w-0 flex-col gap-3">
                <Research company={company} />
                <OpenRoles company={company} readOnly={isViewing(workspace)} ycJobsUrl={lead.data.yc_jobs_url} />
                {notesCard}
              </div>
              <ProofSection companyId={companyId} noteId={messages.find((m) => m.state === "generated")?.id} written={messages.length > 0} readOnly={isViewing(workspace)} />
            </div>
            <details className="group">
              <summary className="flex w-fit cursor-pointer list-none items-center gap-1.5 py-1 text-body font-semibold text-ink-2 hover:text-ink">
                <ChevronRight className="size-4 transition-transform group-open:rotate-90" aria-hidden /> More
              </summary>
              <div className="mt-2 grid items-start gap-3 lg:grid-cols-2">
                <EditLead key={company.row_version} company={company} campaigns={campaigns.data ?? []} onSaved={refresh} />
                {alsoCard}
                {ruleCard}
                <DirectoryCard companyId={company.id} />
                <DangerZone company={company} />
              </div>
            </details>
          </div>
        ) : (
          <div hidden={tab !== "overview"} className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
            <div className="flex min-w-0 flex-col gap-5">
              <Research company={company} />
              {notesCard}
              {peopleCard}
              <AddPerson company={company} onAdded={refresh} />
              <LinkedInCard company={company} contacts={contacts} liveNote={messages.some((m) => m.state === "generated")} onChanged={refresh} />
              <DirectoryCard companyId={company.id} />
              {callsCard}
              {changesCard}
              {activity}
            </div>
            <div className="flex flex-col gap-5">
              {ruleCard}
              <EditLead key={company.row_version} company={company} campaigns={campaigns.data ?? []} onSaved={refresh} />
              {alsoCard}
              <DangerZone company={company} />
            </div>
          </div>
        )}
    </Sections>
  );
}

/** What a held lead is waiting for, and the ways to let it carry on. */
function HoldPanel({ company, onDone }: { company: Company; onDone: () => void }) {
  const noRules = useNoCountryRules();
  const kind = useKind();
  const say = useSay();
  const hold = describeHold(company.hold_reason ?? "", kind);
  const [resumeTo, setResumeTo] = useState<Resume>("researched");
  const path = { params: { path: { company_id: company.id } } };
  const suggestion = (company.research as { country_suggestion?: { code: string; evidence: string } | null } | null)?.country_suggestion;
  const release = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/{company_id}/release-hold", { ...path, body: { resume_to: company.hold_reason === "needs_operator" ? resumeTo : undefined } })),
    onSuccess: onDone,
  });
  const setCountry = useMutation({
    mutationFn: async (code: string) => {
      await ok(client.PATCH("/api/companies/{company_id}", { ...path, body: { row_version: company.row_version, country_code: code } }));
      return ok(client.POST("/api/companies/{company_id}/release-hold", { ...path, body: {} }));
    },
    onSuccess: onDone,
  });
  return (
    <Card tone="attention" title={<span className="text-attention">Held: {hold.label}</span>}>
      <p className="text-body">{hold.why}</p>
      <p className="mt-1 text-body font-medium">{hold.fix}</p>
      {hold.action === "person" && (
        <p className="mt-1 text-small text-muted">Releasing the hold does not give consent, so it would only be held again. Consent belongs to a person and is recorded with them.</p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {hold.action === "country" && suggestion && (
          <Button busy={setCountry.isPending} onClick={() => setCountry.mutate(suggestion.code)}>
            <Globe2 className="size-3.5" aria-hidden /> Use {suggestion.code} and release
          </Button>
        )}
        {hold.action === "person" && (
          <a href="#add-person" className={buttonClass("primary")} onClick={(e) => (e.preventDefault(), document.getElementById("add-person")?.scrollIntoView({ behavior: "smooth", block: "start" }))}>
            <UserPlus className="size-3.5" aria-hidden /> Add a person with consent
          </a>
        )}
        {company.hold_reason === "needs_operator" && (
          <Select aria-label="Resume at" value={resumeTo} onChange={(e) => setResumeTo(e.target.value as Resume)} className="w-auto">
            {RESUME_POINTS.map((point) => (
              <option key={point} value={point}>
                Resume at {describe(leadStatus, point, kind).label.toLowerCase()}
              </option>
            ))}
          </Select>
        )}
        {hold.action !== "wait" && (
          <Button variant="secondary" busy={release.isPending} onClick={() => release.mutate()}>
            <Unlock className="size-3.5" aria-hidden /> Release hold
          </Button>
        )}
      </div>
      {suggestion && hold.action === "country" && <p className="mt-2 text-small text-muted">Suggested from the research: {suggestion.evidence}. It is a suggestion, not proof.</p>}
      <p className="mt-2 text-label text-muted">
        The stage that held it runs again within 15 minutes.{!noRules && <> A country-rule hold is refused while nothing has changed; you can also skip the country rule for this {say("lead", "company")} under <em>Country rule</em>.</>}
      </p>
      <div className="mt-2 flex items-center gap-2">
        <StartNow />
      </div>
      <Problem error={release.error ?? setCountry.error} className="mt-2" />
    </Card>
  );
}

// Not offered for a lead not yet researched, or one whose email has already left.
const NOT_RESEARCHABLE = new Set(["new", "in_sequence", "replied", "completed", "rejected", "suppressed"]);

// A lead in one of these can be pointed at a different person before the email reaches the mailbox.
const RECIPIENT_CHANGEABLE = new Set(["contacts_found", "email_ready", "copy_ready", "approved", "failed", "held"]);
// Where a person's email can be looked for again: before any email has been written to the lead.
const EMAIL_RETRY = new Set(["contacts_found", "email_ready", "failed", "held"]);
const WORKABLE = new Set(["candidate", "active"]);

/** The LinkedIn note and message written for each confirmed person, to paste into LinkedIn by hand. */
function LinkedInCard({ company, contacts, liveNote, onChanged }: { company: Company; contacts: Contact[]; /** A note waits, so reading it is the main thing to do. */ liveNote: boolean; onChanged: () => void }) {
  const say = useSay();
  const { workspace } = useCurrent();
  const queryClient = useQueryClient();
  const drafts = useQuery({ queryKey: ["linkedin-lead", company.id], queryFn: () => ok(client.GET("/api/companies/{company_id}/linkedin", { params: { path: { company_id: company.id } } })) });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["linkedin-lead", company.id] });
    void queryClient.invalidateQueries({ queryKey: ["linkedin"] });
    onChanged();
  };
  const write = useMutation({
    mutationFn: (contactId: string) => ok(client.POST("/api/contacts/{contact_id}/linkedin", { params: { path: { contact_id: contactId } } })),
    onSuccess: refresh,
  });
  const byContact = new Map((drafts.data ?? []).map((d) => [d.contact_id, d]));
  const person = (id: string) => contacts.find((c) => c.id === id);
  // Confirmed people with a profile and no message yet: one button each.
  const unwritten = contacts.filter((c) => WORKABLE.has(c.status) && c.linkedin_url && !byContact.has(c.id));
  const viewing = isViewing(workspace);
  const held = company.hold_reason === "linkedin_contacted";
  // A lead nobody could find a provable address for: LinkedIn is the way in, so this card opens.
  const noEmail = company.status === "failed" && (company.failure_kind === "no_person" || company.failure_kind === "no_email");
  return (
    <Card
      collapsible
      forceOpen={noEmail && (drafts.data?.length ?? 0) > 0}
      tour="lead-linkedin"
      title={`LinkedIn (${drafts.data?.length ?? 0})`}
      subtitle={
        noEmail && (drafts.data?.length ?? 0) > 0
          ? say("No email we could prove", "No address we could prove") + ", so LinkedIn is the way in. Copy the messages into LinkedIn yourself: nothing is sent from here."
          : (drafts.data?.length ?? 0) > 0
            ? "Messages are written. Copy them into LinkedIn yourself: nothing is sent from here."
            : say("Nothing written yet. A message is written for a confirmed decision-maker who has a LinkedIn profile.", "Nothing written yet. A message is written for the right person once they are confirmed and have a LinkedIn profile.")
      }
    >
      {held && (
        <Callout tone="attention" title={say("The email waits for you", "The note waits for you")}>
          You messaged someone here on LinkedIn, so the {say("email", "note")} is on hold. Release the hold above when you want it written as well.
        </Callout>
      )}
      <QueryState query={drafts}>
        {(rows) => (
          <div className="space-y-3">
            {rows.length === 0 && unwritten.length === 0 && (
              <p className="text-small text-muted">Nothing yet. A message is written for a confirmed {say("decision-maker", "person")} who has a LinkedIn profile; use Find LinkedIn on a person, and confirm that they work here, to get one.</p>
            )}
            {rows.map((draft, i) => (
              <LinkedInDraftCard key={draft.id} draft={draft} person={person(draft.contact_id)?.full_name} profile={person(draft.contact_id)?.linkedin_url} readOnly={viewing} quiet={say(false, i > 0 || company.status === "held" || company.bucket === "decision" || Boolean(liveNote))} onChanged={refresh} />
            ))}
            {!viewing &&
              unwritten.map((c) => (
                <div key={c.id} className="flex flex-wrap items-center gap-3 text-small">
                  <span className="font-medium">{c.full_name}</span>
                  <Button size="sm" variant="secondary" busy={write.isPending && write.variables === c.id} onClick={() => write.mutate(c.id)}>
                    Write LinkedIn message
                  </Button>
                </div>
              ))}
            <Problem error={write.error} />
          </div>
        )}
      </QueryState>
    </Card>
  );
}

/** Look again at who a search found: one search per person and one model call, then people whose
 * profile says they work elsewhere are set aside. Nobody you confirmed or wrote to is touched. */
function CheckPeople({ company, contacts, onDone }: { company: Company; contacts: Contact[]; onDone: () => void }) {
  const say = useSay();
  const { workspace } = useCurrent();
  const check = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/{company_id}/check-people", { params: { path: { company_id: company.id } } })),
    onSuccess: onDone,
  });
  const [finding, setFinding] = useState(false);
  // Offered when nobody at the lead can be written to, or the people or email step failed for it.
  const nobody = !contacts.some((c) => WORKABLE.has(c.status));
  const stuck = company.status === "failed" && (company.failed_stage === "contacts" || company.failed_stage === "email");
  if (isViewing(workspace)) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-line pt-3" data-tour="lead-check-people">
      <Button size="sm" variant={say(nobody || stuck, false) ? "primary" : "secondary"} onClick={() => setFinding(true)} title={say("Search this company for more people: the ones who decide, recruiters, or any role you name. You choose whether to find their email, write a LinkedIn message, or both", "Search this company for more people: the ones who decide, recruiters, or any role you name. You choose whether to find their work address, write a LinkedIn message, or both")}>
        {nobody || stuck ? "Find people again" : "Find more people"}
      </Button>
      <Button size="sm" variant="secondary" busy={check.isPending} onClick={() => check.mutate()} title="One search per person and one model call: sets aside people whose profile says they work elsewhere">
        Check who works here
      </Button>
      {finding && <FindPeopleDialog targets={[{ id: company.id, name: company.name ?? company.domain }]} onClose={() => setFinding(false)} onDone={onDone} />}
      {check.data && (
        <span className="text-small text-muted" role="status">
          {check.data.checked === 0
            ? "Nobody to check."
            : `Checked ${check.data.checked}: ${check.data.works_here} work here, ${check.data.not_here} set aside, ${check.data.unsure} still unsure.`}
        </span>
      )}
      <Problem error={check.error} />
    </div>
  );
}

function Person({
  contact,
  onChanged,
  retryAfterEdit,
  company,
  recipient,
  writtenTo,
}: {
  contact: Contact;
  onChanged: () => void;
  retryAfterEdit: boolean;
  company: Company;
  recipient: boolean;
  writtenTo: boolean;
}) {
  const when = useWhen();
  const kind = useKind();
  const say = useSay();
  const companyId = company.id;
  const queryClient = useQueryClient();
  const [panel, setPanel] = useState<"edit" | "consent" | null>(null);
  const [suppressing, setSuppressing] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const remove = useMutation({
    mutationFn: () => ok(client.DELETE("/api/contacts/{contact_id}", { params: { path: { contact_id: contact.id } } })),
    onSuccess: () => {
      setRemoving(false);
      onChanged();
    },
  });
  const confirm = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/confirm", { params: { path: { contact_id: contact.id } } })),
    onSuccess: onChanged,
  });
  const unconfirmed = contact.status === "unconfirmed";
  const notHere = contact.status === "not_here";
  const markNotHere = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/not-here", { params: { path: { contact_id: contact.id } }, body: { note: "" } })),
    onSuccess: onChanged,
  });
  const choose = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/{company_id}/change-recipient", { params: { path: { company_id: companyId } }, body: { contact_id: contact.id } })),
    onSuccess: () => {
      setChoosing(false);
      onChanged();
    },
  });
  const canChoose = !recipient && WORKABLE.has(contact.status) && RECIPIENT_CHANGEABLE.has(company.status);
  const suppress = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/suppress", { params: { path: { contact_id: contact.id } } })),
    onSuccess: () => {
      setSuppressing(false);
      onChanged();
    },
  });
  const gone = contact.status === "forgotten";
  const { workspace } = useCurrent();
  const findLinkedin = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/find-linkedin", { params: { path: { contact_id: contact.id } } })),
    onSuccess: (found) => {
      if (found.url) onChanged();
    },
  });
  const removeLinkedin = useMutation({
    mutationFn: () => ok(client.PATCH("/api/contacts/{contact_id}", { params: { path: { contact_id: contact.id } }, body: { linkedin_url: "" } })),
    onSuccess: onChanged,
  });
  const retryEmail = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/retry-email", { params: { path: { contact_id: contact.id } } })),
    onSuccess: () => {
      for (const key of ["runs", "status"]) void queryClient.invalidateQueries({ queryKey: [key] });
      onChanged();
    },
  });
  const canRetryEmail = !gone && WORKABLE.has(contact.status) && EMAIL_RETRY.has(company.status);
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="flex size-6 items-center justify-center rounded-full bg-primary-soft font-mono text-label font-semibold text-primary-on-soft">{contact.rank}</span>
            <span className="font-semibold">{contact.full_name ?? "(no name)"}</span>
            {contact.title && <span className="text-small text-muted">{contact.title}</span>}
            {unconfirmed && (
              <span className="rounded-full bg-attention-soft px-2 py-0.5 text-label font-medium text-attention" title={contact.placement_note ?? "A search found this person, but their profile does not clearly say they work here."}>
                Unconfirmed: check they work here
              </span>
            )}
            {notHere && <span className="rounded-full bg-surface-3 px-2 py-0.5 text-label font-medium text-muted">Works elsewhere</span>}
            {!unconfirmed && !notHere && contact.status !== "active" && contact.status !== "candidate" && <span className="rounded bg-surface-3 px-1.5 text-label">{words(contact.status)}</span>}
            {recipient && <span className="rounded-full bg-primary-soft px-2 py-0.5 text-label font-medium text-primary-on-soft">{say("The email is to this person", "The note is to this person")}</span>}
            {contact.linkedin_url ? (
              <span className="inline-flex items-center gap-2">
                <a href={contact.linkedin_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-label font-medium text-primary hover:underline">
                  LinkedIn <ExternalLink className="size-3" aria-hidden />
                </a>
                {!gone && !isViewing(workspace) && (
                  <button
                    type="button"
                    onClick={() => removeLinkedin.mutate()}
                    disabled={removeLinkedin.isPending}
                    className="text-label text-muted hover:text-error hover:underline disabled:opacity-60"
                    title="Wrong person? Remove this profile. You can add the right one under Edit."
                  >
                    {removeLinkedin.isPending ? "Removing…" : "Remove"}
                  </button>
                )}
              </span>
            ) : (
              !gone && (
                <button
                  type="button"
                  onClick={() => findLinkedin.mutate()}
                  disabled={findLinkedin.isPending || !contact.full_name}
                  className="text-label font-medium text-primary hover:underline disabled:opacity-60"
                  title="One search for this person's LinkedIn profile"
                >
                  {findLinkedin.isPending ? "Searching…" : "Find LinkedIn"}
                </button>
              )
            )}
            {findLinkedin.isSuccess && !findLinkedin.data.url && <span className="text-label text-muted">No clear match found: add it by hand under Edit</span>}
            {contact.created_at && (
              <span className="text-label text-muted" title={when(contact.created_at)}>
                found {ago(contact.created_at)}
              </span>
            )}
          </div>
          {(unconfirmed || notHere) && contact.placement_note && <p className="mt-1 pl-8 text-small text-muted">{contact.placement_note}</p>}
          <ul className="mt-1.5 space-y-1 pl-8">
            {contact.emails.map((email) => (
              <li key={email.id} className="flex flex-wrap items-center gap-2 text-small">
                <Mail className="size-3.5 text-muted" aria-hidden />
                <span className="font-mono">{email.email ?? "(erased)"}</span>
                <StatusBadge status={describe(emailStatus, email.status, kind)} />
                <span className="text-muted">
                  {words(email.provenance)}
                  {email.found_by && ` · found by ${email.found_by}`}
                  {email.verified_by && ` · checked by ${email.verified_by}`}
                  {email.verified_at && ` ${ago(email.verified_at)}`}
                </span>
                {!gone && WORKABLE.has(contact.status) && <SkipCheck email={email} personName={contact.full_name} />}
              </li>
            ))}
            {contact.emails.length === 0 && <li className="text-small text-muted">No address yet.</li>}
            {contact.refresh_email && <li className="text-small font-medium text-primary">Email search queued: it runs within 15 minutes.</li>}
          </ul>
        </div>
        {!gone && (
          <div className="flex flex-wrap gap-1">
            {(unconfirmed || notHere) && (
              <Button size="sm" variant={say(notHere, true) ? "secondary" : "primary"} busy={confirm.isPending} onClick={() => confirm.mutate()}>
                {notHere ? "They do work here" : "Confirm they work here"}
              </Button>
            )}
            {(unconfirmed || WORKABLE.has(contact.status)) && !writtenTo && (
              <Button variant="ghost" size="sm" busy={markNotHere.isPending} onClick={() => markNotHere.mutate()} title={say("Keep them on the lead, set aside; they are never written to", "Keep them in the list, set aside; they are never written to")}>
                Doesn't work here
              </Button>
            )}
            <Button variant="ghost" size="sm" onClick={() => setPanel(panel === "edit" ? null : "edit")}>
              Edit
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setPanel(panel === "consent" ? null : "consent")}>
              Record consent
            </Button>
            {canRetryEmail && !contact.refresh_email && (
              <Button variant="ghost" size="sm" busy={retryEmail.isPending} onClick={() => retryEmail.mutate()} title={say("Search for this person's email again, with fresh answers from the vendors", "Search for this person's address again")}>
                <RefreshCw className="size-3.5" aria-hidden /> {say("Find email again", "Find address again")}
              </Button>
            )}
            {canChoose && (
              <Button variant="ghost" size="sm" onClick={() => setChoosing(true)}>
                Write to this person instead
              </Button>
            )}
            {!writtenTo && (
              <Button variant="danger-ghost" size="sm" onClick={() => setRemoving(true)}>
                Remove
              </Button>
            )}
            <Button variant="danger-ghost" size="sm" onClick={() => setSuppressing(true)}>
              {say("Suppress", "Do not contact")}
            </Button>
          </div>
        )}
      </div>
      <Problem error={findLinkedin.error ?? retryEmail.error ?? markNotHere.error ?? confirm.error} className="mt-2" />
      {panel === "edit" && (
        <EditPerson
          contact={contact}
          retry={retryAfterEdit ? () => ok(client.POST("/api/companies/{company_id}/retry", { params: { path: { company_id: companyId } } })) : undefined}
          onSaved={() => {
            setPanel(null);
            onChanged();
          }}
        />
      )}
      {panel === "consent" && (
        <ConsentForm
          contactId={contact.id}
          onClose={() => setPanel(null)}
          onSaved={() => {
            setPanel(null);
            onChanged();
          }}
        />
      )}
      {confirm.error && (
        <div className="mt-2">
          <Problem error={confirm.error} />
        </div>
      )}
      {choosing && (
        <Confirm title={`Write to ${contact.full_name ?? "this person"} instead?`} confirmLabel="Write to them" busy={choose.isPending} error={choose.error} onClose={() => setChoosing(false)} onConfirm={() => choose.mutate()}>
          <p>They are put first. {say("An email", "A note")} waiting for review (or approved and not yet in your mailbox) is cancelled, and the {say("lead", "company")} goes back to the email step, which reuses an address it already has before paying for a new one.</p>
        </Confirm>
      )}
      {removing && (
        <Confirm title={`Remove ${contact.full_name ?? "this person"} from this ${say("lead", "company")}?`} confirmLabel="Remove" busy={remove.isPending} error={remove.error} onClose={() => setRemoving(false)} onConfirm={() => remove.mutate()}>
          <p>Use this for someone who does not work here, such as a wrong match from a search. Their card, addresses and consents are deleted; nothing goes on the do-not-contact list.</p>
        </Confirm>
      )}
      {suppressing && (
        <Confirm title={`Never contact ${contact.full_name ?? "this person"} again?`} confirmLabel={say("Suppress", "Add to the do-not-contact list")} busy={suppress.isPending} error={suppress.error} onClose={() => setSuppressing(false)} onConfirm={() => suppress.mutate()}>
          <p>Their address goes on the do-not-contact list, their unsent {say("emails", "notes")} are cancelled, and any draft waiting in your mailbox is deleted. This cannot be undone here.</p>
        </Confirm>
      )}
    </li>
  );
}

/** Correct a person or give them a new address. If the email step had failed, it is retried after. */
function EditPerson({ contact, retry, onSaved }: { contact: Contact; retry?: () => Promise<unknown>; onSaved: () => void }) {
  const say = useSay();
  const [name, setName] = useState(contact.full_name ?? "");
  const [title, setTitle] = useState(contact.title ?? "");
  const [email, setEmail] = useState("");
  const [linkedin, setLinkedin] = useState(contact.linkedin_url ?? "");
  const hasAddress = contact.emails.some((e) => e.email);
  const current = contact.emails.find((e) => e.is_primary)?.email;
  const save = useMutation({
    mutationFn: async () => {
      await ok(
        client.PATCH("/api/contacts/{contact_id}", {
          params: { path: { contact_id: contact.id } },
          body: {
            full_name: name.trim(),
            title: title.trim(),
            email: email.trim() || undefined,
            // Sent only when changed, so saving a name does not mark the profile as yours.
            linkedin_url: linkedin.trim() !== (contact.linkedin_url ?? "") ? linkedin.trim() : undefined,
          },
        }),
      );
      if (retry) await retry();
    },
    onSuccess: onSaved,
  });
  return (
    <div className="mt-3 rounded-lg border border-line bg-surface-2 p-3">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="First and last name">
          <Input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Job title">
          <Input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field
          label={hasAddress ? "New work email" : "Work email"}
          hint={hasAddress ? `Replaces ${current ?? "the current address"} as the one written to; the old one is kept as history.` : "Optional; blank means it is looked up."}
        >
          <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="LinkedIn profile" hint="Paste their profile link; empty removes it. Yours is kept: research will not replace it." className="sm:col-span-3">
          <Input value={linkedin} placeholder="https://www.linkedin.com/in/…" onChange={(e) => setLinkedin(e.target.value)} />
        </Field>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <Button size="sm" variant={say("primary", "secondary")} busy={save.isPending} disabled={!name.trim()} onClick={() => save.mutate()}>
          {retry ? "Save and retry the email step" : "Save"}
        </Button>
        <Problem error={save.error} />
      </div>
    </div>
  );
}

function ConsentForm({ contactId, onClose, onSaved }: { contactId: string; onClose: () => void; onSaved: () => void }) {
  const say = useSay();
  const [basis, setBasis] = useState<Basis>("express");
  const [evidence, setEvidence] = useState("");
  const save = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/consents", { params: { path: { contact_id: contactId } }, body: { basis, evidence: evidence.trim() } })),
    onSuccess: onSaved,
  });
  return (
    <div className="mt-3 rounded-lg border border-line bg-surface-2 p-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Basis">
          <Select value={basis} onChange={(e) => setBasis(e.target.value as Basis)}>
            {BASES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Evidence" hint="Where the consent came from. It is kept with the record.">
          <Textarea rows={2} value={evidence} onChange={(e) => setEvidence(e.target.value)} />
        </Field>
      </div>
      <div className="mt-3 flex items-center gap-2">
        <Button size="sm" variant={say("primary", "secondary")} busy={save.isPending} disabled={!evidence.trim()} onClick={() => save.mutate()}>
          Save consent
        </Button>
        <Button size="sm" variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Problem error={save.error} />
      </div>
    </div>
  );
}

/**
 * Someone the operator knows at the company. Ticking consent records it in the same step, and on
 * a lead held for consent then releases the hold so the lead carries on.
 */
function AddPerson({ company, onAdded }: { company: Company; onAdded: () => void }) {
  const say = useSay();
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [email, setEmail] = useState("");
  const [consented, setConsented] = useState(false);
  const [basis, setBasis] = useState<Basis>("express");
  const [evidence, setEvidence] = useState("");
  const hash = useRouterState({ select: (state) => state.location.hash });
  const heldForConsent = company.status === "held" && (company.hold_reason === "consent_required" || company.hold_reason === "entity_unknown");
  // Decided when the person is added: the hold is released by then, so the page no longer says it was held.
  const [doneText, setDoneText] = useState("Person added.");
  const add = useMutation({
    onMutate: () => setDoneText(consented && heldForConsent ? `Added, and the hold is released. The ${say("lead", "company")} carries on within 15 minutes.` : "Person added."),
    mutationFn: async () => {
      await ok(
        client.POST("/api/companies/{company_id}/people", {
          params: { path: { company_id: company.id } },
          body: {
            full_name: name.trim(),
            title: title.trim() || undefined,
            email: email.trim() || undefined,
            consent_basis: consented ? basis : undefined,
            consent_evidence: consented ? evidence.trim() : undefined,
          },
        }),
      );
      if (consented && heldForConsent) await ok(client.POST("/api/companies/{company_id}/release-hold", { params: { path: { company_id: company.id } }, body: {} }));
    },
    onSuccess: () => {
      setName("");
      setTitle("");
      setEmail("");
      setEvidence("");
      setConsented(false);
      onAdded();
    },
  });
  // The address finders need a first and a last name unless the work email is given.
  const needsFullName = name.trim().split(/\s+/).length < 2 && email.trim() === "";
  const ready = name.trim() !== "" && !needsFullName && (!consented || evidence.trim() !== "");
  return (
    <Card id="add-person" collapsible forceOpen={heldForConsent || hash === "add-person"} tour="lead-add-person" tone={heldForConsent ? "attention" : undefined} title="Add a person" subtitle={`Someone you know at ${company.name ?? company.domain}. They are tried first when ${say("an email", "a note")} is written${heldForConsent ? `, and their consent is what this ${say("lead", "company")} is waiting for` : ""}.`}>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Name" hint={needsFullName && name.trim() ? "First and last name, or give their work email, so the address can be found." : undefined}>
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="First and last name" />
        </Field>
        <Field label="Job title (optional)">
          <Input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="Work email (optional)" hint="Blank means it is looked up and verified.">
          <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
      </div>
      <div className="mt-3">
        <Checkbox checked={consented} onChange={setConsented} label="This person has given consent to be contacted" hint="Only tick this if you can show where it came from." />
      </div>
      {consented && (
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label="Basis">
            <Select value={basis} onChange={(e) => setBasis(e.target.value as Basis)}>
              {BASES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Evidence" hint="Where the consent came from. It is kept with the record.">
            <Textarea rows={2} value={evidence} onChange={(e) => setEvidence(e.target.value)} />
          </Field>
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button variant={say("primary", "secondary")} busy={add.isPending} disabled={!ready} onClick={() => add.mutate()}>
          <UserPlus className="size-3.5" aria-hidden /> {consented && heldForConsent ? "Add person and release the hold" : "Add person"}
        </Button>
        <SaveNote mutation={add} done={doneText} />
        {add.isSuccess && consented && heldForConsent && <StartNow />}
      </div>
    </Card>
  );
}

type NewsItem = { date?: string; headline: string; detail?: string; matters?: string; url: string };

function NewsList({ title, items }: { title: string; items: NewsItem[] }) {
  if (items.length === 0) return null;
  return (
    <>
      {title && <Label className="mb-1 mt-3">{title}</Label>}
      <ul className="space-y-2 text-body">
        {items.map((item) => (
          <li key={item.url}>
            <a href={item.url} target="_blank" rel="noreferrer" className="font-medium text-primary hover:underline">
              {item.headline}
            </a>
            {item.date && <span className="ml-2 font-mono text-label text-muted">{item.date}</span>}
            {item.detail && <div className="text-small text-muted">{item.detail}</div>}
            {item.matters && <div className="text-small text-muted">Why it matters: {item.matters}</div>}
          </li>
        ))}
      </ul>
    </>
  );
}

type Criterion = { id: string; kind: string; criterion: string; weight: number; verdict: string; evidence?: string; source?: string };
type QualificationData = { score?: number; reason?: string; ruled_out?: boolean; criteria?: Criterion[]; why_now?: string; risks?: string[] };

const KIND_LABEL: Record<string, string> = { must_have: "Must-haves", signal: "Signs they may buy now", disqualifier: "Rule-outs" };
const KIND_ORDER = ["must_have", "signal", "disqualifier"];

/** For a rule-out, "met" is the bad outcome; for the others it is the good one. */
const outcomeOf = (c: Criterion): "good" | "bad" | "unknown" => {
  const hit = c.verdict === "met";
  const miss = c.verdict === "not_met";
  if (!hit && !miss) return "unknown";
  return (c.kind === "disqualifier" ? miss : hit) ? "good" : "bad";
};

/** The brief's criteria as cards, grouped by kind: what research found for each, and where. */
function Criteria({ data }: { data: QualificationData }) {
  const say = useSay();
  const criteria = data.criteria ?? [];
  return (
    <div className="space-y-5">
      {KIND_ORDER.map((kind) => {
        const items = criteria.filter((c) => c.kind === kind);
        if (!items.length) return null;
        // A criterion with something found gets a card; the ones nothing was found for share one short list.
        const found = items.filter((c) => outcomeOf(c) !== "unknown");
        const unknown = items.filter((c) => outcomeOf(c) === "unknown");
        const good = items.filter((c) => outcomeOf(c) === "good").length;
        const triggered = items.filter((c) => kind === "disqualifier" && c.verdict === "met").length;
        const summary = kind === "disqualifier" ? (triggered ? `${triggered} triggered` : "none triggered") : `${good} of ${items.length} ${kind === "signal" ? "seen" : "met"}`;
        return (
          <div key={kind}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-label font-semibold tracking-wide text-faint uppercase">{say(KIND_LABEL[kind], kind === "signal" ? "Good signs" : KIND_LABEL[kind])}</h3>
              <Chip tone={triggered ? "error" : good === items.length ? "good" : "stopped"}>{summary}</Chip>
            </div>
            <ul className="grid gap-2 sm:grid-cols-2">
              {found.map((c) => {
                const outcome = outcomeOf(c);
                const Icon = outcome === "good" ? Check : X;
                return (
                  <li key={c.id} className={cx("min-w-0 rounded-xl border p-3", outcome === "good" ? "border-line bg-surface" : "border-error-dot/30 bg-error-soft")}>
                    <div className="flex items-start gap-2.5">
                      <span className={cx("mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full", outcome === "good" ? "bg-good-soft text-good" : "bg-error-soft text-error")}>
                        <Icon className="size-3.5" aria-label={outcome === "good" ? "Good" : "Bad"} />
                      </span>
                      <div className="min-w-0">
                        <div className="break-words text-body font-medium text-ink">
                          {c.criterion}
                          {c.weight > 1 && kind === "must_have" && <span className="ml-1.5 text-label font-normal text-faint">counts ×{c.weight}</span>}
                        </div>
                        {c.evidence && (
                          <p className="mt-1 break-words text-small text-muted">
                            “{c.evidence}”
                            {c.source && (
                              <a href={c.source} target="_blank" rel="noreferrer" className="ml-1 font-medium text-primary hover:underline">
                                source
                              </a>
                            )}
                          </p>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
            {unknown.length > 0 && (
              <div className={cx("rounded-xl border border-line bg-surface-2 p-3", found.length > 0 && "mt-2")}>
                <div className="text-small font-medium text-ink-2">Nothing found either way ({unknown.length})</div>
                <ul className="mt-1 list-disc space-y-0.5 pl-4 text-small text-muted">
                  {unknown.map((c) => (
                    <li key={c.id} className="break-words">
                      {c.criterion}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

/** One titled box of what research found. */
function Panel({ title, count, tone, children, className }: { title: string; count?: number; tone?: "primary"; children: ReactNode; className?: string }) {
  return (
    <section className={cx("min-w-0 rounded-xl border p-4", tone === "primary" ? "border-primary-line bg-primary-soft" : "border-line bg-surface", className)}>
      <h3 className="mb-2 flex items-center gap-2 text-label font-semibold tracking-wide text-faint uppercase">
        {title}
        {count != null && <span className="tnum rounded-full bg-surface-3 px-1.5 text-label font-semibold text-muted normal-case">{count}</span>}
      </h3>
      {children}
    </section>
  );
}

/** A block of the research that folds: closed it shows a one-line summary of what is inside. */
function Fold({ icon, title, summary, open, onToggle, children }: { icon: ReactNode; title: string; summary?: ReactNode; open: boolean; onToggle: () => void; children: ReactNode }) {
  const body = useId();
  return (
    <div className="border-t border-line pt-4 first:border-0 first:pt-0">
      <h2>
        <button type="button" aria-expanded={open} aria-controls={body} onClick={onToggle} className="group flex w-full min-w-0 items-center gap-2.5 text-left">
          <ChevronDown aria-hidden className={cx("size-4 shrink-0 text-faint transition-transform group-hover:text-ink", !open && "-rotate-90")} />
          <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary-on-soft">{icon}</span>
          <span className="min-w-0 flex-1">
            <span className="block text-heading font-semibold text-ink">{title}</span>
            {!open && summary && <span className="block truncate text-small font-normal text-muted">{summary}</span>}
          </span>
        </button>
      </h2>
      {open && (
        <div id={body} className="mt-3 animate-fade">
          {children}
        </div>
      )}
    </div>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul className="list-disc space-y-1 pl-4 text-body leading-relaxed">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  );
}

/** Everything research found, at the top of the page and in four blocks: how well they fit, what we learned, the news, and your own questions. */
function Research({ company }: { company: Company }) {
  const noRules = useNoCountryRules();
  const seeker = useKind() === "job_seeker";
  const say = useSay();
  // Every hook comes before the early return below: research that lands after the first render
  // would otherwise add a hook, and React stops ("Rendered more hooks").
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  const research = (company.research ?? {}) as Record<string, unknown>;
  const list = (key: string) => ((research[key] as string[] | undefined) ?? []).filter(Boolean);
  const hooks = list("hooks");
  const products = list("products");
  const siteNews = list("news");
  const tech = list("tech");
  const newsItems = (research.news_items as NewsItem[] | undefined) ?? [];
  const triggers = (research.triggers as NewsItem[] | undefined) ?? [];
  const answers = Object.entries(company.research_answers ?? {});
  const hiring = String(research.hiring ?? "").trim();
  const sector = String(research.sector ?? "").trim();
  const summary = String(research.summary ?? "").trim();
  const qualification = research.qualification as QualificationData | undefined;
  const criteria = qualification?.criteria ?? [];
  const risks = (qualification?.risks ?? []).filter(Boolean);
  const decision = (company.policy_decision ?? {}) as { outcome?: string; rule?: string; policy_version?: number; reasons?: string[] };
  const empty = !summary && !hooks.length && !products.length && !answers.length && !company.fit_reason && !newsItems.length && !triggers.length;
  if (empty) return null;

  const must = criteria.filter((c) => c.kind === "must_have");
  const mustMet = must.filter((c) => c.verdict === "met").length;
  const signals = criteria.filter((c) => c.kind === "signal" && c.verdict === "met").length;
  const news = newsItems.length + triggers.length;
  const learned = summary || hooks.length || products.length || hiring || tech.length || siteNews.length;

  // What opens by itself depends on how much there is: the first block always, and any other only
  // when it is short (about five items or fewer). A long one stays folded with a summary line;
  // the reader's own choice wins from then on.
  const weight = {
    fit: criteria.length + (qualification?.why_now ? 2 : 0) + risks.length,
    learned: (summary ? 2 : 0) + hooks.length + products.length + siteNews.length + (hiring ? 2 : 0) + (tech.length ? 1 : 0),
    news: news * 2,
    questions: answers.length * 2,
  };
  const present = (["fit", "learned", "news", "questions"] as const).filter((id) => (id === "fit" ? criteria.length > 0 : id === "learned" ? Boolean(learned) : id === "news" ? news > 0 : answers.length > 0));
  const isOpen = (id: (typeof present)[number]) => (id in chosen ? chosen[id]! : (id === present[0] || weight[id] <= 5) && !seeker);
  const flip = (id: (typeof present)[number]) => setChosen((c) => ({ ...c, [id]: !isOpen(id) }));
  const setAll = (open: boolean) => setChosen(Object.fromEntries(present.map((id) => [id, open])));
  const brief = (text: string, n = 110) => (text.length > n ? `${text.slice(0, n).trimEnd()}…` : text);
  const headline = newsItems[0]?.headline ?? triggers[0]?.headline;

  return (
    <section data-tour="lead-research" className="card min-w-0 space-y-5 p-5 seeker:space-y-3">
      <header className="flex flex-wrap items-start gap-4">
        <FitRing score={company.fit_score} size={64} />
        <div className="min-w-[min(100%,14rem)] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-title font-semibold text-ink seeker:text-heading">{say("Research", "How they fit")}</h2>
            {company.hot && (
              <Chip tone="attention" title="A fit score above 75">
                <Flame className="size-3.5" aria-hidden /> {say("Hot", "Best match")}
              </Chip>
            )}
            {sector && <Chip tone="primary">{sector}</Chip>}
          </div>
          {company.fit_reason && <p className="mt-1 max-w-[80ch] text-body leading-relaxed text-ink-2">{company.fit_reason}</p>}
          <div className="mt-2 flex flex-wrap gap-1.5">
            {must.length > 0 && <Chip tone={mustMet === must.length ? "good" : "stopped"}>{mustMet} of {must.length} must-haves</Chip>}
            {signals > 0 && <Chip tone="good">{signals} {say(signals === 1 ? "sign they may buy" : "signs they may buy", signals === 1 ? "good sign" : "good signs")}</Chip>}
            {hooks.length > 0 && <Chip tone="primary">{hooks.length} worth mentioning</Chip>}
            {news > 0 && <Chip>{news} in the news</Chip>}
            {company.updated_at && !seeker && <span className="self-center text-small text-muted">Updated {ago(company.updated_at)}</span>}
          </div>
        </div>
      </header>

      {present.length > 1 && !seeker && (
        <div className="-mb-2 flex justify-end gap-1 text-label">
          <button type="button" onClick={() => setAll(true)} className="press inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium text-muted hover:bg-surface-2 hover:text-ink">
            <ChevronsUpDown className="size-3.5" aria-hidden /> Expand all
          </button>
          <button type="button" onClick={() => setAll(false)} className="press inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium text-muted hover:bg-surface-2 hover:text-ink">
            <ChevronsDownUp className="size-3.5" aria-hidden /> Collapse all
          </button>
        </div>
      )}

      {criteria.length > 0 && (
        <Fold
          icon={<Target className="size-4" aria-hidden />}
          title={say("How well they fit", "Must-haves and signs")}
          open={isOpen("fit")}
          onToggle={() => flip("fit")}
          summary={`${must.length ? `${mustMet} of ${must.length} must-haves met · ` : ""}${signals} ${signals === 1 ? "sign" : "signs"} seen${risks.length ? ` · ${risks.length} ${risks.length === 1 ? "risk" : "risks"}` : ""}`}
        >
          <Criteria data={qualification!} />
          {(qualification?.why_now || risks.length > 0) && (
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {qualification?.why_now && (
                <Panel title="Why now" tone="primary">
                  <p className="text-body leading-relaxed">{qualification.why_now}</p>
                </Panel>
              )}
              {risks.length > 0 && (
                <Panel title="Risks" count={risks.length}>
                  <Bullets items={risks} />
                </Panel>
              )}
            </div>
          )}
        </Fold>
      )}

      {Boolean(learned) && (
        <Fold
          icon={<Sparkles className="size-4" aria-hidden />}
          title="What we learned"
          open={isOpen("learned")}
          onToggle={() => flip("learned")}
          summary={summary ? brief(summary) : [hooks.length && `${hooks.length} worth mentioning`, products.length && `${products.length} products`, hiring && "hiring", tech.length && `${tech.length} technologies`].filter(Boolean).join(" · ")}
        >
          <div className="grid gap-3 lg:grid-cols-2">
            {summary && (
              <Panel title="What they do" className="lg:col-span-2">
                <p className="whitespace-pre-line text-body leading-relaxed">{summary}</p>
              </Panel>
            )}
            {hooks.length > 0 && (
              <Panel title={say("Worth mentioning in an email", "Worth mentioning in a note")} count={hooks.length} tone="primary">
                <Bullets items={hooks} />
              </Panel>
            )}
            {products.length > 0 && (
              <Panel title="Products and services" count={products.length}>
                <Bullets items={products} />
              </Panel>
            )}
            {hiring && (
              <Panel title="Hiring">
                <p className="whitespace-pre-line text-body leading-relaxed">{hiring}</p>
              </Panel>
            )}
            {tech.length > 0 && (
              <Panel title="Technology they use" count={tech.length}>
                <ul className="flex flex-wrap gap-1.5">
                  {tech.map((t, i) => (
                    <li key={i} className="rounded-md border border-line bg-surface-2 px-2 py-0.5 text-small">
                      {t}
                    </li>
                  ))}
                </ul>
              </Panel>
            )}
            {siteNews.length > 0 && (
              <Panel title="From their own site" count={siteNews.length}>
                <Bullets items={siteNews} />
              </Panel>
            )}
          </div>
        </Fold>
      )}

      {news > 0 && (
        <Fold
          icon={<Newspaper className="size-4" aria-hidden />}
          title="In the news"
          open={isOpen("news")}
          onToggle={() => flip("news")}
          summary={`${headline ? `${brief(headline, 80)}${news > 1 ? ` · +${news - 1} more` : ""}` : `${news} items`}`}
        >
          <div className="grid gap-3 lg:grid-cols-2">
            {newsItems.length > 0 && (
              <Panel title="Recent news about them" count={newsItems.length}>
                <NewsList title="" items={newsItems} />
              </Panel>
            )}
            {triggers.length > 0 && (
              <Panel title="Market news that may matter to them" count={triggers.length}>
                <NewsList title="" items={triggers} />
              </Panel>
            )}
          </div>
        </Fold>
      )}

      {answers.length > 0 && (
        <Fold
          icon={<MessageCircleQuestion className="size-4" aria-hidden />}
          title="Your research questions"
          open={isOpen("questions")}
          onToggle={() => flip("questions")}
          summary={`${answers.length} answered`}
        >
          <dl className="grid gap-3 lg:grid-cols-2">
            {answers.map(([q, a]) => (
              <Panel key={q} title={q}>
                <dd className="whitespace-pre-line text-body leading-relaxed">{String(a) || <span className="text-muted">No answer found.</span>}</dd>
              </Panel>
            ))}
          </dl>
        </Fold>
      )}

      {decision.outcome && !noRules && (
        <p className="border-t border-line pt-3 text-small text-muted">
          <span className="font-semibold text-ink-2">Country rule: </span>
          {words(decision.rule ?? decision.outcome)}
          {decision.policy_version != null && ` (version ${decision.policy_version})`}
          {decision.reasons && decision.reasons.length > 0 && ` · ${decision.reasons.join("; ")}`}
        </p>
      )}
    </section>
  );
}

/** Edit what the operator may change. A save marks the field as theirs: the engine keeps it. */
function EditLead({ company, campaigns, onSaved }: { company: Company; campaigns: Schemas["CampaignOut"][]; onSaved: () => void }) {
  const say = useSay();
  const [name, setName] = useState(company.name ?? "");
  const [country, setCountry] = useState(company.country_code ?? "");
  const [priority, setPriority] = useState(String(company.priority));
  const [campaign, setCampaign] = useState(company.campaign_id ?? "");
  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PATCH("/api/companies/{company_id}", {
          params: { path: { company_id: company.id } },
          body: {
            row_version: company.row_version,
            name: name.trim() || undefined,
            country_code: country.trim() || undefined,
            priority: Number(priority),
            campaign_id: campaign || undefined,
          },
        }),
      ),
    onSuccess: onSaved,
  });
  const stale = save.error instanceof ApiProblem && save.error.status === 409;
  return (
    <Card collapsible tour="lead-edit" title={say("Edit this lead", "Edit this company")} subtitle="What you save is marked as yours and kept.">
      <div className="space-y-3">
        <Field label="Name">
          <Input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Country" hint="Two letters, such as GB">
            <Input value={country} maxLength={2} onChange={(e) => setCountry(e.target.value.toUpperCase())} className="font-mono uppercase" />
          </Field>
          <Field label="Priority" hint="1 first, 9 last">
            <Input type="number" min={1} max={9} value={priority} onChange={(e) => setPriority(e.target.value)} />
          </Field>
        </div>
        <Field label={say("Campaign", "Job search")}>
          <Select value={campaign} onChange={(e) => setCampaign(e.target.value)}>
            <option value="">None</option>
            {campaigns.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button busy={save.isPending} onClick={() => save.mutate()}>
            Save changes
          </Button>
          {!stale && <SaveNote mutation={save} />}
        </div>
        {stale && <Callout tone="attention">Someone or something changed this {say("lead", "company")} since you opened it. Reload the page and try again.</Callout>}
      </div>
    </Card>
  );
}

function DangerZone({ company }: { company: Company }) {
  const say = useSay();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [dialog, setDialog] = useState<"suppress" | "delete" | null>(null);
  const [block, setBlock] = useState(false);
  const [notice, setNotice] = useState<ReactNode>(null);
  const path = { params: { path: { company_id: company.id } } };
  const refreshAll = () => {
    for (const key of ["companies", "status", "review", "lead", "journey", "timeline", "waterfall", "suppressions"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
  const suppress = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/{company_id}/suppress", path)),
    onSuccess: (result) => {
      setDialog(null);
      setNotice(`${say("Suppressed", "On the do-not-contact list")}. ${result.messages_cancelled} unsent ${say("email(s)", "note(s)")} cancelled, ${result.drafts_deleted} draft(s) deleted.${result.drafts_left.length ? ` ${result.drafts_left.length} draft(s) could not be deleted; remove them from your Drafts folder.` : ""}`);
      refreshAll();
    },
  });
  const [draftsLeft, setDraftsLeft] = useState<number | null>(null);
  const remove = useMutation({
    mutationFn: (typed: string) => ok(client.POST("/api/companies/{company_id}/delete", { ...path, body: { confirm_domain: typed, also_suppress_domain: block } })),
    onSuccess: async (result) => {
      // Drafts that could not be removed are said first; leaving the page waits for the person to read it.
      if (result.drafts_left.length > 0) {
        setDraftsLeft(result.drafts_left.length);
        return;
      }
      await leave();
    },
  });
  // Leave first, then forget this lead's data: asking the server for it again would only 404.
  const leave = async () => {
    await navigate({ to: "/leads" });
    for (const key of ["lead", "timeline", "waterfall", "journey"]) queryClient.removeQueries({ queryKey: [key, company.id] });
    for (const key of ["companies", "status", "review", "suppressions"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
  return (
    <Card collapsible tour="lead-danger" tone="error" title={<span className="text-error">Danger zone</span>}>
      {draftsLeft !== null && (
        <Dialog title={say("The lead is deleted", "The company is deleted")} onClose={() => void leave()} footer={<Button onClick={() => void leave()}>OK</Button>}>
          <p>{draftsLeft} draft{draftsLeft === 1 ? "" : "s"} could not be removed from your mailbox. Delete {draftsLeft === 1 ? "it" : "them"} from the Drafts folder.</p>
        </Dialog>
      )}
      <div className="space-y-4 text-body">
        <div>
          <div className="font-medium">Do not contact this company</div>
          <p className="mt-0.5 text-small text-muted">Everyone at {company.domain} goes on the do-not-contact list; unsent {say("emails", "notes")} are cancelled.</p>
          <Button variant="secondary" size="sm" className="mt-2" onClick={() => setDialog("suppress")}>
            <ShieldOff className="size-3.5" aria-hidden /> {say("Suppress this domain", "Add to the do-not-contact list")}
          </Button>
          {notice && <p className="mt-2 text-small text-good">{notice}</p>}
        </div>
        <div className="border-t border-line pt-4">
          <div className="font-medium">{say("Delete this lead", "Delete this company")}</div>
          <p className="mt-0.5 text-small text-muted">{say("Removes the company, its people, emails, notes and history, and any draft in your mailbox. The AI credits it used stay in your totals. A lead that has been emailed cannot be deleted: suppress it instead.", "Removes the company, its people, notes and history, and any draft in your mailbox. The AI credits it used stay in your totals. A company you have written to cannot be deleted: add it to the do-not-contact list instead.")}</p>
          <Button variant="danger" size="sm" className="mt-2" onClick={() => setDialog("delete")}>
            <Trash2 className="size-3.5" aria-hidden /> Delete permanently…
          </Button>
        </div>
      </div>
      {dialog === "suppress" && (
        <Confirm title={`Never contact anyone at ${company.domain}?`} confirmLabel={say("Suppress domain", "Add to the do-not-contact list")} busy={suppress.isPending} error={suppress.error} onClose={() => setDialog(null)} onConfirm={() => suppress.mutate()}>
          <p>The domain goes on the do-not-contact list for good. Unsent {say("emails", "notes")} are cancelled and drafts waiting in your mailbox are deleted.</p>
        </Confirm>
      )}
      {dialog === "delete" && (
        <Confirm title={`Delete ${company.name ?? company.domain}?`} confirmLabel="Delete permanently" typed={company.domain} busy={remove.isPending} error={remove.error} onClose={() => setDialog(null)} onConfirm={(typed) => remove.mutate(typed)}>
          <p>This cannot be undone. One line records that the {say("lead", "company")} was deleted, with no personal detail.</p>
          <Checkbox checked={block} onChange={setBlock} label={`Also never contact ${company.domain} again`} hint="So it cannot be added back by mistake." />
        </Confirm>
      )}
    </Card>
  );
}

/** What happened to the lead, as sentences, newest first. Minor events are behind a toggle. */
function Activity({ events, pending, error, names, fit, open }: { open?: boolean; events: Schemas["TimelineOut"][]; pending: boolean; error: unknown; names: Record<string, string>; fit: number | null }) {
  const when = useWhen();
  const kind = useKind();
  const say = useSay();
  const [detailed, setDetailed] = useState(false);
  const days = activityDays(events, names, fit, detailed, kind);
  const latest = activityDays(events, names, fit, false, kind)[0]?.lines[0];
  return (
    <Card
      collapsible
      defaultOpen={open}
      tour="lead-activity"
      title="Activity"
      subtitle={latest ? `${latest.line.text}, ${ago(latest.at)}` : say("What has happened to this lead", "What has happened to this company")}
    >
      <Problem error={error} />
      {pending ? (
        <Skeleton rows={3} />
      ) : (
        <>
          {days.length === 0 && <p className="text-small text-muted">Nothing has happened yet.</p>}
          <div className="space-y-4">
            {days.map((day) => (
              <section key={day.label}>
                <h3 className="mb-1.5 text-label font-semibold uppercase tracking-wider text-muted">{day.label}</h3>
                <ol className="relative space-y-2.5 border-l border-line pl-4">
                  {day.lines.map((row, i) => (
                    <li key={i} className="relative">
                      <span className={cx("absolute -left-[21px] top-1.5 size-2.5 rounded-full border-2 border-surface", row.line.tone === "good" ? "bg-good" : row.line.tone === "error" ? "bg-error" : row.line.tone === "attention" ? "bg-attention" : "bg-outline")} aria-hidden />
                      <div className="text-body">
                        {row.line.text}
                        {row.count > 1 && <span className="text-muted"> ×{row.count}</span>}
                        {row.by && <span className="text-small text-muted"> · by {row.by}</span>}
                      </div>
                      <div className="text-label text-muted" title={when(row.at)}>
                        {new Date(row.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </div>
                    </li>
                  ))}
                </ol>
              </section>
            ))}
          </div>
          <button type="button" onClick={() => setDetailed(!detailed)} className="mt-3 text-small font-semibold text-primary hover:underline">
            {detailed ? "Hide details" : "Show details"}
          </button>
        </>
      )}
    </Card>
  );
}
