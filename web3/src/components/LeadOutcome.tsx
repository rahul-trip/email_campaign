import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Circle, CircleCheck, Flag } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { client, ok } from "../api/client";
import { cx } from "../lib/cx";
import { ago, when } from "../lib/format";
import { OUTCOMES, OUTCOME_LABELS, type Outcome, type OutcomeValue } from "../lib/outcome";
import { Button, Problem } from "../ui/compat";

/** What came of a company, for a job seeker: one tap saves it, Clear removes it. Nothing is sent. */
export function LeadOutcome({ companyId, outcome }: { companyId: string; outcome: Outcome | null | undefined }) {
  const queryClient = useQueryClient();
  const choices = useRef<HTMLDivElement>(null);
  const save = useMutation({
    mutationFn: (value: OutcomeValue | null) => ok(client.PUT("/api/companies/{company_id}/outcome", { params: { path: { company_id: companyId } }, body: { outcome: value } })),
    onSuccess: () => {
      for (const key of ["companies", "timeline", "quality"]) void queryClient.invalidateQueries({ queryKey: [key] });
      // Waited for, so the tapped choice stays chosen until the page has the saved one.
      return queryClient.invalidateQueries({ queryKey: ["lead", companyId] });
    },
  });
  // A tap made while a save is in flight waits for it and is then sent (the last one wins), so a
  // quick Replied then Clear is never dropped and saves reach the server in the order tapped.
  const [queued, setQueued] = useState<OutcomeValue | null | undefined>(undefined);
  const chosen = queued !== undefined ? queued : save.isPending ? save.variables : outcome?.outcome;
  const saving = save.isPending || queued !== undefined;
  const choose = (value: OutcomeValue | null) => {
    if (value === (chosen ?? null)) return;
    if (save.isPending) setQueued(value);
    else save.mutate(value);
  };
  useEffect(() => {
    if (save.isPending || queued === undefined) return;
    setQueued(undefined);
    if (queued !== (outcome?.outcome ?? null)) save.mutate(queued);
  }, [save, queued, outcome?.outcome]);
  return (
    <section data-testid="lead-outcome" aria-label="What came of it?" aria-busy={saving || undefined} className="-mt-2 mb-5 rounded-xl border border-line bg-surface-2 px-3.5 py-3">
      <div className="flex min-h-8 flex-wrap items-center gap-x-2">
        <Flag className="size-4 text-primary" aria-hidden />
        <span className="text-small font-semibold text-ink">What came of it?</span>
        <span role="status" className="text-small text-muted" title={outcome && !saving ? when(outcome.updated_at) : undefined}>
          {saving ? "Saving…" : outcome ? `saved ${ago(outcome.updated_at)}` : "Reports shows what works. Nothing is sent."}
        </span>
        {chosen && (
          <Button
            size="sm"
            variant="ghost"
            className="ml-auto"
            onClick={() => {
              // This button goes away, so the keyboard stays with the choices.
              choices.current?.querySelector<HTMLElement>("[aria-pressed=true]")?.focus();
              choose(null);
            }}
          >
            Clear
          </Button>
        )}
      </div>
      <div ref={choices} role="group" aria-label="What came of it?" className="mt-2 grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
        {OUTCOMES.map((value) => {
          const on = chosen === value;
          const Mark = on ? CircleCheck : Circle;
          return (
            <button
              key={value}
              type="button"
              aria-pressed={on}
              onClick={() => choose(value)}
              className={cx(
                "press flex min-h-11 items-center gap-2 rounded-control border px-3 py-1.5 text-left text-small font-semibold sm:min-h-9",
                on ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:text-ink",
              )}
            >
              <Mark className="size-4 shrink-0" aria-hidden />
              {OUTCOME_LABELS[value]}
            </button>
          );
        })}
      </div>
      <Problem error={save.error} className="mt-2" />
    </section>
  );
}
