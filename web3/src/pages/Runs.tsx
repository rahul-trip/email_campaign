import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check, MapPin, Play, Plus, Square } from "lucide-react";
import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { Button, Callout, Card, Confirm, Empty, PageHeader, Problem, QueryState, Stat, Table, Td, Th, buttonClass, StartNow } from "../ui/compat";
import { useIsAdmin } from "../app/session";
import { EngineStopped, useEngine } from "../ui/EngineNotice";
import { Chip, Input, Segmented, Toggle } from "../ui/core";
import { FilterChip } from "../ui/filters";
import { Drawer, useToast } from "../ui/overlay";
import { cx } from "../lib/cx";
import { percent } from "../lib/format";
import { ago, duration, credits, when } from "../lib/format";
import { describe, runStatus } from "../lib/status";
import { useUsage } from "../lib/usage";
import { STAGES, countsOf, discovering, discoveryLine, phaseLabel, stageLabel, stagesDone, totalsOf } from "../lib/runs";
import { sayFor, useKind, useSay, type Kind } from "../lib/words";
import { RunsGuide } from "./SeekerGuides";

type Mode = "manual" | "discovery" | "mixed";
const MODES: [Mode, string, string][] = [
  ["manual", "Only the leads I added", "Moves the companies you added as far as each can go."],
  ["discovery", "Discover new companies", "Searches the web for companies matching the campaign's ideal customer, then moves them on."],
  ["mixed", "My leads and discovery", "Both of the above in one run."],
];
const SEEKER_MODES: [Mode, string, string][] = [
  ["manual", "Only the companies I added", "Moves the companies you added as far as each can go."],
  ["discovery", "Find new companies", "Searches the web for companies that match your job search, then moves them on."],
  ["mixed", "Mine and new ones", "Both of the above in one run."],
];
const modeName = (mode: string | undefined, kind?: Kind) => sayFor(kind)(MODES, SEEKER_MODES).find(([m]) => m === mode)?.[1];
const WORKER_SILENT_MS = 45_000;

