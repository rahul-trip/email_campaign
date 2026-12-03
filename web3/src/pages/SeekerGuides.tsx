/**
 * The one-row guide on the everyday pages of a job seeker: how far they are, from the live data,
 * and the next thing to press. A seller's pages show none of these.
 *
 * A page that has its own main button gets no second one here. Each guide asks for its data under
 * the page's own query keys, so an answer already on the page is not asked for twice.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { useCounts } from "../app/Shell";
import { isViewing, useCurrent } from "../app/session";
import { credits } from "../lib/format";
import { phaseLabel, totalsOf } from "../lib/runs";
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
  <Link to={to} className={buttonClass(tone, "sm")}>
    {text}
  </Link>
);

/** Open a part of this page: scroll to it and put the keyboard there. */
function reveal(selector: string) {
  const target = document.querySelector<HTMLElement>(selector);
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  target?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
  target?.focus({ preventScroll: true });
}
const show = (selector: string, text: string, tone: "primary" | "secondary" = "primary") => (
  <Button size="sm" variant={tone} onClick={() => reveal(selector)}>
    {text}
  </Button>
);

/** A run going now, and what the search or the research under it is doing. */
const useLiveRun = () => {
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => ok(client.GET("/api/runs")) });
  return { runs: runs.data, live: runs.data?.find((r) => r.status === "running") ?? runs.data?.find((r) => r.status === "queued") };
};

/** When a list is empty: working, failed or nothing yet, and where to go. The same on every "ready" page. */
function Nothing({ what }: { what: string }) {
  const { status, working, attention } = useCounts();
  const { runs, live } = useLiveRun();
  if (!status.data || !runs) return null;
  if (working || live) return <Guide progress={working ? `Working on ${companies(working)}, nothing needed` : "Searching, nothing needed"} state="waiting" action={go("/runs", "See the search", "secondary")} />;
  if (attention) return <Guide progress={`${companies(attention)} stopped`} state="failed" action={go("/attention", "See why")} />;
  return <Guide progress={`No ${what} yet`} action={go("/runs", "Start a search")} />;
}

/** Only when no note waits: with one, the count is in the page's header and Approve is the button. */
export const ReviewGuide = forSeeker(function ReviewGuide({ waiting }: { waiting?: number }) {
  return waiting === 0 ? <Nothing what="notes" /> : null;
});

export const LinkedInGuide = forSeeker(function LinkedInGuide({ toSend }: { toSend?: number }) {
  const sent = useQuery({ queryKey: ["linkedin", "count", "sent"], queryFn: () => ok(client.GET("/api/linkedin", { params: { query: { state: "sent", limit: 1 } } })) });
  if (toSend === undefined || !sent.data) return null;
  if (!toSend) return <Nothing what="messages" />;
  const done = sent.data.total;
  return <Guide progress={`${done} of ${count(done + toSend, "message")} sent`} share={done / (done + toSend)} action={show("[data-tour=linkedin-reader] a", "Open the first")} />;
});

const SETTLED = new Set(["wait", "skip", "done"]);

export const TriageGuide = forSeeker(function TriageGuide({ rows }: { rows?: Schemas["TriageRowOut"][] }) {
  if (!rows) return null;
  if (!rows.length) return <Nothing what="best matches" />;
  const open = rows.filter((r) => !SETTLED.has(r.kind));
  if (!open.length) return <Guide progress="You are up to date" state="done" action={go("/targets", "Add companies", "secondary")} />;
  return (
    <Guide
      progress={`${open.length} of ${rows.length} need you`}
      share={(rows.length - open.length) / rows.length}
      action={
        <Link to="/leads/$companyId" params={{ companyId: open[0]!.id }} className={buttonClass("primary", "sm")}>
          Open the first
        </Link>
      }
    />
  );
});

export const AttentionGuide = forSeeker(function AttentionGuide({ total }: { total?: number }) {
  const { review, working } = useCounts();
  if (total === undefined) return null;
  if (total) return <Guide progress={`${companies(total)} to decide`} action={show("[data-section-id] button[aria-expanded]", "Go to first")} />;
  if (review) return <Guide progress={`${count(review, "note")} ready`} action={go("/review", "Read notes")} />;
  return <Guide progress={working ? `Working on ${companies(working)}, nothing needed` : "Nothing has stopped"} state={working ? "waiting" : "done"} />;
});

