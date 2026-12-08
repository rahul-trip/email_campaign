import { CalendarClock } from "lucide-react";
import { client, ok, type Schemas } from "../../api/client";
import { ago, shortDay } from "../../lib/format";
import { PLAN_CHOICES, planChoice, type PlanChoice } from "../../lib/plan";
import { useKind } from "../../lib/words";
import { Button, Card } from "../../ui/core";
import { Input, Select, Textarea } from "../../ui/form";
import { useDraft } from "../onboarding/store";
import { useAct } from "./act";

type Plan = Schemas["PlanOut"];
const NOTE_MAX = 500;
const today = () => new Date().toISOString().slice(0, 10);

/** Your own next step for this record: a note and a due date. The engine never reads it. */
export function PlanCard({ companyId, plan, readOnly }: { companyId: string; plan: Plan | null | undefined; readOnly: boolean }) {
  const { run, is } = useAct();
  const kind = useKind();
  // The server needs a next step with every plan: the person picks it, nothing is assumed for them.
  // What is typed is kept in this browser until it is saved, with or without a next step.
  const [draft, change] = useDraft<{ choice?: PlanChoice | ""; note?: string; due?: string }>(`outbound.web4.plan.${companyId}`, {});
  const choice = draft.choice ?? plan?.choice ?? "";
  const note = draft.note ?? plan?.note ?? "";
  const due = draft.due ?? plan?.until?.slice(0, 10) ?? "";
  const savedDue = plan?.until?.slice(0, 10) ?? "";
  const isDue = Boolean(savedDue) && savedDue <= today();
  const changed = choice !== (plan?.choice ?? "") || note.trim() !== (plan?.note ?? "") || due !== savedDue;
  const needsChoice = !choice && Boolean(note.trim() || due);
  const put = (body: Schemas["PlanIn"]) => ok(client.PUT("/api/companies/{company_id}/plan", { params: { path: { company_id: companyId } }, body }));
  const save = () => {
    const before = plan;
    const empty = !choice && !note.trim() && !due;
    void run("plan", () => put(empty || !choice ? { choice: null } : { choice, note: note.trim(), until: due ? `${due}T00:00:00Z` : null }), {
      done: empty ? "Plan cleared." : "Plan saved.",
      after: () => change({ choice: undefined, note: undefined, due: undefined }),
      undo: () => put(before ? { choice: before.choice, note: before.note, until: before.until } : { choice: null }),
    });
  };
  if (readOnly && !plan) return null;
  return (
    <Card as="section" aria-labelledby="plan" className="p-5">
      <h2 id="plan" className="mb-3 text-title font-semibold text-ink">
        Your plan
      </h2>
      {readOnly ? (
        <p className="text-body whitespace-pre-line text-ink">
          {plan ? `${planChoice(plan.choice, kind)}${plan.note ? ` · ${plan.note}` : ""}` : "No plan."}
        </p>
      ) : null}
      {readOnly ? null : (
        <label className="mb-2 block text-small font-semibold text-ink-2">
          Next step
          <Select className="mt-1" value={choice} onChange={(e) => change({ choice: e.target.value as PlanChoice | "" })}>
            <option value="">No plan</option>
            {PLAN_CHOICES.map((c) => (
              <option key={c} value={c}>
                {planChoice(c, kind)}
              </option>
            ))}
          </Select>
        </label>
      )}
      {readOnly ? null : (
        <Textarea aria-label="Your plan" rows={3} maxLength={NOTE_MAX} value={note} onChange={(e) => change({ note: e.target.value })} placeholder="What you'll do next, and when" />
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        {readOnly ? (
          <span className="text-small text-ink-2">{savedDue ? `Due ${shortDay(savedDue)}` : "No due date"}{plan?.updated_at ? ` · saved ${ago(plan.updated_at)}` : ""}</span>
        ) : (
          <label className="flex items-center gap-2 text-small text-ink-2">
            Due
            <Input type="date" className="!w-auto" value={due} onChange={(e) => change({ due: e.target.value })} />
          </label>
        )}
        {isDue && (
          <span className="inline-flex min-h-6 items-center gap-1 rounded-full bg-attention-soft px-2.5 text-label font-semibold text-attention">
            <CalendarClock className="size-3.5" aria-hidden /> Plans due
          </span>
        )}
      </div>
      {!readOnly && (
        <div className="mt-3 flex items-center gap-3">
          <Button variant="tertiary" size="sm" className="-ml-3 text-primary" busy={is("plan")} disabled={!changed || needsChoice} onClick={save}>
            Save plan
          </Button>
          <span className="text-label text-muted">{needsChoice ? "Kept in this browser. Choose a next step to save it." : "A note for you and your team; the engine works the same."}</span>
        </div>
      )}
    </Card>
  );
}