export function RunsPage() {
  const kind = useKind();
  const say = useSay();
  const queryClient = useQueryClient();
  const [drawer, setDrawer] = useState(false);
  const [fresh, setFresh] = useState<string | null>(null);
  const toast = useToast();
  const usage = useUsage();
  const canSkip = usage.data?.features.includes("directory_bypass") ?? false;

  const runs = useQuery({
    queryKey: ["runs"],
    queryFn: () => ok(client.GET("/api/runs")),
    // Poll quickly while anything is queued or running, so progress and credits update live.
    refetchInterval: (query) => (query.state.data?.some((r) => r.status === "queued" || r.status === "running") ? 2000 : 10000),
  });
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  // The budget per lead is whole AI credits; the figures it is set against are thousandths.
  const budget = settings.data?.budget_per_prospect_credits as number | null | undefined;
  const ceiling = budget == null ? budget : budget * 1000;

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["runs"] });
  const cancel = useMutation({ mutationFn: (id: string) => ok(client.POST("/api/runs/{run_id}/cancel", { params: { path: { run_id: id } } })), onSuccess: refresh });

  const queuedTooLong = runs.data?.some((r) => r.status === "queued" && Date.now() - new Date(r.created_at).getTime() > WORKER_SILENT_MS);
  const busy = runs.data?.some((r) => r.status === "queued" || r.status === "running");

  return (
    <>
      <PageHeader
        title="Discovery runs"
        subtitle={say("A run moves every company that is due as far as it can go, step by step, and records what it spent.", "Each search adds companies that fit.")}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <EngineSwitch />
            <Button data-tour="start-run" onClick={() => setDrawer(true)}>
              <Play className="size-4 fill-current" aria-hidden /> Start a run now
            </Button>
          </div>
        }
      />
      <RunsGuide />
      <EngineStopped />
      {drawer && (
        <StartRunDrawer
          canSkip={canSkip}
          campaign={(campaigns.data ?? []).find((c) => c.status === "active")?.name}
          ceiling={ceiling}
          busy={!!busy && !queuedTooLong}
          onClose={() => setDrawer(false)}
          onStarted={(id) => {
            setDrawer(false);
            setFresh(id);
            refresh();
            toast({ tone: "good", title: "Run started", body: "We'll show what it finds here as it goes.", action: { label: "Cancel run", onClick: () => cancel.mutate(id) } });
          }}
        />
      )}
      <Problem error={cancel.error} className="mb-3" />

      <LiveRun runs={runs.data ?? []} cancelling={cancel.isPending ? cancel.variables : undefined} onCancel={(id) => cancel.mutate(id)} />
      <RunStats runs={runs.data ?? []} />
      <AutoDiscoveryLine />

      {queuedTooLong && (
        <Callout tone="error" title="Nothing is picking up queued runs" className="mb-5">
          The worker is probably not running. Start it in a terminal with <code className="font-mono">uv run outbound worker</code>.
        </Callout>
      )}

      <Card tour="recent-runs" title="Recent runs" className="p-0">
        <QueryState query={runs} shape="table">
          {(rows) =>
            rows.length === 0 ? (
              <Empty title="No runs yet" action={<StartNow label="Start your first run" />}>{say("A run researches your leads and writes the first drafts. Add leads first, then start one.", "A run finds and researches companies, and writes the first notes. You can also add your own.")}</Empty>
            ) : (
              <>
                <div className="hidden md:block">
                <Table>
                  <thead>
                    <tr>
                      <Th>Started</Th>
                      <Th>State</Th>
                      <Th>What it did</Th>
                      <Th className="hidden md:table-cell">Took</Th>
                      <Th className="text-right">AI credits</Th>
                      <Th>
                        <span className="sr-only">Actions</span>
                      </Th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((run) => {
                      const live = run.status === "queued" || run.status === "running";
                      const params = (run.params ?? {}) as { mode?: string; campaign?: string; discover?: number; limit?: number; places?: string[] };
                      return (
                        <tr key={run.id} className={cx("align-top hover:bg-surface-2", run.id === fresh && "bg-primary-soft outline outline-2 -outline-offset-2 outline-primary")}>
                          <Td className="whitespace-nowrap">
                            <Link to="/runs/$runId" params={{ runId: run.id }} className="text-body font-semibold text-primary hover:underline">
                              {ago(run.started_at ?? run.created_at)}
                            </Link>
                            {run.id === fresh && <Chip tone="primary" className="ml-2 animate-pop">New</Chip>}
                            <div className="text-label text-muted" title={when(run.created_at)}>
                              {modeName(params.mode, kind) ?? run.kind}
                            </div>
                            {params.places?.length ? (
                              <div data-testid="run-places" className="text-label text-muted">
                                In {params.places.join(", ")}
                              </div>
                            ) : null}
                          </Td>
                          <Td>
                            <StatusBadge status={describe(runStatus, run.status)} />
                          </Td>
                          <Td>
                            <RunSummary run={run} />
                          </Td>
                          <Td className="hidden whitespace-nowrap text-small text-muted md:table-cell">{run.started_at ? duration(run.started_at, run.finished_at) : "not started"}</Td>
                          <Td className="tnum text-right text-small">{credits(run.credits_milli)}</Td>
                          <Td className="whitespace-nowrap text-right">
                            {live && (
                              <Button variant="danger-ghost" size="sm" busy={cancel.isPending && cancel.variables === run.id} onClick={() => cancel.mutate(run.id)}>
                                <Square className="size-3" aria-hidden /> Cancel
                              </Button>
                            )}
                            <Link to="/runs/$runId" params={{ runId: run.id }} className={buttonClass("ghost", "sm")}>
                              Open
                            </Link>
                          </Td>
                        </tr>
                      );
                    })}
                  </tbody>
                </Table>
                </div>
                {/* On a phone each run is a card: the table's columns would run off the screen. */}
                <ul className="divide-y divide-line md:hidden">
                  {rows.map((run) => {
                    const live = run.status === "queued" || run.status === "running";
                    const params = (run.params ?? {}) as { mode?: string };
                    return (
                      <li key={run.id} className={cx("space-y-2 p-4", run.id === fresh && "bg-primary-soft")}>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <Link to="/runs/$runId" params={{ runId: run.id }} className="inline-flex min-h-11 items-center text-body font-semibold text-primary hover:underline">
                            {ago(run.started_at ?? run.created_at)}
                          </Link>
                          <StatusBadge status={describe(runStatus, run.status)} />
                        </div>
                        <div className="text-small text-muted" title={when(run.created_at)}>
                          {modeName(params.mode, kind) ?? run.kind}
                          {run.started_at ? ` · took ${duration(run.started_at, run.finished_at)}` : ""} · {credits(run.credits_milli)}
                        </div>
                        <RunSummary run={run} />
                        <div className="flex items-center gap-2 pt-1">
                          {live && (
                            <Button variant="danger-ghost" size="sm" busy={cancel.isPending && cancel.variables === run.id} onClick={() => cancel.mutate(run.id)}>
                              <Square className="size-3" aria-hidden /> Cancel
                            </Button>
                          )}
                          <Link to="/runs/$runId" params={{ runId: run.id }} className={cx(buttonClass("secondary", "sm"), "ml-auto")}>
                            Open
                          </Link>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </>
            )
          }
        </QueryState>
      </Card>
    </>
  );
}


/** The run that is going now, with how far it has got, and beside it what already waits for the person. */
function LiveRun({ runs, cancelling, onCancel }: { runs: Run[]; cancelling?: string; onCancel: (id: string) => void }) {
  const kind = useKind();
  const say = useSay();
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), refetchInterval: 30000 });
  const run = runs.find((r) => r.status === "running") ?? runs.find((r) => r.status === "queued");
  if (!run) return null;
  const done = stagesDone(run.counts);
  const reported = countsOf(run.counts);
  const totals = totalsOf(run.counts);
  const line = discoveryLine(totals, kind);
  const params = (run.params ?? {}) as { mode?: string };
  const queued = run.status === "queued";
  const waiting = auto.data?.waiting_for_review ?? 0;
  const next = Math.min(done, STAGES.length - 1);
  return (
    <div className="mb-5 grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <section className="card min-w-0 border-primary-line p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={describe(runStatus, run.status)} />
              <span className="text-label text-muted">{modeName(params.mode, kind) ?? run.kind}</span>
            </div>
            <h2 className="mt-2 text-heading font-semibold text-ink">{queued ? "Waiting for the worker to pick this run up" : "A run is working right now"}</h2>
            <p className="text-small text-muted">Started {ago(run.started_at ?? run.created_at)}</p>
          </div>
          <Button variant="danger-ghost" size="sm" busy={cancelling === run.id} onClick={() => onCancel(run.id)}>
            <Square className="size-3" aria-hidden /> Cancel run
          </Button>
        </div>
        <div className="mt-4 rounded-xl border border-line bg-surface-2 p-4">
          <div className="flex items-baseline justify-between gap-3 text-small">
            <span className="font-medium text-ink">{queued ? "Not started yet" : discovering(run.phase) ? `${phaseLabel(run.phase!, kind)}: companies appear on the run's page as they are checked` : `Step ${Math.min(done + 1, STAGES.length)} of ${STAGES.length}: ${stageLabel(STAGES[next]!, kind)}`}</span>
            <span className="tnum font-semibold text-primary">{Math.round((done / STAGES.length) * 100)}%</span>
          </div>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-label="Run progress" aria-valuenow={done} aria-valuemin={0} aria-valuemax={STAGES.length}>
            <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${(done / STAGES.length) * 100}%` }} />
          </div>
          <ol className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3" aria-label="Steps of a run">
            {STAGES.map((stage) => {
              const finished = stage in reported;
              return (
                <li key={stage} className={cx("flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-label", finished ? "bg-good-soft text-good" : "bg-surface text-muted")}>
                  {finished ? <Check className="size-3.5 shrink-0" aria-hidden /> : <span className="size-1.5 shrink-0 rounded-full bg-stopped-dot" aria-hidden />}
                  <span className="truncate">{stageLabel(stage, kind)}</span>
                </li>
              );
            })}
          </ol>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-small text-muted">
            <span>{line ?? (totals.moved ? `${totals.moved} step${totals.moved === 1 ? "" : "s"} completed so far` : "Nothing has finished yet")}</span>
            <span className="tnum">AI credits so far: {credits(run.credits_milli)}</span>
          </div>
        </div>
      </section>
      <aside className="card min-w-0 bg-primary-soft p-5">
        <Chip tone="primary">While it runs</Chip>
        <h2 className="mt-3 text-heading font-semibold text-ink">{waiting > 0 ? `${waiting} ${waiting === 1 ? say("email is", "note is") : say("emails are", "notes are")} waiting for you` : "Nothing is waiting for you yet"}</h2>
        <p className="mt-1 text-small text-ink-2">
          {waiting > 0 ? "Approving them now keeps the queue short while this run finds more." : say("New drafts appear in Emails ready as this run finishes each lead.", "New notes appear in Notes ready as this run finishes each company.")}
        </p>
        {waiting > 0 && (
          <Link to="/review" className={cx(buttonClass("primary", "md"), "mt-4 w-full justify-center")}>
            Start reviewing <ArrowRight className="size-4" aria-hidden />
          </Link>
        )}
      </aside>
    </div>
  );
}

const DAY = 24 * 60 * 60 * 1000;

/** The week at a glance, from the recent runs. */
function RunStats({ runs }: { runs: Run[] }) {
  const say = useSay();
  const week = runs.filter((r) => Date.now() - new Date(r.started_at ?? r.created_at).getTime() < 7 * DAY && r.status !== "cancelled");
  if (runs.length === 0) return null;
  const totals = week.map((r) => totalsOf(r.counts));
  const sum = (pick: (t: ReturnType<typeof totalsOf>) => number) => totals.reduce((n, t) => n + pick(t), 0);
  const moved = sum((t) => t.moved);
  const attention = sum((t) => t.held + t.failed);
  const spend = week.reduce((n, r) => n + r.credits_milli, 0);
  const failedRuns = week.filter((r) => r.status === "failed").length;
  return (
    <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-5" data-tour="run-stats">
      <Stat label="Runs this week" value={week.length} hint={failedRuns ? `${failedRuns} failed` : "none failed"} tone={failedRuns ? "error" : undefined} />
      <Stat label="Steps completed" value={moved} hint={say("leads moved on, step by step", "companies moved on, step by step")} tone="good" />
      <Stat label={say("New leads found", "Companies added")} value={sum((t) => t.newLeads)} hint={`${sum((t) => t.alreadyLeads)} were already yours`} />
      <Stat label="Held or stopped" value={attention} hint={attention ? say("see Failed leads", "see Failed companies") : "nothing stuck"} tone={attention ? "attention" : undefined} />
      <Stat label="AI credits this week" value={credits(spend)} hint={moved ? `${credits(spend / moved)} per step completed` : "no paid calls"} />
    </div>
  );
}

type Run = NonNullable<ReturnType<typeof useRunsData>["data"]>[number];
const useRunsData = () => useQuery({ queryKey: ["runs"], queryFn: () => ok(client.GET("/api/runs")) });

/** What a run did, in words: results first, then what each step did, and how far a live run has got. */
function RunSummary({ run }: { run: Run }) {
  const kind = useKind();
  const totals = totalsOf(run.counts);
  const counts = countsOf(run.counts);
  const live = run.status === "queued" || run.status === "running";
  const line = discoveryLine(totals, kind);
  const done = stagesDone(run.counts);
  const chips: [string, number, string][] = [
    ["moved on", totals.moved, "bg-good-soft text-good"],
    ["held", totals.held, "bg-attention-soft text-attention"],
    ["failed", totals.failed, "bg-error-soft text-error"],
    ["will retry", totals.retry, "bg-surface-3 text-muted"],
    ["waiting for credits", totals.waiting, "bg-attention-soft text-attention"],
  ];
  const shown = chips.filter(([, n]) => n > 0);
  return (
    <div className="space-y-1.5">
      {live && (
        <div>
          <div className="text-label text-muted">{run.status === "queued" ? "Waiting for the worker" : discovering(run.phase) ? phaseLabel(run.phase!, kind) : `Step ${Math.min(done + 1, STAGES.length)} of ${STAGES.length}: ${stageLabel(STAGES[Math.min(done, STAGES.length - 1)]!, kind)}`}</div>
          <div className="mt-1 h-1.5 w-40 overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-valuenow={done} aria-valuemin={0} aria-valuemax={STAGES.length}>
            <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${(done / STAGES.length) * 100}%` }} />
          </div>
        </div>
      )}
      {shown.length > 0 ? (
        <ul className="flex flex-wrap gap-1">
          {shown.map(([label, n, tone]) => (
            <li key={label} className={`rounded-full px-2 py-0.5 text-label font-medium ${tone}`}>
              {n} {label}
            </li>
          ))}
        </ul>
      ) : !live ? (
        <p className="text-small text-muted">{run.status === "cancelled" ? "Cancelled before it moved anything." : Object.keys(counts).length ? "Nothing was due, so nothing moved." : "Nothing recorded."}</p>
      ) : null}
      {line && <p className={`text-label ${totals.newLeads === 0 ? "text-attention" : "text-muted"}`}>{line}</p>}
    </div>
  );
}

