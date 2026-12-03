/**
 * The compact guide on each everyday page of a job seeker: what they get, where they are (from
 * the live data) and the next thing to do. A seller's pages show none of these.
 *
 * Each page renders its own guide, which asks for the data itself under the page's own query
 * keys, so an answer already on the page is not asked for twice.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { useCounts } from "../app/Shell";
import { isViewing, useCurrent } from "../app/session";
import { credits } from "../lib/format";
import { discoveryLine, phaseLabel, totalsOf } from "../lib/runs";
import { useSetup } from "../lib/setup";
import { describeHold, stagesDone, stagesFor } from "../lib/status";
import { creditState, useUsage } from "../lib/usage";
import { useKind } from "../lib/words";
import { Button, buttonClass } from "../ui/core";
import { Guide } from "../ui/Guide";
import type { SettingsTab } from "./settingsTabs";

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const companies = (n: number) => count(n, "company", "companies");

/** The guide of a page, shown only to a job seeker. */
const forSeeker = <P extends object>(Body: (props: P) => ReactNode) =>
  function SeekerOnly(props: P) {
    return useKind() === "job_seeker" ? <Body {...props} /> : null;
  };

type To = "/" | "/review" | "/linkedin" | "/attention" | "/leads" | "/targets" | "/runs" | "/campaigns";
const go = (to: To, text: string, tone: "primary" | "secondary" = "primary") => (
  <Link to={to} className={buttonClass(tone)}>
    {text} <ArrowRight className="size-4" aria-hidden />
  </Link>
);

/** Open a part of this page: scroll to it and put the keyboard there. */
function reveal(selector: string) {
  const target = document.querySelector<HTMLElement>(selector);
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
  target?.focus({ preventScroll: true });
}

/** A run going now, and what the search or the research under it is doing. */
const useLiveRun = () => {
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => ok(client.GET("/api/runs")) });
  return { runs: runs.data, live: runs.data?.find((r) => r.status === "running") ?? runs.data?.find((r) => r.status === "queued") };
};

/** When a list is empty: working, failed or nothing yet, and where to go. The same on every "ready" page. */
function Nothing({ value, what, after }: { value: string; what: string; after?: string }) {
  const { status, working, attention } = useCounts();
  const { runs, live } = useLiveRun();
  if (!status.data || !runs) return null;
  if (working || live)
    return <Guide compact value={value} progress={working ? `${companies(working)} being worked on` : "A search is running"} state="waiting" now={`Nothing is needed from you. ${what} appear here when they are ready.`} action={go("/runs", "See the search", "secondary")} />;
  if (attention) return <Guide compact value={value} progress={`${companies(attention)} stopped`} state="failed" now="Look at why, then retry or leave them." action={go("/attention", "Open Failed companies")} />;
  return <Guide compact value={value} progress={`No ${what.toLowerCase()} waiting`} now={after ?? "Start a search, or add a company you like."} action={go("/runs", "Start a search")} />;
}

export const ReviewGuide = forSeeker(function ReviewGuide({ waiting, flagged, page }: { waiting?: number; flagged?: boolean; page?: "publishes" | "unlinked" }) {
  // Every note a person approved or rejected in the last 90 days, which is as far back as the report goes.
  const daily = useQuery({ queryKey: ["daily", 90], queryFn: () => ok(client.GET("/api/reports/daily", { params: { query: { days: 90 } } })) });
  const value = "A short note to the right person at each company. What you approve becomes a draft in your mailbox.";
  if (waiting === undefined || !daily.data) return null;
  const read = daily.data.days.reduce((n, d) => n + d.reviewed, 0);
  if (!waiting) return <Nothing value={value} what="Notes" after={read ? `You have read all ${read}. Open your mailbox to send the drafts, or start another search.` : undefined} />;
  return (
    <Guide
      compact
      value={value}
      progress={`${read} of ${count(read + waiting, "note")} read`}
      share={read / (read + waiting)}
      now={`${flagged ? "This one was flagged. Read what the checker found, then change it or approve it." : page === "publishes" ? "Read the note and its page." : "Read this one, then approve it, change it or reject it."}${
        page === "publishes" ? " Approving saves the note as a draft in your mailbox and makes the page public at its address." : page === "unlinked" ? " Its page will not be published: the address is not in the note." : ""
      }`}
      action={
        <Button onClick={() => reveal("[data-tour=review-editor] textarea")}>
          Read this note <ArrowRight className="size-4" aria-hidden />
        </Button>
      }
    />
  );
});

