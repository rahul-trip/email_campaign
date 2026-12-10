import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { AlertTriangle, CheckCircle2, Pause, Square, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { client, ok } from "../../api/client";
import { cx } from "../../lib/cx";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { Button, Card } from "../../ui/core";
import { StatusBadge } from "../../ui/badges";
import { useToast } from "../../ui/overlay";
import { STAGES, STAGE_LABEL, countsOf, discovering, discoveryLine, phaseLabel, stageLabel, stagesDone, totalsOf } from "./runs";
import { isViewing, useCurrent } from "../../app/session";
import { poll, pollWhile } from "../../lib/poll";

export type Run = Awaited<ReturnType<typeof getRuns>>[number];
export const getRuns = () => ok(client.GET("/api/runs"));
export const isLive = (r: { status: string }) => r.status === "queued" || r.status === "running";

/** A queued search nothing has picked up after this long means the worker is not taking it (as in the worker-silent notice). */
const QUEUED_STUCK_MS = 45_000;
/** A running search with no step finished after this long has not moved. RunOut has no heartbeat, so the start time is all we have. */
const RUNNING_STUCK_MS = 60 * 60_000;

/**
 * When a live search stopped moving, or null while it is fine. Queued: since it was made, if nothing
 * picked it up. Running: since it started, only if no step has finished and nothing was researched,
 * so "no progress" is true for the whole time.
 */
export function stuckSince(run: Run, now: number = Date.now()): string | null {
  if (run.status === "queued") return now - new Date(run.created_at).getTime() > QUEUED_STUCK_MS ? run.created_at : null;
  if (run.status !== "running") return null;
  const start = run.started_at ?? run.created_at;
  const moved = stagesDone(run.counts) > 0 || (run.leads_researched ?? 0) > 0 || totalsOf(run.counts).hasDiscovery;
  return !moved && now - new Date(start).getTime() > RUNNING_STUCK_MS ? start : null;
}

/** "14:00" today, "Yesterday 14:00", else "6 Dec, 14:00" (or "6 Dec" with `dayOnly`). */
export function clockOrDay(iso: string, dayOnly = false, now: Date = new Date()): string {
  const d = new Date(iso);
  const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const days = Math.round((new Date(now.toDateString()).getTime() - new Date(d.toDateString()).getTime()) / 86_400_000);
  if (days === 0) return time;
  if (days === 1) return `Yesterday ${time}`;
  const day = d.toLocaleDateString([], { day: "numeric", month: "short" });
  return dayOnly ? day : `${day}, ${time}`;
}

/** "12 min", "1 hour", "2 hours", "3 days". */
export function span(ms: number): string {
  const min = Math.max(1, Math.round(ms / 60_000));
  if (min < 60) return `${min} min`;
  const h = Math.round(min / 60);
  if (h < 48) return `${h} ${h === 1 ? "hour" : "hours"}`;
  const d = Math.round(h / 24);
  return `${d} days`;
}

/** What a search found and how many passed the fit check, from its stored counts; null when it did no discovery. */
export function foundFit(run: Run): { found: number; fit: number } | null {
  const t = totalsOf(run.counts);
  return t.hasDiscovery ? { found: t.newLeads + t.alreadyLeads, fit: t.newLeads } : null;
}

const PILL: Record<"good" | "stopped" | "attention", { icon: LucideIcon; tone: string }> = {
  good: { icon: CheckCircle2, tone: "bg-good-soft text-good" },
  stopped: { icon: Pause, tone: "bg-stopped-soft text-stopped" },
  attention: { icon: AlertTriangle, tone: "bg-attention-soft text-attention" },
};

/** A state pill for the engine and searches: always an icon and a word. */
export function Pill({ tone, children }: { tone: keyof typeof PILL; children: ReactNode }) {
  const { icon: Icon, tone: colours } = PILL[tone];
  return (
    <span className={cx("inline-flex min-h-8 shrink-0 items-center gap-1.5 rounded-full px-3 text-small font-semibold whitespace-nowrap", colours)}>
      <Icon className="size-4" aria-hidden />
      {children}
    </span>
  );
}

/** All searches, read quickly while one is going so progress and credits stay current. */
export const useRuns = () =>
  useQuery({
    queryKey: ["runs"],
    queryFn: getRuns,
    ...pollWhile<Run[]>((d) => Boolean(d?.some(isLive))),
  });

export function useCancel() {
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: (id: string) => ok(client.POST("/api/runs/{run_id}/cancel", { params: { path: { run_id: id } } })),
    onSuccess: () => {
      toast({ message: "Search stopped. What it already found is kept." });
      void queryClient.invalidateQueries({ queryKey: ["runs"] });
      void queryClient.invalidateQueries({ queryKey: ["run"] });
    },
    onError: () => toast({ tone: "error", message: "We could not stop it. Try again." }),
  });
}

type TileState = "done" | "working" | "waiting";
const TILE_WORD: Record<TileState, string> = { done: "Done", working: "Working", waiting: "Waiting" };

