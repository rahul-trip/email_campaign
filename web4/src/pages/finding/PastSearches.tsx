import { count } from "../../mode/dictionary";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { RotateCw, Square } from "lucide-react";
import { client, ok } from "../../api/client";
import { credits, moment, plainError } from "../../lib/format";
import { describe, runStatus } from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { Button, Card, Empty } from "../../ui/core";
import { useToast } from "../../ui/overlay";
import { InfoBadge } from "./common";
import { countsOf } from "./runs";
import { isViewing, useCurrent } from "../../app/session";
import { clockOrDay, foundFit, isLive, Pill, span, stuckSince, useCancel, type Run } from "./runs-ui";

/** In plain words, why a search failed and what happens to the work it did not reach. */
function failure(run: Run): string {
  const raw = (run.counts as { error?: unknown } | null)?.error;
  const detail = typeof raw === "string" ? plainError(raw).slice(0, 160) : "";
  return `The search stopped before it finished${detail ? `: ${detail}` : ""}. Whatever it did not reach is picked up next time.`;
}

/** A search's name: the campaign it ran for and, when a person chose them, the places it looked. */
function title(run: Run, fallback: string): string {
  const p = (run.params ?? {}) as { campaign?: unknown; places?: unknown; automatic?: unknown };
  const name = typeof p.campaign === "string" && p.campaign ? p.campaign : fallback;
  const places = Array.isArray(p.places) ? p.places.filter((x): x is string => typeof x === "string") : [];
  return places.length ? `${name}, ${places.join(", ")}` : name;
}

/**
 * Recent searches as rows: a state pill, the search's name, one line of what it did, and the actions
 * that fit. A live search that stopped moving shows here as Stuck, with Cancel and Try again.
 */
export function PastSearches({ runs, busy }: { runs: Run[]; busy: boolean }) {
  const { words } = useMode();
  const kind = useKind();
  const queryClient = useQueryClient();
  const toast = useToast();
  const cancel = useCancel();
  const readOnly = isViewing(useCurrent().workspace);
  const again = useMutation({
    mutationFn: (run: Run) => {
      const p = (run.params ?? {}) as { discover?: number; places?: string[] };
      return ok(client.POST("/api/runs", { body: { mode: "mixed", discover: p.discover ?? 25, ...(p.places?.length ? { places: p.places } : {}) } }));
    },
    onSuccess: () => {
      toast({ message: "Search started again." });
      void queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
    onError: () => toast({ tone: "error", message: "We could not start it. Try again." }),
  });
  const now = Date.now();
  const rows = runs.filter((r) => !isLive(r) || stuckSince(r, now));
  const fallback = `${words.records} search`;

  return (
    <section aria-labelledby="past-title">
      <h2 id="past-title" className="mb-3 text-heading font-semibold text-ink">
        Recent searches
      </h2>
      {rows.length === 0 ? (
        <Empty title="No searches yet">When you start one, it is listed here with what it found and what it cost.</Empty>
      ) : (
        <ul className="space-y-3">
          {rows.map((run) => {
            const stuck = stuckSince(run, now);
            const failed = run.status === "failed";
            const f = foundFit(run);
            const drafts = countsOf(run.counts).copy?.advanced;
            const start = run.started_at ?? run.created_at;
            let line: string;
            if (stuck) {
              // RunOut gives no retry time and no cause, so the sentence ends with what we know.
              line = `Started ${clockOrDay(start)} · no progress for ${span(now - new Date(stuck).getTime())}. ${run.status === "queued" ? "Nothing is picking it up." : "No step has finished since it started."}`;
            } else {
              // How long it took, once it has finished (c-engine: counts and duration on each row).
              const took = run.started_at && run.finished_at ? `took ${span(new Date(run.finished_at).getTime() - new Date(run.started_at).getTime())}` : null;
              const facts = [f ? `${f.found} found, ${f.fit} fit` : null, drafts ? count(drafts, words.message.toLowerCase(), words.messages.toLowerCase()) : null, run.credits_milli ? credits(run.credits_milli) : null, took].filter(Boolean);
              line = [clockOrDay(start, true), facts.join(", ")].filter(Boolean).join(" · ");
            }
            return (
              <li key={run.id}>
                <Card className="flex flex-wrap items-center gap-x-4 gap-y-3 px-6 py-4">
                  {stuck ? <Pill tone="attention">Stuck</Pill> : run.status === "succeeded" ? <Pill tone="good">Done</Pill> : <InfoBadge info={describe(runStatus, run.status, kind)} className="min-h-8 px-3 text-small" />}
                  <div className="min-w-0 flex-1 basis-56">
                    <Link to="/runs/$runId" params={{ runId: run.id }} className="text-body font-semibold text-ink hover:underline" title={moment(run.created_at)}>
                      {title(run, fallback)}
                    </Link>
                    <p className="text-small text-ink-2">{line}</p>
                    {failed && <p className="mt-1 text-small text-ink-2">{failure(run)}</p>}
                  </div>
                  {(stuck || failed) && (
                    <div className="flex flex-wrap gap-2">
                      {stuck && (
                        <Button variant="tertiary" busy={cancel.isPending && cancel.variables === run.id} disabled={readOnly} title={readOnly ? "Read-only access" : undefined} onClick={() => cancel.mutate(run.id)}>
                          <Square className="size-3.5" aria-hidden /> Cancel search
                        </Button>
                      )}
                      <Button
                        variant="secondary"
                        busy={again.isPending && again.variables?.id === run.id}
                        disabled={readOnly || (busy && !stuck)}
                        title={readOnly ? "Read-only access" : undefined}
                        onClick={() => (stuck ? void cancel.mutateAsync(run.id).then(() => again.mutate(run), () => undefined) : again.mutate(run))}
                      >
                        <RotateCw className="size-3.5" aria-hidden /> Try again
                      </Button>
                    </div>
                  )}
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
