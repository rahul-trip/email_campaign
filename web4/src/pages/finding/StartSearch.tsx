import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Play } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { isViewing, useCurrent } from "../../app/session";
import { credits } from "../../lib/format";
import { useUsage } from "../../lib/usage";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { Block, Button, buttonClass, Card } from "../../ui/core";
import { ChipEditor, ChipToggle, Segmented } from "../../ui/form";
import { SpecificityMeter } from "../../ui/Meter";
import { Notice } from "../../ui/Notice";
import { useToast } from "../../ui/overlay";
import { toForm, specificity, type Campaign } from "./briefModel";
import { inSentence, problemText } from "./common";
import { StartNow } from "./StartNow";

/** Regions a seller may point one search at; the brief's own regions come first. */
const REGIONS = ["United Kingdom", "United States", "Europe", "India", "Germany"];

const AMOUNTS = [
  { value: "10", label: "10" },
  { value: "25", label: "25" },
  { value: "50", label: "50" },
] as const;

/**
 * The one place a search starts. It replaces the old three start buttons: a search always looks for
 * new companies and moves the ones already added, so there is nothing to choose between.
 */
export function StartSearch({ campaign, busy, engineStopped }: { campaign?: Campaign; busy: boolean; engineStopped: boolean }) {
  const { words } = useMode();
  const seeker = useKind() === "job_seeker";
  const queryClient = useQueryClient();
  const toast = useToast();
  const usage = useUsage();
  const readOnly = isViewing(useCurrent().workspace);
  const [amount, setAmount] = useState("25");
  const [places, setPlaces] = useState<string[]>([]);
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const plan = useQuery({
    queryKey: ["run-plan", places],
    queryFn: () => ok(client.GET("/api/runs/plan", { params: { query: places.length ? { places } : {} } })),
    placeholderData: (previous) => previous,
  });
  const start = useMutation({
    mutationFn: () => ok(client.POST("/api/runs", { body: { mode: "mixed", discover: Number(amount), ...(places.length ? { places } : {}) } })),
    onSuccess: () => {
      toast({ message: `Search started. We'll tell you when ${words.messages.toLowerCase()} are ready.` });
      for (const key of ["runs", "status"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });

  const n = Number(amount);
  const left = usage.data?.credits.remaining_milli;
  const brief = campaign ? toForm(campaign) : null;
  const level = brief ? specificity(brief) : null;
  // A job seeker is offered the places the server suggests; a seller the brief's own regions, then common ones.
  const served = plan.data?.places ?? [];
  const offered = seeker || served.length ? served : [...(brief?.lists.regions ?? []), ...REGIONS].filter((r, i, all) => all.findIndex((x) => x.toLowerCase() === r.toLowerCase()) === i).slice(0, 8);
  const extra = places.filter((p) => !offered.some((o) => o.toLowerCase() === p.toLowerCase()));

  const crit = inSentence(words.criteria);

  return (
    <Card as="section" className="p-5 sm:p-6" aria-labelledby="start-title">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-72">
          <h2 id="start-title" className="text-heading font-semibold text-ink">
            Start a search
          </h2>
          {campaign && (
            <p className="mt-1 text-body text-ink-2">
              {brief?.summary || campaign.name}{" "}
              <Link to="/campaigns" className="font-semibold whitespace-nowrap text-ink underline">
                Edit {crit}
              </Link>
            </p>
          )}
        </div>
        {level && (
          <div className="w-full rounded-xl border border-line bg-surface-2 px-4 py-3 sm:w-60">
            <SpecificityMeter level={level.level} />
          </div>
        )}
      </div>
      {!campaign ? (
        <div className="mt-3">
          <Notice tone="warn" title={`No ${crit} yet`} action={<Link to="/campaigns" className={buttonClass("secondary", "sm")}>Write it</Link>}>
            A search needs to know who to look for.
          </Notice>
        </div>
      ) : (
        <div className="mt-5 space-y-5">
          {(
            <fieldset disabled={readOnly} className="m-0 min-w-0 border-0 p-0">
              <div className="mb-2 text-small font-semibold text-ink-2" id="places-label">
                {seeker ? "Where to look" : "Which regions"}
              </div>
              <div role="group" aria-labelledby="places-label" className="flex flex-wrap items-center gap-2">
                <ChipToggle picked={places.length === 0} onToggle={() => setPlaces([])}>
                  {seeker ? `Everywhere in my ${crit}` : `The regions in my ${crit}`}
                </ChipToggle>
                {offered.map((p) => (
                  <ChipToggle key={p} picked={places.some((x) => x.toLowerCase() === p.toLowerCase())} onToggle={() => setPlaces((all) => (all.some((x) => x.toLowerCase() === p.toLowerCase()) ? all.filter((x) => x.toLowerCase() !== p.toLowerCase()) : [...all, p].slice(0, 8)))}>
                    {p}
                  </ChipToggle>
                ))}
              </div>
              <div className="mt-2">
                <ChipEditor label={seeker ? "Another place" : "Another region"} values={extra} onChange={(v) => setPlaces([...places.filter((p) => !extra.includes(p)), ...v].slice(0, 8))} placeholder={seeker ? "Another place" : "Another region"} />
              </div>
            </fieldset>
          )}
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <div>
              <div className="mb-1 text-small font-semibold text-ink-2" id="amount-label">
                How many to look at
              </div>
              <Segmented label="How many to look at" value={amount} options={AMOUNTS} onChange={setAmount} />
            </div>
          </div>
        </div>
      )}
      {start.isError && (
        <div className="mt-4">
          <Notice tone="error" title="The search did not start">
            {problemText(start.error)}
          </Notice>
        </div>
      )}
      {campaign && (
        <div className="mt-5 flex flex-wrap items-end justify-between gap-4 border-t border-line pt-5">
          <div className="min-w-0 flex-1 basis-72 space-y-2">
            <div aria-live="polite" className="inline-block max-w-full rounded-xl border border-line bg-surface-2 px-4 py-3 text-body text-ink">
              {plan.isPending || usage.isPending ? (
                <Block className="h-5 w-64" />
              ) : (
                <>
                  <span className="font-semibold">
                    Up to <span className="tnum">{n}</span> {words.records.toLowerCase()}
                    {" "}· you have{" "}
                    <span className="tnum">{left == null ? "no limit" : `${credits(left)}`}</span>
                  </span>
                  <p className="mt-1 text-small text-ink-2">{words.records} screened out before research cost nothing.</p>
                </>
              )}
            </div>
            <p className="text-small text-muted">
              {readOnly ? "Read-only access: no search can be started from here." : busy ? "A search is already working. Start another when it finishes." : engineStopped ? "Automatic work is stopped. A search you start here still runs." : "It also moves along anything you added by hand."}
            </p>
            {settings.data && (
              <p className="text-small text-muted">
                Budget per {words.record.toLowerCase()}: {settings.data.budget_per_prospect_credits == null ? "no limit" : `${settings.data.budget_per_prospect_credits} credits`}.
              </p>
            )}
            <StartNow quietWhileBusy />
          </div>
          <div className="flex max-w-64 flex-col items-start gap-2">
            <Button variant={engineStopped ? "secondary" : "primary"} busy={start.isPending} disabled={busy || readOnly} disabledReason={readOnly ? "Read-only access" : busy ? "A search is already working" : undefined} onClick={() => start.mutate()}>
              <Play className="size-4" aria-hidden /> Find new accounts
            </Button>
            {/* The reason a button is off sits beside it, with the way on. */}
            {(busy || readOnly) && (
              <p data-testid="start-disabled-reason" className="text-small text-ink-2">
                {readOnly ? "You have read-only access." : "A search is already working."}{" "}
                {busy && !readOnly && (
                  <Link to="/runs" className="font-semibold text-primary hover:underline">
                    Follow the running search
                  </Link>
                )}
              </p>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