/** Only while there is no company: the table says the rest. */
export const CompaniesGuide = forSeeker(function CompaniesGuide() {
  const { status } = useCounts();
  const { live } = useLiveRun();
  const buckets = status.data?.buckets;
  if (!buckets || Object.values(buckets).some(Boolean)) return null;
  return live ? <Guide progress="Searching, nothing needed" state="waiting" action={go("/runs", "See the search", "secondary")} /> : <Guide progress="No companies yet" action={go("/runs", "Start a search", "secondary")} />;
});

/** One company: how far it is, and whose turn it is. */
export const CompanyGuide = forSeeker(function CompanyGuide({ lead, tab }: { lead: Schemas["LeadOut"]; tab: string }) {
  const linkedin = useQuery({ queryKey: ["linkedin-lead", lead.company.id], queryFn: () => ok(client.GET("/api/companies/{company_id}/linkedin", { params: { path: { company_id: lead.company.id } } })) });
  const c = lead.company;
  const steps = stagesFor("job_seeker");
  const done = stagesDone(c.status);
  const share = done === null ? undefined : done / steps.length;
  const note = lead.messages.find((m) => m.state === "generated");
  if (note)
    return (
      <Guide
        progress="The note is ready"
        share={share}
        action={
          <Link to="/review" search={{ message: note.id }} className={buttonClass("primary", "sm")}>
            Read the note
          </Link>
        }
      />
    );
  if (c.status === "held") return <Guide progress={`On hold: ${describeHold(c.hold_reason ?? "", "job_seeker").label}`} share={share} />;
  if (c.bucket === "ready" && linkedin.data?.some((d) => d.state === "drafted"))
    return (
      <Guide
        progress="No address proven, message ready"
        share={share}
        action={
          tab === "people" ? undefined : (
            <Link to="/leads/$companyId" params={{ companyId: c.id }} search={{ tab: "people" }} className={buttonClass("primary", "sm")}>
              Open the message
            </Link>
          )
        }
      />
    );
  if (c.bucket === "decision") return <Guide progress="A step stopped after every try" state="failed" />;
  if (c.bucket === "screened_out") return <Guide progress={c.status !== "failed" ? "Left out" : c.failure_kind === "no_person" ? "Nobody right to write to" : "No address we could prove"} />;
  if (c.status === "approved") return <Guide progress="Saving the draft, nothing needed" state="waiting" share={share} />;
  if (c.status === "in_sequence") return <Guide progress="The draft is in your mailbox" state="done" share={1} />;
  if (c.bucket === "done") return <Guide progress="Nothing is needed" state="done" />;
  return <Guide progress={done === null ? "Working, nothing needed" : `${done} of ${steps.length} steps done`} state="waiting" share={share} />;
});

export const AddGuide = forSeeker(function AddGuide({ toConfirm, onConfirm }: { toConfirm: number; onConfirm: () => void }) {
  if (!toConfirm) return null;
  return (
    <Guide
      progress={`${count(toConfirm, "website")} to confirm`}
      action={
        <Button size="sm" variant="secondary" onClick={onConfirm}>
          Confirm websites
        </Button>
      }
    />
  );
});

const WEEK = 7 * 24 * 3600 * 1000;

/** The page's own button starts a search, so this one only says how it goes. */
export const RunsGuide = forSeeker(function RunsGuide() {
  const { runs, live } = useLiveRun();
  if (!runs) return null;
  if (live) return <Guide progress={live.status === "queued" ? "A run starts soon" : ((live.phase && phaseLabel(live.phase, "job_seeker")) ?? "A run is working")} state="waiting" />;
  if (runs[0]?.status === "failed") return <Guide progress="The last run stopped early" state="failed" />;
  const week = runs.filter((r) => Date.now() - new Date(r.created_at).getTime() < WEEK && r.status !== "cancelled");
  return <Guide progress={runs.length ? `${companies(week.reduce((n, r) => n + totalsOf(r.counts).newLeads, 0))} added this week` : "No run yet"} />;
});