const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });


/** Admins start and stop the engine: the workspace's automatic work. Runs started here still run. */
function EngineSwitch() {
  const say = useSay();
  const admin = useIsAdmin();
  const engine = useEngine();
  const queryClient = useQueryClient();
  const [asking, setAsking] = useState(false);
  const flip = useMutation({
    mutationFn: (to: "start" | "stop") => ok(to === "stop" ? client.POST("/api/engine/stop") : client.POST("/api/engine/start")),
    onSuccess: () => {
      setAsking(false);
      void queryClient.invalidateQueries({ queryKey: ["engine"] });
      void queryClient.invalidateQueries({ queryKey: ["auto-discovery"] });
    },
  });
  const e = engine.data;
  if (!admin || !e) return null;
  if (!e.running)
    return (
      <span className="inline-flex flex-col items-end">
        <Button variant="secondary" data-testid="engine-start" disabled={e.stopped_by === "platform"} busy={flip.isPending} onClick={() => flip.mutate("start")} title={e.stopped_by === "platform" ? "Outbound's staff stopped it; contact support" : undefined}>
          <Play className="size-4" aria-hidden /> Start the engine
        </Button>
        <Problem error={flip.error} className="mt-1" />
      </span>
    );
  return (
    <>
      <Button variant="secondary" data-testid="engine-stop" onClick={() => setAsking(true)}>
        <Square className="size-4" aria-hidden /> Stop the engine
      </Button>
      {asking && (
        <Confirm title="Stop the engine?" confirmLabel="Stop the engine" busy={flip.isPending} error={flip.error} onClose={() => setAsking(false)} onConfirm={() => flip.mutate("stop")}>
          Nothing moves by itself until you start it again: no research, writing, retries or discovery. A run you start here still runs, and approved {say("emails", "notes")} reach your mailbox on the next run. Opt-outs and bounces are still handled.
        </Confirm>
      )}
    </>
  );
}

