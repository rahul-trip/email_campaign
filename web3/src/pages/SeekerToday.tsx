/**
 * Today for a job seeker: one row that says what is ready or running with its one button, the best
 * notes to read, and one quiet line. Everything else is under More, closed. Until the résumé is
 * read and the profile and job search are confirmed the row is the setup's steps instead; the
 * mailbox, which can come later, is one quiet line of its own. The first search starts from here.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { useCounts } from "../app/Shell";
import { isViewing, useCurrent, useIsAdmin } from "../app/session";
import { SEEKER_STEPS, seekerProgress, sentToSetup, setupComesFirst } from "../lib/seeker";
import { useSetup, type SetupItem } from "../lib/setup";
import { ChatAppsNudge } from "../ui/ChatAppsNudge";
import { buttonClass, Chip, PageHeader, Skeleton } from "../ui/core";
import { EngineStopped } from "../ui/EngineNotice";
import { Guide, Steps } from "../ui/Guide";
import { LeadIcon } from "../ui/lead";
import { SectionGroup } from "../ui/sections";
import { FitRing } from "../ui/viz";
import { useFirstSearch } from "./onboarding/FirstLeads";
import { FirstCompanies } from "./onboarding/seeker/FirstCompanies";
import { ActiveCampaign, Activity, BehindTheScenes, HotLeads, NeedsYou, PlansDue, Sources } from "./Today";

const some = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** What is ready, waiting or needs them, and the one button for it. */
function Now({ searching }: { searching: boolean }) {
  const { status, review, linkedin, attention, working } = useCounts();
  if (!status.data) return <Skeleton rows={1} />;
  const button = (to: "/review" | "/linkedin" | "/attention" | "/leads" | "/runs", text: string, tone: "primary" | "secondary" = "primary") => (
    <Link to={to} className={buttonClass(tone, "sm")}>
      {text}
    </Link>
  );
  if (review) return <Guide progress={`${some(review, "note")} ready`} action={button("/review", "Start reviewing")} />;
  if (linkedin) return <Guide progress={`${some(linkedin, "LinkedIn message")} ready`} action={button("/linkedin", "Open messages")} />;
  if (attention) return <Guide progress={`${some(attention, "company", "companies")} stopped`} state="failed" action={button("/attention", "See why")} />;
  if (working || searching) return <Guide progress={working ? `Working on ${some(working, "company", "companies")}, nothing needed` : "Searching, nothing needed"} state="waiting" action={button("/leads", "See companies", "secondary")} />;
  return <Guide progress="Nothing is ready yet" action={button("/runs", "Start a search")} />;
}

/** The mailbox, once the rest is set up: one quiet line and its button while it is missing or broken. */
function MailboxLine({ item, viewing }: { item: SetupItem; viewing: boolean }) {
  if (item.status === "ok") return null;
  const missing = item.status === "missing";
  return (
    <p data-testid="mailbox-line" className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-small text-muted">
      <span>{missing ? "No mailbox yet: approved notes wait until you connect one." : "Your mailbox needs connecting again: approved notes wait until it is."}</span>
      {!viewing && (
        <Link to="/settings" search={{ tab: "mailboxes" }} className={buttonClass("secondary", "sm")}>
          {missing ? "Connect a mailbox" : "Open mailboxes"}
        </Link>
      )}
    </p>
  );
}

/** A step behind a ticked one is still open: say which, why it matters, and where to finish it. */
function SkippedNote({ step, missing, link }: { step: number; missing: string | null; link: boolean }) {
  const [after, open] = SKIPPED[step] ?? ["", "Finish it"];
  return (
    <>
      {SEEKER_STEPS[step - 1]} is not done{missing ? ` (${missing})` : ""}: {after}{" "}
      {link && (
        <Link to="/onboarding" search={{ step } as never} className="font-semibold text-primary hover:underline">
          {open}
        </Link>
      )}
    </>
  );
}

const SKIPPED: Record<number, [string, string]> = {
  2: ["everything is suggested from it, so nothing else can start.", "Add your résumé"],
  3: ["no note is written until your profile is confirmed.", "See what we suggest"],
  4: ["no search runs and no note is written until it is.", "Check and confirm"],
};

/** Setup is through and no company was looked for yet: the first search, one press away. */
function FirstSearch() {
  const f = useFirstSearch({ showLast: true });
  return (
    <section aria-label="Find your first companies" data-testid="first-companies" className="mb-4">
      <FirstCompanies f={f} quiet={f.added > 0 || Boolean(f.live)} />
    </section>
  );
}

/** A note as one link: whose it is, how well the company fits, and how it starts. */
function NoteCard({ item }: { item: Schemas["ReviewItemOut"] }) {
  const name = item.company.name ?? item.company.domain;
  return (
    <Link to="/review" search={{ message: item.message.id }} className="card card-hover flex min-w-0 flex-col gap-2 p-4">
      <span className="flex items-center gap-2.5">
        <LeadIcon domain={item.company.domain} name={name} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-body font-semibold text-ink">{name}</span>
          <span className="block truncate text-small text-muted">{[item.contact.full_name, item.contact.title].filter(Boolean).join(" · ") || "Name unknown"}</span>
        </span>
        <FitRing score={item.company.fit_score} size={34} />
      </span>
      <span className="truncate text-body text-ink-2">{item.message.subject}</span>
      {item.flagged && (
        <Chip tone="attention" className="self-start">
          Flagged
        </Chip>
      )}
    </Link>
  );
}