export const LinkedInGuide = forSeeker(function LinkedInGuide({ toSend }: { toSend?: number }) {
  const sent = useQuery({ queryKey: ["linkedin", "count", "sent"], queryFn: () => ok(client.GET("/api/linkedin", { params: { query: { state: "sent", limit: 1 } } })) });
  const value = "A connection note and a first message for each person, ready to paste.";
  if (toSend === undefined || !sent.data) return null;
  if (!toSend) return <Nothing value={value} what="Messages" />;
  const done = sent.data.total;
  return (
    <Guide
      compact
      value={value}
      progress={`${done} of ${count(done + toSend, "message")} sent`}
      share={done / (done + toSend)}
      now="Copy the note, send it on LinkedIn yourself, then mark it sent here."
      action={
        <Button onClick={() => reveal("[data-tour=linkedin-reader] a")}>
          Open the first one <ArrowRight className="size-4" aria-hidden />
        </Button>
      }
    />
  );
});

const DO: Partial<Record<Schemas["TriageRowOut"]["kind"], string>> = { approve: "read its note", fix_flagged: "read its flagged note", linkedin: "send its LinkedIn message", add_person: "add a person to write to", retry: "retry it" };
const SETTLED = new Set(["wait", "skip", "done"]);

export const TriageGuide = forSeeker(function TriageGuide({ rows }: { rows?: Schemas["TriageRowOut"][] }) {
  const value = "Your best matches in order, each with the one thing to do next.";
  if (!rows) return null;
  if (!rows.length) return <Nothing value={value} what="Best matches" />;
  const open = rows.filter((r) => !SETTLED.has(r.kind));
  const settled = rows.length - open.length;
  const progress = `${settled} of ${count(rows.length, "best match", "best matches")} need nothing now`;
  if (!open.length) return <Guide compact value={value} progress={progress} share={1} now="You are up to date. Add another company, or wait for the next search." action={go("/targets", "Add companies", "secondary")} />;
  return (
    <Guide
      compact
      value={value}
      progress={progress}
      share={settled / rows.length}
      now={`Next is ${open[0]!.name}: ${DO[open[0]!.kind] ?? "open it"}.`}
      action={
        <Link to="/leads/$companyId" params={{ companyId: open[0]!.id }} className={buttonClass("primary")}>
          Open {open[0]!.name} <ArrowRight className="size-4" aria-hidden />
        </Link>
      }
    />
  );
});

export const AttentionGuide = forSeeker(function AttentionGuide({ total }: { total?: number }) {
  const { review, working } = useCounts();
  const value = "Only the companies that stopped and need you, each with the reason and the fix.";
  if (total === undefined) return null;
  if (!total)
    return (
      <Guide
        compact
        value={value}
        progress="Nothing has stopped"
        state={working && !review ? "waiting" : undefined}
        now={review ? `${count(review, "note")} ${review === 1 ? "is" : "are"} ready to read.` : working ? `${companies(working)} ${working === 1 ? "is" : "are"} being worked on. Nothing is needed from you.` : "Nothing is needed from you here."}
        action={review ? go("/review", "Read the notes") : go("/leads", "See your companies", "secondary")}
      />
    );
  return (
    <Guide
      compact
      value={value}
      progress={`${companies(total)} to decide`}
      now="Read the reason, use the button beside it, or leave it as it is."
      action={
        <Button onClick={() => reveal("[data-section-id] button[aria-expanded]")}>
          Go to the first one <ArrowRight className="size-4" aria-hidden />
        </Button>
      }
    />
  );
});

