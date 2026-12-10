import { Clock } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, ok } from "../../api/client";
import { useIsAdmin } from "../../app/session";
import { useMode } from "../../mode/ModeContext";
import { Block, Card } from "../../ui/core";
import { Switch } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { inSentence } from "./common";
import { useToast } from "../../ui/overlay";
import { poll } from "../../lib/poll";

const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

/** The one switch for searches that run by themselves, and the engine's honest state beneath it. */
export function AutoSearch() {
  const { words } = useMode();
  const admin = useIsAdmin();
  const queryClient = useQueryClient();
  const toast = useToast();
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), ...poll.lists });
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const flip = useMutation({
    mutationFn: (on: boolean) => ok(client.PUT("/api/settings/workspace", { body: { auto_discovery: on } })),
    onSuccess: (_, on) => {
      toast({ message: on ? "Automatic searches are on." : "Automatic searches are off." });
      void queryClient.invalidateQueries({ queryKey: ["workspace-settings"] });
      void queryClient.invalidateQueries({ queryKey: ["auto-discovery"] });
    },
    onError: () => toast({ tone: "error", message: "We could not change that. Try again." }),
  });

  if (auto.isPending) return <Block className="h-24" />;
  const d = auto.data;
  if (!d) return null; // an error here is not worth a card: the page works without it
  const saved = (settings.data as { auto_discovery?: unknown } | undefined)?.auto_discovery;
  const on = typeof saved === "boolean" ? saved : d.reason !== "off";
  const why: Partial<Record<NonNullable<typeof d.reason>, string>> = {
    off: "Switched off.",
    engine_stopped: "Waiting: the engine is stopped.",
    idle: "Paused: nobody used the workspace for 6 days. Searches resume on their own when someone does.",
    no_campaign: `Waiting for an active ${inSentence(words.criteria)}.`,
    setup_not_done: "Waiting until setup is finished.",
    no_credits: "Paused: no credits are left this month.",
    run_in_progress: "A search is working now; the next one waits for it.",
    recent_run: `Waiting a few hours after the search you started${d.next_search ? `; next around ${clock(d.next_search)}` : ""}.`,
    review_full: `Paused: ${d.waiting_for_review} ${words.messages.toLowerCase()} wait for you. It resumes below ${d.review_limit}.`,
    backlog: `Waiting while the ${words.records.toLowerCase()} already found are worked on.`,
  };
  const state = d.reason == null || d.reason === "not_yet" ? null : why[d.reason];
  const paused = d.reason != null && !["not_yet", "run_in_progress", "recent_run"].includes(d.reason);
  return (
    <Card as="section" className="px-5 py-4 sm:px-6" aria-label="Automatic searches">
      <div className="flex items-center gap-3">
        <Clock className="size-5 shrink-0 text-ink-2" aria-hidden />
        <p className="min-w-0 flex-1 text-body text-ink">
          <span className="font-semibold">Automatic searches:</span> about <span className="tnum">{d.per_day}</span> a day, paused while <span className="tnum">{d.review_limit}</span> {words.messages.toLowerCase()} wait
        </p>
        <span className="ml-auto flex shrink-0">
          <Switch checked={on} onChange={(v) => flip.mutate(v)} disabled={!admin || flip.isPending} label="Automatic searches" />
        </span>
      </div>
      {state && (
        <div className="mt-3">
          <Notice tone={paused ? "warn" : "info"} title={state} />
        </div>
      )}
      {!admin && <p className="mt-2 text-small text-muted">Only a workspace admin can change this.</p>}
    </Card>
  );
}