export function SeekerTodayPage() {
  const { workspace } = useCurrent();
  const viewing = isViewing(workspace);
  const { status, review, linkedin, attention, working } = useCounts();
  const setup = useSetup();
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), refetchInterval: 30000 });
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const admin = useIsAdmin();
  const progress = setup.data && seekerProgress(setup.data.items);
  // The résumé, the profile and the job search: with these done, what is ready leads the page.
  const unfinished = progress && ![2, 3, 4].every(progress.done);
  // What is ready is asked for only once setup is through: before that there is nothing to show.
  const ready = Boolean(progress) && !unfinished;
  // No company yet: the first search leads. It stays for this visit once shown, so what it found (or a company just added) does not vanish.
  const firstDue = ready && admin && !viewing && setup.data?.items.find((i) => i.key === "leads")?.status !== "ok";
  const [first, setFirst] = useState(false);
  if (firstDue && !first) setFirst(true);
  const daily = useQuery({ queryKey: ["daily", 14], queryFn: () => ok(client.GET("/api/reports/daily", { params: { query: { days: 14 } } })), refetchInterval: 60000, enabled: ready });
  const notes = useQuery({ queryKey: ["review", "top"], queryFn: () => ok(client.GET("/api/review", { params: { query: { limit: 10, best: true, slim: true } } })), refetchInterval: 30000, enabled: ready });
  const messages = useQuery({ queryKey: ["linkedin", "drafted", "hot", 10], queryFn: () => ok(client.GET("/api/linkedin", { params: { query: { state: "drafted", hot: true, limit: 10 } } })), refetchInterval: 30000, enabled: ready });
  // A new job seeker is taken to setup by the frame (`Shell`); until it has, this row waits in its place.
  const fresh = Boolean(progress && admin && !viewing && setupComesFirst(progress));
  const mailbox = setup.data?.items.find((i) => i.key === "mailbox");
  const top = (notes.data ?? []).slice(0, 3);
  const line = [
    `${daily.data?.days.at(-1)?.reviewed ?? 0} reviewed today`,
    `${review} of ${Number(settings.data?.auto_discovery_review_limit ?? 50)} ready`,
    review > 0 && linkedin > 0 && `${some(linkedin, "LinkedIn message")}`,
    working > 0 && `${working} being worked on`,
    attention > 0 && `${attention} ${attention === 1 ? "needs" : "need"} you`,
  ].filter(Boolean);
  return (
    <>
      <PageHeader title="Today" />
      <EngineStopped where="on Discovery runs" />
      <div data-tour="seeker-today">
        {setup.isPending || (fresh && !sentToSetup(workspace.id, false)) ? (
          // The shape of the setup row, so the page does not jump when it arrives.
          <div role="status" aria-label="Loading" className="card shimmer mb-4 h-14" />
        ) : unfinished ? (
          <Steps
            steps={SEEKER_STEPS}
            step={progress.next}
            done={progress.done}
            note={progress.skipped !== null && <SkippedNote step={progress.skipped} missing={progress.missing(progress.skipped)} link={admin && !viewing} />}
            action={
              viewing ? undefined : admin ? (
                <Link to="/onboarding" className={buttonClass("primary", "sm")}>
                  Continue setup
                </Link>
              ) : (
                <p className="text-small text-muted">Your workspace admin is finishing setup</p>
              )
            }
          />
        ) : (
          <Now searching={auto.data?.reason === "run_in_progress"} />
        )}
      </div>
      {(firstDue || first) && <FirstSearch />}
      {!unfinished && mailbox && <MailboxLine item={mailbox} viewing={viewing} />}
      {review > 0 && notes.isPending && <Skeleton shape="cards" rows={3} />}
      {top.length > 0 && (
        <div data-tour="ready-drafts" className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {top.map((item) => (
            <NoteCard key={item.message.id} item={item} />
          ))}
        </div>
      )}
      {ready && <p className="tnum my-4 text-small text-muted">{line.join(" · ")}</p>}
      {ready && (
        <details className="group">
          <summary className="flex w-fit cursor-pointer list-none items-center gap-1.5 py-1 text-body font-semibold text-ink-2 hover:text-ink">
            <ChevronDown className="size-4 -rotate-90 transition-transform group-open:rotate-0" aria-hidden /> More
          </summary>
          <div className="mt-3 space-y-4">
            <HotLeads data={messages.data} loading={messages.isPending} readOnly={viewing} />
            <SectionGroup storageKey="seeker-today" closed toolbar={false}>
              <NeedsYou status={status.data} />
              <PlansDue />
              <BehindTheScenes status={status.data} />
              <ActiveCampaign />
              <Sources />
              <Activity />
            </SectionGroup>
          </div>
        </details>
      )}
      <ChatAppsNudge />
    </>
  );
}