export const CompaniesGuide = forSeeker(function CompaniesGuide() {
  const { status, review, attention } = useCounts();
  const { live } = useLiveRun();
  const buckets = status.data?.buckets;
  const value = "Every company found or added, how well it fits, and the person to write to.";
  if (!buckets) return null;
  const all = Object.values(buckets).reduce((a, b) => a + b, 0);
  const working = buckets.working ?? 0;
  if (!all)
    return live ? (
      <Guide compact value={value} progress="A search is running" state="waiting" now="Nothing is needed from you. Companies that fit appear here." action={go("/runs", "See the search", "secondary")} />
    ) : (
      <Guide compact value={value} progress="No companies yet" now="Start a search, or add a company you like." action={go("/runs", "Start a search")} />
    );
  const progress = `${all - working} of ${companies(all)} looked at`;
  const share = (all - working) / all;
  if (review) return <Guide compact value={value} progress={progress} share={share} now={`${count(review, "note")} ${review === 1 ? "is" : "are"} ready to read.`} action={go("/review", "Read the notes")} />;
  if (attention) return <Guide compact value={value} progress={progress} share={share} now={`${companies(attention)} ${attention === 1 ? "needs" : "need"} a decision from you.`} action={go("/attention", "Open Failed companies")} />;
  if (working) return <Guide compact value={value} progress={progress} share={share} state="waiting" now="Nothing is needed from you. Notes appear under Notes ready." action={go("/runs", "See the search", "secondary")} />;
  return <Guide compact value={value} progress={progress} share={share} now="Find more, or add a company you like." action={go("/runs", "Start a search")} />;
});

/** One company: how far it is, and whose turn it is. */
export const CompanyGuide = forSeeker(function CompanyGuide({ lead }: { lead: Schemas["LeadOut"] }) {
  const linkedin = useQuery({ queryKey: ["linkedin-lead", lead.company.id], queryFn: () => ok(client.GET("/api/companies/{company_id}/linkedin", { params: { path: { company_id: lead.company.id } } })) });
  const c = lead.company;
  const steps = stagesFor("job_seeker");
  const done = stagesDone(c.status);
  const value = "What was found about this company, the person to write to, and your note.";
  const progress = done === null ? "Off the usual path" : done < steps.length ? `${done} of ${steps.length} steps done, next: ${steps[done]!.toLowerCase()}` : `All ${steps.length} steps done`;
  const shared = { compact: true as const, value, progress, share: done === null ? undefined : done / steps.length };
  const note = lead.messages.find((m) => m.state === "generated");
  const message = linkedin.data?.find((d) => d.state === "drafted");
  const people = (
    <Button variant="secondary" onClick={() => reveal("[data-tour=lead-people] button")}>
      Go to the people
    </Button>
  );
  if (note)
    return (
      <Guide
        {...shared}
        now="The note is written. Read it, then approve it or change it."
        action={
          <Link to="/review" search={{ message: note.id }} className={buttonClass("primary")}>
            Read the note <ArrowRight className="size-4" aria-hidden />
          </Link>
        }
      />
    );
  if (c.status === "held") return <Guide {...shared} progress={`On hold: ${describeHold(c.hold_reason ?? "", "job_seeker").label}`} now={describeHold(c.hold_reason ?? "", "job_seeker").fix} />;
  if (c.bucket === "ready" && message)
    return (
      <Guide
        {...shared}
        progress="No address we could prove"
        now="A LinkedIn message is written instead. Copy it and send it yourself."
        action={
          <Button onClick={() => reveal("[data-tour=lead-linkedin] button")}>
            Go to the message <ArrowRight className="size-4" aria-hidden />
          </Button>
        }
      />
    );
  if (c.bucket === "decision") return <Guide {...shared} progress="A step stopped after every try" state="failed" now="Read the reason below, then press Retry or leave it." />;
  if (c.bucket === "screened_out") {
    if (c.status === "failed") return <Guide {...shared} progress={c.failure_kind === "no_person" ? "Nobody right to write to was found" : "No address we could prove"} now="Add a person you know there, or leave it. Nothing else is needed." action={people} />;
    return <Guide {...shared} progress="Left out" now="Nothing is needed from you. The reason is below." action={go("/leads", "See your companies", "secondary")} />;
  }
  if (c.status === "approved") return <Guide {...shared} state="waiting" now="Your approved note is saved as a draft in your mailbox soon. Nothing is needed until then." />;
  if (c.status === "in_sequence") return <Guide {...shared} now="The note is a draft in your mailbox. Open it there and press send." />;
  if (c.bucket === "done") return <Guide {...shared} now="Nothing is needed from you here." action={go("/review", "Read other notes", "secondary")} />;
  return <Guide {...shared} state="waiting" now="Nothing is needed from you. The note appears under Notes ready when it is written." />;
});

