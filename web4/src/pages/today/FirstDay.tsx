/**
 * Today before anything is ready (screens 69 and 6a): the first search at work, stage by stage,
 * where the first cards will land, what is already set up, and something useful to do meanwhile.
 * Every number is the server's: a stage's figure is how many records sit in it now (`/api/status`),
 * Discovery's is the live search's own count, and "spent" is that search's credits. No time is
 * promised (the server gives none) and nothing is emailed when drafts are ready: the bell says so.
 */
import { Link } from "@tanstack/react-router";
import { useTrack } from "../../lib/track";
import { Bell, Check, CircleDashed, CodeXml, FileUp, Loader2, Plus, UserPlus, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../../lib/cx";
import { ago, credits } from "../../lib/format";
import { STAGES, stageCounts } from "../../lib/pipeline";
import { useSetup } from "../../lib/setup";
import { useCounts } from "../../lib/usage";
import { useMode } from "../../mode/ModeContext";
import { Block, buttonClass, Card, ErrorState } from "../../ui/core";
import { discovering, phaseLabel } from "../finding/runs";
import { foundFit, isLive, useRuns, type Run } from "../finding/runs-ui";
import { useSources } from "../settings/profile/Sources";
import { useAdmin } from "../settings/parts";
import { LINK, Panel } from "./parts";
import { useFacts } from "./Welcome";
import { mostValuableMissing } from "./nextStep";
import { useProfile } from "../onboarding/api";

/** True when nothing has reached a person yet: no card to approve and nothing past review. */
export function isFirstDay(byStatus: Record<string, number> | undefined, waiting: number, top: number): boolean {
  if (!byStatus || waiting > 0 || top > 0) return false;
  const counts = stageCounts(byStatus);
  const review = counts[STAGES.findIndex((s) => s.id === "review")] ?? 0;
  const mailbox = counts[STAGES.findIndex((s) => s.id === "mailbox")] ?? 0;
  return review + mailbox === 0;
}

/** The newest search still going, if any. */
const liveRun = (runs: Run[] | undefined): Run | undefined => runs?.find(isLive);

export function firstDaySubtitle(run: Run | undefined, job: boolean): string {
  const what = job ? "notes" : "drafts";
  if (run) return `Your first search is running. ${job ? "Notes" : "Drafts"} appear here as each one is written.`;
  return `Nothing is ready yet. When a search finds a fit, the first ${what} appear here.`;
}

/** The first-day layout: pipeline, placeholders, what is set up, and while-you-wait tasks. */
export function FirstDay({ children }: { children?: ReactNode }) {
  const { mode, words } = useMode();
  const job = mode === "job";
  const runs = useRuns();
  const run = liveRun(runs.data);
  return (
    <div className="space-y-6">
      <LivePipeline run={run} />
      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <section aria-labelledby="first-cards" className="min-w-0">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <h2 id="first-cards" className="text-heading font-semibold text-ink">
              Your first {job ? "matches" : `${words.records.toLowerCase()}`} will appear here
            </h2>
            <span className="text-small text-muted">0 ready</span>
          </div>
          <div aria-hidden className={cx("grid grid-cols-1 gap-4", job && "sm:grid-cols-3")}>
            {[0, 1, 2].map((i) => (
              <Card key={i} className={cx("space-y-3 p-5", i > 0 && "hidden sm:block")}>
                <div className="flex items-center justify-between gap-3">
                  <div className="h-4 w-1/2 rounded-md bg-surface-3" />
                  <div className="h-5 w-12 rounded-full bg-surface-3" />
                </div>
                <div className="h-3 w-2/3 rounded-md bg-surface-2" />
                <div className="border-t border-line pt-3">
                  <div className="space-y-2">
                    <div className="h-3 rounded-md bg-surface-2" />
                    <div className="h-3 w-3/4 rounded-md bg-surface-2" />
                  </div>
                </div>
                <div className="flex gap-2">
                  <div className="h-8 flex-1 rounded-lg bg-surface-2" />
                  <div className="h-8 w-10 rounded-lg bg-surface-2" />
                </div>
              </Card>
            ))}
          </div>
        </section>
        <div className="min-w-0 space-y-4">
          <SetUpSoFar />
          <NoNeedToWait run={run} />
        </div>
      </div>
      <WhileYouWait />
      {children}
    </div>
  );
}

type TileState = "done" | "active" | "waiting";

function Tile({ step, of, label, state, value }: { step: number; of: number; label: string; state: TileState; value: string }) {
  const Icon: LucideIcon = state === "done" ? Check : state === "active" ? Loader2 : CircleDashed;
  return (
    <li
      className={cx(
        "flex min-w-0 flex-col gap-1 rounded-xl border p-3",
        state === "active" ? "border-primary-line bg-surface" : state === "done" ? "border-line bg-surface-2" : "border-line bg-surface-2 text-muted",
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <Icon className={cx("size-4", state === "done" ? "text-good" : state === "active" ? "animate-spin text-working" : "text-muted")} aria-hidden />
        <span className="tnum text-label text-muted">
          {step}/{of}
        </span>
      </div>
      <span className={cx("text-small font-semibold", state === "waiting" ? "text-muted" : "text-ink")}>{label}</span>
      <span className={cx("tnum text-small", state === "waiting" ? "text-muted" : "font-semibold text-primary-on-soft")}>{value}</span>
    </li>
  );
}

/** Each stage up to review, with what is in it now. Discovery comes from the live search. */
function LivePipeline({ run }: { run: Run | undefined }) {
  const { mode } = useMode();
  const { status } = useCounts();
  const stages = STAGES.filter((s) => s.id !== "mailbox");
  const counts = status.data ? stageCounts(status.data.by_status) : [];
  const found = run ? foundFit(run) : null;
  const looking = !!run && (run.status === "queued" || discovering(run.phase));
  // Every stage holding records is at work; an empty stage before the furthest busy one has passed its records on.
  const furthest = counts.reduce<number>((last, n, i) => (i < stages.length && (n ?? 0) > 0 ? i : last), -1);
  return (
    <Panel
      id="live-pipeline"
      title={mode === "job" ? "Live pipeline" : "Live search pipeline"}
      aside={
        run ? (
          <span className="text-small text-muted">
            Started {ago(run.started_at ?? run.created_at)}
            {run.credits_milli > 0 && (
              <>
                {" · "}Spent so far: <span className="tnum font-semibold text-ink">{credits(run.credits_milli)}</span>
              </>
            )}
          </span>
        ) : (
          <Link to="/runs" className={LINK}>
            Start a search
          </Link>
        )
      }
    >
      {status.isError && !status.data ? (
        <ErrorState onRetry={() => void status.refetch()} />
      ) : !status.data ? (
        <Block className="h-24" />
      ) : (
        <ol aria-label="Pipeline" className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {stages.map((stage, i) => {
            if (stage.id === "discovery") {
              const state: TileState = looking ? "active" : found || furthest >= 0 ? "done" : "waiting";
              const value = looking
                ? run?.status === "queued"
                  ? "Waiting its turn"
                  : (phaseLabel(run!.phase!, mode === "job" ? "job_seeker" : "seller") ?? "Looking")
                : found
                  ? `${found.found} found · ${found.fit} fit`
                  : furthest >= 0
                    ? "Done"
                    : "Not started";
              return <Tile key={stage.id} step={i + 1} of={stages.length} label={stage.label} state={state} value={value} />;
            }
            const n = counts[i] ?? 0;
            const state: TileState = n > 0 ? "active" : i < furthest ? "done" : "waiting";
            const value = n > 0 ? `${n} here now` : state === "done" ? "Passed on" : "Waiting";
            return <Tile key={stage.id} step={i + 1} of={stages.length} label={stage.label} state={state} value={value} />;
          })}
        </ol>
      )}
    </Panel>
  );
}

/** Every setup item the server lists, ticked when finished and open when not, plus what the profile still lacks. */
function SetUpSoFar() {
  const setup = useSetup();
  const { mode } = useMode();
  const job = mode === "job";
  const profile = useProfile();
  const { fs, have } = useFacts(job, profile);
  // A job seeker's mailbox is asked for on the first approval, so it is not listed as undone here.
  const items = (setup.data?.items ?? []).filter((i) => !(job && i.key === "mailbox"));
  const missing = fs ? mostValuableMissing(job ? "job" : "customer", fs, have) : null;
  if (setup.data && items.every((i) => i.status !== "ok") && !missing) return null;
  return (
    <Panel id="set-up-so-far" title="Set up so far">
      {setup.isError && !setup.data ? (
        <ErrorState onRetry={() => void setup.refetch()} />
      ) : !setup.data ? (
        <Block className="h-24" />
      ) : (
        <ul className="space-y-2">
          {items.map((item) => {
            const done = item.status === "ok";
            return (
              <li key={item.key} className={cx("flex items-center gap-2 rounded-full border px-3 py-1.5 text-small font-semibold", done ? "border-line bg-surface-2 text-ink" : "border-dashed border-line-strong text-ink-2")}>
                {done ? <Check className="size-4 shrink-0 text-good" aria-hidden /> : <CircleDashed className="size-4 shrink-0 text-muted" aria-hidden />}
                <span className="min-w-0">{item.title}</span>
              </li>
            );
          })}
          {missing && (
            <li className="flex items-center gap-2 rounded-full border border-dashed border-line-strong px-3 py-1.5 text-small font-semibold text-ink-2">
              <CircleDashed className="size-4 shrink-0 text-muted" aria-hidden />
              <Link to={missing.target.to} search={missing.target.search as never} className="min-w-0 hover:underline">
                Add {missing.label}
              </Link>
            </li>
          )}
        </ul>
      )}
    </Panel>
  );
}

/** The engine works without the page open; the bell says when the first ones are waiting. */
function NoNeedToWait({ run }: { run: Run | undefined }) {
  const { mode } = useMode();
  const what = mode === "job" ? "notes" : "drafts";
  return (
    <Card as="section" className="p-5 sm:p-6" aria-labelledby="no-need-to-wait">
      <div className="flex gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-line bg-surface-2 text-primary-on-soft">
          <Bell className="size-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <h2 id="no-need-to-wait" className="text-heading font-semibold text-ink">
            No need to wait here
          </h2>
          <p className="mt-1 text-body text-ink-2">
            The search keeps going with this page closed. The bell at the top tells you when your first {what} are waiting.
          </p>
        </div>
      </div>
      <Link to="/runs" className={buttonClass("primary", "md", "mt-4 w-full")}>
        {run ? "Watch the search" : "Start a search"}
      </Link>
    </Card>
  );
}

function Task({ icon: Icon, title, children, action }: { icon: LucideIcon; title: string; children: ReactNode; action: ReactNode }) {
  return (
    <Card className="flex flex-wrap items-center gap-4 p-5 sm:flex-nowrap">
      <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-line bg-surface-2 text-ink-2">
        <Icon className="size-5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 basis-48">
        <h3 className="text-body font-semibold text-ink">{title}</h3>
        <p className="mt-0.5 text-small text-ink-2">{children}</p>
      </div>
      <div className="shrink-0">{action}</div>
    </Card>
  );
}

/** Two useful things to do meanwhile, each a real place in the app. */
function WhileYouWait() {
  const { mode, words } = useMode();
  const admin = useAdmin();
  const job = mode === "job";
  const sources = useSources();
  const task = useTrack().words.profileTask;
  const hasSource = job && (sources.data?.sources ?? []).some((s) => s.kind === task.source);
  const tasks: ReactNode[] = job
    ? [
        !hasSource && (
          <Task
            key="github"
            icon={CodeXml}
            title={task.title}
            action={
              <Link to="/settings" search={{ tab: "sender" }} className={buttonClass("secondary")}>
                {task.action}
              </Link>
            }
          >
            {task.body}
          </Task>
        ),
        <Task
          key="companies"
          icon={Plus}
          title="Add companies you like"
          action={
            <Link to="/targets" className={LINK}>
              Add companies
            </Link>
          }
        >
          They are researched like the ones the search finds.
        </Task>,
      ]
    : [
        <Task
          key="dnc"
          icon={FileUp}
          title="Upload existing customers"
          action={
            <Link to="/compliance" className={buttonClass("secondary")}>
              Upload list
            </Link>
          }
        >
          A CSV of addresses or domains: they are never contacted.
        </Task>,
        admin && (
          <Task
            key="invite"
            icon={UserPlus}
            title="Invite a teammate"
            action={
              <Link to="/settings" search={{ tab: "team" }} className={LINK}>
                Invite teammate
              </Link>
            }
          >
            Someone to review {words.messages.toLowerCase()} with you.
          </Task>
        ),
      ];
  const shown = tasks.filter(Boolean);
  if (shown.length === 0) return null;
  return (
    <section aria-labelledby="while-you-wait">
      <h2 id="while-you-wait" className="mb-3 text-heading font-semibold text-ink">
        While you wait
      </h2>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">{shown}</div>
    </section>
  );
}