/** Whether the worker searches for new companies by itself, when it next will, or why it is not. */
function AutoDiscoveryLine() {
  const say = useSay();
  const state = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), refetchInterval: 30000 });
  const d = state.data;
  if (!d) return null;
  const every = `about every ${Math.round(24 / d.per_day)} hours`;
  const why: Record<string, string> = {
    off: "Automatic discovery is switched off (Settings, Limits).",
    engine_stopped: "Automatic discovery waits: the engine is stopped.",
    no_campaign: say("Automatic discovery waits for an active campaign that says who it is after.", "Automatic discovery waits for an active job search."),
    no_credits: "Automatic discovery is paused: no discovery credits are left.",
    run_in_progress: "A run is in progress; the next search waits for it.",
    recent_run: `Automatic discovery waits a few hours after a search you started, so its ${say("leads", "companies")} are worked first.${d.next_search ? ` Next search around ${clock(d.next_search)}.` : ""}`,
    review_full: `Automatic discovery is paused: ${say("Review holds", "Notes ready holds")} ${d.waiting_for_review} ${say("drafts", "notes")}. It resumes below ${d.review_limit}.`,
    backlog: say("Automatic discovery waits while the leads already found are being worked on.", "Automatic discovery waits while the companies already found are being worked on."),
  };
  const text = d.reason == null || d.reason === "not_yet" ? `Automatic discovery is on, ${every}.${d.next_search ? ` Next search around ${clock(d.next_search)}.` : " The next search starts on the next pass."}` : why[d.reason];
  const paused = d.reason !== null && d.reason !== "not_yet" && d.reason !== "run_in_progress" && d.reason !== "recent_run";
  return (
    <div data-tour="auto-discovery">
      <Callout tone={paused ? "attention" : "info"} className="mb-5">
        {text}
      </Callout>
    </div>
  );
}