/** One step of a search as a tile: its name, Done / Working / Waiting (an icon and a word), and what it has counted. */
function StepTile({ label, state, detail }: { label: string; state: TileState; detail?: string }) {
  return (
    <li className={cx("min-w-0 rounded-xl border p-3", state === "working" ? "border-primary bg-surface" : state === "done" ? "border-line bg-surface-2" : "border-line bg-surface-2 text-muted")} aria-current={state === "working" ? "step" : undefined}>
      <div className={cx("truncate text-small font-semibold", state === "waiting" ? "text-ink-2" : "text-ink")}>{label}</div>
      <div className="mt-1.5 flex min-h-6 items-center">
        {state === "done" ? <StatusBadge kind="pass" label={TILE_WORD.done} /> : state === "working" ? <StatusBadge kind="working" label={TILE_WORD.working} /> : <span className="text-label font-semibold text-muted">{TILE_WORD.waiting}</span>}
      </div>
      <div className="tnum mt-1 truncate text-small text-ink-2">{detail ?? (state === "waiting" ? "Not started" : "\u00a0")}</div>
    </li>
  );
}

/** The search that is going now: one tile per step with its counts, a bar, and one way to stop it. Never blocks the page. */
export function RunningSearch({ run }: { run: Run }) {
  const kind = useKind();
  const { words } = useMode();
  const cancel = useCancel();
  const readOnly = isViewing(useCurrent().workspace);
  const done = stagesDone(run.counts);
  const reported = countsOf(run.counts);
  const totals = totalsOf(run.counts);
  const queued = run.status === "queued";
  const looking = discovering(run.phase);
  const withDiscovery = totals.hasDiscovery || looking || (run.params as { mode?: unknown } | null)?.mode === "mixed" || run.phase === "researching";
  // Discovery's counts are stored only when the run ends: while the leads are researched, count what it kept.
  const discovered = totals.hasDiscovery || (run.phase === "researching" && (run.params as { mode?: unknown } | null)?.mode !== "manual");
  const kept = useQuery({
    queryKey: ["run-candidates", run.id],
    queryFn: () => ok(client.GET("/api/runs/{run_id}/candidates", { params: { path: { run_id: run.id } } })),
    enabled: discovered && !totals.hasDiscovery,
    ...poll.live,
  });
  const f = foundFit(run) ?? (discovered && kept.data ? { found: kept.data.length, fit: kept.data.filter((c) => c.verdict === "accepted").length } : null);
  const steps = (withDiscovery ? 1 : 0) + STAGES.length;
  const finished = done + (discovered ? 1 : 0);
  const pct = Math.round((finished / steps) * 100);
  const working = queued || looking ? -1 : STAGES.findIndex((s) => !(s in reported));
  const start = run.started_at ?? run.created_at;
  return (
    <Card as="section" className="p-5" aria-label="Search in progress">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <StatusBadge kind="working" label={queued ? "Waiting" : "Running"} className="min-h-8 px-3 text-small" />
          <h2 className="text-heading font-semibold text-ink">
            {queued ? "Waiting its turn" : (
              <>
                Started {clockOrDay(start)} · <span className="tnum">{span(Date.now() - new Date(start).getTime())}</span>
              </>
            )}
          </h2>
        </div>
        <Button variant="tertiary" size="sm" busy={cancel.isPending} disabled={readOnly} title={readOnly ? "Read-only access" : undefined} onClick={() => cancel.mutate(run.id)}>
          <Square className="size-3.5" aria-hidden /> Stop search
        </Button>
      </div>
      <ol className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7" aria-label="Steps">
        {withDiscovery && (
          <StepTile
            label={STAGE_LABEL.discovery!}
            state={discovered ? "done" : looking ? "working" : "waiting"}
            detail={f ? `${f.found} found, ${f.fit} fit` : looking ? (phaseLabel(run.phase!, kind) ?? "Looking") : undefined}
          />
        )}
        {STAGES.map((stage, i) => {
          const state: TileState = stage in reported ? "done" : i === working ? "working" : "waiting";
          const n = reported[stage]?.advanced;
          return <StepTile key={stage} label={stageLabel(stage, kind)!} state={state} detail={state === "done" ? `${n ?? 0} moved on` : undefined} />;
        })}
      </ol>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-label="Search progress" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full bg-primary transition-[width] duration-200" style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-3 text-small text-ink-2">{discoveryLine(totals, kind) ?? (totals.moved ? `${totals.moved} steps finished so far.` : `Nothing has finished yet. ${words.records} appear as they are checked.`)}</p>
      <p className="mt-1 text-small text-muted">
        You can leave this page; we&apos;ll tell you when {words.messages.toLowerCase()} are ready.{" "}
        <Link to="/runs/$runId" params={{ runId: run.id }} className="font-semibold text-ink underline">
          Follow it
        </Link>
      </p>
    </Card>
  );
}
