import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { isViewing, useCurrent } from "../../app/session";
import { useUsage } from "../../lib/usage";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { problemText } from "./common";
import { isLive, useRuns } from "./runs-ui";

/**
 * "Start now": a run over what is already here (added, approved or released), with no new search, so a
 * person need not wait for the engine's next pass. POST /api/runs with mode "manual". Read-only: nothing.
 */
export function StartNow({ quietWhileBusy = false }: { quietWhileBusy?: boolean }) {
  const { words } = useMode();
  const readOnly = isViewing(useCurrent().workspace);
  const runs = useRuns();
  const usage = useUsage();
  const queryClient = useQueryClient();
  const start = useMutation({
    mutationFn: () => ok(client.POST("/api/runs", { body: { mode: "manual" } })),
    onSuccess: () => {
      for (const key of ["runs", "status"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  if (readOnly) return null;
  const busy = (runs.data ?? []).some(isLive);
  if (start.data) {
    return (
      <p className="text-small text-ink-2" role="status">
        Started.{" "}
        <Link to="/runs/$runId" params={{ runId: start.data.id }} className="font-semibold text-primary-on-soft underline">
          Follow it
        </Link>
      </p>
    );
  }
  if (busy) return quietWhileBusy ? null : <p className="text-small text-muted">A run is already working; it, or the next one, picks this up.</p>;
  // As setup's preview does: no credits or a stopped engine, so the button is off and says why.
  const left = usage.data?.credits.remaining_milli;
  const why = usage.data?.engine === false ? "The engine is stopped. Start it from the banner on Today." : left !== undefined && left !== null && left <= 0 ? "You have no AI credits left this month." : null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <Button size="sm" busy={start.isPending} disabled={!!why} onClick={() => start.mutate()}>
        Process what I added
      </Button>
      <span className="text-small text-muted">{why ?? <>Moves on what you added, approved or released. No new {words.records.toLowerCase()} are looked for.</>}</span>
      {start.isError && (
        <span role="alert" className="w-full text-small text-error">
          {problemText(start.error)}
        </span>
      )}
    </div>
  );
}
