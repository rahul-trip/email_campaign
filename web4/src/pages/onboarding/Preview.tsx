/**
 * Step 4 of both flows, Preview and calibrate: a few real companies from a small search, each with
 * what was checked (Pass, Fail, Unknown, with evidence), a sample draft, "Not a fit" (which adds a
 * rule-out) and a Too broad / Spot on / Too narrow control that proposes a change the person confirms.
 * Nothing is sent: drafts wait for a person, and the mailbox is asked for only when one is approved.
 */
import { Thinking } from "../../ui/Thinking";
import { a } from "../../mode/dictionary";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { ArrowRight, Check, CircleDashed, FlaskConical, Info, Loader2, Lock, Pencil, ShieldCheck, type LucideIcon } from "lucide-react";
import type { components } from "../../api/schema";
import { foundFit } from "../finding/runs-ui";
import { phaseLabel } from "../finding/runs";
import { useEffect, useRef, useState } from "react";
import { ApiProblem, client, ok } from "../../api/client";
import { useCurrent } from "../../app/session";
import { criteriaOf, tallyWords } from "../../lib/criteria";
import { cx } from "../../lib/cx";
import { credits } from "../../lib/format";
import { useSetup } from "../../lib/setup";
import { useUsage } from "../../lib/usage";
import { emailKind, type ReviewItem } from "../../lib/cards";
import { useMode } from "../../mode/ModeContext";
import { needsLook, PagePreview, usePageGate } from "../review/ProofPane";
import { ScoreChip, StatusBadge } from "../../ui/badges";
import { Block, Button, buttonClass, Card } from "../../ui/core";
import { InfoDialog } from "../../ui/overlay";
import { CriteriaList } from "../../ui/Criteria";
import { Input, Segmented } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { activeOf, mergeBrief, readBrief, useCampaigns, useSaveSearch, type Brief, type Campaign } from "./api";
import { SaveError, StepFooter } from "./Frame";
import { useDraft } from "./store";
import { serviceWaitNote } from "../../lib/serviceWait";

export const pendingKey = (workspaceId: string) => `ob.approve.${workspaceId}`;
export const setPending = (workspaceId: string, id: string | null) => {
  try {
    if (id) window.localStorage.setItem(pendingKey(workspaceId), id);
    else window.localStorage.removeItem(pendingKey(workspaceId));
  } catch {
    // storage may be refused: the person then picks the draft again
  }
};
export const getPending = (workspaceId: string): string | null => {
  try {
    return window.localStorage.getItem(pendingKey(workspaceId));
  } catch {
    return null;
  }
};

/** The drafts waiting for a person, best fit first. */
export function useSamples(limit: number, poll: boolean) {
  const q = useQuery({ queryKey: ["review"], queryFn: () => ok(client.GET("/api/review")), refetchInterval: poll ? 5000 : false });
  // The last drafts can land between the final poll and the run's end: read once more then.
  const { refetch } = q;
  const polled = useRef(poll);
  useEffect(() => {
    if (polled.current && !poll) void refetch();
    polled.current = poll;
  }, [poll, refetch]);
  const items = [...(q.data ?? [])].sort((a, b) => (b.company.fit_score ?? -1) - (a.company.fit_score ?? -1)).slice(0, limit);
  return { q, items };
}