export const AddGuide = forSeeker(function AddGuide({ toConfirm, onConfirm }: { toConfirm: number; onConfirm: () => void }) {
  const { status } = useCounts();
  const buckets = status.data?.buckets;
  const value = "Any company you add is researched, and a note is written to the right person there.";
  if (!buckets) return null;
  const all = Object.values(buckets).reduce((a, b) => a + b, 0);
  if (toConfirm)
    return (
      <Guide
        compact
        value={value}
        progress={`${companies(toConfirm)} ${toConfirm === 1 ? "waits" : "wait"} for a website`}
        now="Confirm the website, so the research can start."
        action={
          <Button onClick={onConfirm}>
            Confirm websites <ArrowRight className="size-4" aria-hidden />
          </Button>
        }
      />
    );
  return (
    <Guide
      compact
      value={value}
      progress={all ? `${companies(all)} so far` : "No companies yet"}
      now="Type a website or a name, then press Add company."
      action={
        <Button onClick={() => reveal("[data-tour=add-target] input, [data-tour=target-tabs] button")}>
          Type a company <ArrowRight className="size-4" aria-hidden />
        </Button>
      }
    />
  );
});

const WEEK = 7 * 24 * 3600 * 1000;

export const RunsGuide = forSeeker(function RunsGuide({ onStart }: { onStart: () => void }) {
  const { review } = useCounts();
  const { runs, live } = useLiveRun();
  const { workspace } = useCurrent();
  const value = "Each search looks for companies that fit your job search and adds the ones that do.";
  if (!runs) return null;
  const week = runs.filter((r) => Date.now() - new Date(r.created_at).getTime() < WEEK && r.status !== "cancelled");
  const added = week.reduce((n, r) => n + totalsOf(r.counts).newLeads, 0);
  const start = isViewing(workspace) ? undefined : (
    <Button onClick={onStart}>
      Start a search <ArrowRight className="size-4" aria-hidden />
    </Button>
  );
  const progress = `${count(week.length, "run")} this week, ${companies(added)} added`;
  if (live) return <Guide compact value={value} progress={live.status === "queued" ? "A run starts soon" : ((live.phase && phaseLabel(live.phase, "job_seeker")) ?? "A run is working")} state="waiting" now="Nothing is needed from you. You can leave this page." action={review ? go("/review", "Read the notes") : undefined} />;
  if (!runs.length) return <Guide compact value={value} progress="No run yet" now="Start the first search." action={start} />;
  if (runs[0]!.status === "failed") return <Guide compact value={value} progress="The last run stopped before it finished" state="failed" now="Start another. What it found is kept." action={start} />;
  if (review) return <Guide compact value={value} progress={progress} now={`${count(review, "note")} ${review === 1 ? "is" : "are"} ready to read.`} action={go("/review", "Read the notes")} />;
  return <Guide compact value={value} progress={progress} now="Start another search when you want more." action={start} />;
});

export const RunGuide = forSeeker(function RunGuide({ run, checked }: { run: Schemas["RunOut"]; checked: number }) {
  const { review } = useCounts();
  const t = totalsOf(run.counts);
  const value = "What this run looked at, what it added, and why each company was kept or left out.";
  if (run.status === "queued") return <Guide compact value={value} progress="Waiting to start" state="waiting" now="Nothing is needed from you." />;
  if (run.status === "running") return <Guide compact value={value} progress={checked ? `${companies(checked)} checked so far` : ((run.phase && phaseLabel(run.phase, "job_seeker")) ?? "Working")} state="waiting" now="Nothing is needed from you. This page fills in as it works." />;
  if (run.status !== "succeeded") return <Guide compact value={value} progress="This run stopped before it finished" state={run.status === "failed" ? "failed" : undefined} now="What it found is kept. Start another when you like." action={go("/runs", "Start another")} />;
  const line = discoveryLine(t, "job_seeker")?.replace(/\.$/, "") ?? `${count(t.moved, "step")} completed`;
  return <Guide compact value={value} progress={line} now={review ? `${count(review, "note")} ${review === 1 ? "is" : "are"} ready to read.` : "Look at what it found below."} action={review ? go("/review", "Read the notes") : go("/leads", "See your companies", "secondary")} />;
});

