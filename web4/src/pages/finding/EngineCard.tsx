import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Pause, Play } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { useIsAdmin } from "../../app/session";
import { useEngine, nextSearchAt } from "../../lib/engine";
import { useMode } from "../../mode/ModeContext";
import { Block, Button, Card } from "../../ui/core";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { inSentence } from "./common";
import { clockOrDay, foundFit, isLive, Pill, type Run } from "./runs-ui";
import { poll } from "../../lib/poll";

/**
 * "Automatic work": whether the engine runs, what it does next, and (for admins) the one way to stop
 * or start it. Members see the state without the button. Every part of the line comes from the API;
 * a part it does not give is left out.
 */
export function EngineCard({ runs }: { runs: Run[] | undefined }) {
  const { words } = useMode();
  const admin = useIsAdmin();
  const engine = useEngine();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const raw = useQuery({ queryKey: ["engine"], queryFn: () => ok(client.GET("/api/engine")), ...poll.lists });
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), ...poll.lists });
  const flip = useMutation({
    mutationFn: (to: "start" | "stop") => ok(to === "stop" ? client.POST("/api/engine/stop") : client.POST("/api/engine/start")),
    onSuccess: (_, to) => {
      setAsking(false);
      toast({ message: to === "stop" ? "The engine is stopped." : "The engine is running." });
      for (const key of ["engine", "usage", "auto-discovery"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
    onError: () => toast({ tone: "error", message: "We could not change that. Try again." }),
  });

  if (engine.loading) return <Block className="h-28" />;

  let pill = <Pill tone="good">Running</Pill>;
  let line: string;
  let action = null;
  let link = null;

  if (engine.running) {
    const d = auto.data;
    const parts: string[] = [];
    const next = nextSearchAt(d);
    if (next) parts.push(`Next search ${clockOrDay(next)}`);
    else if (d?.reason === "setup_not_done") parts.push("Automatic searches start once setup is finished");
    else if (d?.reason === "off") parts.push("Automatic searches are off");
    else if (d?.reason === "idle") parts.push("Searches are paused: nobody used the workspace for 6 days");
    else if (d?.reason === "no_credits") parts.push("Searches wait for credits");
    else if (d?.reason === "no_campaign") parts.push(`Searches wait for an active ${inSentence(words.criteria)}`);
    const last = (runs ?? []).filter((r) => !isLive(r) && r.status === "succeeded" && r.finished_at).sort((a, b) => b.finished_at!.localeCompare(a.finished_at!))[0];
    if (last) {
      const f = foundFit(last);
      parts.push(`last finished ${clockOrDay(last.finished_at!)}${f ? `, ${f.found} found, ${f.fit} fit` : ""}`);
    }
    if (d) parts.push(`discovery waits when ${d.review_limit} ${words.messages.toLowerCase()} are waiting`);
    line = parts.length ? parts.join(" · ") : "Searches, research and writing run by themselves.";
    if (admin)
      action = (
        <Button variant="danger" onClick={() => setAsking(true)}>
          <Pause className="size-4" aria-hidden /> Stop the engine
        </Button>
      );
  } else {
    pill = <Pill tone="stopped">Stopped</Pill>;
    const at = raw.data?.stopped_at;
    const on = at ? ` on ${new Date(at).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}` : "";
    if (engine.by === "workspace") {
      line = `Stopped by an admin of this workspace${on}. Nothing new is found or written.`;
      if (admin)
        action = (
          <Button variant="primary" busy={flip.isPending} onClick={() => flip.mutate("start")}>
            <Play className="size-4" aria-hidden /> Start the engine
          </Button>
        );
    } else if (engine.by === "platform") {
      line = `Outbound staff stopped the engine for this workspace${at ? ` on ${new Date(at).toLocaleDateString([], { day: "numeric", month: "short" })}` : ""}. Write to Outbound support to ask why or to start it again.`;
    } else {
      line = "Your plan or access does not allow automatic work right now. Nothing new is found or written.";
      link = (
        <Link to="/settings" search={{ tab: "plan" }} className="text-small font-semibold text-ink underline">
          Settings › Plan &amp; credits
        </Link>
      );
    }
  }

  return (
    <Card as="section" className="p-6" aria-labelledby="engine-title">
      <h2 id="engine-title" className="text-heading font-semibold text-ink">
        Automatic work
      </h2>
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-3">
        {pill}
        <p className="min-w-0 flex-1 basis-64 text-small text-ink-2">
          {line} {link}
        </p>
        {action && <span className="ml-auto flex shrink-0">{action}</span>}
      </div>
      <ConfirmDialog open={asking} title="Stop the engine?" confirmLabel="Stop the engine" danger busy={flip.isPending} onConfirm={() => flip.mutate("stop")} onCancel={() => setAsking(false)}>
        Nothing new is found or written until you start it. Drafts you approve still save.
      </ConfirmDialog>
    </Card>
  );
}
