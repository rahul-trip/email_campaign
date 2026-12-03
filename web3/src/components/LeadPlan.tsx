import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ListChecks } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../api/client";
import { ago, when } from "../lib/format";
import { PLAN_CHOICES, planChoice, planText, type Plan, type PlanChoice } from "../lib/plan";
import { useKind } from "../lib/words";
import { Button, Field, Input, Problem, Select } from "../ui/compat";

/** The person's own next step for this lead: what, a note and an optional date. The engine
 * does not read it; it is there in the next chat, on this page and in the lists. */
export function LeadPlan({ companyId, plan }: { companyId: string; plan: Plan | null | undefined }) {
  const kind = useKind();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [choice, setChoice] = useState<PlanChoice>(plan?.choice ?? "approve");
  const [note, setNote] = useState(plan?.note ?? "");
  const [until, setUntil] = useState(plan?.until ? plan.until.slice(0, 10) : "");
  const save = useMutation({
    mutationFn: (body: { choice: PlanChoice | null; note: string; until: string | null }) =>
      ok(client.PUT("/api/companies/{company_id}/plan", { params: { path: { company_id: companyId } }, body })),
    onSuccess: () => {
      setEditing(false);
      for (const key of ["lead", "companies", "timeline"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const start = () => {
    setChoice(plan?.choice ?? "approve");
    setNote(plan?.note ?? "");
    setUntil(plan?.until ? plan.until.slice(0, 10) : "");
    setEditing(true);
  };
  return (
    <div data-testid="lead-plan" className="mb-5 rounded-xl border border-line bg-surface-2 px-3.5 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <ListChecks className="size-4 text-primary" aria-hidden />
        <span className="text-small font-semibold text-ink">Your plan</span>
        {plan && !editing ? (
          <span className="text-body text-ink" data-testid="lead-plan-text">
            {planText(plan, kind)}
            {plan.updated_at && (
              <span className="ml-2 text-small text-muted" title={when(plan.updated_at)}>
                saved {ago(plan.updated_at)}
              </span>
            )}
          </span>
        ) : (
          !editing && <span className="text-small text-muted">None yet.</span>
        )}
        {!editing && (
          <span className="ml-auto flex gap-2">
            <Button size="sm" variant="secondary" onClick={start}>
              {plan ? "Change" : "Set a plan"}
            </Button>
            {plan && (
              <Button size="sm" variant="ghost" busy={save.isPending} onClick={() => save.mutate({ choice: null, note: "", until: null })}>
                Clear
              </Button>
            )}
          </span>
        )}
      </div>
      {editing && (
        <form
          className="mt-3 grid gap-3 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_minmax(0,11rem)]"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate({ choice, note: note.trim(), until: until ? `${until}T00:00:00Z` : null });
          }}
        >
          <Field label="Next step">
            <Select value={choice} onChange={(e) => setChoice(e.target.value as PlanChoice)} aria-label="Next step">
              {PLAN_CHOICES.map((c) => (
                <option key={c} value={c}>
                  {planChoice(c, kind)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Note" hint={`${note.length}/500`}>
            <Input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder="Why, or what to remember" aria-label="Plan note" />
          </Field>
          <Field label="Until (optional)">
            <Input type="date" value={until} onChange={(e) => setUntil(e.target.value)} aria-label="Plan until" />
          </Field>
          <div className="flex flex-wrap items-center gap-2 sm:col-span-3">
            <Button type="submit" size="sm" busy={save.isPending}>
              Save plan
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
              Cancel
            </Button>
            <span className="text-small text-muted">A note for you and your team; the engine works the same.</span>
          </div>
        </form>
      )}
      <Problem error={save.error} className="mt-2" />
    </div>
  );
}