export const JobSearchGuide = forSeeker(function JobSearchGuide({ all }: { all?: Schemas["CampaignOut"][] }) {
  const { review } = useCounts();
  const { live } = useLiveRun();
  const value = "Outbound looks for companies that match this, and for a person with one of these job titles.";
  if (!all) return null;
  const active = all.find((c) => c.status === "active");
  if (!active) return <Guide compact value={value} progress={all.length ? "No job search is switched on" : "No job search yet"} state={all.length ? "failed" : undefined} now={all.length ? "Press Switch on beside the one you want. Nothing is searched until then." : "Say which companies to look for and who to write to."} />;
  const musts = ((active.icp_brief as { must_haves?: unknown[] } | null)?.must_haves ?? []).length;
  const progress = `${count(active.target_titles.length, "job title")} and ${count(musts, "must-have")} set`;
  if (!active.icp_brief || !musts || (active.brief_gaps ?? []).length)
    return (
      <Guide
        compact
        value={value}
        progress={progress}
        now={musts ? "Fix what is marked under What we look for, so the matches are closer." : "Add what each company must have, so the matches are closer."}
        action={
          <Button onClick={() => reveal("[data-tour=campaign-brief] button")}>
            Go to What we look for <ArrowRight className="size-4" aria-hidden />
          </Button>
        }
      />
    );
  if (live) return <Guide compact value={value} progress={progress} state="waiting" now="Outbound is working with it. Nothing is needed from you." action={go("/runs", "See the search", "secondary")} />;
  return <Guide compact value={value} progress={progress} now={review ? `${count(review, "note")} ${review === 1 ? "is" : "are"} ready to read.` : "Change it when you want other companies, or search with it now."} action={review ? go("/review", "Read the notes") : go("/runs", "Start a search")} />;
});

export const ReportsGuide = forSeeker(function ReportsGuide({ quality }: { quality?: Schemas["QualityOut"] }) {
  const { review, working } = useCounts();
  const value = "How many notes were good as first written, where companies come from, and what it used.";
  if (!quality) return null;
  if (!quality.written)
    return <Guide compact value={value} progress="No note written yet" state={working ? "waiting" : undefined} now={working ? `${companies(working)} ${working === 1 ? "is" : "are"} being worked on. These numbers fill in after that.` : "These numbers fill in once notes are written."} action={go("/runs", working ? "See the search" : "Start a search", working ? "secondary" : "primary")} />;
  return (
    <Guide
      compact
      value={value}
      progress={`${count(quality.written, "note")} written for ${companies(quality.companies)}`}
      now={review ? `${review} of them ${review === 1 ? "waits" : "wait"} for you.` : "Nothing is needed from you here."}
      action={review ? go("/review", "Read the notes") : go("/campaigns", "Change your job search", "secondary")}
    />
  );
});

export const PrivacyGuide = forSeeker(function PrivacyGuide({ listed, onAdd }: { listed?: number; onAdd: () => void }) {
  if (listed === undefined) return null;
  return (
    <Guide
      compact
      value="Nobody on the do-not-contact list is ever written to. Anyone can be erased if they ask."
      progress={listed ? `${listed} on the do-not-contact list` : "Nobody is on the do-not-contact list"}
      now="Add your employer, or anyone you do not want to write to."
      action={
        <Button variant="secondary" onClick={onAdd}>
          Open Do not contact <ArrowRight className="size-4" aria-hidden />
        </Button>
      }
    />
  );
});