export const RunGuide = forSeeker(function RunGuide({ run, checked }: { run: Schemas["RunOut"]; checked: number }) {
  const { review } = useCounts();
  const t = totalsOf(run.counts);
  if (run.status === "queued") return <Guide progress="Waiting to start" state="waiting" />;
  if (run.status === "running") return <Guide progress={checked ? `${companies(checked)} checked so far` : ((run.phase && phaseLabel(run.phase, "job_seeker")) ?? "Working")} state="waiting" />;
  if (run.status !== "succeeded") return <Guide progress="This run stopped early" state={run.status === "failed" ? "failed" : undefined} action={go("/runs", "Start another")} />;
  return <Guide progress={t.hasDiscovery ? `${companies(t.newLeads)} added` : `${count(t.moved, "step")} done`} state="done" action={review ? go("/review", "Read notes") : go("/leads", "See companies", "secondary")} />;
});

/** Only when the search needs something: what it looks for is on the page itself. */
export const JobSearchGuide = forSeeker(function JobSearchGuide({ all }: { all?: Schemas["CampaignOut"][] }) {
  if (!all || all.some((c) => c.status === "active")) return null;
  return <Guide progress={all.length ? "No job search is on" : "No job search yet"} state={all.length ? "failed" : undefined} />;
});

export const ReportsGuide = forSeeker(function ReportsGuide({ quality }: { quality?: Schemas["QualityOut"] }) {
  const { review, working } = useCounts();
  if (!quality) return null;
  if (!quality.written) return <Guide progress="No note written yet" state={working ? "waiting" : undefined} action={working ? undefined : go("/runs", "Start a search")} />;
  return <Guide progress={`${count(quality.written, "note")} written`} action={review ? go("/review", "Read notes") : undefined} />;
});

export const PrivacyGuide = forSeeker(function PrivacyGuide({ listed, onAdd }: { listed?: number; onAdd: () => void }) {
  if (listed === undefined) return null;
  return (
    <Guide
      progress={listed ? `${listed} on the do-not-contact list` : "Nobody is on your do-not-contact list"}
      action={
        <Button size="sm" variant="secondary" onClick={onAdd}>
          Open the list
        </Button>
      }
    />
  );
});

/** Settings: a row only on a tab with something to count or to fix. */
export const SettingsGuide = forSeeker(function SettingsGuide({ tab }: { tab: SettingsTab }) {
  const { workspace } = useCurrent();
  const admin = workspace.role === "admin" && !isViewing(workspace);
  const setup = useSetup();
  const usage = useUsage();
  const boxes = useQuery({ queryKey: ["mailboxes"], queryFn: () => ok(client.GET("/api/mailboxes")), enabled: tab === "mailboxes" });

  if (tab === "setup" && setup.data) {
    const { items } = setup.data;
    const ready = items.filter((i) => i.status === "ok").length;
    return (
      <Guide
        progress={`${ready} of ${count(items.length, "part")} in place`}
        share={ready / items.length}
        state={ready === items.length ? "done" : undefined}
        action={
          ready < items.length && admin ? (
            <Link to="/onboarding" className={buttonClass("primary", "sm")}>
              Continue setup
            </Link>
          ) : undefined
        }
      />
    );
  }
  if (tab === "mailboxes" && boxes.data) {
    const working = boxes.data.filter((b) => b.status === "active").length;
    const broken = boxes.data.some((b) => b.status === "error" || b.status === "needs_reconnect");
    if (broken) return <Guide progress="Connect the same account again" state="failed" />;
    return <Guide progress={working ? `${count(working, "mailbox", "mailboxes")} working` : boxes.data.length ? "No mailbox is working" : "No mailbox connected"} state={working ? "done" : undefined} />;
  }
  if (tab === "plan" && usage.data) {
    const state = creditState(usage.data);
    return <Guide progress={state ? `${credits(usage.data.credits.remaining_milli, false)} of ${state.allowance.toLocaleString()} AI credits left` : "No limit on AI credits"} share={state ? 1 - state.share : undefined} state={state?.out ? "failed" : undefined} />;
  }
  return null;
});