/** Approve one draft: saved to the mailbox as a draft, never sent. A flagged draft, one with skipped steps or one whose page was not seen is read in To approve first. */
export function useApprove() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (item: ReviewItem) => {
      if (item.flagged || (item.skips?.length ?? 0) > 0 || needsLook(item.message.id, item.proof_page, item.message.generated_body)) return { needsReading: true as const, id: item.message.id };
      await ok(client.POST("/api/review/{message_id}/approve", { params: { path: { message_id: item.message.id } }, body: { edited_body: null, row_version: item.message.row_version, acknowledge_skips: false, acknowledge_flag: false } }));
      return { needsReading: false as const, id: item.message.id };
    },
    onSuccess: () => {
      for (const key of ["review", "status", "companies", "daily"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
}

export function PreviewStep({ go, rail, finish }: { go: (n: number) => void; rail: (node: React.ReactNode) => void; finish: () => void }) {
  void rail;
  const { mode, words } = useMode();
  const { workspace } = useCurrent();
  const navigate = useNavigate();
  const usage = useUsage();
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => ok(client.GET("/api/runs")), refetchInterval: 5000 });
  const liveRun = runs.data?.find((r) => r.status === "queued" || r.status === "running");
  const live = !!liveRun;
  const stuck = useQuery({ queryKey: ["companies", "service-wait"], queryFn: () => ok(client.GET("/api/companies", { params: { query: { status: "failed", limit: 10 } } })), refetchInterval: 15000 });
  const serviceWait = serviceWaitNote(stuck.data?.items.map((c) => c.last_error));
  const again = useSetup().data?.reopened === true;
  const have = useQuery({ queryKey: ["companies", "existing-count"], enabled: again, queryFn: () => ok(client.GET("/api/companies", { params: { query: { limit: 1 } } })) });
  const existing = again ? (have.data?.total ?? 0) : 0;
  const { q, items } = useSamples(mode === "job" ? 3 : 5, live);
  const [chosen, setChosen] = useState<string | null>(null);
  const current = items.find((i) => i.company.id === chosen) ?? items[0];
  const start = useMutation({
    mutationFn: (discover: number) => ok(client.POST("/api/runs", { body: { mode: "discovery", discover } })),
    onSuccess: () => void runs.refetch(),
  });
  const full = useMutation({
    mutationFn: async () => {
      if (!live) await ok(client.POST("/api/runs", { body: { mode: "discovery", discover: 10 } }));
    },
    onSuccess: () => (mode === "job" ? finish() : go(5)),
  });
  const approve = useApprove();
  const left = usage.data?.credits.remaining_milli;
  const noCredit = (left !== undefined && left !== null && left <= 0) || usage.data?.engine === false;
  const why = usage.data?.engine === false ? "The engine is stopped. Start it from the banner on Today." : left !== undefined && left !== null && left <= 0 ? "You have no AI credits left this month." : null;
  const n = items.length;
  const ask = mode === "job" ? 3 : 5;

  const onApprove = async (item: ReviewItem) => {
    setPending(workspace.id, item.message.id);
    if (mode === "customer") return go(5);
    // A job seeker connects a mailbox only now, when the first note is approved.
    const boxes = await ok(client.GET("/api/mailboxes"));
    const working = boxes.some((b) => b.status === "active");
    if (!working) return go(5);
    const done = await approve.mutateAsync(item).catch(() => null);
    if (done?.needsReading) return void navigate({ to: "/review", search: { message: done.id } as never });
    if (done) {
      setPending(workspace.id, null);
      finish();
    }
  };

  const title =
    n > 0
      ? mode === "job"
        ? `Here are ${n} ${n === 1 ? "company" : "companies"} we'd write to. Do they look right?`
        : `${n} ${n === 1 ? "account" : "accounts"} we'd qualify. Is this who you meant?`
      : `Let's see a few ${words.records.toLowerCase()} before you commit`;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-title font-semibold text-ink">{title}</h1>
        <p className="mt-1 flex items-start gap-2 text-body text-muted">
          <FlaskConical className="mt-1 size-4 shrink-0" aria-hidden />
          <span>
            Preview. Nothing is sent, and no mailbox is needed until you approve one. {left != null && <span className="tnum">You have {credits(left)} left.</span>}
          </span>
        </p>
      </div>

      {q.isError && <Notice tone="error" title="We could not load the preview" action={<Button size="sm" onClick={() => void q.refetch()}>Try again</Button>}>Nothing was lost.</Notice>}

      {q.isPending ? (
        <div className="grid gap-4 md:grid-cols-3" aria-busy="true"><Block className="h-56" /><Block className="h-56" /><Block className="h-56" /></div>
      ) : n === 0 ? (
        <Card className="space-y-3 p-6">
          <h2 className="text-heading font-semibold text-ink">{live ? "Searching now" : "No sample yet"}</h2>
          <p className="text-body text-muted">
            {live
              ? `A small search is running. The ${words.records.toLowerCase()} and a sample ${words.message.toLowerCase()} appear here as each one is researched, usually within a few minutes.`
              : `A small search finds ${ask} real ${words.records.toLowerCase()} against your ${words.criteria.toLowerCase()} and writes a sample ${words.message.toLowerCase()} for each. It uses AI credits for every ${words.record.toLowerCase()} that passes; nothing is sent.`}
          </p>
          {liveRun && <SearchPhases run={liveRun} />}
          <FoundSoFar live={live} />
          {serviceWait && <Notice tone="warn" title={serviceWait.title}>{serviceWait.body}</Notice>}
          {!live && (
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="secondary" busy={start.isPending} disabled={noCredit} onClick={() => start.mutate(ask)}>Find {ask} {words.records.toLowerCase()}</Button>
              {why && <span className="text-small text-muted">{why}</span>}
            </div>
          )}
          {again && <p data-testid="again-note" className="text-small text-ink-2">You already have {existing} {existing === 1 ? words.record.toLowerCase() : words.records.toLowerCase()}. The search leaves those out and adds only new ones; a new one uses AI credits only if it passes.</p>}
          <SaveError message={start.error instanceof ApiProblem ? start.error.message : null} />
          <p className="text-small text-muted">{live ? "You don't have to wait here: skip, and the search keeps going. Your matches appear on Today." : "You can also skip this and calibrate later from Searches."}</p>
        </Card>
      ) : mode === "job" ? (
        <JobCards items={items} current={current!} onPick={setChosen} />
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
          <section aria-label="Preview cohort">
            <div className="mb-2 flex items-baseline justify-between text-label font-semibold text-muted uppercase">
              <span>Preview cohort ({n})</span>
              <span className="normal-case">Sorted by fit score</span>
            </div>
            <ul className="space-y-3">
              {items.map((i) => (
                <li key={i.company.id}>
                  <button type="button" aria-current={i.company.id === current!.company.id} onClick={() => setChosen(i.company.id)} className={cx("block w-full rounded-card border-2 bg-surface p-4 text-left transition-colors duration-150 hover:bg-surface-2", i.company.id === current!.company.id ? "border-primary" : "border-line")}>
                    <span className="flex items-start justify-between gap-3">
                      <span className="text-heading font-semibold text-ink">{i.company.name ?? i.company.domain}</span>
                      <span className="tnum rounded-full bg-accent-mode-soft px-2.5 text-label font-semibold text-ink">Score {i.company.fit_score ?? "n/a"}</span>
                    </span>
                    <span className="mt-1 block text-small text-muted">{i.company.domain}</span>
                    <span className="mt-3 flex items-center justify-between border-t border-line pt-3">
                      <EmailLine item={i} />
                      {i.company.id === current!.company.id && <span className="text-label font-semibold text-ink-2">Inspecting</span>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <Detail item={current!} onApprove={onApprove} approving={approve.isPending} />
        </div>
      )}
      {n > 0 && mode === "job" && <Detail item={current!} onApprove={onApprove} approving={approve.isPending} />}
      {approve.error && <SaveError message="We could not approve that just now. Open it in To approve to see why." />}
      {(
        <Card as="section" aria-label="I have my own list" className="flex flex-wrap items-center justify-between gap-3 p-5">
          <div>
            <h2 className="text-heading font-semibold text-ink">{mode === "job" ? "I already have companies in mind" : "I have my own list"}</h2>
            <p className="text-small text-muted">Add one, or upload a list.{noCredit && !live ? " It needs no search." : ""}</p>
          </div>
          <Link to="/targets" className={buttonClass("secondary")}>
            Add {words.records.toLowerCase()} <ArrowRight className="size-4" aria-hidden />
          </Link>
        </Card>
      )}
      {n > 0 && <Calibrate n={n} />}
      <StepFooter onBack={() => go(3)} note={full.isError ? "The search could not start. Try again." : live && n === 0 ? "The search keeps running if you skip." : again && !live && n > 0 ? "A full search skips what you already have and uses AI credits for each new match. Skip leaves the search alone." : undefined}>
        {(n === 0 || (again && mode === "job")) && (
          // Nothing to judge yet: skipping is the way on, and the running search carries on without the person.
          <Button variant={live ? "primary" : "tertiary"} onClick={() => go(5)}>
            Skip for now <ArrowRight className="size-4" aria-hidden />
          </Button>
        )}
        {!(live && n === 0) && (
          <Button variant="secondary" busy={full.isPending} disabled={noCredit && !live} onClick={() => full.mutate()}>
            {mode === "job" ? "Start a full search" : "Start full search"} <ArrowRight className="size-4" aria-hidden />
          </Button>
        )}
      </StepFooter>
    </div>
  );
}

/**
 * What the small search has found when no sample is written yet: the companies and their fit, and in plain words why
 * there is no sample (a sample needs the right person at the company), so the panel never resets without a reason.
 */
function FoundSoFar({ live }: { live: boolean }) {
  const { words } = useMode();
  const found = useQuery({ queryKey: ["companies", "found-so-far"], queryFn: () => ok(client.GET("/api/companies", { params: { query: { sort: "newest", limit: 5 } } })), refetchInterval: live ? 5000 : false });
  const rows = found.data?.items ?? [];
  if (rows.length === 0) return null;
  const noun = words.records.toLowerCase();
  return (
    <div className="space-y-2" data-testid="found-so-far">
      <p className="text-body font-semibold text-ink">{`Found ${rows.length} ${rows.length === 1 ? words.record.toLowerCase() : noun}; ${live ? "still looking for the right person at each" : `no sample ${words.message.toLowerCase()} is written yet, because we need the right person at the ${words.record.toLowerCase()} first`}.`}</p>
      <ul className="divide-y divide-line rounded-xl border border-line bg-surface-2">
        {rows.map((c) => (
          <li key={c.id} className="flex items-center justify-between gap-3 px-4 py-2">
            <span className="min-w-0 truncate text-body text-ink">{c.name ?? c.domain}</span>
            <ScoreChip value={c.fit_score} />
          </li>
        ))}
      </ul>
      {!live && <p className="text-small text-muted">Open a {words.record.toLowerCase()} from Today to add the person you want to write to, or retry it.</p>}
    </div>
  );
}

type Run = components["schemas"]["RunOut"];
type PhaseState = "done" | "active" | "waiting";
/** How long a search runs before the page points at Skip. */
const SLOW_MS = 12_000;
const PHASES = ["looking", "screening", "researching"] as const;

/** What the small search is doing now, phase by phase, from the run's own phase and counts (Today's Live pipeline tiles). */
function SearchPhases({ run }: { run: Run }) {
  const { mode, words } = useMode();
  const kind = mode === "job" ? "job_seeker" : "seller";
  const at = run.status === "queued" ? -1 : Math.max(0, PHASES.indexOf((run.phase ?? "researching") as (typeof PHASES)[number]));
  const ff = foundFit(run);
  const detail = (i: number, state: PhaseState) => {
    if (state === "waiting") return i === 0 && run.status === "queued" ? "Waiting its turn" : "Next";
    if (i === 0) return ff ? `${ff.found} found` : "Asking the sources";
    if (i === 1) return ff ? `${ff.fit} fit so far` : "Against your must-haves";
    return `Writing a sample ${words.message.toLowerCase()} for each`;
  };
  const [info, setInfo] = useState<number | null>(null);
  // After a while a person may wonder if anything is happening: say that skipping leaves the search running.
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(t);
  }, []);
  const about = (i: number): { title: string; body: string[] } => {
    const who = mode === "job" ? "companies that could hire you" : "companies that could become your customers";
    const note = words.message.toLowerCase();
    const found = ff?.found ?? 0;
    const fit = ff?.fit ?? 0;
    const state: PhaseState = i < at ? "done" : i === at ? "active" : "waiting";
    if (i === 0)
      return {
        title: phaseLabel("looking", kind) ?? "Looking",
        body: [
          state === "done"
            ? `Done. We asked ${mode === "job" ? "job boards, hiring posts, company career pages and web search" : "startup lists, company registers and web search"} and found ${found} ${found === 1 ? "company" : "companies"}.`
            : state === "active"
              ? `Right now we are asking ${mode === "job" ? "job boards, hiring posts, company career pages and web search" : "startup lists, company registers and web search"} for ${who}. ${found > 0 ? `${found} ${found === 1 ? "has" : "have"} turned up so far.` : "Nothing has come back yet; this usually takes a minute or two."}`
              : "This starts as soon as the search gets its turn. We will ask several places for " + who + ".",
          "Next, each one is checked against what you told us you want.",
        ],
      };
    if (i === 1)
      return {
        title: phaseLabel("screening", kind) ?? "Checking",
        body: [
          state === "waiting"
            ? `Once companies come back, we read each one against the must-haves and deal-breakers you chose. Only the ones that fit go further.`
            : `We are reading each company against the must-haves and deal-breakers you chose. ${found > 0 ? `${fit} of ${found} fit so far.` : "Counts show here as the first ones are checked."}`,
          `Next, for every company that fits we research it and write a sample ${note}.`,
        ],
      };
    return {
      title: phaseLabel("researching", kind) ?? "Researching",
      body: [
        state === "waiting"
          ? `For each company that fits, we will research it, find a person to write to and write a sample ${note}.`
          : `We are researching each company that fit${fit > 0 ? ` (${fit} so far)` : ""}, finding a person to write to and writing a sample ${note}.`,
        `These are samples only. Nothing is sent. You will see them here to check, and nothing is saved to a mailbox until you approve one.`,
      ],
    };
  };
  return (
    <>
    <InfoDialog open={info !== null} title={info === null ? "" : about(info).title} onClose={() => setInfo(null)}>
      {info !== null && about(info).body.map((t) => <p key={t}>{t}</p>)}
    </InfoDialog>
    <p data-testid="live-run-note" className="mb-2 text-small text-ink-2">
      {mode === "job"
        ? "This is a real search running now. We are looking at real job openings and checking each company against what you told us. Nothing here is a made-up example. It can take a few minutes, so it is fine to wait or come back later."
        : `This is a real search running now. We are looking for real ${words.records.toLowerCase()} and checking each one against what you told us. Nothing here is a made-up example. It can take a few minutes, so it is fine to wait or come back later.`}
    </p>
    <Thinking steps={PHASES.map((p) => phaseLabel(p, kind) ?? p)} at={at < 0 ? undefined : at} delayMs={0} className="mb-2" />
    <ol aria-label="Search progress" aria-live="polite" className="grid gap-2 sm:grid-cols-3">
      {PHASES.map((p, i) => {
        const state: PhaseState = i < at ? "done" : i === at ? "active" : "waiting";
        const Icon: LucideIcon = state === "done" ? Check : state === "active" ? Loader2 : CircleDashed;
        return (
          <li key={p} aria-current={state === "active" ? "step" : undefined} className="contents">
          <button type="button" onClick={() => setInfo(i)} aria-haspopup="dialog" className={cx("flex min-h-14 min-w-0 animate-rise cursor-pointer flex-col gap-1 rounded-xl border p-3 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary", state === "active" ? "border-primary-line bg-surface" : "border-line bg-surface-2", state === "waiting" && "text-muted")}>
            <div className="flex items-center justify-between gap-2">
              <Icon className={cx("size-4", state === "done" ? "text-good" : state === "active" ? "animate-spin text-working" : "text-muted")} aria-hidden />
              <span className="tnum text-label text-muted">{i + 1}/{PHASES.length}</span>
            </div>
            <span className={cx("text-small font-semibold", state === "waiting" ? "text-muted" : "text-ink")}>{phaseLabel(p, kind)}</span>
            <span className={cx("tnum text-small", state === "waiting" ? "text-muted" : "font-semibold text-primary-on-soft")}>{detail(i, state)}</span>
          </button>
          </li>
        );
      })}
    </ol>
    {slow && (
      <p data-testid="skip-hint" className="mt-2 text-small font-semibold text-primary-on-soft">
        Taking long? You can skip. We will keep searching and tell you when it is done.
      </p>
    )}
    </>
  );
}

function EmailLine({ item }: { item: ReviewItem }) {
  const email = item.contact.emails.find((e) => e.is_primary) ?? item.contact.emails[0];
  const kind = emailKind(email?.status);
  return (
    <span className={cx("inline-flex items-center gap-1.5 text-small font-semibold", kind === "verified" ? "text-good" : "text-attention")}>
      <StatusBadge kind={kind === "verified" ? "verified" : "check"} label={kind === "verified" ? "Email: Verified" : email ? "Email: Needs check" : "No email yet"} />
    </span>
  );
}

function Detail({ item, onApprove, approving }: { item: ReviewItem; onApprove: (item: ReviewItem) => void; approving: boolean }) {
  const { mode, words } = useMode();
  const criteria = criteriaOf(item.company.research);

  const body = item.message.final_body ?? item.message.generated_body;
  const person = [item.contact.full_name, item.contact.title].filter(Boolean).join(", ");
  const gate = usePageGate(item.message.id, item.proof_page, item.message.generated_body);
  return (
    <Card as="section" className="space-y-5 p-5" aria-label={`Sample for ${item.company.name ?? item.company.domain}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-title font-semibold text-ink">{item.company.name ?? item.company.domain}</h2>
          <p className="text-small text-muted">{item.company.fit_reason ?? "No fit reason recorded."}</p>
        </div>
        <ScoreChip value={item.company.fit_score} />
      </div>
      <NotAFit item={item} />
      {criteria.length > 0 ? (
        <div>
          <div className="mb-1 flex items-center gap-2 text-label font-semibold text-muted uppercase">
            {mode === "job" ? "What we checked" : "Ideal Customer Profile (ICP) criteria and evidence"}
            <span className="normal-case">
              {tallyWords(criteria)}
            </span>
          </div>
          <CriteriaList criteria={criteria} />
        </div>
      ) : (
        <p className="text-small text-muted">Nothing was judged against a brief for this one yet.</p>
      )}
      {person && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-line bg-surface-2 px-4 py-3">
          <div className="min-w-0">
            <div className="truncate text-body font-semibold text-ink">{person}</div>
            <div className="truncate text-small text-muted">{words.contact}</div>
          </div>
          <EmailLine item={item} />
        </div>
      )}
      <div>
        <div className="mb-2 flex items-center justify-between gap-2 text-label font-semibold text-muted uppercase">
          <span>Sample {words.message.toLowerCase()}</span>
          <span className="inline-flex items-center gap-1 rounded-full bg-surface-3 px-2.5 py-0.5 normal-case"><Lock className="size-3" aria-hidden /> Draft, never auto-sent</span>
        </div>
        <div className="rounded-xl border border-line bg-surface-2 p-4">
          <div className="text-label font-semibold text-muted">Subject</div>
          <div className="mb-2 border-b border-line pb-2 text-body font-semibold text-ink">{item.message.subject}</div>
          <p className="max-h-72 overflow-auto text-body whitespace-pre-wrap text-ink">{body}</p>
        </div>
      </div>
      {gate.unseen && <SeePageFirst onSee={gate.openPreview} />}
      {item.proof_page && <PagePreview page={item.proof_page} open={gate.previewOpen} onClose={gate.closePreview} />}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <span className="mr-auto inline-flex items-center gap-1.5 text-small text-muted"><Info className="size-4 shrink-0" aria-hidden /> {mode === "job" ? "We'll ask you to connect your mailbox when you approve." : "You'll connect a work mailbox when you approve."}</span>
        <Link to="/review" search={{ message: item.message.id } as never} className="inline-flex min-h-10 items-center gap-2 rounded-control border border-line-strong bg-surface px-4 text-body font-semibold text-ink hover:bg-surface-2 pointer-coarse:min-h-11"><Pencil className="size-4" aria-hidden /> Edit</Link>
        <Button variant="primary" className="max-sm:w-full" busy={approving} disabled={gate.unseen} onClick={() => onApprove(item)}>
          <ShieldCheck className="size-4" aria-hidden /> {mode === "job" ? "Approve & save to drafts" : "Approve & save draft"}
        </Button>
      </div>
    </Card>
  );
}

/** Why Approve is off: it would publish a page the person has not seen. */
export function SeePageFirst({ onSee }: { onSee: () => void }) {
  return (
    <p className="text-small text-muted">
      Approving makes your page public.{" "}
      <button type="button" onClick={onSee} className="rounded font-semibold text-primary underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
        See the page first
      </button>
    </p>
  );
}

function JobCards({ items, current, onPick }: { items: ReviewItem[]; current: ReviewItem; onPick: (id: string) => void }) {
  const { words } = useMode();
  return (
    <ul className="grid gap-4 md:grid-cols-3">
      {items.map((i) => {
        const criteria = criteriaOf(i.company.research);
        const first = criteria.find((c) => c.evidence);
        const on = i.company.id === current.company.id;
        return (
          <li key={i.company.id}>
            <Card className={cx("flex h-full flex-col gap-3 p-5", on && "outline-2 outline-primary")}>
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="text-heading font-semibold text-ink">{i.company.name ?? i.company.domain}</h2>
                  {i.best_role && <p className="text-small text-ink-2">{i.best_role.title}</p>}
                  {i.contact.full_name && <p className="text-small text-muted">{[i.contact.full_name, i.contact.title].filter(Boolean).join(", ")}</p>}
                </div>
                <ScoreChip value={i.company.fit_score} />
              </div>
              {criteria.length > 0 ? (
                <ul className="space-y-1.5">
                  {criteria.slice(0, 3).map((c) => (
                    <li key={c.id || c.text} className="flex items-center justify-between gap-2 text-body text-ink-2">
                      <span className="min-w-0 truncate">{c.text}</span>
                      <StatusBadge kind={c.verdict} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-small text-muted">Not judged against a target profile yet.</p>
              )}
              {first?.evidence && (
                <blockquote className="rounded-xl border border-line bg-surface-2 p-3 text-small text-ink-2 italic">
                  “{first.evidence}”
                  {first.source && <a href={first.source} target="_blank" rel="noreferrer" className="mt-1 block text-label font-semibold text-primary not-italic hover:underline">{first.source.replace(/^https?:\/\/(www\.)?/, "")}</a>}
                </blockquote>
              )}
              <div className="mt-auto flex items-center justify-between border-t border-line pt-3">
                <NotAFit item={i} compact />
                <button type="button" aria-pressed={on} onClick={() => onPick(i.company.id)} className="min-h-8 rounded-control px-2 text-small font-semibold text-primary hover:bg-surface-2 pointer-coarse:min-h-11">
                  {on ? `Showing the ${words.message.toLowerCase()}` : `See the ${words.message.toLowerCase()}`}
                </button>
              </div>
            </Card>
          </li>
        );
      })}
    </ul>
  );
}

/** "Not a fit": say why in a few words and it joins the rule-outs, so the next search leaves such companies out. */
function NotAFit({ item, compact }: { item: ReviewItem; compact?: boolean }) {
  const { mode } = useMode();
  const campaigns = useCampaigns();
  const campaign = activeOf(campaigns.data);
  const save = useSaveSearch();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [done, setDone] = useState(false);
  const noun = mode === "job" ? "deal-breaker" : "rule-out";
  if (!campaign) return null;
  const add = () => {
    const why = text.trim();
    if (!why) return;
    const brief = readBrief(campaign.icp_brief);
    if (brief.disqualifiers.includes(why)) return setDone(true);
    save.mutate({ campaign, patch: { icp_brief: mergeBrief(campaign.icp_brief, { ...brief, disqualifiers: [...brief.disqualifiers, why] }) }, name: campaign.name }, { onSuccess: () => (setDone(true), setOpen(false)) });
  };
  return (
    <div className={cx(!compact && "border-y border-line py-3")}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="min-h-8 rounded-control px-2 text-small font-semibold text-ink-2 hover:bg-surface-2 hover:text-ink pointer-coarse:min-h-11">
        Not a fit{compact ? "" : ` → add ${a(noun)}`}
      </button>
      {done && <span role="status" className="ml-2 text-small text-good">Added to your {noun}s. It applies to the next search.</span>}
      {open && (
        <div className="mt-2 flex items-center gap-2">
          <Input value={text} autoFocus aria-label={`What makes ${item.company.name ?? "this one"} not a fit`} placeholder={`e.g. ${mode === "job" ? "Onsite 5 days a week" : "Under 2 warehouses"}`} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), add())} />
          <Button size="sm" busy={save.isPending} disabled={!text.trim()} onClick={add}>Add {noun}</Button>
        </div>
      )}
      <SaveError message={save.error instanceof ApiProblem ? save.error.message : null} />
    </div>
  );
}

type Verdict = "broad" | "spot" | "narrow";

/**
 * Too broad / Spot on / Too narrow. The server has no calibration call, so this proposes one change
 * from the brief itself and applies it only when the person presses the button.
 */
function Calibrate({ n }: { n: number }) {
  const { mode } = useMode();
  const { workspace } = useCurrent();
  const [d, set] = useDraft<{ verdict: Verdict | "" }>(`ob.calibrate.${workspace.id}`, { verdict: "" });
  const campaigns = useCampaigns();
  const campaign = activeOf(campaigns.data);
  const hint = mode === "job" ? "Too broad adds a deal-breaker; too narrow relaxes stage, size or places." : "Too broad adds a limit; too narrow relaxes one.";
  return (
    <Card as="section" className="space-y-3 p-5" aria-label="Calibrate">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-heading font-semibold text-ink">{mode === "job" ? `Before we search for real: how do these ${n} look?` : `How do these ${n} look?`}</h2>
          <p className="text-small text-muted">{hint}</p>
        </div>
        <Segmented
          label="How the examples look"
          value={(d.verdict || "none") as Verdict}
          onChange={(v) => set({ verdict: v })}
          options={[
            { value: "broad", label: "Too broad" },
            { value: "spot", label: "Spot on" },
            { value: "narrow", label: "Too narrow" },
          ]}
        />
      </div>
      {d.verdict === "spot" && <StatusBadge kind="pass" label="Calibrated: your brief stays as it is" />}
      {campaign && d.verdict === "broad" && <Tighten campaign={campaign} />}
      {campaign && d.verdict === "narrow" && <Loosen campaign={campaign} />}
    </Card>
  );
}

function Tighten({ campaign }: { campaign: Campaign }) {
  const { mode } = useMode();
  const save = useSaveSearch();
  const brief = readBrief(campaign.icp_brief);
  const [text, setText] = useState("");
  const [kind, setKind] = useState<"must" | "out">("out");
  const [done, setDone] = useState<string | null>(null);
  const apply = () => {
    const v = text.trim();
    if (!v) return;
    const next: Brief = kind === "must" ? { ...brief, must_haves: [...brief.must_haves, { text: v, weight: 3 }] } : { ...brief, disqualifiers: [...brief.disqualifiers, v] };
    save.mutate({ campaign, patch: { icp_brief: mergeBrief(campaign.icp_brief, next) }, name: campaign.name }, { onSuccess: () => (setDone(`Added “${v}”. It applies to the next search.`), setText("")) });
  };
  return (
    <div className="space-y-2 rounded-xl border border-line bg-surface-2 p-4">
      <p className="text-body text-ink">Add one limit and the next search is tighter. Which kind?</p>
      <Segmented label="Kind of limit" value={kind} onChange={setKind} options={[{ value: "out", label: mode === "job" ? "Deal-breaker" : "Rule-out" }, { value: "must", label: "Must-have" }]} />
      <div className="flex items-center gap-2">
        <Input value={text} aria-label="The limit to add" placeholder={kind === "must" ? "A fact that must be true" : "Something that rules a company out"} onChange={(e) => setText(e.target.value)} />
        <Button variant="secondary" busy={save.isPending} disabled={!text.trim()} onClick={apply}>Apply</Button>
      </div>
      {done && <p role="status" className="text-small text-good">{done}</p>}
      <SaveError message={save.error instanceof ApiProblem ? save.error.message : null} />
    </div>
  );
}

function Loosen({ campaign }: { campaign: Campaign }) {
  const save = useSaveSearch();
  const brief = readBrief(campaign.icp_brief);
  const [done, setDone] = useState<string | null>(null);
  const options: { label: string; next: Brief }[] = [
    ...[...brief.must_haves].sort((a, b) => b.weight - a.weight).map((m) => ({ label: `Drop the must-have “${m.text}”`, next: { ...brief, must_haves: brief.must_haves.filter((x) => x.text !== m.text) } })),
    ...(brief.funding_stages.length ? [{ label: `Allow any stage (now ${brief.funding_stages.join(", ")})`, next: { ...brief, funding_stages: [] } }] : []),
    ...(brief.size_range.trim() ? [{ label: `Allow any size (now ${brief.size_range})`, next: { ...brief, size_range: "" } }] : []),
    ...(brief.size_classes.length ? [{ label: "Allow any company size", next: { ...brief, size_classes: [] } }] : []),
    ...(brief.regions.length ? [{ label: `Allow any place (now ${brief.regions.join(", ")})`, next: { ...brief, regions: [] } }] : []),
  ].slice(0, 4);
  return (
    <div className="space-y-2 rounded-xl border border-line bg-surface-2 p-4">
      <p className="text-body text-ink">Relax one limit and more will pass. Pick the one to relax.</p>
      {options.length === 0 && <p className="text-small text-muted">There is nothing to relax: the brief has no limits set.</p>}
      <ul className="space-y-2">
        {options.map((o) => (
          <li key={o.label} className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-body text-ink">{o.label}</span>
            <Button size="sm" busy={save.isPending && save.variables?.patch.icp_brief === undefined} onClick={() => save.mutate({ campaign, patch: { icp_brief: mergeBrief(campaign.icp_brief, o.next) }, name: campaign.name }, { onSuccess: () => setDone(`${o.label}. It applies to the next search.`) })}>Apply</Button>
          </li>
        ))}
      </ul>
      {done && <p role="status" className="text-small text-good">Done: {done}</p>}
      <SaveError message={save.error instanceof ApiProblem ? save.error.message : null} />
    </div>
  );
}