/** Settings: one guide a tab. Your profile has the full one of its own. */
export const SettingsGuide = forSeeker(function SettingsGuide({ tab }: { tab: SettingsTab }) {
  const { workspace } = useCurrent();
  const admin = workspace.role === "admin" && !isViewing(workspace);
  const setup = useSetup();
  const usage = useUsage();
  const { review } = useCounts();
  const boxes = useQuery({ queryKey: ["mailboxes"], queryFn: () => ok(client.GET("/api/mailboxes")), enabled: tab === "mailboxes" });
  const team = useQuery({ queryKey: ["team"], queryFn: () => ok(client.GET("/api/team")), enabled: tab === "team" });
  const mcp = useQuery({ queryKey: ["mcp"], queryFn: () => ok(client.GET("/api/integrations/mcp")), enabled: tab === "integrations" && admin });
  const limits = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")), enabled: tab === "limits" });
  const home = review ? go("/review", "Read the notes") : go("/", "Go to Today", "secondary");

  if (tab === "setup" && setup.data) {
    const { items } = setup.data;
    const ok = items.filter((i) => i.status === "ok").length;
    const left = items.length - ok;
    return (
      <Guide
        compact
        value="Everything Outbound needs before it can find companies and write notes for you."
        progress={`${ok} of ${count(items.length, "part")} in place`}
        share={ok / items.length}
        now={left ? "Fix the parts marked below." : "Nothing is needed. Change a part when it is no longer right."}
        action={
          left && admin ? (
            <Link to="/onboarding" className={buttonClass("primary")}>
              Continue setup <ArrowRight className="size-4" aria-hidden />
            </Link>
          ) : (
            home
          )
        }
      />
    );
  }
  if (tab === "mailboxes" && boxes.data) {
    const working = boxes.data.filter((b) => b.status === "active").length;
    const broken = boxes.data.some((b) => b.status === "error" || b.status === "needs_reconnect");
    return (
      <Guide
        compact
        value="Notes you approve are saved as drafts in your own mailbox. You press send."
        progress={working ? `${count(working, "mailbox", "mailboxes")} working` : boxes.data.length ? "No mailbox is working" : "No mailbox connected"}
        state={broken ? "failed" : undefined}
        now={broken ? "Connect the same account again below." : working ? "Nothing is needed from you here." : "Connect the one you want to write from, below."}
        action={working && !broken ? home : undefined}
      />
    );
  }
  if (tab === "limits" && limits.data) {
    const budget = limits.data.budget_per_prospect_credits as number | null | undefined;
    return (
      <Guide
        compact
        value="How much each company may use, how long your notes are, and how often Outbound searches."
        progress={limits.data.auto_discovery === false ? "Automatic search is off" : `${count(Number(limits.data.auto_discovery_per_day ?? 4), "search", "searches")} a day, ${budget == null ? "no limit for each company" : `up to ${budget} AI credits for each company`}`}
        now="Nothing is needed. Change a number below and save it."
        action={home}
      />
    );
  }
  if (tab === "plan" && usage.data) {
    const state = creditState(usage.data);
    return (
      <Guide
        compact
        value="AI credits pay for searching, research and writing."
        progress={state ? `${credits(usage.data.credits.remaining_milli, false)} of ${state.allowance.toLocaleString()} AI credits left` : "No limit on AI credits"}
        share={state ? 1 - state.share : undefined}
        state={state?.out ? "failed" : undefined}
        now={state?.out ? "Work waits until they renew. You can ask for more below." : "Nothing is needed from you here."}
        action={state?.out ? undefined : home}
      />
    );
  }
  if (tab === "team" && team.data)
    return <Guide compact value="Anyone you invite sees your companies and notes." progress={`${count(team.data.members.length, "person", "people")} in this workspace`} now="Nothing is needed. Most people work here alone." action={home} />;
  if (tab === "integrations" && admin && mcp.data) {
    const connected = mcp.data.apps.length + mcp.data.tokens.length;
    return <Guide compact value="Ask about your companies and notes from Claude, ChatGPT or another chat app." progress={connected ? `${count(connected, "connection")} set up` : "No chat app connected"} now={connected ? "Nothing is needed from you here." : "Optional. Follow the steps below to connect one."} action={home} />;
  }
  if (tab === "account") return <Guide compact value="Your sign-in: the password, and where you are signed in." progress="You are signed in" now="Nothing is needed. Change your password below if you want to." action={home} />;
  return null;
});