const SOURCE_LABEL: Record<string, string> = { yc_directory: "YC directory", techeu: "Tech.eu", role_search: "Open roles (web search)", hn_hiring: "HN Who is hiring", hiring_boards: "Company job boards", companies_house: "Companies House", exa: "Exa", articles: "Web lists" };

const MAX_PLACES = 8;

/** A job seeker's choice of where one run looks: every place of their job search (the default),
 * or only the ones they pick, Remote among them, or a place they type. The job search is kept. */
function RunPlaces({ offered, chosen, onChange }: { offered: string[]; chosen: string[]; onChange: (places: string[]) => void }) {
  const [typed, setTyped] = useState("");
  const has = (place: string) => chosen.some((p) => p.toLowerCase() === place.toLowerCase());
  const toggle = (place: string) => onChange(has(place) ? chosen.filter((p) => p.toLowerCase() !== place.toLowerCase()) : [...chosen, place].slice(0, MAX_PLACES));
  const extra = chosen.filter((p) => !offered.some((o) => o.toLowerCase() === p.toLowerCase()));
  const add = () => {
    const place = typed.trim().replace(/\s+/g, " ").slice(0, 80);
    if (place && !has(place)) onChange([...chosen, place].slice(0, MAX_PLACES));
    setTyped("");
  };
  return (
    <section aria-labelledby="run-places">
      <div id="run-places" className="mb-1 text-body font-semibold text-ink">
        Where to look
      </div>
      <p className="mb-2 text-small text-muted">{offered.length ? "Pick places to search only there this time. Your job search keeps all of them." : "Add a place to search only there this time. Your job search is not changed."}</p>
      <div role="group" aria-labelledby="run-places" className="flex flex-wrap gap-2">
        <FilterChip active={chosen.length === 0} onClick={() => onChange([])}>
          Everywhere in your job search
        </FilterChip>
        {[...offered, ...extra].map((place) => (
          <FilterChip key={place} active={has(place)} onClick={() => toggle(place)}>
            {place.toLowerCase() !== "remote" && <MapPin className="size-3.5" aria-hidden />}
            {place}
          </FilterChip>
        ))}
      </div>
      {chosen.length < MAX_PLACES && (
        <form
          className="mt-2 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            add();
          }}
        >
          <Input aria-label="Another place to search" placeholder="Another place, such as Germany or London" value={typed} maxLength={80} onChange={(e) => setTyped(e.target.value)} className="min-w-0 flex-1" />
          <Button type="submit" variant="secondary" disabled={!typed.trim()}>
            <Plus className="size-4" aria-hidden /> Add
          </Button>
        </form>
      )}
    </section>
  );
}

