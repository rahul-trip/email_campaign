/** Step 4: start the first discovery run, or bring a list. The person watches it work. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ArrowRight, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { client, ok } from "../../api/client";
import { Button, Callout, Card, Problem, buttonClass } from "../../ui/compat";
import { StatusBadge } from "../../components/StatusBadge";
import { PHASE_LABEL, discoveryLine, totalsOf } from "../../lib/runs";
import { candidateVerdict, describe } from "../../lib/status";
import { useUsage } from "../../lib/usage";

/** The first search: start it, watch it, and see what each company it found was judged to be. Both kinds of workspace use it; with `showLast` the newest search is still shown after the page is opened again. */
export function useFirstSearch({ showLast = false } = {}) {
  const queryClient = useQueryClient();
  const usage = useUsage();
  const [startedId, setStartedId] = useState<string | null>(null);
  const runs = useQuery({
    queryKey: ["runs"],
    queryFn: () => ok(client.GET("/api/runs")),
    refetchInterval: (query) => (query.state.data?.some((r) => r.status === "queued" || r.status === "running") ? 2000 : 10000),
  });
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")) });
  const working = runs.data?.find((r) => r.status === "queued" || r.status === "running");
  const run = runs.data?.find((r) => r.id === startedId) ?? working ?? (showLast ? runs.data?.find((r) => r.params?.mode === "discovery") : undefined);
  const start = useMutation({
    mutationFn: () => ok(client.POST("/api/runs", { body: { mode: "discovery", discover: 10 } })),
    onSuccess: (made) => {
      setStartedId(made.id);
      for (const key of ["runs", "setup", "status"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const live = run?.status === "queued" || run?.status === "running";
  // Companies are saved with their verdict as each source is screened, so the list fills while the run works.
  const found = useQuery({
    queryKey: ["run-candidates", run?.id],
    queryFn: () => ok(client.GET("/api/runs/{run_id}/candidates", { params: { path: { run_id: run!.id } } })),
    enabled: Boolean(run),
    refetchInterval: live ? 3000 : false,
  });
  // The list's last re-read can run before the final verdicts are saved, so once the search ends it is read once more.
  const wasLive = useRef(live);
  useEffect(() => {
    if (wasLive.current && !live && run) void queryClient.invalidateQueries({ queryKey: ["run-candidates", run.id] });
    wasLive.current = live;
  }, [live, run, queryClient]);
  const companies = found.data ?? [];
  const added = companies.filter((c) => c.verdict === "accepted").length;
  const left = usage.data?.credits.remaining_milli;
  const noCredit = (left !== undefined && left !== null && left <= 0) || usage.data?.engine === false;
  const totals = run ? totalsOf(run.counts) : null;
  const line = totals ? discoveryLine(totals) : null;
  const finished = run && run.status !== "queued" && run.status !== "running";
  const waitingOn = auto.data && (auto.data.reason === null || auto.data.reason === "not_yet");
  return { startedId, auto, working, run, start, live, companies, added, noCredit, totals, line, finished, waitingOn };
}

export function FirstLeads({ onNext }: { onNext: () => void }) {
  const { startedId, auto, working, run, start, live, companies, added, noCredit, totals, line, finished, waitingOn } = useFirstSearch();
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <Card title="Find companies for me" subtitle="The engine searches the web for companies that match who you described, and adds the best as leads.">
          <Button busy={start.isPending} disabled={Boolean(noCredit) || Boolean(working)} onClick={() => start.mutate()}>
            <Search className="size-4" aria-hidden /> Find 10 companies now
          </Button>
          {noCredit && <p className="mt-2 text-small text-muted">Your plan has no AI credits left this month. Bring your own list instead.</p>}
          {working && !startedId && <p className="mt-2 text-small text-muted">A run is already working. Watch it below.</p>}
          <Problem error={start.error} className="mt-2" />
        </Card>
        <Card title="I have my own list" subtitle="Type a website, paste a list or upload a file.">
          <Link to="/targets" className={buttonClass("secondary")}>
            Add leads <ArrowRight className="size-4" aria-hidden />
          </Link>
        </Card>
      </div>
      {run && (
        <Callout tone={finished ? "good" : "info"} title={run.status === "queued" ? "Waiting to start" : run.status === "running" ? "Searching now" : "The search has finished"}>
          {line ?? (finished ? "It finished without adding companies." : "This takes a few minutes. You can connect a mailbox meanwhile.")}{" "}
          <Link to="/runs/$runId" params={{ runId: run.id }} className="font-semibold underline">
            Watch this run
          </Link>
          {finished && totals && totals.newLeads > 0 && (
            <>
              {" "}
              ·{" "}
              <Link to="/leads" className="font-semibold underline">
                See the leads
              </Link>
            </>
          )}
        </Callout>
      )}
      {run && live && run.status === "running" && (
        <Callout tone="info" title="Deep research in progress, check back soon">
          {run.phase ? `${PHASE_LABEL[run.phase]}. ` : ""}
          {companies.length} compan{companies.length === 1 ? "y" : "ies"} checked so far, {added} added as lead{added === 1 ? "" : "s"}. The list below fills in as each source is checked.
        </Callout>
      )}
      {companies.length > 0 && (
        <Card title="Companies found" subtitle="Each one with what was decided. The best fits become leads and are researched next.">
          <ul className="divide-y divide-line text-body">
            {companies.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-1.5">
                <span className="min-w-0 flex-1 truncate">
                  <span className="font-medium text-ink">{c.name}</span>
                  {c.domain && <span className="ml-2 text-small text-muted">{c.domain}</span>}
                </span>
                <StatusBadge status={describe(candidateVerdict, c.verdict)} title={c.reason} />
              </li>
            ))}
          </ul>
        </Card>
      )}
      {waitingOn && <p className="text-small text-muted">After this, the engine looks for more about {auto.data?.per_day} times a day. Change it under Settings → Limits.</p>}
      <Button onClick={onNext}>Next: connect a mailbox</Button>
    </div>
  );
}