/** The start-run slide-over: what to run, how many companies to find (1–50, as the API takes),
 * the sources the brief will use (chosen by the engine, shown read-only), and the one switch the
 * plan allows. Sends exactly what web2's form sent. */
function StartRunDrawer({ canSkip, campaign, ceiling, busy, onClose, onStarted }: { canSkip: boolean; campaign?: string; ceiling?: number | null; busy: boolean; onClose: () => void; onStarted: (id: string) => void }) {
  const say = useSay();
  const seeker = useKind() === "job_seeker";
  const [mode, setMode] = useState<Mode>("manual");
  const [discover, setDiscover] = useState(25);
  const [skipDirectory, setSkipDirectory] = useState(false);
  // Where this run looks (a job seeker's): none chosen means every place of the job search.
  const [places, setPlaces] = useState<string[]>([]);
  const plan = useQuery({
    queryKey: ["run-plan", places],
    queryFn: () => ok(client.GET("/api/runs/plan", { params: { query: places.length ? { places } : {} } })),
    placeholderData: (previous) => previous,
  });
  const start = useMutation({
    mutationFn: () => ok(client.POST("/api/runs", { body: { mode, discover, ...(places.length ? { places } : {}), ...(canSkip && skipDirectory ? { skip_directory: true } : {}) } })),
    onSuccess: (run) => onStarted(run.id),
  });
  const searching = mode !== "manual";
  const suited = (plan.data?.sources ?? []).filter((s) => s.suited);
  const rated = suited.filter((s) => s.rate != null);
  const rate = rated.length ? rated.reduce((a, s) => a + (s.rate ?? 0), 0) / rated.length : null;
  return (
    <Drawer
      title="Start a discovery run"
      subtitle={campaign ? `Looks for companies that fit “${campaign}”` : say("No campaign is active: only the leads you added can move.", "No job search is active: only the companies you added can move.")}
      onClose={onClose}
      footer={
        <div className="space-y-3">
          {searching && (
            <div className="rounded-xl bg-primary-soft px-3 py-2 text-small text-ink-2">
              ≈ {discover} companies named{rate != null ? ` · about ${Math.max(1, Math.round(discover * rate))} likely fits (from your ${percent(rate)} recent pass rate)` : ""} · {say("a discovery credit only for each fit", "nothing is charged for companies that do not fit")}
            </div>
          )}
          {busy && <p className="text-small text-muted">A run is already queued or running; this one waits for it.</p>}
          <Problem error={start.error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button busy={start.isPending} onClick={() => start.mutate()}>
              <Play className="size-4 fill-current" aria-hidden /> Start run
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-7">
        <section>
          <div className="mb-2 text-body font-semibold text-ink">What to run</div>
          <div className="space-y-2">
            {say(MODES, SEEKER_MODES).map(([value, label, hint]) => (
              <label key={value} className={cx("press flex cursor-pointer gap-3 rounded-xl border p-3", mode === value ? "border-primary bg-primary-soft" : "border-line hover:border-line-strong")}>
                <input type="radio" name="mode" className="mt-1 accent-[var(--primary)]" checked={mode === value} onChange={() => setMode(value)} />
                <span>
                  <span className="block font-semibold text-ink">{label}</span>
                  <span className="block text-small text-muted">{hint}</span>
                </span>
              </label>
            ))}
          </div>
        </section>
        {searching && (
          <>
            {seeker && <RunPlaces offered={plan.data?.places ?? []} chosen={places} onChange={setPlaces} />}
            <section>
              <div className="mb-2 text-body font-semibold text-ink">How many companies to find</div>
              <Segmented label="Companies to find" value={discover} onChange={setDiscover} options={[[10, "10"], [25, "25"], [50, "50"]]} />
              <p className="mt-2 text-small text-muted">Up to 50 a run. {say("Only companies that pass your brief become leads.", "Only companies that fit your job search are added.")}</p>
            </section>
            <section>
              <div className="mb-1 flex items-baseline justify-between">
                <span className="text-body font-semibold text-ink">{say("Where it will look", "Sources it will ask")}</span>
                <span className="text-label text-muted">{say("chosen for your brief", "chosen for your job search")}</span>
              </div>
              <ul className="space-y-2">
                {(plan.data?.sources ?? []).map((s) => (
                  <li key={s.source} className={cx("rounded-xl border border-line p-3", !s.suited && "opacity-55")}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-ink">{SOURCE_LABEL[s.source] ?? s.source}</span>
                      {s.rate != null ? <Chip tone="good">{percent(s.rate)} pass · 90 days</Chip> : s.suited ? <Chip>new</Chip> : null}
                    </div>
                    {s.suited ? (
                      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-3" title={`Asked for ${s.share}× the usual amount`}>
                        <div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(100, s.share * 50)}%` }} />
                      </div>
                    ) : (
                      <div className="mt-1 text-small text-muted">Skipped: {s.why_not}</div>
                    )}
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-small text-muted">
                A source whose key is not set is skipped when the run starts. To sharpen what it finds,{" "}
                <Link to="/campaigns" className="font-semibold text-primary hover:underline">
                  {say("edit the brief in Campaigns", "edit your job search")}
                </Link>
                .
              </p>
            </section>
          </>
        )}
        {canSkip && (
          <Toggle label={say("Find emails with the vendors, not the shared directory", "Find addresses with the search services, not the shared directory")} hint={`For the ${say("leads", "companies")} this run works on. Uses AI credits; what they find still updates the directory.`} checked={skipDirectory} onChange={setSkipDirectory} />
        )}
        <p className="text-small text-muted">
          A run works on up to 50 {say("leads", "companies")} at each step. Budget per {say("lead", "company")}: {ceiling == null ? "no limit" : credits(ceiling)}; a {say("lead", "company")} that reaches it uses no more AI credits.
        </p>
      </div>
    </Drawer>
  );
}
